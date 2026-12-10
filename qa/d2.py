import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
from concurrent.futures import ThreadPoolExecutor
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-400:])
em,u,a=mkuser("jobs"); em2,u2,b=mkuser("jobs2")
pid=a.post("/projects",json={"name":"J"}).json()["id"]
SM=["CCO","CC(=O)Oc1ccccc1C(=O)O","CN1C=NC2=C1C(=O)N(C(=O)N2C)C","c1ccccc1","CC(C)Cc1ccc(cc1)C(C)C(=O)O","OC(=O)c1ccccc1O","CCN(CC)CC","C1CCCCC1"]
mids=[a.post(f"/projects/{pid}/molecules",json={"smiles":s}).json()["molecule_id"] for s in SM]
def t():
    for kind in ("batch_screen","generation","docking","quantum_train","retrosynthesis","render","validation","bogus","","a"*500):
        r=a.get("/jobs/estimate",params={"kind":kind,"n_molecules":100}); print("   estimate",kind[:15],r.status_code,r.text[:140])
    r=a.get("/jobs/estimate",params={"kind":"bogus"}); rec("estimate unknown kind -> 4xx (not a made-up price)", r.status_code in (400,404,422), (r.status_code,r.text[:100]))
    r=a.get("/jobs/estimate",params={"kind":"batch_screen","n_molecules":-5}); rec("estimate negative n_molecules rejected/clamped >=0", r.status_code==422 or r.json().get("est_cents",0)>=0, r.text[:100])
    r=a.get("/jobs/estimate",params={"kind":"batch_screen","n_molecules":10**15}); rec("estimate huge n not 500", r.status_code<500, (r.status_code,r.text[:100]))
    r=a.get("/jobs/estimate",params={"kind":"generation","count":10**9,"rounds":10**6}); rec("estimate huge count not 500", r.status_code<500, (r.status_code,r.text[:100]))
    r=a.get("/jobs/estimate"); rec("estimate no kind 422", r.status_code==422)
    r=a.get("/jobs",params={"limit":1000}); rec("jobs limit>200 -> 422", r.status_code==422, r.status_code)
    r=a.get("/jobs",params={"status":"bogus"}); rec("jobs bad status filter ok", r.status_code in (200,422), r.status_code)
    r=a.get("/jobs",params={"project_id":"not-a-uuid"}); rec("jobs bad uuid 422", r.status_code==422, r.status_code)
    r=a.get(f"/jobs/{uuid.uuid4()}"); rec("job unknown 404", r.status_code==404, r.status_code)
T("estimate",t)
def t():
    # a long-ish generation job to cancel
    cs=a.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"mol_weight","kind":"hard","operator":"lt","value_max":500}]}).json()["id"]
    g=a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_molecule_id":mids[1],"count":200,"rounds":3,"keep":10}); print("   gen",g.status_code,g.text[:300])
    if g.status_code>=300: return
    gj=g.json(); jid=gj.get("job_id") or gj.get("id")
    r=a.post(f"/jobs/{jid}/cancel"); rec("cancel job", r.status_code==200, (r.status_code,r.text[:200]))
    time.sleep(3); j=a.get(f"/jobs/{jid}").json(); rec("job ends cancelled", j["status"] in ("cancelled","canceled"), j["status"])
    r=a.post(f"/jobs/{jid}/cancel"); rec("cancel already cancelled not 500", r.status_code<500, (r.status_code,r.text[:100]))
    r=b.post(f"/jobs/{jid}/cancel"); rec("other user cannot cancel", r.status_code in (403,404), r.status_code)
    r=b.get(f"/jobs/{jid}"); rec("other user cannot read job", r.status_code in (403,404), r.status_code)
    r=b.post(f"/jobs/{jid}/retry"); rec("other user cannot retry", r.status_code in (403,404), r.status_code)
    r=a.post(f"/jobs/{jid}/retry"); rec("retry cancelled job", r.status_code in (202,409), (r.status_code,r.text[:200]))
    jj=wait_job(a,jid,200); print("   after retry",jj["status"],jj.get("error"))
    r=a.post(f"/jobs/{jid}/retry"); rec("retry non-failed job not 500", r.status_code<500, (r.status_code,r.text[:150]))
    # idempotency: generation idempotency_key concurrent
    key="k-"+uuid.uuid4().hex
    def go(i): return a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_molecule_id":mids[1],"count":20,"rounds":1,"keep":5,"idempotency_key":key})
    with ThreadPoolExecutor(6) as ex: rs=list(ex.map(go,range(6)))
    codes=[x.status_code for x in rs]; ids={ (x.json().get("job_id") or x.json().get("run_id") or x.json().get("id")) for x in rs if x.status_code<300}
    rec("generation idempotency concurrent: all 2xx", all(c<300 for c in codes), codes); rec("generation idempotency concurrent: one run", len(ids)==1, list(ids))
    key2="k-"+uuid.uuid4().hex
    rs=[a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_molecule_id":mids[1],"count":20,"rounds":1,"keep":5,"idempotency_key":key2}) for _ in range(2)]
    rec("generation idempotency sequential", rs[0].json().get("run_id")==rs[1].json().get("run_id"), [x.text[:150] for x in rs])
    rb=b.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_molecule_id":mids[1],"count":20,"rounds":1,"keep":5,"idempotency_key":key2}); rec("other user's generation into my project rejected", rb.status_code in (403,404), rb.status_code)
    # per-user concurrency cap (4)
    rs=[a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_molecule_id":mids[i%8],"count":50,"rounds":2,"keep":5,"seed":i}) for i in range(8)]
    print("   cap statuses",[x.status_code for x in rs]); rec("per-user concurrent job cap enforced (4)", any(x.status_code in (429,409,402) for x in rs), [x.status_code for x in rs])
    print("   cap msg",[x.text[:150] for x in rs if x.status_code>=300][:1])
T("jobs",t)
def t():
    n=a.get("/notifications"); rec("notifications list", n.status_code==200, n.text[:300]); j=n.json()
    ids=[x["id"] for x in j["items"]][:2]
    r=a.post("/notifications/read",json=ids); rec("mark some read", r.status_code==204, (r.status_code,r.text[:100]))
    n2=a.get("/notifications").json(); rec("unread decreased", n2["unread"]<=j["unread"], (j["unread"],n2["unread"]))
    r=a.post("/notifications/read"); rec("mark all read", r.status_code==204, r.status_code)
    rec("unread zero", a.get("/notifications").json()["unread"]==0)
    r=b.post("/notifications/read",json=[x["id"] for x in j["items"]][:1] or [str(uuid.uuid4())]); rec("other user mark read not error", r.status_code in(204,404), r.status_code)
    r=a.post("/notifications/read",json=["x"]); rec("bad id 422", r.status_code==422, r.status_code)
    r=a.get("/notifications",params={"unread_only":"true"}); rec("unread_only", r.status_code==200)
    r=a.get("/me/notifications"); rec("me notif settings", r.status_code==200, r.text); r=a.put("/me/notifications",json={"email_alerts":False}); rec("update alerts", r.status_code==200, r.text)
T("notif",t)
def t():
    cs=a.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"mol_weight","kind":"hard","operator":"lt","value_max":200}]}).json()["id"]
    r=a.post(f"/projects/{pid}/screening/reapply",params={"constraint_set_id":cs}); rec("screening reapply", r.status_code==200, r.text[:300])
    r=a.post(f"/projects/{pid}/screening/reapply",params={"constraint_set_id":str(uuid.uuid4())}); rec("reapply unknown constraint 404", r.status_code==404, (r.status_code,r.text[:100]))
    r=b.post(f"/projects/{pid}/screening/reapply",params={"constraint_set_id":cs}); rec("outsider reapply denied", r.status_code in (403,404), r.status_code)
    r=a.post(f"/projects/{pid}/screening/reapply"); rec("reapply missing param 422", r.status_code==422)
    # exports
    p=a.post("/predict",json={"smiles":"CC(=O)Oc1ccccc1C(=O)O","project_id":pid}).json()
    for kind in ("prediction","predict","molecule","project","screening","generation","docking","report"):
        for fmt in ("json","csv","sdf","pdf"):
            rid={"project":pid,"molecule":p["molecule_id"],"prediction":p["run_id"],"predict":p["run_id"]}.get(kind,p["run_id"])
            r=a.get(f"/exports/{kind}/{rid}",params={"format":fmt}); print("   export",kind,fmt,r.status_code,r.headers.get("content-type"),len(r.content),r.text[:60].replace("\n"," ") if r.status_code>=300 else "")
    r=a.get(f"/projects/{pid}/export"); print("   project export",r.status_code,r.headers.get("content-type"),r.text[:200])
T("reapply/export",t)
