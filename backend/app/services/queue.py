import json
from typing import Any, Dict

import redis

from app.core.config import get_settings


def enqueue_job(job_id: str, job_type: str, payload: Dict[str, Any]) -> bool:
    settings = get_settings()
    if not settings.redis_url:
        return False
    try:
        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1.0)
        message = json.dumps({"job_id": job_id, "type": job_type, "payload": payload})
        client.rpush("cloudforge:jobs", message)
        client.publish(
            "cloudforge:events",
            json.dumps({"event": "job.queued", "job_id": job_id, "type": job_type}),
        )
        return True
    except redis.RedisError:
        return False


def publish_event(event_name: str, data: Dict[str, Any]) -> bool:
    settings = get_settings()
    if not settings.redis_url:
        return False
    try:
        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1.0)
        client.publish("cloudforge:events", json.dumps({"event": event_name, **data}))
        return True
    except redis.RedisError:
        return False
