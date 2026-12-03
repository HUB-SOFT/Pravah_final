"""Provider contract tests against a local stand-in for Telegram and LinkedIn.

The real APIs need live credentials, so this suite runs the actual provider
code against a mock server that speaks each platform's response shape. It
proves the request we build, the fields we read, the permalink we derive, and
how failures are worded.

    python tests/test_providers.py
"""
import os
import sys
import threading
import time

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PORT = 8899
ROOT = f"http://127.0.0.1:{PORT}"

mock = FastAPI()
seen: dict[str, dict] = {}


# ----------------------------------------------------------------- Telegram --
@mock.get("/bot{token}/getMe")
async def tg_me(token: str):
    seen["tg_token"] = token
    if token == "bad-token":
        return JSONResponse({"ok": False, "error_code": 401,
                             "description": "Unauthorized"}, status_code=401)
    return {"ok": True, "result": {"id": 123456, "is_bot": True,
                                   "first_name": "Pravah", "username": "pravah_bot"}}


@mock.get("/bot{token}/getChat")
async def tg_chat(token: str, request: Request):
    seen["tg_chat"] = request.query_params.get("chat_id")
    if seen["tg_chat"] == "@missing":
        return JSONResponse({"ok": False, "error_code": 400,
                             "description": "Bad Request: chat not found"}, status_code=400)
    return {"ok": True, "result": {"id": -1001234567890, "type": "channel",
                                   "title": "Meru Labs", "username": "merulabs"}}


@mock.post("/bot{token}/sendMessage")
async def tg_send(token: str, request: Request):
    body = await request.json()
    seen["tg_send"] = body
    if body.get("chat_id") == "@missing":
        return JSONResponse({"ok": False, "error_code": 400,
                             "description": "Bad Request: chat not found"}, status_code=400)
    return {"ok": True, "result": {"message_id": 42,
                                   "chat": {"id": -1001234567890, "username": "merulabs",
                                            "title": "Meru Labs"},
                                   "text": body.get("text")}}


@mock.post("/bot{token}/sendPhoto")
async def tg_photo(token: str, request: Request):
    form = dict(await request.form())
    seen["tg_photo"] = form
    return {"ok": True, "result": {"message_id": 43,
                                   "chat": {"id": -1001234567890, "username": "merulabs"}}}


# ----------------------------------------------------------------- LinkedIn --
@mock.post("/rest/posts")
async def li_post(request: Request):
    body = await request.json()
    seen["li_post"] = body
    version = request.headers.get("linkedin-version", "")
    seen["li_version"] = version
    if version.startswith(("2024", "2025")):
        # LinkedIn's real wording when a version has been retired.
        return JSONResponse({"message": f"Requested version {version}01 is not active"},
                            status_code=400)
    if request.headers.get("authorization") == "Bearer bad":
        return JSONResponse({"message": "Invalid access token"}, status_code=401)
    return JSONResponse({"ok": True}, status_code=201,
                        headers={"x-restli-id": "urn:li:share:7180000000000000000"})


@mock.get("/v2/userinfo")
async def li_user(request: Request):
    if request.headers.get("authorization") == "Bearer bad":
        return JSONResponse({"message": "Invalid access token"}, status_code=401)
    return {"sub": "AbC123", "name": "Arijit Sarkar", "given_name": "Arijit"}


def _serve():
    uvicorn.run(mock, host="127.0.0.1", port=PORT, log_level="error")


threading.Thread(target=_serve, daemon=True).start()
for _ in range(60):
    try:
        import httpx
        httpx.get(f"{ROOT}/bot1/getMe", timeout=1)
        break
    except Exception:
        time.sleep(0.25)

from app.integrations import linkedin, telegram  # noqa: E402
from app.integrations.base import Credentials, ProviderError, PublishRequest  # noqa: E402

# Point both providers at the mock.
linkedin.BASE = ROOT
telegram.API = ROOT

passed, failed = [], []


def check(name, condition, detail=""):
    (passed if condition else failed).append(name)
    print(("  PASS  " if condition else "  FAIL  ") + name + (f"  → {detail}" if not condition else ""))


print("\n— Telegram —")
tg = telegram.TelegramProvider()
creds = Credentials(access_token="778899:AAH", external_id="@merulabs", handle="@merulabs")

res = tg.publish(PublishRequest(text="Hello from Pravah"), creds)
check("sends to the configured channel", seen["tg_send"]["chat_id"] == "@merulabs",
      seen.get("tg_send"))
check("carries the caption", seen["tg_send"]["text"].startswith("Hello from Pravah"))
check("derives the public link",
      res.permalink == "https://t.me/merulabs/42", res.permalink)
check("returns the message id", res.remote_id == "42", res.remote_id)

info = tg.verify(creds)
check("verify reads getMe + getChat",
      info["handle"] == "@merulabs" and info["external_id"] == "-1001234567890", info)
check("verify explains what the bot can do", "post to" in info["detail"], info["detail"])

res = tg.publish(PublishRequest(text="With an image", image_path=__file__), creds)
check("image posts use sendPhoto", seen["tg_photo"]["chat_id"] == "@merulabs")
check("photo link resolved", res.permalink == "https://t.me/merulabs/43", res.permalink)

print("\n— Telegram errors —")
try:
    tg.publish(PublishRequest(text="nope"), Credentials(access_token="778899:AAH",
                                                        external_id="@missing"))
    check("missing channel raises", False)
except ProviderError as exc:
    check("Telegram's own wording is surfaced", "chat not found" in exc.message, exc.message)

try:
    tg.verify(Credentials(access_token="bad-token", external_id="@merulabs"))
    check("bad bot token raises", False)
except ProviderError as exc:
    check("unauthorised token reported", exc.status == 401 and "Unauthorized" in exc.message,
          f"{exc.status} {exc.message}")

try:
    tg.publish(PublishRequest(text="x"), Credentials(access_token="", external_id="@merulabs"))
    check("missing token raises", False)
except ProviderError as exc:
    check("missing token explains where to fix it", "bot token" in exc.message.lower(), exc.message)

print("\n— LinkedIn —")
li = linkedin.LinkedInProvider()
res = li.publish(PublishRequest(text="Shipping day.", link_url="https://example.com/news"),
                 Credentials(access_token="li-token", external_id="AbC123"))
check("author is a person urn", seen["li_post"]["author"] == "urn:li:person:AbC123",
      seen["li_post"].get("author"))
check("visibility is public", seen["li_post"]["visibility"] == "PUBLIC")
check("article content attached", "article" in seen["li_post"].get("content", {}),
      seen["li_post"].get("content"))
check("permalink built from x-restli-id",
      res.permalink == "https://www.linkedin.com/feed/update/urn:li:share:7180000000000000000/",
      res.permalink)

info = li.verify(Credentials(access_token="li-token"))
check("verify reads /v2/userinfo",
      info["external_id"] == "AbC123" and info["handle"] == "Arijit Sarkar", info)

print("\n— LinkedIn API version negotiation —")
from app.config import settings  # noqa: E402
settings.LINKEDIN_VERSION = "202411"      # a retired version, as in the real error
res = li.publish(PublishRequest(text="Version test"),
                 Credentials(access_token="li-token", external_id="AbC123"))
check("a retired version is stepped past automatically",
      seen["li_version"] != "202411" and res.permalink != "", seen["li_version"])
check("the post still succeeds", res.permalink.startswith("https://www.linkedin.com/feed/update/"),
      res.permalink)
settings.LINKEDIN_VERSION = "auto"

try:
    li.verify(Credentials(access_token="bad"))
    check("bad LinkedIn token raises", False)
except ProviderError as exc:
    check("LinkedIn message surfaced", exc.message == "Invalid access token", exc.message)

print(f"\n{len(passed)} passed, {len(failed)} failed")
if failed:
    print("FAILED:", failed)
sys.exit(1 if failed else 0)
