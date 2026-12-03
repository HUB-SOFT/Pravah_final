"""LinkedIn sign-in (OAuth 2.0, three-legged).

Telegram needs no handshake at all — a bot token and a channel name are enough,
and those are collected in the setup panel.

``GET  /api/accounts/oauth/linkedin/start``     → 302 to LinkedIn
``GET  /api/accounts/oauth/linkedin/callback``  → exchange, store, close popup

The callback renders a small page that reports back to the window that opened
it, so the app refreshes without losing its place. The user's identity travels
in a signed, short-lived ``state`` token — never in the clear.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import platform_config
from .config import settings
from .crypto import encrypt
from .integrations.base import ProviderError
from .integrations.http import request
from .models import SocialAccount, User
from .util import tmp_code

_STATE_TTL_MIN = 15

_DISPLAY = {"linkedin": "LinkedIn", "telegram": "Telegram"}


def redirect_uri(platform: str) -> str:
    return f"{settings.PUBLIC_BASE_URL}/api/accounts/oauth/{platform}/callback"


def make_state(user_id: int, platform: str) -> str:
    return jwt.encode(
        {"sub": str(user_id), "platform": platform, "n": secrets.token_hex(6),
         "exp": datetime.now(timezone.utc) + timedelta(minutes=_STATE_TTL_MIN)},
        settings.SECRET_KEY, algorithm=settings.ALGORITHM,
    )


def read_state(state: str) -> dict:
    try:
        return jwt.decode(state, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        raise ProviderError("This authorisation link has expired — please start again.",
                            hint="Close the window and click Connect again.")


# ------------------------------------------------------------------ start ---
def authorize_url(db, platform: str, user_id: int) -> str:
    p = platform.lower()
    if p != "linkedin":
        raise ProviderError(
            f"{platform} does not need a sign-in window",
            hint="Enter the bot token and channel in the setup panel instead.",
        )

    creds = platform_config.get(db, "LinkedIn")
    if not creds["client_id"] or not creds["client_secret"]:
        raise ProviderError(
            "LinkedIn is not set up yet",
            hint="Open Accounts, click Set up LinkedIn, and add the client ID and secret.",
        )

    return "https://www.linkedin.com/oauth/v2/authorization?" + urlencode({
        "response_type": "code",
        "client_id": creds["client_id"],
        "redirect_uri": redirect_uri(p),
        "state": make_state(user_id, p),
        "scope": "openid profile w_member_social",
    })


# --------------------------------------------------------------- callback ---
def upsert(db: Session, *, platform: str, user: User, handle: str, token: str,
           external_id: str = "", followers: int = 0, expiry_days: int = 60,
           scopes: str = "", author_kind: str = "person") -> SocialAccount:
    account = db.scalar(select(SocialAccount).where(
        SocialAccount.platform == platform, SocialAccount.user_id == user.id))
    if account is None:
        account = db.scalar(select(SocialAccount).where(SocialAccount.platform == platform))
    if account is None:
        account = SocialAccount(code=tmp_code(), user_id=user.id, platform=platform,
                                account_handle=handle)
        db.add(account)
        db.flush()
        account.code = f"A-{account.id:02d}"

    account.account_handle = handle or account.account_handle
    account.access_token = encrypt(token)
    account.external_id = external_id or account.external_id
    account.author_kind = author_kind
    account.followers = int(followers or 0)
    account.scopes = scopes or account.scopes
    account.connection_status = "Connected"
    account.auto_publish = True
    account.is_sandbox = False
    account.token_expiry = (
        datetime.now(timezone.utc) + timedelta(days=expiry_days)
    ).strftime("%Y-%m-%d")
    account.last_checked_at = datetime.now(timezone.utc)
    account.last_error = ""
    return account


def exchange(db: Session, platform: str, code: str, state: str | None,
             verifier: str = "") -> SocialAccount:
    """Swap LinkedIn's authorisation code for an access token."""
    if platform.lower() != "linkedin":
        raise ProviderError(f"{platform} does not use a sign-in window")

    payload = read_state(state or "")
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise ProviderError("The account that started this connection no longer exists")

    app = platform_config.get(db, "LinkedIn")
    body, _ = request(
        "POST", "https://www.linkedin.com/oauth/v2/accessToken", provider="LinkedIn",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "authorization_code", "code": code,
              "redirect_uri": redirect_uri("linkedin"),
              "client_id": app["client_id"],
              "client_secret": app["client_secret"]},
    )
    token = body.get("access_token", "")
    if not token:
        raise ProviderError("LinkedIn did not return an access token",
                            provider="LinkedIn", raw=body)

    profile, _ = request("GET", "https://api.linkedin.com/v2/userinfo", provider="LinkedIn",
                         headers={"Authorization": f"Bearer {token}"})
    name = profile.get("name") or " ".join(
        filter(None, [profile.get("given_name"), profile.get("family_name")]))
    days = max(1, int(body.get("expires_in", 5_184_000)) // 86400)
    return upsert(db, platform="LinkedIn", user=user, handle=name or "LinkedIn",
                  token=token, external_id=str(profile.get("sub", "")),
                  expiry_days=days, scopes="w_member_social")


def callback_page(ok: bool, platform: str, message: str) -> str:
    """The page shown inside the sign-in popup when the handshake finishes."""
    platform = _DISPLAY.get(platform.lower(), platform)
    status = "connected" if ok else "failed"
    safe_msg = (message or "").replace("<", "&lt;").replace(">", "&gt;")
    colour = "#0F9D58" if ok else "#D92D20"
    icon = "✓" if ok else "!"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Pravah · {platform}</title>
<style>
 body{{margin:0;height:100vh;display:grid;place-items:center;background:#F5F6F8;
  font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;color:#111827}}
 .card{{background:#fff;border:1px solid #E4E7EC;border-radius:16px;padding:28px 32px;
  box-shadow:0 12px 32px -12px rgba(16,24,40,.18);max-width:390px;text-align:center}}
 .dot{{width:44px;height:44px;border-radius:50%;display:grid;place-items:center;margin:0 auto 14px;
  color:#fff;font-size:20px;font-weight:700;background:{colour}}}
 h1{{font-size:16px;margin:0 0 6px}}p{{font-size:13px;color:#6B7280;margin:0;line-height:1.55}}
</style></head><body>
<div class="card"><div class="dot">{icon}</div>
<h1>{platform} {'connected' if ok else 'could not be connected'}</h1>
<p>{safe_msg}</p></div>
<script>
try {{
  if (window.opener) {{
    window.opener.postMessage({{ type: 'pravah-oauth', status: '{status}',
      platform: '{platform}', message: {message!r} }}, '*');
  }}
}} catch (e) {{}}
setTimeout(function () {{ window.close(); }}, {1400 if ok else 6000});
</script></body></html>"""
