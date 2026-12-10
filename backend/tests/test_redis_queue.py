"""Optional contract test against an explicitly supplied disposable Redis database."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest

from app.clients.queue import RedisQueue

REDIS_URL = os.getenv("TEST_REDIS_URL")
pytestmark = pytest.mark.skipif(not REDIS_URL, reason="set TEST_REDIS_URL to run the Redis queue contract test")


async def test_redis_queue_visibility_receipt_ack_and_dead_letter():
    namespace = f"contract-{uuid.uuid4().hex}"
    queue = RedisQueue(REDIS_URL or "redis://localhost", max_receive_count=1)
    pending, messages, dead = queue._keys(namespace)
    try:
        await queue.send(namespace, {"job_id": "job-1"})
        first = await queue.receive(namespace, wait_seconds=0, visibility=1)
        assert first is not None and first.body == {"job_id": "job-1"} and first.receive_count == 1
        await queue.delete(namespace, type(first)(first.id, first.body, "stale-receipt", first.receive_count))
        assert await queue.receive(namespace, wait_seconds=0) is None
        await asyncio.sleep(1.05)
        assert await queue.receive(namespace, wait_seconds=0) is None
        assert await queue.redis.llen(dead) == 1
        assert await queue.redis.hlen(messages) == 0
        assert await queue.redis.zcard(pending) == 0
    finally:
        await queue.redis.delete(pending, messages, dead)
        await queue.redis.aclose()
