# Research Workspace

Everything that is not specific to one of the five core science workflows: shared projects, protein targets, the molecule funnel, the Discovery Board, comments, and the handful of "production-grade" items that are cheap because earlier decisions already paid for them.

## Projects: single or shared

A project supports being worked on alone or by a team, with no extra steps for the solo case:

```sql
project_members(project_id FK, user_id FK, role, invited_by FK, invited_at, accepted_at)
PRIMARY KEY (project_id, user_id)
```

| Role | Can |
|---|---|
| **Owner** | Everything, including inviting, removing members, and deleting the project |
| **Editor** | Run jobs, edit molecules and constraint sets, comment |
| **Viewer** | Read, comment |

Creating a project inserts exactly one `project_members` row — the creator, as owner. Sharing is inviting a second member; nothing about the solo path changes.

## Comments

```sql
comments(id, project_id FK, entity_type, entity_id, author_id FK,
         parent_id FK NULL, body, created_at, edited_at, deleted_at)
```

Polymorphic the same way `audit_log` is, so a comment attaches to a molecule, a prediction run, a docking pose, or an agent run — whatever `entity_type`/`entity_id` points at — rather than only to the project as a whole. `parent_id` threads replies. Soft-deleted like `chat_messages`. Only project members can see or post comments on that project's entities.

## Targets

Docking currently points at a loose `protein_ref` string. A first-class target makes "these 500 molecules are being evaluated against this target" a real, queryable fact rather than something only implied by matching PDB ids by hand:

```sql
targets(id, project_id FK, name, uniprot_id, notes, created_at)
target_structures(id, target_id FK, pdb_id, label, source)
```

`docking_runs.target_id` and `generation_runs.target_id` reference `targets` (both nullable — a quick one-off docking run against a bare PDB id does not force creating a target first).

**Target Workspace** is a permission-checked view over existing data: a target page shows its structures, molecules docked or generated against it, linked Quantum Lab experiments, and relevant literature retrieved from `literature_chunks`. Docking, generation, and training records link through nullable target foreign keys; literature is ranked for the target by the existing retrieval service.

## Molecule funnel and lineage

```sql
-- added to project_molecules
stage  -- new | screened | shortlisted | docked | lead

stage_history(id, project_molecule_id FK, from_stage, to_stage, changed_by FK NULL, changed_at)
```

`changed_by` is null for an automatic transition (a molecule moves to `screened` the moment it gets a `prediction_run`); it is set when a user drags it on the board. `molecule_lineage` (defined in [generative-studio.md](generative-studio.md)) tracks *where a molecule came from*; `stage` tracks *where it is in this project's pipeline*. They answer different questions and are kept separate.

### Discovery Board

A kanban view over `stage`: one column per stage, molecules as cards, drag to move. The backend side of a drag is "update `stage`, write a `stage_history` row" — everything else is frontend. Of all the research-management ideas raised, this is the one most worth building as its own feature: it reuses infrastructure the funnel already needs, it is close to pure frontend work, and it is the single most demo-able piece of the whole platform — a pile of prediction results becomes a visible, draggable pipeline.

## Evidence graph — deferred, deliberately

The traceability a graph view would show already exists, relationally: a prediction points at its model version, a citation points at a literature document, a docking result points at its molecule and target, a generated candidate points at its parent. That *is* a graph; it is just stored as foreign keys and traversed by SQL joins instead of rendered as clickable nodes. Ask AI can already answer "why is this molecule associated with this target?" by querying those relationships — that only needs a tool, not new infrastructure. A rendered, interactive graph explorer is a real feature, but it is a visual layer on data we already have, so it is a stretch goal for later, not something to build now.

## Already covered by earlier decisions

These came up as if they were new features; they are mostly free given choices already made elsewhere in the design:

| Asked for | Already true, because |
|---|---|
| Plan before execute | Discovery's goal → plan → approve → run ([ai-agents.md](ai-agents.md)) |
| Agent checkpoints | Discovery's approval gates before expensive steps |
| Experiment versioning | `prediction_runs`, `agent_runs`, `training_runs` are insert-only — every run is already its own version; compare any two instead of building a separate versioning layer |
| Prediction history | Free from the same immutability |
| Re-run | Every run row already stores its full config — "re-run" pre-fills a form from it |
| Audit trail | `audit_log` already captures every create/update/delete/restore, including agent actions — needs a readable timeline view, not new backend |
| Workflow templates | The same concept as Discovery's **playbooks** — exposed for manual launch too, not a second system |

## Worth generalising

- **Cost estimate before every job**, not only Discovery steps and real quantum hardware: the same estimator, called from Batch Screening and Docking job creation too, so nothing starts a meaningful compute cost as a surprise.
- **Export**, as one service every result type (molecules, batches, reports, docking poses, experiment metadata) calls into — CSV, SDF, JSON, PDF, images — rather than a bespoke exporter per page.
- **Notification copy**, made contextual ("127 candidates passed your constraints" instead of "Job completed") — a template change on the existing `notifications` table, not a schema change.

## Deferred past v1

- **Webhooks.** The REST API and keys are already planned; pushing events to an external system is a natural v2 once the API itself is proven.
- **A rendered Evidence Graph UI**, for the reason given above.
