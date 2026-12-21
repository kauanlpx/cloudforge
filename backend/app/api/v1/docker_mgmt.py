import re

from fastapi import APIRouter, Depends, HTTPException, Request
import httpx
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import get_settings
from app.db.session import get_db
from app.models.core import User
from app.services.audit import record_audit

router = APIRouter(prefix="/docker", tags=["Docker Management"])
CONTAINER_ID_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")


def _proxy_base() -> str:
    url = get_settings().docker_proxy_url.strip().rstrip("/")
    if not url:
        raise HTTPException(
            status_code=503,
            detail="DOCKER_PROXY_URL não configurado. Nunca exponha o socket Docker diretamente.",
        )
    return url


@router.get("/overview")
def docker_overview(_: User = Depends(require_permission("infra:read"))):
    url = get_settings().docker_proxy_url.strip().rstrip("/")
    if not url:
        return {
            "status": "unconfigured",
            "containers": [],
            "images": [],
            "volumes": [],
            "networks": [],
        }

    try:
        with httpx.Client(timeout=3.0) as client:
            containers = client.get(f"{url}/containers/json", params={"all": "true"}).json()
            images = client.get(f"{url}/images/json").json()
            volumes = client.get(f"{url}/volumes").json().get("Volumes", [])
            networks = client.get(f"{url}/networks").json()
        return {
            "status": "connected",
            "containers": [
                {
                    "id": c.get("Id", "")[:12],
                    "names": [n.lstrip("/") for n in c.get("Names", [])],
                    "image": c.get("Image", ""),
                    "state": c.get("State", ""),
                    "status": c.get("Status", ""),
                }
                for c in containers
            ],
            "images": [
                {
                    "id": (i.get("Id", "").split(":")[-1])[:12],
                    "tags": i.get("RepoTags") or ["<none>"],
                    "size_mb": round((i.get("Size", 0) or 0) / (1024 * 1024), 1),
                }
                for i in images
            ],
            "volumes": [{"name": v.get("Name", ""), "driver": v.get("Driver", "")} for v in volumes],
            "networks": [{"name": n.get("Name", ""), "driver": n.get("Driver", "")} for n in networks],
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "detail": type(exc).__name__,
            "containers": [],
            "images": [],
            "volumes": [],
            "networks": [],
        }


@router.get("/containers/{container_id}/logs")
def container_logs(
    container_id: str,
    _: User = Depends(require_permission("infra:read")),
):
    if not CONTAINER_ID_RE.match(container_id):
        raise HTTPException(status_code=400, detail="ID de container inválido")
    base = _proxy_base()
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(
                f"{base}/containers/{container_id}/logs",
                params={"stdout": "true", "stderr": "true", "tail": "80"},
            )
            resp.raise_for_status()
        clean_lines = [
            line.lstrip("\x00\x01\x02\x03\x04\x05\x06\x07\x08")
            for line in resp.text.splitlines()
        ]
        return {"container_id": container_id, "logs": "\n".join(clean_lines[-80:])}
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Erro ao consultar Docker Proxy: {type(exc).__name__}")


@router.post("/containers/{container_id}/{action}")
def container_action(
    container_id: str,
    action: str,
    request: Request,
    current_user: User = Depends(require_permission("infra:execute")),
    db: Session = Depends(get_db),
):
    if action not in {"start", "stop", "restart"}:
        raise HTTPException(status_code=400, detail="Ação não permitida")
    if not CONTAINER_ID_RE.match(container_id):
        raise HTTPException(status_code=400, detail="ID de container inválido")

    base = _proxy_base()
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(f"{base}/containers/{container_id}/{action}")
            if resp.status_code not in (200, 204, 304):
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Falha no Docker Proxy: {type(exc).__name__}")

    record_audit(
        db,
        action=f"docker.{action}",
        resource_type="container",
        resource_id=container_id,
        actor=current_user,
        request=request,
    )
    return {"container_id": container_id, "action": action, "status": "ok"}
