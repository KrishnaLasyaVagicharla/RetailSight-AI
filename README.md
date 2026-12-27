# RetailSight AI — Smart Retail Shelf Monitoring and Product Recognition

> **See. Detect. Analyze. Improve.**

RetailSight AI is a full-stack multimodal Generative AI & computer vision web application designed to automate retail shelf inspections, product visibility monitoring, empty-space detection, inventory management, expiry/price verification, and intelligent restocking recommendations.

---

## Architecture

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, Recharts, Lucide React
- **Backend:** FastAPI (Python 3.10+), Pydantic v2, SQLAlchemy 2.0, JWT + bcrypt auth
- **Database:** SQLite (default local dev; easily switchable to PostgreSQL via `DATABASE_URL`)
- **Computer Vision:** OpenCV (shelf gap detection, contour regions, before/after visual diffing, QR/barcode detection) + optional **YOLOv8** (`ultralytics`) with custom retail SKU weight support
- **OCR:** EasyOCR / Tesseract OCR integration (optional) + regex date/price extractors + label comparison
- **Multimodal VLM / LLM:** Google Gemini (`gemini-2.5-flash`), OpenAI (`gpt-4o-mini`), or local Ollama (`llava`) + transparent **Local Grounded Demo Mode** when no API key is configured
- **PDF Reports:** ReportLab automated report generator with embedded shelf images and tables
- **Voice & Multilingual:** Browser Web Speech API (STT/TTS) with English, Hindi (हिन्दी), and Telugu (తెలుగు)

---

## Project Structure

```text
RetailSight AI/
├── backend/
│   ├── app/
│   │   ├── ai/            # YOLO/OpenCV detector, OCR, shelf diff, barcode, VLM/LLM
│   │   ├── api/           # 17 modular REST API routers
│   │   ├── database/      # Config, SQLAlchemy session, demo seed script
│   │   ├── models/        # 17+ ORM tables (Users, Stores, Shelves, Products, etc.)
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   ├── services/      # Analytics engine & ReportLab PDF generator
│   │   └── utils/         # JWT/bcrypt security & validated file storage
│   ├── uploads/           # Originals, annotated, crops, videos, diffs, references
│   ├── reports/           # Generated PDF reports
│   ├── main.py            # FastAPI entrypoint
│   ├── requirements.txt
│   └── requirements-ai-optional.txt
├── frontend/
│   └── src/
│       ├── components/    # Reusable UI components
│       ├── context/       # Auth context & session management
│       ├── layouts/       # Responsive deep-navy SaaS dashboard layout
│       ├── pages/         # All 16 full-featured dashboard pages
│       ├── services/      # API client & authenticated PDF downloader
│       └── types/
├── models/                # Place custom trained YOLO .pt weights here
└── .env.example
```

---

## Quick Start (Local Development)

### 1. Backend Setup

```powershell
# From the project root: c:\projects\RetailSight AI
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# (Optional) Copy environment template to configure Gemini/OpenAI/YOLO/OCR
copy .env.example .env

# Start the FastAPI server (auto-creates tables & seeds demo data on first run)
cd backend
..\backend\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

API documentation will be available at: `http://127.0.0.1:8000/docs`

### 2. Frontend Setup

```powershell
# Open a second terminal in the project root
npm --prefix frontend install
npm --prefix frontend run dev
```

Open: `http://localhost:5173`

### 3. Demo Accounts & First-Time Setup

When `SEED_DEMO_DATA=true` (local development default), RetailSight AI seeds sample stores, shelves, products, inspections, and evaluation user accounts (`admin@retailsight.ai`, `employee@retailsight.ai`, `priya@retailsight.ai`).

- For security, demo passwords are not published in this README; see `backend/app/database/seed.py` for local evaluation credentials and change them immediately in any shared environment.
- For production deployments, set `SEED_DEMO_DATA=false` in your environment variables and use the first-time administrator registration wizard on the login page.

---

## Features Requiring External Keys, Optional Packages, or Custom Models

RetailSight AI is transparent about every AI capability and never fabricates detections or counts:

| Feature | Default Out-of-the-Box Behavior | How to Enable Full Capability |
| :--- | :--- | :--- |
| **Branded SKU Object Detection** | OpenCV visual contour & empty-space gap detector (transparently labeled `opencv_fallback`) | `pip install -r backend\requirements-ai-optional.txt` and train custom retail SKU YOLO weights; set `YOLO_MODEL_PATH=../models/your_model.pt` |
| **Automated OCR (Labels, Expiry, Prices)** | Regex extractors ready; reports `ocr_engine: unavailable` until engine is installed | Install `easyocr` (`pip install easyocr`) or Tesseract OCR (`pip install pytesseract` + binary) |
| **Live Multimodal VLM Q&A** | Local Grounded Demo Mode (queries actual SQLite database records honestly in EN/HI/TE) | Set `GEMINI_API_KEY` (recommended), `OPENAI_API_KEY`, or `OLLAMA_BASE_URL` in `.env` |
| **Damaged Packaging Detection** | Manual employee reporting workflow (creates alert + inspection task) | Train a defect classifier and set `ENABLE_DAMAGE_MODEL=true` and `DAMAGE_MODEL_PATH` |
| **1D Retail Barcodes (EAN/UPC)** | Built-in OpenCV QR & barcode detectors | Install `pyzbar` for broader 1D barcode decoding accuracy |
| **Demand Prediction** | Honest moving-average outflow estimate using actual inventory transactions | Connect live POS sales transactions for higher-confidence forecasts |

---

## Switching from SQLite to PostgreSQL

Update `DATABASE_URL` in `.env`:

```env
DATABASE_URL="postgresql://username:password@localhost:5432/retailsight"
```

`psycopg2-binary` is included in `backend/requirements.txt`. Restart the FastAPI backend and SQLAlchemy will create all tables automatically.

---

## Production Deployment (Render + Vercel)

### 1. Deploy Backend & PostgreSQL on Render

1. Create a **PostgreSQL** database on Render and copy its **Internal Database URL** (or External Database URL).
2. Create a new **Web Service** on Render connected to your repository:
   - **Root Directory:** `backend`
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements-render.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT --workers 1`
3. Add private environment variables in Render (**Dashboard -> Environment**):
   - `ENVIRONMENT=production`
   - `DEBUG=false`
   - `DATABASE_URL=<your-render-postgres-url>`
   - `SECRET_KEY=<long-random-secret-string>`
   - `JWT_SECRET_KEY=<long-random-jwt-secret-string>`
   - `CORS_ORIGINS=https://your-vercel-app.vercel.app`
   - `SEED_DEMO_DATA=false` (recommended for production)
   - `PASSWORD_RESET_URL_BASE=https://your-vercel-app.vercel.app`
   - Optional AI/observability keys: `GROQ_API_KEY`, `GROQ_MODEL`, `GEMINI_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`
4. Verify the deployed backend health endpoint at `https://<your-render-service>.onrender.com/health`.

### 2. Deploy Frontend on Vercel

1. Import your repository in **Vercel** and configure the project:
   - **Framework Preset:** Vite
   - **Root Directory:** `frontend`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
2. Add the environment variable in Vercel (**Settings -> Environment Variables**):
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com` (no trailing slash)
3. Deploy the frontend, then copy your live Vercel URL (`https://your-app.vercel.app`) into `CORS_ORIGINS` on Render and redeploy/restart the Render service if needed.
