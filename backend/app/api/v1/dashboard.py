from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.models.core import Application, AuditLog, Deployment, Environment, Incident, User
from app.services.probes import fetch_prometheus_metrics, probe_all_integrations

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview")
def dashboard_overview(
    _: User = Depends(require_permission("dashboard:read")),
    db: Session = Depends(get_db),
):
    apps_total = db.scalar(select(func.count()).select_from(Application)) or 0
    apps_running = (
        db.scalar(select(func.count()).select_from(Application).where(Application.status == "running"))
        or 0
    )
    envs_total = db.scalar(select(func.count()).select_from(Environment)) or 0
    deployments_total = db.scalar(select(func.count()).select_from(Deployment)) or 0
    deployments_failed = (
        db.scalar(select(func.count()).select_from(Deployment).where(Deployment.status == "failed"))
        or 0
    )
    incidents_active = (
        db.scalar(
            select(func.count())
            .select_from(Incident)
            .where(Incident.status.in_(["open", "investigating", "mitigating"]))
        )
        or 0
    )

    recent_logs = db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(10)).all()
    integrations = probe_all_integrations(db)
    metrics = fetch_prometheus_metrics()

    return {
        "counts": {
            "applications_total": apps_total,
            "applications_running": apps_running,
            "environments_total": envs_total,
            "deployments_total": deployments_total,
            "deployments_failed": deployments_failed,
            "incidents_active": incidents_active,
        },
        "infrastructure_metrics": metrics,
        "integrations": integrations,
        "recent_operations": [
            {
                "id": item.id,
                "actor_email": item.actor_email,
                "action": item.action,
                "resource_type": item.resource_type,
                "resource_id": item.resource_id,
                "status": item.status,
                "created_at": item.created_at,
            }
            for item in recent_logs
        ],
    }
