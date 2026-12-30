from typing import Optional
from app.extensions import db
from app.models.system import Notification


class NotificationService:
    @staticmethod
    def create_notification(
        user_id: int,
        title: str,
        message: str,
        category: str = "INFO",
        link_url: Optional[str] = None,
        commit: bool = False,
    ) -> Notification:
        notif = Notification(
            user_id=user_id,
            title=title[:160],
            message=message,
            category=category,
            link_url=link_url,
            is_read=False,
        )
        db.session.add(notif)
        if commit:
            db.session.commit()
        return notif

    @staticmethod
    def get_unread_count(user_id: int) -> int:
        return Notification.query.filter_by(user_id=user_id, is_read=False).count()

    @staticmethod
    def list_for_user(user_id: int, limit: int = 30):
        return (
            Notification.query.filter_by(user_id=user_id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
            .all()
        )

    @staticmethod
    def mark_as_read(notification_id: int, user_id: int) -> bool:
        notif = Notification.query.filter_by(id=notification_id, user_id=user_id).first()
        if not notif:
            return False
        notif.is_read = True
        db.session.commit()
        return True

    @staticmethod
    def mark_all_read(user_id: int) -> int:
        count = Notification.query.filter_by(user_id=user_id, is_read=False).update(
            {"is_read": True}
        )
        db.session.commit()
        return count
