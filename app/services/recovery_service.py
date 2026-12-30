import secrets
from typing import Optional, Tuple
from app.extensions import db
from app.constants import RecoveryStatus, UserRole
from app.models.fraud import RecoveryRequest
from app.models.product import ActivationCredential
from app.models.user import User
from app.repositories.product_repository import ProductRepository
from app.services.notification_service import NotificationService
from app.services.audit_service import AuditService
from app.utils.security import generate_activation_secret, hash_secret


class RecoveryService:
    @staticmethod
    def submit_request(
        requester_user_id: int,
        serial_number: str,
        reason: str,
        details: str,
        invoice_reference: str = "",
        evidence_file_path: Optional[str] = None,
    ) -> Tuple[Optional[RecoveryRequest], Optional[str]]:
        product = ProductRepository.get_by_serial(serial_number)
        if not product:
            return None, "Product serial not found in registered records."
        if not reason or not details:
            return None, "Reason and details are required."

        reviewer = User.query.filter_by(role=UserRole.FRAUD_INVESTIGATOR).first()
        try:
            code = f"REC-{secrets.token_hex(3).upper()}"
            req = RecoveryRequest(
                request_code=code,
                product_id=product.id,
                requester_user_id=requester_user_id,
                assigned_reviewer_id=reviewer.id if reviewer else None,
                reason=reason.strip(),
                details=details.strip(),
                invoice_reference=invoice_reference.strip() if invoice_reference else None,
                evidence_file_path=evidence_file_path,
                status=RecoveryStatus.SUBMITTED,
            )
            db.session.add(req)
            db.session.flush()

            NotificationService.create_notification(
                requester_user_id,
                "Recovery Request Submitted",
                f"Recovery request {code} for {product.serial_number} submitted for review.",
                category="INFO",
            )
            AuditService.log(
                "RECOVERY_REQUEST_SUBMITTED",
                "RecoveryRequest",
                req.id,
                requester_user_id,
                {"request_code": code, "serial": product.serial_number},
            )
            db.session.commit()
            return req, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to submit recovery request: {exc}"

    @staticmethod
    def review_request(
        request_id: int,
        reviewer_user_id: int,
        approve: bool,
        reviewer_notes: str,
    ) -> Tuple[Optional[dict], Optional[str]]:
        req = db.session.get(RecoveryRequest, int(request_id))
        if not req:
            return None, "Recovery request not found."
        if req.status not in (RecoveryStatus.SUBMITTED, RecoveryStatus.UNDER_REVIEW):
            return None, f"Recovery request already finalized ({req.status})."

        try:
            req.reviewer_notes = reviewer_notes.strip() if reviewer_notes else None
            replacement_secret = None
            if approve:
                # Deactivate prior unconsumed credentials and issue a controlled replacement
                ActivationCredential.query.filter_by(
                    product_id=req.product_id, is_active=True
                ).update({"is_active": False})

                replacement_secret = generate_activation_secret()
                new_cred = ActivationCredential(
                    product_id=req.product_id,
                    secret_hash=hash_secret(replacement_secret),
                    secret_hint=f"****-{replacement_secret[-4:]}",
                    is_consumed=False,
                    is_active=True,
                    is_recovery_replacement=True,
                )
                db.session.add(new_cred)
                req.status = RecoveryStatus.APPROVED
                req.recovery_action_taken = "Issued controlled replacement activation credential."
                NotificationService.create_notification(
                    req.requester_user_id,
                    "Recovery Request Approved",
                    f"Recovery {req.request_code} approved. A controlled replacement credential was issued.",
                    category="SUCCESS",
                )
            else:
                req.status = RecoveryStatus.REJECTED
                req.recovery_action_taken = "Recovery request rejected."
                NotificationService.create_notification(
                    req.requester_user_id,
                    "Recovery Request Rejected",
                    f"Recovery {req.request_code} was rejected: {req.reviewer_notes or 'Insufficient evidence.'}",
                    category="WARNING",
                )

            AuditService.log(
                "RECOVERY_DECISION",
                "RecoveryRequest",
                req.id,
                reviewer_user_id,
                {"request_code": req.request_code, "approved": approve},
            )
            db.session.commit()
            return {"request": req, "replacement_secret": replacement_secret}, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to review recovery request: {exc}"
