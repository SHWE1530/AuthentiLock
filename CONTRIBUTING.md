# Contributing to AuthentiLock

This guide outlines the Git workflow and module ownership for our 4-member engineering team.

## Branch Strategy
- `main`: Production-ready, protected branch.
- `develop`: Integration branch for completed features.
- Feature branches:
  - `feature/auth-database` (Member 1)
  - `feature/manufacturer-seller` (Member 2)
  - `feature/customer-ai` (Member 3)
  - `feature/admin-devops` (Member 4)

## Team Module Ownership
| Member | Modules |
|---|---|
| **Member 1** | Authentication, Database Schema, SQLAlchemy Models, Role Access Control |
| **Member 2** | Manufacturer & Seller Workflows, Product Registration, QR Codes, Invoices |
| **Member 3** | Customer Verification, Ownership Transfer, Fraud AI Engine, Invoice OCR |
| **Member 4** | Super Admin, Fraud Investigator, Disputes, Docker, CI/CD, Testing & Docs |

## Development Workflow
1. **Clone & Pull**:
   ```bash
   git clone <repository-url>
   cd AuthentiLock
   git checkout develop
   git pull origin develop
   ```
2. **Create Feature Branch**:
   ```bash
   git checkout -b feature/<your-feature>
   ```
3. **Install Dependencies**:
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. **Run Application & Tests**:
   ```bash
   python seed.py
   python run.py
   python -m pytest -v
   ```
5. **Commit, Push & Pull Request**:
   ```bash
   git add .
   git commit -m "feat(<scope>): concise description"
   git push -u origin feature/<your-feature>
   ```
   Open a Pull Request into `develop`, resolve any merge conflicts locally (`git pull origin develop`), verify `pytest` passes, and merge after peer review.
