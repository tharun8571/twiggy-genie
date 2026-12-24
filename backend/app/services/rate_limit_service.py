import time
import uuid

from app.core.config import get_settings
from app.core.redis_client import get_redis
from app.guardrails.input_gateway import check_rate_limit as in_memory_check_rate_limit

_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local count = redis.call('ZCARD', key)
if count >= limit then
    return 0
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, math.ceil(window))
return 1
"""


async def check_distributed_rate_limit(
    user_id: str, limit: int = 30, window_seconds: float = 60.0
) -> tuple[bool, str]:
    """
    Atomic Redis sliding-window rate limiter.
    Returns (allowed, mode) where mode is 'redis' or 'in_memory_fallback'.
    """
    settings = get_settings()
    client = get_redis() if settings.REDIS_RATE_LIMIT_ENABLED else None
    if client is None:
        return in_memory_check_rate_limit(user_id), "in_memory_fallback"

    key = f"twiggy:ratelimit:{user_id}"
    now = time.time()
    member = f"{now}:{uuid.uuid4().hex[:8]}"
    try:
        allowed = await client.eval(_SLIDING_WINDOW_LUA, 1, key, now, window_seconds, limit, member)
        return bool(allowed), "redis"
    except Exception:
        return in_memory_check_rate_limit(user_id), "in_memory_fallback"
