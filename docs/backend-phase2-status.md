# Backend Phase 2 Completion Ledger

Working acceptance inventory for the user's request to finish and verify the backend through
Phase 2. Product requirements are derived from `docs/design/*.md`; this ledger is a progress record,
not a replacement spec. `README.md` is intentionally out of scope for edits.

## Acceptance groups

| Group | Required observable behavior | Current evidence | Status |
|---|---|---|---|
| Persistence and API foundation | ORM models, migrations, auth, project membership, ownership, errors, health | PostgreSQL upgrade/downgrade/re-upgrade; immutable prediction trigger test; full API regression | Verified |
| Predict and constraints | RDKit baseline, model-backed prediction, evidence/history, constraints and re-run | Full backend suite including prediction and chemistry tests | Verified |
| Uploads, screening, jobs | Secure upload/validation, idempotent screening, progress, checkpoint/retry/cancel | Full backend suite; export and authorization integration cases | Verified |
| Generative Studio | Scratch, seed and scaffold jobs; validation, constraints, uncertainty, novelty, lineage | Full backend suite plus scaffold-preservation/generation tests | Verified |
| Docking and rendering | Target/PDB docking, persisted poses/contacts, render jobs and signed assets | Full backend suite plus metadata, PDB, SDF, PNG, MP4 export API tests | Verified |
| Quantum Lab | Circuit preview, classical comparison, sweeps, hardware approval, promotion gate | Full backend suite including target-linked experiments and ML tasks | Verified |
| Ask AI and Discovery | Read-only Ask tools/guardrails; plans, approvals, budget, parked jobs, reports | Full backend suite including Ask, Discovery, and realtime tests | Verified |
| Workspace | Sharing/roles, target aggregate, comments, board/history/lineage, trash/audit, exports | Full backend suite; target workspace aggregates dockings/generations/experiments; exports are access-scoped | Verified |
| Runtime and operations | Docker API/worker startup, DB migration, configuration, health and repeatable run/test commands | All Compose profiles build and parse; fresh isolated Compose API/CPU worker startup; migration and health checks; full backend suite | Verified locally |
| Retrosynthesis | Authenticated, project-scoped API, input validation, idempotent jobs, isolated worker, durable results | Fresh authenticated HTTP submission through Redis and the isolated AiZynthFinder worker; result fetched from Postgres-backed job API (14 routes, solved) | Verified locally; AWS deploy not performed |
| AWS heavy-job orchestration | Durable heavy SQS delivery, one Batch job per persisted job ID, safe duplicate delivery, retries/checkpoint recovery | Lambda dispatcher unit tests, Batch one-shot runner unit test, Terraform validate; no AWS apply or live Batch run | Implemented; cloud runtime not deployed |

## Known scope boundaries from the design

- Webhooks and a rendered Evidence Graph UI are explicitly deferred past v1 in
  `docs/design/research-workspace.md`; they are not silently counted as completed backend work.
- A freeform circuit editor is explicitly out of scope in `docs/design/quantum-lab.md`.
- Retrosynthesis is submitted through `POST /retrosynthesis`; results use the normal authenticated
  `GET /jobs/{id}` API. The isolated retro image bundles AiZynthFinder's public policy/stock data at
  image build time (the AWS private subnets intentionally have no public egress). Docker persists
  those files in a named volume. Its pinned RDKit version is isolated from the main chemistry image.
  A fresh API-to-Redis-to-worker-to-Postgres route search completed locally; no cloud deployment was
  performed.
- Heavy work is delivered through SQS to a small Lambda dispatcher, which submits one AWS Batch
  one-shot task carrying the persisted job UUID. The worker claims the row atomically, records
  dispatch/heartbeat timestamps, tolerates duplicate Batch submissions, and releases its claim on
  interruption so Batch can retry from the last saved checkpoint. Terraform validates, but AWS IAM,
  VPC connectivity, actual Spot interruption, and live SQS-to-Batch behavior still require a
  deployment acceptance test.
- No deployment or model retraining was performed. The existing trained model artifacts were not
  modified; an opt-in Docker heavy-worker profile is defined for Torch/PennyLane training jobs.
  The heavy image was built and its actual Blender CPU still/turntable render plus ffmpeg encoding
  were smoke-tested. CUDA was unavailable on this laptop, so GPU execution remains unverified.

## Verification record

- Full backend suite in a disposable Docker test container against the current source: **364 passed,
  2 skipped**; includes the Redis queue contract against disposable Redis and the concurrent first
  signin regression test.
- PostgreSQL migration smoke: fresh upgrade to `0003`, prediction immutability trigger test, downgrade
  to `0001`, and re-upgrade to head all passed in an isolated disposable container.
- Compose configuration parses with every profile enabled. API, CPU-worker, heavy/Phase-1, and retro
  images built successfully. A real isolated Compose run migrated PostgreSQL, started a healthy API
  and CPU worker, and returned success from `/health` and `/ready`. A full model-backed retrosynthesis
  request returned a solved result with 14 routes and top score 0.9976. A Blender CPU render and
  ffmpeg MP4 encoding passed in the heavy runtime image.

## Next audit actions

1. Deploy to an isolated AWS environment and verify the complete heavy queue -> dispatcher -> Batch
   path, including IAM/VPC access and Spot retries; no AWS resources were changed in this pass.
2. Validate CUDA rendering/training on a compatible GPU; this laptop's Docker runtime is CPU-only.
   Do not retrain or modify the existing trained model artifacts.
