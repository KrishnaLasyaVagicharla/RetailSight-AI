"""Before/after shelf image comparison using OpenCV structural & color diffing."""
from __future__ import annotations
from pathlib import Path
import uuid
from typing import Any
import cv2
import numpy as np
from app.database.config import settings
from app.utils.file_storage import ensure_storage_dirs, persist_image_url


def compare_shelf_images(
    before_path: str | Path,
    after_path: str | Path,
    before_count: int = 0,
    after_count: int = 0,
    before_condition: str = "Good",
    after_condition: str = "Good",
) -> dict[str, Any]:
    ensure_storage_dirs()
    img1 = cv2.imread(str(before_path))
    img2 = cv2.imread(str(after_path))
    if img1 is None or img2 is None:
        raise ValueError("One or both inspection images could not be loaded for comparison.")

    target_w, target_h = 800, 500
    b = cv2.resize(img1, (target_w, target_h))
    a = cv2.resize(img2, (target_w, target_h))

    gray1 = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
    gray2 = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)
    diff = cv2.absdiff(gray1, gray2)
    _, thresh = cv2.threshold(diff, 35, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    dilated = cv2.dilate(thresh, kernel, iterations=2)

    changed_pixels = float(np.count_nonzero(dilated))
    change_score = round((changed_pixels / max(dilated.size, 1)) * 100.0, 2)

    # Highlight changed regions on after image
    overlay = a.copy()
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    changes: list[dict[str, Any]] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 1200:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        cv2.rectangle(overlay, (x, y), (x + bw, y + bh), (0, 140, 255), -1)
        cv2.rectangle(a, (x, y), (x + bw, y + bh), (0, 100, 255), 3)
        cx = (x + bw / 2) / target_w
        cy = (y + bh / 2) / target_h
        zone = f"{'Top' if cy < 0.33 else ('Bottom' if cy > 0.67 else 'Middle')}-{'Left' if cx < 0.33 else ('Right' if cx > 0.67 else 'Center')}"
        changes.append(
            {
                "zone": zone,
                "area_pct": round((area / (target_w * target_h)) * 100, 2),
                "description": f"Visual arrangement change detected in {zone} zone.",
            }
        )

    diff_vis = cv2.addWeighted(overlay, 0.25, a, 0.75, 0)
    out_name = f"diff_{uuid.uuid4().hex[:10]}.jpg"
    out_path = settings.upload_path / "comparisons" / out_name
    cv2.imwrite(str(out_path), diff_vis)

    count_delta = after_count - before_count
    condition_change = f"{before_condition} -> {after_condition}"

    if count_delta < 0:
        trend_text = f"Visible item count decreased by {abs(count_delta)} (possible depletion/sales)."
    elif count_delta > 0:
        trend_text = f"Visible item count increased by {count_delta} (possible restocking)."
    else:
        trend_text = "Visible item count remained unchanged."

    summary = (
        f"Visual comparison indicates {change_score:.1f}% surface change across {len(changes)} significant zone(s). "
        f"{trend_text} Shelf condition transitioned: {condition_change}."
    )

    return {
        "diff_image_url": persist_image_url(out_path, subdir="comparisons"),
        "count_delta": count_delta,
        "change_score": change_score,
        "condition_change": condition_change,
        "changes": changes[:15],
        "ai_summary": summary,
    }
