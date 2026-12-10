from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from estateiq_common.config import ServiceSettings
from estateiq_common.errors import register_error_handlers
from estateiq_common.middleware import RequestContextMiddleware


def install_common(
    app: FastAPI, settings: ServiceSettings, *, upload_prefixes: tuple[str, ...] = (), upload_max: int = 0
) -> None:
    app.state.settings = settings
    register_error_handlers(app)
    app.add_middleware(
        RequestContextMiddleware,
        max_body_bytes=settings.max_body_bytes,
        upload_prefixes=upload_prefixes,
        upload_max=upload_max,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["x-request-id", "x-correlation-id", "x-total-count"],
    )
