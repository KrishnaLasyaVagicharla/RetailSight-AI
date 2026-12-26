import os
import sys
import tempfile
from pathlib import Path
import pytest

# Point to an isolated temporary SQLite database before importing app/main
_TMP_DB = Path(tempfile.gettempdir()) / "retailsight_pytest_suite.db"
if _TMP_DB.exists():
    _TMP_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB.as_posix()}"
os.environ["SEED_DEMO_DATA"] = "true"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(main.app) as c:
        yield c
    # Clean up temp DB after session
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{_TMP_DB}{suffix}")
        if p.exists():
            try:
                p.unlink()
            except Exception:
                pass


@pytest.fixture(scope="session")
def admin_headers(client):
    r = client.post("/api/auth/login", json={"email": "admin@retailsight.ai", "password": "Admin@123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def employee_headers(client):
    r = client.post("/api/auth/login", json={"email": "employee@retailsight.ai", "password": "Staff@123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
