from datetime import datetime, timezone
from typing import Tuple, Optional
from app.extensions import db
from app.constants import UserRole, AccountStatus
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.audit_service import AuditService


class AuthService:
    @staticmethod
    def authenticate(email: str, password: str) -> Tuple[Optional[User], Optional[str]]:
        """Authenticate user with generic failure messages to prevent account enumeration."""
        if not email or not password:
            return None, "Email and password are required."
        user = UserRepository.get_by_email(email)
        if not user or not user.check_password(password):
            AuditService.log(
                action="LOGIN_FAILED",
                entity_type="User",
                metadata={"email": email.strip().lower()},
                commit=True,
            )
            return None, "Invalid email or password."

        if user.status != AccountStatus.ACTIVE:
            return None, "Account is not active. Please contact an administrator."

        user.last_login_at = datetime.now(timezone.utc)
        AuditService.log(
            action="LOGIN_SUCCESS",
            entity_type="User",
            entity_id=user.id,
            actor_user_id=user.id,
            metadata={"role": user.role},
        )
        db.session.commit()
        return user, None

    @staticmethod
    def register_customer(
        email: str, full_name: str, password: str, phone: Optional[str] = None
    ) -> Tuple[Optional[User], Optional[str]]:
        if not email or not full_name or not password:
            return None, "Full name, email, and password are required."
        if len(password) < 8:
            return None, "Password must be at least 8 characters long."
        existing = UserRepository.get_by_email(email)
        if existing:
            return None, "An account with this email already exists."

        try:
            user = UserRepository.create_user(
                email=email,
                full_name=full_name,
                password=password,
                role=UserRole.CUSTOMER,
                phone=phone,
                status=AccountStatus.ACTIVE,
            )
            AuditService.log(
                action="USER_REGISTERED",
                entity_type="User",
                entity_id=user.id,
                actor_user_id=user.id,
                metadata={"role": UserRole.CUSTOMER},
            )
            db.session.commit()
            return user, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Registration failed: {str(exc)}"

    @staticmethod
    def get_dashboard_endpoint(role: str) -> str:
        mapping = {
            UserRole.SUPER_ADMIN: "admin.dashboard",
            UserRole.MANUFACTURER: "manufacturer.dashboard",
            UserRole.SELLER: "seller.dashboard",
            UserRole.CUSTOMER: "customer.dashboard",
            UserRole.FRAUD_INVESTIGATOR: "investigator.dashboard",
        }
        return mapping.get(role, "public.landing")
