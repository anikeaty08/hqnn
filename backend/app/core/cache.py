"""Shared cache for slow, repeatable work: external lookups and model predictions.

Redis when `CACHE_URL` (or `REDIS_URL`) is set: Docker's Redis locally, ElastiCache (Valkey, TLS) in
AWS, so every API task and worker shares one cache. Without either, a small in-process map, so tests
and a bare `uvicorn` still work.

A cache is never a source of truth here: values are JSON, every key has a TTL, and any cache failure
(timeout, connection refused, bad payload) is logged and treated as a miss. A request is never
slower than without the cache by more than the short socket timeout, and never fails because of it."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from app.config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T")
PREFIX = "hqnn:v1"  # bump to invalidate everything at once after a format change
MISSING = object()


def make_key(namespace: str, *parts: Any) -> str:
    """Stable key: the parts are JSON-encoded and hashed, so arbitrary input (names, queries) is safe."""
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:40]
    return f"{PREFIX}:{namespace}:{digest}"


class MemoryCache:
    """Per-process TTL map with LRU eviction."""

    def __init__(self, max_items: int = 5000, clock: Callable[[], float] = time.monotonic):
        self._d: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._max, self._clock = max_items, clock

    async def get(self, key: str) -> Any:
        hit = self._d.get(key)
        if hit is None:
            return MISSING
        expires, raw = hit
        if expires <= self._clock():
            self._d.pop(key, None)
            return MISSING
        self._d.move_to_end(key)
        return json.loads(raw)

    async def set(self, key: str, value: Any, ttl: int) -> None:
        self._d[key] = (self._clock() + ttl, json.dumps(value, default=str))
        self._d.move_to_end(key)
        while len(self._d) > self._max:
            self._d.popitem(last=False)

    async def delete(self, key: str) -> None:
        self._d.pop(key, None)


class RedisCache:
    def __init__(self, url: str, timeout: float = 0.25):
        self.url, self.timeout = url, timeout
        self._clients: dict[int, Any] = {}  # an asyncio Redis client belongs to one event loop

    def client(self):
        """The Redis client for this event loop (shared with the rate limiter)."""
        return self._client()

    def _client(self):
        loop = id(asyncio.get_running_loop())
        c = self._clients.get(loop)
        if c is None:
            from redis.asyncio import Redis

            c = Redis.from_url(self.url, decode_responses=True, socket_timeout=self.timeout, socket_connect_timeout=self.timeout)
            self._clients[loop] = c
        return c

    async def get(self, key: str) -> Any:
        try:
            raw = await self._client().get(key)
            return MISSING if raw is None else json.loads(raw)
        except Exception as exc:  # noqa: BLE001 - a cache failure is a miss
            log.warning("cache get failed: %s", type(exc).__name__)
            return MISSING

    async def set(self, key: str, value: Any, ttl: int) -> None:
        try:
            await self._client().set(key, json.dumps(value, default=str), ex=max(1, int(ttl)))
        except Exception as exc:  # noqa: BLE001
            log.warning("cache set failed: %s", type(exc).__name__)

    async def delete(self, key: str) -> None:
        try:
            await self._client().delete(key)
        except Exception as exc:  # noqa: BLE001
            log.warning("cache delete failed: %s", type(exc).__name__)


_cache: MemoryCache | RedisCache | None = None


def get_cache() -> MemoryCache | RedisCache:
    global _cache
    if _cache is None:
        s = get_settings()
        url = s.cache_url or s.redis_url
        _cache = RedisCache(url) if url else MemoryCache()
    return _cache


def set_cache(cache: MemoryCache | RedisCache | None) -> None:
    """Swap the cache (tests); None re-reads the settings on next use."""
    global _cache
    _cache = cache


async def cached(
    namespace: str,
    parts: tuple,
    ttl: int,
    produce: Callable[[], Awaitable[T]],
    encode: Callable[[T], Any] = lambda v: v,
    decode: Callable[[Any], T] = lambda v: v,
    ttl_for: Callable[[T], int] | None = None,
) -> T:
    """Return the cached value for (namespace, parts), or run `produce`, store and return it.
    Errors from `produce` are not cached; callers decide what (if anything) to cache for a failure.
    `ttl_for(value)` overrides `ttl` per value (e.g. a short TTL for a "not found" answer)."""
    if ttl <= 0:
        return await produce()
    cache = get_cache()
    key = make_key(namespace, *parts)
    hit = await cache.get(key)
    if hit is not MISSING:
        try:
            return decode(hit)
        except Exception:  # noqa: BLE001 - an entry from an older format: recompute
            await cache.delete(key)
    value = await produce()
    await cache.set(key, encode(value), ttl_for(value) if ttl_for else ttl)
    return value
