import json
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session
from app.ai.rag_service import rebuild_index
from app.ai.vlm_service import generate_assistant_reply, get_ai_status
from app.api.deps import get_current_user, require_admin
from app.database.session import get_db
from app.models.models import AIConversation, AIMessageFeedback, ShelfInspection, User
from app.schemas.schemas import AssistantEditRequest, AssistantFeedbackRequest
from app.services.analytics_service import build_ai_context_snapshot
from app.utils.file_storage import resolve_upload_path, save_upload_image

router = APIRouter(prefix="/api/assistant", tags=["AI Assistant"])


@router.get("/status")
def assistant_status(current_user: User = Depends(get_current_user)):
    return get_ai_status()


@router.post("/rebuild-index")
def rebuild_rag_index(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return rebuild_index(db)


@router.get("/history")
def list_history(
    session_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(AIConversation).filter(AIConversation.user_id == current_user.id)
    if session_id:
        q = q.filter(AIConversation.session_id == session_id)
    rows = q.order_by(AIConversation.created_at.asc(), AIConversation.id.asc()).limit(100).all()
    msg_ids = [r.id for r in rows]
    fb_map: dict[int, str] = {}
    if msg_ids:
        fbs = (
            db.query(AIMessageFeedback)
            .filter(AIMessageFeedback.user_id == current_user.id, AIMessageFeedback.message_id.in_(msg_ids))
            .all()
        )
        fb_map = {f.message_id: f.rating for f in fbs}
    out = []
    for r in rows:
        try:
            sources = json.loads(r.sources_json or "[]")
        except Exception:
            sources = []
        out.append({
            "id": r.id,
            "session_id": r.session_id,
            "inspection_id": r.inspection_id,
            "role": r.role,
            "message": r.message,
            "language": r.language,
            "image_path": r.image_path,
            "sources": sources,
            "mode": r.mode,
            "feedback": fb_map.get(r.id),
            "created_at": r.created_at.isoformat(),
        })
    return out


@router.post("/chat")
async def chat_with_assistant(
    message: str = Form(...),
    session_id: str | None = Form(default=None),
    language: str = Form(default="en"),
    inspection_id: int | None = Form(default=None),
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sid = session_id or f"sess_{uuid.uuid4().hex[:10]}"
    img_path_abs = None
    img_url = None
    if image is not None and image.filename:
        img_path_abs, img_url = await save_upload_image(image, subdir="assistant")
    elif inspection_id:
        insp = db.query(ShelfInspection).filter(ShelfInspection.id == inspection_id).first()
        if insp and insp.original_image_path:
            img_path_abs = resolve_upload_path(insp.original_image_path)

    # Save user message
    user_msg = AIConversation(
        session_id=sid,
        user_id=current_user.id,
        inspection_id=inspection_id,
        role="user",
        message=message.strip(),
        language=language,
        image_path=img_url,
        mode="user",
    )
    db.add(user_msg)
    db.flush()

    prev = (
        db.query(AIConversation)
        .filter(AIConversation.session_id == sid, AIConversation.user_id == current_user.id)
        .order_by(AIConversation.created_at.asc())
        .all()
    )
    history = [{"role": p.role, "message": p.message} for p in prev[:-1][-6:]]

    context = build_ai_context_snapshot(db, inspection_id=inspection_id)
    res = await generate_assistant_reply(
        user_message=message.strip(),
        context_snapshot=context,
        language=language,
        image_path=img_path_abs,
        history=history,
        db=db,
        session_id=sid,
    )

    sources = [
        {"type": "summary", "label": f"Products: {context['summary']['total_products']} | Low Stock: {context['summary']['low_stock_count']}"},
    ]
    for rc in (res.get("rag_chunks") or [])[:3]:
        sources.append({"type": "rag", "label": f"RAG: {rc.get('label')} ({rc.get('score')})"})
    if context.get("active_inspection"):
        ai = context["active_inspection"]
        sources.append({"type": "inspection", "label": f"Inspection #{ai['id']} ({ai['shelf_name']})"})
    if img_url:
        sources.append({"type": "image", "label": "Uploaded Query Image"})

    asst_msg = AIConversation(
        session_id=sid,
        user_id=current_user.id,
        inspection_id=inspection_id,
        role="assistant",
        message=res["reply"],
        language=language,
        sources_json=json.dumps(sources),
        mode=res["mode"],
    )
    db.add(asst_msg)
    db.commit()
    db.refresh(asst_msg)

    return {
        "session_id": sid,
        "user_message_id": user_msg.id,
        "assistant_message": {
            "id": asst_msg.id,
            "session_id": sid,
            "role": "assistant",
            "message": asst_msg.message,
            "language": asst_msg.language,
            "sources": sources,
            "mode": asst_msg.mode,
            "feedback": None,
            "created_at": asst_msg.created_at.isoformat(),
        },
        "user_image_url": img_url,
    }


@router.put("/messages/{message_id}/feedback")
def set_message_feedback(
    message_id: int,
    payload: AssistantFeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = db.query(AIConversation).filter(AIConversation.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")
    if msg.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You cannot submit feedback for another user's conversation.")
    if msg.role != "assistant":
        raise HTTPException(status_code=400, detail="Feedback can only be submitted on assistant responses.")

    existing = (
        db.query(AIMessageFeedback)
        .filter(AIMessageFeedback.message_id == message_id, AIMessageFeedback.user_id == current_user.id)
        .first()
    )
    if payload.rating is None:
        if existing:
            db.delete(existing)
            db.commit()
        return {"message_id": message_id, "feedback": None}

    if existing:
        existing.rating = payload.rating
    else:
        db.add(AIMessageFeedback(message_id=message_id, user_id=current_user.id, rating=payload.rating))
    db.commit()
    return {"message_id": message_id, "feedback": payload.rating}


@router.put("/messages/{message_id}/edit")
async def edit_user_message(
    message_id: int,
    payload: AssistantEditRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Edit a user's own message, discard stale subsequent replies, and regenerate via Groq + RAG."""
    msg = db.query(AIConversation).filter(AIConversation.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")
    if msg.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only edit your own messages.")
    if msg.role != "user":
        raise HTTPException(status_code=400, detail="Assistant messages cannot be edited.")

    new_text = payload.message.strip()
    if not new_text:
        raise HTTPException(status_code=400, detail="Message text cannot be empty.")

    effective_lang = payload.language or msg.language or "en"
    msg.message = new_text
    msg.language = effective_lang

    # Remove stale messages after the edited user message in the same session (ChatGPT-style branch)
    subsequent = (
        db.query(AIConversation)
        .filter(
            AIConversation.session_id == msg.session_id,
            AIConversation.user_id == current_user.id,
            AIConversation.id > msg.id,
        )
        .order_by(AIConversation.id.asc())
        .all()
    )
    removed_ids = [s.id for s in subsequent]
    if removed_ids:
        db.query(AIMessageFeedback).filter(AIMessageFeedback.message_id.in_(removed_ids)).delete(synchronize_session=False)
        for s in subsequent:
            db.delete(s)
    db.flush()

    # Build prior history strictly before this edited message
    prior_rows = (
        db.query(AIConversation)
        .filter(
            AIConversation.session_id == msg.session_id,
            AIConversation.user_id == current_user.id,
            AIConversation.id < msg.id,
        )
        .order_by(AIConversation.created_at.asc(), AIConversation.id.asc())
        .all()
    )
    history = [{"role": p.role, "message": p.message} for p in prior_rows[-6:]]

    img_path_abs = None
    if msg.image_path:
        img_path_abs = resolve_upload_path(msg.image_path)
    elif msg.inspection_id:
        insp = db.query(ShelfInspection).filter(ShelfInspection.id == msg.inspection_id).first()
        if insp and insp.original_image_path:
            img_path_abs = resolve_upload_path(insp.original_image_path)

    context = build_ai_context_snapshot(db, inspection_id=msg.inspection_id)
    res = await generate_assistant_reply(
        user_message=new_text,
        context_snapshot=context,
        language=effective_lang,
        image_path=img_path_abs,
        history=history,
        db=db,
        session_id=msg.session_id,
    )

    sources = [
        {"type": "summary", "label": f"Products: {context['summary']['total_products']} | Low Stock: {context['summary']['low_stock_count']}"},
    ]
    for rc in (res.get("rag_chunks") or [])[:3]:
        sources.append({"type": "rag", "label": f"RAG: {rc.get('label')} ({rc.get('score')})"})
    if context.get("active_inspection"):
        ai = context["active_inspection"]
        sources.append({"type": "inspection", "label": f"Inspection #{ai['id']} ({ai['shelf_name']})"})
    if msg.image_path:
        sources.append({"type": "image", "label": "Uploaded Query Image"})

    asst_msg = AIConversation(
        session_id=msg.session_id,
        user_id=current_user.id,
        inspection_id=msg.inspection_id,
        role="assistant",
        message=res["reply"],
        language=effective_lang,
        sources_json=json.dumps(sources),
        mode=res["mode"],
    )
    db.add(asst_msg)
    db.commit()
    db.refresh(msg)
    db.refresh(asst_msg)

    return {
        "session_id": msg.session_id,
        "edited_message": {
            "id": msg.id,
            "session_id": msg.session_id,
            "role": "user",
            "message": msg.message,
            "language": msg.language,
            "image_path": msg.image_path,
            "created_at": msg.created_at.isoformat(),
        },
        "removed_message_ids": removed_ids,
        "assistant_message": {
            "id": asst_msg.id,
            "session_id": msg.session_id,
            "role": "assistant",
            "message": asst_msg.message,
            "language": asst_msg.language,
            "sources": sources,
            "mode": asst_msg.mode,
            "feedback": None,
            "created_at": asst_msg.created_at.isoformat(),
        },
    }


@router.delete("/messages/{message_id}")
def delete_message(
    message_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete an individual message owned by the user (and paired assistant reply for user messages)."""
    msg = db.query(AIConversation).filter(AIConversation.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")
    if msg.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own messages.")

    to_delete = [msg]
    if msg.role == "user":
        next_msg = (
            db.query(AIConversation)
            .filter(
                AIConversation.session_id == msg.session_id,
                AIConversation.user_id == current_user.id,
                AIConversation.id > msg.id,
            )
            .order_by(AIConversation.id.asc())
            .first()
        )
        if next_msg and next_msg.role == "assistant":
            to_delete.append(next_msg)

    deleted_ids = [m.id for m in to_delete]
    db.query(AIMessageFeedback).filter(AIMessageFeedback.message_id.in_(deleted_ids)).delete(synchronize_session=False)
    for m in to_delete:
        db.delete(m)
    db.commit()
    return {"status": "deleted", "deleted_ids": deleted_ids}
