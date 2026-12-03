"""Shared FastAPI dependencies: current user, role guards, request metadata."""
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)

_UNAUTH = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise _UNAUTH
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired — please sign in again")
    except jwt.PyJWTError:
        raise _UNAUTH

    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise _UNAUTH
    if user.account_status != "Active":
        raise HTTPException(status_code=403, detail="Account is suspended")
    return user


def get_current_user_flexible(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate from the Authorization header *or* a ``?token=`` query.

    Browsers cannot attach headers to a popup navigation or an
    ``EventSource`` connection, so the OAuth popup and the live event stream
    pass the same JWT as a query parameter. Everything else uses the header.
    """
    raw = credentials.credentials if credentials and credentials.credentials else None
    if not raw:
        raw = request.query_params.get("token") or None
    if not raw:
        raise _UNAUTH
    try:
        payload = decode_access_token(raw)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired — please sign in again")
    except jwt.PyJWTError:
        raise _UNAUTH
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise _UNAUTH
    if user.account_status != "Active":
        raise HTTPException(status_code=403, detail="Account is suspended")
    return user


def require_roles(*roles: str):
    """Dependency factory enforcing role-based access control."""

    def _guard(user: User = Depends(get_current_user)) -> User:
        if roles and user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: insufficient privileges",
            )
        return user

    return _guard


def client_ip(request: Request) -> str:
    """Best-effort client address, honouring a single proxy hop."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "—"


def require_admin(user: User = Depends(require_roles("admin"))) -> User:
    return user


# Convenience role sets used by the routers.
ANY_ROLE = ("admin", "manager", "creator", "analyst")
EDITORIAL = ("admin", "manager", "creator")
REVIEWERS = ("admin", "manager")
ANALYSTS = ("admin", "manager", "analyst")
