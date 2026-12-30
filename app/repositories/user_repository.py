from typing import Optional
from app.extensions import db
from app.models.user import User, Manufacturer, Seller


class UserRepository:
    @staticmethod
    def get_by_id(user_id: int) -> Optional[User]:
        return db.session.get(User, user_id)

    @staticmethod
    def get_by_email(email: str) -> Optional[User]:
        if not email:
            return None
        return User.query.filter_by(email=email.strip().lower()).first()

    @staticmethod
    def list_by_role(role: str):
        return User.query.filter_by(role=role).order_by(User.created_at.desc()).all()

    @staticmethod
    def list_all():
        return User.query.order_by(User.created_at.desc()).all()

    @staticmethod
    def create_user(email: str, full_name: str, password: str, role: str, phone: str = None, status: str = "ACTIVE") -> User:
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            phone=phone.strip() if phone else None,
            role=role,
            status=status,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        return user

    @staticmethod
    def get_manufacturer_by_user_id(user_id: int) -> Optional[Manufacturer]:
        return Manufacturer.query.filter_by(user_id=user_id).first()

    @staticmethod
    def get_seller_by_user_id(user_id: int) -> Optional[Seller]:
        return Seller.query.filter_by(user_id=user_id).first()
