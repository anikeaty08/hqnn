import re
p="/home/anike/hqnn/backend/app/jobs/runner.py"
L=open(p).read().split("\n")
# find module-level wake_parent_step and nested run_forever
iw=next(i for i,l in enumerate(L) if l.startswith("async def wake_parent_step"))
ir=next((i for i,l in enumerate(L) if l.startswith("    async def run_forever")),None)
if ir is not None and ir>iw:
    # end of run_forever: next line at col 0 non-blank
    ie=next(i for i in range(ir+1,len(L)) if L[i] and not L[i].startswith(" "))
    block=L[ir:ie]
    while block and block[-1]=="": block.pop()
    rest=L[:ir]+L[ie:]
    # rest: strip trailing blanks before ir
    out=rest[:iw]
    while out and out[-1]=="": out.pop()
    out+= [""]+block+["",""]+rest[iw:]
    open(p,"w").write("\n".join(out))
    print("patched runner.py in the WSL scratch copy (run_forever moved into JobRunner)")
else: print("runner.py already OK")
