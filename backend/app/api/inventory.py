from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import Alert, Inventory, InventoryTransaction, Product, RestockingTask, User
from app.schemas.schemas import InventoryAdjustRequest

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


def _compute_status(visible_qty: int, registered_qty: int, threshold: int) -> str:
    effective = visible_qty if visible_qty > 0 else registered_qty
    if visible_qty == 0 and registered_qty == 0:
        return "Out of Stock"
    if visible_qty == 0 or effective < threshold:
        return "Low Stock"
    return "In Stock"


@router.get("")
def list_inventory(
    store_id: int | None = Query(default=None),
    shelf_id: int | None = Query(default=None),
    category: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Inventory).join(Product, Inventory.product_id == Product.id).filter(Product.is_active == True)
    if store_id:
        q = q.filter(Inventory.store_id == store_id)
    if shelf_id:
        q = q.filter(Inventory.shelf_id == shelf_id)
    if category and category != "all":
        q = q.filter(Product.category == category)
    if status_filter and status_filter != "all":
        q = q.filter(Inventory.availability_status == status_filter)
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(Product.name.ilike(s) | Product.sku.ilike(s) | Product.brand.ilike(s))

    rows = q.order_by(Inventory.availability_status.desc(), Product.name.asc()).all()
    return [
        {
            "id": i.id,
            "store_id": i.store_id,
            "store_name": i.store.name if i.store else "",
            "shelf_id": i.shelf_id,
            "shelf_name": i.shelf.name if i.shelf else "Unassigned",
            "shelf_code": i.shelf.code if i.shelf else "-",
            "product_id": i.product_id,
            "product_name": i.product.name,
            "sku": i.product.sku,
            "barcode": i.product.barcode,
            "brand": i.product.brand,
            "category": i.product.category,
            "price": i.product.price,
            "unit": i.product.unit,
            "image_url": i.product.image_url,
            "registered_quantity": i.registered_quantity,
            "estimated_visible_quantity": i.estimated_visible_quantity,
            "min_stock_threshold": i.min_stock_threshold,
            "availability_status": i.availability_status,
            "last_verified_at": i.last_verified_at.isoformat() if i.last_verified_at else None,
            "updated_at": i.updated_at.isoformat(),
        }
        for i in rows
    ]


@router.post("/{inventory_id}/adjust")
def adjust_inventory(
    inventory_id: int,
    payload: InventoryAdjustRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    inv = db.query(Inventory).filter(Inventory.id == inventory_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Inventory record not found.")

    prev_qty = inv.registered_quantity
    new_qty = max(0, prev_qty + payload.quantity_change)
    inv.registered_quantity = new_qty

    if payload.update_visible_qty is not None:
        inv.estimated_visible_quantity = payload.update_visible_qty
    elif payload.transaction_type == "restock" and payload.quantity_change > 0:
        inv.estimated_visible_quantity = inv.estimated_visible_quantity + payload.quantity_change

    if payload.min_stock_threshold is not None:
        inv.min_stock_threshold = payload.min_stock_threshold

    inv.availability_status = _compute_status(
        inv.estimated_visible_quantity, inv.registered_quantity, inv.min_stock_threshold
    )
    inv.last_verified_at = datetime.now(timezone.utc)

    txn = InventoryTransaction(
        product_id=inv.product_id,
        store_id=inv.store_id,
        shelf_id=inv.shelf_id,
        user_id=current_user.id,
        transaction_type=payload.transaction_type,
        quantity_change=new_qty - prev_qty,
        previous_quantity=prev_qty,
        new_quantity=new_qty,
        notes=payload.notes,
    )
    db.add(txn)

    # Auto-create alert & restocking task if low/out of stock
    if inv.availability_status in ("Low Stock", "Out of Stock"):
        prod_name = inv.product.name if inv.product else f"#{inv.product_id}"
        existing_alert = db.query(Alert).filter(
            Alert.product_id == inv.product_id,
            Alert.store_id == inv.store_id,
            Alert.alert_type == "low_stock",
            Alert.status != "resolved",
        ).first()
        if not existing_alert:
            alert = Alert(
                store_id=inv.store_id,
                shelf_id=inv.shelf_id,
                product_id=inv.product_id,
                alert_type="low_stock",
                severity="critical" if inv.availability_status == "Out of Stock" else "high",
                status="pending",
                title=f"{inv.availability_status}: {prod_name}",
                description=f"Registered: {inv.registered_quantity}, Visible Est: {inv.estimated_visible_quantity}, Threshold: {inv.min_stock_threshold}.",
            )
            db.add(alert)
            db.flush()
            db.add(RestockingTask(
                store_id=inv.store_id,
                shelf_id=inv.shelf_id,
                product_id=inv.product_id,
                alert_id=alert.id,
                current_visible_qty=inv.estimated_visible_quantity,
                registered_qty=inv.registered_quantity,
                min_threshold=inv.min_stock_threshold,
                suggested_qty=max(inv.min_stock_threshold, inv.min_stock_threshold * 2 - inv.estimated_visible_quantity),
                priority="High" if inv.availability_status == "Out of Stock" else "Medium",
                reason="Triggered by stock adjustment below configured minimum threshold.",
                status="pending",
            ))

    db.commit()
    return {
        "id": inv.id,
        "previous_quantity": prev_qty,
        "registered_quantity": inv.registered_quantity,
        "estimated_visible_quantity": inv.estimated_visible_quantity,
        "availability_status": inv.availability_status,
    }


@router.get("/transactions")
def list_transactions(
    product_id: int | None = None,
    store_id: int | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(InventoryTransaction)
    if product_id:
        q = q.filter(InventoryTransaction.product_id == product_id)
    if store_id:
        q = q.filter(InventoryTransaction.store_id == store_id)
    rows = q.order_by(InventoryTransaction.created_at.desc()).limit(limit).all()
    return [
        {
            "id": t.id,
            "product_name": t.product.name if t.product else "",
            "sku": t.product.sku if t.product else "",
            "user_name": t.user.full_name if t.user else "System",
            "transaction_type": t.transaction_type,
            "quantity_change": t.quantity_change,
            "previous_quantity": t.previous_quantity,
            "new_quantity": t.new_quantity,
            "notes": t.notes,
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]
