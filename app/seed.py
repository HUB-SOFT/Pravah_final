"""Workspace bootstrap.

By default this creates **only** what the application needs to run: the four
role accounts and the content taxonomy. No posts, no accounts, no numbers —
every figure in the product then comes from something real.

    python -m app.seed            clean workspace (users + categories)
    python -m app.seed --demo     add sample content (used by the test suite)

The demo dataset exists so the automated tests have fixtures; it is never
loaded unless you ask for it.
"""
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .database import SessionLocal, init_db
from .models import (
    Approval, AuditLog, Campaign, Category, DailyMetric, Engagement,
    EngagementMessage, Media, Metric, Notification, OtpCode, Post,
    PostVersion, PublishLog, Schedule, SocialAccount, Template, User,
)
from .security import hash_password
from .util import tmp_code

DEMO_PASSWORD = "demo1234"
NOW = datetime.now()


def _t(days: int = 0, hours: int = 0, minutes: int = 0) -> datetime:
    return NOW - timedelta(days=days, hours=hours, minutes=minutes)


def _at(days: int = 0, hour: int = 10, minute: int = 0) -> str:
    day = NOW - timedelta(days=days)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")


def _users(db) -> dict[str, User]:
    pw = hash_password(DEMO_PASSWORD)
    users = [
        User(code="U-1001", full_name="Arijit Sarkar", email="arijit.sarkar@merulabs.in",
             phone="", password_hash=pw, role="admin", account_status="Active",
             last_login_at=_t(0, 0, 2), joined_on=NOW.strftime("%Y-%m-%d")),
        User(code="U-1002", full_name="Meera Nair", email="meera.nair@merulabs.in",
             phone="", password_hash=pw, role="manager", account_status="Active",
             last_login_at=_t(0, 0, 18), joined_on=NOW.strftime("%Y-%m-%d")),
        User(code="U-1003", full_name="Rohan Verma", email="rohan.verma@merulabs.in",
             phone="", password_hash=pw, role="creator", account_status="Active",
             last_login_at=_t(0, 1, 0), joined_on=NOW.strftime("%Y-%m-%d")),
        User(code="U-1004", full_name="Dev Patel", email="dev.patel@merulabs.in",
             phone="", password_hash=pw, role="analyst", account_status="Active",
             last_login_at=_t(1, 0, 0), joined_on=NOW.strftime("%Y-%m-%d")),
    ]
    db.add_all(users)
    db.commit()
    return {u.code: u for u in users}


def _categories(db) -> None:
    names = ["Product", "Announcement", "Engineering", "Community", "Culture"]
    existing = {c.name for c in db.scalars(select(Category)).all()}
    db.add_all([Category(name=n) for n in names if n not in existing])
    db.commit()


def seed(db, demo: bool = False) -> None:
    """Create the workspace. ``demo=True`` also loads sample content."""
    U = _users(db)
    _categories(db)
    if not demo:
        return

    # ---------------------------------------------------------- fixtures --
    # Sample content for the automated tests only. Fictional company, no real
    # account is connected, and every publish below is sandbox.
    accounts = [
        SocialAccount(code="A-01", user_id=U["U-1001"].id, platform="LinkedIn",
                      account_handle="sandbox-linkedin", token_expiry="—",
                      connection_status="Connected", followers=0, auto_publish=True,
                      is_sandbox=True, author_kind="person"),
        SocialAccount(code="A-02", user_id=U["U-1001"].id, platform="Telegram",
                      account_handle="sandbox-telegram", token_expiry="—",
                      connection_status="Connected", followers=0, auto_publish=True,
                      is_sandbox=True),
    ]
    db.add_all(accounts)
    db.commit()
    A = {a.code: a for a in accounts}

    db.add_all([
        Campaign(name="Test campaign", description="Fixture campaign"),
    ])
    db.add_all([
        Media(code=tmp_code(), file_name="sample.png", file_type="PNG", file_size="1.0 MB",
              dimensions="1920×1080", tags="sample", hue=210,
              uploaded_by=U["U-1003"].id, storage_path="media/sample.png"),
    ])
    db.commit()

    post_rows = [
        ("P-2041", "U-1003", "Meru Voice — 11 Indian languages", "Eleven languages, one voice model. Meru Voice now speaks the way India actually does — code-mixed, colloquial and live.",
         "#Test", "Telegram,LinkedIn", "Product", "Test campaign", "Scheduled", 1, [], _at(-1, 10, 30)),
        ("P-2040", "U-1004", "Diwali campaign teaser", "This Diwali, we light up AI for all of India. Something big lands next week.",
         "#Test", "Telegram", "Product", "Test campaign", "In review", 1, [], ""),
        ("P-2039", "U-1003", "Inside the 30B training run", "How we trained a 30B-parameter model on sovereign infrastructure: the data pipeline, the eval harness, and what broke at 4am.",
         "#Test", "LinkedIn", "Engineering", "Test campaign", "Approved", 1, [], ""),
        ("P-2038", "U-1004", "We are hiring — Bengaluru", "We are growing the applied team in Indiranagar. If you build for Bharat at population scale, we should talk.",
         "#Test", "LinkedIn", "Community", "Test campaign", "Published", 1, [], _at(2, 18, 0)),
        ("P-2037", "U-1003", "Sovereign stack explainer", "Your data stays in India. Here is exactly what that means for your workspace, in plain language.",
         "#Test", "LinkedIn", "Product", "Test campaign", "Changes requested", 1, [], ""),
        ("P-2036", "U-1004", "Builder Series — episode 4", "Episode 4: shipping an Indic ASR pipeline in a weekend. Full walkthrough now live.",
         "#Test", "LinkedIn", "Engineering", "Test campaign", "Draft", 1, [], ""),
    ]
    P = {}
    for code, uid, title, caption, tags, plats, cat, camp, status, ver, mids, when in post_rows:
        post = Post(
            code=tmp_code(), creator_id=U[uid].id, title=title, caption=caption,
            hashtags=tags, platforms=plats, category=cat, campaign=camp,
            post_status=status, version_no=ver, media_count=len(mids),
            media_ids=",".join(str(m) for m in mids), scheduled_at=when,
        )
        db.add(post)
        db.flush()
        post.code = f"P-{2000 + post.id:04d}"
        P[code] = post
    db.commit()

    for post_key, decision, comments, submitted in [
        ("P-2040", "pending", "", _t(0, 2)),
        ("P-2037", "changes", "Please revise the opening line.", _t(2, 2)),
        ("P-2039", "approved", "Approved.", _t(1, 2)),
    ]:
        approval = Approval(code=tmp_code(), post_id=P[post_key].id, version_no=1,
                            reviewer_id=None if decision == "pending" else U["U-1002"].id,
                            decision=decision, priority="Normal",
                            review_comments=comments, submitted_at=submitted,
                            decision_at=None if decision == "pending" else _t(0))
        db.add(approval)
        db.flush()
        approval.code = f"R-{500 + approval.id:03d}"
    db.commit()

    schedule_rows = [
        ("S-901", "P-2038", "A-01", _at(2, 18, 0), "Published", 2),
        ("S-903", "P-2041", "A-02", _at(-1, 10, 30), "Scheduled", None),
    ]
    for code, pcode, acode, when, status, days_ago in schedule_rows:
        schedule = Schedule(
            code=tmp_code(), post_id=P[pcode].id, account_id=A[acode].id,
            publish_datetime=when, time_zone="IST", recurrence="None",
            publish_status=status, provider=A[acode].platform, is_sandbox=True,
            remote_id=f"sandbox-{code.lower()}" if status == "Published" else "",
            published_at=_t(days_ago) if days_ago is not None else None,
            attempt_count=1 if status == "Published" else 0,
        )
        db.add(schedule)
        db.flush()
        schedule.code = f"S-{900 + schedule.id:03d}"
        if status == "Published":
            db.add(PublishLog(schedule_id=schedule.id, attempt=1, status="success",
                              provider=A[acode].platform,
                              message="Sandbox mode — nothing was sent to the platform.",
                              created_at=_t(days_ago)))
    db.commit()

    engs = [
        Engagement(code=tmp_code(), account_id=A["A-02"].id, platform="Telegram",
                   engagement_type="comment", author_name="sample_user",
                   message_text="Sample comment for the fixture workspace.",
                   moderation_status="Unresolved", received_at="12 min ago"),
        Engagement(code=tmp_code(), account_id=A["A-01"].id, platform="LinkedIn",
                   engagement_type="mention", author_name="sample_mention",
                   message_text="Sample mention for the fixture workspace.",
                   moderation_status="Unresolved", received_at="40 min ago"),
    ]
    db.add_all(engs)
    db.flush()
    for i, e in enumerate(engs, start=301):
        e.code = f"E-{i}"
    db.commit()
    for e in engs:
        db.add(EngagementMessage(engagement_id=e.id, is_ours=False, body=e.message_text,
                                 at=e.received_at))
    db.commit()

    db.add_all([
        Notification(code=tmp_code(), user_id=U["U-1001"].id, event_type="approval",
                     title="Approval requested",
                     message="A fixture post was submitted for review.",
                     read_status=False, sent_at=_t(0, 0, 8)),
        Notification(code=tmp_code(), user_id=U["U-1001"].id, event_type="publish",
                     title="Published in sandbox",
                     message="A fixture post was recorded in sandbox mode.",
                     read_status=False, sent_at=_t(2, 0, 60)),
    ])
    db.flush()
    for i, n in enumerate(db.scalars(select(Notification)).all(), start=1):
        n.code = f"N-{i:02d}"
    db.commit()

    for i, (action, entity, eid, actor) in enumerate([
        ("POST_APPROVED", "Approval_Record", "R-503", "Meera Nair"),
        ("POST_UPDATED", "Content_Master", "P-2041", "Rohan Verma"),
        ("POST_PUBLISHED", "Schedule_Master", "S-901", "Scheduler"),
        ("LOGIN", "User_Master", "U-1001", "Arijit Sarkar"),
    ], start=1):
        entry = AuditLog(code=tmp_code(), actor_label=actor, action=action,
                         entity_name=entity, entity_id=eid, ip_address="127.0.0.1",
                         action_datetime=_t(i, 0, i * 5))
        db.add(entry)
        db.flush()
        entry.code = f"L-{780 - i:05d}"
    db.commit()


def wipe(db) -> None:
    """Delete every row, respecting foreign keys."""
    for model in (
        PublishLog, EngagementMessage, Engagement, Metric, DailyMetric, Schedule,
        Approval, PostVersion, Post, Media, Notification, AuditLog, OtpCode,
        SocialAccount, Template, Campaign, Category, User,
    ):
        db.query(model).delete()
    db.commit()


def main() -> None:
    demo = "--demo" in sys.argv
    init_db()
    db = SessionLocal()
    try:
        wipe(db)
        seed(db, demo=demo)
        print("Seeded the Pravah workspace"
              + (" with demo fixtures." if demo else " (clean — no sample content)."))
        print(f"  users: {db.query(User).count()}  posts: {db.query(Post).count()}  "
              f"accounts: {db.query(SocialAccount).count()}")
        print(f"  sign in: arijit.sarkar@merulabs.in / {DEMO_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
