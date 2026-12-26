from pathlib import Path
import re
import uuid
from fastapi import HTTPException, UploadFile, status
from app.database.config import settings

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/bmp",
    "image/jpg",
    "application/octet-stream",
}
ALLOWED_VIDEO_TYPES = {
    "video/mp4",
    "video/x-msvideo",
    "video/quicktime",
    "video/x-matroska",
    "video/webm",
    "application/octet-stream",
}


def ensure_storage_dirs() -> None:
    for sub in ("originals", "annotated", "crops", "videos", "comparisons", "assistant", "references", "demo"):
        (settings.upload_path / sub).mkdir(parents=True, exist_ok=True)
    settings.reports_path.mkdir(parents=True, exist_ok=True)


def safe_filename(original_name: str, allowed_exts: set[str], default_ext: str) -> str:
    ext = Path(original_name or "").suffix.lower()
    if ext not in allowed_exts:
        ext = default_ext
    stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(original_name or "file").stem)[:40]
    return f"{stem}_{uuid.uuid4().hex[:10]}{ext}"


def relative_upload_url(abs_path: Path) -> str:
    rel = abs_path.resolve().relative_to(settings.upload_path.resolve())
    return f"/uploads/{rel.as_posix()}"


def resolve_upload_path(url_or_path: str | None) -> Path | None:
    if not url_or_path:
        return None
    if url_or_path.startswith("/uploads/"):
        rel = url_or_path[len("/uploads/"):]
        candidate = (settings.upload_path / rel).resolve()
        if str(candidate).startswith(str(settings.upload_path.resolve())) and candidate.exists():
            return candidate
    p = Path(url_or_path)
    if p.is_absolute() and p.exists():
        return p
    candidate = (settings.upload_path / url_or_path.lstrip("/")).resolve()
    if str(candidate).startswith(str(settings.upload_path.resolve())) and candidate.exists():
        return candidate
    return None


async def save_upload_image(file: UploadFile, subdir: str = "originals") -> tuple[Path, str]:
    ensure_storage_dirs()
    ext = Path(file.filename or "").suffix.lower()
    if ext and ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}",
        )
    if file.content_type and file.content_type.lower() not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid image content type: {file.content_type}",
        )

    max_bytes = settings.MAX_IMAGE_SIZE_MB * 1024 * 1024
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds maximum allowed size of {settings.MAX_IMAGE_SIZE_MB} MB.",
        )

    # Verify actual image bytes using Pillow so disguised non-images are rejected
    try:
        from io import BytesIO
        from PIL import Image

        with Image.open(BytesIO(data)) as im:
            im.verify()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid or readable image.",
        )

    filename = safe_filename(file.filename or "image.jpg", ALLOWED_IMAGE_EXTENSIONS, ".jpg")
    dest = settings.upload_path / subdir / filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest, relative_upload_url(dest)


async def save_upload_video(file: UploadFile) -> tuple[Path, str]:
    ensure_storage_dirs()
    ext = Path(file.filename or "").suffix.lower()
    if ext and ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}",
        )
    max_bytes = settings.MAX_VIDEO_SIZE_MB * 1024 * 1024
    filename = safe_filename(file.filename or "video.mp4", ALLOWED_VIDEO_EXTENSIONS, ".mp4")
    dest = settings.upload_path / "videos" / filename
    total = 0
    with dest.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            total += len(chunk)
            if total > max_bytes:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Video exceeds maximum allowed size of {settings.MAX_VIDEO_SIZE_MB} MB.",
                )
            out.write(chunk)
    if total == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded video is empty.")
    return dest, relative_upload_url(dest)
