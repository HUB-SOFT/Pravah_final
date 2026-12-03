"""Social platform integrations.

Two platforms, both of which publish for real:

    Telegram   a bot token and a channel — no OAuth, no review
    LinkedIn   OAuth 2.0, or an access token pasted from the developer portal

``get_provider()`` returns the live provider whenever the account holds a usable
token, and a clearly-labelled sandbox provider otherwise, so nothing in the app
ever claims a post went out when it did not.
"""
from __future__ import annotations

from ..crypto import decrypt
from .base import Credentials, ProviderError, Provider, PublishRequest, PublishResult
from .linkedin import LinkedInProvider
from .sandbox import SandboxProvider
from .telegram import TelegramProvider

LIVE = {
    "telegram": TelegramProvider(),
    "linkedin": LinkedInProvider(),
}

__all__ = [
    "Credentials", "Provider", "ProviderError", "PublishRequest", "PublishResult",
    "get_provider", "credentials_from_account", "LIVE", "is_live_platform",
    "platform_key",
]


def platform_key(platform: str) -> str:
    return (platform or "").strip().lower()


def is_live_platform(platform: str) -> bool:
    return platform_key(platform) in LIVE


def credentials_from_account(account, db=None) -> Credentials:
    """Decrypt the stored tokens into a provider-ready credentials object."""
    from .. import platform_config

    app = (platform_config.get(db, account.platform) if db is not None
           else {"client_id": "", "client_secret": ""})
    extra = {
        "chat_id": getattr(account, "external_id", "") or "",
        "member_id": getattr(account, "external_id", "") or "",
        "author_kind": getattr(account, "author_kind", "") or "person",
        "app_key": app.get("client_id", ""),
        "app_secret": app.get("client_secret", ""),
    }
    return Credentials(
        access_token=decrypt(getattr(account, "access_token", "")),
        access_secret=decrypt(getattr(account, "token_secret", "")),
        external_id=getattr(account, "external_id", "") or "",
        handle=getattr(account, "account_handle", "") or "",
        extra=extra,
    )


def get_provider(platform: str, account=None, db=None) -> Provider:
    """The live provider when the account can really post, else sandbox.

    App credentials only matter for *starting* a connection; publishing needs
    the account's own token, which is what this checks.
    """
    provider = LIVE.get(platform_key(platform))
    if provider is None:
        return SandboxProvider(platform)
    if account is None:
        return provider
    if account.connection_status != "Connected":
        return SandboxProvider(platform)
    if not decrypt(getattr(account, "access_token", "")):
        return SandboxProvider(platform)
    return provider
