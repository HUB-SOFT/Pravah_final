"""Database engine, session factory and declarative base."""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")

connect_args = {"check_same_thread": False} if IS_SQLITE else {}
# Serverless Postgres (Neon, Supabase) drops idle connections; recycle them and
# keep the pool small so a free-tier database is not exhausted.
engine_kwargs = {"future": True, "pool_pre_ping": True}
if not IS_SQLITE:
    engine_kwargs.update({"pool_size": 2, "max_overflow": 3, "pool_recycle": 280})

engine = create_engine(settings.DATABASE_URL, connect_args=connect_args, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """Declarative base for every ORM model."""


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _record):
    """Enforce foreign keys and use WAL for better concurrency on SQLite."""
    if IS_SQLITE:
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()


def get_db():
    """FastAPI dependency that yields a scoped session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables. Imported models register themselves on Base.metadata."""
    from . import models  # noqa: F401  (ensures models are registered)

    Base.metadata.create_all(bind=engine)
    _ensure_columns()


def _ensure_columns():
    """Additive, idempotent column migrations for pre-existing SQLite files.

    ``create_all`` only creates missing tables — it never alters an existing
    one — so a database created by an older build would lack newer columns.
    Add them here so an upgrade does not require deleting the file.
    """
    if not IS_SQLITE:
        return   # PostgreSQL is created by create_all; no additive migration needed
    wanted = {
        "posts": {"media_ids": "VARCHAR(200) DEFAULT ''"},
        "social_accounts": {
            "token_secret": "VARCHAR(255) DEFAULT ''",
            "external_id": "VARCHAR(64) DEFAULT ''",
            "page_id": "VARCHAR(64) DEFAULT ''",
            "ig_user_id": "VARCHAR(64) DEFAULT ''",
            "author_kind": "VARCHAR(16) DEFAULT 'person'",
            "scopes": "VARCHAR(200) DEFAULT ''",
            "is_sandbox": "BOOLEAN DEFAULT 1",
            "last_checked_at": "DATETIME",
            "last_error": "VARCHAR(255) DEFAULT ''",
        },
        "schedules": {
            "permalink": "VARCHAR(400) DEFAULT ''",
            "remote_id": "VARCHAR(128) DEFAULT ''",
            "provider": "VARCHAR(24) DEFAULT ''",
            "is_sandbox": "BOOLEAN DEFAULT 1",
            "error_hint": "VARCHAR(255) DEFAULT ''",
            "published_at": "DATETIME",
            "retry_after": "DATETIME",
            "attempt_count": "INTEGER DEFAULT 0",
            "impressions": "INTEGER DEFAULT 0",
            "reach": "INTEGER DEFAULT 0",
            "likes": "INTEGER DEFAULT 0",
            "comments": "INTEGER DEFAULT 0",
            "shares": "INTEGER DEFAULT 0",
            "clicks": "INTEGER DEFAULT 0",
            "metrics_at": "DATETIME",
        },
    }
    with engine.begin() as conn:
        for table, columns in wanted.items():
            existing = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
