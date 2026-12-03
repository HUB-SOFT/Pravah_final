"""Audit-trail helper. Every significant action is written here."""
from sqlalchemy.orm import Session

from .models import AuditLog, User
from .util import tmp_code


def record(
    db: Session,
    *,
    actor: User | None,
    action: str,
    entity_name: str = "",
    entity_id: str = "",
    ip_address: str = "",
    actor_label: str | None = None,
) -> AuditLog:
    """Append an entry to the tamper-evident audit log.

    ``actor`` is the authenticated user where one exists; system events pass
    ``actor=None`` and set ``actor_label='System'``.
    """
    entry = AuditLog(
        code=tmp_code(),
        user_id=actor.id if actor else None,
        actor_label=actor_label or (actor.full_name if actor else "System"),
        action=action,
        entity_name=entity_name,
        entity_id=str(entity_id),
        ip_address=ip_address or "—",
    )
    db.add(entry)
    db.flush()
    entry.code = f"L-{entry.id:05d}"
    return entry
