from contextlib import asynccontextmanager
import secrets
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.detector import get_detector_status
from app.ai.langfuse_service import get_langfuse_status
from app.ai.rag_service import get_rag_status
from app.api import (
    alerts,
    analytics,
    assistant,
    auth,
    cctv,
    comparisons,
    dashboard,
    expiry,
    inventory,
    monitoring,
    notifications,
    pricing,
    products,
    real_cctv,
    reports,
    restocking,
    settings as settings_api,
    stores,
    tasks,
    users,
)
from app.api.assistant import chat_with_assistant
from app.api.deps import get_current_user
from app.api.monitoring import analyze_image
from app.database.config import settings
from app.database.migrations import apply_safe_migrations
from app.database.mongo import get_mongo_status
from app.database.seed import seed_database
from app.database.session import Base, SessionLocal, engine, get_db
from app.services.real_cctv_service import camera_manager
from app.models import models  # noqa: F401
from app.models.models import User
from app.monitoring.metrics import BACKEND_HEALTH_STATUS, PrometheusMiddleware, metrics_response
from app.utils.file_storage import ensure_storage_dirs


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_storage_dirs()
    Base.metadata.create_all(bind=engine)
    apply_safe_migrations(engine)
    db = SessionLocal()
    try:
        seed_database(db)
        if settings.SEED_DEMO_DATA:
            cctv.ensure_demo_cctv_data(db)
    finally:
        db.close()
    BACKEND_HEALTH_STATUS.set(1)
    yield
    camera_manager.stop_all()


app = FastAPI(
    title="RetailSight AI API",
    description="Smart Retail Shelf Monitoring and Product Recognition — See. Detect. Analyze. Improve.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(PrometheusMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

ensure_storage_dirs()
app.mount("/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads")
# NOTE: /reports is intentionally NOT mounted publicly; PDF downloads require authenticated /api/reports/{id}/download.

for router in (
    auth.router,
    dashboard.router,
    stores.router,
    products.router,
    inventory.router,
    monitoring.router,
    cctv.router,
    real_cctv.router,
    notifications.router,
    comparisons.router,
    assistant.router,
    restocking.router,
    expiry.router,
    pricing.router,
    alerts.router,
    tasks.router,
    analytics.router,
    reports.router,
    users.router,
    settings_api.router,
):
    app.include_router(router)


@app.get("/health")
@app.get("/api/health")
def health_check():
    BACKEND_HEALTH_STATUS.set(1)
    # TEMPORARY DIAGNOSTIC: verify live SQLAlchemy dialect & connectivity; remove after Render verification.
    connection_ok = False
    connection_error: str | None = None
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        connection_ok = True
    except Exception as exc:
        connection_error = type(exc).__name__

    db_info = {
        "sqlite": "connected",
        "engine": engine.dialect.name,
        "connection_ok": connection_ok,
        "mongodb": get_mongo_status(),
    }
    if connection_error:
        db_info["connection_error"] = connection_error

    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "tagline": "See. Detect. Analyze. Improve.",
        "environment": settings.ENVIRONMENT,
        "database": db_info,
        "ai": {
            "provider": settings.active_ai_provider,
            "detector": get_detector_status()["active_engine"],
            "rag_ready": get_rag_status()["ready"],
            "langfuse_active": get_langfuse_status()["active"],
        },
    }


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics(authorization: str | None = Header(default=None)):
    expected = (settings.METRICS_AUTH_TOKEN or "").strip()
    if expected or settings.ENVIRONMENT.lower() == "production":
        scheme, _, token = (authorization or "").partition(" ")
        if (
            not expected
            or scheme.lower() != "bearer"
            or not secrets.compare_digest(token.strip(), expected)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing metrics bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )
    return metrics_response()


@app.post("/upload", status_code=201)
async def upload_shelf_image(
    file: UploadFile = File(...),
    store_id: int = Form(default=1),
    shelf_id: int | None = Form(default=None),
    source_type: str = Form(default="image"),
    run_ocr: bool = Form(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Canonical /upload endpoint delegating to the Shelf Monitoring analysis pipeline."""
    return await analyze_image(
        file=file,
        store_id=store_id,
        shelf_id=shelf_id,
        source_type=source_type,
        run_ocr=run_ocr,
        db=db,
        current_user=current_user,
    )


@app.post("/chat")
async def chat_endpoint(
    message: str = Form(...),
    session_id: str | None = Form(default=None),
    language: str = Form(default="en"),
    inspection_id: int | None = Form(default=None),
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Canonical /chat endpoint delegating to the RAG AI Assistant pipeline."""
    return await chat_with_assistant(
        message=message,
        session_id=session_id,
        language=language,
        inspection_id=inspection_id,
        image=image,
        db=db,
        current_user=current_user,
    )
