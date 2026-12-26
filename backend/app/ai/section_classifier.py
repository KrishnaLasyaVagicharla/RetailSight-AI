"""Pluggable automatic supermarket section classifier.

Engine priority:
1. Fine-tuned Ultralytics YOLO classification model (`SECTION_MODEL_PATH`) when configured & found.
2. Zero-shot neural vision-language classification using OpenAI CLIP
   (`openai/clip-vit-base-patch32`, MIT license) fused with OCR signage,
   matched catalog product categories, and YOLO object class priors.
3. Explicit camera-to-section mapping (only when visual/OCR evidence is insufficient).

Never fabricates certainty: returns `Unknown / Uncertain` when confidence is below threshold.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
from typing import Any

from app.database.config import settings

CLIP_MODEL_ID = "openai/clip-vit-base-patch32"

_section_model = None
_section_model_path = None
_section_attempted = False

_clip_model = None
_clip_processor = None
_clip_attempted = False

SECTION_PROMPTS: dict[str, list[str]] = {
    "Beverages": [
        "a supermarket shelf filled with juice bottles, soft drinks, soda, tea, and beverages",
        "a grocery store refrigerator door full of fruit juices and bottled drinks",
    ],
    "Snacks": [
        "a supermarket aisle stocked with potato chip bags, crackers, biscuits, and snack packets",
        "a grocery store shelf displaying chips, cookies, popcorn, and packaged snacks",
    ],
    "Dairy": [
        "a supermarket refrigerated cooler shelf with milk jugs, milk cartons, cheese, and dairy products",
        "a grocery store milk aisle with pasteurized milk, almond milk, yogurt, and butter",
    ],
    "Cosmetics": [
        "a supermarket shelf with shampoo bottles, skin care lotions, soap, and cosmetics",
        "a retail personal care aisle displaying hair care, beauty products, and toiletries",
    ],
    "Fruits & Vegetables": [
        "a supermarket produce section with fresh fruits and vegetables in crates",
        "a grocery store aisle displaying apples, bananas, leafy greens, and fresh produce",
    ],
    "Breakfast & Pantry": [
        "a supermarket shelf with cereal boxes, oats, cooking oil, pasta, and pantry staples",
        "a grocery store aisle stocked with breakfast food, grains, flour, and cooking essentials",
    ],
}

SECTION_KEYWORDS: dict[str, set[str]] = {
    "Beverages": {
        "beverage", "beverages", "drink", "drinks", "juice", "soda", "cola", "pepsi",
        "coca", "tea", "coffee", "water", "lemonade", "smoothie", "squash", "syrup",
    },
    "Snacks": {
        "snack", "snacks", "chips", "crisps", "popcorn", "namkeen", "mixture",
        "biscuit", "biscuits", "cookie", "cookies", "cracker", "crackers", "wafer",
        "chocolate", "lays", "parle", "britannia", "nachos", "pretzel",
    },
    "Dairy": {
        "dairy", "milk", "cheese", "butter", "yogurt", "curd", "paneer", "cream",
        "ghee", "amul", "lactaid", "almond", "milkshake", "kefir",
    },
    "Cosmetics": {
        "cosmetic", "cosmetics", "skincare", "skin care", "hair care", "shampoo",
        "conditioner", "lotion", "moisturizer", "serum", "makeup", "lip", "soap",
        "body wash", "deodorant", "toothpaste", "personal care", "dove", "dettol",
    },
    "Fruits & Vegetables": {
        "fruit", "fruits", "vegetable", "vegetables", "produce", "fresh", "apple",
        "banana", "orange", "tomato", "potato", "onion", "lettuce", "broccoli",
        "carrot", "spinach", "grape", "mango", "cabbage",
    },
    "Breakfast & Pantry": {
        "breakfast", "cereal", "oats", "flakes", "kellogg", "pasta", "noodle",
        "rice", "flour", "atta", "oil", "sugar", "salt", "spice", "masala", "pantry",
    },
}

COCO_TO_SECTION: dict[str, str] = {
    "apple": "Fruits & Vegetables",
    "banana": "Fruits & Vegetables",
    "orange": "Fruits & Vegetables",
    "broccoli": "Fruits & Vegetables",
    "carrot": "Fruits & Vegetables",
    "bottle": "Beverages",
    "wine glass": "Beverages",
    "cup": "Beverages",
    "donut": "Snacks",
    "cake": "Snacks",
    "sandwich": "Snacks",
    "bowl": "Breakfast & Pantry",
}

CATEGORY_TO_SECTION: dict[str, str] = {
    "beverages": "Beverages",
    "drinks": "Beverages",
    "dairy": "Dairy",
    "snacks": "Snacks",
    "biscuits": "Snacks",
    "personal care": "Cosmetics",
    "cosmetics": "Cosmetics",
    "breakfast": "Breakfast & Pantry",
    "cooking essentials": "Breakfast & Pantry",
    "pantry": "Breakfast & Pantry",
    "fruits": "Fruits & Vegetables",
    "vegetables": "Fruits & Vegetables",
    "produce": "Fruits & Vegetables",
}


def _is_clip_cached() -> bool:
    cache_root = Path.home() / ".cache" / "huggingface" / "hub" / f"models--{CLIP_MODEL_ID.replace('/', '--')}"
    return cache_root.exists() and any(cache_root.rglob("*.safetensors")) or (cache_root.exists() and any(cache_root.rglob("*.bin")))


def get_section_classifier_status() -> dict[str, Any]:
    path_str = getattr(settings, "SECTION_MODEL_PATH", "") or ""
    custom_exists = bool(path_str.strip() and Path(path_str.strip()).exists())
    has_transformers = False
    try:
        import transformers  # noqa: F401
        has_transformers = True
    except Exception:
        has_transformers = False

    clip_cached = _is_clip_cached()
    if custom_exists:
        active_mode = "yolo_classifier"
    elif has_transformers and clip_cached:
        active_mode = "clip_zero_shot+fusion"
    else:
        active_mode = "multi_signal_fusion"

    return {
        "custom_model_configured": bool(path_str.strip()),
        "custom_model_found": custom_exists,
        "transformers_installed": has_transformers,
        "clip_model": CLIP_MODEL_ID,
        "clip_cached": clip_cached,
        "active_mode": active_mode,
        "supported_sections": list(SECTION_KEYWORDS.keys()),
    }


def _load_section_model():
    global _section_model, _section_model_path, _section_attempted
    path_str = (getattr(settings, "SECTION_MODEL_PATH", "") or "").strip()
    if not path_str or not Path(path_str).exists():
        return None
    if _section_attempted and _section_model_path == path_str:
        return _section_model
    _section_attempted = True
    _section_model_path = path_str
    try:
        from ultralytics import YOLO  # type: ignore
        _section_model = YOLO(path_str)
    except Exception:
        _section_model = None
    return _section_model


def _load_clip():
    global _clip_model, _clip_processor, _clip_attempted
    if _clip_attempted:
        return _clip_model, _clip_processor
    if not _is_clip_cached():
        return None, None
    _clip_attempted = True
    try:
        from transformers import CLIPModel, CLIPProcessor  # type: ignore
        _clip_model = CLIPModel.from_pretrained(CLIP_MODEL_ID, local_files_only=True)
        _clip_processor = CLIPProcessor.from_pretrained(CLIP_MODEL_ID, local_files_only=True)
        _clip_model.eval()
    except Exception:
        _clip_model = None
        _clip_processor = None
    return _clip_model, _clip_processor


def _predict_clip_sections(image_path: str | Path) -> dict[str, float]:
    """Run local cached CLIP zero-shot scoring across supported sections + a non-retail/blank distractor."""
    model, processor = _load_clip()
    if model is None or processor is None:
        return {}
    try:
        import numpy as np
        import torch
        from PIL import Image

        with Image.open(str(image_path)) as im:
            rgb = im.convert("RGB")

        # Skip blank / uniform / featureless images (no visual content to classify)
        arr = np.asarray(rgb, dtype=np.float32)
        if float(np.std(arr)) < 12.0:
            return {}

        sections = list(SECTION_PROMPTS.keys())
        flat_prompts: list[str] = []
        prompt_to_sec: list[str] = []
        for sec in sections:
            for pr in SECTION_PROMPTS[sec]:
                flat_prompts.append(pr)
                prompt_to_sec.append(sec)

        # Distractor prompts so non-retail or synthetic images do not get forced into a retail section
        distractors = [
            "a blank uniform wall, plain background, or solid colored rectangles",
            "an empty room or non-supermarket scene with no retail products",
        ]
        for d in distractors:
            flat_prompts.append(d)
            prompt_to_sec.append("__other__")

        inputs = processor(text=flat_prompts, images=rgb, return_tensors="pt", padding=True)
        with torch.no_grad():
            outputs = model(**inputs)
            probs = outputs.logits_per_image.softmax(dim=1)[0].tolist()

        agg: dict[str, float] = defaultdict(float)
        for sec, prob in zip(prompt_to_sec, probs):
            agg[sec] += float(prob)

        other_prob = agg.pop("__other__", 0.0)
        best_sec_prob = max(agg.values()) if agg else 0.0
        # If the image looks more like a blank/non-retail distractor than any retail section, abstain
        if other_prob >= best_sec_prob or best_sec_prob < 0.35:
            return {}
        return dict(agg)
    except Exception:
        return {}


def classify_section(
    image_path: str | Path | None = None,
    *,
    ocr_text: str = "",
    detections: list[dict[str, Any]] | None = None,
    camera_section: str = "",
) -> dict[str, Any]:
    """Classify the likely supermarket section transparently without inventing certainty."""
    # 1. Optional fine-tuned YOLO classification model
    model = _load_section_model()
    if model is not None and image_path is not None:
        try:
            preds = model.predict(source=str(image_path), verbose=False)
            if preds and hasattr(preds[0], "probs") and preds[0].probs is not None:
                top_idx = int(preds[0].probs.top1)
                top_conf = round(float(preds[0].probs.top1conf), 3)
                top_name = str(preds[0].names.get(top_idx, "Unknown"))
                if top_conf >= 0.45:
                    return {
                        "identified": True,
                        "section": top_name,
                        "confidence": top_conf,
                        "method": "yolo_classifier",
                        "evidence": [f"Model predicted {top_name} ({int(top_conf * 100)}%)"],
                    }
        except Exception:
            pass

    # 2. Signal fusion: CLIP zero-shot visual probabilities + OCR keywords + catalog + YOLO priors
    scores: dict[str, float] = defaultdict(float)
    evidence: dict[str, list[str]] = defaultdict(list)

    used_clip = False
    if image_path is not None and Path(image_path).exists():
        clip_scores = _predict_clip_sections(image_path)
        if clip_scores:
            used_clip = True
            top_sec, top_prob = max(clip_scores.items(), key=lambda kv: kv[1])
            for sec, prob in clip_scores.items():
                scores[sec] += prob * 0.90
            evidence[top_sec].append(f"CLIP zero-shot visual score: {int(top_prob * 100)}%")

    lower_ocr = (ocr_text or "").lower()
    ocr_tokens = set(re.findall(r"[a-z]+", lower_ocr))
    for sec, kws in SECTION_KEYWORDS.items():
        hits = []
        for kw in kws:
            if " " in kw:
                if kw in lower_ocr:
                    hits.append(kw)
            elif kw in ocr_tokens:
                hits.append(kw)
        if hits:
            scores[sec] += min(0.85, 0.35 + 0.22 * len(hits))
            evidence[sec].append(f"OCR keywords: {', '.join(sorted(hits)[:4])}")

    if detections:
        for det in detections:
            cat = (det.get("category") or "").strip().lower()
            lbl = (det.get("label") or "").strip().lower()
            if det.get("product_id") and cat in CATEGORY_TO_SECTION:
                sec = CATEGORY_TO_SECTION[cat]
                scores[sec] += 0.42
                evidence[sec].append(f"Catalog match: {det.get('label')}")
            elif lbl in COCO_TO_SECTION:
                sec = COCO_TO_SECTION[lbl]
                scores[sec] += 0.22
                evidence[sec].append(f"Object class: {det.get('label')}")

    if camera_section and camera_section.strip():
        cam_sec = camera_section.strip()
        scores[cam_sec] += 0.45
        evidence[cam_sec].append(f"Configured camera section mapping: {cam_sec}")

    if scores:
        best_sec, best_raw = max(scores.items(), key=lambda kv: kv[1])
        conf = round(min(0.96, best_raw), 2)
        min_thresh = 0.38 if used_clip else 0.35
        if conf >= min_thresh:
            return {
                "identified": True,
                "section": best_sec,
                "confidence": conf,
                "method": "clip_zero_shot+fusion" if used_clip else "multi_signal_fusion",
                "evidence": evidence[best_sec][:4],
            }

    # 3. Fallback strictly to explicit admin-configured camera-to-section mapping if present
    if camera_section and camera_section.strip():
        return {
            "identified": True,
            "section": camera_section.strip(),
            "confidence": 1.0,
            "method": "camera_mapping",
            "evidence": [f"Configured camera section mapping: {camera_section.strip()}"],
        }

    return {
        "identified": False,
        "section": "Unknown / Uncertain",
        "confidence": 0.0,
        "method": "none",
        "evidence": ["Insufficient OCR, catalog, or visual model evidence to determine section."],
    }
