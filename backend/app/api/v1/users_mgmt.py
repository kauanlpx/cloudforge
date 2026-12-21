from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_permission
from app.core.security import hash_password
from app.db.session import get_db
from app.models.core import Notification, Role, User
from app.services.audit import record_audit

router = APIRouter(tags=["Usuários & Notificações"])


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=128)
    role_name: str = Field(default="developer")


class UserRoleUpdate(BaseModel):
    role_names: List[str] = Field(min_length=1)


class UserStatusUpdate(BaseModel):
    is_active: bool


@router.get("/users")
def list_users(
    _: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    users = db.scalars(
        select(User).options(selectinload(User.roles)).order_by(desc(User.created_at))
    ).all()
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "is_active": u.is_active,
                "roles": [r.name for r in u.roles],
                "created_at": u.created_at,
            }
            for u in users
        ],
        "available_roles": [{"id": r.id, "name": r.name, "description": r.description} for r in roles],
    }


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="E-mail já cadastrado")
    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if not role:
        raise HTTPException(status_code=404, detail="Perfil RBAC não encontrado")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    user.roles.append(role)
    db.add(user)
    db.commit()
    db.refresh(user)

    record_audit(
        db,
        action="users.create",
        resource_type="user",
        resource_id=user.id,
        actor=current_user,
        request=request,
        details={"role": role.name},
    )
    return {"id": user.id, "email": user.email, "roles": [role.name]}


@router.patch("/users/{user_id}/roles")
def update_user_roles(
    user_id: str,
    payload: UserRoleUpdate,
    request: Request,
    current_user: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    user = db.scalar(select(User).options(selectinload(User.roles)).where(User.id == user_id))
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    roles = db.scalars(select(Role).where(Role.name.in_(payload.role_names))).all()
    if not roles:
        raise HTTPException(status_code=404, detail="Nenhum perfil válido informado")
    user.roles = list(roles)
    db.commit()
    record_audit(
        db,
        action="users.roles_update",
        resource_type="user",
        resource_id=user.id,
        actor=current_user,
        request=request,
        details={"roles": [r.name for r in roles]},
    )
    return {"id": user.id, "roles": [r.name for r in roles]}


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: str,
    payload: UserStatusUpdate,
    request: Request,
    current_user: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    if user_id == current_user.id and not payload.is_active:
        raise HTTPException(status_code=400, detail="Não é possível desativar a própria conta")
    user = db.scalar(select(User).where(User.id == user_id))
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    user.is_active = payload.is_active
    db.commit()
    record_audit(
        db,
        action="users.status_update",
        resource_type="user",
        resource_id=user.id,
        actor=current_user,
        request=request,
        details={"is_active": user.is_active},
    )
    return {"id": user.id, "is_active": user.is_active}


@router.get("/notifications")
def list_notifications(
    _: User = Depends(require_permission("dashboard:read")),
    db: Session = Depends(get_db),
):
    items = db.scalars(select(Notification).order_by(desc(Notification.created_at)).limit(50)).all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in items
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    _: User = Depends(require_permission("dashboard:read")),
    db: Session = Depends(get_db),
):
    n = db.scalar(select(Notification).where(Notification.id == notification_id))
    if not n:
        raise HTTPException(status_code=404, detail="Notificação não encontrada")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}
