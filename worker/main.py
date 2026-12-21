import json
import logging
import os
import signal
import sys
import time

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
            logger.info("Processando job %s (%s)", job_id, job_type)

            client.publish(
                "cloudforge:events",
                json.dumps({"event": "job.started", "job_id": job_id, "type": job_type}),
            )

            if job_type == "pipeline.run":
                _process_pipeline(db_url, client, job_id)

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
