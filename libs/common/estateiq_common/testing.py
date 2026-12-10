"""Helpers shared by service test suites (real PostgreSQL / NATS, no mocks of infrastructure)."""

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from urllib.parse import urlparse

import psycopg

from estateiq_common.security import create_access_token

TEST_SECRET = "test-secret-key-for-unit-tests-only"


def _admin_url() -> str:
    return os.environ.get("TEST_DB_ADMIN_URL", "postgresql://estateiq:estateiq@localhost:5432/postgres")


def create_test_database(name: str) -> str:
    """Drops and recreates `name`; returns an asyncpg SQLAlchemy URL for it."""
    admin = _admin_url()
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{name}"')
    parts = urlparse(admin)
    return f"postgresql+asyncpg://{parts.username}:{parts.password}@{parts.hostname}:{parts.port or 5432}/{name}"


def run_migrations(service_dir: str, database_url: str) -> None:
    from alembic import command
    from alembic.config import Config

    os.environ["DATABASE_URL"] = database_url
    cfg = Config(os.path.join(service_dir, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(service_dir, "alembic"))
    command.upgrade(cfg, "head")


def start_nats() -> tuple[str, subprocess.Popen | None]:
    """Use NATS_TEST_URL if given (CI service container), else spawn a private JetStream server."""
    if url := os.environ.get("NATS_TEST_URL"):
        return url, None
    binary = shutil.which("nats-server") or os.path.expanduser("~/bin/nats-server")
    if not os.path.exists(binary):
        return "", None
    port = 14222 + (os.getpid() % 500)
    proc = subprocess.Popen(
        [binary, "-js", "-p", str(port), "-sd", tempfile.mkdtemp(prefix="nats-test-")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1.0)
    return f"nats://127.0.0.1:{port}", proc


def token_for(
    role: str, user_id: uuid.UUID | None = None, email: str | None = None, name: str = "Test User"
) -> tuple[uuid.UUID, dict]:
    uid = user_id or uuid.uuid4()
    token = create_access_token(
        uid,
        role,
        email or f"{role.lower()}-{uid.hex[:6]}@example.com",
        name,
        secret=TEST_SECRET,
        algorithm="HS256",
        ttl_minutes=15,
    )
    return uid, {"authorization": f"Bearer {token}"}
