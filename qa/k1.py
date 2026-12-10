import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
from concurrent.futures import ThreadPoolExecutor
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-400:])
em,u,a=mkuser("rg"); em2,u2,b=mkuser("rg2"); em3,u3,c=mkuser("rg3")
pid=a.post("/projects",json={"name":"RG"}).json()["id"]
def t():
    r=b.post("/predict",json={"smiles":"CCCCCCO","project_id":pid}); rec("R1 predict into foreign project denied", r.status_code in (403,404), r.status_code)
    r=a.post("/predict",json={"smiles":"CCO","project_id":str(uuid.uuid4())}); rec("R2 predict unknown project 404", r.status_code==404, r.status_code)
    cs=a.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"mol_weight","kind":"hard","operator":"lt","value_max":123}]}).json()["id"]
    r=b.post("/predict",json={"smiles":"CCO","constraint_set_id":cs}); rec("R3 predict with foreign constraint set denied", r.status_code in (403,404), r.status_code)
    r=a.post("/predict",json={"smiles":"CCO","constraint_set_id":str(uuid.uuid4())}); rec("R4 predict unknown constraint set 4xx", r.status_code in (404,422), r.status_code)
    r=a.post("/constraints",json={"rules":[{"property_key":"nonsense","kind":"hard","operator":"lt","value_max":1}]}); rec("R5 unknown property_key 4xx", r.status_code in (400,422), r.status_code)
    r=a.post("/predict",json={"smiles":"C[C@H](N)C(=O)O"}).json(); r2=a.post("/predict",json={"smiles":"C[C@@H](N)C(=O)O"}).json(); rec("R6 stereoisomers kept distinct", r["molecule_id"]!=r2["molecule_id"], (r["smiles"],r2["smiles"]))
    # concurrent first-sight predict
    smi="CCCCCCCCCCCCCCN(C)C"
    with ThreadPoolExecutor(10) as ex: codes=list(ex.map(lambda i: a.post("/predict",json={"smiles":smi}).status_code, range(10)))
    rec("R7 10 concurrent first-sight predicts all 200", set(codes)=={200}, codes)
    # idempotency concurrent
    key="k"+uuid.uuid4().hex
    m=a.post(f"/projects/{pid}/molecules",json={"smiles":"CC(=O)Oc1ccccc1C(=O)O"}).json()["molecule_id"]
    def go(i): return a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_molecule_id":m,"count":10,"rounds":1,"keep":3,"idempotency_key":key}).status_code
    with ThreadPoolExecutor(6) as ex: codes=list(ex.map(go,range(6)))
    rec("R8 concurrent idempotent generation all 2xx", all(x<300 for x in codes), codes)
    # api key delete
    k=c.post("/api-keys",json={"name":"k"}).json()["key"]; r=C(key=k).delete("/me"); rec("R9 API key cannot delete account", r.status_code in (401,403), r.status_code)
    r=C(key=k).post("/api-keys",json={"name":"child"}); rec("R9b API key cannot mint keys", r.status_code in (401,403), r.status_code)
    # restore by editor
    em4,u4,e=mkuser("ed"); a.post(f"/projects/{pid}/members",json={"email":em4,"role":"editor"}); e.post(f"/projects/{pid}/accept")
    a.delete(f"/projects/trash/project/{pid}"); r=e.post(f"/projects/trash/project/{pid}/restore"); rec("R10 editor cannot restore trashed project", r.status_code in (403,404), r.status_code)
    em5,u5,v=mkuser("vw"); r=v.post(f"/projects/trash/project/{pid}/restore"); rec("R10b stranger cannot restore trashed project", r.status_code in (403,404), r.status_code)
    a.post(f"/projects/trash/project/{pid}/restore")
    r=a.post("/projects",json={"name":"nul\u0000x"}); rec("R11 NUL in name 4xx not 500", r.status_code in (400,422), r.status_code)
    r=a.post("/quantum/sweeps",json={"project_id":pid,"property_key":"tox21_nr_ar","varying_param":"layers","values":["x"]}); rec("R12 sweep non-numeric 4xx", r.status_code in (400,422), r.status_code)
    # upload concurrent confirm
    data=b"smiles\nCCO\nCCN\nCCC\n"; up=a.post("/uploads",json={"project_id":pid,"filename":"c.csv","size_bytes":len(data)}).json(); httpx.post(B+up["post"]["url"],data=up["post"]["fields"],files={"file":("c.csv",data)}); a.post(f"/uploads/{up['upload_id']}/complete",json={})
    with ThreadPoolExecutor(6) as ex: rs=list(ex.map(lambda i: a.post(f"/uploads/{up['upload_id']}/confirm",json={}), range(6)))
    rec("R13 concurrent confirm all 202 same job", all(x.status_code==202 for x in rs) and len({x.json().get('job_id') for x in rs})==1, [x.status_code for x in rs])
    # resume bypass
    p=a.post("/agent/runs",json={"project_id":pid,"goal":"Screen molecules","budget_cents":200,"playbook":"screen","params":{"smiles":["CCO"],"constraint_set_id":cs}}).json()["run_id"]
    a.post(f"/agent/runs/{p}/pause"); a.post(f"/agent/runs/{p}/resume"); st=a.get(f"/agent/runs/{p}").json()["status"]; rec("R14 resume of unapproved plan does not leave run 'running'", st=="awaiting_plan_approval", st)
    # tampered max_bytes
    up=a.post("/uploads",json={"project_id":pid,"filename":"x.csv"}).json(); f=dict(up["post"]["fields"]); f["max_bytes"]="999999999999"
    pr=httpx.post(B+up["post"]["url"],data=f,files={"file":("x.csv",b"smiles\nCCO\n")}); rec("R15 tampered max_bytes rejected", pr.status_code in (403,404), pr.status_code)
    r=a.get(f"/predict/runs/{uuid.uuid4()}/rerun"); rec("R16 rerun unknown 404", r.status_code==404, r.status_code)
    r=a.post("/generation/from-failed",json={"project_id":pid,"molecule_id":str(uuid.uuid4()),"constraint_set_id":cs,"values":{"mol_weight":420}}); rec("R17 from-failed unknown molecule 404", r.status_code==404, r.status_code)
    r=b.post("/quantum/estimate",json={"project_id":pid,"property_key":"tox21_nr_ar"}); rec("R18 quantum estimate foreign project denied", r.status_code in (403,404), r.status_code)
    spoof=[httpx.post(B+"/auth/login",json={"email":"zz%d@example.com"%i,"password":"x"},headers={"X-Forwarded-For":"9.8.7.%d"%i}).status_code for i in range(40)]; rec("R19 per-IP limit not bypassable by spoofed XFF", 429 in spoof, spoof[-3:])
T("regress",t)
def t():
    r=httpx.get(B+"/health",headers={"Origin":"http://evil.example"}); print("   evil origin ACAO:",r.headers.get("access-control-allow-origin"))
    r=httpx.options(B+"/projects",headers={"Origin":"http://localhost:3000","Access-Control-Request-Method":"POST"}); print("   preflight",r.status_code,r.headers.get("access-control-allow-origin"))
    r=httpx.get(B+"/health"); print("   sec headers",{k:v for k,v in r.headers.items() if k.lower() in("strict-transport-security","x-content-type-options","cache-control","referrer-policy","content-security-policy","x-frame-options")})
    print("   /docs",httpx.get(B+"/docs").status_code)
    r=a.patch("/me",json={"name":"  New Name  "}); rec("patch /me trims", r.status_code==200 and r.json()["name"]=="New Name", r.text[:150])
    r=a.patch("/me",json={"name":"x"*121}); rec("patch /me name>120 422", r.status_code==422)
    r=a.patch("/me",json={"name":"\u202e\u200bevil"}); print("   bidi name",r.status_code,r.text[:100])
    r=a.patch("/me",json={"name":"<img src=x onerror=alert(1)>"}); print("   html name",r.status_code,r.text[:120])
T("misc2",t)