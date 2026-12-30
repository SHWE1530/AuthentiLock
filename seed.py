import os
import sys
from datetime import date, timedelta
from app import create_app
from app.extensions import db
from app.constants import UserRole, AccountStatus, DisputeStatus
from app.models.user import User, Manufacturer, Seller, SystemSetting
from app.models.product import Product
from app.services.manufacturer_service import ManufacturerService
from app.services.product_service import ProductService
from app.services.seller_service import SellerService
from app.services.verification_service import VerificationService
from app.services.ownership_service import OwnershipService
from app.services.dispute_service import DisputeService
from app.services.recovery_service import RecoveryService
from app.ai.fraud_model import train_and_save_model


def seed_all(demo_password: str):
    """Idempotently seed demo users, manufacturers, sellers, products, and scenarios."""
    accounts = [
        ("admin@authentilock.demo", "System Super Admin", UserRole.SUPER_ADMIN, "+91-9000000001"),
        ("manufacturer@authentilock.demo", "NovaTech Manufacturing", UserRole.MANUFACTURER, "+91-9000000002"),
        ("manufacturer2@authentilock.demo", "VoltCore Appliances", UserRole.MANUFACTURER, "+91-9000000012"),
        ("seller@authentilock.demo", "Apex Retail Hub", UserRole.SELLER, "+91-9000000003"),
        ("seller2@authentilock.demo", "Metro Electronics Mart", UserRole.SELLER, "+91-9000000013"),
        ("seller3@authentilock.demo", "UrbanTech Store", UserRole.SELLER, "+91-9000000023"),
        ("customer1@authentilock.demo", "Aarav Sharma", UserRole.CUSTOMER, "+91-9000000004"),
        ("customer2@authentilock.demo", "Priya Patel", UserRole.CUSTOMER, "+91-9000000005"),
        ("investigator@authentilock.demo", "Vikram Rao", UserRole.FRAUD_INVESTIGATOR, "+91-9000000006"),
    ]
    users = {}
    for email, name, role, phone in accounts:
        u = User.query.filter_by(email=email).first()
        if not u:
            u = User(email=email, full_name=name, role=role, phone=phone, status=AccountStatus.ACTIVE)
            u.set_password(demo_password)
            db.session.add(u)
            db.session.flush()
        users[email] = u

    # 2 Manufacturers
    mfg_specs = [
        ("manufacturer@authentilock.demo", "NovaTech Electronics (Demo)", "MFG-NOVATECH-001", "India"),
        ("manufacturer2@authentilock.demo", "VoltCore Appliances (Demo)", "MFG-VOLTCORE-002", "Germany"),
    ]
    mfgs = []
    for email, cname, rcode, country in mfg_specs:
        u = users[email]
        m = Manufacturer.query.filter_by(user_id=u.id).first()
        if not m:
            m = Manufacturer(
                user_id=u.id, company_name=cname, registration_code=rcode, country=country, is_approved=True
            )
            db.session.add(m)
            db.session.flush()
        mfgs.append(m)

    # 3 Sellers
    seller_specs = [
        ("seller@authentilock.demo", "Apex Retail Hub (Demo)", "SEL-APEX-101", "Bengaluru", 96.0),
        ("seller2@authentilock.demo", "Metro Electronics Mart (Demo)", "SEL-METRO-102", "Mumbai", 92.5),
        ("seller3@authentilock.demo", "UrbanTech Store (Demo)", "SEL-URBAN-103", "Delhi", 88.0),
    ]
    sellers = []
    for email, bname, lnum, city, rep in seller_specs:
        u = users[email]
        s = Seller.query.filter_by(user_id=u.id).first()
        if not s:
            s = Seller(
                user_id=u.id, business_name=bname, license_number=lnum, city=city, is_approved=True, reputation_score=rep
            )
            db.session.add(s)
            db.session.flush()
        sellers.append(s)

    # System settings
    default_settings = [
        ("default_warranty_months", "12", "Default demo warranty duration in months"),
        ("verify_rate_limit_max", "15", "Max verification attempts per window"),
        ("risk_threshold_high", "50", "Score threshold for HIGH risk"),
        ("risk_threshold_critical", "75", "Score threshold for CRITICAL risk"),
    ]
    for key, val, desc in default_settings:
        if not SystemSetting.query.filter_by(key=key).first():
            db.session.add(SystemSetting(key=key, value=val, description=desc))
    db.session.commit()

    # Check if demo products already seeded
    if Product.query.filter_by(serial_number="ATL-DEMO-1001").first():
        print("Demo dataset already seeded (idempotent skip).")
        return

    # 4 Categories
    cats = {}
    for cname, w_mo in [("Smartphones", 12), ("Smart TVs", 24), ("Washing Machines", 36), ("Audio & Wearables", 12)]:
        cat, _ = ManufacturerService.create_category(cname, f"Demo {cname}", w_mo, users["manufacturer@authentilock.demo"].id)
        cats[cname] = cat

    # 8 Product Models
    model_specs = [
        (mfgs[0], cats["Smartphones"], "NovaPhone X15 Pro", "NPX15P", 999.0, 12),
        (mfgs[0], cats["Smartphones"], "NovaPhone Air", "NPAIR", 699.0, 12),
        (mfgs[0], cats["Smart TVs"], "NovaVision QLED 55", "NVQ55", 1299.0, 24),
        (mfgs[0], cats["Audio & Wearables"], "NovaBuds Studio", "NBS01", 199.0, 12),
        (mfgs[1], cats["Washing Machines"], "VoltWash Inverter 8kg", "VWI80", 749.0, 36),
        (mfgs[1], cats["Washing Machines"], "VoltDryer Pro 7kg", "VDP70", 649.0, 24),
        (mfgs[1], cats["Smart TVs"], "VoltScreen 4K 65", "VS4K65", 1499.0, 24),
        (mfgs[1], cats["Audio & Wearables"], "VoltSound Bar 300", "VSB300", 349.0, 12),
    ]
    models = []
    for mfg_obj, cat_obj, mname, mcode, msrp, wmo in model_specs:
        m_obj, _ = ManufacturerService.create_model(mfg_obj.id, cat_obj.id, mname, mcode, msrp, wmo)
        models.append(m_obj)

    # Batches
    batches = []
    for idx, m_obj in enumerate(models):
        b_obj, _ = ManufacturerService.create_batch(
            m_obj.manufacturer_id,
            m_obj.id,
            f"BATCH-2026-0{idx+1}",
            date(2026, 1, 10) + timedelta(days=idx * 3),
            "Bengaluru Plant" if m_obj.manufacturer_id == mfgs[0].id else "Munich Plant",
            10,
        )
        batches.append(b_obj)

    # Dedicated demo product ATL-DEMO-1001 (sold to customer1, ready for live activation)
    demo_res, _ = ProductService.register_single_product(
        mfgs[0].id, batches[0].id, "ATL-DEMO-1001", users["manufacturer@authentilock.demo"].id
    )
    demo_secret = demo_res["one_time_secret"]
    ProductService.assign_to_seller(demo_res["product"].id, sellers[0].id, mfgs[0].id)
    SellerService.record_sale(
        sellers[0].id, demo_res["product"].id, "Aarav Sharma", "customer1@authentilock.demo",
        "INV-DEMO-1001", date(2026, 2, 1), 999.0, actor_user_id=users["seller@authentilock.demo"].id
    )

    # Register 34 more products across batches (total 35)
    c1 = users["customer1@authentilock.demo"]
    c2 = users["customer2@authentilock.demo"]
    inv_user = users["investigator@authentilock.demo"]

    extra_products = []
    for i in range(2, 36):
        b = batches[i % len(batches)]
        serial = f"ATL-DEMO-{1000 + i}"
        r, _ = ProductService.register_single_product(b.manufacturer_id, b.id, serial)
        extra_products.append((r["product"], r["one_time_secret"]))

    # Assign 25 products to sellers, sell 18, activate 10
    for idx, (prod, sec) in enumerate(extra_products[:25]):
        sel = sellers[idx % len(sellers)]
        ProductService.assign_to_seller(prod.id, sel.id, prod.manufacturer_id)
        if idx < 18:
            buyer = c1 if idx % 2 == 0 else c2
            SellerService.record_sale(
                sel.id, prod.id, buyer.full_name, buyer.email,
                f"INV-2026-{2000 + idx}", date(2026, 2, 5), 799.0
            )
            if idx < 10:
                VerificationService.verify_and_activate(prod.serial_number, sec, buyer.id)

    # Scenarios: invalid secret, reused secret, stolen alert, transfer, dispute, recovery
    p_reuse, sec_reuse = extra_products[0]
    VerificationService.verify_and_activate(p_reuse.serial_number, "WRONG-CODE-1234", c2.id)
    VerificationService.verify_and_activate(p_reuse.serial_number, sec_reuse, c2.id)

    p_stolen, _ = extra_products[2]
    OwnershipService.report_lost_or_stolen(p_stolen.id, c1.id, "Reported stolen during demo seed")

    p_xfer, _ = extra_products[4]
    t, _ = OwnershipService.initiate_transfer(p_xfer.id, c1.id, c2.email, "Demo pending transfer")
    p_xfer_done, _ = extra_products[6]
    t2, _ = OwnershipService.initiate_transfer(p_xfer_done.id, c1.id, c2.email, "Demo completed transfer")
    if t2:
        OwnershipService.recipient_respond(t2.id, c2.id, True)
        OwnershipService.owner_confirm(t2.id, c1.id, True)

    DisputeService.submit_counterfeit_report(
        c2.id, p_reuse.serial_number, "Duplicate QR / Serial", "Demo counterfeit report scenario"
    )
    d1, _ = DisputeService.create_dispute(c2.id, p_reuse.serial_number, "Demo pending dispute case")
    d2, _ = DisputeService.create_dispute(c1.id, extra_products[1][0].serial_number, "Demo resolved dispute case")
    if d2:
        DisputeService.investigator_decision(
            d2.id, inv_user.id, "APPROVE_CLAIM", "Verified invoice in demo seed.", DisputeStatus.RESOLVED_APPROVED
        )

    RecoveryService.submit_request(
        c1.id, extra_products[12][0].serial_number, "Damaged Packaging Secret", "Scratch-off damaged", "INV-2026-2012"
    )

    # Train synthetic ML model
    metrics = train_and_save_model(seed=42)
    print(f"Synthetic ML Fraud Model trained: accuracy={metrics['accuracy']}")

    # Save local demo secret reference for evaluator
    demo_doc_path = os.path.join(os.path.dirname(__file__), "docs", "demo_secret_local.txt")
    os.makedirs(os.path.dirname(demo_doc_path), exist_ok=True)
    with open(demo_doc_path, "w", encoding="utf-8") as f:
        f.write(f"ATL-DEMO-1001 One-Time Activation Secret: {demo_secret}\n")
    print(f"Seed complete! Demo product ATL-DEMO-1001 secret: {demo_secret}")


if __name__ == "__main__":
    app = create_app(os.environ.get("FLASK_ENV", "development"))
    with app.app_context():
        pwd = app.config.get("DEMO_PASSWORD", "DemoPass@2026")
        if "--reset" in sys.argv:
            if app.config.get("FLASK_ENV") == "production" or os.environ.get("FLASK_ENV") == "production":
                print("ERROR: Destructive --reset is blocked in production mode.")
                sys.exit(1)
            db.drop_all()
            db.create_all()
            print("Database reset complete (development mode).")
        seed_all(pwd)
