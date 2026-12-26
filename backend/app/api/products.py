from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.ai.barcode_service import scan_codes_from_image
from app.api.deps import get_current_user, require_admin
from app.database.session import get_db
from app.models.models import Inventory, Product, Store, User
from app.schemas.schemas import ProductCreate, ProductOut, ProductUpdate
from app.utils.file_storage import save_upload_image

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=list[ProductOut])
def list_products(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Product).filter(Product.is_active == True)
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(or_(Product.name.ilike(s), Product.sku.ilike(s), Product.brand.ilike(s), Product.barcode.ilike(s)))
    if category and category != "all":
        q = q.filter(Product.category == category)
    return [ProductOut.model_validate(p) for p in q.order_by(Product.name.asc()).all()]


@router.get("/categories")
def list_categories(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.query(Product.category).filter(Product.is_active == True).distinct().all()
    return sorted(r[0] for r in rows if r[0])


@router.get("/lookup-barcode/{code}")
def lookup_barcode(code: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    c = code.strip()
    prod = db.query(Product).filter(or_(Product.barcode == c, Product.sku == c)).first()
    if not prod:
        return {"found": False, "code": c, "product": None}
    invs = db.query(Inventory).filter(Inventory.product_id == prod.id).all()
    return {
        "found": True,
        "code": c,
        "product": ProductOut.model_validate(prod),
        "inventory": [
            {
                "store_name": i.store.name if i.store else "",
                "shelf_name": i.shelf.name if i.shelf else "",
                "registered_quantity": i.registered_quantity,
                "estimated_visible_quantity": i.estimated_visible_quantity,
                "availability_status": i.availability_status,
            }
            for i in invs
        ],
    }


@router.post("/scan-barcode")
async def scan_barcode_image(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dest, url = await save_upload_image(file, subdir="originals")
    result = scan_codes_from_image(str(dest))
    matches = []
    for item in result.get("codes", []):
        val = item["value"]
        prod = db.query(Product).filter(or_(Product.barcode == val, Product.sku == val)).first()
        matches.append({
            **item,
            "product": ProductOut.model_validate(prod).model_dump() if prod else None,
        })
    return {
        "image_url": url,
        "engine": result["engine"],
        "codes": matches,
        "note": result["note"],
    }


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    sku = payload.sku.strip().upper()
    if db.query(Product).filter(Product.sku == sku).first():
        raise HTTPException(status_code=400, detail=f"SKU '{sku}' already exists.")
    prod = Product(
        sku=sku,
        barcode=payload.barcode.strip() if payload.barcode else None,
        name=payload.name.strip(),
        brand=payload.brand.strip(),
        category=payload.category.strip(),
        description=payload.description.strip(),
        price=payload.price,
        unit=payload.unit.strip() or "unit",
        image_url=payload.image_url,
        min_stock_threshold=payload.min_stock_threshold,
    )
    db.add(prod)
    db.flush()

    store_id = payload.store_id
    if not store_id:
        first_store = db.query(Store).first()
        store_id = first_store.id if first_store else None
    if store_id:
        st = "Out of Stock" if payload.initial_quantity == 0 else (
            "Low Stock" if payload.initial_quantity < payload.min_stock_threshold else "In Stock"
        )
        db.add(Inventory(
            store_id=store_id,
            shelf_id=payload.shelf_id,
            product_id=prod.id,
            registered_quantity=payload.initial_quantity,
            estimated_visible_quantity=payload.initial_quantity,
            min_stock_threshold=payload.min_stock_threshold,
            availability_status=st,
        ))

    db.commit()
    db.refresh(prod)
    return ProductOut.model_validate(prod)


@router.put("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(prod, k, v)
    db.commit()
    db.refresh(prod)
    return ProductOut.model_validate(prod)


@router.post("/{product_id}/reference-image", response_model=ProductOut)
async def upload_product_reference_image(
    product_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Upload a reference product photograph used for visual similarity matching."""
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    _, url = await save_upload_image(file, subdir="references")
    prod.image_url = url
    db.commit()
    db.refresh(prod)
    return ProductOut.model_validate(prod)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    prod.is_active = False
    db.commit()
