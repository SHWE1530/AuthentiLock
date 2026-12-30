import os
from datetime import date
from app.models.user import Manufacturer, Seller
from app.services.manufacturer_service import ManufacturerService
from app.services.product_service import ProductService
from app.services.seller_service import SellerService
from app.constants import ProductStatus


def test_manufacturer_and_seller_workflow(app, demo_users):
    mfg = Manufacturer.query.first()
    seller = Seller.query.first()

    # 1. Category, Model, Batch
    cat, err = ManufacturerService.create_category("Smartphones", "Mobile devices", 12, demo_users["manufacturer"].id)
    assert err is None
    model, err = ManufacturerService.create_model(mfg.id, cat.id, "NovaPhone X1", "NPX1", 799.0, 12, actor_user_id=demo_users["manufacturer"].id)
    assert err is None
    batch, err = ManufacturerService.create_batch(mfg.id, model.id, "B-2026-01", date(2026, 1, 10), "Bengaluru", 10, demo_users["manufacturer"].id)
    assert err is None

    # 2. Register product & verify unique serial
    res, err = ProductService.register_single_product(mfg.id, batch.id, "ATL-UNIT-001", demo_users["manufacturer"].id)
    assert err is None
    assert res["one_time_secret"]
    product = res["product"]
    assert os.path.exists(product.qr_code_path)

    # Duplicate serial must fail
    _, err_dup = ProductService.register_single_product(mfg.id, batch.id, "ATL-UNIT-001", demo_users["manufacturer"].id)
    assert err_dup is not None

    # 3. Assign to seller & prevent duplicate assignment
    assign, err = ProductService.assign_to_seller(product.id, seller.id, mfg.id, demo_users["manufacturer"].id)
    assert err is None
    assert product.status == ProductStatus.ASSIGNED_TO_SELLER

    _, err_dup_assign = ProductService.assign_to_seller(product.id, seller.id, mfg.id, demo_users["manufacturer"].id)
    assert err_dup_assign is not None

    # 4. Seller records sale & generates PDF invoice
    sale, err = SellerService.record_sale(
        seller_id=seller.id,
        product_id=product.id,
        customer_name="Aarav Sharma",
        customer_email="customer1@authentilock.demo",
        invoice_number="INV-TEST-001",
        sale_date=date(2026, 2, 1),
        amount=799.0,
        actor_user_id=demo_users["seller"].id,
    )
    assert err is None
    assert product.status == ProductStatus.SOLD
    assert os.path.exists(sale.invoice_pdf_path)

    # Duplicate sale must fail
    _, err_dup_sale = SellerService.record_sale(
        seller_id=seller.id,
        product_id=product.id,
        customer_name="Someone Else",
        customer_email=None,
        invoice_number="INV-TEST-002",
        sale_date=date(2026, 2, 2),
        amount=799.0,
        actor_user_id=demo_users["seller"].id,
    )
    assert err_dup_sale is not None
