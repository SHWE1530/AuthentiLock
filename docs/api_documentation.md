# AuthentiLock REST API Documentation

Base URL: `http://localhost:5000` (or mapped host port, e.g., `http://localhost:8080`)

## Authentication
Session-cookie authentication via `POST /api/auth/login` or `POST /auth/login`.
JSON API endpoints return `401` if unauthenticated and `403` if role permissions are insufficient.

## Endpoints

### 1. Health Check
- `GET /health` | `GET /api/health`
- **Auth**: Public
- **Response (`200`)**: `{"status": "ok", "service": "AuthentiLock", "database": "connected"}`
```bash
curl -s http://localhost:5000/health
```

### 2. Auth
- `POST /api/auth/login`
  - Body: `{"email": "customer1@authentilock.demo", "password": "<DEMO_PASSWORD>"}`
  - Response (`200`): `{"message": "Authenticated", "user": {...}}`
  - Error (`401`): `{"error": "Invalid email or password."}`
- `POST /api/auth/register`
  - Body: `{"full_name": "Jane Doe", "email": "jane@example.com", "password": "Password123"}`
  - Response (`201`): `{"message": "Registered successfully", "user": {...}}`

### 3. Products (Manufacturer / Seller / Admin)
- `GET /api/products` — Role-scoped product list
- `POST /api/products` (Manufacturer) — Body: `{"batch_id": 1, "serial_number": "ATL-API-001"}` -> Returns `201` with `one_time_secret` (shown once only)
- `GET /api/products/<id>` — Product summary
- `POST /api/products/<id>/assign` (Manufacturer) — Body: `{"seller_id": 1, "notes": "Dispatch"}`

### 4. Sales (Seller)
- `POST /api/sales` — Body: `{"product_id": 1, "customer_name": "Aarav", "customer_email": "customer1@authentilock.demo", "invoice_number": "INV-9001", "sale_date": "2026-02-10", "amount": 999.0}`

### 5. Verification & Fraud AI (Customer)
- `POST /api/verify` — Body: `{"serial_number": "ATL-DEMO-1001", "activation_secret": "XXXX-XXXX-XXXX"}`
  - Response (`200` on success / `400` on failure / `429` on rate limit):
    `{"success": true, "outcome": "VERIFIED", "risk_score": 0, "risk_level": "LOW", "explanation": "..."}`
- `GET /api/verification/history` — User's verification attempts
- `POST /api/ai/predict` — ML fraud prediction endpoint with rule fallback

### 6. Ownership & Transfers (Customer)
- `GET /api/ownership/my-products`
- `POST /api/ownership/transfer` — Body: `{"product_id": 1, "recipient_email": "customer2@authentilock.demo"}`
- `POST /api/ownership/transfer/<id>/accept`
- `POST /api/ownership/transfer/<id>/reject`

### 7. Invoices, Reports, Disputes & Recovery
- `POST /api/invoices/upload` (multipart form `file`, `serial_number`, `invoice_number`)
- `POST /api/reports/counterfeit`
- `POST /api/disputes`
- `GET /api/disputes/<id>`
- `POST /api/disputes/<id>/evidence`
- `POST /api/recovery`

### 8. Notifications, Investigator, Admin & Certificates
- `GET /api/notifications`
- `POST /api/notifications/<id>/read`
- `GET /api/investigator/cases`
- `POST /api/investigator/cases/<id>/decision`
- `GET /api/admin/analytics`
- `GET /api/certificates/<id>`
- `GET /certificate/verify/<certificate_number>` (Public certificate verification)
