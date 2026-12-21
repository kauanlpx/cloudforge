from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
import jwt
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, get_user_permissions
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.session import get_db
from app.models.core import PasswordResetToken, RefreshToken, Role, User
from app.schemas.common import (
    BootstrapAdminRequest,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserOut,
)
from app.services.audit import record_audit
from app.services.mailer import send_reset_email

router = APIRouter(prefix="/auth", tags=["Autenticação"])


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _issue_tokens(db: Session, user: User) -> TokenResponse:
    settings = get_settings()
    access = create_access_token(user.id, extra={"email": user.email})
    refresh, expires_at = create_refresh_token(user.id)
    db.add(RefreshToken(user_id=user.id, token_hash=hash_token(refresh), expires_at=expires_at))
    db.commit()
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.get("/bootstrap-status")
def bootstrap_status(db: Session = Depends(get_db)):
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    return {"needs_bootstrap": total_users == 0}


@router.post("/bootstrap", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def bootstrap_super_admin(
    payload: BootstrapAdminRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    if total_users > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrador inicial já foi configurado",
        )

    super_role = db.scalar(
        select(Role).options(selectinload(Role.permissions)).where(Role.name == "super_admin")
    )
    if not super_role:
        raise HTTPException(status_code=500, detail="Perfis RBAC padrão não inicializados")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    user.roles.append(super_role)
    db.add(user)
    db.commit()
    db.refresh(user)

    record_audit(
        db,
        action="auth.bootstrap",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request=request,
    )

    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=[r.name for r in user.roles],
        permissions=sorted(get_user_permissions(user)),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    email = payload.email.lower()
    user = db.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.email == email)
    )

    now = datetime.now(timezone.utc)
    if user and user.locked_until and _ensure_utc(user.locked_until) > now:
        record_audit(
            db,
            action="auth.login_blocked",
            resource_type="user",
            resource_id=user.id,
            status="blocked",
            actor=user,
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Conta temporariamente bloqueada por excesso de tentativas",
        )

    if not user or not verify_password(payload.password, user.password_hash):
        if user:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.max_failed_login_attempts:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            db.commit()
        record_audit(
            db,
            action="auth.login_failed",
            resource_type="user",
            resource_id=user.id if user else "",
            status="failed",
            actor_email=email,
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Conta desativada")

    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()

    tokens = _issue_tokens(db, user)
    record_audit(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request=request,
    )
    return tokens


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = decoded.get("sub")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token inválido")

    token_hash = hash_token(payload.refresh_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    now = datetime.now(timezone.utc)
    if not stored or stored.revoked_at is not None or _ensure_utc(stored.expires_at) <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revogado ou expirado")

    user = db.scalar(select(User).where(User.id == user_id))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuário indisponível")

    stored.revoked_at = now
    db.commit()
    return _issue_tokens(db, user)


@router.post("/logout")
def logout(
    payload: RefreshRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token_hash = hash_token(payload.refresh_token)
    stored = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.user_id == current_user.id,
        )
    )
    if stored and stored.revoked_at is None:
        stored.revoked_at = datetime.now(timezone.utc)
        db.commit()

    record_audit(
        db,
        action="auth.logout",
        resource_type="user",
        resource_id=current_user.id,
        actor=current_user,
        request=request,
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        is_active=current_user.is_active,
        roles=[r.name for r in current_user.roles],
        permissions=sorted(get_user_permissions(current_user)),
    )


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    email = payload.email.lower()
    user = db.scalar(select(User).where(User.email == email))
    smtp_configured = bool(settings.smtp_host.strip())

    if user and user.is_active:
        raw_token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            )
        )
        db.commit()
        if smtp_configured:
            try:
                send_reset_email(user.email, raw_token)
            except Exception as exc:
                record_audit(
                    db,
                    action="auth.password_reset_email_failed",
                    resource_type="user",
                    resource_id=user.id,
                    status="failed",
                    actor=user,
                    request=request,
                    details={"error": type(exc).__name__},
                )
        record_audit(
            db,
            action="auth.password_reset_requested",
            resource_type="user",
            resource_id=user.id,
            actor=user,
            request=request,
        )

    return {
        "smtp_configured": smtp_configured,
        "message": (
            "Se o e-mail existir, enviamos as instruções de redefinição."
            if smtp_configured
            else "SMTP não configurado neste ambiente. Utilize o comando CLI administrativo no servidor para redefinir a senha."
        ),
    }


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    token_hash = hash_token(payload.token.strip())
    record = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    if not record or record.used_at is not None or _ensure_utc(record.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token de redefinição inválido, usado ou expirado",
        )

    user = db.scalar(select(User).where(User.id == record.user_id))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Usuário indisponível")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    record.used_at = now
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()

    record_audit(
        db,
        action="auth.password_reset_completed",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request=request,
    )
    return {"status": "password_updated"}
