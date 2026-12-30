import json
from typing import Optional, Any
from flask import request, has_request_context
from app.extensions import db
from app.models.system import AuditLog


class AuditService:
    @staticmethod
    def log(
        action: str,
        entity_type: str,
        entity_id: Optional[Any] = None,
        actor_user_id: Optional[int] = None,
        metadata: Optional[dict] = None,
        commit: bool = False,
    ) -> AuditLog:
        """Record a non-sensitive audit entry. Never pass passwords or activation secrets."""
        ip_addr = None
        if has_request_context():
            ip_addr = request.remote_addr
        sanitized_meta = None
        if metadata:
            # Defensive filter to ensure secrets never enter audit logs
            safe_dict = {
                k: v
                for k, v in metadata.items()
                if "secret" not in k.lower() and "password" not in k.lower()
            }
            sanitized_meta = json.dumps(safe_dict, default=str)

        entry = AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            metadata_json=sanitized_meta,
            ip_address=ip_addr,
        )
        db.session.add(entry)
        if commit:
            db.session.commit()
        return entry
