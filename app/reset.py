"""Purge the sample data from an existing database.

Earlier builds shipped a demo workspace full of invented posts, follower counts
and analytics. This removes all of it while keeping the things that are real:

  kept     users, categories, and any account that actually holds a token
  removed  posts, versions, approvals, schedules, publish logs, engagement,
           metrics, notifications, audit entries, media, campaigns, templates,
           and every account with no credentials behind it

    python -m app.reset          ask first, then clean
    python -m app.reset --yes    clean without prompting
    python -m app.reset --all    also delete the users (full factory reset)
"""
import sys

from sqlalchemy import select

from .database import SessionLocal, init_db
from .models import (
    Approval, AuditLog, Campaign, Category, DailyMetric, Engagement,
    EngagementMessage, Media, Metric, Notification, Post, PostVersion,
    PublishLog, Schedule, SocialAccount, Template, User,
)
from .crypto import decrypt


def purge(db, keep_users: bool = True) -> dict:
    removed = {}

    def _count(model):
        return db.query(model).count()

    removed["publish_log"] = _count(PublishLog)
    removed["engagement_messages"] = _count(EngagementMessage)
    removed["engagement"] = _count(Engagement)
    removed["schedules"] = _count(Schedule)
    removed["approvals"] = _count(Approval)
    removed["post_versions"] = _count(PostVersion)
    removed["posts"] = _count(Post)
    removed["media"] = _count(Media)
    removed["metrics"] = _count(Metric)
    removed["daily_metrics"] = _count(DailyMetric)
    removed["notifications"] = _count(Notification)
    removed["audit_log"] = _count(AuditLog)
    removed["campaigns"] = _count(Campaign)
    removed["templates"] = _count(Template)

    for model in (PublishLog, EngagementMessage, Engagement, Schedule, Approval,
                  PostVersion, Post, Media, Metric, DailyMetric, Notification,
                  AuditLog, Campaign, Template):
        db.query(model).delete()
    db.commit()

    # Accounts: keep only those that can actually post.
    kept, dropped = 0, 0
    for account in db.scalars(select(SocialAccount)).all():
        if account.connection_status == "Connected" and decrypt(account.access_token):
            account.followers = account.followers or 0
            account.is_sandbox = False
            kept += 1
        else:
            db.delete(account)
            dropped += 1
    db.commit()
    removed["accounts_kept"] = kept
    removed["accounts_removed"] = dropped

    if not keep_users:
        removed["users"] = _count(User)
        db.query(User).delete()
        db.query(Category).delete()
        db.commit()

    return removed


def main() -> None:
    args = set(sys.argv[1:])
    if "--yes" not in args and "--all" not in args:
        print("This removes every sample post, account, metric and audit entry")
        print("from data/pravah.db. Your users and any connected account are kept.")
        answer = input("Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            print("Cancelled — nothing was changed.")
            return

    init_db()
    db = SessionLocal()
    try:
        removed = purge(db, keep_users="--all" not in args)
        print("Cleaned the database:")
        for key, value in removed.items():
            print(f"  {key:22} {value}")
        if "--all" in args:
            print("  users are gone — run `python -m app.seed` to create them again")
    finally:
        db.close()


if __name__ == "__main__":
    main()
