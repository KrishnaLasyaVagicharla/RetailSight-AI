"""OCR service with EasyOCR/Tesseract integration and transparent fallback + regex extractors."""
from __future__ import annotations
from datetime import date, datetime
from pathlib import Path
import re
import shutil
from typing import Any
from app.database.config import settings

_easyocr_reader = None
_easyocr_attempted = False


def _resolve_easyocr_model_dir() -> Path:
    project_dir = Path(__file__).resolve().parents[3] / "models" / "easyocr"
    if project_dir.exists() and len(list(project_dir.glob("*.pth"))) >= 2:
        return project_dir
    return Path.home() / ".EasyOCR" / "model"


def get_ocr_status() -> dict[str, Any]:
    pref = (settings.OCR_ENGINE or "auto").lower()
    has_easyocr = False
    easyocr_error = None
    has_tesseract = False
    easyocr_model_dir = _resolve_easyocr_model_dir()
    easyocr_weights = [f.name for f in easyocr_model_dir.glob("*.pth")] if easyocr_model_dir.exists() else []
    easyocr_cached = len(easyocr_weights) >= 2

    if pref != "disabled":
        try:
            import easyocr  # noqa: F401
            has_easyocr = True
        except Exception as exc:
            has_easyocr = False
            easyocr_error = str(exc)
        try:
            import pytesseract  # noqa: F401
            if shutil.which("tesseract"):
                has_tesseract = True
        except Exception:
            has_tesseract = False

    active = "unavailable"
    if pref == "easyocr" and has_easyocr:
        active = "easyocr"
    elif pref == "tesseract" and has_tesseract:
        active = "tesseract"
    elif pref == "auto":
        if has_easyocr:
            active = "easyocr"
        elif has_tesseract:
            active = "tesseract"

    return {
        "configured": pref,
        "active_engine": active,
        "easyocr_installed": has_easyocr,
        "easyocr_weights_cached": easyocr_cached,
        "easyocr_model_dir": str(easyocr_model_dir),
        "easyocr_weights": sorted(easyocr_weights),
        "easyocr_error": easyocr_error,
        "tesseract_available": has_tesseract,
        "setup_hint": (
            None
            if active != "unavailable"
            else (
                f"EasyOCR failed to import: {easyocr_error}"
                if easyocr_error
                else "Install EasyOCR (`pip install easyocr torchvision scikit-image`) or Tesseract OCR to enable automated label, expiry, and price-tag OCR."
            )
        ),
    }


def _get_easyocr_reader():
    global _easyocr_reader, _easyocr_attempted
    if _easyocr_attempted:
        return _easyocr_reader
    _easyocr_attempted = True
    try:
        import easyocr  # type: ignore

        langs = [l.strip() for l in (settings.OCR_LANGUAGES or "en").split(",") if l.strip()]
        model_dir = _resolve_easyocr_model_dir()
        cached = model_dir.exists() and len(list(model_dir.glob("*.pth"))) >= 2
        _easyocr_reader = easyocr.Reader(
            langs or ["en"],
            gpu=False,
            model_storage_directory=str(model_dir),
            download_enabled=not cached,
            verbose=False,
        )
    except Exception:
        _easyocr_reader = None
    return _easyocr_reader


def _preprocess_for_ocr(image_path: str | Path, upscale_small: bool = True):
    """Upscale tiny product/bottle crops and apply gentle CLAHE contrast enhancement for OCR."""
    import cv2
    import numpy as np

    img = cv2.imread(str(image_path))
    if img is None:
        return None
    h, w = img.shape[:2]
    if upscale_small and (w < 160 or h < 160):
        target_min = 240.0
        scale = min(4.0, max(2.0, target_min / max(min(w, h), 1)))
        img = cv2.resize(img, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))), interpolation=cv2.INTER_CUBIC)
    elif upscale_small and max(w, h) < 900:
        scale = min(2.0, 1280.0 / max(w, h))
        if scale > 1.15:
            img = cv2.resize(img, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))), interpolation=cv2.INTER_CUBIC)

    # Mild local contrast boost (helps white/reflective bottle labels & shelf signage)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    l_enh = clahe.apply(l_ch)
    merged = cv2.merge((l_enh, a_ch, b_ch))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def extract_text_from_image(image_path: str | Path, upscale_small: bool = True) -> dict[str, Any]:
    status = get_ocr_status()
    engine = status["active_engine"]
    path_str = str(image_path)

    if engine == "easyocr":
        reader = _get_easyocr_reader()
        if reader is not None:
            try:
                # Prefer preprocessed numpy array for better small-label readability
                ocr_input: Any = _preprocess_for_ocr(path_str, upscale_small=upscale_small)
                if ocr_input is None:
                    ocr_input = path_str
                raw = reader.readtext(ocr_input)
                blocks = [
                    {
                        "text": item[1].strip(),
                        "confidence": round(float(item[2]), 3),
                    }
                    for item in raw
                    if item[1].strip() and float(item[2]) >= 0.25
                ]
                full_text = "\n".join(b["text"] for b in blocks)
                return {
                    "engine": "easyocr",
                    "available": True,
                    "full_text": full_text,
                    "blocks": blocks,
                    "prices": extract_prices(full_text),
                    "dates": extract_dates(full_text),
                }
            except Exception as exc:
                return {
                    "engine": "easyocr_error",
                    "available": False,
                    "full_text": "",
                    "blocks": [],
                    "prices": [],
                    "dates": [],
                    "message": f"EasyOCR failed: {exc}",
                }

    if engine == "tesseract":
        try:
            import pytesseract  # type: ignore
            from PIL import Image

            img = Image.open(path_str)
            full_text = pytesseract.image_to_string(img).strip()
            blocks = [{"text": line.strip(), "confidence": 0.75} for line in full_text.splitlines() if line.strip()]
            return {
                "engine": "tesseract",
                "available": True,
                "full_text": full_text,
                "blocks": blocks,
                "prices": extract_prices(full_text),
                "dates": extract_dates(full_text),
            }
        except Exception as exc:
            return {
                "engine": "tesseract_error",
                "available": False,
                "full_text": "",
                "blocks": [],
                "prices": [],
                "dates": [],
                "message": f"Tesseract OCR failed: {exc}",
            }

    return {
        "engine": "unavailable",
        "available": False,
        "full_text": "",
        "blocks": [],
        "prices": [],
        "dates": [],
        "message": status["setup_hint"],
    }


def extract_prices(text: str) -> list[float]:
    if not text:
        return []
    patterns = [
        r"(?:₹|Rs\.?|INR|MRP\.?|\$)\s*(\d{1,5}(?:[.,]\d{1,2})?)",
        r"\b(\d{1,5}\.\d{2})\b",
    ]
    found: list[float] = []
    for pat in patterns:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            raw = m.group(1).replace(",", "")
            try:
                val = float(raw)
                if 0 < val < 50000 and val not in found:
                    found.append(round(val, 2))
            except ValueError:
                pass
    return found


def extract_dates(text: str) -> dict[str, str | None]:
    if not text:
        return {"manufacturing_date": None, "expiry_date": None}

    date_pat = r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}|[A-Za-z]{3,9}\s+\d{4})"

    def _parse(raw: str) -> str | None:
        raw = raw.strip()
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%Y-%m-%d", "%Y/%m/%d", "%b %Y", "%B %Y"):
            try:
                dt = datetime.strptime(raw, fmt)
                return dt.date().isoformat()
            except ValueError:
                continue
        return None

    mfg = None
    exp = None
    for m in re.finditer(r"(?:MFG|MFD|PACKED|PKD)[:.\s]*" + date_pat, text, flags=re.IGNORECASE):
        mfg = _parse(m.group(1))
        if mfg:
            break
    for m in re.finditer(r"(?:EXP|EXPIRY|BEST\s*BEFORE|BB|USE\s*BY)[:.\s]*" + date_pat, text, flags=re.IGNORECASE):
        exp = _parse(m.group(1))
        if exp:
            break

    if not exp:
        all_dates = []
        for m in re.finditer(date_pat, text):
            parsed = _parse(m.group(1))
            if parsed:
                all_dates.append(parsed)
        if all_dates:
            all_dates.sort()
            exp = all_dates[-1]
            if len(all_dates) >= 2 and not mfg:
                mfg = all_dates[0]

    return {"manufacturing_date": mfg, "expiry_date": exp}


def compare_label_to_product(ocr_text: str, product_name: str, brand: str = "") -> dict[str, Any]:
    if not ocr_text.strip():
        return {"match_score": None, "status": "no_ocr_text", "differences": ["No OCR text available to compare."]}
    ocr_tokens = set(re.findall(r"[a-z0-9]+", ocr_text.lower()))
    target_tokens = set(re.findall(r"[a-z0-9]+", f"{brand} {product_name}".lower()))
    if not target_tokens:
        return {"match_score": None, "status": "no_target", "differences": []}
    overlap = ocr_tokens & target_tokens
    missing = sorted(target_tokens - ocr_tokens)
    score = round(len(overlap) / len(target_tokens), 2)
    status = "matched" if score >= 0.7 else ("partial_match" if score >= 0.35 else "mismatch")
    return {
        "match_score": score,
        "status": status,
        "matched_tokens": sorted(overlap),
        "missing_tokens": missing,
    }
