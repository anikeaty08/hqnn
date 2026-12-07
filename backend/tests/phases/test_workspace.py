from tests.phases.helpers import ALICE, ASPIRIN, BOB, EVE, add, cards, project


async def test_one_accounts_molecule_name_never_shows_to_another(client, users):
    mine = await project(client, ALICE)
    theirs = await project(client, BOB)
    await add(client, mine, name="PRIVATE-NAME-OF-ALICE")
    await add(client, theirs, headers=BOB)
    assert [c["name"] for c in await cards(client, mine)] == ["PRIVATE-NAME-OF-ALICE"]
    assert [c["name"] for c in await cards(client, theirs, BOB)] == [None]


async def test_decisions_need_a_reason_to_drop_and_drive_the_path(client, users):
    pid = await project(client)
    mid = await add(client, pid)
    url = f"/projects/{pid}/molecules/{mid}/decision"
    assert (await client.put(url, json={"decision": "drop"}, headers=ALICE)).status_code == 422
    assert (await client.put(url, json={"decision": "drop", "reason": "hERG risk"}, headers=ALICE)).status_code == 200
    card = (await cards(client, pid))[0]
    assert card["decision"] == "drop" and card["decision_reason"] == "hERG risk" and card["decided_by"] == "alice"
    assert (await client.put(url, json={"decision": "keep"}, headers=EVE)).status_code == 404

    await client.patch(f"/projects/{pid}", json={"goal": "an oral painkiller"}, headers=ALICE)
    journey = (await client.get(f"/projects/{pid}/journey", headers=ALICE)).json()
    done = {s["id"] for s in journey["steps"] if s["done"]}
    assert {"goal", "add", "decide"} <= done and journey["next"] == "check"


async def test_a_saved_prediction_is_listed_reopened_and_shared_with_the_team_only(client, users, fake_engine):
    pid = await project(client)
    quick = (await client.post("/predict", json={"smiles": ASPIRIN}, headers=ALICE)).json()
    assert quick["verdict"]["headline"] and quick["sections"]
    assert (await client.get(f"/predict/runs/{quick['run_id']}", headers=EVE)).status_code == 404

    saved = await client.post(f"/predict/runs/{quick['run_id']}/save", json={"project_id": pid, "label": "aspirin"}, headers=ALICE)
    assert saved.status_code == 201, saved.text
    results = (await client.get(f"/projects/{pid}/results", headers=ALICE)).json()
    assert [(r["kind"], r["title"], r["mine"]) for r in results] == [("prediction", "aspirin", True)]

    again = (await client.get(f"/predict/runs/{saved.json()['run_id']}", headers=ALICE)).json()
    assert again["smiles"] == quick["smiles"]
    assert {k: v["value"] for k, v in again["predictions"].items()} == {k: v["value"] for k, v in quick["predictions"].items()}
    assert (await client.get(f"/projects/{pid}/results", headers=EVE)).status_code == 404


async def test_absorption_is_never_labelled_toxic(client, users, fake_engine):
    report = (await client.post("/predict", json={"smiles": ASPIRIN}, headers=ALICE)).json()
    labels = [p["label"] for p in report["predictions"].values() if p["label"]]
    assert labels and not any("toxic/active" in label for label in labels)


async def test_the_activity_log_reads_like_sentences(client, users):
    pid = await project(client)
    mid = await add(client, pid, name="aspirin")
    await client.put(f"/projects/{pid}/molecules/{mid}/decision", json={"decision": "drop", "reason": "irritating"}, headers=ALICE)
    log = (await client.get(f"/projects/{pid}/activity", headers=ALICE)).json()
    texts = [r["text"] for r in log]
    assert "dropped aspirin: irritating" in texts and "added a molecule" in texts and "created the project" in texts
    assert log[0]["by"] == "alice"
    assert (await client.get(f"/projects/{pid}/activity", headers=EVE)).status_code == 404
