import httpx, json
r=httpx.get("http://localhost:8000/openapi.json").json()
for p,ops in r["paths"].items():
    for m,o in ops.items():
        rb=o.get("requestBody",{}).get("content",{})
        ref=""
        for ct,v in rb.items():
            ref=ct.split("/")[-1]+":"+(v["schema"].get("$ref","").split("/")[-1])
        print(m.upper(),p,ref)
sc=r["components"]["schemas"]
for n,v in sc.items():
    if n.endswith("In") or n.endswith("Body") or "Req" in n:
        print(n, {k:(x.get("type") or x.get("anyOf") and "any") for k,x in v.get("properties",{}).items()}, "req=",v.get("required"))
