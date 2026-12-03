"""Requirement 9 — Approval Workflow."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..util import tmp_code
from ..database import get_db
from ..deps import client_ip, require_roles
from ..models import Approval, Notification, Post, User
from ..schemas import ReviewDecision

router = APIRouter(prefix="/api/approvals", tags=["Approval Workflow"])

REVIEWERS = require_roles("admin", "manager")


def _hydrate(db: Session, rows: list[Approval]) -> list[dict]:
    posts = {p.id: p for p in db.scalars(select(Post)).all()}
    users = {u.id: u.full_name for u in db.scalars(select(User)).all()}
    out = []
    for a in rows:
        post = posts.get(a.post_id)
        out.append(serializers.approval_out(
            a, post=post,
            author=users.get(post.creator_id, "") if post else "",
            reviewer=users.get(a.reviewer_id, "") if a.reviewer_id else "",
        ))
    return out


@router.get("")
def list_approvals(db: Session = Depends(get_db), _: User = Depends(REVIEWERS),
                   state: str | None = Query(default=None)):
    rows = db.scalars(select(Approval).order_by(Approval.id.desc())).all()
    if state and state != "all":
        rows = [a for a in rows if a.decision == state]
    return {
        "items": _hydrate(db, rows),
        "total": len(rows),
        "pending": sum(1 for a in rows if a.decision == "pending"),
    }


@router.get("/{approval_id}")
def get_approval(approval_id: int, db: Session = Depends(get_db), _: User = Depends(REVIEWERS)):
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found")
    return _hydrate(db, [approval])[0]


@router.post("/{approval_id}/decide")
def decide(approval_id: int, payload: ReviewDecision, request: Request,
           db: Session = Depends(get_db), user: User = Depends(REVIEWERS)):
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found")
    if approval.decision != "pending":
        raise HTTPException(status_code=409, detail="Post already reviewed")

    try:
        payload.enforce_comment_rule()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    mapping = {"approve": "approved", "reject": "rejected", "changes": "changes"}
    decision = mapping[payload.decision]
    status_map = {"approved": "Approved", "rejected": "Rejected", "changes": "Changes requested"}

    approval.decision = decision
    approval.reviewer_id = user.id
    approval.review_comments = payload.comments
    approval.decision_at = datetime.now(timezone.utc)

    post = db.get(Post, approval.post_id)
    if post:
        post.post_status = status_map[decision]
        db.add(Notification(
            code=tmp_code(), user_id=post.creator_id, event_type="decision",
            title=f"Post {decision}",
            message=f"\"{post.title}\" was {decision} by {user.full_name}."
                    + (f" Comment: {payload.comments}" if payload.comments else ""),
        ))

    audit.record(db, actor=user, action=f"POST_{decision.upper()}", entity_name="Approval_Record",
                 entity_id=approval.code, ip_address=client_ip(request))
    db.commit()
    return {"approval": _hydrate(db, [approval])[0], "message": f"Post {decision}"}
