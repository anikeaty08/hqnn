import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
em,u,a=mkuser("al"); em2,u2,b=mkuser("bo")
pid=a.post("/projects",json={"name":"A"}).json()["id"]
print(a.post(f"/projects/{pid}/members",json={"email":em2,"role":"viewer"}).text)
print(a.get(f"/projects/{pid}/members").text)
print(b.post(f"/projects/{pid}/accept").status_code)
r=b.post(f"/projects/{pid}/comments",json={"entity_type":"project","entity_id":pid,"body":"v"}); print(r.status_code,r.text)
print(a.get(f"/projects/{pid}/comments").text[:300])
print(a.get(f"/projects/{pid}/activity").text[:300])
