import time
from typing import Any, Dict

import httpx
import redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings


def _probe_http(url: str, path: str = "/") -> Dict[str, Any]:
    if not url:
        return {"status": "unconfigured", "endpoint": None, "latency_ms": None}
    target = url.rstrip("/") + path
    start = time.perf_counter()
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(target)
        latency = round((time.perf_counter() - start) * 1000, 2)
        if resp.status_code < 500:
            return {"status": "connected", "endpoint": url, "latency_ms": latency}
        return {"status": "degraded", "endpoint": url, "latency_ms": latency, "http_status": resp.status_code}
    except Exception as exc:
        return {"status": "unavailable", "endpoint": url, "latency_ms": None, "detail": type(exc).__name__}


def probe_database(db: Session) -> Dict[str, Any]:
    start = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "connected", "latency_ms": round((time.perf_counter() - start) * 1000, 2)}
    except Exception as exc:
        return {"status": "unavailable", "latency_ms": None, "detail": type(exc).__name__}


def probe_redis() -> Dict[str, Any]:
    settings = get_settings()
    if not settings.redis_url:
        return {"status": "unconfigured", "latency_ms": None}
    start = time.perf_counter()
    try:
        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)
        client.ping()
        return {"status": "connected", "latency_ms": round((time.perf_counter() - start) * 1000, 2)}
    except Exception as exc:
        return {"status": "unavailable", "latency_ms": None, "detail": type(exc).__name__}


def probe_all_integrations(db: Session) -> Dict[str, Any]:
    settings = get_settings()
    return {
        "database": probe_database(db),
        "redis": probe_redis(),
        "prometheus": _probe_http(settings.prometheus_url, "/-/ready"),
        "grafana": _probe_http(settings.grafana_url, "/api/health"),
        "loki": _probe_http(settings.loki_url, "/ready"),
        "docker_proxy": _probe_http(settings.docker_proxy_url, "/_ping"),
        "kubernetes": {
            "status": "configured" if settings.kubeconfig_path else "unconfigured",
            "endpoint": None,
        },
    }


def _query_prom_scalar(client: httpx.Client, prom_url: str, expr: str) -> float | None:
    resp = client.get(f"{prom_url}/api/v1/query", params={"query": expr})
    resp.raise_for_status()
    results = resp.json().get("data", {}).get("result", [])
    if not results:
        return None
    try:
        return round(float(results[0]["value"][1]), 2)
    except (KeyError, IndexError, ValueError, TypeError):
        return None


def fetch_prometheus_metrics() -> Dict[str, Any]:
    """Consulta métricas reais do Prometheus quando configurado; caso contrário retorna unconfigured/unavailable."""
    settings = get_settings()
    if not settings.prometheus_url:
        return {
            "status": "unconfigured",
            "cpu_percent": None,
            "memory_percent": None,
            "disk_percent": None,
            "http_requests_total": None,
        }

    prom_url = settings.prometheus_url.rstrip("/")
    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(f"{prom_url}/api/v1/query", params={"query": "up"})
            resp.raise_for_status()
            results = resp.json().get("data", {}).get("result", [])
            cpu = _query_prom_scalar(
                client,
                prom_url,
                '100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[1m])) * 100)',
            )
            mem = _query_prom_scalar(
                client,
                prom_url,
                "(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100",
            )
            disk = _query_prom_scalar(
                client,
                prom_url,
                '100 - ((node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"}) * 100)',
            )
            reqs = _query_prom_scalar(client, prom_url, "cloudforge_http_requests_total")

        return {
            "status": "connected",
            "targets_reported": len(results),
            "cpu_percent": cpu,
            "memory_percent": mem,
            "disk_percent": disk,
            "http_requests_total": reqs,
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "detail": type(exc).__name__,
            "cpu_percent": None,
            "memory_percent": None,
            "disk_percent": None,
            "http_requests_total": None,
        }
