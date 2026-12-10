import uuid
from datetime import timedelta

from sqlalchemy import update

from app.core import keypolicy
from app.core.db import session_scope
from app.models.base import utcnow
from app.models.support import ApiKey
from tests.phases.helpers import ALICE, ASPIRIN, add, project


async def key(client, **body):
    r = await client.post("/api-keys", json={"name": "k", **body}, headers=ALICE)
    assert r.status_code == 201, r.text
    return r.json()


def use(k) -> dict:
    return {"X-API-Key": k["key"]}


async def test_a_new_key_expires_in_90_days_by_default_and_stops_working_when_it_does(client, users):
    k = await key(client)
    assert k["status"] == "active" and k["expires_at"]
    assert (await key(client, expires_in_days=None))["expires_at"] is None
    assert (await client.get("/projects", headers=use(k))).status_code == 200
    async with session_scope() as db:
        await db.execute(update(ApiKey).where(ApiKey.id == uuid.UUID(k["id"])).values(expires_at=utcnow() - timedelta(minutes=1)))
    assert (await client.get("/projects", headers=use(k))).status_code == 401
    listed = {row["id"]: row for row in (await client.get("/api-keys", headers=ALICE)).json()}
    assert listed[k["id"]]["status"] == "expired" and listed[k["id"]]["use_count"] == 1


async def test_permission_levels(client, users):
    pid = await project(client)
    read, run = await key(client, scope="read"), await key(client, scope="run")
    assert (await client.get(f"/projects/{pid}", headers=use(read))).status_code == 200
    assert (await client.post(f"/projects/{pid}/molecules", json={"smiles": ASPIRIN}, headers=use(read))).status_code == 403
    assert (await client.post(f"/projects/{pid}/molecules", json={"smiles": ASPIRIN}, headers=use(run))).status_code == 201
    assert (await client.patch(f"/projects/{pid}", json={"name": "x"}, headers=use(run))).status_code == 403
    for limited in (read, run):  # a limited key can never mint itself a stronger one
        assert (await client.post("/api-keys", json={"name": "n"}, headers=use(limited))).status_code == 403


async def test_a_project_key_sees_nothing_else(client, users):
    one, two = await project(client, name="one"), await project(client, name="two")
    await add(client, two)
    k = await key(client, project_id=one)
    assert [p["id"] for p in (await client.get("/projects", headers=use(k))).json()] == [one]
    assert (await client.get(f"/projects/{one}/board", headers=use(k))).status_code == 200
    assert (await client.get(f"/projects/{two}/board", headers=use(k))).status_code == 404
    assert (await client.get("/chat/sessions", headers=use(k))).status_code == 403
    assert (await client.get(f"/projects/{two}/board", headers=ALICE)).status_code == 200  # signing in is not limited


async def test_rotate_keeps_the_old_key_for_a_day(client, users):
    k = await key(client, scope="read", expires_in_days=30)
    fresh = await client.post(f"/api-keys/{k['id']}/rotate", headers=ALICE)
    assert fresh.status_code == 201 and fresh.json()["scope"] == "read" and fresh.json()["key"] != k["key"]
    assert (await client.get("/projects", headers=use(k))).status_code == 200
    old = next(r for r in (await client.get("/api-keys", headers=ALICE)).json() if r["id"] == k["id"])
    assert old["status"] == "expiring"


async def test_an_expiring_key_notifies_once(client, users):
    await key(client, expires_in_days=3)
    first = (await client.get("/notifications", headers=ALICE)).json()
    second = (await client.get("/notifications", headers=ALICE)).json()
    assert len([n for n in first["items"] if "expires" in n["text"]]) == 1 == len([n for n in second["items"] if "expires" in n["text"]])


async def test_share_links_can_be_listed_and_switched_off(client, users):
    pid = await project(client)
    made = (await client.post("/share", json={"project_id": pid, "days": 7}, headers=ALICE)).json()
    links = (await client.get("/share", params={"project_id": pid}, headers=ALICE)).json()
    assert [(link["id"], link["status"]) for link in links] == [(made["id"], "active")]
    assert (await client.delete(f"/share/{made['id']}", headers=ALICE)).status_code == 204
    assert (await client.get(f"/s/{made['token']}")).status_code == 404


def test_the_policy_is_closed_by_default():
    pid = uuid.uuid4()
    assert keypolicy.refusal("DELETE", "/projects/x", "run", None)
    assert keypolicy.refusal("POST", "/quantum/runs/abc/promote", "run", None)
    assert keypolicy.refusal("GET", "/memory", "read", None)
    assert keypolicy.refusal("GET", "/something-new", "full", pid)
    assert keypolicy.refusal("POST", "/predict", "run", pid) is None
