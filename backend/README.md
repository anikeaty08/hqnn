# Backend

FastAPI + SQLAlchemy 2 + Alembic on Python 3.12, PostgreSQL 16 + pgvector, SQS workers, the OpenAI Agents SDK
(Claude on Bedrock via LiteLLM), RDKit, PennyLane/PyTorch, Blender (bpy). One shared core, two entrypoints:

```
uvicorn app.main:app              # the API (HTTP + the /ws realtime hub)
python -m app.worker --queue cpu  # job worker  (--queue heavy for GPU: training, docking, renders)
python -m app.ml.cli --help       # Phase 1: datasets, curation, benchmark, sweeps, train, promote
```

## Quick start

```bash
cd backend
cp .env.example .env
pip install -e ".[chem,ml,ai,dev]"        # add ,render for Blender (bpy)
docker compose up -d db                    # Postgres 16 + pgvector
alembic upgrade head
uvicorn app.main:app --reload              # AUTH_MODE=dev accepts HS256 tokens signed with DEV_JWT_SECRET
pytest -q                                  # tests run on in-memory SQLite, no AWS needed
```

`STORAGE_BACKEND=local` / `QUEUE_BACKEND=local` run everything without AWS (filesystem + in-memory queue).

## Layout

```
app/
  main.py, worker.py, config.py
  core/        db, security (Cognito JWT / API keys / rate limits), deps (ownership: strangers get 404), errors
  models/      SQLAlchemy models, 4NF (docs/design/data-model.md)
  routers/     one per feature (81 operations) + /ws
  services/    business logic, written once, used by API, workers and agent tools
  jobs/        runner (claim once, chunk, checkpoint, retry/DLQ, park) + one handler per job kind
  realtime/    events (NOTIFY), hub (LISTEN fan-out), protocol
  chem/        RDKit: standardise, descriptors, constraints, upload validation, similarity, conformers
  ml/          PHASE 1: tasks, datasets, curation, splits, features, circuit, model, train, ensemble,
               baselines, benchmark, experiments, registry, inference, cli
  generation/  graph-GA generator, validation gate, round-by-round loop
  docking/     binding-site detection, receptor cleanup, contacts, Vina wrapper
  render/      scene builder, Blender (bpy) script, orchestration (frame batches, ffmpeg)
  agents/      Ask AI + Agentic Discovery on the Agents SDK: tools, guardrails, memory, session, playbooks, engine
  clients/     S3, SQS, Bedrock, PubChem, RCSB, Braket, web search (thin wrappers with retries + timeouts)
alembic/  notebooks/  tests/  Dockerfile  Dockerfile.heavy  docker-compose.yml
../infra/terraform   AWS (private subnets, no NAT, ECS Fargate, Batch Spot GPU, RDS, Cognito, WAF, alarms, budget)
```

## Phase 1 (research core)

```bash
python -m app.ml.cli build --data data --jobs 4          # download → curate → merge → featurise
python -m app.ml.cli benchmark --data data --seeds 5      # the HQNN-vs-classical table
python -m app.ml.cli sweep --data data --param feature_map --preset FEATURE_MAP_ABLATION
python -m app.ml.cli gradvar                              # barren-plateau check
python -m app.ml.cli train --data data --members 5        # deep ensemble → registry candidate
python -m app.ml.cli promote <version>                    # only if it beats production
```

Results so far: [`docs/results/phase1-benchmark.md`](../docs/results/phase1-benchmark.md). Short version: the HQNN
matches its classical twin and does **not** beat tree models on toxicity.

## What is verified, and what is not

Verified by tests that ran (≈330 tests): Phase 1 end to end (curation on real data, splits, HQNN/twin training, benchmark,
registry promotion, hot-reload inference); the job runner (idempotent claim, duplicate delivery, retry → DLQ, cancel,
crash → checkpoint resume, park/wake); realtime (auth, ownership, replay); uploads → validation → screening; constraints;
Discovery gates/budget/no-progress; Ask AI guardrails and flow; a **real Blender render** (still, frame batches, ffmpeg video);
the Agents SDK builds both agents; a **live Claude call** through the SDK/LiteLLM succeeded.

**Not verified in the build environment** (no service available): Alembic against real Postgres/pgvector (the HNSW index
and `LISTEN/NOTIFY` path), Terraform (`terraform validate` not run), Docker builds, AutoDock Vina docking (the wheel needs a
Boost/SWIG toolchain; only the pure preparation code is tested), Amazon Braket hardware, Bedrock, Tavily web search
(blocked by the sandbox proxy), Chemprop, the 26 TDC datasets, and the pooled 47-endpoint model on real data.
CI (`.github/workflows/ci.yml`) runs migrations against a real pgvector Postgres, which will cover the first of these.
