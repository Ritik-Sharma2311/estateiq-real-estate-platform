import logging
import time
import uuid

from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from estateiq_common.errors import error_body
from estateiq_common.logging import correlation_id_var, request_id_var

log = logging.getLogger("http")

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "HTTP latency", ["method", "route"])


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Correlation/request ids, body-size limit, latency logging and metrics."""

    def __init__(
        self, app, max_body_bytes: int = 1_000_000, upload_prefixes: tuple[str, ...] = (), upload_max: int = 0
    ):
        super().__init__(app)
        self.max_body_bytes = max_body_bytes
        self.upload_prefixes = upload_prefixes
        self.upload_max = upload_max

    def _limit_for(self, path: str) -> int:
        if self.upload_max and any(path.startswith(p) for p in self.upload_prefixes):
            return self.upload_max
        return self.max_body_bytes

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        correlation_id = request.headers.get("x-correlation-id") or request_id
        request_id_var.set(request_id)
        correlation_id_var.set(correlation_id)
        started = time.perf_counter()

        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > self._limit_for(request.url.path):
            response = JSONResponse(error_body("payload_too_large", "Request body is too large"), status_code=413)
        else:
            response = await call_next(request)

        elapsed = time.perf_counter() - started
        route = getattr(request.scope.get("route"), "path", "unmatched")
        response.headers["x-request-id"] = request_id
        response.headers["x-correlation-id"] = correlation_id
        HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, route).observe(elapsed)
        if not request.url.path.startswith("/health") and request.url.path != "/metrics":
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "latency_ms": round(elapsed * 1000, 2),
                },
            )
        return response
