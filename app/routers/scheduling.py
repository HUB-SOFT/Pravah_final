"""Requirements 8 & 10 — Post Scheduling and Automated Publishing.

A schedule is a row with a due time; the background publisher in
:mod:`app.scheduler` picks it up within a couple of seconds of that time and
posts it to the real platform. Everything the user needs to trust that —
attempt log, platform post id, permalink, failure reason — is returned here.
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..config import settings
from ..database import get_db
from ..deps import client_ip, require_roles
from ..integrations import get_provider
from ..models import Notification, Post, PublishLog, Schedule, SocialAccount, User
from ..publisher import publish_schedule
from ..schemas import ScheduleCreate, ScheduleUpdate
from ..util import tmp_code

router = APIRouter(prefix="/api/schedules", tags=["Scheduling & Publishing"])

EDITORS = require_roles("admin", "manager", "creator")
MANAGERS = require_roles("admin", "manager")

MAX_RETRIES = settings.MAX_PUBLISH_RETRIES


def _hydrate(db: Session, rows: list[Schedule]) -> list[dict]:
    posts = {p.id: p for p in db.scalars(select(Post)).all()}
    accounts = {a.id: a for a in db.scalars(select(SocialAccount)).all()}
    return [serializers.schedule_out(s, post=posts.get(s.post_id),
                                     account=accounts.get(s.account_id)) for s in rows]


def _parse(when: str) -> datetime:
    return datetime.strptime(when, "%Y-%m-%d %H:%M")


@router.get("")
def list_schedules(db: Session = Depends(get_db), _: User = Depends(EDITORS),
                   status_filter: str | None = Query(default=None, alias="status")):
    rows = db.scalars(select(Schedule).order_by(Schedule.publish_datetime)).all()
    if status_filter and status_filter != "all":
        rows = [s for s in rows if s.publish_status == status_filter]
    now = datetime.now()
    items = _hydrate(db, rows)
    for item in items:
        try:
            delta = int((_parse(item["publish_datetime"]) - now).total_seconds())
        except (ValueError, KeyError):
            delta = None
        item["seconds_until"] = delta
    return {"items": items, "total": len(items), "server_now": now.strftime("%Y-%m-%d %H:%M:%S")}


@router.get("/published")
def published(db: Session = Depends(get_db), _: User = Depends(EDITORS)):
    """Everything that has actually gone out, newest first."""
    rows = db.scalars(
        select(Schedule).where(Schedule.publish_status == "Published")
        .order_by(Schedule.published_at.desc())
    ).all()
    items = _hydrate(db, rows)
    for item in items:
        row = next((r for r in rows if r.id == item["id"]), None)
        item["permalink"] = row.permalink if row else ""
        item["remote_id"] = row.remote_id if row else ""
        item["published_at"] = (row.published_at.strftime("%Y-%m-%d %H:%M")
                                if row and row.published_at else "")
        item["sandbox"] = bool(row.is_sandbox) if row else True
        item["provider"] = row.provider if row else ""
    live = [i for i in items if not i["sandbox"]]
    return {"items": items, "total": len(items), "live_count": len(live),
            "sandbox_count": len(items) - len(live)}


@router.get("/{schedule_id}")
def get_schedule(schedule_id: int, db: Session = Depends(get_db),
                 _: User = Depends(EDITORS)):
    schedule = db.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    item = _hydrate(db, [schedule])[0]
    item["permalink"] = schedule.permalink
    item["remote_id"] = schedule.remote_id
    item["error_hint"] = schedule.error_hint
    item["attempt_count"] = schedule.attempt_count
    item["published_at"] = (schedule.published_at.strftime("%Y-%m-%d %H:%M:%S")
                            if schedule.published_at else "")
    item["sandbox"] = bool(schedule.is_sandbox)
    item["log"] = [
        {"attempt": row.attempt, "status": row.status, "message": row.message,
         "provider": row.provider, "at": row.created_at.strftime("%Y-%m-%d %H:%M:%S")}
        for row in db.scalars(
            select(PublishLog).where(PublishLog.schedule_id == schedule_id)
            .order_by(PublishLog.id)
        ).all()
    ]
    return item


@router.post("", status_code=201)
def create_schedule(payload: ScheduleCreate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    post = db.get(Post, payload.post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")

    if post.post_status not in ("Approved", "Scheduled"):
        raise HTTPException(status_code=409,
                            detail="Only approved posts can be scheduled — send it for review first")

    account = None
    if payload.account_id:
        account = db.get(SocialAccount, payload.account_id)
    if account is None:
        # Fall back to the account for one of the post's platforms.
        wanted = [p.strip() for p in (post.platforms or "").split(",") if p.strip()]
        candidates = db.scalars(select(SocialAccount).where(
            SocialAccount.connection_status != "Disconnected")).all()
        account = next((a for a in candidates if a.platform in wanted), None)
        account = account or (candidates[0] if candidates else None)
    if account is None:
        raise HTTPException(status_code=409,
                            detail="Connect a social account before scheduling")

    when = f"{payload.publish_date} {payload.publish_time}"
    try:
        due = _parse(when)
    except ValueError:
        raise HTTPException(status_code=400, detail="Enter a valid date and time")
    if due < datetime.now() - timedelta(minutes=2):
        raise HTTPException(status_code=400, detail="Scheduled time is in the past")

    schedule = Schedule(
        code=tmp_code(), post_id=post.id, account_id=account.id, publish_datetime=when,
        time_zone=payload.time_zone, recurrence=payload.recurrence,
        publish_status="Scheduled", provider=account.platform,
        is_sandbox=get_provider(account.platform, account, db).is_sandbox,
    )
    db.add(schedule)
    db.flush()
    schedule.code = f"S-{900 + schedule.id:03d}"
    post.post_status = "Scheduled"
    post.scheduled_at = when
    audit.record(db, actor=user, action="POST_SCHEDULED", entity_name="Schedule_Master",
                 entity_id=schedule.code, ip_address=client_ip(request))
    db.commit()

    item = _hydrate(db, [schedule])[0]
    live = not schedule.is_sandbox
    return {"schedule": item, "live": live,
            "message": (f"Scheduled for {when} IST — it will publish to {account.platform}"
                        + ("" if live else " (sandbox mode)"))}


@router.patch("/{schedule_id}")
def update_schedule(schedule_id: int, payload: ScheduleUpdate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    schedule = db.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if schedule.publish_status == "Published":
        raise HTTPException(status_code=409, detail="Cannot modify a post that is already published")

    data = payload.model_dump(exclude_unset=True)
    if "publish_date" in data or "publish_time" in data:
        date = data.get("publish_date") or schedule.publish_datetime.split(" ")[0]
        time = data.get("publish_time") or schedule.publish_datetime.split(" ")[1]
        when = f"{date} {time}"
        if _parse(when) < datetime.now() - timedelta(minutes=2):
            raise HTTPException(status_code=400, detail="Scheduled time is in the past")
        schedule.publish_datetime = when
        post = db.get(Post, schedule.post_id)
        if post:
            post.scheduled_at = when

    for field in ("account_id", "time_zone", "recurrence"):
        if field in data and data[field] is not None:
            setattr(schedule, field, data[field])

    schedule.publish_status = "Scheduled"
    schedule.retry_after = None
    schedule.error_message = ""
    audit.record(db, actor=user, action="SCHEDULE_UPDATED", entity_name="Schedule_Master",
                 entity_id=schedule.code, ip_address=client_ip(request))
    db.commit()
    return {"schedule": _hydrate(db, [schedule])[0], "message": "Schedule updated"}


@router.post("/{schedule_id}/cancel")
def cancel_schedule(schedule_id: int, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    schedule = db.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if schedule.publish_status == "Published":
        raise HTTPException(status_code=409, detail="Cannot modify a post that is already published")
    post = db.get(Post, schedule.post_id)
    if post:
        post.post_status = "Approved"
        post.scheduled_at = ""
    audit.record(db, actor=user, action="SCHEDULE_CANCELLED", entity_name="Schedule_Master",
                 entity_id=schedule.code, ip_address=client_ip(request))
    db.delete(schedule)
    db.commit()
    return {"message": "Schedule cancelled"}


@router.post("/{schedule_id}/publish")
def publish_now(schedule_id: int, request: Request,
                db: Session = Depends(get_db), user: User = Depends(MANAGERS)):
    """Publish immediately instead of waiting for the due time."""
    schedule = db.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if schedule.publish_status == "Published":
        raise HTTPException(status_code=409, detail="This post is already published")

    outcome = publish_schedule(db, schedule, trigger="manual", actor_label=user.full_name)
    if not outcome.get("ok"):
        detail = outcome.get("message", "Publishing failed")
        if outcome.get("hint"):
            detail = f"{detail}. {outcome['hint']}"
        raise HTTPException(status_code=409, detail=detail)

    return {"schedule": _hydrate(db, [schedule])[0], "permalink": outcome.get("permalink", ""),
            "sandbox": outcome.get("sandbox", True), "message": outcome.get("message", "Published")}


@router.post("/{schedule_id}/retry")
def retry_publish(schedule_id: int, request: Request,
                  db: Session = Depends(get_db), user: User = Depends(MANAGERS)):
    schedule = db.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if schedule.publish_status == "Published":
        raise HTTPException(status_code=409, detail="This post is already published")
    if (schedule.attempt_count or 0) >= MAX_RETRIES:
        raise HTTPException(status_code=409,
                            detail=f"Publishing failed after {MAX_RETRIES} attempts — fix the issue and schedule again")

    schedule.retry_after = None
    schedule.publish_status = "Retrying"
    db.commit()
    outcome = publish_schedule(db, schedule, trigger="retry", actor_label=user.full_name)
    if not outcome.get("ok"):
        detail = outcome.get("message", "Publishing failed")
        if outcome.get("hint"):
            detail = f"{detail}. {outcome['hint']}"
        raise HTTPException(status_code=409, detail=detail)
    return {"schedule": _hydrate(db, [schedule])[0], "permalink": outcome.get("permalink", ""),
            "message": "Publishing succeeded on retry"}


@router.post("/run-due")
def run_due_now(_: User = Depends(MANAGERS)):
    """Force a publisher tick — handy for a demo or a cron-based deployment."""
    from ..scheduler import run_due
    return {"results": run_due()}
