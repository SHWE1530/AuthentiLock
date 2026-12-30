from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from app.extensions import db
from app.constants import UserRole, AccountStatus


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(32), nullable=False, default=UserRole.CUSTOMER, index=True)
    status = db.Column(db.String(24), nullable=False, default=AccountStatus.ACTIVE)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    manufacturer_profile = db.relationship(
        "Manufacturer", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    seller_profile = db.relationship(
        "Seller", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self) -> bool:
        return self.status == AccountStatus.ACTIVE

    @property
    def role_label(self) -> str:
        return UserRole.LABELS.get(self.role, self.role)

    def __repr__(self) -> str:
        return f"<User {self.id} {self.email} ({self.role})>"


class Manufacturer(db.Model):
    __tablename__ = "manufacturers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    company_name = db.Column(db.String(160), nullable=False)
    registration_code = db.Column(db.String(80), unique=True, nullable=False)
    country = db.Column(db.String(80), nullable=False, default="Global")
    support_email = db.Column(db.String(180), nullable=True)
    website = db.Column(db.String(255), nullable=True)
    is_approved = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="manufacturer_profile")
    product_models = db.relationship("ProductModel", back_populates="manufacturer", cascade="all, delete-orphan")
    batches = db.relationship("ProductBatch", back_populates="manufacturer", cascade="all, delete-orphan")
    products = db.relationship("Product", back_populates="manufacturer")

    def __repr__(self) -> str:
        return f"<Manufacturer {self.company_name}>"


class Seller(db.Model):
    __tablename__ = "sellers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    business_name = db.Column(db.String(160), nullable=False)
    license_number = db.Column(db.String(80), unique=True, nullable=False)
    city = db.Column(db.String(80), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    is_approved = db.Column(db.Boolean, default=True, nullable=False)
    reputation_score = db.Column(db.Float, default=100.0, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="seller_profile")
    inventory_assignments = db.relationship("SellerInventory", back_populates="seller")
    sales = db.relationship("Sale", back_populates="seller")

    def __repr__(self) -> str:
        return f"<Seller {self.business_name}>"


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False, index=True)
    value = db.Column(db.String(255), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
