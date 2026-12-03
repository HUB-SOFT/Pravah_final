"""End-to-end Telegram flow: set up in the app → schedule → publish for real.

A mock Bot API stands in for Telegram so the whole path can be exercised
without a live bot: the setup panel call, the account it creates, the scheduler
picking up a due post, and the permalink stored on the result.

    python tests/test_telegram_flow.py
"""
import os
import sys
import threading
import time

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["PRAVAH_DATABASE_URL"] = "sqlite:///./data/test_telegram.db"
os.environ["PRAVAH_SCHEDULER_ENABLED"] = "0"
os.environ["PRAVAH_SEED_DEMO"] = "1"
sys.path.insert(0, ROOT)
os.chdir(ROOT)

if os.path.exists("data/test_telegram.db"):
    os.remove("data/test_telegram.db")

PORT = 8891
MOCK = f"http://127.0.0.1:{PORT}"
mock = FastAPI()
sent: dict = {}


@mock.get("/bot{token}/getMe")
async def get_me(token: str):
    return {"ok": True, "result": {"id": 1, "is_bot": True, "username": "pravah_bot"}}


@mock.get("/bot{token}/getChat")
async def get_chat(token: str, request: Request):
    return {"ok": True, "result": {"id": -1001234567890, "type": "channel",
                                   "title": "Meru Labs", "username": "merulabs"}}


@mock.post("/bot{token}/sendMessage")
async def send_message(token: str, request: Request):
    body = await request.json()
    sent.update(body)
    return {"ok": True, "result": {"message_id": 42,
                                   "chat": {"id": -1001234567890, "username": "merulabs"},
                                   "text": body.get("text")}}


threading.Thread(
    target=lambda: uvicorn.run(mock, host="127.0.0.1", port=PORT, log_level="error"),
    daemon=True,
).start()
for _ in range(60):
    try:
        import httpx
        httpx.get(f"{MOCK}/bot1/getMe", timeout=1)
        break
    except Exception:
        time.sleep(0.25)

from app.integrations import telegram  # noqa: E402
telegram.API = MOCK

from datetime import datetime, timedelta  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Schedule  # noqa: E402
from app.scheduler import run_due  # noqa: E402

passed, failed = [], []


def check(name, condition, detail=""):
    (passed if condition else failed).append(name)
    print(("  PASS  " if condition else "  FAIL  ") + name + (f"  → {detail}" if not condition else ""))


with TestClient(app) as client:
    lg = client.post("/api/auth/login",
                     json={"email": "arijit.sarkar@merulabs.in", "password": "demo1234"}).json()
    token = client.post("/api/auth/verify-otp",
                        json={"email": "arijit.sarkar@merulabs.in",
                              "otp": lg["dev_otp"]}).json()["access_token"]
    h = {"Authorization": "Bearer " + token}

    print("\n— set up Telegram from the app —")
    r = client.post("/api/setup/telegram", headers=h,
                    json={"client_id": "@merulabs", "client_secret": "778899:AAH-test"})
    check("setup call succeeds", r.status_code == 200, r.text[:160])
    check("Telegram connects without a sign-in window",
          r.json().get("connected") is True, r.json().get("message"))

    accounts = client.get("/api/accounts", headers=h).json()["items"]
    tg = next((a for a in accounts if a["platform"] == "Telegram"), None)
    check("a Telegram account exists", tg is not None, [a["platform"] for a in accounts])
    check("it is live, not sandbox", tg and tg["sandbox"] is False, tg and tg["sandbox"])
    check("the channel name is stored", tg and "merulabs" in (tg["handle"] or ""), tg and tg["handle"])

    r = client.post(f"/api/accounts/{tg['id']}/test", headers=h)
    check("Test reaches the bot", r.status_code == 200 and r.json().get("ok") is True, r.text[:120])

    print("\n— schedule it one minute out and let the publisher run —")
    post = client.post("/api/posts", headers=h, json={
        "title": "Telegram live test",
        "caption": "This post goes out through Pravah's own publisher.",
        "hashtags": "#Pravah",
        "platforms": ["Telegram"],
        "category": "Product",
        "media_ids": [],
    }).json()["post"]
    client.post(f"/api/posts/{post['id']}/submit", headers=h)
    approval = next(a for a in client.get("/api/approvals", headers=h).json()["items"]
                    if a["post_id"] == post["id"])
    client.post(f"/api/approvals/{approval['id']}/decide", headers=h,
                json={"decision": "approve", "comments": "ok"})

    when = datetime.now() + timedelta(minutes=1)
    r = client.post("/api/schedules", headers=h, json={
        "post_id": post["id"], "account_id": tg["id"],
        "publish_date": when.strftime("%Y-%m-%d"), "publish_time": when.strftime("%H:%M"),
        "time_zone": "IST", "recurrence": "None",
    })
    check("schedule created on the Telegram account", r.status_code == 201, r.text[:160])
    schedule_id = r.json()["schedule"]["id"]

    db = SessionLocal()
    row = db.get(Schedule, schedule_id)
    row.publish_datetime = (datetime.now() - timedelta(seconds=5)).strftime("%Y-%m-%d %H:%M")
    db.commit()
    db.close()

    results = run_due()
    check("the publisher fired", any(r.get("ok") for r in results), results)

    print("\n— what Telegram received —")
    check("the caption was sent", "Pravah" in (sent.get("text") or ""), sent.get("text"))
    # The account stores the channel's numeric id once Telegram resolves it,
    # which is what a private channel needs; the public @name works too.
    check("it went to the configured channel",
          sent.get("chat_id") in ("@merulabs", "-1001234567890"), sent.get("chat_id"))

    detail = client.get(f"/api/schedules/{schedule_id}", headers=h).json()
    check("status is Published", detail["status"] == "Published", detail["status"])
    check("permalink points at the channel post",
          detail["permalink"] == "https://t.me/merulabs/42", detail["permalink"])
    check("attempt log recorded", len(detail.get("log", [])) >= 2, len(detail.get("log", [])))

    feed = client.get("/api/schedules/published", headers=h).json()
    mine = next((i for i in feed["items"] if i["id"] == schedule_id), None)
    check("it appears in the published feed as live",
          mine and mine["sandbox"] is False, mine and mine["sandbox"])

print(f"\n{len(passed)} passed, {len(failed)} failed")
if failed:
    print("FAILED:", failed)
os.remove("data/test_telegram.db")
sys.exit(1 if failed else 0)
