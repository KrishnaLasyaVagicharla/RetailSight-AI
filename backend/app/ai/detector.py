"""Object detection (YOLO + OpenCV shelf-region fallback) and shelf gap analysis."""
from __future__ import annotations
from pathlib import Path
import time
from typing import Any
import cv2
import numpy as np
from app.database.config import settings
from app.utils.file_storage import ensure_storage_dirs, relative_upload_url

_yolo_model = None
_yolo_model_path = None
_yolo_attempted = False


def get_detector_status() -> dict[str, Any]:
    has_ultralytics = False
    try:
        import ultralytics  # noqa: F401
        has_ultralytics = True
    except Exception:
        has_ultralytics = False

    custom_path = settings.YOLO_MODEL_PATH.strip()
    custom_exists = bool(custom_path and Path(custom_path).exists())
    default_local = Path(__file__).resolve().parents[3] / "models" / "yolov8n.pt"
    default_local_exists = default_local.exists()
    damage_exists = bool(settings.ENABLE_DAMAGE_MODEL and settings.DAMAGE_MODEL_PATH and Path(settings.DAMAGE_MODEL_PATH).exists())

    if has_ultralytics and custom_exists:
        active = "yolo_custom"
    elif has_ultralytics:
        active = "yolo_pretrained"
    else:
        active = "opencv_fallback"

    return {
        "active_engine": active,
        "ultralytics_installed": has_ultralytics,
        "custom_weights_configured": bool(custom_path),
        "custom_weights_found": custom_exists,
        "custom_weights_path": custom_path or None,
        "pretrained_weights_cached": default_local_exists,
        "pretrained_weights_path": str(default_local) if default_local_exists else None,
        "damage_model_available": damage_exists,
        "confidence_threshold": settings.YOLO_CONFIDENCE_THRESHOLD,
        "note": (
            "Using custom trained YOLO weights."
            if active == "yolo_custom"
            else (
                "Using generic pretrained YOLO (COCO classes only — cannot identify specific branded retail SKUs without custom weights)."
                if active == "yolo_pretrained"
                else "Ultralytics YOLO is not installed in this environment. Using OpenCV visual contour & empty-shelf gap analysis. Install `pip install ultralytics` to enable YOLO object detection."
            )
        ),
    }


def _resolve_default_yolo_path() -> str:
    configured = settings.YOLO_MODEL_PATH.strip()
    if configured:
        return configured
    local_weights = Path(__file__).resolve().parents[3] / "models" / "yolov8n.pt"
    if local_weights.exists():
        return str(local_weights)
    return "yolov8n.pt"


def _load_yolo():
    global _yolo_model, _yolo_model_path, _yolo_attempted
    target = _resolve_default_yolo_path()
    if _yolo_attempted and _yolo_model_path == target:
        return _yolo_model
    _yolo_attempted = True
    _yolo_model_path = target
    try:
        from ultralytics import YOLO  # type: ignore

        _yolo_model = YOLO(target)
    except Exception:
        _yolo_model = None
    return _yolo_model


def _zone_for_box(x1: int, y1: int, x2: int, y2: int, w: int, h: int) -> str:
    cx = (x1 + x2) / 2 / max(w, 1)
    cy = (y1 + y2) / 2 / max(h, 1)
    horiz = "Left" if cx < 0.33 else ("Right" if cx > 0.67 else "Center")
    vert = "Top" if cy < 0.33 else ("Bottom" if cy > 0.67 else "Middle")
    return f"{vert}-{horiz}"


def _detect_empty_spaces_opencv(img: np.ndarray) -> tuple[list[dict[str, Any]], float]:
    """Identify low-texture / visually empty shelf slots using adaptive + absolute grid vacancy analysis."""
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    edges = cv2.Canny(gray, 50, 150)

    # Grid-based shelf vacancy detection (3 rows x 5 cols)
    rows, cols = 3, 5
    cell_h = max(h // rows, 1)
    cell_w = max(w // cols, 1)

    cells: list[dict[str, Any]] = []
    for r in range(rows):
        for c in range(cols):
            x1 = c * cell_w
            y1 = r * cell_h
            x2 = w if c == cols - 1 else (c + 1) * cell_w
            y2 = h if r == rows - 1 else (r + 1) * cell_h
            # Sample inner 64% of each grid cell to avoid shelf-plank divider edges
            pad_x = max(2, int((x2 - x1) * 0.18))
            pad_y = max(2, int((y2 - y1) * 0.20))
            roi_gray = gray[y1 + pad_y:max(y1 + pad_y + 1, y2 - pad_y), x1 + pad_x:max(x1 + pad_x + 1, x2 - pad_x)]
            roi_edge = edges[y1 + pad_y:max(y1 + pad_y + 1, y2 - pad_y), x1 + pad_x:max(x1 + pad_x + 1, x2 - pad_x)]
            roi_sat = hsv[y1 + pad_y:max(y1 + pad_y + 1, y2 - pad_y), x1 + pad_x:max(x1 + pad_x + 1, x2 - pad_x), 1]
            edge_density = float(np.count_nonzero(roi_edge)) / max(roi_edge.size, 1)
            std_dev = float(np.std(roi_gray))
            mean_sat = float(np.mean(roi_sat))
            cells.append({
                "bbox": [int(x1), int(y1), int(x2), int(y2)],
                "edge_density": edge_density,
                "std_dev": std_dev,
                "mean_sat": mean_sat,
            })

    p75_edge = float(np.percentile([c["edge_density"] for c in cells], 75)) if cells else 0.05
    p75_std = float(np.percentile([c["std_dev"] for c in cells], 75)) if cells else 40.0

    empty_regions: list[dict[str, Any]] = []
    occupied_cells = 0
    total_cells = rows * cols

    for c in cells:
        x1, y1, x2, y2 = c["bbox"]
        ed = c["edge_density"]
        sd = c["std_dev"]
        sat = c["mean_sat"]
        # Absolute flat-gap OR adaptive low-detail/low-color void relative to the shelf's stocked regions (p75)
        # Tighter thresholds prevent normal narrow spacing between adjacent products from being flagged as empty gaps.
        is_abs_empty = ed < 0.025 and sd < 28.0
        is_rel_empty = (p75_edge > 0.045 and ed < p75_edge * 0.38 and sd < max(40.0, p75_std * 0.65) and sat < 58.0)
        if is_abs_empty or is_rel_empty:
            empty_regions.append(
                {
                    "label": "Potential Empty Space",
                    "category": "Empty Slot",
                    "confidence": round(min(0.95, max(0.48, 1.0 - ed * 12)), 2),
                    "bbox": c["bbox"],
                    "zone": _zone_for_box(x1, y1, x2, y2, w, h),
                    "edge_density": round(ed, 4),
                    "is_empty_region": True,
                }
            )
        else:
            occupied_cells += 1

    coverage_ratio = round(occupied_cells / max(total_cells, 1), 3)
    return empty_regions, coverage_ratio


def _analyze_shelf_organization(detections: list[dict[str, Any]], img_w: int, img_h: int) -> dict[str, Any]:
    """Measure spatial organization of detected item boxes (row alignment, overlap, and size consistency).

    Uses adaptive row clustering based on median detected item height and linear perspective
    baseline fitting so neatly aligned multi-tier shelves with slight camera angle are NOT
    falsely flagged as unorganized.
    """
    if len(detections) < 3:
        return {
            "is_unorganized": False,
            "organization_score": 100.0,
            "overlapping_pairs": 0,
            "misaligned_items": 0,
            "reason": "Too few detected items to evaluate rack organization.",
        }

    boxes = [d["bbox"] for d in detections]
    heights = [max(1, b[3] - b[1]) for b in boxes]
    med_item_h = float(np.median(heights))
    # Adaptive row threshold prevents merging adjacent rows on 5-6 tier coolers/racks
    row_thresh = max(18.0, min(img_h * 0.11, med_item_h * 0.55))

    # Cluster boxes into horizontal shelf tiers by center-y
    sorted_idx = sorted(range(len(boxes)), key=lambda i: (boxes[i][1] + boxes[i][3]) / 2.0)
    rows: list[list[int]] = []
    for idx in sorted_idx:
        cy = (boxes[idx][1] + boxes[idx][3]) / 2.0
        if not rows:
            rows.append([idx])
        else:
            prev_cy = float(np.mean([(boxes[i][1] + boxes[i][3]) / 2.0 for i in rows[-1]]))
            if abs(cy - prev_cy) <= row_thresh:
                rows[-1].append(idx)
            else:
                rows.append([idx])

    # 1. Vertical alignment jitter within rows (perspective-compensated via linear baseline fit when 3+ items)
    misaligned_items = 0
    row_jitters: list[float] = []
    for row in rows:
        if len(row) < 2:
            continue
        xs = np.array([(boxes[i][0] + boxes[i][2]) / 2.0 for i in row], dtype=np.float64)
        ys = np.array([boxes[i][3] for i in row], dtype=np.float64)

        if len(row) >= 3 and (xs.max() - xs.min()) > img_w * 0.15:
            # Fit a linear shelf-edge line to tolerate mild wide-angle perspective tilt
            slope, intercept = np.polyfit(xs, ys, 1)
            # Only accept mild shelf tilt (<= ~10 degrees across image width)
            if abs(slope) <= 0.18:
                expected_ys = slope * xs + intercept
            else:
                expected_ys = np.full_like(ys, float(np.median(ys)))
        else:
            expected_ys = np.full_like(ys, float(np.median(ys)))

        diffs = np.abs(ys - expected_ys) / max(img_h, 1)
        rel_item_thresh = max(0.032, (med_item_h / max(img_h, 1)) * 0.30)
        misaligned_items += int(np.sum(diffs > rel_item_thresh))
        # Use 90th percentile instead of absolute max so a single noisy box doesn't tank a full shelf
        row_jitters.append(float(np.percentile(diffs, 90)))

    # 2. Significant overlapping bounding boxes (tumbled/stacked/messy items; ignore slight tight-pack touch)
    overlapping_pairs = 0
    for i in range(len(boxes)):
        ax1, ay1, ax2, ay2 = boxes[i]
        a_area = max(1, (ax2 - ax1) * (ay2 - ay1))
        for j in range(i + 1, len(boxes)):
            bx1, by1, bx2, by2 = boxes[j]
            b_area = max(1, (bx2 - bx1) * (by2 - by1))
            ix1, iy1 = max(ax1, bx1), max(ay1, by1)
            ix2, iy2 = min(ax2, bx2), min(ay2, by2)
            inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
            if inter / min(a_area, b_area) > 0.22:
                overlapping_pairs += 1

    # 3. Aspect ratio variance within each row (catches genuinely mixed/tipped product orientations)
    aspect_stds = []
    for row in rows:
        if len(row) >= 3:
            aspects = [(boxes[i][2] - boxes[i][0]) / max(1, boxes[i][3] - boxes[i][1]) for i in row]
            aspect_stds.append(float(np.std(aspects)))

    mean_row_jitter = float(np.mean(row_jitters)) if row_jitters else 0.0
    max_aspect_std = max(aspect_stds) if aspect_stds else 0.0
    overlap_ratio = overlapping_pairs / max(1, len(boxes))

    penalty = (mean_row_jitter * 210.0) + (overlap_ratio * 95.0) + (max(0.0, max_aspect_std - 0.18) * 35.0)
    org_score = round(max(10.0, min(100.0, 100.0 - penalty)), 1)
    is_unorganized = org_score < 68.0 or overlap_ratio >= 0.18 or misaligned_items >= max(3, int(len(boxes) * 0.25))

    reasons = []
    if misaligned_items > 0:
        reasons.append(f"{misaligned_items} item(s) vertically misaligned along shelf rows")
    if overlapping_pairs > 0:
        reasons.append(f"{overlapping_pairs} overlapping/crowded item pair(s)")
    if max_aspect_std > 0.42:
        reasons.append("irregular product orientations/sizes on a shelf rack")

    return {
        "is_unorganized": is_unorganized,
        "organization_score": org_score,
        "overlapping_pairs": overlapping_pairs,
        "misaligned_items": misaligned_items,
        "reason": "; ".join(reasons) if reasons else "Shelf rows appear aligned.",
    }


def _flag_visual_outliers_with_mapping(
    img: np.ndarray,
    detections: list[dict[str, Any]],
) -> int:
    """When a shelf-product mapping exists but YOLO SKU weights are absent, flag strong visual color/size outliers as potential misplaced items."""
    if len(detections) < 4:
        return 0
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h_img, w_img = img.shape[:2]
    features: list[tuple[float, float]] = []
    for d in detections:
        x1, y1, x2, y2 = d["bbox"]
        roi = hsv[max(0, y1):min(h_img, y2), max(0, x1):min(w_img, x2)]
        mean_hue = float(np.mean(roi[:, :, 0])) if roi.size > 0 else 0.0
        rel_h = (y2 - y1) / max(h_img, 1)
        features.append((mean_hue, rel_h))

    med_hue = float(np.median([f[0] for f in features]))
    med_h = float(np.median([f[1] for f in features]))
    flagged = 0
    for idx, d in enumerate(detections):
        hue, rh = features[idx]
        hue_diff = min(abs(hue - med_hue), 180.0 - abs(hue - med_hue))
        h_diff_ratio = abs(rh - med_h) / max(med_h, 0.05)
        # Flag only clear visual outliers (capped conservatively so we don't over-flag)
        if (hue_diff > 42.0 and h_diff_ratio > 0.25) or hue_diff > 58.0:
            d["is_misplaced"] = True
            d["misplaced_reason"] = "Visual color/size outlier vs. mapped shelf baseline (Heuristic — verify)"
            flagged += 1
    return flagged


def _detect_items_opencv(img: np.ndarray) -> list[dict[str, Any]]:
    """Classical OpenCV region detector for packaged items when YOLO is unavailable.
    Never invents brand names or SKUs — labels items transparently as 'Unverified Item Region'.
    """
    h, w = img.shape[:2]
    scale = min(1.0, 960.0 / max(w, h))
    small = cv2.resize(img, (int(w * scale), int(h * scale))) if scale < 1.0 else img.copy()
    sh, sw = small.shape[:2]

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 45, 130)
    # Remove thin horizontal shelf plank lines spanning nearly full width before finding items
    horiz_k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, sw // 6), 1))
    horiz_lines = cv2.morphologyEx(edges, cv2.MORPH_OPEN, horiz_k)
    edges_clean = cv2.subtract(edges, horiz_lines)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(edges_clean, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    min_area = (sw * sh) * 0.0035
    max_area = (sw * sh) * 0.28
    boxes: list[tuple[int, int, int, int, float]] = []

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        aspect = bw / max(bh, 1)
        if aspect < 0.22 or aspect > 3.5:
            continue
        # Confidence reflects contour fill solidity (not neural SKU certainty)
        solidity = float(area) / max(bw * bh, 1)
        if solidity < 0.36:
            continue
        # Skip flat uniform regions (empty background slots)
        roi_gray = gray[y:y + bh, x:x + bw]
        roi_sat = cv2.cvtColor(small[y:y + bh, x:x + bw], cv2.COLOR_BGR2HSV)[:, :, 1]
        if float(np.std(roi_gray)) < 18.0 and float(np.mean(roi_sat)) < 25.0:
            continue
        rx1, ry1 = int(x / scale), int(y / scale)
        rx2, ry2 = int((x + bw) / scale), int((y + bh) / scale)
        boxes.append((rx1, ry1, rx2, ry2, min(0.79, round(0.45 + solidity * 0.34, 2))))

    # Simple NMS-like deduplication by IoU
    boxes.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    kept: list[tuple[int, int, int, int, float]] = []
    for cand in boxes:
        cx1, cy1, cx2, cy2, cconf = cand
        overlap = False
        for kx1, ky1, kx2, ky2, _ in kept:
            ix1, iy1 = max(cx1, kx1), max(cy1, ky1)
            ix2, iy2 = min(cx2, kx2), min(cy2, ky2)
            inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
            a1 = max(1, (cx2 - cx1) * (cy2 - cy1))
            a2 = max(1, (kx2 - kx1) * (ky2 - ky1))
            if inter / min(a1, a2) > 0.55:
                overlap = True
                break
        if not overlap:
            kept.append(cand)
        if len(kept) >= 40:
            break

    detections: list[dict[str, Any]] = []
    for x1, y1, x2, y2, conf in kept:
        detections.append(
            {
                "label": "Unverified Item Region",
                "category": "Pending Verification",
                "brand": None,
                "confidence": conf,
                "bbox": [x1, y1, x2, y2],
                "zone": _zone_for_box(x1, y1, x2, y2, w, h),
                "is_empty_region": False,
            }
        )
    return detections


def analyze_shelf_image(
    image_path: str | Path,
    run_ocr: bool = True,
    expected_categories: list[str] | None = None,
    catalog_products: list[dict[str, Any]] | None = None,
    shelves_catalog: list[dict[str, Any]] | None = None,
    camera_section: str = "",
    output_stem_suffix: str = "",
) -> dict[str, Any]:
    """Run product detection + empty space analysis + optional OCR + catalog matching + visual annotation."""
    t0 = time.perf_counter()
    ensure_storage_dirs()

    path = Path(image_path)
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError(f"Could not decode image at {image_path}")

    h, w = img.shape[:2]
    detections: list[dict[str, Any]] = []
    engine = "opencv_fallback"

    # Attempt YOLO first
    yolo = _load_yolo()
    if yolo is not None:
        try:
            is_custom = bool(settings.YOLO_MODEL_PATH.strip() and Path(settings.YOLO_MODEL_PATH.strip()).exists())
            engine = "yolo_custom" if is_custom else "yolo_pretrained"
            results = yolo.predict(source=img, conf=settings.YOLO_CONFIDENCE_THRESHOLD, verbose=False)
            for r in results:
                names = r.names
                for box in r.boxes:
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    conf = round(float(box.conf[0]), 3)
                    cls_id = int(box.cls[0])
                    cls_name = str(names.get(cls_id, f"class_{cls_id}"))
                    detections.append(
                        {
                            "label": cls_name.replace("_", " ").title(),
                            "category": cls_name.replace("_", " ").title(),
                            "brand": None,
                            "confidence": conf,
                            "bbox": [x1, y1, x2, y2],
                            "zone": _zone_for_box(x1, y1, x2, y2, w, h),
                            "is_empty_region": False,
                        }
                    )
        except Exception:
            engine = "opencv_fallback"
            detections = []

    if engine == "opencv_fallback":
        detections = _detect_items_opencv(img)

    # Empty space detection (always via OpenCV grid vacancy analysis)
    empty_regions, coverage_ratio = _detect_empty_spaces_opencv(img)

    # Save crops for detected objects, run OCR (full-frame + crops), and match against catalog
    from app.ai.ocr_service import get_ocr_status
    ocr_env_status = get_ocr_status()
    ocr_installed_engine = ocr_env_status["active_engine"]
    ocr_engine_used = "disabled"
    ocr_error_msg: str | None = None
    ocr_ran = False
    ocr_text_hits = 0
    full_frame_ocr_text = ""
    auto_shelf = {"identified": False, "shelf_id": None, "shelf_name": None, "confidence": 0.0, "method": "none"}

    product_index: list[dict[str, Any]] = []
    has_ref_images = False
    if catalog_products:
        from app.ai.product_matcher import build_product_reference_index, identify_shelf_from_ocr, match_crop_to_catalog
        product_index = build_product_reference_index(catalog_products)
        has_ref_images = any(p.get("visual_sig") is not None for p in product_index)

    if run_ocr:
        from app.ai.ocr_service import extract_text_from_image
        ocr_engine_used = ocr_installed_engine
        if ocr_installed_engine != "unavailable":
            ocr_ran = True
            frame_ocr = extract_text_from_image(path, upscale_small=True)
            if frame_ocr.get("available") is False and frame_ocr.get("message"):
                ocr_error_msg = str(frame_ocr.get("message"))
            full_frame_ocr_text = (frame_ocr.get("full_text") or "")[:1000]
            if full_frame_ocr_text.strip():
                ocr_text_hits += len(frame_ocr.get("blocks") or [full_frame_ocr_text])
            if shelves_catalog and full_frame_ocr_text:
                auto_shelf = identify_shelf_from_ocr(full_frame_ocr_text, shelves_catalog)

    # Save crops & run catalog matching (never invents names when uncertain)
    from app.ai.barcode_service import scan_codes_from_image
    from app.ai.product_matcher import infer_packaging_type
    for idx, det in enumerate(detections):
        det.setdefault("product_id", None)
        det.setdefault("ocr_text", "")
        if idx < 12:
            x1, y1, x2, y2 = det["bbox"]
            # Small padding around tight bottle/product boxes improves OCR & visual matching
            pad_x = max(2, int((x2 - x1) * 0.10))
            pad_y = max(2, int((y2 - y1) * 0.06))
            crop = img[max(0, y1 - pad_y):min(h, y2 + pad_y), max(0, x1 - pad_x):min(w, x2 + pad_x)]
            if crop.size > 0:
                crop_file = settings.upload_path / "crops" / f"{path.stem}{output_stem_suffix}_crop_{idx}.jpg"
                cv2.imwrite(str(crop_file), crop)
                det["crop_url"] = relative_upload_url(crop_file)

                crop_ocr = ""
                if run_ocr and ocr_engine_used not in ("disabled", "unavailable") and idx < 8:
                    from app.ai.ocr_service import extract_text_from_image
                    ocr_res = extract_text_from_image(crop_file, upscale_small=True)
                    if ocr_res.get("available") is False and ocr_res.get("message") and not ocr_error_msg:
                        ocr_error_msg = str(ocr_res.get("message"))
                    crop_ocr = ocr_res.get("full_text", "")[:240]
                    if crop_ocr.strip():
                        ocr_text_hits += 1
                    det["ocr_text"] = crop_ocr

                # Try lightweight barcode scan on first 4 crops
                bc_vals: list[str] = []
                if idx < 4 and catalog_products:
                    try:
                        bc_res = scan_codes_from_image(str(crop_file))
                        bc_vals = [c["value"] for c in bc_res.get("codes", []) if c.get("value")]
                    except Exception:
                        bc_vals = []

                if product_index and (crop_ocr or bc_vals or has_ref_images):
                    m = match_crop_to_catalog(crop, crop_ocr, bc_vals, product_index)
                    if m["matched"]:
                        det["product_id"] = m["product_id"]
                        det["product_sku"] = m.get("sku")
                        det["label"] = m["product_name"]
                        det["category"] = m["category"]
                        det["brand"] = m.get("brand")
                        det["packaging_type"] = infer_packaging_type(m["product_name"], crop_ocr, det.get("label", ""))
                        det["confidence"] = max(det["confidence"], m["match_confidence"])
                        det["match_method"] = m["match_method"]
                    else:
                        det["packaging_type"] = infer_packaging_type(crop_ocr, det.get("label", ""))
                        det["match_method"] = m["match_method"]
                        if engine == "opencv_fallback":
                            det["label"] = "Unknown / Needs Review"
                            det["category"] = "Unknown / Needs Review"
                else:
                    det["packaging_type"] = infer_packaging_type(crop_ocr, det.get("label", ""))
                    if engine == "opencv_fallback":
                        det["label"] = "Unknown / Needs Review"
                        det["category"] = "Unknown / Needs Review"
        else:
            if engine == "opencv_fallback":
                det["label"] = "Unknown / Needs Review"
                det["category"] = "Unknown / Needs Review"

        # Consistent flag across ALL engines: any detection without a verified catalog product_id needs review
        det["needs_review"] = det.get("product_id") is None

    # Derive summary counts strictly from the actual detection records so summary == detail always
    matched_count = sum(1 for d in detections if d.get("product_id") is not None)
    needs_review_count = sum(1 for d in detections if d.get("product_id") is None)

    # Mark potential misplaced ONLY when reference expected categories/mappings exist
    misplaced_count = 0
    if expected_categories and engine.startswith("yolo"):
        exp_lower = {c.lower() for c in expected_categories}
        for det in detections:
            cat = det["category"].lower()
            if cat not in ("pending verification", "unclassified") and not any(e in cat or cat in e for e in exp_lower):
                det["is_misplaced"] = True
                misplaced_count += 1
            else:
                det["is_misplaced"] = False
    elif expected_categories:
        # OpenCV fallback cannot identify brand names; check OCR text first, then visual outlier heuristic
        exp_lower = {c.lower() for c in expected_categories}
        for det in detections:
            det["is_misplaced"] = False
        misplaced_count = _flag_visual_outliers_with_mapping(img, detections)
    else:
        for det in detections:
            det["is_misplaced"] = False

    # Analyze shelf spatial organization (unorganized rack heuristic)
    org_analysis = _analyze_shelf_organization(detections, w, h)

    # Draw visual annotations
    annotated = img.copy()
    thickness = max(2, int(round(min(w, h) / 360)))
    font_scale = max(0.45, min(0.85, w / 1100))

    # Empty slots (amber/red dashed-style rectangle with semi-transparent tint)
    overlay = annotated.copy()
    for emp in empty_regions:
        x1, y1, x2, y2 = emp["bbox"]
        cv2.rectangle(overlay, (x1 + 3, y1 + 3), (x2 - 3, y2 - 3), (59, 68, 239), -1)  # BGR red
        cv2.rectangle(annotated, (x1 + 3, y1 + 3), (x2 - 3, y2 - 3), (59, 68, 239), thickness)
        cv2.putText(
            annotated,
            "Empty Space?",
            (x1 + 8, y1 + 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale * 0.9,
            (255, 255, 255),
            max(1, thickness - 1),
            cv2.LINE_AA,
        )
    annotated = cv2.addWeighted(overlay, 0.22, annotated, 0.78, 0)

    # Product detections (teal/emerald for matched/normal, orange for misplaced, purple for needs review)
    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        if det.get("is_misplaced"):
            color = (0, 140, 255)  # orange
        elif det.get("product_id"):
            color = (90, 175, 60)  # emerald/green for catalog-matched
        elif det.get("needs_review"):
            color = (169, 81, 120)  # Royal Plum (BGR) for Unknown / Needs Review
        else:
            color = (166, 184, 20)  # teal
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)
        text = f"{det['label'][:28]} {int(det['confidence'] * 100)}%"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.78, 1)
        ty = max(th + 8, y1)
        cv2.rectangle(annotated, (x1, ty - th - 8), (x1 + tw + 10, ty), color, -1)
        cv2.putText(
            annotated,
            text,
            (x1 + 5, ty - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale * 0.78,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    annotated_name = f"annotated_{path.stem}{output_stem_suffix}.jpg"
    annotated_path = settings.upload_path / "annotated" / annotated_name
    cv2.imwrite(str(annotated_path), annotated)

    # Determine shelf condition status honestly
    empty_count = len(empty_regions)
    is_unorganized = bool(org_analysis["is_unorganized"])
    partial_empty_count = 1 if (0.55 <= coverage_ratio < 0.80 and empty_count > 0) else 0
    if empty_count >= 5 or coverage_ratio < 0.55:
        condition = "Critical"
    elif empty_count >= 1 or coverage_ratio < 0.85 or misplaced_count > 0 or is_unorganized:
        condition = "Needs Attention"
    else:
        condition = "Good"

    # Build structured detected issues & actionable recommendations
    issues: list[dict[str, Any]] = []
    recommendations: list[str] = []

    if empty_count > 0:
        sev = "Critical" if empty_count >= 4 else ("High" if empty_count >= 2 else "Medium")
        zones_txt = ", ".join(sorted({e["zone"] for e in empty_regions})[:4])
        issues.append({
            "issue_type": "empty_gap",
            "title": "Empty Shelf Gap(s) Detected",
            "affected_count": empty_count,
            "severity": sev,
            "detection_method": "OpenCV Adaptive Vacancy Heuristic",
            "details": f"{empty_count} potential empty shelf zone(s) detected ({zones_txt}); visual coverage {int(coverage_ratio * 100)}%.",
            "recommended_action": "Restocking required: replenish missing products in the highlighted red zones.",
        })
        recommendations.append(
            f"Restocking required: replenish {empty_count} empty shelf gap(s) ({zones_txt})."
        )

    if misplaced_count > 0:
        method = "YOLO Category vs. Shelf Mapping" if engine.startswith("yolo") else "Shelf Mapping + OpenCV Visual Outlier Heuristic"
        issues.append({
            "issue_type": "misplaced_product",
            "title": "Potentially Misplaced Product(s)",
            "affected_count": misplaced_count,
            "severity": "High" if misplaced_count >= 2 else "Medium",
            "detection_method": method,
            "details": f"{misplaced_count} item(s) flagged in orange bounding boxes differ from expected shelf baseline ({', '.join(expected_categories or [])}).",
            "recommended_action": "Relocate flagged products to their correct shelf section after verifying SKU labels.",
        })
        recommendations.append(
            f"Relocate {misplaced_count} potentially misplaced product(s) to their designated shelf."
        )
    elif not expected_categories:
        issues.append({
            "issue_type": "manual_verification_required",
            "title": "Misplaced Check Requires Shelf Mapping",
            "affected_count": 0,
            "severity": "Info",
            "detection_method": "Mapping Guard",
            "details": "No Shelf-Product Mapping is configured for the selected shelf (or General Shelf selected), so misplaced items were not classified automatically.",
            "recommended_action": "Select a mapped shelf (e.g., A1-SNK or A2-DRY) or configure Shelf-Product Mappings in Settings → Store Management.",
        })

    if is_unorganized:
        affected_org = max(1, org_analysis["misaligned_items"] + org_analysis["overlapping_pairs"])
        issues.append({
            "issue_type": "unorganized_rack",
            "title": "Unorganized Shelf Arrangement",
            "affected_count": affected_org,
            "severity": "High" if org_analysis["organization_score"] < 50 else "Medium",
            "detection_method": "OpenCV Spatial Alignment Heuristic",
            "details": f"Organization score: {org_analysis['organization_score']}%. {org_analysis['reason']}.",
            "recommended_action": "Organize and rearrange products neatly along shelf rows and clear overlapping facings.",
        })
        recommendations.append(
            f"Organize and rearrange rack: {org_analysis['reason']} (alignment score {org_analysis['organization_score']}%)."
        )

    if engine == "opencv_fallback":
        recommendations.append(
            "Verify detected item regions manually or install YOLO (`pip install ultralytics`) with custom retail SKU weights for branded product identification."
        )
    elif engine == "yolo_pretrained":
        recommendations.append(
            "Generic pretrained YOLO detects broad COCO categories only. Configure custom SKU weights in Settings/env for exact brand recognition."
        )
    if not recommendations:
        recommendations.append("Shelf visual coverage appears healthy. Continue scheduled inspections.")

    summary = (
        f"Analyzed with {engine.replace('_', ' ').title()}. "
        f"Found {len(detections)} visible item region(s), {empty_count} potential empty shelf gap(s), "
        f"{misplaced_count} potentially misplaced item(s), "
        f"rack organization score {org_analysis['organization_score']}% "
        f"({'Unorganized' if is_unorganized else 'Aligned'}), "
        f"and visual coverage of {int(coverage_ratio * 100)}%. "
        f"Condition rated as {condition}."
    )

    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    # Automatic Section & Location (Shelf/Rack/Aisle) recognition
    from app.ai.product_matcher import extract_location_from_ocr
    from app.ai.section_classifier import classify_section

    combined_ocr = "\n".join(filter(None, [full_frame_ocr_text] + [d.get("ocr_text", "") for d in detections[:12]]))
    section_info = classify_section(
        path,
        ocr_text=combined_ocr,
        detections=detections,
        camera_section=camera_section,
    )
    location_info = extract_location_from_ocr(combined_ocr, shelves_catalog)
    if not auto_shelf.get("identified") and location_info.get("shelf_match", {}).get("identified"):
        auto_shelf = location_info["shelf_match"]

    # Build clear, honest OCR execution status distinguishing installed vs enabled vs extracted
    engine_label = {"easyocr": "EasyOCR", "tesseract": "Tesseract"}.get(ocr_engine_used, ocr_engine_used)
    if not run_ocr:
        ocr_exec_status = "disabled_by_user"
        ocr_status_label = "OCR disabled for this inspection"
    elif ocr_installed_engine == "unavailable":
        ocr_exec_status = "engine_unavailable"
        ocr_status_label = "OCR engine unavailable"
    elif ocr_error_msg and ocr_text_hits == 0:
        ocr_exec_status = "error"
        ocr_status_label = f"{engine_label} — Error: {ocr_error_msg[:120]}"
    elif ocr_text_hits > 0:
        ocr_exec_status = "extracted_text"
        ocr_status_label = f"{engine_label} — Extracted text ({ocr_text_hits} hit(s))"
    else:
        ocr_exec_status = "no_readable_text"
        ocr_status_label = f"{engine_label} — No readable text detected"

    ocr_status_obj = {
        "installed_engine": ocr_installed_engine,
        "enabled": bool(run_ocr),
        "invoked": bool(ocr_ran),
        "engine_used": ocr_engine_used,
        "execution_status": ocr_exec_status,
        "text_hits": ocr_text_hits,
        "error": ocr_error_msg,
        "label": ocr_status_label,
    }

    return {
        "image_width": w,
        "image_height": h,
        "annotated_image_url": relative_upload_url(annotated_path),
        "annotated_image_path": str(annotated_path),
        "detections": detections,
        "empty_regions": empty_regions,
        "total_detected": len(detections),
        "matched_count": matched_count,
        "needs_review_count": needs_review_count,
        "empty_spaces_count": empty_count,
        "partial_empty_count": partial_empty_count,
        "misplaced_count": misplaced_count,
        "is_unorganized": is_unorganized,
        "organization_score": org_analysis["organization_score"],
        "issues": issues,
        "coverage_ratio": coverage_ratio,
        "condition_status": condition,
        "detection_engine": engine,
        "ocr_engine": ocr_engine_used,
        "ocr_status": ocr_status_obj,
        "ocr_status_label": ocr_status_label,
        "full_frame_ocr_text": full_frame_ocr_text,
        "auto_shelf": auto_shelf,
        "section_info": section_info,
        "location_info": location_info,
        "summary": summary,
        "recommendations": recommendations,
        "processing_time_ms": elapsed_ms,
    }


def extract_representative_frames_from_video(video_path: str | Path, max_samples: int = 8, keep_top: int = 3) -> dict[str, Any]:
    """Sample frames evenly across an uploaded video and return the clearest diverse keyframes."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError("Unable to open uploaded video file.")

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    duration_sec = round(total_frames / max(fps, 1.0), 2)

    sample_n = min(max_samples, max(total_frames, 1))
    indices = np.linspace(0, max(total_frames - 1, 0), sample_n, dtype=int).tolist()
    candidates: list[dict[str, Any]] = []

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        hist = cv2.calcHist([gray], [0], None, [16], [0, 256])
        cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
        candidates.append({
            "frame_index": int(idx),
            "timestamp_sec": round(int(idx) / max(fps, 1.0), 2),
            "sharpness": sharpness,
            "hist": hist,
            "frame": frame,
        })

    cap.release()
    if not candidates:
        raise ValueError("No readable frames found in the uploaded video.")

    # Pick sharpest frame first, then additional visually distinct frames
    candidates.sort(key=lambda c: c["sharpness"], reverse=True)
    selected: list[dict[str, Any]] = []
    for cand in candidates:
        if len(selected) >= keep_top:
            break
        if not selected:
            selected.append(cand)
            continue
        min_dist = min(1.0 - max(0.0, float(cv2.compareHist(cand["hist"], s["hist"], cv2.HISTCMP_CORREL))) for s in selected)
        if min_dist >= 0.08 or len(selected) < min(keep_top, len(candidates)):
            selected.append(cand)

    ensure_storage_dirs()
    vp = Path(video_path)
    saved_frames: list[dict[str, Any]] = []
    for i, item in enumerate(selected):
        fpath = settings.upload_path / "originals" / f"{vp.stem}_keyframe_{i}.jpg"
        cv2.imwrite(str(fpath), item["frame"])
        saved_frames.append({
            "index": i,
            "frame_index": item["frame_index"],
            "timestamp_sec": item["timestamp_sec"],
            "sharpness_score": round(item["sharpness"], 2),
            "path": str(fpath),
            "url": relative_upload_url(fpath),
        })

    best = saved_frames[0]
    return {
        "keyframe_path": best["path"],
        "keyframe_url": best["url"],
        "frames": saved_frames,
        "total_frames": total_frames,
        "sampled_frames": len(candidates),
        "selected_frames": len(saved_frames),
        "fps": round(fps, 2),
        "duration_sec": duration_sec,
        "sharpness_score": best["sharpness_score"],
    }


def extract_key_frame_from_video(video_path: str | Path, max_frames: int = 5) -> dict[str, Any]:
    """Sample frames from an uploaded video, analyze the clearest representative frame + frame stats."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError("Unable to open uploaded video file.")

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    duration_sec = round(total_frames / max(fps, 1.0), 2)

    indices = np.linspace(0, max(total_frames - 1, 0), min(max_frames, max(total_frames, 1)), dtype=int).tolist()
    best_frame = None
    best_sharpness = -1.0
    sampled_count = 0

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        sampled_count += 1
        sharpness = float(cv2.Laplacian(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
        if sharpness > best_sharpness:
            best_sharpness = sharpness
            best_frame = frame

    cap.release()
    if best_frame is None:
        raise ValueError("No readable frames found in the uploaded video.")

    ensure_storage_dirs()
    vp = Path(video_path)
    frame_path = settings.upload_path / "originals" / f"{vp.stem}_keyframe.jpg"
    cv2.imwrite(str(frame_path), best_frame)

    return {
        "keyframe_path": str(frame_path),
        "keyframe_url": relative_upload_url(frame_path),
        "total_frames": total_frames,
        "sampled_frames": sampled_count,
        "fps": round(fps, 2),
        "duration_sec": duration_sec,
        "sharpness_score": round(best_sharpness, 2),
    }
