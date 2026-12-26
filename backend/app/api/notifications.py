"""Persistent per-user in-app notifications for CCTV monitoring & task workflows.

All notifications are in-app only (no external email/SMS/push services).
Duplicate notifications are prevented via unique `dedup_key` values.
RBAC is enforced strictly on every endpoint: users can only read and mark
notifications addressed to their own `recipient_user_id`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.models import CCTVEvent, EmployeeTask, Notification, User

router = APIRouter(prefix="/api/notifications", tags=["In-App Notifications"])

ISSUE_DISPLAY_LABELS = {
    "low_stock": "Low Stock Detected",
    "empty_shelf": "Empty Shelf Detected",
    "misplaced": "Misplaced Products Detected",
    "unorganized": "Unorganized Shelf Detected",
    "normal": "Normal Shelf Condition",
}


def _serialize_notification(n: Notification) -> dict[str, Any]:
    return {
        "id": n.id,
        "recipient_user_id": n.recipient_user_id,
        "recipient_role": n.recipient_role,
        "notification_type": n.notification_type,
        "cctv_event_id": n.cctv_event_id,
        "task_id": n.task_id,
        "camera_name": n.camera_name or "",
        "shelf_location": n.shelf_location or "",
        "issue_type": n.issue_type or "",
        "issue_label": ISSUE_DISPLAY_LABELS.get(n.issue_type or "", (n.issue_type or "").replace("_", " ").title()),
        "severity": n.severity,
        "title": n.title,
        "description": n.description or "",
        "recommended_action": n.recommended_action or "",
        "link_path": n.link_path or "/cctv-monitoring",
        "is_read": bool(n.is_read),
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "is_demo_data": bool(n.is_demo_data),
        "created_at": n.created_at.isoformat(),
    }


def create_notification_once(
    db: Session,
    *,
    recipient_user_id: int,
    recipient_role: str,
    notification_type: str,
    title: str,
    description: str,
    severity: str,
    link_path: str,
    dedup_key: str,
    cctv_event_id: int | None = None,
    task_id: int | None = None,
    camera_name: str = "",
    shelf_location: str = "",
    issue_type: str = "",
    recommended_action: str = "",
    is_demo_data: bool = True,
) -> Notification | None:
    """Create a notification only if `dedup_key` does not already exist."""
    existing = db.query(Notification).filter(Notification.dedup_key == dedup_key).first()
    if existing:
        return None
    notif = Notification(
        recipient_user_id=recipient_user_id,
        recipient_role=recipient_role,
        notification_type=notification_type,
        cctv_event_id=cctv_event_id,
        task_id=task_id,
        camera_name=camera_name,
        shelf_location=shelf_location,
        issue_type=issue_type,
        severity=severity,
        title=title[:220],
        description=description,
        recommended_action=recommended_action,
        link_path=link_path[:255],
        dedup_key=dedup_key[:160],
        is_read=False,
        is_demo_data=is_demo_data,
    )
    db.add(notif)
    db.flush()
    return notif


def notify_admins_for_cctv_event(db: Session, ev: CCTVEvent) -> list[Notification]:
    """Notify all active Admin/Owner users when a simulated CCTV issue is generated.

    Skips `normal` shelf conditions to avoid unnecessary noise.
    """
    if not ev or ev.issue_type == "normal":
        return []

    cam_name = ev.camera.name if ev.camera else "CCTV Camera"
    cam_code = ev.camera.camera_code if ev.camera else "CCTV"
    shelf_loc = ev.camera.location if ev.camera else (ev.shelf.name if ev.shelf else "Store Shelf")
    issue_label = ISSUE_DISPLAY_LABELS.get(ev.issue_type, ev.issue_type.replace("_", " ").title())
    admins = db.query(User).filter(User.role == "admin", User.is_active == True).all()

    created: list[Notification] = []
    for admin in admins:
        n = create_notification_once(
            db,
            recipient_user_id=admin.id,
            recipient_role="admin",
            notification_type="cctv_issue",
            cctv_event_id=ev.id,
            camera_name=cam_name,
            shelf_location=shelf_loc,
            issue_type=ev.issue_type,
            severity=ev.severity or "medium",
            title=f"{issue_label} • {cam_code}",
            description=ev.title if not ev.description else f"{ev.title} — {ev.description}",
            recommended_action=ev.recommended_action or "",
            link_path=f"/cctv-monitoring?event={ev.id}",
            dedup_key=f"cctv_issue:{ev.id}:u{admin.id}",
            is_demo_data=True,
        )
        if n:
            created.append(n)
    return created


def notify_employee_for_assignment(
    db: Session,
    ev: CCTVEvent,
    assignee: User,
    task: EmployeeTask,
) -> Notification | None:
    """Notify the assigned employee about a CCTV corrective task."""
    cam_name = ev.camera.name if ev.camera else "CCTV Camera"
    cam_code = ev.camera.camera_code if ev.camera else "CCTV"
    shelf_loc = ev.camera.location if ev.camera else (ev.shelf.name if ev.shelf else "Store Shelf")
    issue_label = ISSUE_DISPLAY_LABELS.get(ev.issue_type, ev.issue_type.replace("_", " ").title())

    return create_notification_once(
        db,
        recipient_user_id=assignee.id,
        recipient_role=assignee.role,
        notification_type="cctv_assigned",
        cctv_event_id=ev.id,
        task_id=task.id,
        camera_name=cam_name,
        shelf_location=shelf_loc,
        issue_type=ev.issue_type,
        severity=ev.severity or "medium",
        title=f"Assigned: {issue_label} • {cam_code}",
        description=f"Task #{task.id} ({task.priority} priority): {ev.title}. {ev.description}".strip(),
        recommended_action=ev.recommended_action or "Open alert and update task status when resolved.",
        link_path=f"/cctv-monitoring?event={ev.id}",
        dedup_key=f"cctv_assigned:{ev.id}:u{assignee.id}:t{task.id}",
        is_demo_data=True,
    )


def notify_admins_for_task_completion(
    db: Session,
    *,
    completed_by: User,
    ev: CCTVEvent | None = None,
    task: EmployeeTask | None = None,
    resolution_note: str = "",
) -> list[Notification]:
    """Notify all active Admin/Owner users when an assigned task or CCTV alert is completed."""
    admins = db.query(User).filter(User.role == "admin", User.is_active == True).all()
    if not admins:
        return []

    cam_name = ev.camera.name if ev and ev.camera else ""
    cam_code = ev.camera.camera_code if ev and ev.camera else ""
    shelf_loc = (
        ev.camera.location if ev and ev.camera else
        (task.shelf.name if task and task.shelf else (ev.shelf.name if ev and ev.shelf else "Store"))
    )
    issue_type = ev.issue_type if ev else ""
    label = (ev.title if ev else (task.title if task else "Task"))
    note_clean = (resolution_note or (ev.resolution_note if ev else "")).strip()
    note_suffix = f" Note: {note_clean}" if note_clean else ""

    if ev:
        title = f"Completed: {cam_code or 'CCTV'} Alert Resolved"
        link_path = f"/cctv-monitoring?event={ev.id}"
        dedup_prefix = f"task_completed:ev{ev.id}:u"
        desc = f"{completed_by.full_name} marked '{label}' as Completed.{note_suffix}"
        is_demo = bool(ev.is_demo_data)
    elif task:
        title = f"Task Completed: #{task.id}"
        link_path = "/tasks"
        dedup_prefix = f"task_completed:t{task.id}:u"
        desc = f"{completed_by.full_name} completed task '{label}'.{note_suffix}"
        is_demo = False
    else:
        return []

    created: list[Notification] = []
    for admin in admins:
        n = create_notification_once(
            db,
            recipient_user_id=admin.id,
            recipient_role="admin",
            notification_type="task_completed",
            cctv_event_id=ev.id if ev else None,
            task_id=task.id if task else (ev.assigned_task_id if ev else None),
            camera_name=cam_name,
            shelf_location=shelf_loc,
            issue_type=issue_type,
            severity="info",
            title=title,
            description=desc,
            recommended_action="Review completion status in CCTV Monitoring or Employee Tasks.",
            link_path=link_path,
            dedup_key=f"{dedup_prefix}{admin.id}",
            is_demo_data=is_demo,
        )
        if n:
            created.append(n)
    return created


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    base_q = db.query(Notification).filter(Notification.recipient_user_id == current_user.id)
    unread_count = base_q.filter(Notification.is_read == False).count()
    total_count = base_q.count()

    q = base_q
    if unread_only:
        q = q.filter(Notification.is_read == False)
    rows = q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit).all()

    return {
        "unread_count": unread_count,
        "total_count": total_count,
        "items": [_serialize_notification(r) for r in rows],
    }


@router.get("/unread-count")
def get_unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cnt = (
        db.query(Notification)
        .filter(Notification.recipient_user_id == current_user.id, Notification.is_read == False)
        .count()
    )
    return {"unread_count": cnt}


@router.put("/mark-all-read")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    now = datetime.now(timezone.utc)
    updated = (
        db.query(Notification)
        .filter(Notification.recipient_user_id == current_user.id, Notification.is_read == False)
        .update({"is_read": True, "read_at": now}, synchronize_session=False)
    )
    db.commit()
    return {"marked_read": updated, "unread_count": 0}


@router.put("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if notif.recipient_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not have permission to access this notification.")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notif)
    unread_count = (
        db.query(Notification)
        .filter(Notification.recipient_user_id == current_user.id, Notification.is_read == False)
        .count()
    )
    return {"item": _serialize_notification(notif), "unread_count": unread_count}
