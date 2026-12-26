from datetime import datetime, timezone
import json
import time
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session
from app.ai.detector import (
    analyze_shelf_image,
    extract_key_frame_from_video,
    extract_representative_frames_from_video,
    get_detector_status,
)
from app.ai.ocr_service import get_ocr_status
from app.ai.section_classifier import get_section_classifier_status
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import (
    Alert,
    DetectedProduct,
    Inventory,
    Product,
    RestockingTask,
    Shelf,
    ShelfInspection,
    ShelfProductMapping,
    Store,
    User,
)
from app.monitoring.metrics import get_cpu_time_seconds, record_image_analysis
from app.schemas.schemas import DetectionVerifyRequest
from app.utils.file_storage import save_upload_image, save_upload_video

router = APIRouter(prefix="/api/monitoring", tags=["Shelf Monitoring & Recognition"])


@router.get("/engines")
def engine_status(current_user: User = Depends(get_current_user)):
    return {
        "detector": get_detector_status(),
        "ocr": get_ocr_status(),
        "section_classifier": get_section_classifier_status(),
    }


def _save_inspection_result(
    db: Session,
    user: User,
    store_id: int,
    shelf_id: int | None,
    source_type: str,
    original_url: str,
    video_url: str | None,
    analysis: dict,
    extra_meta: dict | None = None,
) -> ShelfInspection:
    insp = ShelfInspection(
        store_id=store_id,
        shelf_id=shelf_id,
        user_id=user.id,
        source_type=source_type,
        original_image_path=original_url,
        annotated_image_path=analysis["annotated_image_url"],
        video_path=video_url,
        condition_status=analysis["condition_status"],
        total_detected=analysis["total_detected"],
        empty_spaces_count=analysis["empty_spaces_count"],
        partial_empty_count=analysis["partial_empty_count"],
        misplaced_count=analysis["misplaced_count"],
        coverage_ratio=analysis["coverage_ratio"],
        detection_engine=analysis["detection_engine"],
        ocr_engine=analysis["ocr_engine"],
        is_demo_data=False,
        summary=analysis["summary"],
        recommendations_json=json.dumps(analysis["recommendations"]),
        metadata_json=json.dumps({
            **(extra_meta or {}),
            "issues": analysis.get("issues", []),
            "is_unorganized": analysis.get("is_unorganized", False),
            "organization_score": analysis.get("organization_score", 100.0),
        }),
        processing_time_ms=analysis["processing_time_ms"],
    )
    db.add(insp)
    db.flush()

    for det in analysis["detections"]:
        x1, y1, x2, y2 = det["bbox"]
        db.add(DetectedProduct(
            inspection_id=insp.id,
            product_id=det.get("product_id"),
            detected_label=det["label"],
            detected_category=det["category"],
            detected_brand=det.get("brand"),
            ocr_text=det.get("ocr_text", ""),
            confidence=det["confidence"],
            bbox_x1=x1, bbox_y1=y1, bbox_x2=x2, bbox_y2=y2,
            zone=det.get("zone", "Center"),
            is_misplaced=bool(det.get("is_misplaced", False)),
            is_empty_region=False,
            is_verified=False,
            crop_image_path=det.get("crop_url"),
        ))

    if shelf_id:
        shelf = db.query(Shelf).filter(Shelf.id == shelf_id).first()
        if shelf:
            shelf.condition_status = analysis["condition_status"]
            shelf.last_inspected_at = datetime.now(timezone.utc)

    # Auto-create alert for Critical or Needs Attention empty shelf zones
    if analysis["condition_status"] == "Critical":
        shelf_obj = db.query(Shelf).filter(Shelf.id == shelf_id).first() if shelf_id else None
        db.add(Alert(
            store_id=store_id,
            shelf_id=shelf_id,
            inspection_id=insp.id,
            alert_type="empty_shelf",
            severity="critical",
            status="pending",
            title=f"Critical shelf gap detected on {shelf_obj.name if shelf_obj else 'Shelf'}",
            description=f"{analysis['empty_spaces_count']} potential empty zone(s) detected with {int(analysis['coverage_ratio'] * 100)}% coverage.",
        ))
    elif analysis["misplaced_count"] > 0:
        shelf_obj = db.query(Shelf).filter(Shelf.id == shelf_id).first() if shelf_id else None
        db.add(Alert(
            store_id=store_id,
            shelf_id=shelf_id,
            inspection_id=insp.id,
            alert_type="misplaced",
            severity="medium",
            status="pending",
            title=f"Potential misplaced items on {shelf_obj.name if shelf_obj else 'Shelf'}",
            description=f"{analysis['misplaced_count']} item(s) did not match expected shelf categories.",
        ))

    elif analysis.get("is_unorganized"):
        shelf_obj = db.query(Shelf).filter(Shelf.id == shelf_id).first() if shelf_id else None
        db.add(Alert(
            store_id=store_id,
            shelf_id=shelf_id,
            inspection_id=insp.id,
            alert_type="unorganized",
            severity="medium",
            status="pending",
            title=f"Unorganized shelf arrangement on {shelf_obj.name if shelf_obj else 'Shelf'}",
            description=f"Alignment score {analysis.get('organization_score', 0)}%. Organize and rearrange products.",
        ))

    db.commit()
    db.refresh(insp)
    return insp


def _load_catalog_context(db: Session, store_id: int) -> tuple[list[dict], list[dict], dict[int, dict]]:
    """Read-only snapshot of products, shelves, and inventory status for automatic matching."""
    prods = db.query(Product).filter(Product.is_active == True).all()
    catalog_products = [
        {
            "id": p.id,
            "sku": p.sku,
            "barcode": p.barcode,
            "name": p.name,
            "brand": p.brand,
            "category": p.category,
            "image_url": p.image_url,
        }
        for p in prods
    ]
    shelves = db.query(Shelf).filter(Shelf.store_id == store_id).all()
    shelves_catalog = [
        {"id": s.id, "name": s.name, "code": s.code, "aisle": s.aisle, "section": s.section}
        for s in shelves
    ]
    invs = db.query(Inventory).filter(Inventory.store_id == store_id).all()
    inv_by_prod = {
        i.product_id: {
            "inventory_id": i.id,
            "availability_status": i.availability_status,
            "registered_quantity": i.registered_quantity,
            "estimated_visible_quantity": i.estimated_visible_quantity,
            "min_stock_threshold": i.min_stock_threshold,
            "shelf_id": i.shelf_id,
            "shelf_name": i.shelf.name if i.shelf else None,
        }
        for i in invs
    }
    return catalog_products, shelves_catalog, inv_by_prod


def _serialize_inspection(insp: ShelfInspection, include_detections: bool = True, inv_by_prod: dict[int, dict] | None = None) -> dict:
    try:
        recs = json.loads(insp.recommendations_json or "[]")
    except Exception:
        recs = []
    try:
        meta = json.loads(insp.metadata_json or "{}")
    except Exception:
        meta = {}
    # Always compute summary match/review counts from persisted detections so summary == detail (even for older inspections)
    persisted_dets = insp.detections if include_detections else None
    if persisted_dets is not None and len(persisted_dets) > 0:
        computed_matched = sum(1 for d in persisted_dets if d.product_id is not None)
        computed_needs_review = sum(1 for d in persisted_dets if not d.is_verified and d.product_id is None)
    else:
        computed_matched = int(meta.get("matched_count", 0))
        raw_nr = int(meta.get("needs_review_count", 0))
        computed_needs_review = (
            max(0, int(insp.total_detected or 0) - computed_matched)
            if raw_nr == 0 and int(insp.total_detected or 0) > computed_matched
            else raw_nr
        )

    ocr_status_obj = meta.get("ocr_status")
    if not ocr_status_obj:
        eng = insp.ocr_engine or "unavailable"
        eng_lbl = {"easyocr": "EasyOCR", "tesseract": "Tesseract"}.get(eng, eng)
        has_txt = bool((meta.get("full_frame_ocr_text") or "").strip())
        if eng == "disabled":
            ocr_status_obj = {
                "installed_engine": get_ocr_status()["active_engine"],
                "enabled": False,
                "invoked": False,
                "engine_used": "disabled",
                "execution_status": "disabled_by_user",
                "text_hits": 0,
                "error": None,
                "label": "OCR disabled for this inspection",
            }
        elif eng == "unavailable":
            ocr_status_obj = {
                "installed_engine": "unavailable",
                "enabled": True,
                "invoked": False,
                "engine_used": "unavailable",
                "execution_status": "engine_unavailable",
                "text_hits": 0,
                "error": None,
                "label": "OCR engine unavailable",
            }
        elif has_txt:
            ocr_status_obj = {
                "installed_engine": eng,
                "enabled": True,
                "invoked": True,
                "engine_used": eng,
                "execution_status": "extracted_text",
                "text_hits": 1,
                "error": None,
                "label": f"{eng_lbl} — Extracted text",
            }
        else:
            ocr_status_obj = {
                "installed_engine": eng,
                "enabled": True,
                "invoked": True,
                "engine_used": eng,
                "execution_status": "no_readable_text",
                "text_hits": 0,
                "error": None,
                "label": f"{eng_lbl} — No readable text detected",
            }

    data = {
        "id": insp.id,
        "store_id": insp.store_id,
        "store_name": insp.store.name if insp.store else "",
        "shelf_id": insp.shelf_id,
        "shelf_name": insp.shelf.name if insp.shelf else "Unidentified Shelf",
        "shelf_code": insp.shelf.code if insp.shelf else "-",
        "source_type": insp.source_type,
        "original_image_path": insp.original_image_path,
        "annotated_image_path": insp.annotated_image_path,
        "video_path": insp.video_path,
        "condition_status": insp.condition_status,
        "total_detected": insp.total_detected,
        "matched_count": computed_matched,
        "needs_review_count": computed_needs_review,
        "empty_spaces_count": insp.empty_spaces_count,
        "partial_empty_count": insp.partial_empty_count,
        "misplaced_count": insp.misplaced_count,
        "coverage_ratio": insp.coverage_ratio,
        "detection_engine": insp.detection_engine,
        "ocr_engine": insp.ocr_engine,
        "ocr_status": ocr_status_obj,
        "ocr_status_label": ocr_status_obj.get("label", insp.ocr_engine),
        "is_demo_data": insp.is_demo_data,
        "summary": insp.summary,
        "recommendations": recs,
        "issues": meta.get("issues", []),
        "is_unorganized": meta.get("is_unorganized", False),
        "organization_score": meta.get("organization_score", 100.0),
        "auto_shelf": meta.get("auto_shelf"),
        "section_info": meta.get("section_info"),
        "location_info": meta.get("location_info"),
        "full_frame_ocr_text": meta.get("full_frame_ocr_text", ""),
        "matched_inventory": meta.get("matched_inventory", []),
        "metadata": meta,
        "processing_time_ms": insp.processing_time_ms,
        "created_at": insp.created_at.isoformat(),
    }
    if include_detections:
        data["detections"] = [
            {
                "id": d.id,
                "product_id": d.product_id,
                "product_name": d.product.name if d.product else None,
                "product_sku": d.product.sku if d.product else None,
                "detected_label": d.detected_label,
                "detected_category": d.detected_category,
                "detected_brand": d.detected_brand,
                "ocr_text": d.ocr_text,
                "confidence": d.confidence,
                "bbox": [d.bbox_x1, d.bbox_y1, d.bbox_x2, d.bbox_y2],
                "zone": d.zone,
                "is_misplaced": d.is_misplaced,
                "is_damaged": d.is_damaged,
                "is_verified": d.is_verified,
                "needs_review": (not d.is_verified and d.product_id is None),
                "inventory_status": (inv_by_prod or {}).get(d.product_id) if d.product_id else None,
                "crop_image_path": d.crop_image_path,
                "created_at": d.created_at.isoformat(),
            }
            for d in insp.detections
        ]
    return data


@router.post("/analyze-image", status_code=status.HTTP_201_CREATED)
async def analyze_image(
    file: UploadFile = File(...),
    store_id: int = Form(default=1),
    shelf_id: int | None = Form(default=None),
    source_type: str = Form(default="image"),
    run_ocr: bool = Form(default=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not db.query(Store).filter(Store.id == store_id).first():
        raise HTTPException(status_code=404, detail="Store not found.")
    expected_cats: list[str] = []
    if shelf_id:
        shelf_obj = db.query(Shelf).filter(Shelf.id == shelf_id).first()
        if not shelf_obj or shelf_obj.store_id != store_id:
            raise HTTPException(status_code=400, detail="Selected shelf does not belong to the selected store.")
        maps = db.query(ShelfProductMapping).filter(ShelfProductMapping.shelf_id == shelf_id).all()
        expected_cats = list({m.product.category for m in maps if m.product and m.product.category})

    catalog_products, shelves_catalog, inv_by_prod = _load_catalog_context(db, store_id)
    dest_path, orig_url = await save_upload_image(file, subdir="originals")
    _src = source_type if source_type in ("image", "webcam") else "image"
    _t0 = time.perf_counter()
    _c0 = get_cpu_time_seconds()
    try:
        analysis = analyze_shelf_image(
            dest_path,
            run_ocr=run_ocr,
            expected_categories=expected_cats,
            catalog_products=catalog_products,
            shelves_catalog=shelves_catalog,
        )
        record_image_analysis(_src, time.perf_counter() - _t0, get_cpu_time_seconds() - _c0, success=True)
    except Exception as exc:
        record_image_analysis(_src, time.perf_counter() - _t0, get_cpu_time_seconds() - _c0, success=False)
        raise HTTPException(status_code=400, detail=f"Image analysis failed: {exc}")

    # Auto-assign shelf ONLY if OCR reliably matched a shelf label and caller did not specify one
    resolved_shelf_id = shelf_id
    auto_shelf = analysis.get("auto_shelf") or {}
    if not resolved_shelf_id and auto_shelf.get("identified") and auto_shelf.get("shelf_id"):
        resolved_shelf_id = auto_shelf["shelf_id"]

    matched_inv = []
    seen_pids: set[int] = set()
    for d in analysis["detections"]:
        pid = d.get("product_id")
        if pid and pid not in seen_pids and pid in inv_by_prod:
            seen_pids.add(pid)
            matched_inv.append({
                "product_id": pid,
                "product_name": d.get("label"),
                "product_sku": d.get("product_sku"),
                "confidence": d.get("confidence"),
                "match_method": d.get("match_method"),
                **inv_by_prod[pid],
            })

    insp = _save_inspection_result(
        db=db,
        user=current_user,
        store_id=store_id,
        shelf_id=resolved_shelf_id,
        source_type=source_type if source_type in ("image", "webcam") else "image",
        original_url=orig_url,
        video_url=None,
        analysis=analysis,
        extra_meta={
            "expected_categories": expected_cats,
            "matched_count": analysis.get("matched_count", 0),
            "needs_review_count": analysis.get("needs_review_count", 0),
            "auto_shelf": auto_shelf,
            "section_info": analysis.get("section_info"),
            "location_info": analysis.get("location_info"),
            "ocr_status": analysis.get("ocr_status"),
            "full_frame_ocr_text": analysis.get("full_frame_ocr_text", ""),
            "matched_inventory": matched_inv,
        },
    )
    return _serialize_inspection(insp, inv_by_prod=inv_by_prod)


@router.post("/analyze-video", status_code=status.HTTP_201_CREATED)
async def analyze_video(
    file: UploadFile = File(...),
    store_id: int = Form(default=1),
    shelf_id: int | None = Form(default=None),
    run_ocr: bool = Form(default=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not db.query(Store).filter(Store.id == store_id).first():
        raise HTTPException(status_code=404, detail="Store not found.")
    video_path, video_url = await save_upload_video(file)
    _vt0 = time.perf_counter()
    _vc0 = get_cpu_time_seconds()
    try:
        vf = extract_representative_frames_from_video(video_path, max_samples=8, keep_top=3)
        expected_cats: list[str] = []
        if shelf_id:
            shelf_obj = db.query(Shelf).filter(Shelf.id == shelf_id).first()
            if not shelf_obj or shelf_obj.store_id != store_id:
                raise HTTPException(status_code=400, detail="Selected shelf does not belong to the selected store.")
            maps = db.query(ShelfProductMapping).filter(ShelfProductMapping.shelf_id == shelf_id).all()
            expected_cats = list({m.product.category for m in maps if m.product and m.product.category})

        catalog_products, shelves_catalog, inv_by_prod = _load_catalog_context(db, store_id)
        analysis = analyze_shelf_image(
            vf["keyframe_path"],
            run_ocr=run_ocr,
            expected_categories=expected_cats,
            catalog_products=catalog_products,
            shelves_catalog=shelves_catalog,
        )
        record_image_analysis("video", time.perf_counter() - _vt0, get_cpu_time_seconds() - _vc0, success=True)
    except HTTPException:
        raise
    except Exception as exc:
        record_image_analysis("video", time.perf_counter() - _vt0, get_cpu_time_seconds() - _vc0, success=False)
        raise HTTPException(status_code=400, detail=f"Video analysis failed: {exc}")

    # Analyze secondary sampled frames lightly (no duplicate DB alert spam) for video summary
    frame_summaries = [
        {
            "index": vf["frames"][0]["index"],
            "timestamp_sec": vf["frames"][0]["timestamp_sec"],
            "sharpness_score": vf["frames"][0]["sharpness_score"],
            "image_url": vf["frames"][0]["url"],
            "annotated_url": analysis["annotated_image_url"],
            "total_detected": analysis["total_detected"],
            "empty_spaces_count": analysis["empty_spaces_count"],
            "condition_status": analysis["condition_status"],
            "is_primary": True,
        }
    ]
    for extra in vf["frames"][1:]:
        try:
            sub = analyze_shelf_image(
                extra["path"],
                run_ocr=False,
                expected_categories=expected_cats,
                output_stem_suffix=f"_vf{extra['index']}",
            )
            frame_summaries.append({
                "index": extra["index"],
                "timestamp_sec": extra["timestamp_sec"],
                "sharpness_score": extra["sharpness_score"],
                "image_url": extra["url"],
                "annotated_url": sub["annotated_image_url"],
                "total_detected": sub["total_detected"],
                "empty_spaces_count": sub["empty_spaces_count"],
                "condition_status": sub["condition_status"],
                "is_primary": False,
            })
        except Exception:
            continue

    resolved_shelf_id = shelf_id
    auto_shelf = analysis.get("auto_shelf") or {}
    if not resolved_shelf_id and auto_shelf.get("identified") and auto_shelf.get("shelf_id"):
        resolved_shelf_id = auto_shelf["shelf_id"]

    matched_inv = []
    seen_pids: set[int] = set()
    for d in analysis["detections"]:
        pid = d.get("product_id")
        if pid and pid not in seen_pids and pid in inv_by_prod:
            seen_pids.add(pid)
            matched_inv.append({
                "product_id": pid,
                "product_name": d.get("label"),
                "product_sku": d.get("product_sku"),
                "confidence": d.get("confidence"),
                "match_method": d.get("match_method"),
                **inv_by_prod[pid],
            })

    insp = _save_inspection_result(
        db=db,
        user=current_user,
        store_id=store_id,
        shelf_id=resolved_shelf_id,
        source_type="video",
        original_url=vf["keyframe_url"],
        video_url=video_url,
        analysis=analysis,
        extra_meta={
            "video": {
                "total_frames": vf["total_frames"],
                "sampled_frames": vf["sampled_frames"],
                "selected_frames": vf["selected_frames"],
                "fps": vf["fps"],
                "duration_sec": vf["duration_sec"],
                "sharpness_score": vf["sharpness_score"],
                "frame_summaries": frame_summaries,
            },
            "matched_count": analysis.get("matched_count", 0),
            "needs_review_count": analysis.get("needs_review_count", 0),
            "auto_shelf": auto_shelf,
            "section_info": analysis.get("section_info"),
            "location_info": analysis.get("location_info"),
            "ocr_status": analysis.get("ocr_status"),
            "full_frame_ocr_text": analysis.get("full_frame_ocr_text", ""),
            "matched_inventory": matched_inv,
        },
    )
    return _serialize_inspection(insp, inv_by_prod=inv_by_prod)


@router.get("/inspections")
def list_inspections(
    store_id: int | None = Query(default=None),
    shelf_id: int | None = Query(default=None),
    limit: int = Query(default=30, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(ShelfInspection)
    if store_id:
        q = q.filter(ShelfInspection.store_id == store_id)
    if shelf_id:
        q = q.filter(ShelfInspection.shelf_id == shelf_id)
    rows = q.order_by(ShelfInspection.created_at.desc()).limit(limit).all()
    return [_serialize_inspection(r, include_detections=False) for r in rows]


@router.get("/inspections/{inspection_id}")
def get_inspection(inspection_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    insp = db.query(ShelfInspection).filter(ShelfInspection.id == inspection_id).first()
    if not insp:
        raise HTTPException(status_code=404, detail="Inspection not found.")
    _, _, inv_by_prod = _load_catalog_context(db, insp.store_id)
    return _serialize_inspection(insp, include_detections=True, inv_by_prod=inv_by_prod)


@router.get("/detections")
def list_detections(
    verified: bool | None = Query(default=None),
    limit: int = Query(default=80, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(DetectedProduct).join(ShelfInspection)
    if verified is not None:
        q = q.filter(DetectedProduct.is_verified == verified)
    rows = q.order_by(DetectedProduct.created_at.desc()).limit(limit).all()
    return [
        {
            "id": d.id,
            "inspection_id": d.inspection_id,
            "shelf_name": d.inspection.shelf.name if d.inspection and d.inspection.shelf else "General Shelf",
            "is_demo_data": d.inspection.is_demo_data if d.inspection else False,
            "product_id": d.product_id,
            "product_name": d.product.name if d.product else None,
            "product_sku": d.product.sku if d.product else None,
            "detected_label": d.detected_label,
            "detected_category": d.detected_category,
            "detected_brand": d.detected_brand,
            "ocr_text": d.ocr_text,
            "confidence": d.confidence,
            "zone": d.zone,
            "is_misplaced": d.is_misplaced,
            "is_damaged": d.is_damaged,
            "is_verified": d.is_verified,
            "needs_review": (not d.is_verified and d.product_id is None),
            "crop_image_path": d.crop_image_path or (d.inspection.annotated_image_path if d.inspection else None),
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.put("/detections/{detection_id}/verify")
def verify_detection(
    detection_id: int,
    payload: DetectionVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    det = db.query(DetectedProduct).filter(DetectedProduct.id == detection_id).first()
    if not det:
        raise HTTPException(status_code=404, detail="Detection not found.")
    if payload.product_id is not None:
        prod = db.query(Product).filter(Product.id == payload.product_id).first()
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found.")
        det.product_id = prod.id
        det.detected_label = payload.detected_label or prod.name
        det.detected_category = payload.detected_category or prod.category
        det.detected_brand = payload.detected_brand or prod.brand
    else:
        if payload.detected_label is not None:
            det.detected_label = payload.detected_label
        if payload.detected_category is not None:
            det.detected_category = payload.detected_category
        if payload.detected_brand is not None:
            det.detected_brand = payload.detected_brand
    if payload.is_misplaced is not None:
        det.is_misplaced = payload.is_misplaced
    if payload.is_damaged is not None:
        det.is_damaged = payload.is_damaged
    det.is_verified = payload.is_verified
    det.verified_by_id = current_user.id
    db.commit()
    return {"id": det.id, "is_verified": det.is_verified, "detected_label": det.detected_label}
