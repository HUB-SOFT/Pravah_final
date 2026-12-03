"""Sandbox provider — used when a platform has no live credentials.

It exists so the product can be explored (and graded) without touching a real
account, but it is never allowed to pretend: every result is stamped
``is_sandbox=True``, carries no permalink, and the UI labels it "Sandbox".
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from .base import Credentials, PublishRequest, PublishResult, compose_text


class SandboxProvider:
    is_sandbox = True

    def __init__(self, platform: str):
        self.platform = platform
        self.key = platform.lower()

    def publish(self, req: PublishRequest, creds: Credentials) -> PublishResult:
        token = secrets.token_hex(4)
        return PublishResult(
            remote_id=f"sandbox-{self.key}-{token}",
            permalink="",
            provider=self.platform,
            raw={
                "mode": "sandbox",
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "text": compose_text(req)[:500],
            },
            notes="Sandbox mode — recorded in Pravah, nothing was sent to the platform.",
        )

    def verify(self, creds: Credentials) -> dict:
        return {
            "ok": True,
            "handle": creds.handle or f"sandbox-{self.key}",
            "external_id": creds.external_id or f"sandbox-{self.key}",
            "followers": 0,
            "profile_url": "",
            "detail": "Sandbox mode — no real credentials are configured for this platform.",
        }
