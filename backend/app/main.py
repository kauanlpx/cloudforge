import asyncio
from contextlib import asynccontextmanager
import time

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
import jwt
import redis.asyncio as aioredis

from app.api.v1 import (
    applications,
    auth,
    dashboard,
    docker_mgmt,
    environments,
    health,
    iac_ansible,
    kubernetes_mgmt,
    observability,
    pipelines,
    security_mgmt,
    users_mgmt,
)
from app.core.config import get_settings
from app.core.security import decode_token
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.services.rbac_seed import seed_defaults

_REQUEST_TOTAL = 0
_START_TIME = time.time()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_defaults(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="CloudForge API",
        version="0.5.0",
        description="API empresarial de gerenciamento, automação e observabilidade DevOps/SRE.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def count_requests(request: Request, call_next):
        global _REQUEST_TOTAL
        _REQUEST_TOTAL += 1
        return await call_next(request)

    @app.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
    def prometheus_metrics():
        uptime = round(time.time() - _START_TIME, 2)
        lines = [
            "# HELP cloudforge_http_requests_total Total HTTP requests processed",
            "# TYPE cloudforge_http_requests_total counter",
            f"cloudforge_http_requests_total {_REQUEST_TOTAL}",
            "# HELP cloudforge_process_uptime_seconds Process uptime in seconds",
            "# TYPE cloudforge_process_uptime_seconds gauge",
            f"cloudforge_process_uptime_seconds {uptime}",
        ]
        return "\n".join(lines) + "\n"

    prefix = settings.api_v1_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(dashboard.router, prefix=prefix)
    app.include_router(environments.router, prefix=prefix)
    app.include_router(applications.router, prefix=prefix)
    app.include_router(pipelines.router, prefix=prefix)
    app.include_router(docker_mgmt.router, prefix=prefix)
    app.include_router(kubernetes_mgmt.router, prefix=prefix)
    app.include_router(iac_ansible.router, prefix=prefix)
    app.include_router(observability.router, prefix=prefix)
    app.include_router(security_mgmt.router, prefix=prefix)
    app.include_router(users_mgmt.router, prefix=prefix)

    @app.websocket(f"{prefix}/ws/events")
    async def events_socket(websocket: WebSocket):
        token = websocket.query_params.get("token", "")
        try:
            payload = decode_token(token, expected_type="access")
        except jwt.InvalidTokenError:
            await websocket.close(code=4401)
            return

        await websocket.accept()
        await websocket.send_json(
            {"event": "connected", "user_id": payload.get("sub"), "service": "CloudForge"}
        )

        pubsub_task = None
        redis_client = None
        if settings.redis_url:
            try:
                redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
                pubsub = redis_client.pubsub()
                await pubsub.subscribe("cloudforge:events")

                async def forward_events():
                    async for msg in pubsub.listen():
                        if msg.get("type") == "message":
                            await websocket.send_text(msg["data"])

                pubsub_task = asyncio.create_task(forward_events())
            except Exception:
                pubsub_task = None

        try:
            while True:
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_json({"event": "pong"})
        except WebSocketDisconnect:
            pass
        finally:
            if pubsub_task:
                pubsub_task.cancel()
            if redis_client:
                await redis_client.aclose()

    return app


app = create_app()
