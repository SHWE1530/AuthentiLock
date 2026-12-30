import os
from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file, abort
from flask_login import current_user
from app.constants import UserRole, TransferStatus, ReportStatus, CertificateStatus
from app.utils.decorators import role_required
from app.models.commerce import Ownership, Warranty, OwnershipTransfer, Certificate
from app.models.fraud import CounterfeitReport, VerificationAttempt, Dispute
from app.repositories.product_repository import ProductRepository
from app.repositories.ownership_repository import OwnershipRepository
from app.repositories.verification_repository import VerificationRepository
from app.services.verification_service import VerificationService
from app.services.ownership_service import OwnershipService
from app.services.notification_service import NotificationService

customer_bp = Blueprint("customer", __name__, url_prefix="/customer")


@customer_bp.route("/dashboard")
@role_required(UserRole.CUSTOMER)
def dashboard():
    owned_count = Ownership.query.filter_by(owner_user_id=current_user.id, is_active=True).count()
    active_warranties = Warranty.query.filter_by(owner_user_id=current_user.id, is_active=True).count()
    pending_transfers = OwnershipTransfer.query.filter(
        ((OwnershipTransfer.from_user_id == current_user.id) | (OwnershipTransfer.to_user_id == current_user.id)),
        OwnershipTransfer.status.in_([TransferStatus.PENDING_RECIPIENT, TransferStatus.PENDING_OWNER_CONFIRMATION]),
    ).count()
    open_complaints = CounterfeitReport.query.filter(
        CounterfeitReport.reporter_user_id == current_user.id,
        CounterfeitReport.status.notin_([ReportStatus.CLOSED, ReportStatus.REJECTED]),
    ).count()
    recent_attempts = VerificationRepository.list_for_user(current_user.id, limit=5)
    stats = {
        "owned_products": owned_count,
        "active_warranties": active_warranties,
        "pending_transfers": pending_transfers,
        "open_complaints": open_complaints,
    }
    return render_template(
        "customer/dashboard.html", stats=stats, recent_attempts=recent_attempts
    )


@customer_bp.route("/verify", methods=["GET", "POST"])
@role_required(UserRole.CUSTOMER)
def verify_product():
    result = None
    serial_prefill = request.args.get("serial", "")
    if request.method == "POST":
        serial_prefill = request.form.get("serial_number", "")
        secret = request.form.get("activation_secret", "")
        location_hint = request.form.get("location_hint", "")
        result = VerificationService.verify_and_activate(
            serial_number=serial_prefill,
            plain_secret=secret,
            user_id=current_user.id,
            ip_address=request.remote_addr,
            location_hint=location_hint or None,
            channel="WEB",
        )
        if result.get("success"):
            flash(result["message"], "success")
        else:
            flash(result["message"], "danger")

    history = VerificationRepository.list_for_user(current_user.id, limit=10)
    return render_template(
        "customer/verify.html",
        result=result,
        serial_prefill=serial_prefill,
        history=history,
    )


@customer_bp.route("/products")
@role_required(UserRole.CUSTOMER)
def my_products():
    ownerships = OwnershipRepository.list_active_by_user(current_user.id)
    return render_template("customer/my_products.html", ownerships=ownerships)


@customer_bp.route("/passport/<serial_number>")
@role_required(UserRole.CUSTOMER, UserRole.SUPER_ADMIN, UserRole.FRAUD_INVESTIGATOR)
def passport(serial_number: str):
    product = ProductRepository.get_by_serial(serial_number)
    if not product:
        abort(404)

    active_own = OwnershipRepository.get_active_by_product(product.id)
    if current_user.role == UserRole.CUSTOMER:
        # Customer can view full passport if they are current or past owner
        was_owner = Ownership.query.filter_by(
            product_id=product.id, owner_user_id=current_user.id
        ).first()
        if not was_owner:
            abort(403)

    ownership_history = OwnershipRepository.list_history_by_product(product.id)
    warranty = OwnershipRepository.get_active_warranty(product.id)
    cert = OwnershipRepository.get_active_certificate(product.id)
    transfers = OwnershipTransfer.query.filter_by(product_id=product.id).order_by(OwnershipTransfer.initiated_at.desc()).all()
    disputes = Dispute.query.filter_by(product_id=product.id).order_by(Dispute.created_at.desc()).all()
    return render_template(
        "customer/passport.html",
        product=product,
        active_own=active_own,
        ownership_history=ownership_history,
        warranty=warranty,
        cert=cert,
        transfers=transfers,
        disputes=disputes,
    )


@customer_bp.route("/products/<int:product_id>/report-stolen", methods=["POST"])
@role_required(UserRole.CUSTOMER)
def report_stolen(product_id: int):
    ok, err = OwnershipService.report_lost_or_stolen(
        product_id=product_id,
        owner_user_id=current_user.id,
        notes=request.form.get("notes", ""),
    )
    flash(err or "Product flagged as REPORTED_STOLEN.", "danger" if err else "warning")
    return redirect(url_for("customer.my_products"))


@customer_bp.route("/certificates")
@role_required(UserRole.CUSTOMER)
def certificates():
    certs = (
        Certificate.query.filter_by(owner_user_id=current_user.id)
        .order_by(Certificate.issued_at.desc())
        .all()
    )
    return render_template("customer/certificates.html", certs=certs)


@customer_bp.route("/certificates/<int:cert_id>/download")
@role_required(UserRole.CUSTOMER, UserRole.SUPER_ADMIN, UserRole.FRAUD_INVESTIGATOR)
def download_certificate(cert_id: int):
    from app.extensions import db
    cert = db.session.get(Certificate, cert_id)
    if not cert:
        abort(404)
    if current_user.role == UserRole.CUSTOMER and cert.owner_user_id != current_user.id:
        abort(403)
    if not cert.pdf_path or not os.path.exists(cert.pdf_path):
        abort(404)
    return send_file(cert.pdf_path, as_attachment=True)


@customer_bp.route("/warranty")
@role_required(UserRole.CUSTOMER)
def warranty():
    warranties = (
        Warranty.query.filter_by(owner_user_id=current_user.id)
        .order_by(Warranty.start_date.desc())
        .all()
    )
    return render_template("customer/warranty.html", warranties=warranties)


@customer_bp.route("/transfers", methods=["GET", "POST"])
@role_required(UserRole.CUSTOMER)
def transfers():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "initiate":
            _, err = OwnershipService.initiate_transfer(
                product_id=request.form.get("product_id"),
                from_user_id=current_user.id,
                recipient_email=request.form.get("recipient_email", ""),
                notes=request.form.get("notes", ""),
            )
            flash(err or "Transfer request sent to recipient.", "danger" if err else "success")
        elif action in ("recipient_accept", "recipient_reject"):
            _, err = OwnershipService.recipient_respond(
                transfer_id=request.form.get("transfer_id"),
                recipient_user_id=current_user.id,
                accept=(action == "recipient_accept"),
            )
            flash(err or "Transfer response recorded.", "danger" if err else "info")
        elif action in ("owner_confirm", "owner_cancel"):
            _, err = OwnershipService.owner_confirm(
                transfer_id=request.form.get("transfer_id"),
                owner_user_id=current_user.id,
                confirm=(action == "owner_confirm"),
            )
            flash(err or "Transfer status updated.", "danger" if err else "success")
        return redirect(url_for("customer.transfers"))

    owned = OwnershipRepository.list_active_by_user(current_user.id)
    outgoing = OwnershipTransfer.query.filter_by(from_user_id=current_user.id).order_by(OwnershipTransfer.initiated_at.desc()).all()
    incoming = OwnershipTransfer.query.filter_by(to_user_id=current_user.id).order_by(OwnershipTransfer.initiated_at.desc()).all()
    return render_template(
        "customer/transfers.html", owned=owned, outgoing=outgoing, incoming=incoming
    )


@customer_bp.route("/notifications", methods=["GET", "POST"])
@role_required(UserRole.CUSTOMER)
def notifications():
    if request.method == "POST":
        NotificationService.mark_all_read(current_user.id)
        flash("All notifications marked as read.", "info")
        return redirect(url_for("customer.notifications"))
    items = NotificationService.list_for_user(current_user.id, limit=50)
    return render_template("customer/notifications.html", items=items)


@customer_bp.route("/profile")
@role_required(UserRole.CUSTOMER)
def profile():
    return render_template("customer/profile.html")


@customer_bp.route("/reports", methods=["GET", "POST"])
@role_required(UserRole.CUSTOMER)
def counterfeit_reports():
    from datetime import datetime
    from flask import current_app
    from app.repositories.dispute_repository import DisputeRepository
    from app.services.dispute_service import DisputeService
    from app.utils.security import save_uploaded_file

    if request.method == "POST":
        file_path = None
        if "evidence_file" in request.files and request.files["evidence_file"].filename:
            file_path, f_err = save_uploaded_file(
                request.files["evidence_file"],
                current_app.config["UPLOAD_FOLDER"],
                "reports",
                current_app.config["ALLOWED_EXTENSIONS"],
            )
            if f_err:
                flash(f_err, "danger")
                return redirect(url_for("customer.counterfeit_reports"))

        p_date = None
        if request.form.get("purchase_date"):
            try:
                p_date = datetime.strptime(request.form.get("purchase_date"), "%Y-%m-%d").date()
            except Exception:
                p_date = None

        _, err = DisputeService.submit_counterfeit_report(
            reporter_user_id=current_user.id,
            serial_number=request.form.get("serial_number", ""),
            category=request.form.get("category", "Suspected Counterfeit"),
            description=request.form.get("description", ""),
            seller_details=request.form.get("seller_details", ""),
            purchase_date=p_date,
            tamper_details=request.form.get("tamper_details", ""),
            evidence_file_path=file_path,
        )
        flash(err or "Counterfeit report submitted for review.", "danger" if err else "success")
        return redirect(url_for("customer.counterfeit_reports"))

    reports = DisputeRepository.list_reports_for_user(current_user.id)
    return render_template("customer/reports.html", reports=reports)


@customer_bp.route("/disputes", methods=["GET", "POST"])
@role_required(UserRole.CUSTOMER)
def disputes():
    from datetime import datetime
    from flask import current_app
    from app.repositories.dispute_repository import DisputeRepository
    from app.services.dispute_service import DisputeService
    from app.utils.security import save_uploaded_file

    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "add_evidence":
            file_path = None
            if "evidence_file" in request.files and request.files["evidence_file"].filename:
                file_path, f_err = save_uploaded_file(
                    request.files["evidence_file"],
                    current_app.config["UPLOAD_FOLDER"],
                    "disputes",
                    current_app.config["ALLOWED_EXTENSIONS"],
                )
                if f_err:
                    flash(f_err, "danger")
                    return redirect(url_for("customer.disputes"))
            _, err = DisputeService.add_evidence(
                dispute_id=request.form.get("dispute_id"),
                user_id=current_user.id,
                evidence_type=request.form.get("evidence_type", "DOCUMENT"),
                description=request.form.get("description", ""),
                file_path=file_path,
            )
            flash(err or "Evidence attached to dispute.", "danger" if err else "success")
        else:
            file_path = None
            if "evidence_file" in request.files and request.files["evidence_file"].filename:
                file_path, f_err = save_uploaded_file(
                    request.files["evidence_file"],
                    current_app.config["UPLOAD_FOLDER"],
                    "disputes",
                    current_app.config["ALLOWED_EXTENSIONS"],
                )
                if f_err:
                    flash(f_err, "danger")
                    return redirect(url_for("customer.disputes"))
            p_date = None
            if request.form.get("purchase_date"):
                try:
                    p_date = datetime.strptime(request.form.get("purchase_date"), "%Y-%m-%d").date()
                except Exception:
                    p_date = None
            _, err = DisputeService.create_dispute(
                claimant_user_id=current_user.id,
                serial_number=request.form.get("serial_number", ""),
                description=request.form.get("description", ""),
                purchase_date=p_date,
                seller_details=request.form.get("seller_details", ""),
                evidence_file_path=file_path,
            )
            flash(err or "Ownership dispute case created.", "danger" if err else "success")
        return redirect(url_for("customer.disputes"))

    dispute_list = DisputeRepository.list_disputes_for_user(current_user.id)
    return render_template("customer/disputes.html", disputes=dispute_list)


@customer_bp.route("/recovery", methods=["GET", "POST"])
@role_required(UserRole.CUSTOMER)
def recovery():
    from flask import current_app
    from app.repositories.dispute_repository import DisputeRepository
    from app.services.recovery_service import RecoveryService
    from app.utils.security import save_uploaded_file

    if request.method == "POST":
        file_path = None
        if "evidence_file" in request.files and request.files["evidence_file"].filename:
            file_path, f_err = save_uploaded_file(
                request.files["evidence_file"],
                current_app.config["UPLOAD_FOLDER"],
                "recovery",
                current_app.config["ALLOWED_EXTENSIONS"],
            )
            if f_err:
                flash(f_err, "danger")
                return redirect(url_for("customer.recovery"))

        _, err = RecoveryService.submit_request(
            requester_user_id=current_user.id,
            serial_number=request.form.get("serial_number", ""),
            reason=request.form.get("reason", "Damaged Packaging Secret"),
            details=request.form.get("details", ""),
            invoice_reference=request.form.get("invoice_reference", ""),
            evidence_file_path=file_path,
        )
        flash(err or "Recovery request submitted.", "danger" if err else "success")
        return redirect(url_for("customer.recovery"))

    requests_list = DisputeRepository.list_recoveries_for_user(current_user.id)
    return render_template("customer/recovery.html", requests_list=requests_list)


@customer_bp.route("/invoice-upload", methods=["GET", "POST"])
@role_required(UserRole.CUSTOMER)
def invoice_upload():
    from flask import current_app
    from app.models.commerce import Invoice
    from app.services.invoice_service import InvoiceService
    from app.utils.security import save_uploaded_file

    latest_invoice = None
    if request.method == "POST":
        if "invoice_file" not in request.files or not request.files["invoice_file"].filename:
            flash("Please select a PDF, PNG, or JPG invoice file.", "danger")
            return redirect(url_for("customer.invoice_upload"))

        file_storage = request.files["invoice_file"]
        file_path, f_err = save_uploaded_file(
            file_storage,
            current_app.config["UPLOAD_FOLDER"],
            "invoices",
            current_app.config["ALLOWED_EXTENSIONS"],
        )
        if f_err:
            flash(f_err, "danger")
            return redirect(url_for("customer.invoice_upload"))

        amt = request.form.get("manual_amount")
        latest_invoice, err = InvoiceService.process_upload(
            user_id=current_user.id,
            file_path=file_path,
            original_filename=file_storage.filename,
            manual_serial=request.form.get("manual_serial", ""),
            manual_invoice_number=request.form.get("manual_invoice_number", ""),
            manual_model=request.form.get("manual_model", ""),
            manual_seller=request.form.get("manual_seller", ""),
            manual_date=request.form.get("manual_date", ""),
            manual_amount=float(amt) if amt else None,
        )
        if err:
            flash(err, "danger")
        else:
            flash(f"Invoice processed: {latest_invoice.match_status}", "info")

    invoices = (
        Invoice.query.filter_by(uploaded_by_user_id=current_user.id)
        .order_by(Invoice.created_at.desc())
        .all()
    )
    return render_template(
        "customer/invoice_upload.html", latest_invoice=latest_invoice, invoices=invoices
    )
