# AuthentiLock Testing Documentation

## Test Framework
- **Runner**: `pytest`
- **Configuration**: `pytest.ini` (`pythonpath = .`, `testpaths = tests`)
- **Database**: Isolated in-memory SQLite (`sqlite:///:memory:`) per test via `tests/conftest.py`.

## Test Suites
1. `tests/test_auth.py` — Health endpoint, password hashing, valid/invalid login for all 5 roles, unauthorized redirects, 403 role access restrictions.
2. `tests/test_manufacturer_seller.py` — Category/model/batch creation, unique serial enforcement, QR generation, seller assignment, duplicate assignment rejection, sale recording, PDF invoice generation, duplicate sale prevention.
3. `tests/test_verification_ownership.py` — Invalid serial, invalid secret, valid activation + certificate/warranty creation, reused secret detection, stolen product blocking, fraud score cap at 100, two-party ownership transfer, certificate superseding, notifications.
4. `tests/test_dispute_recovery.py` — Counterfeit report, dispute creation with 7-item checklist, evidence upload, investigator role restriction, case resolution, lost secret recovery with controlled replacement secret.
5. `tests/test_ai_ocr.py` — Rule fallback when ML model is absent, synthetic dataset ML training & evaluation metrics, prediction output, PDF invoice extraction (`MATCH`/`MISMATCH`), image OCR fallback.

## Running Tests
```bash
python -m pytest -v
```
