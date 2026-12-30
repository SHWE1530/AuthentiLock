from datetime import datetime, timezone
from sqlalchemy import Index, UniqueConstraint, text
from app.extensions import db
from app.constants import TransferStatus, CertificateStatus, InvoiceMatchStatus


def utcnow():
    return datetime.now(timezone.utc)


class Sale(db.Model):
    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("seller_id", "invoice_number", name="uq_seller_invoice_number"),
    )

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), unique=True, nullable=False, index=True
    )
    seller_id = db.Column(
        db.Integer, db.ForeignKey("sellers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    customer_name_recorded = db.Column(db.String(120), nullable=False)
    customer_email_recorded = db.Column(db.String(180), nullable=True)
    invoice_number = db.Column(db.String(80), nullable=False, index=True)
    sale_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Float, nullable=False)
    currency = db.Column(db.String(10), default="USD", nullable=False)
    invoice_pdf_path = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="sale")
    seller = db.relationship("Seller", back_populates="sales")
    customer = db.relationship("User", foreign_keys=[customer_user_id])


class Invoice(db.Model):
    __tablename__ = "invoices"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    uploaded_by_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_path = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(20), nullable=False)
    extracted_invoice_number = db.Column(db.String(80), nullable=True)
    extracted_serial_number = db.Column(db.String(80), nullable=True)
    extracted_model = db.Column(db.String(140), nullable=True)
    extracted_seller_name = db.Column(db.String(160), nullable=True)
    extracted_purchase_date = db.Column(db.String(40), nullable=True)
    extracted_amount = db.Column(db.Float, nullable=True)
    raw_ocr_text = db.Column(db.Text, nullable=True)
    ocr_method = db.Column(db.String(40), default="manual", nullable=False)
    match_status = db.Column(
        db.String(32), default=InvoiceMatchStatus.INSUFFICIENT_DATA, nullable=False
    )
    comparison_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    product = db.relationship("Product")
    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_user_id])


class Ownership(db.Model):
    __tablename__ = "ownerships"
    __table_args__ = (
        Index(
            "uq_active_owner_per_product",
            "product_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    acquisition_type = db.Column(db.String(40), default="INITIAL_ACTIVATION", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    acquired_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at = db.Column(db.DateTime(timezone=True), nullable=True)
    notes = db.Column(db.String(255), nullable=True)

    product = db.relationship("Product", back_populates="ownerships")
    owner = db.relationship("User", foreign_keys=[owner_user_id])


class OwnershipTransfer(db.Model):
    __tablename__ = "ownership_transfers"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    to_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status = db.Column(
        db.String(40), default=TransferStatus.PENDING_RECIPIENT, nullable=False, index=True
    )
    notes = db.Column(db.String(255), nullable=True)
    initiated_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    recipient_responded_at = db.Column(db.DateTime(timezone=True), nullable=True)
    owner_confirmed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)

    product = db.relationship("Product")
    from_user = db.relationship("User", foreign_keys=[from_user_id])
    to_user = db.relationship("User", foreign_keys=[to_user_id])


class Warranty(db.Model):
    __tablename__ = "warranties"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    duration_months = db.Column(db.Integer, nullable=False)
    policy_name = db.Column(db.String(120), default="Standard Manufacturer Demo Warranty", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    notes = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="warranties")
    owner = db.relationship("User", foreign_keys=[owner_user_id])

    @property
    def is_currently_valid(self) -> bool:
        from datetime import date
        return self.is_active and self.end_date >= date.today()


class Certificate(db.Model):
    __tablename__ = "certificates"

    id = db.Column(db.Integer, primary_key=True)
    certificate_number = db.Column(db.String(80), unique=True, nullable=False, index=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status = db.Column(db.String(24), default=CertificateStatus.ACTIVE, nullable=False)
    pdf_path = db.Column(db.String(255), nullable=True)
    issued_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    superseded_at = db.Column(db.DateTime(timezone=True), nullable=True)

    product = db.relationship("Product", back_populates="certificates")
    owner = db.relationship("User", foreign_keys=[owner_user_id])
