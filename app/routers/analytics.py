"""Requirement 12 — Analytics and Performance Tracking.

Every figure here is derived from something Pravah actually recorded: a publish
that happened, the numbers the platform returned for that post, or the follower
count the platform reported when the account was verified. Nothing is seeded,
estimated or interpolated — where a platform exposes no metric, the value is
zero and the UI says so.
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import metrics as metrics_mod
from ..database import get_db
from ..deps import require_roles
from ..models import Post, Schedule, SocialAccount, User

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])

VIEWERS = require_roles("admin", "manager", "analyst")
REFRESHERS = require_roles("admin", "manager")


def _published(db: Session) -> list[Schedule]:
    return db.scalars(
        select(Schedule).where(Schedule.publish_status == "Published")
        .order_by(Schedule.published_at.desc())
    ).all()


def _in_window(rows: list[Schedule], days: int) -> list[Schedule]:
    cutoff = datetime.now() - timedelta(days=days)
    return [s for s in rows if s.published_at and s.published_at >= cutoff]


def _totals(rows: list[Schedule]) -> dict:
    return {
        "impressions": sum(s.impressions or 0 for s in rows),
        "reach": sum(s.reach or 0 for s in rows),
        "likes": sum(s.likes or 0 for s in rows),
        "comments": sum(s.comments or 0 for s in rows),
        "shares": sum(s.shares or 0 for s in rows),
        "link_clicks": sum(s.clicks or 0 for s in rows),
    }


def _engagement_rate(totals: dict) -> float:
    interactions = totals["likes"] + totals["comments"] + totals["shares"]
    if not totals["impressions"]:
        return 0.0
    return round(interactions / totals["impressions"] * 100, 2)


def _pct(now_value: float, before_value: float) -> float:
    if not before_value:
        return 0.0 if not now_value else 100.0
    return round((now_value - before_value) / before_value * 100, 1)


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(VIEWERS),
            days: int = Query(default=14, ge=7, le=90)):
    rows = _published(db)
    window = _in_window(rows, days)
    half = max(1, len(window) // 2)
    recent, previous = window[:half], window[half:]

    totals = _totals(window)
    prev_totals = _totals(previous)
    accounts = db.scalars(select(SocialAccount)).all()

    return {
        "range_days": days,
        "summary": {
            **totals,
            "followers": sum(a.followers or 0 for a in accounts
                             if a.connection_status == "Connected"),
            "published": len(window),
            "published_all_time": len(rows),
            "live": sum(1 for s in window if not s.is_sandbox),
            "sandbox": sum(1 for s in window if s.is_sandbox),
            "engagement_rate": _engagement_rate(totals),
            "measured": sum(1 for s in window if s.metrics_at is not None),
        },
        "deltas": {
            "impressions": _pct(totals["impressions"], prev_totals["impressions"]),
            "reach": _pct(totals["reach"], prev_totals["reach"]),
            "clicks": _pct(totals["link_clicks"], prev_totals["link_clicks"]),
            "likes": _pct(totals["likes"], prev_totals["likes"]),
            "published": _pct(len(recent), len(previous)),
            "followers": 0.0,
        },
    }


@router.get("/series")
def series(db: Session = Depends(get_db), _: User = Depends(VIEWERS),
           days: int = Query(default=14, ge=7, le=90)):
    """One point per day, built from real publishes only."""
    today = datetime.now().date()
    buckets = {(today - timedelta(days=i)) for i in range(days)}
    labels = sorted(buckets)

    impressions = {d: 0 for d in labels}
    reach = {d: 0 for d in labels}
    clicks = {d: 0 for d in labels}
    published = {d: 0 for d in labels}

    for s in _in_window(_published(db), days):
        day = s.published_at.date()
        if day not in impressions:
            continue
        impressions[day] += s.impressions or 0
        reach[day] += s.reach or 0
        clicks[day] += s.clicks or 0
        published[day] += 1

    return {
        "labels": [d.strftime("%Y-%m-%d") for d in labels],
        "impressions": [impressions[d] for d in labels],
        "reach": [reach[d] for d in labels],
        "clicks": [clicks[d] for d in labels],
        "published": [published[d] for d in labels],
    }


@router.get("/by-platform")
def by_platform(db: Session = Depends(get_db), _: User = Depends(VIEWERS),
                days: int = Query(default=90, ge=7, le=365)):
    rows = _in_window(_published(db), days)
    accounts = {a.platform: a for a in db.scalars(select(SocialAccount)).all()}
    out: dict[str, dict] = {}
    for s in rows:
        key = s.provider or "Unknown"
        entry = out.setdefault(key, {
            "platform": key, "impressions": 0, "reach": 0, "likes": 0,
            "comments": 0, "shares": 0, "link_clicks": 0, "published": 0,
            "followers": 0, "engagement": 0.0, "measured": 0,
        })
        entry["impressions"] += s.impressions or 0
        entry["reach"] += s.reach or 0
        entry["likes"] += s.likes or 0
        entry["comments"] += s.comments or 0
        entry["shares"] += s.shares or 0
        entry["link_clicks"] += s.clicks or 0
        entry["published"] += 1
        if s.metrics_at:
            entry["measured"] += 1

    for key, entry in out.items():
        account = accounts.get(key)
        entry["followers"] = account.followers if account else 0
        entry["engagement"] = _engagement_rate(entry)
    return {"items": sorted(out.values(), key=lambda e: -e["impressions"])}


@router.get("/top-posts")
def top_posts(db: Session = Depends(get_db), _: User = Depends(VIEWERS),
              limit: int = Query(default=5, ge=1, le=20)):
    rows = _published(db)[:limit]
    posts = {p.id: p for p in db.scalars(select(Post)).all()}
    items = []
    for s in rows:
        post = posts.get(s.post_id)
        items.append({
            "post_id": s.post_id,
            "code": post.code if post else "",
            "title": post.title if post else "Untitled",
            "platform": s.provider,
            "platforms": [s.provider] if s.provider else [],
            "impressions": s.impressions or 0,
            "likes": s.likes or 0,
            "comments": s.comments or 0,
            "shares": s.shares or 0,
            "engagement": _engagement_rate({
                "impressions": s.impressions or 0, "likes": s.likes or 0,
                "comments": s.comments or 0, "shares": s.shares or 0,
            }),
            "published_at": (s.published_at.strftime("%Y-%m-%d %H:%M")
                             if s.published_at else ""),
            "permalink": s.permalink or "",
            "sandbox": bool(s.is_sandbox),
            "measured": s.metrics_at is not None,
        })
    return {"items": items}


@router.post("/refresh")
def refresh(db: Session = Depends(get_db), _: User = Depends(REFRESHERS)):
    """Re-read post metrics from the platforms for everything live."""
    rows = [s for s in _published(db) if not s.is_sandbox and s.remote_id]
    if not rows:
        return {"updated": 0, "skipped": 0,
                "notes": ["No live published posts to measure yet"]}
    return metrics_mod.refresh(db, rows)
