# EntangleBio

**A drug-discovery workspace: predict molecular properties, design new candidates, dock them, and hand a whole task to an AI agent that keeps going until it is done.**

Paste a molecule (or a drug name) and get predictions for 240 properties, each with a confidence label. Set a project goal such as "find brain-penetrant BACE-1 inhibitors", and the assistant can generate candidates, check them against your constraints, shortlist, dock the best ones and report back, using the same tools as the web pages.

> Predictions are screening aids. They are not clinical evidence, and every result page says so.

---

## What it does

| Area | What you can do |
|---|---|
| **Predict** | SMILES or drug name in; 240 properties out with a confidence label, an in-domain warning when the molecule is far from the training data, exact RDKit values, and the nearest approved drugs. |
| **Projects** | A goal, constraints (for example "must pass the blood-brain barrier"), shared members, chats, and memory. Every query checks membership. |
| **Generative Studio** | Generate molecules around a seed, score them against the project constraints, and shortlist the best. |
| **Docking** | Dock shortlisted molecules into a protein structure with AutoDock Vina. Heavy jobs run in the background with visible progress. |
| **AI assistant** | A LangGraph agent with the same tools as the pages. It can take a long task, accept a message mid-run, run in auto mode, and when the daily token allowance runs out it saves its work and resumes by itself. |
| **Workflow** | A button that runs seven standard steps: goal, add, check, shortlist, dock, route, decide. |
| **Account tools** | Export results, a 30-day trash, API keys with an expiry date, an audit trail. |

## The property model

The site serves one trained network family, QDrugNet v2. A stem layer and two residual blocks feed a linear head with one output per endpoint (about 10 million parameters per copy). The input is the molecule as numbers: RDKit descriptors, a 2048-bit Morgan fingerprint, MACCS keys and three hashed count fingerprints. Five copies trained with different seeds are averaged, and the disagreement between them becomes the confidence label.

- 267 endpoints learned, 240 shown (the rest had too few labels or scored too close to chance).
- Held-out score: mean AUROC about 0.80 over 246 classification endpoints; mean Spearman about 0.73 over 17 regression endpoints.
- A molecule whose highest Tanimoto similarity to the training set is below 0.3 is flagged out of domain and its confidence is cut.
- The site keeps a classical and a quantum-circuit variant; they score the same on held-out data.

An average hides spread: some endpoints (BBB penetration, CYP inhibition) are learned well, some are barely above chance.

## Architecture

```
Browser ─► Next.js web app ─► Load balancer + WAF ─► FastAPI (API)
                                                     │  routers → services → tools
                                                     ├─ LangGraph agent (budget → model → tools → inbox → finish)
                                                     ├─ Workflow runner (7 fixed steps)
                                                     └─ SQS queues ─► CPU workers · AWS Batch (docking)
Data: PostgreSQL + pgvector · Redis cache · S3 (files, trained models)
Outside: language-model provider via LiteLLM · PubChem · ChEMBL · UniProt · RCSB · PubMed
```

### Diagrams of the system as built

![Architecture](docs/diagrams/current-architecture.png)

![Data flow, level 0](docs/diagrams/current-dfd-level0.png)

![Data flow, level 1](docs/diagrams/current-dfd-level1.png)

![Data flow, level 2: one agent run](docs/diagrams/current-dfd-level2-agent.png)

![Sequence of a multi-step task](docs/diagrams/current-sequence-agent-task.png)

![Build-test-release loop](docs/diagrams/current-process.png)

The reasoning behind each part is in [`docs/design`](docs/design).

### Earlier design diagrams

These come from the first design pass. Where they differ from the diagrams above (for example they name the OpenAI Agents SDK and a 47-endpoint model), the diagrams above describe the built system.

| Diagram | |
|---|---|
| [User flow](docs/diagrams/user-flow.png) | [Tech stack](docs/diagrams/tech-stack.png) |
| [System architecture](docs/diagrams/architecture.png) | [AWS deployment](docs/diagrams/aws-deployment.png) |
| [Backend architecture](docs/diagrams/backend-architecture.png) | [Database schema](docs/diagrams/database-schema.png) |
| [Job lifecycle](docs/diagrams/job-lifecycle.png) | [Realtime](docs/diagrams/realtime.png) |
| [Agent wiring](docs/diagrams/agent-design.png) | [Agentic discovery](docs/diagrams/agentic-discovery.png) |
| [GenAI architecture](docs/diagrams/genai-architecture.png) | [Generative Studio](docs/diagrams/generative-studio.png) |
| [Quantum Lab](docs/diagrams/quantum-lab.png) | [HQNN model](docs/diagrams/hqnn-model.png) |
| [ML pipeline](docs/diagrams/ml-pipeline.png) | [3D render pipeline](docs/diagrams/render-pipeline.png) |
| [Security](docs/diagrams/security.png) | |

### The agent

- **Loop:** budget check → model call → tools → read new messages → finish or go again.
- **Token cap:** a daily cap per user (500,000 by default). When it is reached the run is saved, a pause is recorded, and it resumes at the stated time.
- **Prompt caching:** for Claude models the system prompt and latest message are marked for caching, and cached tokens count a tenth against the allowance.
- **Guardrails:** off-topic and prompt-injection requests are refused; every number in an answer must trace to a tool result or a citation.

## Repository layout

```
backend/    FastAPI app (app/), workers, Alembic migrations, tests
frontend/   Next.js 14 web app
infra/      Terraform for AWS (ECS Fargate, Batch, RDS, ElastiCache, S3, WAF, alarms)
deploy/     CodeBuild buildspecs for test and container builds
qa/         Live-check and load scripts
docs/       design notes and diagrams
```

## Running it

**Backend** (Python 3.12):

```bash
cd backend
pip install -e .
alembic upgrade head
uvicorn app.main:app --reload
```

It needs PostgreSQL with pgvector and Redis (`backend/docker-compose.yml` starts both), and settings from environment variables (see `backend/app/config.py`), including the language-model provider key. A trained property model folder must be in the configured model storage; without one, predictions show RDKit-computed values only.

**Frontend:**

```bash
cd frontend
npm install
npm run dev
```

**Tests:** `pytest` in `backend/` (542 pass on the deployed version; they run in CodeBuild on every release candidate). RDKit must be installed.

## Deployment

Infrastructure is Terraform in `infra/terraform`. A release is built and tested in CodeBuild, container images get immutable tags, and a change reaches users only after the tests pass. Going back means pointing the service at the previous tag.

## Known limits

- Predictions have not been compared with new laboratory measurements.
- The docking structure is chosen by a text search and is not checked by a structural biologist.
- The assistant depends on an outside language-model service, so its cost and availability are not ours to control.
- The site has not been load-tested with many simultaneous users.
