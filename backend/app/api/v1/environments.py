from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.models.core import Environment, User
from app.services.audit import record_audit

router = APIRouter(prefix="/environments", tags=["Ambientes"])


class EnvironmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    slug: str = Field(min_length=2, max_length=64, pattern="^[a-z0-9-]+$")
    requires_approval: bool = False
    cpu_quota: str = Field(default="4 cores", max_length=32)
    memory_quota: str = Field(default="8 GiB", max_length=32)
    variables_meta: Dict[str, str] = Field(default_factory=dict)


class EnvironmentUpdate(BaseModel):
    requires_approval: Optional[bool] = None
    cpu_quota: Optional[str] = Field(default=None, max_length=32)
    memory_quota: Optional[str] = Field(default=None, max_length=32)
    variables_meta: Optional[Dict[str, str]] = None


@router.get("")
def list_environments(
    _: User = Depends(require_permission("environments:read")),
    db: Session = Depends(get_db),
):
    envs = db.scalars(select(Environment).order_by(Environment.name)).all()
    return [
        {
            "id": e.id,
            "name": e.name,
            "slug": e.slug,
            "requires_approval": e.requires_approval,
            "cpu_quota": e.cpu_quota,
            "memory_quota": e.memory_quota,
            "variables_meta": e.variables_meta,
        }
        for e in envs
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_environment(
    payload: EnvironmentCreate,
    request: Request,
    current_user: User = Depends(require_permission("environments:write")),
    db: Session = Depends(get_db),
):
    if db.scalar(select(Environment).where(Environment.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="Slug de ambiente já existe")
    env = Environment(**payload.model_dump())
    db.add(env)
    db.commit()
    db.refresh(env)
    record_audit(
        db,
        action="environments.create",
        resource_type="environment",
        resource_id=env.id,
        actor=current_user,
        request=request,
        details={"slug": env.slug},
    )
    return {
        "id": env.id,
        "name": env.name,
        "slug": env.slug,
        "requires_approval": env.requires_approval,
        "cpu_quota": env.cpu_quota,
        "memory_quota": env.memory_quota,
        "variables_meta": env.variables_meta,
    }


@router.patch("/{env_id}")
def update_environment(
    env_id: str,
    payload: EnvironmentUpdate,
    request: Request,
    current_user: User = Depends(require_permission("environments:write")),
    db: Session = Depends(get_db),
):
    env = db.scalar(select(Environment).where(Environment.id == env_id))
    if not env:
        raise HTTPException(status_code=404, detail="Ambiente não encontrado")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(env, field, val)
    db.commit()
    db.refresh(env)
    record_audit(
        db,
        action="environments.update",
        resource_type="environment",
        resource_id=env.id,
        actor=current_user,
        request=request,
    )
    return {
        "id": env.id,
        "name": env.name,
        "slug": env.slug,
        "requires_approval": env.requires_approval,
        "cpu_quota": env.cpu_quota,
        "memory_quota": env.memory_quota,
        "variables_meta": env.variables_meta,
    }
