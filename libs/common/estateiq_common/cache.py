"""Cache-aside helper over Redis with namespaced/versioned keys and graceful degradation."""

import json
import logging

import redis.asyncio as redis
from prometheus_client import Counter

log = logging.getLogger("cache")

CACHE_REQUESTS = Counter("cache_requests_total", "Cache lookups", ["namespace", "result"])


class RedisCache:
    def __init__(self, url: str, namespace: str) -> None:
        self.namespace = namespace
        self.client = redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5, decode_responses=True)

    def _version_key(self) -> str:
        return f"eiq:{self.namespace}:ver"

    async def _versioned(self, key: str) -> str:
        version = await self.client.get(self._version_key()) or "0"
        return f"eiq:{self.namespace}:v{version}:{key}"

    async def get(self, key: str, *, versioned: bool = True):
        try:
            full = await self._versioned(key) if versioned else f"eiq:{self.namespace}:{key}"
            raw = await self.client.get(full)
        except Exception as exc:  # noqa: BLE001 - Redis is optional; PostgreSQL stays the source of truth
            log.error("cache read failed", extra={"error": str(exc)})
            CACHE_REQUESTS.labels(self.namespace, "error").inc()
            return None
        CACHE_REQUESTS.labels(self.namespace, "hit" if raw is not None else "miss").inc()
        return json.loads(raw) if raw is not None else None

    async def set(self, key: str, value, ttl: int, *, versioned: bool = True) -> None:
        try:
            full = await self._versioned(key) if versioned else f"eiq:{self.namespace}:{key}"
            await self.client.set(full, json.dumps(value, default=str), ex=ttl)
        except Exception as exc:  # noqa: BLE001
            log.error("cache write failed", extra={"error": str(exc)})

    async def delete(self, key: str) -> None:
        try:
            await self.client.delete(f"eiq:{self.namespace}:{key}")
        except Exception as exc:  # noqa: BLE001
            log.error("cache delete failed", extra={"error": str(exc)})

    async def invalidate_all_versioned(self) -> None:
        """Bump the namespace version: every versioned key becomes unreachable and expires via TTL."""
        try:
            await self.client.incr(self._version_key())
        except Exception as exc:  # noqa: BLE001
            log.error("cache invalidation failed", extra={"error": str(exc)})

    async def ping(self) -> bool:
        try:
            return bool(await self.client.ping())
        except Exception:  # noqa: BLE001
            return False

    async def close(self) -> None:
        await self.client.aclose()
