from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.services.probes import probe_all_integrations

router = APIRouter(tags=["Saúde & Status"])


@router.get("/health")
def healthcheck(db: Session = Depends(get_db)):
    settings = get_settings()
    integrations = probe_all_integrations(db)
    overall = "healthy" if integrations["database"]["status"] == "connected" else "degraded"
    return {
        "service": settings.app_name,
        "environment": settings.app_env,
        "status": overall,
        "integrations": integrations,
    }
