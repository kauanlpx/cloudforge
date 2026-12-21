from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_user_permissions, require_permission
from app.core.config import get_settings
from app.db.session import get_db
from app.models.core import Application, Deployment, Environment, Notification, User
from app.schemas.common import ApplicationCreate, ApplicationOut
from app.services.audit import record_audit
from app.services.queue import enqueue_job, publish_event

router = APIRouter(prefix="/applications", tags=["Aplicações"])


class ApplicationUpdate(BaseModel):
    description: Optional[str] = Field(default=None, max_length=1000)
    branch: Optional[str] = Field(default=None, min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9._/-]+$")
    dockerfile_path: Optional[str] = Field(default=None, min_length=1, max_length=200)


class DeployRequest(BaseModel):
    version: str = Field(min_length=1, max_length=64)
    notes: str = Field(default="", max_length=500)


class RollbackRequest(BaseModel):
    target_version: Optional[str] = Field(default=None, max_length=64)
    notes: str = Field(default="Rollback operacional", max_length=500)


def _validate_dockerfile_path(path: str) -> str:
    clean = path.strip().lstrip("/")
    if not clean or ".." in clean.split("/"):
        raise HTTPException(status_code=400, detail="Caminho do Dockerfile inválido")
    return clean


def _to_out(a: Application) -> ApplicationOut:
    return ApplicationOut(
        id=a.id,
        name=a.name,
        description=a.description,
        git_repo=a.git_repo,
        branch=a.branch,
        language=a.language,
        dockerfile_path=a.dockerfile_path,
        environment_id=a.environment_id,
        status=a.status,
        current_version=a.current_version,
        container_name=a.container_name,
        runtime_url=a.runtime_url,
        created_at=a.created_at,
    )


def _docker_container_op(container_name: str, method: str, suffix: str = "") -> None:
    proxy_url = get_settings().docker_proxy_url.strip().rstrip("/")
    if not proxy_url or not container_name:
        return
    try:
        with httpx.Client(timeout=8.0) as client:
            if method == "POST":
                client.post(f"{proxy_url}/containers/{container_name}{suffix}")
            elif method == "DELETE":
                client.delete(f"{proxy_url}/containers/{container_name}{suffix}")
    except httpx.HTTPError:
        pass


@router.get("", response_model=List[ApplicationOut])
def list_applications(
    _: User = Depends(require_permission("applications:read")),
    db: Session = Depends(get_db),
):
    apps = db.scalars(select(Application).order_by(desc(Application.created_at))).all()
    return [_to_out(a) for a in apps]


@router.post("", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    request: Request,
    current_user: User = Depends(require_permission("applications:write")),
    db: Session = Depends(get_db),
):
    env = db.scalar(select(Environment).where(Environment.id == payload.environment_id))
    if not env:
        raise HTTPException(status_code=404, detail="Ambiente não encontrado")

    existing = db.scalar(
        select(Application).where(
            Application.name == payload.name.strip(),
            Application.environment_id == payload.environment_id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Aplicação já cadastrada neste ambiente")

    dockerfile_clean = _validate_dockerfile_path(payload.dockerfile_path)
    app_obj = Application(
        name=payload.name.strip(),
        description=payload.description.strip(),
        git_repo=payload.git_repo.strip(),
        branch=payload.branch.strip(),
        language=payload.language.strip(),
        dockerfile_path=dockerfile_clean,
        environment_id=payload.environment_id,
    )
    db.add(app_obj)
    db.commit()
    db.refresh(app_obj)

    record_audit(
        db,
        action="applications.create",
        resource_type="application",
        resource_id=app_obj.id,
        actor=current_user,
        request=request,
        details={"name": app_obj.name, "environment": env.slug},
    )
    return _to_out(app_obj)


@router.patch("/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: str,
    payload: ApplicationUpdate,
    request: Request,
    current_user: User = Depends(require_permission("applications:write")),
    db: Session = Depends(get_db),
):
    app_obj = db.scalar(select(Application).where(Application.id == app_id))
    if not app_obj:
        raise HTTPException(status_code=404, detail="Aplicação não encontrada")

    if payload.description is not None:
        app_obj.description = payload.description.strip()
    if payload.branch is not None:
        app_obj.branch = payload.branch.strip()
    if payload.dockerfile_path is not None:
        app_obj.dockerfile_path = _validate_dockerfile_path(payload.dockerfile_path)

    db.commit()
    db.refresh(app_obj)
    record_audit(
        db,
        action="applications.update",
        resource_type="application",
        resource_id=app_obj.id,
        actor=current_user,
        request=request,
    )
    return _to_out(app_obj)


@router.post("/{app_id}/suspend", response_model=ApplicationOut)
def suspend_application(
    app_id: str,
    request: Request,
    current_user: User = Depends(require_permission("applications:write")),
    db: Session = Depends(get_db),
):
    app_obj = db.scalar(select(Application).where(Application.id == app_id))
    if not app_obj:
        raise HTTPException(status_code=404, detail="Aplicação não encontrada")

    suspending = app_obj.status != "suspended"
    app_obj.status = "suspended" if suspending else "running"
    if app_obj.container_name:
        _docker_container_op(app_obj.container_name, "POST", "/stop" if suspending else "/start")

    db.commit()
    db.refresh(app_obj)
    record_audit(
        db,
        action="applications.toggle_suspend",
        resource_type="application",
        resource_id=app_obj.id,
        actor=current_user,
        request=request,
        details={"status": app_obj.status},
    )
    return _to_out(app_obj)


@router.delete("/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    app_id: str,
    request: Request,
    current_user: User = Depends(require_permission("applications:write")),
    db: Session = Depends(get_db),
):
    app_obj = db.scalar(select(Application).where(Application.id == app_id))
    if not app_obj:
        raise HTTPException(status_code=404, detail="Aplicação não encontrada")
    name = app_obj.name
    container_name = app_obj.container_name
    db.delete(app_obj)
    db.commit()
    if container_name:
        _docker_container_op(container_name, "DELETE", "?force=true")
    record_audit(
        db,
        action="applications.delete",
        resource_type="application",
        resource_id=app_id,
        actor=current_user,
        request=request,
        details={"name": name},
    )


@router.get("/{app_id}/deployments")
def list_deployments(
    app_id: str,
    _: User = Depends(require_permission("applications:read")),
    db: Session = Depends(get_db),
):
    deps = db.scalars(
        select(Deployment)
        .where(Deployment.application_id == app_id)
        .order_by(desc(Deployment.created_at))
    ).all()
    return [
        {
            "id": d.id,
            "version": d.version,
            "previous_version": d.previous_version,
            "status": d.status,
            "is_rollback": d.is_rollback,
            "notes": d.notes,
            "logs": d.logs,
            "created_at": d.created_at,
        }
        for d in deps
    ]


@router.post("/{app_id}/deploy", status_code=status.HTTP_201_CREATED)
def deploy_application(
    app_id: str,
    payload: DeployRequest,
    request: Request,
    current_user: User = Depends(require_permission("deployments:execute")),
    db: Session = Depends(get_db),
):
    app_obj = db.scalar(select(Application).where(Application.id == app_id))
    if not app_obj:
        raise HTTPException(status_code=404, detail="Aplicação não encontrada")
    env = db.scalar(select(Environment).where(Environment.id == app_obj.environment_id))
    if not env:
        raise HTTPException(status_code=404, detail="Ambiente não encontrado")

    if env.requires_approval and "deployments:approve_prod" not in get_user_permissions(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Deploy em ambiente protegido exige permissão deployments:approve_prod",
        )

    settings = get_settings()
    async_docker = bool(settings.redis_url.strip() and settings.docker_proxy_url.strip())

    prev = app_obj.current_version
    dep = Deployment(
        application_id=app_obj.id,
        environment_id=env.id,
        version=payload.version.strip(),
        previous_version=prev,
        status="queued" if async_docker else "succeeded",
        triggered_by=current_user.id,
        notes=payload.notes.strip(),
        logs=(
            f"[deploy] Enfileirado para clone, build Docker e execução em {env.name}.\n"
            if async_docker
            else "[deploy] Registrado sem runtime Docker conectado.\n"
        ),
    )

    if async_docker:
        app_obj.status = "deploying"
    else:
        app_obj.current_version = dep.version
        app_obj.status = "running"

    db.add(dep)
    if not async_docker:
        db.add(
            Notification(
                title=f"Deploy concluído: {app_obj.name}",
                message=f"Versão {dep.version} implantada em {env.name}.",
                category="deployment",
            )
        )
    db.commit()
    db.refresh(dep)

    if async_docker:
        enqueue_job(
            dep.id,
            "deployment.execute",
            {
                "deployment_id": dep.id,
                "application_id": app_obj.id,
                "app_name": app_obj.name,
                "git_repo": app_obj.git_repo,
                "branch": app_obj.branch,
                "dockerfile_path": app_obj.dockerfile_path,
                "version": dep.version,
                "env_slug": env.slug,
            },
        )
    else:
        publish_event("deployment.succeeded", {"application": app_obj.name, "version": dep.version})

    record_audit(
        db,
        action="deployments.execute",
        resource_type="deployment",
        resource_id=dep.id,
        actor=current_user,
        request=request,
        details={"application": app_obj.name, "environment": env.slug, "version": dep.version},
    )
    return {
        "id": dep.id,
        "version": dep.version,
        "previous_version": dep.previous_version,
        "status": dep.status,
    }


@router.post("/{app_id}/rollback")
def rollback_application(
    app_id: str,
    payload: RollbackRequest,
    request: Request,
    current_user: User = Depends(require_permission("deployments:execute")),
    db: Session = Depends(get_db),
):
    app_obj = db.scalar(select(Application).where(Application.id == app_id))
    if not app_obj:
        raise HTTPException(status_code=404, detail="Aplicação não encontrada")
    env = db.scalar(select(Environment).where(Environment.id == app_obj.environment_id))
    if env and env.requires_approval and "deployments:approve_prod" not in get_user_permissions(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Rollback em produção exige permissão deployments:approve_prod",
        )

    last_dep = db.scalar(
        select(Deployment)
        .where(Deployment.application_id == app_id)
        .order_by(desc(Deployment.created_at))
    )
    target = payload.target_version or (last_dep.previous_version if last_dep else None)
    if not target or target == "0.0.0":
        raise HTTPException(status_code=400, detail="Não há versão anterior válida para rollback")

    settings = get_settings()
    async_docker = bool(settings.redis_url.strip() and settings.docker_proxy_url.strip())

    prev = app_obj.current_version
    rb = Deployment(
        application_id=app_obj.id,
        environment_id=app_obj.environment_id,
        version=target,
        previous_version=prev,
        status="queued" if async_docker else "succeeded",
        is_rollback=True,
        triggered_by=current_user.id,
        notes=payload.notes,
        logs=f"[rollback] Restaurando versão {target}...\n",
    )
    if async_docker:
        app_obj.status = "deploying"
    else:
        app_obj.current_version = target
        app_obj.status = "running"

    db.add(rb)
    db.commit()
    db.refresh(rb)

    if async_docker:
        enqueue_job(
            rb.id,
            "deployment.execute",
            {
                "deployment_id": rb.id,
                "application_id": app_obj.id,
                "app_name": app_obj.name,
                "git_repo": app_obj.git_repo,
                "branch": app_obj.branch,
                "dockerfile_path": app_obj.dockerfile_path,
                "version": target,
                "env_slug": env.slug if env else "development",
                "is_rollback": True,
            },
        )

    record_audit(
        db,
        action="deployments.rollback",
        resource_type="deployment",
        resource_id=rb.id,
        actor=current_user,
        request=request,
        details={"from": prev, "to": target},
    )
    return {"id": rb.id, "restored_version": target, "previous_version": prev, "status": rb.status}
