"""Tests for Real-Time User Activity Monitoring, RBAC, expiry, and Prometheus metrics."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main as backend_main
from app.database.session import Base, get_db
from app.models.models import User
from app.utils.security import hash_password


def _make_isolated_client(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    backend_main.app.dependency_overrides[get_db] = override_get_db

    db = TestingSessionLocal()
    admin = User(
        email="admin_act@retailsight.ai",
        full_name="Admin User",
        password_hash=hash_password("Pass@1234"),
        role="admin",
        is_active=True,
    )
    emp = User(
        email="emp_act@retailsight.ai",
        full_name="Staff User",
        password_hash=hash_password("Pass@1234"),
        role="employee",
        is_active=True,
    )
    disabled = User(
        email="disabled_act@retailsight.ai",
        full_name="Disabled User",
        password_hash=hash_password("Pass@1234"),
        role="employee",
        is_active=False,
        last_seen_at=datetime.now(timezone.utc),
    )
    expired = User(
        email="expired_act@retailsight.ai",
        full_name="Expired Session User",
        password_hash=hash_password("Pass@1234"),
        role="employee",
        is_active=True,
        last_seen_at=datetime.now(timezone.utc) - timedelta(minutes=10),
        last_login_at=datetime.now(timezone.utc) - timedelta(minutes=10),
    )
    db.add_all([admin, emp, disabled, expired])
    db.commit()
    db.close()

    client = TestClient(backend_main.app)
    return client, TestingSessionLocal, engine


def test_live_user_activity_tracking_rbac_and_prometheus(monkeypatch):
    client, TestingSessionLocal, engine = _make_isolated_client(monkeypatch)
    monkeypatch.setattr(backend_main.settings, "METRICS_AUTH_TOKEN", "")
    monkeypatch.setattr(backend_main.settings, "ENVIRONMENT", "development")
    try:
        # 1. Admin & Employee log in
        r_admin = client.post("/api/auth/login", json={"email": "admin_act@retailsight.ai", "password": "Pass@1234"})
        assert r_admin.status_code == 200
        admin_token = r_admin.json()["access_token"]

        r_emp = client.post("/api/auth/login", json={"email": "emp_act@retailsight.ai", "password": "Pass@1234"})
        assert r_emp.status_code == 200
        emp_token = r_emp.json()["access_token"]

        # Employee makes multiple authenticated requests -> still counted once!
        for _ in range(3):
            assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {emp_token}"}).status_code == 200

        # 2. Employee is forbidden from Admin user-activity endpoint
        r_emp_act = client.get("/api/dashboard/user-activity", headers={"Authorization": f"Bearer {emp_token}"})
        assert r_emp_act.status_code == 403

        # Employee /api/dashboard omits live_user_activity
        r_emp_dash = client.get("/api/dashboard", headers={"Authorization": f"Bearer {emp_token}"})
        assert r_emp_dash.status_code == 200
        assert r_emp_dash.json()["live_user_activity"] is None

        # 3. Admin sees accurate unique user counts (excludes disabled + >5m expired users)
        r_act = client.get("/api/dashboard/user-activity", headers={"Authorization": f"Bearer {admin_token}"})
        assert r_act.status_code == 200
        data = r_act.json()
        assert data["total_registered_users"] == 4
        assert data["currently_active_users"] == 2
        assert data["total_successful_logins"] == 2
        assert data["peak_concurrent_users"] == 2

        names = [u["full_name"] for u in data["recent_logins"]]
        assert "Admin User" in names
        assert "Staff User" in names
        assert "Disabled User" not in names
        # Ensure no passwords, hashes, or tokens leak
        serialized = str(data)
        assert "Pass@1234" not in serialized
        assert admin_token not in serialized
        assert emp_token not in serialized

        # 4. Prometheus metrics export user activity gauges & login counter
        m_text = client.get("/metrics").text
        assert "retailsight_registered_users_total 4.0" in m_text
        assert "retailsight_active_users 2.0" in m_text
        assert "retailsight_peak_concurrent_users 2.0" in m_text
        assert "retailsight_successful_logins_total" in m_text
    finally:
        backend_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()
