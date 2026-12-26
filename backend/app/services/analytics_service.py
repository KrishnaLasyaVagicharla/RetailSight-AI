"""Database-driven analytics and transparent demand/restocking estimation."""
from __future__ import annotations
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any
from sqlalchemy.orm import Session
from app.models.models import (
    Alert,
    ExpiryRecord,
    Inventory,
    InventoryTransaction,
    PriceVerificationRecord,
    Product,
    RestockingTask,
    Shelf,
    ShelfInspection,
    Store,
)


def compute_dashboard_summary(db: Session, store_id: int | None = None) -> dict[str, Any]:
    prod_q = db.query(Product).filter(Product.is_active == True)
    total_products = prod_q.count()

    inv_q = db.query(Inventory)
    if store_id:
        inv_q = inv_q.filter(Inventory.store_id == store_id)
    invs = inv_q.all()
    low_stock_count = sum(1 for i in invs if i.availability_status == "Low Stock")
    out_of_stock_count = sum(1 for i in invs if i.availability_status == "Out of Stock")

    insp_q = db.query(ShelfInspection)
    if store_id:
        insp_q = insp_q.filter(ShelfInspection.store_id == store_id)
    inspections = insp_q.order_by(ShelfInspection.created_at.desc()).all()
    total_products_detected = sum(i.total_detected for i in inspections)

    shelf_q = db.query(Shelf)
    if store_id:
        shelf_q = shelf_q.filter(Shelf.store_id == store_id)
    shelves = shelf_q.all()
    empty_shelves_count = sum(1 for s in shelves if s.condition_status == "Critical")

    today = date.today()
    exp_q = db.query(ExpiryRecord)
    if store_id:
        exp_q = exp_q.filter(ExpiryRecord.store_id == store_id)
    exp_records = exp_q.all()
    near_expiry_count = sum(
        1 for e in exp_records if (e.expiry_date - today).days <= 30
    )

    alert_q = db.query(Alert).filter(Alert.status != "resolved")
    if store_id:
        alert_q = alert_q.filter(Alert.store_id == store_id)
    pending_alerts_count = alert_q.count()

    price_q = db.query(PriceVerificationRecord).filter(PriceVerificationRecord.is_mismatch == True)
    if store_id:
        price_q = price_q.filter(PriceVerificationRecord.store_id == store_id)
    price_mismatch_count = price_q.count()

    return {
        "total_products": total_products,
        "total_products_detected": total_products_detected,
        "total_inspections": len(inspections),
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "empty_shelves_count": empty_shelves_count,
        "near_expiry_count": near_expiry_count,
        "pending_alerts_count": pending_alerts_count,
        "price_mismatch_count": price_mismatch_count,
    }


def compute_analytics_bundle(db: Session, store_id: int | None = None, days: int = 14) -> dict[str, Any]:
    since = datetime.now(timezone.utc) - timedelta(days=days)

    insp_q = db.query(ShelfInspection).filter(ShelfInspection.created_at >= since)
    if store_id:
        insp_q = insp_q.filter(ShelfInspection.store_id == store_id)
    inspections = insp_q.order_by(ShelfInspection.created_at.asc()).all()

    # Daily detection trend
    daily_map: dict[str, dict[str, Any]] = {}
    for d in range(days):
        day_str = (datetime.now(timezone.utc) - timedelta(days=days - 1 - d)).strftime("%Y-%m-%d")
        daily_map[day_str] = {"date": day_str, "detected": 0, "empty_spaces": 0, "inspections": 0}
    for ins in inspections:
        day_str = ins.created_at.strftime("%Y-%m-%d")
        if day_str not in daily_map:
            daily_map[day_str] = {"date": day_str, "detected": 0, "empty_spaces": 0, "inspections": 0}
        daily_map[day_str]["detected"] += ins.total_detected
        daily_map[day_str]["empty_spaces"] += ins.empty_spaces_count
        daily_map[day_str]["inspections"] += 1

    # Shelf condition distribution
    shelf_q = db.query(Shelf)
    if store_id:
        shelf_q = shelf_q.filter(Shelf.store_id == store_id)
    shelves = shelf_q.all()
    cond_counts = defaultdict(int)
    for s in shelves:
        cond_counts[s.condition_status] += 1
    condition_distribution = [
        {"name": "Good", "value": cond_counts["Good"]},
        {"name": "Needs Attention", "value": cond_counts["Needs Attention"]},
        {"name": "Critical", "value": cond_counts["Critical"]},
    ]

    # Product availability distribution by category
    inv_q = db.query(Inventory)
    if store_id:
        inv_q = inv_q.filter(Inventory.store_id == store_id)
    invs = inv_q.all()
    cat_map: dict[str, dict[str, Any]] = defaultdict(lambda: {"category": "", "registered": 0, "visible": 0, "low_items": 0})
    for inv in invs:
        cat = inv.product.category if inv.product else "Other"
        cat_map[cat]["category"] = cat
        cat_map[cat]["registered"] += inv.registered_quantity
        cat_map[cat]["visible"] += inv.estimated_visible_quantity
        if inv.availability_status in ("Low Stock", "Out of Stock"):
            cat_map[cat]["low_items"] += 1

    # Frequently unavailable products (derived from low_stock alerts + inventory status)
    alerts = db.query(Alert).filter(Alert.alert_type.in_(["low_stock", "empty_shelf"])).all()
    unavail_counts: dict[int, int] = defaultdict(int)
    for a in alerts:
        if a.product_id:
            unavail_counts[a.product_id] += 1
    for inv in invs:
        if inv.availability_status in ("Low Stock", "Out of Stock"):
            unavail_counts[inv.product_id] += 1
    top_unavailable = []
    for pid, cnt in sorted(unavail_counts.items(), key=lambda kv: kv[1], reverse=True)[:8]:
        prod = db.query(Product).filter(Product.id == pid).first()
        if prod:
            top_unavailable.append({"product_id": pid, "name": prod.name, "sku": prod.sku, "incidents": cnt})

    # Store-wise comparison
    stores = db.query(Store).all()
    store_comparison = []
    for st in stores:
        st_invs = db.query(Inventory).filter(Inventory.store_id == st.id).all()
        st_shelves = db.query(Shelf).filter(Shelf.store_id == st.id).all()
        st_alerts = db.query(Alert).filter(Alert.store_id == st.id, Alert.status != "resolved").count()
        total_items = len(st_invs)
        healthy = sum(1 for i in st_invs if i.availability_status == "In Stock")
        availability_pct = round((healthy / max(total_items, 1)) * 100, 1) if total_items else 0.0
        store_comparison.append(
            {
                "store_id": st.id,
                "store_name": st.name,
                "store_code": st.code,
                "shelf_count": len(st_shelves),
                "pending_alerts": st_alerts,
                "availability_pct": availability_pct,
                "critical_shelves": sum(1 for s in st_shelves if s.condition_status == "Critical"),
            }
        )

    # Restocking demand estimate (honest rule-based using actual transaction/stock history)
    restock_forecasts = []
    for inv in invs:
        txns = (
            db.query(InventoryTransaction)
            .filter(
                InventoryTransaction.product_id == inv.product_id,
                InventoryTransaction.store_id == inv.store_id,
                InventoryTransaction.quantity_change < 0,
            )
            .all()
        )
        outflow = sum(abs(t.quantity_change) for t in txns)
        txn_count = len(txns)
        avg_daily_outflow = round(outflow / max(days, 1), 2) if txn_count > 0 else 0.0
        gap = max(0, inv.min_stock_threshold * 2 - inv.estimated_visible_quantity)
        if txn_count >= 2:
            confidence = "Moderate (history-based)"
            suggested = max(gap, int(round(avg_daily_outflow * 7)))
        elif inv.availability_status in ("Low Stock", "Out of Stock"):
            confidence = "Threshold-based (limited sales history)"
            suggested = max(gap, inv.min_stock_threshold)
        else:
            continue
        restock_forecasts.append(
            {
                "product_id": inv.product_id,
                "name": inv.product.name if inv.product else f"Product #{inv.product_id}",
                "visible_qty": inv.estimated_visible_quantity,
                "registered_qty": inv.registered_quantity,
                "min_threshold": inv.min_stock_threshold,
                "avg_daily_outflow": avg_daily_outflow,
                "suggested_restock": suggested,
                "confidence_note": confidence,
            }
        )

    restock_tasks = db.query(RestockingTask).all()
    restock_status_counts = defaultdict(int)
    for rt in restock_tasks:
        restock_status_counts[rt.status] += 1

    return {
        "summary": compute_dashboard_summary(db, store_id),
        "daily_detection_trend": list(daily_map.values()),
        "condition_distribution": condition_distribution,
        "category_availability": list(cat_map.values()),
        "frequently_unavailable": top_unavailable,
        "store_comparison": store_comparison,
        "restock_forecasts": sorted(restock_forecasts, key=lambda x: x["suggested_restock"], reverse=True)[:10],
        "restocking_status": [
            {"name": "Pending", "value": restock_status_counts["pending"]},
            {"name": "In Progress", "value": restock_status_counts["in_progress"]},
            {"name": "Completed", "value": restock_status_counts["completed"]},
        ],
    }


def build_ai_context_snapshot(db: Session, inspection_id: int | None = None) -> dict[str, Any]:
    summary = compute_dashboard_summary(db)
    low_invs = (
        db.query(Inventory)
        .filter(Inventory.availability_status.in_(["Low Stock", "Out of Stock"]))
        .limit(12)
        .all()
    )
    low_items = [
        {
            "name": i.product.name if i.product else f"#{i.product_id}",
            "shelf_name": i.shelf.name if i.shelf else "Unassigned",
            "visible_qty": i.estimated_visible_quantity,
            "registered_qty": i.registered_quantity,
            "min_threshold": i.min_stock_threshold,
        }
        for i in low_invs
    ]
    recent_ins = db.query(ShelfInspection).order_by(ShelfInspection.created_at.desc()).limit(6).all()
    inspections = [
        {
            "id": ins.id,
            "shelf_name": ins.shelf.name if ins.shelf else "General Shelf",
            "condition": ins.condition_status,
            "total_detected": ins.total_detected,
            "empty_spaces": ins.empty_spaces_count,
            "engine": ins.detection_engine,
            "is_demo": ins.is_demo_data,
        }
        for ins in recent_ins
    ]
    active_inspection = None
    if inspection_id:
        ins = db.query(ShelfInspection).filter(ShelfInspection.id == inspection_id).first()
        if ins:
            active_inspection = {
                "id": ins.id,
                "shelf_name": ins.shelf.name if ins.shelf else "General Shelf",
                "condition": ins.condition_status,
                "total_detected": ins.total_detected,
                "empty_spaces": ins.empty_spaces_count,
                "misplaced": ins.misplaced_count,
                "engine": ins.detection_engine,
                "summary": ins.summary,
            }

    today = date.today()
    exp_recs = db.query(ExpiryRecord).order_by(ExpiryRecord.expiry_date.asc()).limit(10).all()
    expiring = [
        {
            "name": e.product.name if e.product else f"#{e.product_id}",
            "expiry_date": e.expiry_date.isoformat(),
            "days_remaining": (e.expiry_date - today).days,
        }
        for e in exp_recs
        if (e.expiry_date - today).days <= 30
    ]
    mism = db.query(PriceVerificationRecord).filter(PriceVerificationRecord.is_mismatch == True).limit(10).all()
    price_mismatches = [
        {
            "name": m.product.name if m.product else f"#{m.product_id}",
            "registered_price": m.registered_price,
            "extracted_price": m.extracted_price,
        }
        for m in mism
    ]
    urg = (
        db.query(Alert)
        .filter(Alert.status != "resolved")
        .order_by(Alert.created_at.desc())
        .limit(8)
        .all()
    )
    urgent_alerts = [{"severity": a.severity, "title": a.title, "type": a.alert_type} for a in urg]

    return {
        "summary": summary,
        "low_stock_items": low_items,
        "recent_inspections": inspections,
        "active_inspection": active_inspection,
        "expiring_items": expiring,
        "price_mismatches": price_mismatches,
        "urgent_alerts": urgent_alerts,
    }
