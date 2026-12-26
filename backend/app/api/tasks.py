from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.notifications import notify_admins_for_task_completion
from app.database.session import get_db
from app.models.models import CCTVEvent, EmployeeTask, User
from app.schemas.schemas import TaskCreate, TaskStatusUpdate

router = APIRouter(prefix="/api/tasks", tags=["Employee Tasks"])


@router.get("")
def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(EmployeeTask)
    if current_user.role == "employee":
        q = q.filter((EmployeeTask.assigned_to_id == current_user.id) | (EmployeeTask.assigned_to_id == None))
    if status_filter and status_filter != "all":
        q = q.filter(EmployeeTask.status == status_filter)
    rows = q.order_by(EmployeeTask.created_at.desc()).all()
    return [
        {
            "id": t.id,
            "store_id": t.store_id,
            "store_name": t.store.name if t.store else None,
            "shelf_id": t.shelf_id,
            "shelf_name": t.shelf.name if t.shelf else None,
            "alert_id": t.alert_id,
            "assigned_to_id": t.assigned_to_id,
            "assigned_to_name": t.assigned_to.full_name if t.assigned_to else "Unassigned",
            "title": t.title,
            "description": t.description,
            "priority": t.priority,
            "status": t.status,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    t = EmployeeTask(
        store_id=payload.store_id,
        shelf_id=payload.shelf_id,
        alert_id=payload.alert_id,
        assigned_to_id=payload.assigned_to_id,
        created_by_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        due_date=payload.due_date,
        status="pending",
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id}


@router.put("/{task_id}")
def update_task(task_id: int, payload: TaskStatusUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    t = db.query(EmployeeTask).filter(EmployeeTask.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    prev_status = t.status
    t.status = payload.status
    if payload.assigned_to_id is not None and current_user.role == "admin":
        t.assigned_to_id = payload.assigned_to_id
    if payload.resolution_note and payload.resolution_note.strip():
        note_text = f"[Resolution Note]: {payload.resolution_note.strip()}"
        if note_text not in (t.description or ""):
            t.description = ((t.description or "").strip() + f"\n{note_text}").strip()
    if payload.status == "completed":
        t.completed_at = datetime.now(timezone.utc)
    else:
        t.completed_at = None

    # Keep any linked demo CCTV event synchronized
    linked_events = db.query(CCTVEvent).filter(CCTVEvent.assigned_task_id == t.id).all()
    for ev in linked_events:
        ev.status = payload.status
        if payload.resolution_note and payload.resolution_note.strip():
            ev.resolution_note = payload.resolution_note.strip()
        ev.resolved_at = t.completed_at if payload.status == "completed" else None

    # Notify Admin/Owner when an employee completes a task
    if payload.status == "completed" and prev_status != "completed" and current_user.role != "admin":
        if linked_events:
            for ev in linked_events:
                notify_admins_for_task_completion(
                    db,
                    completed_by=current_user,
                    ev=ev,
                    task=t,
                    resolution_note=payload.resolution_note or "",
                )
        else:
            notify_admins_for_task_completion(
                db,
                completed_by=current_user,
                task=t,
                resolution_note=payload.resolution_note or "",
            )

    db.commit()
    return {"id": t.id, "status": t.status}


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    t = db.query(EmployeeTask).filter(EmployeeTask.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    db.delete(t)
    db.commit()
