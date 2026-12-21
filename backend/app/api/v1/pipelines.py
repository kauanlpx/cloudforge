from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_user_permissions, require_permission
from app.db.session import get_db
from app.models.core import Application, Environment, Pipeline, PipelineExecution, User
from app.services.audit import record_audit
from app.services.queue import enqueue_job

router = APIRouter(prefix="/pipelines", tags=["Pipelines CI/CD"])

DEFAULT_STAGES = [
    {"name": "tests", "status": "completed"},
    {"name": "static_analysis", "status": "completed"},
    {"name": "docker_build", "status": "completed"},
    {"name": "trivy_scan", "status": "completed"},
    {"name": "registry_push", "status": "completed"},
    {"name": "deploy", "status": "completed"},
]


class PipelineCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    application_id: str
    branch: str = Field(default="main", max_length=80)


class PipelineTriggerRequest(BaseModel):
    commit_sha: str = Field(default="HEAD", max_length=40)


@router.get("")
def list_pipelines(
    _: User = Depends(require_permission("applications:read")),
    db: Session = Depends(get_db),
):
    pipelines = db.scalars(select(Pipeline).order_by(desc(Pipeline.created_at))).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "application_id": p.application_id,
            "branch": p.branch,
            "stages_config": p.stages_config,
            "created_at": p.created_at,
        }
        for p in pipelines
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_pipeline(
    payload: PipelineCreate,
    request: Request,
    current_user: User = Depends(require_permission("applications:write")),
    db: Session = Depends(get_db),
):
    app_obj = db.scalar(select(Application).where(Application.id == payload.application_id))
    if not app_obj:
        raise HTTPException(status_code=404, detail="Aplicação não encontrada")

    pipe = Pipeline(
        name=payload.name.strip(),
        application_id=app_obj.id,
        branch=payload.branch.strip(),
        stages_config=[s["name"] for s in DEFAULT_STAGES],
    )
    db.add(pipe)
    db.commit()
    db.refresh(pipe)
    record_audit(
        db,
        action="pipelines.create",
        resource_type="pipeline",
        resource_id=pipe.id,
        actor=current_user,
        request=request,
    )
    return {"id": pipe.id, "name": pipe.name, "application_id": pipe.application_id, "branch": pipe.branch}


@router.get("/executions")
def list_executions(
    _: User = Depends(require_permission("applications:read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PipelineExecution).order_by(desc(PipelineExecution.created_at)).limit(50)
    ).all()
    return [
        {
            "id": r.id,
            "pipeline_id": r.pipeline_id,
            "status": r.status,
            "commit_sha": r.commit_sha,
            "requires_approval": r.requires_approval,
            "approved_by": r.approved_by,
            "duration_seconds": r.duration_seconds,
            "stages_status": r.stages_status,
            "logs": r.logs,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{pipeline_id}/run", status_code=status.HTTP_201_CREATED)
def trigger_pipeline(
    pipeline_id: str,
    payload: PipelineTriggerRequest,
    request: Request,
    current_user: User = Depends(require_permission("deployments:execute")),
    db: Session = Depends(get_db),
):
    pipe = db.scalar(select(Pipeline).where(Pipeline.id == pipeline_id))
    if not pipe:
        raise HTTPException(status_code=404, detail="Pipeline não encontrado")
    app_obj = db.scalar(select(Application).where(Application.id == pipe.application_id))
    env = db.scalar(select(Environment).where(Environment.id == app_obj.environment_id)) if app_obj else None

    needs_gate = bool(env and env.requires_approval)
    initial_status = "awaiting_approval" if needs_gate else "queued"
    queued_to_redis = False

    exec_obj = PipelineExecution(
        pipeline_id=pipe.id,
        status=initial_status,
        commit_sha=payload.commit_sha.strip(),
        requires_approval=needs_gate,
        stages_status=[{"name": s["name"], "status": "pending"} for s in DEFAULT_STAGES],
        logs=f"[pipeline] Execução iniciada por {current_user.email} ({payload.commit_sha})\n",
        triggered_by=current_user.id,
    )
    db.add(exec_obj)
    db.commit()
    db.refresh(exec_obj)

    if not needs_gate:
        queued_to_redis = enqueue_job(exec_obj.id, "pipeline.run", {"pipeline_id": pipe.id})
        if queued_to_redis:
            exec_obj.logs += "[worker] Tarefa enfileirada no Redis para processamento assíncrono.\n"
        else:
            exec_obj.logs += "[worker] Redis indisponível; execução aguardando worker.\n"
        db.commit()

    record_audit(
        db,
        action="pipelines.trigger",
        resource_type="pipeline_execution",
        resource_id=exec_obj.id,
        actor=current_user,
        request=request,
        details={"status": exec_obj.status, "queued": queued_to_redis},
    )
    return {"id": exec_obj.id, "status": exec_obj.status, "queued_to_redis": queued_to_redis}


@router.post("/executions/{execution_id}/approve")
def approve_execution(
    execution_id: str,
    request: Request,
    current_user: User = Depends(require_permission("deployments:approve_prod")),
    db: Session = Depends(get_db),
):
    exec_obj = db.scalar(select(PipelineExecution).where(PipelineExecution.id == execution_id))
    if not exec_obj:
        raise HTTPException(status_code=404, detail="Execução não encontrada")
    if exec_obj.status != "awaiting_approval":
        raise HTTPException(status_code=400, detail="Execução não está aguardando aprovação")
    if "deployments:approve_prod" not in get_user_permissions(current_user):
        raise HTTPException(status_code=403, detail="Sem permissão para aprovação de produção")

    exec_obj.status = "queued"
    exec_obj.approved_by = current_user.id
    exec_obj.logs += f"[approval] Aprovado por {current_user.email}\n"
    db.commit()
    enqueue_job(exec_obj.id, "pipeline.run", {"pipeline_id": exec_obj.pipeline_id, "approved": True})
    record_audit(
        db,
        action="pipelines.approve",
        resource_type="pipeline_execution",
        resource_id=exec_obj.id,
        actor=current_user,
        request=request,
    )
    return {"id": exec_obj.id, "status": exec_obj.status}


@router.post("/executions/{execution_id}/cancel")
def cancel_execution(
    execution_id: str,
    request: Request,
    current_user: User = Depends(require_permission("deployments:execute")),
    db: Session = Depends(get_db),
):
    exec_obj = db.scalar(select(PipelineExecution).where(PipelineExecution.id == execution_id))
    if not exec_obj:
        raise HTTPException(status_code=404, detail="Execução não encontrada")
    exec_obj.status = "cancelled"
    exec_obj.logs += f"[cancel] Cancelado por {current_user.email}\n"
    db.commit()
    record_audit(
        db,
        action="pipelines.cancel",
        resource_type="pipeline_execution",
        resource_id=exec_obj.id,
        actor=current_user,
        request=request,
    )
    return {"id": exec_obj.id, "status": exec_obj.status}
