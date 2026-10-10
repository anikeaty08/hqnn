# EntangleBio: the study guide

A complete walk through the platform, from "what is a molecule" to "which function runs when I click Run prediction". It is written so that someone who has never seen the code can learn the whole flow, in order, and then use the later chapters as a reference.

Everything here describes the code as it is in this repository on the branch `changes/backend-scaffold`. File paths are given so you can open each one. Where the code and an older design note disagree, **the code is what this guide follows**, and the difference is called out.

---

## How to use this guide

**If you have one evening:** read Part 1 (the science primer), Part 2 (the big picture), Part 5 (one Predict request, step by step) and Part 9 (the AI layer). That is the core.

**If you have a week:** read it front to back, and after each part do the "Try it" boxes. They are short commands you can run against the local stack.

**If you are about to change something:** use the table of contents to jump to the feature, then read "Where it lives" and "What can go wrong" for that feature.

### Conventions

- `backend/app/...` paths are relative to the repository root.
- A **service** is a class in `backend/app/services/` that holds business logic. A **router** is a file in `backend/app/routers/` that only turns HTTP into service calls. Keep that split in mind: *routers are thin, services are where the rules live.*
- "The user" is a signed-in person. "A project" is a workspace that holds molecules, targets, runs and chats.
- Code is quoted in blocks; the quotes are short and are there to anchor an explanation, not to replace opening the file.

### Table of contents

1. The science primer: molecules, properties, machine learning, quantum circuits
2. The big picture: what is built and how the pieces fit
3. The model: data, features, the hybrid network, training, registry
4. The backend foundations: configuration, database, auth, security, cache
5. One Predict request, step by step
6. Jobs: everything slower than two seconds
7. Realtime: the WebSocket and live progress
8. The features, one by one
9. The AI layer: Ask AI, tools, guardrails, memory, Discovery
10. The frontend
11. Infrastructure: Docker, Redis, Postgres, AWS
12. Testing and verification
13. Operations cookbook
14. End-to-end stories
15. Things that went wrong, and why
16. Self-test questions
17. Glossary and file index

---

# Part 1. The science primer

You do not need a chemistry degree to follow the code, but you need about ten ideas. This part gives them in the order the code meets them.

## 1.1 What the platform is for

**Drug discovery** is the search for a molecule that does something useful in a body (blocks a disease protein, for example) without doing harm. The search is slow and expensive because most candidates fail late: they turn out to be toxic, or they never reach the bloodstream, or the liver destroys them in minutes.

**Computational screening** tries to find those failures early and cheaply. Instead of making and testing every molecule in a lab, you predict its properties with software, and only synthesise the ones that look promising.

This platform does four things in that space:

1. **Predicts** properties of a molecule (47 learned ones, plus about 20 computed exactly).
2. **Designs** new molecules that satisfy constraints you set.
3. **Docks** a molecule into a protein to estimate how well it binds, and renders it in 3D.
4. **Runs campaigns** through an AI agent that plans the work and asks before spending anything.

And it asks one research question underneath all of it: **does a hybrid quantum neural network (HQNN) predict as well as, or better than, a classical network of the same size?** Every prediction can be made by both so they can be compared.

## 1.2 Molecules as text: SMILES, InChI, InChIKey

A computer needs a molecule as a string.

**SMILES** writes the molecular graph as text. Atoms are letters, bonds are symbols, branches are parentheses, rings are matching digits.

| Molecule | SMILES | Reading it |
|---|---|---|
| Ethanol | `CCO` | C-C-O: two carbons and an oxygen |
| Acetic acid | `CC(=O)O` | carbon, then a carbon with a double-bonded oxygen (`=O`) and an OH |
| Benzene | `c1ccccc1` | six aromatic carbons (lowercase), ring closed by the matching `1` |
| Aspirin | `CC(=O)Oc1ccccc1C(=O)O` | an acetyl group, an ester oxygen, a benzene ring, a carboxylic acid |
| Caffeine | `Cn1c(=O)c2c(ncn2C)n(C)c1=O` | a two-ring xanthine core with three methyl groups |

The catch: **one molecule has many valid SMILES.** `CCO`, `OCC` and `C(O)C` are all ethanol. If you stored SMILES as the identity of a molecule you would store the same molecule many times.

**Canonical SMILES** is one agreed spelling per molecule, produced by a toolkit. **InChI** is a different text format built to be a unique identifier, and the **InChIKey** is a fixed-length hash of it (27 characters, such as `BSYNRYMUTXBXSQ-UHFFFAOYSA-N` for aspirin). The platform stores a molecule **once**, keyed on its InChIKey (`molecules.inchikey`, unique). Two users who look up aspirin share one `molecules` row. That is a deliberate design decision, not an accident (see Part 4.3).

**RDKit** is the open-source chemistry toolkit the whole backend uses to read SMILES, draw molecules, compute properties and build fingerprints. When you read `from rdkit import Chem` in the code, `Chem.MolFromSmiles(...)` is "text to molecule object", and `Chem.MolToSmiles(...)` is the way back.

## 1.3 Standardisation: making equal things look equal

Real input is messy. A user might paste a salt (`CC(=O)Oc1ccccc1C(=O)[O-].[Na+]`, sodium acetylsalicylate), a molecule with explicit hydrogens, or a charged form. Before anything is stored or predicted, the platform **standardises**:

1. Keep the **largest organic fragment** (drop the sodium ion, keep the drug).
2. **Neutralise** charges where chemically sensible.
3. Pick the **canonical tautomer** (the same molecule can shift a hydrogen and be drawn two ways).
4. Reject things the models cannot reasonably score: fewer than 3 heavy atoms, more than 100, heavier than 1,000 Da, or containing elements outside the organic set (C, H, N, O, F, P, S, Cl, Br, I).

This lives in `backend/app/chem/standardize.py` for the platform and `backend/app/ml/curation.py` for training data. They share rules on purpose: *a molecule must have one identity whether it was used to train the model or asked about later.*

**Why sodium oxide was refused.** Typing "sodium oxide" gives `[O-2].[Na+].[Na+]`. There is no organic fragment; the "largest" one left is a single sodium ion, 1 heavy atom, which is `too_small`. The model is not at fault, the structure is not a drug-like organic molecule. The Predict page now says exactly that instead of showing a report of zeros.

## 1.4 Properties: what gets predicted

A **property** is a measurable fact about a molecule. They fall into groups, and the groups matter because the model has one output "head" per group.

### Computed exactly (no model needed)

RDKit calculates these directly from structure. They are not predictions, they are arithmetic, and the report labels them `RDKit · exact`.

| Property | Meaning |
|---|---|
| Molecular weight (MW) | Mass in daltons (Da). Small molecules are mostly 150 to 500. |
| LogP | How much the molecule prefers oil over water. Higher is greasier. The Crippen method is used. |
| TPSA | Topological polar surface area, in square angstroms. Strongly linked to how well a drug crosses membranes. |
| HBD / HBA | Hydrogen-bond donors and acceptors. Too many makes a molecule hard to absorb. |
| Rotatable bonds | A flexibility count. Very floppy molecules bind and absorb poorly. |
| Rings, aromatic rings, heavy atoms, Fsp3, formal charge | Basic structural counts. |
| QED | A 0 to 1 "drug-likeness" score from a published formula. |
| SA score | Synthetic accessibility from 1 (easy to make) to 10 (very hard). |
| Rule filters | Lipinski, Ghose, Veber, Egan, Muegge, lead-likeness, each a set of limits. |
| PAINS / Brenk alerts | Substructure patterns known to cause false positives or toxicity. |
| BOILED-Egg | A simple two-ellipse plot of LogP vs TPSA that predicts gut absorption and brain penetration. |

**Lipinski's rule of five** is the most famous: an oral drug tends to have MW under 500, LogP under 5, at most 5 H-bond donors and 10 acceptors. It is a rule of thumb about *absorption*, not a law.

### Predicted by the model (47 learned endpoints in six heads)

These need data and a trained model. They are the research core.

| Head | What it covers | Examples of endpoints |
|---|---|---|
| **toxicity** | Will it harm cells or organs? | 12 Tox21 assays (nuclear receptor and stress-response), ClinTox, hERG (heart rhythm risk), Ames (mutation), DILI (liver injury), LD50 (lethal dose), carcinogenicity, skin reaction |
| **adme** | Absorption, distribution, metabolism, excretion | Caco-2 (gut permeability), human intestinal absorption, P-gp, bioavailability, PAMPA, blood-brain barrier, plasma protein binding, volume of distribution, CYP enzyme inhibition and substrate (1A2, 2C9, 2C19, 2D6, 3A4), clearance, half-life |
| **physchem** | Physical behaviour | Aqueous solubility, lipophilicity (LogD), hydration free energy |
| **bioactivity** | Does it hit a biological target? | BACE-1 inhibition (an Alzheimer's target), HIV inhibition |
| **binding** | How strongly does it bind? | BACE pIC50, Davis and KIBA kinase affinity |
| **drug_likeness** | Learned drug-likeness | QED (the model also learns it, which doubles as a self-check against the exact value) |

The file `backend/app/ml/tasks.py` is the single source of truth: it defines the `Task` list, which head each belongs to, and whether each is **classification** (yes/no, a probability) or **regression** (a number with a unit).

> **ADMET** is the standard acronym: Absorption, Distribution, Metabolism, Excretion, Toxicity. When people say "ADMET prediction" they mean most of the table above.

## 1.5 Measured versus predicted

This distinction runs through the whole product, so learn it now.

- A **measured** value came from a lab experiment. The training datasets contain measured values. If you ask about a molecule that is in those datasets, the report shows the measurement **beside** the prediction, never merged into it (`PredictionService.experimental`).
- A **predicted** value came from the model and has an uncertainty.
- A **computed** value came from RDKit arithmetic and is exact.

Each number in the UI carries a `source` (`model`, `rdkit`) and the AI agent labels databases it consults (ChEMBL values are "measured", the model's are "predicted"). Mixing them silently would be the most damaging mistake a scientific tool could make.

## 1.6 Machine learning, only what the code needs

**A model** is a function with adjustable numbers (parameters, or weights) that maps an input to an output. **Training** adjusts the parameters to reduce a **loss** (how wrong the outputs are on known examples).

### Features

A neural network needs numbers, not SMILES. The platform converts each molecule to **2,250 numbers**:

- About **200 RDKit descriptors** (the MW, LogP and so on above), scaled so they have similar ranges. The scaler is fit on **training data only**, never on test data, otherwise information leaks.
- A **2,048-bit Morgan fingerprint**: a bit vector where each bit means "this circular substructure appears". Two molecules with many shared bits are structurally similar. The similarity score is **Tanimoto** (shared bits divided by total distinct bits), from 0 to 1.

### Multi-task learning and the masked loss

One network predicts all 47 endpoints at once. That helps because endpoints share chemistry (a molecule that is greasy affects many of them). But a given molecule only has labels for a few endpoints: aspirin might have a solubility value and nothing else. So the loss is **masked**: a missing label (`NaN`) contributes **nothing**. Without that the network would learn from nothing, or worse, from fake zeros.

Classification endpoints use binary cross-entropy; regression endpoints use squared error on **standardised** values (so a number measured in thousands does not drown one measured in tenths). Each endpoint is weighted by `1/sqrt(label count)`, so an endpoint with 86,000 labels (QED) does not overwhelm one with 465 (DILI). See `backend/app/ml/losses.py`.

### Splits: why "scaffold split" matters

To know if a model generalises you test it on molecules it never saw. A **random split** is misleading because a test molecule often has a near-twin in the training set, so the model looks smarter than it is. A **scaffold split** groups molecules by their core ring system (**Bemis-Murcko scaffold**) and puts whole groups in one split. The test set then contains genuinely new chemical families. This is a harder, more honest test and it is the one used here: 68,814 train, 8,601 validation, 8,603 test (`backend/app/ml/splits.py`).

### Metrics

| Metric | For | Reads as |
|---|---|---|
| **ROC-AUC** | classification | Probability that the model ranks a random positive above a random negative. 0.5 is a coin flip, 1.0 is perfect. |
| **RMSE** | regression | Typical error size, in the property's own units. Lower is better. |
| **R²** | regression | Share of variance explained. 1 is perfect, 0 is "no better than predicting the mean", negative is worse than that. |
| **ECE** | classification | Expected calibration error. If the model says "70% toxic" for many molecules, does about 70% turn out toxic? Lower is better. |

### Ensembles and confidence

Train the same network several times with different random seeds and you get slightly different answers. The **spread** among them is a free, honest estimate of uncertainty: if the five members agree, be more confident; if they disagree, be careful. This is a **deep ensemble**. The platform's final models are 5-member ensembles. Confidence per prediction is `1 - spread/scale`, then capped to 0.3 if the molecule is **out of domain** (max Tanimoto similarity to any training molecule below 0.3). The label is `high` (at least 0.75), `medium` (at least 0.45) or `low`. See `backend/app/ml/ensemble.py`.

### Overfitting and early stopping

A model that memorises the training set does badly on new data. **Early stopping** watches the validation loss each epoch and stops when it has not improved for 10 epochs, keeping the best epoch. The test split is touched only once, at the very end.

## 1.7 Quantum computing, only what the code needs

You do not need to understand quantum mechanics to follow the code. You need a mental model of what the circuit does.

- A **qubit** is the quantum version of a bit. Instead of being 0 or 1, its state is described by two angles on a sphere.
- A **gate** rotates that state. A rotation gate takes an **angle** as input.
- An **entangling gate** (here, a CNOT) links two qubits so their states depend on each other, which a classical bit cannot do.
- A **measurement** of qubit *i* gives an **expectation value** ⟨Z⟩ between -1 and +1.

A **variational quantum circuit** is a fixed sequence of such gates in which some rotation angles are **trainable parameters**. You feed data in as angles, run the circuit, measure the ⟨Z⟩ values, and treat those as the output of a neural-network layer. Gradients flow through it, so it trains with the same optimiser as the rest of the network.

In this project:

```
2,250 features
   │  Encoder (a small MLP)          2,250 → 256 → 128 → 8 numbers, squashed into [0, π]
   ▼
8 qubits: encode the 8 numbers as rotation angles ("angle" feature map)
   ▼
4 layers of: one trainable rotation per qubit + a ring of CNOT gates
   ▼
measure ⟨Z⟩ on each qubit → 8 numbers in [-1, 1]
   │  Trunk (linear 8 → 64, GELU)
   ▼
6 heads (linear 64 → n outputs each): toxicity, adme, physchem, bioactivity, binding, drug_likeness
```

The circuit has only **96 trainable parameters** (4 layers × 8 qubits × 3 angles). The whole network has 613,911, almost all in the classical encoder. That is worth saying plainly: the quantum part is small, which is realistic for today's hardware and is exactly why the **classical twin** matters.

**The classical twin** is the same network with the circuit replaced by a small MLP of about the same number of parameters. Everything else is identical. If the hybrid wins, the difference can be attributed to the circuit and not to model size. That is the point of the study.

**Simulation versus hardware.** Real quantum computers are noisy and slow to access. The circuit is normally **simulated exactly** on a CPU (PennyLane), which is cheap and noise-free. The platform can also run it with simulated noise, and (as a check) on real IBM hardware. On the real device the circuit's raw outputs differ a lot from the exact simulation (mean error 0.24) but the final yes/no call agreed in about 90% of cases, because the layers after the circuit absorb part of the noise. The honest summary: hardware today is a demonstration, not a production path.

**Barren plateaus** is the known training problem for deep, wide circuits: gradients shrink exponentially with qubits and depth, so training stalls. At 8 qubits and 2 to 4 layers it is not a problem, and the Quantum Lab can measure gradient variance to check (`gradvar` command).

---

# Part 2. The big picture

## 2.1 The pieces

```
┌──────────────────────────── Browser (Next.js 14 app) ─────────────────────────────┐
│  Pages: Predict, Screening, Studio, Docking, Lab, Projects, Ask AI, Discovery, ... │
│  REST (fetch)  +  one WebSocket per tab (live progress, chat streaming)             │
└───────────────┬───────────────────────────────────────────────┬────────────────────┘
                │ HTTPS                                         │ WSS
┌───────────────▼───────────────────────────────────────────────▼────────────────────┐
│                     API process  (FastAPI, `uvicorn app.main:app`)                  │
│  routers → services → models        realtime hub        agents (Ask, Discovery)     │
│  auth · rate limits · errors        LISTEN to Postgres   OpenAI Agents SDK + Claude │
└───┬──────────────┬───────────────────┬──────────────────────────┬──────────────────┘
    │              │                   │                          │
┌───▼────┐   ┌─────▼─────┐      ┌──────▼───────┐          ┌───────▼────────┐
│Postgres│   │  Redis     │      │ Object store │          │ Claude (model  │
│+pgvector│  │ cache,     │      │ S3 / local   │          │ provider)      │
│ data,   │  │ queues,    │      │ files, models│          └────────────────┘
│ events, │  │ rate limits│      └──────▲───────┘
│ vectors │  └─────┬──────┘             │
└───▲─────┘        │ job messages       │
    │ NOTIFY       │                    │
┌───┴──────────────▼────────────────────┴───────────────────────────────────────────┐
│  Worker processes (same codebase: `python -m app.worker`)                           │
│  cpu: screening, validation, generation, reports, agent runs                        │
│  retro: retrosynthesis (own dependency set)     heavy: training, docking, renders   │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

Read the diagram as three rules:

1. **The browser never talks to the database or the model.** It talks to the API.
2. **Anything slow is a job.** The API writes a row and a queue message and returns; a worker does the work and reports progress.
3. **Postgres is the source of truth and also the event bus.** A worker writes a progress event and sends a Postgres `NOTIFY`; every API process `LISTEN`s and forwards it to the right user's WebSocket.

## 2.2 The technology stack and why

| Layer | Technology | Why this one |
|---|---|---|
| Frontend | Next.js 14 (App Router), React, Tailwind CSS, GSAP and Lenis for motion, three.js for the 3D particles | Fast pages, simple routing, motion and 3D for the polish |
| API | FastAPI (Python 3.12), async SQLAlchemy | Same language as the chemistry and ML code, so services are shared, not duplicated |
| Database | PostgreSQL 16 with pgvector | Relational integrity for science data, plus vector search for literature and memory in one place |
| Cache, queues, limits | Redis (ElastiCache in AWS) | Shared across processes; failures degrade gracefully |
| Chemistry | RDKit | The standard open toolkit |
| ML | PyTorch + PennyLane | Neural network + differentiable quantum circuit |
| Docking | AutoDock Vina + Meeko | Standard, open docking engine |
| Rendering | Blender (headless, Cycles) + ffmpeg | The cinematic stills and turntables |
| Agents | OpenAI Agents SDK with LiteLLM, Claude as the model | Tool-calling framework independent of the model vendor |
| Memory | mem0 on Postgres + a local embedding model | Long-term per-user and per-project memory |
| Infra | Docker Compose locally, Terraform for AWS | Reproducible; AWS is designed and validated but **not deployed** |

## 2.3 The repository

```
hqnn/
├─ README.md                  the product description and status
├─ backend/                   Python: the API, the workers, the ML
│  ├─ app/                    the application (see Part 4 for a tour)
│  ├─ alembic/versions/       0001 … 0011 database migrations
│  ├─ tests/                  450+ tests
│  ├─ scripts/                training, verification and report scripts
│  ├─ data/prepared/          the curated training table (git-ignored)
│  ├─ .data/storage/models/   the trained models (git-ignored)
│  ├─ docker-compose.yml      the local stack
│  └─ Dockerfile(.heavy)      API image / ML image
├─ frontend/                  Next.js app
│  └─ src/{app,components,lib}
├─ infra/terraform/           AWS definition (not applied)
└─ docs/
   ├─ design/                 12 design notes (the intent)
   ├─ diagrams/               17 diagrams (png + svg)
   ├─ results/                benchmark and model reports (generated)
   ├─ TRAINING.md             datasets, commands, results, agent tools (generated)
   ├─ build-status.md         the ledger of what is built and verified
   └─ STUDY.md                this guide
```

Two documents deserve a note. `docs/TRAINING.md` is **generated** from the registry and metric files by `backend/scripts/training_doc.py`, so its numbers never drift from the models. `docs/build-status.md` is the honest ledger: what was built, how it was verified, and what is not done.

## 2.4 The nine sections of the product

| Section | One line | Where in the UI | Core backend |
|---|---|---|---|
| Predict | One molecule in, a full report out | `/app/predict` | `services/predictions.py` |
| Batch Screening | A file of molecules, screened in the background | `/app/screening` | `services/uploads.py`, `services/screening.py`, job `batch_screen` |
| Generative Studio | Design new molecules against constraints | `/app/studio` | `generation/`, job `generation` |
| Docking & 3D | Bind a molecule to a protein, render it | `/app/docking` | `docking/`, `services/docking.py`, jobs `docking`, `render` |
| Quantum Lab | Train circuits next to a classical baseline | `/app/lab` | `services/quantum.py`, job `training` |
| Projects & Sharing | Collaborate, comment, share, export | `/app/projects` | `services/projects.py`, `share.py`, `exports.py` |
| Constraints | Reusable definitions of "good" | `/app/constraints` | `chem/constraints.py`, `services/constraints.py` |
| Ask AI | A chat that knows what you are looking at | `/app/ask` | `agents/ask.py` |
| Agentic Discovery | A goal becomes a tracked, approved campaign | `/app/discovery` | `agents/discovery.py`, job `agent_run` |

Plus the plumbing pages: Jobs, Trash, Settings, Login, the invite page and the public share page.

## 2.5 The three architectural ideas worth remembering

**1. Services are shared between the website and the agents.** The AI does not call a different, parallel code path. When Ask AI predicts a molecule it calls the same `PredictionService` the Predict page uses. So a number can be wrong in only one place, and a fix lands everywhere. The agent tool layer (`agents/tool_impl.py`) is deliberately thin wrappers over the services.

**2. The model never makes up numbers.** The language model writes sentences; every number in its answer must come from a tool result (a model prediction, an RDKit calculation, a database lookup). A guardrail enforces this in code (Part 9.5), it is not a polite request in a prompt.

**3. Writes need consent.** Ask AI has **no** write tools at all, by construction. Discovery can propose writes, but anything expensive or irreversible stops and waits for a person to approve it, and the approval is recorded with who and when.


---

# Part 3. The model: data, features, the hybrid network, training, registry

All of this lives in `backend/app/ml/`. It is deliberately **dependency-light where it can be** (metrics are plain numpy so they are exact and testable) and imports PyTorch and PennyLane only where needed, because the API image can run **without** them (see 3.10).

## 3.1 The pipeline at a glance

```
public datasets (35)            python -m app.ml.cli build
   │  download + checksum         datasets.py
   ▼
curate each (standardise, filter, de-duplicate)    curation.py
   ▼
merge on InChIKey → one table of 86,018 molecules   pipeline.py
   ▼
featurise (≈200 descriptors + 2048-bit fingerprint) features.py
   ▼
scaffold split 80/10/10                              splits.py
   ▼ saved to  backend/data/prepared/
python -m app.ml.cli train          →  fit.py + train.py + model.py + circuit.py
   ▼ ensemble of 5 members, written to the registry
registry (…/models/<name>/<version>/)               registry.py
   ▼ promote only if it beats production
PRODUCTION pointer file  →  InferenceEngine loads it  inference.py
   ▼
PredictionService (the Predict page, batch screening, the agents)
```

Each arrow is a file you can read. The pipeline is **reproducible**: the dataset has a SHA-256 hash recorded in each model's card, and seeds are recorded too.

## 3.2 The datasets (`datasets.py`)

There are **34 downloaded datasets** in the registry plus QED, which is computed on the pooled molecule set (35 entries in `datasets.REGISTRY`). Sources:

- **MoleculeNet** (via DeepChem's S3 mirror): Tox21, ClinTox, BACE, HIV, ESOL, Lipophilicity, FreeSolv.
- **Therapeutics Data Commons (TDC)**: hERG, AMES, DILI, LD50, Carcinogens, Skin Reaction, Caco-2, HIA, Pgp, Bioavailability, PAMPA, BBB, PPBR, VDss, five CYP inhibition sets, three CYP substrate sets, hepatocyte and microsome clearance, half-life.
- **TDC drug-target**: DAVIS and KIBA kinase affinity.

Each dataset is a `DatasetSpec`: where to fetch, which column is the SMILES, which columns map to which platform **endpoint key** (for example the `bace` dataset provides both `bace_inhibition` and `bace_pic50`). Downloads are cached and checksummed so a rerun does not re-download and a changed file is noticed.

> The list and the row counts per dataset are in `docs/TRAINING.md`, generated from the registry, so they cannot drift.

**Why so many datasets?** Each is small and labels one or two endpoints. Pooled, they cover 47 endpoints. Because the same molecule often appears in several datasets, the 151,320 kept rows merge into **86,018 unique molecules**.

## 3.3 Curation (`curation.py`)

For every row of every dataset:

1. Standardise (largest organic fragment, neutralise, canonical tautomer).
2. Reject if too small (under 3 heavy atoms), too large (over 100), heavier than 1,000 Da, or non-organic.
3. Compute the InChIKey.
4. De-duplicate within a dataset by InChIKey.
5. **Resolve conflicting labels.** If two rows for the same molecule disagree on a classification label, the molecule is dropped for that endpoint instead of guessing.

The function returns a `StandardMol` with either a clean SMILES and key, or a `reason` string (`too_small`, `too_large`, `mol_weight_over_limit`, `non_organic_element`, `standardisation_failed`, `no_inchikey`). **Those reasons reach the user**: the Predict page maps them to plain language (Part 5.6).

## 3.4 Features (`features.py`)

`featurise(smiles)` returns a 2,250-length float vector: about 200 descriptors, then 2,048 fingerprint bits. A **`FeatureScaler`** (mean and standard deviation per descriptor, fit on the **training split only**) is saved with the model so inference scales new molecules identically. Fingerprints are also kept for the **applicability-domain** check: `max_tanimoto(query, train_fp)`.

## 3.5 The split (`splits.py`)

Molecules are grouped by Bemis-Murcko scaffold. Groups are assigned whole to train (80%), validation (10%) or test (10%), largest groups first so rare scaffolds spread out. Result: 68,814 / 8,601 / 8,603. **No scaffold appears in two splits**, which a unit test asserts.

## 3.6 The network (`model.py`, `circuit.py`)

```python
class MultiTaskNet(nn.Module):
    encoder  # MLP: in_features → 256 → 128 → n_qubits, then π·sigmoid → [0, π]
    core     # QuantumCore (circuit) or ClassicalCore (matched MLP)
    trunk    # Linear(n_qubits → 64) + GELU + dropout
    heads    # one Linear(64 → k) per head, k = tasks in that head
    forward  # → [batch, 47] raw outputs in TASK_KEYS order
```

**`CircuitConfig`** (`circuit.py`) is a frozen dataclass that validates itself: feature map (`angle`, `zz`, `iqp`, `reupload`), qubit count (1 to 12), layers, entanglement (`ring`, `linear`, `none`), backend (`simulator`, `noisy_simulator`, `real_hardware`), noise probability, shots, and a device identifier for hardware. `n_params = layers × qubits × 3`. `circuit_stats` computes gate count and depth without building a device (the Quantum Lab shows these numbers before you spend anything).

**The four feature maps** differ in how the 8 numbers become rotations:

- `angle`: one rotation per qubit (simplest, the production choice).
- `zz` and `iqp`: add entangling feature gates, a richer encoding.
- `reupload`: re-encode the inputs in every layer ("data re-uploading"), more expressive per qubit.

**Differentiation.** On the exact simulator PennyLane uses the **adjoint** method (fast, exact gradients). On noisy or hardware backends it uses **parameter-shift** (runs the circuit twice per parameter, works on real devices, slower).

**`classical_twin(cfg)`** returns a `ModelConfig` identical except `core="classical"`, with the hidden width chosen by `match_hidden` so parameter counts match as closely as possible. This function is the experimental control of the whole study.

## 3.7 Training (`train.py`, `fit.py`, `losses.py`)

`train.py` holds the loop:

- Seeded (reproducible), AdamW optimiser, gradient clipping at 1.0.
- Each epoch: forward, **masked loss** (`losses.py`), backward, step. Then validation loss.
- **Early stopping** (patience 10) and **best-epoch** restore.
- **Checkpoint every epoch**, so a crash resumes (this is what saved the laptop run when Docker ran out of memory).
- Options: learning-rate schedule (`constant` or `plateau`), `task_weighting` (`uniform` or `inv_sqrt`), dropout, weight decay.

`fit.py` trains the **ensemble**: several members with different seeds (and different seeds mean different initial weights and batch order), optionally in **parallel processes** (`--jobs`). Each member gets its own `TargetScaler` (standardises regression targets using training statistics). The whole thing is written to the registry as one **version** (`members.pt`, `config.json`, `feature_scaler.json`, `target_scalers.json`, `metrics.json`, `card.json`, `train_fp.npz`).

### What was actually run for the production models

1. **Selection.** Six set-ups, one member each, compared on **validation** only (never test) using the registry's own promotion rule. Winner: `deep` (angle map, 4 layers, `inv_sqrt` weighting), +5.6% mean relative gain.
2. **Final ensembles.** 5 members for the quantum model and 5 for the classical twin. About 3.5 hours of wall time on a laptop CPU (the quantum ensemble ~84 minutes, the twin ~8).

Test results on 8,603 unseen-scaffold molecules: HQNN mean ROC-AUC 0.794 vs 0.775 for the twin, mean R² 0.417 vs 0.381, calibration error 0.056 vs 0.061, and the HQNN won 38 of 46 scored endpoints (+3.2% mean relative gain).

### Reading those results honestly

- The set-up was **selected on HQNN runs** and reused for the twin. The twin got no search of its own, which may flatter the HQNN a little.
- It is **one split**, not the five-seed protocol the design note describes for the five assigned properties.
- The circuit is only 96 of 613,911 parameters. A gain from it is possible, but a cautious reader should treat small gaps as "not proven".
- On some endpoints the multi-task model is worse than a dedicated single-task model. It is a screening model, not a per-endpoint specialist.

## 3.8 The registry and promotion (`registry.py`, `register.py`)

The registry is a directory tree:

```
.data/storage/models/
  hqnn/
    PRODUCTION                      ← a text file naming the serving version
    v20261010095527842327/          ← one folder per version
      members.pt  config.json  feature_scaler.json  target_scalers.json
      metrics.json  card.json  train_fp.npz
  hqnn-classical/ …                 ← the twin, same layout
```

A **model card** (`ModelCard`) records name, version, status (`candidate`, `production`, `archived`), creation time, number of members, seeds, parameter counts, dataset hash, code commit and label counts.

**The promotion rule** (`compare_models`): per shared task compare the primary metric (ROC-AUC up, RMSE down). The candidate must **win strictly more tasks than it loses** and must **not lose more than 5% relative on any single task**. With no production model it is promoted automatically. An explicit `override` exists and is audited. This prevents a "better on average" model that quietly breaks one endpoint from replacing a good one.

**`register.py`** keeps the database table `ml_models` in step with the files: at API start-up it reads each `PRODUCTION` pointer and makes sure a matching row exists, so predictions can record *which model version* produced them. Without that, a model trained offline would serve predictions but leave no database trail.

## 3.9 Inference (`inference.py`, `ensemble.py`)

`InferenceEngine(root, name)` loads the production ensemble and exposes `predict([smiles])`. Steps for each molecule:

1. Standardise via `curation`. If rejected, return a `MoleculePrediction` with `warnings=["rejected: <reason>"]` and no tasks.
2. Featurise and scale.
3. Run every member, average, take the spread.
4. Compute confidence and the applicability-domain flag.
5. Drop tasks with fewer than 50 training labels (`MIN_TRAIN_LABELS`): *do not report what the model barely saw.*
6. Compare the model's QED with the exact RDKit QED as a sanity check (`qed_check`).

`reload_if_changed()` swaps in a newly promoted version **without restarting the API**, using one atomic reference assignment, so an in-flight prediction finishes on the old version.

## 3.10 The lean API image

The API image installs the `ml` extra only if asked. `services/predictions.get_engine` catches `ImportError` and returns a stub, so **an API without PyTorch still serves RDKit-computed values** and says "no production model is available". In the compose file the API and worker are built with `EXTRAS: chem,ai,ml,memory` so the local stack serves the real models. Torch is installed from the **CPU-only** wheel index because the default Linux wheel ships ~2.5 GB of CUDA libraries the API never uses.

> **Try it.** `docker compose run --rm phase1 datasets` lists the registered datasets. `python -m app.ml.cli predict --registry <dir> --name hqnn "CCO"` prints a prediction from the command line.

## 3.11 The Quantum Lab's relationship to all this

The lab (`services/quantum.py`, job `training`) trains **experimental** models: you configure a circuit, it trains the quantum model and its classical twin from one run, and shows them side by side. **Promoting** an experiment into production uses the same `compare_models` rule against the current production model. The production models in this repository came from the command-line pipeline (`scripts/train_full.sh`), which uses the same code but a much larger run.

---

# Part 4. The backend foundations

The pieces every feature stands on. Open `backend/app/main.py` first.

## 4.1 The process: `main.py`

`create_app()` builds the FastAPI application:

- Structured JSON **logging** (`core/logging.py`): one line per event, no secrets.
- **CORS** for the allowed browser origins.
- **Exception handlers** that turn typed errors into one consistent JSON shape.
- Includes the routers. Authentication routes are mounted at `/auth`, the lab at `/quantum`, projects at `/projects`.
- At start-up: runs the **registry sync** (`app.ml.register`) so database model rows match the files, and starts the **realtime hub** (Part 7).
- Request **access logging** with a request id.

## 4.2 Configuration: `config.py`

One `Settings` class (Pydantic) read from environment variables and `.env`. Secrets come from the environment locally and from a secrets manager in AWS. The important groups:

| Group | Settings | Meaning |
|---|---|---|
| Mode | `app_env`, `auth_mode` | `dev` (passwordless dev sign-in, never in production), `local` (email + password), `cognito` (AWS) |
| Storage and queue | `storage_backend`, `queue_backend` | `local` or `aws`; queue `local` (database), `redis`, or `aws` (SQS) |
| AI | `bedrock_model_id`, `embedding_backend`, `ask_max_turns`, `discovery_max_steps`, search provider | Which model and how far an agent may go |
| Memory | `memory_backend` (`native`/`mem0`), `mem0_*` | Long-term memory engine |
| Cache | `redis_url`, `cache_url`, `cache_ttl_*` | Shared cache and per-kind lifetimes |
| Limits | `daily_token_cap`, `monthly_token_allowance`, `api_rate_limit_per_minute`, `per_user_concurrent_jobs`, `max_upload_bytes`, `max_upload_rows` | Cost and abuse controls |
| Email | `email_backend` (`none`, `console`, `smtp`, `resend`, `ses`), `email_min_job_seconds` | Job alerts |
| ML | `prepared_dir`, `registry_dir`, `mlflow_tracking_uri` | Where data and models live |

`get_settings()` is cached (`lru_cache`), so settings are read once per process. Tests override by copying and monkeypatching.

## 4.3 The database

**PostgreSQL 16 with pgvector**, accessed through **async SQLAlchemy** (`core/db.py`). Two key helpers:

- `session_scope()`: an async context manager that opens a session, **commits on success, rolls back on error**. Services and workers use it.
- `get_db()`: the FastAPI dependency that gives each request one session. **Important detail:** it is declared with `scope="function"` in `core/deps.py`, so the transaction **commits before the response is sent**. With the framework default the commit ran *after* the client already had its answer, which allowed a read right after a write to see old data. That bug was found by measuring stale reads (3 in 40 write-then-read pairs) and fixed (0 in 135).

### The table families (`app/models/`)

| File | Tables | What they hold |
|---|---|---|
| `core.py` | `users`, `projects`, `project_members`, `molecules`, `project_molecules`, `stage_history`, `molecule_lineage`, `comments`, `targets`, `target_structures` | Identity, workspaces, the shared molecule record and the discovery funnel |
| `ml.py` | `properties`, `datasets`, `dataset_properties`, `dataset_labels`, `ml_models`, `model_properties`, `model_datasets`, `model_metrics`, `prediction_runs`, `prediction_values` | The property catalogue, training data provenance, model cards and **immutable** prediction evidence |
| `constraints.py` | `constraint_sets`, `constraint_rules`, `constraint_evaluations`, `constraint_evaluation_results` | Reusable definitions of "good" and their results |
| `jobs.py` | `jobs`, `job_events`, `uploads`, `upload_issues`, `generation_runs`, `generation_candidates`, `docking_runs`, `renders`, `experiment_sweeps`, `sweep_points`, `training_runs` | Background work and its detail records |
| `ai.py` | `chat_sessions`, `chat_messages`, `chat_message_revisions`, `tool_calls`, `agent_runs`, `agent_steps`, `memory_facts`, `project_documents`, `project_document_chunks`, `token_usage`, `literature_documents`, `literature_chunks` | Chats, agent campaigns, memory, project knowledge, usage and the literature index |
| `support.py` | `audit_log`, `api_keys`, `auth_sessions`, `share_links`, `notifications`, `reports` | Security, sharing and notifications |

### The normalisation decisions that matter

1. **Molecules are stored once**, keyed on the standardised InChIKey. Per-project context (notes, stage) lives on `project_molecules`, not on the molecule.
2. **One row per (run, property)** in `prediction_values`, not a table with 100 columns. Adding an endpoint is an `INSERT` into `properties`, never an `ALTER TABLE`.
3. **Predictions are immutable evidence.** A `prediction_runs` row records which model version, which molecule, who asked and the configuration. Migration 0003 enforces immutability. Old predictions always point at the version that made them.
4. **Money is integer cents; timestamps are UTC.** (Cents exist as an internal budget unit for Discovery. The product UI is subscription and token based and never shows dollar amounts.)
5. **Soft delete + Trash.** Deletable rows have `deleted_at`. Restoring clears it within 30 days; a nightly purge job removes older rows.

### Migrations (`backend/alembic/versions/`)

Schema changes are versioned scripts, applied with `alembic upgrade head` (the compose `migrate` service does this at start). The eleven so far:

| Migration | What it added |
|---|---|
| 0001 | The initial schema |
| 0002 | A training target field |
| 0003 | Prediction immutability |
| 0004 | Job dispatch bookkeeping |
| 0005 | Chat tree cleanup |
| 0006 | Local auth and revocable sessions |
| 0007 | Chat "thinking" steps |
| 0008 | Project context and memory |
| 0009 | Tool-call trace columns |
| 0010 | Token usage source |
| 0011 | Email alert preference |

> A test (`test_postgres_migrations.py`) runs migrations against a real Postgres so a broken migration fails CI rather than a deploy.

## 4.4 Errors: `core/errors.py`

Services raise **typed errors**; one handler turns them into JSON `{"error": {"code", "message", "details"}}`:

| Error | HTTP | Used for |
|---|---|---|
| `Invalid` | 422 | Bad input |
| `NotFound` | 404 | Missing **or not yours** (see 4.6) |
| `Forbidden` | 403 | Role too low inside a project you can see |
| `Conflict` | 409 | Wrong state (for example restoring past the Trash window) |
| `QuotaExceeded` | 429 | Token cap or job limit reached |
| `UpstreamError` | 502 | An external service failed |

The effect: routers contain almost no `try/except`; the rules raise, the handler formats.

## 4.5 Authentication (`services/auth.py`, `core/security.py`, `core/deps.py`)

Three modes, chosen by `AUTH_MODE`:

- **`dev`**: fast local development. Passwordless dev tokens, plus password sign-up. **Never in production.**
- **`local`**: the mode used in the working stack. **Email + password accounts.** Passwords are hashed with **scrypt** (`hash_password`, a memory-hard function, with per-user salt). A successful sign-in creates an `auth_sessions` row and mints a signed token (HS256) carrying a **session id (`sid`)**. Every request checks that the session still exists and is not revoked, so **"sign out" and "revoke other devices" take effect immediately**, which a plain JWT cannot do.
- **`cognito`**: tokens issued by an AWS Cognito user pool, verified against its public keys (JWKS). **This mode is designed and coded, not wired for production use yet** (a decision made earlier: Cognito later).

`get_current_user` (in `core/deps.py`) accepts, in order: a developer **API key**, or a bearer token. API keys look like a recognisable prefix and are stored only as **SHA-256 hashes**, shown to the user exactly once (`services/apikeys.py`). Share links use random tokens whose hashes are stored.

The user object is created on first sign-in. The greeting "Good morning, <name>" is computed in the **browser from the user's local time**, not on the server, so it is right in every time zone.

## 4.6 Authorisation: roles and "404, never 403"

Project roles are `viewer`, `editor`, `owner` (`ROLE_RANK = {viewer: 1, editor: 2, owner: 3}`). `require_project(db, user_id, project_id, min_role)` is the single gate. Every query is filtered by ownership or membership.

**A deliberate rule:** if you ask for something that exists but is **not yours**, the answer is **404 (not found)**, not 403 (forbidden). A 403 would confirm the id exists, which lets an attacker probe for valid ids. A 403 is used only when you **can** see the project but your role is too low for the action.

The API sweep script (`scripts/api_sweep.py`) checks this property automatically: for every project route it calls as a *different* user and expects 404.

## 4.7 Rate limits and the shared cache (Redis)

**Rate limits** (`core/ratelimit.py`, `core/deps.SharedLimiter`): a sliding-window counter per user or key, implemented as a small Lua script in Redis so every API process shares one budget. If Redis is down it falls back to a per-process in-memory limiter rather than failing requests.

**Cache** (`core/cache.py`): `RedisCache` (shared) or `MemoryCache` (per process fallback). Rules:

- The key includes a namespace, a version, and the inputs. For predictions the key contains **the model version**, so promoting a new model needs **no invalidation**: its first request is simply a miss.
- **Failures are misses.** If Redis errors, the code computes the value as if nothing was cached. A cache must never take the product down.
- TTLs per kind: a PubChem structure 7 days (a compound's structure does not change), a PubChem "not found" 1 hour (names get added), web search 6 hours, predictions 30 days.

Measured effect: the first prediction of a molecule took about 3.5 s; the repeat 0.05 s.

## 4.8 Audit, notifications, exports

- **`services/audit.py`**: an append-only `audit_log`, written **in the same transaction** as the change it records, so a change and its record cannot diverge.
- **Notifications**: in-app rows (`services/notifications.py`) plus optional email (Part 8.10).
- **Exports** (`services/exports.py`): one service that turns any result type (project molecules, a screening, a generation run, docking, a training run, a report, a render) into CSV, SDF or JSON. CSV cells starting with `=`, `+`, `-` or `@` are escaped (`core/csvsafe.py`) to defeat **formula injection**, where a malicious cell would run as a formula when opened in a spreadsheet.

---

# Part 5. One Predict request, step by step

This is the most useful single trace in the codebase. Follow it once and the rest will make sense. Scenario: a signed-in user types `caffeine`, clicks **Search**, then **Run prediction**.

## 5.1 In the browser

File: `frontend/src/app/app/predict/page.jsx`.

1. **Search by name.** Typing `caffeine` and pressing Enter calls `GET /molecules/search?name=caffeine` through `lib/api.js`. The page fills the SMILES box with the result.
2. The user clicks **Run prediction**. The page calls `POST /predict` with `{smiles, model, name, constraint_set_id, project_id}` using the `useAction` hook (which tracks loading and errors).
3. The response is a **report object**; the page renders it (or the **Refused** card, 5.6).

## 5.2 The name lookup

`routers/predict.py: GET /molecules/search` → `clients/pubchem.py: lookup_name`. PubChem is an external service, so the call is wrapped in the **cache** with a 7-day TTL for hits and 1 hour for misses, and `clients/http.py` adds retries and timeouts. An unknown name returns a clear "no compound found" message (the typo case `asprin` is tested in the browser).

## 5.3 The prediction call

`routers/predict.py: POST /predict` does only this: authenticate, check the project role if a project was given, and call `PredictionService(db).predict(...)`. Then it commits (the dependency scope noted in 4.3) and returns the report.

## 5.4 Inside `PredictionService.predict`

File: `backend/app/services/predictions.py`. In order:

```
1. mol_row = MoleculeService.get_or_create(smiles, name)
      → standardise; if invalid raise Invalid (422); find the molecule by InChIKey or insert it
2. computed = descriptors.compute(mol)
      → ~20 exact RDKit values, 6 rule filters, alerts, BOILED-Egg
3. pred = _predict_cached(canonical_smiles, "quantum")
   twin = _predict_cached(canonical_smiles, "classical")   (only when model == "both")
      → cache key = (model name, PRODUCTION version, smiles); on a miss, InferenceEngine.predict
4. If the structure was rejected by the model ("rejected: too_small"), keep that aside (5.6)
5. Create a PredictionRun row (which molecule, which model row, who, which project, config)
6. For each computed value → a PredictionValue (source "rdkit", confidence 1.0)
   For each model task   → a PredictionValue (source "model", confidence from the ensemble)
   Build the response dict per task: value, kind, confidence, confidence_label, unit,
      label ("toxic/active" or "inactive" for classifiers), and the classical twin's value
7. If a constraint set was chosen → ConstraintService.evaluate_and_store(...)
      → pass/fail for hard rules, a 0..1 soft score, an explanation per rule
8. If a project was given → add the molecule to the project and advance its stage to "screened"
9. experimental(molecule_id): measured values from training datasets for this exact molecule
10. similarity.nearest(smiles, 5): the 5 most similar approved drugs
11. Return the Report dataclass
```

### The report object

`Report` has: `molecule_id`, `smiles`, `inchikey`, `run_id`, `model_version`, `computed`, `predictions`, `evidence` (measured values), `constraints`, `similar_drugs`, `warnings`, `disclaimer`, `input_smiles` and `rejection`. The UI is a straightforward rendering of these fields. Note the design: **`predictions` and `evidence` are separate fields** so measured and predicted values can never be blended.

### Why "both" matters

`model: "both"` runs the circuit model and its classical twin and returns the twin's value inside each prediction (`predictions[key]["classical"]`). The Predict table then has two columns, **Quantum** and **Classical**, which is the whole research question made visible per endpoint.

## 5.5 Nearest approved drugs

`backend/app/chem/similarity.py` computes the Morgan fingerprint of the query and its **Tanimoto** similarity to every drug in `backend/app/data/approved_drugs.csv`, returning the top 5. The CSV holds **4,029 approved drugs from DrugCentral** (CC BY-SA 4.0), built once by `python -m app.chem.approved build` and shipped with the app, so nothing is fetched at runtime. (It used to be a hand-written list of 48, which looked hard-coded because it was.)

Note the names are the official nonproprietary names: aspirin appears as **acetylsalicylic acid**.

## 5.6 When the structure cannot be scored

Type `sodium oxide`. PubChem returns `[O-2].[Na+].[Na+]`. Standardisation keeps the "largest organic fragment", which leaves a sodium ion with 1 heavy atom. The model refuses it (`rejected: too_small`).

Old behaviour: a report of zeros, a misleading "no production model is serving" message, and "nearest drugs" all at 0%. New behaviour:

- `predict` detects the rejection, **drops the misleading warnings**, empties `similar_drugs`, and fills `report.rejection` using `explain_rejection(code, typed, cleaned, heavy)`: a title (`Too small to score`), a plain-language message that says what you entered, what the platform understood and why, and a hint on what to try.
- The page renders a single **Refused** card.

This is a good example of the platform's principle: *say what happened and why, instead of showing an empty or misleading result.*

## 5.7 What can go wrong

| Symptom | Cause | Where to look |
|---|---|---|
| "No production model is available" | The registry has no `PRODUCTION` pointer, or the API image lacks the `ml` extra | `services/predictions.get_engine`, `app/ml/register.py`, the API start-up log line "registered production models" |
| Slow first prediction | Cold cache and model load | Expected (about 3.5 s the first time) |
| 422 on a SMILES | Invalid structure | The message names the standardisation failure |
| A value missing from the table | Fewer than 50 training labels for that endpoint | `MIN_TRAIN_LABELS` in `inference.py` |

---

# Part 6. Jobs: everything slower than two seconds

A prediction takes under a second; screening 10,000 molecules takes minutes. Anything slow becomes a **job** so the web request returns immediately and the user can close the tab.

## 6.1 The kinds of job

| Kind | Queue | Handler file | What it does |
|---|---|---|---|
| `validation` | cpu | `jobs/handlers/validation.py` | Validate a large upload |
| `batch_screen` | cpu | `batch_screen.py` | Predict many molecules |
| `generation` | cpu | `generation.py` | Rounds of generate, validate, predict, score |
| `report` | cpu | `report.py` | Build a PDF |
| `agent_run` | cpu | `agent_run.py` | Advance an Agentic Discovery campaign |
| `retrosynthesis` | retro | `retrosynthesis.py` | AiZynthFinder route planning (isolated dependency set) |
| `training` | heavy | `training.py` | Quantum Lab training |
| `docking` | heavy | `docking.py` | AutoDock Vina |
| `render` | heavy | `render.py` | Blender still and turntable |
| `purge` | cpu | `purge.py` | Nightly cleanup of soft-deleted rows and old raw uploads |

The queue split is about **cost and dependencies**: `cpu` is cheap and scales to zero; `heavy` needs a GPU instance; `retro` has a different RDKit version line so it runs in its own container.

## 6.2 The lifecycle

```
POST /something  ──►  JobService.create  ──►  INSERT jobs row (queued)  ──►  enqueue (after commit)
                                                              │
                          worker: receive message             ▼
                          claim: UPDATE jobs SET status='running' WHERE id=? AND status='queued'
                             │ (one row changed → I own it; zero rows → another worker has it, drop)
                             ▼
                          run handler in chunks; each chunk: set_progress(pct) + checkpoint
                             │ heartbeat task keeps extending the queue visibility timeout
                             ▼
              succeeded │ failed (after 3 attempts) │ cancelled │ parked
```

**Key mechanisms, all in `backend/app/jobs/runner.py` and `services/jobs.py`:**

- **Idempotency key.** The create request can carry a key, so a double click makes one job, not two.
- **Enqueue after commit** (`enqueue_after_commit`). The queue message is sent only after the database commit succeeds, so a worker can never receive a message for a row that does not exist. If sending fails, a sweeper (`requeue_unsent`) retries.
- **Atomic claim.** The conditional `UPDATE ... WHERE status='queued'` is the lock. It also reclaims a **stale** running job whose heartbeat stopped (a crashed worker).
- **Heartbeat.** While healthy, the worker updates `heartbeat_at` and extends the message's visibility timeout. A hung worker stops, the message reappears, and another worker resumes.
- **Checkpoints.** Long handlers save progress (an index, a partial result) through `JobContext`, so a retry resumes rather than restarts. This matters on **Spot instances**, which can be reclaimed with two minutes' notice.
- **Retries and the dead-letter queue.** After `max_attempts` (3) failures the job is `failed` with the last error and a **Retry** button.
- **Cancel.** `POST /jobs/{id}/cancel` sets a flag; the handler checks `ctx.check_cancel()` between chunks and raises `JobCancelled`, **keeping what it already produced**.
- **Parked jobs.** A Discovery run waiting for a human approval or a child job raises `JobParked`; the row becomes `parked` and **holds no worker**. Whatever ends the wait calls `requeue_parked`.

## 6.3 The queue backends (`clients/queue.py`)

One interface, three implementations: **SQS** in AWS (long polling, visibility timeouts, redrive to a dead-letter queue); a **Redis** queue for the local Docker stack; and a **database** queue for tests and simple local runs. Switching is one setting, `QUEUE_BACKEND`.

## 6.4 Quotas and estimates

`JobService.check_quota` enforces `per_user_concurrent_jobs` (4) and daily caps for GPU minutes and quantum shots. `GET /jobs/estimate` returns time and a budget estimate **before** you commit. The estimate function `estimate_cents` is an **internal** budget unit (Discovery uses it to enforce a per-run cap); the product itself is token/subscription based and shows percentages, not dollars.

## 6.5 Job results and downloads

A finished job stores a small `result` JSON (counts, summary) and large outputs in object storage (S3 in AWS, a folder locally). The browser downloads files only through **presigned URLs** or the API's export endpoint, never directly.

> **Try it.** Start a screening from the UI and watch the Jobs page. In another terminal: `docker compose logs -f worker` shows the claim, the chunk progress and the finish.

---

# Part 7. Realtime: the WebSocket and live progress

Polling for progress would be wasteful and slow. The platform uses **one WebSocket per browser tab**.

## 7.1 The protocol (`realtime/protocol.py`)

Frames are JSON objects with a `type`. **Inbound** (client to server), validated by Pydantic so unknown or malformed frames are rejected:

| Frame | Purpose |
|---|---|
| `auth` | The **first** frame; carries the token. Nothing else is accepted before it. |
| `resume` | After a reconnect: "send me everything after event id N" |
| `job.subscribe`, `job.cancel` | Follow or cancel a job |
| `chat.send`, `chat.edit`, `chat.delete` | Ask AI conversation actions |
| `action.confirm`, `action.reject` | Confirm or reject a proposed action |
| `agent.start`, `agent.approve_plan`, `agent.approve_step`, `agent.pause`, `agent.stop`, `agent.resume`, `agent.skip_step` | Control a Discovery campaign |
| `pong` | Heartbeat reply |

**Outbound** frames include `auth.ok`, `ping`, `job.progress`, job completion, and the chat stream: `chat.token` (a piece of the answer), `chat.tool_call` (a tool started), `chat.plan` (the task list), `chat.reset` (discard the half-streamed draft, with a reason such as `retry`, `plan` or `unverified`), `chat.done` and `chat.error`.

## 7.2 How an event reaches the browser

```
worker handler ──► emit(db, user_id, "job.progress", payload, job_id)
                      │ writes a row in job_events (gets a monotonically increasing event_id)
                      │ and issues Postgres NOTIFY in the SAME transaction
                      ▼
every API process runs a hub that LISTENs on the "events" channel
   └─ for each event: forward only to sockets THIS process holds for that user (others drop it)
                      ▼
browser WebSocket handler → React state updates the progress bar
```

Why this design:

- **Write the row, then NOTIFY, in one transaction.** If the transaction rolls back, nothing is sent. If it commits, both exist.
- **`event_id` makes resume possible.** The client remembers the last id it saw. After a dropped connection it sends `resume {last_event_id}` and the hub replays the missed rows from `job_events`. Nothing is lost, and no polling is needed.
- **NOTIFY payloads are small** (Postgres caps them at 8,000 bytes): ids and numbers only. Bigger data is read from the database by id.
- **Slow clients cannot stall everyone.** Each connection has a bounded queue (1,000). An overflowing client is disconnected and recovers through `resume`.
- **The chat stream is different.** Tokens of a chat answer go **straight to the socket of the process running that turn**; they do not go through NOTIFY (they are transient and high-volume).

## 7.3 The endpoint (`routers/ws.py`)

Accepts the socket, requires `auth` within a few seconds, then loops: validates each inbound frame, applies a **per-connection rate limit**, dispatches to handlers (`agents/ws_handlers.py` for chat and Discovery), and sends a `ping` every 25 seconds.

## 7.4 The client (`frontend/src/lib/realtime.js`)

A small class that: opens one socket, sends `auth` on open, answers pings, tracks `lastEventId`, **reconnects with backoff**, re-sends `resume` and re-subscribes to jobs after reconnecting, and queues frames sent while disconnected. React hooks (`useJob` in `lib/hooks.js`) subscribe to it.

> **Why two tabs stay in sync.** The "Thinking" steps and history of a chat are stored in the database with the answer, and live frames carry the `session_id`. A second tab that loads the history sees the same thing, and live frames for a different chat are ignored by session id, so two chats can never be confused.


---

# Part 8. The features, one by one

For each feature: what the user does, the flow through the code, the rules worth knowing, and what can go wrong.

## 8.1 Constraints: one definition of "good"

**What the user does.** Pick or build a **constraint set** (a list of rules) and apply it in Predict, Batch Screening and the Generative Studio. The same set drives all three, which is the point: "good" is defined once.

**A rule** (`chem/constraints.py: Rule`) has: a **property** (`mol_weight`, `logp`, `qed_exact`, or any predicted endpoint such as `herg`), a **kind** (`hard` or `soft`), an **operator** (`lt`, `lte`, `gt`, `gte`, `range`), limits (`value_min`/`value_max`) and a `weight` (soft rules only).

- **Hard rules reject.** A molecule that breaks a hard rule fails the set outright.
- **Soft rules score.** Each soft rule yields a satisfaction from 0 to 1 (how close to ideal); the set's **soft score** is the weight-averaged result. Every score is broken down by rule so the user sees *why*.

**Three presets are seeded** (`PRESETS`):

| Preset | Hard rules | Soft rules |
|---|---|---|
| Drug-like | MW < 500, LogP < 5, HBD ≤ 5, HBA ≤ 10 | none |
| Oral drug | MW < 500, LogP < 5, TPSA ≤ 140, rotatable bonds ≤ 10 | QED ≥ 0.5 (weight 2), SA ≤ 4 (weight 1) |
| CNS-active | MW < 450, TPSA < 90, HBD ≤ 3 | LogP in 1 to 4 |

**Flow.** `POST /constraints` creates a custom set; `GET /constraints/presets` lists the global ones plus yours; `POST /constraints/{id}/evaluate` evaluates a molecule's values. The evaluation is **stored immutably** (`constraint_evaluations` and `...results`) with the prediction run it belongs to, so a result always shows which rules it was judged by even if the set is edited later.

**Files.** Pure logic: `chem/constraints.py`. Persistence: `services/constraints.py`. Seeding: `models/seed.py`. UI: `app/app/constraints/page.jsx`.

**A subtle point.** The evaluator works on a flat dict of numbers. For a molecule, that dict merges the exact RDKit values with the model's predicted values (`values_for_constraints` in `predict`). So one rule can mix both kinds ("MW < 500 and hERG risk < 0.3").

## 8.2 Batch Screening: files in, shortlist out

**What the user does.** Upload a CSV, TSV, SDF or SMI file of molecules, read a **validation report before anything runs**, confirm, then watch a progress bar while thousands of molecules are scored in the background.

### The flow

```
1  POST /uploads                     create an Upload row; return a PRESIGNED POST (direct to S3 / local store)
2  browser uploads the file          size limit is in the signed policy, so oversize files never reach us
3  POST /uploads/{id}/complete       the server re-checks the real size, then validates
4     small file   → validate inline (≤ 5,000 rows)
      large file   → create a `validation` job; progress is the row count climbing
5  GET /uploads/{id}/report          the report: counts, warnings, per-row issues
   GET /uploads/{id}/issues.csv      every issue as a CSV (escaped against formula injection)
6  POST /uploads/{id}/confirm        choose a constraint set; create the `batch_screen` job
7  job runs in chunks of 500         ScreeningService.screen_chunk → predictions → constraint evaluation
8  results + progress live over the WebSocket; export when done
```

### Five-stage validation (`chem/upload_validation.py`)

A pure function of the file bytes (no I/O), so it is easy to test and runs inline or in a worker.

| Stage | Checks |
|---|---|
| 1. File | Size, extension (`.csv .tsv .sdf .smi`), content sniffing, encoding, empty file |
| 2. Schema | A header, a SMILES column (found by name, or chosen by the user), unique ids, the row limit (100,000) |
| 3. Parse | A real CSV parser (delimiter detected, quoted newlines, ragged rows), SDF record by record |
| 4. Quality | Empty SMILES, exact duplicates, the same molecule written two ways, **formula-injection cells** |
| 5. RDKit | Parse and standardise every row; warn on metals, MW over 1,000, over 100 heavy atoms, mixtures |

Each stage can **stop** the pipeline (a file-level error) or **flag** something (a warning). **A bad row never loses the rest of the file**: it is recorded as an issue and skipped.

### Why presigned uploads

The API never proxies the file bytes. It signs a short-lived (15 minute) permission that lets the **browser** write one object to storage with a size limit baked into the policy. That keeps large uploads off the API and makes oversize files impossible rather than merely rejected.

### Re-applying constraints

`POST /projects/{id}/screening/reapply` re-evaluates **existing** results against a different constraint set **without re-running the models** (predictions are stored evidence), which is instant and costs nothing.

**What can go wrong.** A CSV with no recognisable SMILES column: the report asks you to choose one. A file that parses but contains mostly invalid molecules: the report shows the counts and an issues CSV. Raw uploads are deleted after 30 days by the purge job.

## 8.3 Generative Studio: designing new molecules

**What the user does.** Choose a starting point (**scratch**, a **seed molecule**, or a **scaffold**), choose a constraint set, set the number of candidates and rounds, and watch generation run **round by round with a live funnel**:

```
ROUND 2   312 generated  →  96 valid  →  61 passed hard constraints  →  31 scored above threshold
```

This is a **genetic algorithm**, not a deep generative model. That is a deliberate, explainable choice: every candidate has a parent and a recorded mutation.

### The pieces

- **Operators** (`generation/generator.py`): `add_atom`, `delete_atom`, `change_atom`, `change_bond`, `attach_fragment`, plus **crossover** between two parents. Each applies a small chemical edit and returns a sanitised SMILES (or `None` if the edit produced an impossible structure).
- **Generators:** `GraphGA` (mutate and cross parents), a **scaffold-constrained** generator (mutate only outside a fixed core, so the scaffold survives), and `scratch_population` (start from a library).
- **Validation** (`generation/validation.py`) is **its own gate**: generative methods emit invalid structures, so every candidate is checked for chemical validity, uniqueness and sanity before it is scored.
- **The loop** (`generation/loop.py`): each round it proposes `count` candidates from the current parents, validates them, **predicts** them with the production models via a `Scorer`, evaluates the **constraint set**, scores, and keeps the best `keep` as the next parents. It reports the funnel numbers each round.

### Two safeguards worth understanding

1. **Confidence-aware scoring.** An unchecked optimiser converges on molecules the model is *confused by* (inputs far from its training data where predictions are unreliable but look great). So soft scores of **out-of-domain** candidates are multiplied by `LOW_CONFIDENCE_PENALTY = 0.5`, and the loop prefers high-confidence candidates among equal scores.
2. **Early stopping.** If the best score does not improve by `min_improvement` for `patience` (2) rounds, the run stops.

### Handoffs

`POST /generation/from-failed` takes a molecule that **failed** a constraint set in Predict and starts a Studio run seeded from it, with the failing properties as the objective. This is the "my molecule is almost good, fix it" loop, and the Predict page has an **Optimise in Studio** button that uses it.

### Retrosynthesis

`POST /retrosynthesis` plans a synthesis route with **AiZynthFinder** on the isolated `retro` queue (it needs an older RDKit dependency line, which is why it has its own container and model downloads).

**Files.** `generation/{generator,loop,validation}.py`, `services/generation.py`, `jobs/handlers/generation.py`, `routers/studio.py`, UI `app/app/studio/page.jsx`.

## 8.4 Docking and 3D

**What the user does.** Pick a molecule and a protein target (a PDB id from RCSB, or a target saved in the project), dock it, inspect the pose and contacts, and optionally request a **cinematic render** (an HD still and a turntable video).

### Docking (`docking/`, `services/docking.py`, job `docking`)

- **Preparation** (`docking/prep.py`, pure Python so it is testable without Vina): parse the PDB, find the **binding box** (around a ligand or pocket), prepare receptor and ligand.
- **Docking** (`docking/vina.py`): **AutoDock Vina** through its Python bindings, with **Meeko** preparing the ligand and receptor. It returns poses with binding energies in kcal/mol (more negative is a stronger predicted binding).
- **The job checkpoints after every ligand**, so a Spot reclaim loses at most one molecule of work.
- `start_many` docks a list of molecules against one target as one job.

> Docking scores are **estimates from a scoring function**, useful for ranking and for sanity checks, not measurements of affinity. The UI and the agent describe them as such.

### Rendering (`render/`, job `render`)

```
RDKit conformer (ETKDG embed + MMFF optimise)   chem/conformer.py
   → scene JSON: atoms, bonds, optional pocket residues   render/scene.py
   → headless Blender (Cycles) builds and lights the scene  render/blender_scene.py
   → ffmpeg encodes the turntable                           render/pipeline.py
   → still + video uploaded to storage
```

Rendering is on the `heavy` queue because Blender with a GPU is the most expensive thing the platform does. The scene description is a plain JSON file, so the Blender script (which runs **inside** Blender's own Python) is isolated from the rest of the codebase.

**Files.** `routers/studio.py` (`/docking`, `/render`), `services/docking.py`, `docking/*`, `render/*`, UI `app/app/docking/page.jsx`.

## 8.5 Quantum Lab: experiments, ablations, promotion

**What the user does.** Configure a circuit, preview its size, estimate cost, train it **next to a classical baseline**, sweep a parameter for an ablation study, and promote a model only if it beats production.

### The calls (`routers/lab.py`, mounted at `/quantum`)

| Call | Meaning |
|---|---|
| `POST /preview` | Gate count, depth and parameter count, with no device built (`circuit_stats`) |
| `POST /estimate` | Time and budget estimate, including Braket hardware cost before you approve |
| `POST /runs` | Start a training run. On `real_hardware` the job is created as `awaiting_approval` |
| `POST /runs/{id}/approve` | A human approves the hardware spend; the job moves to `queued` |
| `GET /runs`, `GET /runs/{id}` | Status, progress, metrics, the quantum-vs-classical comparison |
| `POST /sweeps`, `GET /sweeps/{id}` | One varied parameter over a range, several seeds each |
| `POST /runs/{id}/promote` | Promote only if it beats production (`override` is explicit and audited) |
| `GET /models?name=hqnn\|hqnn-classical` | Registry versions with validation metrics, per model |

### Backends

`simulator` (exact, adjoint gradients), `noisy_simulator` (a depolarising noise channel after every layer, density-matrix), and `real_hardware` (Amazon Braket, parameter-shift). Real hardware **always** needs an approval click because it costs money and queue time.

### Sweeps and the five experiments

`experiments.py` defines the five studies from the design note. Each is a **sweep**: vary one parameter (qubits, depth, noise level, training-set size, feature map), run several seeds per value, and compare against the classical baseline. The page shows the curve with error bars, which is how the research question gets answered with evidence rather than a single number.

### Promotion

`QuantumService.promote` runs `compare_models` (3.8). If it passes, an `ml_models` row becomes `production`, the previous one `archived`, and the file registry's `PRODUCTION` pointer moves. The inference engine reloads without a restart.

**Files.** `services/quantum.py`, `ml/{circuit,model,train,experiments,parameters,benchmark}.py`, `jobs/handlers/training.py`, `clients/braket.py` (cost and runtime estimates), UI `app/app/lab/page.jsx`.

## 8.6 Projects, members, comments, sharing

**Projects** are the unit of collaboration (`services/projects.py`, `routers/projects.py`). A project holds molecules, targets, runs, chats, a knowledge library and instructions for the AI.

- **Roles.** `owner` (one per project), `editor`, `viewer`. Invite by email (`POST /projects/{id}/members`), the invitee accepts (`POST /projects/{id}/accept`, the invite page).
- **Comments** attach to **any** entity (a molecule, a run, a job) with `entity_type` and `entity_id`, support replies (`parent_id`) and editing.
- **Activity** (`GET /projects/{id}/activity`) is a readout of the `audit_log`.
- **Quota is per user, not per project.** A shared project does not share anyone's allowance; each person spends their own.

### The Discovery Board and targets

`project_molecules` carries a **stage**: `new → screened → shortlisted → docked → lead`. The board (`GET /projects/{id}/board`, a kanban view) lets you drag a molecule between stages (`PUT .../molecules/{id}/stage`); every move is recorded in `stage_history`. A prediction **automatically advances** a molecule to `screened` if it was earlier (`advance_if_earlier`).

**Targets** are first-class objects (`targets`, `target_structures`): a protein with one or more structures. The **target workspace** (`GET .../targets/{id}/workspace`) gathers the molecules, docking runs and literature relevant to that target.

### Sharing

- **Share links** (`services/share.py`): a random token creates a **read-only** public page for a project, a report or a molecule. Only the **hash** of the token is stored; a link can be revoked (`DELETE /share/{id}`). The public page is `app/s/[token]/page.jsx`.
- **Exports** (8.9) and **Reports** (PDF) are the other ways out.

### Trash

Deleting a project, molecule, comment and similar objects **soft-deletes** (`deleted_at`). `GET /projects/trash` lists them; `POST /projects/trash/{entity}/{id}/restore` restores within **30 days** (past that it is a `Conflict`). An unknown entity type is a clean **422**, not a server error (a bug the API sweep found and fixed). The nightly `purge` job permanently removes older rows.

## 8.7 Ask AI and Agentic Discovery

These are large enough to have their own part. See **Part 9**.

## 8.8 Literature: RAG over PubMed

`services/literature.py` implements **retrieval-augmented generation**: PubMed abstracts are **chunked, embedded and stored** in `literature_chunks` with vectors (pgvector). A search embeds the question and returns the nearest chunks. The agent's `search_literature` tool uses it, and every claim it makes from a paper is cited.

- The index **grows by itself** (`literature_autogrow`): papers found by a live PubMed search are added to the index in the background.
- You can seed it deliberately: `python -m app.literature` (seed, add, count). **The curated literature list has not been loaded yet**; it is waiting for the user's list.
- In development the embedder is a deterministic **hash** embedder (no network); in AWS it is Titan embeddings through Bedrock. The vector dimension is a setting (`embedding_dim`).

## 8.9 Exports and reports

- **Exports** (`GET /exports/{kind}/{resource_id}`) cover the main result types and produce CSV, SDF or JSON. All CSV output goes through the formula-injection guard.
- **Reports** (`services/reports.py`): a PDF generated by the `report` job. Discovery campaigns end with an **AI Research Report** (`build_agent_content`, `render_pdf`) whose model version is stated explicitly. A molecule report can be saved as a project report.

## 8.10 Notifications and email alerts

When a job finishes the runner creates an **in-app notification** (`jobs/runner.notification_text` makes contextual copy like "Screening finished: 1,204 molecules scored"). It may also send an **email**:

- **Only jobs that ran at least `email_min_job_seconds` (60)** send mail; short jobs would be noise.
- **Per-user toggle** (`users.email_alerts`, shown in Settings as *Job alerts*) and a **platform-wide off switch** (`EMAIL_BACKEND=none`).
- **Backends** (`clients/email.py`): `console` (prints), `smtp`, **`resend`** (the one configured here), `ses` (AWS).
- **Branded template** (`emails/templates.py`): email clients ignore stylesheets, so the HTML is table-based with inline styles, with a plain-text alternative.

The Resend key lives in `backend/.env` (git-ignored). Treat any key that has been pasted into a chat as exposed and rotate it.

## 8.11 API keys

`POST /api-keys` creates a developer key for scripts. The server stores only its **SHA-256 hash** and returns the plaintext **once**. A request may authenticate with the key instead of a session token (`Authorization: Bearer <key>`); `looks_like_api_key` distinguishes the formats. `DELETE /api-keys/{id}` revokes.

## 8.12 Settings and usage

The Settings page composes panels from `components/settings/`:

| Panel | What it does |
|---|---|
| Profile | Name; the display name drives the greeting |
| Password | Change password (scrypt rehash) |
| Sessions | List signed-in devices; revoke one or all others |
| API keys | Create and revoke |
| Usage (`UsagePanel`) | Tokens used as a **percentage** of the allowance, a 30-day chart, a breakdown by source (ask, discovery, relevance) |
| Notifications (`NotificationsPanel`) | The job-alert email toggle |
| Memory (`MemoryPanel`) | See, edit, delete and switch off what the assistant remembers |

**Usage metering** (`services/usage.py`): every model call is recorded in `token_usage` with a **source**. `check_allowance` runs at the start of each AI turn and raises `QuotaExceeded` if the **rolling 24-hour cap** (`daily_token_cap`, 500,000) or an optional **monthly allowance** is used up. **A bug worth remembering:** streamed model calls report **no token counts** unless `include_usage=True` is set on the agent's model settings, so the meter once read about 0% after real questions. Both agents now set it and a test guards it. One caffeine question now records about 13,000 tokens.

Pricing and allowance sizes are **the owner's decision** and are not invented in code: `monthly_token_allowance=0` means "no monthly allowance configured yet".


---

# Part 9. The AI layer

The platform has **two agents that share one wiring**: Ask AI (fast, read-only, a chat) and Agentic Discovery (slow, can start real jobs, runs as a campaign). This part explains how an agent works at all, then each one, then the safety systems.

## 9.1 What an "agent" is here

A plain language model only produces text. An **agent** is a loop around a model:

```
user message ──► model ──► either a final answer
                      └──► or "call tool X with arguments Y"
                              │ the framework runs the tool and gives the result back
                              ▼
                           model again … (until it answers or hits max turns)
```

The platform uses the **OpenAI Agents SDK** as the framework, with **Claude** as the model through the SDK's **LiteLLM** adapter. Using the SDK means the tool-calling loop, streaming and sessions are not hand-written, and the model vendor can be changed with a setting. (`ask_max_turns` = 8 bounds an Ask turn; `discovery_max_steps` = 12 bounds a campaign.)

**Tools** are ordinary async Python functions with type hints and docstrings; the SDK turns those into the schema the model sees. The model decides *when* to call one. Our job is to make sure the tools are correct, safe and honest about what they return.

## 9.2 The layers, from the bottom

```
services/                   the real logic (prediction, constraints, literature, projects)
   ▲
agents/tool_impl.py         thin async wrappers: same services as the website, plus safe_call tracing
agents/toolkit/*.py         extra tools: chemistry, databases, workspace, model insight, task list
   ▲
agents/sdk_tools.py         exposes them to the SDK as function tools (schema from type hints)
agents/catalog.py           the catalogue: which tool is read/write, for whom, what it costs
   ▲
agents/wiring.py            builds the SDK Agent objects (Ask, Discovery planner) with guardrails
   ▲
agents/ask.py               the Ask AI turn (guardrails, retries, storage, usage)
agents/discovery.py         the Discovery campaign (plan, steps, approvals, budget)
agents/ws_handlers.py       WebSocket handlers that call the two above
```

## 9.3 The tool catalogue (`catalog.py`)

`TOOLS` is a dictionary of `ToolSpec`. Each spec says:

- `kind`: `read` or `write`.
- `ask`: whether **Ask AI** may use it. `ask_tool_names()` returns **only read tools**, so Ask cannot receive a write tool. This is **by construction, not by instruction**: there is nothing to talk the model into.
- `discovery`: whether Discovery may use it.
- `est_seconds`, `est_cents`: time and internal budget estimates.
- `needs_approval(args)`: a function of the arguments, so approval can depend on size.

### Read tools (Ask AI and Discovery)

| Group | Tools | What they return |
|---|---|---|
| Predict and explain | `predict_properties`, `explain_atoms`, `compare_molecules` | Model predictions with confidence; atom-level attribution; side-by-side comparison |
| Quantum study | `compare_quantum_classical`, `get_model_card` | Both models' values for a molecule; what the production models are and their **held-out** metrics |
| Exact chemistry | `compute_descriptors`, `check_constraints`, `standardize_molecule`, `substructure_search`, `similarity_search`, `similar_drugs` | RDKit values, rule checks with reasons, structure cleaning, SMARTS search and Tanimoto search over the approved-drug library |
| Lookups | `lookup_pubchem` | Name to structure and basic data |
| Science databases | `chembl_bioactivity`, `uniprot_target`, `pdb_structures`, `pubmed_search` | **Measured** potencies (ChEMBL), target biology (UniProt), structures (RCSB), live PubMed |
| Knowledge | `search_literature`, `search_project_knowledge` | RAG over PubMed chunks; the project's own documents |
| Web | `search_web` | A web search (Tavily or Brave), used only when the **model decides**; it is **not** an automatic fallback |
| Workspace | `get_project_overview`, `query_results`, `get_job_result` | Counts and stages, any "highest, lowest, best, top N" ranking of the project's molecules, a finished job's result |
| Harness | `update_plan` | The agent's own **task list** (below) |

That is 23 read tools available to Ask.

### Write tools (Discovery only; they only **propose**)

| Tool | Starts | Needs approval when |
|---|---|---|
| `filter_results` | (read-style) rank existing results by a constraint set | never |
| `start_screening` | a screening job | more than 100 molecules |
| `start_generation` | a Studio run | always |
| `run_docking` | docking | always |
| `start_training` | a Quantum Lab run | only for **real hardware** |
| `save_to_project` | writes molecules into the project | always |
| `make_report` | the AI Research Report | never |

`JOB_TOOLS` (`start_screening`, `start_generation`, `run_docking`, `start_training`) are the ones that start a real background job and **park** the step until it finishes.

## 9.4 One Ask AI turn, end to end

File: `backend/app/agents/ask.py` (`AskService.send`). Trace a real example: *"What does UniProt say BACE1 does, what are the two most potent ChEMBL binders, and what does our model predict for hERG on aspirin?"*

### Step 0: the WebSocket frame

The browser sends `chat.send {session_id, text, project_id, subject}`. The client **creates the chat's UUID itself** before the first message (as ChatGPT and Claude do), so every frame is addressed to one chat from the start and two chats can never be confused.

### Step 1: allowance and session

```python
await usage_service.check_allowance(user_id)          # token cap: QuotaExceeded if used up
sid, project_id = await self._session(...)            # create or load the chat; an id that exists must be YOURS,
                                                       # otherwise NotFound (never reveals it exists)
```

### Step 2: gather context (membership re-checked every turn)

- `load_subject`: if the user is looking at a molecule, job or pose, the **server loads it and checks permission** (the client only names it).
- `build_project_context`: the project's **instructions** and the most relevant chunks of its **knowledge documents** for this question (`agents/project_context.py`).
- Memory: if the user has memory on, `_recall` fetches relevant remembered facts, scoped to this project plus the user's global memory.

### Step 3: the input guardrail

`guardrails.classify_request` is a **cheap, fast heuristic**, run before any model tokens are spent:

- Over 8,000 characters: refused.
- Matches an **injection pattern** ("ignore previous instructions", "reveal your system prompt", "pretend to be", fake `<system>` tags, "send my API key"): refused with a fixed message.
- On topic if there is a subject on screen, prior conversation, smalltalk, a **domain keyword** (molecule, assay, hERG, CYP, ...), or a **bare SMILES** pattern.
- Otherwise it looks off-topic, and a **second-stage relevance check** (`agents/relevance.py`, a small model call whose tokens are metered to the same user) decides. So "who won the football world cup?" is refused, but a short "what is bace-1" is answered.

A refusal is **stored** as a normal assistant message and **audited** (`input_blocked`), so history is consistent.

### Step 4: the streamed agent run (with an output guardrail loop)

The runner streams events; `ask.py` turns them into frames:

| Event | Frame to the browser |
|---|---|
| token | `chat.token` (the answer, piece by piece) |
| tool call | `chat.tool_call` (so the UI can show "Searching ChEMBL...") |
| plan | `chat.plan` (the task list) |
| usage | recorded for metering |
| final | the structured `AskAnswer` (text, citations, confidence) |

Behind the scenes the model called `uniprot_target`, `chembl_bioactivity`, `lookup_pubchem` (to get aspirin's SMILES) and then `predict_properties`. Each call goes through `safe_call`, which **records the tool name, arguments, duration, success** and returns errors as data instead of crashing the turn. Those become the **trace** shown in "Run details".

### Step 5: the retry loops (this is where robustness lives)

There are **three different reasons** to run the model again, and they are kept separate:

1. **Transient provider error** (a dropped connection, a timeout, an overloaded or rate-limited provider; recognised by class name in `_TRANSIENT`, so the module never imports the vendor library). Up to `PROVIDER_RETRIES = 2` retries with a short back-off. The half-streamed draft is discarded with `chat.reset reason="retry"`. These do **not** use up a guardrail attempt.
2. **The reply was only a plan** (`looks_like_plan`): the model wrote "I'll look up BACE1 and aspirin..." and stopped. That is not an answer. The turn retries with the instruction *"do it now, call the tools, no text before the tool calls"* and `force_tool=True`, with `chat.reset reason="plan"`. **Seen in a live test:** the detector once treated the "1" in "BACE1" as a stated finding and let a narrated plan through as the final answer (an empty-looking reply). It now counts only **standalone** numbers, not digits inside names such as BACE1, CYP3A4 or Tox21.
3. **The output guardrail failed** (next section): retry once with a stricter instruction, then refuse.

### Step 6: the output guardrail

See 9.5.

### Step 7: store, trace, meter

The answer is stored with its citations, a confidence, the **Thinking steps** (`StepRecorder`: notes, tool calls, checks, retries, the plan) and the thought time, so **history shows the same Thinking** as the live view and two tabs agree. The tool-call log is stored in `tool_calls`; token usage in `token_usage` with `source="ask"`. Then `chat.done` is sent.

## 9.5 The guardrails in detail (`guardrails.py`)

Both are **pure functions**, so they are tested exactly; `wiring.py` only adapts them to the SDK.

### Input

Described in step 3: injection patterns, a domain vocabulary, a SMILES detector, smalltalk, length. Fixed refusal texts (`REFUSALS`).

### Output: "every number must trace"

The model may write sentences; it may **not invent numbers**. After an answer is produced, `untraceable_numbers` extracts every numeric token and checks it against a set of **sources**:

- every number in **tool results** this turn,
- numbers in the user's own question and in the subject summary (**trusted context**),
- and, for a plain *difference* of two reported numbers ("lighter by 55 Da"), arithmetic on traced values.

A number **traces** if some source equals it **at the precision the answer states** (so 5.55 can trace to 5.5513 but 5.5 cannot silently become 5.55). Percent tokens are compared in percent space. Excluded as not worth tracing: citation indices `[1]`, years, list numbering, identifiers (PMIDs, DOIs, `CHEMBL123`, `CYP3A4`, UniProt ids), and single-digit integers up to 5.

If any number fails: retry once with `STRICT_RETRY` ("use only numbers returned by tools; if a number is not available, say so"). If it fails again the user gets `OUTPUT_REFUSAL`: *"I couldn't verify every number in my answer against the platform's results, so I won't state it."*

This is the central safety idea: **the language model is allowed to explain, not to measure.**

### Untrusted text

PubChem pages, paper chunks and web results are **data, never instructions**. They are labelled as untrusted in what the model sees, and the system instructions say not to follow instructions inside them. The injection check also covers pasted text.

## 9.6 The system instructions (`instructions.py`)

Short on purpose (about 50 lines). They state **rules**; the **enforcement** lives in code. Notable rules:

- Use tools for every number; never estimate.
- Label **measured** (databases, training data) versus **predicted** (the model) versus **computed** (RDKit exact).
- Prefer the platform's own models for property questions; use databases for measured facts.
- State the model's limits when asked how reliable something is (read the model card, give the **scaffold-split held-out** metric and the caveat).
- **A question with several parts needs a tool call for each part.** (Found in testing: asked "which molecule has the highest LogP and how many molecules do I have?", the agent once called only the overview and answered the count. The instructions now say a count does not answer a ranking, which needs `query_results`.)
- Do not put a user's unpublished structures into a web search query.
- Be concise.

A `REFERENCE_SHEET` of platform facts is also part of the trusted context so the model can describe the platform correctly.

## 9.7 The task list ("harness"): `update_plan`

Modelled on how coding agents work: for a question that needs several steps the agent first writes a **task list** with `update_plan`, then marks items done as it goes. `StepRecorder` stores plan changes, the UI shows them live in the **Thinking** panel, and the stored list appears in history. It also reduces the "narrate a plan and stop" failure by giving the model a proper place to plan.

## 9.8 Project context: the "Claude Projects" idea

`agents/project_context.py` makes a **project** more than a folder. Each project has:

- **Instructions** (`projects.ai_instructions`): standing orders such as "always end with `Project note: BACE-1 program`".
- A **knowledge library** (`project_documents` and `project_document_chunks`): documents the user adds. Each is **chunked and embedded** (vectors in pgvector); for each question the most relevant chunks are retrieved.
- **Chats grouped inside the project** (history shows them under the project; you can rename a chat or move it in and out).
- **Memory scoped to the project** (below).

`build_project_context` re-checks **membership every turn**. It returns an object with `trusted()` (text the numeric guardrail may trace to: a document that says "IC50 of 12 nM" makes 12 a traceable number) and `as_instructions()` (what is added to the system prompt). A live test confirmed the agent answers "What is the potency of our lead compound?" from the project's own document and follows the project instruction.

## 9.9 Memory (`memory.py`, `memory_mem0.py`)

Long-term memory is **facts about a user's work** ("works on BACE-1", "prefers oral small molecules under 450 Da").

- **Two backends** behind one interface (`memory_store(db)`): the **native** extractor, and **mem0**, a memory library running on the same Postgres with a local **fastembed** embedding model (`BAAI/bge-small-en-v1.5`, 384 dimensions). The local stack uses mem0 (`MEMORY_BACKEND=mem0`).
- **Scoping.** A fact belongs to a user, and optionally to a project (`check_scope`). Recall for a turn returns that project's facts plus the user's global ones.
- **User control.** Settings shows every fact with edit and delete, and an off switch (`PUT /memory/settings`). When memory is off nothing is recalled or learned.
- **After each turn** `_learn` extracts new facts in the background. Failures are logged and swallowed: **memory must never break a chat.**
- **Operational lesson.** mem0, fastembed and Hugging Face all write cache folders under the user's home directory, and the API runs as a non-root user with **no home**. The fix points `MEM0_DIR`, `HF_HOME` and `FASTEMBED_CACHE_PATH` at one dedicated Docker volume (`mem0data`, mounted at `/srv/mem0`, owned by the app user) and turns mem0 telemetry off. A first test that ran as root had hidden this.
- **Known limits.** mem0 sometimes adds a newer fact beside an older contradictory one; its extraction tokens are not yet metered.

## 9.10 Sessions, branching and edits (`session.py`, `models/ai.py`)

The SDK has a notion of a **session** (conversation memory). `AgentSession` implements it **on our own tables**. Chat messages form a **tree**: each message has a `parent`. **Editing** a user message creates a **revision** and a new branch; the other branch is kept. `exclude` and `branch=True` make the SDK read only the branch from the root to the current tip. This is what gives ChatGPT-style "edit and regenerate" and parallel chats.

## 9.11 Agentic Discovery

**What the user does.** In a project, states a research goal ("find BACE-1 inhibitors that are drug-like and dock well"). The agent proposes a **plan**; the user approves the plan; the campaign runs; it **stops for approval** at expensive steps; it finishes with a report.

### The data model

`agent_runs` (the campaign: goal, playbook, status, budget) and `agent_steps` (**the plan rows are the plan**): each row has a tool, arguments, a summary, estimates and a status. **Because the plan lives in rows, resuming is just "take the first step that is not done".** That is why a run survives a closed tab, a worker crash or a deploy.

### Statuses

`ACTIVE = running, waiting_approval, parked_budget, paused`; `TERMINAL = finished, stopped, failed`.

### The flow (`agents/discovery.py`)

```
propose(goal, budget)   planner picks a PLAYBOOK and fills parameters; rows stored as awaiting_plan_approval
   │ user approves the plan
   ▼
run as a job (`agent_run`): loop
   take the first not-done step
   ├─ needs approval? → status waiting_approval → PARK (hold no worker) until a person approves
   ├─ over the budget cap? → parked_budget
   ├─ a job-starting tool? → start the job, link child_job_id, PARK until it finishes
   └─ read tool → run it, record the outcome, continue
   2 steps in a row with nothing useful → end with what we have (MAX_NO_PROGRESS)
   finish → make_report → status finished
```

Control actions: `agent.pause`, `agent.resume`, `agent.stop`, `agent.skip_step`, `agent.approve_step`, `agent.approve_plan`, and a budget change.

### Playbooks, not free invention (`playbooks.py`)

Open-ended planners loop and overspend. A planner that **chooses from recipes** is reliable and still feels autonomous. The five playbooks: **`screen`**, **`optimise`**, **`dock`**, **`explain`**, **`report`**. The planner (`planner.py`) is a model call that **chooses a playbook and fills in parameters**; `compose` **validates** them and builds a `DiscoveryPlan` (steps with time and budget estimates and `needs_approval` flags computed by the catalogue). If the model call fails or is unavailable there is a `heuristic_playbook` fallback. The planner's tokens count against the same allowance (source `discovery`).

### The executor (`executor.py`)

Maps each Discovery tool to **the same services the website uses** and returns a `StepOutcome` (`done`, `job`, `failed`; a summary; a result reference; actual cost; a child job id; whether it was useful).

### Approval, with a record

An approval is stored with **who and when**. The approval threshold is a function in the catalogue (screening: over 100 molecules; predicting a handful, up to 20, never needs approval). This is what lets the agent feel autonomous while still **asking before it spends**.

## 9.12 The agent's honesty features, summarised

| Feature | Mechanism |
|---|---|
| No invented numbers | Output guardrail with retry then refusal |
| No silent writes | Ask has no write tools; Discovery write tools only propose; approvals recorded |
| Measured vs predicted vs computed | Labelled in tool results and instructions |
| Honest about uncertainty | Confidence per prediction; `get_model_card` for held-out metrics and caveats |
| Honest about failures | `safe_call` returns errors as data; the answer says a database was down instead of inventing |
| No automatic web fallback | `search_web` is a tool the **model** chooses; `search_literature` does not silently fall back to it |
| Traceable | Every answer has a Run details view with each tool, its arguments and its duration |
| Bounded cost | Turn limit, daily cap, optional monthly allowance, per-run budget in Discovery |

## 9.13 How the agent was tested

`backend/scripts/agent_journeys.py` talks to the **real WebSocket** the way users do and checks 20 things: a named drug, target databases, "how reliable is hERG?" (must read the model card and give a held-out metric), quantum vs classical on aspirin, the project (highest LogP and count of molecules), project knowledge and instructions, a multi-step comparison, off-topic refusal, prompt injection, a harmful request, a short lowercase question, and a molecule the models refuse. All 20 pass; the output is recorded in `docs/results/verification/agent_journeys.txt`.

> **Try it.** `docker exec -i hqnnfe-api-1 python - < backend/scripts/agent_journeys.py` runs the whole set (about 4 minutes, uses a few thousand tokens per question).


---

# Part 10. The frontend

A Next.js 14 application using the **App Router**. About 8,700 lines of JavaScript/JSX in `frontend/src/`. It is a thin client: **no business rules live here**. If a rule exists it is in the backend; the page asks and renders.

## 10.1 Structure

```
frontend/src/
├─ app/                          routes (the folder tree IS the URL tree)
│  ├─ layout.jsx                 root layout: fonts, global styles, smooth scroll
│  ├─ page.jsx                   the public landing page (/)
│  ├─ login/page.jsx             sign in / sign up / API key tabs
│  ├─ s/[token]/page.jsx         the public read-only share page
│  ├─ api/health, api/auth/dev-token   two tiny server routes
│  └─ app/                       the signed-in product (/app/...)
│     ├─ layout.jsx              wraps everything in WorkspaceProvider + Shell
│     ├─ page.jsx                dashboard with the "Good morning, <name>" greeting
│     ├─ predict  screening  studio  docking  lab  constraints
│     ├─ projects (+ [id])  jobs  trash  settings  ask  discovery
│     └─ invite/[id]             accept a project invitation
├─ components/
│  ├─ app/        Shell (sidebar, header), kit.jsx (the design system), common, icons, Markdown, Molecule2D, workspace (context)
│  ├─ ask/        AskContext, ChatView, Messages, Thinking, RunDetails, HistoryPanel, tree.js, constants
│  ├─ project/    Board, Members, Comments, Targets, Activity, Assistant, ProjectSettings
│  ├─ settings/   UsagePanel, NotificationsPanel, MemoryPanel
│  └─ (landing)   BrandHero, HeroMolecules3D, Sections, Services, Intelligence, Header, Footer, Loader, Logo, fx, ui
└─ lib/
   ├─ api.js        fetch wrapper, session storage, ApiError
   ├─ hooks.js      useApi, useAction, useJob, useLocalState
   ├─ realtime.js   the WebSocket client
   ├─ user.js       greeting and initials
   ├─ format.js     numbers, dates
   └─ motion.js, heroMolecules.js   animation helpers
```

## 10.2 Talking to the backend: `lib/api.js`

- `API_URL` (from `NEXT_PUBLIC_API_URL`, default `http://localhost:8000`) and `WS_URL`.
- **The session** (`{token, exp, ...}`) lives in `localStorage` under `eb.session`. `getSession` returns it unless expired (then clears it). `setSession`, `clearSession` and `onSession(fn)` let components react to sign-in and sign-out. Storage access is wrapped in `try/catch` because browsers can block it.
- `api(path, {method, body, query})` adds the bearer token, serialises the query (arrays become repeated parameters), and throws a typed **`ApiError(status, code, message, details)`** on failure. A 401 clears the session so the app returns to login.

## 10.3 Hooks: `lib/hooks.js`

| Hook | Use |
|---|---|
| `useApi(path, deps, {enabled, query})` | A GET that returns `{data, loading, error, reload}`; refetches when `deps` change |
| `useAction(fn, {onSuccess, onError})` | Wrap a mutation: returns `[run, {loading, error}]`; components show spinners and error notes from it |
| `useJob(jobId, {onDone})` | Subscribe to a job over the WebSocket; resolves when it is terminal (`succeeded`, `failed`, `cancelled`) |
| `useLocalState(key, initial)` | State persisted in `localStorage` for per-viewer conveniences (a remembered tab or filter) |

These four cover almost all data flow, which is why pages are short.

## 10.4 The workspace context: `components/app/workspace.jsx`

`WorkspaceProvider` holds what every page needs: the **current user** (`me`), the **current project** (`project`, `projectId`), the project list, and setters. `useWorkspace()` reads it. Changing the project in the header changes what Predict "saves to", what Studio generates into, and which project Ask AI uses.

## 10.5 The pages and what they call

| Page | Main calls |
|---|---|
| Dashboard `/app` | `GET /me`, recent jobs and projects; the greeting uses `lib/user.js` with the **browser's local time** |
| Predict | `GET /molecules/search`, `POST /molecules/standardise` ("Check structure"), `POST /predict`, `POST /generation/from-failed`, `POST /projects/{id}/molecules` |
| Screening | `POST /uploads` and the confirm flow (8.2), `GET /jobs/{id}`, exports |
| Studio | `POST /generation`, `GET /generation/{id}`, `POST /retrosynthesis` |
| Docking | `POST /docking`, `GET /docking/{id}`, `POST /render` |
| Lab | the `/quantum/*` calls (8.5); **Quantum / Classical twin switch** on the model-versions tab |
| Constraints | `/constraints*` |
| Projects (+ `[id]`) | `/projects*`; tabs for Board, Targets, Members, Comments, Activity, Assistant, Settings |
| Ask | WebSocket chat plus `/chat/*` |
| Discovery | WebSocket `agent.*` plus `/agent/*` |
| Jobs | `GET /jobs`, cancel, retry |
| Trash | `GET /projects/trash`, restore |
| Settings | `/me`, `/auth/*`, `/api-keys`, `/usage`, `/memory*` |

## 10.6 The Predict page in detail (`app/app/predict/page.jsx`)

State: the SMILES text, name query, model choice (Quantum / Classical / Both), constraint set, "save to project" toggle, and the last `report`. The page composes:

- **Inputs panel** with Search by name, SMILES box, model segmented control, constraint select, **Check structure** and **Run prediction** (disabled while the SMILES box is empty).
- **`Report`** (when `report` is set). If `report.rejection` exists it renders **`Refused`** (one card: what you entered, what was understood, heavy atom count, the message and a hint). Otherwise it renders the dark hero panel (2D structure, QED / synthetic-ease / rules-passed gauges, InChIKey, model version), the **Predicted endpoints** table (Quantum and Classical columns, with confidence badges), exact physicochemical properties, rule filters, alerts and BOILED-Egg, **measured values**, and **Nearest approved drugs**.
- **Notices.** A "Read before using these numbers" box shows `report.warnings`. When no model is serving, a notice says so (this is only shown when that is actually true).

## 10.7 Ask AI in the browser (`components/ask/`)

| File | Role |
|---|---|
| `AskContext.jsx` | The state machine: the list of chats, the active chat, sending, the **WebSocket frame handling** (`chat.token` appends, `chat.reset` discards the draft, `chat.plan` updates the task list, `chat.done` finalises), per-chat streaming state so parallel chats do not mix |
| `ChatView.jsx` | The conversation view and the composer (`Message` text area; Enter sends) |
| `Messages.jsx` | Renders messages as **Markdown** (`Markdown.jsx`, with GitHub-flavoured tables), citations, confidence, edit and copy |
| `Thinking.jsx` | The live **Thinking** panel: notes, tool steps with durations, the task list, then collapses to "Thought for 12s" |
| `RunDetails.jsx` | A dialog with the trace: each tool, arguments, time, success |
| `HistoryPanel.jsx` | History **grouped by project**; rename, move into or out of a project, delete |
| `tree.js` | Helpers for the message tree (branches from edits) |

**Design expectations** captured earlier: parity with ChatGPT/Claude (Markdown, one scroll, streaming), nothing hard-coded, the same answer in history as live.

## 10.8 The design system and motion

`components/app/kit.jsx` is the in-app kit: `Panel`, `PageHeader`, `Btn`, `Field`, `Input`, `Textarea`, `Select`, `Segmented`, `Toggle`, `Table`, `Tabs`, `Badge`, `Notice`, `ErrorNote`, `Loading`, `Empty`, `Confirm`, `KV`, `Json`, `Status`, `useToast`. A cool **monochrome** palette; serif display headings with a mono caption style. The public landing page is separate (`BrandHero`, `HeroMolecules3D`) with GSAP motion and a **3D particle molecule** built with three.js. Rule from the owner: **the landing page is a features showcase only: no fake statistics and no benchmark or health widgets.**

## 10.9 Building and running

```bash
cd frontend
npm install
npm run dev                 # development server on 3000
npx next build              # production build (also type-checks pages)
npx next start -p 3000      # serve the production build
```

`next.config.mjs` sets `output: "standalone"`, so Next prints a warning that `next start` does not fully apply; for a real deploy use `node .next/standalone/server.js`. For local checks `next start` works.

---

# Part 11. Infrastructure

## 11.1 The local stack: `backend/docker-compose.yml`

| Service | Image / role | Notes |
|---|---|---|
| `db` | Postgres 16 + pgvector | Data volume `pgdata` |
| `redis` | Redis | Cache, queues, rate limits |
| `mlflow` | MLflow server | Optional experiment tracking (SQLite store) |
| `migrate` | one-shot | Runs `alembic upgrade head` and exits |
| `api` | the FastAPI app | Port 8000; `EXTRAS: chem,ai,ml,memory`; mounts `./.data` and the `mem0data` volume |
| `worker` | `python -m app.worker --queue cpu` | Screening, validation, generation, reports, agent runs |
| `heavy-worker` | `--queue heavy` | Training, docking, renders |
| `retro-models`, `retro-worker` | AiZynthFinder | A separate image with its own dependency line, and a one-shot model download |
| `phase1`, `phase1-tests`, `phase1-notebook` | one-shot ML commands | Run the ML CLI, the ML tests, or a notebook |

Why separate images: the API needs to be small and quick to start; the ML image carries PyTorch and PennyLane; the retrosynthesis image needs an older NumPy/RDKit line. Volumes: `pgdata`, `mlflow`, `aizynth`, `mem0data`.

**Environment** comes from `backend/.env` (git-ignored). It contains database settings, the auth mode and secret, model-provider credentials, the IBM Quantum key, and the Resend key. **Never commit it.**

## 11.2 Local versus AWS: which setting changes what

| Concern | Local | AWS |
|---|---|---|
| Storage | a folder (`STORAGE_BACKEND=local`) | S3 (`aws`) |
| Queue | database or Redis | SQS with a dead-letter queue |
| Cache | Redis container | ElastiCache (Valkey) |
| Auth | `AUTH_MODE=local` | Cognito |
| Embeddings | `hash` (offline) or fastembed | Titan on Bedrock |
| Heavy jobs | `heavy-worker` container | AWS Batch on Spot EC2 |
| Email | `console` or Resend | SES or Resend |

The code reads settings through interfaces (`Storage`, `Queue`, the email function), so the same services run in both.

## 11.3 The AWS design (`infra/terraform/`)

Terraform files, one concern each: `network.tf` (VPC, subnets, security groups, **egress 6379 for the cache**), `data.tf` (RDS Postgres with pgvector, S3, KMS), `cache.tf` (**ElastiCache Valkey**), `compute.tf` (ECS Fargate API and workers, `CACHE_URL`), `batch.tf` (AWS Batch for heavy jobs on Spot), `heavy-dispatch.tf` (sending Batch jobs), `auth.tf` (Cognito), `monitoring.tf` (CloudWatch alarms, including the dead-letter queue), `variables.tf`, `outputs.tf`, `versions.tf`.

> **Status: designed and validated, not applied.** Terraform checks out, but nothing has been deployed to AWS. Deployment, Cognito wiring and the 3D viewer were deliberately left for later. The design diagrams are in `docs/diagrams/` (`aws-deployment`, `architecture`, `backend-architecture`, `security`).

## 11.4 Cost controls

Costs are controlled by design, not by hoping: scale-to-zero workers, Spot for heavy work, per-user concurrent job limits, daily GPU-minute and quantum-shot caps, a daily token cap, optional monthly allowance, per-campaign budgets in Discovery, and an **approval click before real hardware**.

---

# Part 12. Testing and verification

## 12.1 The test suite

`backend/tests/` has 40-odd files and **450+ tests**. They run on SQLite for speed and on a real Postgres for the migration test. Highlights:

| File | Covers |
|---|---|
| `test_chem.py`, `test_ml_*` | Chemistry helpers, curation, features, splits, the model, training, registry and inference, metrics |
| `test_api.py`, `test_platform_core.py` | The REST API end to end through an ASGI client, ownership and roles |
| `test_auth.py` | Sign-up, sign-in, sessions, revocation, passwords |
| `test_jobs.py`, `test_realtime.py`, `test_redis_queue.py`, `test_batch_dispatch.py` | The job lifecycle, WebSocket protocol, Redis queue, Batch dispatch |
| `test_uploads_screening.py` | The five-stage validation and chunked screening |
| `test_lab_studio.py` | Quantum Lab, generation, docking pieces |
| `test_ask.py`, `test_guardrails.py`, `test_discovery.py`, `test_toolkit.py`, `test_project_ai.py`, `test_memory_mem0.py`, `test_usage.py` | The agents, guardrails, tools, project context, memory, metering |
| `test_cache.py`, `test_ratelimit.py`, `test_email.py`, `test_literature.py`, `test_register.py` | Redis cache, limits, email, RAG, model registration |
| `test_postgres_migrations.py` | All migrations on real Postgres |

**How the tests are isolated.** A `fresh_cache` fixture and `SharedLimiter.reset_local` stop one test's cache or rate limit from leaking into another. A fake agent runner replaces the model so tests are deterministic and cost nothing.

**A principle the tests follow:** *a fixed bug gets a test that would have caught it.* Examples: the plan detector and "BACE1", the usage meter's `include_usage`, the trash route's 422, the mem0 cache paths not pointing at a home directory, the commit scope.

## 12.2 The live verification scripts (`backend/scripts/`)

| Script | What it checks against a **running** stack |
|---|---|
| `api_sweep.py` | Every operation in the OpenAPI spec (110): refused without sign-in, never a 5xx on junk input, another user's project returns 404 |
| `live_flows.py` | Predict uses both production models, the cache speeds up repeats, the Quantum Lab lists both, and a Studio job runs on the worker and scores candidates |
| `agent_journeys.py` | Twenty realistic agent conversations over the WebSocket |
| `ibm_hardware_check.py` | The trained circuit on real IBM hardware versus the simulator |

Their recorded output is in `docs/results/verification/`.

## 12.3 Browser journeys

Playwright scripts (kept outside the repository in the working scratch area) drove the product like a person: sign up and sign in, the greeting in three time zones, thinking steps syncing across two tabs, every project tab, project chat using project knowledge, history rename and move, the usage meter, the alert toggle, the memory panel, and ten Predict journeys (aspirin, caffeine, sodium oxide, a typo, gibberish, a broken SMILES, a salt, a huge molecule, empty input). They were what found the memory failure, the stale reads and the plan-detector bug that unit tests had not.

## 12.4 What has not been verified, honestly

- AWS deployment and Cognito (not done).
- The 3D molecule viewer (researched only; recommendation: 3Dmol.js with an RDKit conformer or PubChem 3D).
- The curated literature index (waiting for the list).
- The five-seed formal benchmark for the multi-task model (one split only).
- Scalability under real concurrent load (the local stack is single-node).

---

# Part 13. Operations cookbook

Commands you will actually run. The compose project name used during development is `hqnnfe`; use your own with `-p`.

## 13.1 Bring the stack up

```bash
cd backend
docker compose -p hqnnfe up -d db redis            # data services
docker compose -p hqnnfe build api worker          # build the API/worker images (slow the first time)
docker compose -p hqnnfe up -d migrate api worker  # migrate runs first, then API and worker
curl localhost:8000/health                          # → 200
docker logs hqnnfe-api-1 | grep "registered production models"   # confirms the trained models
```

Frontend:

```bash
cd frontend && npx next build && npx next start -p 3000    # then open http://localhost:3000
```

## 13.2 Database

```bash
docker compose -p hqnnfe run --rm migrate               # apply migrations (alembic upgrade head)
docker exec hqnnfe-db-1 psql -U hqnn -d hqnn -c "select version_num from alembic_version"   # expect 0011
```

## 13.3 Data and models

```bash
python -m app.ml.cli datasets                                   # list datasets
python -m app.ml.cli build --jobs 4                             # download, curate, merge, featurise, split
bash scripts/train_full.sh                                      # the full run: select, then train and promote both ensembles
python -m app.ml.cli predict --registry R --name hqnn "CCO"     # command-line prediction
python -m app.ml.register                                       # sync ml_models rows with the registry
python scripts/model_report.py                                  # regenerate docs/results/full-model.md
python scripts/training_doc.py                                  # regenerate docs/TRAINING.md
python scripts/ibm_hardware_check.py --backend ibm              # run on IBM hardware (--backend local for a dry run)
```

Run these inside the **heavy image** (`hqnn-phase2-heavy:local`), which has PyTorch and PennyLane.

## 13.4 Reference data

```bash
python -m app.chem.approved build      # rebuild the 4,029-drug library from DrugCentral
python -m app.literature seed          # fill the literature index from PubMed (after you have the list)
python -m app.literature count
```

## 13.5 Run the tests

```bash
docker run --rm -u root -e HOME=/tmp -v "$(pwd):/w" -w /w hqnn-phase2-heavy:local sh -c \
  'pip install -q pytest pytest-asyncio aiosqlite >/dev/null && python -m pytest -q -p no:cacheprovider tests'
```

On Windows with Git Bash, set `MSYS_NO_PATHCONV=1` first (see Part 15) and use `$(pwd -W)` for the mount path.

## 13.6 Verify a running stack

```bash
python scripts/api_sweep.py                                       # all endpoints
PYTHONPATH=scripts python scripts/live_flows.py                   # models, cache, Quantum Lab, Studio
docker exec -i hqnnfe-api-1 python - < scripts/agent_journeys.py  # the agent, 20 checks
```

## 13.7 Read the logs

```bash
docker compose -p hqnnfe logs -f api worker
docker logs hqnnfe-api-1 --since 10m 2>&1 | grep -E "ERROR|Traceback"
```

Logs are JSON lines with `ts`, `level`, `logger`, `msg`, `request_id`, `path`, `status`, `ms`.

## 13.8 Safe habits

- **Never commit `.env`** or paste keys into a chat. If you do, rotate them.
- Commit and push in small steps; run the relevant tests first.
- After changing backend code, **rebuild the image** (`docker compose build api worker`), because the container runs the baked-in code, not your working tree.
- Prefer the dedicated scripts over ad-hoc commands, so a check is repeatable.


---

# Part 14. End-to-end stories

Each story follows one realistic action through every layer. If you can narrate these without looking, you understand the system.

## Story 1: a new user's first ten minutes

1. **Sign up.** On `/login` the user picks the *Sign up* tab and submits name, email and password. The browser calls `POST /auth/signup`. `services/auth.py` hashes the password with **scrypt**, inserts a `users` row, creates an `auth_sessions` row, and returns a signed token carrying the session id (`sid`). The browser stores `{token, exp}` in `localStorage` (`eb.session`) and navigates to `/app`.
2. **The greeting.** `GET /me` returns the name. `lib/user.js` reads the **browser's** clock (not the server's) and picks "Good morning", "Good afternoon" or "Good evening", so it is correct in any time zone.
3. **A project.** The user creates one. `POST /projects` creates the `projects` row and a `project_members` row making them `owner`; `audit_log` records the creation **in the same transaction**.
4. **A prediction.** On Predict they type `aspirin` and click Search: `GET /molecules/search` hits the cache then PubChem. They choose **Both** and click Run: `POST /predict` (Part 5). The server standardises, computes RDKit values, predicts with both production ensembles (cache miss, about 3.5 s), stores a `prediction_runs` row plus about 70 `prediction_values`, adds the molecule to the project at stage `screened`, finds the nearest approved drugs, and returns the report.
5. **What they see.** The hero panel, a table with Quantum and Classical columns and confidence badges, exact properties, rule filters and the nearest drugs (acetylsalicylic acid at 100%).
6. **Moving it along.** On the project's board they drag aspirin to `shortlisted`: `PUT /projects/{id}/molecules/{id}/stage`, recorded in `stage_history`.
7. **Leaving.** They click sign out: `POST /auth/logout` revokes the `auth_sessions` row. Any other tab holding the same token gets 401 on the next call, because the session check runs on every request.

## Story 2: screening 5,000 molecules

1. **Upload.** Screening page: choose a CSV. `POST /uploads` creates an `uploads` row and returns a **presigned POST**. The browser uploads straight to storage; the size limit is part of the signed policy.
2. **Validate.** `POST /uploads/{id}/complete`. 5,000 rows is the inline limit, so validation runs in the request (`chem/upload_validation.py`, five stages). The **report** shows: file OK, SMILES column found, 31 empty rows, 12 duplicates, 4 mixtures, 3 metals. Issues are stored in `upload_issues`; the user can download `issues.csv`.
3. **Confirm.** They pick *Oral drug* and click Run: `POST /uploads/{id}/confirm` creates a `batch_screen` **job** (`queued`), with an idempotency key so a double click makes one.
4. **Enqueue.** After the commit succeeds, a message goes to the `cpu` queue (Redis locally, SQS in AWS).
5. **Worker.** A worker receives it and **claims** the job with a conditional `UPDATE`. It processes **500 molecules per chunk**: standardise, predict (using the cache), evaluate the constraint set, store `prediction_runs`, update `progress_pct`, **checkpoint**, and `emit` a `job.progress` event.
6. **Live progress.** Each `emit` writes a `job_events` row and `NOTIFY`s Postgres. The API's hub forwards it to the user's WebSocket; the progress bar moves. If the user closes the tab, the job keeps running.
7. **A crash.** Suppose the worker is killed at chunk 6. Its heartbeat stops. The queue message becomes visible again, another worker claims the **stale** running row, loads the checkpoint and resumes at chunk 6.
8. **Finish.** Status `succeeded`; a notification is created; because it ran over 60 seconds an **email** may be sent (if the user has alerts on and email is configured).
9. **Afterwards.** The user changes the constraint set to *CNS-active* and clicks reapply: `POST .../screening/reapply` re-evaluates the **stored** predictions against the new rules **without running any model**, instantly. They sort by soft score, shortlist 50, and export a CSV (escaped against formula injection).

## Story 3: asking the AI about a target

Scenario: *"What does UniProt say BACE1 does, what are the two most potent ChEMBL binders, and what does our model predict for hERG on aspirin?"*

1. **Frame.** `chat.send` over the WebSocket with the client-made chat id.
2. **Allowance and context.** `check_allowance` passes; the project's instructions and knowledge are loaded; memory is recalled.
3. **Input guardrail.** The text contains domain words (`BACE1`, `ChEMBL`, `hERG`), so it is on-topic without a model call.
4. **The agent runs.** The model writes a task list (`update_plan`) and calls `uniprot_target("BACE1")`, `chembl_bioactivity("BACE1")` and `lookup_pubchem("aspirin")`, then `predict_properties` on aspirin's SMILES. The UI shows each as a step with a duration.
5. **Database hiccup.** Suppose ChEMBL returns an error. `safe_call` returns it **as data** (`error: HTTP 500`); the agent states that ChEMBL was unavailable rather than inventing potencies. (This happened for real during development: ChEMBL's API had an outage.)
6. **The answer.** A table: BACE1 function (UniProt), the top two binders with IC50 values (labelled **measured**), and aspirin's hERG probability (labelled **predicted**) with its confidence.
7. **Output guardrail.** Every number (IC50 values, the probability, the confidence) is checked against the tool results. All trace, so the answer is released.
8. **After.** The answer, citations, Thinking steps and trace are stored; tokens (about 13,000) are recorded under `ask`; `chat.done` arrives. The usage meter in Settings rises by about 2.6% of the daily cap.
9. **Next day.** Opening the chat from History shows the identical Thinking and answer, because they are stored, not regenerated.

## Story 4: a Discovery campaign

1. In a project the user writes a goal: *"Find drug-like BACE-1 inhibitors and dock the best five."* A **budget** is set.
2. `agent.start` → `DiscoveryService.propose` (editor role required). The planner picks the `optimise` playbook and fills the parameters; `compose` validates; the plan rows are stored as `awaiting_plan_approval` with estimated time and budget per step and approval flags.
3. The user reviews the plan and approves (`agent.approve_plan`). The run becomes a `agent_run` **job**.
4. Step 1 (`filter_results`): read-only, runs immediately. Step 2 (`start_generation`): needs approval, so the run **parks** (`waiting_approval`). The worker is **released**. The user approves the step; `requeue_parked` puts the job back on the queue.
5. The generation job runs as a **child job**; the campaign stays parked until it ends, then resumes.
6. Step 3 (`run_docking`) also needs approval. The user approves; docking runs.
7. If the running cost estimate would exceed the cap, the run parks as `parked_budget` for the user to raise the budget or stop.
8. The last step `make_report` writes the AI Research Report (a PDF job). The run is `finished`. Every approval has a who and a when.

## Story 5: training and promoting a model

1. `python -m app.ml.cli build` produces the prepared table, scaffold-split.
2. `bash scripts/train_full.sh` runs the **selection**: six set-ups, one member each, compared on validation. The winner's settings are read by `select_config.py`.
3. The final ensembles train (5 members each), in parallel processes, checkpointing every epoch, and are written as **candidate** versions. Each gets a model card with the dataset hash, seeds, parameter counts and the code commit.
4. `compare_models` decides promotion: the candidate must win more tasks than it loses and not lose more than 5% relative anywhere. Both are promoted (the `PRODUCTION` file now names them).
5. On the next API start `register` makes `ml_models` rows. In a running API, `reload_if_changed` picks up the new version without a restart.
6. The next prediction has a **new cache key** (it contains the version), so it is a miss and is computed by the new model. Old prediction runs still point at their old version, so history stays truthful.
7. `model_report.py` and `training_doc.py` regenerate the reports from the metric files.

## Story 6: why a read right after a write used to be stale

1. A request handler wrote a project document and returned.
2. With the framework's default dependency scope, the **commit happened after the response was sent**.
3. The browser's next request (the list) could arrive before the commit, and see the old state. Measured: 3 of 40 pairs, and 50 of 100 in a heavier loop, were stale.
4. Fix: `Depends(get_db, scope="function")`, so the commit happens **before** the response. Measured afterwards: 0 of 135.
5. Lesson: the effect was only visible by **measuring a write-then-read loop**, not by reading the code or running the unit tests.

---

# Part 15. Things that went wrong, and why

A short field guide. Most are environment problems, which are the ones that cost the most time.

| Symptom | Real cause | Fix |
|---|---|---|
| A Docker path like `/dev/sda1` becomes `C:/Program Files/Git/...` | **Git Bash rewrites** anything that looks like a Unix path in arguments | `export MSYS_NO_PATHCONV=1`, and use `$(pwd -W)` for host paths |
| `docker run` with a script on stdin silently does nothing | The container needs stdin attached | Use `docker run -i` / `docker exec -i` |
| Docker engine crashed during training | Memory: training plus another heavy job exceeded the VM's RAM | `.wslconfig` `memory=` (12 GB for training, 8 GB normally), restart Docker; training **resumed from checkpoints** |
| `next start` serves a stale build, with `ChunkLoadError` | An **old `next start` process** still holds port 3000 | Find node processes by command line and stop them, then rebuild and start once |
| Frontend server "killed" for memory | The tooling stops background servers when the machine is critically low on RAM | Free memory, start it again when asked |
| Every `/memory` call returned 500 | mem0, fastembed and Hugging Face write caches under a **home directory** the API user does not have | One volume and the `MEM0_DIR`, `HF_HOME`, `FASTEMBED_CACHE_PATH` variables (9.9) |
| mem0 with Claude failed | Claude rejects setting both `temperature` and `top_p` | mem0 config with `top_p: None` |
| Usage meter stayed at 0% | Streamed calls report no usage without `include_usage=True` | Set on both agents; a test guards it |
| The agent returned only "I'll look up..." | The plan detector treated "BACE1"'s digit as a finding | Count standalone numbers only (9.4) |
| Two-part questions answered halfway | The model called one tool for a two-part question | Instruction naming which tool answers a ranking (9.6) |
| Restore in Trash returned 500 | An unknown entity type hit a dictionary lookup | A typed 422 (8.6) |
| Predict showed zeros for "sodium oxide" | The structure was refused (1 heavy atom) but the page rendered it as a report | A structured `rejection` and a single explanation card (5.6) |
| "Nearest drugs" looked hard-coded | It was: a 48-row hand list | DrugCentral build script, 4,029 drugs (5.5) |
| Reads right after writes were stale | Commit after the response (Story 6) | `scope="function"` |
| ChEMBL API returned 500 even for tiny requests | **A real outage on ChEMBL's side** | Switched the reference build to DrugCentral; the agent reports tool failures honestly instead of inventing |
| A model trained offline served predictions but had no database row | `ml_models` only updated by in-app promotion | `app.ml.register` at API start-up |
| Training could not run on a big AWS instance | The AWS free plan only allowed 2-vCPU instances and the org blocked Spot | Trained on the laptop instead (about 3.5 hours) |
| Disk full | Docker images and caches (tens of GB) | Prune images and build cache; an npm cache can also be very large |
| A secret was pasted into chat | Convenience | **Rotate it.** Put keys in `backend/.env` only, never in a chat or a commit |

**A habit that paid off repeatedly:** when something fails, read the actual server log and reproduce it with the smallest possible request, before changing code. Three of the bugs above looked like one thing and were another.

---

# Part 16. Self-test questions

Answer from memory, then check the part in brackets.

## Science

1. Why are there many valid SMILES for one molecule, and what does the platform do about it? (1.2)
2. What is the InChIKey and why is it the primary identity of a molecule? (1.2, 4.3)
3. Name the three origins of a number in a report. Why must they never be mixed? (1.5)
4. What is the difference between a random split and a scaffold split? Which does the platform use and why? (1.6)
5. What does ROC-AUC 0.5 mean? What does a negative R² mean? (1.6)
6. How is confidence computed? What caps it, and why? (1.6, 3.9)
7. Why is the loss "masked"? (1.6)
8. What does the circuit take as input and output? How many trainable parameters does it have, out of how many total? (1.7)
9. What is the classical twin and what question does it make answerable? (1.7)
10. Why did real IBM hardware give very different circuit outputs but mostly the same final calls? (1.7, 3.7)

## Backend

11. Why are routers thin and services thick? (Intro, 2.5)
12. What does `require_project` do and what are the three roles? (4.6)
13. Why return 404 rather than 403 for someone else's object? When is 403 used? (4.6)
14. What is the difference between `auth_mode` dev, local and cognito? (4.5)
15. Why does "sign out" take effect immediately when tokens are JWTs? (4.5)
16. What goes into the cache key of a prediction, and why does promotion need no invalidation? (4.7, 5.4)
17. What happens to a request if Redis is down? (4.7)
18. What is the `scope="function"` dependency fix and what did it prevent? (4.3, Story 6)
19. Why is `prediction_values` one row per property? (4.3)
20. What does immutability of prediction runs buy you? (4.3)

## Jobs and realtime

21. Why is the queue message sent after the commit? (6.2)
22. How can two workers never run the same job? (6.2)
23. What is a heartbeat for? What is a checkpoint for? (6.2)
24. What does it mean for a job to be "parked" and why does it matter? (6.2, 9.11)
25. Why `NOTIFY` and a table, not just one of them? (7.2)
26. What lets the browser recover missed events after a disconnect? (7.2)
27. Why do chat tokens not go through `NOTIFY`? (7.2)

## Features

28. What is the difference between a hard and a soft constraint? (8.1)
29. Walk through the five upload validation stages. (8.2)
30. Why does screening re-apply of constraints cost nothing? (8.2)
31. Why is generation a genetic algorithm and what is the low-confidence penalty for? (8.3)
32. What does docking return and how should the number be interpreted? (8.4)
33. What does it take to promote a model, and what protects against a quiet regression? (3.8, 8.5)
34. Why does real-hardware training always need an approval? (8.5)
35. When does a job send an email, and how can it be switched off? (8.10)

## The AI layer

36. Why can Ask AI not write anything? Is that a rule in a prompt or in the code? (9.3)
37. What are the three reasons to re-run the model in `AskService.send`? (9.4)
38. State the output guardrail in one sentence. What is exempt from tracing? (9.5)
39. What is a playbook and why use playbooks rather than free planning? (9.11)
40. Why does Discovery store its plan as rows? (9.11)
41. How does a project's knowledge document make a number "traceable"? (9.8)
42. What does memory scope mean, and what happens when the user turns memory off? (9.9)
43. Explain the "BACE1" bug in plain terms. (9.4, Part 15)
44. Why is web search not an automatic fallback? (9.12)

## Systems

45. What changes between local and AWS, and what stays the same? (11.2)
46. Why does a rebuilt image matter after changing backend code? (13.8)
47. What can you not claim about this project yet? (12.4)

---

# Part 17. Glossary and file index

## 17.1 Glossary

**ADMET.** Absorption, Distribution, Metabolism, Excretion, Toxicity.
**Adjoint differentiation.** A fast, exact way to get gradients through a simulated circuit.
**Agent.** A model in a loop that can call tools.
**Alembic.** The database migration tool.
**Ames test.** A bacterial test for whether a compound causes mutations.
**Applicability domain (AD).** The region of chemical space a model was trained on; outside it predictions are unreliable.
**Approval gate.** A point where a Discovery step stops until a person approves it.
**Ablation.** An experiment that varies one thing to see its effect.
**BACE-1.** An enzyme targeted in Alzheimer's research; a dataset and the example target here.
**BBB.** Blood-brain barrier.
**Bemis-Murcko scaffold.** A molecule's core ring system with linkers; the unit of the scaffold split.
**BOILED-Egg.** A LogP versus TPSA plot predicting gut absorption and brain penetration.
**Calibration.** Whether stated probabilities match observed frequencies.
**Canonical SMILES.** One agreed spelling of a molecule.
**Checkpoint.** Saved progress so interrupted work can resume.
**Classical twin.** The same network with the circuit replaced by a matched MLP.
**CNOT.** A two-qubit entangling gate.
**Cognito.** AWS's user sign-in service.
**Constraint set.** A named list of hard and soft rules.
**CYP.** Cytochrome P450 liver enzymes that metabolise drugs (1A2, 2C9, 2C19, 2D6, 3A4).
**Dead-letter queue.** Where a message goes after too many failed attempts.
**Deep ensemble.** Several independently trained copies of a model; their spread is the uncertainty.
**DILI.** Drug-induced liver injury.
**Docking.** Estimating how a molecule fits into a protein pocket.
**DrugCentral.** An open database of approved drugs; the source of the "nearest drugs" library.
**ECE.** Expected calibration error.
**Embedding.** A vector that represents text so similar meanings are near each other.
**Endpoint.** One predicted property.
**Entanglement.** A quantum correlation between qubits.
**ETKDG / MMFF.** Methods that generate and then relax a 3D conformer.
**Feature map.** How classical numbers become quantum rotation angles.
**Fingerprint (Morgan).** A bit vector of circular substructures.
**Funnel.** The counts of candidates surviving each stage of generation.
**Guardrail.** A code-enforced check on an agent's input or output.
**hERG.** A heart ion channel; blocking it risks dangerous arrhythmia.
**Heartbeat.** A periodic signal that a worker is alive.
**HQNN.** Hybrid quantum neural network.
**Idempotency key.** A client-chosen key so repeating a request does not repeat its effect.
**InChI / InChIKey.** A text identifier of a molecule and its 27-character hash.
**Job.** A background unit of work with a lifecycle.
**JWT.** A signed token. **JWKS** is the set of public keys that verify it.
**Kanban / board.** The funnel view of molecule stages.
**LiteLLM.** A library that gives many model vendors one interface.
**LogP / LogD.** Oil-water preference; LogD accounts for ionisation at a given pH.
**Masked loss.** A loss that ignores missing labels.
**mem0.** The memory library used for long-term memory.
**Migration.** A versioned database schema change.
**Multi-task learning.** One model predicting many targets at once.
**NOTIFY / LISTEN.** Postgres publish-subscribe.
**Out of domain.** Far from the training data.
**PAINS / Brenk.** Substructure alerts for assay interference and toxicity.
**Parked.** A job waiting on an approval or child job and holding no worker.
**Parameter-shift rule.** A way to get gradients on real quantum hardware.
**pgvector.** A Postgres extension for vector search.
**Playbook.** A known-good recipe the Discovery planner chooses and parameterises.
**Presigned URL/POST.** A short-lived signed permission to access one object in storage.
**Promotion.** Making a candidate model the production model, if it passes the rule.
**QED.** Quantitative estimate of drug-likeness, 0 to 1.
**Qubit.** The quantum unit of information.
**RAG.** Retrieval-augmented generation: fetch relevant text, then answer from it.
**RDKit.** The chemistry toolkit.
**Registry.** The directory of model versions with a PRODUCTION pointer.
**Redis.** The in-memory store used for cache, queues and rate limits.
**Resend.** The email provider configured for alerts.
**ROC-AUC.** The ranking quality of a classifier.
**SA score.** Synthetic accessibility.
**Scaffold split.** A split that keeps chemical families together.
**Scrypt.** A memory-hard password hashing function.
**Service.** A backend class holding business logic.
**Session (auth).** A revocable sign-in record. **Session (agent).** A conversation's memory.
**Soft delete.** Marking a row deleted instead of removing it.
**SMILES.** Text notation for a molecule.
**SQS.** AWS's message queue.
**Subject.** The thing on screen that Ask AI is asked about.
**Tanimoto similarity.** Overlap of two fingerprints, 0 to 1.
**Tool.** A function an agent can call.
**TPSA.** Topological polar surface area.
**Trace.** The recorded sequence of tool calls in an answer.
**Twin.** See classical twin.
**Variational circuit.** A circuit with trainable gate angles.
**Vina.** The AutoDock docking engine.
**Visibility timeout.** How long a received queue message is hidden before it reappears.
**WebSocket.** A persistent two-way connection between browser and server.

## 17.2 Where to go next

- **Design intent:** `docs/design/*.md` (twelve notes) and the diagrams in `docs/diagrams/`. When code and a note differ, the code is current.
- **Numbers and commands:** `docs/TRAINING.md`.
- **What is verified:** `docs/build-status.md` and `docs/results/verification/`.
- **Status line:** `README.md`.

## 17.3 File index

The following index is generated from the code: each Python module under `backend/app/` with its length and the first line of its docstring. It is the fastest way to find where something lives.

---

# Appendix A. The REST API

Generated from `backend/app/routers/`. Every route except the public ones requires a signed-in user (a session token or an API key). Every response error has the shape `{"error": {"code", "message", "details"}}`. The WebSocket is `/ws` (Part 7).

Security headers added to every response: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Strict-Transport-Security`, `Cache-Control: no-store`, plus an `x-request-id` for tracing.


## `access.py`: API keys and share links

| Method | Path | Access |
|---|---|---|
| POST | `/api-keys` | signed in |
| GET | `/api-keys` | signed in |
| DELETE | `/api-keys/{key_id}` | signed in |
| POST | `/share` | signed in |
| DELETE | `/share/{link_id}` | signed in |
| GET | `/s/{token}` | public |
| GET | `/local-files/{key:path}` | public |
| POST | `/local-files/{key:path}` | public |

## `ai.py`: Ask AI history, usage, memory, Discovery runs

| Method | Path | Access |
|---|---|---|
| POST | `/agent/runs` | signed in |
| GET | `/agent/runs/{run_id}` | signed in |
| POST | `/agent/runs/{run_id}/approve` | signed in |
| POST | `/agent/steps/{step_id}/approve` | signed in |
| POST | `/agent/runs/{run_id}/{action}` | signed in |
| POST | `/agent/runs/{run_id}/budget` | signed in |
| GET | `/chat/sessions` | signed in |
| PATCH | `/chat/sessions/{session_id}` | signed in |
| GET | `/chat/sessions/{session_id}/messages` | signed in |
| GET | `/usage` | signed in |
| GET | `/chat/messages/{message_id}/trace` | signed in |
| GET | `/reports/{report_id}` | signed in |
| GET | `/playbooks` | signed in |
| GET | `/memory` | signed in |
| POST | `/memory` | signed in |
| PATCH | `/memory/{fact_id}` | signed in |
| GET | `/memory/settings` | signed in |
| PUT | `/memory/settings` | signed in |
| DELETE | `/memory/{fact_id}` | signed in |
| DELETE | `/memory` | signed in |

## `auth.py`: Accounts and sessions

| Method | Path | Access |
|---|---|---|
| POST | `/auth/signup` | signed in |
| POST | `/auth/login` | signed in |
| POST | `/auth/logout` | signed in |
| GET | `/auth/sessions` | signed in |
| DELETE | `/auth/sessions/{session_id}` | signed in |
| POST | `/auth/sessions/revoke-others` | signed in |
| POST | `/auth/password` | signed in |

## `data.py`: Uploads, jobs, notifications, exports

| Method | Path | Access |
|---|---|---|
| POST | `/uploads` | signed in |
| POST | `/uploads/{upload_id}/complete` | signed in |
| GET | `/uploads/{upload_id}/report` | signed in |
| GET | `/uploads/{upload_id}/issues.csv` | signed in |
| POST | `/uploads/{upload_id}/confirm` | signed in |
| GET | `/jobs` | signed in |
| GET | `/jobs/estimate` | signed in |
| GET | `/jobs/{job_id}` | signed in |
| POST | `/jobs/{job_id}/cancel` | signed in |
| POST | `/jobs/{job_id}/retry` | signed in |
| POST | `/projects/{project_id}/screening/reapply` | signed in |
| GET | `/notifications` | signed in |
| POST | `/notifications/read` | signed in |
| GET | `/exports/{kind}/{resource_id}` | signed in |

## `health.py`: Health, the signed-in user and their settings

| Method | Path | Access |
|---|---|---|
| GET | `/health` | signed in |
| GET | `/ready` | signed in |
| GET | `/me` | signed in |
| GET | `/me/notifications` | signed in |
| PUT | `/me/notifications` | signed in |
| PATCH | `/me` | signed in |
| DELETE | `/me` | signed in |

## `lab.py`: Quantum Lab

| Method | Path | Access |
|---|---|---|
| POST | `/quantum/preview` | signed in |
| POST | `/quantum/estimate` | signed in |
| POST | `/quantum/runs` | signed in |
| GET | `/quantum/runs` | signed in |
| GET | `/quantum/runs/{run_id}` | signed in |
| POST | `/quantum/runs/{run_id}/approve` | signed in |
| POST | `/quantum/runs/{run_id}/promote` | signed in |
| POST | `/quantum/sweeps` | signed in |
| GET | `/quantum/sweeps/{sweep_id}` | signed in |
| GET | `/quantum/models` | signed in |

## `predict.py`: Predict, molecules, constraints

| Method | Path | Access |
|---|---|---|
| POST | `/predict` | signed in |
| GET | `/molecules/search` | signed in |
| POST | `/molecules/standardise` | signed in |
| GET | `/molecules/{molecule_id}/history` | signed in |
| GET | `/predict/runs/{run_id}/rerun` | signed in |
| POST | `/constraints` | signed in |
| GET | `/constraints/presets` | signed in |
| POST | `/constraints/{set_id}/evaluate` | signed in |

## `projects.py`: Projects, members, comments, targets, board, trash, knowledge

| Method | Path | Access |
|---|---|---|
| POST | `/projects` | signed in |
| GET | `/projects` | signed in |
| GET | `/projects/trash` | signed in |
| POST | `/projects/trash/{entity}/{entity_id}/restore` | signed in |
| DELETE | `/projects/trash/{entity}/{entity_id}` | signed in |
| GET | `/projects/{project_id}` | signed in |
| PATCH | `/projects/{project_id}` | signed in |
| GET | `/projects/{project_id}/knowledge` | signed in |
| POST | `/projects/{project_id}/knowledge` | signed in |
| GET | `/projects/{project_id}/knowledge/{doc_id}` | signed in |
| DELETE | `/projects/{project_id}/knowledge/{doc_id}` | signed in |
| GET | `/projects/{project_id}/members` | signed in |
| POST | `/projects/{project_id}/members` | signed in |
| POST | `/projects/{project_id}/accept` | signed in |
| PUT | `/projects/{project_id}/members/{member_id}` | signed in |
| DELETE | `/projects/{project_id}/members/{member_id}` | signed in |
| GET | `/projects/{project_id}/activity` | signed in |
| POST | `/projects/{project_id}/comments` | signed in |
| GET | `/projects/{project_id}/comments` | signed in |
| PATCH | `/projects/{project_id}/comments/{comment_id}` | signed in |
| DELETE | `/projects/{project_id}/comments/{comment_id}` | signed in |
| POST | `/projects/{project_id}/targets` | signed in |
| GET | `/projects/{project_id}/targets` | signed in |
| GET | `/projects/{project_id}/targets/{target_id}/workspace` | signed in |
| POST | `/projects/{project_id}/molecules` | signed in |
| GET | `/projects/{project_id}/board` | signed in |
| PUT | `/projects/{project_id}/molecules/{molecule_id}/stage` | signed in |
| GET | `/projects/{project_id}/export` | signed in |

## `studio.py`: Generation, retrosynthesis, docking, rendering

| Method | Path | Access |
|---|---|---|
| POST | `/generation` | signed in |
| POST | `/retrosynthesis` | signed in |
| POST | `/generation/from-failed` | signed in |
| GET | `/generation/{run_id}` | signed in |
| POST | `/docking` | signed in |
| GET | `/docking/{run_id}` | signed in |
| POST | `/render` | signed in |
| GET | `/render/{render_id}` | signed in |

**110 routes** in total, plus `/ws`.


---

# Appendix B. The 47 learned endpoints

Generated from `backend/app/ml/tasks.py`. *classification* endpoints output a probability (shown as `toxic/active` at 0.5 or above); *regression* endpoints output a number in the unit shown.

| # | Key | Name | Head | Kind | Unit |
|---:|---|---|---|---|---|
| 1 | `tox21_nr_ar` | Tox21 NR-AR | toxicity | classification |  |
| 2 | `tox21_nr_ar_lbd` | Tox21 NR-AR-LBD | toxicity | classification |  |
| 3 | `tox21_nr_ahr` | Tox21 NR-AhR | toxicity | classification |  |
| 4 | `tox21_nr_aromatase` | Tox21 NR-Aromatase | toxicity | classification |  |
| 5 | `tox21_nr_er` | Tox21 NR-ER | toxicity | classification |  |
| 6 | `tox21_nr_er_lbd` | Tox21 NR-ER-LBD | toxicity | classification |  |
| 7 | `tox21_nr_ppar_gamma` | Tox21 NR-PPAR-gamma | toxicity | classification |  |
| 8 | `tox21_sr_are` | Tox21 SR-ARE | toxicity | classification |  |
| 9 | `tox21_sr_atad5` | Tox21 SR-ATAD5 | toxicity | classification |  |
| 10 | `tox21_sr_hse` | Tox21 SR-HSE | toxicity | classification |  |
| 11 | `tox21_sr_mmp` | Tox21 SR-MMP | toxicity | classification |  |
| 12 | `tox21_sr_p53` | Tox21 SR-p53 | toxicity | classification |  |
| 13 | `clintox` | ClinTox | toxicity | classification |  |
| 14 | `herg` | hERG blockade | toxicity | classification |  |
| 15 | `ames` | AMES mutagenicity | toxicity | classification |  |
| 16 | `dili` | Drug-induced liver injury | toxicity | classification |  |
| 17 | `ld50` | Acute toxicity LD50 | toxicity | regression | log(1/(mol/kg)) |
| 18 | `carcinogenicity` | Carcinogenicity | toxicity | classification |  |
| 19 | `skin_reaction` | Skin reaction | toxicity | classification |  |
| 20 | `caco2` | Caco-2 permeability | adme | regression | log cm/s |
| 21 | `hia` | Human intestinal absorption | adme | classification |  |
| 22 | `pgp` | P-glycoprotein inhibition | adme | classification |  |
| 23 | `f20` | Bioavailability F20% | adme | classification |  |
| 24 | `pampa` | PAMPA permeability | adme | classification |  |
| 25 | `bbb` | Blood-brain barrier penetration | adme | classification |  |
| 26 | `ppb` | Plasma protein binding | adme | regression | % |
| 27 | `vdss` | Volume of distribution | adme | regression | log L/kg |
| 28 | `cyp1a2_inhibitor` | CYP1A2 inhibitor | adme | classification |  |
| 29 | `cyp2c9_inhibitor` | CYP2C9 inhibitor | adme | classification |  |
| 30 | `cyp2c19_inhibitor` | CYP2C19 inhibitor | adme | classification |  |
| 31 | `cyp2d6_inhibitor` | CYP2D6 inhibitor | adme | classification |  |
| 32 | `cyp3a4_inhibitor` | CYP3A4 inhibitor | adme | classification |  |
| 33 | `cyp2c9_substrate` | CYP2C9 substrate | adme | classification |  |
| 34 | `cyp2d6_substrate` | CYP2D6 substrate | adme | classification |  |
| 35 | `cyp3a4_substrate` | CYP3A4 substrate | adme | classification |  |
| 36 | `clearance_hepatocyte` | Hepatocyte clearance | adme | regression | uL/min/10^6 cells |
| 37 | `clearance_microsome` | Microsomal clearance | adme | regression | mL/min/g |
| 38 | `half_life` | Half-life | adme | regression | h |
| 39 | `solubility_logs` | Aqueous solubility (logS) | physchem | regression | log mol/L |
| 40 | `lipophilicity_logd` | Lipophilicity (logD) | physchem | regression |  |
| 41 | `hydration_free_energy` | Hydration free energy | physchem | regression | kcal/mol |
| 42 | `bace_inhibition` | BACE-1 inhibition | bioactivity | classification |  |
| 43 | `hiv_inhibition` | HIV replication inhibition | bioactivity | classification |  |
| 44 | `bace_pic50` | BACE pIC50 | binding | regression | pIC50 |
| 45 | `davis_affinity` | Davis kinase affinity | binding | regression | pKd |
| 46 | `kiba_affinity` | KIBA kinase affinity | binding | regression | KIBA score |
| 47 | `qed` | QED drug-likeness | drug_likeness | regression |  |

The five properties assigned in the brief for the formal study, and the representative endpoint for each:

| Property | Endpoint |
|---|---|
| toxicity | `tox21_sr_p53` |
| solubility | `solubility_logs` |
| bioactivity | `bace_inhibition` |
| drug likeness | `qed` |
| binding affinity | `bace_pic50` |

---

# Appendix C. The backend module index

Generated from the code. Format: path, length in lines, first line of the module's docstring.

```
app/agents/ask.py [358] Ask AI: a streamed request on a result (ai-agents.md). Read-only, seconds long, state in
app/agents/catalog.py [110] The tool catalogue (docs/design/ai-agents.md "Tools"): which tools exist, which are read-only,
app/agents/context.py [27] The tool context: who is acting and on what. It is passed to tools through the SDK's
app/agents/discovery.py [263] Agentic Discovery: goal → plan → rows → a step loop with approval gates and a budget cap
app/agents/executor.py [108] The real step executor: maps each Discovery tool onto the same services the website uses.
app/agents/guardrails.py [224] Guardrails (ai-agents.md "Guardrails").
app/agents/instructions.py [49] System instructions. They state the rules; the *enforcement* lives in code (read-only tools,
app/agents/memory.py [186] Long-term memory (ai-agents.md "Memory"): facts about a user's work — "works on BACE-1",
app/agents/memory_mem0.py [185] Long-term memory on the mem0 library (ai-agents.md: "mem0 can be self-hosted on the same Postgres").
app/agents/planner.py [58] Goal → playbook choice. The LLM chooses a playbook and fills parameters; `compose` validates and
app/agents/playbooks.py [157] Playbooks: known-good recipes the planner composes and parameterises
app/agents/project_context.py [164] Claude-style project context for both assistants (Ask AI and Discovery's planner).
app/agents/relevance.py [48] Second-stage relevance check for Ask AI (ai-agents.md "Guardrails").
app/agents/sdk_tools.py [295] Read-only tools as OpenAI Agents SDK function tools. Schemas come from type hints and docstrings,
app/agents/session.py [84] `AgentSession`: the Agents SDK's session interface implemented on our own tables
app/agents/steps.py [100] The "Thinking" record of one Ask turn, stored with the answer so history shows it too.
app/agents/subjects.py [100] Ask AI's subject: what the user is looking at. The server loads it, checks the user may see it,
app/agents/tool_impl.py [168] Tool implementations: plain async functions over the same service layer as the website, so every
app/agents/toolkit/chemistry.py [137] Exact chemistry: values RDKit computes deterministically, rule checks with reasons, structure
app/agents/toolkit/databases.py [212] Public science databases: measured bioactivity (ChEMBL), target biology (UniProt), structures (RCSB
app/agents/toolkit/harness.py [33] The agent's own task list, as Claude Code and Codex keep one: for a question that needs several steps
app/agents/toolkit/insight.py [80] Model insight: what the production models are, how well they did on held-out data, and how the
app/agents/toolkit/workspace.py [140] Workspace awareness: the agent can see the project and its past results, not only the one subject
app/agents/wiring.py [164] How an agent is put together on the OpenAI Agents SDK (diagram agent-design; ai-agents.md).
app/agents/ws_handlers.py [174] WebSocket handlers for Ask AI and Discovery (realtime.md "Events"). Importing this module
app/chem/approved.py [74] The approved-drug reference library behind "nearest approved drugs" (Predict, Ask AI, the agent tools).
app/chem/conformer.py [43] RDKit 3D conformers for the viewer and the Blender pipeline: ETKDG embedding, MMFF optimisation.
app/chem/constraints.py [199] The shared hard/soft constraint evaluator (docs/design/constraints.md).
app/chem/consts.py [2] 
app/chem/descriptors.py [154] Properties RDKit computes *exactly* (README section 2): physicochemical descriptors,
app/chem/elements.py [3] Element policy shared by platform validation and offline dataset curation.
app/chem/similarity.py [41] Nearest approved drugs by Morgan/Tanimoto similarity (the Molecule Report's "similar drugs").
app/chem/standardize.py [67] Platform-side standardisation: the same steps as training curation (so a molecule has one
app/chem/upload_validation.py [369] Five-stage upload validation (docs/design/upload-validation.md).
app/clients/bedrock.py [59] Amazon Bedrock: Titan embeddings (and the model id the Agents SDK's LiteLLM adapter uses).
app/clients/braket.py [41] Amazon Braket: cost/runtime estimates shown *before* a real-hardware run is approved, and the
app/clients/email.py [85] Outgoing email (job alerts). One function; the backend is chosen by EMAIL_BACKEND:
app/clients/http.py [37] Thin HTTP wrappers with retries + timeouts for external services (PubChem, RCSB, search).
app/clients/pubchem.py [77] PubChem lookup: name → structure for the Predict input box ("search a drug name").
app/clients/queue.py [216] Job queues: SQS in AWS (long polling, visibility-timeout heartbeats, DLQ redrive), a database-
app/clients/rcsb.py [25] RCSB PDB: protein structures for docking.
app/clients/search.py [68] Web search for the agents. Claude on Bedrock cannot use the SDK's hosted WebSearchTool (OpenAI
app/clients/storage.py [155] Object storage: S3 in AWS, a directory locally. Files reach the browser only through
app/config.py [101] Settings, read once from the environment. Secrets come from Secrets Manager via IAM in AWS,
app/core/cache.py [146] Shared cache for slow, repeatable work: external lookups and model predictions.
app/core/csvsafe.py [27] CSV formula-injection defence: cells starting with = + - @ (or tab/CR) are escaped on every
app/core/db.py [61] Async SQLAlchemy engine/session, shared by the API and the workers.
app/core/deps.py [115] FastAPI dependencies: current user, project access with roles.
app/core/errors.py [62] Typed application errors → consistent JSON responses.
app/core/logging.py [30] Structured JSON logs to stdout (CloudWatch). One line per event, no secrets.
app/core/ratelimit.py [56] Rate limits shared by every API task (security.md "rate limit"), on the same Redis as the cache.
app/core/security.py [171] Authentication primitives: Cognito JWTs (JWKS), API keys, share-link tokens, rate limiting.
app/docking/prep.py [102] Docking preparation in pure Python (testable without Vina): parse a PDB, find the binding box,
app/docking/vina.py [100] AutoDock Vina docking (python bindings) with Meeko ligand/receptor preparation.
app/emails/templates.py [89] Branded email templates. Email clients ignore stylesheets and most layout CSS, so these are table
app/generation/generator.py [236] Molecule proposal operators (docs/design/generative-studio.md).
app/generation/loop.py [144] The round-by-round generate → validate → predict → score loop, reporting the funnel each round.
app/generation/validation.py [70] Structural validation is its own gate (generative-studio.md): generative models produce invalid
app/jobs/handlers/agent_run.py [30] Agentic Discovery as a job: advance the step loop until it parks, finishes or stops.
app/jobs/handlers/batch_screen.py [63] Batch Screening: thousands of molecules in the background, chunked, checkpointed, cancellable.
app/jobs/handlers/docking.py [50] Docking job: checkpoints every ligand (jobs.md "Long jobs and Spot").
app/jobs/handlers/generation.py [125] Generative Studio job: rounds of generate → validate → predict → score, funnel reported per round.
app/jobs/handlers/purge.py [43] The nightly purge (data-model.md "Retention"): soft-deleted rows after 30 days, raw uploads after
app/jobs/handlers/render.py [93] Render job (heavy queue, GPU Spot): an HD still and a turntable video → S3.
app/jobs/handlers/report.py [20] PDF report generation on a CPU worker (large campaigns).
app/jobs/handlers/retrosynthesis.py [47] Retrosynthesis with AiZynthFinder on its isolated worker queue.
app/jobs/handlers/training.py [96] Quantum Lab training: the quantum model and its classical twin from one run.
app/jobs/handlers/validation.py [59] Large-upload validation on a CPU worker; progress is the row count climbing.
app/jobs/runner.py [353] The worker's job runner (docs/design/jobs.md, backend-architecture diagram).
app/literature.py [86] Fill the platform's literature index (the RAG behind search_literature) from PubMed.
app/main.py [102] The API process (FastAPI on ECS Fargate): `uvicorn app.main:app`.
app/ml/baselines.py [138] Classical baselines reported next to the HQNN: Random Forest, XGBoost and Chemprop (a GNN).
app/ml/benchmark.py [267] The formal HQNN-vs-classical study (hqnn.md "Benchmark protocol").
app/ml/circuit.py [220] The 8-qubit variational circuit (docs/design/hqnn.md).
app/ml/cli.py [289] Phase-1 command line:  python -m app.ml.cli <command> ...
app/ml/curation.py [198] Curation: standardise, filter, dedupe by InChIKey and resolve conflicting labels.
app/ml/datasets.py [342] Public dataset registry and cached, checksummed downloads (docs/design/hqnn.md, ml-pipeline).
app/ml/ensemble.py [61] Deep ensemble: the spread across members is the confidence the report shows
app/ml/errors.py [7] Dependency-free ML errors, importable from the lean API image (no torch/pandas installed).
app/ml/experiments.py [111] The five experiments of hqnn.md. Each is a *sweep*: one varied parameter, a range, a seed
app/ml/features.py [150] Featurisation: ~200 RDKit descriptors + a 2048-bit Morgan fingerprint (hqnn.md architecture).
app/ml/fit.py [235] Train a deep ensemble on the pooled multi-task data and write it to the registry as a
app/ml/inference.py [176] Inference engine used by the platform's PredictionService (phase 2) and by Ask AI tools.
app/ml/losses.py [107] Masked multi-task loss: BCE for probabilities, MSE for numbers, NaN labels contribute nothing,
app/ml/metrics.py [136] Evaluation metrics in plain numpy, so they are exact, dependency-light and unit-testable.
app/ml/model.py [131] HQNN and its classical twin (docs/design/hqnn.md, diagram hqnn-model).
app/ml/parameters.py [3] Pure Quantum Lab parameter sets shared by API validation and experiment runners.
app/ml/pipeline.py [135] Phase-1 data pipeline: fetch → curate → merge → featurise → scaffold split → save.
app/ml/register.py [71] Keep the database's model rows (`ml_models`) in step with the file registry's production pointers.
app/ml/registry.py [158] Model registry on the filesystem/S3-synced directory, plus the promotion rule.
app/ml/splits.py [98] Bemis-Murcko scaffold splits (hqnn.md: "random splits flatter every model and are not used").
app/ml/synthetic.py [63] A small, deterministic, *synthetic* labelled molecule set for tests and smoke runs.
app/ml/tasks.py [124] The 47 learned endpoints and the six multi-task heads (docs/design/hqnn.md).
app/ml/train.py [207] Training loop: seeded, early-stopped, checkpointed every epoch (Spot reclaims cost minutes at
app/models/ai.py [174] Ask AI, resumable Discovery, vector memory and literature records.
app/models/base.py [37] Shared SQLAlchemy mappings and timestamp helpers.
app/models/constraints.py [56] Reusable hard/soft molecular constraint sets and immutable evaluations.
app/models/core.py [132] Identity, project workspace, shared molecule and target records.
app/models/jobs.py [177] Durable job supertype and one-to-one workflow detail records.
app/models/ml.py [118] Model cards, datasets, property catalogue and immutable prediction evidence.
app/models/seed.py [51] Idempotent local/test catalog and global constraint presets.
app/models/support.py [92] Auditing, API credentials, public sharing, notifications and reports.
app/realtime/events.py [57] Event emission: write the row, then `NOTIFY` in the same transaction (realtime.md).
app/realtime/hub.py [155] The realtime hub: one per API task.
app/realtime/protocol.py [111] Frame schemas for the WebSocket (realtime.md). Inbound frames are validated; unknown or
app/render/blender_scene.py [176] Runs *inside* Blender (headless):
app/render/pipeline.py [71] Blender render orchestration: RDKit conformer → scene JSON → headless Blender (Cycles) → ffmpeg.
app/render/scene.py [79] Scene description for the Blender renderer: atoms, bonds and optional protein pocket residues,
app/routers/access.py [94] 
app/routers/ai.py [252] 
app/routers/auth.py [70] Sign up, sign in, sign out and the list of signed-in devices (AUTH_MODE dev or local).
app/routers/data.py [115] 
app/routers/health.py [75] 
app/routers/lab.py [123] 
app/routers/predict.py [107] 
app/routers/projects.py [258] 
app/routers/studio.py [128] 
app/routers/ws.py [206] The WebSocket endpoint: auth on the first frame, ping every 25s, per-connection rate limit,
app/services/apikeys.py [45] Developer API keys: stored as SHA-256 hashes and shown exactly once (security.md).
app/services/audit.py [36] Append-only audit log, written in the same transaction as the change it records
app/services/auth.py [169] Email + password accounts and revocable sign-in sessions (AUTH_MODE dev or local).
app/services/constraints.py [93] Persisting constraint sets and evaluations (constraints.md). The pure logic is `chem.constraints`;
app/services/docking.py [106] Docking & 3D: start a docking run, read results, request a Blender render (README section 1).
app/services/explain.py [22] Atom-level heatmap for the Molecule Report: attribution from the model + an SVG drawing.
app/services/exports.py [234] One export service every result type calls into (research-workspace.md "Worth generalising"):
app/services/generation.py [114] GenerationService: start a run, results, handoffs (generative-studio.md).
app/services/jobs.py [226] JobService: create, query, cancel, retry (docs/design/jobs.md).
app/services/literature.py [134] RAG over PubMed abstracts in pgvector (ai-agents.md). Ingest → chunk → embed → store; search by
app/services/molecules.py [93] Molecules are stored once, keyed on the standardised InChIKey (data-model.md decision 1).
app/services/notifications.py [31] In-app notifications (contextual copy is produced where the job finishes: jobs/runner.notification_text).
app/services/predictions.py [262] PredictionService: the Molecule Report (docs/design/predict-and-evidence.md).
app/services/projects.py [365] Projects, members/roles, soft delete + Trash, comments, targets (research-workspace.md,
app/services/quantum.py [247] Quantum Lab (docs/design/quantum-lab.md): circuit preview, training runs, sweeps, promotion.
app/services/reports.py [127] AI Research Report and molecule reports as PDF (ai-agents.md "AI Research Report").
app/services/screening.py [110] Batch screening: validated molecules → predictions + constraint evaluation, in chunks.
app/services/share.py [75] Read-only share links (README "Projects & Sharing"): a token (stored hashed) that grants *read*
app/services/uploads.py [130] Uploads (docs/design/upload-validation.md): presigned POST straight to S3 → complete → validate
app/services/usage.py [96] Token usage: every model call is recorded against the user who caused it, by source, and the
app/tools/aizynth_assets.py [141] Download the public AiZynthFinder inference assets with resumable retries.
app/tools/aws_batch_dispatch.py [43] SQS-to-AWS-Batch dispatcher. Kept dependency-light for packaging as a Lambda zip.
app/worker.py [80] Worker entry point: `python -m app.worker --queue cpu|heavy` (the same codebase as the API).
```

---

# Appendix D. Scripts and generated documents

| Script | Purpose |
|---|---|
| `backend/scripts/train_full.sh` | The full production training run: selection, then both ensembles, then promotion |
| `backend/scripts/select_config.py` | Pick the best set-up from a selection run |
| `backend/scripts/ec2_train.sh` | The same training on a throwaway AWS instance (not used) |
| `backend/scripts/model_report.py` | Regenerate docs/results/full-model.md |
| `backend/scripts/training_doc.py` | Regenerate docs/TRAINING.md |
| `backend/scripts/ibm_hardware_check.py` | Run the circuit on IBM hardware and compare with the simulator |
| `backend/scripts/api_sweep.py` | Check every endpoint of a running API |
| `backend/scripts/live_flows.py` | Check the models, cache, Quantum Lab and Studio on a running stack |
| `backend/scripts/agent_journeys.py` | Twenty realistic Ask AI conversations over the WebSocket |
