"""Reference data: roles, platforms, campaigns, categories and templates."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, serializers
from ..config import settings
from ..database import get_db
from ..deps import client_ip, get_current_user, require_roles
from ..models import Campaign, Category, Template, User
from ..schemas import CampaignCreate, TemplateCreate

router = APIRouter(prefix="/api/meta", tags=["Reference Data"])

EDITORS = require_roles("admin", "manager", "creator")


@router.get("")
def reference_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {
        "roles": [{"key": k, "name": v, "short": v.split()[-1]} for k, v in settings.ROLES.items()],
        "platforms": settings.PLATFORMS,
        "platform_limits": settings.PLATFORM_LIMITS,
        "campaigns": [c.name for c in db.scalars(select(Campaign)).all()],
        "categories": [c.name for c in db.scalars(select(Category)).all()],
        "templates": [serializers.template_out(t) for t in db.scalars(select(Template)).all()],
        "me": serializers.user_out(user),
    }


@router.post("/templates", status_code=201)
def create_template(payload: TemplateCreate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="Template name is required")
    template = Template(name=payload.name, body=payload.body,
                        platforms=",".join(payload.platforms))
    db.add(template)
    audit.record(db, actor=user, action="TEMPLATE_CREATED", entity_name="Template",
                 entity_id=payload.name, ip_address=client_ip(request))
    db.commit()
    return {"template": serializers.template_out(template)}


@router.post("/campaigns", status_code=201)
def create_campaign(payload: CampaignCreate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(EDITORS)):
    if db.scalar(select(Campaign).where(Campaign.name == payload.name)):
        raise HTTPException(status_code=409, detail="Campaign name already exists")
    campaign = Campaign(name=payload.name, description=payload.description)
    db.add(campaign)
    db.commit()
    return {"campaign": serializers.campaign_out(campaign)}
