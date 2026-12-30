from datetime import datetime, timezone
from app.extensions import db
from app.constants import ProductStatus


def utcnow():
    return datetime.now(timezone.utc)


class ProductCategory(db.Model):
    __tablename__ = "product_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    default_warranty_months = db.Column(db.Integer, default=12, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    models = db.relationship("ProductModel", back_populates="category")

    def __repr__(self) -> str:
        return f"<ProductCategory {self.name}>"


class ProductModel(db.Model):
    __tablename__ = "product_models"

    id = db.Column(db.Integer, primary_key=True)
    manufacturer_id = db.Column(
        db.Integer, db.ForeignKey("manufacturers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("product_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    model_name = db.Column(db.String(140), nullable=False)
    model_code = db.Column(db.String(80), unique=True, nullable=False)
    msrp_amount = db.Column(db.Float, nullable=True)
    warranty_months = db.Column(db.Integer, default=12, nullable=False)
    specifications = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    manufacturer = db.relationship("Manufacturer", back_populates="product_models")
    category = db.relationship("ProductCategory", back_populates="models")
    batches = db.relationship("ProductBatch", back_populates="product_model")
    products = db.relationship("Product", back_populates="product_model")

    def __repr__(self) -> str:
        return f"<ProductModel {self.model_code} - {self.model_name}>"


class ProductBatch(db.Model):
    __tablename__ = "product_batches"

    id = db.Column(db.Integer, primary_key=True)
    manufacturer_id = db.Column(
        db.Integer, db.ForeignKey("manufacturers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_model_id = db.Column(
        db.Integer, db.ForeignKey("product_models.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_code = db.Column(db.String(80), unique=True, nullable=False)
    manufactured_date = db.Column(db.Date, nullable=False)
    plant_location = db.Column(db.String(120), nullable=True)
    quantity_planned = db.Column(db.Integer, default=1, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    manufacturer = db.relationship("Manufacturer", back_populates="batches")
    product_model = db.relationship("ProductModel", back_populates="batches")
    products = db.relationship("Product", back_populates="batch")

    def __repr__(self) -> str:
        return f"<ProductBatch {self.batch_code}>"


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    serial_number = db.Column(db.String(80), unique=True, nullable=False, index=True)
    manufacturer_id = db.Column(
        db.Integer, db.ForeignKey("manufacturers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_model_id = db.Column(
        db.Integer, db.ForeignKey("product_models.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id = db.Column(
        db.Integer, db.ForeignKey("product_batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    current_seller_id = db.Column(
        db.Integer, db.ForeignKey("sellers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status = db.Column(db.String(32), nullable=False, default=ProductStatus.CREATED, index=True)
    qr_code_path = db.Column(db.String(255), nullable=True)
    qr_payload = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    manufacturer = db.relationship("Manufacturer", back_populates="products")
    product_model = db.relationship("ProductModel", back_populates="products")
    batch = db.relationship("ProductBatch", back_populates="products")
    current_seller = db.relationship("Seller", foreign_keys=[current_seller_id])

    credentials = db.relationship(
        "ActivationCredential", back_populates="product", order_by="ActivationCredential.id.desc()"
    )
    assignments = db.relationship(
        "SellerInventory", back_populates="product", order_by="SellerInventory.assigned_at.desc()"
    )
    sale = db.relationship("Sale", back_populates="product", uselist=False)
    ownerships = db.relationship(
        "Ownership", back_populates="product", order_by="Ownership.acquired_at.desc()"
    )
    verification_attempts = db.relationship(
        "VerificationAttempt", back_populates="product", order_by="VerificationAttempt.attempted_at.desc()"
    )
    events = db.relationship(
        "ProductEvent", back_populates="product", order_by="ProductEvent.created_at.desc()"
    )
    warranties = db.relationship(
        "Warranty", back_populates="product", order_by="Warranty.start_date.desc()"
    )
    certificates = db.relationship(
        "Certificate", back_populates="product", order_by="Certificate.issued_at.desc()"
    )

    @property
    def active_credential(self):
        return next((c for c in self.credentials if c.is_active), None)

    @property
    def active_ownership(self):
        return next((o for o in self.ownerships if o.is_active), None)

    def __repr__(self) -> str:
        return f"<Product {self.serial_number} ({self.status})>"


class ActivationCredential(db.Model):
    __tablename__ = "activation_credentials"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    secret_hash = db.Column(db.String(256), nullable=False)
    secret_hint = db.Column(db.String(16), nullable=True)  # e.g., last 4 masked chars only
    is_consumed = db.Column(db.Boolean, default=False, nullable=False)
    consumed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    consumed_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_recovery_replacement = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="credentials")
    consumed_by = db.relationship("User", foreign_keys=[consumed_by_user_id])


class SellerInventory(db.Model):
    __tablename__ = "seller_inventories"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seller_id = db.Column(
        db.Integer, db.ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_by_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_current = db.Column(db.Boolean, default=True, nullable=False)
    notes = db.Column(db.String(255), nullable=True)
    assigned_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="assignments")
    seller = db.relationship("Seller", back_populates="inventory_assignments")
    assigned_by = db.relationship("User", foreign_keys=[assigned_by_user_id])


class ProductEvent(db.Model):
    __tablename__ = "product_events"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    event_type = db.Column(db.String(64), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="events")
    actor = db.relationship("User", foreign_keys=[actor_user_id])
