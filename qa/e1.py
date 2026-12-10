import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
import io, zipfile
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-500:])
em,u,a=mkuser("studio"); em2,u2,b=mkuser("studio2")
pid=a.post("/projects",json={"name":"S"}).json()["id"]
SM=["CCO","CC(=O)Oc1ccccc1C(=O)O","CN1C=NC2=C1C(=O)N(C(=O)N2C)C","c1ccccc1","CC(C)Cc1ccc(cc1)C(C)C(=O)O"]
mids=[a.post(f"/projects/{pid}/molecules",json={"smiles":s}).json()["molecule_id"] for s in SM]
cs=a.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"mol_weight","kind":"hard","operator":"lt","value_max":350},{"property_key":"logp","kind":"soft","operator":"range","value_min":0,"value_max":3,"weight":1}]}).json()["id"]
ctx={}
def t():
    r=a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_molecule_id":mids[1],"count":60,"rounds":2,"keep":10}); rec("generation seed start", r.status_code==202, r.text[:200]); g=r.json()
    j=wait_job(a,g["job_id"],200); rec("generation seed finishes", j["status"]=="succeeded", {k:j[k] for k in("status","error","result")})
    res=a.get(f"/generation/{g['run_id']}"); rec("generation results", res.status_code==200, res.text[:500]); R=res.json(); ctx["gen"]=g["run_id"]
    items=R.get("candidates") or R.get("results") or R.get("items") or []
    print("   gen keys",list(R)[:10], "n=",len(items), (items[0] if items else None))
    if items:
        smi=[x.get("smiles") for x in items]; rec("candidates valid & unique", len(set(smi))==len(smi), (len(smi),len(set(smi))))
        from rdkit import Chem
        rec("all candidates RDKit-valid", all(Chem.MolFromSmiles(s) for s in smi if s), smi[:3])
        rec("candidates satisfy hard rule (mw<350) where flagged passed", all((x.get("values",{}).get("mol_weight",0)<350) for x in items if x.get("passed")), "")
    rp=a.get(f"/generation/{g['run_id']}",params={"passed_only":"true"}); rec("passed_only filter", rp.status_code==200)
    rec("other user cannot read generation", b.get(f"/generation/{g['run_id']}").status_code in(403,404))
    # scratch & scaffold
    r=a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"scratch","count":30,"rounds":1,"keep":5}); rec("generation scratch start", r.status_code==202, r.text[:200])
    r=a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"scaffold","scaffold_smiles":"c1ccccc1","count":30,"rounds":1,"keep":5}); rec("generation scaffold start", r.status_code==202, r.text[:200])
    if r.status_code==202: 
        jj=wait_job(a,r.json()["job_id"],200); rec("scaffold gen finishes", jj["status"]=="succeeded", {k:jj[k] for k in("status","error","result")})
        rr=a.get(f"/generation/{r.json()['run_id']}").json(); it=rr.get("candidates") or rr.get("results") or rr.get("items") or []
        from rdkit import Chem
        sc=Chem.MolFromSmiles("c1ccccc1"); rec("scaffold candidates contain scaffold", all(Chem.MolFromSmiles(x["smiles"]).HasSubstructMatch(sc) for x in it) if it else False, [x["smiles"] for x in it[:5]])
    # validation
    for name,body in {"bad mode":{"mode":"bogus"},"count 0":{"count":0},"count 5000":{"count":5000},"rounds 100":{"rounds":100},"seed no smiles":{"mode":"seed"},"scaffold no scaffold":{"mode":"scaffold"},"bad scaffold":{"mode":"scaffold","scaffold_smiles":"xx"},"bad seed smiles":{"mode":"seed","seed_smiles":"xx"},"unknown seed mol":{"mode":"seed","seed_molecule_id":str(uuid.uuid4())},"huge seed int":{"seed":10**30}}.items():
        r=a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"count":10,"rounds":1,"keep":5,**body}); rec(f"generation validation: {name}", r.status_code in (400,404,422), (r.status_code,r.text[:120]))
    r=a.post("/generation",json={"project_id":pid,"constraint_set_id":str(uuid.uuid4()),"mode":"scratch"}); rec("generation unknown constraint set 404", r.status_code in (404,422), (r.status_code, r.text[:100]))
    r=b.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"scratch"}); rec("outsider generation denied", r.status_code in (403,404), r.status_code)
    r=a.post("/generation",json={"project_id":pid,"constraint_set_id":cs,"mode":"seed","seed_smiles":"CCO"*3,"count":10,"rounds":1,"keep":5}); rec("seed via seed_smiles", r.status_code==202, (r.status_code,r.text[:150]))
T("generation",t)
def t():
    r=a.post("/generation/from-failed",json={"project_id":pid,"molecule_id":mids[4],"constraint_set_id":cs,"values":{"mol_weight":420,"logp":4.5}}); rec("from-failed", r.status_code==201, r.text[:300]); 
    if r.status_code==201:
        n=r.json(); rec("from-failed new constraint set differs", n["constraint_set_id"]!=cs, n)
        g=a.post("/generation",json={"project_id":pid,"constraint_set_id":n["constraint_set_id"],"mode":n["mode"],"seed_molecule_id":n["seed_molecule_id"],"count":20,"rounds":1,"keep":5}); rec("from-failed run starts", g.status_code==202, g.text[:150])
    r=a.post("/generation/from-failed",json={"project_id":pid,"molecule_id":str(uuid.uuid4()),"constraint_set_id":cs,"values":{}}); rec("from-failed unknown molecule 404", r.status_code in (404,422), (r.status_code,r.text[:100]))
    r=a.post("/generation/from-failed",json={"project_id":pid,"molecule_id":mids[4],"constraint_set_id":cs,"values":{"mol_weight":100,"logp":1}}); rec("from-failed with nothing failing handled", r.status_code in (201,400,409,422), (r.status_code,r.text[:200]))
    r=b.post("/generation/from-failed",json={"project_id":pid,"molecule_id":mids[4],"constraint_set_id":cs,"values":{"mol_weight":420}}); rec("from-failed outsider denied", r.status_code in (403,404), r.status_code)
T("from-failed",t)
def t():
    r=a.post("/retrosynthesis",json={"project_id":pid,"smiles":"CC(=O)Oc1ccccc1C(=O)O","time_limit":30}); rec("retrosynthesis start", r.status_code==202, r.text[:200])
    if r.status_code==202:
        j=wait_job(a,r.json()["job_id"],150); rec("retrosynthesis finishes (retro queue worker?)", j["status"] in ("succeeded","failed"), {k:j[k] for k in("status","error","result","queue")}); print("   retro",str(j)[:500])
    r=a.post("/retrosynthesis",json={"project_id":pid,"smiles":"xx"}); rec("retro invalid smiles 4xx", r.status_code in (400,422), (r.status_code,r.text[:100]))
    r=a.post("/retrosynthesis",json={"project_id":pid,"smiles":"CCO","time_limit":5}); rec("retro time_limit<15 422", r.status_code==422)
    r=b.post("/retrosynthesis",json={"project_id":pid,"smiles":"CCO"}); rec("retro outsider denied", r.status_code in (403,404))
T("retro",t)
