"""FastAPI application entry point.

Serves the JSON API under /api and the single-page frontend from /web.
Interactive API docs:  /api/docs   ·  OpenAPI schema:  /api/openapi.json
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from . import platform_config
from . import scheduler as publisher_scheduler
from .config import UPLOAD_DIR, WEB_DIR, settings
from .database import SessionLocal, init_db
from .deps import get_current_user, get_current_user_flexible
from .events import bus
from .models import (
    Approval, Notification, Post, Schedule, SocialAccount, User,
)
from .routers import (
    accounts, analytics, approvals, audit_trail, auth, cron, engagement, media,
    meta, notifications, posts, reports, scheduling, setup, users,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create tables, seed if empty, and start the background publisher."""
    init_db()
    db = SessionLocal()
    try:
        if db.scalar(select(func.count(User.id))) == 0:
            from .seed import seed
            seed(db, demo=settings.SEED_DEMO)
    finally:
        db.close()

    bus.bind(asyncio.get_running_loop())
    if settings.SCHEDULER_ENABLED and not settings.SERVERLESS:
        publisher_scheduler.start()
    try:
        yield
    finally:
        await publisher_scheduler.stop()


app = FastAPI(
    title="Pravah API",
    description=(
        "Social media operations platform — content flows from draft to review "
        "to schedule to publish, with real platform integrations, analytics and "
        "a tamper-evident audit trail."
    ),
    version=settings.VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- turn our own validation errors into clean, SRS-worded 400s -------------
@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    message = first.get("msg", "Invalid request")
    message = message.replace("Value error, ", "")
    return JSONResponse(status_code=422, content={"detail": message})


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


# --- routers ---------------------------------------------------------------
for router in (
    auth.router, users.router, accounts.router, posts.router, media.router,
    approvals.router, scheduling.router, engagement.router, analytics.router,
    reports.router, notifications.router, audit_trail.router, meta.router,
    setup.router, cron.router,
):
    app.include_router(router)


@app.get("/api/health", tags=["System"])
def health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.VERSION,
        "publisher": ("running" if (settings.SCHEDULER_ENABLED and not settings.SERVERLESS)
                      else "cron"),
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.get("/api/integrations", tags=["System"])
def integrations_status(_: User = Depends(get_current_user)):
    """Which platforms this deployment can publish to for real."""
    db = SessionLocal()
    items = []
    try:
        for platform in settings.LIVE_PLATFORMS:
            items.append({
                "platform": platform,
                "app_configured": platform_config.configured(db, platform),
                "callback_url": f"{settings.PUBLIC_BASE_URL}/api/accounts/oauth/{platform.lower()}/callback",
            })
    finally:
        db.close()
    return {
        "items": items,
        "public_base_url": settings.PUBLIC_BASE_URL,
        "public_images": not ("localhost" in settings.PUBLIC_BASE_URL
                              or "127.0.0.1" in settings.PUBLIC_BASE_URL),
        "scheduler": {
            "enabled": settings.SCHEDULER_ENABLED,
            "tick_seconds": settings.SCHEDULER_TICK_SECONDS,
            "max_retries": settings.MAX_PUBLISH_RETRIES,
        },
    }


@app.get("/api/dashboard", tags=["System"])
def dashboard(request: Request):
    """Aggregated counts for the role-aware landing dashboard."""
    db = SessionLocal()
    try:
        counts = {
            "posts": db.scalar(select(func.count(Post.id))) or 0,
            "drafts": db.scalar(select(func.count(Post.id)).where(Post.post_status == "Draft")) or 0,
            "in_review": db.scalar(select(func.count(Post.id)).where(Post.post_status == "In review")) or 0,
            "approved": db.scalar(select(func.count(Post.id)).where(Post.post_status == "Approved")) or 0,
            "scheduled": db.scalar(select(func.count(Post.id)).where(Post.post_status == "Scheduled")) or 0,
            "published": db.scalar(select(func.count(Post.id)).where(Post.post_status == "Published")) or 0,
            "pending_approvals": db.scalar(select(func.count(Approval.id)).where(Approval.decision == "pending")) or 0,
            "connected_accounts": db.scalar(select(func.count(SocialAccount.id)).where(SocialAccount.connection_status == "Connected")) or 0,
            "publish_failures": db.scalar(select(func.count(Schedule.id)).where(Schedule.publish_status == "Failed")) or 0,
            "unread_notifications": db.scalar(select(func.count(Notification.id)).where(Notification.read_status.is_(False))) or 0,
            "live_accounts": db.scalar(select(func.count(SocialAccount.id)).where(
                SocialAccount.connection_status == "Connected",
                SocialAccount.is_sandbox.is_(False))) or 0,
            "live_published": db.scalar(select(func.count(Schedule.id)).where(
                Schedule.publish_status == "Published",
                Schedule.is_sandbox.is_(False))) or 0,
            "sandbox_published": db.scalar(select(func.count(Schedule.id)).where(
                Schedule.publish_status == "Published",
                Schedule.is_sandbox.is_(True))) or 0,
        }
        return {"counts": counts}
    finally:
        db.close()


@app.get("/api/stream", tags=["System"])
async def stream(_: User = Depends(get_current_user_flexible)):
    """Server-Sent Events: publish started / succeeded / failed, as they happen."""
    queue = bus.subscribe()

    async def generator():
        try:
            yield bus.format_sse({"event": "hello", "at": ""})
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=20)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield bus.format_sse(message)
        finally:
            bus.unsubscribe(queue)

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


# --- uploaded media (served publicly so a post can reference an image) -----
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

# --- frontend (mounted last so /api wins) ----------------------------------
if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
