import secrets
from datetime import datetime, timezone
from typing import Tuple, Optional
from flask import current_app
from app.extensions import db
from app.constants import (
    ProductStatus,
    TransferStatus,
    DisputeStatus,
    CertificateStatus,
    UserRole,
)
from app.models.commerce import Ownership, OwnershipTransfer, Certificate, Warranty
from app.models.fraud import Dispute
from app.repositories.product_repository import ProductRepository
from app.repositories.ownership_repository import OwnershipRepository
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService
from app.services.audit_service import AuditService
from app.utils.pdf_generator import generate_certificate_pdf


class OwnershipService:
    @staticmethod
    def initiate_transfer(
        product_id: int,
        from_user_id: int,
        recipient_email: str,
        notes: str = "",
    ) -> Tuple[Optional[OwnershipTransfer], Optional[str]]:
        product = ProductRepository.get_by_id(int(product_id))
        if not product:
            return None, "Product not found."

        active_own = OwnershipRepository.get_active_by_product(product.id)
        if not active_own or active_own.owner_user_id != from_user_id:
            return None, "Only the current active owner can initiate a transfer."

        if product.status in (ProductStatus.BLOCKED, ProductStatus.REPORTED_STOLEN, ProductStatus.UNDER_REVIEW):
            return None, f"Product cannot be transferred while in status {product.status}."

        open_dispute = Dispute.query.filter(
            Dispute.product_id == product.id,
            Dispute.status.notin_([DisputeStatus.RESOLVED_APPROVED, DisputeStatus.RESOLVED_REJECTED, DisputeStatus.CLOSED]),
        ).first()
        if open_dispute:
            return None, f"Cannot transfer while dispute {open_dispute.case_number} is unresolved."

        existing_pending = OwnershipTransfer.query.filter(
            OwnershipTransfer.product_id == product.id,
            OwnershipTransfer.status.in_([TransferStatus.PENDING_RECIPIENT, TransferStatus.PENDING_OWNER_CONFIRMATION]),
        ).first()
        if existing_pending:
            return None, "An active transfer request already exists for this product."

        recipient = UserRepository.get_by_email(recipient_email)
        if not recipient or recipient.role != UserRole.CUSTOMER:
            return None, "Recipient must be a registered Customer account."
        if recipient.id == from_user_id:
            return None, "You cannot transfer ownership to yourself."

        try:
            transfer = OwnershipTransfer(
                product_id=product.id,
                from_user_id=from_user_id,
                to_user_id=recipient.id,
                status=TransferStatus.PENDING_RECIPIENT,
                notes=notes.strip() if notes else None,
            )
            db.session.add(transfer)
            db.session.flush()
            NotificationService.create_notification(
                recipient.id,
                "Ownership Transfer Request",
                f"You have been offered ownership transfer for {product.serial_number}. Please accept or reject.",
                category="INFO",
            )
            AuditService.log(
                "TRANSFER_INITIATED",
                "OwnershipTransfer",
                transfer.id,
                from_user_id,
                {"product_id": product.id, "to_user_id": recipient.id},
            )
            db.session.commit()
            return transfer, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Transfer initiation failed: {exc}"

    @staticmethod
    def recipient_respond(
        transfer_id: int, recipient_user_id: int, accept: bool
    ) -> Tuple[Optional[OwnershipTransfer], Optional[str]]:
        transfer = OwnershipRepository.get_transfer_by_id(int(transfer_id))
        if not transfer or transfer.to_user_id != recipient_user_id:
            return None, "Transfer request not found."
        if transfer.status != TransferStatus.PENDING_RECIPIENT:
            return None, f"Transfer is not awaiting recipient response ({transfer.status})."

        try:
            transfer.recipient_responded_at = datetime.now(timezone.utc)
            if accept:
                transfer.status = TransferStatus.PENDING_OWNER_CONFIRMATION
                NotificationService.create_notification(
                    transfer.from_user_id,
                    "Transfer Accepted by Recipient",
                    f"Recipient accepted transfer for {transfer.product.serial_number}. Final owner confirmation required.",
                    category="INFO",
                )
            else:
                transfer.status = TransferStatus.REJECTED
                NotificationService.create_notification(
                    transfer.from_user_id,
                    "Transfer Rejected",
                    f"Recipient declined ownership transfer for {transfer.product.serial_number}.",
                    category="WARNING",
                )
            AuditService.log(
                "TRANSFER_RECIPIENT_RESPONSE",
                "OwnershipTransfer",
                transfer.id,
                recipient_user_id,
                {"accepted": accept},
            )
            db.session.commit()
            return transfer, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to respond to transfer: {exc}"

    @staticmethod
    def owner_confirm(
        transfer_id: int, owner_user_id: int, confirm: bool
    ) -> Tuple[Optional[OwnershipTransfer], Optional[str]]:
        transfer = OwnershipRepository.get_transfer_by_id(int(transfer_id))
        if not transfer or transfer.from_user_id != owner_user_id:
            return None, "Transfer request not found."
        if transfer.status != TransferStatus.PENDING_OWNER_CONFIRMATION:
            return None, f"Transfer is not awaiting owner confirmation ({transfer.status})."

        now = datetime.now(timezone.utc)
        try:
            if not confirm:
                transfer.status = TransferStatus.CANCELLED
                NotificationService.create_notification(
                    transfer.to_user_id,
                    "Transfer Cancelled",
                    f"Owner cancelled the transfer for {transfer.product.serial_number}.",
                    category="WARNING",
                )
                db.session.commit()
                return transfer, None

            product = transfer.product
            active_own = OwnershipRepository.get_active_by_product(product.id)
            if not active_own or active_own.owner_user_id != owner_user_id:
                return None, "Active ownership mismatch."

            # 1. Close previous ownership (preserve history)
            active_own.is_active = False
            active_own.ended_at = now
            db.session.flush()

            # 2. Create new active ownership
            new_own = Ownership(
                product_id=product.id,
                owner_user_id=transfer.to_user_id,
                acquisition_type="SECOND_HAND_TRANSFER",
                is_active=True,
                acquired_at=now,
                notes=f"Transferred via request #{transfer.id}",
            )
            db.session.add(new_own)

            # 3. Supersede old certificates
            Certificate.query.filter_by(
                product_id=product.id, status=CertificateStatus.ACTIVE
            ).update({"status": CertificateStatus.SUPERSEDED, "superseded_at": now})

            # 4. Transfer active warranty to new owner
            warranty = OwnershipRepository.get_active_warranty(product.id)
            if warranty:
                warranty.owner_user_id = transfer.to_user_id
                warranty.notes = f"Transferred to new owner on {now.strftime('%Y-%m-%d')}"

            # 5. Issue new certificate
            cert_num = f"CERT-{secrets.token_hex(4).upper()}"
            new_cert = Certificate(
                certificate_number=cert_num,
                product_id=product.id,
                owner_user_id=transfer.to_user_id,
                status=CertificateStatus.ACTIVE,
                issued_at=now,
            )
            db.session.add(new_cert)
            db.session.flush()

            new_owner_user = UserRepository.get_by_id(transfer.to_user_id)
            base_url = current_app.config.get("APP_BASE_URL", "http://localhost:5000").rstrip("/")
            new_cert.pdf_path = generate_certificate_pdf(
                new_cert,
                product,
                new_owner_user,
                warranty,
                current_app.config["GENERATED_FOLDER"],
                f"{base_url}/certificate/verify/{cert_num}",
            )

            transfer.owner_confirmed_at = now
            transfer.completed_at = now
            transfer.status = TransferStatus.COMPLETED

            ProductRepository.add_event(
                product.id,
                "OWNERSHIP_TRANSFERRED",
                "Second-Hand Ownership Transferred",
                f"Ownership transferred to {new_owner_user.full_name}. New certificate {cert_num} issued.",
                owner_user_id,
            )
            NotificationService.create_notification(
                transfer.to_user_id,
                "Ownership Transfer Completed",
                f"You are now the registered owner of {product.serial_number}. Certificate {cert_num} is ready.",
                category="SUCCESS",
            )
            NotificationService.create_notification(
                transfer.from_user_id,
                "Ownership Transfer Completed",
                f"Ownership of {product.serial_number} has been transferred. Your old certificate is superseded.",
                category="INFO",
            )
            AuditService.log(
                "TRANSFER_COMPLETED",
                "OwnershipTransfer",
                transfer.id,
                owner_user_id,
                {"product_id": product.id, "new_owner_id": transfer.to_user_id, "new_cert": cert_num},
            )
            db.session.commit()
            return transfer, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to complete transfer: {exc}"

    @staticmethod
    def report_lost_or_stolen(
        product_id: int, owner_user_id: int, notes: str = ""
    ) -> Tuple[bool, Optional[str]]:
        product = ProductRepository.get_by_id(int(product_id))
        if not product:
            return False, "Product not found."
        active_own = OwnershipRepository.get_active_by_product(product.id)
        if not active_own or active_own.owner_user_id != owner_user_id:
            return False, "Only the active owner can report this product stolen."
        try:
            product.status = ProductStatus.REPORTED_STOLEN
            ProductRepository.add_event(
                product.id,
                "REPORTED_STOLEN",
                "Product Reported Lost / Stolen",
                notes.strip() if notes else "Flagged by registered owner.",
                owner_user_id,
            )
            AuditService.log(
                "PRODUCT_REPORTED_STOLEN",
                "Product",
                product.id,
                owner_user_id,
                {"serial": product.serial_number},
            )
            db.session.commit()
            return True, None
        except Exception as exc:
            db.session.rollback()
            return False, f"Failed to update status: {exc}"
