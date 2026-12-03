"""Convert ORM rows into JSON-safe dictionaries for the API."""
from .config import settings
from .models import (
    Approval, AuditLog, Campaign, Engagement, EngagementMessage, Media,
    Metric, Notification, Post, PostVersion, Schedule, SocialAccount, Template, User,
)


def _iso(dt) -> str | None:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else None


def role_label(role: str) -> str:
    return settings.ROLES.get(role, role)


def user_out(u: User, *, include_secrets: bool = False) -> dict:
    data = {
        "id": u.id,
        "code": u.code,
        "full_name": u.full_name,
        "name": u.full_name,
        "email": u.email,
        "phone": u.phone,
        "role": u.role,
        "role_label": role_label(u.role),
        "account_status": u.account_status,
        "status": u.account_status,
        "last_login_at": _iso(u.last_login_at),
        "joined_on": u.joined_on,
    }
    return data


def account_out(a: SocialAccount) -> dict:
    return {
        "id": a.id,
        "code": a.code,
        "platform": a.platform,
        "handle": a.account_handle,
        "account_handle": a.account_handle,
        "followers": a.followers,
        "status": a.connection_status,
        "connection_status": a.connection_status,
        "token_expiry": a.token_expiry,
        "auto_publish": a.auto_publish,
        "owner_id": a.user_id,
        "is_sandbox": bool(a.is_sandbox),
    }


def media_out(m: Media) -> dict:
    return {
        "id": m.id,
        "code": m.code,
        "file_name": m.file_name,
        "name": m.file_name,
        "file_type": m.file_type,
        "type": m.file_type,
        "file_size": m.file_size,
        "size": m.file_size,
        "dimensions": m.dimensions,
        "dims": m.dimensions,
        "tags": m.tag_list(),
        "hue": m.hue,
        "storage_path": m.storage_path,
    }


def post_out(p: Post, *, author_name: str | None = None) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "title": p.title,
        "caption": p.caption,
        "hashtags": p.hashtags,
        "link_url": p.link_url,
        "platforms": p.platform_list(),
        "category": p.category,
        "campaign": p.campaign,
        "version_no": p.version_no,
        "version": p.version_no,
        "status": p.post_status,
        "post_status": p.post_status,
        "author_id": p.creator_id,
        "author": author_name or "",
        "media_count": p.media_count,
        "media": p.media_count,
        "scheduled_at": p.scheduled_at,
        "when": p.scheduled_at or "—",
        "created_at": _iso(p.created_at),
        "updated_at": _iso(p.updated_at),
    }


def version_out(v: PostVersion, author_name: str | None = None) -> dict:
    return {
        "id": v.id,
        "version_no": v.version_no,
        "v": v.version_no,
        "author": author_name or "—",
        "note": v.note,
        "at": _iso(v.created_at),
    }


def approval_out(a: Approval, *, post: Post | None = None, author: str | None = None,
                 reviewer: str | None = None) -> dict:
    return {
        "id": a.id,
        "code": a.code,
        "post_id": a.post_id,
        "post_code": post.code if post else "",
        "title": post.title if post else "",
        "campaign": post.campaign if post else "",
        "platforms": post.platform_list() if post else [],
        "caption": post.caption if post else "",
        "author": author or "",
        "reviewer": reviewer or "",
        "version": a.version_no,
        "version_no": a.version_no,
        "priority": a.priority,
        "state": a.decision,
        "decision": a.decision,
        "submitted": _iso(a.submitted_at),
        "decision_at": _iso(a.decision_at),
        "review_comments": a.review_comments,
    }


def schedule_out(s: Schedule, *, post: Post | None = None,
                 account: SocialAccount | None = None) -> dict:
    acct = f"{account.account_handle} ({account.platform})" if account else "—"
    return {
        "id": s.id,
        "code": s.code,
        "post_id": s.post_id,
        "post_code": post.code if post else "",
        "title": post.title if post else "",
        "account_id": s.account_id,
        "account": acct,
        "at": s.publish_datetime,
        "publish_datetime": s.publish_datetime,
        "tz": s.time_zone,
        "time_zone": s.time_zone,
        "recur": s.recurrence,
        "recurrence": s.recurrence,
        "platform_post_id": s.platform_post_id,
        "status": s.publish_status,
        "publish_status": s.publish_status,
        "retry": s.retry_count,
        "retry_count": s.retry_count,
        "error_message": s.error_message,
        "permalink": s.permalink or "",
        "remote_id": s.remote_id or "",
        "provider": s.provider or "",
        "sandbox": bool(s.is_sandbox),
        "published_at": (s.published_at.strftime("%Y-%m-%d %H:%M")
                         if s.published_at else ""),
        "attempts": s.attempt_count or 0,
        "error_hint": s.error_hint or "",
    }


def engagement_out(e: Engagement, messages: list[EngagementMessage] | None = None) -> dict:
    return {
        "id": e.id,
        "code": e.code,
        "platform": e.platform,
        "type": e.engagement_type,
        "author": e.author_name,
        "text": e.message_text,
        "reply_text": e.reply_text,
        "status": e.moderation_status,
        "at": e.received_at,
        "received_at": e.received_at,
        "thread": [
            {"me": m.is_ours, "text": m.body, "when": m.at} for m in (messages or [])
        ],
    }


def notification_out(n: Notification) -> dict:
    return {
        "id": n.id,
        "code": n.code,
        "type": n.event_type,
        "title": n.title,
        "body": n.message,
        "channel": n.channel,
        "read": n.read_status,
        "at": _iso(n.sent_at),
    }


def audit_out(l: AuditLog) -> dict:
    return {
        "id": l.id,
        "code": l.code,
        "user": l.actor_label,
        "action": l.action,
        "entity": l.entity_name,
        "entity_name": l.entity_name,
        "entity_id": l.entity_id,
        "ip": l.ip_address,
        "ip_address": l.ip_address,
        "at": _iso(l.action_datetime),
    }


def metric_out(m: Metric) -> dict:
    return {
        "id": m.id,
        "platform": m.platform,
        "impressions": m.impressions,
        "reach": m.reach,
        "likes": m.likes,
        "comments": m.comments,
        "shares": m.shares,
        "link_clicks": m.link_clicks,
        "followers_gained": m.followers_gained,
        "engagement": round(m.engagement_rate, 2),
        "engagement_rate": round(m.engagement_rate, 2),
        "captured_on": m.captured_on,
    }


def template_out(t: Template) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "body": t.body,
        "platforms": [p for p in (t.platforms or "").split(",") if p],
        "uses": t.uses,
    }


def campaign_out(c: Campaign) -> dict:
    return {"id": c.id, "name": c.name, "description": c.description}
