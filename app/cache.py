from __future__ import annotations

import json
import os
from typing import Any

import redis

from app.env import load_environment

load_environment()


REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/1")
RESULT_CACHE_TTL_SECONDS = int(os.getenv("RESULT_CACHE_TTL_SECONDS", "300"))

_redis_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    return _redis_client


def cache_result(consultation_id: int, payload: dict[str, Any]) -> None:
    client = get_redis_client()
    key = f"consultation_result:{consultation_id}"
    client.setex(key, RESULT_CACHE_TTL_SECONDS, json.dumps(payload, ensure_ascii=True))


def get_cached_result(consultation_id: int) -> dict[str, Any] | None:
    client = get_redis_client()
    key = f"consultation_result:{consultation_id}"
    raw = client.get(key)
    if not raw:
        return None
    return json.loads(raw)

