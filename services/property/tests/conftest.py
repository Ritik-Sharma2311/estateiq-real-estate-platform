import os
import sys
import uuid
from decimal import Decimal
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
from app.models import Property  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from estateiq_common.demo import demo_id  # noqa: E402
from estateiq_common.testing import (  # noqa: E402
    TEST_SECRET,
    create_test_database,
    run_migrations,
    start_nats,
    token_for,
)
from httpx import ASGITransport, AsyncClient  # noqa: E402

REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
AGENT_ID = uuid.uuid4()
OTHER_AGENT_ID = uuid.uuid4()
DWARKA, NOIDA = demo_id("loc", "dwarka"), demo_id("loc", "noida")
POOL = demo_id("amenity", "pool")


@pytest.fixture(scope="session")
def nats_url():
    url, proc = start_nats()
    yield url
    if proc:
        proc.terminate()


@pytest.fixture(scope="session")
def database_url():
    url = create_test_database("estateiq_property_test")
    run_migrations(SERVICE_DIR, url)
    return url


@pytest.fixture
def settings(database_url, nats_url, tmp_path) -> Settings:
    return Settings(
        database_url=database_url,
        jwt_secret=TEST_SECRET,
        redis_url=REDIS_URL,
        nats_url=nats_url or "nats://127.0.0.1:1",
        media_root=str(tmp_path / "media"),
        environment="test",
        xai_api_key="",
    )


@pytest.fixture(autouse=True)
def clean_state(database_url):
    sync_url = database_url.replace("postgresql+asyncpg://", "postgresql://")
    with psycopg.connect(sync_url, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE properties, localities, amenities, property_outbox, processed_events, llm_usage, agent_calls, knowledge_gaps RESTART IDENTITY CASCADE"
        )
        conn.execute(
            "INSERT INTO localities (id,name,slug,city,state,latitude,longitude) VALUES "
            "(%s,'Dwarka','dwarka','Delhi NCR','Delhi',28.5921,77.046),(%s,'Noida','noida','Delhi NCR','Uttar Pradesh',28.5355,77.391)",
            (DWARKA, NOIDA),
        )
        conn.execute("INSERT INTO amenities (id,name,slug,icon) VALUES (%s,'Swimming Pool','pool','waves')", (POOL,))
    sync_redis.Redis.from_url(REDIS_URL).flushdb()
    from app.service import _PLACES

    _PLACES.clear()


@pytest.fixture
async def app(settings):
    application = create_app(settings)
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as c:
        yield c


@pytest.fixture
def agent():
    return token_for("AGENT", AGENT_ID, name="Demo Agent")[1]


@pytest.fixture
def other_agent():
    return token_for("AGENT", OTHER_AGENT_ID)[1]


@pytest.fixture
def admin():
    return token_for("ADMIN")[1]


@pytest.fixture
def consumer():
    return token_for("CONSUMER")[1]


@pytest.fixture
def make_property(app):
    async def _make(**overrides) -> uuid.UUID:
        data = {
            "title": "Test 2 BHK Apartment",
            "description": "A fictional test listing for automated tests.",
            "property_type": "APARTMENT",
            "listing_type": "SALE",
            "price": Decimal("5000000"),
            "area_sqft": 900,
            "bedrooms": 2,
            "bathrooms": 2,
            "furnishing_status": "UNFURNISHED",
            "locality_id": DWARKA,
            "address": "1 Test Road, Dwarka",
            "latitude": 28.59,
            "longitude": 77.05,
            "status": "ACTIVE",
            "agent_id": AGENT_ID,
            "agent_name": "Demo Agent",
            "is_demo": True,
        }
        data.update(overrides)
        prop = Property(**data)
        prop.images = []
        async with app.state.sessionmaker() as session, session.begin():
            session.add(prop)
        return prop.id

    return _make


def payload(**overrides) -> dict:
    body = {
        "title": "Bright 3 BHK near Metro",
        "description": "Spacious fictional apartment used for tests.",
        "property_type": "APARTMENT",
        "listing_type": "SALE",
        "price": "8500000.00",
        "area_sqft": 1250,
        "bedrooms": 3,
        "bathrooms": 2,
        "furnishing_status": "SEMI_FURNISHED",
        "locality_id": str(DWARKA),
        "address": "Plot 4, Test Residency, Dwarka",
        "latitude": 28.5921,
        "longitude": 77.046,
        "status": "ACTIVE",
        "amenity_ids": [str(POOL)],
    }
    body.update(overrides)
    return body
