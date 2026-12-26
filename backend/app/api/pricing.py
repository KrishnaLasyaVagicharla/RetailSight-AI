from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session
from app.ai.ocr_service import compare_label_to_product, extract_text_from_image
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import Alert, PriceVerificationRecord, Product, User
from app.schemas.schemas import PriceRecordCreate, PriceVerifyUpdate
from app.utils.file_storage import save_upload_image

router = APIRouter(prefix="/api/pricing", tags=["Price Verification"])


@router.get("")
def list_price_records(
    mismatch_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(PriceVerificationRecord)
    if mismatch_only:
        q = q.filter(PriceVerificationRecord.is_mismatch == True)
    rows = q.order_by(PriceVerificationRecord.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "store_id": p.store_id,
            "store_name": p.store.name if p.store else "",
            "shelf_id": p.shelf_id,
            "shelf_name": p.shelf.name if p.shelf else "Unassigned",
            "product_id": p.product_id,
            "product_name": p.product.name if p.product else "",
            "product_sku": p.product.sku if p.product else "",
            "registered_price": p.registered_price,
            "extracted_price": p.extracted_price,
            "price_difference": round(p.price_difference, 2),
            "is_mismatch": p.is_mismatch,
            "ocr_extracted_text": p.ocr_extracted_text,
            "verification_status": p.verification_status,
            "notes": p.notes,
            "is_demo_data": p.is_demo_data,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.post("/ocr-scan")
async def ocr_scan_price_tag(
    file: UploadFile = File(...),
    product_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dest, url = await save_upload_image(file, subdir="originals")
    res = extract_text_from_image(dest)
    label_check = None
    if product_id:
        prod = db.query(Product).filter(Product.id == product_id).first()
        if prod:
            label_check = compare_label_to_product(res["full_text"], prod.name, prod.brand)
    return {
        "image_url": url,
        "ocr_engine": res["engine"],
        "available": res["available"],
        "full_text": res["full_text"],
        "prices": res["prices"],
        "label_comparison": label_check,
        "message": res.get("message"),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_price_record(payload: PriceRecordCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    prod = db.query(Product).filter(Product.id == payload.product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    diff = round(payload.extracted_price - prod.price, 2)
    is_mismatch = abs(diff) >= 0.5
    rec = PriceVerificationRecord(
        store_id=payload.store_id,
        shelf_id=payload.shelf_id,
        product_id=payload.product_id,
        registered_price=prod.price,
        extracted_price=payload.extracted_price,
        price_difference=diff,
        is_mismatch=is_mismatch,
        ocr_extracted_text=payload.ocr_extracted_text,
        notes=payload.notes,
    )
    db.add(rec)
    if is_mismatch:
        db.add(Alert(
            store_id=payload.store_id,
            shelf_id=payload.shelf_id,
            product_id=payload.product_id,
            alert_type="price_mismatch",
            severity="medium",
            status="pending",
            title=f"Price mismatch: {prod.name}",
            description=f"Catalog ₹{prod.price:.2f} vs shelf tag ₹{payload.extracted_price:.2f} (diff {diff:+.2f}).",
        ))
    db.commit()
    db.refresh(rec)
    return {"id": rec.id, "is_mismatch": is_mismatch, "price_difference": diff}


@router.put("/{record_id}")
def verify_price_record(record_id: int, payload: PriceVerifyUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rec = db.query(PriceVerificationRecord).filter(PriceVerificationRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Price record not found.")
    rec.verification_status = payload.verification_status
    if payload.extracted_price is not None:
        rec.extracted_price = payload.extracted_price
        rec.price_difference = round(payload.extracted_price - rec.registered_price, 2)
        rec.is_mismatch = abs(rec.price_difference) >= 0.5
    if payload.update_catalog_price and rec.product:
        rec.product.price = rec.extracted_price
        rec.registered_price = rec.extracted_price
        rec.price_difference = 0.0
        rec.is_mismatch = False
    if payload.notes is not None:
        rec.notes = payload.notes
    rec.verified_by_id = current_user.id
    db.commit()
    return {"id": rec.id, "verification_status": rec.verification_status, "is_mismatch": rec.is_mismatch}
