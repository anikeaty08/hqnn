import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
import random
from concurrent.futures import ThreadPoolExecutor
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-400:])
em,u,a=mkuser("upl"); em2,u2,b=mkuser("upl2")
pid=a.post("/projects",json={"name":"UP"}).json()["id"]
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
    data="smiles,name,activity\n"+"\n".join(f"{s},m{i},{i}" for i,s in enumerate(SM))
    r,pr,cr=upload(a,pid,"ok.csv",data.encode()); rec("upload start 201", r.status_code==201, r.text[:200]); rec("upload file post 204", pr.status_code==204, pr.status_code)
    rec("upload complete 200 w/ summary", cr.status_code==200, cr.text[:400]); j=cr.json(); uid=r.json()["upload_id"]
    rep=a.get(f"/uploads/{uid}/report"); rec("upload report", rep.status_code==200, rep.text[:400])
    rc=a.post(f"/uploads/{uid}/confirm",json={}); rec("confirm 202", rc.status_code==202, rc.text[:300])
    jid=rc.json().get("job_id") or rc.json().get("id")
    print("   confirm body",rc.text[:300])
    if jid:
        jj=wait_job(a,jid,180); rec("screening job finishes", jj["status"] in ("succeeded","done","completed"), {k:jj[k] for k in("status","progress_pct","error","result")})
        rc2=a.post(f"/uploads/{uid}/confirm",json={}); rec("double confirm -> same job (idempotent)", (rc2.json().get("job_id") or rc2.json().get("id"))==jid, rc2.text[:200])
        print("   result", str(jj.get("result"))[:400])
    b_=a.get(f"/projects/{pid}/board"); print("   board", b_.text[:200])
    rec("outsider cannot read upload report", b.get(f"/uploads/{uid}/report").status_code in (403,404), b.get(f"/uploads/{uid}/report").status_code)
    rec("outsider cannot confirm upload", b.post(f"/uploads/{uid}/confirm",json={}).status_code in (403,404), "")
    rec("outsider cannot upload to my project", b.post("/uploads",json={"project_id":pid,"filename":"a.csv"}).status_code in (403,404))
    open("/tmp/uid","w").write(uid)
T("upload ok",t)
def t():
    data="smiles,name\nCCO,ethanol\nnot_smiles,bad\nC1CC,ring\n,empty\nCCN,ok\n[Xx],weird\nCCO,ethanol_dup\nC"*1+"\n"
    r,pr,cr=upload(a,pid,"bad.csv",data.encode()); rec("bad-smiles csv completes", cr.status_code==200, cr.text[:500])
    uid=r.json()["upload_id"]; rep=a.get(f"/uploads/{uid}/report"); rec("report lists issues", rep.status_code==200 and "issues" in rep.text.lower(), rep.text[:600])
    ic=a.get(f"/uploads/{uid}/issues.csv"); rec("issues.csv", ic.status_code==200 and "text/csv" in ic.headers.get("content-type",""), ic.text[:300])
    rc=a.post(f"/uploads/{uid}/confirm",json={"include_warnings":False}); rec("confirm with bad rows", rc.status_code in (202,400,409,422), (rc.status_code,rc.text[:200]))
    # csv injection
    data=b'smiles,name\n"=HYPERLINK(""http://evil"")",x\nCCO,"=cmd|\' /C calc\'!A0"\nCCC,"@SUM(1)"\n'
    r,pr,cr=upload(a,pid,"inj.csv",data); uid2=r.json()["upload_id"]; rec("csv-injection file accepted/handled", cr.status_code==200, cr.text[:200])
    ic=a.get(f"/uploads/{uid2}/issues.csv"); rec("issues.csv neutralises formula cells", "=HYPERLINK" not in ic.text or "'=HYPERLINK" in ic.text, ic.text[:300])
T("upload bad",t)
def t():
    r,pr,cr=upload(a,pid,"nocol.csv",b"foo,bar\n1,2\n3,4\n"); rec("wrong columns -> clear error (not 500)", cr.status_code in (200,400,422), (cr.status_code,cr.text[:300]))
    r,pr,cr=upload(a,pid,"nocol2.csv",b"foo,bar\nCCO,2\nCCN,4\n",col="foo"); rec("explicit smiles_column works", cr.status_code==200, cr.text[:300])
    r,pr,cr=upload(a,pid,"nocol3.csv",b"smiles\nCCO\n",col="nonexistent"); rec("nonexistent smiles_column error", cr.status_code in (400,422), (cr.status_code,cr.text[:200]))
    r,pr,cr=upload(a,pid,"empty.csv",b""); rec("empty file handled", (pr.status_code in (400,413,422)) or (cr is not None and cr.status_code in (400,422)), (pr.status_code, cr.status_code if cr else None, cr.text[:200] if cr else ""))
    r,pr,cr=upload(a,pid,"hdr.csv",b"smiles\n"); rec("header-only file handled", cr.status_code in (200,400,422), (cr.status_code,cr.text[:200]))
    r,pr,cr=upload(a,pid,"bin.csv",bytes(range(256))*50); rec("binary garbage handled", cr.status_code in (200,400,422), (cr.status_code,cr.text[:200]))
    r,pr,cr=upload(a,pid,"bom.csv","\ufeffsmiles,name\nCCO,a\n".encode("utf-8")); rec("UTF-8 BOM csv ok", cr.status_code==200 and "error" not in cr.text.lower()[:50], cr.text[:300])
    r,pr,cr=upload(a,pid,"semi.csv",b"smiles;name\nCCO;a\nCCN;b\n"); rec("semicolon csv", cr.status_code in (200,400,422), cr.text[:200])
    r,pr,cr=upload(a,pid,"crlf.csv",b"smiles,name\r\nCCO,a\r\nCCN,b\r\n"); rec("CRLF csv ok", cr.status_code==200, cr.text[:200])
    r,pr,cr=upload(a,pid,"u.csv","smiles,name\nCCO,?????\n".encode()); rec("unicode name csv", cr.status_code==200, cr.text[:200])
    r,pr,cr=upload(a,pid,"x.exe",b"smiles\nCCO\n"); rec("odd extension handled", r.status_code in (201,400,422), r.text[:100])
    r=a.post("/uploads",json={"project_id":pid,"filename":"../../etc/passwd.csv"}); rec("path traversal filename safe", r.status_code in (201,400,422), r.text[:150])
    if r.status_code==201: rec("traversal key sanitized", ".." not in r.json()["post"]["url"], r.json()["post"]["url"])
    r=a.post("/uploads",json={"project_id":pid,"filename":"a.csv","size_bytes":10**12}); rec("declared huge size rejected 413/422", r.status_code in (400,413,422), (r.status_code,r.text[:150]))
    r=a.post("/uploads",json={"project_id":pid,"filename":"a.csv","size_bytes":-1}); rec("negative size 422", r.status_code==422, r.status_code)
    big=b"smiles\n"+b"CCO\n"*(14*1024*1024)  # 56MB
    r=a.post("/uploads",json={"project_id":pid,"filename":"big.csv","size_bytes":len(big)}); rec("56MB declared >50MB cap rejected", r.status_code in (400,413,422), (r.status_code,r.text[:150]))
    # lie about size
    r=a.post("/uploads",json={"project_id":pid,"filename":"lie.csv","size_bytes":10}); j=r.json()
    pr=httpx.post(B+j["post"]["url"],data=j["post"]["fields"],files={"file":("lie.csv",big)}); rec("uploading 56MB with lied declared size rejected", pr.status_code in (403,413), pr.status_code)
    r=a.post("/uploads",json={"project_id":pid,"filename":"x.csv"}); j=r.json(); f=dict(j["post"]["fields"]); f["sig"]="0"*len(f["sig"])
    pr=httpx.post(B+j["post"]["url"],data=f,files={"file":("x.csv",b"smiles\nCCO\n")}); rec("tampered upload signature rejected", pr.status_code in (403,404), pr.status_code)
    f=dict(j["post"]["fields"]); f["max_bytes"]="999999999999"
    pr=httpx.post(B+j["post"]["url"],data=f,files={"file":("x.csv",b"smiles\nCCO\n")}); rec("tampered max_bytes rejected (signature covers limit)", pr.status_code in (403,404), pr.status_code)
    r=a.post(f"/uploads/{uuid.uuid4()}/complete",json={}); rec("complete unknown upload 404", r.status_code==404, r.status_code)
    r,pr,cr=upload(a,pid,"nofile.csv",b"smiles\nCCO\n",complete=False); r2=a.post(f"/uploads/{r.json()['upload_id']}/complete",json={}); rec("complete twice ok / not 500", r2.status_code<500, r2.status_code)
    r=a.post("/uploads",json={"project_id":pid,"filename":"never.csv"}); r2=a.post(f"/uploads/{r.json()['upload_id']}/complete",json={}); rec("complete without uploading file -> 4xx not 500", r2.status_code in (400,404,409,422), (r2.status_code,r2.text[:150]))
    r=httpx.get(B+"/local-files/some/key?exp=1&sig=abc"); rec("local-files bad sig 404", r.status_code==404, r.status_code)
    r=httpx.get(B+"/local-files/..%2f..%2fetc%2fpasswd?exp=9999999999&sig=abc"); rec("local-files traversal 404", r.status_code in (404,400,422), r.status_code)
T("upload edge",t)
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
    ids={ (x.json().get("job_id") or x.json().get("id")) for x in rs}
    rec("6 concurrent confirms -> one job (idempotency)", len(ids)==1 and all(x.status_code==202 for x in rs), [x.status_code for x in rs]+[str(i) for i in ids])
    jid=list(ids)[0]
    t0=time.time(); jj=wait_job(a,jid,400); rec("6000-row screening job finishes", jj["status"] in ("succeeded","done","completed"), {k:jj[k] for k in("status","progress_pct","error","result")}); print("   took",time.time()-t0)
    open("/tmp/bigjob","w").write(str(jid))
T("upload 6000",t)
