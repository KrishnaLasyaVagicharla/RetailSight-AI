"""Focused tests verifying SEED_DEMO_DATA gating for startup demo CCTV seeding."""
from __future__ import annotations

import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main as backend_main
from app.database.session import Base
from app.models.models import CCTVCamera, CCTVEvent


def _run_lifespan_with_isolated_db(monkeypatch, seed_demo_data: bool):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    monkeypatch.setattr(backend_main, "engine", engine)
    monkeypatch.setattr(backend_main, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(backend_main.settings, "SEED_DEMO_DATA", seed_demo_data)

    async def _enter_exit():
        async with backend_main.lifespan(backend_main.app):
            pass

    asyncio.run(_enter_exit())

    db = TestingSessionLocal()
    try:
        cam_count = db.query(CCTVCamera).count()
        event_count = db.query(CCTVEvent).count()
        return cam_count, event_count
    finally:
        db.close()
        engine.dispose()


def test_startup_seeds_demo_cctv_when_enabled(monkeypatch):
    cam_count, event_count = _run_lifespan_with_isolated_db(monkeypatch, seed_demo_data=True)
    assert cam_count == 4
    assert event_count > 0


def test_startup_skips_demo_cctv_when_disabled(monkeypatch):
    cam_count, event_count = _run_lifespan_with_isolated_db(monkeypatch, seed_demo_data=False)
    assert cam_count == 0
    assert event_count == 0
