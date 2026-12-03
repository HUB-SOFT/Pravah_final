"""The publisher — turns a due schedule into a real post on a real platform.

This is the only place in the application that talks to a social network on
behalf of a scheduled item, and both entry points use it:

* :mod:`app.scheduler` calls it when a schedule's time arrives.
* ``POST /api/schedules/{id}/publish`` calls it for "Publish now".

Every attempt is written to ``publish_log`` so the UI can show exactly what
happened, in order, with the platform's own words on failure.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from . import audit
from .config import UPLOAD_DIR, settings
from .crypto import decrypt
from .events import bus
from .integrations import (
    PublishRequest, credentials_from_account, get_provider,
)
from .integrations.base import ProviderError
from .models import (
    Media, Notification, Post, PublishLog, Schedule, SocialAccount,
)
from .util import tmp_code

MAX_ATTEMPTS = settings.MAX_PUBLISH_RETRIES
RETRY_DELAY_SECONDS = 45


def _is_public_base() -> bool:
    base = settings.PUBLIC_BASE_URL.lower()
    return not ("localhost" in base or "127.0.0.1" in base or base.startswith("http://0.0.0.0"))


def resolve_media(db: Session, post: Post) -> tuple[str, str]:
    """Return ``(local_path, public_url)`` for the post's first usable asset."""
    for raw in [x for x in (post.media_ids or "").split(",") if x.strip()]:
        try:
            media = db.get(Media, int(raw))
        except (TypeError, ValueError):
            continue
        if media is None:
            continue
        name = (media.storage_path or "").split("/")[-1] or media.file_name
        path = str(UPLOAD_DIR / name)
        if not os.path.isfile(path):
            continue
        url = f"{settings.PUBLIC_BASE_URL}/uploads/{name}" if _is_public_base() else ""
        return path, url
    return "", ""


def build_request(db: Session, post: Post) -> PublishRequest:
    text = (post.caption or "").strip()
    if post.hashtags:
        text = f"{text}\n\n{post.hashtags.strip()}"
    path, url = resolve_media(db, post)
    return PublishRequest(text=text, link_url=post.link_url or "", image_url=url,
                          image_path=path, title=post.title or "")


def _log(db: Session, schedule: Schedule, attempt: int, status: str,
         message: str, provider: str = "") -> None:
    db.add(PublishLog(schedule_id=schedule.id, attempt=attempt, status=status,
                      provider=provider, message=message[:2000]))
    db.commit()


def _notify(db: Session, user_id: int | None, event_type: str, title: str, message: str) -> None:
    db.add(Notification(code=tmp_code(), user_id=user_id, event_type=event_type,
                        title=title, message=message))


def _schedule_next(db: Session, schedule: Schedule, post: Post) -> None:
    """Queue the next occurrence of a recurring post."""
    if (schedule.recurrence or "None") == "None":
        return
    step = {"Daily": timedelta(days=1), "Weekly": timedelta(days=7),
            "Monthly": timedelta(days=30)}.get(schedule.recurrence)
    if step is None:
        return
    try:
        current = datetime.strptime(schedule.publish_datetime, "%Y-%m-%d %H:%M")
    except ValueError:
        return
    nxt = Schedule(
        code=tmp_code(), post_id=schedule.post_id, account_id=schedule.account_id,
        publish_datetime=(current + step).strftime("%Y-%m-%d %H:%M"),
        time_zone=schedule.time_zone, recurrence=schedule.recurrence,
        publish_status="Scheduled",
    )
    db.add(nxt)
    db.flush()
    nxt.code = f"S-{900 + nxt.id:03d}"
    post.post_status = "Scheduled"
    post.scheduled_at = nxt.publish_datetime


def publish_schedule(db: Session, schedule: Schedule, *, trigger: str = "scheduler",
                     actor_label: str = "Scheduler") -> dict:
    """Attempt to publish one schedule. Returns a small result dict."""
    post = db.get(Post, schedule.post_id)
    if post is None:
        schedule.publish_status = "Failed"
        schedule.error_message = "The post this schedule points to was deleted"
        db.commit()
        return {"ok": False, "message": schedule.error_message}

    account = db.get(SocialAccount, schedule.account_id) if schedule.account_id else None
    if account is None:
        schedule.publish_status = "Failed"
        schedule.error_message = "No connected account for this schedule"
        db.commit()
        return {"ok": False, "message": schedule.error_message}

    provider = get_provider(account.platform, account, db)
    schedule.attempt_count = (schedule.attempt_count or 0) + 1
    attempt = schedule.attempt_count
    schedule.publish_status = "Publishing"
    schedule.provider = provider.platform
    schedule.is_sandbox = provider.is_sandbox
    schedule.error_message = ""
    schedule.error_hint = ""
    db.commit()

    bus.publish("publish.started", {
        "schedule_id": schedule.id, "code": schedule.code, "title": post.title,
        "platform": provider.platform, "attempt": attempt,
        "sandbox": provider.is_sandbox,
    })
    _log(db, schedule, attempt,
         "attempt",
         f"Sending to {provider.platform}"
         + (" (sandbox — no live credentials)" if provider.is_sandbox else " via the live API"),
         provider.platform)

    req = build_request(db, post)
    creds = credentials_from_account(account, db)

    try:
        result = provider.publish(req, creds)
    except ProviderError as exc:
        return _handle_failure(db, schedule, post, provider, exc, attempt, actor_label)
    except Exception as exc:  # a provider bug must not kill the scheduler loop
        err = ProviderError(f"Unexpected error while publishing: {exc}",
                            provider=provider.platform)
        return _handle_failure(db, schedule, post, provider, err, attempt, actor_label)

    now = datetime.now()
    schedule.publish_status = "Published"
    schedule.remote_id = result.remote_id or ""
    schedule.platform_post_id = result.remote_id or ""
    schedule.permalink = result.permalink or ""
    schedule.published_at = now
    schedule.retry_after = None
    schedule.is_sandbox = provider.is_sandbox
    post.post_status = "Published"

    detail = result.notes or (
        f"Published to {provider.platform} — post id {result.remote_id}"
        if result.remote_id else f"Published to {provider.platform}"
    )
    _log(db, schedule, attempt, "success", detail, provider.platform)

    if provider.is_sandbox:
        _notify(db, post.creator_id, "publish", "Published in sandbox",
                f"“{post.title}” was recorded for {provider.platform} in sandbox mode. "
                "Connect a real account to publish for real.")
    else:
        _notify(db, post.creator_id, "publish", "Published successfully",
                f"“{post.title}” is live on {provider.platform}."
                + (f" {result.permalink}" if result.permalink else ""))

    audit.record(db, actor=None, actor_label=actor_label, action="POST_PUBLISHED",
                 entity_name="Schedule_Master", entity_id=schedule.code, ip_address="—")
    _schedule_next(db, schedule, post)
    db.commit()

    bus.publish("publish.succeeded", {
        "schedule_id": schedule.id, "code": schedule.code, "title": post.title,
        "platform": provider.platform, "permalink": schedule.permalink,
        "sandbox": provider.is_sandbox, "trigger": trigger,
    })
    return {"ok": True, "permalink": schedule.permalink, "sandbox": provider.is_sandbox,
            "message": detail}


def _handle_failure(db: Session, schedule: Schedule, post: Post, provider,
                    exc: ProviderError, attempt: int, actor_label: str) -> dict:
    schedule.error_message = exc.message[:250]
    schedule.error_hint = (exc.hint or "")[:250]
    schedule.is_sandbox = getattr(provider, "is_sandbox", True)
    _log(db, schedule, attempt, "error", exc.message, provider.platform)

    if attempt < MAX_ATTEMPTS:
        schedule.publish_status = "Retrying"
        schedule.retry_count = attempt
        schedule.retry_after = datetime.now() + timedelta(seconds=RETRY_DELAY_SECONDS * attempt)
        message = (f"{exc.message} — retrying in {RETRY_DELAY_SECONDS * attempt}s "
                   f"(attempt {attempt + 1} of {MAX_ATTEMPTS})")
    else:
        schedule.publish_status = "Failed"
        schedule.retry_count = attempt
        schedule.retry_after = None
        message = f"{exc.message} — giving up after {attempt} attempts"

    _notify(db, post.creator_id, "failure", "Publishing failed", message)
    audit.record(db, actor=None, actor_label=actor_label, action="PUBLISH_FAILED",
                 entity_name="Schedule_Master", entity_id=schedule.code, ip_address="—")
    db.commit()

    bus.publish("publish.failed", {
        "schedule_id": schedule.id, "code": schedule.code, "title": post.title,
        "platform": provider.platform, "message": exc.message,
        "hint": exc.hint, "will_retry": schedule.publish_status == "Retrying",
    })
    return {"ok": False, "message": message, "hint": exc.hint, "retrying": attempt < MAX_ATTEMPTS}
