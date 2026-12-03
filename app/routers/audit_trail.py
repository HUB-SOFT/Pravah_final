"""Requirement 15 — Audit Trail (administrator only, read-only)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import serializers
from ..database import get_db
from ..deps import require_roles
from ..models import AuditLog, User

router = APIRouter(prefix="/api/audit", tags=["Audit Trail"])

admin_only = require_roles("admin")


@router.get("")
def list_audit(db: Session = Depends(get_db), _: User = Depends(admin_only),
               q: str | None = Query(default=None),
               action: str | None = Query(default=None),
               limit: int = Query(default=200, ge=1, le=1000)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc())).all()
    if action:
        rows = [r for r in rows if r.action == action]
    if q:
        needle = q.lower()
        rows = [r for r in rows
                if needle in r.actor_label.lower() or needle in r.action.lower()
                or needle in r.entity_name.lower()]
    return {"items": [serializers.audit_out(r) for r in rows[:limit]], "total": len(rows)}
