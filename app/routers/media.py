"""Requirement 5 — Media Library Management.

Files are stored under ``data/uploads`` and served from ``/uploads``, so an
image attached to a post has a URL the platform can fetch, as well as bytes
that LinkedIn and Telegram can upload directly.
"""
import os
import uuid
from pathlib import Path

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..util import tmp_code
from ..database import get_db
from ..deps import client_ip, require_roles
from ..models import Media, Post, User
from ..schemas import MediaCreate

router = APIRouter(prefix="/api/media", tags=["Media Library"])

EDITORS = require_roles("admin", "manager", "creator")


@router.get("")
def list_media(
    db: Session = Depends(get_db),
    _: User = Depends(EDITORS),
    tag: str | None = Query(default=None),
    q: str | None = Query(default=None),
):
    stmt = select(Media).order_by(Media.id)
    rows = db.scalars(stmt).all()
    if tag and tag != "all":
        rows = [m for m in rows if tag in m.tag_list()]
    if q:
        needle = q.lower()
        rows = [m for m in rows
                if needle in m.file_name.lower() or any(needle in t for t in m.tag_list())]
    all_tags = sorted({t for m in db.scalars(select(Media)).all() for t in m.tag_list()})
    return {
        "items": [serializers.media_out(m) for m in rows],
        "total": len(rows),
        "tags": all_tags,
    }


@router.post("", status_code=201)
def create_media(payload: MediaCreate, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    if payload.file_type.upper() not in {"JPG", "JPEG", "PNG", "MP4"}:
        raise HTTPException(status_code=400, detail="Unsupported file format")

    media = Media(
        code=tmp_code(),
        file_name=payload.file_name,
        file_type=payload.file_type.upper(),
        file_size=f"{payload.file_size_mb:.1f} MB",
        storage_path=f"media/{payload.file_name}",
        dimensions=payload.dimensions,
        tags=",".join(t.strip() for t in payload.tags if t.strip()),
        hue=(hash(payload.file_name) % 360),
        uploaded_by=user.id,
    )
    db.add(media)
    db.flush()
    media.code = f"M-{100 + media.id:03d}"
    audit.record(db, actor=user, action="MEDIA_UPLOADED", entity_name="Media_Library",
                 entity_id=media.code, ip_address=client_ip(request))
    db.commit()
    return {"media": serializers.media_out(media)}


@router.delete("/{media_id}")
def delete_media(media_id: int, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    media = db.get(Media, media_id)
    if media is None:
        raise HTTPException(status_code=404, detail="Media not found")

    # Guard: a media item attached to any post cannot be removed. Posts record
    # the media ids they use, so this is a real reference check rather than a
    # substring match on the caption.
    def _references(p: Post) -> bool:
        ids = [x for x in (p.media_ids or "").split(",") if x]
        if str(media.id) in ids:
            return True
        return media.file_name in (p.caption or "") or media.code in (p.caption or "")

    referencing = [p for p in db.scalars(select(Post)).all() if _references(p)]
    if referencing:
        raise HTTPException(status_code=409, detail="Media is in use and cannot be deleted")

    audit.record(db, actor=user, action="MEDIA_DELETED", entity_name="Media_Library",
                 entity_id=media.code, ip_address=client_ip(request))
    db.delete(media)
    db.commit()
    return {"message": "Media deleted"}


ALLOWED = {"jpg": "JPG", "jpeg": "JPG", "png": "PNG", "mp4": "MP4"}
MAX_BYTES = 25 * 1024 * 1024


@router.post("/upload", status_code=201)
async def upload_media(request: Request, file: UploadFile = File(...),
                       tags: str = Form(""), db: Session = Depends(get_db),
                       user: User = Depends(EDITORS)):
    """Store a real file so it can be attached to a post and published."""
    original = Path(file.filename or "asset.png").name
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if ext not in ALLOWED:
        raise HTTPException(status_code=400, detail="Unsupported file format — use JPG, PNG or MP4")

    payload = await file.read()
    if not payload:
        raise HTTPException(status_code=400, detail="The file is empty")
    if len(payload) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="File size exceeds the allowed limit (25 MB)")

    stored = f"{uuid.uuid4().hex[:12]}.{ext}"
    from ..config import UPLOAD_DIR
    target = Path(UPLOAD_DIR) / stored
    target.write_bytes(payload)

    dimensions = "—"
    if ALLOWED[ext] != "MP4":
        try:
            from PIL import Image
            with Image.open(target) as img:
                dimensions = f"{img.width}×{img.height}"
        except Exception:
            pass

    media = Media(
        code=tmp_code(), file_name=original, file_type=ALLOWED[ext],
        file_size=f"{len(payload) / (1024 * 1024):.1f} MB",
        storage_path=f"media/{stored}", dimensions=dimensions,
        tags=",".join(t.strip() for t in tags.split(",") if t.strip()),
        hue=(abs(hash(original)) % 360), uploaded_by=user.id,
    )
    db.add(media)
    db.flush()
    media.code = f"M-{100 + media.id:03d}"
    audit.record(db, actor=user, action="MEDIA_UPLOADED", entity_name="Media_Library",
                 entity_id=media.code, ip_address=client_ip(request))
    db.commit()

    data = serializers.media_out(media)
    data["url"] = f"/uploads/{stored}"
    return {"media": data}
