from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.services.rbac_seed import seed_defaults


@pytest.fixture()
def auth_client(tmp_path):
    db_file = tmp_path / "test_modules.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestingSession() as db:
        seed_defaults(db)

    app = create_app()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        tc.post(
            "/api/v1/auth/bootstrap",
            json={
                "email": "super@cloudforge.dev",
                "full_name": "Super Admin",
                "password": "StrongPassword!2026",
            },
        )
        tokens = tc.post(
            "/api/v1/auth/login",
            json={"email": "super@cloudforge.dev", "password": "StrongPassword!2026"},
        ).json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        yield tc, headers


def test_deploy_rollback_and_production_rbac_gate(auth_client):
    tc, admin_headers = auth_client
    envs = tc.get("/api/v1/environments", headers=admin_headers).json()
    prod_env = next(e for e in envs if e["slug"] == "production")

    # Cria usuário developer (não possui deployments:approve_prod)
    u = tc.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "dev@cloudforge.dev",
            "full_name": "Dev User",
            "password": "StrongPassword!2026",
            "role_name": "developer",
        },
    )
    assert u.status_code == 201
    dev_tokens = tc.post(
        "/api/v1/auth/login",
        json={"email": "dev@cloudforge.dev", "password": "StrongPassword!2026"},
    ).json()
    dev_headers = {"Authorization": f"Bearer {dev_tokens['access_token']}"}

    # Cadastra app em produção como admin
    app_res = tc.post(
        "/api/v1/applications",
        headers=admin_headers,
        json={
            "name": "billing-api",
            "git_repo": "https://github.com/kauanlpx/billing-api",
            "language": "Python",
            "environment_id": prod_env["id"],
        },
    )
    assert app_res.status_code == 201
    app_id = app_res.json()["id"]

    # Validação de segurança contra git_repo e dockerfile_path inseguros
    bad_repo = tc.post(
        "/api/v1/applications",
        headers=admin_headers,
        json={
            "name": "bad-repo-app",
            "git_repo": "file:///etc/passwd",
            "language": "Python",
            "environment_id": prod_env["id"],
        },
    )
    assert bad_repo.status_code == 422

    bad_df = tc.post(
        "/api/v1/applications",
        headers=admin_headers,
        json={
            "name": "bad-df-app",
            "git_repo": "https://github.com/kauanlpx/sample",
            "dockerfile_path": "../../etc/Dockerfile",
            "language": "Python",
            "environment_id": prod_env["id"],
        },
    )
    assert bad_df.status_code == 400

    # Developer NÃO pode fazer deploy em produção
    denied = tc.post(
        f"/api/v1/applications/{app_id}/deploy",
        headers=dev_headers,
        json={"version": "1.0.0"},
    )
    assert denied.status_code == 403

    # Super admin pode fazer deploy e rollback
    d1 = tc.post(
        f"/api/v1/applications/{app_id}/deploy",
        headers=admin_headers,
        json={"version": "1.0.0"},
    )
    assert d1.status_code == 201
    d2 = tc.post(
        f"/api/v1/applications/{app_id}/deploy",
        headers=admin_headers,
        json={"version": "1.1.0"},
    )
    assert d2.status_code == 201

    rb = tc.post(
        f"/api/v1/applications/{app_id}/rollback",
        headers=admin_headers,
        json={},
    )
    assert rb.status_code == 200
    assert rb.json()["restored_version"] == "1.0.0"


def test_pipelines_iac_incidents_and_security(auth_client):
    tc, headers = auth_client
    envs = tc.get("/api/v1/environments", headers=headers).json()
    prod_env = next(e for e in envs if e["slug"] == "production")

    app_id = tc.post(
        "/api/v1/applications",
        headers=headers,
        json={
            "name": "core-gateway",
            "git_repo": "https://github.com/kauanlpx/core-gateway",
            "language": "TypeScript",
            "environment_id": prod_env["id"],
        },
    ).json()["id"]

    pipe = tc.post(
        "/api/v1/pipelines",
        headers=headers,
        json={"name": "core-ci", "application_id": app_id},
    )
    assert pipe.status_code == 201
    run_res = tc.post(
        f"/api/v1/pipelines/{pipe.json()['id']}/run",
        headers=headers,
        json={"commit_sha": "abc1234"},
    )
    assert run_res.status_code == 201
    assert run_res.json()["status"] == "awaiting_approval"

    appr = tc.post(
        f"/api/v1/pipelines/executions/{run_res.json()['id']}/approve",
        headers=headers,
    )
    assert appr.status_code == 200
    assert appr.json()["status"] == "queued"

    # Terraform apply exige aprovação explícita
    tf_proj = tc.post(
        "/api/v1/iac/terraform/projects",
        headers=headers,
        json={"name": "aws-core", "provider": "aws", "working_dir": "aws"},
    )
    assert tf_proj.status_code == 201
    tf_apply = tc.post(
        f"/api/v1/iac/terraform/projects/{tf_proj.json()['id']}/run",
        headers=headers,
        json={"command": "apply"},
    )
    assert tf_apply.status_code == 201
    assert tf_apply.json()["status"] == "awaiting_approval"

    # Incidentes
    inc = tc.post(
        "/api/v1/observability/incidents",
        headers=headers,
        json={"title": "Alta latência no gateway", "severity": "high"},
    )
    assert inc.status_code == 201
    upd = tc.patch(
        f"/api/v1/observability/incidents/{inc.json()['id']}",
        headers=headers,
        json={"status": "resolved", "resolution": "Rollback aplicado"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "resolved"

    # Bandit scan real
    scan = tc.post("/api/v1/security/scans/bandit", headers=headers)
    assert scan.status_code == 201
    assert scan.json()["high"] == 0

    # Secret scan real
    sec_scan = tc.post("/api/v1/security/scans/secrets", headers=headers)
    assert sec_scan.status_code == 201
    assert sec_scan.json()["high"] == 0

    # Terraform apply approval
    tf_appr = tc.post(
        f"/api/v1/iac/terraform/executions/{tf_apply.json()['id']}/approve",
        headers=headers,
    )
    assert tf_appr.status_code == 200
    assert tf_appr.json()["status"] in {"approved", "approved_unavailable"}
