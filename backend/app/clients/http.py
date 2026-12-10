"""Thin HTTP wrappers with retries + timeouts for external services (PubChem, RCSB, search).

"Thin wrappers with retries + timeouts" is the contract in the backend-architecture diagram: every
outbound call has a deadline, exponential backoff on 5xx/429/transport errors, and never retries a
4xx (a bad request will not become good)."""

from __future__ import annotations

import asyncio
import logging
import random

import httpx

from app.core.errors import Upstream

log = logging.getLogger(__name__)
RETRY_STATUS = {429, 500, 502, 503, 504}


async def request(method: str, url: str, *, retries: int = 3, timeout: float = 20.0, backoff: float = 0.5, client: httpx.AsyncClient | None = None, **kw) -> httpx.Response:
    last: str = ""
    for attempt in range(retries + 1):
        try:
            if client is not None:
                r = await client.request(method, url, timeout=timeout, **kw)
            else:
                async with httpx.AsyncClient(follow_redirects=True) as c:
                    r = await c.request(method, url, timeout=timeout, **kw)
            if r.status_code in RETRY_STATUS and attempt < retries:
                last = f"HTTP {r.status_code}"
            else:
                return r
        except (httpx.TransportError, httpx.TimeoutException) as exc:
            last = type(exc).__name__
        await asyncio.sleep(backoff * 2**attempt + random.random() * 0.1)
    raise Upstream(f"{url.split('?')[0]} failed after {retries + 1} attempts ({last})")
