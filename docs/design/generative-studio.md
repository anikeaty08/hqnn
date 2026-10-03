# Generative Studio

Generative Studio is a pipeline — design, generate, validate, evaluate, optimise, select — not a "generate molecules" button. It is clearly different from Batch Screening: Batch Screening evaluates molecules that already exist, Generative Studio invents new ones to satisfy a goal.

Diagram: [`generative-studio.png`](../diagrams/generative-studio.png).

```mermaid
flowchart TD
    A[Choose start: scratch, seed molecule, or scaffold] --> B[Define objectives — a constraint set]
    B --> C[Generation settings: model, count, diversity]
    C --> D[Background job]
    D --> E[Round N: generate candidates]
    E --> F[Structural validation]
    F --> G[Property prediction]
    G --> H[Constraint scoring — hard reject, soft score]
    H -->|not converged| E
    H -->|converged or round limit| I[Ranked candidates]
    I --> J[Compare]
    I --> K[Shortlist]
    K --> L[Dock]
    K --> M[Report]
```

## Three ways to start

| Mode | Input | Status |
|---|---|---|
| **From scratch** | A target and objectives only | v1 |
| **From a seed molecule** | An existing molecule; generates close analogues | v1 |
| **From a scaffold** | A fixed core structure; varies only the substituents | stretch goal |

Scaffold-constrained generation is real chemistry control, but it is a meaningfully harder generation problem than the other two. It ships after scratch and seed generation are solid, not alongside them — promising all three in the first build is the kind of scope slip that sinks a solo timeline.

## Objectives are the shared constraint system

Generative Studio does not define its own goals and rules. Objectives *are* a [constraint set](constraints.md): hard rules reject a candidate outright (MW < 500, must pass Lipinski); soft rules (direction, target, weight) combine into the overall score. The score is always shown broken down by rule, never as one unexplained number — the same transparency rule as everywhere else constraints are used.

## Generation is a background job, reported round by round

A percentage bar says nothing about whether the search is working. The job reports the funnel at every round instead:

```
ROUND 2
  312 generated → 96 passed structural validation → 61 passed hard constraints → 31 scored above threshold
```

The WebSocket payload for `job.progress` on a generation job carries `{ round, generated, valid, passed_hard, scored, best_score }`, not just a percentage — this is what the live round-by-round view in the UI is built from.

## Structural validation is its own gate

Generative models produce invalid structures routinely. Validation happens **before** property prediction, as a distinct stage with its own count, reusing the same RDKit checks as [upload-validation.md](upload-validation.md): parseable, sanitizable, valid valence, no unwanted substructures, not a duplicate of something already seen this run.

## Applicability domain on generated candidates

This is the most common failure mode in generative design: an optimiser left unchecked will happily converge on molecules the model is *confused by* rather than molecules that are actually good, because an uncertain model sometimes outputs a high score by accident. Every candidate carries the same confidence and applicability-domain flag as any other prediction ([predict-and-evidence.md](predict-and-evidence.md)), and the optimiser is instructed to prefer high-confidence high-scoring candidates over low-confidence ones with the same nominal score.

## Deduplication against known compounds

Generated candidates are checked by InChIKey against `molecules` (which includes everything imported from ChEMBL and anything already in the project). A "new" molecule that turns out to be a known, already-studied compound is a useful result either way — it is reported as "already known" rather than presented as novel.

## Lineage

```sql
molecule_lineage(id, parent_molecule_id FK, child_molecule_id FK,
                  produced_by_kind,  -- generation | docking_optimization | manual_edit
                  produced_by_id,    -- the generation_run or docking_run id
                  round_number)
```

A generic edge table, not specific to one workflow, so "what changed compared to my seed?" and the Molecular Design History view work the same way whether a variant came from a generation round or from a later optimisation after docking. `generation_candidates.round_number` already tracks position within one run; `molecule_lineage` is what lets the chain cross between runs and workflows.

## Results

A grid of candidate cards, each with its score breakdown and actions:

```
┌─────────────────────────────┐
│ Candidate A        [2D]     │
│ Binding      0.91            │
│ Toxicity     Low             │
│ Solubility   High             │
│ Novelty      0.82 (new)      │
│ [View] [Compare] [Dock] [Ask AI]
└─────────────────────────────┘
```

Selecting several candidates opens the same comparison table used in Predict, ending in **Send to Docking** — the natural pipeline from Generative Studio into Docking & 3D.

## Ask AI

Per candidate: "why was this generated?", "what changed from my seed?", "what are the concerns?" At the result-set level: "what patterns do the top 20 share?" Ask AI answers from the actual generated structures and their prediction results — it is a read-only tool call over real data, not a free-text summary it invents (see [ai-agents.md](ai-agents.md)).

## Agentic Discovery can drive this

Discovery's `start_generation` tool takes exactly the parameters this page takes — a starting point, a `constraint_set_id`, a model, and generation settings — because it calls the same service the manual UI does. A goal like "generate candidates for this target, optimise for binding and low toxicity" is this same pipeline, launched by the agent instead of a form, with an approval gate before it starts (see [ai-agents.md § Approval gates](ai-agents.md#3-approval-gates)).
