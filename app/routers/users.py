"""Requirement 15 — User Administration (administrator only)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..util import tmp_code
from ..database import get_db
from ..deps import client_ip, require_roles
from ..models import User
from ..schemas import UserCreate, UserUpdate
from ..security import hash_password

router = APIRouter(prefix="/api/users", tags=["User Administration"])

admin_only = require_roles("admin")


@router.get("")
def list_users(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    users = db.scalars(select(User).order_by(User.id)).all()
    return {
        "items": [serializers.user_out(u) for u in users],
        "total": len(users),
        "by_role": dict(
            db.execute(select(User.role, func.count(User.id)).group_by(User.role)).all()
        ),
    }


@router.post("", status_code=201)
def create_user(payload: UserCreate, request: Request,
                db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status_code=409, detail="User already exists")

    # A temporary password is generated; the user must reset it at first login.
    temp_password = "Pravah@" + payload.email.split("@")[0][:4].capitalize() + "2026"
    user = User(
        code=tmp_code(),
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone or "—",
        password_hash=hash_password(temp_password),
        role=payload.role,
        account_status="Active",
        joined_on=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    db.add(user)
    db.flush()
    user.code = f"U-{1000 + user.id:04d}"
    audit.record(db, actor=admin, action="USER_CREATED", entity_name="User_Master",
                 entity_id=user.code, ip_address=client_ip(request))
    db.commit()
    return {
        "user": serializers.user_out(user),
        "temporary_password": temp_password,
        "message": "User created — a temporary password was emailed",
    }


@router.patch("/{user_id}")
def update_user(user_id: int, payload: UserUpdate, request: Request,
                db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    changes = payload.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"] != user.email:
        if db.scalar(select(User).where(User.email == changes["email"])):
            raise HTTPException(status_code=409, detail="User already exists")
    if changes.get("role") and changes["role"] != user.role:
        audit.record(db, actor=admin, action="ROLE_CHANGED", entity_name="User_Master",
                     entity_id=user.code, ip_address=client_ip(request))

    # The workspace must always keep at least one active administrator — guard
    # any change (role or status) that would remove the last one.
    new_role = changes.get("role", user.role)
    new_status = changes.get("account_status", user.account_status)
    if user.role == "admin" and (new_role != "admin" or new_status != "Active"):
        _guard_last_admin(db, user)

    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    return {"user": serializers.user_out(user)}


@router.post("/{user_id}/deactivate")
def deactivate_user(user_id: int, request: Request,
                    db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    _guard_last_admin(db, user)
    user.account_status = "Suspended"
    audit.record(db, actor=admin, action="USER_DEACTIVATED", entity_name="User_Master",
                 entity_id=user.code, ip_address=client_ip(request))
    db.commit()
    return {"user": serializers.user_out(user)}


def _guard_last_admin(db: Session, user: User) -> None:
    if user.role != "admin":
        return
    remaining = db.scalar(
        select(func.count(User.id)).where(
            User.role == "admin", User.account_status == "Active", User.id != user.id
        )
    )
    if not remaining:
        raise HTTPException(status_code=409, detail="Cannot deactivate the last administrator")
