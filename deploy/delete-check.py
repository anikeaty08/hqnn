"""Delete an account that has used the product, on real Postgres: the test suite runs on SQLite, which has
none of the append-only triggers. Run from backend/ with DATABASE_URL pointing at an upgraded database."""

import asyncio
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="hqnn-delete-")
os.environ.update({
    "APP_ENV": "test", "AUTH_MODE": "local", "DEV_JWT_SECRET": "check-secret-0123456789-0123456789", "STORAGE_BACKEND": "local",
    "QUEUE_BACKEND": "local", "LOCAL_STORAGE_DIR": _TMP, "EMBEDDING_BACKEND": "hash", "REDIS_URL": "", "CACHE_URL": "",
})  # fmt: skip

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import session_scope  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.seed import seed_all  # noqa: E402


async def main() -> None:
    async with session_scope() as db:  # the property list a running server seeds at start
        await seed_all(db)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://check") as c:
        r = await c.post("/auth/signup", json={"email": "delete-check@example.com", "password": "Check-pw-123456!x", "name": "Check"})
        assert r.status_code == 201, r.text
        h = {"authorization": "Bearer " + (r.json().get("access_token") or r.json().get("token"))}
        pid = (await c.post("/projects", json={"name": "check"}, headers=h)).json()["id"]
        p = await c.post("/predict", json={"smiles": "CCO", "project_id": pid}, headers=h)
        assert p.status_code == 200, p.text
        t = await c.post("/quantum/runs", json={"project_id": pid, "property_key": "herg", "qubits": 2}, headers=h)
        assert t.status_code == 202, t.text
        await c.post(f"/jobs/{t.json()['job_id']}/cancel", headers=h)
        d = await c.delete("/me", headers=h)
        assert d.status_code == 204, f"delete account: {d.status_code} {d.text}"

    async with session_scope() as db:
        left = (await db.execute(text("select count(*) from projects where id = :p"), {"p": pid})).scalar_one()
        assert left == 0, "the project was not purged"
        kept = (await db.execute(text("select count(*) from prediction_runs where id = :r and project_id is null"), {"r": p.json()["run_id"]})).scalar_one()
        assert kept == 1, "the prediction should stay, unlinked"
    try:  # contents are still locked
        async with session_scope() as db:
            await db.execute(text("update prediction_runs set in_domain = not coalesce(in_domain, false)"))
    except Exception as exc:
        assert "append-only" in str(exc), exc
    else:
        raise AssertionError("a saved prediction could be changed")
    print("delete check passed")


asyncio.run(main())
