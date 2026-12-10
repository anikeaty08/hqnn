from tests.conftest import auth

ALICE, BOB, EVE = auth("alice"), auth("bob"), auth("eve")
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"


async def project(client, headers=ALICE, name="P") -> str:
    r = await client.post("/projects", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def add(client, pid, smiles=ASPIRIN, headers=ALICE, **extra) -> str:
    r = await client.post(f"/projects/{pid}/molecules", json={"smiles": smiles, **extra}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["molecule_id"]


async def cards(client, pid, headers=ALICE) -> list[dict]:
    board = (await client.get(f"/projects/{pid}/board", headers=headers)).json()
    return [c for column in board["columns"].values() for c in column]
