import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.ai.shelf_analyzer import compare_shelf_images
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import ShelfComparison, ShelfInspection, User
from app.schemas.schemas import ComparisonCreateRequest
from app.utils.file_storage import resolve_upload_path

router = APIRouter(prefix="/api/comparisons", tags=["Shelf Comparison"])


@router.get("")
def list_comparisons(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.query(ShelfComparison).order_by(ShelfComparison.created_at.desc()).limit(30).all()
    out = []
    for c in rows:
        try:
            changes = json.loads(c.changes_json or "[]")
        except Exception:
            changes = []
        out.append({
            "id": c.id,
            "shelf_id": c.shelf_id,
            "shelf_name": c.shelf.name if c.shelf else "Shelf",
            "before_inspection_id": c.before_inspection_id,
            "after_inspection_id": c.after_inspection_id,
            "before_image_path": c.before_inspection.original_image_path if c.before_inspection else None,
            "after_image_path": c.after_inspection.original_image_path if c.after_inspection else None,
            "before_count": c.before_inspection.total_detected if c.before_inspection else 0,
            "after_count": c.after_inspection.total_detected if c.after_inspection else 0,
            "before_date": c.before_inspection.created_at.isoformat() if c.before_inspection else None,
            "after_date": c.after_inspection.created_at.isoformat() if c.after_inspection else None,
            "diff_image_path": c.diff_image_path,
            "count_delta": c.count_delta,
            "change_score": c.change_score,
            "condition_change": c.condition_change,
            "changes": changes,
            "ai_summary": c.ai_summary,
            "created_at": c.created_at.isoformat(),
        })
    return out


@router.post("", status_code=status.HTTP_201_CREATED)
def create_comparison(
    payload: ComparisonCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.before_inspection_id == payload.after_inspection_id:
        raise HTTPException(status_code=400, detail="Please select two different inspections to compare.")
    b = db.query(ShelfInspection).filter(ShelfInspection.id == payload.before_inspection_id).first()
    a = db.query(ShelfInspection).filter(ShelfInspection.id == payload.after_inspection_id).first()
    if not b or not a:
        raise HTTPException(status_code=404, detail="One or both inspections were not found.")

    bp = resolve_upload_path(b.original_image_path)
    ap = resolve_upload_path(a.original_image_path)
    if not bp or not ap:
        raise HTTPException(status_code=400, detail="Image files for one or both inspections are missing.")

    res = compare_shelf_images(
        bp, ap,
        before_count=b.total_detected,
        after_count=a.total_detected,
        before_condition=b.condition_status,
        after_condition=a.condition_status,
    )
    comp = ShelfComparison(
        shelf_id=payload.shelf_id or a.shelf_id or b.shelf_id,
        user_id=current_user.id,
        before_inspection_id=b.id,
        after_inspection_id=a.id,
        diff_image_path=res["diff_image_url"],
        count_delta=res["count_delta"],
        change_score=res["change_score"],
        condition_change=res["condition_change"],
        changes_json=json.dumps(res["changes"]),
        ai_summary=res["ai_summary"],
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return {
        "id": comp.id,
        "before_image_path": b.original_image_path,
        "after_image_path": a.original_image_path,
        "before_count": b.total_detected,
        "after_count": a.total_detected,
        "diff_image_path": comp.diff_image_path,
        "count_delta": comp.count_delta,
        "change_score": comp.change_score,
        "condition_change": comp.condition_change,
        "changes": res["changes"],
        "ai_summary": comp.ai_summary,
        "created_at": comp.created_at.isoformat(),
    }
