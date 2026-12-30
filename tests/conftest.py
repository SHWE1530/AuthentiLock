import pytest
from app import create_app
from app.extensions import db
from app.constants import UserRole, AccountStatus
from app.models.user import User, Manufacturer, Seller


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def demo_users(app):
    users = {}
    specs = [
        ("admin", "admin@authentilock.demo", "System Admin", UserRole.SUPER_ADMIN),
        ("manufacturer", "manufacturer@authentilock.demo", "NovaTech Manufacturing", UserRole.MANUFACTURER),
        ("seller", "seller@authentilock.demo", "Apex Retail Hub", UserRole.SELLER),
        ("customer1", "customer1@authentilock.demo", "Aarav Sharma", UserRole.CUSTOMER),
        ("customer2", "customer2@authentilock.demo", "Priya Patel", UserRole.CUSTOMER),
        ("investigator", "investigator@authentilock.demo", "Vikram Rao", UserRole.FRAUD_INVESTIGATOR),
    ]
    for key, email, name, role in specs:
        u = User(email=email, full_name=name, role=role, status=AccountStatus.ACTIVE)
        u.set_password("TestPass@123")
        db.session.add(u)
        db.session.flush()
        users[key] = u

    mfg = Manufacturer(
        user_id=users["manufacturer"].id,
        company_name="NovaTech Electronics (Demo)",
        registration_code="MFG-NOVA-01",
        country="India",
    )
    seller = Seller(
        user_id=users["seller"].id,
        business_name="Apex Retail Hub (Demo)",
        license_number="SEL-APEX-01",
        city="Bengaluru",
    )
    db.session.add_all([mfg, seller])
    db.session.commit()
    return users
