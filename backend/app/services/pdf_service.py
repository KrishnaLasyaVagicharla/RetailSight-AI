"""Professional PDF report generator using ReportLab."""
from __future__ import annotations
from datetime import date, datetime, timezone
from pathlib import Path
import uuid
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session
from app.database.config import settings
from app.models.models import (
    Alert,
    DetectedProduct,
    ExpiryRecord,
    Inventory,
    PriceVerificationRecord,
    RestockingTask,
    Shelf,
    ShelfInspection,
    Store,
)
from app.utils.file_storage import ensure_storage_dirs, resolve_upload_path

NAVY = colors.HexColor("#0f2537")
TEAL = colors.HexColor("#0d9488")
LIGHT_BG = colors.HexColor("#f1f5f9")
MUTED = colors.HexColor("#64748b")


def generate_pdf_report(
    db: Session,
    report_type: str,
    title: str,
    store_id: int | None = None,
    shelf_id: int | None = None,
    inspection_id: int | None = None,
) -> tuple[Path, str]:
    ensure_storage_dirs()
    filename = f"retailsight_{report_type}_{uuid.uuid4().hex[:8]}.pdf"
    out_path = settings.reports_path / filename

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("RSTitle", parent=styles["Heading1"], textColor=NAVY, fontSize=18, spaceAfter=4)
    subtitle_style = ParagraphStyle("RSSub", parent=styles["Normal"], textColor=TEAL, fontSize=10, spaceAfter=14)
    h2_style = ParagraphStyle("RSH2", parent=styles["Heading2"], textColor=NAVY, fontSize=12, spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle("RSBody", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#1e293b"))
    small_style = ParagraphStyle("RSSmall", parent=styles["Normal"], fontSize=8, textColor=MUTED)

    story = []
    store = db.query(Store).filter(Store.id == store_id).first() if store_id else None
    shelf = db.query(Shelf).filter(Shelf.id == shelf_id).first() if shelf_id else None

    story.append(Paragraph("RetailSight AI", title_style))
    story.append(Paragraph("See. Detect. Analyze. Improve. — Automated Retail Shelf Report", subtitle_style))

    meta_rows = [
        ["Report Title", title, "Generated On", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")],
        ["Report Type", report_type.title(), "Store", store.name if store else "All Stores"],
        ["Shelf", f"{shelf.name} ({shelf.code})" if shelf else "All Shelves", "Source", "Live Database Records"],
    ]
    meta_table = Table(meta_rows, colWidths=[1.1 * inch, 2.3 * inch, 1.1 * inch, 2.3 * inch])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 10))

    # Inspection snapshot if selected or latest
    insp = None
    if inspection_id:
        insp = db.query(ShelfInspection).filter(ShelfInspection.id == inspection_id).first()
    elif shelf_id:
        insp = db.query(ShelfInspection).filter(ShelfInspection.shelf_id == shelf_id).order_by(ShelfInspection.created_at.desc()).first()
    else:
        q = db.query(ShelfInspection)
        if store_id:
            q = q.filter(ShelfInspection.store_id == store_id)
        insp = q.order_by(ShelfInspection.created_at.desc()).first()

    if insp:
        story.append(Paragraph("Latest Shelf Inspection Summary", h2_style))
        demo_flag = " (Seeded Demonstration Data)" if insp.is_demo_data else ""
        story.append(Paragraph(
            f"<b>Inspection #{insp.id}{demo_flag}</b> | Condition: <b>{insp.condition_status}</b> | "
            f"Detected Regions/Products: <b>{insp.total_detected}</b> | Empty Spaces: <b>{insp.empty_spaces_count}</b> | "
            f"Misplaced: <b>{insp.misplaced_count}</b> | Engine: <i>{insp.detection_engine}</i>",
            body_style,
        ))
        story.append(Spacer(1, 4))
        story.append(Paragraph(insp.summary or "No summary recorded.", body_style))

        img_path = resolve_upload_path(insp.annotated_image_path)
        if img_path and img_path.exists():
            story.append(Spacer(1, 8))
            try:
                rl_img = RLImage(str(img_path), width=5.6 * inch, height=3.1 * inch, kind="proportional")
                story.append(rl_img)
                story.append(Paragraph("Analyzed shelf image with visual detections and empty-zone markers.", small_style))
            except Exception:
                pass

        dets = db.query(DetectedProduct).filter(DetectedProduct.inspection_id == insp.id).limit(15).all()
        if dets:
            story.append(Paragraph("Detected Items (Top 15)", h2_style))
            det_rows = [["Label", "Category", "Zone", "Confidence", "Status"]]
            for d in dets:
                st = "Misplaced" if d.is_misplaced else ("Verified" if d.is_verified else "Pending Review")
                det_rows.append([d.detected_label, d.detected_category, d.zone, f"{int(d.confidence * 100)}%", st])
            dt = Table(det_rows, colWidths=[2.1 * inch, 1.5 * inch, 1.0 * inch, 0.9 * inch, 1.3 * inch])
            dt.setStyle(_standard_table_style())
            story.append(dt)

    # Inventory summary table
    story.append(Paragraph("Inventory Status (Visible Estimate vs. Warehouse Registered)", h2_style))
    inv_q = db.query(Inventory)
    if store_id:
        inv_q = inv_q.filter(Inventory.store_id == store_id)
    if shelf_id:
        inv_q = inv_q.filter(Inventory.shelf_id == shelf_id)
    invs = inv_q.limit(20).all()
    if invs:
        inv_rows = [["Product", "SKU", "Warehouse Qty", "Visible Est.", "Min Thr.", "Status"]]
        for i in invs:
            inv_rows.append([
                i.product.name[:30] if i.product else f"#{i.product_id}",
                i.product.sku if i.product else "-",
                str(i.registered_quantity),
                str(i.estimated_visible_quantity),
                str(i.min_stock_threshold),
                i.availability_status,
            ])
        it = Table(inv_rows, colWidths=[2.2 * inch, 1.1 * inch, 0.95 * inch, 0.85 * inch, 0.7 * inch, 1.0 * inch])
        it.setStyle(_standard_table_style())
        story.append(it)
    else:
        story.append(Paragraph("No inventory records match the selected filters.", body_style))

    # Alerts & Restocking
    alert_q = db.query(Alert).filter(Alert.status != "resolved")
    if store_id:
        alert_q = alert_q.filter(Alert.store_id == store_id)
    alerts = alert_q.order_by(Alert.created_at.desc()).limit(10).all()
    if alerts:
        story.append(Paragraph("Active Alerts", h2_style))
        a_rows = [["Severity", "Type", "Title", "Status"]]
        for a in alerts:
            a_rows.append([a.severity.upper(), a.alert_type.replace("_", " ").title(), a.title[:52], a.status.title()])
        at = Table(a_rows, colWidths=[0.9 * inch, 1.3 * inch, 3.6 * inch, 1.0 * inch])
        at.setStyle(_standard_table_style())
        story.append(at)

    rt_q = db.query(RestockingTask).filter(RestockingTask.status != "completed")
    if store_id:
        rt_q = rt_q.filter(RestockingTask.store_id == store_id)
    restocks = rt_q.limit(10).all()
    if restocks:
        story.append(Paragraph("Restocking Recommendations", h2_style))
        r_rows = [["Product", "Priority", "Visible Qty", "Suggested Qty", "Status"]]
        for r in restocks:
            r_rows.append([
                r.product.name[:32] if r.product else f"#{r.product_id}",
                r.priority,
                str(r.current_visible_qty),
                str(r.suggested_qty),
                r.status.title(),
            ])
        rt = Table(r_rows, colWidths=[2.6 * inch, 0.9 * inch, 0.95 * inch, 1.05 * inch, 1.3 * inch])
        rt.setStyle(_standard_table_style())
        story.append(rt)

    # Expiry & Price verification quick summaries
    today = date.today()
    exp_q = db.query(ExpiryRecord).order_by(ExpiryRecord.expiry_date.asc()).limit(8).all()
    near_exp = [e for e in exp_q if (e.expiry_date - today).days <= 30]
    if near_exp:
        story.append(Paragraph("Expiry Alerts (<= 30 Days)", h2_style))
        e_rows = [["Product", "Batch", "Expiry Date", "Days Left", "OCR Status"]]
        for e in near_exp:
            e_rows.append([
                e.product.name[:28] if e.product else f"#{e.product_id}",
                e.batch_code or "-",
                e.expiry_date.isoformat(),
                str((e.expiry_date - today).days),
                e.verification_status.title(),
            ])
        et = Table(e_rows, colWidths=[2.4 * inch, 1.1 * inch, 1.1 * inch, 0.9 * inch, 1.3 * inch])
        et.setStyle(_standard_table_style())
        story.append(et)

    pm_q = db.query(PriceVerificationRecord).filter(PriceVerificationRecord.is_mismatch == True).limit(8).all()
    if pm_q:
        story.append(Paragraph("Potential Price Mismatches", h2_style))
        p_rows = [["Product", "Catalog Price", "Shelf Tag Price", "Diff", "Status"]]
        for p in pm_q:
            p_rows.append([
                p.product.name[:28] if p.product else f"#{p.product_id}",
                f"Rs. {p.registered_price:.2f}",
                f"Rs. {p.extracted_price:.2f}",
                f"Rs. {p.price_difference:+.2f}",
                p.verification_status.title(),
            ])
        pt = Table(p_rows, colWidths=[2.4 * inch, 1.1 * inch, 1.1 * inch, 0.9 * inch, 1.3 * inch])
        pt.setStyle(_standard_table_style())
        story.append(pt)

    story.append(Spacer(1, 14))
    story.append(Paragraph(
        "Transparency Note: Visually estimated quantities and OCR/CV outputs should be verified by store personnel. "
        "Any record marked as 'Seeded Demonstration Data' is sample data for workflow evaluation.",
        small_style,
    ))

    doc.build(story)
    return out_path, f"/reports/{filename}"


def _standard_table_style() -> TableStyle:
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ])
