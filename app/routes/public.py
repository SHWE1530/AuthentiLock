from flask import Blueprint, render_template, request
from app.models.product import Product
from app.models.fraud import VerificationAttempt, FraudAnalysis
from app.models.user import Manufacturer, Seller

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def landing():
    stats = {
        "total_products": Product.query.count(),
        "total_verifications": VerificationAttempt.query.count(),
        "manufacturers": Manufacturer.query.count(),
        "sellers": Seller.query.count(),
        "high_risk_alerts": FraudAnalysis.query.filter(
            FraudAnalysis.risk_level.in_(["HIGH", "CRITICAL"])
        ).count(),
    }
    return render_template("public/landing.html", stats=stats)


@public_bp.route("/about")
def about():
    return render_template("public/about.html")


@public_bp.route("/how-it-works")
def how_it_works():
    return render_template("public/how_it_works.html")


@public_bp.route("/faq")
def faq():
    return render_template("public/faq.html")


@public_bp.route("/lookup", methods=["GET", "POST"])
def serial_lookup():
    serial = (request.values.get("serial") or "").strip().upper()
    product = None
    searched = False
    if serial:
        searched = True
        product = Product.query.filter_by(serial_number=serial).first()
    return render_template(
        "public/lookup.html", serial=serial, product=product, searched=searched
    )


@public_bp.route("/certificate/verify/<certificate_number>")
def verify_certificate(certificate_number: str):
    from app.models.commerce import Certificate
    from app.utils.security import mask_name

    cert = Certificate.query.filter_by(
        certificate_number=certificate_number.strip().upper()
    ).first()
    masked_owner = mask_name(cert.owner.full_name) if cert and cert.owner else None
    return render_template(
        "public/certificate_verify.html",
        cert=cert,
        certificate_number=certificate_number,
        masked_owner=masked_owner,
    )
