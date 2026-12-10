"""Typed application errors → consistent JSON responses.

Another user's object is a 404, never a 403, so ids cannot be probed (security.md)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str = "", *, details: dict | None = None):
        super().__init__(message or self.code)
        self.message = message or self.code
        self.details = details or {}


class NotFound(AppError):
    status, code = 404, "not_found"


class Forbidden(AppError):
    """Only for a *member* lacking a role (a viewer trying to edit). Never for non-members."""

    status, code = 403, "forbidden"


class Unauthorized(AppError):
    status, code = 401, "unauthorized"


class Conflict(AppError):
    status, code = 409, "conflict"


class Invalid(AppError):
    status, code = 422, "invalid"


class RateLimited(AppError):
    status, code = 429, "rate_limited"


class QuotaExceeded(AppError):
    status, code = 429, "quota_exceeded"


class Upstream(AppError):
    status, code = 502, "upstream_error"


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else {"Retry-After": "5"} if exc.status == 429 else None
        return JSONResponse(
            {"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
            status_code=exc.status, headers=headers,
        )  # fmt: skip
