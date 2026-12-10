"""Rate limits shared by every API task (security.md "rate limit"), on the same Redis as the cache.

With several API tasks behind the load balancer, an in-process counter lets a client make N requests
per task; a Redis sliding window makes the limit hold for the whole service. The window is one Lua
script, so check-and-record is atomic across tasks. If Redis is unreachable the task falls back to
its own in-process window: limits get looser for a moment, requests are never refused because the
limiter itself is down."""

from __future__ import annotations

import logging
import time
import uuid

from app.core.cache import RedisCache, get_cache
from app.core.errors import RateLimited
from app.core.security import SlidingWindowLimiter

log = logging.getLogger(__name__)

_SLIDING_WINDOW = """
local key, now, window, limit, member = KEYS[1], tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3]), ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
if redis.call('ZCARD', key) >= limit then return 0 end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, math.ceil(window * 1000))
return 1
"""


class SharedLimiter:
    _instances: list[SharedLimiter] = []

    def __init__(self, name: str, limit: int, window_seconds: float = 60.0):
        self.name, self.limit, self.window = name, limit, window_seconds
        self._local = SlidingWindowLimiter(limit, window_seconds)
        SharedLimiter._instances.append(self)

    @classmethod
    def reset_local(cls) -> None:
        """Forget every in-process window (tests: each starts with a full budget)."""
        for lim in cls._instances:
            lim._local = SlidingWindowLimiter(lim.limit, lim.window)

    async def check(self, key: str) -> None:
        cache = get_cache()
        if isinstance(cache, RedisCache):
            try:
                allowed = await cache.client().eval(_SLIDING_WINDOW, 1, f"hqnn:rl:{self.name}:{key}", time.time(), self.window, self.limit, uuid.uuid4().hex)
            except Exception as exc:  # noqa: BLE001 - the limiter being down must not take the API down
                log.warning("shared rate limiter unavailable (%s); using this task's own window", type(exc).__name__)
            else:
                if not int(allowed):
                    raise RateLimited(f"rate limit of {self.limit} per {int(self.window)}s exceeded")
                return
        self._local.check(key)
