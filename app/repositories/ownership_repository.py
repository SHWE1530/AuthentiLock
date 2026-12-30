from typing import Optional
from app.extensions import db
from app.models.commerce import Ownership, OwnershipTransfer, Warranty, Certificate


class OwnershipRepository:
    @staticmethod
    def get_active_by_product(product_id: int) -> Optional[Ownership]:
        return Ownership.query.filter_by(product_id=product_id, is_active=True).first()

    @staticmethod
    def list_active_by_user(user_id: int):
        return (
            Ownership.query.filter_by(owner_user_id=user_id, is_active=True)
            .order_by(Ownership.acquired_at.desc())
            .all()
        )

    @staticmethod
    def list_history_by_product(product_id: int):
        return (
            Ownership.query.filter_by(product_id=product_id)
            .order_by(Ownership.acquired_at.desc())
            .all()
        )

    @staticmethod
    def get_transfer_by_id(transfer_id: int) -> Optional[OwnershipTransfer]:
        return db.session.get(OwnershipTransfer, transfer_id)

    @staticmethod
    def get_active_warranty(product_id: int) -> Optional[Warranty]:
        return Warranty.query.filter_by(product_id=product_id, is_active=True).first()

    @staticmethod
    def get_active_certificate(product_id: int) -> Optional[Certificate]:
        return Certificate.query.filter_by(product_id=product_id, status="ACTIVE").first()
