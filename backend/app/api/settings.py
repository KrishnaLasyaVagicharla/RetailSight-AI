import json
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.ai.detector import get_detector_status
from app.ai.ocr_service import get_ocr_status
from app.ai.vlm_service import get_ai_status
from app.api.deps import get_current_user, require_admin
from app.database.session import get_db
from app.models.models import SystemSetting, User
from app.schemas.schemas import SettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("")
def get_settings_bundle(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.query(SystemSetting).all()
    values = {}
    for r in rows:
        try:
            values[r.key] = json.loads(r.value_json)
        except Exception:
            values[r.key] = {}
    return {
        "values": values,
        "ai_status": {
            "detector": get_detector_status(),
            "ocr": get_ocr_status(),
            "vlm": get_ai_status(),
        },
    }


@router.put("")
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    for key, val in payload.values.items():
        row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        encoded = json.dumps(val)
        if row:
            row.value_json = encoded
        else:
            db.add(SystemSetting(key=key, value_json=encoded))
    db.commit()
    return {"updated": True}
