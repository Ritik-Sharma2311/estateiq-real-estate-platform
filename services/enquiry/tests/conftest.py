import os
import sys
import uuid
from pathlib import Path

SERVICE_DIR = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, SERVICE_DIR)
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://placeholder:placeholder@localhost/placeholder")
os.environ["JWT_SECRET"] = "test-secret-key-for-unit-tests-only"

import httpx  # noqa: E402
import psycopg  # noqa: E402
import pytest  # noqa: E402
from app.clients import PropertyClient  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from estateiq_common.testing import TEST_SECRET, create_test_database, run_migrations, token_for  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

AGENT_ID, OTHER_AGENT_ID = uuid.uuid4(), uuid.uuid4()
PROPERTY_ID = uuid.uuid4()


def property_body(property_id=PROPERTY_ID, agent_id=AGENT_ID, status="ACTIVE") -> dict:
    return {
        "id": str(property_id),
        "title": "Test 2 BHK Apartment",
        "status": status,
        "agent_id": str(agent_id),
        "locality": {"name": "Dwarka"},
        "primary_image_url": "/photos/exterior-apartment-1.jpg",
    }


class FakeProperties:
    """In-process stand-in for the Property service HTTP API."""

    def __init__(self):
        self.responses: dict[str, httpx.Response | Exception] = {}
        self.calls = 0
        self.assist_requests: list[httpx.Request] = []
        self.assist_response: httpx.Response | Exception | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST":  # the AI assist endpoint
            self.assist_requests.append(request)
            result = self.assist_response or httpx.Response(
                200, json={"summary": "A short summary.", "suggested_reply": "Hi, happy to help.", "source": "template"}
            )
            if isinstance(result, Exception):
                raise result
            return result
        self.calls += 1
        pid = request.url.path.rsplit("/", 1)[-1]
        result = self.responses.get(pid)
        if isinstance(result, Exception):
            raise result
        return result or httpx.Response(200, json=property_body(uuid.UUID(pid)))


@pytest.fixture(scope="session")
def database_url():
    url = create_test_database("estateiq_enquiry_test")
    run_migrations(SERVICE_DIR, url)
    return url


@pytest.fixture
def settings(database_url) -> Settings:
    return Settings(database_url=database_url, jwt_secret=TEST_SECRET, environment="test")


@pytest.fixture(autouse=True)
def clean_state(database_url):
    with psycopg.connect(database_url.replace("postgresql+asyncpg://", "postgresql://"), autocommit=True) as conn:
        conn.execute("TRUNCATE enquiries, enquiry_outbox CASCADE")


@pytest.fixture
def fake_properties():
    return FakeProperties()


@pytest.fixture
async def app(settings, fake_properties):
    application = create_app(settings)
    application.state.properties = PropertyClient(
        "http://property", 1, httpx.AsyncClient(transport=httpx.MockTransport(fake_properties.handler))
    )
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as c:
        yield c


@pytest.fixture
def consumer():
    return token_for("CONSUMER", name="Casey Consumer")[1]


@pytest.fixture
def consumer2():
    return token_for("CONSUMER", name="Dana Other")[1]


@pytest.fixture
def agent():
    return token_for("AGENT", AGENT_ID, name="Agent One")[1]


@pytest.fixture
def other_agent():
    return token_for("AGENT", OTHER_AGENT_ID)[1]


@pytest.fixture
def admin():
    return token_for("ADMIN")[1]


async def enquire(client, headers, property_id=PROPERTY_ID, message="Is this fictional listing still available?"):
    return await client.post(
        "/api/v1/enquiries", json={"property_id": str(property_id), "message": message}, headers=headers
    )
