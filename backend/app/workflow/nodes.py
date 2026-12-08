"""One function per step. Each reads and writes the run's state dict and talks to the platform only through `ops`."""

from __future__ import annotations

from app.workflow.steps import DOCK_SIZE, KEEP_SIZE, MIN_LEAD_MW, ROUTE_SIZE, SHORTLIST_SIZE, canon, has_acid, wants_brain


class Skip(Exception):
    """The step has nothing to work on (or a source failed twice): it is marked skipped with this note, and the run goes on."""


async def goal(ops, s: dict, save) -> None:
    text = (s["params"].get("goal") or "").strip()
    if await ops.project_goal():
        s["steps"]["goal"]["note"] = "the project already has a goal"
        return
    if not text:
        raise Skip("no goal was given")
    await ops.set_goal(text)


async def add(ops, s: dict, save) -> None:
    p, d = s["params"], s["data"]
    seed = p.get("seed_smiles")
    if not seed and p.get("seed_name"):
        try:
            seed = await ops.smiles_of(p["seed_name"])
        except Exception as exc:  # noqa: BLE001 - a failed lookup is not the end: generate without a seed
            seed = None
            s["steps"]["add"]["note"] = f"could not look up {p['seed_name']} ({str(exc)[:80]}); generated without a seed"
    d["seed_smiles"] = seed
    if seed and p.get("seed_name") and "generate_job" not in d:
        try:
            await ops.add_seed(seed, p["seed_name"])
        except Exception:  # noqa: BLE001 - only the name is lost
            pass
    if "generate_job" not in d:
        d["generate_job"] = await ops.generate(seed, p.get("constraints"), int(p.get("count") or 100))
        await save()  # a run taken over later waits for this job instead of starting another
    res = await ops.wait(d["generate_job"])
    if res["status"] != "succeeded":
        raise Skip(f"generation {res['status']}: {res.get('error') or 'no reason given'}")
    r = res["result"]
    d["generated"] = {"made": r.get("n_candidates"), "passed": r.get("n_passed")}
    earlier = s["steps"]["add"].get("note")
    s["steps"]["add"]["note"] = (earlier + "; " if earlier else "") + f"{r.get('n_passed')} passed the constraints out of {r.get('n_candidates')} made"


async def check(ops, s: dict, save) -> None:
    rows = await ops.screen_new(s["params"].get("constraints"))
    if not rows:
        raise Skip("no new molecules to check")
    s["data"]["screened"] = [{"smiles": canon(r["smiles"]), "passed": r["passed"], "score": r["score"], "values": r.get("values", {})} for r in rows]
    s["steps"]["check"]["note"] = f"{sum(1 for r in rows if r['passed'])} of {len(rows)} passed"


async def shortlist(ops, s: dict, save) -> None:
    rows = [r for r in s["data"].get("screened", []) if r["passed"]]
    if not rows:
        raise Skip("no molecule passed the check")
    lead_like = [r for r in rows if (r.get("values") or {}).get("mol_weight", 999) >= MIN_LEAD_MW]  # fragments score well but are not leads
    pool = lead_like if len(lead_like) >= SHORTLIST_SIZE else rows
    if wants_brain(s["params"]):  # a charged acid scores well on the rules but does not reach the brain: leave them out when there are others
        pool = [r for r in pool if not has_acid(r["smiles"])] or pool
    best = sorted(pool, key=lambda r: (-(r["score"] if r["score"] is not None else -1), -((r.get("values") or {}).get("qed_exact") or 0)))[:SHORTLIST_SIZE]
    await ops.mark([r["smiles"] for r in best], "shortlisted")
    s["data"]["shortlist"] = best
    s["steps"]["shortlist"]["note"] = f"kept the best {len(best)} by score"


async def dock(ops, s: dict, save) -> None:
    d = s["data"]
    if not d.get("shortlist"):
        raise Skip("nothing was shortlisted")
    pdb = s["params"].get("pdb_id")
    if not pdb and s["params"].get("target"):
        pdb = await ops.find_structure(s["params"]["target"])
    if not pdb:
        raise Skip("no protein structure was given and none could be found")
    d["pdb_id"] = pdb
    if "dock_job" not in d:
        d["dock_job"] = await ops.dock(pdb, DOCK_SIZE)
        await save()
    res = await ops.wait(d["dock_job"])
    if res["status"] != "succeeded":
        raise Skip(f"docking {res['status']}: {res.get('error') or 'no reason given'}")
    d["docked"] = [{**r, "smiles": canon(r["smiles"])} for r in (await ops.dock_scores(d["dock_job"]))[:DOCK_SIZE]]
    s["steps"]["dock"]["note"] = f"{len(d['docked'])} docked into {pdb}"


async def make(ops, s: dict, save) -> None:
    d = s["data"]
    pool = [r["smiles"] for r in d.get("docked") or d.get("shortlist") or []][:ROUTE_SIZE]
    if not pool:
        raise Skip("no molecule to plan a route for")
    d.setdefault("routes", {})
    for smi in pool:
        if smi not in d["routes"]:
            d["routes"][smi] = {"job": await ops.route(smi)}
            await save()
    for smi in pool:
        res = await ops.wait(d["routes"][smi]["job"])
        r = res["result"]
        d["routes"][smi].update({"status": res["status"], "solved": bool(r.get("solved")), "n_routes": r.get("n_routes")})
    s["steps"]["make"]["note"] = f"{sum(1 for v in d['routes'].values() if v.get('solved'))} of {len(pool)} have a route"


async def decide(ops, s: dict, save) -> None:
    d = s["data"]
    ranked = [r["smiles"] for r in d.get("docked") or []] or [r["smiles"] for r in d.get("shortlist") or []]
    keep = ranked[:KEEP_SIZE]
    if not keep:
        raise Skip("no molecule to decide on")
    for smi in keep:
        why = []
        dock_score = next((r["score"] for r in d.get("docked", []) if r["smiles"] == smi), None)
        if dock_score is not None:
            why.append(f"docking score {dock_score:.1f}")
        route = d.get("routes", {}).get(smi)
        if route is not None:
            why.append("a synthesis route was found" if route.get("solved") else "no synthesis route was found yet")
        await ops.decide(smi, "keep", "Kept by the workflow: passed the check, shortlisted" + (", " + ", ".join(why) if why else ""))
    d["kept"] = keep
    s["steps"]["decide"]["note"] = f"kept the top {len(keep)}"


NODES = {"goal": goal, "add": add, "check": check, "shortlist": shortlist, "dock": dock, "make": make, "decide": decide}
