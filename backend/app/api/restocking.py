from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import Inventory, RestockingTask, User
from app.schemas.schemas import TaskStatusUpdate

router = APIRouter(prefix="/api/restocking", tags=["Restocking"])


@router.get("")
def list_restocking(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(RestockingTask)
    if status_filter and status_filter != "all":
        q = q.filter(RestockingTask.status == status_filter)
    if priority and priority != "all":
        q = q.filter(RestockingTask.priority == priority)
    rows = q.order_by(RestockingTask.created_at.desc()).all()
    order = {"High": 0, "Medium": 1, "Low": 2}
    rows.sort(key=lambda r: (r.status == "completed", order.get(r.priority, 3)))
    return [
        {
            "id": r.id,
            "store_id": r.store_id,
            "store_name": r.store.name if r.store else "",
            "shelf_id": r.shelf_id,
            "shelf_name": r.shelf.name if r.shelf else "Unassigned",
            "product_id": r.product_id,
            "product_name": r.product.name if r.product else f"#{r.product_id}",
            "product_sku": r.product.sku if r.product else "",
            "assigned_to_id": r.assigned_to_id,
            "assigned_to_name": r.assigned_to.full_name if r.assigned_to else None,
            "current_visible_qty": r.current_visible_qty,
            "registered_qty": r.registered_qty,
            "min_threshold": r.min_threshold,
            "suggested_qty": r.suggested_qty,
            "priority": r.priority,
            "reason": r.reason,
            "status": r.status,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/generate")
def generate_recommendations(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    invs = db.query(Inventory).filter(Inventory.availability_status.in_(["Low Stock", "Out of Stock"])).all()
    created = 0
    for inv in invs:
        existing = db.query(RestockingTask).filter(
            RestockingTask.store_id == inv.store_id,
            RestockingTask.product_id == inv.product_id,
            RestockingTask.status != "completed",
        ).first()
        if existing:
            continue
        suggested = max(inv.min_stock_threshold, inv.min_stock_threshold * 2 - inv.estimated_visible_quantity)
        prio = "High" if (inv.estimated_visible_quantity == 0 or inv.availability_status == "Out of Stock") else "Medium"
        db.add(RestockingTask(
            store_id=inv.store_id,
            shelf_id=inv.shelf_id,
            product_id=inv.product_id,
            current_visible_qty=inv.estimated_visible_quantity,
            registered_qty=inv.registered_quantity,
            min_threshold=inv.min_stock_threshold,
            suggested_qty=suggested,
            priority=prio,
            reason=f"Visible qty (~{inv.estimated_visible_quantity}) below threshold ({inv.min_stock_threshold}).",
            status="pending",
        ))
        created += 1
    db.commit()
    return {"created": created}


@router.put("/{task_id}")
def update_restocking(
    task_id: int,
    payload: TaskStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = db.query(RestockingTask).filter(RestockingTask.id == task_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Restocking task not found.")
    r.status = payload.status
    if payload.assigned_to_id is not None:
        r.assigned_to_id = payload.assigned_to_id
    if payload.status == "completed":
        r.completed_at = datetime.now(timezone.utc)
        inv = db.query(Inventory).filter(
            Inventory.store_id == r.store_id,
            Inventory.product_id == r.product_id,
        ).first()
        if inv:
            inv.estimated_visible_quantity = inv.estimated_visible_quantity + r.suggested_qty
            inv.availability_status = "In Stock" if inv.estimated_visible_quantity >= inv.min_stock_threshold else "Low Stock"
    db.commit()
    return {"id": r.id, "status": r.status}
