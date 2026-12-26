"""Barcode and QR code scanner using OpenCV built-in detectors (and optional pyzbar)."""
from __future__ import annotations
from typing import Any
import cv2
import numpy as np


def scan_codes_from_image(image_path: str) -> dict[str, Any]:
    img = cv2.imread(image_path)
    if img is None:
        return {"codes": [], "engine": "opencv", "error": "Unable to read image file."}

    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Optional pyzbar (strongest 1D retail barcode support)
    engine_used = "opencv"
    try:
        from pyzbar.pyzbar import decode as zbar_decode  # type: ignore

        engine_used = "pyzbar+opencv"
        for obj in zbar_decode(img):
            val = obj.data.decode("utf-8", errors="ignore").strip()
            if val and val not in seen:
                seen.add(val)
                rect = obj.rect
                results.append(
                    {
                        "value": val,
                        "type": obj.type,
                        "bbox": [rect.left, rect.top, rect.left + rect.width, rect.top + rect.height],
                    }
                )
    except Exception:
        pass

    # 2. OpenCV QRCodeDetector
    try:
        qr = cv2.QRCodeDetector()
        ok, decoded_info, points, _ = qr.detectAndDecodeMulti(img)
        if ok and decoded_info:
            for idx, val in enumerate(decoded_info):
                v = (val or "").strip()
                if v and v not in seen:
                    seen.add(v)
                    bbox = [0, 0, 0, 0]
                    if points is not None and idx < len(points):
                        pts = points[idx].astype(int)
                        bbox = [int(pts[:, 0].min()), int(pts[:, 1].min()), int(pts[:, 0].max()), int(pts[:, 1].max())]
                    results.append({"value": v, "type": "QRCODE", "bbox": bbox})
        else:
            val, pts, _ = qr.detectAndDecode(img)
            if val and val.strip() and val.strip() not in seen:
                seen.add(val.strip())
                bbox = [0, 0, 0, 0]
                if pts is not None and len(pts) > 0:
                    p = pts[0].astype(int)
                    bbox = [int(p[:, 0].min()), int(p[:, 1].min()), int(p[:, 0].max()), int(p[:, 1].max())]
                results.append({"value": val.strip(), "type": "QRCODE", "bbox": bbox})
    except Exception:
        pass

    # 3. OpenCV BarcodeDetector (if available in opencv build)
    if hasattr(cv2, "barcode") and hasattr(cv2.barcode, "BarcodeDetector"):
        try:
            bd = cv2.barcode.BarcodeDetector()
            res = bd.detectAndDecode(img)
            # OpenCV 4.8+ returns (retval, decoded_info, decoded_type, points)
            if len(res) >= 3:
                decoded_info = res[1] if isinstance(res[1], (list, tuple)) else [res[1]]
                decoded_type = res[2] if len(res) > 2 else []
                points = res[3] if len(res) > 3 else None
                for idx, val in enumerate(decoded_info):
                    v = (val or "").strip()
                    if v and v not in seen:
                        seen.add(v)
                        btype = decoded_type[idx] if isinstance(decoded_type, (list, tuple)) and idx < len(decoded_type) else "BARCODE"
                        bbox = [0, 0, 0, 0]
                        if points is not None and idx < len(points):
                            p = np.array(points[idx]).astype(int)
                            bbox = [int(p[:, 0].min()), int(p[:, 1].min()), int(p[:, 0].max()), int(p[:, 1].max())]
                        results.append({"value": v, "type": str(btype), "bbox": bbox})
        except Exception:
            pass

    return {
        "codes": results,
        "engine": engine_used,
        "note": (
            "Decoded using " + engine_used
            if results
            else "No barcode or QR code detected. Ensure good lighting and focus; install pyzbar for broader 1D EAN/UPC barcode accuracy."
        ),
    }
