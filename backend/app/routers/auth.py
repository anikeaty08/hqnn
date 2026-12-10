"""Sign up, sign in, sign out and the list of signed-in devices (AUTH_MODE dev or local).

With Cognito the user pool owns accounts and sessions, so these routes answer 404 there."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core.deps import Db, User_
from app.core.errors import NotFound
from app.services.auth import AuthService

def _local_accounts() -> None:
    if get_settings().auth_mode == "cognito":
        raise NotFound("password accounts are not enabled on this deployment")

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(_local_accounts)])

class SignUpIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    name: str = Field(max_length=120)

class SignInIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    remember: bool = True

class PasswordIn(BaseModel):
    current: str = Field(default="", max_length=200)
    new: str = Field(max_length=200)

def _client(request: Request) -> tuple[str | None, str | None]:
    """(address, user agent). Behind the load balancer the first X-Forwarded-For hop is the client."""
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else None), request.headers.get("user-agent")

@router.post("/signup", status_code=201)
async def sign_up(body: SignUpIn, request: Request, db: Db) -> dict:
    return await AuthService(db).sign_up(body.email, body.password, body.name, *_client(request))

@router.post("/login")
async def sign_in(body: SignInIn, request: Request, db: Db) -> dict:
    return await AuthService(db).sign_in(body.email, body.password, body.remember, *_client(request))

@router.post("/logout", status_code=204)
async def sign_out(user: User_, db: Db) -> None:
    if user.session_id is not None:
        await AuthService(db).revoke(user.id, user.session_id)

@router.get("/sessions")
async def sessions(user: User_, db: Db) -> list[dict]:
    return await AuthService(db).sessions(user.id, user.session_id)

@router.delete("/sessions/{session_id}", status_code=204)
async def revoke(session_id: uuid.UUID, user: User_, db: Db) -> None:
    await AuthService(db).revoke(user.id, session_id)

@router.post("/sessions/revoke-others")
async def revoke_others(user: User_, db: Db) -> dict:
    """Sign out every other device; this one stays signed in."""
    return {"revoked": await AuthService(db).revoke_others(user.id, user.session_id)}

@router.post("/password")
async def change_password(body: PasswordIn, user: User_, db: Db) -> dict:
    return {"revoked_other_sessions": await AuthService(db).change_password(user.id, body.current, body.new, user.session_id)}
