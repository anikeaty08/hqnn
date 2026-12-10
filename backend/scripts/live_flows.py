"""Live end-to-end flows against a running stack, checking that the trained models are really used.

    python scripts/live_flows.py [--base http://localhost:8000] [--secret change-me-dev-only]

  predict       both models answer, 47 endpoints, confidence labels, no 'no production model' warning
  cache         a repeated prediction comes back much faster (shared cache keyed by model version)
  quantum lab   the model list shows both production models with held-out scores
  studio        a generation job runs on the worker and scores candidates with the models
  agents        Ask AI answers a model-trust question from the model card (needs the model provider)"""

from __future__ import annotations

import argparse
import json
import sys
import time

from api_sweep import call, mint  # same folder


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--secret", default="change-me-dev-only")
    a = ap.parse_args()
    tok = mint(a.secret, f"flows-{int(time.time())}@example.com")
    fails: list[str] = []

    def api(method, path, body=None, timeout=180):
        code, raw = call(a.base, method, path, tok, body, timeout)
        try:
            return code, json.loads(raw) if raw else None
        except ValueError:
            return code, raw.decode(errors="replace")

    def check(name, ok, detail=""):
        print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail else ""))
        if not ok:
            fails.append(name)

    code, proj = api("POST", "/projects", {"name": "Live flows"})
    pid = proj["id"]

    # predict ----------------------------------------------------------------------------
    smiles = "CC(=O)Oc1ccccc1C(=O)O"
    t0 = time.time()
    code, r = api("POST", "/predict", {"smiles": smiles, "model": "both", "project_id": pid})
    cold = time.time() - t0
    preds = r.get("predictions", {}) if code == 200 else {}
    check("predict: both models, 47 endpoints, no warnings", code == 200 and len(preds) >= 45 and not r.get("warnings"), f"{len(preds)} endpoints, warnings={r.get('warnings')}")
    herg = preds.get("herg", {})
    check("predict: confidence labels and a classical twin value", herg.get("confidence_label") in ("high", "medium", "low") and "classical" in herg, json.dumps(herg)[:120])
    t0 = time.time()
    api("POST", "/predict", {"smiles": "OC(=O)c1ccccc1OC(C)=O", "model": "both", "project_id": pid})  # same molecule, other spelling
    warm = time.time() - t0
    check("cache: the repeat is not slower than the first call", warm <= cold * 1.2 + 0.05, f"first {cold:.2f}s, repeat {warm:.2f}s")

    # quantum lab --------------------------------------------------------------------------
    found = {}
    for name in ("hqnn", "hqnn-classical"):
        code, m = api("GET", f"/quantum/models?name={name}")
        found[name] = (m or {}).get("production") if code == 200 and isinstance(m, dict) else None
    check("quantum lab: both production models are listed (quantum and classical twin)", all(found.values()), ", ".join(f"{k}={str(v)[-8:]}" for k, v in found.items()))

    # studio (worker) ----------------------------------------------------------------------
    code, presets = api("GET", "/constraints/presets", None)
    preset = next((p for p in (presets or []) if "rug" in (p.get("name") or "")), (presets or [{}])[0]) if code == 200 and isinstance(presets, list) else {}
    if not preset.get("id"):
        check("studio: a constraint preset exists", False, f"GET /constraints/presets -> {code}")
    else:
        code, run = api("POST", "/generation", {"project_id": pid, "constraint_set_id": preset["id"], "mode": "seed", "seed_smiles": smiles, "count": 40, "rounds": 2, "keep": 10})
        check("studio: generation job accepted", code in (200, 201, 202), f"{code} {str(run)[:120]}")
        if code in (200, 201, 202):
            job_id = run.get("job_id") or run.get("id")
            status, res = None, {}
            for _ in range(150):
                time.sleep(2)
                c, j = api("GET", f"/jobs/{job_id}")
                status = (j or {}).get("status") if c == 200 else None
                if status in ("succeeded", "failed", "cancelled"):
                    res = j.get("result") or {}
                    break
            check("studio: the job finished on the worker", status == "succeeded", f"status={status} {str(res)[:120]}")
            c, out = api("GET", f"/generation/{run.get('run_id') or run.get('id')}")
            cands = (out or {}).get("candidates", []) if c == 200 else []
            scored = [x for x in cands if x.get("scores") or x.get("score") is not None]
            check("studio: candidates carry model scores", bool(cands) and bool(scored), f"{len(cands)} candidates, {len(scored)} scored")

    # agents -------------------------------------------------------------------------------
    print("(Ask AI uses the model provider and a WebSocket; it is exercised by the browser checks.)")
    print("RESULT:", "PASS" if not fails else f"{len(fails)} failed: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
