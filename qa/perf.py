"""Times the main features end to end against a running stack: python qa/perf.py http://localhost:8000"""
import sys, time, uuid, httpx, json
B = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
c = httpx.Client(base_url=B, timeout=300)
em = f"perf-{uuid.uuid4().hex[:6]}@example.com"
r = c.post("/auth/signup", json={"email": em, "password": "Perf-pw-123456!", "name": "Perf"}).json()
H = {"authorization": "Bearer " + (r.get("access_token") or r.get("token"))}
pid = c.post("/projects", headers=H, json={"name": "perf"}).json()["id"]
cs = next(x["id"] for x in c.get("/constraints/presets", headers=H).json() if x["name"] == "Oral drug")
def t(label, fn):  # times fn
    t0 = time.time(); out = fn(); dt = time.time() - t0
    print(f"{label:46s} {dt:7.2f}s", flush=True); return out
def job(jid, limit=600):
    t0 = time.time()
    while time.time() - t0 < limit:
        j = c.get(f"/jobs/{jid}", headers=H).json()
        if j["status"] in ("succeeded", "failed", "cancelled"): return j
        time.sleep(1)
for smi in ["CC(=O)Oc1ccccc1C(=O)O", "CC(C)Cc1ccc(cc1)C(C)C(=O)O", "CC(=O)Oc1ccccc1C(=O)O"]:
    for m in ("classical", "quantum"):
        t(f"predict {m} ({smi[:12]}...)", lambda: c.post("/predict", headers=H, json={"smiles": smi, "project_id": pid, "model": m}))
g = t("generation 20: queue", lambda: c.post("/generation", headers=H, json={"project_id": pid, "constraint_set_id": cs, "mode": "seed", "seed_smiles": "CC(=O)Oc1ccccc1C(=O)O", "count": 20}).json())
t("generation 20: until done", lambda: job(g["job_id"]))
g = t("generation 100: queue", lambda: c.post("/generation", headers=H, json={"project_id": pid, "constraint_set_id": cs, "mode": "seed", "seed_smiles": "CC(=O)Oc1ccccc1C(=O)O", "count": 100}).json())
t("generation 100: until done", lambda: job(g["job_id"]))

import io, random
# screening: a 1000-molecule library
random.seed(3)
base = ["CC(=O)Oc1ccccc1C(=O)O", "CC(C)Cc1ccc(cc1)C(C)C(=O)O", "Cn1cnc2c1c(=O)n(C)c(=O)n2C", "CC(=O)Nc1ccc(O)cc1", "c1ccc2c(c1)cc[nH]2", "CCN(CC)CC", "OC(=O)c1ccccc1", "CCOC(=O)c1ccccc1", "Nc1ccc(cc1)S(N)(=O)=O", "CC(C)NCC(O)c1ccc(O)c(O)c1"]
rows = ["smiles,name"] + [f"{random.choice(base)}{random.choice(['', 'C', 'CC', 'O', 'N', 'F', 'Cl'])},m{i}" for i in range(1000)]
NL = chr(10)
csv = NL.join(rows) + NL
up = c.post("/uploads", headers=H, json={"project_id": pid, "filename": "lib.csv", "size_bytes": len(csv)}).json()
post = up["post"]; url = post["url"] if post["url"].startswith("http") else B + post["url"]
t(" screening 1000: upload", lambda: httpx.post(url, data=post.get("fields", {}), files={"file": ("lib.csv", io.BytesIO(csv.encode()), "text/csv")}))
comp = t(" screening 1000: validate (queue)", lambda: c.post(f"/uploads/{up['upload_id']}/complete", headers=H, json={}).json())
print("   validation job:", comp.get("validation_job_id"), "status:", comp.get("status"), flush=True)
if comp.get("validation_job_id"): t(" screening 1000: validate (done)", lambda: job(comp["validation_job_id"]))
conf = c.post(f"/uploads/{up['upload_id']}/confirm", headers=H, json={"constraint_set_id": cs, "include_warnings": True}).json()
t(" screening 1000: screen (done)", lambda: job(conf["job_id"]))
# docking
m = c.post(f"/projects/{pid}/molecules", headers=H, json={"smiles": "CC(=O)Oc1ccccc1C(=O)O", "name": "Aspirin"}).json()
d = c.post("/docking", headers=H, json={"project_id": pid, "molecule_ids": [m["molecule_id"]], "pdb_id": "1HSG", "exhaustiveness": 8}).json()
t(" docking 1 molecule, exhaustiveness 8 (done)", lambda: job(d["job_id"]))
d = c.post("/docking", headers=H, json={"project_id": pid, "molecule_ids": [m["molecule_id"]], "pdb_id": "1HSG", "exhaustiveness": 8}).json()
t(" docking again, same protein (done)", lambda: job(d["job_id"]))
# quantum training
body = {"project_id": pid, "property_key": "caco2", "feature_map": "angle", "qubits": 4, "layers": 1, "entanglement": "ring", "backend": "simulator", "epochs": 5, "seed": 1}
q = c.post("/quantum/runs", headers=H, json=body).json()
t(" quantum training 4q/1 layer/5 epochs (done)", lambda: job(q["job_id"]))
body.update({"qubits": 8, "layers": 2, "epochs": 20})
q = c.post("/quantum/runs", headers=H, json=body).json()
t(" quantum training 8q/2 layers/20 epochs (done)", lambda: job(q["job_id"]))
