"""Post metrics.

Neither platform in this build exposes per-post numbers to a third-party app:
LinkedIn's member-post API has no analytics endpoint, and Telegram's Bot API has
none at all. Pravah therefore reports what it recorded itself — how many posts
went out, when, and where — and shows a dash for anything a platform would have
had to provide.

The module stays in place so a platform with a metrics API can be added without
touching the analytics code.
"""
from __future__ import annotations

from .models import Schedule


def _empty(note: str = "") -> dict:
    return {"impressions": 0, "reach": 0, "likes": 0, "comments": 0,
            "shares": 0, "clicks": 0, "supported": False, "note": note}


def fetch_for_schedule(db, schedule: Schedule) -> dict:
    if schedule.is_sandbox or not schedule.remote_id:
        return _empty("Sandbox post — no platform metrics exist")
    return _empty("This platform does not expose post metrics to third-party apps")


def refresh(db, schedules: list[Schedule]) -> dict:
    return {"updated": 0, "skipped": len(schedules),
            "notes": ["LinkedIn and Telegram do not expose per-post metrics, "
                      "so Pravah reports the publishes it made rather than guessed numbers."]}
