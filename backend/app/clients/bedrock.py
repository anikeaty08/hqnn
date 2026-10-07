"""Amazon Bedrock: Titan embeddings (and the model id the Agents SDK's LiteLLM adapter uses).

Production uses Titan via IAM role. `embedding_backend="hash"` is a deterministic, offline,
signed-feature-hashing embedder so development, CI and tests need no AWS account; it is NOT a
semantic model and is never used in production."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import re
from functools import lru_cache

from app.config import get_settings

_TOKEN = re.compile(r"[a-z0-9]+")


def hash_embed(text: str, dim: int) -> list[float]:
    """Signed feature hashing of word unigrams + bigrams, L2-normalised: texts sharing words are
    close in cosine distance, which is enough to exercise retrieval end to end."""
    toks = _TOKEN.findall(text.lower())
    grams = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)]
    v = [0.0] * dim
    for g in grams:
        h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big")
        v[h % dim] += 1.0 if (h >> 63) & 1 else -1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class Embedder:
    def __init__(self) -> None:
        self.s = get_settings()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if self.s.embedding_backend == "hash":
            return [hash_embed(t, self.s.embedding_dim) for t in texts]
        return list(await asyncio.gather(*[asyncio.to_thread(self._titan, t) for t in texts]))

    def _titan(self, text: str) -> list[float]:
        body = json.dumps({"inputText": text[:8000], "dimensions": self.s.embedding_dim, "normalize": True})
        r = _bedrock().invoke_model(modelId=self.s.bedrock_embed_model_id, body=body, contentType="application/json", accept="application/json")
        return json.loads(r["body"].read())["embedding"]


@lru_cache
def _bedrock():
    import boto3
    from botocore.config import Config

    return boto3.client("bedrock-runtime", config=Config(retries={"max_attempts": 5, "mode": "adaptive"}, read_timeout=60))


def cosine(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb) if na and nb else 0.0
