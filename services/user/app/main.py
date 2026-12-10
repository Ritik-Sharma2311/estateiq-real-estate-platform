import logging
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from estateiq_common.app_factory import install_common
from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.health import build_health_router
from estateiq_common.logging import configure_logging
from fastapi import FastAPI
from sqlalchemy import text

from app.config import Settings, get_settings
from app.routers import auth, users

log = logging.getLogger("user-service")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings)
        app.state.engine = engine
        app.state.sessionmaker = make_sessionmaker(engine)
        app.state.redis = aioredis.from_url(
            settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5, decode_responses=True
        )
        yield
        await app.state.redis.aclose()
        await engine.dispose()

    app = FastAPI(
        title="EstateIQ User Service",
        version="1.0.0",
        description="Identity, profiles and favorites.",
        lifespan=lifespan,
    )
    install_common(app, settings)

    async def db_ok() -> bool:
        async with app.state.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    async def redis_ok() -> bool:
        try:
            return bool(await app.state.redis.ping())
        except Exception:  # noqa: BLE001
            return False

    app.include_router(build_health_router(settings.service_name, {"postgres": db_ok}, {"redis": redis_ok}))
    app.include_router(auth.router)
    app.include_router(users.router)
    return app


app = create_app()
