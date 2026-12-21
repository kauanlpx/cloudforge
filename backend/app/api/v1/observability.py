import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import get_settings
from app.db.session import get_db
from app.models.core import Incident, MonitoringAlert, Notification, User
from app.services.audit import record_audit

router = APIRouter(prefix="/observability", tags=["Monitoramento, Logs & Incidentes"])

SENSITIVE_RE = re.compile(r"(password|token|secret|authorization)\s*[:=]\s*\S+", re.IGNORECASE)


def mask_sensitive(text: str) -> str:
    return SENSITIVE_RE.sub(lambda m: f"{m.group(1)}=***MASKED***", text)


class AlertCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    metric_query: str = Field(min_length=2, max_length=255)
    threshold: float
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    environment_id: Optional[str] = None


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=2000)
    severity: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    environment_id: Optional[str] = None
    application_id: Optional[str] = None


class IncidentUpdate(BaseModel):
    status: Optional[str] = Field(
        default=None, pattern="^(open|investigating|mitigating|resolved|closed)$"
    )
    root_cause: Optional[str] = Field(default=None, max_length=2000)
    resolution: Optional[str] = Field(default=None, max_length=2000)


@router.get("/metrics")
def query_prometheus(
    query: str = Query(default="up", max_length=200),
    _: User = Depends(require_permission("dashboard:read")),
):
    prom_url = get_settings().prometheus_url.strip().rstrip("/")
    if not prom_url:
        return {"status": "unconfigured", "query": query, "result": []}
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(f"{prom_url}/api/v1/query", params={"query": query})
            resp.raise_for_status()
            payload = resp.json()
        return {
            "status": "connected",
            "query": query,
            "result": payload.get("data", {}).get("result", []),
        }
    except Exception as exc:
        return {"status": "unavailable", "detail": type(exc).__name__, "query": query, "result": []}


@router.get("/logs")
def query_loki_logs(
    query: str = Query(default='{job=~".+"}', max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_permission("dashboard:read")),
):
    loki_url = get_settings().loki_url.strip().rstrip("/")
    if not loki_url:
        return {"status": "unconfigured", "entries": []}
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(
                f"{loki_url}/loki/api/v1/query_range",
                params={"query": query, "limit": str(limit)},
            )
            resp.raise_for_status()
            streams = resp.json().get("data", {}).get("result", [])
        entries = []
        for s in streams:
            labels = s.get("stream", {})
            for ts, line in s.get("values", []):
                entries.append({"timestamp": ts, "labels": labels, "line": mask_sensitive(line)})
        return {"status": "connected", "entries": entries}
    except Exception as exc:
        return {"status": "unavailable", "detail": type(exc).__name__, "entries": []}


@router.get("/alerts")
def list_alerts(
    _: User = Depends(require_permission("dashboard:read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(MonitoringAlert).order_by(desc(MonitoringAlert.created_at))).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "metric_query": a.metric_query,
            "threshold": a.threshold,
            "severity": a.severity,
            "enabled": a.enabled,
            "state": a.state,
            "created_at": a.created_at,
        }
        for a in rows
    ]


@router.post("/alerts", status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreate,
    request: Request,
    current_user: User = Depends(require_permission("infra:execute")),
    db: Session = Depends(get_db),
):
    alert = MonitoringAlert(**payload.model_dump())
    db.add(alert)
    db.commit()
    db.refresh(alert)
    record_audit(
        db,
        action="monitoring.alert_create",
        resource_type="monitoring_alert",
        resource_id=alert.id,
        actor=current_user,
        request=request,
    )
    return {"id": alert.id, "name": alert.name, "threshold": alert.threshold}


@router.get("/incidents")
def list_incidents(
    _: User = Depends(require_permission("dashboard:read")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(Incident).order_by(desc(Incident.created_at))).all()
    return [
        {
            "id": i.id,
            "title": i.title,
            "description": i.description,
            "severity": i.severity,
            "status": i.status,
            "root_cause": i.root_cause,
            "resolution": i.resolution,
            "created_at": i.created_at,
        }
        for i in rows
    ]


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    request: Request,
    current_user: User = Depends(require_permission("applications:write")),
    db: Session = Depends(get_db),
):
    inc = Incident(**payload.model_dump(), assignee_id=current_user.id)
    db.add(inc)
    db.add(
        Notification(
            title=f"Incidente aberto ({inc.severity})",
            message=inc.title,
            category="incident",
        )
    )
    db.commit()
    db.refresh(inc)
    record_audit(
        db,
        action="incidents.create",
        resource_type="incident",
        resource_id=inc.id,
        actor=current_user,
        request=request,
    )
    return {"id": inc.id, "title": inc.title, "status": inc.status}


@router.patch("/incidents/{incident_id}")
def update_incident(
    incident_id: str,
    payload: IncidentUpdate,
    request: Request,
    current_user: User = Depends(require_permission("applications:write")),
    db: Session = Depends(get_db),
):
    inc = db.scalar(select(Incident).where(Incident.id == incident_id))
    if not inc:
        raise HTTPException(status_code=404, detail="Incidente não encontrado")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(inc, field, val)
    if inc.status == "resolved":
        db.add(
            Notification(
                title="Incidente resolvido",
                message=inc.title,
                category="incident",
            )
        )
    db.commit()
    db.refresh(inc)
    record_audit(
        db,
        action="incidents.update",
        resource_type="incident",
        resource_id=inc.id,
        actor=current_user,
        request=request,
        details={"status": inc.status},
    )
    return {"id": inc.id, "status": inc.status, "root_cause": inc.root_cause, "resolution": inc.resolution}
