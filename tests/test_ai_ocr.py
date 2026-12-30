import os
from datetime import date
from PIL import Image
from app.models.user import Manufacturer, Seller
from app.services.manufacturer_service import ManufacturerService
from app.services.product_service import ProductService
from app.services.seller_service import SellerService
from app.services.invoice_service import InvoiceService
from app.services.fraud_service import FraudService
from app.ai.fraud_model import train_and_save_model, predict_fraud_risk, MODEL_PATH
from app.constants import InvoiceMatchStatus


def test_ml_training_prediction_and_fallback(app, client, demo_users):
    # Ensure fallback works when model file is absent
    if os.path.exists(MODEL_PATH):
        os.remove(MODEL_PATH)
    assert predict_fraud_risk({"failed_attempt_count": 3}) is None

    analysis = FraudService.evaluate_verification(
        product=None, serial_submitted="ATL-ML-01", wrong_secret=True
    )
    assert analysis.model_version == "rules-v1.0"

    # Train synthetic model
    metrics = train_and_save_model(seed=42)
    assert metrics["accuracy"] >= 0.70
    assert metrics["test_size"] == 120

    pred = predict_fraud_risk({
        "failed_attempt_count": 5,
        "secret_reuse_count": 1,
        "ownership_conflict": 1,
        "invoice_mismatch": 1,
        "seller_complaint_count": 2,
        "verification_frequency": 6,
        "stolen_status": 1,
        "location_anomaly": 1,
    })
    assert pred is not None
    assert pred["label"] == "SUSPICIOUS"
    assert pred["confidence"] >= 0.5


def test_invoice_pdf_extraction_and_ocr_fallback(app, demo_users, tmp_path):
    mfg = Manufacturer.query.first()
    seller = Seller.query.first()
    cat, _ = ManufacturerService.create_category("Laptops", "", 12, demo_users["manufacturer"].id)
    model, _ = ManufacturerService.create_model(mfg.id, cat.id, "BookPro 14", "BP14", 1500.0, 12)
    batch, _ = ManufacturerService.create_batch(mfg.id, model.id, "B-BP-01", date(2026, 1, 1), "Hyd", 5)
    res, _ = ProductService.register_single_product(mfg.id, batch.id, "ATL-INV-500", demo_users["manufacturer"].id)
    ProductService.assign_to_seller(res["product"].id, seller.id, mfg.id, demo_users["manufacturer"].id)
    sale, _ = SellerService.record_sale(
        seller.id, res["product"].id, "Aarav Sharma", "customer1@authentilock.demo",
        "INV-BP-500", date(2026, 1, 20), 1500.0, actor_user_id=demo_users["seller"].id
    )

    # 1. Process generated PDF invoice -> should MATCH
    inv_match, err = InvoiceService.process_upload(
        demo_users["customer1"].id, sale.invoice_pdf_path, "invoice_INV-BP-500.pdf"
    )
    assert err is None
    assert inv_match.match_status == InvoiceMatchStatus.MATCH

    # 2. Process with mismatched invoice number -> MISMATCH
    inv_mis, err = InvoiceService.process_upload(
        demo_users["customer1"].id,
        sale.invoice_pdf_path,
        "fake_inv.pdf",
        manual_serial="ATL-INV-500",
        manual_invoice_number="INV-WRONG-999",
        manual_amount=100.0,
    )
    assert err is None
    assert inv_mis.match_status == InvoiceMatchStatus.MISMATCH

    # 3. Image OCR graceful fallback when tesseract binary is absent or blank image
    img_path = str(tmp_path / "blank_receipt.png")
    Image.new("RGB", (200, 100), color="white").save(img_path)
    inv_img, err = InvoiceService.process_upload(
        demo_users["customer1"].id, img_path, "blank_receipt.png"
    )
    assert err is None
    assert inv_img.ocr_method in ("manual_fallback", "tesseract_ocr")
