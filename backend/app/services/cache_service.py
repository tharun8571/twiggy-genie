import hashlib
import json
from typing import Any

from app.core.config import get_settings
from app.core.redis_client import get_redis


def make_query_hash(params: dict[str, Any]) -> str:
    normalized = json.dumps(params, sort_keys=True, default=str)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


async def cache_get_json(key: str) -> Any | None:
    settings = get_settings()
    client = get_redis() if settings.REDIS_CACHE_ENABLED else None
    if client is None:
        return None
    try:
        raw = await client.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int) -> None:
    settings = get_settings()
    client = get_redis() if settings.REDIS_CACHE_ENABLED else None
    if client is None:
        return
    try:
        await client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception:
        pass

import redis as sync_redis

_sync_client: sync_redis.Redis | None = None


def _get_sync_redis() -> sync_redis.Redis | None:
    global _sync_client
    settings = get_settings()
    if not settings.REDIS_ENABLED or not settings.REDIS_CACHE_ENABLED or not settings.REDIS_URL:
        return None
    if _sync_client is None:
        _sync_client = sync_redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
            socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
        )
    return _sync_client


def sync_cache_get(key: str) -> Any | None:
    client = _get_sync_redis()
    if client is None:
        return None
    try:
        raw = client.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        return None


def sync_cache_set(key: str, value: Any, ttl_seconds: int) -> None:
    client = _get_sync_redis()
    if client is None:
        return
    try:
        client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception:
        pass
