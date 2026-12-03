"""End-to-end API smoke test for Pravah.

Runs the whole stack in-process via FastAPI's TestClient:
  python tests/test_api.py
Exits non-zero if any check fails.
"""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

# The suite runs against the sample fixture workspace, not a real one.
os.environ.setdefault("PRAVAH_SEED_DEMO", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PASS, FAIL = [], []


def check(name, condition, extra=""):
    (PASS if condition else FAIL).append(name)
    mark = "PASS" if condition else "FAIL"
    print(f"  [{mark}] {name}" + (f"  -> {extra}" if extra and not condition else ""))


def sign_in(client, email, password="demo1234"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    otp = r.json().get("dev_otp")
    v = client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    token = v.json().get("access_token")
    return {"Authorization": f"Bearer {token}"}, v.json().get("user", {})


def main():
    with TestClient(app) as client:
        print("\n— System —")
        r = client.get("/api/health")
        check("health endpoint", r.status_code == 200 and r.json()["app"] == "Pravah")

        print("\n— Requirement 1: Authentication —")
        r = client.post("/api/auth/login", json={"email": "arijit.sarkar@merulabs.in",
                                                 "password": "wrong"})
        check("wrong password rejected", r.status_code == 401,
              f"got {r.status_code} {r.text[:80]}")

        r = client.post("/api/auth/login", json={"email": "arijit.sarkar@merulabs.in",
                                                 "password": "demo1234"})
        check("valid login requests OTP", r.status_code == 200 and r.json()["otp_required"])
        otp = r.json()["dev_otp"]

        r = client.post("/api/auth/verify-otp",
                        json={"email": "arijit.sarkar@merulabs.in", "otp": "000000"})
        check("bad OTP rejected", r.status_code == 401,
              r.json().get("detail"))

        r = client.post("/api/auth/verify-otp",
                        json={"email": "arijit.sarkar@merulabs.in", "otp": otp})
        check("good OTP issues token", r.status_code == 200 and "access_token" in r.json())
        admin_h = {"Authorization": f"Bearer {r.json()['access_token']}"}

        r = client.get("/api/auth/me", headers=admin_h)
        check("token resolves to the user", r.status_code == 200 and r.json()["role"] == "admin")

        r = client.get("/api/posts")
        check("no token is rejected", r.status_code == 401)

        # lockout after 5 failed attempts (throwaway account)
        client.post("/api/auth/register", json={
            "full_name": "Lockout Test", "email": "lockout@merulabs.in",
            "password": "testpass123", "role": "creator"})
        for _ in range(5):
            client.post("/api/auth/login",
                        json={"email": "lockout@merulabs.in", "password": "bad"})
        r = client.post("/api/auth/login",
                        json={"email": "lockout@merulabs.in", "password": "testpass123"})
        check("account locks after 5 failed attempts",
              r.status_code == 423 and "locked" in r.json()["detail"].lower(),
              f"got {r.status_code} {r.text[:80]}")

        r = client.post("/api/auth/register", json={
            "full_name": "Dup", "email": "arijit.sarkar@merulabs.in", "password": "x" * 10})
        check("duplicate email rejected", r.status_code == 409,
              r.json().get("detail"))

        print("\n— Requirement 2: Role-based access control —")
        creator_h, creator = sign_in(client, "rohan.verma@merulabs.in")
        analyst_h, _ = sign_in(client, "dev.patel@merulabs.in")
        manager_h, _ = sign_in(client, "meera.nair@merulabs.in")

        check("creator blocked from user admin",
              client.get("/api/users", headers=creator_h).status_code == 403,
              client.get("/api/users", headers=creator_h).json().get("detail"))
        check("creator blocked from audit trail",
              client.get("/api/audit", headers=creator_h).status_code == 403)
        check("analyst blocked from approvals",
              client.get("/api/approvals", headers=analyst_h).status_code == 403)
        check("admin allowed on user admin",
              client.get("/api/users", headers=admin_h).status_code == 200)

        print("\n— Requirements 3-5: Accounts, content, media —")
        r = client.get("/api/accounts", headers=manager_h)
        check("accounts listed", r.status_code == 200 and r.json()["total"] == 2)
        r = client.get("/api/accounts/providers", headers=manager_h)
        check("provider capabilities listed", r.status_code == 200
              and len(r.json()["items"]) == 2)
        r = client.post("/api/accounts/facebook/token",
                        json={"access_token": "   "}, headers=manager_h)
        check("blank token rejected", r.status_code == 400 or r.status_code == 422)

        r = client.get("/api/media", headers=creator_h)
        check("media library listed", r.status_code == 200 and r.json()["total"] >= 1)

        r = client.post("/api/posts", json={
            "title": "Test post", "caption": "Hello from the smoke test",
            "platforms": ["Telegram", "LinkedIn"], "campaign": "Voice AI",
            "category": "Product"}, headers=creator_h)
        check("post created as draft", r.status_code == 201
              and r.json()["post"]["status"] == "Draft", r.text[:120])
        post_id = r.json()["post"]["id"]

        long_caption = "x" * 3100   # LinkedIn allows 3000
        r = client.post("/api/posts", json={
            "title": "Too long", "caption": long_caption, "platforms": ["LinkedIn"]},
            headers=creator_h)
        check("character limit enforced", r.status_code == 400
              and "limit exceeded" in r.json()["detail"].lower(), r.json().get("detail"))

        r = client.post("/api/posts", json={
            "title": "Bad link", "caption": "hi", "link_url": "not-a-url",
            "platforms": ["LinkedIn"]}, headers=creator_h)
        check("invalid link URL rejected", r.status_code == 422)

        r = client.patch(f"/api/posts/{post_id}",
                         json={"caption": "Edited caption", "change_note": "tightened"},
                         headers=creator_h)
        check("edit bumps version", r.status_code == 200 and r.json()["post"]["version"] == 2)
        r = client.get(f"/api/posts/{post_id}/versions", headers=creator_h)
        check("version history recorded", r.status_code == 200 and len(r.json()["items"]) >= 2)

        print("\n— Requirement 9: Approval workflow —")
        r = client.post(f"/api/posts/{post_id}/submit", headers=creator_h)
        check("post submitted for review", r.status_code == 201)
        approval_id = r.json()["post"]["id"]
        r = client.get("/api/approvals", headers=manager_h)
        approval = next((a for a in r.json()["items"] if a["post_id"] == post_id), None)
        check("approval queued for the manager", approval is not None
              and approval["state"] == "pending")

        r = client.post(f"/api/approvals/{approval['id']}/decide",
                        json={"decision": "reject", "comments": ""}, headers=manager_h)
        check("rejection without comments blocked", r.status_code == 400
              and "mandatory" in r.json()["detail"].lower(), r.json().get("detail"))

        r = client.post(f"/api/approvals/{approval['id']}/decide",
                        json={"decision": "approve", "comments": "Looks good."},
                        headers=manager_h)
        check("approval granted", r.status_code == 200
              and r.json()["approval"]["state"] == "approved")
        r = client.post(f"/api/approvals/{approval['id']}/decide",
                        json={"decision": "approve", "comments": "again"}, headers=manager_h)
        check("double review blocked", r.status_code == 409)

        print("\n— Requirements 8 & 10: Scheduling and publishing —")
        accts = client.get("/api/accounts", headers=manager_h).json()["items"]
        acct_id = next(a["id"] for a in accts if a["status"] != "Disconnected")
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        r = client.post("/api/schedules", json={
            "post_id": post_id, "account_id": acct_id,
            "publish_date": tomorrow, "publish_time": "10:30"}, headers=manager_h)
        check("approved post scheduled", r.status_code == 201
              and r.json()["schedule"]["status"] == "Scheduled", r.text[:120])
        schedule_id = r.json()["schedule"]["id"]

        r = client.post("/api/schedules", json={
            "post_id": post_id, "account_id": acct_id,
            "publish_date": "2020-01-01", "publish_time": "10:30"}, headers=manager_h)
        check("past schedule rejected", r.status_code == 400)

        r = client.post(f"/api/schedules/{schedule_id}/publish", headers=manager_h)
        check("automated publish runs", r.status_code == 200
              and r.json()["schedule"]["status"] == "Published")
        r = client.post(f"/api/schedules/{schedule_id}/cancel", headers=manager_h)
        check("cannot modify a published post", r.status_code == 409)

        print("\n— Requirements 11-13: Engagement, analytics, reports —")
        r = client.get("/api/engagement", headers=creator_h)
        check("engagement inbox listed", r.status_code == 200 and r.json()["total"] >= 2)
        eng_id = r.json()["items"][0]["id"]
        r = client.post(f"/api/engagement/{eng_id}/reply", json={"text": "   "},
                        headers=creator_h)
        check("empty reply rejected", r.status_code in (400, 422))
        r = client.post(f"/api/engagement/{eng_id}/reply",
                        json={"text": "Thanks for the note!"}, headers=creator_h)
        check("reply posted", r.status_code == 200
              and r.json()["engagement"]["status"] == "Resolved")

        r = client.get("/api/analytics/summary?days=14", headers=analyst_h)
        check("analytics summary", r.status_code == 200
              and r.json()["summary"]["published_all_time"] >= 1)
        r = client.get("/api/analytics/series", headers=analyst_h)
        check("time series returned", r.status_code == 200 and len(r.json()["labels"]) >= 10)
        r = client.get("/api/analytics/by-platform", headers=analyst_h)
        check("per-platform metrics", r.status_code == 200 and len(r.json()["items"]) >= 1)

        _to = datetime.now().strftime("%Y-%m-%d")
        _from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        r = client.post("/api/reports/generate", json={
            "report_type": "performance", "scope": "All accounts",
            "date_from": _from, "date_to": _to}, headers=analyst_h)
        check("report generated", r.status_code == 200 and r.json()["summary"]["posts_published"] > 0)
        r = client.post("/api/reports/export", json={
            "report_type": "performance", "scope": "All accounts",
            "date_from": _from, "date_to": _to,
            "export_format": "CSV"}, headers=analyst_h)
        check("CSV export produced", r.status_code == 200 and "text/csv" in r.headers["content-type"])
        r = client.post("/api/reports/generate", json={
            "report_type": "performance", "scope": "All",
            "date_from": _to, "date_to": _from}, headers=analyst_h)
        check("bad date range rejected", r.status_code == 400
              and "start date" in r.json()["detail"].lower(), r.json().get("detail"))

        print("\n— Requirements 14 & 15: Notifications, audit, users —")
        r = client.get("/api/notifications", headers=admin_h)
        check("notifications listed", r.status_code == 200 and r.json()["total"] >= 2)
        r = client.post("/api/notifications/read-all", headers=admin_h)
        check("mark all read", r.status_code == 200)
        check("unread cleared",
              client.get("/api/notifications", headers=admin_h).json()["unread"] == 0)

        r = client.get("/api/audit", headers=admin_h)
        check("audit trail populated", r.status_code == 200 and r.json()["total"] >= 4)
        actions = {i["action"] for i in r.json()["items"]}
        check("actions were logged", {"LOGIN", "POST_CREATED"} & actions != set(),
              str(sorted(actions)[:6]))

        r = client.post("/api/users", json={
            "full_name": "New Analyst", "email": "new.analyst@merulabs.in",
            "role": "analyst"}, headers=admin_h)
        check("admin creates user", r.status_code == 201 and "temporary_password" in r.json())
        new_id = r.json()["user"]["id"]
        r = client.post(f"/api/users/{new_id}/deactivate", headers=admin_h)
        check("admin deactivates user", r.status_code == 200
              and r.json()["user"]["status"] == "Suspended")
        admin_ids = [u["id"] for u in client.get("/api/users", headers=admin_h).json()["items"]
                     if u["role"] == "admin" and u["status"] == "Active"]
        r = client.post(f"/api/users/{admin_ids[0]}/deactivate", headers=admin_h)
        check("cannot deactivate the last administrator", r.status_code == 409,
              r.json().get("detail"))

        print("\n— Reference data & dashboard —")
        r = client.get("/api/meta", headers=creator_h)
        check("reference data served", r.status_code == 200
              and "platform_limits" in r.json() and len(r.json()["categories"]) >= 3)
        r = client.get("/api/dashboard", headers=admin_h)
        check("dashboard counts", r.status_code == 200
              and r.json()["counts"]["posts"] >= 6)

    print(f"\n{'=' * 58}\n  {len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        print("  FAILED: " + ", ".join(FAIL))
    print("=" * 58)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
