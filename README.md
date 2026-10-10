# Quantum-Enhanced Drug Discovery Platform

**Hybrid Quantum Neural Networks (HQNN) for de novo small-molecule drug discovery**

A web platform that predicts drug properties with a hybrid quantum-classical model, designs new candidate molecules, docks them into protein targets, renders them in 3D, and runs whole research campaigns through an AI agent that asks before it spends.

The research question sits at the centre of the product: *does an HQNN hold its own against classical models in early-stage drug screening?* Every prediction can be run with the quantum model, a classical model, or both side by side.

> **Status:** phases 1–6 are implemented and tested locally: the research core, the platform API, jobs and realtime, Ask AI, Generative Studio with docking and renders, and Agentic Discovery, with a Next.js frontend for every section in [`frontend/`](frontend/). Projects are the shared layer for both assistants: instructions, knowledge, chats and memory per project. The full multi-task HQNN ensemble and its classical twin are being trained; until they are promoted, predictions show RDKit-computed values only. **Phase 7 (AWS launch) is not done:** Terraform validates but has not been applied. Phase 1 benchmark results are in [`docs/results/phase1-benchmark.md`](docs/results/phase1-benchmark.md); what is built and how it was verified is tracked in [`docs/build-status.md`](docs/build-status.md). **Datasets, training commands, results and the agent's tools are in [`docs/TRAINING.md`](docs/TRAINING.md).** **To learn the whole platform end to end, read [`docs/STUDY.md`](docs/STUDY.md).**

---

## Contents

1. [What the platform does](#1-what-the-platform-does)
2. [Property coverage](#2-property-coverage)
3. [The AI layer](#3-the-ai-layer)
4. [User flow](#4-user-flow)
5. [System design](#5-system-design)
6. [Design notes](#6-design-notes)
7. [Build phases](#7-build-phases)
8. [Known limits](#8-known-limits)
9. [Repository layout](#9-repository-layout)

---

## 1. What the platform does

| Section | What a user does there |
|---|---|
| **Predict** | Draw a molecule, paste SMILES, search a drug name or upload a file, and get a full Molecule Report: scorecard and radar chart, BOILED-Egg plot, drug-likeness rules, ADMET panel, atom-level heatmap, confidence on every number, quantum vs classical side by side, nearest approved drugs, and an interactive 3D view. Every number is checked against a constraint set, with a plain-language reason when it fails, and a known molecule's report shows the measured value alongside the prediction, not just the model's guess. |
| **Batch Screening** | Upload a CSV or SDF, see a validation report before anything runs, then screen thousands of molecules in the background with a live progress bar. Sort, filter and shortlist the results against the same constraint sets used in Predict. |
| **Generative Studio** | A design pipeline, not a button: start from scratch, a seed molecule, or a scaffold; set objectives as hard and soft constraints; watch generation run round by round with a live funnel (generated → valid → passed constraints → scored); compare and shortlist what comes out. |
| **Docking & 3D** | Dock a molecule into a protein target with AutoDock Vina, inspect the pose and contacts, and request a cinematic Blender render: an HD still and a turntable video. |
| **Quantum Lab** | Configure a circuit (feature map, qubit count, depth) and preview it, train on a simulator, a noisy simulator or real quantum hardware, always next to a classical baseline, sweep a parameter across a range to produce an ablation study, and promote a model only if it beats the one in production. |
| **Projects & Sharing** | Shared or solo projects with roles, comments on any result, side-by-side comparison, AI-written PDF reports, read-only share links, a REST API with keys, job alerts, an activity history and a 30-day Trash. |
| **Research Workspace** | Protein targets as first-class objects, a molecule funnel (new → screened → shortlisted → docked → lead), and the Discovery Board — a kanban view for dragging candidates through that funnel. |
| **Agentic Discovery** | State a research goal. The agent proposes a plan with time and cost per step, runs it as a tracked campaign, stops for approval before anything expensive, and finishes with a research report. |
| **Ask AI** | Available on every result rather than as a panel on every page. It already knows which molecule, job, chart, target or pose you are looking at. |

---

## 2. Property coverage

Every Molecule Report carries **100+ values**. The HQNN multi-task model covers 47 learned endpoints; classical models add a curated ToxCast panel; RDKit computes the rest exactly.

| Category | Endpoints | Produced by |
|---|---|---|
| **Physicochemical** | MW, LogP, LogD, TPSA, HBD, HBA, rotatable bonds, molar refractivity, ring counts, formal charge, fraction Csp3 | RDKit (computed) |
| **Drug-likeness** | Lipinski, Ghose, Veber, Egan, Muegge, lead-likeness, QED, synthetic accessibility, PAINS and Brenk alerts | RDKit filter catalogs |
| **Absorption & distribution** | Caco-2, HIA, P-gp, F20%, PAMPA, BBB, plasma protein binding, VDss, BOILED-Egg | HQNN + classical |
| **Metabolism** | CYP1A2, 2C9, 2C19, 2D6, 3A4 — substrate and inhibitor | HQNN + classical |
| **Excretion** | Hepatocyte and microsomal clearance, half-life | HQNN + classical |
| **Toxicity** | Tox21 (12 assays), ClinTox, hERG, AMES, DILI, LD50 and toxicity class, carcinogenicity, skin reaction, curated ToxCast panel | HQNN + classical |
| **Bioactivity & binding** | BACE-1 and HIV inhibition, BACE pIC50, Davis and KIBA kinase affinity | HQNN + classical |

**The five properties assigned in the brief** — toxicity, solubility, bioactivity, drug-likeness and binding affinity — get the formal HQNN-vs-classical study: scaffold split, five seeds, ablations, small-data runs and noise tests. See [`docs/design/hqnn.md`](docs/design/hqnn.md).

---

## 3. The AI layer

The AI is two agents that share one wiring, not one chat box on every page.

| | **Ask AI** | **Agentic Discovery** |
|---|---|---|
| Where it lives | On a result: a molecule, job, chart or docked pose | Its own section |
| How long it runs | Seconds | Minutes to hours |
| What it can do | Read only: predict, explain, look up, search | Reads, plus starts real jobs |
| How it runs | A streamed request | A background job that survives a closed tab |
| What keeps it safe | It cannot write anything | Approval gates, a budget cap per run, playbooks |

Both are built on the **OpenAI Agents SDK**, running **Claude on Amazon Bedrock** through the SDK's LiteLLM adapter. Switching to a GPT model is a one-line change. Capabilities:

- **Context-aware** — Ask AI receives the subject on screen, so "why is this toxic?" needs no setup.
- **Real tool calling** — the agents call the same services as the website, so every number comes from our models, not the language model.
- **Result analysis** — explain patterns, compare candidates, summarise experiments.
- **Literature and web search** — RAG over PubMed abstracts in pgvector (grown by every live PubMed search), live PubMed, plus a web search tool the model may choose; every claim is cited.
- **Science databases** — measured potencies from ChEMBL, target biology from UniProt, structures from the RCSB PDB, labelled as measured rather than predicted.
- **Projects as context** — each project carries instructions and a knowledge library that both agents use, with its chats grouped inside it.
- **Long-term memory** — facts about the user's work are recalled across threads; facts learned in a project stay in that project, and the user can edit, delete or switch memory off.
- **Visible work** — the agent keeps a task list for multi-step questions, and every answer has a trace of the tools it ran, their inputs and their timing.
- **Workflow tracking** — Discovery shows its plan as a live checklist with step results as they arrive.
- **Human approval gates** — anything slow or paid stops and asks first: large screening, generation, docking, quantum hardware.
- **AI Research Report** — a finished campaign becomes a structured report where every number links to the step that produced it.

Details: [`docs/design/ai-agents.md`](docs/design/ai-agents.md).

---

## 4. User flow

![User flow](docs/diagrams/user-flow.png)

| Colour | Meaning |
|---|---|
| Blue | Main section, reached from the Dashboard |
| White | A screen or step the user acts on |
| Orange, dashed | Background job: the user can leave and is notified when it finishes |
| Green | Key result screen |
| Red | Approval gate |
| Purple band | Ask AI, available on every result |

Sections link through actions rather than separate paths: every candidate in the Studio opens the same Molecule Report as Predict, and "Optimise" on a report opens the Studio seeded with that molecule.

---

## 5. System design

### 5.1 Architecture

How the parts talk: one FastAPI codebase runs both as the API and as the workers, with SQS between them.

![System architecture](docs/diagrams/architecture.png)

### 5.2 Backend architecture

One shared core imported by two entry points. Routers and middleware on the API side, a poll loop and job handlers on the worker side, and a single service and repository layer underneath, so business logic is written once.

![Backend architecture](docs/diagrams/backend-architecture.png)

### 5.3 AWS deployment

Amplify for the frontend, ECS Fargate for the API and CPU workers, AWS Batch on Spot for heavy jobs, RDS in a private subnet, and no NAT Gateway. Services authenticate with IAM roles; no keys live in code.

![AWS deployment](docs/diagrams/aws-deployment.png)

### 5.4 Tech stack

![Tech stack](docs/diagrams/tech-stack.png)

### 5.5 Realtime

One WebSocket per browser tab carries agent tokens, Discovery plans and approvals, job progress, and edits — in both directions. Workers send a Postgres `NOTIFY`; every API task `LISTEN`s and forwards to the sockets it holds. Nothing polls. Details: [`docs/design/realtime.md`](docs/design/realtime.md).

![Realtime communication](docs/diagrams/realtime.png)

### 5.6 Background job lifecycle

Claimed once, checkpointed in chunks, retried from the last checkpoint, and moved to a dead-letter queue after the third failure. Details: [`docs/design/jobs.md`](docs/design/jobs.md).

![Job lifecycle](docs/diagrams/job-lifecycle.png)

### 5.7 Database schema

PostgreSQL normalised to 4NF. Molecules are stored once, predictions are one row per property, jobs are a supertype with per-kind detail tables, and edits, deletes and agent actions are all kept as history. Details: [`docs/design/data-model.md`](docs/design/data-model.md).

![Database schema](docs/diagrams/database-schema.png)

### 5.7a Generative Studio

Start from scratch or a seed, objectives as a shared constraint set, generation reported round by round, a validation gate before anything is scored, and the handoff into comparison, the Discovery Board, docking and the agent. Details: [`docs/design/generative-studio.md`](docs/design/generative-studio.md).

![Generative Studio](docs/diagrams/generative-studio.png)

### 5.7b Quantum Lab

Parameterised circuit config with a rendered preview, the same approval-gate pattern as Discovery for real-hardware runs, a classical baseline trained automatically alongside, and sweeps — the actual mechanism behind the ablation studies in `hqnn.md`. Details: [`docs/design/quantum-lab.md`](docs/design/quantum-lab.md).

![Quantum Lab](docs/diagrams/quantum-lab.png)

### 5.8 HQNN model

A classical encoder, an 8-qubit variational circuit, a shared trunk, and six multi-task heads covering 47 endpoints. The classical baseline swaps only the circuit, so the comparison is like for like.

![HQNN model](docs/diagrams/hqnn-model.png)

### 5.9 ML pipeline

From public dataset to production model: curation, scaffold split, featurisation, training, evaluation over five seeds, MLflow tracking, and promotion only when a model beats the current one.

![ML pipeline](docs/diagrams/ml-pipeline.png)

### 5.10 GenAI architecture

Ask AI's request path, and the Generative Studio's closed optimisation loop that Discovery can also drive.

![GenAI architecture](docs/diagrams/genai-architecture.png)

### 5.11 Agent wiring

How an agent is put together on the OpenAI Agents SDK: the definition, the run loop, the tools, two memory layers, guardrails, and hooks. Both agents share this file.

![Agent wiring](docs/diagrams/agent-design.png)

### 5.12 Agentic Discovery

A research goal becomes a plan, the plan becomes rows in the database, and a step loop runs it with approval gates and a budget cap until it can write the report.

![Agentic Discovery](docs/diagrams/agentic-discovery.png)

### 5.13 3D render pipeline

RDKit builds the 3D conformer, headless Blender renders a still and a turntable on a Spot GPU instance, and the files land in S3.

![Render pipeline](docs/diagrams/render-pipeline.png)

### 5.14 Security

Every request passes Cognito, the WAF, JWT verification and an ownership check before a service runs. Data is encrypted at rest, files are served through short-lived presigned URLs, and AI actions are guarded and audited. Details: [`docs/design/security.md`](docs/design/security.md).

![Security](docs/diagrams/security.png)

---

## 6. Design notes

The diagrams show the shape of the system. These notes record the decisions behind it, the edge cases, and the rules the code has to follow.

| Note | Covers |
|---|---|
| [Upload validation](docs/design/upload-validation.md) | How a CSV or SDF goes from upload to a validated, confirmed screening job |
| [AI agents](docs/design/ai-agents.md) | Ask AI and Agentic Discovery: tools, approvals, budgets, playbooks, memory, guardrails |
| [Constraints](docs/design/constraints.md) | The shared hard/soft constraint system behind Predict, Batch Screening and Generative Studio |
| [Predict and evidence](docs/design/predict-and-evidence.md) | The full Predict flow, separating prediction from evidence (model / literature / experimental), uncertainty |
| [Generative Studio](docs/design/generative-studio.md) | Starting modes, objectives, round-by-round generation, structural validation, lineage |
| [Quantum Lab](docs/design/quantum-lab.md) | Circuit configuration, training runs, sweeps for ablation studies, promotion |
| [Research workspace](docs/design/research-workspace.md) | Shared projects, targets, the molecule funnel, the Discovery Board, comments |
| [Data model](docs/design/data-model.md) | Normalisation to 4NF, history, soft delete, audit, retention |
| [Realtime](docs/design/realtime.md) | The WebSocket protocol, event list, fan-out, reconnect and replay |
| [Jobs](docs/design/jobs.md) | Job lifecycle, idempotency, retries, cancellation, Spot checkpoints, cost |
| [HQNN](docs/design/hqnn.md) | Model design, tasks, the benchmark protocol and what counts as a result |
| [Security](docs/design/security.md) | Auth, data protection, AI safety, accountability |

---

## 7. Build phases

Built by one developer, in an order where each phase is usable on its own and the brief's core requirement is done first.

| Phase | Scope | Done when |
|---|---|---|
| **1. Research core** | Datasets, curation, scaffold splits, featurisation, multi-task HQNN, classical baselines, benchmark notebooks | The HQNN-vs-classical results table exists for all five assigned properties |
| **2. Platform core** | FastAPI, auth, projects with roles, the constraint system, Predict and the Molecule Report, Quantum Lab (single runs), model registry | A user can predict a molecule against a constraint set and train a circuit from the website |
| **3. Jobs & realtime** | SQS workers, the WebSocket hub, Batch Screening with upload validation, targets, the molecule funnel, history and Trash | 1,000 molecules uploaded, validated, screened and moved through the funnel in one job, with live progress |
| **4. Ask AI** | Agent wiring, read-only tools, literature RAG, web search, memory, guardrails | Ask AI answers about the result on screen with real tool results and citations |
| **5. Studio, docking, 3D** | Generator and optimiser (scratch and seed modes), Vina docking, pose viewer, Blender render jobs, the Discovery Board | A goal-driven run returns ranked candidates; a top candidate is docked, rendered, and dragged through the board |
| **6. Agentic Discovery** | Playbooks, plan and step tables, approval gates, budget cap, workflow tracker, research report | A goal runs end to end, pauses for approval, and produces a report |
| **7. AWS launch** | Terraform, CI/CD, monitoring, budget alerts | Public URL on AWS |
| **Later** | Scaffold-constrained generation, quantum-experiment sweeps, comments, webhooks, a rendered evidence graph | Each ships once its phase-7 foundation is stable |

Ask AI comes before Discovery on purpose: it is cheap, it exercises every tool Discovery will need, and it is useful from day one.

---

## 8. Known limits

- **The HQNN may not beat XGBoost or a GNN on raw accuracy.** Quantum machine learning on today's simulators rarely does. The study is framed around parameter efficiency, the small-data regime and noise behaviour, and results are reported as they come out.
- **Simulation cost doubles with every qubit**, so the circuit uses 8 qubits with features compressed to fit.
- **Real quantum hardware is for small demonstration runs only**, because of queue times and cost.
- **Agentic Discovery composes known playbooks** rather than inventing open-ended plans, because open-ended planners loop and overspend.
- **Predictions are screening aids, not clinical evidence.** Every report says so.

---

## 9. Repository layout

```
backend/      FastAPI API + workers, Phase 1 research core (app/ml), tests  — see backend/README.md
infra/        Terraform for AWS
docs/
  diagrams/   system design diagrams (PNG and SVG)
  design/     design notes — the decisions behind the diagrams
  results/    benchmark results (Phase 1)
README.md     this document
```
