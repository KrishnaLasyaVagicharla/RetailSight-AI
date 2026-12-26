import json
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.database.config import settings
from app.database.session import get_db
from app.models.models import Report, User
from app.schemas.schemas import ReportGenerateRequest
from app.services.pdf_service import generate_pdf_report

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("")
def list_reports(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.query(Report).order_by(Report.created_at.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "report_type": r.report_type,
            "title": r.title,
            "store_id": r.store_id,
            "store_name": r.store.name if r.store else "All Stores",
            "shelf_id": r.shelf_id,
            "shelf_name": r.shelf.name if r.shelf else "All Shelves",
            "generated_by": r.generated_by.full_name if r.generated_by else "System",
            "file_path": r.file_path,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    title = payload.title or f"RetailSight {payload.report_type.title()} Report"
    pdf_path, rel_url = generate_pdf_report(
        db=db,
        report_type=payload.report_type,
        title=title,
        store_id=payload.store_id,
        shelf_id=payload.shelf_id,
        inspection_id=payload.inspection_id,
    )
    rep = Report(
        store_id=payload.store_id,
        shelf_id=payload.shelf_id,
        generated_by_id=current_user.id,
        report_type=payload.report_type,
        title=title,
        file_path=rel_url,
        parameters_json=json.dumps(payload.model_dump()),
    )
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return {
        "id": rep.id,
        "title": rep.title,
        "report_type": rep.report_type,
        "file_path": rep.file_path,
        "created_at": rep.created_at.isoformat(),
    }


@router.get("/{report_id}/download")
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rep = db.query(Report).filter(Report.id == report_id).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    filename = Path(rep.file_path).name
    target = (settings.reports_path / filename).resolve()
    if not target.exists():
        raise HTTPException(status_code=404, detail="Report PDF file not found on disk.")
    return FileResponse(path=str(target), media_type="application/pdf", filename=filename)
