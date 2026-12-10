import os
import sys
import uuid
from pathlib import Path

SERVICE_DIR = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, SERVICE_DIR)
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://placeholder:placeholder@localhost/placeholder")
os.environ["JWT_SECRET"] = "test-secret-key-for-unit-tests-only"

import psycopg  # noqa: E402
import pytest  # noqa: E402
import redis as sync_redis  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from estateiq_common.testing import TEST_SECRET, create_test_database, run_migrations  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/14")


@pytest.fixture(scope="session")
def database_url():
    url = create_test_database("estateiq_user_test")
    run_migrations(SERVICE_DIR, url)
    return url


@pytest.fixture
def settings(database_url) -> Settings:
    return Settings(database_url=database_url, jwt_secret=TEST_SECRET, redis_url=REDIS_URL, environment="test")


@pytest.fixture(autouse=True)
def clean_state(database_url):
    with psycopg.connect(database_url.replace("postgresql+asyncpg://", "postgresql://"), autocommit=True) as conn:
        conn.execute("TRUNCATE users, user_outbox RESTART IDENTITY CASCADE")
    sync_redis.Redis.from_url(REDIS_URL).flushdb()


@pytest.fixture
async def app(settings):
    application = create_app(settings)
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as c:
        yield c


async def register(client, email=None, password="Passw0rd!x", name="Test Person", **extra):
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    response = await client.post(
        "/api/v1/auth/register", json={"email": email, "password": password, "full_name": name, **extra}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    body["headers"] = {"authorization": f"Bearer {body['access_token']}"}
    body["email"] = email
    return body


@pytest.fixture
def make_admin(app):
    async def _make(client) -> dict:
        data = await register(client)
        import psycopg as pg

        with pg.connect(
            str(app.state.settings.database_url).replace("postgresql+asyncpg://", "postgresql://"), autocommit=True
        ) as conn:
            conn.execute("UPDATE users SET role='ADMIN' WHERE id=%s", (data["user"]["id"],))
        login = (
            await client.post("/api/v1/auth/login", json={"email": data["email"], "password": "Passw0rd!x"})
        ).json()
        login["headers"] = {"authorization": f"Bearer {login['access_token']}"}
        return login

    return _make
