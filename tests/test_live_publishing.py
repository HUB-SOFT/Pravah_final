"""End-to-end backend smoke test for the live-publishing build.

Runs against a throwaway SQLite file so it never touches the demo database.
"""
import os
import sys
from datetime import datetime, timedelta

os.environ["PRAVAH_DATABASE_URL"] = "sqlite:///./data/test_smoke.db"
os.environ["PRAVAH_SCHEDULER_ENABLED"] = "0"
os.environ["PRAVAH_SEED_DEMO"] = "1"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if os.path.exists("data/test_smoke.db"):
    os.remove("data/test_smoke.db")

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Post, Schedule, SocialAccount  # noqa: E402
from app.scheduler import run_due  # noqa: E402

passed, failed = [], []


def check(name, condition, detail=""):
    (passed if condition else failed).append(name)
    print(("  PASS  " if condition else "  FAIL  ") + name + (f"  → {detail}" if detail and not condition else ""))


def login(client, email="arijit.sarkar@merulabs.in"):
    r = client.post("/api/auth/login", json={"email": email, "password": "demo1234"})
    assert r.status_code == 200, r.text
    otp = r.json().get("dev_otp")
    r = client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


with TestClient(app) as client:
    print("\n— health & integration status —")
    h = client.get("/api/health").json()
    check("health endpoint", h["status"] == "ok", h)

    headers = login(client)
    integ = client.get("/api/integrations", headers=headers).json()
    check("integrations endpoint lists 2 platforms", len(integ["items"]) == 2, integ)

    prov = client.get("/api/accounts/providers", headers=headers).json()
    check("providers endpoint", len(prov["items"]) == 2, prov)

    print("\n— accounts are honestly sandboxed —")
    accounts = client.get("/api/accounts", headers=headers).json()["items"]
    check("2 seeded accounts", len(accounts) == 2, [a["platform"] for a in accounts])
    check("all sandbox until tokens are added", all(a["sandbox"] for a in accounts))

    print("\n— create → approve → schedule 1 minute out —")
    r = client.post("/api/posts", headers=headers, json={
        "title": "Smoke test post",
        "caption": "This post was scheduled through Pravah's own publisher.",
        "hashtags": "#SmokeTest #Pravah",
        "platforms": ["LinkedIn"],
        "category": "Product",
        "campaign": "Builder Series",
        "media_ids": [],
    })
    check("post created", r.status_code == 201, r.text)
    post_id = r.json()["post"]["id"]

    r = client.post(f"/api/posts/{post_id}/submit", headers=headers)
    check("post submitted for review", r.status_code == 201, r.text)
    approval_code = r.json()["approval_id"]

    approvals = client.get("/api/approvals", headers=headers).json()["items"]
    approval = next(a for a in approvals if a["code"] == approval_code)
    r = client.post(f"/api/approvals/{approval['id']}/decide", headers=headers,
                    json={"decision": "approve", "comments": "Looks good"})
    check("post approved", r.status_code == 200, r.text)

    when = datetime.now() + timedelta(minutes=1)
    r = client.post("/api/schedules", headers=headers, json={
        "post_id": post_id, "account_id": None,
        "publish_date": when.strftime("%Y-%m-%d"),
        "publish_time": when.strftime("%H:%M"),
        "time_zone": "IST", "recurrence": "None",
    })
    check("schedule created", r.status_code == 201, r.text)
    schedule = r.json()["schedule"]
    check("schedule reports sandbox truthfully", r.json()["live"] is False, r.json())

    print("\n— the queue knows how long is left —")
    queue = client.get("/api/schedules", headers=headers).json()
    mine = next(s for s in queue["items"] if s["id"] == schedule["id"])
    check("countdown is 0–90s away", 0 <= mine["seconds_until"] <= 90, mine["seconds_until"])
    check("queue reports server time", "server_now" in queue, list(queue))

    print("\n— publisher fires when the time arrives —")
    db = SessionLocal()
    row = db.get(Schedule, schedule["id"])
    row.publish_datetime = (datetime.now() - timedelta(seconds=5)).strftime("%Y-%m-%d %H:%M")
    db.commit()
    db.close()

    results = run_due()
    check("run_due published the due item", any(r["ok"] for r in results), results)

    detail = client.get(f"/api/schedules/{schedule['id']}", headers=headers).json()
    check("status is Published", detail["status"] == "Published", detail["status"])
    check("attempt log recorded", len(detail["log"]) >= 2, detail["log"])
    check("sandbox flagged on the schedule", detail["sandbox"] is True)
    check("remote id recorded", detail["remote_id"].startswith("sandbox-"), detail["remote_id"])

    post = client.get(f"/api/posts/{post_id}", headers=headers).json()
    check("post marked Published", post["status"] == "Published", post["status"])

    feed = client.get("/api/schedules/published", headers=headers).json()
    check("published feed contains it", any(i["id"] == schedule["id"] for i in feed["items"]))
    check("feed separates live from sandbox",
          feed["live_count"] + feed["sandbox_count"] == feed["total"], feed)

    print("\n— RBAC still enforced —")
    creator = login(client, "rohan.verma@merulabs.in")
    r = client.post(f"/api/schedules/{schedule['id']}/publish", headers=creator)
    check("creator cannot publish", r.status_code in (403, 409), r.status_code)
    r = client.get("/api/accounts", headers=creator)
    check("creator may manage their accounts", r.status_code == 200, r.status_code)
    analyst = login(client, "dev.patel@merulabs.in")
    r = client.get("/api/accounts", headers=analyst)
    check("analyst cannot read accounts", r.status_code == 403, r.status_code)

    print("\n— failure path: no live credentials, clear message —")
    db = SessionLocal()
    acc = db.query(SocialAccount).first()
    acc.connection_status = "Connected"
    db.commit()
    db.close()

    r = client.post(f"/api/accounts/{accounts[0]['id']}/test", headers=headers)
    check("test connection answers", r.status_code == 200, r.text)
    check("test reports sandbox", r.json().get("sandbox") is True, r.json())


print(f"\n{len(passed)} passed, {len(failed)} failed")
if failed:
    print("FAILED:", failed)
os.remove("data/test_smoke.db")
sys.exit(1 if failed else 0)
