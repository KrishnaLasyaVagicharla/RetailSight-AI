"""Tests for Prometheus instrumentation covering all 7 observability parameters."""
from __future__ import annotations

import json
from pathlib import Path
import re

from app.database.config import settings
from app.monitoring.metrics import (
    record_image_analysis,
    record_llm_usage,
    record_rag_failure,
    record_rag_retrieval,
)


def _metric_value(metrics_text: str, name: str, label_substr: str = "") -> float:
    total = 0.0
    for line in metrics_text.splitlines():
        if line.startswith("#") or not line.startswith(name):
            continue
        rest = line[len(name):]
        if rest and rest[0] not in ("{", " "):
            continue
        if label_substr and label_substr not in line:
            continue
        m = re.search(r"\s([0-9eE+\-\.]+)$", line)
        if m:
            total += float(m.group(1))
    return total


def test_metrics_endpoint_requests_latency_and_errors(client):
    before = client.get("/metrics").text
    req_before = _metric_value(before, "retailsight_http_requests_total", 'path="/health"')
    lat_before = _metric_value(before, "retailsight_http_request_duration_seconds_count", 'path="/health"')
    err4_before = _metric_value(before, "retailsight_http_errors_by_class_total", 'error_class="4xx"')

    # Real successful API request
    r_ok = client.get("/health")
    assert r_ok.status_code == 200

    # Real 4xx error request
    r_err = client.get("/api/nonexistent-metrics-probe")
    assert r_err.status_code == 404

    after = client.get("/metrics").text
    assert _metric_value(after, "retailsight_http_requests_total", 'path="/health"') >= req_before + 1
    assert _metric_value(after, "retailsight_http_request_duration_seconds_count", 'path="/health"') >= lat_before + 1
    assert _metric_value(after, "retailsight_http_errors_by_class_total", 'error_class="4xx"') >= err4_before + 1
    assert _metric_value(after, "retailsight_http_errors_total", 'status_code="404"') >= 1

    # CPU & Memory gauges are exported and valid
    assert "retailsight_process_cpu_percent" in after
    assert "retailsight_system_cpu_percent" in after
    assert _metric_value(after, "retailsight_process_memory_rss_bytes") > 0
    assert _metric_value(after, "retailsight_system_memory_used_percent") > 0

    # Sensitive secrets must never appear in metrics output
    if settings.GROQ_API_KEY:
        assert settings.GROQ_API_KEY not in after
    assert settings.SECRET_KEY not in after


def test_rag_llm_and_image_analysis_metrics(client):
    before = client.get("/metrics").text
    img_before = _metric_value(before, "retailsight_image_analysis_requests_total", 'source_type="image",status="ok"')
    rag_chunks_before = _metric_value(before, "retailsight_rag_retrieved_chunks_total")
    rag_fail_before = _metric_value(before, "retailsight_rag_retrieval_failures_total", 'reason="test_reason"')
    in_tok_before = _metric_value(before, "retailsight_llm_input_tokens_total", 'model="llama-3.3-70b-versatile"')
    out_tok_before = _metric_value(before, "retailsight_llm_output_tokens_total", 'model="llama-3.3-70b-versatile"')
    tot_tok_before = _metric_value(before, "retailsight_llm_total_tokens_total", 'model="llama-3.3-70b-versatile"')
    cost_before = _metric_value(before, "retailsight_llm_estimated_cost_usd_total", 'model="llama-3.3-70b-versatile"')

    # Record image analysis metrics
    record_image_analysis(source_type="image", elapsed_sec=1.25, cpu_delta_sec=0.85, success=True)

    # Record RAG retrieval & failure metrics
    record_rag_retrieval(elapsed_sec=0.015, chunk_count=4, scores=[0.88, 0.72, 0.65, 0.51], index_size=120)
    record_rag_failure("test_reason")

    # Record Groq usage with pricing NOT configured -> cost must stay unchanged
    record_llm_usage(
        provider="groq",
        model="llama-3.3-70b-versatile",
        elapsed_sec=0.9,
        success=True,
        prompt_tokens=300,
        completion_tokens=120,
        total_tokens=420,
        input_cost_per_1m_usd=0.0,
        output_cost_per_1m_usd=0.0,
    )

    after = client.get("/metrics").text
    assert _metric_value(after, "retailsight_image_analysis_requests_total", 'source_type="image",status="ok"') == img_before + 1
    assert _metric_value(after, "retailsight_image_analysis_cpu_seconds_total", 'source_type="image"') >= 0.85
    assert _metric_value(after, "retailsight_rag_retrieved_chunks_total") == rag_chunks_before + 4
    assert _metric_value(after, "retailsight_rag_index_chunks") == 120
    assert _metric_value(after, "retailsight_rag_retrieval_failures_total", 'reason="test_reason"') == rag_fail_before + 1
    assert _metric_value(after, "retailsight_llm_input_tokens_total", 'model="llama-3.3-70b-versatile"') == in_tok_before + 300
    assert _metric_value(after, "retailsight_llm_output_tokens_total", 'model="llama-3.3-70b-versatile"') == out_tok_before + 120
    assert _metric_value(after, "retailsight_llm_total_tokens_total", 'model="llama-3.3-70b-versatile"') == tot_tok_before + 420
    assert _metric_value(after, "retailsight_llm_estimated_cost_usd_total", 'model="llama-3.3-70b-versatile"') == cost_before

    # Record Groq usage WITH explicit pricing -> cost increments accurately
    record_llm_usage(
        provider="groq",
        model="llama-3.3-70b-versatile",
        elapsed_sec=0.5,
        success=True,
        prompt_tokens=1_000_000,
        completion_tokens=0,
        total_tokens=1_000_000,
        input_cost_per_1m_usd=0.59,
        output_cost_per_1m_usd=0.79,
    )
    after2 = client.get("/metrics").text
    assert _metric_value(after2, "retailsight_llm_estimated_cost_usd_total", 'model="llama-3.3-70b-versatile"') >= cost_before + 0.58


def test_grafana_dashboard_json_is_valid():
    dash_path = Path(__file__).resolve().parents[2] / "monitoring" / "grafana" / "retailsight_dashboard.json"
    data = json.loads(dash_path.read_text(encoding="utf-8"))
    assert data["uid"] == "retailsight-ai-observability"
    titles = [p.get("title", "") for p in data["panels"]]
    for expected in (
        "1. API Requests",
        "2. Response Time (Avg / P50 / P95 / P99)",
        "3. Error Rate (HTTP 4xx/5xx & AI/Groq Failures)",
        "4. CPU Usage (Backend & Image/Video Analysis)",
        "5. Memory Usage (Backend RAM)",
        "6. RAG Performance (FAISS Retrieval Metrics)",
        "7. LLM API Usage (Groq / Providers)",
    ):
        assert expected in titles


def test_metrics_bearer_auth_enforcement(client, monkeypatch):
    monkeypatch.setattr(settings, "METRICS_AUTH_TOKEN", "test-metrics-secret-token")

    # Missing Authorization header -> 401
    r_missing = client.get("/metrics")
    assert r_missing.status_code == 401
    assert "test-metrics-secret-token" not in r_missing.text

    # Incorrect Bearer token -> 401
    r_wrong = client.get("/metrics", headers={"Authorization": "Bearer wrong-token"})
    assert r_wrong.status_code == 401
    assert "test-metrics-secret-token" not in r_wrong.text

    # Correct Bearer token -> 200 Prometheus text exposition format
    r_ok = client.get("/metrics", headers={"Authorization": "Bearer test-metrics-secret-token"})
    assert r_ok.status_code == 200
    assert "text/plain" in r_ok.headers.get("content-type", "")
    assert "retailsight_http_requests_total" in r_ok.text
    assert "test-metrics-secret-token" not in r_ok.text


def test_metrics_fails_closed_in_production_without_token(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "METRICS_AUTH_TOKEN", "")
    r = client.get("/metrics")
    assert r.status_code == 401
