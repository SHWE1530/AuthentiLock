import os
from datetime import date
from app.models.user import Manufacturer, Seller
from app.models.commerce import Ownership, Certificate
from app.services.manufacturer_service import ManufacturerService
from app.services.product_service import ProductService
from app.services.seller_service import SellerService
from app.services.verification_service import VerificationService
from app.services.ownership_service import OwnershipService
from app.services.fraud_service import FraudService
from app.services.notification_service import NotificationService
from app.constants import VerificationOutcome, TransferStatus, CertificateStatus, RiskLevel


def _setup_product(demo_users, serial="ATL-VER-100"):
    mfg = Manufacturer.query.first()
    seller = Seller.query.first()
    cat, _ = ManufacturerService.create_category("Electronics", "", 12, demo_users["manufacturer"].id)
    model, _ = ManufacturerService.create_model(mfg.id, cat.id, "SmartTV Q8", "STVQ8", 1200.0, 24)
    batch, _ = ManufacturerService.create_batch(mfg.id, model.id, "B-TV-01", date(2026, 1, 5), "Chennai", 5)
    res, _ = ProductService.register_single_product(mfg.id, batch.id, serial, demo_users["manufacturer"].id)
    ProductService.assign_to_seller(res["product"].id, seller.id, mfg.id, demo_users["manufacturer"].id)
    SellerService.record_sale(
        seller.id, res["product"].id, "Aarav Sharma", "customer1@authentilock.demo",
        f"INV-{serial}", date(2026, 1, 15), 1200.0, actor_user_id=demo_users["seller"].id
    )
    return res["product"], res["one_time_secret"]


def test_verification_scenarios(app, demo_users):
    product, secret = _setup_product(demo_users, "ATL-VER-100")
    c1 = demo_users["customer1"]
    c2 = demo_users["customer2"]

    # 1. Invalid serial
    r_nf = VerificationService.verify_and_activate("ATL-NONEXISTENT", secret, c1.id)
    assert r_nf["success"] is False
    assert r_nf["outcome"] == VerificationOutcome.PRODUCT_NOT_FOUND

    # 2. Invalid secret
    r_bad = VerificationService.verify_and_activate("ATL-VER-100", "WRONG-SECRET-0000", c1.id)
    assert r_bad["success"] is False
    assert r_bad["outcome"] == VerificationOutcome.INVALID_CREDENTIAL
    assert r_bad["fraud"].risk_score >= 25

    # 3. Valid activation
    r_ok = VerificationService.verify_and_activate("ATL-VER-100", secret, c1.id)
    assert r_ok["success"] is True
    assert r_ok["outcome"] == VerificationOutcome.VERIFIED
    assert os.path.exists(r_ok["certificate"].pdf_path)
    assert NotificationService.get_unread_count(c1.id) >= 1

    # 4. Reused secret attempt by customer2
    r_reuse = VerificationService.verify_and_activate("ATL-VER-100", secret, c2.id)
    assert r_reuse["success"] is False
    assert r_reuse["outcome"] == VerificationOutcome.SECRET_ALREADY_CONSUMED
    assert r_reuse["fraud"].risk_score >= 60

    # 5. Stolen product check
    ok, _ = OwnershipService.report_lost_or_stolen(product.id, c1.id, "Lost in transit")
    assert ok is True
    r_stolen = VerificationService.verify_and_activate("ATL-VER-100", secret, c2.id)
    assert r_stolen["outcome"] == VerificationOutcome.PRODUCT_BLOCKED
    assert r_stolen["fraud"].risk_level in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL)


def test_fraud_score_capped_at_100(app, demo_users):
    product, _ = _setup_product(demo_users, "ATL-CAP-999")
    OwnershipService.report_lost_or_stolen(product.id, demo_users["customer1"].id, "test")
    # Trigger every rule to exceed 100
    analysis = FraudService.evaluate_verification(
        product=product,
        serial_submitted="ATL-CAP-999",
        wrong_secret=True,
        consumed_secret=True,
        ownership_conflict=True,
        invoice_mismatch=True,
        conflicting_invoice=True,
        location_anomaly=True,
    )
    assert analysis.risk_score == 100
    assert analysis.risk_level == RiskLevel.CRITICAL
    assert "Prototype Risk Indicator" in analysis.explanation


def test_ownership_transfer_and_certificate_superseding(app, demo_users):
    product, secret = _setup_product(demo_users, "ATL-XFER-200")
    c1 = demo_users["customer1"]
    c2 = demo_users["customer2"]

    r_ok = VerificationService.verify_and_activate("ATL-XFER-200", secret, c1.id)
    old_cert_id = r_ok["certificate"].id

    # Initiate transfer
    t, err = OwnershipService.initiate_transfer(product.id, c1.id, c2.email, "Selling to Priya")
    assert err is None
    assert t.status == TransferStatus.PENDING_RECIPIENT

    # Recipient accepts
    t, err = OwnershipService.recipient_respond(t.id, c2.id, accept=True)
    assert err is None
    assert t.status == TransferStatus.PENDING_OWNER_CONFIRMATION

    # Owner confirms
    t, err = OwnershipService.owner_confirm(t.id, c1.id, confirm=True)
    assert err is None
    assert t.status == TransferStatus.COMPLETED

    # Verify history preservation & single active owner
    all_own = Ownership.query.filter_by(product_id=product.id).all()
    assert len(all_own) == 2
    active_own = Ownership.query.filter_by(product_id=product.id, is_active=True).all()
    assert len(active_own) == 1
    assert active_own[0].owner_user_id == c2.id

    # Old certificate superseded, new one active
    from app.extensions import db
    old_cert = db.session.get(Certificate, old_cert_id)
    assert old_cert.status == CertificateStatus.SUPERSEDED
    new_cert = Certificate.query.filter_by(product_id=product.id, status=CertificateStatus.ACTIVE).first()
    assert new_cert is not None
    assert new_cert.owner_user_id == c2.id
