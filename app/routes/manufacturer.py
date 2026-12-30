import os
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file, abort
from flask_login import current_user
from app.constants import UserRole, ProductStatus
from app.utils.decorators import role_required
from app.models.user import Manufacturer, Seller
from app.models.product import Product, ProductModel, ProductBatch, SellerInventory
from app.models.fraud import FraudAnalysis
from app.repositories.product_repository import ProductRepository
from app.services.manufacturer_service import ManufacturerService
from app.services.product_service import ProductService

manufacturer_bp = Blueprint("manufacturer", __name__, url_prefix="/manufacturer")


def _get_mfg():
    return Manufacturer.query.filter_by(user_id=current_user.id).first()


@manufacturer_bp.route("/dashboard")
@role_required(UserRole.MANUFACTURER)
def dashboard():
    mfg = _get_mfg()
    stats = {
        "registered_models": 0,
        "total_products": 0,
        "activated_products": 0,
        "assigned_inventory": 0,
        "suspicious_alerts": 0,
    }
    if mfg:
        stats["registered_models"] = ProductModel.query.filter_by(manufacturer_id=mfg.id).count()
        stats["total_products"] = Product.query.filter_by(manufacturer_id=mfg.id).count()
        stats["activated_products"] = Product.query.filter_by(
            manufacturer_id=mfg.id, status=ProductStatus.ACTIVATED
        ).count()
        stats["assigned_inventory"] = Product.query.filter_by(
            manufacturer_id=mfg.id, status=ProductStatus.ASSIGNED_TO_SELLER
        ).count()
        stats["suspicious_alerts"] = (
            FraudAnalysis.query.join(Product, FraudAnalysis.product_id == Product.id)
            .filter(
                Product.manufacturer_id == mfg.id,
                FraudAnalysis.risk_level.in_(["HIGH", "CRITICAL"]),
            )
            .count()
        )
    return render_template("manufacturer/dashboard.html", mfg=mfg, stats=stats)


@manufacturer_bp.route("/models", methods=["GET", "POST"])
@role_required(UserRole.MANUFACTURER)
def models():
    mfg = _get_mfg()
    if not mfg:
        abort(403)
    if request.method == "POST":
        action = request.form.get("action")
        if action == "create_category":
            _, err = ManufacturerService.create_category(
                name=request.form.get("cat_name", ""),
                description=request.form.get("cat_description", ""),
                default_warranty_months=request.form.get("cat_warranty", 12),
                actor_user_id=current_user.id,
            )
            flash(err or "Category created.", "danger" if err else "success")
        else:
            _, err = ManufacturerService.create_model(
                manufacturer_id=mfg.id,
                category_id=request.form.get("category_id"),
                model_name=request.form.get("model_name", ""),
                model_code=request.form.get("model_code", ""),
                msrp_amount=request.form.get("msrp_amount") or None,
                warranty_months=request.form.get("warranty_months", 12),
                specifications=request.form.get("specifications", ""),
                actor_user_id=current_user.id,
            )
            flash(err or "Product model registered.", "danger" if err else "success")
        return redirect(url_for("manufacturer.models"))

    categories = ProductRepository.list_categories()
    model_list = ProductRepository.list_models_by_manufacturer(mfg.id)
    return render_template("manufacturer/models.html", mfg=mfg, categories=categories, models=model_list)


@manufacturer_bp.route("/batches", methods=["GET", "POST"])
@role_required(UserRole.MANUFACTURER)
def batches():
    mfg = _get_mfg()
    if not mfg:
        abort(403)
    if request.method == "POST":
        mfg_date_str = request.form.get("manufactured_date")
        try:
            mfg_date = datetime.strptime(mfg_date_str, "%Y-%m-%d").date()
        except Exception:
            mfg_date = datetime.utcnow().date()
        _, err = ManufacturerService.create_batch(
            manufacturer_id=mfg.id,
            product_model_id=request.form.get("product_model_id"),
            batch_code=request.form.get("batch_code", ""),
            manufactured_date=mfg_date,
            plant_location=request.form.get("plant_location", ""),
            quantity_planned=request.form.get("quantity_planned", 10),
            actor_user_id=current_user.id,
        )
        flash(err or "Manufacturing batch created.", "danger" if err else "success")
        return redirect(url_for("manufacturer.batches"))

    model_list = ProductRepository.list_models_by_manufacturer(mfg.id)
    batch_list = ProductRepository.list_batches_by_manufacturer(mfg.id)
    return render_template("manufacturer/batches.html", mfg=mfg, models=model_list, batches=batch_list)


@manufacturer_bp.route("/products", methods=["GET", "POST"])
@role_required(UserRole.MANUFACTURER)
def products():
    mfg = _get_mfg()
    if not mfg:
        abort(403)
    generated_secrets = []
    if request.method == "POST":
        mode = request.form.get("mode", "single")
        batch_id = request.form.get("batch_id")
        if mode == "bulk":
            count = int(request.form.get("count", 5))
            prefix = request.form.get("prefix", "ATL")
            res_list, err = ProductService.register_bulk_products(
                manufacturer_id=mfg.id,
                batch_id=batch_id,
                count=count,
                prefix=prefix,
                actor_user_id=current_user.id,
            )
            if err:
                flash(err, "danger")
            else:
                generated_secrets = res_list
                flash(f"Registered {len(res_list)} products. Save the one-time secrets below now!", "success")
        else:
            serial_num = request.form.get("serial_number") or None
            res, err = ProductService.register_single_product(
                manufacturer_id=mfg.id,
                batch_id=batch_id,
                serial_number=serial_num,
                actor_user_id=current_user.id,
            )
            if err:
                flash(err, "danger")
            else:
                generated_secrets = [res]
                flash("Product registered. Save the one-time packaging secret below — it will not be shown again!", "success")

    batch_list = ProductRepository.list_batches_by_manufacturer(mfg.id)
    product_list = ProductRepository.list_products_by_manufacturer(mfg.id)
    return render_template(
        "manufacturer/products.html",
        mfg=mfg,
        batches=batch_list,
        products=product_list,
        generated_secrets=generated_secrets,
    )


@manufacturer_bp.route("/products/<int:product_id>/qr")
@role_required(UserRole.MANUFACTURER, UserRole.SUPER_ADMIN, UserRole.CUSTOMER)
def download_qr(product_id: int):
    product = ProductRepository.get_by_id(product_id)
    if not product or not product.qr_code_path or not os.path.exists(product.qr_code_path):
        abort(404)
    return send_file(product.qr_code_path, mimetype="image/png")


@manufacturer_bp.route("/assign", methods=["GET", "POST"])
@role_required(UserRole.MANUFACTURER)
def assign():
    mfg = _get_mfg()
    if not mfg:
        abort(403)
    if request.method == "POST":
        _, err = ProductService.assign_to_seller(
            product_id=request.form.get("product_id"),
            seller_id=request.form.get("seller_id"),
            manufacturer_id=mfg.id,
            actor_user_id=current_user.id,
            notes=request.form.get("notes", ""),
        )
        flash(err or "Product assigned to seller.", "danger" if err else "success")
        return redirect(url_for("manufacturer.assign"))

    assignable = Product.query.filter(
        Product.manufacturer_id == mfg.id,
        Product.status.in_([ProductStatus.CREATED, ProductStatus.ASSIGNED_TO_SELLER]),
    ).order_by(Product.created_at.desc()).all()
    sellers = Seller.query.filter_by(is_approved=True).order_by(Seller.business_name.asc()).all()
    history = (
        SellerInventory.query.join(Product, SellerInventory.product_id == Product.id)
        .filter(Product.manufacturer_id == mfg.id)
        .order_by(SellerInventory.assigned_at.desc())
        .limit(50)
        .all()
    )
    return render_template(
        "manufacturer/assign.html",
        mfg=mfg,
        assignable=assignable,
        sellers=sellers,
        history=history,
    )


@manufacturer_bp.route("/alerts")
@role_required(UserRole.MANUFACTURER)
def alerts():
    mfg = _get_mfg()
    if not mfg:
        abort(403)
    analyses = (
        FraudAnalysis.query.join(Product, FraudAnalysis.product_id == Product.id)
        .filter(Product.manufacturer_id == mfg.id)
        .order_by(FraudAnalysis.created_at.desc())
        .limit(50)
        .all()
    )
    return render_template("manufacturer/alerts.html", mfg=mfg, analyses=analyses)
