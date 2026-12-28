"""Focused tests for persistent Cloudinary image storage and local /uploads fallback."""
from __future__ import annotations

import types
import sys
from pathlib import Path
from PIL import Image

from app.utils import file_storage


def _make_sample_jpg(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), color=(120, 81, 169)).save(path, format="JPEG")
    return path


def test_persist_image_url_local_fallback_when_unconfigured(monkeypatch, tmp_path):
    monkeypatch.setattr(file_storage.settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_CLOUD_NAME", "")
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_API_KEY", "")
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_API_SECRET", "")

    sample = _make_sample_jpg(tmp_path / "annotated" / "annotated_test_01.jpg")
    url = file_storage.persist_image_url(sample, subdir="annotated")
    assert url == "/uploads/annotated/annotated_test_01.jpg"


def test_persist_image_url_uploads_to_cloudinary_and_caches(monkeypatch, tmp_path):
    monkeypatch.setattr(file_storage.settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_CLOUD_NAME", "demo-cloud")
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_API_KEY", "demo-key")
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_API_SECRET", "demo-secret")
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_FOLDER", "retailsight")
    monkeypatch.setattr(file_storage, "_cloudinary_configured", False)
    monkeypatch.setattr(file_storage, "_cloudinary_url_cache", {})

    calls: list[dict] = []

    def fake_config(**kwargs):
        calls.append({"config": kwargs})

    def fake_upload(file_path, **kwargs):
        calls.append({"upload": file_path, "kwargs": kwargs})
        return {"secure_url": "https://res.cloudinary.com/demo-cloud/image/upload/v1/retailsight/originals/shelf_abc.jpg"}

    fake_uploader = types.SimpleNamespace(upload=fake_upload)
    fake_cloudinary = types.SimpleNamespace(config=fake_config, uploader=fake_uploader)
    monkeypatch.setitem(sys.modules, "cloudinary", fake_cloudinary)
    monkeypatch.setitem(sys.modules, "cloudinary.uploader", fake_uploader)

    sample = _make_sample_jpg(tmp_path / "originals" / "shelf_abc.jpg")
    url1 = file_storage.persist_image_url(sample, subdir="originals")
    url2 = file_storage.persist_image_url(sample, subdir="originals")

    assert url1 == "https://res.cloudinary.com/demo-cloud/image/upload/v1/retailsight/originals/shelf_abc.jpg"
    assert url2 == url1
    upload_calls = [c for c in calls if "upload" in c]
    assert len(upload_calls) == 1
    assert upload_calls[0]["kwargs"]["public_id"] == "retailsight/originals/shelf_abc"
    assert upload_calls[0]["kwargs"]["overwrite"] is False


def test_persist_image_url_handles_cloudinary_failure_gracefully(monkeypatch, tmp_path):
    monkeypatch.setattr(file_storage.settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_CLOUD_NAME", "demo-cloud")
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_API_KEY", "demo-key")
    monkeypatch.setattr(file_storage.settings, "CLOUDINARY_API_SECRET", "demo-secret")
    monkeypatch.setattr(file_storage, "_cloudinary_configured", False)
    monkeypatch.setattr(file_storage, "_cloudinary_url_cache", {})

    def failing_upload(*args, **kwargs):
        raise RuntimeError("network timeout")

    fake_uploader = types.SimpleNamespace(upload=failing_upload)
    fake_cloudinary = types.SimpleNamespace(config=lambda **kw: None, uploader=fake_uploader)
    monkeypatch.setitem(sys.modules, "cloudinary", fake_cloudinary)
    monkeypatch.setitem(sys.modules, "cloudinary.uploader", fake_uploader)

    sample = _make_sample_jpg(tmp_path / "comparisons" / "diff_123.jpg")
    url = file_storage.persist_image_url(sample, subdir="comparisons")
    assert url == "/uploads/comparisons/diff_123.jpg"


def test_resolve_upload_path_caches_https_urls(monkeypatch, tmp_path):
    monkeypatch.setattr(file_storage.settings, "UPLOAD_DIR", str(tmp_path))
    img_bytes = _make_sample_jpg(tmp_path / "tmp_src.jpg").read_bytes()

    class FakeResp:
        content = img_bytes

        def raise_for_status(self):
            return None

    fetch_count = 0

    def fake_get(url, timeout=15.0, follow_redirects=True):
        nonlocal fetch_count
        fetch_count += 1
        return FakeResp()

    monkeypatch.setattr(file_storage.httpx, "get", fake_get)

    remote_url = "https://res.cloudinary.com/demo-cloud/image/upload/v1/retailsight/annotated/sample.jpg"
    p1 = file_storage.resolve_upload_path(remote_url)
    p2 = file_storage.resolve_upload_path(remote_url)

    assert p1 is not None and p1.exists()
    assert p1 == p2
    assert fetch_count == 1
