from functools import wraps
from flask import abort, jsonify, request
from flask_login import current_user, login_required


def role_required(*allowed_roles):
    """Enforce role-based access control on web and API endpoints."""
    def decorator(func):
        @wraps(func)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in allowed_roles:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Forbidden: insufficient role permissions"}), 403
                abort(403)
            return func(*args, **kwargs)
        return wrapper
    return decorator
