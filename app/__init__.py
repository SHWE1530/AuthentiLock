import os
from flask import Flask, render_template, jsonify, request
from flask_login import current_user

from app.config import CONFIG_MAP
from app.extensions import db, login_manager, csrf, migrate
from app.models.user import User
from app.services.notification_service import NotificationService


def create_app(config_name: str = None) -> Flask:
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")
    if config_name not in CONFIG_MAP:
        config_name = "development"

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(CONFIG_MAP[config_name])

    # Ensure persistent directories exist
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["GENERATED_FOLDER"], exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # Register blueprints
    from app.routes.public import public_bp
    from app.routes.auth import auth_bp
    from app.routes.api import api_bp
    from app.routes.admin import admin_bp
    from app.routes.manufacturer import manufacturer_bp
    from app.routes.seller import seller_bp
    from app.routes.customer import customer_bp
    from app.routes.investigator import investigator_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(manufacturer_bp)
    app.register_blueprint(seller_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(investigator_bp)

    @app.context_processor
    def inject_globals():
        unread_notifications = 0
        if current_user.is_authenticated:
            unread_notifications = NotificationService.get_unread_count(current_user.id)
        return {
            "unread_notifications": unread_notifications,
            "demo_mode": app.config.get("DEMO_MODE", False),
        }

    # Custom error pages
    @app.errorhandler(403)
    def forbidden(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Forbidden"}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found"}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error"}), 500
        return render_template("errors/500.html"), 500

    with app.app_context():
        _safe_create_all(app)

    return app


def _safe_create_all(app: Flask) -> None:
    """Safely initialize SQLite tables once across concurrent worker processes."""
    lock_path = os.path.join(app.instance_path, ".db_init.lock")
    try:
        import fcntl
        with open(lock_path, "w") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                db.create_all()
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    except ImportError:
        # Windows fallback (fcntl not available on Windows)
        db.create_all()
