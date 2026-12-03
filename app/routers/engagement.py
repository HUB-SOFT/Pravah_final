"""Requirement 11 — Engagement Management (unified inbox)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..database import get_db
from ..deps import client_ip, require_roles
from ..models import Engagement, EngagementMessage, User
from ..schemas import EngagementModerate, EngagementReply

router = APIRouter(prefix="/api/engagement", tags=["Engagement"])

EDITORS = require_roles("admin", "manager", "creator")


def _thread(db: Session, engagement_id: int) -> list[EngagementMessage]:
    return db.scalars(
        select(EngagementMessage)
        .where(EngagementMessage.engagement_id == engagement_id)
        .order_by(EngagementMessage.id)
    ).all()


@router.get("")
def list_engagement(db: Session = Depends(get_db), _: User = Depends(EDITORS)):
    rows = db.scalars(select(Engagement).order_by(Engagement.id)).all()
    return {
        "items": [serializers.engagement_out(e, _thread(db, e.id)) for e in rows],
        "total": len(rows),
        "unresolved": sum(1 for e in rows if e.moderation_status == "Unresolved"),
    }


@router.post("/{engagement_id}/reply")
def reply(engagement_id: int, payload: EngagementReply, request: Request,
          db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    engagement = db.get(Engagement, engagement_id)
    if engagement is None:
        raise HTTPException(status_code=404, detail="Message no longer available on platform")
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Reply cannot be empty")

    db.add(EngagementMessage(engagement_id=engagement.id, is_ours=True,
                             body=payload.text, at="just now"))
    engagement.reply_text = payload.text
    engagement.moderation_status = "Resolved"
    audit.record(db, actor=user, action="ENGAGEMENT_REPLIED", entity_name="Engagement_Master",
                 entity_id=engagement.code, ip_address=client_ip(request))
    db.commit()
    return {"engagement": serializers.engagement_out(engagement, _thread(db, engagement.id)),
            "message": f"Reply sent to {engagement.platform}"}


@router.post("/{engagement_id}/moderate")
def moderate(engagement_id: int, payload: EngagementModerate, request: Request,
             db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    engagement = db.get(Engagement, engagement_id)
    if engagement is None:
        raise HTTPException(status_code=404, detail="Message no longer available on platform")

    status_map = {"reply": "Resolved", "hide": "Resolved",
                  "flag": "Flagged", "resolve": "Resolved"}
    engagement.moderation_status = status_map[payload.action]
    audit.record(db, actor=user, action=f"ENGAGEMENT_{payload.action.upper()}",
                 entity_name="Engagement_Master", entity_id=engagement.code,
                 ip_address=client_ip(request))
    db.commit()
    return {"engagement": serializers.engagement_out(engagement, _thread(db, engagement.id))}
