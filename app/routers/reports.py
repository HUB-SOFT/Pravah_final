"""Requirement 13 — Report Generation and Export (PDF data / CSV file)."""
import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..database import get_db
from ..deps import client_ip, require_roles
from ..models import Post, Schedule, User
from ..schemas import ReportRequest

router = APIRouter(prefix="/api/reports", tags=["Reports"])

VIEWERS = require_roles("admin", "manager", "analyst")


def _build(db: Session, payload: ReportRequest) -> dict:
    """Aggregate only what Pravah actually recorded in the requested period."""
    def _when(value) -> str:
        return value.strftime("%Y-%m-%d") if value else ""

    schedules = [
        s for s in db.scalars(select(Schedule).where(
            Schedule.publish_status == "Published")).all()
        if payload.date_from <= _when(s.published_at) <= payload.date_to
    ]
    posts = db.scalars(select(Post)).all()

    by_platform: dict[str, dict] = {}
    for s in schedules:
        entry = by_platform.setdefault(s.provider or "Unknown", {
            "platform": s.provider or "Unknown", "impressions": 0, "reach": 0,
            "likes": 0, "comments": 0, "shares": 0, "link_clicks": 0,
            "published": 0, "followers": 0, "engagement": 0.0,
        })
        entry["impressions"] += s.impressions or 0
        entry["reach"] += s.reach or 0
        entry["likes"] += s.likes or 0
        entry["comments"] += s.comments or 0
        entry["shares"] += s.shares or 0
        entry["link_clicks"] += s.clicks or 0
        entry["published"] += 1

    for entry in by_platform.values():
        interactions = entry["likes"] + entry["comments"] + entry["shares"]
        entry["engagement"] = (round(interactions / entry["impressions"] * 100, 2)
                               if entry["impressions"] else 0.0)

    return {
        "report_type": payload.report_type,
        "scope": payload.scope,
        "date_from": payload.date_from,
        "date_to": payload.date_to,
        "generated_on": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "summary": {
            "impressions": sum(s.impressions or 0 for s in schedules),
            "reach": sum(s.reach or 0 for s in schedules),
            "likes": sum(s.likes or 0 for s in schedules),
            "link_clicks": sum(s.clicks or 0 for s in schedules),
            "posts_total": len(posts),
            "posts_published": len(schedules),
            "posts_scheduled": sum(1 for p in posts if p.post_status == "Scheduled"),
            "publish_failures": sum(1 for s in db.scalars(select(Schedule)).all()
                                   if s.publish_status == "Failed"),
        },
        "by_platform": sorted(by_platform.values(), key=lambda e: -e["impressions"]),
    }


@router.post("/generate")
def generate(payload: ReportRequest, request: Request,
             db: Session = Depends(get_db), user: User = Depends(VIEWERS)):
    try:
        payload.enforce_range()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    report = _build(db, payload)
    if not report["summary"]["posts_published"]:
        raise HTTPException(status_code=404,
                            detail="No posts were published in that period")

    audit.record(db, actor=user, action="REPORT_GENERATED", entity_name="Analytics_Master",
                 ip_address=client_ip(request))
    db.commit()
    return report


@router.post("/export")
def export(payload: ReportRequest, request: Request,
           db: Session = Depends(get_db), user: User = Depends(VIEWERS)):
    try:
        payload.enforce_range()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    report = _build(db, payload)
    audit.record(db, actor=user, action="REPORT_EXPORTED", entity_name="Analytics_Master",
                 ip_address=client_ip(request))
    db.commit()

    if payload.export_format == "CSV":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Pravah", payload.report_type, "report"])
        writer.writerow(["Scope", report["scope"]])
        writer.writerow(["Period", f"{payload.date_from} to {payload.date_to}"])
        writer.writerow([])
        writer.writerow(["Metric", "Value"])
        for key, value in report["summary"].items():
            writer.writerow([key, value])
        writer.writerow([])
        writer.writerow(["Platform", "Impressions", "Engagement %", "Followers gained"])
        for row in report["by_platform"]:
            writer.writerow([row["platform"], row["impressions"],
                             row["engagement"], row["followers"]])
        buf.seek(0)
        filename = f"pravah_{payload.report_type}_{payload.date_to}.csv"
        return StreamingResponse(
            iter([buf.getvalue()]), media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # PDF export returns the structured report; the client renders/prints it.
    return {"format": "PDF", "report": report,
            "message": "Use the browser print dialog to save as PDF"}
