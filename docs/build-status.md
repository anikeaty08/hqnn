# Build status (living ledger)

What is built, how it was verified, and what is left. Updated at the end of every phase.
Deployment (AWS apply, Cognito wiring, live SES/Batch) is out of scope for this pass; the 3D molecule
viewer (3Dmol.js) is researched and deferred until it is picked up.

| Phase | Scope | Status | Evidence |
|---|---|---|---|
| 0 · Model | Regularised selection → 5-member quantum ensemble + classical twin → DB registration → API serves real predictions → IBM hardware check | selection done (winner `deep`: angle map, 4 layers, √-label task weighting; +5.6 % mean relative gain over the baseline, mean val ROC-AUC 0.786); final ensemble training | `backend/results/training/selection.json`, `logs/` |
| 1 · Projects layer | Project instructions + knowledge, chats grouped by project, project-scoped memory, Discovery uses the same context; UI (Assistant tab, grouped history, move/rename, memory settings) | backend verified; UI built, browser-verified in part (project knowledge used in a project chat, all project tabs render, memory settings) | `tests/test_project_ai.py`; browser run 2026-10-10 |
| 2 · Agent tools | 15 tools: project overview, ranked results, job results, project knowledge search; RDKit descriptors, constraint checks, standardisation, substructure + similarity search; ChEMBL, UniProt, RCSB PDB, live PubMed; model card, quantum vs classical | backend verified (external APIs faked in tests, live endpoints checked by hand) | `tests/test_toolkit.py` |
| 3 · Agent harness | `update_plan` task list streamed live and stored with the answer; every tool call traced (args, result, time); run-details view; dropped model connections retried | backend verified; UI built, browser check pending | `tests/test_toolkit.py`, `tests/test_ask.py` |
| 4 · Usage meter | Every model call recorded by source (ask, relevance, discovery); rolling 24 h cap + optional monthly allowance shared by both agents; Settings meter with 30-day history | backend verified; UI built, browser check pending | `tests/test_usage.py` |
| 5 · Memory | mem0 library behind the memory API (`MEMORY_BACKEND=mem0`, local Docker default): pgvector on our Postgres, fastembed locally / Titan in AWS; scopes, ownership and user controls unchanged; `migrate` command copies native facts | backend verified; live smoke test against Postgres + Claude passed. Known: mem0 sometimes adds a newer fact beside an older one instead of updating it; its extraction tokens are not yet metered | `tests/test_memory_mem0.py` |
| 6 · Literature | `python -m app.literature seed/add/count`; every live PubMed search grows the index in the background; no automatic web fallback, the model chooses | built and tested; index not seeded yet (waiting for the user's literature list) | `tests/test_literature.py` |
| 7 · Notifications | Email when a long job finishes: branded HTML + text template; console, SMTP, Resend and SES backends; per-user switch in Settings; `EMAIL_BACKEND=none` turns it off platform-wide | backend verified; Settings toggle built, browser check pending | `tests/test_email.py` |
| 8 · Redis | Shared cache (lookups, predictions keyed by model version; ElastiCache Valkey in Terraform) and API + sign-in rate limits shared across API tasks (atomic sliding window) | done; rate limits verified against a real Redis | `tests/test_cache.py`, `tests/test_ratelimit.py` |
| 9 · Structure | Large frontend pages split into component folders with shared context | Ask AI and Project pages done | `frontend/src/components/{ask,project,settings}/` |

Also: models promoted outside the Quantum Lab are registered in `ml_models` at start-up (`python -m app.ml.register`), and prediction runs now link to the model that actually produced them (`tests/test_register.py`).

Full backend suite at the last full run: 447 passed, 3 skipped (later phases ran their own suites green).

Done earlier: password accounts + revocable sessions + local-time greeting (`tests/test_auth.py`),
Thinking steps stored with each answer + cross-tab sync (`tests/test_ask.py`).

## Final verification pass (2026-10-10)

Everything below was run against the live stack (API + worker + Postgres + Redis + the trained models).

| Check | Result |
|---|---|
| Production models serving | `hqnn` and `hqnn-classical`: 47 endpoints, confidence, classical twin; Quantum Lab lists both |
| API sweep (`scripts/api_sweep.py`) | 110 operations: none answer without sign-in, no server errors on junk input, no cross-project reads |
| Live flows (`scripts/live_flows.py`) | predict, cache, Quantum Lab, Studio on the worker: pass |
| Agent journeys (`scripts/agent_journeys.py`) | 20/20 over the real WebSocket |
| Predict journeys in the browser | 10/10 (aspirin, caffeine, sodium oxide, typo, gibberish, bad SMILES, salt, huge molecule, empty input) |
| Agent UI in the browser | multi-step plan, tool steps, Run details, usage meter, alert toggle, memory: pass |
| Project tabs, project chat, history, memory settings | pass |
| IBM hardware | ran on `ibm_fez` (16 molecules, 4,000 shots): classification agreement 89.8% |

Found and fixed during this pass: memory failing for the non-root container user; reads right after a write
seeing old data (commit now precedes the response); the usage meter reading 0% (streamed calls were not
metered); a narrated plan shown as the final answer when it named "BACE1"; two-part questions answered
half-way; restoring an unknown Trash type returning 500; "nearest drugs" from a 48-entry hand list
(now DrugCentral, 4,029); unscorable molecules (sodium oxide) shown as a report of zeros.

Not in scope: AWS deployment, Cognito wiring, the 3D viewer, the literature seed (waiting for the user's list).
