from functools import lru_cache
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "RetailSight AI"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "retailsight-dev-secret-change-in-production-9f8a7b6c5d4e3f2a"
    JWT_SECRET_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"
    METRICS_AUTH_TOKEN: str = ""

    # SQLite (default local fallback) & MongoDB
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'retailsight.db').as_posix()}"
    MONGODB_URI: str = ""
    MONGODB_DB_NAME: str = "retailsight_ai"

    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")
    REPORTS_DIR: str = str(BACKEND_DIR / "reports")
    MAX_IMAGE_SIZE_MB: int = 15
    MAX_VIDEO_SIZE_MB: int = 100

    # Cloudinary Persistent Media Storage (optional; falls back to local /uploads when unset)
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""
    CLOUDINARY_FOLDER: str = "retailsight"

    # RAG: HuggingFace Embeddings & FAISS
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    FAISS_INDEX_PATH: str = str(BACKEND_DIR / "faiss_index")
    RAG_TOP_K: int = 4

    # Groq Cloud API
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    # Optional Groq pricing per 1M tokens (USD) for cost estimation in Prometheus/Grafana.
    # Leave at 0.0 to disable cost calculation instead of guessing unverified rates.
    GROQ_INPUT_COST_PER_1M_USD: float = 0.0
    GROQ_OUTPUT_COST_PER_1M_USD: float = 0.0

    # Langfuse Tracing (optional)
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"

    # Computer Vision
    YOLO_MODEL_PATH: str = ""
    YOLO_CONFIDENCE_THRESHOLD: float = 0.25
    ENABLE_DAMAGE_MODEL: bool = False
    DAMAGE_MODEL_PATH: str = ""

    # OCR
    OCR_ENGINE: str = "auto"  # auto, easyocr, tesseract, disabled
    OCR_LANGUAGES: str = "en"

    # Multimodal VLM / LLM
    AI_PROVIDER: str = "auto"  # auto, groq, gemini, openai, ollama, local
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llava"

    # Password Reset & Optional SMTP Email Delivery
    PASSWORD_RESET_EXPIRE_MINUTES: int = 15
    PASSWORD_RESET_URL_BASE: str = "http://localhost:5173"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True

    # Real RTSP CCTV Integration
    CAMERA_CREDENTIAL_KEY: str = ""
    RTSP_CONNECT_TIMEOUT_MS: int = 8000
    RTSP_DEFAULT_FRAME_INTERVAL_SEC: int = 30
    RTSP_EVENT_COOLDOWN_SEC: int = 300
    RTSP_ARRANGEMENT_CHANGE_THRESHOLD: float = 14.0
    SECTION_MODEL_PATH: str = ""

    SEED_DEMO_DATA: bool = True

    @model_validator(mode="after")
    def _sync_jwt_secret(self):
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = "postgresql://" + self.DATABASE_URL[len("postgres://"):]
        if self.JWT_SECRET_KEY and not self.SECRET_KEY.startswith("retailsight-dev-secret"):
            pass
        elif self.JWT_SECRET_KEY:
            self.SECRET_KEY = self.JWT_SECRET_KEY
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        return p

    @property
    def reports_path(self) -> Path:
        p = Path(self.REPORTS_DIR)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        return p

    @property
    def faiss_path(self) -> Path:
        p = Path(self.FAISS_INDEX_PATH)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        return p

    @property
    def cloudinary_configured(self) -> bool:
        return bool(
            self.CLOUDINARY_CLOUD_NAME.strip()
            and self.CLOUDINARY_API_KEY.strip()
            and self.CLOUDINARY_API_SECRET.strip()
        )

    @property
    def active_ai_provider(self) -> str:
        pref = (self.AI_PROVIDER or "auto").lower()
        if pref == "local":
            return "local"
        if pref == "groq" and self.GROQ_API_KEY:
            return "groq"
        if pref == "gemini" and self.GEMINI_API_KEY:
            return "gemini"
        if pref == "openai" and self.OPENAI_API_KEY:
            return "openai"
        if pref == "ollama":
            return "ollama"
        if pref == "auto":
            if self.GROQ_API_KEY:
                return "groq"
            if self.GEMINI_API_KEY:
                return "gemini"
            if self.OPENAI_API_KEY:
                return "openai"
        return "local"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
