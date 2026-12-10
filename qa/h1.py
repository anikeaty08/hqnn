import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-500:])
em,u,a=mkuser("quant"); em2,u2,b=mkuser("quant2")
pid=a.post("/projects",json={"name":"Q"}).json()["id"]
def t():
    r=a.get("/quantum/models"); rec("models list", r.status_code==200, r.text[:500])
    r=a.get("/quantum/models",params={"name":"hqnn-classical"}); rec("models classical", r.status_code==200, r.text[:200])
    r=a.get("/quantum/models",params={"name":"../../etc"}); rec("models bad name safe", r.status_code in (200,404,422), (r.status_code,r.text[:150]))
    r=a.post("/quantum/preview",json={}); rec("preview default", r.status_code==200, r.text[:300])
    for body in ({"feature_map":"zz"},{"qubits":0},{"qubits":13},{"layers":0},{"entanglement":"zz"},{"backend":"zz"},{"noise_p":2},{"backend":"real_hardware"}):
        r=a.post("/quantum/preview",json=body); rec(f"preview {body}", r.status_code in (200,400,422), (r.status_code,r.text[:120]))
    for fm in ("angle","amplitude","iqp","zz"):
        r=a.post("/quantum/preview",json={"feature_map":fm,"qubits":4,"layers":1}); print("   preview",fm,r.status_code,r.text[:80])
    r=a.post("/quantum/preview",json={"qubits":12,"layers":16}); rec("preview max circuit not 500", r.status_code<500, (r.status_code,len(r.text)))
    est=a.post("/quantum/estimate",json={"project_id":pid,"property_key":"tox21_nr_ar"}); rec("estimate", est.status_code==200, est.text[:300])
    r=a.post("/quantum/estimate",json={"project_id":pid,"property_key":"nonsense"}); rec("estimate bad property rejected", r.status_code in (400,404,422), (r.status_code,r.text[:100]))
    r=b.post("/quantum/estimate",json={"project_id":pid,"property_key":"tox21_nr_ar"}); rec("estimate outsider denied", r.status_code in (403,404), r.status_code)
    r=a.post("/quantum/runs",json={"project_id":pid,"property_key":"tox21_nr_ar","qubits":4,"layers":1,"epochs":2,"members":1,"train_fraction":0.1}); rec("run start", r.status_code==202, r.text[:250]); 
    if r.status_code==202:
        run=r.json(); t0=time.time(); j=wait_job(a,run["job_id"],600); rec("quantum run finishes", j["status"]=="succeeded", {k:j[k] for k in("status","error","result")}); print("   qrun time",time.time()-t0)
        g=a.get(f"/quantum/runs/{run['run_id']}"); rec("run detail", g.status_code==200, g.text[:600])
        l=a.get("/quantum/runs",params={"project_id":pid}); rec("run list", l.status_code==200 and any(x["id"]==run["run_id"] for x in l.json()), l.text[:200])
        rec("outsider cannot see run", b.get(f"/quantum/runs/{run['run_id']}").status_code in (403,404))
        rec("outsider cannot list runs", b.get("/quantum/runs",params={"project_id":pid}).status_code in (403,404))
        p=a.post(f"/quantum/runs/{run['run_id']}/promote",json={}); rec("promote (not better -> refuses w/ reason)", p.status_code in (200,409,422), (p.status_code,p.text[:500]))
        p2=b.post(f"/quantum/runs/{run['run_id']}/promote",json={"override":True}); rec("outsider cannot promote", p2.status_code in (403,404), p2.status_code)
        p3=a.post(f"/quantum/runs/{run['run_id']}/promote",json={"override":True}); print("   promote override",p3.status_code,p3.text[:300])
        for fmt in ("json","csv","pdf"):
            r=a.get(f"/exports/training/{run['run_id']}",params={"format":fmt}); print("   export training",fmt,r.status_code,r.headers.get("content-type"),len(r.content),r.text[:80] if r.status_code>=300 else "")
    r=a.post(f"/quantum/runs/{uuid.uuid4()}/approve"); rec("approve unknown 404", r.status_code==404, r.status_code)
    r=a.post("/quantum/runs",json={"project_id":pid,"property_key":"tox21_nr_ar","backend":"real_hardware","qubits":4}); rec("hardware without device_arn rejected", r.status_code in (400,422), (r.status_code,r.text[:150]))
    r=a.post("/quantum/runs",json={"project_id":pid,"property_key":"tox21_nr_ar","epochs":0}); rec("epochs 0 422", r.status_code==422)
    r=a.post("/quantum/runs",json={"project_id":pid,"property_key":"tox21_nr_ar","train_fraction":0}); rec("train_fraction 0 422", r.status_code==422)
    r=b.post("/quantum/runs",json={"project_id":pid,"property_key":"tox21_nr_ar"}); rec("outsider run denied", r.status_code in (403,404), r.status_code)
    # sweep
    r=a.post("/quantum/sweeps",json={"project_id":pid,"property_key":"tox21_nr_ar","qubits":4,"layers":1,"epochs":1,"train_fraction":0.1,"varying_param":"layers","values":[1,2],"seeds":1}); rec("sweep start", r.status_code==202, r.text[:300]); 
    if r.status_code==202:
        sw=r.json(); sid=sw.get("sweep_id") or sw.get("id"); print("   sweep",sw)
        time.sleep(5)
        g=a.get(f"/quantum/sweeps/{sid}"); rec("sweep results", g.status_code==200, g.text[:500])
        rec("outsider cannot see sweep", b.get(f"/quantum/sweeps/{sid}").status_code in (403,404))
        end=time.time()+400
        while time.time()<end:
            g=a.get(f"/quantum/sweeps/{sid}").json()
            if g.get("status") in ("succeeded","failed","done","complete","completed"): break
            time.sleep(4)
        print("   sweep final", str(g)[:500])
    r=a.post("/quantum/sweeps",json={"project_id":pid,"property_key":"tox21_nr_ar","varying_param":"bogus","values":[1]}); rec("sweep bad varying_param rejected", r.status_code in (400,422), (r.status_code,r.text[:100]))
    r=a.post("/quantum/sweeps",json={"project_id":pid,"property_key":"tox21_nr_ar","varying_param":"layers","values":list(range(21))}); rec("sweep >20 values 422", r.status_code==422)
    r=a.post("/quantum/sweeps",json={"project_id":pid,"property_key":"tox21_nr_ar","varying_param":"layers","values":["x"]}); rec("sweep non-numeric value rejected not 500", r.status_code in (400,422), (r.status_code,r.text[:150]))
    r=a.post("/quantum/sweeps",json={"project_id":pid,"property_key":"tox21_nr_ar","varying_param":"qubits","values":[999]}); rec("sweep out-of-range qubits rejected not 500", r.status_code in (400,422), (r.status_code,r.text[:150]))
T("quantum",t)
