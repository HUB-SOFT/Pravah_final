"""Telegram channel publishing through the Bot API.

The simplest real integration there is: no OAuth, no redirect URL, no review.
You create a bot with @BotFather, add it to a channel as an administrator, and
paste two values into Pravah — the bot token and the channel.

Publishing is ``POST https://api.telegram.org/bot<token>/sendMessage`` (or
``sendPhoto`` when the post carries an image). The reply carries the message id
and the channel username, which together give the public link
``https://t.me/<channel>/<message_id>``.

Docs: https://core.telegram.org/bots/api#sendmessage
"""
from __future__ import annotations

import os

from ..config import settings
from .base import Credentials, ProviderError, PublishRequest, PublishResult, compose_text
from .http import request

API = "https://api.telegram.org"
MAX_TEXT = 4096


class TelegramProvider:
    platform = "Telegram"
    key = "telegram"
    is_sandbox = False

    def _url(self, creds: Credentials, method: str) -> str:
        token = (creds.access_token or "").strip()
        if not token:
            raise ProviderError(
                "No bot token for this channel",
                provider="Telegram",
                hint="Open Accounts → Set up Telegram and paste the token from @BotFather.",
            )
        return f"{API}/bot{token}/{method}"

    @staticmethod
    def _chat(creds: Credentials) -> str:
        chat = (creds.external_id or creds.extra.get("chat_id") or "").strip()
        if not chat:
            raise ProviderError(
                "No channel is linked to this bot",
                provider="Telegram",
                hint="Add the channel name, for example @yourchannel, when you set up Telegram.",
            )
        return chat

    @staticmethod
    def _unwrap(body: dict, provider: str = "Telegram") -> dict:
        if not body.get("ok", False):
            raise ProviderError(
                body.get("description") or "Telegram rejected the request",
                status=int(body.get("error_code") or 0),
                provider=provider,
                raw=body,
            )
        return body.get("result") or {}

    def publish(self, req: PublishRequest, creds: Credentials) -> PublishResult:
        chat = self._chat(creds)
        text = compose_text(req)[:MAX_TEXT]

        if req.image_path and os.path.isfile(req.image_path):
            with open(req.image_path, "rb") as fh:
                payload = fh.read()
            body, _ = request(
                "POST", self._url(creds, "sendPhoto"), provider="Telegram",
                data={"chat_id": chat, "caption": text[:1024]},
                files={"photo": (os.path.basename(req.image_path), payload)},
            )
        elif req.image_url:
            body, _ = request(
                "POST", self._url(creds, "sendPhoto"), provider="Telegram",
                json={"chat_id": chat, "photo": req.image_url, "caption": text[:1024]},
            )
        else:
            body, _ = request(
                "POST", self._url(creds, "sendMessage"), provider="Telegram",
                json={"chat_id": chat, "text": text, "disable_web_page_preview": False},
            )

        result = self._unwrap(body)
        message_id = str(result.get("message_id") or "")
        channel = (result.get("chat") or {}).get("username") or chat.lstrip("@")
        permalink = (f"https://t.me/{channel}/{message_id}"
                     if message_id and channel and not str(channel).startswith("-") else "")
        return PublishResult(remote_id=message_id, permalink=permalink,
                             provider=self.platform, raw=result)

    def verify(self, creds: Credentials) -> dict:
        me = self._unwrap(request("GET", self._url(creds, "getMe"),
                                  provider="Telegram")[0])
        chat_id = self._chat(creds)
        chat = self._unwrap(request("GET", self._url(creds, "getChat"),
                                    provider="Telegram",
                                    params={"chat_id": chat_id})[0])
        username = chat.get("username") or ""
        title = chat.get("title") or chat.get("first_name") or chat_id
        return {
            "ok": True,
            "handle": f"@{username}" if username else title,
            "external_id": str(chat.get("id") or chat_id),
            "followers": 0,
            "profile_url": f"https://t.me/{username}" if username else "",
            "detail": (f"Bot @{me.get('username', 'bot')} can post to “{title}”."),
        }
