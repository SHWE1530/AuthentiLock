from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from app.services.auth_service import AuthService

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(AuthService.get_dashboard_endpoint(current_user.role)))

    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))
        user, error = AuthService.authenticate(email, password)
        if error:
            flash(error, "danger")
            return render_template("auth/login.html", email=email), 401
        login_user(user, remember=remember)
        next_url = request.args.get("next")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect(url_for(AuthService.get_dashboard_endpoint(user.role)))

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for(AuthService.get_dashboard_endpoint(current_user.role)))

    if request.method == "POST":
        full_name = request.form.get("full_name", "")
        email = request.form.get("email", "")
        phone = request.form.get("phone", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/register.html", full_name=full_name, email=email, phone=phone), 400

        user, error = AuthService.register_customer(
            email=email, full_name=full_name, password=password, phone=phone
        )
        if error:
            flash(error, "danger")
            return render_template("auth/register.html", full_name=full_name, email=email, phone=phone), 400

        login_user(user)
        flash("Account created successfully. Welcome to AuthentiLock!", "success")
        return redirect(url_for("customer.dashboard"))

    return render_template("auth/register.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("public.landing"))
