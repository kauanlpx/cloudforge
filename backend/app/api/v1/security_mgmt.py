import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess  # nosec B404
import sys

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.models.core import AuditLog, CredentialReference, SecurityScan, User
from app.services.audit import record_audit

router = APIRouter(prefix="/security", tags=["DevSecOps & Auditoria"])

SECRET_PATTERNS = [
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}")),
]


class CredentialRefCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    provider: str = Field(default="env", pattern="^(env|vault)$")
    reference_key: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=255)


@router.get("/scans")
def list_security_scans(
    _: User = Depends(require_permission("security:read")),
    db: Session = Depends(get_db),
):
    scans = db.scalars(select(SecurityScan).order_by(desc(SecurityScan.created_at)).limit(30)).all()
    return {
        "bandit_available": importlib.util.find_spec("bandit") is not None or shutil.which("bandit") is not None,
        "trivy_available": shutil.which("trivy") is not None,
        "scans": [
            {
                "id": s.id,
                "scanner": s.scanner,
                "target": s.target,
                "status": s.status,
                "critical_count": s.critical_count,
                "high_count": s.high_count,
                "medium_count": s.medium_count,
                "low_count": s.low_count,
                "findings": s.findings[:10],
                "created_at": s.created_at,
            }
            for s in scans
        ],
    }


@router.post("/scans/bandit", status_code=status.HTTP_201_CREATED)
def run_bandit_scan(
    request: Request,
    current_user: User = Depends(require_permission("security:read")),
    db: Session = Depends(get_db),
):
    has_bandit_mod = importlib.util.find_spec("bandit") is not None
    bandit_bin = shutil.which("bandit")
    if not has_bandit_mod and not bandit_bin:
        raise HTTPException(status_code=503, detail="Bandit não disponível neste ambiente")

    cmd = [sys.executable, "-m", "bandit"] if has_bandit_mod else [bandit_bin]
    app_dir = Path(__file__).resolve().parents[2]
    proc = subprocess.run(  # nosec B603
        [*cmd, "-r", str(app_dir), "-f", "json", "-q"],
        capture_output=True,
        text=True,
        timeout=30,
        shell=False,
    )
    results = []
    if proc.stdout.strip():
        try:
            results = json.loads(proc.stdout).get("results", [])
        except json.JSONDecodeError:
            results = []

    high = sum(1 for r in results if r.get("issue_severity") == "HIGH")
    med = sum(1 for r in results if r.get("issue_severity") == "MEDIUM")
    low = sum(1 for r in results if r.get("issue_severity") == "LOW")

    scan = SecurityScan(
        scanner="bandit",
        target="backend/app",
        status="completed",
        critical_count=0,
        high_count=high,
        medium_count=med,
        low_count=low,
        findings=[
            {
                "severity": r.get("issue_severity"),
                "test_id": r.get("test_id"),
                "issue_text": r.get("issue_text"),
                "filename": Path(r.get("filename", "")).name,
                "line_number": r.get("line_number"),
            }
            for r in results[:20]
        ],
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)
    record_audit(
        db,
        action="security.bandit_scan",
        resource_type="security_scan",
        resource_id=scan.id,
        actor=current_user,
        request=request,
        details={"high": high, "medium": med, "low": low},
    )
    return {"id": scan.id, "high": high, "medium": med, "low": low, "findings": scan.findings}


@router.post("/scans/secrets", status_code=status.HTTP_201_CREATED)
def run_secret_scan(
    request: Request,
    current_user: User = Depends(require_permission("security:read")),
    db: Session = Depends(get_db),
):
    scan_root = Path(__file__).resolve().parents[2]
    findings = []
    for path in scan_root.rglob("*.py"):
        if any(part in {".venv", "__pycache__", ".git"} for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                findings.append({"severity": "HIGH", "type": label, "file": path.name})

    scan = SecurityScan(
        scanner="secret-scan",
        target="backend/app",
        status="completed",
        critical_count=0,
        high_count=len(findings),
        medium_count=0,
        low_count=0,
        findings=findings[:20],
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)
    record_audit(
        db,
        action="security.secret_scan",
        resource_type="security_scan",
        resource_id=scan.id,
        actor=current_user,
        request=request,
        details={"high": len(findings)},
    )
    return {"id": scan.id, "high": len(findings), "findings": scan.findings}


@router.get("/audit-logs")
def list_audit_logs(
    _: User = Depends(require_permission("security:read")),
    db: Session = Depends(get_db),
):
    logs = db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(100)).all()
    return [
        {
            "id": entry.id,
            "actor_email": entry.actor_email,
            "action": entry.action,
            "resource_type": entry.resource_type,
            "resource_id": entry.resource_id,
            "status": entry.status,
            "ip_address": entry.ip_address,
            "details": entry.details,
            "created_at": entry.created_at,
        }
        for entry in logs
    ]


@router.get("/credentials-references")
def list_credential_refs(
    _: User = Depends(require_permission("security:read")),
    db: Session = Depends(get_db),
):
    refs = db.scalars(select(CredentialReference).order_by(desc(CredentialReference.created_at))).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "provider": r.provider,
            "reference_key": r.reference_key,
            "description": r.description,
            "created_at": r.created_at,
        }
        for r in refs
    ]


@router.post("/credentials-references", status_code=status.HTTP_201_CREATED)
def create_credential_ref(
    payload: CredentialRefCreate,
    request: Request,
    current_user: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    if db.scalar(select(CredentialReference).where(CredentialReference.name == payload.name.strip())):
        raise HTTPException(status_code=409, detail="Referência de credencial já existe")
    ref = CredentialReference(**payload.model_dump())
    db.add(ref)
    db.commit()
    db.refresh(ref)
    record_audit(
        db,
        action="security.credential_ref_create",
        resource_type="credential_reference",
        resource_id=ref.id,
        actor=current_user,
        request=request,
    )
    return {"id": ref.id, "name": ref.name, "provider": ref.provider, "reference_key": ref.reference_key}
