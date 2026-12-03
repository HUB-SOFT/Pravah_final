"""Thin HTTP helpers with platform-shaped error messages."""
from __future__ import annotations

from typing import Any

import httpx

from ..config import settings
from .base import ProviderError


def _message_from(body: Any, fallback: str) -> str:
    """Pull the most useful sentence out of a provider error payload."""
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("detail") or fallback)
        if isinstance(err, str):
            return err
        for key in ("description", "message", "detail", "error_description", "title"):
            if body.get(key):
                return str(body[key])
    return fallback


def _json(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except ValueError:
        return {"raw": resp.text[:500]}


def request(method: str, url: str, *, provider: str, headers: dict | None = None,
            params: dict | None = None, data: dict | None = None,
            json: dict | None = None, files: dict | None = None,
            content: bytes | None = None) -> tuple[dict, dict]:
    """Perform one call and return ``(parsed_body, response_headers)``.

    Any non-2xx response becomes a :class:`ProviderError` with the provider's
    own wording, so the user reads "Invalid OAuth access token" rather than
    "HTTP 400".
    """
    try:
        resp = httpx.request(
            method, url, headers=headers, params=params, data=data, json=json,
            files=files, content=content, timeout=settings.HTTP_TIMEOUT_SECONDS,
            follow_redirects=True,
        )
    except httpx.TimeoutException:
        raise ProviderError(
            f"{provider} did not respond in time",
            provider=provider,
            hint="The platform may be slow or unreachable. Check your internet connection and try again.",
        )
    except httpx.HTTPError as exc:
        raise ProviderError(
            f"Could not reach {provider}: {exc.__class__.__name__}",
            provider=provider,
            hint="Check the network connection of the machine running Pravah.",
        )

    body = _json(resp)
    if resp.status_code >= 400:
        raise ProviderError(
            _message_from(body, f"{provider} rejected the request (HTTP {resp.status_code})"),
            status=resp.status_code,
            provider=provider,
            raw=body,
        )
    return (body if isinstance(body, dict) else {"data": body}), dict(resp.headers)
