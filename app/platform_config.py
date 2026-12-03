"""Platform app credentials, stored in the database.

A non-technical user should never have to edit a file to start publishing. The
two values each platform needs (a client id and a secret) are collected by the
setup wizard in the app, encrypted, and stored here.

Values in ``.env`` still work as a fallback for anyone who prefers them — the
database always wins, so a workspace can be configured entirely from the UI.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .crypto import decrypt, encrypt
from .models import PlatformConfig

# What each platform asks for, in words a non-technical person can follow.
# Every entry drives the same guided panel on the Accounts page.
FIELDS = {
    "Telegram": {
        "id_label": "Channel",
        "secret_label": "Bot token",
        "id_hint": "The channel's public link name, for example @yourchannel",
        "secret_hint": "The token @BotFather sent you, starting with a number",
        "console": "https://t.me/BotFather",
        "console_name": "Telegram",
        "permissions": "",
        "redirect_hint": "",
        "note": "Message @BotFather, send /newbot, and copy the token it replies with. "
                "Then add the bot to your channel as an administrator with “Post messages”.",
        "needs": "A Telegram channel you own",
        "minutes": "2 minutes",
        "docs": "https://core.telegram.org/bots/tutorial",
        "instant": True,
    },
    "LinkedIn": {
        "id_label": "Client ID",
        "secret_label": "Client secret",
        "id_hint": "Found on your LinkedIn app's Auth tab",
        "secret_hint": "Primary Client Secret, on the same tab",
        "console": "https://www.linkedin.com/developers/apps/new",
        "console_name": "LinkedIn for Developers",
        "permissions": "Share on LinkedIn, and Sign In with LinkedIn using OpenID Connect",
        "redirect_hint": "the Auth tab, under “Authorized redirect URLs for your app”",
        "note": "Creating an app needs a LinkedIn Page — any page you administer will do. "
                "If signing in gives trouble, the Auth tab also has an OAuth 2.0 token "
                "generator you can paste from instead.",
        "needs": "A LinkedIn account, and a Page you administer",
        "minutes": "3 minutes",
        "docs": "https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/share-on-linkedin",
        "instant": False,
    },
}


def _env(platform: str) -> tuple[str, str]:
    if platform.lower() == "linkedin":
        return settings.LINKEDIN_CLIENT_ID, settings.LINKEDIN_CLIENT_SECRET
    return "", ""


def _row(db: Session, platform: str) -> PlatformConfig | None:
    if db is None:
        return None
    return db.scalar(select(PlatformConfig).where(PlatformConfig.platform == platform))


def get(db: Session | None, platform: str) -> dict:
    """Resolve the credentials for a platform: database first, then .env."""
    row = _row(db, platform)
    if row and row.client_id and decrypt(row.client_secret):
        return {
            "client_id": row.client_id,
            "client_secret": decrypt(row.client_secret),
            "source": "workspace",
            "extra": row.extra or "",
        }
    env_id, env_secret = _env(platform)
    if env_id and env_secret:
        return {"client_id": env_id, "client_secret": env_secret,
                "source": "environment", "extra": ""}
    return {"client_id": "", "client_secret": "", "source": "none", "extra": ""}


def configured(db: Session | None, platform: str) -> bool:
    creds = get(db, platform)
    return bool(creds["client_id"] and creds["client_secret"])


def save(db: Session, platform: str, client_id: str, client_secret: str,
         extra: str = "") -> PlatformConfig:
    row = _row(db, platform)
    if row is None:
        row = PlatformConfig(platform=platform, client_id="", client_secret="")
        db.add(row)
    row.client_id = (client_id or "").strip()
    if client_secret:
        row.client_secret = encrypt(client_secret.strip())
    row.extra = extra or ""
    row.enabled = True
    db.commit()
    db.refresh(row)
    return row


def clear(db: Session, platform: str) -> None:
    row = _row(db, platform)
    if row is not None:
        db.delete(row)
        db.commit()


def status(db: Session | None, platform: str) -> dict:
    """What the UI needs to describe this platform's setup state."""
    creds = get(db, platform)
    return {
        "platform": platform,
        "configured": bool(creds["client_id"] and creds["client_secret"]),
        "source": creds["source"],
        "client_id_hint": (creds["client_id"][:6] + "…") if creds["client_id"] else "",
        "from_env": creds["source"] == "environment",
        **FIELDS.get(platform, {}),
    }
