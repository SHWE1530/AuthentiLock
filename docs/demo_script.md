# AuthentiLock 10–15 Minute Assessment Demo Script

## Preparation
1. Ensure database is seeded: `python seed.py` (or inside Docker: `docker exec authentilock python seed.py`).
2. Check `docs/demo_secret_local.txt` for the one-time secret of `ATL-DEMO-1001`.
3. Default demo password: `DemoPass@2026` (from `.env.example`).

## Sequence
1. **Demo 1 — Manufacturer (`manufacturer@authentilock.demo`)**:
   - View Manufacturer Dashboard.
   - Open **Products & Secrets** -> Register a new product -> Show one-time secret displayed once + QR code.
   - Open **Assign Inventory** -> Assign product to `Apex Retail Hub (Demo)`.
2. **Demo 2 — Seller (`seller@authentilock.demo`)**:
   - View **Assigned Inventory** -> Point out that the activation secret is sealed/hidden from the seller.
   - Open **Record Sale** -> Sell the assigned product to `customer1@authentilock.demo` -> Download the generated PDF invoice.
3. **Demo 3 — Customer (`customer1@authentilock.demo`)**:
   - Open **Verify Product** -> Enter `ATL-DEMO-1001` and its one-time secret -> Show *"Verified against registered records"*, risk score `0/100 (LOW)`, active warranty, Digital Product Passport, and downloadable PDF Certificate.
4. **Demo 4 — Fraud Scenario (`customer2@authentilock.demo`)**:
   - Attempt invalid secret on `ATL-DEMO-1001` -> Risk score increases (+25), flagged suspicious.
   - Attempt reused secret on `ATL-DEMO-1001` -> `SECRET_ALREADY_CONSUMED`, High/Critical risk alert logged.
5. **Demo 5 — Ownership Transfer (`customer1` <-> `customer2`)**:
   - `customer1` initiates transfer of an owned product to `customer2@authentilock.demo`.
   - `customer2` logs in -> Accepts transfer.
   - `customer1` logs in -> Confirms final transfer -> Show updated passport and superseded old certificate.
6. **Demo 6 — Dispute & Investigator (`customer2` -> `investigator@authentilock.demo`)**:
   - `customer2` submits an ownership dispute with invoice evidence.
   - `investigator` logs in -> Opens assigned case -> Reviews 7-item checklist, AI advisory summary, and resolves case -> Notification sent.
7. **Demo 7 — Admin (`admin@authentilock.demo`)**:
   - View live database stats and Chart.js visualizations.
   - Inspect **Audit Logs** and click **Fraud CSV** / **Audit CSV** export.
8. **Demo 8 — Docker & Dynamic Port Mapping**:
   - Run on port `5000`, verify `http://localhost:5000/health` and browser UI.
   - Stop/remove container, re-run with `-p 8080:5000 -v authentilock-data:/app/instance`, open `http://localhost:8080`, and confirm data persisted.
