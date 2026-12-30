import csv
import io
from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask_login import current_user
from sqlalchemy import func
from app.extensions import db
from app.constants import UserRole, ProductStatus, DisputeStatus, ReportStatus, RecoveryStatus, AccountStatus
from app.utils.decorators import role_required
from app.models.user import User, Seller, Manufacturer, SystemSetting
from app.models.product import Product
from app.models.commerce import Sale, OwnershipTransfer
from app.models.fraud import VerificationAttempt, FraudAnalysis, Dispute, CounterfeitReport, RecoveryRequest
from app.models.system import AuditLog
from app.services.audit_service import AuditService

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _build_analytics():
    product_status_rows = db.session.query(Product.status, func.count(Product.id)).group_by(Product.status).all()
    risk_rows = db.session.query(FraudAnalysis.risk_level, func.count(FraudAnalysis.id)).group_by(FraudAnalysis.risk_level).all()
    outcome_rows = db.session.query(VerificationAttempt.outcome, func.count(VerificationAttempt.id)).group_by(VerificationAttempt.outcome).all()
    report_cat_rows = db.session.query(CounterfeitReport.category, func.count(CounterfeitReport.id)).group_by(CounterfeitReport.category).all()
    dispute_rows = db.session.query(Dispute.status, func.count(Dispute.id)).group_by(Dispute.status).all()

    return {
        "product_status": {k: v for k, v in product_status_rows},
        "risk_distribution": {k: v for k, v in risk_rows},
        "verification_outcomes": {k: v for k, v in outcome_rows},
        "reports_by_category": {k: v for k, v in report_cat_rows},
        "dispute_status": {k: v for k, v in dispute_rows},
    }


@admin_bp.route("/dashboard")
@role_required(UserRole.SUPER_ADMIN)
def dashboard():
    stats = {
        "total_products": Product.query.count(),
        "activated_products": Product.query.filter_by(status=ProductStatus.ACTIVATED).count(),
        "pending_products": Product.query.filter(
            Product.status.in_([ProductStatus.CREATED, ProductStatus.ASSIGNED_TO_SELLER, ProductStatus.SOLD])
        ).count(),
        "total_users": User.query.count(),
        "total_sellers": Seller.query.count(),
        "total_manufacturers": Manufacturer.query.count(),
        "verification_attempts": VerificationAttempt.query.count(),
        "successful_verifications": VerificationAttempt.query.filter_by(outcome="VERIFIED").count(),
        "suspicious_attempts": FraudAnalysis.query.filter(
            FraudAnalysis.risk_level.in_(["HIGH", "CRITICAL"])
        ).count(),
        "open_disputes": Dispute.query.filter(
            Dispute.status.notin_([DisputeStatus.RESOLVED_APPROVED, DisputeStatus.RESOLVED_REJECTED, DisputeStatus.CLOSED])
        ).count(),
        "open_reports": CounterfeitReport.query.filter(
            CounterfeitReport.status.notin_([ReportStatus.CLOSED, ReportStatus.REJECTED])
        ).count(),
        "pending_recovery": RecoveryRequest.query.filter(
            RecoveryRequest.status.in_([RecoveryStatus.SUBMITTED, RecoveryStatus.UNDER_REVIEW])
        ).count(),
    }
    charts = _build_analytics()
    return render_template("admin/dashboard.html", stats=stats, charts=charts)


@admin_bp.route("/users", methods=["GET", "POST"])
@role_required(UserRole.SUPER_ADMIN)
def users():
    if request.method == "POST":
        user_id = request.form.get("user_id")
        new_status = request.form.get("status")
        u = db.session.get(User, int(user_id))
        if u and new_status in AccountStatus.ALL and u.id != current_user.id:
            u.status = new_status
            AuditService.log("ADMIN_USER_STATUS", "User", u.id, current_user.id, {"status": new_status})
            db.session.commit()
            flash(f"Updated {u.email} status to {new_status}.", "success")
        return redirect(url_for("admin.users"))

    user_list = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=user_list, statuses=AccountStatus.ALL)


@admin_bp.route("/partners", methods=["GET", "POST"])
@role_required(UserRole.SUPER_ADMIN)
def partners():
    if request.method == "POST":
        kind = request.form.get("kind")
        pid = int(request.form.get("id"))
        approved = request.form.get("approved") == "1"
        if kind == "manufacturer":
            m = db.session.get(Manufacturer, pid)
            if m:
                m.is_approved = approved
                AuditService.log("ADMIN_MFG_APPROVAL", "Manufacturer", m.id, current_user.id, {"approved": approved})
                db.session.commit()
        elif kind == "seller":
            s = db.session.get(Seller, pid)
            if s:
                s.is_approved = approved
                AuditService.log("ADMIN_SELLER_APPROVAL", "Seller", s.id, current_user.id, {"approved": approved})
                db.session.commit()
        flash("Partner approval status updated.", "success")
        return redirect(url_for("admin.partners"))

    manufacturers = Manufacturer.query.all()
    sellers = Seller.query.all()
    return render_template("admin/partners.html", manufacturers=manufacturers, sellers=sellers)


@admin_bp.route("/products")
@role_required(UserRole.SUPER_ADMIN)
def products():
    all_products = Product.query.order_by(Product.created_at.desc()).limit(100).all()
    transfers = OwnershipTransfer.query.order_by(OwnershipTransfer.initiated_at.desc()).limit(40).all()
    return render_template("admin/products.html", products=all_products, transfers=transfers)


@admin_bp.route("/alerts")
@role_required(UserRole.SUPER_ADMIN)
def alerts():
    analyses = FraudAnalysis.query.order_by(FraudAnalysis.created_at.desc()).limit(60).all()
    attempts = VerificationAttempt.query.order_by(VerificationAttempt.attempted_at.desc()).limit(60).all()
    return render_template("admin/alerts.html", analyses=analyses, attempts=attempts)


@admin_bp.route("/cases", methods=["GET", "POST"])
@role_required(UserRole.SUPER_ADMIN)
def cases():
    if request.method == "POST":
        dispute_id = int(request.form.get("dispute_id"))
        inv_id = int(request.form.get("investigator_id"))
        d = db.session.get(Dispute, dispute_id)
        if d:
            d.assigned_investigator_id = inv_id
            d.status = DisputeStatus.ASSIGNED
            AuditService.log("ADMIN_ASSIGN_INVESTIGATOR", "Dispute", d.id, current_user.id, {"investigator_id": inv_id})
            db.session.commit()
            flash(f"Assigned investigator to {d.case_number}.", "success")
        return redirect(url_for("admin.cases"))

    disputes = Dispute.query.order_by(Dispute.created_at.desc()).all()
    investigators = User.query.filter_by(role=UserRole.FRAUD_INVESTIGATOR).all()
    return render_template("admin/cases.html", disputes=disputes, investigators=investigators)


@admin_bp.route("/audit-logs")
@role_required(UserRole.SUPER_ADMIN)
def audit_logs():
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    return render_template("admin/audit_logs.html", logs=logs)


@admin_bp.route("/settings", methods=["GET", "POST"])
@role_required(UserRole.SUPER_ADMIN)
def settings():
    if request.method == "POST":
        for key, val in request.form.items():
            if key == "csrf_token":
                continue
            s = SystemSetting.query.filter_by(key=key).first()
            if s:
                s.value = val.strip()
        AuditService.log("ADMIN_SETTINGS_UPDATED", "SystemSetting", None, current_user.id)
        db.session.commit()
        flash("System settings saved.", "success")
        return redirect(url_for("admin.settings"))

    all_settings = SystemSetting.query.order_by(SystemSetting.key.asc()).all()
    return render_template("admin/settings.html", settings=all_settings)


@admin_bp.route("/export/<report_type>")
@role_required(UserRole.SUPER_ADMIN)
def export_csv(report_type: str):
    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == "products":
        writer.writerow(["ID", "Serial", "Model", "Manufacturer", "Status", "Created At"])
        for p in Product.query.order_by(Product.id.asc()).all():
            writer.writerow([p.id, p.serial_number, p.product_model.model_code, p.manufacturer.company_name, p.status, p.created_at])
        filename = "authentilock_products.csv"
    elif report_type == "fraud":
        writer.writerow(["ID", "Product ID", "Score", "Level", "Model Version", "Explanation", "Created At"])
        for f in FraudAnalysis.query.order_by(FraudAnalysis.id.asc()).all():
            writer.writerow([f.id, f.product_id, f.risk_score, f.risk_level, f.model_version, f.explanation, f.created_at])
        filename = "authentilock_fraud_analyses.csv"
    else:
        writer.writerow(["ID", "Actor ID", "Action", "Entity Type", "Entity ID", "IP", "Created At"])
        for a in AuditLog.query.order_by(AuditLog.id.asc()).all():
            writer.writerow([a.id, a.actor_user_id, a.action, a.entity_type, a.entity_id, a.ip_address, a.created_at])
        filename = "authentilock_audit_logs.csv"

    AuditService.log("ADMIN_CSV_EXPORT", "Report", report_type, current_user.id, commit=True)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
