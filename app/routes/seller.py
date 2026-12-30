import os
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file, abort
from flask_login import current_user
from app.constants import UserRole, ProductStatus, ReportStatus
from app.utils.decorators import role_required
from app.models.user import Seller
from app.models.product import Product
from app.models.commerce import Sale
from app.models.fraud import CounterfeitReport
from app.repositories.product_repository import ProductRepository
from app.repositories.sale_repository import SaleRepository
from app.services.seller_service import SellerService

seller_bp = Blueprint("seller", __name__, url_prefix="/seller")


def _get_seller():
    return Seller.query.filter_by(user_id=current_user.id).first()


@seller_bp.route("/dashboard")
@role_required(UserRole.SELLER)
def dashboard():
    seller = _get_seller()
    stats = {
        "total_inventory": 0,
        "sold_products": 0,
        "available_products": 0,
        "total_sales": 0,
        "pending_complaints": 0,
    }
    if seller:
        stats["available_products"] = Product.query.filter_by(
            current_seller_id=seller.id, status=ProductStatus.ASSIGNED_TO_SELLER
        ).count()
        stats["total_sales"] = Sale.query.filter_by(seller_id=seller.id).count()
        stats["sold_products"] = stats["total_sales"]
        stats["total_inventory"] = stats["available_products"] + stats["sold_products"]
        stats["pending_complaints"] = CounterfeitReport.query.filter(
            CounterfeitReport.seller_id == seller.id,
            CounterfeitReport.status.in_([ReportStatus.SUBMITTED, ReportStatus.UNDER_REVIEW]),
        ).count()
    return render_template("seller/dashboard.html", seller=seller, stats=stats)


@seller_bp.route("/inventory")
@role_required(UserRole.SELLER)
def inventory():
    seller = _get_seller()
    if not seller:
        abort(403)
    status_filter = request.args.get("status") or None
    search = request.args.get("search") or None
    items = ProductRepository.list_seller_inventory(seller.id, status=status_filter, search=search)
    return render_template(
        "seller/inventory.html",
        seller=seller,
        items=items,
        status_filter=status_filter or "",
        search=search or "",
    )


@seller_bp.route("/sell", methods=["GET", "POST"])
@role_required(UserRole.SELLER)
def record_sale():
    seller = _get_seller()
    if not seller:
        abort(403)
    if request.method == "POST":
        sale_date_str = request.form.get("sale_date")
        try:
            sale_date = datetime.strptime(sale_date_str, "%Y-%m-%d").date()
        except Exception:
            sale_date = datetime.utcnow().date()

        sale, err = SellerService.record_sale(
            seller_id=seller.id,
            product_id=request.form.get("product_id"),
            customer_name=request.form.get("customer_name", ""),
            customer_email=request.form.get("customer_email") or None,
            invoice_number=request.form.get("invoice_number", ""),
            sale_date=sale_date,
            amount=float(request.form.get("amount") or 0),
            currency=request.form.get("currency", "USD"),
            actor_user_id=current_user.id,
        )
        if err:
            flash(err, "danger")
        else:
            flash(f"Sale recorded under invoice {sale.invoice_number}.", "success")
            return redirect(url_for("seller.sales_history"))

    unsold = ProductRepository.list_seller_inventory(
        seller.id, status=ProductStatus.ASSIGNED_TO_SELLER
    )
    return render_template("seller/record_sale.html", seller=seller, unsold=unsold)


@seller_bp.route("/sales")
@role_required(UserRole.SELLER)
def sales_history():
    seller = _get_seller()
    if not seller:
        abort(403)
    sales = SaleRepository.list_by_seller(seller.id)
    return render_template("seller/sales_history.html", seller=seller, sales=sales)


@seller_bp.route("/sales/<int:sale_id>/invoice")
@role_required(UserRole.SELLER, UserRole.SUPER_ADMIN, UserRole.FRAUD_INVESTIGATOR)
def download_invoice(sale_id: int):
    sale = SaleRepository.get_by_id(sale_id)
    if not sale:
        abort(404)
    if current_user.role == UserRole.SELLER:
        seller = _get_seller()
        if not seller or sale.seller_id != seller.id:
            abort(403)
    if not sale.invoice_pdf_path or not os.path.exists(sale.invoice_pdf_path):
        abort(404)
    return send_file(sale.invoice_pdf_path, as_attachment=True)


@seller_bp.route("/complaints", methods=["GET", "POST"])
@role_required(UserRole.SELLER)
def complaints():
    seller = _get_seller()
    if not seller:
        abort(403)
    if request.method == "POST":
        _, err = SellerService.respond_to_report(
            report_id=request.form.get("report_id"),
            seller_id=seller.id,
            response_text=request.form.get("response_text", ""),
            actor_user_id=current_user.id,
        )
        flash(err or "Response submitted.", "danger" if err else "success")
        return redirect(url_for("seller.complaints"))

    reports = (
        CounterfeitReport.query.filter_by(seller_id=seller.id)
        .order_by(CounterfeitReport.created_at.desc())
        .all()
    )
    return render_template("seller/complaints.html", seller=seller, reports=reports)
