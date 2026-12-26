# RetailSight AI – Complete Testing and Quality Assurance Report

## 1. Project Name
**RetailSight AI – Smart Retail Shelf Monitoring and Product Recognition**  
*(Tagline: "See. Detect. Analyze. Improve.")*

---

## 2. Testing Objectives
- Verify full-stack readiness across Backend APIs, Frontend UI, Computer Vision / AI modules, Database persistence, Security controls, and Live Server Integration prior to college project evaluation.
- Confirm that all 9 flat sidebar navigation items, 3 vertically combined scrollable pages (`Shelf Operation`, `Quality & Pricing`, `Analytics & Reports`), header controls (`Notifications`, `Alerts`, `Ask Assistant` right-side drawer, `English`/`Telugu`/`Hindi` language switcher, Light/Dark theme toggle), and password visibility toggles function properly.
- Ensure no existing features or seeded database records (`backend/retailsight.db`) are overwritten or broken.

---

## 3. Testing Tools and Technologies
- **Backend Testing:** `pytest 9.2.0` + `FastAPI TestClient` (`backend/tests/test_retailsight_qa.py`, isolated temporary SQLite DB via `backend/tests/conftest.py`).
- **Frontend Testing:** `Vitest 5.1.2` + `@testing-library/react` + `@testing-library/jest-dom` + `jsdom` (`frontend/src/__tests__/app.test.tsx`).
- **Static & Build Verification:** TypeScript (`tsc -b`) + `Vite 6.4.6` production build.
- **Live Integration Probe:** `Uvicorn` (FastAPI) + `Vite` dev server probed with `curl.exe`.

---

## 4. Backend API Testing Results
Executed `backend\.venv\Scripts\python.exe -m pytest -v tests/test_retailsight_qa.py` — **14 / 14 tests PASSED** (`6.72s`).

| Test Case | Scope Verified | Result |
| :--- | :--- | :--- |
| `test_health_check` | `GET /api/health` returns `status: ok` | **PASSED** |
| `test_auth_login_and_invalid_credentials` | Valid admin login returns JWT; bad password returns `401`; `password_hash` excluded | **PASSED** |
| `test_auth_register_and_duplicate_rejection` | Self-registration creates `employee` (`201`); duplicate email rejected (`400`) | **PASSED** |
| `test_jwt_and_rbac_security` | Unauthenticated `401`, invalid JWT `401`, employee `403` on admin endpoints, admin self-delete `400` | **PASSED** |
| `test_cors_blocks_untrusted_origin_with_credentials` | Arbitrary origin is not reflected with `Access-Control-Allow-Origin` or `*` | **PASSED** |
| `test_password_hashing_utility` | `bcrypt` hashing and verification round-trip | **PASSED** |
| `test_stores_shelves_and_mappings_crud` | Store, Shelf, and Shelf-Product Mapping create/read/update/delete | **PASSED** |
| `test_product_crud_and_inventory_adjustments` | Missing fields `422`, duplicate SKU `400`, product CRUD, stock adjustment (`Low Stock`), transaction log | **PASSED** |
| `test_file_upload_validation_and_cross_store_guard` | Rejects `.html`, disguised fake `.jpg`, empty files, and cross-store `shelf_id` (`400`) | **PASSED** |
| `test_cv_image_video_empty_spaces_and_comparison_diff` | Image analysis (`12` detected, `2` empty), MP4 video keyframe analysis, two-image diff overlay, detection verify | **PASSED** |
| `test_ocr_barcode_expiry_and_pricing` | `extract_prices`, `extract_dates`, `compare_label_to_product`, barcode/SKU lookup, expiry & price mismatch CRUD | **PASSED** |
| `test_ai_assistant_multilingual_grounded` | EN, TE, HI database-grounded replies (`local_grounded`) + session history persistence | **PASSED** |
| `test_alerts_restocking_tasks_analytics_and_pdf_security` | Damage report, alert resolve, restocking, employee task lifecycle, 14-day analytics, PDF generation & auth download | **PASSED** |
| `test_database_persistence_and_relationships` | SQLAlchemy ORM relationships (`Store` ↔ `Shelf`, `Inventory` ↔ `Product`) and seeded counts | **PASSED** |

---

## 5. Frontend UI Testing Results
Executed `npm --prefix frontend test` (`vitest run`) — **6 / 6 test suites PASSED** (`7.83s`).

| Test Suite | Scope Verified | Result |
| :--- | :--- | :--- |
| `LoginPage` | Password show/hide eye icon toggles `password` ↔ `text`; demo credential button populates email | **PASSED** |
| `DashboardLayout` | Renders **exact 9 flat sidebar links** (no dropdowns/submenus); Dark/Light toggle persists to `localStorage`; EN/TE language switcher updates UI & persists; `/alerts` header link + badge; Notifications bell popover; Right-side Ask Assistant drawer sends query & renders reply | **PASSED** |
| `ShelfOperationPage` | Renders `Shelf Monitoring` first and `Shelf Comparison` vertically below; displays real OpenCV Highlighted Diff Overlay (`/uploads/comparisons/diff_feae3ff199.jpg`) | **PASSED** |
| `QualityPricingPage` | Renders `Expiry Monitoring` first and `Price Verification` vertically below | **PASSED** |
| `AnalyticsReportsPage` | Renders `Analytics` first and `Reports` vertically below | **PASSED** |
| Individual Pages | Renders `ProductRecognitionPage`, `InventoryPage`, `RestockingPage`, `EmployeeTasksPage`, and `SettingsPage` (with Admin Store/User Management links) cleanly | **PASSED** |

---

## 6. Computer Vision and AI Testing Results
- **OpenCV Shelf & Empty-Space Detection:** Verified on `demo_snacks_after.png` (`opencv_fallback` engine detected `12` item regions, `2` empty zones, `Needs Attention`).
- **Video Processing:** Synthesized `.mp4` clip uploaded to `/api/monitoring/analyze-video`, extracted sharpest keyframe, and produced `10+` detections (`source_type: video`).
- **Shelf Comparison & Highlighted Diff Overlay:** Tested two-image diffing (`compare_shelf_images`), producing a valid `(500, 800, 3)` JPEG diff overlay highlighting changed regions.
- **OCR & Barcode:** Verified regex extractors (`extract_prices`, `extract_dates`), label comparison (`matched`), and SKU/barcode lookup. Automated OCR engines (`easyocr` / `pytesseract`) are not installed in this environment and honestly report `ocr_engine: unavailable`.
- **YOLO & External VLM:** `ultralytics` is not installed (`opencv_fallback` active); no `GEMINI_API_KEY` / `OPENAI_API_KEY` is configured (`Local Grounded Demo Mode` active for EN, TE, and HI grounded strictly on SQLite data).

---

## 7. Database Testing Results
- Verified SQLite connectivity, foreign-key integrity, and ORM relationships (`Store`, `Shelf`, `Product`, `Inventory`, `InventoryTransaction`, `ShelfInspection`, `DetectedProduct`, `ShelfComparison`, `Alert`, `RestockingTask`, `EmployeeTask`, `AIConversation`, `ExpiryRecord`, `PriceVerificationRecord`, `Report`, `User`).
- All backend tests ran against an **isolated temporary SQLite DB** (`retailsight_pytest_suite.db`) and cleaned up afterwards; the project's `backend/retailsight.db` was **not** reset or overwritten.

---

## 8. Security Testing Results
- **Password Hashing:** Verified `bcrypt` hashes passwords and `password_hash` is never returned in API JSON responses.
- **JWT & RBAC:** Verified `401` on missing/invalid tokens and `403` when `employee` attempts admin-only routes (`/api/users`, `/api/stores`, `/api/products`, `/api/settings`).
- **Upload Validation:** Verified `.html`, empty files, and disguised non-image bytes with `.jpg` extension are rejected (`400`).
- **CORS:** Verified untrusted origins are not echoed with credentials.
- **PDF Auth:** Verified `/api/reports/{id}/download` requires JWT (`401` unauthenticated) and direct unauthenticated `/reports/*.pdf` returns `404`.
- **Cross-Store Guard:** Verified `shelf_id` belonging to a different `store_id` is rejected (`400`).

---

## 9. Integration Testing Results
- **TypeScript + Vite Production Build:** `npm --prefix frontend run build` (`tsc -b && vite build`) **PASSED** (`0` errors, `2026` modules transformed).
- **Live Servers Probe:** Started Uvicorn (`127.0.0.1:8015`) and Vite (`127.0.0.1:5176`):
  - Backend `/api/health`: **HTTP 200**
  - Backend `/api/auth/setup-status`: **HTTP 200**
  - Backend `/uploads/comparisons/diff_feae3ff199.jpg`: **HTTP 200**
  - Frontend `/`: **HTTP 200**
  - Frontend `/images/shelf_snacks_before.jpg`: **HTTP 200**

---

## 10. Bugs Identified and Fixes Applied
*(During earlier QA audit & recent fixes, all verified passing in this run)*
1. Blocked unauthenticated static `/reports/` exposure and restricted CORS origins in `backend/main.py`.
2. Locked `GET /api/users` to `require_admin` and added Pillow image-content verification in `file_storage.py`.
3. Regenerated missing comparison diff overlays on disk and updated `ShelfComparisonPage.tsx` to render `active.diff_image_path` directly with loading & error fallbacks.
4. Flattened sidebar to **exactly 9 items** and combined `Shelf Operation`, `Quality & Pricing`, and `Analytics & Reports` into vertically scrollable pages, plus added Admin links to `SettingsPage.tsx`.
5. No new bugs were found during this final `pytest` + `vitest` + build verification run.

---

## 11. Test Summary Counts
- **Backend (`pytest`):** **14 passed**, 0 failed, 0 skipped.
- **Frontend (`vitest`):** **6 passed**, 0 failed, 0 skipped.
- **TypeScript & Vite Build:** **1 passed**, 0 errors.
- **Live Server HTTP Probes:** **5 passed**, 0 failed.

---

## 12. Remaining Limitations
- **Optional AI Packages Not Installed:** `ultralytics` (YOLO), `easyocr` / `pytesseract` (OCR), and `pyzbar` (1D barcodes) are optional and not installed in `backend\.venv`; the app transparently uses `opencv_fallback`, regex helpers, and OpenCV QR/barcode detectors.
- **External VLM API Key:** `GEMINI_API_KEY` / `OPENAI_API_KEY` is not set in `.env`, so RetailSight Assistant runs in **Local Grounded Demo Mode** (honest database-backed answers in EN/TE/HI).
- **Interactive Browser Hardware:** Hardware webcam `getUserMedia` and browser microphone STT/TTS were not tested in headless `jsdom`.
- **Vite Bundle Size Note:** Production build emits a non-blocking Recharts >500 kB chunk warning.

---

## 13. Final Testing Conclusion
**RetailSight AI is verified and ready for evaluation.** All 14 backend pytest suites, 6 frontend Vitest UI suites, TypeScript compilation, Vite production build, and live server HTTP checks passed with zero failures while preserving all existing features and seeded data.
