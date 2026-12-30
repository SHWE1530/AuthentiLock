from typing import Optional
from app.extensions import db
from app.models.commerce import Sale


class SaleRepository:
    @staticmethod
    def get_by_id(sale_id: int) -> Optional[Sale]:
        return db.session.get(Sale, sale_id)

    @staticmethod
    def get_by_product_id(product_id: int) -> Optional[Sale]:
        return Sale.query.filter_by(product_id=product_id).first()

    @staticmethod
    def get_by_seller_and_invoice(seller_id: int, invoice_number: str) -> Optional[Sale]:
        return Sale.query.filter_by(
            seller_id=seller_id, invoice_number=invoice_number.strip()
        ).first()

    @staticmethod
    def list_by_seller(seller_id: int):
        return (
            Sale.query.filter_by(seller_id=seller_id)
            .order_by(Sale.created_at.desc())
            .all()
        )
