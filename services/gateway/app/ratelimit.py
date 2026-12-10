import logging
import time

import redis.asyncio as aioredis

log = logging.getLogger("ratelimit")


class RateLimiter:
    """Fixed-window counter in Redis. Fails open: a Redis outage must not take the site down."""

    def __init__(self, client: aioredis.Redis) -> None:
        self.client = client

    async def hit(self, bucket: str, identity: str, limit: int, window: int = 60) -> tuple[bool, int, int]:
        """Returns (allowed, remaining, retry_after_seconds)."""
        now = int(time.time())
        key = f"eiq:rl:{bucket}:{identity}:{now // window}"
        try:
            count = await self.client.incr(key)
            if count == 1:
                await self.client.expire(key, window + 1)
        except Exception as exc:  # noqa: BLE001
            log.error("rate limiter unavailable", extra={"error": str(exc)})
            return True, limit, 0
        retry_after = window - (now % window)
        return count <= limit, max(limit - count, 0), retry_after
