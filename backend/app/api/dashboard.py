from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_admin
from app.database.session import get_db
from app.models.models import (
    Alert,
    EmployeeTask,
    InventoryTransaction,
    RestockingTask,
    ShelfInspection,
    User,
)
from app.services.activity_service import get_live_user_activity
from app.services.analytics_service import compute_analytics_bundle, compute_dashboard_summary
from app.ai.detector import get_detector_status
from app.ai.ocr_service import get_ocr_status
from app.ai.vlm_service import get_ai_status

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard(
    store_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    effective_store = store_id or (current_user.store_id if current_user.role == "employee" else None)
    summary = compute_dashboard_summary(db, effective_store)
    analytics = compute_analytics_bundle(db, effective_store, days=7)

    insp_q = db.query(ShelfInspection)
    if effective_store:
        insp_q = insp_q.filter(ShelfInspection.store_id == effective_store)
    recent_inspections = [
        {
            "id": i.id,
            "shelf_id": i.shelf_id,
            "shelf_name": i.shelf.name if i.shelf else "Unassigned",
            "store_name": i.store.name if i.store else "",
            "condition_status": i.condition_status,
            "total_detected": i.total_detected,
            "empty_spaces_count": i.empty_spaces_count,
            "detection_engine": i.detection_engine,
            "is_demo_data": i.is_demo_data,
            "annotated_image_path": i.annotated_image_path,
            "created_at": i.created_at.isoformat(),
        }
        for i in insp_q.order_by(ShelfInspection.created_at.desc()).limit(6).all()
    ]

    alert_q = db.query(Alert).filter(Alert.status != "resolved")
    if effective_store:
        alert_q = alert_q.filter(Alert.store_id == effective_store)
    recent_alerts = [
        {
            "id": a.id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "status": a.status,
            "title": a.title,
            "shelf_name": a.shelf.name if a.shelf else None,
            "is_demo_data": a.is_demo_data,
            "created_at": a.created_at.isoformat(),
        }
        for a in alert_q.order_by(Alert.created_at.desc()).limit(6).all()
    ]

    rt_q = db.query(RestockingTask).filter(RestockingTask.status != "completed")
    if effective_store:
        rt_q = rt_q.filter(RestockingTask.store_id == effective_store)
    top_restocking = [
        {
            "id": r.id,
            "product_name": r.product.name if r.product else f"#{r.product_id}",
            "shelf_name": r.shelf.name if r.shelf else "",
            "current_visible_qty": r.current_visible_qty,
            "suggested_qty": r.suggested_qty,
            "priority": r.priority,
            "status": r.status,
        }
        for r in rt_q.order_by(RestockingTask.created_at.desc()).limit(6).all()
    ]

    txn_q = db.query(InventoryTransaction)
    if effective_store:
        txn_q = txn_q.filter(InventoryTransaction.store_id == effective_store)
    recent_activities = [
        {
            "id": t.id,
            "user_name": t.user.full_name if t.user else "System",
            "product_name": t.product.name if t.product else "",
            "transaction_type": t.transaction_type,
            "quantity_change": t.quantity_change,
            "notes": t.notes,
            "created_at": t.created_at.isoformat(),
        }
        for t in txn_q.order_by(InventoryTransaction.created_at.desc()).limit(8).all()
    ]

    return {
        "summary": summary,
        "daily_detection_trend": analytics["daily_detection_trend"],
        "condition_distribution": analytics["condition_distribution"],
        "category_availability": analytics["category_availability"],
        "recent_inspections": recent_inspections,
        "recent_alerts": recent_alerts,
        "top_restocking": top_restocking,
        "recent_activities": recent_activities,
        "ai_engines": {
            "detector": get_detector_status(),
            "ocr": get_ocr_status(),
            "vlm": get_ai_status(),
        },
        "live_user_activity": get_live_user_activity(db) if current_user.role == "admin" else None,
    }


@router.get("/user-activity")
def get_admin_user_activity(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return get_live_user_activity(db)
