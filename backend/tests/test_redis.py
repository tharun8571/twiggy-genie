import asyncio
from fastapi.testclient import TestClient

from app.main import app
from app.services.cache_service import cache_get_json, cache_set_json, make_query_hash
from app.services.rate_limit_service import check_distributed_rate_limit


def test_query_hash_uniqueness() -> None:
    h1 = make_query_hash({"city": "Bengaluru", "cuisine": "South Indian"})
    h2 = make_query_hash({"city": "Mumbai", "cuisine": "South Indian"})
    assert h1 != h2
    assert h1 == make_query_hash({"cuisine": "South Indian", "city": "Bengaluru"})


def test_rate_limiter_fallback_when_redis_disabled() -> None:
    allowed, mode = asyncio.run(check_distributed_rate_limit("redis-test-user"))
    assert allowed is True
    assert mode == "in_memory_fallback"


def test_cache_safe_noop_when_redis_disabled() -> None:
    asyncio.run(cache_set_json("twiggy:cache:v1:test", {"ok": True}, 60))
    assert asyncio.run(cache_get_json("twiggy:cache:v1:test")) is None


def test_health_redis_endpoint() -> None:
    client = TestClient(app)
    resp = client.get("/health/redis")
    assert resp.status_code == 200
    assert resp.json()["status"] in ("ok", "disabled", "unavailable")
