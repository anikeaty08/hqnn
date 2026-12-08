"""The API process (FastAPI on ECS Fargate): `uvicorn app.main:app`.

Request path: ALB → middleware → router → dependency injection → service → repository/client.
The same package, imported by `python -m app.worker`, runs the jobs (backend-architecture diagram)."""

from __future__ import annotations

import logging
import time
import uuid
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core import errors
from app.core import logging as applog
from app.core.db import dispose
from app.realtime.hub import asyncpg_dsn, hub
from app.routers import access, ai, auth, data, health, lab, models, predict, projects, studio, workflow, workspace, ws

log = logging.getLogger("app.access")


async def _recover_undispatched(stop: asyncio.Event) -> None:
    """Recover jobs whose DB commit succeeded but queue send did not, across all queue types."""
    from app.core.db import session_scope
    from app.services.jobs import JobService

    while not stop.is_set():
        try:
            async with session_scope() as db:
                recovered = await JobService(db).requeue_unsent()
            if recovered:
                log.warning("re-dispatched %d committed jobs that had not reached a queue", recovered)
        except Exception:
            log.exception("undispatched-job recovery pass failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=30)
        except TimeoutError:
            pass


async def _follow_models(stop: asyncio.Event) -> None:
    """Pick up a promoted or newly published model from shared storage (app.ml.serving.sync)."""
    from app.clients.storage import get_storage
    from app.ml.register import sync
    from app.ml.serving import catalog
    from app.ml.serving.sync import refresh

    while not stop.is_set():
        try:
            if changed := await refresh(get_storage(), catalog.registry_root()):
                log.info("now serving: %s", ", ".join(changed))
                await sync()
        except Exception:  # noqa: BLE001 - keep serving what we have
            log.warning("model refresh failed", exc_info=True)
        try:
            await asyncio.wait_for(stop.wait(), timeout=60)
        except TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.app_env not in ("local", "test") and s.auth_mode == "dev":
        raise RuntimeError("AUTH_MODE=dev is only allowed when APP_ENV is local or test")
    applog.configure()
    from app.agents import ws_handlers  # noqa: F401  (registers the Ask AI / Discovery socket handlers)
    await hub.start_listener(asyncpg_dsn(s.database_url))
    recovery_stop = asyncio.Event()
    recovery_task = asyncio.create_task(_recover_undispatched(recovery_stop))
    models_task = asyncio.create_task(_follow_models(recovery_stop)) if s.app_env != "test" else None
    from app.agents.continuation import follow_jobs

    jobs_task = asyncio.create_task(follow_jobs(recovery_stop)) if s.app_env != "test" else None
    from app.workflow.runner import resume_stale

    workflow_task = asyncio.create_task(resume_stale(recovery_stop)) if s.app_env != "test" else None
    from app.agents.paused import follow as follow_paused

    paused_task = asyncio.create_task(follow_paused(recovery_stop)) if s.app_env != "test" else None
    try:  # models promoted outside the Quantum Lab (offline training) get their database rows
        from app.ml.register import sync

        if changed := await sync():
            log.info("registered production models: %s", ", ".join(changed))
    except Exception:  # noqa: BLE001 - the schema may not exist yet (run migrations)
        log.warning("model registry sync skipped", exc_info=True)
    # Built-in constraint presets must exist wherever people sign in, not only locally.
    from app.core.db import session_scope
    from app.models.seed import seed_all

    try:
        async with session_scope() as db:
            await seed_all(db)
    except Exception:  # noqa: BLE001 - the schema may not exist yet (run migrations)
        log.warning("seeding skipped (is the database migrated?)")
    yield
    recovery_stop.set()
    await recovery_task
    if models_task:
        await models_task
    if jobs_task:
        await jobs_task
    if workflow_task:
        await workflow_task
    if paused_task:
        await paused_task
    await hub.stop()
    await dispose()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Quantum drug discovery platform", version="0.1.0", lifespan=lifespan, docs_url=None if s.app_env == "production" else "/docs",
                  redoc_url=None, openapi_url=None if s.app_env == "production" else "/openapi.json")  # fmt: skip
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins or (["http://localhost:3000", "http://127.0.0.1:3000"] if s.app_env == "local" else []), allow_credentials=True, allow_methods=["*"], allow_headers=["*"], expose_headers=["Retry-After", "x-request-id"])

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
    for r in (health.router, auth.router, projects.router, predict.router, data.router, lab.router, studio.router, ai.router, access.router, access.public, workspace.router, models.router, workflow.router, ws.router):
        app.include_router(r)
    return app


app = create_app()
