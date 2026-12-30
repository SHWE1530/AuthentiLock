# AuthentiLock Deployment Guide (Local & Docker)

## Docker Deployment Diagram

```mermaid
flowchart TB
    HostBrowser["Host Browser (localhost:5000 or localhost:8080)"] --> PortMap["Docker Port Mapping (-p HOST_PORT:5000)"]
    PortMap --> Container["Container: authentilock (Gunicorn 0.0.0.0:5000)"]
    Container --> AppCode["Flask App + Tesseract OCR + ReportLab + scikit-learn"]
    Container --> Volume["Named Volume: authentilock-data -> /app/instance"]
    Volume --> DB["authentilock.db (SQLite)"]
    Volume --> Uploads["uploads/ & generated/ (QR, Invoices, Certificates)"]
```

## 1. Local Windows / Linux Setup
```bash
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # or cp .env.example .env
python seed.py
python run.py
```
Access in browser: `http://localhost:5000`

## 2. Docker Build & Run (Standard Port 5000)
```bash
docker build -t authentilock-image .
docker images
docker volume create authentilock-data
docker run -d -p 5000:5000 --name authentilock -v authentilock-data:/app/instance -e SECRET_KEY=local-demo-secret authentilock-image
docker exec authentilock python seed.py
docker ps
docker logs authentilock
```
Access in browser: `http://localhost:5000`

## 3. Dynamic Host Port Mapping (e.g., Port 8080)
```bash
docker stop authentilock
docker rm authentilock
docker run -d -p 8080:5000 --name authentilock -v authentilock-data:/app/instance -e SECRET_KEY=local-demo-secret -e APP_BASE_URL=http://localhost:8080 authentilock-image
```
Access in browser: `http://localhost:8080`
Because `authentilock-data` is mounted at `/app/instance`, all database records, certificates, and uploaded evidence persist across container recreation.

## 4. Docker Compose
```bash
HOST_PORT=5000 docker compose up -d --build
docker compose exec web python seed.py
```
