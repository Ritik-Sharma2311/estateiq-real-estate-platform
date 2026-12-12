import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import redis.asyncio as aioredis
from estateiq_common.app_factory import install_common
from estateiq_common.errors import UnauthorizedError, error_body
from estateiq_common.health import build_health_router
from estateiq_common.logging import configure_logging, correlation_id_var
from estateiq_common.security import decode_access_token
from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from app.config import Settings, get_settings
from app.ratelimit import RateLimiter
from app.routing import limit_for, resolve

log = logging.getLogger("gateway")
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
    "content-encoding",
}
API_PREFIXES = ("/api/", "/media/", "/health")
SERVICES = ("property_url", "user_url", "enquiry_url", "notification_url")


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.http = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.upstream_timeout_seconds, connect=3.0),
            limits=httpx.Limits(max_connections=200, max_keepalive_connections=50),
            transport=transport,
        )
        app.state.redis = aioredis.from_url(
            settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5, decode_responses=True
        )
        app.state.limiter = RateLimiter(app.state.redis)
        yield
        await app.state.http.aclose()
        await app.state.redis.aclose()

    app = FastAPI(
        title="EstateIQ API Gateway",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    install_common(app, settings, upload_prefixes=("/api/v1/properties",), upload_max=settings.upload_max_bytes)

    if settings.static_dir and Path(settings.static_dir).is_dir():
        root = Path(settings.static_dir).resolve()

        @app.middleware("http")
        async def serve_frontend(request: Request, call_next):
            path = request.url.path
            if request.method not in ("GET", "HEAD") or path.startswith(API_PREFIXES):
                return await call_next(request)
            candidate = (root / path.lstrip("/")).resolve()
            if candidate.is_file() and root in candidate.parents:
                if path.startswith("/assets/"):  # content-hashed file names
                    cache = "public, max-age=31536000, immutable"
                elif path.startswith("/photos/"):
                    cache = "public, max-age=604800"
                else:
                    cache = "no-cache"
                return FileResponse(candidate, headers={"cache-control": cache})
            return FileResponse(root / "index.html", headers={"cache-control": "no-cache"})

    async def redis_ok() -> bool:
        try:
            return bool(await app.state.redis.ping())
        except Exception:  # noqa: BLE001
            return False

    async def upstream_ok(attr: str) -> bool:
        try:
            r = await app.state.http.get(f"{getattr(settings, attr)}/health/live", timeout=2)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    app.include_router(
        build_health_router(
            settings.service_name,
            {},
            {"redis": redis_ok, **{a.removesuffix("_url"): (lambda a=a: upstream_ok(a)) for a in SERVICES}},
        )
    )

    def client_ip(request: Request) -> str:
        if settings.trust_forwarded_for and (fwd := request.headers.get("x-forwarded-for")):
            return fwd.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def proxy(path: str, request: Request):
        full_path = "/" + path
        route = resolve(full_path)
        if route is None:
            return JSONResponse(error_body("not_found", "Route not found"), status_code=404)

        identity = client_ip(request)
        user_headers: dict[str, str] = {}
        if auth := request.headers.get("authorization"):
            scheme, _, token = auth.partition(" ")
            if scheme.lower() != "bearer" or not token:
                raise UnauthorizedError("Invalid authorization header")
            user = decode_access_token(token, secret=settings.jwt_secret, algorithm=settings.jwt_algorithm)
            identity = f"u:{user.id}"
            user_headers = {"x-user-id": str(user.id), "x-user-role": user.role}

        bucket, limit = limit_for(full_path, request.method, settings.rate_limit_per_minute)
        if bucket != "default":
            identity = client_ip(request)  # abuse-prone endpoints are limited per network address
        allowed, remaining, retry_after = await app.state.limiter.hit(bucket, identity, limit)
        rate_headers = {"x-ratelimit-limit": str(limit), "x-ratelimit-remaining": str(remaining)}
        if not allowed:
            body = error_body("rate_limited", "Too many requests, please slow down")
            return JSONResponse(body, status_code=429, headers={**rate_headers, "retry-after": str(retry_after)})

        headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower() not in HOP_BY_HOP and not k.lower().startswith("x-user-")
        }
        headers.update(user_headers)
        headers["x-correlation-id"] = correlation_id_var.get()
        headers["x-forwarded-for"] = client_ip(request)
        headers["accept-encoding"] = "identity"
        url = f"{getattr(settings, route.upstream)}{full_path}"
        try:
            upstream = await app.state.http.request(
                request.method,
                url,
                params=request.query_params.multi_items(),
                headers=headers,
                content=await request.body(),
            )
        except httpx.TimeoutException:
            log.error("upstream timeout", extra={"upstream": route.upstream, "path": full_path})
            return JSONResponse(
                error_body("upstream_timeout", "The service took too long to respond"),
                status_code=504,
                headers=rate_headers,
            )
        except httpx.HTTPError as exc:
            log.error("upstream unavailable", extra={"upstream": route.upstream, "error": str(exc)})
            return JSONResponse(
                error_body("upstream_unavailable", "The service is temporarily unavailable"),
                status_code=502,
                headers=rate_headers,
            )

        out = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP_BY_HOP}
        out.update(rate_headers)
        return Response(content=upstream.content, status_code=upstream.status_code, headers=out)

    return app


app = create_app()
