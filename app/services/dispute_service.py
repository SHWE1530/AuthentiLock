import json
import secrets
from datetime import datetime, timezone
from typing import Optional, Tuple
from app.extensions import db
from app.constants import ReportStatus, DisputeStatus, ProductStatus, UserRole
from app.models.fraud import CounterfeitReport, Dispute, DisputeEvidence, Investigation, FraudAnalysis, VerificationAttempt
from app.models.user import User
from app.repositories.product_repository import ProductRepository
from app.repositories.ownership_repository import OwnershipRepository
from app.repositories.dispute_repository import DisputeRepository
from app.services.notification_service import NotificationService
from app.services.audit_service import AuditService
from app.utils.security import normalize_serial


class DisputeService:
    @staticmethod
    def submit_counterfeit_report(
        reporter_user_id: int,
        serial_number: str,
        category: str,
        description: str,
        seller_details: str = "",
        purchase_date=None,
        tamper_details: str = "",
        evidence_file_path: Optional[str] = None,
    ) -> Tuple[Optional[CounterfeitReport], Optional[str]]:
        clean_serial = normalize_serial(serial_number or "")
        if not clean_serial or not description or not category:
            return None, "Serial number, category, and description are required."

        product = ProductRepository.get_by_serial(clean_serial)
        seller_id = product.current_seller_id if product else None

        try:
            code = f"RPT-{secrets.token_hex(3).upper()}"
            report = CounterfeitReport(
                report_code=code,
                product_id=product.id if product else None,
                serial_number=clean_serial,
                reporter_user_id=reporter_user_id,
                seller_id=seller_id,
                category=category.strip(),
                description=description.strip(),
                seller_details=seller_details.strip() if seller_details else None,
                purchase_date=purchase_date,
                tamper_details=tamper_details.strip() if tamper_details else None,
                evidence_file_path=evidence_file_path,
                status=ReportStatus.SUBMITTED,
            )
            db.session.add(report)
            db.session.flush()

            NotificationService.create_notification(
                reporter_user_id,
                "Counterfeit Report Submitted",
                f"Report {code} for {clean_serial} has been logged for review.",
                category="INFO",
            )
            AuditService.log(
                "COUNTERFEIT_REPORT_SUBMITTED",
                "CounterfeitReport",
                report.id,
                reporter_user_id,
                {"report_code": code, "serial": clean_serial},
            )
            db.session.commit()
            return report, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to submit report: {exc}"

    @staticmethod
    def create_dispute(
        claimant_user_id: int,
        serial_number: str,
        description: str,
        purchase_date=None,
        seller_details: str = "",
        evidence_file_path: Optional[str] = None,
    ) -> Tuple[Optional[Dispute], Optional[str]]:
        product = ProductRepository.get_by_serial(serial_number)
        if not product:
            return None, "Product serial not found in registered records."
        if not description or not description.strip():
            return None, "Dispute description is required."

        active_own = OwnershipRepository.get_active_by_product(product.id)
        existing_owner_id = active_own.owner_user_id if active_own else None
        if existing_owner_id == claimant_user_id:
            return None, "You are already the active registered owner of this product."

        # Build 7-item evidence checklist
        failed_attempts = VerificationAttempt.query.filter(
            VerificationAttempt.product_id == product.id,
            VerificationAttempt.outcome != "VERIFIED",
        ).count()
        checklist = {
            "valid_product_identity": True,
            "valid_activation_history": bool(product.active_credential and product.active_credential.is_consumed),
            "invoice_match": False,
            "seller_sale_record": bool(product.sale),
            "ownership_history": len(product.ownerships) > 0,
            "previous_verification_attempts": len(product.verification_attempts),
            "supporting_evidence_attached": bool(evidence_file_path),
        }

        latest_fraud = (
            FraudAnalysis.query.filter_by(product_id=product.id)
            .order_by(FraudAnalysis.created_at.desc())
            .first()
        )
        ai_summary = (
            f"AI Risk Context (advisory only, not a legal decision): "
            f"Prior failed attempts={failed_attempts}. "
            + (latest_fraud.explanation if latest_fraud else "No prior fraud analysis.")
        )

        # Auto-assign first active investigator if available
        investigator = User.query.filter_by(role=UserRole.FRAUD_INVESTIGATOR).first()

        try:
            case_num = f"CASE-{secrets.token_hex(3).upper()}"
            dispute = Dispute(
                case_number=case_num,
                product_id=product.id,
                claimant_user_id=claimant_user_id,
                existing_owner_user_id=existing_owner_id,
                assigned_investigator_id=investigator.id if investigator else None,
                status=DisputeStatus.ASSIGNED if investigator else DisputeStatus.OPEN,
                description=description.strip(),
                purchase_date=purchase_date,
                seller_details=seller_details.strip() if seller_details else None,
                ai_risk_summary=ai_summary,
                evidence_checklist_json=json.dumps(checklist),
            )
            db.session.add(dispute)
            db.session.flush()

            if evidence_file_path:
                db.session.add(
                    DisputeEvidence(
                        dispute_id=dispute.id,
                        submitted_by_user_id=claimant_user_id,
                        evidence_type="INITIAL_UPLOAD",
                        description="Initial supporting document",
                        file_path=evidence_file_path,
                    )
                )

            NotificationService.create_notification(
                claimant_user_id,
                "Ownership Dispute Created",
                f"Dispute {case_num} created for {product.serial_number}.",
                category="INFO",
            )
            if investigator:
                NotificationService.create_notification(
                    investigator.id,
                    "New Case Assigned",
                    f"Dispute {case_num} ({product.serial_number}) assigned to you.",
                    category="WARNING",
                )
            AuditService.log(
                "DISPUTE_CREATED",
                "Dispute",
                dispute.id,
                claimant_user_id,
                {"case_number": case_num, "serial": product.serial_number},
            )
            db.session.commit()
            return dispute, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to create dispute: {exc}"

    @staticmethod
    def add_evidence(
        dispute_id: int,
        user_id: int,
        evidence_type: str,
        description: str,
        file_path: Optional[str] = None,
    ) -> Tuple[Optional[DisputeEvidence], Optional[str]]:
        dispute = DisputeRepository.get_by_id(int(dispute_id))
        if not dispute:
            return None, "Dispute case not found."
        if user_id not in (
            dispute.claimant_user_id,
            dispute.existing_owner_user_id,
            dispute.assigned_investigator_id,
        ):
            user = db.session.get(User, user_id)
            if not user or user.role not in (UserRole.SUPER_ADMIN, UserRole.FRAUD_INVESTIGATOR):
                return None, "Not authorized to submit evidence for this dispute."

        try:
            ev = DisputeEvidence(
                dispute_id=dispute.id,
                submitted_by_user_id=user_id,
                evidence_type=evidence_type.strip() or "DOCUMENT",
                description=description.strip() if description else None,
                file_path=file_path,
            )
            db.session.add(ev)
            if dispute.status == DisputeStatus.EVIDENCE_REQUESTED:
                dispute.status = DisputeStatus.UNDER_REVIEW
            AuditService.log(
                "DISPUTE_EVIDENCE_ADDED",
                "Dispute",
                dispute.id,
                user_id,
                {"evidence_type": ev.evidence_type},
            )
            db.session.commit()
            return ev, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to attach evidence: {exc}"

    @staticmethod
    def investigator_decision(
        dispute_id: int,
        investigator_user_id: int,
        action_taken: str,
        notes: str,
        new_status: str,
    ) -> Tuple[Optional[Dispute], Optional[str]]:
        dispute = DisputeRepository.get_by_id(int(dispute_id))
        if not dispute:
            return None, "Dispute not found."
        if new_status not in DisputeStatus.ALL:
            return None, "Invalid dispute status."
        if not notes or not notes.strip():
            return None, "Investigation notes are required."

        try:
            inv = Investigation(
                dispute_id=dispute.id,
                investigator_user_id=investigator_user_id,
                action_taken=action_taken.strip(),
                notes=notes.strip(),
                recommendation=new_status,
            )
            db.session.add(inv)

            dispute.status = new_status
            if new_status in (
                DisputeStatus.RESOLVED_APPROVED,
                DisputeStatus.RESOLVED_REJECTED,
                DisputeStatus.CLOSED,
            ):
                dispute.resolution_summary = notes.strip()
                dispute.resolved_at = datetime.now(timezone.utc)

            NotificationService.create_notification(
                dispute.claimant_user_id,
                f"Dispute {dispute.case_number} Updated",
                f"Status updated to {new_status}: {notes.strip()[:120]}",
                category="INFO",
            )
            if dispute.existing_owner_user_id:
                NotificationService.create_notification(
                    dispute.existing_owner_user_id,
                    f"Dispute {dispute.case_number} Updated",
                    f"Status updated to {new_status}.",
                    category="INFO",
                )
            AuditService.log(
                "INVESTIGATION_DECISION",
                "Dispute",
                dispute.id,
                investigator_user_id,
                {"case_number": dispute.case_number, "new_status": new_status},
            )
            db.session.commit()
            return dispute, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to record decision: {exc}"
