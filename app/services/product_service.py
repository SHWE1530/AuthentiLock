import secrets
from typing import List, Tuple, Optional
from flask import current_app
from app.extensions import db
from app.constants import ProductStatus
from app.models.product import Product, ProductBatch, ActivationCredential, SellerInventory
from app.models.user import Seller
from app.repositories.product_repository import ProductRepository
from app.services.audit_service import AuditService
from app.utils.security import generate_activation_secret, hash_secret, normalize_serial
from app.utils.pdf_generator import generate_qr_image


class ProductService:
    @staticmethod
    def register_single_product(
        manufacturer_id: int,
        batch_id: int,
        serial_number: Optional[str] = None,
        actor_user_id: Optional[int] = None,
        output_dir: Optional[str] = None,
    ) -> Tuple[Optional[dict], Optional[str]]:
        """Register a product with a unique serial, hashed one-time secret, and QR code.
        Returns one-time plain secret ONLY in the immediate response for simulated packaging."""
        batch = db.session.get(ProductBatch, int(batch_id))
        if not batch or batch.manufacturer_id != manufacturer_id:
            return None, "Invalid manufacturing batch."

        if serial_number:
            serial = normalize_serial(serial_number)
        else:
            serial = f"ATL-{batch.product_model.model_code[:6]}-{secrets.token_hex(3).upper()}"

        if ProductRepository.get_by_serial(serial):
            return None, f"Serial number '{serial}' already exists."

        plain_secret = generate_activation_secret()
        secret_hash = hash_secret(plain_secret)
        qr_payload = f"/lookup?serial={serial}"

        try:
            product = Product(
                serial_number=serial,
                manufacturer_id=manufacturer_id,
                product_model_id=batch.product_model_id,
                batch_id=batch.id,
                status=ProductStatus.CREATED,
                qr_payload=qr_payload,
            )
            db.session.add(product)
            db.session.flush()

            if output_dir is None:
                output_dir = current_app.config["GENERATED_FOLDER"]
            qr_path = generate_qr_image(qr_payload, output_dir, serial)
            product.qr_code_path = qr_path

            cred = ActivationCredential(
                product_id=product.id,
                secret_hash=secret_hash,
                secret_hint=f"****-{plain_secret[-4:]}",
                is_consumed=False,
                is_active=True,
            )
            db.session.add(cred)

            ProductRepository.add_event(
                product.id,
                "PRODUCT_CREATED",
                "Product Registered",
                f"Registered in batch {batch.batch_code} with sealed one-time secret.",
                actor_user_id,
            )
            AuditService.log(
                "PRODUCT_CREATED",
                "Product",
                product.id,
                actor_user_id,
                {"serial_number": serial, "batch_code": batch.batch_code},
            )
            db.session.commit()
            return {"product": product, "one_time_secret": plain_secret}, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Product registration failed: {exc}"

    @staticmethod
    def register_bulk_products(
        manufacturer_id: int,
        batch_id: int,
        count: int,
        prefix: str = "ATL",
        actor_user_id: Optional[int] = None,
    ) -> Tuple[List[dict], Optional[str]]:
        if count < 1 or count > 50:
            return [], "Bulk count must be between 1 and 50."
        results = []
        clean_prefix = normalize_serial(prefix or "ATL")
        for _ in range(count):
            serial = f"{clean_prefix}-{secrets.token_hex(4).upper()}"
            res, err = ProductService.register_single_product(
                manufacturer_id=manufacturer_id,
                batch_id=batch_id,
                serial_number=serial,
                actor_user_id=actor_user_id,
            )
            if err:
                return results, err
            results.append(res)
        return results, None

    @staticmethod
    def assign_to_seller(
        product_id: int,
        seller_id: int,
        manufacturer_id: int,
        actor_user_id: Optional[int] = None,
        notes: str = "",
    ) -> Tuple[Optional[SellerInventory], Optional[str]]:
        product = ProductRepository.get_by_id(int(product_id))
        if not product or product.manufacturer_id != manufacturer_id:
            return None, "Product not found for your manufacturer account."

        if product.status not in (ProductStatus.CREATED, ProductStatus.ASSIGNED_TO_SELLER):
            return None, f"Product in status '{product.status}' cannot be assigned."

        if product.current_seller_id == int(seller_id):
            return None, "Product is already assigned to this seller."

        seller = db.session.get(Seller, int(seller_id))
        if not seller or not seller.is_approved:
            return None, "Target seller is not found or not approved."

        try:
            # Mark any prior assignment as not current
            SellerInventory.query.filter_by(product_id=product.id, is_current=True).update(
                {"is_current": False}
            )
            assignment = SellerInventory(
                product_id=product.id,
                seller_id=seller.id,
                assigned_by_user_id=actor_user_id,
                is_current=True,
                notes=notes.strip() if notes else None,
            )
            db.session.add(assignment)
            product.current_seller_id = seller.id
            product.status = ProductStatus.ASSIGNED_TO_SELLER

            ProductRepository.add_event(
                product.id,
                "ASSIGNED_TO_SELLER",
                "Assigned to Authorized Seller",
                f"Assigned to {seller.business_name}.",
                actor_user_id,
            )
            AuditService.log(
                "PRODUCT_ASSIGNED",
                "Product",
                product.id,
                actor_user_id,
                {"serial_number": product.serial_number, "seller_id": seller.id},
            )
            db.session.commit()
            return assignment, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Assignment failed: {exc}"
