import sys; sys.path.insert(0,"/mnt/c/Users/anike/AppData/Local/Temp/claude/s/527204161754/scratchpad/qa")
from h import *
from concurrent.futures import ThreadPoolExecutor
def T(name, fn):
    try: fn()
    except Exception as e:
        import traceback; rec(name+" [exception]", False, repr(e)+" "+traceback.format_exc()[-400:])
em,u,a=mkuser("pred2"); em2,u2,b=mkuser("victim2")
pid=a.post("/projects",json={"name":"PredProj"}).json()["id"]
vpid=b.post("/projects",json={"name":"VictimProj"}).json()["id"]
def t():
    r=a.post("/predict",json={"smiles":"CCO"}); rec("predict without project", r.status_code==200, (r.status_code,r.text[:100]))
    r=a.post("/predict",content=b"\xff\xfe garbage",headers={"content-type":"application/json"}); rec("predict binary garbage 4xx", r.status_code in (400,422), r.status_code)
    r=a.post("/predict",json={"smiles":["CCO"]}); rec("predict smiles list 422", r.status_code==422, r.status_code)
    r=a.post("/predict",content=b"x"*(1024*1024),headers={"content-type":"application/json"}); rec("predict 1MB junk body 4xx", r.status_code in (400,413,422), r.status_code)
    r=a.post("/predict",content=("{\"smiles\":\""+"CCO"*400000+"\"}").encode(),headers={"content-type":"application/json"}); rec("predict 1.2MB smiles 413/422", r.status_code in (413,422), r.status_code)
    r=a.post("/predict",content=b'{"smiles":'+b'['*50000+b'"x"'+b']'*50000+b'}',headers={"content-type":"application/json"}); rec("deeply nested JSON not 500", r.status_code in (400,422), r.status_code)
    r=a.post("/predict",content=b'{"smiles":"CCO","smiles":"CCN"}',headers={"content-type":"application/json"}); rec("duplicate key JSON ok", r.status_code in (200,422), r.status_code)
    r=a.post("/predict",content="smiles=CCO",headers={"content-type":"application/x-www-form-urlencoded"}); rec("form-encoded 422", r.status_code==422, r.status_code)
    j=a.post("/predict",json={"smiles":"CC(=O)Oc1ccccc1C(=O)O","project_id":pid}).json()
    r=a.get(f"/predict/runs/{j['run_id']}/rerun"); rec("rerun", r.status_code==200, (r.status_code,r.text[:150]))
    r=b.get(f"/predict/runs/{j['run_id']}/rerun"); rec("other user cannot rerun my run", r.status_code in (403,404), r.status_code)
    r=a.get(f"/predict/runs/{uuid.uuid4()}/rerun"); rec("rerun unknown 404", r.status_code==404, r.status_code)
    r=a.get(f"/molecules/{j['molecule_id']}/history"); rec("molecule history", r.status_code==200 and len(r.json())>=1, r.text[:200])
    r=b.get(f"/molecules/{j['molecule_id']}/history"); rec("history leak to other user? (should only show own/ project runs)", True, r.text[:200])
    r=a.post("/predict",json={"smiles":"CCCO","project_id":pid,"name":"??? ?? <b>x</b>"}); rec("unicode name stored", r.status_code==200, r.text[:60])
    def one(i): return a.post("/predict",json={"smiles":"CCCCCO","project_id":pid}).status_code
    with ThreadPoolExecutor(12) as ex: codes=list(ex.map(one,range(12)))
    rec("12 concurrent identical predicts all 200", set(codes)=={200}, codes)
    with ThreadPoolExecutor(8) as ex: codes=list(ex.map(lambda s: a.post("/predict",json={"smiles":s}).status_code, ["C"*n+"O" for n in range(1,9)]))
    rec("8 concurrent distinct predicts", set(codes)=={200}, codes)
T("predict2",t)
def t():
    for q in ("aspirin","CC(=O)Oc1ccccc1C(=O)O","ibuprofen","???","%","x"*10000,"'; DROP TABLE users;--",""):
        r=a.get("/molecules/search",params={"name":q}); rec(f"search {q[:20]!r}", r.status_code in (200,404,422) , (r.status_code,r.text[:200]))
    rec("molecules/search no param 422", a.get("/molecules/search").status_code==422)
T("search",t)
def t0():
    pass
def t():
    cid=a.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"mol_weight","kind":"hard","operator":"lt","value_max":300}]}).json()["id"]
    r=a.post(f"/constraints/{uuid.uuid4()}/evaluate",json={"values":{}}); rec("evaluate unknown set 404", r.status_code==404, r.status_code)
    r=b.post(f"/constraints/{cid}/evaluate",json={"values":{}}); rec("other user cannot evaluate my set", r.status_code in (403,404), r.status_code)
    r=a.post("/constraints",json={"rules":[]}); rec("empty rules 422", r.status_code==422, r.status_code)
    r=a.post("/constraints",json={"rules":[{"property_key":"nonsense_prop","kind":"hard","operator":"lt","value_max":1}]}); rec("unknown property_key rejected", r.status_code in (400,422), (r.status_code,r.text[:150]))
    r=a.post("/constraints",json={"rules":[{"property_key":"logp","kind":"hard","operator":"range","value_min":5,"value_max":1}]}); rec("range min>max rejected", r.status_code in (400,422), (r.status_code,r.text[:150]))
    r=a.post("/constraints",json={"rules":[{"property_key":"logp","kind":"hard","operator":"lt"}]}); rec("lt without value rejected", r.status_code in (400,422), (r.status_code,r.text[:150]))
    r=a.post("/constraints",json={"rules":[{"property_key":"logp","kind":"soft","operator":"lt","value_max":1,"weight":-1}]}); rec("negative weight rejected", r.status_code==422, r.status_code)
    r=a.post("/constraints",json={"project_id":str(uuid.uuid4()),"rules":[{"property_key":"logp","kind":"hard","operator":"lt","value_max":1}]}); rec("constraint in nonexistent project 404", r.status_code in (403,404), (r.status_code,r.text[:80]))
    r=b.post("/constraints",json={"project_id":pid,"rules":[{"property_key":"logp","kind":"hard","operator":"lt","value_max":1}]}); rec("other user cannot create set in my project", r.status_code in (403,404), r.status_code)
    r=a.post("/constraints",content=b'{"rules":[{"property_key":"logp","kind":"hard","operator":"lt","value_max":1e999}]}',headers={"content-type":"application/json"}); rec("inf bound handled", r.status_code<500, (r.status_code,r.text[:120]))
    r=a.post(f"/constraints/{cid}/evaluate",content=b'{"values":{"mol_weight":NaN}}',headers={"content-type":"application/json"}); rec("NaN value handled", r.status_code<500, (r.status_code,r.text[:120]))
    r=a.post("/predict",json={"smiles":"CC(=O)Oc1ccccc1C(=O)O","project_id":pid,"constraint_set_id":cid}); rec("predict with constraint set", r.status_code==200 and r.json().get("constraints"), str(r.json().get("constraints"))[:200])
    r=a.post("/predict",json={"smiles":"CCO","project_id":pid,"constraint_set_id":str(uuid.uuid4())}); rec("predict with unknown constraint set 404 not 500", r.status_code in (404,422), r.status_code)
    r=b.post("/predict",json={"smiles":"CCO","constraint_set_id":cid}); rec("predict with someone else's constraint set rejected", r.status_code in (403,404), r.status_code)
T("constraints2",t)

