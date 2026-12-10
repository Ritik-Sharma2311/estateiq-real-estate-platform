import pytest
import redis as sync_redis
from app.main import create_app
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from prometheus_client import REGISTRY

from tests.conftest import REDIS_URL, payload


def cache_count(result: str) -> float:
    return REGISTRY.get_sample_value("cache_requests_total", {"namespace": "property", "result": result}) or 0.0


async def test_search_is_cached_then_invalidated_on_write(client, make_property, agent):
    await make_property(title="Cacheable listing")
    r = sync_redis.Redis.from_url(REDIS_URL)
    hits, misses = cache_count("hit"), cache_count("miss")

    await client.get("/api/v1/properties", params={"q": "cacheable"})
    assert cache_count("miss") == misses + 1
    assert any(b"search:" in k for k in r.keys("eiq:property:v*"))

    await client.get("/api/v1/properties", params={"q": "cacheable"})
    assert cache_count("hit") == hits + 1

    # a write bumps the namespace version, so the same query is a miss again and sees fresh data
    await client.post("/api/v1/properties", json=payload(title="Cacheable newcomer"), headers=agent)
    body = (await client.get("/api/v1/properties", params={"q": "cacheable"})).json()
    assert body["total"] == 2


async def test_detail_cache_invalidated_after_update(client, agent):
    pid = (await client.post("/api/v1/properties", json=payload(), headers=agent)).json()["id"]
    assert (await client.get(f"/api/v1/properties/{pid}")).json()["title"] == "Bright 3 BHK near Metro"
    assert sync_redis.Redis.from_url(REDIS_URL).exists(f"eiq:property:detail:{pid}")
    await client.patch(f"/api/v1/properties/{pid}", json={"title": "Renamed listing title"}, headers=agent)
    assert (await client.get(f"/api/v1/properties/{pid}")).json()["title"] == "Renamed listing title"


async def test_cache_ttl_is_set(client, make_property):
    await make_property()
    await client.get("/api/v1/properties")
    r = sync_redis.Redis.from_url(REDIS_URL)
    key = next(k for k in r.keys("eiq:property:v*"))
    assert 0 < r.ttl(key) <= 60


async def test_service_works_when_redis_is_down(settings, make_property):
    settings.redis_url = "redis://127.0.0.1:1/0"  # nothing listens here
    await make_property(title="Served from PostgreSQL")
    app = create_app(settings)
    async with LifespanManager(app), AsyncClient(transport=ASGITransport(app), base_url="http://test") as c:
        response = await c.get("/api/v1/properties")
        assert response.status_code == 200 and response.json()["total"] == 1
        ready = (await c.get("/health/ready")).json()
        assert ready["status"] == "ready" and ready["checks"]["redis"] == "degraded"
    assert cache_count("error") > 0


@pytest.fixture(autouse=True)
def _flush():
    sync_redis.Redis.from_url(REDIS_URL).flushdb()
