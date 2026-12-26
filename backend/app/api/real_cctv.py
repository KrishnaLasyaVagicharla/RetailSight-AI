"""Real RTSP IP Camera API (strictly separated from simulated demo CCTV).

Security guarantees:
- Camera credentials are encrypted at rest via `credential_vault`.
- API responses NEVER include plaintext passwords or encrypted blobs.
- Camera configuration, test, connect, disconnect, and task assignment are Admin-only.
- Employees see only authorized store cameras and events assigned to them.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.api.notifications import create_notification_once, notify_admins_for_task_completion
from app.database.session import get_db
from app.models.models import EmployeeTask, RealCCTVCamera, RealCCTVEvent, Shelf, Store, User
from app.schemas.schemas import (
    RealCCTVAssignRequest,
    RealCCTVCameraCreate,
    RealCCTVCameraUpdate,
    RealCCTVEventStatusUpdate,
)
from app.services.real_cctv_service import (
    analyze_and_record_frame,
    camera_manager,
    test_rtsp_connection,
)
from app.ai.detector import get_detector_status
from app.ai.ocr_service import get_ocr_status
from app.ai.section_classifier import get_section_classifier_status
from app.utils.credential_vault import (
    decrypt_json_payload,
    encrypt_json_payload,
    get_vault_backend,
    mask_rtsp_url,
    validate_rtsp_url,
)

router = APIRouter(prefix="/api/real-cctv", tags=["Real CCTV Integration (RTSP)"])


def _serialize_real_camera(cam: RealCCTVCamera) -> dict[str, Any]:
    return {
        "id": cam.id,
        "name": cam.name,
        "location": cam.location,
        "rtsp_url": cam.rtsp_url_sanitized,  # Always masked — credentials never returned
        "has_credentials": bool(cam.has_credentials),
        "store_id": cam.store_id,
        "store_name": cam.store.name if cam.store else None,
        "shelf_id": cam.shelf_id,
        "shelf_name": cam.shelf.name if cam.shelf else None,
        "section": cam.section or "",
        "rack": cam.rack or "",
        "aisle": cam.aisle or "",
        "frame_interval_sec": cam.frame_interval_sec,
        "confidence_threshold": cam.confidence_threshold,
        "is_enabled": bool(cam.is_enabled),
        "connection_status": cam.connection_status,
        "worker_running": camera_manager.is_running(cam.id),
        "last_frame_at": cam.last_frame_at.isoformat() if cam.last_frame_at else None,
        "last_analysis_at": cam.last_analysis_at.isoformat() if cam.last_analysis_at else None,
        "last_error": cam.last_error or "",
        "reconnect_attempts": cam.reconnect_attempts,
        "is_demo_data": False,
        "created_at": cam.created_at.isoformat(),
    }


def _serialize_real_event(ev: RealCCTVEvent) -> dict[str, Any]:
    effective_status = ev.assigned_task.status if ev.assigned_task else ev.status
    return {
        "id": ev.id,
        "camera_id": ev.camera_id,
        "camera_name": ev.camera.name if ev.camera else "RTSP Camera",
        "camera_location": ev.camera.location if ev.camera else "",
        "store_id": ev.store_id,
        "shelf_id": ev.shelf_id,
        "shelf_name": ev.shelf.name if ev.shelf else None,
        "inspection_id": ev.inspection_id,
        "alert_id": ev.alert_id,
        "assigned_to_id": ev.assigned_to_id,
        "assigned_to_name": ev.assigned_to.full_name if ev.assigned_to else None,
        "assigned_task_id": ev.assigned_task_id,
        "issue_type": ev.issue_type,
        "severity": ev.severity,
        "confidence": ev.confidence,
        "section": ev.section or "",
        "rack": ev.rack or "",
        "aisle": ev.aisle or "",
        "product_category": ev.product_category or "",
        "brand": ev.brand or "",
        "arrangement_change_score": float(ev.arrangement_change_score or 0.0),
        "status": effective_status,
        "title": ev.title,
        "description": ev.description,
        "recommended_action": ev.recommended_action,
        "resolution_note": ev.resolution_note or "",
        "frame_image_path": ev.frame_image_path,
        "annotated_image_path": ev.annotated_image_path,
        "is_demo_data": False,
        "detected_at": ev.detected_at.isoformat(),
        "resolved_at": ev.resolved_at.isoformat() if ev.resolved_at else None,
    }


def _scoped_cameras(db: Session, user: User):
    q = db.query(RealCCTVCamera)
    if user.role == "employee" and user.store_id:
        q = q.filter((RealCCTVCamera.store_id == user.store_id) | (RealCCTVCamera.store_id == None))
    return q.order_by(RealCCTVCamera.created_at.desc())


def _scoped_events(db: Session, user: User):
    q = db.query(RealCCTVEvent)
    if user.role == "employee":
        q = q.filter(RealCCTVEvent.assigned_to_id == user.id)
    return q.order_by(RealCCTVEvent.detected_at.desc())


@router.get("/status")
def get_real_cctv_system_status(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    cams = _scoped_cameras(db, current_user).all()
    return {
        "credential_vault_backend": get_vault_backend(),
        "detector": get_detector_status(),
        "ocr": get_ocr_status(),
        "section_classifier": get_section_classifier_status(),
        "total_real_cameras": len(cams),
        "connected_cameras": sum(1 for c in cams if c.connection_status == "connected"),
    }


@router.get("/cameras")
def list_real_cameras(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [_serialize_real_camera(c) for c in _scoped_cameras(db, current_user).all()]


@router.post("/cameras", status_code=status.HTTP_201_CREATED)
def create_real_camera(
    payload: RealCCTVCameraCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    try:
        validated_url = validate_rtsp_url(payload.rtsp_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if payload.store_id and not db.query(Store).filter(Store.id == payload.store_id).first():
        raise HTTPException(status_code=404, detail="Store not found.")
    if payload.shelf_id:
        sh = db.query(Shelf).filter(Shelf.id == payload.shelf_id).first()
        if not sh:
            raise HTTPException(status_code=404, detail="Shelf not found.")
        if payload.store_id and sh.store_id != payload.store_id:
            raise HTTPException(status_code=400, detail="Selected shelf does not belong to the selected store.")

    username = (payload.username or "").strip()
    password = payload.password or ""
    sanitized = mask_rtsp_url(validated_url)
    encrypted = encrypt_json_payload({"rtsp_url": validated_url, "username": username, "password": password})

    cam = RealCCTVCamera(
        name=payload.name.strip(),
        location=payload.location.strip(),
        rtsp_url_sanitized=sanitized,
        encrypted_credentials=encrypted,
        has_credentials=bool(username or password),
        store_id=payload.store_id,
        shelf_id=payload.shelf_id,
        section=(payload.section or "").strip(),
        rack=(payload.rack or "").strip(),
        aisle=(payload.aisle or "").strip(),
        frame_interval_sec=payload.frame_interval_sec,
        confidence_threshold=payload.confidence_threshold,
        is_enabled=True,
        connection_status="disconnected",
        is_demo_data=False,
        created_by_id=admin.id,
    )
    db.add(cam)
    db.commit()
    db.refresh(cam)
    return _serialize_real_camera(cam)


@router.put("/cameras/{camera_id}")
def update_real_camera(
    camera_id: int,
    payload: RealCCTVCameraUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")

    try:
        creds = decrypt_json_payload(cam.encrypted_credentials)
    except Exception:
        creds = {"rtsp_url": cam.rtsp_url_sanitized, "username": "", "password": ""}

    if payload.name is not None:
        cam.name = payload.name.strip()
    if payload.location is not None:
        cam.location = payload.location.strip()
    if payload.rtsp_url is not None:
        try:
            validated_url = validate_rtsp_url(payload.rtsp_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        creds["rtsp_url"] = validated_url
        cam.rtsp_url_sanitized = mask_rtsp_url(validated_url)

    if payload.clear_credentials:
        creds["username"] = ""
        creds["password"] = ""
    else:
        if payload.username is not None and payload.username.strip():
            creds["username"] = payload.username.strip()
        if payload.password is not None and payload.password != "":
            creds["password"] = payload.password

    cam.encrypted_credentials = encrypt_json_payload(creds)
    cam.has_credentials = bool(creds.get("username") or creds.get("password"))

    if payload.store_id is not None:
        cam.store_id = payload.store_id
    if payload.shelf_id is not None:
        cam.shelf_id = payload.shelf_id
    if payload.section is not None:
        cam.section = payload.section.strip()
    if payload.rack is not None:
        cam.rack = payload.rack.strip()
    if payload.aisle is not None:
        cam.aisle = payload.aisle.strip()
    if payload.frame_interval_sec is not None:
        cam.frame_interval_sec = payload.frame_interval_sec
    if payload.confidence_threshold is not None:
        cam.confidence_threshold = payload.confidence_threshold
    if payload.is_enabled is not None:
        cam.is_enabled = payload.is_enabled
        if not cam.is_enabled:
            camera_manager.disconnect(cam.id)

    db.commit()
    db.refresh(cam)
    return _serialize_real_camera(cam)


@router.delete("/cameras/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_real_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    camera_manager.disconnect(camera_id)
    db.delete(cam)
    db.commit()


@router.post("/cameras/{camera_id}/test-connection")
def test_camera_endpoint(
    camera_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    result = test_rtsp_connection(cam.encrypted_credentials)
    cam.last_error = "" if result.get("ok") else result.get("error", "Connection test failed.")
    if result.get("ok"):
        cam.last_frame_at = datetime.now(timezone.utc)
    db.commit()
    return result


@router.post("/cameras/{camera_id}/connect")
def connect_camera_endpoint(
    camera_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    cam.is_enabled = True
    cam.connection_status = "connecting"
    cam.last_error = ""
    db.commit()
    camera_manager.connect(camera_id)
    db.refresh(cam)
    return _serialize_real_camera(cam)


@router.post("/cameras/{camera_id}/disconnect")
def disconnect_camera_endpoint(
    camera_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    camera_manager.disconnect(camera_id)
    db.refresh(cam)
    return _serialize_real_camera(cam)


@router.post("/cameras/{camera_id}/analyze-now")
def analyze_camera_now(
    camera_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cam = db.query(RealCCTVCamera).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    frame = camera_manager.get_frame_copy(camera_id)
    if frame is None:
        raise HTTPException(
            status_code=409,
            detail="No live frame available yet. Connect the camera and verify RTSP connectivity first.",
        )
    return analyze_and_record_frame(camera_id, frame, force=True)


@router.get("/cameras/{camera_id}/health")
def get_camera_health(
    camera_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cam = _scoped_cameras(db, current_user).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    return {
        "id": cam.id,
        "name": cam.name,
        "connection_status": cam.connection_status,
        "worker_running": camera_manager.is_running(cam.id),
        "last_frame_at": cam.last_frame_at.isoformat() if cam.last_frame_at else None,
        "last_analysis_at": cam.last_analysis_at.isoformat() if cam.last_analysis_at else None,
        "last_error": cam.last_error or "",
        "reconnect_attempts": cam.reconnect_attempts,
    }


@router.get("/cameras/{camera_id}/snapshot")
def get_camera_snapshot(
    camera_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cam = _scoped_cameras(db, current_user).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    jpg = camera_manager.get_snapshot(camera_id)
    if not jpg:
        raise HTTPException(status_code=404, detail="No live frame available from this camera.")
    return Response(content=jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/cameras/{camera_id}/stream")
async def stream_camera_mjpeg(
    camera_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Browser-compatible MJPEG stream proxied from the backend RTSP worker."""
    cam = _scoped_cameras(db, current_user).filter(RealCCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")

    async def gen():
        for _ in range(300):  # ~60s bounded stream chunk; frontend auto-refreshes or reconnects
            jpg = camera_manager.get_snapshot(camera_id)
            if jpg:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                )
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@router.get("/events")
def list_real_events(
    camera_id: int | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _scoped_events(db, current_user)
    if camera_id:
        q = q.filter(RealCCTVEvent.camera_id == camera_id)
    return [_serialize_real_event(e) for e in q.limit(limit).all()]


@router.post("/events/{event_id}/assign")
def assign_real_event(
    event_id: int,
    payload: RealCCTVAssignRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    ev = db.query(RealCCTVEvent).filter(RealCCTVEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Real CCTV event not found.")
    assignee = db.query(User).filter(User.id == payload.assigned_to_id, User.is_active == True).first()
    if not assignee:
        raise HTTPException(status_code=404, detail="Assigned employee not found.")

    cam_name = ev.camera.name if ev.camera else "RTSP Camera"
    cam_loc = ev.camera.location if ev.camera else "Store Shelf"
    priority = payload.priority or ("High" if ev.severity in ("critical", "high") else "Medium")
    desc = f"[REAL CCTV • {cam_name} • {cam_loc}] {ev.recommended_action or ev.description}"
    if payload.notes and payload.notes.strip():
        desc = f"{desc} | Admin note: {payload.notes.strip()}"

    if ev.assigned_task_id and ev.assigned_task:
        task = ev.assigned_task
        task.assigned_to_id = assignee.id
        task.priority = priority
        task.description = desc
    else:
        task = EmployeeTask(
            store_id=ev.store_id,
            shelf_id=ev.shelf_id,
            alert_id=ev.alert_id,
            assigned_to_id=assignee.id,
            created_by_id=admin.id,
            title=f"[REAL CCTV] {ev.title}"[:200],
            description=desc,
            priority=priority,
            status="pending" if ev.status == "completed" else ev.status,
        )
        db.add(task)
        db.flush()
        ev.assigned_task_id = task.id

    ev.assigned_to_id = assignee.id
    create_notification_once(
        db,
        recipient_user_id=assignee.id,
        recipient_role=assignee.role,
        notification_type="real_cctv_assigned",
        task_id=task.id,
        camera_name=cam_name,
        shelf_location=cam_loc,
        issue_type=ev.issue_type,
        severity=ev.severity,
        title=f"Assigned: [REAL CCTV] {ev.title}",
        description=desc,
        recommended_action=ev.recommended_action or "",
        link_path=f"/cctv-monitoring?tab=real&real_event={ev.id}",
        dedup_key=f"real_cctv_assigned:{ev.id}:u{assignee.id}:t{task.id}",
        is_demo_data=False,
    )
    db.commit()
    db.refresh(ev)
    return _serialize_real_event(ev)


@router.put("/events/{event_id}/status")
def update_real_event_status(
    event_id: int,
    payload: RealCCTVEventStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ev = db.query(RealCCTVEvent).filter(RealCCTVEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Real CCTV event not found.")
    if current_user.role != "admin" and ev.assigned_to_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only update real CCTV events assigned to you.")

    prev_status = ev.assigned_task.status if ev.assigned_task else ev.status
    ev.status = payload.status
    if payload.resolution_note is not None:
        ev.resolution_note = payload.resolution_note.strip()
    ev.resolved_at = datetime.now(timezone.utc) if payload.status == "completed" else None

    if ev.assigned_task:
        ev.assigned_task.status = payload.status
        ev.assigned_task.completed_at = ev.resolved_at
        if payload.resolution_note and payload.resolution_note.strip():
            note_text = f"[Resolution Note]: {payload.resolution_note.strip()}"
            if note_text not in (ev.assigned_task.description or ""):
                ev.assigned_task.description = ((ev.assigned_task.description or "").strip() + f"\n{note_text}").strip()

    if payload.status == "completed" and prev_status != "completed":
        notify_admins_for_task_completion(
            db,
            completed_by=current_user,
            task=ev.assigned_task,
            resolution_note=payload.resolution_note or "",
        )

    db.commit()
    db.refresh(ev)
    return _serialize_real_event(ev)
