# AuthentiLock Database Design

## Relational Integrity & Constraints
- **SQLite Foreign Keys**: Enabled on every connection via `PRAGMA foreign_keys=ON`.
- **Unique Constraints**:
  - `users.email` (Unique)
  - `products.serial_number` (Unique)
  - `sales.product_id` (Unique — prevents selling the same product twice)
  - `(sales.seller_id, sales.invoice_number)` (Composite Unique)
  - `certificates.certificate_number` (Unique)
- **At Most One Active Owner Per Product**:
  - Enforced via SQLite partial unique index `uq_active_owner_per_product` on `ownerships(product_id) WHERE is_active = 1`.
- **Atomic Secret Consumption**:
  - Enforced via conditional SQL `UPDATE activation_credentials SET is_consumed = 1 WHERE id = :id AND is_consumed = 0` inside a database transaction.

## Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o| MANUFACTURERS : "has profile"
    USERS ||--o| SELLERS : "has profile"
    MANUFACTURERS ||--o{ PRODUCT_MODELS : "defines"
    PRODUCT_CATEGORIES ||--o{ PRODUCT_MODELS : "categorizes"
    PRODUCT_MODELS ||--o{ PRODUCT_BATCHES : "manufactured in"
    PRODUCT_BATCHES ||--o{ PRODUCTS : "contains"
    MANUFACTURERS ||--o{ PRODUCTS : "produces"
    PRODUCTS ||--o{ ACTIVATION_CREDENTIALS : "protected by"
    PRODUCTS ||--o{ SELLER_INVENTORIES : "assigned via"
    SELLERS ||--o{ SELLER_INVENTORIES : "receives"
    PRODUCTS ||--o| SALES : "sold in"
    SELLERS ||--o{ SALES : "records"
    PRODUCTS ||--o{ OWNERSHIPS : "owned via"
    USERS ||--o{ OWNERSHIPS : "owns"
    PRODUCTS ||--o{ OWNERSHIP_TRANSFERS : "transferred via"
    PRODUCTS ||--o{ WARRANTIES : "covered by"
    PRODUCTS ||--o{ CERTIFICATES : "certified by"
    PRODUCTS ||--o{ VERIFICATION_ATTEMPTS : "checked by"
    VERIFICATION_ATTEMPTS ||--o| FRAUD_ANALYSES : "scored by"
    PRODUCTS ||--o{ COUNTERFEIT_REPORTS : "reported in"
    PRODUCTS ||--o{ DISPUTES : "disputed in"
    DISPUTES ||--o{ DISPUTE_EVIDENCE : "has"
    DISPUTES ||--o{ INVESTIGATIONS : "reviewed in"
    PRODUCTS ||--o{ RECOVERY_REQUESTS : "recovered via"
    PRODUCTS ||--o{ PRODUCT_EVENTS : "logs"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ AUDIT_LOGS : "performs"
```

## Core Entities (26 Tables)
1. `users` (`User`) — PK `id`, unique `email`, `role`, `status`, `password_hash`
2. `manufacturers` (`Manufacturer`) — PK `id`, FK `user_id` -> `users.id`
3. `sellers` (`Seller`) — PK `id`, FK `user_id` -> `users.id`
4. `system_settings` (`SystemSetting`) — PK `id`, unique `key`
5. `product_categories` (`ProductCategory`) — PK `id`, unique `name`
6. `product_models` (`ProductModel`) — PK `id`, FK `manufacturer_id`, FK `category_id`
7. `product_batches` (`ProductBatch`) — PK `id`, FK `manufacturer_id`, FK `product_model_id`
8. `products` (`Product`) — PK `id`, unique `serial_number`, FKs `manufacturer_id`, `product_model_id`, `batch_id`, `current_seller_id`
9. `activation_credentials` (`ActivationCredential`) — PK `id`, FK `product_id`, `secret_hash`, `is_consumed`
10. `seller_inventories` (`SellerInventory`) — PK `id`, FKs `product_id`, `seller_id`
11. `product_events` (`ProductEvent`) — PK `id`, FK `product_id`
12. `sales` (`Sale`) — PK `id`, unique FK `product_id`, FK `seller_id`, composite unique `(seller_id, invoice_number)`
13. `invoices` (`Invoice`) — PK `id`, FK `product_id`, FK `uploaded_by_user_id`
14. `ownerships` (`Ownership`) — PK `id`, FK `product_id`, FK `owner_user_id`, partial unique index on `product_id` where `is_active = 1`
15. `ownership_transfers` (`OwnershipTransfer`) — PK `id`, FKs `product_id`, `from_user_id`, `to_user_id`
16. `warranties` (`Warranty`) — PK `id`, FKs `product_id`, `owner_user_id`
17. `certificates` (`Certificate`) — PK `id`, unique `certificate_number`, FKs `product_id`, `owner_user_id`
18. `verification_attempts` (`VerificationAttempt`) — PK `id`, FKs `product_id`, `user_id`
19. `fraud_analyses` (`FraudAnalysis`) — PK `id`, FKs `verification_attempt_id`, `product_id`
20. `counterfeit_reports` (`CounterfeitReport`) — PK `id`, unique `report_code`, FKs `product_id`, `reporter_user_id`, `seller_id`
21. `disputes` (`Dispute`) — PK `id`, unique `case_number`, FKs `product_id`, `claimant_user_id`, `existing_owner_user_id`, `assigned_investigator_id`
22. `dispute_evidence` (`DisputeEvidence`) — PK `id`, FK `dispute_id`
23. `investigations` (`Investigation`) — PK `id`, FK `dispute_id`, `investigator_user_id`
24. `recovery_requests` (`RecoveryRequest`) — PK `id`, unique `request_code`, FKs `product_id`, `requester_user_id`
25. `notifications` (`Notification`) — PK `id`, FK `user_id`
26. `audit_logs` (`AuditLog`) — PK `id`, FK `actor_user_id`
