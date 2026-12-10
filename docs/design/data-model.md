# Data Model

PostgreSQL 16 with pgvector, normalised to 4NF. Diagram: [`database-schema.png`](../diagrams/database-schema.png) — eleven blocks: the original seven, plus constraints, targets and the molecule funnel, and quantum experiments. Collaboration and dataset ground truth are in the supporting-tables block.

## Rules every table follows

- A surrogate `id` primary key, or a composite key where the row *is* the relationship.
- Every reference is a real `FOREIGN KEY` with an index.
- Nothing is stored twice. If two tables need the same fact, one owns it and the other references it.
- Timestamps are `timestamptz`, in UTC.
- Money is integer cents, never floats.

## The normalisation decisions

### 1. Molecules are stored once

`molecules` is keyed on `inchi_key` (unique), computed after standardisation. Two users who both look up aspirin share one `molecules` row and get two `project_molecules` rows. Per-project context — a label, notes, who added it — lives on the join table, never on the molecule.

Computed descriptors (LogP, TPSA, HBD …) are not a `jsonb` column on `molecules`. They are `prediction_values` produced by a deterministic `rdkit` model, so they follow rule 2 like everything else.

### 2. One row per (run, property)

A wide predictions table would need 100+ columns, mostly `NULL`. Instead:

- `prediction_runs` — which molecule, which model version, who asked, when, and the job if it came from a batch.
- `prediction_values` — one property per row, `UNIQUE(run_id, property_key)`.
- `properties` — the key, display name, unit and category, stored once.

Adding a new ADMET endpoint is an `INSERT` into `properties`, never an `ALTER TABLE`.

### 3. `jobs` is a supertype

Fields every job has — owner, project, kind, status, progress, attempts, timestamps — live once in `jobs`. Fields only one kind needs live in that kind's detail table, joined 1 : 1 on a unique `job_id`: `generation_runs`, `docking_runs`, `renders`, and `agent_runs`. Adding a job kind adds a table, not columns, and no job row carries twenty `NULL` columns.

### 4. 4NF: independent multi-valued facts get their own tables

A model can target several properties **and** be trained on several datasets. Those two facts are independent. One `(model, property, dataset)` table would have to store every property × dataset pair, which is a 4NF violation. So:

- `model_properties(model_id, property_key)`
- `model_datasets(model_id, dataset_id, split)`
- `model_metrics(model_id, metric, split, value)`

A generation run's goals and its must-pass rules are independent in the same way, which is the clean illustration of the principle — though in the actual design, `generation_runs` references a shared `constraint_set` rather than its own goals/constraints tables, so the same mechanism is reused by Predict and Batch Screening too. See [constraints.md](constraints.md).

`jsonb` is still used where a value is genuinely one opaque payload: a tool call's arguments, an audit row's before/after snapshot.

## Shared research infrastructure

Added as the platform grew past the core five workflows. Each follows the same rules as everything above; full reasoning is in the linked note.

### Collaboration

```sql
project_members(project_id FK, user_id FK, role, invited_by FK, invited_at, accepted_at)
PRIMARY KEY (project_id, user_id)

comments(id, project_id FK, entity_type, entity_id, author_id FK,
         parent_id FK NULL, body, created_at, edited_at, deleted_at)
```

A project always has at least one member (its creator, as owner); sharing is inviting a second. `comments` is polymorphic like `audit_log` and soft-deleted like `chat_messages`. Details: [research-workspace.md](research-workspace.md).

### Constraints

```sql
constraint_sets(id, project_id FK NULL, name NULL, created_by FK)
constraint_rules(id, constraint_set_id FK, property_key FK, kind, operator,
                  value_min, value_max, weight, direction)
constraint_evaluations(id, constraint_set_id FK, molecule_id FK, prediction_run_id FK,
                        passed_hard, soft_score, created_at)
constraint_evaluation_results(id, evaluation_id FK, rule_id FK, actual_value, passed)
```

One system shared by Predict, Batch Screening and Generative Studio, following the same run/value split as `prediction_runs`/`prediction_values`. A preset is a named `constraint_set`; an ad hoc one has `name = NULL`. Full reasoning: [constraints.md](constraints.md).

### Targets

```sql
targets(id, project_id FK, name, uniprot_id, notes, created_at)
target_structures(id, target_id FK, pdb_id, label, source)
```

`docking_runs.target_id` and `generation_runs.target_id` reference this (both nullable). Details: [research-workspace.md](research-workspace.md).

`training_runs.target_id` is also nullable so Quantum Lab experiments can appear in a target's
workspace without making protein-specific context mandatory for general property-model training.

### Molecule funnel and lineage

```sql
-- added to project_molecules: stage  (new | screened | shortlisted | docked | lead)
stage_history(id, project_molecule_id FK, from_stage, to_stage, changed_by FK NULL, changed_at)
molecule_lineage(id, parent_molecule_id FK, child_molecule_id FK,
                  produced_by_kind, produced_by_id, round_number)
```

`stage` is where a molecule sits in this project's pipeline; `molecule_lineage` is where it came from — kept separate because they answer different questions. Powers the Discovery Board. Details: [research-workspace.md](research-workspace.md), [generative-studio.md](generative-studio.md).

### Quantum experiments

```sql
training_runs(id, job_id FK UNIQUE, dataset_id FK, property_key FK,
               feature_map, qubits, layers, entanglement, backend,
               sweep_id FK NULL, sweep_point_index, seed, promoted_model_id FK NULL)
experiment_sweeps(id, project_id FK, varying_param, seeds_per_point, created_by FK)
sweep_points(id, sweep_id FK, point_index, param_value)
```

A `training_runs` row is one Quantum Lab experiment — a 1:1 detail table under `jobs`, same pattern as `generation_runs` and `docking_runs`. Most runs never get a `promoted_model_id`; the lab notebook and the model registry are deliberately different sizes. Sweeps are how the ablation studies in `hqnn.md` actually get produced. Details: [quantum-lab.md](quantum-lab.md).

### Dataset ground truth

```sql
dataset_labels(id, dataset_id FK, molecule_id FK, property_key FK, value, split)
UNIQUE(dataset_id, molecule_id, property_key)
```

Lets a prediction for a molecule that happens to be in a training dataset show the actual measured value alongside the model's prediction. Details: [predict-and-evidence.md](predict-and-evidence.md).

## AI tables

| Table | Holds |
|---|---|
| `chat_sessions` | One Ask AI thread, with its subject (`subject_kind`, `subject_id`) |
| `chat_messages` | One message; `parent_id` lets edit-and-resend and regenerate branch the thread instead of rewriting it |
| `chat_message_revisions` | The previous text of an edited message, `UNIQUE(message_id, revision_no)` |
| `tool_calls` | One tool call, with status `proposed · confirmed · done` |
| `agent_runs` | One Discovery campaign: goal, playbook, status, `budget_cents`, `spent_cents`, and its `job_id` |
| `agent_steps` | One plan step: tool, args, status, estimated and actual cost, `approved_by`, `approved_at`; `UNIQUE(agent_run_id, step_no)` |
| `literature_documents` | One paper, unique on PMID or DOI |
| `literature_chunks` | A chunk with its `vector(1024)` embedding and an HNSW index; searched by cosine similarity, so no foreign keys point at it |

An approval gate is just `agent_steps.status = 'waiting_approval'` until `approved_by` is set. The plan rows **are** the plan, which is what makes a Discovery run resumable.

## History, edits and deletes

### Edits never overwrite

Before a chat message is changed, its current text is copied into `chat_message_revisions`. The same rule applies to project labels and notes through `audit_log`.

### Deletes are soft

`deleted_at` on `projects`, `project_molecules`, `chat_sessions`, `chat_messages` and `reports`. A soft-deleted row disappears from every query (a partial index keeps the "not deleted" path fast) and shows up in the Trash.

| Event | What happens |
|---|---|
| User deletes something | `deleted_at` set, row hidden, appears in Trash |
| User restores within 30 days | `deleted_at` cleared |
| 30 days pass | Nightly purge job hard-deletes it |
| User deletes their account | Everything they own is purged at once, and the deletion itself is logged |

`molecules` rows are shared between users, so they are never deleted.

### Some tables are immutable by design

`prediction_runs`, `prediction_values` and `job_events` are insert-only. A re-run adds rows; it never edits old ones. Models keep every version, marked `archived` rather than removed. The table is the history, and every old prediction still points at the exact model version that produced it.

### The audit log

`audit_log(actor_id, entity_type, entity_id, action, before, after, at)` is append-only. Every create, update, delete and restore writes a row in the same transaction as the change, so the Activity view and any rollback come from one place. Agent actions are attributed to the agent run, not to an anonymous "system".

## Supporting tables

| Table | Notes |
|---|---|
| `reports` | molecule or agent run, creator, `pdf_s3_uri` |
| `api_keys` | `key_hash` (SHA-256), `revoked_at`; the key itself is shown once |
| `share_links` | three nullable FKs (project, report, molecule) with a `CHECK` that exactly one is set, instead of an untyped `resource_id` |
| `notifications` | user, job, `read_at` |
| `job_events` | insert-only progress log per job; used to replay missed realtime events |
| `datasets`, `dataset_properties` | the public datasets and which properties each one labels |
| `uploads`, `upload_issues` | see [upload-validation.md](upload-validation.md) |

## Retention

| Data | Kept for |
|---|---|
| Soft-deleted rows | 30 days |
| Raw uploads in S3 | 30 days after validation |
| Render files | until the owning project is deleted |
| `audit_log`, `job_events` | 1 year, then archived to S3 |
| Model weights | every version, indefinitely (they are small) |
