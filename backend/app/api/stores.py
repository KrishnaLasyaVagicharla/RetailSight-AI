from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_admin
from app.database.session import get_db
from app.models.models import Product, Shelf, ShelfProductMapping, Store, User
from app.schemas.schemas import (
    ShelfCreate,
    ShelfMappingCreate,
    ShelfOut,
    ShelfUpdate,
    StoreCreate,
    StoreOut,
    StoreUpdate,
)
from app.utils.file_storage import save_upload_image

router = APIRouter(prefix="/api/stores", tags=["Stores & Shelves"])


@router.get("", response_model=list[StoreOut])
def list_stores(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    stores = db.query(Store).order_by(Store.created_at.desc()).all()
    out = []
    for st in stores:
        item = StoreOut.model_validate(st)
        item.shelf_count = db.query(Shelf).filter(Shelf.store_id == st.id).count()
        item.employee_count = db.query(User).filter(User.store_id == st.id).count()
        out.append(item)
    return out


@router.post("", response_model=StoreOut, status_code=status.HTTP_201_CREATED)
def create_store(payload: StoreCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if db.query(Store).filter(Store.code == payload.code.strip().upper()).first():
        raise HTTPException(status_code=400, detail="Store code already exists.")
    st = Store(
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        address=payload.address,
        city=payload.city,
        manager_name=payload.manager_name,
    )
    db.add(st)
    db.commit()
    db.refresh(st)
    return StoreOut.model_validate(st)


@router.put("/{store_id}", response_model=StoreOut)
def update_store(store_id: int, payload: StoreUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    st = db.query(Store).filter(Store.id == store_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Store not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(st, k, v)
    db.commit()
    db.refresh(st)
    res = StoreOut.model_validate(st)
    res.shelf_count = db.query(Shelf).filter(Shelf.store_id == st.id).count()
    res.employee_count = db.query(User).filter(User.store_id == st.id).count()
    return res


@router.delete("/{store_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_store(store_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    st = db.query(Store).filter(Store.id == store_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Store not found.")
    db.delete(st)
    db.commit()


# Shelves
@router.get("/shelves", response_model=list[ShelfOut])
def list_shelves(store_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    q = db.query(Shelf)
    if store_id:
        q = q.filter(Shelf.store_id == store_id)
    return [ShelfOut.model_validate(s) for s in q.order_by(Shelf.store_id, Shelf.code).all()]


@router.post("/shelves", response_model=ShelfOut, status_code=status.HTTP_201_CREATED)
def create_shelf(payload: ShelfCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if not db.query(Store).filter(Store.id == payload.store_id).first():
        raise HTTPException(status_code=404, detail="Store not found.")
    code = payload.code.strip().upper()
    if db.query(Shelf).filter(Shelf.store_id == payload.store_id, Shelf.code == code).first():
        raise HTTPException(status_code=400, detail="Shelf code already exists in this store.")
    sh = Shelf(
        store_id=payload.store_id,
        name=payload.name.strip(),
        code=code,
        aisle=payload.aisle,
        section=payload.section,
        capacity=payload.capacity,
    )
    db.add(sh)
    db.commit()
    db.refresh(sh)
    return ShelfOut.model_validate(sh)


@router.put("/shelves/{shelf_id}", response_model=ShelfOut)
def update_shelf(shelf_id: int, payload: ShelfUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    sh = db.query(Shelf).filter(Shelf.id == shelf_id).first()
    if not sh:
        raise HTTPException(status_code=404, detail="Shelf not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(sh, k, v)
    db.commit()
    db.refresh(sh)
    return ShelfOut.model_validate(sh)


@router.post("/shelves/{shelf_id}/reference-image", response_model=ShelfOut)
async def upload_shelf_reference(
    shelf_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sh = db.query(Shelf).filter(Shelf.id == shelf_id).first()
    if not sh:
        raise HTTPException(status_code=404, detail="Shelf not found.")
    _, url = await save_upload_image(file, subdir="references")
    sh.reference_image_path = url
    db.commit()
    db.refresh(sh)
    return ShelfOut.model_validate(sh)


@router.delete("/shelves/{shelf_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_shelf(shelf_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    sh = db.query(Shelf).filter(Shelf.id == shelf_id).first()
    if not sh:
        raise HTTPException(status_code=404, detail="Shelf not found.")
    db.delete(sh)
    db.commit()


# Shelf-Product Mappings
@router.get("/shelves/{shelf_id}/mappings")
def list_shelf_mappings(shelf_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    maps = db.query(ShelfProductMapping).filter(ShelfProductMapping.shelf_id == shelf_id).all()
    return [
        {
            "id": m.id,
            "shelf_id": m.shelf_id,
            "product_id": m.product_id,
            "product_name": m.product.name if m.product else "",
            "product_sku": m.product.sku if m.product else "",
            "product_category": m.product.category if m.product else "",
            "expected_quantity": m.expected_quantity,
            "position_zone": m.position_zone,
        }
        for m in maps
    ]


@router.post("/mappings", status_code=status.HTTP_201_CREATED)
def upsert_shelf_mapping(payload: ShelfMappingCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if not db.query(Shelf).filter(Shelf.id == payload.shelf_id).first():
        raise HTTPException(status_code=404, detail="Shelf not found.")
    if not db.query(Product).filter(Product.id == payload.product_id).first():
        raise HTTPException(status_code=404, detail="Product not found.")
    existing = db.query(ShelfProductMapping).filter(
        ShelfProductMapping.shelf_id == payload.shelf_id,
        ShelfProductMapping.product_id == payload.product_id,
    ).first()
    if existing:
        existing.expected_quantity = payload.expected_quantity
        existing.position_zone = payload.position_zone
        db.commit()
        db.refresh(existing)
        return {"id": existing.id, "updated": True}
    m = ShelfProductMapping(**payload.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    return {"id": m.id, "created": True}


@router.delete("/mappings/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_shelf_mapping(mapping_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    m = db.query(ShelfProductMapping).filter(ShelfProductMapping.id == mapping_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Mapping not found.")
    db.delete(m)
    db.commit()
