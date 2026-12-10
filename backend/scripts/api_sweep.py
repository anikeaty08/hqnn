"""Exercise every endpoint of a running API from its own OpenAPI spec.

    python scripts/api_sweep.py [--base http://localhost:8000] [--secret change-me-dev-only]

Three checks per operation (state-changing calls use throwaway ids and bodies, so nothing real is touched):
  1. no credentials  -> must be refused (401/403/404/405/422), never 2xx and never 5xx   [public routes are listed below]
  2. signed in, random ids, empty and junk bodies -> never 5xx (bad input is a 4xx)
  3. signed in as another user, against a real project -> 404, never someone else's data
Exit code 1 if any check fails. Needs only the standard library plus PyJWT (dev-token mode)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

PUBLIC = {("GET", "/health"), ("GET", "/ready"), ("POST", "/auth/signup"), ("POST", "/auth/login"), ("GET", "/openapi.json"), ("GET", "/docs"),
          ("GET", "/docs/oauth2-redirect"), ("GET", "/s/{token}"), ("GET", "/local-files/{path}"), ("PUT", "/local-files/{path}")}  # fmt: skip
SKIP = {("DELETE", "/me")}  # would delete the sweep's own account mid-run; covered by its own test


def call(base: str, method: str, path: str, token: str | None = None, body=None, timeout: float = 120) -> tuple[int, bytes]:
    req = urllib.request.Request(base + path, method=method, data=None if body is None else json.dumps(body).encode())
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as exc:  # noqa: BLE001
        return 599, str(exc).encode()


def mint(secret: str, email: str) -> str:
    import jwt

    return jwt.encode({"sub": f"dev:{email}", "email": email, "name": email.split("@")[0], "exp": int(time.time()) + 3600}, secret, algorithm="HS256")


def fill(path: str, ids: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: ids.get(m.group(1), str(uuid.uuid4())), path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--secret", default="change-me-dev-only")
    a = ap.parse_args()
    spec = json.loads(call(a.base, "GET", "/openapi.json")[1])
    ops = [(m.upper(), p) for p, v in spec["paths"].items() for m in v if m in ("get", "post", "put", "patch", "delete")]
    stamp = int(time.time())
    me, other = mint(a.secret, f"sweep-{stamp}@example.com"), mint(a.secret, f"sweep-other-{stamp}@example.com")
    call(a.base, "GET", "/me", me)
    call(a.base, "GET", "/me", other)
    st, raw = call(a.base, "POST", "/projects", me, {"name": f"Sweep {stamp}"})
    pid = json.loads(raw)["id"]
    ids = {"project_id": pid}
    failures: list[str] = []
    seen = {"401-ish": 0, "ok": 0, "4xx": 0}

    for method, path in ops:
        if (method, path) in SKIP:
            continue
        url = fill(path, {})
        body = {} if method in ("POST", "PUT", "PATCH") else None
        # 1. no credentials
        if (method, path) not in PUBLIC:
            code, _ = call(a.base, method, url, None, body)
            if code >= 500 or 200 <= code < 300:
                failures.append(f"[no auth] {method} {path} -> {code}")
            else:
                seen["401-ish"] += 1
        # 2. signed in: random ids, empty body, then a junk body
        for payload in ([body] if body is None else [{}, {"junk": "x" * 50, "smiles": 12345, "name": None}]):
            code, resp = call(a.base, method, url, me, payload)
            if code >= 500:
                failures.append(f"[5xx] {method} {path} body={json.dumps(payload)[:40]} -> {code} {resp[:140]!r}")
            elif 200 <= code < 300:
                seen["ok"] += 1
            else:
                seen["4xx"] += 1
        # 3. another user against a real project: the project's own sub-resources must look absent
        if "{project_id}" in path and method == "GET":
            code, _ = call(a.base, method, fill(path, ids), other)
            if code not in (404, 403, 422):
                failures.append(f"[isolation] {method} {path} as another user -> {code} (expected 404)")

    print(f"{len(ops)} operations | refused without sign-in: {seen['401-ish']} | answered 2xx: {seen['ok']} | answered 4xx: {seen['4xx']}")
    for f in failures:
        print("FAIL", f)
    print("RESULT:", "PASS" if not failures else f"{len(failures)} problem(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
