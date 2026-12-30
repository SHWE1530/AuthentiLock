from typing import Optional
from app.extensions import db
from app.models.product import (
    ProductCategory,
    ProductModel,
    ProductBatch,
    Product,
    ActivationCredential,
    SellerInventory,
    ProductEvent,
)
from app.utils.security import normalize_serial


class ProductRepository:
    @staticmethod
    def get_by_id(product_id: int) -> Optional[Product]:
        return db.session.get(Product, product_id)

    @staticmethod
    def get_by_serial(serial_number: str) -> Optional[Product]:
        if not serial_number:
            return None
        return Product.query.filter_by(serial_number=normalize_serial(serial_number)).first()

    @staticmethod
    def list_categories():
        return ProductCategory.query.order_by(ProductCategory.name.asc()).all()

    @staticmethod
    def list_models_by_manufacturer(manufacturer_id: int):
        return (
            ProductModel.query.filter_by(manufacturer_id=manufacturer_id)
            .order_by(ProductModel.created_at.desc())
            .all()
        )

    @staticmethod
    def list_batches_by_manufacturer(manufacturer_id: int):
        return (
            ProductBatch.query.filter_by(manufacturer_id=manufacturer_id)
            .order_by(ProductBatch.created_at.desc())
            .all()
        )

    @staticmethod
    def list_products_by_manufacturer(manufacturer_id: int):
        return (
            Product.query.filter_by(manufacturer_id=manufacturer_id)
            .order_by(Product.created_at.desc())
            .all()
        )

    @staticmethod
    def list_seller_inventory(seller_id: int, status: Optional[str] = None, search: Optional[str] = None):
        query = Product.query.filter_by(current_seller_id=seller_id)
        if status:
            query = query.filter_by(status=status)
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(Product.serial_number.ilike(term))
        return query.order_by(Product.updated_at.desc()).all()

    @staticmethod
    def add_event(product_id: int, event_type: str, title: str, description: str = None, actor_user_id: int = None):
        ev = ProductEvent(
            product_id=product_id,
            actor_user_id=actor_user_id,
            event_type=event_type,
            title=title,
            description=description,
        )
        db.session.add(ev)
        return ev
