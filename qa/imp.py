import sys
for m in ('vina','meeko','rdkit','torch','pennylane','gemmi','openbabel','scipy','numpy'):
    try:
        __import__(m); print(m,'ok')
    except Exception as e: print(m,'FAIL',repr(e)[:200])
print(sys.executable)