"""LinkedIn publishing through the versioned REST Posts API.

``POST https://api.linkedin.com/rest/posts`` creates a share on a member
profile (``urn:li:person:{id}``) or an organisation page
(``urn:li:organization:{id}``). LinkedIn answers with the new post's URN in the
``x-restli-id`` response header, which is what the public permalink is built
from.

Docs: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api
"""
from __future__ import annotations

import os
from datetime import date

from ..config import settings
from .base import Credentials, ProviderError, PublishRequest, PublishResult
from .http import request

BASE = "https://api.linkedin.com"


def _version_candidates() -> list[str]:
    """API versions to try, newest first.

    LinkedIn retires a version about a year after release and answers anything
    older with "Requested version … is not active". Rather than pin a constant
    that rots, ask for the current month and walk backwards until one is
    accepted. ``LINKEDIN_API_VERSION`` in .env, when set, is tried first.
    """
    configured = (settings.LINKEDIN_VERSION or "").strip()
    out: list[str] = []
    if configured and configured.lower() not in ("auto", ""):
        out.append(configured)

    today = date.today()
    for back in range(0, 15):
        month = today.month - back
        year = today.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        version = f"{year}{month:02d}"
        if version not in out:
            out.append(version)
    return out


def _is_version_error(exc: ProviderError) -> bool:
    text = (exc.message or "").lower()
    return "version" in text and ("not active" in text or "not found" in text
                                  or "invalid" in text)


def _headers(creds: Credentials, version: str) -> dict:
    return {
        "Authorization": f"Bearer {creds.access_token}",
        "X-Restli-Protocol-Version": "2.0.0",
        "LinkedIn-Version": version,
        "Content-Type": "application/json",
    }


class LinkedInProvider:
    platform = "LinkedIn"
    key = "linkedin"
    is_sandbox = False

    def _author(self, creds: Credentials) -> str:
        ident = creds.external_id or creds.extra.get("member_id", "")
        if not ident:
            raise ProviderError(
                "This LinkedIn connection has no member id",
                provider="LinkedIn",
                hint="Reconnect the account so Pravah can read your LinkedIn profile id.",
            )
        if ident.startswith("urn:li:"):
            return ident
        kind = creds.extra.get("author_kind", "person")
        return f"urn:li:{kind}:{ident}"

    def _upload_image(self, creds: Credentials, path: str) -> str:
        """Initialise an image upload, push the bytes, return the image URN."""
        init, _ = request(
            "POST", f"{BASE}/rest/images?action=initializeUpload", provider="LinkedIn",
            headers=_headers(creds, _version_candidates()[0]),
            json={"initializeUploadRequest": {"owner": self._author(creds)}},
        )
        value = (init.get("value") or {})
        upload_url, image_urn = value.get("uploadUrl"), value.get("image")
        if not (upload_url and image_urn):
            raise ProviderError("LinkedIn did not return an upload URL",
                                provider="LinkedIn", raw=init)
        with open(path, "rb") as fh:
            payload = fh.read()
        request("PUT", upload_url, provider="LinkedIn",
                headers={"Authorization": f"Bearer {creds.access_token}",
                         "Content-Type": "application/octet-stream"},
                content=payload)
        return image_urn

    def publish(self, req: PublishRequest, creds: Credentials) -> PublishResult:
        body = {
            "author": self._author(creds),
            "commentary": (req.text or "").strip()[:3000],
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }

        if req.image_path and os.path.isfile(req.image_path):
            try:
                image_urn = self._upload_image(creds, req.image_path)
                body["content"] = {"media": {"id": image_urn, "altText": req.title[:200]}}
            except ProviderError:
                # A text post is better than no post: continue without the image.
                pass
        elif req.link_url:
            body["content"] = {"article": {
                "source": req.link_url,
                "title": (req.title or req.link_url)[:200],
            }}

        # Try the newest API version first; step back if LinkedIn has retired it.
        last_error: ProviderError | None = None
        headers: dict = {}
        for version in _version_candidates():
            try:
                _, headers = request("POST", f"{BASE}/rest/posts", provider="LinkedIn",
                                     headers=_headers(creds, version), json=body)
                last_error = None
                break
            except ProviderError as exc:
                if not _is_version_error(exc):
                    raise
                last_error = exc
        if last_error is not None:
            raise last_error
        urn = headers.get("x-restli-id") or headers.get("X-RestLi-Id") or ""
        permalink = (f"https://www.linkedin.com/feed/update/{urn}/" if urn else "")
        return PublishResult(remote_id=urn, permalink=permalink,
                             provider=self.platform, raw={"urn": urn})

    def verify(self, creds: Credentials) -> dict:
        body, _ = request("GET", f"{BASE}/v2/userinfo", provider="LinkedIn",
                          headers={"Authorization": f"Bearer {creds.access_token}"})
        name = body.get("name") or " ".join(
            filter(None, [body.get("given_name"), body.get("family_name")])
        )
        return {
            "ok": True,
            "handle": name or creds.handle,
            "external_id": str(body.get("sub", creds.external_id)),
            "followers": 0,
            "profile_url": "https://www.linkedin.com/in/me/",
            "detail": f"Signed in as {name or 'your LinkedIn profile'} — ready to publish.",
        }
