"""Job queues: SQS in AWS (long polling, visibility-timeout heartbeats, DLQ redrive), a database-
backed queue for local multi-process development, and an in-memory one for tests.

All share one contract: at-least-once delivery. Idempotency lives in the job runner's claim, not
here (jobs.md)."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass
from typing import Protocol

from app.config import get_settings


@dataclass(slots=True)
class Message:
    id: str
    body: dict
    receipt: str
    receive_count: int


class Queue(Protocol):
    async def send(self, queue: str, body: dict) -> None: ...
    async def receive(self, queue: str, wait_seconds: int = 20, visibility: int = 120) -> Message | None: ...
    async def delete(self, queue: str, msg: Message) -> None: ...
    async def extend(self, queue: str, msg: Message, seconds: int) -> None: ...


class MemoryQueue:
    """In-process queue with SQS semantics: visibility timeout, receive counts, redelivery."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._msgs: dict[str, dict[str, dict]] = {}
        self.dead_letter: list[dict] = []
        self.max_receive_count = get_settings().max_attempts

    async def send(self, queue: str, body: dict) -> None:
        mid = uuid.uuid4().hex
        self._msgs.setdefault(queue, {})[mid] = {"body": body, "visible_at": 0.0, "count": 0, "receipt": ""}

    async def receive(self, queue: str, wait_seconds: int = 0, visibility: int = 120) -> Message | None:
        deadline = self._clock() + wait_seconds
        while True:
            now = self._clock()
            for mid, m in list(self._msgs.get(queue, {}).items()):
                if m["visible_at"] <= now:
                    if m["count"] >= self.max_receive_count:  # redrive policy: maxReceiveCount
                        self.dead_letter.append(m["body"])
                        del self._msgs[queue][mid]
                        continue
                    m["count"] += 1
                    m["visible_at"] = now + visibility
                    m["receipt"] = uuid.uuid4().hex
                    return Message(mid, m["body"], m["receipt"], m["count"])
            if self._clock() >= deadline:
                return None
            await asyncio.sleep(0.01)

    async def delete(self, queue: str, msg: Message) -> None:
        self._msgs.get(queue, {}).pop(msg.id, None)

    async def extend(self, queue: str, msg: Message, seconds: int) -> None:
        m = self._msgs.get(queue, {}).get(msg.id)
        if m and m["receipt"] == msg.receipt:
            m["visible_at"] = self._clock() + seconds

    def depth(self, queue: str) -> int:
        return len(self._msgs.get(queue, {}))


class SQSQueue:
    def __init__(self, urls: dict[str, str], region: str | None = None):
        import boto3

        self.urls = urls
        self.sqs = boto3.client("sqs", region_name=region)

    async def send(self, queue: str, body: dict) -> None:
        await asyncio.to_thread(self.sqs.send_message, QueueUrl=self.urls[queue], MessageBody=json.dumps(body))

    async def receive(self, queue: str, wait_seconds: int = 20, visibility: int = 120) -> Message | None:
        r = await asyncio.to_thread(
            self.sqs.receive_message, QueueUrl=self.urls[queue], MaxNumberOfMessages=1,
            WaitTimeSeconds=min(wait_seconds, 20), VisibilityTimeout=visibility,
            AttributeNames=["ApproximateReceiveCount"],
        )  # fmt: skip
        items = r.get("Messages", [])
        if not items:
            return None
        m = items[0]
        return Message(m["MessageId"], json.loads(m["Body"]), m["ReceiptHandle"], int(m["Attributes"]["ApproximateReceiveCount"]))

    async def delete(self, queue: str, msg: Message) -> None:
        await asyncio.to_thread(self.sqs.delete_message, QueueUrl=self.urls[queue], ReceiptHandle=msg.receipt)

    async def extend(self, queue: str, msg: Message, seconds: int) -> None:
        await asyncio.to_thread(
            self.sqs.change_message_visibility, QueueUrl=self.urls[queue], ReceiptHandle=msg.receipt, VisibilityTimeout=seconds
        )


class RedisQueue:
    """Cross-process local queue with SQS-like visibility, receipt handles, and redelivery."""

    _RECEIVE = """
    local pending = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1], 'LIMIT', 0, 1)
    if #pending == 0 then return nil end
    local id = pending[1]
    local raw = redis.call('HGET', KEYS[2], id)
    if not raw then redis.call('ZREM', KEYS[1], id); return nil end
    local item = cjson.decode(raw)
    if item.receive_count >= tonumber(ARGV[4]) then
      redis.call('ZREM', KEYS[1], id)
      redis.call('HDEL', KEYS[2], id)
      redis.call('RPUSH', KEYS[3], raw)
      return {'dead', id}
    end
    item.receive_count = item.receive_count + 1
    item.receipt = ARGV[2]
    item.visible_at = tonumber(ARGV[1]) + tonumber(ARGV[3])
    redis.call('HSET', KEYS[2], id, cjson.encode(item))
    redis.call('ZADD', KEYS[1], item.visible_at, id)
    return {id, cjson.encode(item.body), item.receipt, tostring(item.receive_count)}
    """
    _ACK = """
    local raw = redis.call('HGET', KEYS[1], ARGV[1])
    if not raw then return 0 end
    local item = cjson.decode(raw)
    if item.receipt ~= ARGV[2] then return 0 end
    redis.call('HDEL', KEYS[1], ARGV[1])
    redis.call('ZREM', KEYS[2], ARGV[1])
    return 1
    """
    _EXTEND = """
    local raw = redis.call('HGET', KEYS[1], ARGV[1])
    if not raw then return 0 end
    local item = cjson.decode(raw)
    if item.receipt ~= ARGV[2] then return 0 end
    item.visible_at = tonumber(ARGV[3])
    redis.call('HSET', KEYS[1], ARGV[1], cjson.encode(item))
    redis.call('ZADD', KEYS[2], item.visible_at, ARGV[1])
    return 1
    """

    def __init__(self, url: str, max_receive_count: int = 3):
        from redis.asyncio import Redis

        self.redis = Redis.from_url(url, decode_responses=True)
        self.max_receive_count = max_receive_count

    @staticmethod
    def _keys(queue: str) -> tuple[str, str, str]:
        prefix = f"hqnn:queue:{queue}"
        return f"{prefix}:pending", f"{prefix}:messages", f"{prefix}:dlq"

    async def send(self, queue: str, body: dict) -> None:
        pending, messages, _ = self._keys(queue)
        message_id = uuid.uuid4().hex
        visible_at = time.time()
        raw = json.dumps({"body": body, "receive_count": 0, "receipt": "", "visible_at": visible_at}, separators=(",", ":"))
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.hset(messages, message_id, raw)
            pipe.zadd(pending, {message_id: visible_at})
            await pipe.execute()

    async def receive(self, queue: str, wait_seconds: int = 20, visibility: int = 120) -> Message | None:
        pending, messages, dead = self._keys(queue)
        deadline = time.monotonic() + max(0, wait_seconds)
        while True:
            result = await self.redis.eval(
                self._RECEIVE, 3, pending, messages, dead, time.time(), uuid.uuid4().hex, visibility, self.max_receive_count
            )
            if result:
                if result[0] == "dead":
                    continue
                return Message(result[0], json.loads(result[1]), result[2], int(result[3]))
            if time.monotonic() >= deadline:
                return None
            await asyncio.sleep(min(0.1, max(0, deadline - time.monotonic())))

    async def delete(self, queue: str, msg: Message) -> None:
        _, messages, pending = self._keys(queue)
        await self.redis.eval(self._ACK, 2, messages, pending, msg.id, msg.receipt)

    async def extend(self, queue: str, msg: Message, seconds: int) -> None:
        _, messages, pending = self._keys(queue)
        await self.redis.eval(self._EXTEND, 2, messages, pending, msg.id, msg.receipt, time.time() + seconds)


_queue: Queue | None = None


def get_queue() -> Queue:
    """The process-wide queue: SQS in AWS, in-memory locally (tests and single-process dev)."""
    global _queue
    if _queue is None:
        s = get_settings()
        if s.queue_backend == "aws":
            _queue = SQSQueue({"cpu": s.sqs_cpu_queue_url, "heavy": s.sqs_heavy_queue_url, "retro": s.sqs_retro_queue_url})
        elif s.queue_backend == "redis":
            _queue = RedisQueue(s.redis_url, s.max_attempts)
        else:
            _queue = MemoryQueue()
    return _queue


def set_queue(q: Queue | None) -> None:
    """Tests inject a queue; None resets to the configured default."""
    global _queue
    _queue = q
