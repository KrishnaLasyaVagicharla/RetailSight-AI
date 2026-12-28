import hashlib
import logging
from pathlib import Path
import re
import uuid
from fastapi import HTTPException, UploadFile, status
import httpx
from app.database.config import settings

logger = logging.getLogger("retailsight.storage")
_cloudinary_configured = False
_cloudinary_url_cache: dict[str, str] = {}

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
    for sub in ("originals", "annotated", "crops", "videos", "comparisons", "assistant", "references", "demo", "_cache"):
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


def upload_file_to_cloudinary(local_path: Path, subdir: str = "uploads") -> str | None:
    """Upload a local image file to Cloudinary when configured, returning its HTTPS URL or None on fallback."""
    global _cloudinary_configured
    if not settings.cloudinary_configured or not local_path.exists():
        return None

    cache_key = f"{subdir}:{local_path.resolve()}"
    if cache_key in _cloudinary_url_cache:
        return _cloudinary_url_cache[cache_key]

    try:
        import cloudinary  # type: ignore
        import cloudinary.uploader  # type: ignore

        if not _cloudinary_configured:
            cloudinary.config(
                cloud_name=settings.CLOUDINARY_CLOUD_NAME.strip(),
                api_key=settings.CLOUDINARY_API_KEY.strip(),
                api_secret=settings.CLOUDINARY_API_SECRET.strip(),
                secure=True,
            )
            _cloudinary_configured = True

        folder = (settings.CLOUDINARY_FOLDER or "retailsight").strip().strip("/")
        public_id = f"{folder}/{subdir}/{local_path.stem}" if folder else f"{subdir}/{local_path.stem}"

        result = cloudinary.uploader.upload(
            str(local_path),
            public_id=public_id,
            resource_type="image",
            overwrite=False,
            unique_filename=False,
            use_filename=True,
        )
        secure_url = result.get("secure_url") or result.get("url")
        if secure_url:
            _cloudinary_url_cache[cache_key] = secure_url
            return secure_url
        logger.warning("Cloudinary upload returned no secure_url for %s", local_path.name)
    except Exception as exc:
        logger.warning("Cloudinary upload failed for %s (%s); keeping local /uploads fallback.", local_path.name, exc)
    return None


def persist_image_url(local_path: Path, subdir: str) -> str:
    """Persist an image to Cloudinary if configured, otherwise return its local /uploads/... URL."""
    cloud_url = upload_file_to_cloudinary(local_path, subdir=subdir)
    return cloud_url or relative_upload_url(local_path)


def resolve_upload_path(url_or_path: str | None) -> Path | None:
    if not url_or_path:
        return None
    if url_or_path.startswith("http://") or url_or_path.startswith("https://"):
        ensure_storage_dirs()
        url_hash = hashlib.sha256(url_or_path.encode("utf-8")).hexdigest()[:16]
        ext = Path(url_or_path.split("?", 1)[0]).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            ext = ".jpg"
        cached = (settings.upload_path / "_cache" / f"{url_hash}{ext}").resolve()
        if cached.exists() and cached.stat().st_size > 0:
            return cached
        try:
            resp = httpx.get(url_or_path, timeout=15.0, follow_redirects=True)
            resp.raise_for_status()
            if resp.content:
                cached.write_bytes(resp.content)
                return cached
        except Exception as exc:
            logger.warning("Failed to fetch remote image %s (%s)", url_or_path, exc)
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
    return dest, persist_image_url(dest, subdir=subdir)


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
