from fastapi import Request
from sqlalchemy.orm import Session

from app.models.core import AuditLog, User


def record_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str = "",
    status: str = "success",
    actor: User | None = None,
    actor_email: str | None = None,
    request: Request | None = None,
    details: dict | None = None,
) -> AuditLog:
    ip = ""
    if request and request.client:
        ip = request.client.host

    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else (actor_email or "anonymous"),
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        ip_address=ip,
        details=details or {},
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
