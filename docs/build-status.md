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
| 5 · Memory | mem0 library behind `MemoryService` (project scope, user controls unchanged) | todo | |
| 6 · Literature | PubMed ingestion into the RAG index (live PubMed search is done in phase 2); no automatic web fallback, the model chooses | todo | |
| 7 · Notifications | Email on job completion (SES backend, local console/SMTP backend) | todo | |
| 8 · Redis | Shared cache (done: lookups, predictions keyed by model version, ElastiCache in Terraform); shared rate limits across API tasks | cache done | `tests/test_cache.py`, `infra/terraform/cache.tf` |
| 9 · Structure | Large frontend pages split into component folders with shared context | Ask AI and Project pages done | `frontend/src/components/{ask,project,settings}/` |

Full backend suite at the last check: 447 passed, 3 skipped.

Done earlier: password accounts + revocable sessions + local-time greeting (`tests/test_auth.py`),
Thinking steps stored with each answer + cross-tab sync (`tests/test_ask.py`).
