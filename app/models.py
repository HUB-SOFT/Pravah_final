"""SQLAlchemy ORM models.

Table names map directly onto the entities in the SRS data dictionary:
User_Master, Social_Account, Content_Master, Media_Library, Approval_Record,
Schedule_Master, Engagement_Master, Analytics_Master, Notification_Log,
Audit_Log — plus supporting tables for versions, campaigns, categories,
templates and OTP codes.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# --------------------------------------------------------------------------
# User_Master
# --------------------------------------------------------------------------
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(32), default="—")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), index=True)          # admin|manager|creator|analyst
    account_status: Mapped[str] = mapped_column(String(16), default="Active")  # Active|Suspended
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    joined_on: Mapped[str] = mapped_column(String(16), default="")

    accounts: Mapped[list["SocialAccount"]] = relationship(back_populates="owner")


# --------------------------------------------------------------------------
# Social_Account
# --------------------------------------------------------------------------
class SocialAccount(Base, TimestampMixin):
    __tablename__ = "social_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    platform: Mapped[str] = mapped_column(String(24), index=True)
    account_handle: Mapped[str] = mapped_column(String(120))
    access_token: Mapped[str] = mapped_column(String(255), default="")   # stored encrypted at rest in prod
    refresh_token: Mapped[str] = mapped_column(String(255), default="")
    token_expiry: Mapped[str] = mapped_column(String(16), default="—")
    token_secret: Mapped[str] = mapped_column(String(255), default="")   # OAuth 1.0a (X)
    connection_status: Mapped[str] = mapped_column(String(24), default="Disconnected")
    followers: Mapped[int] = mapped_column(Integer, default=0)
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=False)

    # --- live integration ------------------------------------------------
    external_id: Mapped[str] = mapped_column(String(64), default="")     # page / member / ig id
    page_id: Mapped[str] = mapped_column(String(64), default="")
    ig_user_id: Mapped[str] = mapped_column(String(64), default="")
    author_kind: Mapped[str] = mapped_column(String(16), default="person")
    scopes: Mapped[str] = mapped_column(String(200), default="")
    is_sandbox: Mapped[bool] = mapped_column(Boolean, default=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(String(255), default="")

    owner: Mapped["User"] = relationship(back_populates="accounts")


# --------------------------------------------------------------------------
# Media_Library
# --------------------------------------------------------------------------
class Media(Base, TimestampMixin):
    __tablename__ = "media"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    file_name: Mapped[str] = mapped_column(String(200))
    file_type: Mapped[str] = mapped_column(String(16))                  # JPG|PNG|MP4
    file_size: Mapped[str] = mapped_column(String(24))
    storage_path: Mapped[str] = mapped_column(String(255), default="")
    dimensions: Mapped[str] = mapped_column(String(24), default="—")
    tags: Mapped[str] = mapped_column(String(255), default="")          # comma separated
    hue: Mapped[int] = mapped_column(Integer, default=220)              # demo thumbnail tint
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    def tag_list(self) -> list[str]:
        return [t for t in (self.tags or "").split(",") if t]


# --------------------------------------------------------------------------
# Content_Master  (+ version history)
# --------------------------------------------------------------------------
class Post(Base, TimestampMixin):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    caption: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[str] = mapped_column(String(400), default="")
    link_url: Mapped[str] = mapped_column(String(400), default="")
    platforms: Mapped[str] = mapped_column(String(200), default="")     # comma separated
    category: Mapped[str] = mapped_column(String(60), default="Product")
    campaign: Mapped[str] = mapped_column(String(120), default="")
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    post_status: Mapped[str] = mapped_column(String(24), default="Draft", index=True)
    media_count: Mapped[int] = mapped_column(Integer, default=0)
    media_ids: Mapped[str] = mapped_column(String(200), default="")     # comma separated Media ids
    scheduled_at: Mapped[str] = mapped_column(String(32), default="")

    def platform_list(self) -> list[str]:
        return [p for p in (self.platforms or "").split(",") if p]


class PostVersion(Base):
    __tablename__ = "post_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), index=True)
    version_no: Mapped[int] = mapped_column(Integer)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(String(255), default="")
    snapshot: Mapped[str] = mapped_column(Text, default="")             # JSON of the post at this version
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------
# Approval_Record
# --------------------------------------------------------------------------
class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), index=True)
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision: Mapped[str] = mapped_column(String(24), default="pending")  # pending|approved|rejected|changes
    review_comments: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(12), default="Normal")
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    decision_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# --------------------------------------------------------------------------
# Schedule_Master
# --------------------------------------------------------------------------
class Schedule(Base, TimestampMixin):
    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("social_accounts.id"), nullable=True)
    publish_datetime: Mapped[str] = mapped_column(String(32))           # ISO-ish "YYYY-MM-DD HH:MM"
    time_zone: Mapped[str] = mapped_column(String(16), default="IST")
    recurrence: Mapped[str] = mapped_column(String(16), default="None")
    platform_post_id: Mapped[str] = mapped_column(String(64), default="")
    publish_status: Mapped[str] = mapped_column(String(24), default="Scheduled", index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(String(255), default="")

    # --- live publish outcome --------------------------------------------
    permalink: Mapped[str] = mapped_column(String(400), default="")
    remote_id: Mapped[str] = mapped_column(String(128), default="")
    provider: Mapped[str] = mapped_column(String(24), default="")
    is_sandbox: Mapped[bool] = mapped_column(Boolean, default=True)
    error_hint: Mapped[str] = mapped_column(String(255), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    retry_after: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)

    # Real numbers pulled back from the platform after publishing.
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    metrics_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PlatformConfig(Base, TimestampMixin):
    """App credentials for one platform, entered in the app and encrypted."""
    __tablename__ = "platform_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    client_id: Mapped[str] = mapped_column(String(200), default="")
    client_secret: Mapped[str] = mapped_column(String(400), default="")
    extra: Mapped[str] = mapped_column(String(200), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class PublishLog(Base):
    """One row per publish attempt — the timeline shown in the UI."""
    __tablename__ = "publish_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("schedules.id"), index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(24), default="attempt")   # attempt|success|error|info
    provider: Mapped[str] = mapped_column(String(24), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------
# Engagement_Master  (+ reply thread)
# --------------------------------------------------------------------------
class Engagement(Base):
    __tablename__ = "engagement"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("social_accounts.id"), nullable=True)
    platform: Mapped[str] = mapped_column(String(24))
    platform_post_id: Mapped[str] = mapped_column(String(64), default="")
    engagement_type: Mapped[str] = mapped_column(String(16), default="comment")  # comment|mention|dm
    author_name: Mapped[str] = mapped_column(String(120))
    message_text: Mapped[str] = mapped_column(Text, default="")
    reply_text: Mapped[str] = mapped_column(Text, default="")
    moderation_status: Mapped[str] = mapped_column(String(24), default="Unresolved")
    received_at: Mapped[str] = mapped_column(String(32), default="")


class EngagementMessage(Base):
    __tablename__ = "engagement_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    engagement_id: Mapped[int] = mapped_column(ForeignKey("engagement.id"), index=True)
    is_ours: Mapped[bool] = mapped_column(Boolean, default=False)
    body: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------
# Analytics_Master
# --------------------------------------------------------------------------
class Metric(Base):
    __tablename__ = "metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("social_accounts.id"), nullable=True)
    platform: Mapped[str] = mapped_column(String(24), index=True)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    link_clicks: Mapped[int] = mapped_column(Integer, default=0)
    followers_gained: Mapped[int] = mapped_column(Integer, default=0)
    engagement_rate: Mapped[float] = mapped_column(default=0.0)
    captured_on: Mapped[str] = mapped_column(String(16), default="")    # YYYY-MM-DD


class DailyMetric(Base):
    """Time series used by the reach-over-time chart."""
    __tablename__ = "daily_metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[str] = mapped_column(String(16), index=True)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)


# --------------------------------------------------------------------------
# Notification_Log
# --------------------------------------------------------------------------
class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(24))                 # approval|publish|token|failure|decision
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(Text, default="")
    channel: Mapped[str] = mapped_column(String(16), default="in-app")  # in-app|email
    read_status: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------
# Audit_Log
# --------------------------------------------------------------------------
class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_label: Mapped[str] = mapped_column(String(120), default="System")
    action: Mapped[str] = mapped_column(String(48), index=True)
    entity_name: Mapped[str] = mapped_column(String(48), default="")
    entity_id: Mapped[str] = mapped_column(String(32), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    action_datetime: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------
# Supporting tables
# --------------------------------------------------------------------------
class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)


class Template(Base):
    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text, default="")
    platforms: Mapped[str] = mapped_column(String(120), default="Telegram")
    uses: Mapped[int] = mapped_column(Integer, default=0)


class OtpCode(Base):
    __tablename__ = "otp_codes"
    __table_args__ = (UniqueConstraint("user_id", "code", name="uq_otp_user_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    code: Mapped[str] = mapped_column(String(8))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
