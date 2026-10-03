# Constraints

One shared system for "what makes a molecule good," used by **Predict**, **Batch Screening** and **Generative Studio**. Without it, each section would grow its own ad hoc filter logic, and a rule defined in one place would mean nothing in another.

## Hard vs soft

| Kind | Meaning | Example | Effect |
|---|---|---|---|
| **Hard** | Must be true | Molecular weight < 500 | Fails outright — rejected, not scored |
| **Soft** | Preferred, with a weight | LogP < 3 | Lowers the overall score; never rejects alone |

Mixing these into one slider, as if "70% solubility" meant something on its own, is ambiguous — is that a target value or an importance weight? Keeping the two separate is what makes the result explainable: a molecule either fails a hard rule (and the user sees exactly which one, with the actual value next to the limit) or it scores lower on soft rules (and the user sees the breakdown, not one opaque number).

## Shape

```mermaid
erDiagram
    CONSTRAINT_SETS ||--o{ CONSTRAINT_RULES : has
    CONSTRAINT_RULES }o--|| PROPERTIES : targets
    CONSTRAINT_SETS ||--o{ CONSTRAINT_EVALUATIONS : "evaluated as"
    CONSTRAINT_EVALUATIONS ||--o{ CONSTRAINT_EVALUATION_RESULTS : "one per rule"

    CONSTRAINT_SETS {
        uuid id PK
        uuid project_id FK "null for global presets"
        text name "null = inline, unsaved"
        uuid created_by FK
    }
    CONSTRAINT_RULES {
        uuid id PK
        uuid constraint_set_id FK
        text property_key FK
        text kind "hard | soft"
        text operator "lt lte gt gte range"
        numeric value_min
        numeric value_max
        numeric weight "soft only"
        text direction "minimize | maximize, soft only"
    }
    CONSTRAINT_EVALUATIONS {
        uuid id PK
        uuid constraint_set_id FK
        uuid molecule_id FK
        uuid prediction_run_id FK
        boolean passed_hard
        numeric soft_score
        timestamptz created_at
    }
    CONSTRAINT_EVALUATION_RESULTS {
        uuid id PK
        uuid evaluation_id FK
        uuid rule_id FK
        numeric actual_value
        boolean passed
    }
```

This follows the same run/value split used for `prediction_runs` / `prediction_values` in [data-model.md](data-model.md): a `constraint_evaluation` is the event (this set, against this molecule, at this prediction), and `constraint_evaluation_results` is one row per rule, which is exactly what powers "why did this fail" — actual value, limit, pass or fail, per rule, not a single boolean.

## Presets

A **preset** is just a named `constraint_set` saved to a project (or global, `project_id` null, for built-ins like "Drug-like", "Oral drug", "CNS-active"). An **ad hoc** set used once for a single run has `name = null` and is never shown in the preset list. Presets and one-off sets are the same table — there is no second mechanism to keep in sync.

## Where it's used

| Section | How |
|---|---|
| **Predict** | Pick a preset or build a set before running. The report shows the prediction *and* the constraint breakdown side by side — pass/fail is never baked into the prediction itself. |
| **Batch Screening** | Apply a set to an already-screened batch to filter and rank the shortlist. The same set can be re-applied with different thresholds without re-running predictions. |
| **Generative Studio** | The set *is* the generation objective. Hard rules reject a candidate outright; soft rules (with their weight and direction) combine into the overall score shown to the user as a breakdown, not a single number. This replaces the earlier idea of generation-specific `generation_goals` / `generation_constraints` tables — same 4NF reasoning, now one mechanism instead of three. |
| **Agentic Discovery** | A plan step that screens or generates takes a `constraint_set_id` like any other caller — the agent does not get a special path. |

## "Why did this fail?" and "what should I change?"

Both come directly from `constraint_evaluation_results` — no extra inference needed:

```
Candidate 17 — ✗ failed

  Molecular weight    actual 612    limit < 500
  LogP                actual 5.7    preferred < 3

  ✓ Binding affinity   ✓ Solubility

  [ Ask AI why ]   [ Send to Generative Studio ]
```

"Send to Generative Studio" seeds a new run with this molecule and flips the failed rules into generation objectives — a real handoff between Predict and the Studio, not two disconnected tools.
