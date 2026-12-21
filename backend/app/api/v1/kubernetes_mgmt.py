from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import get_settings
from app.db.session import get_db
from app.models.core import KubernetesCluster, User
from app.services.audit import record_audit

router = APIRouter(prefix="/kubernetes", tags=["Kubernetes Management"])


class ClusterCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    api_server: str = Field(min_length=8, max_length=255)
    default_namespace: str = Field(default="default", max_length=80)


@router.get("/overview")
def kubernetes_overview(
    _: User = Depends(require_permission("infra:read")),
    db: Session = Depends(get_db),
):
    clusters = db.scalars(select(KubernetesCluster)).all()
    kubeconfig = get_settings().kubeconfig_path.strip()
    in_cluster_token = Path("/var/run/secrets/kubernetes.io/serviceaccount/token").exists()

    if not kubeconfig and not in_cluster_token:
        return {
            "status": "unconfigured",
            "detail": "Nenhum kubeconfig ou ServiceAccount in-cluster configurado.",
            "clusters": [
                {
                    "id": c.id,
                    "name": c.name,
                    "api_server": c.api_server,
                    "default_namespace": c.default_namespace,
                    "status": c.status,
                }
                for c in clusters
            ],
            "pods": [],
            "deployments": [],
            "nodes": [],
        }

    return {
        "status": "configured",
        "clusters": [
            {
                "id": c.id,
                "name": c.name,
                "api_server": c.api_server,
                "default_namespace": c.default_namespace,
                "status": c.status,
            }
            for c in clusters
        ],
        "pods": [],
        "deployments": [],
        "nodes": [],
    }


@router.post("/clusters", status_code=status.HTTP_201_CREATED)
def register_cluster(
    payload: ClusterCreate,
    request: Request,
    current_user: User = Depends(require_permission("infra:execute")),
    db: Session = Depends(get_db),
):
    if db.scalar(select(KubernetesCluster).where(KubernetesCluster.name == payload.name.strip())):
        raise HTTPException(status_code=409, detail="Cluster já cadastrado")
    cluster = KubernetesCluster(
        name=payload.name.strip(),
        api_server=payload.api_server.strip(),
        default_namespace=payload.default_namespace.strip(),
        status="registered",
    )
    db.add(cluster)
    db.commit()
    db.refresh(cluster)
    record_audit(
        db,
        action="kubernetes.cluster_register",
        resource_type="kubernetes_cluster",
        resource_id=cluster.id,
        actor=current_user,
        request=request,
    )
    return {"id": cluster.id, "name": cluster.name, "status": cluster.status}
