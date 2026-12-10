# Backend QA report (manual end-to-end, fresh DB hqnn_qa, local auth, redis queue)

Scripts: qa\*.py (a1 auth/projects, b1/b2 predict+constraints, c1/c2 uploads, d2 jobs, e1 studio, f1-f3 docking, g1 ask, g2/g3 discovery, h1 quantum, i1 exports/misc, j1/k1 IDOR+regression).

## Bugs, ranked (all re-verified against HEAD 53f6304 by k1.py)
1. CRITICAL - workers cannot start. backend/app/jobs/runner.py:309 `run_forever` is indented under module-level `wake_parent_step` (line 291) instead of class JobRunner. `python -m app.worker` dies with AttributeError: 'JobRunner' object has no attribute 'run_forever'; no job ever runs. (I patched only my WSL scratch copy to continue testing.)
2. HIGH - IDOR in POST /predict: app/routers/predict.py:54 + services/predictions.py:154-209 never call require_project. Any user can pass someone else's project_id and (a) plant molecules/runs on the victim's board (verified), (b) pass a victim's constraint_set_id and read their rule limits in the response (verified).
3. HIGH - DELETE /me works with an API key (routers/health.py:72). A leaked key deletes the account and all owned projects. Also earlier run: API key could mint further keys (survive revoke of parent); this was fixed/401 in latest code (R9b PASS), delete still open.
4. HIGH - editor (non-owner) can restore a trashed project: services/projects.py:129-137 restore() has no role check; _load_trashable uses _role_ignoring_delete for projects (any membership incl. unaccepted invitee, viewer). Repro: owner trashes project, editor POST /projects/trash/project/{id}/restore -> 204.
5. HIGH - Docking is broken end-to-end: (a) 1HSG: `TypeError: Vina.set_receptor() got an unexpected keyword argument 'rigid_pdbqt_string'` (app/docking/vina.py:85, vina 1.2.7); (b) 1M17 (EGFR): mk_prepare_receptor fails on alt-locs (A:751, A:831) and the error text is empty because meeko prints to stdout but code reports stderr[-300:] (vina.py:59-62); (c) 3ERT: meeko template mismatch on PRO. Also meeko 0.8 needs gemmi which pyproject `chem` extra does not list. Render still "succeeds" when given a failed docking run.
6. HIGH - Concurrent identical requests give 500: JobService.create (services/jobs.py:84) `self.db.expunge(job)` raises InvalidRequestError after the savepoint rollback already expunged it. Hits idempotent generation/retrosynthesis/upload-confirm double-submit: 3-5 of 6 parallel calls return 500 (the feature added in the last commit). Same family: MoleculeService.get_or_create (services/molecules.py:48) PendingRollbackError on concurrent first-sight of a molecule (1 of 10-12 parallel /predict = 500).
7. MEDIUM - Unhandled 500s (plain-text "Internal Server Error", connection reset on keep-alive): POST /predict with unknown project_id (FK violation) or unknown constraint_set_id; POST /constraints with unknown property_key (services/constraints.py:38 FK); POST /quantum/sweeps with non-numeric values (quantum.py:172-176); NUL char in project name (any text field to Postgres).
8. MEDIUM - Stereochemistry is destroyed: L- and D-alanine standardise to the same `CC(N)C(=O)O`, same InChIKey/molecule id (chem/standardize.py:35 TautomerEnumerator.Canonicalize strips stereo). Enantiomers cannot be stored or predicted separately.
9. MEDIUM - Discovery: pausing a run in awaiting_plan_approval then resuming sets status "running" with no job; steps stay pending forever and approve now answers 409 "run is running" (discovery.py control(), ~line 138-145). Run is stuck.
10. MEDIUM - Failed deterministic jobs are retried 3x with backoff: a docking/quantum job that fails for a missing dependency/file takes ~240 s to show "failed" (max_attempts=3, no non-retryable class).
11. MEDIUM - Ask AI literature answer returned citations=[] although search_literature/pubmed tools ran and the answer lists papers. "Remember that ..." in chat is acknowledged by the assistant but nothing stored (regex-only extractor, agents/memory.py:25-33; "favourite protein target is", "I always work with" not matched), so recall in a new chat fails.
12. MEDIUM - Per-IP sign-in/sign-up limit trusts client X-Forwarded-For (routers/auth.py:39): rotating the header bypasses the 30/min IP limit (40 spoofed tries all 401). Per-email limit (10/min) still holds. Conversely a per-email limit lets anyone lock a victim out by 10 bad logins/min.
13. MEDIUM - Revoked API key / logged-out token keeps a working WebSocket for up to ~25 s (revocation only re-checked on the 25 s ping, ws.py ping_loop); measured 25.1 s and 24.1 s, socket answered commands in between.
14. LOW/MEDIUM - Local upload endpoint: signature does not cover max_bytes (access.py local_upload / LocalStorage.presign_post): tampered max_bytes=999999999999 accepted (204). Dev-only backend, but the size cap is bypassable.
15. LOW - Wrong status codes: GET /predict/runs/{unknown or other user's}/rerun -> 409 Conflict (predictions.py:258, should be 404); POST /generation/from-failed with unknown molecule -> 201; POST /quantum/estimate on a project you are not in -> 200; mixed error envelopes (FastAPI {"detail":[...]} vs {"error":{...}}).
16. LOW - Multi-line SMILES ("CCO\nCCN") and "CCO CCN" silently truncate to the first token; empty/whitespace/4000-C SMILES give "could not compute an InChIKey". Discovery accepts off-topic/injection goals and returns a report plan (no relevance gate). GET /playbooks "report" description is empty. Security headers lack CSP/X-Frame-Options; /docs public (local env). Retrosynthesis jobs sit "queued" forever with no retro worker (needs AIZYNTH_CONFIG) with no user-facing warning.
17. LOW - Exports: screening has no PDF (422), report has no CSV, docking sdf 404 on a failed run; spec in task expected csv/sdf/pdf broadly.

## Per-feature table
| Feature | Result | Notes |
|---|---|---|
| health/ready | PASS | |
| signup/login/wrong pw/enumeration/brute-force | PASS | XFF bypass (bug 12) |
| sessions list/revoke/revoke-others, pw change | PASS | |
| logout invalidates token (HTTP) | PASS | WS lingers 24 s (bug 13) |
| API keys create/use/revoke | PASS w/ FAIL | DELETE /me with key (bug 3) |
| share links (project/molecule/report) | PASS | revoke, expiry, outsider denied OK |
| projects/members/roles/invite/accept/viewer limits/404 for outsiders | PASS | |
| comments/activity/knowledge/targets/board/export | PASS | |
| trash/restore | FAIL | bug 4 |
| predict (valid, salts, invalid, empty, huge, concurrent) | FAIL | bugs 2, 6, 7, 8 |
| molecule search / standardise | PASS | PubChem reachable |
| constraints presets/evaluate/create | FAIL | unknown property 500 (bug 7), leak via predict (bug 2) |
| uploads (valid, bad, wrong column, empty, 6000-row job path, oversize, signature) | PASS | tampered max_bytes (bug 14); needs worker (bug 1) |
| screening reapply, batch screening job | PASS (with workers patched) | |
| jobs list/estimate/cancel/retry/quota (4 cap) | PASS | idempotency concurrent FAIL (bug 6) |
| notifications | PASS | |
| exports csv/sdf/json/pdf | PASS partial | bug 17; CSV formula injection neutralised |
| Generative Studio generation/from-failed | PASS | scaffold constraint respected, candidates valid |
| retrosynthesis | NOT TESTABLE | no aizynthfinder/AIZYNTH_CONFIG; job stays queued |
| docking | FAIL | bug 5 |
| render (blender) | PASS | PNG produced, signed URL works (turntable video not tried) |
| Quantum Lab preview/estimate/models/validation | PASS | |
| Quantum run/promote/sweep results | NOT TESTABLE | run fails: data/prepared/molecules.csv.gz missing (needs `python -m app.ml.cli build`) |
| Ask AI relevance/tools/trace/off-topic/injection/long chat/session isolation | PASS | citations empty (bug 11); WS cap 3 chats and 240/min limit OK |
| Memory CRUD/isolation/toggle | PASS | auto-learn from "remember" FAIL |
| Agentic Discovery propose/approve/step-approve/pause/resume/stop/budget/report PDF | PASS | resume bypass stuck (bug 9); real-hardware approval not exercised (AWS) |
| playbooks, usage | PASS | |
| API rate limiting (120/min, Retry-After) | PASS | |
| odd input (unicode, 1-2 MB bodies, malformed JSON, concurrency) | PASS | NUL char 500 |
| account deletion | PASS | token, key, share link invalidated |

## Not tested
Real quantum hardware (AWS Braket, off limits), retrosynthesis, quantum training/promote/sweep results (no prepared dataset), docking success path and docking exports (blocked by bug 5), render turntable video, email alerts, 30-day trash purge, S3/SQS/Cognito modes.