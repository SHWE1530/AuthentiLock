from datetime import datetime, timedelta, timezone
from app.models.fraud import VerificationAttempt, FraudAnalysis


class VerificationRepository:
    @staticmethod
    def count_recent_attempts_by_user_or_ip(user_id: int = None, ip_address: str = None, minutes: int = 10) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        query = VerificationAttempt.query.filter(VerificationAttempt.attempted_at >= cutoff)
        if user_id:
            query = query.filter(VerificationAttempt.user_id == user_id)
        elif ip_address:
            query = query.filter(VerificationAttempt.ip_address == ip_address)
        return query.count()

    @staticmethod
    def count_failed_attempts_for_serial(serial_number: str) -> int:
        return VerificationAttempt.query.filter(
            VerificationAttempt.serial_submitted == serial_number,
            VerificationAttempt.outcome != "VERIFIED",
        ).count()

    @staticmethod
    def list_for_user(user_id: int, limit: int = 50):
        return (
            VerificationAttempt.query.filter_by(user_id=user_id)
            .order_by(VerificationAttempt.attempted_at.desc())
            .limit(limit)
            .all()
        )

    @staticmethod
    def list_recent_alerts(limit: int = 50):
        return (
            FraudAnalysis.query.order_by(FraudAnalysis.created_at.desc())
            .limit(limit)
            .all()
        )
