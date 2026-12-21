from pathlib import Path
import shutil
import subprocess  # nosec B404
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.models.core import (
    AnsibleExecution,
    AnsibleInventory,
    InfrastructureProject,
    TerraformExecution,
    User,
)
from app.services.audit import record_audit

router = APIRouter(prefix="/iac", tags=["Terraform & Ansible"])

TERRAFORM_ALLOWED_COMMANDS = {"fmt", "validate", "plan", "apply"}


class InfraProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    provider: str = Field(default="aws", pattern="^(aws|azure|gcp|local)$")
    working_dir: str = Field(min_length=1, max_length=200)


class TerraformRunRequest(BaseModel):
    command: str = Field(pattern="^(fmt|validate|plan|apply)$")


class AnsibleInventoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    groups: Dict[str, list[str]] = Field(default_factory=dict)


class AnsibleRunRequest(BaseModel):
    playbook_name: str = Field(min_length=2, max_length=120, pattern="^[a-zA-Z0-9_.-]+\\.ya?ml$")


@router.get("/terraform/projects")
def list_terraform_projects(
    _: User = Depends(require_permission("infra:read")),
    db: Session = Depends(get_db),
):
    projects = db.scalars(select(InfrastructureProject).order_by(desc(InfrastructureProject.created_at))).all()
    execs = db.scalars(select(TerraformExecution).order_by(desc(TerraformExecution.created_at)).limit(20)).all()
    return {
        "terraform_binary_available": shutil.which("terraform") is not None,
        "projects": [
            {
                "id": p.id,
                "name": p.name,
                "provider": p.provider,
                "working_dir": p.working_dir,
                "created_at": p.created_at,
            }
            for p in projects
        ],
        "executions": [
            {
                "id": e.id,
                "project_id": e.project_id,
                "command": e.command,
                "status": e.status,
                "requires_approval": e.requires_approval,
                "approved_by": e.approved_by,
                "output": e.output,
                "created_at": e.created_at,
            }
            for e in execs
        ],
    }


@router.post("/terraform/projects", status_code=status.HTTP_201_CREATED)
def create_terraform_project(
    payload: InfraProjectCreate,
    request: Request,
    current_user: User = Depends(require_permission("infra:execute")),
    db: Session = Depends(get_db),
):
    if ".." in payload.working_dir:
        raise HTTPException(status_code=400, detail="Caminho inválido")
    if db.scalar(select(InfrastructureProject).where(InfrastructureProject.name == payload.name.strip())):
        raise HTTPException(status_code=409, detail="Projeto já cadastrado")

    proj = InfrastructureProject(
        name=payload.name.strip(),
        provider=payload.provider,
        working_dir=payload.working_dir.strip(),
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    record_audit(
        db,
        action="terraform.project_create",
        resource_type="infrastructure_project",
        resource_id=proj.id,
        actor=current_user,
        request=request,
    )
    return {"id": proj.id, "name": proj.name, "provider": proj.provider}


@router.post("/terraform/projects/{project_id}/run", status_code=status.HTTP_201_CREATED)
def run_terraform(
    project_id: str,
    payload: TerraformRunRequest,
    request: Request,
    current_user: User = Depends(require_permission("infra:execute")),
    db: Session = Depends(get_db),
):
    if payload.command not in TERRAFORM_ALLOWED_COMMANDS:
        raise HTTPException(status_code=400, detail="Comando Terraform não permitido")

    proj = db.scalar(select(InfrastructureProject).where(InfrastructureProject.id == project_id))
    if not proj:
        raise HTTPException(status_code=404, detail="Projeto Terraform não encontrado")

    if payload.command == "apply":
        ex = TerraformExecution(
            project_id=proj.id,
            command="apply",
            status="awaiting_approval",
            requires_approval=True,
            output="terraform apply bloqueado até aprovação explícita.",
        )
        db.add(ex)
        db.commit()
        db.refresh(ex)
        record_audit(
            db,
            action="terraform.apply_requested",
            resource_type="terraform_execution",
            resource_id=ex.id,
            actor=current_user,
            request=request,
        )
        return {"id": ex.id, "status": ex.status, "output": ex.output}

    tf_bin = shutil.which("terraform")
    if not tf_bin:
        ex = TerraformExecution(
            project_id=proj.id,
            command=payload.command,
            status="unavailable",
            output="Binário terraform não instalado neste host/container.",
        )
        db.add(ex)
        db.commit()
        db.refresh(ex)
        return {"id": ex.id, "status": ex.status, "output": ex.output}

    safe_root = Path(__file__).resolve().parents[4] / "infrastructure" / "terraform"
    target_dir = (safe_root / proj.working_dir).resolve()
    if not str(target_dir).startswith(str(safe_root.resolve())) or not target_dir.exists():
        raise HTTPException(status_code=400, detail="Diretório Terraform fora do sandbox permitido")

    args = [tf_bin, payload.command]
    if payload.command == "plan":
        args.append("-no-color")
    elif payload.command == "fmt":
        args.append("-check")

    proc = subprocess.run(  # nosec B603
        args,
        cwd=str(target_dir),
        capture_output=True,
        text=True,
        timeout=30,
        shell=False,
    )
    ex = TerraformExecution(
        project_id=proj.id,
        command=payload.command,
        status="succeeded" if proc.returncode == 0 else "failed",
        output=(proc.stdout + "\n" + proc.stderr).strip()[:4000],
    )
    db.add(ex)
    db.commit()
    db.refresh(ex)
    record_audit(
        db,
        action=f"terraform.{payload.command}",
        resource_type="terraform_execution",
        resource_id=ex.id,
        actor=current_user,
        request=request,
        status=ex.status,
    )
    return {"id": ex.id, "status": ex.status, "output": ex.output}


@router.post("/terraform/executions/{execution_id}/approve")
def approve_terraform_apply(
    execution_id: str,
    request: Request,
    current_user: User = Depends(require_permission("deployments:approve_prod")),
    db: Session = Depends(get_db),
):
    ex = db.scalar(select(TerraformExecution).where(TerraformExecution.id == execution_id))
    if not ex:
        raise HTTPException(status_code=404, detail="Execução Terraform não encontrada")
    if ex.status != "awaiting_approval":
        raise HTTPException(status_code=400, detail="Execução não está aguardando aprovação")

    ex.approved_by = current_user.id
    tf_bin = shutil.which("terraform")
    if not tf_bin:
        ex.status = "approved_unavailable"
        ex.output += f"\n[approval] Aprovado por {current_user.email}; binário terraform ausente neste container."
    else:
        ex.status = "approved"
        ex.output += f"\n[approval] Aprovado por {current_user.email}."
    db.commit()
    record_audit(
        db,
        action="terraform.apply_approved",
        resource_type="terraform_execution",
        resource_id=ex.id,
        actor=current_user,
        request=request,
    )
    return {"id": ex.id, "status": ex.status, "output": ex.output}


@router.get("/ansible/inventories")
def list_ansible(
    _: User = Depends(require_permission("infra:read")),
    db: Session = Depends(get_db),
):
    invs = db.scalars(select(AnsibleInventory).order_by(desc(AnsibleInventory.created_at))).all()
    execs = db.scalars(select(AnsibleExecution).order_by(desc(AnsibleExecution.created_at)).limit(20)).all()
    return {
        "ansible_binary_available": shutil.which("ansible-playbook") is not None,
        "inventories": [{"id": i.id, "name": i.name, "groups": i.groups} for i in invs],
        "executions": [
            {
                "id": e.id,
                "inventory_id": e.inventory_id,
                "playbook_name": e.playbook_name,
                "status": e.status,
                "output": e.output,
                "created_at": e.created_at,
            }
            for e in execs
        ],
    }


@router.post("/ansible/inventories", status_code=status.HTTP_201_CREATED)
def create_inventory(
    payload: AnsibleInventoryCreate,
    request: Request,
    current_user: User = Depends(require_permission("infra:execute")),
    db: Session = Depends(get_db),
):
    if db.scalar(select(AnsibleInventory).where(AnsibleInventory.name == payload.name.strip())):
        raise HTTPException(status_code=409, detail="Inventário já existe")
    inv = AnsibleInventory(name=payload.name.strip(), groups=payload.groups)
    db.add(inv)
    db.commit()
    db.refresh(inv)
    record_audit(
        db,
        action="ansible.inventory_create",
        resource_type="ansible_inventory",
        resource_id=inv.id,
        actor=current_user,
        request=request,
    )
    return {"id": inv.id, "name": inv.name, "groups": inv.groups}


@router.post("/ansible/inventories/{inventory_id}/run", status_code=status.HTTP_201_CREATED)
def run_ansible_playbook(
    inventory_id: str,
    payload: AnsibleRunRequest,
    request: Request,
    current_user: User = Depends(require_permission("infra:execute")),
    db: Session = Depends(get_db),
):
    inv = db.scalar(select(AnsibleInventory).where(AnsibleInventory.id == inventory_id))
    if not inv:
        raise HTTPException(status_code=404, detail="Inventário não encontrado")

    has_bin = shutil.which("ansible-playbook") is not None
    ex = AnsibleExecution(
        inventory_id=inv.id,
        playbook_name=payload.playbook_name,
        status="unavailable" if not has_bin else "queued",
        output=(
            "Binário ansible-playbook não instalado neste container."
            if not has_bin
            else "Execução preparada em fila segura."
        ),
    )
    db.add(ex)
    db.commit()
    db.refresh(ex)
    record_audit(
        db,
        action="ansible.playbook_run",
        resource_type="ansible_execution",
        resource_id=ex.id,
        actor=current_user,
        request=request,
        status=ex.status,
    )
    return {"id": ex.id, "status": ex.status, "output": ex.output}
