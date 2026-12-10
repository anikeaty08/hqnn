import uuid

import pytest
from sqlalchemy import select

from app.clients.queue import get_queue
from app.core.db import session_scope
from app.jobs import handlers

handlers.register_all()
from app.jobs.runner import JobRunner
from app.models.core import ProjectMolecule
from app.models.jobs import Job, Upload, UploadIssue
from app.models.ml import PredictionRun
from tests.conftest import auth

A, E = auth("alice"), auth("eve")


async def mkproject(client):
    return (await client.post("/projects", json={"name": "P"}, headers=A)).json()["id"]


async def upload(client, pid, content: bytes, name="lib.csv"):
    from app.clients.storage import get_storage

    start = await client.post("/uploads", json={"project_id": pid, "filename": name, "size_bytes": len(content)}, headers=A)
    assert start.status_code == 201, start.text
    uid = start.json()["upload_id"]
    async with session_scope() as db:
        key = (await db.execute(select(Upload.s3_key).where(Upload.id == uuid.UUID(uid)))).scalar_one()
    await get_storage().put(key, content)  # the browser's direct-to-S3 upload
    return uid


async def drain():
    """Run every queued job on the cpu queue, like a worker would."""
    runner = JobRunner(get_queue(), "cpu")
    n = 0
    while (msg := await get_queue().receive("cpu", 0, visibility=30)) is not None:
        await runner.handle(msg)
        n += 1
    return n


async def test_start_upload_enforces_extension_size_and_membership(client):
    pid = await mkproject(client)
    assert (await client.post("/uploads", json={"project_id": pid, "filename": "x.xlsx"}, headers=A)).status_code == 422
    assert (await client.post("/uploads", json={"project_id": pid, "filename": "x.csv", "size_bytes": 10**9}, headers=A)).json()["error"]["details"]["code"] == "too_large"
    assert (await client.post("/uploads", json={"project_id": pid, "filename": "x.csv"}, headers=E)).status_code == 404
    ok = (await client.post("/uploads", json={"project_id": pid, "filename": "x.csv"}, headers=A)).json()
    assert ok["post"]["url"].startswith("/local-files/uploads/") and "max_bytes" in ok["post"]["fields"]


async def test_complete_before_the_file_exists_is_rejected(client):
    pid = await mkproject(client)
    uid = (await client.post("/uploads", json={"project_id": pid, "filename": "x.csv"}, headers=A)).json()["upload_id"]
    assert (await client.post(f"/uploads/{uid}/complete", json={}, headers=A)).status_code == 422


async def test_small_file_validates_inline_with_report_issues_and_csv(client):
    pid = await mkproject(client)
    uid = await upload(client, pid, b"id,smiles\na,CCO\nb,C(O)C\nc,bogus\nd,\ne,c1ccccc1\n")
    r = (await client.post(f"/uploads/{uid}/complete", json={}, headers=A)).json()
    s = r["summary"]
    assert r["status"] == "validated" and (s["total_rows"], s["valid"], s["errors"], s["duplicates_collapsed"]) == (5, 2, 2, 1) and r["validation_job_id"] is None
    rep = (await client.get(f"/uploads/{uid}/report", headers=A)).json()
    assert {i["code"] for i in rep["issues"]} == {"same_molecule", "unparseable_smiles", "empty_smiles"}
    csv = await client.get(f"/uploads/{uid}/issues.csv", headers=A)
    assert csv.text.splitlines()[0] == "row_no,severity,code,message" and "unparseable_smiles" in csv.text
    assert (await client.get(f"/uploads/{uid}/report", headers=E)).status_code == 404


async def test_fatal_file_errors_mark_the_upload_failed(client):
    pid = await mkproject(client)
    uid = await upload(client, pid, b"name,weight\nfoo,1\n")
    r = (await client.post(f"/uploads/{uid}/complete", json={}, headers=A)).json()
    assert r["status"] == "failed" and r["summary"]["needs_column_choice"] == ["name", "weight"]
    assert (await client.post(f"/uploads/{uid}/confirm", json={}, headers=A)).status_code == 409  # cannot run a failed upload
    r2 = (await client.post(f"/uploads/{uid}/complete", json={"smiles_column": "name"}, headers=A)).json()  # the user picks the column
    assert r2["status"] == "failed" or r2["summary"]["valid"] == 0


async def test_confirm_creates_one_idempotent_screening_job_and_it_runs(client, fake_engine):
    pid = await mkproject(client)
    mols = ["CCO", "CCN", "CCC", "CCCC", "c1ccccc1", "CC(=O)O", "CCCCO", "c1ccncc1", "CCOC", "CCCl", "CCBr", "CCF"]
    uid = await upload(client, pid, ("smiles\n" + "\n".join(mols) + "\n").encode())
    await client.post(f"/uploads/{uid}/complete", json={}, headers=A)
    drug_like = next(p for p in (await client.get("/constraints/presets", headers=A)).json() if p["name"] == "Drug-like")["id"]
    body = {"constraint_set_id": drug_like}
    first = (await client.post(f"/uploads/{uid}/confirm", json=body, headers=A)).json()
    again = (await client.post(f"/uploads/{uid}/confirm", json=body, headers=A)).json()  # a double-click
    assert first["job_id"] == again["job_id"] and first["n_molecules"] == 12

    ran = await drain()
    assert ran == 1
    job = (await client.get(f"/jobs/{first['job_id']}", headers=A)).json()
    assert job["status"] == "succeeded" and job["result"]["n_screened"] == 12 and job["result"]["n_passed"] == 12 and job["progress_pct"] == 100
    exported = await client.get(f"/exports/screening/{first['job_id']}", headers=A)
    assert exported.status_code == 200 and len(exported.json()) == 12 and exported.json()[0]["values"]
    assert fake_engine.calls == 3  # chunk_size=5 in tests → 12 molecules in 3 batched model calls, not 12
    board = (await client.get(f"/projects/{pid}/board", headers=A)).json()
    assert len(board["columns"]["screened"]) == 12  # all moved new → screened automatically
    async with session_scope() as db:
        assert len((await db.execute(select(PredictionRun))).scalars().all()) == 12
        assert len((await db.execute(select(ProjectMolecule))).scalars().all()) == 12
    notes = (await client.get("/notifications", headers=A)).json()
    assert notes["unread"] == 1 and "12 molecules scored" in notes["items"][0]["text"]  # contextual copy, not "Job completed"
    assert (await client.post("/notifications/read", headers=A)).status_code == 204
    assert (await client.get("/notifications", headers=A)).json()["unread"] == 0


async def _twelve_molecule_job(client):
    pid = await mkproject(client)
    mols = ["C" * i + "O" for i in range(1, 13)]
    uid = await upload(client, pid, ("smiles\n" + "\n".join(mols) + "\n").encode())
    await client.post(f"/uploads/{uid}/complete", json={}, headers=A)
    return pid, (await client.post(f"/uploads/{uid}/confirm", json={}, headers=A)).json()["job_id"]


async def test_a_failing_chunk_is_skipped_and_reported_and_the_job_continues(client, fake_engine, monkeypatch):
    from app.services.screening import ScreeningService

    _, jid = await _twelve_molecule_job(client)
    orig, n = ScreeningService.screen_chunk, {"i": 0}

    async def sometimes(self, *a, **k):
        n["i"] += 1
        if n["i"] == 2:
            raise RuntimeError("bad batch")
        return await orig(self, *a, **k)

    monkeypatch.setattr(ScreeningService, "screen_chunk", sometimes)
    await drain()
    job = (await client.get(f"/jobs/{jid}", headers=A)).json()
    r = job["result"]
    assert job["status"] == "succeeded" and r["n_rows"] == 12 and r["n_screened"] == 7  # 5 + 2; the failed chunk of 5 is not counted as screened
    assert r["skipped_chunks"] and "bad batch" in r["skipped_chunks"][0]["error"]


async def test_a_killed_worker_resumes_from_the_last_checkpoint(client, fake_engine, monkeypatch):
    """Spot reclaim: the process dies mid-chunk (the message is never deleted). After the visibility
    timeout another worker reclaims the job and resumes from the checkpoint, not from zero."""
    import asyncio
    from datetime import timedelta

    from sqlalchemy import update

    from app.models.base import utcnow
    from app.services.screening import ScreeningService

    pid, jid = await _twelve_molecule_job(client)
    orig, n = ScreeningService.screen_chunk, {"i": 0}

    async def die_on_third(self, *a, **k):
        n["i"] += 1
        if n["i"] == 3:
            raise asyncio.CancelledError  # the worker is killed
        return await orig(self, *a, **k)

    monkeypatch.setattr(ScreeningService, "screen_chunk", die_on_third)
    msg = await get_queue().receive("cpu", 0, visibility=30)
    with pytest.raises(asyncio.CancelledError):
        await JobRunner(get_queue(), "cpu").handle(msg)
    monkeypatch.setattr(ScreeningService, "screen_chunk", orig)
    async with session_scope() as db:
        j = (await db.execute(select(Job).where(Job.id == uuid.UUID(jid)))).scalar_one()
        assert j.status == "running" and j.attempts == 1  # died holding the claim
        await db.execute(update(Job).where(Job.id == j.id).values(heartbeat_at=utcnow() - timedelta(minutes=10)))
    for m in get_queue()._msgs["cpu"].values():  # the visibility timeout expires
        m["visible_at"] = 0
    calls_before = fake_engine.calls
    assert await drain() == 1
    job = (await client.get(f"/jobs/{jid}", headers=A)).json()
    assert job["status"] == "succeeded" and job["attempts"] == 2 and job["result"]["n_screened"] == 12
    assert fake_engine.calls - calls_before == 1  # only the unfinished chunk was redone: two chunks were already checkpointed
    assert len((await client.get(f"/projects/{pid}/board", headers=A)).json()["columns"]["screened"]) == 12


async def test_cancel_a_running_screen_keeps_finished_chunks(client, fake_engine, monkeypatch):
    pid = await mkproject(client)
    mols = ["C" * i + "O" for i in range(1, 16)]
    uid = await upload(client, pid, ("smiles\n" + "\n".join(mols) + "\n").encode())
    await client.post(f"/uploads/{uid}/complete", json={}, headers=A)
    jid = (await client.post(f"/uploads/{uid}/confirm", json={}, headers=A)).json()["job_id"]
    from app.services.screening import ScreeningService

    orig, seen = ScreeningService.screen_chunk, {"n": 0}

    async def cancel_after_first(self, *a, **k):
        seen["n"] += 1
        res = await orig(self, *a, **k)
        if seen["n"] == 1:
            from app.services.jobs import JobService

            owner = a[0]
            async with session_scope() as db2:
                await JobService(db2).cancel(owner, uuid.UUID(jid))
        return res

    monkeypatch.setattr(ScreeningService, "screen_chunk", cancel_after_first)
    await drain()
    job = (await client.get(f"/jobs/{jid}", headers=A)).json()
    assert job["status"] == "cancelled"
    board = (await client.get(f"/projects/{pid}/board", headers=A)).json()
    assert 0 < len(board["columns"]["screened"]) < 15  # the first chunk is kept


async def test_reapply_a_tighter_constraint_set_without_rerunning_the_model(client, fake_engine):
    pid = await mkproject(client)
    for smi in ("CCO", "CCCCCCCCCCCCCCCC", "c1ccccc1"):
        await client.post("/predict", json={"smiles": smi, "project_id": pid}, headers=A)
    tight = (await client.post("/constraints", json={"project_id": pid, "rules": [{"property_key": "mol_weight", "kind": "hard", "operator": "lt", "value_max": 100}]}, headers=A)).json()["id"]
    calls_before = fake_engine.calls
    rows = (await client.post(f"/projects/{pid}/screening/reapply?constraint_set_id={tight}", headers=A)).json()
    assert fake_engine.calls == calls_before and len(rows) == 3  # no model call
    assert [r["passed_hard"] for r in rows] == [True, True, False]  # hard-pass first; the long chain is over 100 Da
    assert rows[-1]["why"] and "mol_weight" in rows[-1]["why"]
    assert (await client.post(f"/projects/{pid}/screening/reapply?constraint_set_id={tight}", headers=E)).status_code == 404


async def test_large_upload_becomes_a_validation_job_with_progress(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "inline_validation_rows", 5)
    pid = await mkproject(client)
    mols = ["C" * i + "O" for i in range(1, 40)]
    uid = await upload(client, pid, ("smiles\n" + "\n".join(mols) + "\n").encode())
    r = (await client.post(f"/uploads/{uid}/complete", json={}, headers=A)).json()
    assert r["status"] == "validating" and r["validation_job_id"]
    await drain()
    job = (await client.get(f"/jobs/{r['validation_job_id']}", headers=A)).json()
    assert job["status"] == "succeeded" and job["result"]["valid"] == 39
    rep = (await client.get(f"/uploads/{uid}/report", headers=A)).json()
    assert rep["status"] == "validated" and rep["summary"]["valid"] == 39
    jid = (await client.post(f"/uploads/{uid}/confirm", json={}, headers=A)).json()["job_id"]  # screening reads the stored valid rows
    assert jid


async def test_include_warnings_false_excludes_warned_rows(client, fake_engine):
    pid = await mkproject(client)
    uid = await upload(client, pid, b"smiles\nCCO\nCC(=O)[O-].[Na+]\nCCN\n")
    await client.post(f"/uploads/{uid}/complete", json={}, headers=A)
    jid = (await client.post(f"/uploads/{uid}/confirm", json={"include_warnings": False}, headers=A)).json()["job_id"]
    await drain()
    assert (await client.get(f"/jobs/{jid}", headers=A)).json()["result"]["n_screened"] == 2  # the mixture row was left out


async def test_job_endpoints_ownership_and_listing(client):
    pid = await mkproject(client)
    uid = await upload(client, pid, b"smiles\nCCO\n")
    await client.post(f"/uploads/{uid}/complete", json={}, headers=A)
    jid = (await client.post(f"/uploads/{uid}/confirm", json={}, headers=A)).json()["job_id"]
    assert (await client.get(f"/jobs/{jid}", headers=E)).status_code == 404 and (await client.post(f"/jobs/{jid}/cancel", headers=E)).status_code == 404
    assert [j["id"] for j in (await client.get(f"/jobs?project_id={pid}", headers=A)).json()] == [jid]
    assert (await client.get(f"/jobs?project_id={pid}", headers=E)).json() == []
    assert (await client.post(f"/jobs/{jid}/cancel", headers=A)).json()["status"] == "cancelled"
    assert (await client.get("/jobs/estimate?kind=batch_screen&n_molecules=1000", headers=A)).json()["est_cents"] >= 1
    assert (await client.post(f"/jobs/{jid}/retry", headers=A)).json()["status"] == "queued"


_ = (Job, UploadIssue)
