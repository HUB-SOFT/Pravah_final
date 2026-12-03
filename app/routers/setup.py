"""In-app setup for the platform apps.

Everything a non-technical user needs is collected here, in the browser: the
two values each platform issues (an id and a secret). They are stored encrypted
against the workspace, so nothing has to be typed into a file or a terminal.

    GET    /api/setup            what each platform needs, and its state
    POST   /api/setup/{platform} save the id + secret (verified for shape)
    DELETE /api/setup/{platform} forget them
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import audit, oauth, platform_config
from ..config import settings
from ..database import get_db
from ..deps import client_ip, require_roles
from ..integrations import get_provider
from ..integrations.base import Credentials, ProviderError
from ..models import SocialAccount, User

router = APIRouter(prefix="/api/setup", tags=["Setup"])

SETUP_ROLES = require_roles("admin", "manager", "creator")


class CredentialsIn(BaseModel):
    client_id: str = Field(min_length=4, max_length=200,
                           description="App ID / client ID / API key")
    client_secret: str = Field(min_length=8, max_length=400,
                               description="App secret / client secret")


@router.get("")
def overview(db: Session = Depends(get_db), _: User = Depends(SETUP_ROLES)):
    items = [platform_config.status(db, p) for p in settings.LIVE_PLATFORMS]
    return {
        "items": items,
        "public_base_url": settings.PUBLIC_BASE_URL,
        "redirect_base": f"{settings.PUBLIC_BASE_URL}/api/accounts/oauth",
        "all_ready": all(i["configured"] for i in items),
        "any_ready": any(i["configured"] for i in items),
    }


@router.post("/{platform}")
def save_credentials(platform: str, payload: CredentialsIn, request: Request,
                     db: Session = Depends(get_db), user: User = Depends(SETUP_ROLES)):
    name = next((p for p in settings.LIVE_PLATFORMS if p.lower() == platform.lower()), None)
    if name is None:
        raise HTTPException(status_code=404, detail="That platform cannot be set up")

    if not payload.client_id.strip() or not payload.client_secret.strip():
        raise HTTPException(status_code=400, detail="Both values are required")

    # Telegram needs no sign-in step: the bot token and channel are the whole
    # connection, so verify them now and finish the job here.
    if name == "Telegram":
        creds = Credentials(access_token=payload.client_secret.strip(),
                            external_id=payload.client_id.strip(),
                            handle=payload.client_id.strip())
        provider = get_provider("Telegram")
        try:
            info = provider.verify(creds)
        except ProviderError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"{exc.message}{(' — ' + exc.hint) if exc.hint else ''}",
            )
        platform_config.save(db, name, payload.client_id, payload.client_secret)
        account = oauth.upsert(
            db, platform="Telegram", user=user, handle=info.get("handle") or payload.client_id,
            token=payload.client_secret.strip(),
            external_id=info.get("external_id") or payload.client_id.strip(),
            expiry_days=3650, scopes="sendMessage",
        )
        audit.record(db, actor=user, action="ACCOUNT_CONNECTED", entity_name="Social_Account",
                     entity_id=account.code, ip_address=client_ip(request))
        db.commit()
        return {
            "saved": True, "connected": True, "platform": name,
            "status": platform_config.status(db, name),
            "account_id": account.id,
            "message": info.get("detail") or f"{name} is connected and ready to post.",
        }

    platform_config.save(db, name, payload.client_id, payload.client_secret)
    audit.record(db, actor=user, action="PLATFORM_CONFIGURED", entity_name="PlatformConfig",
                 entity_id=name, ip_address=client_ip(request))
    db.commit()

    return {
        "saved": True, "connected": False, "platform": name,
        "status": platform_config.status(db, name),
        "redirect_url": f"{settings.PUBLIC_BASE_URL}/api/accounts/oauth/{name.lower()}/callback",
        "message": f"{name} is set up. Now click Connect to sign in.",
    }


@router.delete("/{platform}")
def forget_credentials(platform: str, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(SETUP_ROLES)):
    name = next((p for p in settings.LIVE_PLATFORMS if p.lower() == platform.lower()), None)
    if name is None:
        raise HTTPException(status_code=404, detail="Unknown platform")
    platform_config.clear(db, name)
    audit.record(db, actor=user, action="PLATFORM_FORGOTTEN", entity_name="PlatformConfig",
                 entity_id=name, ip_address=client_ip(request))
    db.commit()
    return {"removed": True, "platform": name}
