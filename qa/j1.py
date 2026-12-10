import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
import websockets
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-500:])
em,u,a=mkuser("vic"); em2,u2,b=mkuser("atk")
pid=a.post("/projects",json={"name":"Victim"}).json()["id"]
def t():
    r=b.post("/predict",json={"smiles":"CCCCCCCCO","project_id":pid,"name":"attacker-planted"}); print("   atk predict into victim",r.status_code)
    bd=a.get(f"/projects/{pid}/board").json(); n=sum(len(v) for v in bd["columns"].values()); rec("attacker cannot plant molecule on victim board", n==0, n)
    act=a.get(f"/projects/{pid}/activity").text; print("   victim activity",act[:200])
    cs=a.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"mol_weight","kind":"hard","operator":"lt","value_max":123}]}).json()["id"]
    r=b.post("/predict",json={"smiles":"CCO","constraint_set_id":cs}); rec("attacker cannot read victim's constraint rules via predict", r.status_code in (403,404), (r.status_code, str(r.json().get("constraints"))[:200]))
    r=b.get("/constraints/presets",params={"project_id":pid}); rec("attacker cannot list victim project presets", r.status_code in (403,404), r.status_code)
T("idor",t)
def t():
    # memory via chat
    tok=a.h["Authorization"][7:]
    async def chat(text):
        async with websockets.connect("ws://localhost:8000/ws") as w:
            await w.send(json.dumps({"type":"auth","token":tok})); await w.recv()
            await w.send(json.dumps({"type":"chat.send","text":text}))
            while True:
                m=json.loads(await asyncio.wait_for(w.recv(),90))
                if m["type"] in("chat.done","chat.error"): return m
    m=asyncio.run(chat("Please remember that I always work with kinase inhibitors.")); print("   ",m["type"],str(m.get("text"))[:150])
    for i in range(6):
        time.sleep(3); mem=a.get("/memory").json()
        if mem: break
    rec("chat 'remember that...' stores a memory fact (within 18s)", len(mem)>0, mem)
    m=asyncio.run(chat("What do you remember about me?")); print("   recall:",str(m.get("text"))[:300])
T("memory",t)
def t():
    # ws stays open after API key revoke / logout: how long?
    k=a.post("/api-keys",json={"name":"w"}).json()
    async def go():
        async with websockets.connect("ws://localhost:8000/ws") as w:
            await w.send(json.dumps({"type":"auth","token":k["key"]})); m=json.loads(await w.recv()); assert m["type"]=="auth.ok"
            a.delete(f"/api-keys/{k['id']}"); t0=time.time()
            await w.send(json.dumps({"type":"job.subscribe","job_id":str(uuid.uuid4())})); m=json.loads(await asyncio.wait_for(w.recv(),5)); print("   revoked-key socket still answers:",m)
            try:
                while time.time()-t0<60: m=json.loads(await asyncio.wait_for(w.recv(),60))
            except websockets.ConnectionClosed as e: return time.time()-t0, e.rcvd.code if e.rcvd else None
            return None
    res=asyncio.run(go()); rec("revoked API key closes open socket within 30s", res is not None and res[0]<30, res); print("   revoke->close",res)
    em3,u3,c=mkuser("lo"); 
    async def go2():
        async with websockets.connect("ws://localhost:8000/ws") as w:
            await w.send(json.dumps({"type":"auth","token":c.h["Authorization"][7:]})); await w.recv()
            c.post("/auth/logout"); t0=time.time()
            await w.send(json.dumps({"type":"job.subscribe","job_id":str(uuid.uuid4())})); m=json.loads(await asyncio.wait_for(w.recv(),5)); print("   logged-out socket still answers:",m)
            try:
                while time.time()-t0<60: await asyncio.wait_for(w.recv(),60)
            except websockets.ConnectionClosed as e: return time.time()-t0, e.rcvd.code if e.rcvd else None
    res=asyncio.run(go2()); print("   logout->close",res); rec("logged-out token cannot use socket after logout (immediately)", False if res and res[0]>1 else True, res)
T("wsrevoke",t)