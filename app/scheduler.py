"""Background publisher loop.

A single asyncio task wakes every couple of seconds, looks for schedules whose
time has come, and publishes them through :mod:`app.publisher`. Running it
inside the web process is deliberate: the demo needs a post to go live a
minute after it is scheduled, with nothing else running.

For a multi-worker deployment this same loop moves to a dedicated worker
(Celery beat, RQ, or a systemd timer hitting ``/api/schedules/run-due``).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from sqlalchemy import select

from .config import settings
from .database import SessionLocal
from .events import bus
from .models import Schedule
from .publisher import publish_schedule

log = logging.getLogger("pravah.scheduler")

_task: asyncio.Task | None = None


def due_schedules(db) -> list[Schedule]:
    """Schedules that are ready to publish right now (naive local time)."""
    now = datetime.now()
    rows = db.scalars(
        select(Schedule).where(Schedule.publish_status.in_(["Scheduled", "Retrying"]))
        .order_by(Schedule.publish_datetime)
    ).all()

    ready = []
    for row in rows:
        if row.publish_status == "Retrying":
            if row.retry_after and row.retry_after > now:
                continue
            ready.append(row)
            continue
        try:
            when = datetime.strptime(row.publish_datetime, "%Y-%m-%d %H:%M")
        except (ValueError, TypeError):
            continue
        if when <= now:
            ready.append(row)
    return ready


def run_due() -> list[dict]:
    """Publish everything that is due. Safe to call from any thread."""
    db = SessionLocal()
    results: list[dict] = []
    try:
        for schedule in due_schedules(db):
            try:
                outcome = publish_schedule(db, schedule, trigger="scheduler")
            except Exception as exc:                      # pragma: no cover
                db.rollback()
                log.exception("publish crashed for schedule %s", schedule.code)
                outcome = {"ok": False, "message": str(exc)}
            results.append({"code": schedule.code, **outcome})
    finally:
        db.close()
    return results


async def _loop() -> None:
    bus.bind(asyncio.get_running_loop())
    log.info("publisher started — checking every %ss", settings.SCHEDULER_TICK_SECONDS)
    while True:
        try:
            await asyncio.to_thread(run_due)
        except asyncio.CancelledError:
            raise
        except Exception:                                  # pragma: no cover
            log.exception("scheduler tick failed")
        await asyncio.sleep(settings.SCHEDULER_TICK_SECONDS)


def start() -> None:
    global _task
    if not settings.SCHEDULER_ENABLED or _task is not None:
        return
    _task = asyncio.create_task(_loop(), name="pravah-publisher")


async def stop() -> None:
    global _task
    if _task is None:
        return
    _task.cancel()
    try:
        await _task
    except (asyncio.CancelledError, Exception):
        pass
    _task = None
