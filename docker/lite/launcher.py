"""Runs the whole EstateIQ backend inside ONE container (free-tier friendly "lite" deployment).

It starts Redis and NATS, creates/migrates/seeds the four service databases, then runs the gateway,
the four services and their four workers as separate processes. The processes are forked from this
one after the shared libraries are imported, so most of their memory is shared (copy-on-write).
The architecture is unchanged: services still talk over HTTP and events still go over NATS.

Environment:
  DATABASE_URL        PostgreSQL URL of one server/database; the four service databases are created next to it
  <SVC>_DATABASE_URL  optional explicit URL per service (property, user, enquiry, notification)
  PORT                public port of the gateway (default 8000)
  JWT_SECRET          required
  XAI_API_KEY         optional (Smart Search falls back to rules without it)
  SEED_DEMO_DATA      1 (default) loads the demo data
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import argon2  # noqa: F401

# Import the heavy shared libraries before forking so the children share those pages.
import asyncpg  # noqa: F401
import fastapi  # noqa: F401
import httpx  # noqa: F401
import jwt  # noqa: F401
import nats  # noqa: F401
import prometheus_client  # noqa: F401
import psycopg  # noqa: F401
import pydantic  # noqa: F401
import redis.asyncio  # noqa: F401
import sqlalchemy.ext.asyncio  # noqa: F401
import starlette  # noqa: F401
import uvicorn
from estateiq_common import app_factory, config, db, messaging, outbox  # noqa: F401

ROOT = Path(os.environ.get("EIQ_ROOT", "/srv"))
SERVICES = {"property": 8001, "user": 8002, "enquiry": 8003, "notification": 8004}
SEEDED = ("property", "user", "enquiry")
PREFIX = os.environ.get("DB_NAME_PREFIX", "estateiq_")
children: dict[int, str] = {}


def log(msg: str) -> None:
    print(f"[launcher] {msg}", flush=True)


def clean_url(value: str | None) -> str:
    """Pasted connection strings often carry trailing newlines or quotes; drop them."""
    return (value or "").strip().strip("'\"").strip()


def service_db_url(svc: str) -> str:
    explicit = clean_url(os.environ.get(f"{svc.upper()}_DATABASE_URL"))
    if explicit:
        return explicit
    base = clean_url(os.environ.get("DATABASE_URL"))
    if not base:
        sys.exit("DATABASE_URL is not set")
    parts = urlsplit(base)
    return urlunsplit(parts._replace(path=f"/{PREFIX}{svc}"))


def sync_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://").replace("postgres://", "postgresql://", 1)


def ensure_databases() -> None:
    """CREATE DATABASE for each service when it does not exist yet, and enable PostGIS where needed."""
    base = clean_url(os.environ.get("DATABASE_URL"))
    if base:
        try:
            with psycopg.connect(sync_dsn(base), autocommit=True, connect_timeout=30) as conn:
                for svc in SERVICES:
                    if clean_url(os.environ.get(f"{svc.upper()}_DATABASE_URL")):
                        continue
                    name = f"{PREFIX}{svc}"
                    exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
                    if not exists:
                        log(f"creating database {name}")
                        conn.execute(f'CREATE DATABASE "{name}"')
        except psycopg.Error as exc:
            sys.exit(f"could not create the service databases ({exc}). Create them by hand and set <SVC>_DATABASE_URL.")
    for svc in SERVICES:
        with psycopg.connect(sync_dsn(service_db_url(svc)), autocommit=True, connect_timeout=30) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")


def already_seeded() -> bool:
    """A warm restart (e.g. after the free tier slept) keeps its data, so skip re-seeding."""
    try:
        with psycopg.connect(sync_dsn(service_db_url("property")), connect_timeout=30) as conn:
            return bool(conn.execute("SELECT EXISTS (SELECT 1 FROM properties)").fetchone()[0])
    except psycopg.Error:
        return False


def spawn_binary(name: str, args: list[str]) -> None:
    binary = shutil.which(os.environ.get(name.split("-")[0].upper() + "_BIN", name))
    if not binary:
        sys.exit(f"{name} is not installed")
    proc = subprocess.Popen([binary, *args], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    children[proc.pid] = name
    log(f"started {name} (pid {proc.pid})")


def fork_python(label: str, target) -> None:
    pid = os.fork()
    if pid:
        children[pid] = label
        log(f"started {label} (pid {pid})")
        return
    try:
        target()
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        os._exit(1)
    os._exit(0)


def in_service_dir(svc: str) -> str:
    path = str(ROOT / "services" / svc)
    os.chdir(path)
    sys.path.insert(0, path)
    os.environ["DATABASE_URL"] = service_db_url(svc) if svc != "gateway" else ""
    return path


def run_api(svc: str, port: int, host: str, with_worker: bool = False) -> None:
    """Serve one app; with_worker also runs that service's background worker in the same event loop."""
    in_service_dir(svc)
    if not with_worker:
        uvicorn.run("app.main:app", host=host, port=port, log_level="warning", access_log=False)
        return

    import asyncio
    import importlib

    async def both() -> None:
        server = uvicorn.Server(
            uvicorn.Config("app.main:app", host=host, port=port, log_level="warning", access_log=False)
        )
        worker = importlib.import_module("app.worker")
        tasks = [asyncio.create_task(worker.main()), asyncio.create_task(server.serve())]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    asyncio.run(both())


def run_step(svc: str, *cmd: str) -> bool:
    env = {**os.environ, "DATABASE_URL": service_db_url(svc)}
    result = subprocess.run([sys.executable, "-m", *cmd], cwd=ROOT / "services" / svc, env=env)
    return result.returncode == 0


def shutdown(*_: object) -> None:
    for pid in list(children):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.time() + 8
    while children and time.time() < deadline:
        try:
            pid, _status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            break
        if pid:
            children.pop(pid, None)
        else:
            time.sleep(0.2)
    os._exit(0)


def main() -> None:
    os.environ.setdefault("ENVIRONMENT", "production")
    os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/0")
    os.environ.setdefault("NATS_URL", "nats://127.0.0.1:4222")
    os.environ.setdefault("PROPERTY_URL", "http://127.0.0.1:8001")
    os.environ.setdefault("PROPERTY_SERVICE_URL", "http://127.0.0.1:8001")
    os.environ.setdefault("USER_URL", "http://127.0.0.1:8002")
    os.environ.setdefault("ENQUIRY_URL", "http://127.0.0.1:8003")
    os.environ.setdefault("ENQUIRY_SERVICE_URL", "http://127.0.0.1:8003")
    os.environ.setdefault("NOTIFICATION_URL", "http://127.0.0.1:8004")
    os.environ.setdefault("DB_POOL_SIZE", "2")
    os.environ.setdefault("DB_MAX_OVERFLOW", "2")
    os.environ.setdefault("MALLOC_ARENA_MAX", "2")
    os.environ.setdefault("MEDIA_ROOT", "/tmp/media")
    os.environ.setdefault("STORAGE_BACKEND", "local")
    os.environ.setdefault("TRUST_FORWARDED_FOR", "true")
    Path(os.environ["MEDIA_ROOT"]).mkdir(parents=True, exist_ok=True)
    port = int(os.environ.get("PORT", "8000"))

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    spawn_binary(
        "redis-server",
        [
            "--save",
            "",
            "--appendonly",
            "no",
            "--maxmemory",
            "48mb",
            "--maxmemory-policy",
            "allkeys-lru",
            "--bind",
            "127.0.0.1",
        ],
    )
    spawn_binary("nats-server", ["-js", "-sd", "/tmp/nats", "-a", "127.0.0.1", "-p", "4222"])

    # The gateway needs no database, so it can take traffic (and pass the platform's port check) right away.
    fork_python("gateway", lambda: run_api("gateway", port, "0.0.0.0"))  # noqa: S104

    ensure_databases()
    for svc in SERVICES:
        if not run_step(svc, "alembic", "upgrade", "head"):
            sys.exit(f"migrations failed for {svc}")
    for svc, svc_port in SERVICES.items():
        fork_python(svc, lambda s=svc, p=svc_port: run_api(s, p, "127.0.0.1", with_worker=True))

    if os.environ.get("SEED_DEMO_DATA", "1") == "1":
        # The property seed is idempotent and also refreshes demo photos on an existing database.
        for svc in SEEDED if not already_seeded() else ["property"]:
            log(f"seeding {svc}")
            if not run_step(svc, "app.seed"):
                log(f"seed for {svc} failed (continuing)")
    log("ready")

    while children:
        pid, status = os.wait()
        name = children.pop(pid, "?")
        log(f"{name} exited with status {status}; shutting down so the platform restarts the container")
        shutdown()


if __name__ == "__main__":
    main()
