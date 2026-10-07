"""The API process (FastAPI on ECS Fargate): `uvicorn app.main:app`.

Request path: ALB → middleware → router → dependency injection → service → repository/client.
The same package, imported by `python -m app.worker`, runs the jobs (backend-architecture diagram)."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core import errors
from app.core import logging as applog
from app.core.db import dispose
from app.realtime.hub import asyncpg_dsn, hub
from app.routers import access, ai, data, health, lab, predict, projects, studio, ws

log = logging.getLogger("app.access")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    applog.configure()
    from app.agents import ws_handlers  # noqa: F401  (registers the Ask AI / Discovery socket handlers)
    from app.jobs import handlers  # noqa: F401

    await hub.start_listener(asyncpg_dsn(s.database_url))
    if s.app_env in ("local", "test"):
        from app.core.db import session_scope
        from app.models.seed import seed_all

        try:
            async with session_scope() as db:
                await seed_all(db)
        except Exception:  # noqa: BLE001 - the schema may not exist yet (run migrations)
            log.warning("seeding skipped (is the database migrated?)")
    yield
    await hub.stop()
    await dispose()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Quantum drug discovery platform", version="0.1.0", lifespan=lifespan, docs_url=None if s.app_env == "production" else "/docs",
                  redoc_url=None, openapi_url=None if s.app_env == "production" else "/openapi.json")  # fmt: skip
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"] if s.app_env == "local" else [], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
        response.headers.setdefault("Cache-Control", "no-store")
        log.info("request", extra={"request_id": rid, "path": request.url.path, "status": response.status_code, "ms": round((time.perf_counter() - t0) * 1000, 1)})
        return response

    errors.install(app)
    for r in (health.router, projects.router, predict.router, data.router, lab.router, studio.router, ai.router, access.router, access.public, ws.router):
        app.include_router(r)
    return app


app = create_app()
