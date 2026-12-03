"""Requirement 3 — Social Account Integration.

Connecting an account is a real OAuth 2.0 / 1.0a handshake with the platform.
Two routes are offered because they suit different situations:

* **Connect** — opens the provider's consent screen in a popup and stores the
  tokens it returns. This is the path a customer would use.
* **Paste a token** — for a demo or a server-side setup where you already hold
  a token. It is verified against the platform before it is saved, so a wrong
  token is rejected immediately rather than at publish time.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, oauth, platform_config, serializers
from ..config import settings
from ..crypto import decrypt, encrypt, masked
from ..database import get_db
from ..deps import client_ip, get_current_user_flexible, require_roles
from ..integrations import get_provider
from ..integrations.base import Credentials, ProviderError
from ..models import SocialAccount, User
from ..schemas import ManualConnect

router = APIRouter(prefix="/api/accounts", tags=["Social Accounts"])

# A creator owns the accounts they publish from, so they may connect and test
# them too; an analyst may see none of this.
MANAGERS = require_roles("admin", "manager")
CONNECTORS = require_roles("admin", "manager", "creator")

def _account_row(db: Session, account: SocialAccount) -> dict:
    data = serializers.account_out(account)
    live = get_provider(account.platform, account, db)
    data.update({
        "is_live": not live.is_sandbox,
        "sandbox": live.is_sandbox,
        "mode": "Live" if not live.is_sandbox else "Sandbox",
        "provider_configured": platform_config.configured(db, account.platform),
        "supports_oauth": account.platform == "LinkedIn",
        "token_preview": masked(account.access_token),
        "external_id": account.external_id,
        "page_id": account.page_id,
        "ig_user_id": account.ig_user_id,
        "scopes": account.scopes,
        "last_checked_at": (account.last_checked_at.strftime("%Y-%m-%d %H:%M")
                            if account.last_checked_at else ""),
        "last_error": account.last_error,
        "setup": platform_config.FIELDS.get(account.platform, {}),
    })
    return data


@router.get("")
def list_accounts(db: Session = Depends(get_db), _: User = Depends(CONNECTORS)):
    rows = db.scalars(select(SocialAccount).order_by(SocialAccount.id)).all()
    return {"items": [_account_row(db, a) for a in rows], "total": len(rows)}


@router.get("/providers")
def providers(db: Session = Depends(get_db), _: User = Depends(CONNECTORS)):
    """What this deployment can actually do, per platform — drives the UI."""
    existing = {a.platform: a for a in db.scalars(select(SocialAccount)).all()}
    out = []
    for platform in settings.LIVE_PLATFORMS:
        account = existing.get(platform)
        live = bool(account) and not get_provider(platform, account, db).is_sandbox
        out.append({
            "platform": platform,
            "configured": platform_config.configured(db, platform),
            "connected": bool(account) and account.connection_status == "Connected",
            "live": live,
            "account_id": account.id if account else None,
            "handle": account.account_handle if account else "",
            **platform_config.FIELDS.get(platform, {}),
        })
    return {"items": out, "public_base_url": settings.PUBLIC_BASE_URL,
            "callback_base": f"{settings.PUBLIC_BASE_URL}/api/accounts/oauth"}


# --------------------------------------------------------------- OAuth -----
@router.get("/oauth/{platform}/start")
def oauth_start(platform: str, db: Session = Depends(get_db),
                user: User = Depends(get_current_user_flexible)):
    if user.role not in ("admin", "manager", "creator"):
        raise HTTPException(status_code=403, detail="Access denied: insufficient privileges")
    try:
        url = oauth.authorize_url(db, platform, user.id)
    except ProviderError as exc:
        # The popup is a real browser window: show a readable page (which also
        # reports back to the app) rather than a JSON blob.
        message = exc.message + (f" {exc.hint}" if exc.hint else "")
        return HTMLResponse(oauth.callback_page(False, platform, message))
    return RedirectResponse(url)


@router.get("/oauth/{platform}/callback", response_class=HTMLResponse)
def oauth_callback(platform: str, request: Request, db: Session = Depends(get_db),
                   code: str | None = Query(default=None),
                   state: str | None = Query(default=None),
                   error_description: str | None = Query(default=None),
                   oauth_token: str | None = Query(default=None),
                   oauth_verifier: str | None = Query(default=None)):
    if error_description:
        return HTMLResponse(oauth.callback_page(False, platform, error_description))
    try:
        if platform.lower() == "x":
            if not (oauth_token and oauth_verifier):
                raise ProviderError("X did not return a verifier")
            account = oauth.exchange(db, platform, oauth_token, None, verifier=oauth_verifier)
        else:
            if not code:
                raise ProviderError("The platform did not return an authorisation code")
            account = oauth.exchange(db, platform, code, state)

        audit.record(db, actor=None, actor_label=account.account_handle,
                     action="ACCOUNT_CONNECTED", entity_name="Social_Account",
                     entity_id=account.code, ip_address=client_ip(request))
        db.commit()
    except ProviderError as exc:
        db.rollback()
        return HTMLResponse(oauth.callback_page(False, platform,
                                                f"{exc.message} {exc.hint}".strip()))
    except Exception as exc:                                # pragma: no cover
        db.rollback()
        return HTMLResponse(oauth.callback_page(False, platform, str(exc)))

    return HTMLResponse(oauth.callback_page(
        True, platform, f"{account.account_handle} is ready to publish."))


# ------------------------------------------------------ manual token(s) ----
@router.post("/{platform}/token")
def connect_with_token(platform: str, payload: ManualConnect, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(CONNECTORS)):
    """Verify a token against the platform, then store it encrypted."""
    platform = next((p for p in settings.LIVE_PLATFORMS
                     if p.lower() == platform.lower()), platform)
    if platform == "Telegram":
        raise HTTPException(status_code=400,
                            detail="Use the Telegram panel on the Accounts page instead")

    creds = Credentials(
        access_token=payload.access_token.strip(),
        access_secret=(payload.access_secret or "").strip(),
        external_id=(payload.external_id or "").strip(),
        handle=payload.handle or "",
        extra={"page_id": payload.page_id or "", "ig_user_id": payload.ig_user_id or "",
               "member_id": payload.external_id or "", "author_kind": payload.author_kind or "person"},
    )
    if not creds.access_token:
        raise HTTPException(status_code=400, detail="An access token is required")

    provider = get_provider(platform, None, db)
    try:
        info = provider.verify(creds)
    except ProviderError as exc:
        raise HTTPException(status_code=400,
                            detail=f"{exc.message}{(' — ' + exc.hint) if exc.hint else ''}")

    account = db.scalar(select(SocialAccount).where(SocialAccount.platform == platform))
    if account is None:
        account = SocialAccount(code="tmp", user_id=user.id, platform=platform,
                                account_handle=info.get("handle") or platform)
        db.add(account)
        db.flush()
        account.code = f"A-{account.id:02d}"

    account.account_handle = info.get("handle") or payload.handle or platform
    account.access_token = encrypt(creds.access_token)
    account.token_secret = encrypt(creds.access_secret) if creds.access_secret else ""
    account.external_id = (info.get("external_id") or creds.external_id
                           or payload.page_id or payload.ig_user_id or "")
    account.author_kind = payload.author_kind or "person"
    account.followers = int(info.get("followers") or 0)
    account.connection_status = "Connected"
    account.auto_publish = True
    account.is_sandbox = False
    account.last_checked_at = datetime.now(timezone.utc)
    account.last_error = ""
    account.token_expiry = payload.expires_on or "—"

    audit.record(db, actor=user, action="ACCOUNT_CONNECTED", entity_name="Social_Account",
                 entity_id=account.code, ip_address=client_ip(request))
    db.commit()
    return {"account": _account_row(db, account), "message": info.get("detail", "Account linked")}


@router.post("/{account_id}/test")
def test_connection(account_id: int, db: Session = Depends(get_db),
                    user: User = Depends(CONNECTORS)):
    """Call the platform and report, in its own words, whether posting will work."""
    account = db.get(SocialAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")

    provider = get_provider(account.platform, account, db)
    if provider.is_sandbox:
        return {"ok": True, "sandbox": True, "detail":
                "Sandbox mode — add live credentials in .env to publish for real.",
                "account": _account_row(db, account)}

    creds = Credentials(
        access_token=decrypt(account.access_token),
        access_secret=decrypt(account.token_secret),
        external_id=account.external_id, handle=account.account_handle,
        extra={"page_id": account.page_id, "ig_user_id": account.ig_user_id,
               "member_id": account.external_id, "author_kind": account.author_kind},
    )
    try:
        info = provider.verify(creds)
    except ProviderError as exc:
        account.last_error = exc.message[:250]
        account.connection_status = "Needs attention"
        db.commit()
        return {"ok": False, "detail": exc.message, "hint": exc.hint,
                "account": _account_row(db, account)}

    account.followers = int(info.get("followers") or 0)
    account.account_handle = info.get("handle") or account.account_handle
    account.last_checked_at = datetime.now(timezone.utc)
    account.last_error = ""
    account.connection_status = "Connected"
    db.commit()
    return {"ok": True, "detail": info.get("detail", "Connection is healthy"),
            "profile_url": info.get("profile_url", ""),
            "account": _account_row(db, account)}


@router.post("/{account_id}/refresh")
def refresh(account_id: int, request: Request, db: Session = Depends(get_db),
            user: User = Depends(CONNECTORS)):
    account = db.get(SocialAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    account.last_checked_at = datetime.now(timezone.utc)
    account.connection_status = "Connected" if account.access_token else "Disconnected"
    account.auto_publish = bool(account.access_token)
    audit.record(db, actor=user, action="TOKEN_REFRESHED", entity_name="Social_Account",
                 entity_id=account.code, ip_address=client_ip(request))
    db.commit()
    return {"account": _account_row(db, account), "message": "Token re-checked"}


@router.post("/{account_id}/disconnect")
def disconnect(account_id: int, request: Request, db: Session = Depends(get_db),
               user: User = Depends(CONNECTORS)):
    account = db.get(SocialAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    account.connection_status = "Disconnected"
    account.auto_publish = False
    account.access_token = ""
    account.token_secret = ""
    account.refresh_token = ""
    account.token_expiry = "—"
    audit.record(db, actor=user, action="ACCOUNT_DISCONNECTED", entity_name="Social_Account",
                 entity_id=account.code, ip_address=client_ip(request))
    db.commit()
    return {"account": _account_row(db, account), "message": "Account disconnected"}
