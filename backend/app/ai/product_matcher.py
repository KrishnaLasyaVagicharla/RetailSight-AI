"""Zero-hallucination catalog product & shelf matching using visual similarity and OCR.

- Never invents brand names, product SKUs, or shelf identifiers.
- Returns `Unknown / Needs Review` when match confidence is below threshold.
- Read-only against inventory records (never mutates stock quantities).
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import cv2
import numpy as np

from app.utils.file_storage import resolve_upload_path

VISUAL_MATCH_THRESHOLD = 0.62
OCR_MATCH_THRESHOLD = 0.50
SHELF_OCR_THRESHOLD = 0.55

_STOPWORDS = {"the", "and", "for", "with", "pack", "box", "bottle", "bar", "tube", "pouch", "carton", "packet", "ml", "g", "kg", "l"}


def _tokenize(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", (text or "").lower()))
    return {t for t in tokens if len(t) >= 2 and t not in _STOPWORDS}


def _compute_visual_signature(img_bgr: np.ndarray) -> dict[str, Any] | None:
    if img_bgr is None or img_bgr.size == 0:
        return None
    resized = cv2.resize(img_bgr, (256, 256))
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)

    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    orb = cv2.ORB_create(nfeatures=250)
    _, desc = orb.detectAndCompute(gray, None)
    return {"hist": hist, "desc": desc}


def _compare_signatures(crop_sig: dict[str, Any], ref_sig: dict[str, Any]) -> float:
    # 1. Color histogram correlation [0..1]
    corr = float(cv2.compareHist(crop_sig["hist"], ref_sig["hist"], cv2.HISTCMP_CORREL))
    hist_score = max(0.0, min(1.0, (corr + 1.0) / 2.0))

    # 2. ORB local feature matching score [0..1]
    orb_score = 0.0
    d1, d2 = crop_sig.get("desc"), ref_sig.get("desc")
    if d1 is not None and d2 is not None and len(d1) >= 8 and len(d2) >= 8:
        try:
            bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
            matches = bf.knnMatch(d1, d2, k=2)
            good = [m for pair in matches if len(pair) == 2 for m, n in [pair] if m.distance < 0.78 * n.distance]
            orb_score = min(1.0, len(good) / max(15.0, min(len(d1), len(d2)) * 0.25))
        except Exception:
            orb_score = 0.0
        return round(0.45 * hist_score + 0.55 * orb_score, 3)

    # Without usable keypoints, rely strictly on color correlation discounted slightly
    return round(hist_score * 0.78, 3)


def build_product_reference_index(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Precompute visual signatures (only for products that have local reference images) + text tokens."""
    indexed: list[dict[str, Any]] = []
    for p in products:
        sig = None
        img_url = p.get("image_url")
        if img_url:
            abs_path = resolve_upload_path(img_url)
            if abs_path and abs_path.exists():
                ref_img = cv2.imread(str(abs_path))
                if ref_img is not None:
                    sig = _compute_visual_signature(ref_img)
        indexed.append({
            **p,
            "visual_sig": sig,
            "tokens": _tokenize(f"{p.get('name', '')} {p.get('brand', '')} {p.get('category', '')}"),
            "brand_tokens": _tokenize(p.get("brand", "")),
        })
    return indexed


def match_crop_to_catalog(
    crop_bgr: np.ndarray | None,
    ocr_text: str,
    barcode_values: list[str] | None,
    product_index: list[dict[str, Any]],
) -> dict[str, Any]:
    """Match a single detected product region to the store catalog conservatively."""
    if not product_index:
        return {
            "matched": False,
            "product_id": None,
            "product_name": None,
            "brand": None,
            "category": "Unknown / Needs Review",
            "match_method": "none",
            "match_confidence": 0.0,
        }

    # 1. Exact barcode or SKU match (highest reliability)
    if barcode_values:
        bc_set = {b.strip().lower() for b in barcode_values if b and b.strip()}
        for p in product_index:
            p_bc = (p.get("barcode") or "").strip().lower()
            p_sku = (p.get("sku") or "").strip().lower()
            if (p_bc and p_bc in bc_set) or (p_sku and p_sku in bc_set):
                return {
                    "matched": True,
                    "product_id": p["id"],
                    "product_name": p["name"],
                    "sku": p.get("sku"),
                    "brand": p.get("brand") or None,
                    "category": p.get("category") or "Unclassified",
                    "match_method": "barcode_sku",
                    "match_confidence": 0.98,
                }

    # 2. OCR text match against catalog names/brands/SKUs
    best_ocr_score = 0.0
    best_ocr_prod = None
    ocr_clean = (ocr_text or "").lower()
    ocr_tokens = _tokenize(ocr_text)
    if ocr_tokens:
        for p in product_index:
            p_sku = (p.get("sku") or "").lower()
            if p_sku and len(p_sku) >= 5 and p_sku in ocr_clean:
                best_ocr_score = 0.95
                best_ocr_prod = p
                break
            p_tokens = p["tokens"]
            if not p_tokens:
                continue
            overlap = len(ocr_tokens & p_tokens)
            if overlap == 0:
                continue
            brand_hit = bool(p["brand_tokens"] and (ocr_tokens & p["brand_tokens"]))
            score = (overlap / len(p_tokens)) * (0.95 if brand_hit else 0.78)
            if score > best_ocr_score:
                best_ocr_score = min(0.94, round(score, 3))
                best_ocr_prod = p

    # 3. Visual similarity match against products with uploaded reference images
    best_vis_score = 0.0
    best_vis_prod = None
    if crop_bgr is not None and crop_bgr.size > 0:
        crop_sig = _compute_visual_signature(crop_bgr)
        if crop_sig is not None:
            for p in product_index:
                if p.get("visual_sig") is None:
                    continue
                score = _compare_signatures(crop_sig, p["visual_sig"])
                if score > best_vis_score:
                    best_vis_score = score
                    best_vis_prod = p

    # Combine OCR + visual agreement when both point to the same product
    if (
        best_ocr_prod
        and best_vis_prod
        and best_ocr_prod["id"] == best_vis_prod["id"]
        and (best_ocr_score >= 0.35 or best_vis_score >= 0.45)
    ):
        combined = min(0.96, round(max(best_ocr_score, best_vis_score) * 0.75 + min(best_ocr_score, best_vis_score) * 0.35, 3))
        if combined >= 0.55:
            return {
                "matched": True,
                "product_id": best_ocr_prod["id"],
                "product_name": best_ocr_prod["name"],
                "sku": best_ocr_prod.get("sku"),
                "brand": best_ocr_prod.get("brand") or None,
                "category": best_ocr_prod.get("category") or "Unclassified",
                "match_method": "ocr+visual",
                "match_confidence": combined,
            }

    if best_ocr_prod and best_ocr_score >= OCR_MATCH_THRESHOLD:
        return {
            "matched": True,
            "product_id": best_ocr_prod["id"],
            "product_name": best_ocr_prod["name"],
            "sku": best_ocr_prod.get("sku"),
            "brand": best_ocr_prod.get("brand") or None,
            "category": best_ocr_prod.get("category") or "Unclassified",
            "match_method": "ocr_text",
            "match_confidence": best_ocr_score,
        }

    if best_vis_prod and best_vis_score >= VISUAL_MATCH_THRESHOLD:
        return {
            "matched": True,
            "product_id": best_vis_prod["id"],
            "product_name": best_vis_prod["name"],
            "sku": best_vis_prod.get("sku"),
            "brand": best_vis_prod.get("brand") or None,
            "category": best_vis_prod.get("category") or "Unclassified",
            "match_method": "visual_similarity",
            "match_confidence": best_vis_score,
        }

    return {
        "matched": False,
        "product_id": None,
        "product_name": None,
        "sku": None,
        "brand": None,
        "category": "Unknown / Needs Review",
        "match_method": "uncertain",
        "match_confidence": round(max(best_ocr_score, best_vis_score), 3),
    }


def identify_shelf_from_ocr(ocr_text: str, shelves: list[dict[str, Any]]) -> dict[str, Any]:
    """Attempt to identify a shelf from visible signage/label text read via OCR.

    Never guesses a shelf when OCR text is empty or below threshold.
    """
    if not ocr_text or not ocr_text.strip() or not shelves:
        return {"identified": False, "shelf_id": None, "shelf_name": None, "confidence": 0.0, "method": "none"}

    lower_ocr = ocr_text.lower()
    ocr_tokens = _tokenize(ocr_text)

    best_shelf = None
    best_score = 0.0
    best_method = "none"

    for sh in shelves:
        code = (sh.get("code") or "").strip().lower()
        # Exact shelf code match (e.g., A1-SNK)
        if code and len(code) >= 4 and code in lower_ocr:
            return {
                "identified": True,
                "shelf_id": sh["id"],
                "shelf_name": sh["name"],
                "shelf_code": sh.get("code"),
                "confidence": 0.96,
                "method": "ocr_shelf_code",
            }
        target_tokens = _tokenize(f"{sh.get('name', '')} {sh.get('aisle', '')} {sh.get('section', '')}")
        if not target_tokens or not ocr_tokens:
            continue
        overlap = len(target_tokens & ocr_tokens)
        score = round(overlap / len(target_tokens), 3)
        if score > best_score:
            best_score = score
            best_shelf = sh
            best_method = "ocr_shelf_label"

    if best_shelf and best_score >= SHELF_OCR_THRESHOLD:
        return {
            "identified": True,
            "shelf_id": best_shelf["id"],
            "shelf_name": best_shelf["name"],
            "shelf_code": best_shelf.get("code"),
            "confidence": best_score,
            "method": best_method,
        }

    return {"identified": False, "shelf_id": None, "shelf_name": None, "confidence": best_score, "method": "uncertain"}


_PACKAGING_PATTERNS: list[tuple[str, str]] = [
    (r"\bbottles?\b", "Bottle"),
    (r"\bcartons?|tetra\s*pack\b", "Carton"),
    (r"\bpackets?|sachets?\b", "Packet"),
    (r"\bpouch(?:es)?\b", "Pouch"),
    (r"\bjars?\b", "Jar"),
    (r"\btubes?\b", "Tube"),
    (r"\bcans?|tins?\b", "Can"),
    (r"\bboxes?|box\b", "Box"),
    (r"\bbars?\b", "Bar"),
    (r"\bbags?\b", "Bag"),
    (r"\bpacks?\b", "Pack"),
]


def infer_packaging_type(*texts: str) -> str | None:
    """Infer packaging type ONLY when explicitly supported by label/OCR/catalog/class text."""
    combined = " ".join(t for t in texts if t).lower()
    if not combined:
        return None
    for pat, label in _PACKAGING_PATTERNS:
        if re.search(pat, combined):
            return label
    return None


def extract_location_from_ocr(ocr_text: str, shelves: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Extract aisle, rack, and shelf identifiers from visible OCR text without inventing values."""
    text = (ocr_text or "").strip()
    aisle = None
    rack = None
    shelf_label = None
    matched_shelf = {"identified": False, "shelf_id": None, "shelf_name": None, "confidence": 0.0, "method": "none"}

    if text:
        m_aisle = re.search(r"\baisle\s*[-#:]?\s*([A-Za-z0-9]{1,6})\b", text, flags=re.IGNORECASE)
        if m_aisle:
            aisle = f"Aisle {m_aisle.group(1).upper()}"
        m_rack = re.search(r"\b(?:rack|bay)\s*[-#:]?\s*([A-Za-z0-9-]{1,10})\b", text, flags=re.IGNORECASE)
        if m_rack:
            rack = f"Rack {m_rack.group(1).upper()}"
        m_shelf = re.search(r"\bshelf\s*[-#:]?\s*([A-Za-z0-9]{1,8})\b", text, flags=re.IGNORECASE)
        if m_shelf:
            shelf_label = f"Shelf {m_shelf.group(1).upper()}"

        if shelves:
            matched_shelf = identify_shelf_from_ocr(text, shelves)
            if matched_shelf.get("identified"):
                sh_obj = next((s for s in shelves if s["id"] == matched_shelf["shelf_id"]), None)
                if sh_obj:
                    aisle = aisle or (sh_obj.get("aisle") or None)
                    shelf_label = matched_shelf.get("shelf_name") or shelf_label

    return {
        "aisle": aisle,
        "rack": rack,
        "shelf_label": shelf_label,
        "shelf_match": matched_shelf,
        "source": "ocr" if any([aisle, rack, shelf_label, matched_shelf.get("identified")]) else "none",
    }
