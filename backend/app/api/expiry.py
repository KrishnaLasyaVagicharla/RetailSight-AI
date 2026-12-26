from datetime import date
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session
from app.ai.ocr_service import extract_text_from_image
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import Alert, ExpiryRecord, Product, User
from app.schemas.schemas import ExpiryCreate, ExpiryVerifyUpdate
from app.utils.file_storage import save_upload_image

router = APIRouter(prefix="/api/expiry", tags=["Expiry Monitoring"])


@router.get("")
def list_expiry_records(
    status_filter: str | None = Query(default=None, alias="expiry_status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    today = date.today()
    rows = db.query(ExpiryRecord).order_by(ExpiryRecord.expiry_date.asc()).all()
    out = []
    for e in rows:
        days_left = (e.expiry_date - today).days
        exp_state = "expired" if days_left < 0 else ("near_expiry" if days_left <= 30 else "safe")
        if status_filter and status_filter != "all" and exp_state != status_filter:
            continue
        out.append({
            "id": e.id,
            "store_id": e.store_id,
            "store_name": e.store.name if e.store else "",
            "shelf_id": e.shelf_id,
            "shelf_name": e.shelf.name if e.shelf else "Unassigned",
            "product_id": e.product_id,
            "product_name": e.product.name if e.product else "",
            "product_sku": e.product.sku if e.product else "",
            "batch_code": e.batch_code,
            "manufacturing_date": e.manufacturing_date.isoformat() if e.manufacturing_date else None,
            "expiry_date": e.expiry_date.isoformat(),
            "days_remaining": days_left,
            "expiry_status": exp_state,
            "ocr_extracted_text": e.ocr_extracted_text,
            "verification_status": e.verification_status,
            "notes": e.notes,
            "is_demo_data": e.is_demo_data,
        })
    return out


@router.post("/ocr-scan")
async def ocr_scan_expiry(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    dest, url = await save_upload_image(file, subdir="originals")
    res = extract_text_from_image(dest)
    return {
        "image_url": url,
        "ocr_engine": res["engine"],
        "available": res["available"],
        "full_text": res["full_text"],
        "dates": res["dates"],
        "message": res.get("message"),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_expiry_record(payload: ExpiryCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    prod = db.query(Product).filter(Product.id == payload.product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    rec = ExpiryRecord(**payload.model_dump())
    db.add(rec)
    days_left = (payload.expiry_date - date.today()).days
    if days_left <= 30:
        db.add(Alert(
            store_id=payload.store_id,
            shelf_id=payload.shelf_id,
            product_id=payload.product_id,
            alert_type="expiry",
            severity="critical" if days_left < 0 else "high",
            status="pending",
            title=f"{'Expired' if days_left < 0 else 'Near expiry'}: {prod.name}",
            description=f"Batch {payload.batch_code or 'N/A'} expires on {payload.expiry_date.isoformat()} ({days_left} days).",
        ))
    db.commit()
    db.refresh(rec)
    return {"id": rec.id}


@router.put("/{record_id}")
def verify_expiry_record(record_id: int, payload: ExpiryVerifyUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rec = db.query(ExpiryRecord).filter(ExpiryRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Expiry record not found.")
    rec.verification_status = payload.verification_status
    if payload.expiry_date:
        rec.expiry_date = payload.expiry_date
    if payload.manufacturing_date:
        rec.manufacturing_date = payload.manufacturing_date
    if payload.notes is not None:
        rec.notes = payload.notes
    rec.verified_by_id = current_user.id
    db.commit()
    return {"id": rec.id, "verification_status": rec.verification_status}
