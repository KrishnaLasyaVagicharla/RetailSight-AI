"""Prometheus instrumentation and custom metrics for RetailSight AI.

Covers all 7 observability dimensions without exposing secrets, tokens, or PII:
1. API Requests (total, AI Assistant questions, RPM via PromQL, image/video analysis)
2. Response Time (API, AI Assistant, LLM, image/video analysis histograms for avg/P50/P95/P99)
3. Error Rate (HTTP 4xx/5xx, AI Assistant/Groq failures, RAG failures, image analysis errors)
4. CPU Usage (backend process CPU %, system CPU %, CPU load/seconds during image & video analysis)
5. Memory Usage (backend process RSS/VMS/%, system RAM utilization %)
6. RAG Performance (FAISS latency, retrieved chunk count, similarity scores, retrieval failures)
7. LLM API Usage (model request counts, input/output/total tokens, optional configured cost)
"""
from __future__ import annotations

import os
import time
from typing import Iterable

from fastapi import Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware

try:
    import psutil

    _PROCESS = psutil.Process(os.getpid())
    # Prime cpu_percent so subsequent non-blocking calls return meaningful deltas.
    _PROCESS.cpu_percent(interval=None)
    psutil.cpu_percent(interval=None)
except Exception:  # pragma: no cover
    psutil = None
    _PROCESS = None


# ── 1. API Requests ───────────────────────────────────────────────────────────

HTTP_REQUESTS_TOTAL = Counter(
    "retailsight_http_requests_total",
    "Total HTTP requests handled by FastAPI",
    ["method", "path", "status_code"],
)

AI_ASSISTANT_REQUESTS_TOTAL = Counter(
    "retailsight_ai_assistant_requests_total",
    "Total AI assistant requests",
    ["provider", "language", "status"],
)

AI_ASSISTANT_QUESTIONS_TOTAL = Counter(
    "retailsight_ai_assistant_questions_total",
    "Total AI Assistant questions submitted by users",
    ["language", "mode"],
)

IMAGE_ANALYSIS_REQUESTS_TOTAL = Counter(
    "retailsight_image_analysis_requests_total",
    "Total shelf image and video analysis requests",
    ["source_type", "status"],
)

# ── 2. Response Time ──────────────────────────────────────────────────────────

HTTP_REQUEST_LATENCY_SECONDS = Histogram(
    "retailsight_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)

AI_ASSISTANT_RESPONSE_SECONDS = Histogram(
    "retailsight_ai_assistant_response_duration_seconds",
    "End-to-end AI Assistant response time in seconds (RAG + LLM)",
    ["provider", "mode"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 15.0, 30.0, 60.0),
)

LLM_RESPONSE_LATENCY_SECONDS = Histogram(
    "retailsight_llm_response_latency_seconds",
    "LLM generation latency in seconds",
    ["provider"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 15.0, 30.0),
)

LLM_REQUEST_DURATION_BY_MODEL_SECONDS = Histogram(
    "retailsight_llm_request_duration_by_model_seconds",
    "LLM generation latency in seconds by provider and model",
    ["provider", "model"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 15.0, 30.0),
)

IMAGE_ANALYSIS_DURATION_SECONDS = Histogram(
    "retailsight_image_analysis_duration_seconds",
    "Image and video shelf analysis duration in seconds",
    ["source_type"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 40.0, 60.0),
)

# ── 3. Error Rate ─────────────────────────────────────────────────────────────

HTTP_ERRORS_TOTAL = Counter(
    "retailsight_http_errors_total",
    "Total HTTP 4xx and 5xx error responses",
    ["method", "path", "status_code"],
)

HTTP_ERRORS_BY_CLASS_TOTAL = Counter(
    "retailsight_http_errors_by_class_total",
    "Total HTTP errors grouped by error class (4xx, 5xx)",
    ["error_class"],
)

AI_ASSISTANT_ERRORS_TOTAL = Counter(
    "retailsight_ai_assistant_errors_total",
    "Total AI Assistant and LLM provider failures",
    ["provider", "stage"],
)

IMAGE_ANALYSIS_ERRORS_TOTAL = Counter(
    "retailsight_image_analysis_errors_total",
    "Total failed shelf image and video analysis requests",
    ["source_type"],
)

# ── 4. CPU Usage ──────────────────────────────────────────────────────────────

PROCESS_CPU_PERCENT = Gauge(
    "retailsight_process_cpu_percent",
    "Backend FastAPI process CPU utilization percentage",
)

SYSTEM_CPU_PERCENT = Gauge(
    "retailsight_system_cpu_percent",
    "Host system CPU utilization percentage",
)

IMAGE_ANALYSIS_CPU_PERCENT = Gauge(
    "retailsight_image_analysis_cpu_percent",
    "CPU percentage observed during the most recent image or video analysis",
)

IMAGE_ANALYSIS_CPU_SECONDS_TOTAL = Counter(
    "retailsight_image_analysis_cpu_seconds_total",
    "Cumulative CPU seconds consumed during image and video analysis",
    ["source_type"],
)

# ── 5. Memory Usage ───────────────────────────────────────────────────────────

PROCESS_MEMORY_RSS_BYTES = Gauge(
    "retailsight_process_memory_rss_bytes",
    "Backend FastAPI process resident memory (RSS) in bytes",
)

PROCESS_MEMORY_VMS_BYTES = Gauge(
    "retailsight_process_memory_vms_bytes",
    "Backend FastAPI process virtual memory (VMS) in bytes",
)

PROCESS_MEMORY_PERCENT = Gauge(
    "retailsight_process_memory_percent",
    "Backend FastAPI process memory utilization percentage of host RAM",
)

SYSTEM_MEMORY_USED_PERCENT = Gauge(
    "retailsight_system_memory_used_percent",
    "Host system RAM utilization percentage",
)

# ── 6. RAG Performance ────────────────────────────────────────────────────────

FAISS_RETRIEVAL_LATENCY_SECONDS = Histogram(
    "retailsight_faiss_retrieval_latency_seconds",
    "FAISS vector similarity search latency in seconds",
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)

RAG_RETRIEVED_CHUNKS = Histogram(
    "retailsight_rag_retrieved_chunks_per_query",
    "Number of chunks returned per RAG retrieval query",
    buckets=(0, 1, 2, 3, 4, 6, 8, 12, 16),
)

RAG_RETRIEVED_CHUNKS_TOTAL = Counter(
    "retailsight_rag_retrieved_chunks_total",
    "Total number of RAG chunks retrieved across all queries",
)

RAG_SIMILARITY_SCORE = Histogram(
    "retailsight_rag_similarity_score",
    "Similarity/relevance score of retrieved RAG chunks (0.0 to 1.0)",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)

RAG_RETRIEVAL_FAILURES_TOTAL = Counter(
    "retailsight_rag_retrieval_failures_total",
    "Total RAG / FAISS retrieval failures",
    ["reason"],
)

RAG_INDEX_CHUNKS_GAUGE = Gauge(
    "retailsight_rag_index_chunks",
    "Current number of indexed chunks in the RAG vector store",
)

# ── 7. LLM API Usage ──────────────────────────────────────────────────────────

LLM_REQUESTS_TOTAL = Counter(
    "retailsight_llm_requests_total",
    "Total LLM API requests by provider, model, and status",
    ["provider", "model", "status"],
)

LLM_INPUT_TOKENS_TOTAL = Counter(
    "retailsight_llm_input_tokens_total",
    "Total LLM input (prompt) tokens reported by the provider",
    ["provider", "model"],
)

LLM_OUTPUT_TOKENS_TOTAL = Counter(
    "retailsight_llm_output_tokens_total",
    "Total LLM output (completion) tokens reported by the provider",
    ["provider", "model"],
)

LLM_TOTAL_TOKENS_TOTAL = Counter(
    "retailsight_llm_total_tokens_total",
    "Total LLM tokens (input + output) reported by the provider",
    ["provider", "model"],
)

LLM_ESTIMATED_COST_USD_TOTAL = Counter(
    "retailsight_llm_estimated_cost_usd_total",
    "Estimated LLM API cost in USD (recorded ONLY when per-1M pricing is explicitly configured)",
    ["provider", "model"],
)

LLM_PRICING_CONFIGURED = Gauge(
    "retailsight_llm_pricing_configured",
    "Whether reliable LLM pricing is configured for cost estimation (1 = yes, 0 = no)",
    ["provider"],
)

# ── Backend Health ────────────────────────────────────────────────────────────

BACKEND_HEALTH_STATUS = Gauge(
    "retailsight_backend_health_status",
    "Backend health status (1 = healthy, 0 = degraded)",
)
BACKEND_HEALTH_STATUS.set(1)

# ── 8. User Activity ──────────────────────────────────────────────────────────

REGISTERED_USERS_TOTAL = Gauge(
    "retailsight_registered_users_total",
    "Total registered user accounts",
)

ACTIVE_USERS_GAUGE = Gauge(
    "retailsight_active_users",
    "Currently active unique authenticated users within the inactivity window",
)

SUCCESSFUL_LOGINS_TOTAL = Counter(
    "retailsight_successful_logins_total",
    "Total successful user logins recorded by the backend",
)

PEAK_CONCURRENT_USERS_GAUGE = Gauge(
    "retailsight_peak_concurrent_users",
    "Peak concurrent active users observed",
)


def update_user_activity_metrics(
    registered_users: int,
    active_users: int,
    peak_concurrent_users: int,
) -> None:
    REGISTERED_USERS_TOTAL.set(max(0, int(registered_users)))
    ACTIVE_USERS_GAUGE.set(max(0, int(active_users)))
    PEAK_CONCURRENT_USERS_GAUGE.set(max(0, int(peak_concurrent_users)))


# ── Helpers ───────────────────────────────────────────────────────────────────

def _normalize_route_path(request: Request) -> str:
    """Use FastAPI route template path to avoid high-cardinality ID labels."""
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    if route_path:
        return str(route_path)
    return request.url.path


def update_system_metrics() -> None:
    """Refresh live CPU and memory gauges from the running backend process."""
    if psutil is None or _PROCESS is None:
        return
    try:
        PROCESS_CPU_PERCENT.set(round(_PROCESS.cpu_percent(interval=None), 2))
        SYSTEM_CPU_PERCENT.set(round(psutil.cpu_percent(interval=None), 2))
        mem = _PROCESS.memory_info()
        PROCESS_MEMORY_RSS_BYTES.set(mem.rss)
        PROCESS_MEMORY_VMS_BYTES.set(mem.vms)
        PROCESS_MEMORY_PERCENT.set(round(_PROCESS.memory_percent(), 2))
        SYSTEM_MEMORY_USED_PERCENT.set(round(psutil.virtual_memory().percent, 2))
    except Exception:
        pass


def get_cpu_time_seconds() -> float:
    """Return total user+system CPU time for the current backend process."""
    if _PROCESS is None:
        return time.process_time()
    try:
        ct = _PROCESS.cpu_times()
        return float(ct.user + ct.system)
    except Exception:
        return time.process_time()


def record_image_analysis(
    source_type: str,
    elapsed_sec: float,
    cpu_delta_sec: float,
    success: bool,
) -> None:
    """Record latency, status, error, and CPU consumption for an image/video analysis."""
    st = source_type if source_type in ("image", "video", "webcam") else "image"
    IMAGE_ANALYSIS_REQUESTS_TOTAL.labels(source_type=st, status="ok" if success else "error").inc()
    IMAGE_ANALYSIS_DURATION_SECONDS.labels(source_type=st).observe(max(0.0, elapsed_sec))
    cpu_delta = max(0.0, cpu_delta_sec)
    IMAGE_ANALYSIS_CPU_SECONDS_TOTAL.labels(source_type=st).inc(cpu_delta)
    if elapsed_sec > 0:
        IMAGE_ANALYSIS_CPU_PERCENT.set(round((cpu_delta / elapsed_sec) * 100.0, 2))
    if not success:
        IMAGE_ANALYSIS_ERRORS_TOTAL.labels(source_type=st).inc()


def record_rag_retrieval(
    elapsed_sec: float,
    chunk_count: int,
    scores: Iterable[float] | None = None,
    index_size: int | None = None,
) -> None:
    """Record FAISS / vector retrieval latency, chunk count, and similarity scores."""
    FAISS_RETRIEVAL_LATENCY_SECONDS.observe(max(0.0, elapsed_sec))
    RAG_RETRIEVED_CHUNKS.observe(max(0, chunk_count))
    if chunk_count > 0:
        RAG_RETRIEVED_CHUNKS_TOTAL.inc(chunk_count)
    for sc in scores or ():
        try:
            RAG_SIMILARITY_SCORE.observe(max(0.0, min(1.0, float(sc))))
        except Exception:
            pass
    if index_size is not None and index_size >= 0:
        RAG_INDEX_CHUNKS_GAUGE.set(index_size)


def record_rag_failure(reason: str = "exception") -> None:
    RAG_RETRIEVAL_FAILURES_TOTAL.labels(reason=reason[:40] or "exception").inc()
    AI_ASSISTANT_ERRORS_TOTAL.labels(provider="rag", stage="rag_retrieval").inc()


def record_llm_usage(
    provider: str,
    model: str,
    elapsed_sec: float,
    success: bool,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    input_cost_per_1m_usd: float = 0.0,
    output_cost_per_1m_usd: float = 0.0,
) -> None:
    """Record LLM request count, latency, token usage, and optional configured cost."""
    prov = (provider or "unknown").lower()
    mdl = model or "unknown"
    LLM_REQUESTS_TOTAL.labels(provider=prov, model=mdl, status="ok" if success else "error").inc()
    LLM_RESPONSE_LATENCY_SECONDS.labels(provider=prov).observe(max(0.0, elapsed_sec))
    LLM_REQUEST_DURATION_BY_MODEL_SECONDS.labels(provider=prov, model=mdl).observe(max(0.0, elapsed_sec))

    if not success:
        AI_ASSISTANT_ERRORS_TOTAL.labels(provider=prov, stage="llm_api").inc()
        return

    in_tok = max(0, int(prompt_tokens or 0))
    out_tok = max(0, int(completion_tokens or 0))
    tot_tok = max(0, int(total_tokens or (in_tok + out_tok)))

    if in_tok:
        LLM_INPUT_TOKENS_TOTAL.labels(provider=prov, model=mdl).inc(in_tok)
    if out_tok:
        LLM_OUTPUT_TOKENS_TOTAL.labels(provider=prov, model=mdl).inc(out_tok)
    if tot_tok:
        LLM_TOTAL_TOKENS_TOTAL.labels(provider=prov, model=mdl).inc(tot_tok)

    pricing_ok = (input_cost_per_1m_usd > 0.0) or (output_cost_per_1m_usd > 0.0)
    LLM_PRICING_CONFIGURED.labels(provider=prov).set(1 if pricing_ok else 0)
    if pricing_ok and (in_tok or out_tok):
        cost = (in_tok * input_cost_per_1m_usd + out_tok * output_cost_per_1m_usd) / 1_000_000.0
        LLM_ESTIMATED_COST_USD_TOTAL.labels(provider=prov, model=mdl).inc(cost)


class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        method = request.method
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            elapsed = time.perf_counter() - t0
            path = _normalize_route_path(request)
            HTTP_REQUESTS_TOTAL.labels(method=method, path=path, status_code="500").inc()
            HTTP_REQUEST_LATENCY_SECONDS.labels(method=method, path=path).observe(elapsed)
            HTTP_ERRORS_TOTAL.labels(method=method, path=path, status_code="500").inc()
            HTTP_ERRORS_BY_CLASS_TOTAL.labels(error_class="5xx").inc()
            raise

        elapsed = time.perf_counter() - t0
        path = _normalize_route_path(request)
        status_str = str(status_code)
        HTTP_REQUESTS_TOTAL.labels(method=method, path=path, status_code=status_str).inc()
        HTTP_REQUEST_LATENCY_SECONDS.labels(method=method, path=path).observe(elapsed)
        if status_code >= 400:
            HTTP_ERRORS_TOTAL.labels(method=method, path=path, status_code=status_str).inc()
            err_class = "5xx" if status_code >= 500 else "4xx"
            HTTP_ERRORS_BY_CLASS_TOTAL.labels(error_class=err_class).inc()
        return response


def metrics_response() -> Response:
    update_system_metrics()
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
