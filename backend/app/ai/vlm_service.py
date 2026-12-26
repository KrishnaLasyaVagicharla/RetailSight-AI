"""Multimodal Vision-Language & RAG LLM Assistant (Groq, Gemini, OpenAI, Ollama + Local Grounded Mode)."""
from __future__ import annotations
import asyncio
import base64
import mimetypes
from pathlib import Path
import time
from typing import Any
import httpx
from sqlalchemy.orm import Session
from app.ai.langfuse_service import RagTraceRecorder, get_langfuse_status
from app.ai.rag_service import get_rag_status, retrieve_top_k
from app.database.config import settings
from app.monitoring.metrics import (
    AI_ASSISTANT_QUESTIONS_TOTAL,
    AI_ASSISTANT_REQUESTS_TOTAL,
    AI_ASSISTANT_RESPONSE_SECONDS,
    record_llm_usage,
)


def get_ai_status() -> dict[str, Any]:
    provider = settings.active_ai_provider
    return {
        "active_provider": provider,
        "configured_preference": settings.AI_PROVIDER,
        "groq_configured": bool(settings.GROQ_API_KEY),
        "groq_model": settings.GROQ_MODEL,
        "gemini_configured": bool(settings.GEMINI_API_KEY),
        "openai_configured": bool(settings.OPENAI_API_KEY),
        "ollama_url": settings.OLLAMA_BASE_URL,
        "rag": get_rag_status(),
        "langfuse": get_langfuse_status(),
        "mode_label": (
            f"Groq RAG ({settings.GROQ_MODEL})"
            if provider == "groq"
            else (
                f"External VLM ({provider.upper()})"
                if provider in ("gemini", "openai", "ollama")
                else "Local Grounded Demo Mode (No External API Key)"
            )
        ),
        "setup_hint": (
            None
            if provider != "local"
            else "Set GROQ_API_KEY (recommended for RAG), GEMINI_API_KEY, or OPENAI_API_KEY in .env to enable live LLM responses."
        ),
    }


def _encode_image_b64(image_path: str | Path) -> tuple[str, str] | None:
    p = Path(image_path)
    if not p.exists():
        return None
    mime, _ = mimetypes.guess_type(str(p))
    if not mime:
        mime = "image/jpeg"
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return mime, data


async def generate_assistant_reply(
    user_message: str,
    context_snapshot: dict[str, Any],
    language: str = "en",
    image_path: str | Path | None = None,
    history: list[dict[str, str]] | None = None,
    db: Session | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    provider = settings.active_ai_provider
    lang_name = {"en": "English", "hi": "Hindi (हिन्दी)", "te": "Telugu (తెలుగు)"}.get(language, "English")
    tracer = RagTraceRecorder(user_message=user_message, language=language, session_id=session_id)
    req_t0 = time.perf_counter()
    AI_ASSISTANT_QUESTIONS_TOTAL.labels(language=language or "en", mode=provider).inc()

    # 1. FAISS Top-k RAG Retrieval (non-blocking fallback if embeddings aren't built/loaded)
    rag_chunks: list[dict[str, Any]] = []
    retrieval_sec = 0.0
    if db is not None:
        rag_chunks, retrieval_sec = retrieve_top_k(user_message, db=db, k=settings.RAG_TOP_K)
        tracer.record_span(
            name="faiss_rag_retrieval",
            input_data={"query": user_message, "top_k": settings.RAG_TOP_K},
            output_data={"retrieved_count": len(rag_chunks)},
            metadata={
                "sources": [{"label": c.get("label"), "score": c.get("score")} for c in rag_chunks],
                "embedding_model": settings.EMBEDDING_MODEL,
            },
            duration_ms=round(retrieval_sec * 1000, 2),
        )

    system_prompt = (
        "You are RetailSight Assistant, an accurate retail shelf monitoring & inventory AI.\n"
        "STRICT RULES:\n"
        "1. Rely ONLY on the retrieved RAG context, database context snapshot, and attached image (if any).\n"
        "2. NEVER invent product quantities, prices, expiry dates, or shelf inspections.\n"
        "3. If something is missing from the data, say so explicitly.\n"
        f"4. Respond clearly and concisely in {lang_name}.\n"
        "5. Provide practical restocking or inspection suggestions when relevant."
    )

    context_text = _format_context(context_snapshot, rag_chunks)

    # 2. Groq Cloud API (Primary RAG LLM)
    if provider == "groq" and settings.GROQ_API_KEY:
        t0 = time.perf_counter()
        try:
            reply, usage = await _call_groq(system_prompt, user_message, context_text, history)
            elapsed = time.perf_counter() - t0
            record_llm_usage(
                provider="groq",
                model=settings.GROQ_MODEL,
                elapsed_sec=elapsed,
                success=True,
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
                total_tokens=usage.get("total_tokens", 0),
                input_cost_per_1m_usd=settings.GROQ_INPUT_COST_PER_1M_USD,
                output_cost_per_1m_usd=settings.GROQ_OUTPUT_COST_PER_1M_USD,
            )
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="groq", language=language, status="ok").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="groq", mode="groq_rag").observe(time.perf_counter() - req_t0)
            tracer.record_generation(
                name="groq_llm_generation",
                model=settings.GROQ_MODEL,
                prompt_text=f"{context_text}\n\nQuestion: {user_message}",
                output_text=reply,
                usage=usage,
                metadata={"latency_ms": round(elapsed * 1000, 2), "rag_chunks": len(rag_chunks)},
            )
            tracer.finish(reply)
            return {
                "reply": reply,
                "mode": "groq_rag",
                "provider": "groq",
                "rag_chunks": rag_chunks,
                "token_usage": usage,
                "trace_id": tracer.trace_id,
            }
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            record_llm_usage(
                provider="groq",
                model=settings.GROQ_MODEL,
                elapsed_sec=elapsed,
                success=False,
            )
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="groq", language=language, status="error").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="groq", mode="local_grounded_fallback").observe(time.perf_counter() - req_t0)
            tracer.record_generation(
                name="groq_llm_generation",
                model=settings.GROQ_MODEL,
                prompt_text=user_message,
                output_text="",
                error=str(exc),
            )
            local = _local_grounded_reply(user_message, context_snapshot, language, has_image=bool(image_path), rag_chunks=rag_chunks)
            local["reply"] = f"[Groq API unavailable: {exc}. Falling back to Local Grounded Mode.]\n\n{local['reply']}"
            local["mode"] = "local_grounded_fallback"
            tracer.finish(local["reply"], error=str(exc))
            return local

    if provider == "gemini" and settings.GEMINI_API_KEY:
        t0 = time.perf_counter()
        try:
            reply = await _call_gemini(system_prompt, user_message, context_text, image_path, history)
            elapsed = time.perf_counter() - t0
            record_llm_usage(provider="gemini", model=settings.GEMINI_MODEL, elapsed_sec=elapsed, success=True)
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="gemini", language=language, status="ok").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="gemini", mode="gemini_vlm").observe(time.perf_counter() - req_t0)
            tracer.record_generation("gemini_vlm_generation", settings.GEMINI_MODEL, user_message, reply)
            tracer.finish(reply)
            return {"reply": reply, "mode": "gemini_vlm", "provider": "gemini", "rag_chunks": rag_chunks, "trace_id": tracer.trace_id}
        except Exception as exc:
            record_llm_usage(provider="gemini", model=settings.GEMINI_MODEL, elapsed_sec=time.perf_counter() - t0, success=False)
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="gemini", language=language, status="error").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="gemini", mode="local_grounded_fallback").observe(time.perf_counter() - req_t0)
            local = _local_grounded_reply(user_message, context_snapshot, language, has_image=bool(image_path), rag_chunks=rag_chunks)
            local["reply"] = f"[Gemini API unavailable: {exc}. Falling back to Local Grounded Mode.]\n\n{local['reply']}"
            local["mode"] = "local_grounded_fallback"
            tracer.finish(local["reply"], error=str(exc))
            return local

    if provider == "openai" and settings.OPENAI_API_KEY:
        t0 = time.perf_counter()
        try:
            reply = await _call_openai(system_prompt, user_message, context_text, image_path, history)
            elapsed = time.perf_counter() - t0
            record_llm_usage(provider="openai", model=settings.OPENAI_MODEL, elapsed_sec=elapsed, success=True)
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="openai", language=language, status="ok").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="openai", mode="openai_vlm").observe(time.perf_counter() - req_t0)
            tracer.record_generation("openai_vlm_generation", settings.OPENAI_MODEL, user_message, reply)
            tracer.finish(reply)
            return {"reply": reply, "mode": "openai_vlm", "provider": "openai", "rag_chunks": rag_chunks, "trace_id": tracer.trace_id}
        except Exception as exc:
            record_llm_usage(provider="openai", model=settings.OPENAI_MODEL, elapsed_sec=time.perf_counter() - t0, success=False)
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="openai", language=language, status="error").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="openai", mode="local_grounded_fallback").observe(time.perf_counter() - req_t0)
            local = _local_grounded_reply(user_message, context_snapshot, language, has_image=bool(image_path), rag_chunks=rag_chunks)
            local["reply"] = f"[OpenAI API unavailable: {exc}. Falling back to Local Grounded Mode.]\n\n{local['reply']}"
            local["mode"] = "local_grounded_fallback"
            tracer.finish(local["reply"], error=str(exc))
            return local

    if provider == "ollama":
        t0 = time.perf_counter()
        try:
            reply = await _call_ollama(system_prompt, user_message, context_text, image_path)
            elapsed = time.perf_counter() - t0
            record_llm_usage(provider="ollama", model=settings.OLLAMA_MODEL, elapsed_sec=elapsed, success=True)
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="ollama", language=language, status="ok").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="ollama", mode="ollama_vlm").observe(time.perf_counter() - req_t0)
            tracer.finish(reply)
            return {"reply": reply, "mode": "ollama_vlm", "provider": "ollama", "rag_chunks": rag_chunks, "trace_id": tracer.trace_id}
        except Exception as exc:
            record_llm_usage(provider="ollama", model=settings.OLLAMA_MODEL, elapsed_sec=time.perf_counter() - t0, success=False)
            AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="ollama", language=language, status="error").inc()
            AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="ollama", mode="local_grounded_fallback").observe(time.perf_counter() - req_t0)
            local = _local_grounded_reply(user_message, context_snapshot, language, has_image=bool(image_path), rag_chunks=rag_chunks)
            local["reply"] = f"[Ollama unavailable at {settings.OLLAMA_BASE_URL}: {exc}. Falling back to Local Grounded Mode.]\n\n{local['reply']}"
            local["mode"] = "local_grounded_fallback"
            tracer.finish(local["reply"], error=str(exc))
            return local

    AI_ASSISTANT_REQUESTS_TOTAL.labels(provider="local", language=language, status="ok").inc()
    AI_ASSISTANT_RESPONSE_SECONDS.labels(provider="local", mode="local_grounded").observe(time.perf_counter() - req_t0)
    local = _local_grounded_reply(user_message, context_snapshot, language, has_image=bool(image_path), rag_chunks=rag_chunks)
    tracer.finish(local["reply"])
    local["trace_id"] = tracer.trace_id
    return local


def _format_context(ctx: dict[str, Any], rag_chunks: list[dict[str, Any]] | None = None) -> str:
    lines = []
    if rag_chunks:
        lines.append("=== RETRIEVED FAISS VECTOR CONTEXT (TOP-K) ===")
        for idx, c in enumerate(rag_chunks, 1):
            lines.append(f"[{idx}] ({c.get('label')}, score={c.get('score')}): {c.get('text')}")
        lines.append("")

    lines.append("=== ACTUAL DATABASE CONTEXT ===")
    s = ctx.get("summary", {})
    lines.append(
        f"Products: {s.get('total_products', 0)} | Low Stock: {s.get('low_stock_count', 0)} | "
        f"Out of Stock: {s.get('out_of_stock_count', 0)} | Empty Shelves: {s.get('empty_shelves_count', 0)} | "
        f"Near Expiry: {s.get('near_expiry_count', 0)} | Pending Alerts: {s.get('pending_alerts_count', 0)} | "
        f"Price Mismatches: {s.get('price_mismatch_count', 0)}"
    )
    if ctx.get("low_stock_items"):
        lines.append("Low/Out-of-Stock Items: " + "; ".join(
            f"{i['name']} (Visible: {i['visible_qty']}, Warehouse: {i['registered_qty']}, Min: {i['min_threshold']})"
            for i in ctx["low_stock_items"][:10]
        ))
    if ctx.get("recent_inspections"):
        lines.append("Recent Shelf Inspections: " + "; ".join(
            f"#{i['id']} {i['shelf_name']} [{i['condition']}] detected={i['total_detected']} empty={i['empty_spaces']} engine={i['engine']}{' (DEMO)' if i.get('is_demo') else ''}"
            for i in ctx["recent_inspections"][:6]
        ))
    if ctx.get("active_inspection"):
        ai = ctx["active_inspection"]
        lines.append(f"Selected Inspection #{ai['id']} ({ai['shelf_name']}): Condition={ai['condition']}, Detected={ai['total_detected']}, Empty={ai['empty_spaces']}, Misplaced={ai['misplaced']}, Summary={ai['summary']}")
    if ctx.get("expiring_items"):
        lines.append("Expiring Soon: " + "; ".join(
            f"{i['name']} (Exp: {i['expiry_date']}, {i['days_remaining']} days)"
            for i in ctx["expiring_items"][:6]
        ))
    if ctx.get("price_mismatches"):
        lines.append("Price Mismatches: " + "; ".join(
            f"{i['name']} (Catalog: ₹{i['registered_price']}, Shelf: ₹{i['extracted_price']})"
            for i in ctx["price_mismatches"][:6]
        ))
    if ctx.get("urgent_alerts"):
        lines.append("Urgent Alerts: " + "; ".join(
            f"[{a['severity'].upper()}] {a['title']}" for a in ctx["urgent_alerts"][:6]
        ))
    return "\n".join(lines)


async def _call_groq(
    system_prompt: str,
    user_message: str,
    context_text: str,
    history: list[dict[str, str]] | None,
) -> tuple[str, dict[str, int]]:
    from groq import Groq  # type: ignore

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for h in (history or [])[-6:]:
        messages.append({"role": h["role"], "content": h["message"]})
    messages.append({"role": "user", "content": f"{context_text}\n\nUser Question: {user_message}"})

    def _invoke():
        client = Groq(api_key=settings.GROQ_API_KEY, timeout=30.0)
        resp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=messages,
            temperature=0.2,
            max_tokens=2048,
        )
        text = resp.choices[0].message.content or ""
        usage = {}
        if getattr(resp, "usage", None):
            usage = {
                "prompt_tokens": int(getattr(resp.usage, "prompt_tokens", 0) or 0),
                "completion_tokens": int(getattr(resp.usage, "completion_tokens", 0) or 0),
                "total_tokens": int(getattr(resp.usage, "total_tokens", 0) or 0),
            }
        return text, usage

    return await asyncio.to_thread(_invoke)


async def _call_gemini(
    system_prompt: str,
    user_message: str,
    context_text: str,
    image_path: str | Path | None,
    history: list[dict[str, str]] | None,
) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
    parts: list[dict[str, Any]] = [{"text": f"{context_text}\n\nUser Question: {user_message}"}]
    if image_path:
        enc = _encode_image_b64(image_path)
        if enc:
            mime, b64 = enc
            parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    contents: list[dict[str, Any]] = []
    for h in (history or [])[-6:]:
        contents.append({"role": "user" if h["role"] == "user" else "model", "parts": [{"text": h["message"]}]})
    contents.append({"role": "user", "parts": parts})

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 900},
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


async def _call_openai(
    system_prompt: str,
    user_message: str,
    context_text: str,
    image_path: str | Path | None,
    history: list[dict[str, str]] | None,
) -> str:
    content: list[dict[str, Any]] = [{"type": "text", "text": f"{context_text}\n\nUser Question: {user_message}"}]
    if image_path:
        enc = _encode_image_b64(image_path)
        if enc:
            mime, b64 = enc
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for h in (history or [])[-6:]:
        messages.append({"role": h["role"], "content": h["message"]})
    messages.append({"role": "user", "content": content})

    headers = {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}
    payload = {"model": settings.OPENAI_MODEL, "messages": messages, "temperature": 0.2, "max_tokens": 900}
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def _call_ollama(
    system_prompt: str,
    user_message: str,
    context_text: str,
    image_path: str | Path | None,
) -> str:
    payload: dict[str, Any] = {
        "model": settings.OLLAMA_MODEL,
        "prompt": f"{system_prompt}\n\n{context_text}\n\nUser: {user_message}\nAssistant:",
        "stream": False,
    }
    if image_path:
        enc = _encode_image_b64(image_path)
        if enc:
            payload["images"] = [enc[1]]
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate", json=payload)
        resp.raise_for_status()
        return resp.json().get("response", "")


def _local_grounded_reply(
    user_message: str,
    ctx: dict[str, Any],
    language: str = "en",
    has_image: bool = False,
    rag_chunks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Honest, deterministic database-grounded answer generator when no external LLM API key is configured."""
    q = user_message.lower()
    s = ctx.get("summary", {})
    low_items = ctx.get("low_stock_items", [])
    inspections = ctx.get("recent_inspections", [])
    active_insp = ctx.get("active_inspection")
    exp_items = ctx.get("expiring_items", [])
    mismatches = ctx.get("price_mismatches", [])
    alerts = ctx.get("urgent_alerts", [])

    header = {
        "en": "**[Local Grounded Demo Mode]** _(Configure `GROQ_API_KEY` or `GEMINI_API_KEY` in `.env` for live LLM responses.)_",
        "hi": "**[लोकल ग्राउंडेड डेमो मोड]** _(लाइव LLM उत्तर के लिए `.env` में `GROQ_API_KEY` या `GEMINI_API_KEY` सेट करें।)_",
        "te": "**[లోకల్ గ్రౌండెడ్ డెమో మోడ్]** _(లైవ్ LLM సమాధానాల కోసం `.env` లో `GROQ_API_KEY` లేదా `GEMINI_API_KEY` సెట్ చేయండి.)_",
    }.get(language, "**[Local Grounded Demo Mode]**")

    image_note = ""
    if has_image:
        image_note = {
            "en": "\n\n> An image was attached. Use **Shelf Operation** for OpenCV/YOLO region detection and empty-space analysis.",
            "hi": "\n\n> छवि संलग्न है। वास्तविक OpenCV/YOLO विश्लेषण के लिए **Shelf Operation** का उपयोग करें।",
            "te": "\n\n> చిత్రం జతచేయబడింది. నిజమైన OpenCV/YOLO విశ్లేషణ కోసం **Shelf Operation** ఉపయోగించండి.",
        }.get(language, "")

    if any(k in q for k in ("low stock", "restock", "missing", "out of stock", "कम स्टॉक", "స్టాక్")):
        if low_items:
            bullets = "\n".join(
                f"- **{i['name']}** ({i['shelf_name']}): Visible ~{i['visible_qty']}, Registered {i['registered_qty']}, Min threshold {i['min_threshold']}"
                for i in low_items[:8]
            )
            body = {
                "en": f"Based on your current inventory database, **{len(low_items)} product(s)** are below their minimum threshold or out of stock:\n{bullets}",
                "hi": f"आपके इन्वेंटरी डेटाबेस के अनुसार, **{len(low_items)} उत्पाद** न्यूनतम स्टॉक सीमा से नीचे हैं:\n{bullets}",
                "te": f"మీ ప్రస్తుత ఇన్వెంటరీ డేటాబేస్ ప్రకారం, **{len(low_items)} ఉత్పత్తులు** కనీస స్థాయి కంటే తక్కువగా ఉన్నాయి:\n{bullets}",
            }.get(language, bullets)
        else:
            body = "All tracked products are currently above their configured minimum stock thresholds."

    elif any(k in q for k in ("expir", "date", "समाप्ति", "గడువు")):
        if exp_items:
            bullets = "\n".join(
                f"- **{i['name']}**: Expiry `{i['expiry_date']}` ({i['days_remaining']} days remaining)"
                for i in exp_items[:8]
            )
            body = f"**{len(exp_items)} record(s)** require expiry attention:\n{bullets}"
        else:
            body = "No expired or near-expiry products are currently flagged in the database."

    elif any(k in q for k in ("price", "mismatch", "कीमत", "ధర")):
        if mismatches:
            bullets = "\n".join(
                f"- **{i['name']}**: Catalog ₹{i['registered_price']:.2f} vs Shelf Tag ₹{i['extracted_price']:.2f}"
                for i in mismatches[:8]
            )
            body = f"**{len(mismatches)} potential price mismatch(es)** are flagged for verification:\n{bullets}"
        else:
            body = "No shelf price mismatches are currently pending verification."

    elif any(k in q for k in ("empty", "shelf", "condition", "summary", "misplaced", "शेल्फ", "షెల్ఫ్", "biscuit")):
        if active_insp:
            body = (
                f"**Inspection #{active_insp['id']} ({active_insp['shelf_name']})**:\n"
                f"- Condition: **{active_insp['condition']}**\n"
                f"- Detected Regions/Objects: **{active_insp['total_detected']}**\n"
                f"- Potential Empty Zones: **{active_insp['empty_spaces']}**\n"
                f"- Misplaced Flagged: **{active_insp['misplaced']}**\n"
                f"- Engine: `{active_insp['engine']}`\n"
                f"- Summary: {active_insp['summary']}"
            )
        elif inspections:
            bullets = "\n".join(
                f"- **{i['shelf_name']}** (`#{i['id']}`): Condition **{i['condition']}**, Detected {i['total_detected']}, Empty zones {i['empty_spaces']}"
                + (" *(Seeded Demo)*" if i.get("is_demo") else "")
                for i in inspections[:5]
            )
            body = {
                "en": f"Latest shelf inspection records ({len(inspections)} shown):\n{bullets}\n\nNote: For specific SKU counts like *biscuits*, ensure custom SKU weights or verified detections exist; I will not fabricate unseen counts.",
                "hi": f"नवीनतम शेल्फ निरीक्षण रिकॉर्ड:\n{bullets}",
                "te": f"తాజా షెల్ఫ్ తనిఖీ రికార్డులు:\n{bullets}",
            }.get(language, bullets)
        else:
            body = "No shelf inspections are recorded yet. Upload a shelf image in **Shelf Operation** to begin."

    elif any(k in q for k in ("urgent", "alert", "critical", "तुरंत", "అలర్ట్")):
        if alerts:
            bullets = "\n".join(f"- **[{a['severity'].upper()}]** {a['title']}" for a in alerts[:8])
            body = f"There are **{s.get('pending_alerts_count', len(alerts))} pending alert(s)**. Highest-priority items:\n{bullets}"
        else:
            body = "There are currently no pending urgent alerts."

    elif any(k in q for k in ("compare", "yesterday", "diff", "तुलना", "పోల్చ")):
        body = (
            "To compare two shelf inspections visually with change heatmaps and count deltas, open **Shelf Operation** and scroll to **Shelf Comparison**. "
            f"Currently, {len(inspections)} inspection record(s) are available."
        )
    else:
        body = {
            "en": (
                f"**RetailSight Live Snapshot**\n"
                f"- Registered Products: **{s.get('total_products', 0)}**\n"
                f"- Low-Stock / Out-of-Stock: **{s.get('low_stock_count', 0)} / {s.get('out_of_stock_count', 0)}**\n"
                f"- Empty / Critical Shelves: **{s.get('empty_shelves_count', 0)}**\n"
                f"- Products Near Expiry: **{s.get('near_expiry_count', 0)}**\n"
                f"- Price Mismatches: **{s.get('price_mismatch_count', 0)}**\n"
                f"- Pending Alerts: **{s.get('pending_alerts_count', 0)}**"
            ),
            "hi": (
                f"**RetailSight लाइव सारांश**\n"
                f"- कुल उत्पाद: **{s.get('total_products', 0)}**\n"
                f"- कम स्टॉक: **{s.get('low_stock_count', 0)}**\n"
                f"- खाली / गंभीर शेल्फ: **{s.get('empty_shelves_count', 0)}**\n"
                f"- लंबित अलर्ट: **{s.get('pending_alerts_count', 0)}**"
            ),
            "te": (
                f"**RetailSight లైవ్ సారాంశం**\n"
                f"- మొత్తం ఉత్పత్తులు: **{s.get('total_products', 0)}**\n"
                f"- తక్కువ స్టాక్: **{s.get('low_stock_count', 0)}**\n"
                f"- ఖాళీ / క్లిష్ట షెల్ఫ్‌లు: **{s.get('empty_shelves_count', 0)}**\n"
                f"- పెండింగ్ అలర్ట్‌లు: **{s.get('pending_alerts_count', 0)}**"
            ),
        }.get(language, "")

    return {
        "reply": f"{header}\n\n{body}{image_note}",
        "mode": "local_grounded",
        "provider": "local",
        "rag_chunks": rag_chunks or [],
    }
