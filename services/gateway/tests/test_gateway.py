import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["JWT_SECRET"] = "test-secret-key-for-unit-tests-only"

import httpx  # noqa: E402
import pytest  # noqa: E402
import redis as sync_redis  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from estateiq_common.testing import TEST_SECRET, token_for  # noqa: E402

REDIS_URL = "redis://localhost:6379/13"


class Upstream:
    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.fail: Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail:
            raise self.fail
        return httpx.Response(
            200, json={"host": request.url.host, "path": request.url.path}, headers={"x-upstream": "yes"}
        )


@pytest.fixture(autouse=True)
def _flush():
    sync_redis.Redis.from_url(REDIS_URL).flushdb()


@pytest.fixture
def upstream():
    return Upstream()


@pytest.fixture
def make_client(upstream):
    clients = []

    async def _make(**overrides):
        settings = Settings(
            jwt_secret=TEST_SECRET,
            redis_url=overrides.pop("redis_url", REDIS_URL),
            property_url="http://property",
            user_url="http://user",
            enquiry_url="http://enquiry",
            notification_url="http://notification",
            **overrides,
        )
        app = create_app(settings, transport=httpx.MockTransport(upstream))
        manager = LifespanManager(app)
        await manager.__aenter__()
        clients.append(manager)
        return httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://gateway")

    yield _make


@pytest.mark.parametrize(
    "path,host",
    [
        ("/api/v1/properties/nearby", "property"),
        ("/api/v1/localities", "property"),
        ("/media/properties/a.png", "property"),
        ("/api/v1/auth/login", "user"),
        ("/api/v1/favorites/abc", "user"),
        ("/api/v1/admin/users", "user"),
        ("/api/v1/enquiries", "enquiry"),
        ("/api/v1/appointments", "enquiry"),
        ("/api/v1/notifications", "notification"),
    ],
)
async def test_routes_to_the_owning_service(make_client, upstream, path, host):
    client = await make_client()
    response = await client.get(path)
    assert response.status_code == 200 and response.json()["host"] == host
    assert response.headers["x-upstream"] == "yes" and "x-ratelimit-limit" in response.headers


async def test_unknown_route_uses_standard_error_schema(make_client):
    response = await (await make_client()).get("/api/v1/nothing")
    assert response.status_code == 404
    assert set(response.json()["error"]) == {"code", "message", "details", "correlation_id"}


async def test_auth_propagation_overwrites_spoofed_identity_headers(make_client, upstream):
    client = await make_client()
    uid, headers = token_for("CONSUMER")
    await client.get("/api/v1/favorites", headers={**headers, "x-user-id": "attacker", "x-user-role": "ADMIN"})
    forwarded = upstream.requests[-1].headers
    assert forwarded["x-user-id"] == str(uid) and forwarded["x-user-role"] == "CONSUMER"
    assert forwarded["authorization"] == headers["authorization"]
    await client.get("/api/v1/properties", headers={"x-user-role": "ADMIN"})
    assert "x-user-role" not in upstream.requests[-1].headers  # anonymous callers cannot inject identity


async def test_invalid_token_is_rejected_at_the_edge(make_client, upstream):
    client = await make_client()
    for header in ("Bearer garbage", "Basic abc", "Bearer "):
        response = await client.get("/api/v1/properties", headers={"authorization": header})
        assert response.status_code == 401
    assert upstream.requests == []


async def test_correlation_id_is_generated_and_forwarded(make_client, upstream):
    client = await make_client()
    generated = await client.get("/api/v1/properties")
    assert generated.headers["x-correlation-id"] == upstream.requests[-1].headers["x-correlation-id"]
    await client.get("/api/v1/properties", headers={"x-correlation-id": "trace-42"})
    assert upstream.requests[-1].headers["x-correlation-id"] == "trace-42"


async def test_rate_limit_returns_429_with_retry_after(make_client):
    client = await make_client(rate_limit_per_minute=3)
    codes = [(await client.get("/api/v1/properties")).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    limited = await client.get("/api/v1/properties")
    assert limited.json()["error"]["code"] == "rate_limited" and int(limited.headers["retry-after"]) > 0


async def test_rate_limits_are_per_client_and_stricter_on_login(make_client):
    client = await make_client(rate_limit_per_minute=100)
    login = [
        (await client.post("/api/v1/auth/login", json={}, headers={"x-forwarded-for": "10.0.0.1"})).status_code
        for _ in range(16)
    ]
    assert login.count(429) == 1
    assert (
        await client.post("/api/v1/auth/login", json={}, headers={"x-forwarded-for": "10.0.0.2"})
    ).status_code == 200


async def test_fails_open_when_redis_is_down(make_client):
    client = await make_client(redis_url="redis://127.0.0.1:1/0", rate_limit_per_minute=1)
    assert [(await client.get("/api/v1/properties")).status_code for _ in range(3)] == [200, 200, 200]


async def test_upstream_failures_map_to_502_and_504(make_client, upstream):
    client = await make_client()
    request = httpx.Request("GET", "http://x")
    upstream.fail = httpx.ConnectError("refused", request=request)
    down = await client.get("/api/v1/properties")
    assert down.status_code == 502 and down.json()["error"]["code"] == "upstream_unavailable"
    upstream.fail = httpx.ReadTimeout("slow", request=request)
    slow = await client.get("/api/v1/properties")
    assert slow.status_code == 504 and slow.json()["error"]["code"] == "upstream_timeout"


async def test_cors_preflight_and_body_limit(make_client):
    client = await make_client()
    preflight = await client.options(
        "/api/v1/properties", headers={"origin": "http://localhost:5173", "access-control-request-method": "POST"}
    )
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    blocked = await client.options(
        "/api/v1/properties", headers={"origin": "http://evil.example", "access-control-request-method": "POST"}
    )
    assert "access-control-allow-origin" not in blocked.headers
    too_big = await client.post(
        "/api/v1/enquiries", content=b"x" * 1_100_000, headers={"content-type": "application/json"}
    )
    assert too_big.status_code == 413 and too_big.json()["error"]["code"] == "payload_too_large"
    upload = await client.post("/api/v1/properties/abc/images", content=b"x" * 2_000_000)
    assert upload.status_code == 200  # image uploads get a larger (but still bounded) limit


async def test_readiness_reports_dependencies(make_client):
    client = await make_client()
    body = (await client.get("/health/ready")).json()
    assert body["status"] == "ready" and body["checks"]["redis"] == "up"


async def test_repeated_query_parameters_reach_the_service_intact(make_client, upstream):
    """Multi-value filters (bedrooms=2&bedrooms=3, locality=a&locality=b) must not collapse to the last value."""
    client = await make_client()
    await client.get("/api/v1/properties?bedrooms=2&bedrooms=3&locality=noida&locality=dwarka&q=a%20b")
    query = upstream.requests[-1].url.params
    assert query.get_list("bedrooms") == ["2", "3"]
    assert query.get_list("locality") == ["noida", "dwarka"]
    assert query.get("q") == "a b"


async def test_health_endpoints_answer_head_requests_for_uptime_monitors(make_client):
    client = await make_client()
    for path in ("/health/live", "/health/ready", "/health"):
        assert (await client.head(path)).status_code == 200, path
