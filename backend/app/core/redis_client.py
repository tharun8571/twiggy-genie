import redis.asyncio as aioredis
from app.core.config import get_settings

_redis_client: aioredis.Redis | None = None


async def init_redis() -> aioredis.Redis | None:
    """Initialize shared async Redis client during FastAPI lifespan."""
    global _redis_client
    settings = get_settings()
    if not settings.REDIS_ENABLED or not settings.REDIS_URL or "YOUR_PASSWORD" in settings.REDIS_URL:
        return None
    _redis_client = aioredis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
        socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
    )
    return _redis_client


async def close_redis() -> None:
    """Close shared async Redis client on shutdown."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


def get_redis() -> aioredis.Redis | None:
    """Return the active async Redis client, or None if disabled/unavailable."""
    return _redis_client
