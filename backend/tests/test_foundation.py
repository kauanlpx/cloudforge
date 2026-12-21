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
def client(tmp_path):
    db_file = tmp_path / "test_cloudforge.db"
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
        yield tc


def test_health_reports_real_status_without_fake_metrics(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["service"] == "CloudForge"
    assert body["integrations"]["database"]["status"] == "connected"
    assert body["integrations"]["prometheus"]["status"] == "unconfigured"


def test_bootstrap_login_refresh_and_rbac(client):
    status_res = client.get("/api/v1/auth/bootstrap-status")
    assert status_res.status_code == 200
    assert status_res.json()["needs_bootstrap"] is True

    # Endpoint protegido deve recusar sem token
    unauth = client.get("/api/v1/dashboard/overview")
    assert unauth.status_code == 401

    # Bootstrap primeiro super_admin
    boot = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "admin@cloudforge.dev",
            "full_name": "Kauan Admin",
            "password": "StrongPassword!2026",
        },
    )
    assert boot.status_code == 201
    assert "super_admin" in boot.json()["roles"]

    # Segundo bootstrap deve falhar (409)
    boot_again = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "other@cloudforge.dev",
            "full_name": "Other",
            "password": "StrongPassword!2026",
        },
    )
    assert boot_again.status_code == 409

    # Login
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@cloudforge.dev", "password": "StrongPassword!2026"},
    )
    assert login.status_code == 200
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert "deployments:approve_prod" in me.json()["permissions"]

    # Criar aplicação real ligada a ambiente
    envs = client.get("/api/v1/environments", headers=headers).json()
    assert len(envs) == 3
    dev_env = next(e for e in envs if e["slug"] == "development")

    app_res = client.post(
        "/api/v1/applications",
        headers=headers,
        json={
            "name": "orders-api",
            "description": "Serviço de pedidos",
            "git_repo": "https://github.com/kauanlpx/orders-api",
            "branch": "main",
            "language": "Python",
            "environment_id": dev_env["id"],
        },
    )
    assert app_res.status_code == 201

    overview = client.get("/api/v1/dashboard/overview", headers=headers).json()
    assert overview["counts"]["applications_total"] == 1
    assert overview["infrastructure_metrics"]["status"] == "unconfigured"
    assert len(overview["recent_operations"]) >= 2

    # Refresh token rotation
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    # Reuso do refresh token antigo deve ser bloqueado
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reuse.status_code == 401


def test_brute_force_lockout(client):
    client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "sec@cloudforge.dev",
            "full_name": "Sec User",
            "password": "StrongPassword!2026",
        },
    )
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "sec@cloudforge.dev", "password": "WrongPassword!"},
        )
        assert r.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "sec@cloudforge.dev", "password": "StrongPassword!2026"},
    )
    assert locked.status_code == 423


def test_password_recovery_flow(client, monkeypatch):
    from app.api.v1 import auth as auth_router

    captured = {}

    def fake_send(to_email: str, token: str) -> bool:
        captured["email"] = to_email
        captured["token"] = token
        return True

    monkeypatch.setattr(auth_router, "send_reset_email", fake_send)
    settings = auth_router.get_settings()
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.org")

    client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "recover@cloudforge.dev",
            "full_name": "Recover User",
            "password": "OldPassword!2026",
        },
    )

    req = client.post("/api/v1/auth/forgot-password", json={"email": "recover@cloudforge.dev"})
    assert req.status_code == 200
    assert req.json()["smtp_configured"] is True
    assert captured["email"] == "recover@cloudforge.dev"

    res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": captured["token"], "new_password": "NewPassword!2026"},
    )
    assert res.status_code == 200

    # Token não pode ser reutilizado
    reuse = client.post(
        "/api/v1/auth/reset-password",
        json={"token": captured["token"], "new_password": "AnotherPass!2026"},
    )
    assert reuse.status_code == 400

    # Login funciona com a nova senha
    login_ok = client.post(
        "/api/v1/auth/login",
        json={"email": "recover@cloudforge.dev", "password": "NewPassword!2026"},
    )
    assert login_ok.status_code == 200
