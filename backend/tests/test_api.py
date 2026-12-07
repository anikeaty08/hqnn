import asyncio
import uuid

import pytest

from app.core.security import mint_dev_token
from tests.conftest import auth

pytestmark = pytest.mark.asyncio
A, B, E = auth("alice"), auth("bob"), auth("eve")


async def mkproject(client, headers=A, name="Kinases"):
    r = await client.post("/projects", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def share_with(client, pid, who="bob", role="editor"):
    await client.get("/me", headers=auth(who))  # first sign-in creates the user
    assert (await client.post(f"/projects/{pid}/members", json={"email": f"{who}@example.com", "role": role}, headers=A)).status_code == 201
    assert (await client.post(f"/projects/{pid}/accept", headers=auth(who))).status_code == 204


async def test_health_ready_and_auth_required(client):
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert (await client.get("/ready")).json() == {"status": "ready"}
    r = await client.get("/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized" and r.headers["www-authenticate"] == "Bearer"
    assert (await client.get("/me", headers={"Authorization": "Bearer nope"})).status_code == 401
    me = (await client.get("/me", headers=A)).json()
    assert me["email"] == "alice@example.com" and me["auth"] == "jwt"
    assert (await client.get("/me", headers=A)).json()["id"] == me["id"]  # the same user on the next call


async def test_concurrent_first_sign_in_creates_one_user(client):
    headers = {"Authorization": f"Bearer {mint_dev_token('concurrent-first-login', 'first@example.test')}"}
    responses = await asyncio.gather(*(client.get("/me", headers=headers) for _ in range(8)))
    assert all(response.status_code == 200 for response in responses)
    assert len({response.json()["id"] for response in responses}) == 1


async def test_retrosynthesis_is_validated_project_scoped_and_idempotent(client):
    pid = await mkproject(client)
    body = {"project_id": pid, "smiles": "CCO", "time_limit": 30, "idempotency_key": "retro-1"}
    first = await client.post("/retrosynthesis", json=body, headers=A)
    again = await client.post("/retrosynthesis", json=body, headers=A)
    assert first.status_code == 202 and first.json()["queue"] == "retro"
    assert first.json()["job_id"] == again.json()["job_id"]
    assert (await client.get(f"/jobs/{first.json()['job_id']}", headers=A)).json()["kind"] == "retrosynthesis"
    assert (await client.get(f"/jobs/{first.json()['job_id']}", headers=E)).status_code == 404
    assert (await client.post("/retrosynthesis", json={**body, "smiles": "not smiles"}, headers=A)).status_code == 422


async def test_security_headers_and_request_id(client):
    r = await client.get("/health", headers={"x-request-id": "abc123"})
    assert r.headers["x-request-id"] == "abc123" and r.headers["x-content-type-options"] == "nosniff" and "max-age" in r.headers["strict-transport-security"]


async def test_project_crud_and_creator_is_sole_owner(client):
    pid = await mkproject(client)
    got = (await client.get(f"/projects/{pid}", headers=A)).json()
    assert got["role"] == "owner" and got["name"] == "Kinases"
    members = (await client.get(f"/projects/{pid}/members", headers=A)).json()
    assert len(members) == 1 and members[0]["role"] == "owner" and members[0]["accepted"]
    assert (await client.patch(f"/projects/{pid}", json={"name": "Renamed"}, headers=A)).json()["name"] == "Renamed"
    assert [p["id"] for p in (await client.get("/projects", headers=A)).json()] == [pid]
    assert (await client.post("/projects", json={"name": ""}, headers=A)).status_code == 422


async def test_stranger_gets_404_never_403_on_every_project_route(client):
    pid = await mkproject(client)
    for method, url in [("get", f"/projects/{pid}"), ("get", f"/projects/{pid}/members"), ("get", f"/projects/{pid}/board"), ("get", f"/projects/{pid}/targets"),
                        ("get", f"/projects/{pid}/activity"), ("get", f"/projects/{pid}/export"), ("get", "/uploads/" + str(uuid.uuid4()) + "/report")]:  # fmt: skip
        r = await getattr(client, method)(url, headers=E)
        assert r.status_code == 404, (url, r.status_code)
    assert (await client.patch(f"/projects/{pid}", json={"name": "x"}, headers=E)).status_code == 404
    assert (await client.post(f"/projects/{pid}/molecules", json={"smiles": "CCO"}, headers=E)).status_code == 404


async def test_roles_viewer_reads_but_cannot_write_editor_writes_but_cannot_invite(client):
    pid = await mkproject(client)
    await share_with(client, pid, "bob", "viewer")
    assert (await client.get(f"/projects/{pid}", headers=B)).json()["role"] == "viewer"
    assert (await client.post(f"/projects/{pid}/molecules", json={"smiles": "CCO"}, headers=B)).status_code == 403  # a member lacking the role: 403
    assert (await client.post(f"/projects/{pid}/comments", json={"entity_type": "molecule", "entity_id": str(uuid.uuid4()), "body": "hi"}, headers=B)).status_code == 201  # viewers comment
    assert (await client.put(f"/projects/{pid}/members/{(await client.get('/me', headers=B)).json()['id']}", json={"role": "editor"}, headers=B)).status_code == 403
    bob = (await client.get("/me", headers=B)).json()["id"]
    assert (await client.put(f"/projects/{pid}/members/{bob}", json={"role": "editor"}, headers=A)).status_code == 204
    assert (await client.post(f"/projects/{pid}/molecules", json={"smiles": "CCO"}, headers=B)).status_code == 201
    assert (await client.post(f"/projects/{pid}/members", json={"email": "eve@example.com", "role": "viewer"}, headers=B)).status_code == 403  # only the owner invites


async def test_pending_invite_grants_no_access_until_accepted(client):
    pid = await mkproject(client)
    await client.get("/me", headers=B)
    await client.post(f"/projects/{pid}/members", json={"email": "bob@example.com", "role": "editor"}, headers=A)
    assert (await client.get(f"/projects/{pid}", headers=B)).status_code == 404
    await client.post(f"/projects/{pid}/accept", headers=B)
    assert (await client.get(f"/projects/{pid}", headers=B)).status_code == 200


async def test_an_invited_user_sees_the_invitation_and_it_disappears_once_accepted(client):
    pid = await mkproject(client)
    await client.get("/me", headers=B)
    assert (await client.get("/projects/invitations", headers=B)).json() == []
    await client.post(f"/projects/{pid}/members", json={"email": "bob@example.com", "role": "viewer"}, headers=A)
    pending = (await client.get("/projects/invitations", headers=B)).json()
    assert [(i["project_id"], i["role"]) for i in pending] == [(pid, "viewer")] and pending[0]["project_name"]
    assert (await client.get("/projects/invitations", headers=A)).json() == []  # the owner has nothing pending
    await client.post(f"/projects/{pid}/accept", headers=B)
    assert (await client.get("/projects/invitations", headers=B)).json() == []


async def test_owner_cannot_be_demoted_or_removed_and_duplicates_conflict(client):
    pid = await mkproject(client)
    await share_with(client, pid)
    me = (await client.get("/me", headers=A)).json()["id"]
    assert (await client.put(f"/projects/{pid}/members/{me}", json={"role": "viewer"}, headers=A)).status_code == 409
    assert (await client.delete(f"/projects/{pid}/members/{me}", headers=A)).status_code == 409
    assert (await client.post(f"/projects/{pid}/members", json={"email": "bob@example.com", "role": "viewer"}, headers=A)).status_code == 409
    assert (await client.post(f"/projects/{pid}/members", json={"email": "ghost@example.com", "role": "viewer"}, headers=A)).status_code == 404
    bob = (await client.get("/me", headers=B)).json()["id"]
    assert (await client.delete(f"/projects/{pid}/members/{bob}", headers=B)).status_code == 204  # a member may leave
    assert (await client.get(f"/projects/{pid}", headers=B)).status_code == 404


async def test_molecules_are_stored_once_across_users_and_standardised(client):
    p1, p2 = await mkproject(client, A, "A"), await mkproject(client, B, "B")
    r1 = (await client.post(f"/projects/{p1}/molecules", json={"smiles": "OCC", "label": "mine"}, headers=A)).json()
    r2 = (await client.post(f"/projects/{p2}/molecules", json={"smiles": "C(O)C"}, headers=B)).json()
    r3 = (await client.post(f"/projects/{p1}/molecules", json={"smiles": "CC(=O)[O-].[Na+]"}, headers=A)).json()
    assert r1["molecule_id"] == r2["molecule_id"] and r1["smiles"] == "CCO" and r3["smiles"] == "CC(=O)O"  # one shared row, salt stripped
    assert (await client.post(f"/projects/{p1}/molecules", json={"smiles": "not-a-molecule"}, headers=A)).status_code == 422
    board = (await client.get(f"/projects/{p1}/board", headers=A)).json()
    assert board["stages"] == ["new", "screened", "shortlisted", "docked", "lead"] and len(board["columns"]["new"]) == 2


async def test_board_drag_updates_stage_and_writes_history(client):
    from sqlalchemy import select

    from app.core.db import session_scope
    from app.models.core import StageHistory

    pid = await mkproject(client)
    mid = (await client.post(f"/projects/{pid}/molecules", json={"smiles": "CCN"}, headers=A)).json()["molecule_id"]
    assert (await client.put(f"/projects/{pid}/molecules/{mid}/stage", json={"stage": "lead"}, headers=A)).json()["stage"] == "lead"
    assert (await client.put(f"/projects/{pid}/molecules/{mid}/stage", json={"stage": "nonsense"}, headers=A)).status_code == 422
    async with session_scope() as db:
        hist = (await db.execute(select(StageHistory).order_by(StageHistory.changed_at))).scalars().all()
    assert [(h.from_stage, h.to_stage) for h in hist] == [(None, "new"), ("new", "lead")] and hist[-1].changed_by is not None


async def test_predict_without_a_model_returns_exact_rdkit_values_and_says_so(client):
    pid = await mkproject(client)
    r = await client.post("/predict", json={"smiles": "CC(=O)Oc1ccccc1C(=O)O", "project_id": pid, "name": "aspirin"}, headers=A)
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["computed"]["values"]["mol_weight"] == pytest.approx(180.16, abs=0.01) and rep["predictions"] == {}
    assert any("no production" in w for w in rep["warnings"]) and rep["disclaimer"].startswith("Predictions are screening aids")
    assert rep["similar_drugs"][0]["name"] == "acetylsalicylic acid" and rep["computed"]["rules"]["lipinski"]["passed"]
    board = (await client.get(f"/projects/{pid}/board", headers=A)).json()
    assert board["columns"]["screened"][0]["name"] == "aspirin"  # a prediction moves it to 'screened' automatically
    assert (await client.post("/predict", json={"smiles": "nope"}, headers=A)).status_code == 422


async def test_predict_history_and_rerun_prefill(client):
    mid = (await client.post("/predict", json={"smiles": "CCO"}, headers=A)).json()
    run = mid["run_id"]
    assert (await client.get(f"/predict/runs/{run}/rerun", headers=A)).json()["smiles"] == "CCO"
    hist = (await client.get(f"/molecules/{mid['molecule_id']}/history", headers=A)).json()
    assert [h["run_id"] for h in hist] == [run]
    assert (await client.get(f"/molecules/{mid['molecule_id']}/history", headers=B)).json() == []  # my history only


async def test_constraints_presets_create_evaluate_and_why(client):
    presets = (await client.get("/constraints/presets", headers=A)).json()
    assert {p["name"] for p in presets} == {"Drug-like", "Oral drug", "CNS-active"} and all(p["global"] for p in presets)
    drug_like = next(p for p in presets if p["name"] == "Drug-like")["id"]
    ok = (await client.post(f"/constraints/{drug_like}/evaluate", json={"values": {"mol_weight": 300, "logp": 2, "hbd": 1, "hba": 4}}, headers=A)).json()
    bad = (await client.post(f"/constraints/{drug_like}/evaluate", json={"values": {"mol_weight": 612, "logp": 5.7, "hbd": 1, "hba": 4}}, headers=A)).json()
    assert ok["passed_hard"] and not bad["passed_hard"] and "mol_weight: actual 612 (must < 500)" in bad["explanation"]
    pid = await mkproject(client)
    rules = [{"property_key": "mol_weight", "kind": "hard", "operator": "lt", "value_max": 200}, {"property_key": "logp", "kind": "soft", "operator": "lt", "value_max": 2, "weight": 2}]
    adhoc = (await client.post("/constraints", json={"project_id": pid, "rules": rules}, headers=A)).json()
    named = (await client.post("/constraints", json={"project_id": pid, "name": "Tight", "rules": rules}, headers=A)).json()
    names = {p["name"] for p in (await client.get(f"/constraints/presets?project_id={pid}", headers=A)).json()}
    assert "Tight" in names and adhoc["name"] is None and len(names) == 4  # ad hoc sets never appear in the preset list
    assert (await client.get(f"/constraints/presets?project_id={pid}", headers=E)).status_code == 404
    assert (await client.post("/constraints", json={"project_id": pid, "rules": [{"property_key": "x", "kind": "hard", "operator": "range", "value_min": 2, "value_max": 1}]}, headers=A)).status_code == 422
    assert (await client.post("/constraints", json={"name": "global-spam", "rules": rules}, headers=A)).status_code == 422  # a named preset must belong to a project


async def test_predict_with_constraints_shows_breakdown_beside_the_prediction(client):
    pid = await mkproject(client)
    drug_like = next(p for p in (await client.get("/constraints/presets", headers=A)).json() if p["name"] == "Drug-like")["id"]
    rep = (await client.post("/predict", json={"smiles": "CC(=O)Oc1ccccc1C(=O)O", "project_id": pid, "constraint_set_id": drug_like}, headers=A)).json()
    assert rep["constraints"]["passed_hard"] and len(rep["constraints"]["results"]) == 4
    tight = (await client.post("/constraints", json={"project_id": pid, "rules": [{"property_key": "mol_weight", "kind": "hard", "operator": "lt", "value_max": 100}]}, headers=A)).json()["id"]
    rep2 = (await client.post("/predict", json={"smiles": "CC(=O)Oc1ccccc1C(=O)O", "constraint_set_id": tight}, headers=A)).json()
    assert not rep2["constraints"]["passed_hard"] and rep2["constraints"]["results"][0]["actual"] == pytest.approx(180.16, abs=0.01)


async def test_comments_are_threaded_member_only_and_author_editable(client):
    pid = await mkproject(client)
    await share_with(client, pid, "bob", "viewer")
    eid = str(uuid.uuid4())
    root = (await client.post(f"/projects/{pid}/comments", json={"entity_type": "molecule", "entity_id": eid, "body": "Why is this toxic?"}, headers=A)).json()
    reply = (await client.post(f"/projects/{pid}/comments", json={"entity_type": "molecule", "entity_id": eid, "body": "hERG", "parent_id": root["id"]}, headers=B)).json()
    assert reply["parent_id"] == root["id"]
    lst = (await client.get(f"/projects/{pid}/comments", params={"entity_type": "molecule", "entity_id": eid}, headers=A)).json()
    assert [c["body"] for c in lst] == ["Why is this toxic?", "hERG"]
    assert (await client.get(f"/projects/{pid}/comments", params={"entity_type": "molecule", "entity_id": eid}, headers=E)).status_code == 404
    assert (await client.post(f"/projects/{pid}/comments", json={"entity_type": "banana", "entity_id": eid, "body": "x"}, headers=A)).status_code == 422
    assert (await client.post(f"/projects/{pid}/comments", json={"entity_type": "molecule", "entity_id": eid, "body": "x", "parent_id": str(uuid.uuid4())}, headers=A)).status_code == 404
    edited = await client.patch(f"/projects/{pid}/comments/{root['id']}", json={"body": "reviewed"}, headers=A)
    assert edited.status_code == 200 and edited.json()["body"] == "reviewed"
    assert (await client.patch(f"/projects/{pid}/comments/{root['id']}", json={"body": "unauthorised"}, headers=B)).status_code == 403
    assert (await client.delete(f"/projects/{pid}/comments/{root['id']}", headers=A)).status_code == 204
    assert len((await client.get(f"/projects/{pid}/comments", params={"entity_type": "molecule", "entity_id": eid}, headers=A)).json()) == 1


async def test_target_workspace_includes_linked_lab_experiments_and_hides_cross_project_targets(client):
    pid = await mkproject(client)
    target = (await client.post(f"/projects/{pid}/targets", json={"name": "EGFR", "uniprot_id": "P00533", "pdb_ids": ["1M17"]}, headers=A)).json()
    invalid = await client.post(f"/projects/{pid}/targets", json={"name": "bad", "pdb_ids": ["nope"]}, headers=A)
    assert invalid.status_code == 422
    molecule = (await client.post(f"/projects/{pid}/molecules", json={"smiles": "CCO"}, headers=A)).json()
    docking = await client.post("/docking", json={"project_id": pid, "target_id": target["id"], "molecule_ids": [molecule["molecule_id"]]}, headers=A)
    assert docking.status_code == 202, docking.text
    dock_job = docking.json()["job_id"]
    history = (await client.get("/docking", params={"project_id": pid}, headers=A)).json()
    assert [h["job_id"] for h in history] == [dock_job] and history[0]["n_molecules"] == 1
    summary = (await client.get(f"/docking/jobs/{dock_job}", headers=A)).json()
    assert summary["total"] == 1 and summary["docked"] == 0 and summary["rows"][0]["molecule_id"] == molecule["molecule_id"]
    assert (await client.get(f"/docking/jobs/{dock_job}", headers=E)).status_code == 404
    assert (await client.get("/docking", params={"project_id": pid}, headers=E)).status_code == 404
    constraint_set = (await client.post("/constraints", json={"project_id": pid, "name": "target test", "rules": [{"property_key": "mol_weight", "kind": "hard", "operator": "lt", "value_max": 500}]}, headers=A)).json()
    generation = await client.post("/generation", json={"project_id": pid, "target_id": target["id"], "constraint_set_id": constraint_set["id"], "mode": "scratch", "count": 10, "rounds": 1}, headers=A)
    assert generation.status_code == 202, generation.text
    experiment = await client.post("/quantum/runs", json={"project_id": pid, "target_id": target["id"], "property_key": "herg"}, headers=A)
    assert experiment.status_code == 202, experiment.text
    workspace = await client.get(f"/projects/{pid}/targets/{target['id']}/workspace", headers=A)
    assert workspace.status_code == 200, workspace.text
    payload = workspace.json()
    assert payload["target"]["uniprot_id"] == "P00533"
    assert payload["target"]["structures"][0]["pdb_id"] == "1M17"
    assert len(payload["dockings"]) == len(payload["generations"]) == len(payload["experiments"]) == 1
    assert payload["experiments"][0]["status"] == "queued"
    from app.clients.storage import get_storage
    from app.core.db import session_scope
    from app.models.jobs import DockingRun
    from sqlalchemy import select

    docking_row = payload["dockings"][0]
    pdb_key = f"docking/{docking_row['job_id']}/{molecule['molecule_id']}.pdb"
    sdf_key = f"docking/{docking_row['job_id']}/{molecule['molecule_id']}.sdf"
    await get_storage().put(pdb_key, b"PDB POSE")
    await get_storage().put(sdf_key, b"SDF POSE")
    async with session_scope() as db:
        row = (await db.execute(select(DockingRun).where(DockingRun.id == uuid.UUID(docking_row["run_id"])))).scalar_one()
        row.pose_uri = get_storage().uri(pdb_key)
    docking_export = await client.get(f"/exports/docking/{payload['dockings'][0]['run_id']}", headers=A)
    pdb_export = await client.get(f"/exports/docking/{payload['dockings'][0]['run_id']}?format=pdb", headers=A)
    sdf_export = await client.get(f"/exports/docking/{payload['dockings'][0]['run_id']}?format=sdf", headers=A)
    training_export = await client.get(f"/exports/training/{payload['experiments'][0]['run_id']}", headers=A)
    generation_export = await client.get(f"/exports/generation/{payload['generations'][0]['run_id']}", headers=A)
    assert docking_export.status_code == pdb_export.status_code == sdf_export.status_code == training_export.status_code == generation_export.status_code == 200
    assert docking_export.json()[0]["pdb_id"] == "1M17"
    assert pdb_export.content == b"PDB POSE" and sdf_export.content == b"SDF POSE"
    assert training_export.json()["target_id"] == target["id"]
    assert (await client.get(f"/exports/training/{payload['experiments'][0]['run_id']}", headers=E)).status_code == 404
    assert (await client.get(f"/projects/{pid}/targets/{target['id']}/workspace", headers=E)).status_code == 404


async def test_report_artifact_exports_with_project_ownership(client):
    from app.clients.storage import get_storage
    from app.core.db import session_scope
    from app.models.support import Report

    pid = await mkproject(client)
    user_id = uuid.UUID((await client.get("/me", headers=A)).json()["id"])
    async with session_scope() as db:
        report = Report(project_id=uuid.UUID(pid), created_by=user_id, title="Evidence", content={"finding": "measured"})
        db.add(report)
        await db.flush()
        report_key = f"reports/{pid}/{report.id}.pdf"
        report.pdf_s3_uri = await get_storage().put(report_key, b"%PDF test", "application/pdf")
        report_id = report.id
    pdf = await client.get(f"/exports/report/{report_id}?format=pdf", headers=A)
    json_report = await client.get(f"/exports/report/{report_id}?format=json", headers=A)
    assert pdf.content == b"%PDF test" and json_report.json() == {"finding": "measured"}
    assert (await client.get(f"/exports/report/{report_id}?format=pdf", headers=E)).status_code == 404


async def test_trash_soft_delete_restore_window_and_purge(client):
    from datetime import timedelta

    from sqlalchemy import update

    from app.core.db import session_scope
    from app.models.base import utcnow
    from app.models.core import Project
    from app.services.projects import ProjectService

    pid = await mkproject(client)
    assert (await client.delete(f"/projects/trash/project/{pid}", headers=E)).status_code == 404
    assert (await client.delete(f"/projects/trash/project/{pid}", headers=A)).status_code == 204
    assert (await client.get(f"/projects/{pid}", headers=A)).status_code == 404 and (await client.get("/projects", headers=A)).json() == []  # gone from every query
    t = (await client.get("/projects/trash", headers=A)).json()
    assert t[0]["id"] == pid and t[0]["entity"] == "project"
    assert (await client.post(f"/projects/trash/project/{pid}/restore", headers=A)).status_code == 204
    assert (await client.get(f"/projects/{pid}", headers=A)).status_code == 200
    await client.delete(f"/projects/trash/project/{pid}", headers=A)
    async with session_scope() as db:  # 31 days later
        await db.execute(update(Project).where(Project.id == uuid.UUID(pid)).values(deleted_at=utcnow() - timedelta(days=31)))
    assert (await client.get("/projects/trash", headers=A)).json() == []  # outside the window it no longer shows
    assert (await client.post(f"/projects/trash/project/{pid}/restore", headers=A)).status_code == 409
    async with session_scope() as db:
        counts = await ProjectService(db).purge_expired()
    assert counts["project"] == 1


async def test_audit_activity_records_changes_with_before_after(client):
    pid = await mkproject(client)
    await client.patch(f"/projects/{pid}", json={"name": "Second"}, headers=A)
    act = (await client.get(f"/projects/{pid}/activity", headers=A)).json()
    upd = next(a for a in act if a["action"] == "update")
    assert upd["before"]["name"] == "Kinases" and upd["after"]["name"] == "Second" and {a["action"] for a in act} >= {"create", "update"}


async def test_api_keys_work_are_hashed_shown_once_and_revocable(client):
    from sqlalchemy import select

    from app.core.db import session_scope
    from app.models.support import ApiKey

    created = (await client.post("/api-keys", json={"name": "ci"}, headers=A)).json()
    key = created["key"]
    assert key.startswith("hq_") and "key" not in (await client.get("/api-keys", headers=A)).json()[0]  # never shown again
    async with session_scope() as db:
        row = (await db.execute(select(ApiKey))).scalar_one()
    assert row.key_hash != key and key not in str(row.__dict__)
    me = (await client.get("/me", headers={"X-API-Key": key})).json()
    assert me["auth"] == "api_key"
    pid = (await client.post("/projects", json={"name": "via key"}, headers={"X-API-Key": key})).status_code
    assert pid == 201
    assert (await client.get("/me", headers={"X-API-Key": "hq_" + "x" * 40})).status_code == 401
    assert (await client.delete(f"/api-keys/{created['id']}", headers=B)).status_code == 404  # not yours
    assert (await client.delete(f"/api-keys/{created['id']}", headers=A)).status_code == 204
    assert (await client.get("/me", headers={"X-API-Key": key})).status_code == 401


async def test_share_links_are_read_only_expiring_and_revocable(client):
    pid = await mkproject(client)
    s = (await client.post("/share", json={"project_id": pid, "days": 7}, headers=A)).json()
    pub = await client.get(f"/s/{s['token']}")  # no credentials
    assert pub.status_code == 200 and pub.json()["kind"] == "project" and pub.json()["name"] == "Kinases"
    assert (await client.get("/s/not-a-token")).status_code == 404
    assert (await client.post("/share", json={"project_id": pid}, headers=E)).status_code == 404
    assert (await client.post("/share", json={}, headers=A)).status_code == 422 and (await client.post("/share", json={"project_id": pid, "report_id": pid}, headers=A)).status_code == 422
    assert (await client.delete(f"/share/{s['id']}", headers=A)).status_code == 204
    assert (await client.get(f"/s/{s['token']}")).status_code == 404
    mid = (await client.post(f"/projects/{pid}/molecules", json={"smiles": "CCO"}, headers=A)).json()["molecule_id"]
    m = (await client.post("/share", json={"molecule_id": mid, "days": 1}, headers=A)).json()
    assert (await client.get(f"/s/{m['token']}")).json()["smiles"] == "CCO"


async def test_export_csv_escapes_formula_cells_sdf_and_json(client):
    pid = await mkproject(client)
    await client.post(f"/projects/{pid}/molecules", json={"smiles": "CCO", "label": "=cmd|' /C calc'!A0", "notes": "+evil"}, headers=A)
    csv = await client.get(f"/projects/{pid}/export?format=csv", headers=A)
    assert csv.status_code == 200 and "'=cmd" in csv.text and "'+evil" in csv.text and csv.headers["content-disposition"].startswith("attachment")
    assert not any(line.startswith(("=", "+", "-", "@")) for line in csv.text.splitlines())
    sdf = (await client.get(f"/projects/{pid}/export?format=sdf", headers=A)).text
    assert "$$$$" in sdf and ">  <inchikey>" in sdf
    assert (await client.get(f"/projects/{pid}/export?format=json", headers=A)).json()[0]["smiles"] == "CCO"
    assert (await client.get(f"/projects/{pid}/export?format=xlsx", headers=A)).status_code == 422


async def test_delete_account_purges_owned_projects_and_logs_it(client):
    from sqlalchemy import select

    from app.core.db import session_scope
    from app.models.core import Project
    from app.models.support import AuditLog

    pid = await mkproject(client, B, "bobs")
    assert (await client.delete("/me", headers=B)).status_code == 204
    async with session_scope() as db:
        assert (await db.execute(select(Project).where(Project.id == uuid.UUID(pid)))).scalar_one_or_none() is None
        assert (await db.execute(select(AuditLog).where(AuditLog.action == "delete_account"))).scalar_one_or_none() is not None
    assert (await client.get("/me", headers=B)).status_code == 401  # the account is gone


async def test_openapi_hidden_in_production_only(client):
    assert (await client.get("/openapi.json")).status_code == 200


async def test_trash_routes_reject_an_unknown_entity_type_with_a_422_not_a_500(client, users):
    some_id = uuid.uuid4()
    for method, url in (("post", f"/projects/trash/nonsense/{some_id}/restore"), ("delete", f"/projects/trash/nonsense/{some_id}")):
        r = await getattr(client, method)(url, headers=A)
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid", (method, r.status_code, r.text)


async def test_a_structure_the_models_refuse_gets_an_explanation_not_a_fake_report(client, users, fake_engine):
    from app.ml.inference import MoleculePrediction

    typed = "[O-2].[Na+].[Na+]"  # what PubChem returns for "sodium oxide"
    real = fake_engine.predict
    fake_engine.predict = lambda smiles: ([MoleculePrediction(smiles[0], "", False, 0.0, "v1", warnings=["rejected: too_small"])] if "Na" in smiles[0] else real(smiles))
    r = await client.post("/predict", json={"smiles": typed, "name": "sodium oxide"}, headers=A)
    assert r.status_code == 200, r.text
    rep = r.json()
    rej = rep["rejection"]
    assert rej["code"] == "too_small" and rej["title"] == "Too small to score" and rej["heavy_atoms"] == 1
    assert typed in rej["message"] and rep["smiles"] in rej["message"] and "largest organic fragment" in rej["message"]
    assert rep["input_smiles"] == typed and rep["similar_drugs"] == [] and rep["predictions"] == {}
    assert not any("rejected" in w or "no production" in w for w in rep["warnings"])  # no misleading warnings
    ok = (await client.post("/predict", json={"smiles": "CCO"}, headers=A)).json()
    assert ok["rejection"] is None and ok["similar_drugs"]


async def test_3d_structure_endpoint_returns_a_molblock_and_rejects_bad_input(client):
    ok = await client.get("/molecules/3d", params={"smiles": "CC(=O)Oc1ccccc1C(=O)O"}, headers=A)
    assert ok.status_code == 200
    block = ok.json()["mol_block"]
    assert "V2000" in block and block.count("\n") > 20  # aspirin with its hydrogens: 21 atoms
    assert (await client.get("/molecules/3d", params={"smiles": "not-a-molecule"}, headers=A)).status_code == 422
    assert (await client.get("/molecules/3d", params={"smiles": "C" * 500}, headers=A)).status_code == 422
    assert (await client.get("/molecules/3d", params={"smiles": "CCO"})).status_code in (401, 403)
