from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

Check = Callable[[], Awaitable[bool]]


def build_health_router(
    service: str, required: dict[str, Check], optional: dict[str, Check] | None = None
) -> APIRouter:
    """`required` dependencies gate readiness; `optional` ones are reported but never fail it."""
    router = APIRouter(tags=["ops"])

    @router.get("/health/live")
    async def live():
        return {"status": "alive", "service": service}

    @router.get("/health/ready")
    async def ready(response: Response):
        results: dict[str, str] = {}
        ok = True
        for name, check in required.items():
            try:
                healthy = await check()
            except Exception:  # noqa: BLE001
                healthy = False
            results[name] = "up" if healthy else "down"
            ok = ok and healthy
        for name, check in (optional or {}).items():
            try:
                results[name] = "up" if await check() else "degraded"
            except Exception:  # noqa: BLE001
                results[name] = "degraded"
        if not ok:
            response.status_code = 503
        return {"status": "ready" if ok else "unavailable", "service": service, "checks": results}

    @router.get("/health")
    async def health():
        return {"status": "ok", "service": service}

    @router.get("/metrics", include_in_schema=False)
    async def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return router
