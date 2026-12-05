import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-500:])
em,u,a=mkuser("dock"); em2,u2,b=mkuser("dock2")
pid=a.post("/projects",json={"name":"D"}).json()["id"]
erl=a.post(f"/projects/{pid}/molecules",json={"smiles":"COCCOc1cc2ncnc(Nc3cccc(c3)C#C)c2cc1OCCOC","name":"erlotinib"}).json()["molecule_id"]
asp=a.post(f"/projects/{pid}/molecules",json={"smiles":"CC(=O)Oc1ccccc1C(=O)O"}).json()["molecule_id"]
tg=a.post(f"/projects/{pid}/targets",json={"name":"EGFR","pdb_ids":["1M17"]}).json()["id"]
def t():
    r=a.post("/docking",json={"project_id":pid,"molecule_ids":[erl,asp],"pdb_id":"1M17","exhaustiveness":4}); rec("docking start", r.status_code==202, r.text[:200]); d=r.json()
    t0=time.time(); j=wait_job(a,d["job_id"],400); rec("docking finishes", j["status"]=="succeeded", {k:j[k] for k in("status","error","result")}); print("   dock time",time.time()-t0)
    res=a.get(f"/docking/{d['run_id']}"); rec("docking result", res.status_code==200, res.text[:700]); ctx=res.json()
    sc=[x.get("score") or x.get("affinity") or x.get("best_score") for x in (ctx.get("results") or ctx.get("poses") or ctx.get("ligands") or [])]
    print("   scores",sc)
    rec("other user cannot read docking", b.get(f"/docking/{d['run_id']}").status_code in (403,404))
    for fmt in ("json","csv","sdf","pdf"):
        r=a.get(f"/exports/docking/{d['run_id']}",params={"format":fmt}); rec(f"export docking {fmt}", r.status_code==200, (r.status_code,r.headers.get("content-type"),len(r.content),r.text[:100] if r.status_code>=300 else r.content[:20]))
    r=b.get(f"/exports/docking/{d['run_id']}",params={"format":"csv"}); rec("export docking by outsider denied", r.status_code in (403,404), r.status_code)
    # render
    r=a.post("/render",json={"project_id":pid,"molecule_id":erl,"docking_run_id":d["run_id"],"turntable":False,"resolution":256,"samples":8}); rec("render start", r.status_code==202, r.text[:200])
    if r.status_code==202:
        rj=r.json(); j=wait_job(a,rj["job_id"],400); rec("render finishes (blender)", j["status"]=="succeeded", {k:j[k] for k in("status","error","result")})
        rr=a.get(f"/render/{rj['render_id']}"); rec("render result has url", rr.status_code==200, rr.text[:400])
        try:
            urls=[v for v in rr.json().values() if isinstance(v,str) and v.startswith(("http","/local-files"))]
            for url in urls:
                f=httpx.get(url if url.startswith("http") else B+url); rec(f"render file fetch {url[:50]}", f.status_code==200 and len(f.content)>1000, (f.status_code,len(f.content),f.content[:8]))
        except Exception as e: print("   render fetch",e)
        r2=a.get(f"/exports/render/{rj['render_id']}",params={"format":"png"}); print("   export render",r2.status_code,r2.headers.get("content-type"),len(r2.content))
    # validations
    for name,body in {"no pdb or target":{}, "bad pdb":{"pdb_id":"ZZZZ"}, "malformed pdb":{"pdb_id":"../x"}, "unknown target":{"target_id":str(uuid.uuid4())}, "exh 99":{"pdb_id":"1M17","exhaustiveness":99}, "bad box":{"pdb_id":"1M17","box":{"x":"a"}}, "huge box":{"pdb_id":"1M17","box":{"center":[0,0,0],"size":[1e9,1e9,1e9]}}}.items():
        r=a.post("/docking",json={"project_id":pid,"molecule_ids":[asp],**body}); print("   dock-validate",name,r.status_code,r.text[:160]); rec(f"docking validation: {name} 4xx", r.status_code in (400,404,422), r.status_code)
    r=a.post("/docking",json={"project_id":pid,"molecule_ids":[],"pdb_id":"1M17"}); rec("docking no molecules 422", r.status_code==422)
    r=a.post("/docking",json={"project_id":pid,"molecule_ids":[str(uuid.uuid4())],"pdb_id":"1M17"}); rec("docking unknown molecule 404", r.status_code in (404,422), (r.status_code,r.text[:100]))
    r=b.post("/docking",json={"project_id":pid,"molecule_ids":[asp],"pdb_id":"1M17"}); rec("docking outsider denied", r.status_code in (403,404), r.status_code)
    r=a.post("/docking",json={"project_id":pid,"molecule_ids":[asp],"target_id":tg}); rec("docking via target", r.status_code==202, r.text[:150])
    r=a.post("/render",json={"project_id":pid,"molecule_id":asp,"resolution":100}); rec("render res<256 422", r.status_code==422)
    r=a.post("/render",json={"project_id":pid,"molecule_id":asp,"docking_run_id":str(uuid.uuid4())}); rec("render unknown docking run 404", r.status_code==404, r.status_code)
    r=a.post("/render",json={"project_id":pid,"molecule_id":str(uuid.uuid4())}); rec("render unknown molecule 404", r.status_code in(404,422), (r.status_code,r.text[:100]))
T("docking",t)
