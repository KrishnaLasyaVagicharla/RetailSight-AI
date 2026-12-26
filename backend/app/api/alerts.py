from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import Alert, EmployeeTask, User
from app.schemas.schemas import AlertStatusUpdate, ManualDamageReport

router = APIRouter(prefix="/api/alerts", tags=["Alerts"])


@router.get("")
def list_alerts(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    alert_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Alert)
    if status_filter and status_filter != "all":
        q = q.filter(Alert.status == status_filter)
    if severity and severity != "all":
        q = q.filter(Alert.severity == severity)
    if alert_type and alert_type != "all":
        q = q.filter(Alert.alert_type == alert_type)
    rows = q.order_by(Alert.created_at.desc()).limit(100).all()
    return [
        {
            "id": a.id,
            "store_id": a.store_id,
            "store_name": a.store.name if a.store else None,
            "shelf_id": a.shelf_id,
            "shelf_name": a.shelf.name if a.shelf else None,
            "product_id": a.product_id,
            "product_name": a.product.name if a.product else None,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "status": a.status,
            "title": a.title,
            "description": a.description,
            "is_demo_data": a.is_demo_data,
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.put("/{alert_id}")
def update_alert_status(
    alert_id: int,
    payload: AlertStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = db.query(Alert).filter(Alert.id == alert_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found.")
    a.status = payload.status
    if payload.status == "resolved":
        a.resolved_by_id = current_user.id
        a.resolved_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": a.id, "status": a.status}


@router.post("/report-damage", status_code=status.HTTP_201_CREATED)
def report_damaged_packaging(
    payload: ManualDamageReport,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    alert = Alert(
        store_id=payload.store_id,
        shelf_id=payload.shelf_id,
        product_id=payload.product_id,
        alert_type="damaged",
        severity=payload.severity,
        status="pending",
        title=f"[Manual Damage Report] {payload.title}",
        description=payload.description or "Reported manually by store personnel (no dedicated damage CV model configured).",
    )
    db.add(alert)
    db.flush()
    db.add(EmployeeTask(
        store_id=payload.store_id,
        shelf_id=payload.shelf_id,
        alert_id=alert.id,
        created_by_id=current_user.id,
        title=f"Inspect damaged packaging: {payload.title}",
        description=payload.description,
        priority="High" if payload.severity in ("critical", "high") else "Medium",
        status="pending",
    ))
    db.commit()
    return {"id": alert.id, "status": "created"}
