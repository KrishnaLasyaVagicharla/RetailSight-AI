"""Demo-mode CCTV-Based Automatic Shelf Monitoring API.

All cameras and events in this router are SIMULATED for college demonstration.
Demo camera feeds and events are stored in dedicated `cctv_cameras` and `cctv_events`
tables so existing inventory, product, inspection, and alert records are never altered.
When an admin explicitly assigns a corrective task, a real EmployeeTask is created
so the existing Employee Tasks workflow is reused cleanly.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import random
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.api.notifications import (
    notify_admins_for_cctv_event,
    notify_admins_for_task_completion,
    notify_employee_for_assignment,
)
from app.database.session import get_db
from app.models.models import CCTVCamera, CCTVEvent, EmployeeTask, Notification, Shelf, Store, User
from app.schemas.schemas import (
    CCTVAssignTaskRequest,
    CCTVCameraUpdate,
    CCTVEventStatusUpdate,
    CCTVSimulateRequest,
)

router = APIRouter(prefix="/api/cctv", tags=["CCTV Monitoring (Demo Mode)"])

MAX_DEMO_EVENTS = 60

ISSUE_MODULE_LINKS: dict[str, list[dict[str, str]]] = {
    "low_stock": [
        {"label": "Inventory Management", "path": "/inventory"},
        {"label": "Restocking", "path": "/restocking"},
    ],
    "empty_shelf": [
        {"label": "Shelf Operation", "path": "/shelf-operation"},
        {"label": "Restocking", "path": "/restocking"},
    ],
    "misplaced": [
        {"label": "Product Recognition", "path": "/recognition"},
        {"label": "Shelf Operation", "path": "/shelf-operation"},
    ],
    "unorganized": [
        {"label": "Shelf Operation", "path": "/shelf-operation"},
    ],
    "normal": [
        {"label": "Analytics & Reports", "path": "/analytics-reports"},
    ],
}

DEMO_CAMERA_SPECS = [
    {
        "camera_code": "CAM-01",
        "name": "Camera 01 – Snacks Section",
        "section": "Snacks",
        "location": "Aisle 1 • Snacks & Biscuits Bay",
        "shelf_hint": "SNK",
        "preview_image_url": "/images/product_chips.jpg",
        "is_online": True,
        "monitoring_enabled": True,
    },
    {
        "camera_code": "CAM-02",
        "name": "Camera 02 – Beverages Section",
        "section": "Beverages",
        "location": "Aisle 2 • Beverages Cooler",
        "shelf_hint": "DRY",
        "preview_image_url": "/images/product_juice.jpg",
        "is_online": True,
        "monitoring_enabled": True,
    },
    {
        "camera_code": "CAM-03",
        "name": "Camera 03 – Dairy Section",
        "section": "Dairy",
        "location": "Aisle 2 • Dairy & Milk Cooler",
        "shelf_hint": "DRY",
        "preview_image_url": "/images/shelf_dairy_critical.jpg",
        "is_online": True,
        "monitoring_enabled": True,
    },
    {
        "camera_code": "CAM-04",
        "name": "Camera 04 – Cosmetics Section",
        "section": "Cosmetics",
        "location": "Aisle 3 • Cosmetics & Personal Care",
        "shelf_hint": "PCR",
        "preview_image_url": "/images/shelf_cosmetics.jpg",
        "is_online": False,
        "monitoring_enabled": False,
    },
]

# Simulated event templates per section
SIMULATION_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "Snacks": [
        {
            "issue_type": "low_stock",
            "severity": "high",
            "title": "Low stock detected in chips rack",
            "description": "Simulated check flagged reduced front-row facings for classic salted chips and biscuits.",
            "recommended_action": "Verify backroom stock in Inventory Management and restock 12+ packs on Aisle 1.",
            "overlay": [{"label": "LOW STOCK", "x": 42, "y": 32, "w": 22, "h": 20, "color": "amber"}],
        },
        {
            "issue_type": "unorganized",
            "severity": "medium",
            "title": "Unorganized snack packets detected",
            "description": "Simulated layout check noticed uneven spacing and tipped pouches on the middle shelf.",
            "recommended_action": "Front-face and align snack bags evenly along the middle rack.",
            "overlay": [{"label": "UNORGANIZED", "x": 18, "y": 48, "w": 26, "h": 18, "color": "purple"}],
        },
        {
            "issue_type": "misplaced",
            "severity": "medium",
            "title": "Misplaced biscuit pack detected",
            "description": "Simulated category check flagged a biscuit box inside the potato chips bay.",
            "recommended_action": "Return misplaced item to the Biscuits zone and confirm SKU placement.",
            "overlay": [{"label": "MISPLACED", "x": 64, "y": 54, "w": 16, "h": 19, "color": "orange"}],
        },
        {
            "issue_type": "empty_shelf",
            "severity": "critical",
            "title": "Empty shelf space detected in popcorn lane",
            "description": "Simulated gap check spotted a wide empty bay on the lower-right snacks section.",
            "recommended_action": "Dispatch staff immediately for restocking and inspect shelf coverage.",
            "overlay": [{"label": "EMPTY GAP", "x": 68, "y": 66, "w": 24, "h": 22, "color": "red"}],
        },
        {
            "issue_type": "normal",
            "severity": "info",
            "title": "Normal shelf condition verified",
            "description": "Simulated periodic check found acceptable stock density and shelf alignment.",
            "recommended_action": "No action required. Continue routine simulated monitoring.",
            "overlay": [{"label": "NORMAL", "x": 14, "y": 24, "w": 72, "h": 54, "color": "emerald"}],
        },
    ],
    "Beverages": [
        {
            "issue_type": "misplaced",
            "severity": "medium",
            "title": "Misplaced juice carton in soft drink row",
            "description": "Simulated label check flagged a mixed-fruit carton placed inside the chilled soda shelf.",
            "recommended_action": "Move carton back to the Fruit Juice cooler section and verify label zone.",
            "overlay": [{"label": "MISPLACED", "x": 28, "y": 28, "w": 18, "h": 24, "color": "orange"}],
        },
        {
            "issue_type": "low_stock",
            "severity": "high",
            "title": "Low stock on 1L fruit juice cartons",
            "description": "Simulated visual check estimated only front-row units remaining on shelf 2.",
            "recommended_action": "Refill chilled beverages cooler from storage and review Restocking queue.",
            "overlay": [{"label": "LOW STOCK", "x": 45, "y": 42, "w": 22, "h": 22, "color": "amber"}],
        },
        {
            "issue_type": "unorganized",
            "severity": "medium",
            "title": "Unorganized bottle alignment detected",
            "description": "Simulated check detected rotated beverage bottles obscuring front labels.",
            "recommended_action": "Rotate labels forward and group bottles by flavor.",
            "overlay": [{"label": "UNORGANIZED", "x": 38, "y": 62, "w": 26, "h": 20, "color": "purple"}],
        },
        {
            "issue_type": "empty_shelf",
            "severity": "critical",
            "title": "Empty shelf gap in chilled juice door",
            "description": "Simulated gap check identified a depleted row in the middle beverages cooler.",
            "recommended_action": "Restock immediately and verify batch dates in Expiry Monitoring.",
            "overlay": [{"label": "EMPTY GAP", "x": 16, "y": 38, "w": 20, "h": 24, "color": "red"}],
        },
        {
            "issue_type": "normal",
            "severity": "info",
            "title": "Beverages cooler normal condition",
            "description": "Simulated scan confirmed full facings and tidy chilled shelves.",
            "recommended_action": "No action required.",
            "overlay": [{"label": "NORMAL", "x": 20, "y": 20, "w": 60, "h": 60, "color": "emerald"}],
        },
    ],
    "Dairy": [
        {
            "issue_type": "empty_shelf",
            "severity": "critical",
            "title": "Empty shelf space in milk cooler lane",
            "description": "Simulated check found an empty bay in the toned milk section requiring prompt refill.",
            "recommended_action": "Restock fresh milk cartons immediately and verify dates in Expiry Monitoring.",
            "overlay": [{"label": "EMPTY GAP", "x": 18, "y": 54, "w": 26, "h": 26, "color": "red"}],
        },
        {
            "issue_type": "low_stock",
            "severity": "high",
            "title": "Low stock detected on almond & toned milk",
            "description": "Simulated check flagged declining shelf depth on the eye-level dairy rack.",
            "recommended_action": "Queue a restocking run and rotate older cartons forward (FIFO).",
            "overlay": [{"label": "LOW STOCK", "x": 48, "y": 26, "w": 24, "h": 24, "color": "amber"}],
        },
        {
            "issue_type": "misplaced",
            "severity": "medium",
            "title": "Misplaced dairy pack across fat-grade zones",
            "description": "Simulated check detected a reduced-fat milk jug positioned next to plant-based cartons.",
            "recommended_action": "Re-sort milk cartons into their assigned SKU slots.",
            "overlay": [{"label": "MISPLACED", "x": 36, "y": 30, "w": 18, "h": 26, "color": "orange"}],
        },
        {
            "issue_type": "unorganized",
            "severity": "medium",
            "title": "Unorganized dairy row facing",
            "description": "Simulated check flagged angled cartons making price labels harder to read.",
            "recommended_action": "Pull dairy cartons forward and check shelf-edge price visibility.",
            "overlay": [{"label": "UNORGANIZED", "x": 55, "y": 52, "w": 25, "h": 22, "color": "purple"}],
        },
        {
            "issue_type": "normal",
            "severity": "info",
            "title": "Dairy section normal condition",
            "description": "Simulated periodic check confirmed neatly stocked chilled shelves.",
            "recommended_action": "No action required. Maintain cold-chain checks.",
            "overlay": [{"label": "NORMAL", "x": 16, "y": 22, "w": 68, "h": 56, "color": "emerald"}],
        },
    ],
    "Cosmetics": [
        {
            "issue_type": "unorganized",
            "severity": "medium",
            "title": "Unorganized skincare jars on lower shelf",
            "description": "Simulated check noticed slightly scattered cream jars and unaligned pump bottles.",
            "recommended_action": "Straighten product rows and align labels to face the aisle.",
            "overlay": [{"label": "UNORGANIZED", "x": 22, "y": 60, "w": 28, "h": 18, "color": "purple"}],
        },
        {
            "issue_type": "low_stock",
            "severity": "high",
            "title": "Low stock on daily shine shampoo bottles",
            "description": "Simulated check flagged thin stock on the upper hair care shelf.",
            "recommended_action": "Check Inventory Management and replenish from Personal Care store stock.",
            "overlay": [{"label": "LOW STOCK", "x": 40, "y": 24, "w": 22, "h": 20, "color": "amber"}],
        },
        {
            "issue_type": "misplaced",
            "severity": "medium",
            "title": "Misplaced body wash bottle in hair care lane",
            "description": "Simulated check spotted a body wash bottle placed beside shampoo variants.",
            "recommended_action": "Return item to the Body Wash bay and update shelf arrangement.",
            "overlay": [{"label": "MISPLACED", "x": 58, "y": 38, "w": 16, "h": 22, "color": "orange"}],
        },
        {
            "issue_type": "empty_shelf",
            "severity": "critical",
            "title": "Empty facing detected in lotion bay",
            "description": "Simulated check detected a visible empty slot on eye-level cosmetics shelving.",
            "recommended_action": "Restock moisturizer bottles and inspect shelf organization.",
            "overlay": [{"label": "EMPTY GAP", "x": 24, "y": 40, "w": 20, "h": 20, "color": "red"}],
        },
        {
            "issue_type": "normal",
            "severity": "info",
            "title": "Cosmetics section normal condition",
            "description": "Simulated check confirmed clean, organized shelves with healthy coverage.",
            "recommended_action": "No action required.",
            "overlay": [{"label": "NORMAL", "x": 15, "y": 18, "w": 70, "h": 62, "color": "emerald"}],
        },
    ],
}


def _find_shelf_for_hint(db: Session, store_id: int | None, hint: str) -> Shelf | None:
    q = db.query(Shelf)
    if store_id:
        q = q.filter(Shelf.store_id == store_id)
    shelves = q.all()
    for s in shelves:
        if hint.lower() in (s.code or "").lower() or hint.lower() in (s.name or "").lower():
            return s
    return shelves[0] if shelves else None


def _seed_initial_events(db: Session, cameras: list[CCTVCamera]) -> None:
    now = datetime.now(timezone.utc)
    cam_by_code = {c.camera_code: c for c in cameras}
    first_employee = (
        db.query(User)
        .filter(User.role == "employee", User.is_active == True)
        .order_by(User.id.asc())
        .first()
    )

    initial_specs = [
        ("CAM-03", "empty_shelf", 8, "pending", None),
        ("CAM-01", "low_stock", 19, "pending", None),
        ("CAM-02", "misplaced", 34, "pending", None),
        ("CAM-01", "unorganized", 52, "in_progress", first_employee.id if first_employee else None),
        ("CAM-03", "low_stock", 78, "pending", None),
        ("CAM-02", "normal", 115, "completed", None),
    ]

    latest_ts_by_cam: dict[int, datetime] = {}
    for code, issue_type, mins_ago, evt_status, assigned_id in initial_specs:
        cam = cam_by_code.get(code)
        if not cam:
            continue
        templates = SIMULATION_TEMPLATES.get(cam.section, SIMULATION_TEMPLATES["Snacks"])
        tpl = next((t for t in templates if t["issue_type"] == issue_type), templates[0])
        ts = now - timedelta(minutes=mins_ago)
        db.add(
            CCTVEvent(
                camera_id=cam.id,
                store_id=cam.store_id,
                shelf_id=cam.shelf_id,
                assigned_to_id=assigned_id,
                issue_type=tpl["issue_type"],
                severity=tpl["severity"],
                status=evt_status,
                title=tpl["title"],
                description=tpl["description"],
                recommended_action=tpl["recommended_action"],
                confidence_label="Simulated Demo Event",
                overlay_json=json.dumps(tpl["overlay"]),
                is_demo_data=True,
                detected_at=ts,
                resolved_at=ts + timedelta(minutes=5) if evt_status == "completed" else None,
            )
        )
        prev = latest_ts_by_cam.get(cam.id)
        if prev is None or ts > prev:
            latest_ts_by_cam[cam.id] = ts

    for cam in cameras:
        if cam.id in latest_ts_by_cam:
            cam.last_activity_at = latest_ts_by_cam[cam.id]

    # Keep Camera 04 showing older last-seen activity since it starts Offline
    cam4 = cam_by_code.get("CAM-04")
    if cam4:
        cam4.last_activity_at = now - timedelta(hours=3, minutes=12)

    db.commit()


def ensure_demo_cctv_data(db: Session) -> None:
    """Idempotently ensure the 4 demo CCTV cameras and initial simulated events exist."""
    existing_cams = db.query(CCTVCamera).all()
    if not existing_cams:
        store = db.query(Store).order_by(Store.id.asc()).first()
        store_id = store.id if store else None
        for spec in DEMO_CAMERA_SPECS:
            shelf = _find_shelf_for_hint(db, store_id, spec["shelf_hint"])
            db.add(
                CCTVCamera(
                    store_id=store_id,
                    shelf_id=shelf.id if shelf else None,
                    camera_code=spec["camera_code"],
                    name=spec["name"],
                    section=spec["section"],
                    location=spec["location"],
                    preview_image_url=spec["preview_image_url"],
                    is_online=spec["is_online"],
                    monitoring_enabled=spec["monitoring_enabled"],
                    is_demo_data=True,
                )
            )
        db.commit()
        existing_cams = db.query(CCTVCamera).order_by(CCTVCamera.camera_code.asc()).all()

    if db.query(CCTVEvent).count() == 0 and existing_cams:
        _seed_initial_events(db, existing_cams)


def _serialize_event(ev: CCTVEvent) -> dict[str, Any]:
    try:
        overlay = json.loads(ev.overlay_json or "[]")
    except Exception:
        overlay = []
    # Keep status synced if a linked EmployeeTask exists
    effective_status = ev.assigned_task.status if ev.assigned_task else ev.status
    return {
        "id": ev.id,
        "camera_id": ev.camera_id,
        "camera_code": ev.camera.camera_code if ev.camera else "",
        "camera_name": ev.camera.name if ev.camera else "Camera",
        "section": ev.camera.section if ev.camera else "",
        "shelf_location": ev.camera.location if ev.camera else (ev.shelf.name if ev.shelf else "General Shelf"),
        "store_id": ev.store_id,
        "shelf_id": ev.shelf_id,
        "shelf_name": ev.shelf.name if ev.shelf else None,
        "assigned_to_id": ev.assigned_to_id,
        "assigned_to_name": ev.assigned_to.full_name if ev.assigned_to else None,
        "assigned_task_id": ev.assigned_task_id,
        "assigned_task_status": ev.assigned_task.status if ev.assigned_task else None,
        "issue_type": ev.issue_type,
        "severity": ev.severity,
        "status": effective_status,
        "title": ev.title,
        "description": ev.description,
        "recommended_action": ev.recommended_action,
        "resolution_note": ev.resolution_note or "",
        "confidence_label": ev.confidence_label,
        "overlay": overlay,
        "related_modules": ISSUE_MODULE_LINKS.get(ev.issue_type, []),
        "is_demo_data": ev.is_demo_data,
        "detected_at": ev.detected_at.isoformat(),
        "resolved_at": ev.resolved_at.isoformat() if ev.resolved_at else None,
    }


def _serialize_camera(cam: CCTVCamera, events_for_cam: list[CCTVEvent], include_all_active: bool = True) -> dict[str, Any]:
    active_events = [
        e for e in events_for_cam
        if e.issue_type != "normal" and (e.assigned_task.status if e.assigned_task else e.status) != "completed"
    ]
    latest = events_for_cam[0] if events_for_cam else None
    if not cam.is_online:
        mon_status = "Offline"
    elif not cam.monitoring_enabled:
        mon_status = "Paused"
    elif any(e.severity in ("critical", "high") for e in active_events):
        mon_status = "Attention Required"
    elif active_events:
        mon_status = "Monitoring (Alerts)"
    else:
        mon_status = "Active Monitoring"

    return {
        "id": cam.id,
        "store_id": cam.store_id,
        "store_name": cam.store.name if cam.store else "RetailSight Store",
        "shelf_id": cam.shelf_id,
        "shelf_name": cam.shelf.name if cam.shelf else cam.location,
        "camera_code": cam.camera_code,
        "name": cam.name,
        "section": cam.section,
        "location": cam.location,
        "preview_image_url": cam.preview_image_url,
        "is_online": cam.is_online,
        "monitoring_enabled": cam.monitoring_enabled,
        "monitoring_status": mon_status,
        "active_alerts_count": len(active_events) if include_all_active else len(active_events),
        "latest_issue": _serialize_event(latest) if latest else None,
        "last_activity_at": cam.last_activity_at.isoformat() if cam.last_activity_at else None,
        "is_demo_data": cam.is_demo_data,
    }


def _scoped_cameras_query(db: Session, current_user: User):
    q = db.query(CCTVCamera)
    if current_user.role == "employee" and current_user.store_id:
        q = q.filter((CCTVCamera.store_id == current_user.store_id) | (CCTVCamera.store_id == None))
    return q.order_by(CCTVCamera.camera_code.asc())


def _scoped_events_query(db: Session, current_user: User):
    q = db.query(CCTVEvent)
    if current_user.role == "employee":
        q = q.filter(CCTVEvent.assigned_to_id == current_user.id)
    return q


@router.get("/overview")
def get_cctv_overview(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ensure_demo_cctv_data(db)
    cameras = _scoped_cameras_query(db, current_user).all()
    scoped_events = _scoped_events_query(db, current_user).order_by(CCTVEvent.detected_at.desc()).limit(50).all()

    cam_cards = []
    shelves_needing_attention = 0
    for cam in cameras:
        cam_evts = [e for e in scoped_events if e.camera_id == cam.id]
        card = _serialize_camera(cam, cam_evts)
        if card["active_alerts_count"] > 0:
            shelves_needing_attention += 1
        cam_cards.append(card)

    active_alerts = sum(
        1 for e in scoped_events
        if e.issue_type != "normal" and (e.assigned_task.status if e.assigned_task else e.status) != "completed"
    )
    online_count = sum(1 for c in cameras if c.is_online)
    offline_count = len(cameras) - online_count
    recently_detected = sum(1 for e in scoped_events if e.issue_type != "normal")

    employees = []
    if current_user.role == "admin":
        emp_rows = db.query(User).filter(User.is_active == True).order_by(User.role.desc(), User.full_name.asc()).all()
        employees = [{"id": u.id, "full_name": u.full_name, "role": u.role, "email": u.email} for u in emp_rows]

    return {
        "demo_mode": True,
        "demo_label": "DEMO MODE – Simulated CCTV Feeds",
        "role": current_user.role,
        "summary": {
            "total_cameras": len(cameras),
            "online_cameras": online_count,
            "offline_cameras": offline_count,
            "active_alerts": active_alerts,
            "shelves_requiring_attention": shelves_needing_attention,
            "recently_detected_issues": recently_detected,
        },
        "cameras": cam_cards,
        "events": [_serialize_event(e) for e in scoped_events],
        "employees": employees,
    }


@router.get("/cameras")
def list_cctv_cameras(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ensure_demo_cctv_data(db)
    cameras = _scoped_cameras_query(db, current_user).all()
    scoped_events = _scoped_events_query(db, current_user).order_by(CCTVEvent.detected_at.desc()).all()
    return [_serialize_camera(c, [e for e in scoped_events if e.camera_id == c.id]) for c in cameras]


@router.get("/cameras/{camera_id}")
def get_cctv_camera(camera_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ensure_demo_cctv_data(db)
    cam = _scoped_cameras_query(db, current_user).filter(CCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    evts = _scoped_events_query(db, current_user).filter(CCTVEvent.camera_id == cam.id).order_by(CCTVEvent.detected_at.desc()).limit(25).all()
    data = _serialize_camera(cam, evts)
    data["events"] = [_serialize_event(e) for e in evts]
    return data


@router.put("/cameras/{camera_id}")
def update_cctv_camera(
    camera_id: int,
    payload: CCTVCameraUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cam = db.query(CCTVCamera).filter(CCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    if payload.is_online is not None:
        cam.is_online = payload.is_online
        if not cam.is_online:
            cam.monitoring_enabled = False
        elif payload.monitoring_enabled is None:
            cam.monitoring_enabled = True
    if payload.monitoring_enabled is not None:
        cam.monitoring_enabled = bool(payload.monitoring_enabled) if cam.is_online else False
    cam.last_activity_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cam)
    evts = db.query(CCTVEvent).filter(CCTVEvent.camera_id == cam.id).order_by(CCTVEvent.detected_at.desc()).all()
    return _serialize_camera(cam, evts)


@router.get("/events")
def list_cctv_events(
    camera_id: int | None = Query(default=None),
    issue_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_demo_cctv_data(db)
    q = _scoped_events_query(db, current_user)
    if camera_id:
        q = q.filter(CCTVEvent.camera_id == camera_id)
    if issue_type and issue_type != "all":
        q = q.filter(CCTVEvent.issue_type == issue_type)
    if severity and severity != "all":
        q = q.filter(CCTVEvent.severity == severity)
    rows = q.order_by(CCTVEvent.detected_at.desc()).limit(limit).all()
    serialized = [_serialize_event(r) for r in rows]
    if status_filter and status_filter != "all":
        serialized = [e for e in serialized if e["status"] == status_filter]
    return serialized


@router.post("/simulate-tick", status_code=status.HTTP_201_CREATED)
def simulate_cctv_tick(
    payload: CCTVSimulateRequest | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Generate one simulated automatic monitoring event on an online, monitored camera."""
    ensure_demo_cctv_data(db)
    online_q = db.query(CCTVCamera).filter(CCTVCamera.is_online == True, CCTVCamera.monitoring_enabled == True)
    if payload and payload.camera_id:
        cam = online_q.filter(CCTVCamera.id == payload.camera_id).first()
        if not cam:
            raise HTTPException(status_code=400, detail="Selected camera is offline or monitoring is paused.")
    else:
        cams = online_q.all()
        if not cams:
            raise HTTPException(status_code=400, detail="No online monitored cameras available for simulation.")
        cam = random.choice(cams)

    templates = SIMULATION_TEMPLATES.get(cam.section, SIMULATION_TEMPLATES["Snacks"])
    if payload and payload.issue_type:
        tpl = next((t for t in templates if t["issue_type"] == payload.issue_type), templates[0])
    else:
        # Weighted realistic mix (mostly actionable alerts + occasional normal checks)
        weights = {
            "low_stock": 26,
            "empty_shelf": 18,
            "misplaced": 20,
            "unorganized": 20,
            "normal": 16,
        }
        tpl = random.choices(templates, weights=[weights.get(t["issue_type"], 15) for t in templates], k=1)[0]

    now = datetime.now(timezone.utc)
    ev = CCTVEvent(
        camera_id=cam.id,
        store_id=cam.store_id,
        shelf_id=cam.shelf_id,
        issue_type=tpl["issue_type"],
        severity=tpl["severity"],
        status="completed" if tpl["issue_type"] == "normal" else "pending",
        title=tpl["title"],
        description=tpl["description"],
        recommended_action=tpl["recommended_action"],
        confidence_label="Simulated Auto-Tick",
        overlay_json=json.dumps(tpl["overlay"]),
        is_demo_data=True,
        detected_at=now,
        resolved_at=now if tpl["issue_type"] == "normal" else None,
    )
    cam.last_activity_at = now
    db.add(ev)
    db.flush()

    # Automatically create in-app notifications for Admin/Owner (skips normal shelf condition)
    created_notifs = notify_admins_for_cctv_event(db, ev)

    # Cap demo event buffer to prevent unbounded growth
    total = db.query(CCTVEvent).count()
    if total > MAX_DEMO_EVENTS:
        overflow = (
            db.query(CCTVEvent)
            .filter(CCTVEvent.assigned_task_id == None)
            .order_by(CCTVEvent.detected_at.asc())
            .limit(total - MAX_DEMO_EVENTS)
            .all()
        )
        for old_ev in overflow:
            db.delete(old_ev)

    db.commit()
    db.refresh(ev)
    serialized = _serialize_event(ev)
    serialized["notifications_created"] = len(created_notifs)
    return serialized


@router.post("/events/{event_id}/assign")
def assign_cctv_event_task(
    event_id: int,
    payload: CCTVAssignTaskRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Assign a simulated CCTV alert to an employee by reusing the existing EmployeeTask table."""
    ev = db.query(CCTVEvent).filter(CCTVEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="CCTV event not found.")
    assignee = db.query(User).filter(User.id == payload.assigned_to_id, User.is_active == True).first()
    if not assignee:
        raise HTTPException(status_code=404, detail="Assigned employee not found.")

    cam_code = ev.camera.camera_code if ev.camera else "CCTV"
    cam_loc = ev.camera.location if ev.camera else "Store Shelf"
    default_priority = "High" if ev.severity in ("critical", "high") else ("Medium" if ev.severity == "medium" else "Low")
    priority = payload.priority or default_priority
    desc = f"[DEMO CCTV • {cam_code} • {cam_loc}] {ev.recommended_action or ev.description}"
    if payload.notes and payload.notes.strip():
        desc = f"{desc} | Admin note: {payload.notes.strip()}"

    if ev.assigned_task_id and ev.assigned_task:
        task = ev.assigned_task
        task.assigned_to_id = assignee.id
        task.priority = priority
        task.description = desc
    else:
        task = EmployeeTask(
            store_id=ev.store_id,
            shelf_id=ev.shelf_id,
            assigned_to_id=assignee.id,
            created_by_id=admin.id,
            title=f"[CCTV Demo] {cam_code}: {ev.title}"[:200],
            description=desc,
            priority=priority,
            status="pending" if ev.status == "completed" else ev.status,
        )
        db.add(task)
        db.flush()
        ev.assigned_task_id = task.id

    ev.assigned_to_id = assignee.id
    if ev.status == "completed":
        ev.status = "pending"
        ev.resolved_at = None

    # Create in-app notification for the assigned employee (deduplicated)
    notify_employee_for_assignment(db, ev, assignee, task)

    db.commit()
    db.refresh(ev)
    return _serialize_event(ev)


@router.put("/events/{event_id}/status")
def update_cctv_event_status(
    event_id: int,
    payload: CCTVEventStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ev = db.query(CCTVEvent).filter(CCTVEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="CCTV event not found.")
    if current_user.role != "admin" and ev.assigned_to_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only update CCTV alerts assigned to you.")

    prev_status = ev.assigned_task.status if ev.assigned_task else ev.status
    ev.status = payload.status
    if payload.resolution_note is not None:
        ev.resolution_note = payload.resolution_note.strip()
    if payload.status == "completed":
        ev.resolved_at = datetime.now(timezone.utc)
    else:
        ev.resolved_at = None

    # Sync back to linked EmployeeTask if present
    if ev.assigned_task:
        ev.assigned_task.status = payload.status
        if payload.status == "completed":
            ev.assigned_task.completed_at = datetime.now(timezone.utc)
        if payload.resolution_note and payload.resolution_note.strip():
            note_text = f"[Resolution Note]: {payload.resolution_note.strip()}"
            if note_text not in (ev.assigned_task.description or ""):
                ev.assigned_task.description = ((ev.assigned_task.description or "").strip() + f"\n{note_text}").strip()

    # Notify Admin/Owner when an assigned alert/task is completed
    if payload.status == "completed" and prev_status != "completed":
        notify_admins_for_task_completion(
            db,
            completed_by=current_user,
            ev=ev,
            task=ev.assigned_task,
            resolution_note=payload.resolution_note or "",
        )

    db.commit()
    db.refresh(ev)
    return _serialize_event(ev)


@router.post("/reset-demo")
def reset_cctv_demo(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Reset only simulated CCTV demo events and camera states without touching real data."""
    ensure_demo_cctv_data(db)
    db.query(Notification).filter(
        Notification.is_demo_data == True,
        Notification.notification_type.in_(["cctv_issue", "cctv_assigned", "task_completed"]),
    ).delete(synchronize_session=False)
    db.query(CCTVEvent).delete()
    cams = db.query(CCTVCamera).all()
    spec_map = {s["camera_code"]: s for s in DEMO_CAMERA_SPECS}
    for c in cams:
        sp = spec_map.get(c.camera_code)
        if sp:
            c.is_online = sp["is_online"]
            c.monitoring_enabled = sp["monitoring_enabled"]
    db.commit()
    _seed_initial_events(db, cams)
    return {"status": "reset", "demo_mode": True}
