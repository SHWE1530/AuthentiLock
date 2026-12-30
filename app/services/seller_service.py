from datetime import date
from typing import Tuple, Optional
from flask import current_app
from app.extensions import db
from app.constants import ProductStatus, ReportStatus
from app.models.commerce import Sale
from app.models.fraud import CounterfeitReport
from app.models.user import Seller, User
from app.repositories.product_repository import ProductRepository
from app.repositories.sale_repository import SaleRepository
from app.services.audit_service import AuditService
from app.utils.pdf_generator import generate_invoice_pdf


class SellerService:
    @staticmethod
    def record_sale(
        seller_id: int,
        product_id: int,
        customer_name: str,
        customer_email: Optional[str],
        invoice_number: str,
        sale_date: date,
        amount: float,
        currency: str = "USD",
        actor_user_id: Optional[int] = None,
        output_dir: Optional[str] = None,
    ) -> Tuple[Optional[Sale], Optional[str]]:
        product = ProductRepository.get_by_id(int(product_id))
        if not product or product.current_seller_id != seller_id:
            return None, "Product is not in your assigned inventory."

        if product.status != ProductStatus.ASSIGNED_TO_SELLER:
            return None, f"Product cannot be sold (current status: {product.status})."

        if SaleRepository.get_by_product_id(product.id):
            return None, "This product has already been sold."

        clean_inv = (invoice_number or "").strip()
        if not clean_inv:
            return None, "Invoice number is required."

        if SaleRepository.get_by_seller_and_invoice(seller_id, clean_inv):
            return None, f"Invoice number '{clean_inv}' already exists for your store."

        seller = db.session.get(Seller, seller_id)
        linked_user = None
        if customer_email:
            linked_user = User.query.filter_by(email=customer_email.strip().lower()).first()

        try:
            sale = Sale(
                product_id=product.id,
                seller_id=seller_id,
                customer_user_id=linked_user.id if linked_user else None,
                customer_name_recorded=customer_name.strip(),
                customer_email_recorded=customer_email.strip().lower() if customer_email else None,
                invoice_number=clean_inv,
                sale_date=sale_date,
                amount=float(amount),
                currency=currency.strip().upper() or "USD",
            )
            db.session.add(sale)
            db.session.flush()

            if output_dir is None:
                output_dir = current_app.config["GENERATED_FOLDER"]
            pdf_path = generate_invoice_pdf(sale, product, seller, output_dir)
            sale.invoice_pdf_path = pdf_path

            product.status = ProductStatus.SOLD
            ProductRepository.add_event(
                product.id,
                "PRODUCT_SOLD",
                "Product Sold by Authorized Seller",
                f"Sold by {seller.business_name} under invoice {clean_inv}.",
                actor_user_id,
            )
            AuditService.log(
                "SALE_RECORDED",
                "Sale",
                sale.id,
                actor_user_id,
                {"product_id": product.id, "invoice_number": clean_inv, "amount": sale.amount},
            )
            db.session.commit()
            return sale, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to record sale: {exc}"

    @staticmethod
    def respond_to_report(
        report_id: int, seller_id: int, response_text: str, actor_user_id: int
    ) -> Tuple[Optional[CounterfeitReport], Optional[str]]:
        report = db.session.get(CounterfeitReport, int(report_id))
        if not report or report.seller_id != seller_id:
            return None, "Report not found for your seller account."
        if not response_text or not response_text.strip():
            return None, "Response cannot be empty."
        try:
            report.seller_response = response_text.strip()
            if report.status == ReportStatus.SUBMITTED:
                report.status = ReportStatus.UNDER_REVIEW
            AuditService.log(
                "SELLER_REPORT_RESPONSE",
                "CounterfeitReport",
                report.id,
                actor_user_id,
                {"report_code": report.report_code},
            )
            db.session.commit()
            return report, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to submit response: {exc}"
