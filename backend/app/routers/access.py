from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.clients.storage import LocalStorage, get_storage
from app.core.db import session_scope
from app.core.deps import Db, User_
from app.services.apikeys import ApiKeyService
from app.services.share import ShareService

router = APIRouter(tags=["access"])
public = APIRouter(tags=["public"])


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class ShareIn(BaseModel):
    project_id: uuid.UUID | None = None
    report_id: uuid.UUID | None = None
    molecule_id: uuid.UUID | None = None
    days: int | None = Field(default=30, ge=1, le=365)


@router.post("/api-keys", status_code=201)
async def create_key(body: KeyIn, user: User_, db: Db) -> dict:
    """The key is shown exactly once; only its SHA-256 hash is stored."""
    row, full = await ApiKeyService(db).create(user.id, body.name)
    return {"id": str(row.id), "name": row.name, "prefix": row.prefix, "key": full}


@router.get("/api-keys")
async def list_keys(user: User_, db: Db) -> list[dict]:
    return [{"id": str(k.id), "name": k.name, "prefix": k.prefix, "created_at": k.created_at.isoformat(), "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
             "revoked": k.revoked_at is not None} for k in await ApiKeyService(db).list(user.id)]  # fmt: skip


@router.delete("/api-keys/{key_id}", status_code=204)
async def revoke_key(key_id: uuid.UUID, user: User_, db: Db) -> None:
    await ApiKeyService(db).revoke(user.id, key_id)


@router.post("/share", status_code=201)
async def create_share(body: ShareIn, user: User_, db: Db) -> dict:
    link, token = await ShareService(db).create(user.id, body.project_id, body.report_id, body.molecule_id, body.days)
    return {"id": str(link.id), "token": token, "expires_at": link.expires_at.isoformat() if link.expires_at else None}


@router.delete("/share/{link_id}", status_code=204)
async def revoke_share(link_id: uuid.UUID, user: User_, db: Db) -> None:
    await ShareService(db).revoke(user.id, link_id)


@public.get("/s/{token}")
async def open_share(token: str) -> dict:
    """Read-only, no login. Unknown, expired and revoked tokens all look the same: a 404."""
    async with session_scope() as db:
        return await ShareService(db).resolve(token)


@public.get("/local-files/{key:path}")
async def local_file(key: str, exp: int, sig: str) -> Response:
    """Serves LocalStorage objects behind the same signed-URL expiry rules as S3 (development only)."""
    storage = get_storage()
    if not isinstance(storage, LocalStorage) or not storage.verify(key, exp, sig) or exp < time.time():
        raise HTTPException(404)
    try:
        return Response(await storage.get(key))
    except FileNotFoundError as exc:
        raise HTTPException(404) from exc


@public.post("/local-files/{key:path}", status_code=204)
async def local_upload(key: str, request: Request) -> None:
    """Accepts a presigned-style upload in development; the size limit is enforced here too."""
    storage = get_storage()
    if not isinstance(storage, LocalStorage):
        raise HTTPException(404)
    q = request.query_params
    form = await request.form()
    exp, sig, max_bytes = int(form.get("exp", 0)), str(form.get("sig", "")), int(form.get("max_bytes", 0))
    if not storage.verify(key, exp, sig, "POST") or exp < time.time():
        raise HTTPException(403)
    f = form.get("file")
    data = await f.read() if f is not None else b""  # type: ignore[union-attr]
    if not data or (max_bytes and len(data) > max_bytes):
        raise HTTPException(413)
    await storage.put(key, data)
    _ = q
