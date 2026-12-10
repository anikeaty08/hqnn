import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
from concurrent.futures import ThreadPoolExecutor
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-500:])
em,u,a=mkuser("exp"); em2,u2,b=mkuser("exp2")
pid=a.post("/projects",json={"name":"Ex"}).json()["id"]
SM=["CCO","CC(=O)Oc1ccccc1C(=O)O","CN1C=NC2=C1C(=O)N(C(=O)N2C)C","c1ccccc1","CC(C)Cc1ccc(cc1)C(C)C(=O)O","OC(=O)c1ccccc1O","CCN(CC)CC","C1CCCCC1","=cmd|' /C calc'!A0"]
data=("smiles,name,note\n"+"\n".join(f'{s},"=SUM(1,1) {i}",@x' if i<8 else f'CCCCCO,"=HYPERLINK(""http://evil"")",+1' for i,s in enumerate(SM[:9]))).encode()
r=a.post("/uploads",json={"project_id":pid,"filename":"s.csv","size_bytes":len(data)}).json(); httpx.post(B+r["post"]["url"],data=r["post"]["fields"],files={"file":("s.csv",data)}); a.post(f"/uploads/{r['upload_id']}/complete",json={})
cs=a.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"mol_weight","kind":"hard","operator":"lt","value_max":160},{"property_key":"logp","kind":"soft","operator":"range","value_min":0,"value_max":3,"weight":1}]}).json()["id"]
jid=a.post(f"/uploads/{r['upload_id']}/confirm",json={"constraint_set_id":cs}).json()["job_id"]
j=wait_job(a,jid,120); print("   screening",j["status"],j.get("result"))
def t():
    rec("screening job with constraints done", j["status"]=="succeeded" and j["result"]["n_passed"]+j["result"]["n_failed"]>0, j.get("result"))
    for fmt in ("json","csv","sdf","pdf","xlsx",""):
        e=a.get(f"/exports/screening/{jid}",params={"format":fmt} if fmt else {}); body=e.content
        print("   export screening",fmt or "(default)",e.status_code,e.headers.get("content-type"),len(body),(body[:200] if fmt in("csv",) else body[:12]))
        if fmt=="csv" and e.status_code==200:
            txt=e.text; rec("CSV export neutralises formula cells (=,+,@)", not any(line.split(",")[0].startswith(("=","+","@","-")) or ',"=' in line or ",=" in line for line in txt.splitlines()[1:]), txt[:500])
        if fmt=="pdf": rec("pdf export is a real PDF", e.status_code==200 and body[:4]==b"%PDF", (e.status_code,body[:8]))
        if fmt=="sdf": rec("sdf export valid", e.status_code==200 and b"$$$$" in body, (e.status_code,body[:80]))
    rec("outsider cannot export screening", b.get(f"/exports/screening/{jid}",params={"format":"csv"}).status_code in (403,404))
    rec("export unknown id 404", a.get(f"/exports/screening/{uuid.uuid4()}",params={"format":"csv"}).status_code==404)
    rec("export bad kind 422", a.get(f"/exports/bogus/{jid}").status_code==422)
    rec("export bad uuid 422", a.get("/exports/screening/notauuid").status_code==422)
    pe=a.get(f"/projects/{pid}/export"); print("   project export",pe.status_code,pe.headers.get("content-type"),len(pe.content),pe.text[:300])
    rec("project export ok", pe.status_code==200, pe.status_code)
    rec("outsider cannot export project", b.get(f"/projects/{pid}/export").status_code in (403,404))
    # share molecule + project
    m=a.post(f"/projects/{pid}/molecules",json={"smiles":"CCO"}).json()["molecule_id"]
    sh=a.post("/share",json={"molecule_id":m}); rec("share molecule", sh.status_code==201, sh.text[:100]); o=httpx.get(B+"/s/"+sh.json()["token"]); rec("open share molecule", o.status_code==200, o.text[:200])
    sh=a.post("/share",json={"project_id":pid}); o=httpx.get(B+"/s/"+sh.json()["token"]); rec("shared project view leaks no other users' emails", "@example.com" not in o.text, o.text[:400])
    print("   share project body",o.text[:500])
    sh=a.post("/share",json={"project_id":pid,"days":1}); 
    sh2=a.post("/share",json={"project_id":pid,"molecule_id":m}); rec("share with two targets rejected or defined", sh2.status_code in (201,400,422), sh2.status_code)
    r=a.post("/share",json={"project_id":str(uuid.uuid4())}); rec("share unknown project 404", r.status_code in (403,404), r.status_code)
T("exports",t)
def t():
    # rate limit
    em3,u3,c=mkuser("rl"); codes=[]
    for i in range(135): codes.append(c.get("/me").status_code)
    rec("API rate limit 120/min -> 429", 429 in codes and codes.index(429)>=100, (codes.count(200),codes.count(429)))
    r=c.get("/me"); print("   429 body",r.status_code,r.headers.get("retry-after"),r.text[:150]); rec("429 has Retry-After header", r.status_code!=429 or r.headers.get("retry-after") is not None, r.headers.get("retry-after"))
    # per-key limit separate from per-user
    k=c.post("/api-keys",json={"name":"k"}); print("   key create under limit",k.status_code)
    # concurrency
    em4,u4,d=mkuser("conc")
    with ThreadPoolExecutor(30) as ex: rs=list(ex.map(lambda i: d.get("/projects").status_code, range(60)))
    rec("60 concurrent GETs ok", set(rs)<={200,429}, {x:rs.count(x) for x in set(rs)})
    em5,u5,e=mkuser("conc2")
    with ThreadPoolExecutor(10) as ex: rs=list(ex.map(lambda i: e.post("/projects",json={"name":f"cp{i}"}).status_code, range(10)))
    rec("10 concurrent project creates", set(rs)=={201}, rs)
    # unicode & big
    r=e.post("/projects",json={"name":"日本語 🧪 Ünïcödé \u0000 null","description":"<script>alert(1)</script>"}); rec("unicode+NUL project name", r.status_code in (201,400,422), (r.status_code,r.text[:150]))
    r=e.post("/projects",json={"name":"x"*10000}); rec("10k project name rejected", r.status_code in (400,413,422), r.status_code)
    r=e.post("/projects",json={"name":"   "}); rec("blank project name rejected", r.status_code in (400,422), (r.status_code,r.text[:100]))
    r=e.post("/projects",content=b"x"*(1024*1024),headers={"content-type":"application/json"}); rec("1MB malformed body", r.status_code in (400,413,422), r.status_code)
    r=e.post("/projects",content=b'{"name":"'+b"A"*(2*1024*1024)+b'"}',headers={"content-type":"application/json"}); rec("2MB valid-JSON oversize name", r.status_code in (400,413,422), r.status_code)
    r=e.post("/projects",content=b'{"name":',headers={"content-type":"application/json"}); rec("truncated JSON 422", r.status_code in (400,422), r.status_code)
    r=e.post("/projects",content=b'[]',headers={"content-type":"application/json"}); rec("JSON array body 422", r.status_code==422, r.status_code)
    r=e.post("/projects",content=b'{"name":"a"}',headers={"content-type":"text/plain"}); print("   text/plain body",r.status_code)
    r=e.get("/projects/not-a-uuid"); rec("bad uuid path 422", r.status_code==422, r.status_code)
    r=e.get("/projects",headers={"Authorization":"Bearer "+"A"*100000}); rec("100KB bearer token handled", r.status_code in (401,431,413,400), r.status_code)
    pass
    r=e.get("/projects",headers={"Origin":"http://evil.example"}); print("   CORS evil origin allow-origin:",r.headers.get("access-control-allow-origin")); rec("CORS does not reflect evil origin", r.headers.get("access-control-allow-origin") in (None,), r.headers.get("access-control-allow-origin"))
    r=httpx.options(B+"/projects",headers={"Origin":"http://localhost:3000","Access-Control-Request-Method":"POST"}); print("   CORS preflight",r.status_code,r.headers.get("access-control-allow-origin"))
    r=httpx.get(B+"/health"); print("   headers",{k:v for k,v in r.headers.items() if k.lower() in("strict-transport-security","x-content-type-options","cache-control","referrer-policy","content-security-policy","x-frame-options")})
    r=httpx.get(B+"/docs"); print("   /docs",r.status_code)
    # profile
    r=e.patch("/me",json={"name":"  New Name  "}); rec("patch /me trims", r.status_code==200 and r.json()["name"]=="New Name", r.text[:150])
    r=e.patch("/me",json={"name":"x"*121}); rec("patch /me name>120 422", r.status_code==422)
    r=e.patch("/me",json={"name":"\u202e\u200bevil"}); print("   bidi name",r.status_code,r.text[:100])
T("misc",t)
def t():
    # account deletion
    em6,u6,d=mkuser("del"); pid=d.post("/projects",json={"name":"gone"}).json()["id"]; k=d.post("/api-keys",json={"name":"k"}).json()["key"]
    other=mkuser("delmember"); d.post(f"/projects/{pid}/members",json={"email":other[0],"role":"editor"}); other[2].post(f"/projects/{pid}/accept")
    sh=d.post("/share",json={"project_id":pid}).json()
    r=d.delete("/me"); rec("delete account 204", r.status_code==204, r.status_code)
    rec("deleted user token rejected", d.get("/me").status_code==401)
    rec("deleted user's API key rejected", C(key=k).get("/me").status_code==401)
    rec("deleted user's share link dead", httpx.get(B+"/s/"+sh["token"]).status_code==404, httpx.get(B+"/s/"+sh["token"]).status_code)
    rec("member's access to deleted owner's project: gone", other[2].get(f"/projects/{pid}").status_code==404, other[2].get(f"/projects/{pid}").status_code)
    r=httpx.post(B+"/auth/login",json={"email":em6,"password":"Correct-Horse-9!"}); rec("deleted account cannot log in", r.status_code==401, (r.status_code,r.text[:100]))
    r=httpx.post(B+"/auth/signup",json={"email":em6,"password":"Correct-Horse-9!","name":"again"}); rec("re-signup with deleted email works", r.status_code in (201,409), (r.status_code,r.text[:100]))
T("delete",t)
