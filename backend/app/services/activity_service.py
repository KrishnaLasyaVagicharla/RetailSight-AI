"""Real-time unique user activity tracking (SQLite & PostgreSQL compatible)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.models import SystemSetting, User
from app.monitoring.metrics import (
    SUCCESSFUL_LOGINS_TOTAL,
    update_user_activity_metrics,
)

ACTIVE_USER_WINDOW_MINUTES = 5
_ACTIVITY_TOUCH_THROTTLE_SECONDS = 30

_KEY_TOTAL_LOGINS = "activity_total_successful_logins"
_KEY_PEAK_USERS = "activity_peak_concurrent_users"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_int_setting(db: Session, key: str, default: int = 0) -> int:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if not row:
        return default
    try:
        data = json.loads(row.value_json or "{}")
        return int(data.get("count", default))
    except Exception:
        return default


def _set_int_setting(db: Session, key: str, value: int) -> None:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    payload = json.dumps({"count": int(value)})
    if row:
        row.value_json = payload
    else:
        db.add(SystemSetting(key=key, value_json=payload))


def _count_active_users(db: Session, now: datetime) -> int:
    cutoff = now - timedelta(minutes=ACTIVE_USER_WINDOW_MINUTES)
    return (
        db.query(User.id)
        .filter(
            User.is_active == True,  # noqa: E712
            User.last_seen_at != None,  # noqa: E711
            User.last_seen_at >= cutoff,
        )
        .distinct()
        .count()
    )


def _sync_peak_and_metrics(db: Session, now: datetime) -> tuple[int, int, int]:
    registered = db.query(User.id).count()
    active = _count_active_users(db, now)
    stored_peak = _get_int_setting(db, _KEY_PEAK_USERS, 0)
    peak = max(stored_peak, active)
    if peak > stored_peak:
        _set_int_setting(db, _KEY_PEAK_USERS, peak)
    update_user_activity_metrics(
        registered_users=registered,
        active_users=active,
        peak_concurrent_users=peak,
    )
    return registered, active, peak


def record_successful_login(db: Session, user: User) -> None:
    """Update login & activity timestamps, increment total logins, and refresh peak/Prometheus."""
    now = _utcnow()
    user.last_login_at = now
    user.last_seen_at = now

    total_logins = _get_int_setting(db, _KEY_TOTAL_LOGINS, 0) + 1
    _set_int_setting(db, _KEY_TOTAL_LOGINS, total_logins)
    db.flush()

    _sync_peak_and_metrics(db, now)
    db.commit()
    SUCCESSFUL_LOGINS_TOTAL.inc()


def touch_user_activity(db: Session, user: User) -> None:
    """Record authenticated request activity for unique active-user tracking (throttled writes)."""
    if not user.is_active:
        return
    now = _utcnow()
    last_seen = _as_utc(user.last_seen_at)
    if last_seen is not None and (now - last_seen).total_seconds() < _ACTIVITY_TOUCH_THROTTLE_SECONDS:
        return
    try:
        user.last_seen_at = now
        db.flush()
        _sync_peak_and_metrics(db, now)
        db.commit()
    except Exception:
        db.rollback()


def get_live_user_activity(db: Session) -> dict[str, Any]:
    """Return real-time user activity metrics for the Admin Dashboard (no secrets/tokens)."""
    now = _utcnow()
    cutoff = now - timedelta(minutes=ACTIVE_USER_WINDOW_MINUTES)
    registered, active, peak = _sync_peak_and_metrics(db, now)
    total_logins = _get_int_setting(db, _KEY_TOTAL_LOGINS, 0)
    db.commit()

    recent_users = (
        db.query(User)
        .filter(
            User.is_active == True,  # noqa: E712
            User.last_login_at != None,  # noqa: E711
        )
        .order_by(User.last_login_at.desc())
        .limit(8)
        .all()
    )

    recent_logins = []
    for u in recent_users:
        last_login = _as_utc(u.last_login_at)
        last_seen = _as_utc(u.last_seen_at)
        is_currently_active = bool(last_seen is not None and last_seen >= cutoff)
        recent_logins.append({
            "user_id": u.id,
            "full_name": u.full_name,
            "role": u.role,
            "last_login_at": last_login.isoformat() if last_login else None,
            "last_seen_at": last_seen.isoformat() if last_seen else None,
            "is_currently_active": is_currently_active,
        })

    return {
        "total_registered_users": registered,
        "currently_active_users": active,
        "total_successful_logins": total_logins,
        "peak_concurrent_users": peak,
        "inactivity_window_minutes": ACTIVE_USER_WINDOW_MINUTES,
        "recent_logins": recent_logins,
        "updated_at": now.isoformat(),
    }
