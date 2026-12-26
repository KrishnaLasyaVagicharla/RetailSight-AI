"""Optional Langfuse LLM & RAG tracing helper. Never interrupts normal responses on error."""
from __future__ import annotations
from typing import Any
from app.database.config import settings

_langfuse_client = None
_langfuse_attempted = False


def get_langfuse_status() -> dict[str, Any]:
    configured = bool(settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY)
    sdk_installed = False
    try:
        import langfuse  # noqa: F401
        sdk_installed = True
    except Exception:
        sdk_installed = False

    return {
        "sdk_installed": sdk_installed,
        "configured": configured,
        "host": settings.LANGFUSE_HOST,
        "active": sdk_installed and configured,
        "note": (
            "Langfuse tracing active."
            if (sdk_installed and configured)
            else "Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY in .env to enable live Langfuse LLM tracing."
        ),
    }


def _get_client():
    global _langfuse_client, _langfuse_attempted
    if _langfuse_attempted:
        return _langfuse_client
    _langfuse_attempted = True
    if not (settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY):
        return None
    try:
        from langfuse import Langfuse  # type: ignore

        _langfuse_client = Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            host=settings.LANGFUSE_HOST or "https://cloud.langfuse.com",
        )
    except Exception:
        _langfuse_client = None
    return _langfuse_client


class RagTraceRecorder:
    """Safe, non-blocking trace recorder for RAG + LLM execution."""

    def __init__(self, user_message: str, language: str, session_id: str | None = None):
        self.trace_id: str | None = None
        self._client = _get_client()
        self._trace = None
        self._events: list[dict[str, Any]] = []
        if self._client is not None:
            try:
                if hasattr(self._client, "trace"):
                    self._trace = self._client.trace(
                        name="retailsight_rag_assistant",
                        session_id=session_id,
                        input={"question": user_message, "language": language},
                    )
                    self.trace_id = getattr(self._trace, "id", None)
                elif hasattr(self._client, "create_trace_id"):
                    self.trace_id = self._client.create_trace_id()
            except Exception:
                self._trace = None

    def record_span(self, name: str, input_data: Any = None, output_data: Any = None, metadata: dict | None = None, duration_ms: float | None = None):
        self._events.append({"span": name, "duration_ms": duration_ms, "metadata": metadata})
        if self._trace is not None:
            try:
                self._trace.span(name=name, input=input_data, output=output_data, metadata={**(metadata or {}), "duration_ms": duration_ms})
            except Exception:
                pass

    def record_generation(
        self,
        name: str,
        model: str,
        prompt_text: str,
        output_text: str,
        usage: dict[str, int] | None = None,
        metadata: dict | None = None,
        error: str | None = None,
    ):
        self._events.append({"generation": name, "model": model, "usage": usage, "error": error})
        if self._trace is not None:
            try:
                self._trace.generation(
                    name=name,
                    model=model,
                    input=prompt_text[:2000],
                    output=output_text[:2000],
                    usage=usage,
                    level="ERROR" if error else "DEFAULT",
                    status_message=error,
                    metadata=metadata,
                )
            except Exception:
                pass

    def finish(self, output_text: str, error: str | None = None):
        if self._client is not None:
            try:
                if self._trace is not None and hasattr(self._trace, "update"):
                    self._trace.update(output={"answer": output_text[:2000], "error": error})
                if hasattr(self._client, "flush"):
                    self._client.flush()
            except Exception:
                pass
