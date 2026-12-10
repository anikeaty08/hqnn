import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
em,u,a=mkuser("dock3")
pid=a.post("/projects",json={"name":"D3"}).json()["id"]
asp=a.post(f"/projects/{pid}/molecules",json={"smiles":"CC(C)Cc1ccc(cc1)C(C)C(=O)O"}).json()["molecule_id"]
for pdb in ("1HSG","3ERT"):
    r=a.post("/docking",json={"project_id":pid,"molecule_ids":[asp],"pdb_id":pdb,"exhaustiveness":2}); d=r.json()
    j=wait_job(a,d["job_id"],500); res=a.get(f"/docking/{d['run_id']}").json()
    rec(f"docking {pdb} succeeds", j["status"]=="succeeded", (j["status"],j.get("error"),str(res)[:500]))
    if j["status"]=="succeeded":
        for fmt in ("sdf","pdb","csv","json"):
            r=a.get(f"/exports/docking/{d['run_id']}",params={"format":fmt}); rec(f"export docking {pdb} {fmt}", r.status_code==200 and len(r.content)>50, (r.status_code,len(r.content),r.content[:60]))