# RetailSight AI – System Architecture

**Tagline:** *See. Detect. Analyze. Improve.*

---

## 1. High-Level Architecture

```text
+-----------------------------------------------------------------------+
|                       FRONTEND (React + Vite + TS)                    |
|  Tailwind CSS (Royal Plum Light/Dark) | Recharts | Vitest + RTL       |
|  9 Flat Sidebar Routes | Combined Pages | Right-Side AI Drawer        |
+-----------------------------------+-----------------------------------+
                                    | HTTP / REST (Vite Proxy -> :8000)
                                    v
+-----------------------------------------------------------------------+
|                       BACKEND (Python + FastAPI)                      |
|  Auth (JWT + bcrypt) | RBAC (Admin/Employee) | Prometheus Middleware  |
|  Canonical Endpoints: /health, /upload, /chat, /metrics, /api/*       |
+----+-----------------------+-----------------------+------------------+
     |                       |                       |
     v                       v                       v
+---------+       +---------------------+     +-------------------------+
| CV/OCR  |       |   RAG & AI Pipeline |     |     Database Layer      |
| OpenCV  |       | HF SentenceTransf.  |     | SQLite (retailsight.db) |
| YOLO*   |       | FAISS Vector Index  |     | MongoDB / Atlas (opt.)  |
| EasyOCR*|       | Groq Cloud LLM*     |     | Idempotent Migration    |
+---------+       | Langfuse Tracing*   |     +-------------------------+
                  +---------------------+
                                    |
                                    v
                  +-------------------------------------+
                  | Observability: Prometheus + Grafana |
                  | /metrics -> prometheus.yml -> UI    |
                  +-------------------------------------+
```
*\*Optional external credentials/models with transparent local fallback.*

---

## 2. Component Breakdown

### Frontend
- **Stack:** React 18, TypeScript, Vite 6, Tailwind CSS v4, Recharts, Lucide React.
- **Testing:** Vitest + React Testing Library (`jsdom`).
- **Design:** Royal Plum palette (`#7851A9`, `#4B286D`, `#E6D9F2`, `#F3EDF8`, `#9B72CF`) with persistent Light/Dark mode, EN/TE/HI localization, 9-item flat sidebar, and right-side AI Assistant drawer.

### Backend
- **Stack:** Python 3.13, FastAPI, Pydantic v2, Uvicorn.
- **Core Endpoints:**
  - `GET /health` & `GET /api/health` — Backend, SQLite, MongoDB ping, RAG, and Langfuse status.
  - `POST /upload` & `POST /api/monitoring/analyze-image` — Authenticated shelf image upload & CV analysis.
  - `POST /chat` & `POST /api/assistant/chat` — Authenticated RAG + LLM assistant.
  - `GET /metrics` — Prometheus exposition endpoint.

### RAG & LLM Pipeline
1. **Extraction & Chunking:** `app/ai/rag_service.py` extracts live Store, Shelf, Product, Inventory, Inspection, Alert, Restocking, Expiry, and Price Verification records and splits them into sentence-aware chunks (`<= 420` chars).
2. **Embeddings & Vector Store:** `sentence-transformers/all-MiniLM-L6-v2` encodes chunks into normalized `float32` vectors stored in a persistent `faiss.IndexFlatIP` index (`backend/faiss_index/`).
3. **Retrieval & Generation:** Incoming questions are embedded, top-k chunks are retrieved from FAISS, and sent alongside live database context to **Groq Cloud API** (`GROQ_API_KEY`, `GROQ_MODEL`) — falling back cleanly to Local Grounded Demo Mode when no API key is configured.
4. **Tracing:** `app/ai/langfuse_service.py` traces question processing, FAISS retrieval metadata, and LLM latency/token usage via `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` without ever interrupting responses on tracing failure.

### Database Layer (SQLite + MongoDB)
- **Primary Local Store:** SQLite (`backend/retailsight.db`) via SQLAlchemy 2.0 (18 tables).
- **MongoDB Integration:** `app/database/mongo.py` (`pymongo`) supports `MONGODB_URI` (MongoDB / Atlas) with live `ping` verification and CRUD helpers across `users`, `stores`, `shelves`, `products`, `inventory`, `inspections`, `tasks`, and `alerts`. Falls back transparently to SQLite when `MONGODB_URI` is unset or unreachable.
- **Safe Migration:** `backend/scripts/migrate_sqlite_to_mongo.py` opens SQLite in **read-only** mode and performs idempotent upserts into MongoDB without modifying SQLite or creating duplicates.

### Monitoring & Observability
- **Prometheus:** `app/monitoring/metrics.py` tracks HTTP request count, latency histogram, HTTP 4xx/5xx errors, AI assistant requests, LLM latency, FAISS retrieval latency, and backend health gauge at `/metrics`.
- **Scrape Config:** `monitoring/prometheus.yml`
- **Grafana Dashboard:** `monitoring/grafana/retailsight_dashboard.json`
