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
from app.config import Settings  # noqa: E402
from app.handlers import NotificationHandlers  # noqa: E402
from app.main import create_app  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from estateiq_common.db import make_engine, make_sessionmaker  # noqa: E402
from estateiq_common.events import new_event  # noqa: E402
from estateiq_common.testing import (  # noqa: E402
    TEST_SECRET,
    create_test_database,
    run_migrations,
    start_nats,
    token_for,
)
from httpx import ASGITransport, AsyncClient  # noqa: E402


class RecordingEmail:
    name = "recording"

    def __init__(self):
        self.sent: list[tuple[str, str, str]] = []
        self.fail_times = 0

    async def send(self, to, subject, body):
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("smtp down")
        self.sent.append((to, subject, body))


@pytest.fixture(scope="session")
def nats_url():
    url, proc = start_nats()
    yield url
    if proc:
        proc.terminate()


@pytest.fixture(scope="session")
def database_url():
    url = create_test_database("estateiq_notification_test")
    run_migrations(SERVICE_DIR, url)
    return url


@pytest.fixture
def settings(database_url) -> Settings:
    return Settings(database_url=database_url, jwt_secret=TEST_SECRET, environment="test")


@pytest.fixture(autouse=True)
def clean_state(database_url):
    with psycopg.connect(database_url.replace("postgresql+asyncpg://", "postgresql://"), autocommit=True) as conn:
        conn.execute(
            "TRUNCATE notifications, notification_deliveries, notification_preferences, processed_events CASCADE"
        )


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
def email():
    return RecordingEmail()


@pytest.fixture
async def handlers(app, email):
    return NotificationHandlers(app.state.sessionmaker, email)


@pytest.fixture
def user():
    uid, headers = token_for("CONSUMER")
    return uid, headers


def requested(user_id, **overrides):
    payload = {
        "recipient_user_id": str(user_id),
        "recipient_email": "person@example.com",
        "type": "enquiry.status",
        "title": "Enquiry contacted",
        "body": "Your enquiry is now Contacted.",
        "channels": ["in_app", "email"],
        "data": {"enquiry_id": str(uuid.uuid4())},
    }
    payload.update(overrides)
    return new_event("notification.requested", payload, producer="enquiry-service")


__all__ = ["make_engine", "make_sessionmaker"]
