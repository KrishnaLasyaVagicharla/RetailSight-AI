"""Background RTSP camera manager using OpenCV FFmpeg with safe resource cleanup.

- Non-blocking: each active camera runs in its own daemon thread.
- Stores latest JPEG frame in memory for browser-compatible snapshot & MJPEG streaming.
- Samples frames for AI analysis strictly on `frame_interval_sec`.
- Prevents duplicate events via fingerprint cooldown window.
- Never logs or exposes plaintext RTSP credentials.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import re
import threading
import time
from typing import Any

import cv2

from app.ai.detector import analyze_shelf_image
from app.ai.shelf_analyzer import compare_shelf_images
from app.api.notifications import create_notification_once
from app.database.config import settings
from app.database.session import SessionLocal
from app.models.models import (
    Alert,
    DetectedProduct,
    Inventory,
    Product,
    RealCCTVCamera,
    RealCCTVEvent,
    Shelf,
    ShelfInspection,
    ShelfProductMapping,
    User,
)
from app.utils.credential_vault import (
    build_authenticated_rtsp_url,
    decrypt_json_payload,
    mask_rtsp_url,
)
from app.utils.file_storage import ensure_storage_dirs, relative_upload_url, resolve_upload_path

# Configure FFmpeg RTSP transport & socket timeout (TCP is more reliable for IP cameras)
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;8000000")

_URL_CREDS_RE = re.compile(r"(rtsps?://)[^@\s/]+@", re.IGNORECASE)


def _scrub_error(msg: str) -> str:
    return _URL_CREDS_RE.sub(r"\1***:***@", str(msg or ""))[:400]


def _open_rtsp_capture(auth_url: str) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(auth_url, cv2.CAP_FFMPEG)
    try:
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    except Exception:
        pass
    if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
        try:
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, settings.RTSP_CONNECT_TIMEOUT_MS)
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, settings.RTSP_CONNECT_TIMEOUT_MS)
        except Exception:
            pass
    return cap


def test_rtsp_connection(encrypted_credentials: str) -> dict[str, Any]:
    """Attempt a one-shot RTSP frame grab without keeping a stream open."""
    try:
        creds = decrypt_json_payload(encrypted_credentials)
        auth_url = build_authenticated_rtsp_url(
            creds.get("rtsp_url", ""),
            creds.get("username", ""),
            creds.get("password", ""),
        )
        safe_url = mask_rtsp_url(creds.get("rtsp_url", ""))
    except Exception as exc:
        return {"ok": False, "error": _scrub_error(f"Credential or URL error: {exc}")}

    cap = None
    t0 = time.perf_counter()
    try:
        cap = _open_rtsp_capture(auth_url)
        if not cap.isOpened():
            return {"ok": False, "rtsp_url": safe_url, "error": "Unable to open RTSP stream (check IP, port, path, or credentials)."}
        ok, frame = cap.read()
        if not ok or frame is None:
            return {"ok": False, "rtsp_url": safe_url, "error": "Connected to RTSP endpoint but failed to decode a video frame."}
        h, w = frame.shape[:2]
        return {
            "ok": True,
            "rtsp_url": safe_url,
            "resolution": f"{w}x{h}",
            "latency_ms": int((time.perf_counter() - t0) * 1000),
        }
    except Exception as exc:
        return {"ok": False, "rtsp_url": safe_url, "error": _scrub_error(f"Stream error: {exc}")}
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass


def analyze_and_record_frame(camera_id: int, frame_bgr, *, force: bool = False) -> dict[str, Any]:
    """Run CV/OCR shelf analysis on a sampled frame and persist non-duplicate real events."""
    ensure_storage_dirs()
    db = SessionLocal()
    try:
        cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
        if not cam:
            return {"error": "Camera not found."}

        ts = datetime.now(timezone.utc)
        stamp = ts.strftime("%Y%m%d_%H%M%S_%f")
        frame_path = settings.upload_path / "originals" / f"rtsp_cam{cam.id}_{stamp}.jpg"
        cv2.imwrite(str(frame_path), frame_bgr)
        frame_url = relative_upload_url(frame_path)

        expected_cats: list[str] = []
        if cam.shelf_id:
            maps = db.query(ShelfProductMapping).filter(ShelfProductMapping.shelf_id == cam.shelf_id).all()
            expected_cats = list({m.product.category for m in maps if m.product and m.product.category})

        prods = db.query(Product).filter(Product.is_active == True).all()
        catalog_products = [
            {
                "id": p.id, "sku": p.sku, "barcode": p.barcode,
                "name": p.name, "brand": p.brand, "category": p.category, "image_url": p.image_url,
            }
            for p in prods
        ]
        shelves = db.query(Shelf).filter(Shelf.store_id == cam.store_id).all() if cam.store_id else []
        shelves_catalog = [
            {"id": s.id, "name": s.name, "code": s.code, "aisle": s.aisle, "section": s.section}
            for s in shelves
        ]

        analysis = analyze_shelf_image(
            frame_path,
            run_ocr=True,  # Uses identical OCR + YOLO + CLIP section pipeline as uploaded photos/videos
            expected_categories=expected_cats,
            catalog_products=catalog_products,
            shelves_catalog=shelves_catalog,
            camera_section=cam.section or "",
        )

        # Detect frame-to-frame shelf arrangement change against previous real inspection from this camera
        prev_insp = (
            db.query(ShelfInspection)
            .filter(
                ShelfInspection.source_type == "rtsp_cctv",
                ShelfInspection.store_id == (cam.store_id or 1),
                ShelfInspection.metadata_json.like(f'%"real_camera_id": {cam.id}%'),
            )
            .order_by(ShelfInspection.created_at.desc(), ShelfInspection.id.desc())
            .first()
        )
        arrangement_change_score = 0.0
        arrangement_diff_url = None
        if prev_insp and prev_insp.original_image_path:
            prev_abs = resolve_upload_path(prev_insp.original_image_path)
            if prev_abs and prev_abs.exists():
                try:
                    cmp_res = compare_shelf_images(
                        prev_abs,
                        frame_path,
                        before_count=prev_insp.total_detected,
                        after_count=analysis["total_detected"],
                        before_condition=prev_insp.condition_status,
                        after_condition=analysis["condition_status"],
                    )
                    arrangement_change_score = float(cmp_res.get("change_score", 0.0))
                    arrangement_diff_url = cmp_res.get("diff_image_url")
                except Exception:
                    arrangement_change_score = 0.0

        # Resolve structured location & detected category/brand cleanly (never inventing values)
        sec_info = analysis.get("section_info") or {}
        loc_info = analysis.get("location_info") or {}
        resolved_section = (
            sec_info.get("section") if sec_info.get("identified") else (cam.section or "")
        )
        resolved_aisle = loc_info.get("aisle") or cam.aisle or (cam.shelf.aisle if cam.shelf else "") or ""
        resolved_rack = loc_info.get("rack") or cam.rack or ""
        resolved_shelf_name = (cam.shelf.name if cam.shelf else "") or loc_info.get("shelf_label") or ""
        matched_cats = [d.get("category") for d in analysis["detections"] if d.get("product_id") and d.get("category")]
        matched_brands = [d.get("brand") for d in analysis["detections"] if d.get("product_id") and d.get("brand")]
        top_category = matched_cats[0] if matched_cats else (expected_cats[0] if expected_cats else "")
        top_brand = matched_brands[0] if matched_brands else ""

        # Save real ShelfInspection record (never mutates inventory quantities)
        insp = ShelfInspection(
            store_id=cam.store_id or 1,
            shelf_id=cam.shelf_id,
            source_type="rtsp_cctv",
            original_image_path=frame_url,
            annotated_image_path=analysis["annotated_image_url"],
            condition_status=analysis["condition_status"],
            total_detected=analysis["total_detected"],
            empty_spaces_count=analysis["empty_spaces_count"],
            partial_empty_count=analysis["partial_empty_count"],
            misplaced_count=analysis["misplaced_count"],
            coverage_ratio=analysis["coverage_ratio"],
            detection_engine=analysis["detection_engine"],
            ocr_engine=analysis["ocr_engine"],
            is_demo_data=False,
            summary=f"[REAL CCTV: {cam.name}] {analysis['summary']}",
            recommendations_json=json.dumps(analysis["recommendations"]),
            metadata_json=json.dumps({
                "real_camera_id": cam.id,
                "real_camera_name": cam.name,
                "issues": analysis.get("issues", []),
                "is_unorganized": analysis.get("is_unorganized", False),
                "organization_score": analysis.get("organization_score", 100.0),
                "matched_count": analysis.get("matched_count", 0),
                "needs_review_count": analysis.get("needs_review_count", 0),
                "ocr_status": analysis.get("ocr_status"),
            }),
            processing_time_ms=analysis["processing_time_ms"],
        )
        db.add(insp)
        db.flush()

        for det in analysis["detections"][:25]:
            x1, y1, x2, y2 = det["bbox"]
            db.add(DetectedProduct(
                inspection_id=insp.id,
                product_id=det.get("product_id"),
                detected_label=det["label"],
                detected_category=det["category"],
                detected_brand=det.get("brand"),
                confidence=det["confidence"],
                bbox_x1=x1, bbox_y1=y1, bbox_x2=x2, bbox_y2=y2,
                zone=det.get("zone", "Center"),
                is_misplaced=bool(det.get("is_misplaced", False)),
                is_verified=False,
                crop_image_path=det.get("crop_url"),
            ))

        cam.last_analysis_at = ts
        if cam.shelf_id:
            shelf = db.query(Shelf).filter(Shelf.id == cam.shelf_id).first()
            if shelf:
                shelf.condition_status = analysis["condition_status"]
                shelf.last_inspected_at = ts

        # Build candidate events filtered by confidence threshold & duplicate cooldown
        cooldown_cutoff = ts - timedelta(seconds=settings.RTSP_EVENT_COOLDOWN_SEC)
        threshold = float(cam.confidence_threshold or 0.55)
        candidates: list[dict[str, Any]] = []

        if analysis["empty_spaces_count"] > 0:
            conf = round(max(0.55, 1.0 - analysis["coverage_ratio"] * 0.4), 2)
            candidates.append({
                "issue_type": "empty_shelf",
                "severity": "critical" if analysis["empty_spaces_count"] >= 4 else "high",
                "confidence": conf,
                "title": f"Empty shelf gap(s) detected on {cam.name}",
                "description": f"{analysis['empty_spaces_count']} potential empty zone(s); coverage {int(analysis['coverage_ratio']*100)}%.",
                "recommended_action": "Inspect shelf and restock depleted facings.",
            })
        elif analysis["coverage_ratio"] < 0.72:
            candidates.append({
                "issue_type": "low_stock",
                "severity": "high",
                "confidence": round(max(0.55, 1.0 - analysis["coverage_ratio"] * 0.3), 2),
                "title": f"Possible low-stock condition on {cam.name}",
                "description": f"Visual shelf coverage fell to {int(analysis['coverage_ratio']*100)}%.",
                "recommended_action": "Verify stock levels in Inventory Management and queue restocking.",
            })

        if analysis["misplaced_count"] > 0:
            candidates.append({
                "issue_type": "misplaced",
                "severity": "medium",
                "confidence": 0.62,
                "title": f"Possible misplaced product(s) on {cam.name}",
                "description": f"{analysis['misplaced_count']} item(s) flagged against mapped shelf baseline.",
                "recommended_action": "Check flagged orange boxes and verify SKU placement.",
            })

        if analysis.get("is_unorganized"):
            candidates.append({
                "issue_type": "unorganized",
                "severity": "medium",
                "confidence": round(max(0.55, (100.0 - float(analysis.get("organization_score", 70.0))) / 100.0), 2),
                "title": f"Unorganized shelf detected on {cam.name}",
                "description": f"Shelf organization score: {analysis.get('organization_score', 0)}%.",
                "recommended_action": "Re-align and front-face products evenly.",
            })

        if arrangement_change_score >= float(settings.RTSP_ARRANGEMENT_CHANGE_THRESHOLD):
            candidates.append({
                "issue_type": "arrangement_change",
                "severity": "medium" if arrangement_change_score < 35.0 else "high",
                "confidence": round(min(0.95, max(0.55, arrangement_change_score / 50.0)), 2),
                "title": f"Shelf arrangement change detected on {cam.name}",
                "description": f"Visual layout shifted by {arrangement_change_score:.1f}% compared to the previous sampled frame.",
                "recommended_action": "Review the annotated diff frame for depleted facings, restocking, or disturbed products.",
                "annotated_override": arrangement_diff_url,
                "change_score": arrangement_change_score,
            })

        admins = db.query(User).filter(User.role == "admin", User.is_active == True).all()
        created_events: list[int] = []

        loc_summary_parts = [p for p in [
            f"Section: {resolved_section}" if resolved_section else "",
            f"Shelf: {resolved_shelf_name}" if resolved_shelf_name else "",
            f"Rack: {resolved_rack}" if resolved_rack else "",
            f"Aisle: {resolved_aisle}" if resolved_aisle else "",
            f"Category: {top_category}" if top_category else "",
            f"Brand: {top_brand}" if top_brand else "",
        ] if p]
        loc_suffix = f" ({' | '.join(loc_summary_parts)})" if loc_summary_parts else ""

        for cand in candidates:
            if cand["confidence"] < threshold and not force:
                continue
            fp = f"real:{cam.id}:{cand['issue_type']}:{cam.shelf_id or 0}"
            if not force:
                recent = (
                    db.query(RealCCTVEvent)
                    .filter(
                        RealCCTVEvent.camera_id == cam.id,
                        RealCCTVEvent.event_fingerprint == fp,
                        RealCCTVEvent.detected_at >= cooldown_cutoff,
                        RealCCTVEvent.status != "completed",
                    )
                    .first()
                )
                if recent:
                    continue

            full_desc = f"{cand['description']}{loc_suffix}"
            alert = Alert(
                store_id=cam.store_id,
                shelf_id=cam.shelf_id,
                inspection_id=insp.id,
                alert_type=cand["issue_type"],
                severity=cand["severity"],
                status="pending",
                title=f"[REAL CCTV] {cand['title']}",
                description=full_desc,
                is_demo_data=False,
            )
            db.add(alert)
            db.flush()

            rev = RealCCTVEvent(
                camera_id=cam.id,
                store_id=cam.store_id,
                shelf_id=cam.shelf_id,
                inspection_id=insp.id,
                alert_id=alert.id,
                issue_type=cand["issue_type"],
                severity=cand["severity"],
                confidence=cand["confidence"],
                section=resolved_section,
                rack=resolved_rack,
                aisle=resolved_aisle,
                product_category=top_category,
                brand=top_brand,
                arrangement_change_score=float(cand.get("change_score", 0.0)),
                status="pending",
                title=cand["title"],
                description=full_desc,
                recommended_action=cand["recommended_action"],
                frame_image_path=frame_url,
                annotated_image_path=cand.get("annotated_override") or analysis["annotated_image_url"],
                event_fingerprint=fp,
                is_demo_data=False,
                detected_at=ts,
            )
            db.add(rev)
            db.flush()
            created_events.append(rev.id)

            for admin in admins:
                create_notification_once(
                    db,
                    recipient_user_id=admin.id,
                    recipient_role="admin",
                    notification_type="real_cctv_issue",
                    camera_name=cam.name,
                    shelf_location=" • ".join(filter(None, [resolved_aisle, resolved_rack, resolved_shelf_name or cam.location])),
                    issue_type=cand["issue_type"],
                    severity=cand["severity"],
                    title=f"[REAL CCTV] {cand['title']}",
                    description=full_desc,
                    recommended_action=cand["recommended_action"],
                    link_path=f"/cctv-monitoring?tab=real&real_event={rev.id}",
                    dedup_key=f"real_cctv_issue:{rev.id}:u{admin.id}",
                    is_demo_data=False,
                )

        db.commit()
        return {
            "inspection_id": insp.id,
            "condition_status": analysis["condition_status"],
            "section": resolved_section,
            "arrangement_change_score": arrangement_change_score,
            "events_created": len(created_events),
            "event_ids": created_events,
            "annotated_image_url": analysis["annotated_image_url"],
        }
    except Exception as exc:
        db.rollback()
        return {"error": _scrub_error(str(exc))}
    finally:
        db.close()


class RealCameraWorker:
    """Daemon worker thread managing one RTSP stream cleanly with auto-reconnect."""

    def __init__(self, camera_id: int):
        self.camera_id = camera_id
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._latest_jpeg: bytes | None = None
        self._latest_frame_bgr = None
        self._last_frame_ts: float = 0.0
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name=f"rtsp-cam-{self.camera_id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)

    def get_latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._latest_jpeg

    def get_latest_frame_copy(self):
        with self._lock:
            return None if self._latest_frame_bgr is None else self._latest_frame_bgr.copy()

    def _update_db_status(self, status: str, error: str = "", frame_time: datetime | None = None, attempts: int | None = None) -> None:
        db = SessionLocal()
        try:
            cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == self.camera_id).first()
            if not cam:
                return
            cam.connection_status = status
            cam.last_error = _scrub_error(error)
            if frame_time is not None:
                cam.last_frame_at = frame_time
            if attempts is not None:
                cam.reconnect_attempts = attempts
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

    def _run(self) -> None:
        backoff = 3.0
        attempts = 0
        last_analysis_mono = 0.0

        while not self._stop_event.is_set():
            db = SessionLocal()
            try:
                cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == self.camera_id).first()
                if not cam or not cam.is_enabled:
                    break
                enc = cam.encrypted_credentials
                interval = max(5, int(cam.frame_interval_sec or settings.RTSP_DEFAULT_FRAME_INTERVAL_SEC))
            finally:
                db.close()

            try:
                creds = decrypt_json_payload(enc)
                auth_url = build_authenticated_rtsp_url(
                    creds.get("rtsp_url", ""),
                    creds.get("username", ""),
                    creds.get("password", ""),
                )
            except Exception as exc:
                self._update_db_status("error", f"Credential decryption error: {exc}", attempts=attempts)
                break

            self._update_db_status("connecting" if attempts == 0 else "reconnecting", "", attempts=attempts)
            cap = None
            try:
                cap = _open_rtsp_capture(auth_url)
                if not cap.isOpened():
                    attempts += 1
                    self._update_db_status("error", "Unable to open RTSP stream.", attempts=attempts)
                    self._stop_event.wait(min(60.0, backoff))
                    backoff = min(60.0, backoff * 1.8)
                    continue

                attempts = 0
                backoff = 3.0
                self._update_db_status("connected", "", attempts=0)

                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        attempts += 1
                        self._update_db_status("reconnecting", "Frame read failed; reconnecting...", attempts=attempts)
                        break

                    ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                    if ok_jpg:
                        with self._lock:
                            self._latest_jpeg = buf.tobytes()
                            self._latest_frame_bgr = frame
                            self._last_frame_ts = time.monotonic()

                    now_dt = datetime.now(timezone.utc)
                    now_mono = time.monotonic()
                    if now_mono - last_analysis_mono >= interval:
                        last_analysis_mono = now_mono
                        self._update_db_status("connected", "", frame_time=now_dt, attempts=0)
                        analyze_and_record_frame(self.camera_id, frame.copy())
                    else:
                        # Update frame heartbeat roughly every 5s without heavy DB churn
                        if int(now_mono) % 5 == 0:
                            self._update_db_status("connected", "", frame_time=now_dt, attempts=0)

                    # Keep CPU usage low while streaming (~5 fps preview ceiling)
                    self._stop_event.wait(0.2)
            except Exception as exc:
                attempts += 1
                self._update_db_status("error", f"Stream exception: {exc}", attempts=attempts)
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass

            if not self._stop_event.is_set():
                self._stop_event.wait(min(60.0, backoff))
                backoff = min(60.0, backoff * 1.8)

        self._update_db_status("disconnected", "", attempts=0)


class RealCCTVManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._workers: dict[int, RealCameraWorker] = {}

    def connect(self, camera_id: int) -> None:
        with self._lock:
            existing = self._workers.get(camera_id)
            if existing:
                existing.stop()
            worker = RealCameraWorker(camera_id)
            self._workers[camera_id] = worker
            worker.start()

    def disconnect(self, camera_id: int) -> None:
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker:
            worker.stop()
        db = SessionLocal()
        try:
            cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
            if cam:
                cam.connection_status = "disconnected"
                cam.reconnect_attempts = 0
                db.commit()
        finally:
            db.close()

    def get_snapshot(self, camera_id: int) -> bytes | None:
        with self._lock:
            w = self._workers.get(camera_id)
        return w.get_latest_jpeg() if w else None

    def get_frame_copy(self, camera_id: int):
        with self._lock:
            w = self._workers.get(camera_id)
        return w.get_latest_frame_copy() if w else None

    def is_running(self, camera_id: int) -> bool:
        with self._lock:
            w = self._workers.get(camera_id)
            return bool(w and w._thread and w._thread.is_alive())

    def stop_all(self) -> None:
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for w in workers:
            w.stop()


camera_manager = RealCCTVManager()
