from datetime import datetime, timezone
from app.extensions import db
from app.constants import ReportStatus, DisputeStatus, RecoveryStatus, RiskLevel


def utcnow():
    return datetime.now(timezone.utc)


class VerificationAttempt(db.Model):
    __tablename__ = "verification_attempts"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    serial_submitted = db.Column(db.String(80), nullable=False, index=True)
    outcome = db.Column(db.String(40), nullable=False, index=True)
    channel = db.Column(db.String(32), default="WEB", nullable=False)
    ip_address = db.Column(db.String(64), nullable=True)
    location_hint = db.Column(db.String(120), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    explanation = db.Column(db.Text, nullable=True)
    attempted_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    product = db.relationship("Product", back_populates="verification_attempts")
    user = db.relationship("User", foreign_keys=[user_id])
    fraud_analysis = db.relationship("FraudAnalysis", back_populates="verification_attempt", uselist=False)


class FraudAnalysis(db.Model):
    __tablename__ = "fraud_analyses"

    id = db.Column(db.Integer, primary_key=True)
    verification_attempt_id = db.Column(
        db.Integer, db.ForeignKey("verification_attempts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    risk_score = db.Column(db.Integer, nullable=False, default=0)
    risk_level = db.Column(db.String(24), nullable=False, default=RiskLevel.LOW, index=True)
    triggered_rules = db.Column(db.Text, nullable=True)  # JSON list of triggered rules
    explanation = db.Column(db.Text, nullable=False)
    model_version = db.Column(db.String(64), default="rules-v1.0", nullable=False)
    ml_risk_label = db.Column(db.String(32), nullable=True)
    ml_confidence = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    verification_attempt = db.relationship("VerificationAttempt", back_populates="fraud_analysis")
    product = db.relationship("Product")


class CounterfeitReport(db.Model):
    __tablename__ = "counterfeit_reports"

    id = db.Column(db.Integer, primary_key=True)
    report_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    serial_number = db.Column(db.String(80), nullable=False, index=True)
    reporter_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seller_id = db.Column(
        db.Integer, db.ForeignKey("sellers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category = db.Column(db.String(80), nullable=False)
    description = db.Column(db.Text, nullable=False)
    seller_details = db.Column(db.String(255), nullable=True)
    purchase_date = db.Column(db.Date, nullable=True)
    evidence_file_path = db.Column(db.String(255), nullable=True)
    tamper_details = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(32), default=ReportStatus.SUBMITTED, nullable=False, index=True)
    seller_response = db.Column(db.Text, nullable=True)
    resolution_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    product = db.relationship("Product")
    reporter = db.relationship("User", foreign_keys=[reporter_user_id])
    seller = db.relationship("Seller", foreign_keys=[seller_id])


class Dispute(db.Model):
    __tablename__ = "disputes"

    id = db.Column(db.Integer, primary_key=True)
    case_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claimant_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    existing_owner_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_investigator_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status = db.Column(db.String(32), default=DisputeStatus.OPEN, nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    purchase_date = db.Column(db.Date, nullable=True)
    seller_details = db.Column(db.String(255), nullable=True)
    ai_risk_summary = db.Column(db.Text, nullable=True)
    evidence_checklist_json = db.Column(db.Text, nullable=True)
    resolution_summary = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    resolved_at = db.Column(db.DateTime(timezone=True), nullable=True)

    product = db.relationship("Product")
    claimant = db.relationship("User", foreign_keys=[claimant_user_id])
    existing_owner = db.relationship("User", foreign_keys=[existing_owner_user_id])
    assigned_investigator = db.relationship("User", foreign_keys=[assigned_investigator_id])
    evidence_items = db.relationship(
        "DisputeEvidence", back_populates="dispute", cascade="all, delete-orphan"
    )
    investigations = db.relationship(
        "Investigation", back_populates="dispute", cascade="all, delete-orphan", order_by="Investigation.created_at.desc()"
    )


class DisputeEvidence(db.Model):
    __tablename__ = "dispute_evidence"

    id = db.Column(db.Integer, primary_key=True)
    dispute_id = db.Column(
        db.Integer, db.ForeignKey("disputes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    submitted_by_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    evidence_type = db.Column(db.String(60), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    file_path = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    dispute = db.relationship("Dispute", back_populates="evidence_items")
    submitted_by = db.relationship("User", foreign_keys=[submitted_by_user_id])


class Investigation(db.Model):
    __tablename__ = "investigations"

    id = db.Column(db.Integer, primary_key=True)
    dispute_id = db.Column(
        db.Integer, db.ForeignKey("disputes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigator_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    action_taken = db.Column(db.String(64), nullable=False)
    notes = db.Column(db.Text, nullable=False)
    recommendation = db.Column(db.String(80), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    dispute = db.relationship("Dispute", back_populates="investigations")
    investigator = db.relationship("User", foreign_keys=[investigator_user_id])


class RecoveryRequest(db.Model):
    __tablename__ = "recovery_requests"

    id = db.Column(db.Integer, primary_key=True)
    request_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requester_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_reviewer_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason = db.Column(db.String(120), nullable=False)
    details = db.Column(db.Text, nullable=False)
    invoice_reference = db.Column(db.String(100), nullable=True)
    evidence_file_path = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(32), default=RecoveryStatus.SUBMITTED, nullable=False, index=True)
    reviewer_notes = db.Column(db.Text, nullable=True)
    recovery_action_taken = db.Column(db.String(160), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    product = db.relationship("Product")
    requester = db.relationship("User", foreign_keys=[requester_user_id])
    reviewer = db.relationship("User", foreign_keys=[assigned_reviewer_id])
