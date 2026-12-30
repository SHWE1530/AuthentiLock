from datetime import datetime
from flask import Blueprint, jsonify, request, current_app
from flask_login import login_user, login_required, current_user
from sqlalchemy import text
from app.extensions import db, csrf
from app.constants import UserRole
from app.utils.decorators import role_required
from app.models.product import Product
from app.models.user import Manufacturer, Seller
from app.models.commerce import Certificate
from app.repositories.product_repository import ProductRepository
from app.repositories.ownership_repository import OwnershipRepository
from app.repositories.verification_repository import VerificationRepository
from app.repositories.dispute_repository import DisputeRepository
from app.services.auth_service import AuthService
from app.services.notification_service import NotificationService
from app.services.product_service import ProductService
from app.services.seller_service import SellerService
from app.services.verification_service import VerificationService
from app.services.ownership_service import OwnershipService
from app.services.dispute_service import DisputeService
from app.services.recovery_service import RecoveryService
from app.services.invoice_service import InvoiceService
from app.utils.security import save_uploaded_file

api_bp = Blueprint("api", __name__)


@api_bp.route("/health", methods=["GET"])
@api_bp.route("/api/health", methods=["GET"])
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok", "service": "AuthentiLock", "database": "connected"}), 200
    except Exception as exc:
        return jsonify({"status": "error", "database": str(exc)}), 500


@api_bp.route("/api/auth/login", methods=["POST"])
@csrf.exempt
def api_login():
    data = request.get_json(silent=True) or {}
    user, error = AuthService.authenticate(data.get("email", ""), data.get("password", ""))
    if error:
        return jsonify({"error": error}), 401
    login_user(user)
    return jsonify({
        "message": "Authenticated",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    }), 200


@api_bp.route("/api/auth/register", methods=["POST"])
@csrf.exempt
def api_register():
    data = request.get_json(silent=True) or {}
    user, error = AuthService.register_customer(
        email=data.get("email", ""),
        full_name=data.get("full_name", ""),
        password=data.get("password", ""),
        phone=data.get("phone"),
    )
    if error:
        return jsonify({"error": error}), 400
    login_user(user)
    return jsonify({
        "message": "Registered successfully",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    }), 201


@api_bp.route("/api/products", methods=["GET"])
@login_required
def api_list_products():
    if current_user.role == UserRole.MANUFACTURER:
        mfg = Manufacturer.query.filter_by(user_id=current_user.id).first()
        items = ProductRepository.list_products_by_manufacturer(mfg.id) if mfg else []
    elif current_user.role == UserRole.SELLER:
        seller = Seller.query.filter_by(user_id=current_user.id).first()
        items = ProductRepository.list_seller_inventory(seller.id) if seller else []
    elif current_user.role in (UserRole.SUPER_ADMIN, UserRole.FRAUD_INVESTIGATOR):
        items = Product.query.order_by(Product.created_at.desc()).limit(100).all()
    else:
        return jsonify({"error": "Forbidden"}), 403
    return jsonify({
        "products": [
            {
                "id": p.id,
                "serial_number": p.serial_number,
                "model_id": p.product_model_id,
                "batch_id": p.batch_id,
                "status": p.status,
                "current_seller_id": p.current_seller_id,
            }
            for p in items
        ]
    }), 200


@api_bp.route("/api/products", methods=["POST"])
@csrf.exempt
@role_required(UserRole.MANUFACTURER)
def api_create_product():
    mfg = Manufacturer.query.filter_by(user_id=current_user.id).first()
    if not mfg:
        return jsonify({"error": "Manufacturer profile not found"}), 403
    data = request.get_json(silent=True) or {}
    res, err = ProductService.register_single_product(
        manufacturer_id=mfg.id,
        batch_id=data.get("batch_id"),
        serial_number=data.get("serial_number"),
        actor_user_id=current_user.id,
    )
    if err:
        return jsonify({"error": err}), 400
    p = res["product"]
    return jsonify({
        "product": {"id": p.id, "serial_number": p.serial_number, "status": p.status},
        "one_time_secret": res["one_time_secret"],
    }), 201


@api_bp.route("/api/products/<int:product_id>", methods=["GET"])
@login_required
def api_get_product(product_id: int):
    p = ProductRepository.get_by_id(product_id)
    if not p:
        return jsonify({"error": "Product not found"}), 404
    return jsonify({
        "id": p.id,
        "serial_number": p.serial_number,
        "model": p.product_model.model_name,
        "manufacturer": p.manufacturer.company_name,
        "status": p.status,
    }), 200


@api_bp.route("/api/products/<int:product_id>/assign", methods=["POST"])
@csrf.exempt
@role_required(UserRole.MANUFACTURER)
def api_assign_product(product_id: int):
    mfg = Manufacturer.query.filter_by(user_id=current_user.id).first()
    data = request.get_json(silent=True) or {}
    assign, err = ProductService.assign_to_seller(
        product_id=product_id,
        seller_id=data.get("seller_id"),
        manufacturer_id=mfg.id if mfg else 0,
        actor_user_id=current_user.id,
        notes=data.get("notes", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"message": "Assigned", "assignment_id": assign.id}), 200


@api_bp.route("/api/sales", methods=["POST"])
@csrf.exempt
@role_required(UserRole.SELLER)
def api_record_sale():
    seller = Seller.query.filter_by(user_id=current_user.id).first()
    data = request.get_json(silent=True) or {}
    try:
        sale_date = datetime.strptime(data.get("sale_date", ""), "%Y-%m-%d").date()
    except Exception:
        sale_date = datetime.utcnow().date()
    sale, err = SellerService.record_sale(
        seller_id=seller.id if seller else 0,
        product_id=data.get("product_id"),
        customer_name=data.get("customer_name", ""),
        customer_email=data.get("customer_email"),
        invoice_number=data.get("invoice_number", ""),
        sale_date=sale_date,
        amount=float(data.get("amount", 0)),
        currency=data.get("currency", "USD"),
        actor_user_id=current_user.id,
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"sale_id": sale.id, "invoice_number": sale.invoice_number}), 201


@api_bp.route("/api/verify", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_verify():
    data = request.get_json(silent=True) or {}
    res = VerificationService.verify_and_activate(
        serial_number=data.get("serial_number", ""),
        plain_secret=data.get("activation_secret", ""),
        user_id=current_user.id,
        ip_address=request.remote_addr,
        location_hint=data.get("location_hint"),
        channel="API",
    )
    fraud = res.get("fraud")
    status_code = 200 if res.get("success") else (429 if res.get("rate_limited") else 400)
    return jsonify({
        "success": res.get("success", False),
        "outcome": res.get("outcome"),
        "message": res.get("message"),
        "risk_score": fraud.risk_score if fraud else None,
        "risk_level": fraud.risk_level if fraud else None,
        "explanation": fraud.explanation if fraud else None,
    }), status_code


@api_bp.route("/api/verification/history", methods=["GET"])
@login_required
def api_verification_history():
    items = VerificationRepository.list_for_user(current_user.id, limit=30)
    return jsonify({
        "attempts": [
            {
                "id": a.id,
                "serial_submitted": a.serial_submitted,
                "outcome": a.outcome,
                "attempted_at": a.attempted_at.isoformat(),
                "risk_score": a.fraud_analysis.risk_score if a.fraud_analysis else None,
            }
            for a in items
        ]
    }), 200


@api_bp.route("/api/ownership/my-products", methods=["GET"])
@role_required(UserRole.CUSTOMER)
def api_my_products():
    owns = OwnershipRepository.list_active_by_user(current_user.id)
    return jsonify({
        "products": [
            {
                "product_id": o.product_id,
                "serial_number": o.product.serial_number,
                "model": o.product.product_model.model_name,
                "status": o.product.status,
                "acquired_at": o.acquired_at.isoformat(),
            }
            for o in owns
        ]
    }), 200


@api_bp.route("/api/ownership/transfer", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_transfer_initiate():
    data = request.get_json(silent=True) or {}
    t, err = OwnershipService.initiate_transfer(
        product_id=data.get("product_id"),
        from_user_id=current_user.id,
        recipient_email=data.get("recipient_email", ""),
        notes=data.get("notes", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"transfer_id": t.id, "status": t.status}), 201


@api_bp.route("/api/ownership/transfer/<int:transfer_id>/accept", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_transfer_accept(transfer_id: int):
    t, err = OwnershipService.recipient_respond(transfer_id, current_user.id, accept=True)
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"transfer_id": t.id, "status": t.status}), 200


@api_bp.route("/api/ownership/transfer/<int:transfer_id>/reject", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_transfer_reject(transfer_id: int):
    t, err = OwnershipService.recipient_respond(transfer_id, current_user.id, accept=False)
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"transfer_id": t.id, "status": t.status}), 200


@api_bp.route("/api/invoices/upload", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_invoice_upload():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400
    f = request.files["file"]
    path, err = save_uploaded_file(
        f, current_app.config["UPLOAD_FOLDER"], "invoices", current_app.config["ALLOWED_EXTENSIONS"]
    )
    if err:
        return jsonify({"error": err}), 400
    inv, err = InvoiceService.process_upload(
        user_id=current_user.id,
        file_path=path,
        original_filename=f.filename,
        manual_serial=request.form.get("serial_number", ""),
        manual_invoice_number=request.form.get("invoice_number", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"invoice_id": inv.id, "match_status": inv.match_status, "ocr_method": inv.ocr_method}), 201


@api_bp.route("/api/reports/counterfeit", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_report_counterfeit():
    data = request.get_json(silent=True) or {}
    rpt, err = DisputeService.submit_counterfeit_report(
        reporter_user_id=current_user.id,
        serial_number=data.get("serial_number", ""),
        category=data.get("category", "Suspected Counterfeit"),
        description=data.get("description", ""),
        seller_details=data.get("seller_details", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"report_code": rpt.report_code, "status": rpt.status}), 201


@api_bp.route("/api/disputes", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_create_dispute():
    data = request.get_json(silent=True) or {}
    d, err = DisputeService.create_dispute(
        claimant_user_id=current_user.id,
        serial_number=data.get("serial_number", ""),
        description=data.get("description", ""),
        seller_details=data.get("seller_details", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"dispute_id": d.id, "case_number": d.case_number, "status": d.status}), 201


@api_bp.route("/api/disputes/<int:dispute_id>", methods=["GET"])
@login_required
def api_get_dispute(dispute_id: int):
    d = DisputeRepository.get_by_id(dispute_id)
    if not d:
        return jsonify({"error": "Not found"}), 404
    if current_user.role == UserRole.CUSTOMER and d.claimant_user_id != current_user.id and d.existing_owner_user_id != current_user.id:
        return jsonify({"error": "Forbidden"}), 403
    return jsonify({
        "id": d.id,
        "case_number": d.case_number,
        "status": d.status,
        "description": d.description,
        "ai_risk_summary": d.ai_risk_summary,
    }), 200


@api_bp.route("/api/disputes/<int:dispute_id>/evidence", methods=["POST"])
@csrf.exempt
@login_required
def api_dispute_evidence(dispute_id: int):
    data = request.get_json(silent=True) or {}
    ev, err = DisputeService.add_evidence(
        dispute_id=dispute_id,
        user_id=current_user.id,
        evidence_type=data.get("evidence_type", "NOTE"),
        description=data.get("description", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"evidence_id": ev.id}), 201


@api_bp.route("/api/recovery", methods=["POST"])
@csrf.exempt
@role_required(UserRole.CUSTOMER)
def api_recovery():
    data = request.get_json(silent=True) or {}
    req, err = RecoveryService.submit_request(
        requester_user_id=current_user.id,
        serial_number=data.get("serial_number", ""),
        reason=data.get("reason", "Damaged Packaging Secret"),
        details=data.get("details", ""),
        invoice_reference=data.get("invoice_reference", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"request_code": req.request_code, "status": req.status}), 201


@api_bp.route("/api/notifications", methods=["GET"])
@login_required
def api_notifications():
    notifs = NotificationService.list_for_user(current_user.id, limit=15)
    unread = NotificationService.get_unread_count(current_user.id)
    return jsonify({
        "unread_count": unread,
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "link_url": n.link_url,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifs
        ],
    }), 200


@api_bp.route("/api/notifications/<int:notif_id>/read", methods=["POST"])
@csrf.exempt
@login_required
def api_mark_notification_read(notif_id: int):
    ok = NotificationService.mark_as_read(notif_id, current_user.id)
    if not ok:
        return jsonify({"error": "Notification not found"}), 404
    return jsonify({"message": "Marked as read", "unread_count": NotificationService.get_unread_count(current_user.id)}), 200


@api_bp.route("/api/admin/analytics", methods=["GET"])
@role_required(UserRole.SUPER_ADMIN)
def api_admin_analytics():
    from app.routes.admin import _build_analytics
    return jsonify(_build_analytics()), 200


@api_bp.route("/api/investigator/cases", methods=["GET"])
@role_required(UserRole.FRAUD_INVESTIGATOR, UserRole.SUPER_ADMIN)
def api_investigator_cases():
    cases = DisputeRepository.list_by_investigator(current_user.id)
    return jsonify({
        "cases": [{"id": c.id, "case_number": c.case_number, "status": c.status} for c in cases]
    }), 200


@api_bp.route("/api/investigator/cases/<int:dispute_id>/decision", methods=["POST"])
@csrf.exempt
@role_required(UserRole.FRAUD_INVESTIGATOR, UserRole.SUPER_ADMIN)
def api_investigator_decision(dispute_id: int):
    data = request.get_json(silent=True) or {}
    d, err = DisputeService.investigator_decision(
        dispute_id=dispute_id,
        investigator_user_id=current_user.id,
        action_taken=data.get("action_taken", "INVESTIGATION_NOTE"),
        notes=data.get("notes", ""),
        new_status=data.get("new_status", "UNDER_REVIEW"),
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"case_number": d.case_number, "status": d.status}), 200


@api_bp.route("/api/certificates/<int:cert_id>", methods=["GET"])
@login_required
def api_certificate(cert_id: int):
    cert = db.session.get(Certificate, cert_id)
    if not cert:
        return jsonify({"error": "Certificate not found"}), 404
    if current_user.role == UserRole.CUSTOMER and cert.owner_user_id != current_user.id:
        return jsonify({"error": "Forbidden"}), 403
    return jsonify({
        "certificate_number": cert.certificate_number,
        "product_serial": cert.product.serial_number,
        "status": cert.status,
        "issued_at": cert.issued_at.isoformat(),
    }), 200


@api_bp.route("/api/ai/predict", methods=["POST"])
@csrf.exempt
@login_required
def api_ai_predict():
    from app.ai.fraud_model import predict_fraud_risk, get_model_metrics
    data = request.get_json(silent=True) or {}
    pred = predict_fraud_risk(data)
    return jsonify({
        "prediction": pred,
        "fallback_mode": pred is None,
        "metrics": get_model_metrics(),
    }), 200
