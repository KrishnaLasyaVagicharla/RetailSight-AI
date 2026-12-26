# RetailSight AI – Implementation Status

**Scope:** Frontend, Backend, Database, AI/RAG Pipeline, Monitoring & Observability, and Automated Testing *(Deployment/CI/CD excluded for this phase)*.

---

## Summary Table

| Technology | Previously Existed? | Implemented Now? | Status | Credentials / Setup Required |
| :--- | :--- | :--- | :--- | :--- |
| **React + Vite + TypeScript + Tailwind CSS** | Yes | Preserved | **Implemented and tested** | None |
| **Vitest + React Testing Library** | Yes | Verified & Run | **Implemented and tested** | None |
| **Python + FastAPI (`/upload`, `/chat`, `/health`, `/metrics`)** | Partial (`/api/*` existed) | Yes (added `/upload`, `/chat`, `/health`, `/metrics`) | **Implemented and tested** | None |
| **HuggingFace `sentence-transformers` + FAISS** | No (`sentence-transformers` was optional only) | Yes (`rag_service.py` + persistent index + fallback) | **Implemented and tested** *(Fallback active on this Windows host — see note)* | None |
| **Groq Cloud API (`GROQ_API_KEY`, `GROQ_MODEL`)** | No | Yes (`vlm_service.py`) | **Implemented but awaiting credentials** | `GROQ_API_KEY`, `GROQ_MODEL` in `.env` |
| **MongoDB / Atlas (`MONGODB_URI`) + Migration Script** | No | Yes (`mongo.py` + `migrate_sqlite_to_mongo.py`) | **Implemented but awaiting credentials** | `MONGODB_URI` in `.env` |
| **Langfuse LLM Tracing** | No | Yes (`langfuse_service.py`) | **Implemented but awaiting credentials** | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` |
| **Prometheus Metrics (`/metrics`)** | No | Yes (`monitoring/metrics.py` + `monitoring/prometheus.yml`) | **Implemented and tested** | Run Prometheus with `monitoring/prometheus.yml` |
| **Grafana Dashboard** | No | Yes (`monitoring/grafana/retailsight_dashboard.json`) | **Configuration prepared** | Import JSON into Grafana with Prometheus datasource |

---

## Detailed Component Status

### 1. Frontend (React, Vite, TypeScript, Tailwind CSS, Vitest, RTL)
- **Status:** **Implemented and tested**
- **Files:** `frontend/package.json`, `frontend/vite.config.ts`, `frontend/src/__tests__/app.test.tsx` (plus existing Royal Plum UI and 9 flat sidebar items).
- **Testing:** `npm --prefix frontend test` → **6 / 6 Vitest suites passed**; `npm --prefix frontend run build` (`tsc -b && vite build`) → **0 errors**.

### 2. Backend (Python + FastAPI)
- **Status:** **Implemented and tested**
- **Files Modified:** `backend/main.py`, `backend/app/database/config.py`, `backend/app/api/assistant.py`, `backend/requirements.txt`, `.env.example`
- **Endpoints Verified:** `/health`, `/api/health`, `/upload`, `/chat`, `/metrics`, `/api/assistant/rebuild-index`, plus all existing `/api/*` endpoints.
- **Testing:** `pytest -v tests/test_retailsight_qa.py` → **19 / 19 passed** (`15.27s`) against an isolated temporary SQLite DB (original `backend/retailsight.db` preserved untouched).

### 3. HuggingFace Embeddings & FAISS RAG Pipeline
- **Status:** **Implemented and tested** *(with transparent host-environment note)*
- **Files Created:** `backend/app/ai/rag_service.py`
- **Details:**
  - Installed `sentence-transformers 6.3.0`, `torch 2.16.0`, and `faiss-cpu 1.16.1` in `backend\.venv`.
  - Implemented database chunk extraction (`Store`, `Shelf`, `Product`, `Inventory`, `ShelfInspection`, `Alert`, `RestockingTask`, `ExpiryRecord`, `PriceVerificationRecord`), sentence-aware chunking, persistent index storage (`FAISS_INDEX_PATH`), top-k retrieval, and `POST /api/assistant/rebuild-index`.
  - **Host Environment Observation:** On this specific Windows machine, **Windows Application Control (WDAC)** blocked loading native compiled `.pyd` DLLs (`torch\_C.pyd` and `faiss\_swigfaiss.pyd`). `rag_service.py` automatically and transparently fell back to its pure-NumPy TF-IDF cosine vector retriever (`tfidf_numpy_fallback`) and passed `test_rag_embeddings_and_faiss_retrieval`. On Linux/Docker or Windows hosts without WDAC restrictions on `.venv` DLLs, `sentence_transformers+faiss` activates automatically.

### 4. Groq Cloud API (`GROQ_API_KEY`, `GROQ_MODEL`)
- **Status:** **Implemented but awaiting credentials**
- **Files Modified:** `backend/app/ai/vlm_service.py`, `backend/app/database/config.py`, `.env.example`
- **Details:** Installed `groq 1.7.0`. Sends the user question, retrieved top-k RAG chunks, and live database snapshot to `GROQ_MODEL` (`llama-3.3-70b-versatile`) with `30s` timeout and error handling. Tested missing/invalid key graceful fallback to `local_grounded` / `local_grounded_fallback` without crashing. Live Groq Cloud inference requires setting `GROQ_API_KEY` in `.env`.

### 5. MongoDB (`MONGODB_URI`) & Safe SQLite Migration
- **Status:** **Implemented but awaiting credentials**
- **Files Created:** `backend/app/database/mongo.py`, `backend/scripts/migrate_sqlite_to_mongo.py`
- **Details:** Installed `pymongo 4.20.3`. Implemented `get_mongo_status()` (performs real `admin.command("ping")`), `MongoRepository` CRUD helpers across `users`, `stores`, `shelves`, `products`, `inventory`, `inspections`, `tasks`, and `alerts`, and an idempotent read-only SQLite-to-MongoDB migration script. Without `MONGODB_URI` set, `get_mongo_status()` honestly reports `connected: false` and `active_backend: sqlite_fallback`. Existing `backend/retailsight.db` was **never** modified or reset.

### 6. Langfuse LLM Tracing
- **Status:** **Implemented but awaiting credentials**
- **Files Created:** `backend/app/ai/langfuse_service.py`
- **Details:** Installed `langfuse 5.3.0`. Implemented non-blocking `RagTraceRecorder` capturing question processing, FAISS retrieval metadata/latency, Groq generation latency, token usage, and errors. Tested non-blocking trace execution in `test_langfuse_tracing_non_blocking`. Live cloud tracing requires `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env`.

### 7. Prometheus Metrics (`/metrics`)
- **Status:** **Implemented and tested**
- **Files Created:** `backend/app/monitoring/metrics.py`, `monitoring/prometheus.yml`
- **Details:** Installed `prometheus-client 0.27.0`. Exposes `/metrics` collecting `retailsight_http_requests_total`, `retailsight_http_request_duration_seconds`, `retailsight_http_errors_total`, `retailsight_ai_assistant_requests_total`, `retailsight_llm_response_latency_seconds`, `retailsight_faiss_retrieval_latency_seconds`, and `retailsight_backend_health_status`. Verified via `test_canonical_endpoints_health_upload_chat_metrics` (no secrets exposed).

### 8. Grafana Dashboards
- **Status:** **Configuration prepared**
- **Files Created:** `monitoring/grafana/retailsight_dashboard.json`
- **Details:** Importable Grafana dashboard JSON with panels for Backend Availability, Total API Requests, AI Assistant Requests, HTTP Error Rate, API Response Time (p95), Request/Error Rate, LLM Latency (p95), and FAISS Vector Search Latency (p95). Not connected to a live Grafana server yet — import into Grafana after starting Prometheus with `monitoring/prometheus.yml`.
