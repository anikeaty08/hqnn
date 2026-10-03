# Predict and Evidence

The full Predict a Molecule flow, and the three ideas that make a single prediction trustworthy: separating prediction from constraints, separating prediction from evidence, and never hiding uncertainty.

## Flow

```mermaid
flowchart TD
    A[Input: draw, paste SMILES, search, upload] --> B[Structure validation]
    B --> C[Select target / task — optional]
    C --> D[Choose or build a constraint set]
    D --> E[Choose model: quantum, classical, both]
    E --> F[Run prediction]
    F --> G[Prediction + uncertainty]
    G --> H[Constraint evaluation]
    H -->|pass or partial| I[Shortlist]
    H -->|fail| J[Explain the failure]
    I --> K[Ask AI]
    J --> K
    K --> L[Compare] 
    K --> M[Dock]
    K --> N[Generate variants]
```

Structure validation reuses the RDKit stage from [upload-validation.md](upload-validation.md) — one molecule is the same pipeline as one row of a batch file. Constraints are the shared system in [constraints.md](constraints.md).

## Evidence: three kinds, never merged

A number on a report can come from three different places, and conflating them is the fastest way to lose a scientist's trust:

| Kind | Source | Shown as |
|---|---|---|
| **Model prediction** | The HQNN or a classical model | The main value, with its confidence |
| **Literature** | `search_literature` over PubMed abstracts | A cited claim, separate from the prediction |
| **Experimental** | A real measured value, if this exact molecule is in a training dataset | "Measured in Tox21: toxic" next to the prediction |

```
MODEL PREDICTION          toxicity: 0.82 (predicted toxic)
EXPERIMENTAL (Tox21)      toxicity: toxic — measured, SR-p53 assay
LITERATURE                2 papers report hepatotoxicity concerns  [cite]
```

The experimental row only appears when the queried molecule's InChIKey matches a row in `dataset_labels` — a small lookup table added specifically for this:

```sql
dataset_labels(id, dataset_id FK, molecule_id FK, property_key FK, value, split)
UNIQUE(dataset_id, molecule_id, property_key)
```

This is cheap to add because the datasets are already loaded to train on ([hqnn.md](hqnn.md)); it is one of the strongest trust signals the platform can offer, because it tells the user plainly when a number is a measurement rather than a guess.

## Uncertainty and applicability domain

Every prediction carries a confidence from the deep ensemble ([hqnn.md § Uncertainty](hqnn.md#uncertainty)). When a molecule sits far from anything the model was trained on, the report says so instead of presenting a confident-looking number:

```
Prediction: 0.87      Confidence: Low
⚠ This molecule is far from the training data for this property — treat with caution.
```

This is the same applicability-domain check used in Generative Studio, applied here to a single query instead of a generated batch.

## Compare against a reference

Reuses the same comparison component used for shortlists and Generative Studio results, with one slot pinned:

```
                 Current    Reference (ibuprofen)

MW               412        206
LogP             2.8        3.97
Solubility       …          …
Binding          …          —
Toxicity         Low        Low

[ Ask AI: explain the differences ]
```

## History and re-run

`prediction_runs` is insert-only ([data-model.md § Some tables are immutable by design](data-model.md#some-tables-are-immutable-by-design)). Every past prediction for a molecule is already preserved with its exact model version, dataset version and constraint set — a history view is a `SELECT`, not new infrastructure. **Re-run** pre-fills a new run's form from an old run's stored config, so the user can change one thing (a different model version, a tighter constraint) and compare the two runs directly, rather than reconstructing the original settings from memory.

## Next steps, suggested but never automatic

Every result ends the same way, consistent across Predict, Batch Screening, Generative Studio and Quantum Lab:

```
RESULT → INTERPRETATION → DECISION
```

A results page states what the numbers mean in one line ("8 of 10 constraints satisfied") and offers next actions — compare, dock, generate variants, add to project, ask AI — as buttons the user clicks. Ask AI can suggest which one makes sense next, but it never runs one on its own; that rule is the same one that governs every write tool in [ai-agents.md](ai-agents.md).
