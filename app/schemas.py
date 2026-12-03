"""Pydantic request models.

Validation here encodes the rules stated in the SRS (character limits,
mandatory review comments, valid link URLs, known platforms, and so on) so
that bad input is rejected at the edge with a clear message.
"""
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from .config import settings

Role = Literal["admin", "manager", "creator", "analyst"]
Platform = Literal["Telegram", "LinkedIn"]
ModerationAction = Literal["reply", "hide", "flag", "resolve"]
Decision = Literal["approve", "reject", "changes"]


# ---------------------------------------------------------------- auth -----
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class OtpRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=4, max_length=8)


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(default="", max_length=32)
    password: str = Field(min_length=8, max_length=128)
    role: Role = "creator"


# --------------------------------------------------------------- users -----
class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(default="", max_length=32)
    role: Role = "creator"


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    role: Role | None = None
    account_status: Literal["Active", "Suspended"] | None = None


# ------------------------------------------------------------ accounts -----
class AccountConnect(BaseModel):
    platform: Platform
    handle: str = Field(default="", max_length=120)
    authorization_code: str = Field(min_length=1, description="OAuth 2.0 authorisation code")


class ManualConnect(BaseModel):
    """Connect a platform by pasting an existing token (verified before saving)."""
    access_token: str = Field(min_length=8)
    access_secret: str = Field(default="")
    handle: str = Field(default="", max_length=120)
    external_id: str = Field(default="", max_length=64)
    page_id: str = Field(default="", max_length=64)
    ig_user_id: str = Field(default="", max_length=64)
    author_kind: Literal["person", "organization"] = "person"
    expires_on: str = Field(default="", max_length=16)


# --------------------------------------------------------------- posts -----
class PostCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    caption: str = Field(min_length=1)
    hashtags: str = Field(default="", max_length=400)
    link_url: str = Field(default="", max_length=400)
    platforms: list[Platform] = Field(min_length=1)
    category: str = Field(default="Product", max_length=60)
    campaign: str = Field(default="", max_length=120)
    media_ids: list[int] = Field(default_factory=list)

    @field_validator("link_url")
    @classmethod
    def _valid_link(cls, v: str) -> str:
        if v and not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("Invalid link URL")
        return v

    @field_validator("platforms")
    @classmethod
    def _platforms_known(cls, v: list[str]) -> list[str]:
        for p in v:
            if p not in settings.PLATFORM_LIMITS:
                raise ValueError(f"Unknown platform: {p}")
        return v

    def validate_limits(self) -> None:
        """Raise if the caption exceeds any selected platform's character limit."""
        for p in self.platforms:
            limit = settings.PLATFORM_LIMITS[p]
            if len(self.caption) > limit:
                raise ValueError(
                    f"Character limit exceeded for selected platform: {p} allows {limit}"
                )


class PostUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    caption: str | None = None
    hashtags: str | None = Field(default=None, max_length=400)
    link_url: str | None = Field(default=None, max_length=400)
    platforms: list[Platform] | None = None
    category: str | None = Field(default=None, max_length=60)
    campaign: str | None = Field(default=None, max_length=120)
    change_note: str = Field(default="Edited", max_length=255)


# --------------------------------------------------------------- media -----
class MediaCreate(BaseModel):
    file_name: str = Field(min_length=1, max_length=200)
    file_type: Literal["JPG", "PNG", "MP4", "JPEG"]
    file_size_mb: float = Field(gt=0)
    tags: list[str] = Field(default_factory=list)
    dimensions: str = Field(default="—", max_length=24)

    @field_validator("file_size_mb")
    @classmethod
    def _size_limit(cls, v: float) -> float:
        if v > 25:
            raise ValueError("File size exceeds the allowed limit (25 MB)")
        return v


# ----------------------------------------------------------- approvals -----
class ReviewDecision(BaseModel):
    decision: Decision
    comments: str = Field(default="", max_length=2000)

    @field_validator("comments")
    @classmethod
    def _comments_required(cls, v, info):
        return v

    def enforce_comment_rule(self) -> None:
        if self.decision in ("reject", "changes") and not self.comments.strip():
            raise ValueError("Comments are mandatory for rejection")


# ----------------------------------------------------------- scheduling -----
class ScheduleCreate(BaseModel):
    post_id: int
    account_id: int | None = None
    publish_date: str = Field(description="YYYY-MM-DD")
    publish_time: str = Field(description="HH:MM")
    time_zone: str = Field(default="IST", max_length=16)
    recurrence: Literal["None", "Daily", "Weekly", "Monthly"] = "None"


class ScheduleUpdate(BaseModel):
    account_id: int | None = None
    publish_date: str | None = None
    publish_time: str | None = None
    time_zone: str | None = None
    recurrence: Literal["None", "Daily", "Weekly", "Monthly"] | None = None


# ---------------------------------------------------------- engagement -----
class EngagementReply(BaseModel):
    text: str = Field(min_length=1, description="Reply cannot be empty")


class EngagementModerate(BaseModel):
    action: ModerationAction


# -------------------------------------------------------------- misc -------
class TemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1)
    platforms: list[Platform] = Field(default_factory=lambda: ["Telegram"])


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=255)


class ReportRequest(BaseModel):
    report_type: Literal["performance", "activity", "audit"] = "performance"
    scope: str = Field(default="All accounts", max_length=120)
    date_from: str = Field(description="YYYY-MM-DD")
    date_to: str = Field(description="YYYY-MM-DD")
    export_format: Literal["PDF", "CSV"] = "PDF"

    def enforce_range(self) -> None:
        if self.date_from >= self.date_to:
            raise ValueError("Start date must be before end date")
