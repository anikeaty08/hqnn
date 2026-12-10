"""Object storage: S3 in AWS, a directory locally. Files reach the browser only through
short-lived presigned URLs; uploads go straight to S3 through a presigned POST with a size limit."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.config import get_settings


class Storage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str: ...
    async def get(self, key: str) -> bytes: ...
    async def exists(self, key: str) -> bool: ...
    async def delete(self, key: str) -> None: ...
    async def size(self, key: str) -> int | None: ...
    def presign_get(self, key: str, expires: int | None = None) -> str: ...
    def presign_post(self, key: str, max_bytes: int, content_type: str | None = None) -> dict: ...
    def uri(self, key: str) -> str: ...


def _safe(key: str) -> str:
    if key.startswith("/") or ".." in Path(key).parts:
        raise ValueError(f"unsafe storage key: {key!r}")
    return key


class LocalStorage:
    """Filesystem storage for development and tests. Presigned URLs are HMAC-signed paths served by
    /local-files in `routers/files.py`, so the same expiry rules are exercised locally."""

    def __init__(self, root: str, secret: str, base_url: str = "/local-files"):
        self.root, self.secret, self.base = Path(root), secret.encode(), base_url

    def _path(self, key: str) -> Path:
        return self.root / _safe(key)

    async def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(p)
        return self.uri(key)

    async def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    async def exists(self, key: str) -> bool:
        return self._path(key).exists()

    async def size(self, key: str) -> int | None:
        p = self._path(key)
        return p.stat().st_size if p.exists() else None

    async def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def uri(self, key: str) -> str:
        return f"local://{key}"

    def sign(self, key: str, expires_at: int, method: str = "GET") -> str:
        return hmac.new(self.secret, f"{method}:{key}:{expires_at}".encode(), hashlib.sha256).hexdigest()

    def verify(self, key: str, expires_at: int, sig: str, method: str = "GET") -> bool:
        return expires_at >= time.time() and hmac.compare_digest(self.sign(key, expires_at, method), sig)

    def presign_get(self, key: str, expires: int | None = None) -> str:
        exp = int(time.time()) + (expires or get_settings().presign_expiry_seconds)
        return f"{self.base}/{_safe(key)}?exp={exp}&sig={self.sign(key, exp)}"

    def presign_post(self, key: str, max_bytes: int, content_type: str | None = None) -> dict:
        exp = int(time.time()) + get_settings().presign_expiry_seconds
        return {"url": f"{self.base}/{_safe(key)}", "fields": {"exp": str(exp), "sig": self.sign(key, exp, "POST"),
                                                                "max_bytes": str(max_bytes)}}  # fmt: skip


class S3Storage:
    def __init__(self, bucket: str, region: str | None = None):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.s3 = boto3.client("s3", region_name=region, config=Config(signature_version="s3v4", retries={"max_attempts": 5, "mode": "adaptive"}))

    async def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        await asyncio.to_thread(
            self.s3.put_object, Bucket=self.bucket, Key=_safe(key), Body=data, ContentType=content_type,
            ServerSideEncryption="aws:kms",
        )  # fmt: skip
        return self.uri(key)

    async def get(self, key: str) -> bytes:
        r = await asyncio.to_thread(self.s3.get_object, Bucket=self.bucket, Key=_safe(key))
        return await asyncio.to_thread(r["Body"].read)

    async def exists(self, key: str) -> bool:
        return await self.size(key) is not None

    async def size(self, key: str) -> int | None:
        from botocore.exceptions import ClientError

        try:
            r = await asyncio.to_thread(self.s3.head_object, Bucket=self.bucket, Key=_safe(key))
            return int(r["ContentLength"])
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return None
            raise

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.s3.delete_object, Bucket=self.bucket, Key=_safe(key))

    def uri(self, key: str) -> str:
        return f"s3://{self.bucket}/{key}"

    def presign_get(self, key: str, expires: int | None = None) -> str:
        return self.s3.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": _safe(key)},
            ExpiresIn=expires or get_settings().presign_expiry_seconds,
        )  # fmt: skip

    def presign_post(self, key: str, max_bytes: int, content_type: str | None = None) -> dict:
        conditions: list = [["content-length-range", 1, max_bytes]]
        fields: dict[str, str] = {}
        if content_type:
            conditions.append({"Content-Type": content_type})
            fields["Content-Type"] = content_type
        return self.s3.generate_presigned_post(
            self.bucket, _safe(key), Fields=fields, Conditions=conditions,
            ExpiresIn=get_settings().presign_expiry_seconds,
        )  # fmt: skip


@lru_cache
def get_storage() -> Storage:
    s = get_settings()
    if s.storage_backend == "aws":
        return S3Storage(s.s3_bucket)
    return LocalStorage(s.local_storage_dir, s.dev_jwt_secret)


def key_from_uri(uri: str) -> str:
    """`s3://bucket/key` or `local://key` → `key`."""
    if uri.startswith("s3://"):
        return uri.split("/", 3)[3]
    if uri.startswith("local://"):
        return uri[len("local://"):]
    return uri
