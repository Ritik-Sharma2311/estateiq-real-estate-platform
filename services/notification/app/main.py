from contextlib import asynccontextmanager

from estateiq_common.app_factory import install_common
from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.health import build_health_router
from estateiq_common.logging import configure_logging
from fastapi import FastAPI
from sqlalchemy import text

from app.config import Settings, get_settings
from app.routers import notifications


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings)
        app.state.engine = engine
        app.state.sessionmaker = make_sessionmaker(engine)
        yield
        await engine.dispose()

    app = FastAPI(
        title="EstateIQ Notification Service",
        version="1.0.0",
        description="In-app notifications, email delivery history and preferences.",
        lifespan=lifespan,
    )
    install_common(app, settings)

    async def db_ok() -> bool:
        async with app.state.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    app.include_router(build_health_router(settings.service_name, {"postgres": db_ok}))
    app.include_router(notifications.router)
    return app


app = create_app()
