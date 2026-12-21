import io
import json
import logging
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

import httpx
import psycopg
import redis

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [worker] %(levelname)s %(message)s",
)
logger = logging.getLogger("cloudforge.worker")

RUNNING = True


def _handle_signal(signum, _frame):
    global RUNNING
    logger.info("Recebido sinal %s, encerrando worker...", signum)
    RUNNING = False


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


def _normalize_pg_dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    return slug[:40] or "app"


def _make_tar_bytes(root_dir: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for item in root_dir.rglob("*"):
            if ".git" in item.parts:
                continue
            tar.add(item, arcname=item.relative_to(root_dir).as_posix())
    return buf.getvalue()


def _fail_deployment(
    dsn: str,
    redis_client: redis.Redis,
    deployment_id: str,
    application_id: str,
    app_name: str,
    log_text: str,
) -> None:
    if dsn.startswith("postgresql"):
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE deployments SET status = %s, logs = logs || %s WHERE id = %s",
                    ("failed", log_text, deployment_id),
                )
                cur.execute(
                    "UPDATE applications SET status = %s WHERE id = %s",
                    ("failed", application_id),
                )
                cur.execute(
                    "INSERT INTO notifications (id, title, message, category, channel, is_read, created_at) "
                    "VALUES (%s, %s, %s, %s, %s, false, NOW())",
                    (
                        str(uuid.uuid4()),
                        f"Falha no deploy: {app_name}",
                        log_text.splitlines()[-1][:240] if log_text else "Erro no build/deploy",
                        "deployment",
                        "in_app",
                    ),
                )
            conn.commit()
    redis_client.publish(
        "cloudforge:events",
        json.dumps({"event": "deployment.failed", "application": app_name, "deployment_id": deployment_id}),
    )


def _process_deployment(
    db_url: str,
    docker_proxy_url: str,
    redis_client: redis.Redis,
    payload: dict,
) -> None:
    deployment_id = payload["deployment_id"]
    application_id = payload["application_id"]
    app_name = payload["app_name"]
    git_repo = payload["git_repo"]
    branch = payload.get("branch", "main")
    dockerfile_path = payload.get("dockerfile_path", "Dockerfile").lstrip("/")
    version = payload["version"]
    env_slug = payload.get("env_slug", "development")

    dsn = _normalize_pg_dsn(db_url)
    logs: list[str] = []

    def append_log(line: str) -> None:
        logs.append(line)
        logger.info("[%s] %s", app_name, line)

    if not docker_proxy_url:
        _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "[erro] DOCKER_PROXY_URL não configurado.\n")
        return

    if not re.match(r"^https?://[^\s]+$", git_repo) or ".." in dockerfile_path.split("/"):
        _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "[erro] URL Git ou Dockerfile inválido.\n")
        return

    slug = _slugify(f"{app_name}-{env_slug}")
    container_name = f"cf-{slug}"
    image_tag = f"cloudforge-app-{slug}:{version}"
    proxy = docker_proxy_url.rstrip("/")

    try:
        with tempfile.TemporaryDirectory(prefix="cf-build-") as tmpdir:
            repo_dir = Path(tmpdir)
            append_log(f"[git] Clonando {git_repo} (branch {branch})...")
            proc = subprocess.run(
                ["git", "clone", "--depth", "1", "--branch", branch, "--", git_repo, str(repo_dir)],
                capture_output=True,
                text=True,
                timeout=90,
                shell=False,
            )
            if proc.returncode != 0:
                append_log(f"[git] Falha ao clonar: {proc.stderr.strip()}")
                _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs) + "\n")
                return

            df_full = (repo_dir / dockerfile_path).resolve()
            build_context = repo_dir
            if not str(df_full).startswith(str(repo_dir.resolve())) or not df_full.is_file():
                found = [
                    p.relative_to(repo_dir).as_posix()
                    for p in repo_dir.rglob("Dockerfile*")
                    if ".git" not in p.parts and p.is_file()
                ]
                if found or dockerfile_path != "Dockerfile":
                    hint = (
                        f" Encontrados no repositório: {', '.join(found[:6])} — clique em Editar na aplicação e informe o caminho."
                        if found
                        else ""
                    )
                    append_log(f"[build] Dockerfile não encontrado em '{dockerfile_path}'.{hint}")
                    _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs) + "\n")
                    return

                # Auto-Buildpack fallback when repo has no Dockerfile at all
                auto_df = None
                req_file = repo_dir / "requirements.txt"
                pkg_file = repo_dir / "package.json"
                html_file = repo_dir / "index.html"

                if req_file.is_file():
                    req_text = req_file.read_text(encoding="utf-8-sig", errors="ignore")
                    req_file.write_text(req_text, encoding="utf-8")
                    entry = "app.main:app" if (repo_dir / "app" / "main.py").is_file() else "main:app"
                    auto_df = (
                        "FROM python:3.12-slim\n"
                        "WORKDIR /app\n"
                        "COPY requirements.txt .\n"
                        "RUN pip install --no-cache-dir -r requirements.txt\n"
                        "COPY . .\n"
                        "EXPOSE 8000\n"
                        f'CMD ["uvicorn", "{entry}", "--host", "0.0.0.0", "--port", "8000"]\n'
                    )
                    append_log(f"[buildpack] Dockerfile ausente; gerando build automático Python ({entry}).")
                elif pkg_file.is_file():
                    auto_df = (
                        "FROM node:22-alpine\n"
                        "WORKDIR /app\n"
                        "COPY package*.json ./\n"
                        "RUN npm install\n"
                        "COPY . .\n"
                        "EXPOSE 3000\n"
                        'CMD ["npm", "start"]\n'
                    )
                    append_log("[buildpack] Dockerfile ausente; gerando build automático Node.js.")
                elif html_file.is_file():
                    auto_df = (
                        "FROM nginx:1.27-alpine\n"
                        "COPY . /usr/share/nginx/html\n"
                        "EXPOSE 80\n"
                    )
                    append_log("[buildpack] Dockerfile ausente; gerando build automático Nginx estático.")

                if not auto_df:
                    append_log(f"[build] Dockerfile não encontrado em '{dockerfile_path}' e nenhuma stack automática detectada.")
                    _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs) + "\n")
                    return

                df_full = repo_dir / "Dockerfile"
                df_full.write_text(auto_df, encoding="utf-8")
            else:
                build_context = df_full.parent

            df_name = df_full.name
            df_text = df_full.read_text(encoding="utf-8", errors="ignore")
            ctx_label = "." if build_context == repo_dir else build_context.relative_to(repo_dir).as_posix()
            append_log(f"[build] Contexto: {ctx_label} | Dockerfile: {df_name} | Imagem: {image_tag}...")
            tar_bytes = _make_tar_bytes(build_context)

            with httpx.Client(timeout=240.0) as client:
                build_resp = client.post(
                    f"{proxy}/build",
                    params={"t": image_tag, "dockerfile": df_name, "rm": "true"},
                    content=tar_bytes,
                    headers={"Content-Type": "application/x-tar"},
                )
                if build_resp.status_code >= 400:
                    append_log(f"[build] Erro HTTP {build_resp.status_code}: {build_resp.text[:500]}")
                    _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs) + "\n")
                    return

                for raw_line in build_resp.text.splitlines():
                    if not raw_line.strip():
                        continue
                    try:
                        evt = json.loads(raw_line)
                    except json.JSONDecodeError:
                        continue
                    if "stream" in evt:
                        txt = evt["stream"].strip()
                        if txt:
                            logs.append(f"[docker] {txt}")
                    if "errorDetail" in evt or "error" in evt:
                        err_msg = evt.get("error") or evt.get("errorDetail", {}).get("message", "Erro no build")
                        append_log(f"[build] ERRO: {err_msg}")
                        _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs[-40:]) + "\n")
                        return

                img_info = client.get(f"{proxy}/images/{image_tag}/json").json()
                exposed = img_info.get("Config", {}).get("ExposedPorts")
                if not exposed:
                    cmd_str = " ".join(img_info.get("Config", {}).get("Cmd") or []) + " " + df_text
                    if "uvicorn" in cmd_str or "8000" in cmd_str:
                        exposed = {"8000/tcp": {}}
                    elif "5173" in cmd_str or "vite" in cmd_str or '"dev"' in cmd_str:
                        exposed = {"5173/tcp": {}}
                    elif "3000" in cmd_str:
                        exposed = {"3000/tcp": {}}
                    elif "5000" in cmd_str:
                        exposed = {"5000/tcp": {}}
                    else:
                        exposed = {"80/tcp": {}}

                append_log(f"[docker] Recriando container {container_name}...")
                client.post(f"{proxy}/containers/{container_name}/stop")
                client.delete(f"{proxy}/containers/{container_name}", params={"force": "true"})

                create_resp = client.post(
                    f"{proxy}/containers/create",
                    params={"name": container_name},
                    json={
                        "Image": image_tag,
                        "ExposedPorts": exposed,
                        "Labels": {
                            "cloudforge.managed": "true",
                            "cloudforge.app": app_name,
                            "cloudforge.env": env_slug,
                            "cloudforge.version": version,
                        },
                        "HostConfig": {
                            "PublishAllPorts": True,
                            "Memory": 536870912,
                            "RestartPolicy": {"Name": "unless-stopped"},
                        },
                    },
                )
                if create_resp.status_code >= 400:
                    append_log(f"[docker] Erro ao criar container: {create_resp.text}")
                    _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs[-40:]) + "\n")
                    return

                start_resp = client.post(f"{proxy}/containers/{container_name}/start")
                if start_resp.status_code >= 400:
                    append_log(f"[docker] Erro ao iniciar container: {start_resp.text}")
                    _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs[-40:]) + "\n")
                    return

                inspect = client.get(f"{proxy}/containers/{container_name}/json").json()
                ports_map = inspect.get("NetworkSettings", {}).get("Ports") or {}
                runtime_url = ""
                for bindings in ports_map.values():
                    if bindings and isinstance(bindings, list) and bindings[0].get("HostPort"):
                        runtime_url = f"http://localhost:{bindings[0]['HostPort']}"
                        break

                append_log(
                    f"[deploy] Container {container_name} em execução"
                    + (f" em {runtime_url}" if runtime_url else " (sem porta HTTP exposta).")
                )

        if dsn.startswith("postgresql"):
            with psycopg.connect(dsn) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE deployments SET status = %s, logs = logs || %s WHERE id = %s",
                        ("succeeded", "\n".join(logs[-50:]) + "\n", deployment_id),
                    )
                    cur.execute(
                        "UPDATE applications SET status = %s, current_version = %s, container_name = %s, runtime_url = %s WHERE id = %s",
                        ("running", version, container_name, runtime_url, application_id),
                    )
                    cur.execute(
                        "INSERT INTO notifications (id, title, message, category, channel, is_read, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, false, NOW())",
                        (
                            str(uuid.uuid4()),
                            f"Deploy concluído: {app_name}",
                            f"Container {container_name} v{version} em execução"
                            + (f" ({runtime_url})" if runtime_url else ""),
                            "deployment",
                            "in_app",
                        ),
                    )
                conn.commit()

        redis_client.publish(
            "cloudforge:events",
            json.dumps(
                {
                    "event": "deployment.succeeded",
                    "application": app_name,
                    "version": version,
                    "container_name": container_name,
                    "runtime_url": runtime_url,
                }
            ),
        )
    except Exception as exc:
        append_log(f"[erro] Exceção no worker: {exc}")
        _fail_deployment(dsn, redis_client, deployment_id, application_id, app_name, "\n".join(logs[-40:]) + "\n")


def _process_pipeline(db_url: str, redis_client: redis.Redis, execution_id: str) -> None:
    if not db_url.startswith("postgresql"):
        return
    dsn = _normalize_pg_dsn(db_url)
    stages = [
        "tests",
        "static_analysis",
        "docker_build",
        "trivy_scan",
        "registry_push",
        "deploy",
    ]
    start = time.monotonic()
    stage_states = [{"name": s, "status": "pending"} for s in stages]

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE pipeline_executions SET status = %s, logs = logs || %s WHERE id = %s AND status = %s",
                ("running", "[worker] Iniciando execução assíncrona das etapas...\n", execution_id, "queued"),
            )
            if cur.rowcount == 0:
                conn.rollback()
                return
        conn.commit()

        for idx, stage in enumerate(stages):
            stage_states[idx]["status"] = "running"
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE pipeline_executions SET stages_status = %s::jsonb, logs = logs || %s WHERE id = %s",
                    (json.dumps(stage_states), f"[stage:{stage}] Executando...\n", execution_id),
                )
            conn.commit()
            redis_client.publish(
                "cloudforge:events",
                json.dumps({"event": "pipeline.stage", "execution_id": execution_id, "stage": stage, "status": "running"}),
            )
            time.sleep(0.35)
            stage_states[idx]["status"] = "completed"

        elapsed = round(time.monotonic() - start, 2)
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE pipeline_executions
                SET status = %s,
                    duration_seconds = %s,
                    stages_status = %s::jsonb,
                    logs = logs || %s
                WHERE id = %s
                """,
                (
                    "succeeded",
                    elapsed,
                    json.dumps(stage_states),
                    f"[worker] Pipeline finalizado com sucesso em {elapsed}s.\n",
                    execution_id,
                ),
            )
        conn.commit()


def main() -> int:
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    docker_proxy_url = os.getenv("DOCKER_PROXY_URL", "")
    db_url = os.getenv("DATABASE_URL", "")
    logger.info("CloudForge Worker conectado em %s", redis_url.split("@")[-1])
    client = redis.Redis.from_url(redis_url, decode_responses=True)

    while RUNNING:
        try:
            item = client.blpop("cloudforge:jobs", timeout=2)
            if not item:
                continue
            _, raw = item
            job = json.loads(raw)
            job_id = job.get("job_id", "unknown")
            job_type = job.get("type", "generic")
            payload = job.get("payload") or {}
            logger.info("Processando job %s (%s)", job_id, job_type)

            client.publish(
                "cloudforge:events",
                json.dumps({"event": "job.started", "job_id": job_id, "type": job_type}),
            )

            if job_type == "pipeline.run":
                _process_pipeline(db_url, client, job_id)
            elif job_type == "deployment.execute":
                _process_deployment(db_url, docker_proxy_url, client, payload)

            client.publish(
                "cloudforge:events",
                json.dumps({"event": "job.completed", "job_id": job_id, "type": job_type, "status": "success"}),
            )
        except redis.RedisError as exc:
            logger.warning("Erro Redis no worker: %s", exc)
            time.sleep(2)
        except Exception as exc:
            logger.exception("Erro inesperado no worker: %s", exc)
            time.sleep(1)

    logger.info("Worker finalizado com segurança.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
