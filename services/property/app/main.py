import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from estateiq_common.app_factory import install_common
from estateiq_common.cache import RedisCache
from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.health import build_health_router
from estateiq_common.logging import configure_logging
from estateiq_common.messaging import EventBus
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.agent import MayaAgent
from app.assistant import AssistantService
from app.config import Settings, get_settings
from app.llm import GrokClient, SmartSearchService
from app.routers import agent as agent_router
from app.routers import properties, reference
from app.service import PropertyService
from app.storage import build_storage
from app.voice import DeepgramClient

log = logging.getLogger("property-service")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings)
        app.state.engine = engine
        app.state.sessionmaker = make_sessionmaker(engine)
        app.state.cache = RedisCache(settings.redis_url, "property")
        app.state.storage = build_storage(settings)
        app.state.bus = None
        bus = EventBus(settings.nats_url, settings.service_name)
        try:
            await bus.connect()
            app.state.bus = bus
        except Exception as exc:  # noqa: BLE001 - core API works without NATS; outbox keeps events durable
            log.warning("nats unavailable at startup", extra={"error": str(exc)})
        client = GrokClient(settings, httpx.AsyncClient(timeout=settings.llm_timeout_seconds))
        app.state.smart_search = SmartSearchService(settings, client, app.state.sessionmaker)
        app.state.assistant = AssistantService(settings, client, app.state.sessionmaker)
        app.state.voice = DeepgramClient(settings)
        app.state.maya = MayaAgent(
            settings,
            client,
            app.state.sessionmaker,
            lambda session: PropertyService(session, app.state.cache, settings, app.state.storage, None),
            app.state.assistant,
        )
        yield
        await client.aclose()
        await app.state.voice.aclose()
        await bus.close()
        await app.state.cache.close()
        await engine.dispose()

    app = FastAPI(
        title="EstateIQ Property Service",
        version="1.0.0",
        description="Listings, search, geo queries and comparison.",
        lifespan=lifespan,
    )
    install_common(
        app, settings, upload_prefixes=("/api/v1/properties",), upload_max=settings.max_upload_bytes + 500_000
    )

    async def db_ok() -> bool:
        async with app.state.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    async def redis_ok() -> bool:
        return await app.state.cache.ping()

    app.include_router(build_health_router(settings.service_name, {"postgres": db_ok}, {"redis": redis_ok}))
    app.include_router(properties.router)
    app.include_router(reference.router)
    app.include_router(agent_router.router)
    if settings.storage_backend == "local":
        Path(settings.media_root).mkdir(parents=True, exist_ok=True)
        app.mount(settings.media_base_url, StaticFiles(directory=settings.media_root), name="media")
    return app


def _default_app() -> FastAPI:
    return create_app()


app = _default_app()
