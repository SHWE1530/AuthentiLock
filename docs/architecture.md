# AuthentiLock System Architecture

## High-Level Architecture

```mermaid
flowchart LR
    Browser["Web Browser / REST Client"] --> NginxOrGunicorn["Gunicorn WSGI (:5000)"]
    NginxOrGunicorn --> FlaskApp["Flask Application Factory"]
    FlaskApp --> Blueprints["Blueprints: public, auth, admin, manufacturer, seller, customer, investigator, api"]
    Blueprints --> Services["Service Layer (Business Logic & Transactions)"]
    Services --> Repositories["Repository Layer (Data Access)"]
    Services --> AI["AI Fraud Engine (Rules + RandomForest)"]
    Services --> OCR["Invoice OCR (Tesseract / pypdf + Manual Fallback)"]
    Services --> PDF["PDF & QR Generator (ReportLab / qrcode)"]
    Repositories --> SQLite[("SQLite DB (/app/instance/authentilock.db)")]
```

## Class Diagram (Routes -> Services -> Repositories -> Models)

```mermaid
classDiagram
    class VerificationRoutes {
        +verify_product()
        +api_verify()
    }
    class VerificationService {
        +verify_and_activate(serial, secret, user_id)
    }
    class FraudService {
        +evaluate_verification(product, flags)
    }
    class OwnershipService {
        +initiate_transfer(product_id, from_id, email)
        +recipient_respond(transfer_id, user_id, accept)
        +owner_confirm(transfer_id, user_id, confirm)
    }
    class ProductRepository {
        +get_by_serial(serial)
        +add_event(product_id, type, title)
    }
    class OwnershipRepository {
        +get_active_by_product(product_id)
        +get_active_warranty(product_id)
    }
    class Product {
        +int id
        +str serial_number
        +str status
    }
    class ActivationCredential {
        +int id
        +str secret_hash
        +bool is_consumed
    }
    class Ownership {
        +int id
        +int product_id
        +int owner_user_id
        +bool is_active
    }
    VerificationRoutes --> VerificationService
    VerificationService --> FraudService
    VerificationService --> ProductRepository
    VerificationService --> OwnershipRepository
    OwnershipService --> OwnershipRepository
    ProductRepository --> Product
    Product "1" --> "1..*" ActivationCredential
    Product "1" --> "0..*" Ownership
```

## Product Verification Sequence Diagram

```mermaid
sequenceDiagram
    actor Customer
    participant Route as /customer/verify
    participant VS as VerificationService
    participant DB as SQLite (Atomic TX)
    participant FS as FraudService
    Customer->>Route: Submit Serial + One-Time Secret
    Route->>VS: verify_and_activate()
    VS->>DB: Lookup Product & ActivationCredential
    alt Secret Valid & Unconsumed
        VS->>DB: UPDATE activation_credentials SET is_consumed=1 WHERE is_consumed=0
        VS->>DB: Insert Ownership, Warranty, Certificate, ProductEvent
        VS->>FS: evaluate_verification(0 risk)
        VS-->>Customer: Verified against registered records
    else Invalid / Already Consumed / Stolen
        VS->>FS: evaluate_verification(triggered rules)
        VS->>DB: Log VerificationAttempt & FraudAnalysis
        VS-->>Customer: Suspicious — additional review recommended
    end
```

## Two-Party Ownership Transfer Sequence

```mermaid
sequenceDiagram
    actor Owner
    actor Recipient
    participant OS as OwnershipService
    participant DB as SQLite
    Owner->>OS: initiate_transfer(product, recipient_email)
    OS->>DB: Create OwnershipTransfer (PENDING_RECIPIENT)
    Recipient->>OS: recipient_respond(accept=True)
    OS->>DB: Update status -> PENDING_OWNER_CONFIRMATION
    Owner->>OS: owner_confirm(confirm=True)
    OS->>DB: Close old Ownership, Create new Ownership
    OS->>DB: Supersede old Certificate, Issue new Certificate
    OS-->>Owner: Transfer COMPLETED
    OS-->>Recipient: New Certificate Ready
```

## Dispute & Investigation Workflow

```mermaid
flowchart TD
    A["Customer Submits Dispute + Evidence"] --> B["Case Created (CASE-XXXX) + 7-Item Checklist + AI Summary"]
    B --> C["Assigned to Fraud Investigator"]
    C --> D{"Investigator Review"}
    D -->|Need Proof| E["EVIDENCE_REQUESTED -> Customer Uploads Docs"]
    E --> D
    D -->|Valid Claim| F["RESOLVED_APPROVED + Notifications + AuditLog"]
    D -->|Invalid Claim| G["RESOLVED_REJECTED + Notifications + AuditLog"]
    D -->|Complex| H["ESCALATED to Super Admin"]
```
