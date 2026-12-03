"""Symmetric encryption for OAuth tokens at rest.

Tokens are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) using a key
derived from the application secret, so a copied ``pravah.db`` does not leak
usable platform credentials. Values carry an ``enc:v1:`` marker; anything
without it is treated as plaintext (legacy rows from the demo build).
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from .config import settings

_PREFIX = "enc:v1:"


def _fernet() -> Fernet:
    digest = hashlib.sha256(f"pravah-token-key::{settings.SECRET_KEY}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(value: str | None) -> str:
    if not value:
        return ""
    return _PREFIX + _fernet().encrypt(value.encode()).decode()


def decrypt(value: str | None) -> str:
    if not value:
        return ""
    if value.startswith(_PREFIX):
        try:
            return _fernet().decrypt(value[len(_PREFIX):].encode()).decode()
        except InvalidToken:
            return ""
    # Legacy/plaintext value (e.g. a token pasted by hand in the demo build).
    if value.startswith("enc:"):
        return ""
    return value


def masked(value: str | None) -> str:
    """A safe representation for API responses — never the real token."""
    raw = decrypt(value)
    if not raw:
        return ""
    if len(raw) <= 8:
        return "•" * len(raw)
    return f"{raw[:4]}{'•' * 8}{raw[-4:]}"
