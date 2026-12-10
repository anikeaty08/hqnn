import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
em,r=signup("probe"); print(r.status_code, r.text[:600])
j=r.json(); c=C(j.get("token") or j.get("access_token"))
print(c.get("/me").text)
p=c.post("/projects",json={"name":"P1","description":"d"}); print(p.status_code,p.text[:500])
pid=p.json()["id"]
print(c.get("/constraints/presets").text[:1500])
x=c.post("/predict",json={"smiles":"CC(=O)Oc1ccccc1C(=O)O","project_id":pid}); print(x.status_code,x.text[:2500])
print(c.get("/usage").text[:500]); print(c.get("/playbooks").text[:800])
