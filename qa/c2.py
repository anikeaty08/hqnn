import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
import random
from concurrent.futures import ThreadPoolExecutor
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-400:])
em,u,a=mkuser('big'); pid=a.post('/projects',json={'name':'BIG'}).json()['id']
SM=["CCO","CC(=O)Oc1ccccc1C(=O)O","CN1C=NC2=C1C(=O)N(C(=O)N2C)C","c1ccccc1","CC(C)Cc1ccc(cc1)C(C)C(=O)O","OC(=O)c1ccccc1O","CCN(CC)CC","C1CCCCC1"]
def upload(c, pid, fname, data, col=None, size=True, complete=True):
    r=c.post("/uploads",json={"project_id":pid,"filename":fname,"size_bytes":len(data) if size else None})
    if r.status_code!=201: return r,None,None
    j=r.json(); post=j["post"]
    pr=httpx.post(B+post["url"],data=post["fields"],files={"file":(fname,data)})
    if not complete: return r,pr,None
    cr=c.post(f"/uploads/{j['upload_id']}/complete",json={"smiles_column":col} if col else {})
    return r,pr,cr
SM=["CCO","CC(=O)Oc1ccccc1C(=O)O","CN1C=NC2=C1C(=O)N(C(=O)N2C)C","c1ccccc1","CC(C)Cc1ccc(cc1)C(C)C(=O)O","OC(=O)c1ccccc1O","CCN(CC)CC","C1CCCCC1"]
def t():
    random.seed(1)
    rows=["smiles,name"]
    for i in range(6000):
        base=random.choice(SM[:7]); rows.append(f"{base}{'C'*(i%7)},m{i}" if i%5 else f"{base},m{i}")
    rows[100]="bad_smiles,x"
    data="\n".join(rows).encode()
    r,pr,cr=upload(a,pid,"six.csv",data); rec("6000-row complete", cr.status_code==200, cr.text[:400]); j=cr.json(); uid=r.json()["upload_id"]
    vj=j.get("validation_job_id"); rec("6000-row uses validation job", bool(vj), j)
    if vj:
        jj=wait_job(a,vj,180); rec("validation job finishes", jj["status"] in("succeeded","done","completed"), {k:jj[k] for k in("status","error","result")})
    rep=a.get(f"/uploads/{uid}/report"); rec("report after validation", rep.status_code==200, rep.text[:400])
    def conf(i): return a.post(f"/uploads/{uid}/confirm",json={})
    with ThreadPoolExecutor(6) as ex: rs=list(ex.map(conf,range(6)))
    ids={ (x.json().get("job_id") or x.json().get("id")) for x in rs if x.status_code==202}
    rec("6 concurrent confirms -> one job (idempotency)", len(ids)==1 and all(x.status_code==202 for x in rs), [x.status_code for x in rs]+[str(i) for i in ids])
    jid=list(ids)[0]
    t0=time.time(); jj=wait_job(a,jid,400); rec("6000-row screening job finishes", jj["status"] in ("succeeded","done","completed"), {k:jj[k] for k in("status","progress_pct","error","result")}); print("   took",time.time()-t0)
    open("/tmp/bigjob","w").write(str(jid))
T("upload 6000",t)
