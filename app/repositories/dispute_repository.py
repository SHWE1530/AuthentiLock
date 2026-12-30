from typing import Optional
from app.extensions import db
from app.models.fraud import Dispute, CounterfeitReport, RecoveryRequest


class DisputeRepository:
    @staticmethod
    def get_by_id(dispute_id: int) -> Optional[Dispute]:
        return db.session.get(Dispute, dispute_id)

    @staticmethod
    def list_by_investigator(investigator_id: int):
        return (
            Dispute.query.filter_by(assigned_investigator_id=investigator_id)
            .order_by(Dispute.updated_at.desc())
            .all()
        )

    @staticmethod
    def list_all_disputes():
        return Dispute.query.order_by(Dispute.created_at.desc()).all()

    @staticmethod
    def list_disputes_for_user(user_id: int):
        return (
            Dispute.query.filter(
                (Dispute.claimant_user_id == user_id)
                | (Dispute.existing_owner_user_id == user_id)
            )
            .order_by(Dispute.created_at.desc())
            .all()
        )

    @staticmethod
    def list_reports_for_user(user_id: int):
        return (
            CounterfeitReport.query.filter_by(reporter_user_id=user_id)
            .order_by(CounterfeitReport.created_at.desc())
            .all()
        )

    @staticmethod
    def list_recoveries_for_user(user_id: int):
        return (
            RecoveryRequest.query.filter_by(requester_user_id=user_id)
            .order_by(RecoveryRequest.created_at.desc())
            .all()
        )
