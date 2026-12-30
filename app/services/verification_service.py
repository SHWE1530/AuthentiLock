import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from flask import current_app
from sqlalchemy import update
from app.extensions import db
from app.constants import ProductStatus, VerificationOutcome, CertificateStatus
from app.models.product import ActivationCredential
from app.models.commerce import Ownership, Warranty, Certificate
from app.models.fraud import VerificationAttempt
from app.repositories.product_repository import ProductRepository
from app.repositories.ownership_repository import OwnershipRepository
from app.repositories.verification_repository import VerificationRepository
from app.services.fraud_service import FraudService
from app.services.notification_service import NotificationService
from app.services.audit_service import AuditService
from app.utils.security import normalize_serial, verify_secret
from app.utils.pdf_generator import generate_certificate_pdf


class VerificationService:
    @staticmethod
    def verify_and_activate(
        serial_number: str,
        plain_secret: str,
        user_id: int,
        ip_address: Optional[str] = None,
        location_hint: Optional[str] = None,
        channel: str = "WEB",
    ) -> dict:
        """Verify serial + one-time secret and atomically activate ownership if valid."""
        clean_serial = normalize_serial(serial_number or "")
        if not clean_serial or not plain_secret:
            return {
                "success": False,
                "outcome": VerificationOutcome.INVALID_CREDENTIAL,
                "message": "Both serial number and activation secret are required.",
            }

        # Rate-limit check
        max_attempts = current_app.config.get("VERIFY_RATE_LIMIT_MAX", 15)
        window_min = current_app.config.get("VERIFY_RATE_LIMIT_WINDOW_MIN", 10)
        recent = VerificationRepository.count_recent_attempts_by_user_or_ip(
            user_id=user_id, ip_address=ip_address, minutes=window_min
        )
        if recent >= max_attempts:
            return {
                "success": False,
                "outcome": VerificationOutcome.ADDITIONAL_EVIDENCE_REQUIRED,
                "message": "Too many verification attempts. Please wait a few minutes before retrying.",
                "rate_limited": True,
            }

        product = ProductRepository.get_by_serial(clean_serial)
        if not product:
            attempt = VerificationAttempt(
                product_id=None,
                user_id=user_id,
                serial_submitted=clean_serial,
                outcome=VerificationOutcome.PRODUCT_NOT_FOUND,
                channel=channel,
                ip_address=ip_address,
                location_hint=location_hint,
                explanation="Serial number not found in registered manufacturer records.",
            )
            db.session.add(attempt)
            db.session.flush()
            fraud = FraudService.evaluate_verification(
                product=None,
                serial_submitted=clean_serial,
                wrong_secret=True,
                verification_attempt_id=attempt.id,
            )
            AuditService.log(
                "VERIFICATION_NOT_FOUND", "VerificationAttempt", attempt.id, user_id,
                {"serial": clean_serial},
            )
            db.session.commit()
            return {
                "success": False,
                "outcome": VerificationOutcome.PRODUCT_NOT_FOUND,
                "message": "Suspicious — additional review recommended. Serial not found in registered records.",
                "attempt": attempt,
                "fraud": fraud,
            }

        # Check product status blocks
        if product.status in (ProductStatus.BLOCKED, ProductStatus.REPORTED_STOLEN, ProductStatus.RETIRED):
            outcome = VerificationOutcome.PRODUCT_BLOCKED
            attempt = VerificationAttempt(
                product_id=product.id,
                user_id=user_id,
                serial_submitted=clean_serial,
                outcome=outcome,
                channel=channel,
                ip_address=ip_address,
                location_hint=location_hint,
                explanation=f"Product status is {product.status}.",
            )
            db.session.add(attempt)
            db.session.flush()
            fraud = FraudService.evaluate_verification(
                product=product,
                serial_submitted=clean_serial,
                verification_attempt_id=attempt.id,
            )
            NotificationService.create_notification(
                user_id,
                "Blocked/Stolen Product Alert",
                f"Verification attempted on {clean_serial} which is flagged as {product.status}.",
                category="DANGER",
            )
            AuditService.log(
                "VERIFICATION_BLOCKED", "Product", product.id, user_id,
                {"serial": clean_serial, "status": product.status},
            )
            db.session.commit()
            return {
                "success": False,
                "outcome": outcome,
                "message": f"Suspicious — additional review recommended. Product is flagged ({product.status}).",
                "attempt": attempt,
                "fraud": fraud,
            }

        if product.status == ProductStatus.UNDER_REVIEW:
            attempt = VerificationAttempt(
                product_id=product.id,
                user_id=user_id,
                serial_submitted=clean_serial,
                outcome=VerificationOutcome.UNDER_REVIEW,
                channel=channel,
                ip_address=ip_address,
                location_hint=location_hint,
                explanation="Product is currently under fraud investigation review.",
            )
            db.session.add(attempt)
            db.session.flush()
            fraud = FraudService.evaluate_verification(
                product=product,
                serial_submitted=clean_serial,
                verification_attempt_id=attempt.id,
            )
            db.session.commit()
            return {
                "success": False,
                "outcome": VerificationOutcome.UNDER_REVIEW,
                "message": "Suspicious — additional review recommended. Product is currently under investigation.",
                "attempt": attempt,
                "fraud": fraud,
            }

        cred = product.active_credential
        if not cred or not verify_secret(plain_secret, cred.secret_hash):
            attempt = VerificationAttempt(
                product_id=product.id,
                user_id=user_id,
                serial_submitted=clean_serial,
                outcome=VerificationOutcome.INVALID_CREDENTIAL,
                channel=channel,
                ip_address=ip_address,
                location_hint=location_hint,
                explanation="Submitted activation secret did not match registered hash.",
            )
            db.session.add(attempt)
            db.session.flush()
            fraud = FraudService.evaluate_verification(
                product=product,
                serial_submitted=clean_serial,
                wrong_secret=True,
                verification_attempt_id=attempt.id,
            )
            NotificationService.create_notification(
                user_id,
                "Verification Failed",
                f"Invalid activation secret entered for {clean_serial}.",
                category="WARNING",
            )
            AuditService.log(
                "VERIFICATION_INVALID_SECRET", "Product", product.id, user_id,
                {"serial": clean_serial},
            )
            db.session.commit()
            return {
                "success": False,
                "outcome": VerificationOutcome.INVALID_CREDENTIAL,
                "message": "Suspicious — additional review recommended. Invalid activation secret.",
                "attempt": attempt,
                "fraud": fraud,
            }

        # Check if secret already consumed
        if cred.is_consumed:
            existing_owner = OwnershipRepository.get_active_by_product(product.id)
            attempt = VerificationAttempt(
                product_id=product.id,
                user_id=user_id,
                serial_submitted=clean_serial,
                outcome=VerificationOutcome.SECRET_ALREADY_CONSUMED,
                channel=channel,
                ip_address=ip_address,
                location_hint=location_hint,
                explanation="One-time activation secret was already consumed.",
            )
            db.session.add(attempt)
            db.session.flush()
            fraud = FraudService.evaluate_verification(
                product=product,
                serial_submitted=clean_serial,
                consumed_secret=True,
                ownership_conflict=bool(existing_owner and existing_owner.owner_user_id != user_id),
                verification_attempt_id=attempt.id,
            )
            NotificationService.create_notification(
                user_id,
                "Duplicate Secret Alert",
                f"Secret for {clean_serial} was already consumed. You may raise an ownership dispute if you hold the genuine product.",
                category="DANGER",
            )
            AuditService.log(
                "VERIFICATION_REUSED_SECRET", "Product", product.id, user_id,
                {"serial": clean_serial},
            )
            db.session.commit()
            return {
                "success": False,
                "outcome": VerificationOutcome.SECRET_ALREADY_CONSUMED,
                "message": "Suspicious — additional review recommended. Activation secret has already been used.",
                "attempt": attempt,
                "fraud": fraud,
            }

        # Check active owner conflict before atomic update
        existing_owner = OwnershipRepository.get_active_by_product(product.id)
        if existing_owner:
            attempt = VerificationAttempt(
                product_id=product.id,
                user_id=user_id,
                serial_submitted=clean_serial,
                outcome=VerificationOutcome.OWNERSHIP_CONFLICT,
                channel=channel,
                ip_address=ip_address,
                location_hint=location_hint,
                explanation="Product already has an active registered owner.",
            )
            db.session.add(attempt)
            db.session.flush()
            fraud = FraudService.evaluate_verification(
                product=product,
                serial_submitted=clean_serial,
                ownership_conflict=True,
                verification_attempt_id=attempt.id,
            )
            db.session.commit()
            return {
                "success": False,
                "outcome": VerificationOutcome.OWNERSHIP_CONFLICT,
                "message": "Suspicious — additional review recommended. Product already has an active owner.",
                "attempt": attempt,
                "fraud": fraud,
            }

        # Atomic compare-and-set on ActivationCredential to prevent concurrent double activation
        try:
            now = datetime.now(timezone.utc)
            stmt = (
                update(ActivationCredential)
                .where(ActivationCredential.id == cred.id, ActivationCredential.is_consumed.is_(False))
                .values(is_consumed=True, consumed_at=now, consumed_by_user_id=user_id)
            )
            res = db.session.execute(stmt)
            if res.rowcount != 1:
                db.session.rollback()
                return {
                    "success": False,
                    "outcome": VerificationOutcome.SECRET_ALREADY_CONSUMED,
                    "message": "Activation secret was just consumed by another request.",
                }

            ownership = Ownership(
                product_id=product.id,
                owner_user_id=user_id,
                acquisition_type="INITIAL_ACTIVATION",
                is_active=True,
                acquired_at=now,
            )
            db.session.add(ownership)

            product.status = ProductStatus.ACTIVATED

            months = product.product_model.warranty_months or 12
            start_d = date.today()
            end_d = start_d + timedelta(days=30 * months)
            warranty = Warranty(
                product_id=product.id,
                owner_user_id=user_id,
                start_date=start_d,
                end_date=end_d,
                duration_months=months,
                is_active=True,
            )
            db.session.add(warranty)

            cert_num = f"CERT-{secrets.token_hex(4).upper()}"
            cert = Certificate(
                certificate_number=cert_num,
                product_id=product.id,
                owner_user_id=user_id,
                status=CertificateStatus.ACTIVE,
                issued_at=now,
            )
            db.session.add(cert)
            db.session.flush()

            from app.models.user import User
            owner_user = db.session.get(User, user_id)
            base_url = current_app.config.get("APP_BASE_URL", "http://localhost:5000").rstrip("/")
            cert_pdf = generate_certificate_pdf(
                cert,
                product,
                owner_user,
                warranty,
                current_app.config["GENERATED_FOLDER"],
                f"{base_url}/certificate/verify/{cert_num}",
            )
            cert.pdf_path = cert_pdf

            attempt = VerificationAttempt(
                product_id=product.id,
                user_id=user_id,
                serial_submitted=clean_serial,
                outcome=VerificationOutcome.VERIFIED,
                channel=channel,
                ip_address=ip_address,
                location_hint=location_hint,
                explanation="Verified against registered records. Ownership activated.",
            )
            db.session.add(attempt)
            db.session.flush()

            fraud = FraudService.evaluate_verification(
                product=product,
                serial_submitted=clean_serial,
                verification_attempt_id=attempt.id,
            )

            ProductRepository.add_event(
                product.id,
                "OWNERSHIP_ACTIVATED",
                "Ownership Activated",
                f"Verified & activated by customer. Certificate {cert_num} issued.",
                user_id,
            )
            NotificationService.create_notification(
                user_id,
                "Product Verified & Activated",
                f"{clean_serial} verified against registered records. Warranty active until {end_d}.",
                category="SUCCESS",
            )
            AuditService.log(
                "OWNERSHIP_ACTIVATED",
                "Product",
                product.id,
                user_id,
                {"serial": clean_serial, "certificate": cert_num},
            )
            db.session.commit()
            return {
                "success": True,
                "outcome": VerificationOutcome.VERIFIED,
                "message": "Verified against registered records. Digital ownership and warranty are now active.",
                "product": product,
                "attempt": attempt,
                "fraud": fraud,
                "certificate": cert,
                "warranty": warranty,
            }
        except Exception as exc:
            db.session.rollback()
            return {
                "success": False,
                "outcome": VerificationOutcome.ADDITIONAL_EVIDENCE_REQUIRED,
                "message": f"Activation failed safely: {exc}",
            }
