"""Provider contract shared by every social integration.

Each provider is a small, synchronous adapter around one platform's public
API. The scheduler calls them from a worker thread, so blocking HTTP here is
fine and keeps the code easy to read and unit-test.

A provider never raises for expected failures — it raises :class:`ProviderError`
carrying a human-readable message that the UI can show verbatim.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class ProviderError(Exception):
    """A publish/verify failure that should be shown to the user as-is."""

    def __init__(self, message: str, *, status: int = 0, provider: str = "",
                 hint: str = "", raw: Any = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.provider = provider
        self.hint = hint
        self.raw = raw


@dataclass
class Credentials:
    """Everything a provider needs to act on behalf of one connected account."""

    access_token: str = ""
    access_secret: str = ""          # OAuth 1.0a token secret (X)
    external_id: str = ""            # page id / member urn / ig user id
    handle: str = ""
    extra: dict[str, str] = field(default_factory=dict)


@dataclass
class PublishRequest:
    text: str
    link_url: str = ""
    image_url: str = ""              # publicly reachable image URL
    image_path: str = ""             # local file path, when the provider uploads bytes
    title: str = ""


@dataclass
class PublishResult:
    remote_id: str
    permalink: str = ""
    provider: str = ""
    raw: dict | None = None
    notes: str = ""


class Provider(Protocol):
    """Structural type implemented by every module in this package."""

    platform: str
    key: str
    is_sandbox: bool

    def publish(self, req: PublishRequest, creds: Credentials) -> PublishResult:
        ...

    def verify(self, creds: Credentials) -> dict:
        ...


def compose_text(req: PublishRequest) -> str:
    """Platform-safe text: the caption with the link appended when needed."""
    text = (req.text or "").strip()
    if req.link_url and req.link_url not in text:
        text = f"{text}\n\n{req.link_url}".strip()
    return text
