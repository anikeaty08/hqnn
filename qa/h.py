import httpx, json, time, uuid, sys, asyncio
B="http://localhost:8000"
RES=[]
def rec(name, ok, ev=""):
    RES.append((name, bool(ok), str(ev)[:300]))
    print(("PASS " if ok else "FAIL ")+name+(" :: "+str(ev)[:300] if (not ok or ev) else ""), flush=True)
class C:
    def __init__(s, tok=None, key=None):
        s.h={}
        if tok: s.h["Authorization"]="Bearer "+tok
        if key: s.h["X-API-Key"]=key
        s.c=httpx.Client(base_url=B, timeout=120)
    def r(s, m, p, **kw):
        h=dict(s.h); h.update(kw.pop("headers",{}))
        for i in range(3):
            try: return s.c.request(m, p, headers=h, **kw)
            except (httpx.ReadError, httpx.RemoteProtocolError, httpx.WriteError):
                if i==2: raise
                s.c=httpx.Client(base_url=B, timeout=120)
    def get(s,p,**k): return s.r("GET",p,**k)
    def post(s,p,**k): return s.r("POST",p,**k)
    def put(s,p,**k): return s.r("PUT",p,**k)
    def patch(s,p,**k): return s.r("PATCH",p,**k)
    def delete(s,p,**k): return s.r("DELETE",p,**k)
import random
_orig_post=httpx.post
def _post(url,*a,**k):
    h=dict(k.pop("headers",{}) or {})
    h.setdefault("X-Forwarded-For", "10.%d.%d.%d"%(random.randint(1,250),random.randint(1,250),random.randint(1,250)))
    return _orig_post(url,*a,headers=h,**k)
httpx.post=_post
def signup(tag):
    em=f"{tag}{uuid.uuid4().hex[:6]}@example.com"
    r=httpx.post(B+"/auth/signup", json={"email":em,"password":"Correct-Horse-9!","name":tag})
    return em, r
def mkuser(tag):
    em,r=signup(tag)
    assert r.status_code==201, r.text
    j=r.json(); return em, j, C(j.get("token") or j.get("access_token"))
def wait_job(c, jid, timeout=300, ok=("succeeded","done","completed","failed","cancelled","canceled")):
    t=time.time()
    while time.time()-t<timeout:
        j=c.get(f"/jobs/{jid}").json()
        if j["status"] in ok: return j
        time.sleep(1.5)
    return j


