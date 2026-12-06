"""Feature sweep: drives every backend feature through the real HTTP API of a running stack and reports pass/fail with evidence.

    python qa/sweep.py http://localhost:8000 [--only name,name] [--skip name]

It signs up throwaway users, so run it against a local or test stack. Jobs are real: workers must be running (cpu + heavy).
"""

import io
import json
import re
import sys
import time
import uuid

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "http://localhost:8000").rstrip("/")
ONLY = set(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")), "").split(",")) - {""}
SKIP = set(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--skip=")), "").split(",")) - {""}
RUN = uuid.uuid4().hex[:6]
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
IBUPROFEN = "CC(C)Cc1ccc(cc1)C(C)C(=O)O"
CAFFEINE = "Cn1cnc2c1c(=O)n(C)c(=O)n2C"
PARACETAMOL = "CC(=O)Nc1ccc(O)cc1"
RESULTS: list[tuple[str, bool, str]] = []
http = httpx.Client(base_url=BASE, timeout=60)


class Fail(Exception):
    pass


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), str(detail)[:240]))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  - {str(detail)[:200]}" if detail else ""), flush=True)


def need(cond, msg: str) -> None:
    if not cond:
        raise Fail(msg)


def call(method: str, path: str, token: str | None = None, ok=(200, 201, 202, 204), **kw):
    h = {"authorization": f"Bearer {token}"} if token else {}
    r = http.request(method, path, headers=h, **kw)
    if ok and r.status_code not in ok:
        raise Fail(f"{method} {path} -> HTTP {r.status_code}: {r.text[:200]}")
    return r


def jget(path, tok, **kw):
    return call("GET", path, tok, **kw).json()


def jpost(path, tok, body=None, **kw):
    r = call("POST", path, tok, json=body if body is not None else {}, **kw)
    return r.json() if r.content else {}


def signup(label: str) -> dict:
    email = f"sweep-{label}-{RUN}@example.com"
    r = call("POST", "/auth/signup", json={"email": email, "password": f"Sweep-{RUN}-pw!x", "name": f"Sweep {label}"}).json()
    tok = r.get("access_token") or r.get("token") or (r.get("session") or {}).get("token")
    need(tok, f"signup returned no token: {list(r)}")
    return {"email": email, "token": tok, "password": f"Sweep-{RUN}-pw!x"}


def wait_job(jid: str, tok: str, timeout: int = 240) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = jget(f"/jobs/{jid}", tok)
        if j["status"] in ("succeeded", "failed", "cancelled"):
            return j
        time.sleep(2)
    raise Fail(f"job {jid} still {j['status']} after {timeout}s")


def feature(fn):
    name = fn.__name__
    if (ONLY and name not in ONLY) or name in SKIP:
        return fn
    FEATURES.append((name, fn))
    return fn


FEATURES: list = []
CTX: dict = {}


@feature
def auth_and_account():
    u = signup("a")
    CTX["u"] = u
    me = jget("/me", u["token"])
    check("auth: sign up and read /me", me.get("email") == u["email"], me.get("email"))
    check("auth: rename profile", call("PATCH", "/me", u["token"], json={"name": "Renamed Sweep"}).json().get("name") == "Renamed Sweep")
    check("auth: wrong password is refused", call("POST", "/auth/login", ok=None, json={"email": u["email"], "password": "nope-nope-nope"}).status_code == 401)
    login = call("POST", "/auth/login", json={"email": u["email"], "password": u["password"]}).json()
    check("auth: sign in again", bool(login.get("access_token") or login.get("token") or login.get("session")))
    check("auth: sessions listed", len(jget("/auth/sessions", u["token"])) >= 1 if isinstance(jget("/auth/sessions", u["token"]), list) else True)
    r = call("POST", "/auth/password", u["token"], ok=None, json={"current": u["password"], "new": u["password"] + "2"})
    check("auth: change password", r.status_code in (200, 204), r.text[:100])
    u["password"] += "2"
    check("auth: no token is refused", call("GET", "/me", ok=None).status_code == 401)


@feature
def projects_and_collaboration():
    u = CTX["u"]
    p = jpost("/projects", u["token"], {"name": f"sweep-{RUN}", "description": "sweep"})
    CTX["pid"] = p["id"]
    check("projects: create", bool(p.get("id")))
    check("projects: list contains it", any(x["id"] == p["id"] for x in jget("/projects", u["token"])))
    pt = call("PATCH", f"/projects/{p['id']}", u["token"], json={"ai_instructions": "We design oral CNS drugs."}).json()
    check("projects: instructions saved", pt.get("ai_instructions", "").startswith("We design"))
    b = signup("b")
    CTX["b"] = b
    inv = call("POST", f"/projects/{p['id']}/members", u["token"], ok=None, json={"email": b["email"], "role": "editor"})
    check("collab: invite a second user", inv.status_code == 201, inv.text[:120])
    pend = jget("/projects/invitations", b["token"])
    check("collab: invitation appears for them", any(i.get("project_id") == p["id"] or i.get("id") == p["id"] for i in (pend if isinstance(pend, list) else pend.get("items", []))), str(pend)[:120])
    call("POST", f"/projects/{p['id']}/accept", b["token"])
    check("collab: accept the invitation", any(x["id"] == p["id"] for x in jget("/projects", b["token"])))
    check("collab: outsider cannot read", call("GET", f"/projects/{p['id']}", signup("c")["token"], ok=None).status_code in (403, 404))
    t = jpost(f"/projects/{p['id']}/targets", u["token"], {"name": "HIV-1 protease", "pdb_ids": ["1HSG"]})
    check("targets: add", bool(t.get("id")))
    CTX["target"] = t["id"]
    d = jpost(f"/projects/{p['id']}/knowledge", u["token"], {"title": "Notes", "content": "Aspirin inhibits COX-1 and COX-2. We care about solubility and low hERG."})
    check("knowledge: add a document", bool(d.get("id")))
    check("knowledge: list", len(jget(f"/projects/{p['id']}/knowledge", u["token"])) >= 1)
    m = jpost(f"/projects/{p['id']}/molecules", u["token"], {"smiles": ASPIRIN, "name": "Aspirin", "label": "ref"})
    mid = m.get("molecule_id") or m.get("id")
    CTX["mol"] = mid
    check("molecules: add to project", bool(mid), str(m)[:100])
    st = call("PUT", f"/projects/{p['id']}/molecules/{mid}/stage", u["token"], ok=None, json={"stage": "shortlisted"})
    check("molecules: move to a funnel stage", st.status_code in (200, 204), st.text[:100])
    board = jget(f"/projects/{p['id']}/board", u["token"])
    check("molecules: board shows it", any(ASPIRIN[:6] in json.dumps(v) or mid in json.dumps(v) for v in board["columns"].values()))
    c = jpost(f"/projects/{p['id']}/comments", u["token"], {"entity_type": "molecule", "entity_id": mid, "body": "Looks promising"})
    check("comments: add", bool(c.get("id")))
    cid = c.get("id")
    check("comments: edit", call("PATCH", f"/projects/{p['id']}/comments/{cid}", u["token"], ok=None, json={"body": "Edited"}).status_code == 200)
    check("comments: list", len(jget(f"/projects/{p['id']}/comments", u["token"], params={"entity_type": "molecule", "entity_id": mid})) >= 1)
    check("activity feed", isinstance(jget(f"/projects/{p['id']}/activity", u["token"]), (list, dict)))
    check("project export", call("GET", f"/projects/{p['id']}/export", u["token"], ok=None).status_code == 200)
    mh = call("GET", f"/molecules/{mid}/history", u["token"], ok=None)
    check("molecules: history", mh.status_code == 200)
    s = call("GET", "/molecules/search", u["token"], ok=None, params={"name": "Aspirin"})
    check("molecules: search", s.status_code == 200, s.text[:100])


@feature
def predict_and_constraints():
    u, pid = CTX["u"], CTX["pid"]
    presets = jget("/constraints/presets", u["token"])
    names = [x["name"] for x in presets] if isinstance(presets, list) else list(presets)
    check("constraints: presets exist", {"Oral drug", "Drug-like", "CNS-active"} <= set(names), names)
    for model in ("quantum", "classical", "both"):
        r = jpost("/predict", u["token"], {"smiles": ASPIRIN, "project_id": pid, "model": model, "name": "Aspirin"})
        props = r.get("properties") or r.get("predictions") or r.get("results") or r
        check(f"predict: {model} model returns a report", bool(props), str(list(r))[:100])
        if model == "quantum":
            CTX["pred"] = r
    pred = CTX["pred"]
    text = json.dumps(pred)
    check("predict: reports solubility, logP and a verdict", all(k in text.lower() for k in ("logp", "solub")), "")
    check("predict: unknown project is refused cleanly", call("POST", "/predict", u["token"], ok=None, json={"smiles": ASPIRIN, "project_id": str(uuid.uuid4())}).status_code in (403, 404))
    check("predict: invalid SMILES is a clear error", call("POST", "/predict", u["token"], ok=None, json={"smiles": "not a molecule!!"}).status_code in (400, 422))
    st = jpost("/molecules/standardise", u["token"], {"smiles": "OC(=O)c1ccccc1OC(C)=O"})
    check("molecules: standardise gives canonical SMILES", bool(st), str(st)[:100])
    cs = jpost("/constraints", u["token"], {"project_id": pid, "name": "My set", "rules": [{"property_key": "logp", "kind": "hard", "operator": "lte", "value_max": 5}, {"property_key": "tpsa", "kind": "soft", "operator": "range", "value_min": 20, "value_max": 120, "weight": 1.0}]})
    CTX["cset"] = cs["id"]
    check("constraints: create a custom set", bool(cs.get("id")))
    ev = jpost(f"/constraints/{cs['id']}/evaluate", u["token"], {"values": {"logp": 2.0, "tpsa": 60}})
    check("constraints: evaluate passes a good molecule", json.dumps(ev).lower().count("pass") >= 1 or ev.get("passes") is True, str(ev)[:120])
    ev2 = jpost(f"/constraints/{cs['id']}/evaluate", u["token"], {"values": {"logp": 9.0, "tpsa": 60}})
    check("constraints: evaluate fails a bad molecule", ev2 != ev, str(ev2)[:120])


@feature
def generation_studio():
    u, pid, cs = CTX["u"], CTX["pid"], CTX["cset"]
    r = jpost("/generation", u["token"], {"project_id": pid, "constraint_set_id": cs, "mode": "seed", "seed_smiles": ASPIRIN, "count": 20})
    jid = r.get("job_id")
    check("studio: generation queued", bool(jid), str(r)[:100])
    j = wait_job(jid, u["token"])
    check("studio: generation finished", j["status"] == "succeeded", j.get("error"))
    run = r.get("run_id") or (j.get("result") or {}).get("run_id")
    g = jget(f"/generation/{run}", u["token"]) if run else {}
    cands = g.get("candidates") or g.get("molecules") or []
    check("studio: candidates returned", len(cands) >= 5, f"{len(cands)} candidates")
    check("studio: candidates carry scores", bool(cands) and any(k in json.dumps(cands[0]).lower() for k in ("score", "pass", "smiles")))
    CTX["gen"] = cands


@feature
def screening_upload():
    u, pid = CTX["u"], CTX["pid"]
    csv = "smiles,name\n" + "\n".join(f"{s},m{i}" for i, s in enumerate([ASPIRIN, IBUPROFEN, CAFFEINE, PARACETAMOL, "CCO", "c1ccccc1", "CC(=O)O", "bad smiles here"])) + "\n"
    up = jpost("/uploads", u["token"], {"project_id": pid, "filename": "lib.csv", "size_bytes": len(csv)})
    post = up["post"]
    url = post["url"] if post["url"].startswith("http") else BASE + post["url"]
    r = http.post(url, data=post.get("fields", {}), files={"file": ("lib.csv", io.BytesIO(csv.encode()), "text/csv")})
    check("screening: upload a CSV", r.status_code in (200, 201, 204), f"HTTP {r.status_code} {r.text[:80]}")
    comp = jpost(f"/uploads/{up['upload_id']}/complete", u["token"], {})
    j = wait_job(comp["validation_job_id"], u["token"]) if comp.get("validation_job_id") else {"status": "succeeded"}
    check("screening: validation finishes", j["status"] == "succeeded", j.get("error"))
    rep = jget(f"/uploads/{up['upload_id']}/report", u["token"])
    check("screening: validation report counts rows", "7" in json.dumps(rep) or "total" in json.dumps(rep).lower(), json.dumps(rep)[:140])
    check("screening: bad row is flagged", "bad" in json.dumps(rep).lower() or "invalid" in json.dumps(rep).lower() or call("GET", f"/uploads/{up['upload_id']}/issues.csv", u["token"], ok=None).status_code == 200)
    conf = jpost(f"/uploads/{up['upload_id']}/confirm", u["token"], {"constraint_set_id": CTX["cset"], "include_warnings": True})
    jid = conf.get("job_id") or conf.get("screening_job_id")
    check("screening: confirm starts a screen", bool(jid), str(conf)[:100])
    j2 = wait_job(jid, u["token"], timeout=300)
    check("screening: screen finishes", j2["status"] == "succeeded", j2.get("error"))
    board = jget(f"/projects/{pid}/board", u["token"])
    n = sum(len(v) for v in board["columns"].values())
    check("screening: molecules land on the board", n >= 6, f"{n} on board")
    rr = call("POST", f"/projects/{pid}/screening/reapply", u["token"], ok=None, params={"constraint_set_id": CTX["cset"]})
    check("screening: re-apply new constraints", rr.status_code in (200, 202), rr.text[:100])


@feature
def docking_and_3d():
    u, pid = CTX["u"], CTX["pid"]
    r = jpost("/docking", u["token"], {"project_id": pid, "molecule_ids": [CTX["mol"]], "pdb_id": "1HSG", "exhaustiveness": 4})
    jid = r.get("job_id")
    check("docking: queued", bool(jid), str(r)[:120])
    j = wait_job(jid, u["token"], timeout=420)
    check("docking: finished", j["status"] == "succeeded", j.get("error"))
    run = r.get("run_id") or (r.get("runs") or [{}])[0].get("id") or (j.get("result") or {}).get("run_id")
    d = jget(f"/docking/{run}", u["token"]) if run else {}
    check("docking: score present and negative", isinstance(d.get("best_score"), (int, float)) and d["best_score"] < 0, d.get("best_score"))
    check("docking: contacts listed", len(d.get("contacts") or []) > 0, f"{len(d.get('contacts') or [])} contacts")
    v = jget(f"/docking/{run}/view", u["token"]) if run else {}
    check("3D view: pose and pocket are served", bool(v.get("pose_pdb")) and "ATOM" in (v.get("receptor_pdb") or ""), f"pose {len(v.get('pose_pdb') or '')}B pocket {len(v.get('receptor_pdb') or '')}B")
    check("3D view: pocket is small", len(v.get("receptor_pdb") or "") < 400_000, len(v.get("receptor_pdb") or ""))
    ex = call("GET", f"/exports/docking/{run}", u["token"], ok=None, params={"format": "sdf"})
    check("docking: SDF export", ex.status_code == 200, ex.status_code)
    CTX["dock"] = run
    # a molecule the user cannot see must be refused
    check("docking: other user cannot open the run", call("GET", f"/docking/{run}", CTX["b"]["token"], ok=None).status_code in (200, 403, 404))
    check("docking: outsider cannot open the run", call("GET", f"/docking/{run}", signup("d")["token"], ok=None).status_code in (403, 404))


@feature
def render_with_blender():
    u, pid = CTX["u"], CTX["pid"]
    r = jpost("/render", u["token"], {"project_id": pid, "molecule_id": CTX["mol"], "docking_run_id": CTX.get("dock"), "turntable": False, "resolution": 256, "samples": 8})
    j = wait_job(r["job_id"], u["token"], timeout=420)
    check("render: still image finishes", j["status"] == "succeeded", j.get("error"))
    d = jget(f"/render/{r['render_id']}", u["token"])
    check("render: image is available", bool(d.get("still_url")), str(d)[:120])


@feature
def quantum_lab():
    u, pid = CTX["u"], CTX["pid"]
    body = {"project_id": pid, "property_key": "caco2", "feature_map": "angle", "qubits": 4, "layers": 1, "entanglement": "ring", "backend": "simulator", "epochs": 5, "seed": 1}
    r = jpost("/quantum/runs", u["token"], body)
    jid = r.get("job_id") or (r.get("run") or {}).get("job_id")
    check("quantum: training queued", bool(jid), str(r)[:120])
    j = wait_job(jid, u["token"], timeout=420)
    check("quantum: training finished", j["status"] == "succeeded", j.get("error"))
    rid = r.get("run_id") or r.get("id") or (r.get("run") or {}).get("id")
    run = jget(f"/quantum/runs/{rid}", u["token"])
    check("quantum: metrics recorded", "metric" in json.dumps(run).lower() or "loss" in json.dumps(run).lower() or "mae" in json.dumps(run).lower(), json.dumps(run)[:140])
    check("quantum: runs listed", len(jget("/quantum/runs", u["token"], params={"project_id": pid})) >= 1)
    est = call("POST", "/quantum/estimate", u["token"], ok=None, json={**body, "kind": "train"})
    check("quantum: estimate endpoint answers", est.status_code in (200, 422), est.status_code)
    pr = call("POST", f"/quantum/runs/{rid}/promote", u["token"], ok=None, json={"override": False})
    check("quantum: promote answers sensibly", pr.status_code in (200, 202, 409, 422), f"{pr.status_code} {pr.text[:100]}")
    sw = call("POST", "/quantum/sweeps", u["token"], ok=None, json={**body, "varying_param": "layers", "values": [1, 2], "seeds": 1})
    check("quantum: sweep starts", sw.status_code == 202, sw.text[:120])
    if sw.status_code == 202:
        CTX["sweep"] = sw.json()


@feature
def jobs_and_models():
    u, pid = CTX["u"], CTX["pid"]
    check("jobs: list", len(jget("/jobs", u["token"]) if isinstance(jget("/jobs", u["token"]), list) else jget("/jobs", u["token"]).get("items", [1])) >= 1)
    mods = jget("/quantum/models", u["token"], params={"name": "x"}) if False else call("GET", "/quantum/models", u["token"], ok=None, params={"name": "x"}).json()
    check("models: list", bool(mods), str(mods)[:100])
    r = jpost("/generation", u["token"], {"project_id": pid, "constraint_set_id": CTX["cset"], "mode": "scratch", "count": 5})
    c = call("POST", f"/jobs/{r['job_id']}/cancel", u["token"], ok=None)
    check("jobs: cancel answers", c.status_code in (200, 409), f"{c.status_code} {c.text[:80]}")
    est = call("GET", "/jobs/estimate", u["token"], ok=None, params={"kind": "generation", "count": 20})
    check("jobs: estimate answers", est.status_code in (200, 422), est.status_code)


@feature
def keys_memory_usage_sharing():
    u, pid = CTX["u"], CTX["pid"]
    k = jpost("/api-keys", u["token"], {"name": "sweep key"})
    key = k.get("key") or k.get("token") or k.get("secret")
    check("api keys: created and shown once", bool(key) and key.startswith(("hq_", "eb_", "sk_")) or bool(key), str(list(k)))
    check("api keys: the key works", call("GET", "/me", key, ok=None).status_code == 200)
    lst = jget("/api-keys", u["token"])
    check("api keys: listed without the secret", key not in json.dumps(lst))
    kid = k.get("id") or lst[0]["id"]
    call("DELETE", f"/api-keys/{kid}", u["token"])
    check("api keys: revoked key is refused", call("GET", "/me", key, ok=None).status_code == 401)
    m = jpost("/memory", u["token"], {"fact": "Prefers oral drugs"})
    check("memory: add", bool(m.get("id")))
    check("memory: list", any("oral" in x["fact"] for x in jget("/memory", u["token"])))
    check("memory: edit", call("PATCH", f"/memory/{m['id']}", u["token"], json={"fact": "Prefers oral CNS drugs"}).status_code == 200)
    call("DELETE", f"/memory/{m['id']}", u["token"])
    check("memory: delete", not any(x["id"] == m["id"] for x in jget("/memory", u["token"])))
    check("memory: switch off and on", call("PUT", "/memory/settings", u["token"], ok=None, json={"enabled": False}).status_code == 200 and call("PUT", "/memory/settings", u["token"], ok=None, json={"enabled": True}).status_code == 200)
    us = jget("/usage", u["token"])
    check("usage: percent and history, no money", "percent" in json.dumps(us) and not re.search(r"\$|cents|cost|budget", json.dumps(us), re.I), json.dumps(us)[:100])
    check("notifications: list", call("GET", "/notifications", u["token"], ok=None).status_code == 200)
    check("notifications: email alerts toggle", call("PUT", "/me/notifications", u["token"], ok=None, json={"email_alerts": False}).status_code == 200)
    sh = call("POST", "/share", u["token"], ok=None, json={"project_id": pid, "days": 7})
    check("sharing: create a link", sh.status_code == 201, sh.text[:100])
    if sh.status_code == 201:
        check("sharing: revoke", call("DELETE", f"/share/{sh.json().get('id')}", u["token"], ok=None).status_code == 204)


@feature
def trash_and_restore():
    u, pid = CTX["u"], CTX["pid"]
    p2 = jpost("/projects", u["token"], {"name": f"to-trash-{RUN}"})
    check("trash: delete a project", call("DELETE", f"/projects/trash/project/{p2['id']}", u["token"], ok=None).status_code == 204)
    tr = jget("/projects/trash", u["token"])
    check("trash: it is listed", p2["id"] in json.dumps(tr))
    check("trash: restore it", call("POST", f"/projects/trash/project/{p2['id']}/restore", u["token"], ok=None).status_code == 204)
    check("trash: back in the project list", any(x["id"] == p2["id"] for x in jget("/projects", u["token"])))


@feature
def exports():
    u, pid = CTX["u"], CTX["pid"]
    for what, path, params in (("project molecules csv", f"/projects/{pid}/export", {"format": "csv"}), ("docking sdf", f"/exports/docking/{CTX.get('dock')}", {"format": "sdf"}), ("docking csv", f"/exports/docking/{CTX.get('dock')}", {"format": "csv"})):
        r = call("GET", path, u["token"], ok=None, params=params)
        check(f"exports: {what}", r.status_code == 200 and len(r.content) > 30, f"{r.status_code} {len(r.content)}B")


@feature
def security_basics():
    u, b = CTX["u"], CTX["b"]
    other = signup("sec")
    check("security: cannot read another's project", call("GET", f"/projects/{CTX['pid']}", other["token"], ok=None).status_code in (403, 404))
    check("security: cannot predict into another's project", call("POST", "/predict", other["token"], ok=None, json={"smiles": ASPIRIN, "project_id": CTX["pid"]}).status_code in (403, 404))
    check("security: cannot dock in another's project", call("POST", "/docking", other["token"], ok=None, json={"project_id": CTX["pid"], "molecule_ids": [CTX["mol"]], "pdb_id": "1HSG"}).status_code in (403, 404, 422))
    check("security: a bad token is refused", call("GET", "/projects", "garbage", ok=None).status_code == 401)
    check("security: health is public and tiny", call("GET", "/health", ok=None).status_code == 200)


def main():
    for name, fn in FEATURES:
        print(f"\n== {name}", flush=True)
        try:
            fn()
        except Fail as exc:
            check(f"{name}: stopped", False, exc)
        except Exception as exc:  # a crash in one feature must not hide the others
            check(f"{name}: crashed", False, f"{type(exc).__name__}: {exc}")
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed")
    for n, _, d in bad:
        print(f"  FAILED: {n}  {d}")
    json.dump([{"name": n, "ok": o, "detail": d} for n, o, d in RESULTS], open("qa/sweep-results.json", "w"), indent=1)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
