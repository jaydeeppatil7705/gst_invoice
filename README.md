# Realtime GST/Invoice Validation and Anomaly Detection using ML

**(Stage 1 — 50% Project Implementation)**

A modular Django + PostgreSQL + EasyOCR + OpenCV + Scikit-learn web application for uploading GST invoices (PDF, JPG, JPEG, PNG), extracting invoice fields with human-in-the-loop correction, validating GST structure and tax calculations, detecting duplicate invoices, and screening transactions for potential anomalies using an Isolation Forest model.

## Scope Notice (Stage 1 / 50%)
- **GST Validation:** Performs local format, state-code, mandatory-field, and GST arithmetic checks (`CGST`, `SGST`, `IGST`, `Total`). Live GSTN/GST portal verification is **not** enabled at this stage.
- **ML Anomaly Detection:** Uses an initial Scikit-learn `IsolationForest` pipeline trained on clearly labelled synthetic sample data (`SYNTHETIC_DEV_SAMPLE`) plus confirmed database records. Outputs indicate **potential anomalies requiring manual review**, not confirmed GST fraud.

## Folder Structure
- `config/` — Django settings (`.env`-driven PostgreSQL & secrets), URLs, WSGI/ASGI
- `apps/accounts/` — Custom `User` model, login, registration, logout
- `apps/invoices/` — `Invoice`, `InvoiceValidation`, `DuplicateRecord`, `AnomalyResult` models, services, views, DRF APIs
- `apps/ocr_engine/` — File validators, OpenCV preprocessing, EasyOCR + PyMuPDF extraction & parsing
- `apps/gst_validation/` — Data preprocessing/normalization and rule-based GST validation engine
- `apps/duplicate_detection/` — Duplicate comparison across Supplier GSTIN, Buyer GSTIN, Invoice Number, Date, Amount
- `apps/ml_anomaly/` — Synthetic GST dataset generator, Pandas/NumPy feature engineering, Isolation Forest detector
- `apps/dashboard/` — Main dashboard, Matplotlib analytics charts, Validation/Duplicate/Anomaly views
- `frontend_ts/` & `static/js/` — TypeScript source files compiled into browser JS
- `templates/` — Responsive financial UI templates
- `tests/` — Automated test suite covering upload, validation, OCR, duplicate detection, and ML anomaly screening

## Setup & Run Instructions

### 1. Environment Variables
Copy `.env.example` to `.env` and configure your PostgreSQL credentials and `SECRET_KEY`:
```powershell
copy .env.example .env
```

### 2. PostgreSQL Database
Start PostgreSQL (either local PostgreSQL 15+/16+ with database `gst_invoice_db` or Docker):
```powershell
docker compose up -d
```

### 3. Install Python & TypeScript Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
npm install
npm run build
```

### 4. Apply Migrations & Start Server
```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Open `http://127.0.0.1:8000/` in your browser.

## Running Automated Tests
With PostgreSQL running (or using `USE_SQLITE_FALLBACK=True` for offline isolated unit tests):
```powershell
python manage.py test tests -v 2
```
