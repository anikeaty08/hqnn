"""Rate limits shared across API tasks (Redis), with an in-process fallback."""

import os

import pytest

from app.core.cache import MemoryCache, RedisCache, set_cache
from app.core.errors import RateLimited
from app.core.ratelimit import SharedLimiter

REDIS = os.environ.get("TEST_REDIS_URL")  # e.g. redis://redis:6379/15 inside the compose network


async def test_without_redis_each_task_keeps_its_own_window():
    set_cache(MemoryCache())
    lim = SharedLimiter("t", 3)
    for _ in range(3):
        await lim.check("user:a")
    with pytest.raises(RateLimited):
        await lim.check("user:a")
    await lim.check("user:b")  # another key has its own budget


async def test_an_unreachable_redis_falls_back_instead_of_refusing():
    pytest.importorskip("redis")
    set_cache(RedisCache("redis://127.0.0.1:1/0", timeout=0.05))
    lim = SharedLimiter("t", 2)
    await lim.check("k")
    await lim.check("k")
    with pytest.raises(RateLimited):  # the local window still limits
        await lim.check("k")


async def test_sign_in_attempts_are_limited_per_email(client, users):
    for _ in range(10):
        await client.post("/auth/login", json={"email": "brute@example.com", "password": "wrong password!"})
    r = await client.post("/auth/login", json={"email": "brute@example.com", "password": "wrong password!"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


@pytest.mark.skipif(not REDIS, reason="needs TEST_REDIS_URL (a real Redis)")
async def test_two_api_tasks_share_one_limit_through_redis():
    import uuid

    from redis.asyncio import Redis

    set_cache(RedisCache(REDIS))
    name = f"t{uuid.uuid4().hex[:8]}"
    task_a, task_b = SharedLimiter(name, 5), SharedLimiter(name, 5)  # two processes behind the load balancer
    for i in range(5):
        await (task_a if i % 2 else task_b).check("user:x")
    with pytest.raises(RateLimited):
        await task_a.check("user:x")
    with pytest.raises(RateLimited):
        await task_b.check("user:x")
    r = Redis.from_url(REDIS, decode_responses=True)
    ttl = await r.pttl(f"hqnn:rl:{name}:user:x")
    assert 0 < ttl <= 60_000  # the window key expires on its own
    await r.delete(f"hqnn:rl:{name}:user:x")
    await r.aclose()
