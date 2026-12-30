# AuthentiLock — AI-Powered Product Authentication, Digital Ownership & Counterfeit Intelligence Platform

> **Engineering Prototype Notice**: This is a software-only third-year engineering team project. All manufacturers, sellers, serial numbers, invoices, and geolocation hints are fictional demo records. The platform verifies products against registered prototype records and provides an explainable risk indicator—it does not guarantee physical authenticity or connect to real-world OEM databases.

## Problem Statement
Customers purchasing high-value consumer goods (smartphones, TVs, appliances) struggle to verify product authenticity because simple serial numbers, QR codes, and invoices can be cloned or reused. AuthentiLock layers manufacturer-issued identity, hashed one-time activation secrets, seller invoice matching, transaction-safe ownership binding, two-party second-hand transfers, and explainable AI fraud scoring.

## Key Features
- **5 Role-Based Workspaces**: Super Admin, Manufacturer, Seller, Customer, and Fraud Investigator.
- **One-Time Activation Secrets**: High-entropy secrets stored only as cryptographic hashes (`Werkzeug`), displayed once at packaging, and consumed atomically via SQLite transaction-safe compare-and-set.
- **Explainable AI Fraud Engine**: Rule-based scoring (0–100, capped) with human-readable explanations + optional `scikit-learn` `RandomForestClassifier` trained on reproducible synthetic data (`seed=42`) with automatic fallback to rules.
- **Digital Product Passport & Certificates**: Full lifecycle timeline, active warranty tracking, downloadable ReportLab PDF certificates, and public certificate verification (`/certificate/verify/<cert_id>`).
- **Two-Party Ownership Transfer**: Recipient acceptance + current owner confirmation, preserving ownership history and superseding prior certificates.
- **Invoice OCR & Comparison**: `pypdf` and `pytesseract` extraction with graceful manual-entry fallback (`MATCH`, `PARTIAL_MATCH`, `MISMATCH`, `INSUFFICIENT_DATA`).
- **Counterfeit Reports, Disputes & Recovery**: 7-item investigator checklist, evidence uploads, audit logs, real-time AJAX notification polling, and controlled secret recovery.

## Technology Stack
- **Backend**: Python 3.12 (Docker) / 3.11+ (Local), Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Migrate, Gunicorn
- **Frontend**: HTML5, CSS3, Bootstrap 5, Vanilla JS (Fetch API), Chart.js
- **Database**: SQLite with foreign key enforcement and partial unique index for single active owner
- **AI & Utilities**: scikit-learn, Pandas, NumPy, pytesseract, pypdf, Pillow, qrcode, ReportLab, pytest
- **DevOps**: Docker, Docker Compose, GitHub Actions CI

## Quick Start (Local)
```bash
python -m venv .venv
.\.venv\Scripts\activate        # Windows (or: source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
copy .env.example .env          # or: cp .env.example .env
python seed.py
python run.py
```
Open `http://localhost:5000` in your browser.

## Demo Accounts
Default password is set via `DEMO_PASSWORD` in `.env` (`.env.example` uses `DemoPass@2026`):
- **Super Admin**: `admin@authentilock.demo`
- **Manufacturer**: `manufacturer@authentilock.demo`
- **Seller**: `seller@authentilock.demo`
- **Customer 1**: `customer1@authentilock.demo`
- **Customer 2**: `customer2@authentilock.demo`
- **Fraud Investigator**: `investigator@authentilock.demo`

Dedicated demo product for live activation: `ATL-DEMO-1001` (one-time secret saved to `docs/demo_secret_local.txt` when `seed.py` runs).

## Docker Deployment & Port Mapping
```bash
docker build -t authentilock-image .
docker volume create authentilock-data
docker run -d -p 5000:5000 --name authentilock -v authentilock-data:/app/instance -e SECRET_KEY=local-demo-secret authentilock-image
docker exec authentilock python seed.py
```
Access `http://localhost:5000`. To remap host port to `8080` while preserving data:
```bash
docker stop authentilock && docker rm authentilock
docker run -d -p 8080:5000 --name authentilock -v authentilock-data:/app/instance -e SECRET_KEY=local-demo-secret -e APP_BASE_URL=http://localhost:8080 authentilock-image
```
Access `http://localhost:8080`.

## Testing
```bash
python -m pytest -v
```

## Documentation Index
- [Architecture & Sequence Diagrams](docs/architecture.md)
- [Database Design & ER Diagram](docs/database_design.md)
- [REST API Documentation](docs/api_documentation.md)
- [Deployment Guide](docs/deployment.md)
- [Testing Guide](docs/testing.md)
- [10–15 Min Demo Script](docs/demo_script.md)
- [Team Contribution Guide](CONTRIBUTING.md)
