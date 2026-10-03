# Quantum-Enhanced Molecular Property Prediction

**Hybrid Quantum Neural Networks (HQNN) for de novo small-molecule drug discovery**

A web platform that predicts drug properties with a hybrid quantum-classical model, generates new candidate molecules, explains its predictions, and shows results in 3D. It is built so the core research question, *does an HQNN compete with classical models for early-stage drug screening?*, is answered on every screen, not only in a report.

> **Status:** planning. Features and user flow are agreed (this file). System design is next.

---

## 1. Problem statement

Drug discovery screens millions of candidate molecules to find the few with good pharmacological properties. Classical AI models need significant compute and can struggle with complex molecular representations.

**Goal:** build a Hybrid Quantum Neural Network that predicts

| Property | What it tells a chemist | Public data we train on |
|---|---|---|
| Toxicity | Will it harm the body? | Tox21, ClinTox, TDC (AMES, hERG, DILI, LD50) |
| Solubility | Will it dissolve so the body can absorb it? | ESOL, FreeSolv, TDC AqSol |
| Bioactivity | Does it act on the target at all? | BACE, HIV (MoleculeNet) |
| Drug-likeness | Does it look like a real oral drug? | QED + Lipinski / Veber / Ghose rules (RDKit) |
| Binding affinity | How strongly does it bind the target protein? | BACE pIC50, Davis / KIBA |

from molecular descriptors and **quantum feature maps**, then compare it with classical neural networks on **accuracy and compute cost**.

**These 5 are the properties the HQNN itself is graded on — not the platform's full scope.** The site predicts far more than 5 properties (see §2.1); these are the ones that get the quantum-vs-classical research treatment (ablations, noise tests, the honest comparison).

---

## 2. Why this beats what exists today

| Existing tool | What it does well | What it lacks, and what we add |
|---|---|---|
| ADMETlab 3.0 (free) | 119 endpoints, API, uncertainty | No generation, no AI assistant, no 3D, dated UI |
| SwissADME (free) | Radar chart, BOILED-Egg, PAINS | No toxicity, slow on large batches |
| ProTox (free) | Toxicity specialist | Toxicity only |
| Schrödinger / Chemistry42 | Generate → predict → optimize | Expensive, closed, enterprise only |
| IBM Quantum / Qiskit | Real quantum hardware | A toolkit, not a drug-discovery product |

**Our position:** the only free tool that combines *generate + predict + explain + visualize + chat* in one place, with a quantum model under the hood and an honest quantum-vs-classical comparison on every prediction.

**What we do not try to match:** ADMETlab's 400k-entry curated database, and physics-based free-energy (FEP) binding calculations. Docking is our substitute for FEP.

### 2.1 Full property coverage (matches or beats ADMETlab + SwissADME + ProTox)

The 5 properties in §1 are the HQNN's research target. Every molecule's report also carries everything below, run through classical models (RF / XGBoost / GNN ensembles) trained on the same public datasets these tools use. This is how the platform reaches **100+ endpoints**, not 5.

| Category | Endpoints | Source we train on |
|---|---|---|
| **Physicochemical** (SwissADME has 12) | MW, LogP, LogD, TPSA, HBD, HBA, rotatable bonds, molar refractivity, # rings, # aromatic rings, formal charge, fraction Csp3 | RDKit (computed, not trained) |
| **Drug-likeness rules** (SwissADME has 10) | Lipinski, Ghose, Veber, Egan, Muegge, lead-likeness, QED, synthetic accessibility, PAINS alerts, Brenk alerts | RDKit filter catalogs |
| **Absorption / Distribution** | Caco-2 permeability, human intestinal absorption (HIA), P-glycoprotein substrate/inhibitor, plasma protein binding, blood-brain barrier, volume of distribution, BOILED-Egg (GI + BBB in one plot) | TDC ADMET group, SwissADME formulas |
| **Metabolism** | CYP1A2 / 2C9 / 2C19 / 2D6 / 3A4 substrate + inhibitor (8 endpoints) | TDC ADMET group |
| **Excretion** | Clearance (hepatocyte, microsome), half-life | TDC ADMET group |
| **Toxicity** (ProTox is toxicity-only; SwissADME has 0) | AMES mutagenicity, hERG cardiotoxicity, DILI (liver), LD50 + toxicity class, carcinogenicity, skin sensitization, respiratory toxicity, acute oral toxicity | Tox21 (12 assays), ClinTox, ToxCast, TDC Tox group |
| **Bioactivity / target** (the HQNN's 5, plus more via classical models) | Toxicity, solubility, bioactivity, drug-likeness, binding affinity — **and** target-specific activity against common panels (kinases, GPCRs) | MoleculeNet, BindingDB, Davis/KIBA |

**Net result:** more toxicity coverage than SwissADME, a BOILED-Egg plot SwissADME users expect, ProTox-level toxicity detail, ADMETlab-scale endpoint count — plus the parts none of them have: generation, docking, 3D render, and an AI copilot that can explain any of these numbers.

---

## 3. Features

### 3.1 Predict a molecule
- Input by drawing (Ketcher sketcher), pasting SMILES, searching a drug name (PubChem), or uploading a file
- Structure check and clean-up with RDKit; bad input gets a fix hint, not a crash
- Choose the model: **Quantum**, **Classical**, or **Both side by side**
- **Molecule report:**
  - scorecard with radar chart
  - BOILED-Egg plot (gut absorption / brain penetration)
  - drug rules: Lipinski, Veber, Ghose, Egan, Muegge, PAINS, Brenk, synthetic accessibility
  - 100+ ADMET properties, grouped by category (see §2.1) — classical models for breadth, HQNN for the 5 core properties
  - **confidence score** on every prediction
  - **atom heatmap** showing which atoms drive toxicity or poor solubility
  - nearest known approved drugs (ChEMBL)
  - interactive 3D viewer (3Dmol.js)

### 3.2 Batch screening
- Upload CSV / SDF, preview it, pick the SMILES column
- Choose properties and model; the job runs in the background with a live progress bar
- Results table with sort, filter, and presets (e.g. "Lipinski pass + non-toxic")
- Shortlist → compare, export (CSV / SDF / PDF), or send to the Generative Studio

### 3.3 Generative Studio (de novo design)
- Start from scratch, from a seed molecule, or from a scaffold
- Set goals with property sliders and must-pass rules
- A generator proposes molecules, the HQNN scores them, and an optimizer improves them round by round, with a live chart of scores per round
- Ranked candidates, each opening its own molecule report
- "Make this safer": close variants of one molecule with better scores
- Synthesis route suggestions (AiZynthFinder retrosynthesis)

### 3.4 Docking and 3D
- Pick a molecule and a protein (PDB ID or upload); pocket auto-detected or drawn by hand
- Docking with AutoDock Vina as a second check on binding affinity
- Pose viewer: 3D pose, binding score, protein contacts
- **Cinematic render:** a Blender job renders an HD image and a turntable video of the molecule (or the protein–drug complex) for papers and posters

### 3.5 Quantum Lab
- Pick a property and dataset, then build the circuit: feature map (angle, ZZ, IQP, data re-uploading), qubit count, layers
- Circuit preview and estimated run time before anything runs
- Run on: noise-free simulator, noisy simulator (realistic hardware noise), or real hardware (Amazon Braket / IBM Quantum), with cost confirmed first
- Live loss curves, then a comparison against classical baselines (MLP, Random Forest, XGBoost, GNN)
- Promote the best model so the Predict page uses it
- **Research experiments:** feature-map and qubit/depth ablations, small-data regime (5% → 100% of training data), noise robustness, gradient variance (barren plateaus)

### 3.6 Projects and sharing
- Projects holding molecules, jobs, and reports
- Compare up to 4 molecules side by side
- AI-written PDF report per molecule (Bedrock)
- Read-only share links
- Public REST API with API keys and docs
- Job alerts in-app and by email

### 3.7 AI copilot (on every screen)
- Side panel powered by **Claude on AWS Bedrock**
- Ask in plain English: *"Why is this toxic?"*, *"Compare these two"*, *"Find soluble molecules like ibuprofen"*
- Uses tool calling: it runs the real predictor, generator, docking, and PubChem lookup, so its numbers come from the models, not from guesses
- Cites papers via literature search (PubMed abstracts, embeddings in pgvector)
- Anything it wants to start (a job, a save) waits for the user's click

---

## 4. User flow

![User flow](docs/diagrams/user-flow.png)

Editable source: [`docs/diagrams/user-flow.excalidraw`](docs/diagrams/user-flow.excalidraw) (open it at [excalidraw.com](https://excalidraw.com)). An SVG version is next to it.

**How to read it**

| Colour | Meaning |
|---|---|
| Blue | Main section, reached from the Dashboard |
| White | A screen or step the user acts on |
| Orange, dashed | Background job: the user can leave and gets notified when it finishes |
| Green | Key result screen |
| Purple band | AI copilot, available on every screen |

**Walkthrough**
1. **Entry.** The landing page shows a live demo molecule. A visitor can try one molecule as a guest (limited report, nothing saved) or sign up / log in. Signed-in users land on the **Dashboard**.
2. **Dashboard.** Recent jobs, projects, and a quick search box. From here the user opens one of six sections.
3. **Predict.** Input → structure check → model choice → **Molecule Report** → next actions (optimize in Studio, dock, render, export, save, share).
4. **Batch Screening.** Upload → map columns → choose properties → background job → results table → shortlist.
5. **Generative Studio.** Choose a start point → set goals → background optimization → live score chart → ranked candidates → synthesis route → dock.
6. **Docking & 3D.** Molecule + protein → pocket → background docking → pose viewer → Blender render → download.
7. **Quantum Lab.** Dataset → circuit → preview → backend (cost confirmed for real hardware) → background training → compare with classical → promote model to Predict.
8. **Projects & Sharing.** Projects → compare → AI PDF report → share link → API keys → job alerts.

Sections link to each other through actions rather than separate paths. For example, every candidate in the Studio opens the same Molecule Report as Predict, and "Optimize" on a report opens the Studio seeded with that molecule.

---

## 5. Tech stack (planned)

| Layer | Choice |
|---|---|
| Frontend | Next.js (React) + Tailwind, Ketcher sketcher, 3Dmol.js viewer |
| Backend | **Python FastAPI** (one backend for API and ML) |
| Background jobs | Workers for training, generation, docking, and rendering; queue on Redis locally, SQS on AWS |
| Chemistry | RDKit, AutoDock Vina, AiZynthFinder |
| Machine learning | PyTorch, PennyLane (HQNN), scikit-learn, XGBoost, Chemprop (GNN) |
| Quantum hardware | Amazon Braket or IBM Quantum (optional, small demo runs) |
| LLM | Claude on AWS Bedrock (Converse API with tool use) |
| Database | PostgreSQL + pgvector |
| 3D rendering | Blender (headless, Python script) |
| Hosting | AWS: Amplify (frontend), ECS Fargate (API), AWS Batch on Spot (heavy jobs), RDS, S3, Cognito, CloudWatch |

Final service boundaries, data model, and APIs will be decided in the system design.

---

## 6. Build phases

Built by one developer, in this order so the professor's core requirement is done first:

| Phase | Scope | Done when |
|---|---|---|
| 1. Research core | Datasets, featurization, HQNN, classical baselines, benchmark notebooks | HQNN vs classical results table for all 5 properties |
| 2. Predict + Quantum Lab | FastAPI service, Molecule Report, Quantum Lab UI, auth | A user can predict a molecule and train a circuit from the website |
| 3. Batch + Projects | Background jobs, batch screening, projects, export, API keys | 1,000 molecules screened and exported in one job |
| 4. Generative Studio + Copilot | Generator, optimization loop, Bedrock copilot with tools, PDF reports | A goal-driven run returns ranked candidates; copilot answers with tool results |
| 5. 3D, docking, Blender | Vina docking, pose viewer, Blender render jobs | A docked pose and a turntable video for a top candidate |
| 6. AWS launch | Infrastructure as code, CI/CD, monitoring, budget alerts | Public URL on AWS |

---

## 7. Known limits

- **The HQNN may not beat XGBoost or GNNs on raw accuracy.** Quantum ML on today's simulators rarely does. The comparison is framed around parameter efficiency, small-data performance, and noise behaviour, and results are reported as they come out.
- **Simulation cost doubles with every qubit**, so quantum models use 4–12 qubits, with molecular features compressed (PCA) to fit.
- **Real quantum hardware is used only for small demo runs** because of queue times and cost.
