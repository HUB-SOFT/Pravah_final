"""Cron endpoint — for platforms that cannot host a long-running publisher.

On a normal server the publisher loop in :mod:`app.scheduler` runs inside the
web process and checks every two seconds. Serverless platforms (Vercel, Lambda)
have no long-lived process, so publishing is driven from outside instead:

    Vercel Cron, cron-job.org, GitHub Actions, or any scheduler that can make an
    HTTP request once a minute.

Both entry points call the same function, so behaviour is identical.

Security: the endpoint requires the shared secret in ``PRAVAH_CRON_TOKEN``. If
that variable is empty the endpoint is disabled rather than left open.
"""
from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import JSONResponse

from ..config import settings

router = APIRouter(prefix="/api/cron", tags=["Cron"])


def _check(token: str | None) -> None:
    if not settings.CRON_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Cron is disabled. Set PRAVAH_CRON_TOKEN on the server to enable it.",
        )
    if not token or token != settings.CRON_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid cron token")


@router.api_route("/publish-due", methods=["GET", "POST"])
def publish_due(x_cron_token: str | None = Header(default=None),
                token: str | None = Query(default=None)):
    """Publish every schedule that is due right now. Safe to call repeatedly."""
    _check(x_cron_token or token)

    from ..scheduler import run_due

    results = run_due()
    published = sum(1 for r in results if r.get("ok"))
    return JSONResponse({
        "checked_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "due": len(results),
        "published": published,
        "results": results,
    })
