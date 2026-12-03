"""Requirements 4 & 6 — Content Creation/Editing and Organisation/Versioning."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..util import tmp_code
from ..config import settings
from ..database import get_db
from ..deps import client_ip, require_roles
from ..models import Approval, Post, PostVersion, User
from ..schemas import PostCreate, PostUpdate

router = APIRouter(prefix="/api/posts", tags=["Content"])

EDITORS = require_roles("admin", "manager", "creator")
VIEWERS = require_roles("admin", "manager", "creator", "analyst")


def _author_map(db: Session) -> dict[int, str]:
    return {u.id: u.full_name for u in db.scalars(select(User)).all()}


# Fields captured in a version snapshot and restored from one.
_SNAPSHOT_FIELDS = (
    "title", "caption", "hashtags", "link_url", "platforms", "category", "campaign",
)


def _snapshot(post: Post) -> str:
    """Full-content snapshot of a post at its current version."""
    return json.dumps({f: getattr(post, f) for f in _SNAPSHOT_FIELDS})


@router.get("")
def list_posts(
    db: Session = Depends(get_db),
    user: User = Depends(VIEWERS),
    status_filter: str | None = Query(default=None, alias="status"),
    campaign: str | None = Query(default=None),
    q: str | None = Query(default=None),
    mine: bool = Query(default=False),
):
    rows = db.scalars(select(Post).order_by(Post.id.desc())).all()
    if status_filter and status_filter != "all":
        rows = [p for p in rows if p.post_status == status_filter]
    if campaign:
        rows = [p for p in rows if p.campaign == campaign]
    if mine:
        rows = [p for p in rows if p.creator_id == user.id]
    if q:
        needle = q.lower()
        rows = [p for p in rows
                if needle in p.title.lower() or needle in p.campaign.lower()]
    authors = _author_map(db)
    return {
        "items": [serializers.post_out(p, author_name=authors.get(p.creator_id, "")) for p in rows],
        "total": len(rows),
    }


@router.get("/{post_id}")
def get_post(post_id: int, db: Session = Depends(get_db), _: User = Depends(VIEWERS)):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found or already published")
    authors = _author_map(db)
    return serializers.post_out(post, author_name=authors.get(post.creator_id, ""))


@router.post("", status_code=201)
def create_post(payload: PostCreate, request: Request,
                db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    if not payload.caption.strip():
        raise HTTPException(status_code=400, detail="Caption is empty")
    try:
        payload.validate_limits()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    post = Post(
        code=tmp_code(), creator_id=user.id, title=payload.title, caption=payload.caption,
        hashtags=payload.hashtags, link_url=payload.link_url,
        platforms=",".join(payload.platforms), category=payload.category,
        campaign=payload.campaign, post_status="Draft", version_no=1,
        media_count=len(payload.media_ids),
        media_ids=",".join(str(i) for i in payload.media_ids),
    )
    db.add(post)
    db.flush()
    post.code = f"P-{2000 + post.id:04d}"
    db.add(PostVersion(post_id=post.id, version_no=1, author_id=user.id,
                       note="Initial draft created", snapshot=_snapshot(post)))
    audit.record(db, actor=user, action="POST_CREATED", entity_name="Content_Master",
                 entity_id=post.code, ip_address=client_ip(request))
    db.commit()
    return {"post": serializers.post_out(post, author_name=user.full_name)}


@router.patch("/{post_id}")
def update_post(post_id: int, payload: PostUpdate, request: Request,
                db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found or already published")
    if post.post_status == "Published":
        raise HTTPException(status_code=409, detail="Post not found or already published")

    data = payload.model_dump(exclude_unset=True)
    note = data.pop("change_note", "Edited")

    if "platforms" in data and data["platforms"] is not None:
        data["platforms"] = ",".join(data["platforms"])
    if "caption" in data and data["caption"] is not None:
        platforms = (data.get("platforms") or post.platforms or "").split(",")
        for p in platforms:
            limit = settings.PLATFORM_LIMITS.get(p)
            if limit and len(data["caption"]) > limit:
                raise HTTPException(
                    status_code=400,
                    detail=f"Character limit exceeded for selected platform: {p} allows {limit}",
                )

    for field, value in data.items():
        if value is not None:
            setattr(post, field, value)
    post.version_no += 1
    db.add(PostVersion(post_id=post.id, version_no=post.version_no, author_id=user.id,
                       note=note, snapshot=_snapshot(post)))
    audit.record(db, actor=user, action="POST_UPDATED", entity_name="Content_Master",
                 entity_id=post.code, ip_address=client_ip(request))
    db.commit()
    return {"post": serializers.post_out(post, author_name=user.full_name)}


@router.post("/{post_id}/duplicate", status_code=201)
def duplicate_post(post_id: int, db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    clone = Post(
        code=tmp_code(), creator_id=user.id, title=f"{post.title} (copy)",
        caption=post.caption, hashtags=post.hashtags, link_url=post.link_url,
        platforms=post.platforms, category=post.category, campaign=post.campaign,
        post_status="Draft", version_no=1, media_count=post.media_count,
        media_ids=post.media_ids,
    )
    db.add(clone)
    db.flush()
    clone.code = f"P-{2000 + clone.id:04d}"
    db.commit()
    return {"post": serializers.post_out(clone, author_name=user.full_name)}


@router.delete("/{post_id}")
def delete_post(post_id: int, request: Request,
                db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.post_status == "Published":
        raise HTTPException(status_code=409, detail="Post not found or already published")
    audit.record(db, actor=user, action="POST_DELETED", entity_name="Content_Master",
                 entity_id=post.code, ip_address=client_ip(request))
    db.query(PostVersion).filter(PostVersion.post_id == post.id).delete()
    db.delete(post)
    db.commit()
    return {"message": "Post deleted"}


# ------------------------------------------------------------- versions -----
@router.get("/{post_id}/versions")
def list_versions(post_id: int, db: Session = Depends(get_db), _: User = Depends(VIEWERS)):
    rows = db.scalars(
        select(PostVersion).where(PostVersion.post_id == post_id)
        .order_by(PostVersion.version_no.desc())
    ).all()
    authors = _author_map(db)
    return {"items": [serializers.version_out(v, authors.get(v.author_id, "—")) for v in rows]}


@router.post("/{post_id}/versions/{version_no}/restore")
def restore_version(post_id: int, version_no: int, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.post_status == "Published":
        raise HTTPException(status_code=409, detail="Cannot restore a version of a published post")

    version = db.scalar(select(PostVersion).where(
        PostVersion.post_id == post_id, PostVersion.version_no == version_no))
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")

    # Apply the stored snapshot so the restore actually changes the content.
    try:
        snap = json.loads(version.snapshot or "{}")
    except ValueError:
        snap = {}
    for field in _SNAPSHOT_FIELDS:
        if field in snap and snap[field] is not None:
            setattr(post, field, snap[field])

    post.version_no += 1
    db.add(PostVersion(post_id=post.id, version_no=post.version_no, author_id=user.id,
                       note=f"Restored version {version_no}",
                       snapshot=_snapshot(post)))
    audit.record(db, actor=user, action="VERSION_RESTORED", entity_name="Content_Master",
                 entity_id=post.code, ip_address=client_ip(request))
    db.commit()
    return {"post": serializers.post_out(post, author_name=user.full_name),
            "message": f"Version {version_no} restored as the current draft"}


# -------------------------------------------------------------- submit ------
@router.post("/{post_id}/submit", status_code=201)
def submit_for_review(post_id: int, request: Request,
                      db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    if not post.caption.strip():
        raise HTTPException(status_code=400, detail="Caption is empty")

    post.post_status = "In review"
    approval = Approval(code=tmp_code(), post_id=post.id, version_no=post.version_no,
                        decision="pending", priority="Normal")
    db.add(approval)
    db.flush()
    approval.code = f"R-{500 + approval.id:03d}"
    audit.record(db, actor=user, action="POST_SUBMITTED", entity_name="Approval_Record",
                 entity_id=approval.code, ip_address=client_ip(request))
    db.commit()
    return {"approval_id": approval.code,
            "post": serializers.post_out(post, author_name=user.full_name)}
