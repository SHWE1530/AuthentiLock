from datetime import date
from app.models.user import Manufacturer, Seller
from app.services.manufacturer_service import ManufacturerService
from app.services.product_service import ProductService
from app.services.seller_service import SellerService
from app.services.verification_service import VerificationService
from app.services.dispute_service import DisputeService
from app.services.recovery_service import RecoveryService
from app.constants import DisputeStatus, RecoveryStatus


def _create_activated_product(demo_users, serial="ATL-DISP-300"):
    mfg = Manufacturer.query.first()
    seller = Seller.query.first()
    cat, _ = ManufacturerService.create_category("Appliances", "", 12, demo_users["manufacturer"].id)
    model, _ = ManufacturerService.create_model(mfg.id, cat.id, "WashPro 900", "WP900", 650.0, 12)
    batch, _ = ManufacturerService.create_batch(mfg.id, model.id, "B-WP-01", date(2026, 1, 2), "Pune", 5)
    res, _ = ProductService.register_single_product(mfg.id, batch.id, serial, demo_users["manufacturer"].id)
    ProductService.assign_to_seller(res["product"].id, seller.id, mfg.id, demo_users["manufacturer"].id)
    SellerService.record_sale(
        seller.id, res["product"].id, "Aarav Sharma", "customer1@authentilock.demo",
        f"INV-{serial}", date(2026, 1, 10), 650.0, actor_user_id=demo_users["seller"].id
    )
    VerificationService.verify_and_activate(serial, res["one_time_secret"], demo_users["customer1"].id)
    return res["product"]


def test_dispute_and_investigator_resolution(app, client, demo_users):
    product = _create_activated_product(demo_users, "ATL-DISP-300")
    c2 = demo_users["customer2"]
    inv = demo_users["investigator"]

    # 1. Counterfeit report
    rpt, err = DisputeService.submit_counterfeit_report(
        c2.id, product.serial_number, "Duplicate QR / Serial", "Packaging looked resealed"
    )
    assert err is None
    assert rpt.report_code.startswith("RPT-")

    # 2. Create dispute case
    dispute, err = DisputeService.create_dispute(
        c2.id, product.serial_number, "I bought this unit from retail store with invoice.", date(2026, 1, 11), "Apex Retail"
    )
    assert err is None
    assert dispute.case_number.startswith("CASE-")
    assert dispute.assigned_investigator_id == inv.id

    # 3. Attach evidence
    ev, err = DisputeService.add_evidence(dispute.id, c2.id, "INVOICE", "Receipt photo")
    assert err is None

    # 4. Role restriction: customer cannot access investigator case detail
    client.post("/auth/login", data={"email": c2.email, "password": "TestPass@123"})
    resp = client.get(f"/investigator/cases/{dispute.id}")
    assert resp.status_code == 403
    client.post("/auth/logout")

    # 5. Investigator resolves case
    resolved, err = DisputeService.investigator_decision(
        dispute.id, inv.id, "APPROVE_CLAIM", "Invoice verified by investigator.", DisputeStatus.RESOLVED_APPROVED
    )
    assert err is None
    assert resolved.status == DisputeStatus.RESOLVED_APPROVED
    assert len(resolved.investigations) == 1


def test_recovery_request_and_replacement_secret(app, demo_users):
    mfg = Manufacturer.query.first()
    cat, _ = ManufacturerService.create_category("Audio", "", 12, demo_users["manufacturer"].id)
    model, _ = ManufacturerService.create_model(mfg.id, cat.id, "SoundBar S1", "SBS1", 300.0, 12)
    batch, _ = ManufacturerService.create_batch(mfg.id, model.id, "B-SB-01", date(2026, 1, 3), "Delhi", 3)
    res, _ = ProductService.register_single_product(mfg.id, batch.id, "ATL-REC-400", demo_users["manufacturer"].id)
    old_secret = res["one_time_secret"]

    req, err = RecoveryService.submit_request(
        demo_users["customer1"].id, "ATL-REC-400", "Damaged Packaging Secret", "Scratch card torn", "INV-400"
    )
    assert err is None
    assert req.status == RecoveryStatus.SUBMITTED

    review_res, err = RecoveryService.review_request(
        req.id, demo_users["investigator"].id, approve=True, reviewer_notes="Invoice verified."
    )
    assert err is None
    new_secret = review_res["replacement_secret"]
    assert new_secret is not None
    assert new_secret != old_secret

    # Verify customer can activate with replacement secret
    act = VerificationService.verify_and_activate("ATL-REC-400", new_secret, demo_users["customer1"].id)
    assert act["success"] is True
