"""Focused tests for Render Free (512 MB) low-memory deployment configuration."""
from __future__ import annotations

import sys
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main as backend_main
from app.ai import rag_service
from app.database.session import Base
from app.models.models import Product, Store


def test_requirements_render_excludes_heavy_ml_packages():
    req_path = Path(__file__).resolve().parents[1] / "requirements-render.txt"
    assert req_path.exists()
    content = req_path.read_text(encoding="utf-8").lower()
    for excluded in ("sentence-transformers", "faiss-cpu", "torch", "ultralytics", "transformers", "easyocr"):
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            assert not stripped.startswith(excluded), f"Unexpected heavy package '{excluded}' in requirements-render.txt"
    for required in ("fastapi", "uvicorn", "sqlalchemy", "psycopg2-binary", "groq", "opencv-python-headless", "prometheus-client"):
        assert required in content


def test_health_endpoints_do_not_import_heavy_ai_libraries():
    client = TestClient(backend_main.app)
    for ep in ("/health", "/api/health"):
        res = client.get(ep)
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["ai"]["rag_ready"] is True

    # /health status checks must use find_spec and not eagerly import torch/sentence_transformers/ultralytics
    assert "sentence_transformers" not in sys.modules
    assert "ultralytics" not in sys.modules


def test_rag_uses_tfidf_fallback_when_native_backends_unavailable(monkeypatch, tmp_path):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    try:
        st = Store(name="Render Test Store", code="RND-01", city="Hyderabad")
        db.add(st)
        db.flush()
        db.add(
            Product(
                sku="RND-BIS-001",
                name="Parle-G Gold Biscuits 200g",
                brand="Parle",
                category="Biscuits",
                price=25.0,
                min_stock_threshold=10,
            )
        )
        db.commit()

        monkeypatch.setattr(rag_service.settings, "FAISS_INDEX_PATH", str(tmp_path / "faiss_index"))
        monkeypatch.setattr(rag_service, "_check_native_rag_backends", lambda: (False, False, "unavailable"))
        monkeypatch.setattr(rag_service, "_faiss_index", None)
        monkeypatch.setattr(rag_service, "_faiss_chunks", [])
        monkeypatch.setattr(rag_service, "_tfidf_vocab", {})
        monkeypatch.setattr(rag_service, "_tfidf_idf", None)
        monkeypatch.setattr(rag_service, "_tfidf_matrix", None)

        status = rag_service.get_rag_status()
        assert status["active_engine"] == "tfidf_numpy_fallback"

        rebuilt = rag_service.rebuild_index(db)
        assert rebuilt["engine"] == "tfidf_numpy_fallback"
        assert rebuilt["indexed_chunks"] >= 2

        results, _ = rag_service.retrieve_top_k("Parle-G biscuits stock", db=db, k=3)
        assert len(results) >= 1
        assert any("Parle-G" in r["text"] for r in results)
    finally:
        db.close()
        engine.dispose()
