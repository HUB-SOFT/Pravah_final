"""Requirement 1 — User Registration and Authentication.

Flow: register -> login (email + password) -> OTP verification -> session token.
Accounts lock temporarily after repeated failed logins.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..util import tmp_code
from ..config import settings
from ..database import get_db
from ..deps import client_ip, get_current_user
from ..models import OtpCode, User
from ..schemas import LoginRequest, OtpRequest, RegisterRequest
from ..security import (
    as_aware, create_access_token, generate_otp, hash_password, lockout_until,
    otp_expiry, verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _issue_otp(db: Session, user: User) -> str:
    """Create (or replace) an OTP for a user and return the code."""
    db.query(OtpCode).filter(OtpCode.user_id == user.id, OtpCode.consumed.is_(False)).delete()
    code = generate_otp()
    db.add(OtpCode(user_id=user.id, code=code, expires_at=otp_expiry()))
    db.commit()
    return code


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        code=tmp_code(),
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone or "—",
        password_hash=hash_password(payload.password),
        role=payload.role,
        account_status="Active",
        joined_on=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    db.add(user)
    db.flush()
    user.code = f"U-{1000 + user.id:04d}"
    audit.record(db, actor=None, action="USER_REGISTERED", entity_name="User_Master",
                 entity_id=user.code, ip_address=client_ip(request),
                 actor_label=user.full_name)
    db.commit()
    return {"message": "Account created", "user": serializers.user_out(user)}


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    ip = client_ip(request)

    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    locked_until = as_aware(user.locked_until)
    if locked_until and locked_until > datetime.now(timezone.utc):
        raise HTTPException(
            status_code=423,
            detail="Account locked after 5 failed attempts",
        )

    if user.account_status != "Active":
        raise HTTPException(status_code=403, detail="Account is suspended")

    if not verify_password(payload.password, user.password_hash):
        user.failed_attempts += 1
        if user.failed_attempts >= settings.MAX_FAILED_ATTEMPTS:
            user.locked_until = lockout_until()
            audit.record(db, actor=None, action="ACCOUNT_LOCKED", entity_name="User_Master",
                         entity_id=user.code, ip_address=ip, actor_label=user.full_name)
        else:
            audit.record(db, actor=None, action="LOGIN_FAILED", entity_name="User_Master",
                         entity_id=user.code, ip_address=ip, actor_label=user.full_name)
        db.commit()
        if user.failed_attempts >= settings.MAX_FAILED_ATTEMPTS:
            raise HTTPException(status_code=423,
                                detail="Account locked after 5 failed attempts")
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # credentials valid — issue an OTP for the second factor
    code = _issue_otp(db, user)
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()

    body = {
        "otp_required": True,
        "email": user.email,
        "message": "A one-time password was sent to your email",
        "expires_in_minutes": settings.OTP_TTL_MIN,
    }
    if settings.OTP_DEV_MODE:
        # Development convenience only — never returned when OTP_DEV_MODE is off.
        body["dev_otp"] = code
    return body


@router.post("/verify-otp")
def verify_otp(payload: OtpRequest, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired OTP")

    record = db.scalar(
        select(OtpCode).where(
            OtpCode.user_id == user.id,
            OtpCode.code == payload.otp,
            OtpCode.consumed.is_(False),
        )
    )
    if record is None or as_aware(record.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Invalid or expired OTP")

    record.consumed = True
    user.last_login_at = datetime.now(timezone.utc)
    token, expires_in = create_access_token(user_id=user.id, role=user.role, email=user.email)
    audit.record(db, actor=user, action="LOGIN", entity_name="User_Master",
                 entity_id=user.code, ip_address=client_ip(request))
    db.commit()

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": serializers.user_out(user),
    }


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return serializers.user_out(user)


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    audit.record(db, actor=user, action="LOGOUT", entity_name="User_Master",
                 entity_id=user.code, ip_address=client_ip(request))
    db.commit()
    return {"message": "Signed out"}
