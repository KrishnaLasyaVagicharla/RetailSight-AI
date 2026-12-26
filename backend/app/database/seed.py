"""Seed realistic retail demonstration data cleanly marked as demo data."""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import cv2
import numpy as np
from sqlalchemy.orm import Session
from app.database.config import settings
from app.models.models import (
    Alert,
    DetectedProduct,
    EmployeeTask,
    ExpiryRecord,
    Inventory,
    InventoryTransaction,
    PriceVerificationRecord,
    Product,
    RestockingTask,
    Shelf,
    ShelfComparison,
    ShelfInspection,
    ShelfProductMapping,
    Store,
    SystemSetting,
    User,
)
from app.utils.file_storage import ensure_storage_dirs, relative_upload_url
from app.utils.security import hash_password


def _generate_demo_shelf_image(filename: str, title: str, empty_slots: list[tuple[int, int]], annotated: bool = False) -> str:
    """Create a clean, clearly labeled schematic retail shelf sample image for demo exploration."""
    ensure_storage_dirs()
    w, h = 840, 480
    img = np.full((h, w, 3), 241, dtype=np.uint8)
    img[:, :, 0] = 245  # slight cool tint

    # Top banner
    cv2.rectangle(img, (0, 0), (w, 42), (55, 37, 15), -1)
    cv2.putText(img, f"DEMO SHELF SAMPLE: {title}", (18, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)

    rows, cols = 3, 5
    margin_x, margin_y = 32, 62
    shelf_w = w - 2 * margin_x
    shelf_h = h - margin_y - 26
    cell_w = shelf_w // cols
    cell_h = shelf_h // rows

    palette = [
        (166, 184, 20),   # teal
        (210, 120, 40),   # blue
        (60, 150, 230),   # amber-orange
        (90, 165, 90),    # green
        (140, 90, 170),   # plum
    ]
    labels = ["Biscuits", "Milk", "Juice", "Snacks", "Cereal", "Oil", "Soap", "Tea", "Soda", "Paste"]

    for r in range(rows):
        # Shelf plank
        py = margin_y + (r + 1) * cell_h - 6
        cv2.rectangle(img, (margin_x - 8, py), (margin_x + shelf_w + 8, py + 9), (110, 95, 85), -1)
        for c in range(cols):
            x1 = margin_x + c * cell_w + 10
            y1 = margin_y + r * cell_h + 14
            x2 = margin_x + (c + 1) * cell_w - 10
            y2 = py - 4
            if (r, c) in empty_slots:
                cv2.rectangle(img, (x1, y1), (x2, y2), (225, 228, 232), -1)
                if annotated:
                    cv2.rectangle(img, (x1, y1), (x2, y2), (68, 68, 239), 2)
                    cv2.putText(img, "EMPTY", (x1 + 26, (y1 + y2) // 2 + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (68, 68, 239), 2, cv2.LINE_AA)
            else:
                color = palette[(r * cols + c) % len(palette)]
                cv2.rectangle(img, (x1 + 8, y1 + 8), (x2 - 8, y2), color, -1)
                cv2.rectangle(img, (x1 + 8, y1 + 8), (x2 - 8, y1 + 26), (255, 255, 255), -1)
                lbl = labels[(r * cols + c) % len(labels)]
                cv2.putText(img, lbl, (x1 + 14, y1 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.43, (35, 35, 35), 1, cv2.LINE_AA)
                if annotated:
                    cv2.rectangle(img, (x1 + 4, y1 + 4), (x2 - 4, y2), (166, 184, 20), 2)
                    cv2.putText(img, f"{lbl} 92%", (x1 + 8, y2 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)

    subdir = "annotated" if annotated else "demo"
    out_path = settings.upload_path / subdir / filename
    cv2.imwrite(str(out_path), img)
    return relative_upload_url(out_path)


def seed_database(db: Session) -> None:
    if not settings.SEED_DEMO_DATA:
        return
    if db.query(Store).count() > 0:
        return

    now = datetime.now(timezone.utc)
    today = date.today()

    # Stores
    s1 = Store(name="RetailSight Flagship Mart", code="HYD-01", address="Road No. 36, Jubilee Hills", city="Hyderabad", manager_name="Ananya Rao")
    s2 = Store(name="RetailSight Express Central", code="BLR-02", address="100 Feet Road, Indiranagar", city="Bengaluru", manager_name="Vikram Nair")
    db.add_all([s1, s2])
    db.flush()

    # Users (clearly documented demo accounts)
    admin = User(
        email="admin@retailsight.ai",
        full_name="Ananya Rao (Admin)",
        password_hash=hash_password("Admin@123"),
        role="admin",
        store_id=s1.id,
        preferred_language="en",
    )
    emp1 = User(
        email="employee@retailsight.ai",
        full_name="Ravi Kumar (Staff)",
        password_hash=hash_password("Staff@123"),
        role="employee",
        store_id=s1.id,
        preferred_language="te",
    )
    emp2 = User(
        email="priya@retailsight.ai",
        full_name="Priya Sharma (Staff)",
        password_hash=hash_password("Staff@123"),
        role="employee",
        store_id=s2.id,
        preferred_language="hi",
    )
    db.add_all([admin, emp1, emp2])
    db.flush()

    # Shelves
    sh_snacks = Shelf(store_id=s1.id, name="Snacks & Biscuits Bay", code="A1-SNK", aisle="Aisle 1", section="Snacks", capacity=30, condition_status="Needs Attention", last_inspected_at=now - timedelta(hours=3))
    sh_dairy = Shelf(store_id=s1.id, name="Dairy & Beverages Cooler", code="A2-DRY", aisle="Aisle 2", section="Dairy & Drinks", capacity=28, condition_status="Critical", last_inspected_at=now - timedelta(hours=2))
    sh_care = Shelf(store_id=s1.id, name="Personal Care Rack", code="A3-PCR", aisle="Aisle 3", section="Personal Care", capacity=24, condition_status="Good", last_inspected_at=now - timedelta(hours=6))
    sh_pantry = Shelf(store_id=s2.id, name="Breakfast & Cooking Essentials", code="B1-PNT", aisle="Aisle 1", section="Pantry", capacity=32, condition_status="Needs Attention", last_inspected_at=now - timedelta(hours=5))
    db.add_all([sh_snacks, sh_dairy, sh_care, sh_pantry])
    db.flush()

    # Products (realistic retail catalog)
    catalog = [
        ("RS-BIS-001", "8901063010012", "Parle-G Gold Biscuits 200g", "Parle", "Biscuits", "Classic glucose biscuits family pack.", 25.0, "pack", 12),
        ("RS-BIS-002", "8901063010029", "Britannia Good Day Butter 150g", "Britannia", "Biscuits", "Rich butter cookies.", 35.0, "pack", 10),
        ("RS-MLK-001", "8901262010015", "Amul Taaza Toned Milk 500ml", "Amul", "Dairy", "Fresh pasteurized toned milk.", 28.0, "packet", 15),
        ("RS-JUC-001", "8901030701122", "Real Mixed Fruit Juice 1L", "Dabur", "Beverages", "100% fruit juice tetra pack.", 120.0, "carton", 8),
        ("RS-SDR-001", "8901764012272", "Coca-Cola Original 750ml", "Coca-Cola", "Beverages", "Carbonated soft drink PET bottle.", 45.0, "bottle", 14),
        ("RS-CHP-001", "8901491101837", "Lay's Classic Salted 90g", "PepsiCo", "Snacks", "Crispy salted potato chips.", 30.0, "pack", 12),
        ("RS-CER-001", "8901499008114", "Kellogg's Corn Flakes 475g", "Kellogg's", "Breakfast", "Original toasted corn flakes.", 210.0, "box", 6),
        ("RS-SHM-001", "8901030829017", "Dove Daily Shine Shampoo 340ml", "HUL", "Personal Care", "Nourishing daily shampoo.", 295.0, "bottle", 6),
        ("RS-SOP-001", "8901030861116", "Dettol Original Bath Soap 125g", "Reckitt", "Personal Care", "Antibacterial bar soap.", 42.0, "bar", 15),
        ("RS-TPT-001", "8901314010513", "Colgate Strong Teeth 200g", "Colgate", "Personal Care", "Fluoride toothpaste.", 115.0, "tube", 10),
        ("RS-OIL-001", "8906008810123", "Fortune Sunlite Refined Oil 1L", "Adani Wilmar", "Cooking Essentials", "Sunflower cooking oil pouch.", 148.0, "pouch", 10),
        ("RS-TEA-001", "8901030381010", "Tata Tea Gold 500g", "Tata", "Beverages", "Premium Assam tea blend.", 265.0, "pack", 8),
    ]
    products = []
    for sku, bc, name, brand, cat, desc, price, unit, thr in catalog:
        p = Product(sku=sku, barcode=bc, name=name, brand=brand, category=cat, description=desc, price=price, unit=unit, min_stock_threshold=thr)
        db.add(p)
        products.append(p)
    db.flush()

    # Shelf-Product Mappings & Inventory
    inv_setup = [
        (s1, sh_snacks, products[0], 42, 7, 12, "Low Stock"),
        (s1, sh_snacks, products[1], 36, 18, 10, "In Stock"),
        (s1, sh_snacks, products[5], 18, 3, 12, "Low Stock"),
        (s1, sh_dairy, products[2], 12, 0, 15, "Out of Stock"),
        (s1, sh_dairy, products[3], 24, 5, 8, "Low Stock"),
        (s1, sh_dairy, products[4], 40, 16, 14, "In Stock"),
        (s1, sh_care, products[7], 22, 11, 6, "In Stock"),
        (s1, sh_care, products[8], 50, 24, 15, "In Stock"),
        (s1, sh_care, products[9], 30, 14, 10, "In Stock"),
        (s2, sh_pantry, products[6], 14, 4, 6, "Low Stock"),
        (s2, sh_pantry, products[10], 28, 13, 10, "In Stock"),
        (s2, sh_pantry, products[11], 20, 6, 8, "Low Stock"),
    ]
    for st, sh, prod, reg_qty, vis_qty, thr, status in inv_setup:
        db.add(ShelfProductMapping(shelf_id=sh.id, product_id=prod.id, expected_quantity=thr + 6, position_zone="Middle"))
        db.add(Inventory(
            store_id=st.id, shelf_id=sh.id, product_id=prod.id,
            registered_quantity=reg_qty, estimated_visible_quantity=vis_qty,
            min_stock_threshold=thr, availability_status=status,
            last_verified_at=now - timedelta(hours=4),
        ))
        # Seed a few historical transactions for analytics
        db.add(InventoryTransaction(
            product_id=prod.id, store_id=st.id, shelf_id=sh.id, user_id=admin.id,
            transaction_type="sale", quantity_change=-4, previous_quantity=reg_qty + 4, new_quantity=reg_qty,
            notes="Seeded demo outflow record", created_at=now - timedelta(days=2),
        ))
        db.add(InventoryTransaction(
            product_id=prod.id, store_id=st.id, shelf_id=sh.id, user_id=admin.id,
            transaction_type="sale", quantity_change=-3, previous_quantity=reg_qty + 7, new_quantity=reg_qty + 4,
            notes="Seeded demo outflow record", created_at=now - timedelta(days=5),
        ))

    # Demo Shelf Images & Inspections (explicitly flagged is_demo_data=True)
    orig_before = _generate_demo_shelf_image("demo_snacks_before.png", "A1-SNK (Yesterday)", [(0, 4)], annotated=False)
    ann_before = _generate_demo_shelf_image("demo_snacks_before_ann.png", "A1-SNK (Yesterday)", [(0, 4)], annotated=True)
    orig_after = _generate_demo_shelf_image("demo_snacks_after.png", "A1-SNK (Today)", [(0, 4), (1, 1), (1, 2)], annotated=False)
    ann_after = _generate_demo_shelf_image("demo_snacks_after_ann.png", "A1-SNK (Today)", [(0, 4), (1, 1), (1, 2)], annotated=True)
    orig_dairy = _generate_demo_shelf_image("demo_dairy.png", "A2-DRY (Critical)", [(0, 0), (0, 1), (1, 2), (2, 0), (2, 4)], annotated=False)
    ann_dairy = _generate_demo_shelf_image("demo_dairy_ann.png", "A2-DRY (Critical)", [(0, 0), (0, 1), (1, 2), (2, 0), (2, 4)], annotated=True)

    sh_snacks.reference_image_path = orig_before

    ins1 = ShelfInspection(
        store_id=s1.id, shelf_id=sh_snacks.id, user_id=emp1.id, source_type="demo",
        original_image_path=orig_before, annotated_image_path=ann_before,
        condition_status="Good", total_detected=14, empty_spaces_count=1, partial_empty_count=0,
        misplaced_count=0, coverage_ratio=0.93, detection_engine="demo_fixture", ocr_engine="unavailable",
        is_demo_data=True,
        summary="[SEEDED DEMO] Baseline shelf state showing 14 occupied facings and 1 small gap.",
        recommendations_json=json.dumps(["Maintain baseline stock level on Snacks & Biscuits Bay."]),
        processing_time_ms=140, created_at=now - timedelta(days=1, hours=2),
    )
    ins2 = ShelfInspection(
        store_id=s1.id, shelf_id=sh_snacks.id, user_id=emp1.id, source_type="demo",
        original_image_path=orig_after, annotated_image_path=ann_after,
        condition_status="Needs Attention", total_detected=12, empty_spaces_count=3, partial_empty_count=1,
        misplaced_count=1, coverage_ratio=0.80, detection_engine="demo_fixture", ocr_engine="unavailable",
        is_demo_data=True,
        summary="[SEEDED DEMO] Visible gaps increased in Middle row. Biscuits and chips require restocking.",
        recommendations_json=json.dumps(["Restock Parle-G Gold Biscuits (target 12+ visible).", "Check Lay's Classic Salted facings."]),
        processing_time_ms=165, created_at=now - timedelta(hours=3),
    )
    ins3 = ShelfInspection(
        store_id=s1.id, shelf_id=sh_dairy.id, user_id=admin.id, source_type="demo",
        original_image_path=orig_dairy, annotated_image_path=ann_dairy,
        condition_status="Critical", total_detected=10, empty_spaces_count=5, partial_empty_count=1,
        misplaced_count=0, coverage_ratio=0.66, detection_engine="demo_fixture", ocr_engine="unavailable",
        is_demo_data=True,
        summary="[SEEDED DEMO] Multiple empty cooler slots detected. Milk packets appear out of stock.",
        recommendations_json=json.dumps(["Urgent restock for Amul Taaza Toned Milk 500ml.", "Refill Real Mixed Fruit Juice cartons."]),
        processing_time_ms=180, created_at=now - timedelta(hours=2),
    )
    db.add_all([ins1, ins2, ins3])
    db.flush()

    db.add_all([
        DetectedProduct(inspection_id=ins2.id, product_id=products[0].id, detected_label="Parle-G Gold Biscuits 200g", detected_category="Biscuits", detected_brand="Parle", confidence=0.92, bbox_x1=50, bbox_y1=80, bbox_x2=170, bbox_y2=190, zone="Top-Left", is_verified=True, verified_by_id=emp1.id),
        DetectedProduct(inspection_id=ins2.id, product_id=products[5].id, detected_label="Lay's Classic Salted 90g", detected_category="Snacks", detected_brand="PepsiCo", confidence=0.84, bbox_x1=220, bbox_y1=210, bbox_x2=340, bbox_y2=320, zone="Middle-Center", is_misplaced=True),
        DetectedProduct(inspection_id=ins3.id, product_id=products[3].id, detected_label="Real Mixed Fruit Juice 1L", detected_category="Beverages", detected_brand="Dabur", confidence=0.88, bbox_x1=380, bbox_y1=90, bbox_x2=500, bbox_y2=200, zone="Top-Center", is_verified=False),
    ])

    # Comparison fixture
    db.add(ShelfComparison(
        shelf_id=sh_snacks.id, user_id=admin.id,
        before_inspection_id=ins1.id, after_inspection_id=ins2.id,
        diff_image_path=ann_after, count_delta=-2, change_score=18.4,
        condition_change="Good -> Needs Attention",
        changes_json=json.dumps([
            {"zone": "Middle-Left", "area_pct": 8.6, "description": "Stock depletion detected."},
            {"zone": "Middle-Center", "area_pct": 9.8, "description": "Missing facing detected."},
        ]),
        ai_summary="[SEEDED DEMO] Visible facing count dropped from 14 to 12 (-2). Two new empty slots appeared in the middle row.",
    ))

    # Alerts
    a1 = Alert(store_id=s1.id, shelf_id=sh_dairy.id, product_id=products[2].id, inspection_id=ins3.id, alert_type="empty_shelf", severity="critical", status="pending", title="Milk packets out of stock on A2-DRY", description="Estimated visible quantity is 0 (minimum threshold: 15). Immediate replenishment needed.", is_demo_data=True)
    a2 = Alert(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[0].id, inspection_id=ins2.id, alert_type="low_stock", severity="high", status="pending", title="Low stock: Parle-G Gold Biscuits 200g", description="Visible count ~7 is below threshold 12.", is_demo_data=True)
    a3 = Alert(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[5].id, inspection_id=ins2.id, alert_type="misplaced", severity="medium", status="pending", title="Misplaced item review on A1-SNK", description="Lay's Classic Salted flagged for position verification.", is_demo_data=True)
    a4 = Alert(store_id=s1.id, shelf_id=sh_dairy.id, product_id=products[2].id, alert_type="expiry", severity="high", status="pending", title="Near-expiry batch: Amul Taaza Milk", description="Batch AM-204 expires in 4 days.", is_demo_data=True)
    a5 = Alert(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[1].id, alert_type="price_mismatch", severity="medium", status="pending", title="Price mismatch: Britannia Good Day Butter", description="Shelf tag ₹40.00 differs from catalog price ₹35.00.", is_demo_data=True)
    db.add_all([a1, a2, a3, a4, a5])
    db.flush()

    # Restocking Tasks
    db.add_all([
        RestockingTask(store_id=s1.id, shelf_id=sh_dairy.id, product_id=products[2].id, alert_id=a1.id, assigned_to_id=emp1.id, current_visible_qty=0, registered_qty=12, min_threshold=15, suggested_qty=12, priority="High", reason="Out of stock visually on A2-DRY; pull all 12 warehouse units.", status="pending"),
        RestockingTask(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[0].id, alert_id=a2.id, assigned_to_id=emp1.id, current_visible_qty=7, registered_qty=42, min_threshold=12, suggested_qty=17, priority="High", reason="Below threshold (7 < 12).", status="in_progress"),
        RestockingTask(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[5].id, assigned_to_id=emp1.id, current_visible_qty=3, registered_qty=18, min_threshold=12, suggested_qty=15, priority="Medium", reason="Low visible facings on snack bay.", status="pending"),
        RestockingTask(store_id=s2.id, shelf_id=sh_pantry.id, product_id=products[6].id, assigned_to_id=emp2.id, current_visible_qty=4, registered_qty=14, min_threshold=6, suggested_qty=8, priority="Medium", reason="Approaching minimum threshold.", status="pending"),
    ])

    # Employee Tasks
    db.add_all([
        EmployeeTask(store_id=s1.id, shelf_id=sh_dairy.id, alert_id=a1.id, assigned_to_id=emp1.id, created_by_id=admin.id, title="Refill Dairy Cooler Milk Slots", description="Restock Amul Taaza Toned Milk packets and verify batch expiry.", priority="High", status="pending", due_date=now + timedelta(hours=6)),
        EmployeeTask(store_id=s1.id, shelf_id=sh_snacks.id, alert_id=a5.id, assigned_to_id=emp1.id, created_by_id=admin.id, title="Verify Shelf Price Tag (Good Day)", description="Confirm whether shelf tag reads ₹40 or ₹35 and reprint if outdated.", priority="Medium", status="in_progress", due_date=now + timedelta(days=1)),
        EmployeeTask(store_id=s2.id, shelf_id=sh_pantry.id, assigned_to_id=emp2.id, created_by_id=admin.id, title="Evening Pantry Audit", description="Capture fresh shelf photo of Breakfast & Cooking Essentials.", priority="Low", status="pending", due_date=now + timedelta(days=2)),
    ])

    # Expiry Records
    db.add_all([
        ExpiryRecord(store_id=s1.id, shelf_id=sh_dairy.id, product_id=products[2].id, batch_code="AM-204", manufacturing_date=today - timedelta(days=2), expiry_date=today + timedelta(days=4), ocr_extracted_text="EXP: " + (today + timedelta(days=4)).strftime("%d/%m/%Y"), verification_status="pending", is_demo_data=True),
        ExpiryRecord(store_id=s1.id, shelf_id=sh_dairy.id, product_id=products[3].id, batch_code="DB-881", manufacturing_date=today - timedelta(days=90), expiry_date=today + timedelta(days=18), ocr_extracted_text="BB " + (today + timedelta(days=18)).strftime("%d/%m/%Y"), verification_status="verified", verified_by_id=emp1.id, is_demo_data=True),
        ExpiryRecord(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[0].id, batch_code="PG-112", manufacturing_date=today - timedelta(days=60), expiry_date=today - timedelta(days=3), ocr_extracted_text="EXP " + (today - timedelta(days=3)).strftime("%d/%m/%Y"), verification_status="pending", notes="Flagged expired sample batch for disposal check", is_demo_data=True),
        ExpiryRecord(store_id=s2.id, shelf_id=sh_pantry.id, product_id=products[6].id, batch_code="KL-509", manufacturing_date=today - timedelta(days=30), expiry_date=today + timedelta(days=120), ocr_extracted_text="EXP " + (today + timedelta(days=120)).strftime("%d/%m/%Y"), verification_status="verified", verified_by_id=emp2.id, is_demo_data=True),
    ])

    # Price Verification Records
    db.add_all([
        PriceVerificationRecord(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[1].id, registered_price=35.0, extracted_price=40.0, price_difference=5.0, is_mismatch=True, ocr_extracted_text="MRP Rs. 40.00", verification_status="pending", is_demo_data=True),
        PriceVerificationRecord(store_id=s1.id, shelf_id=sh_snacks.id, product_id=products[0].id, registered_price=25.0, extracted_price=25.0, price_difference=0.0, is_mismatch=False, ocr_extracted_text="MRP Rs. 25.00", verification_status="verified", verified_by_id=emp1.id, is_demo_data=True),
        PriceVerificationRecord(store_id=s1.id, shelf_id=sh_dairy.id, product_id=products[3].id, registered_price=120.0, extracted_price=110.0, price_difference=-10.0, is_mismatch=True, ocr_extracted_text="Offer ₹110.00", verification_status="pending", is_demo_data=True),
    ])

    # Default System Settings
    db.add_all([
        SystemSetting(key="thresholds", value_json=json.dumps({"default_min_stock": 10, "expiry_warning_days": 30, "price_tolerance": 0.5})),
        SystemSetting(key="notifications", value_json=json.dumps({"empty_shelf_alerts": True, "low_stock_alerts": True, "expiry_alerts": True, "price_mismatch_alerts": True})),
        SystemSetting(key="camera", value_json=json.dumps({"default_resolution": "1280x720", "auto_capture_interval_sec": 0, "mirror_preview": False})),
        SystemSetting(key="language", value_json=json.dumps({"default_language": "en", "voice_tts_enabled": True})),
    ])

    db.commit()
