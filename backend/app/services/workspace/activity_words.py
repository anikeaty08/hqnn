"""One audit row as a sentence a teammate can read. Pure."""

from __future__ import annotations

JOB_WORDS = {"batch_screen": "a batch screening", "generation": "a generation run", "docking": "a docking run", "retrosynthesis": "a synthesis route search",
             "training": "a training run"}  # fmt: skip
SIMPLE = {
    ("project", "create"): "created the project",
    ("project", "update"): "changed the project's details",
    ("project", "ai_instructions"): "changed the assistant's instructions",
    ("project", "accept_invite"): "joined the project",
    ("project", "invite"): "invited someone",
    ("project", "remove_member"): "removed a member",
    ("project", "role"): "changed a member's role",
    ("project_molecule", "create"): "added a molecule",
    ("project_molecule", "restore"): "restored a molecule",
    ("project_molecule", "delete"): "removed a molecule",
    ("job", "cancel"): "cancelled a job",
    ("job", "retry"): "ran a job again",
    ("target", "create"): "added a target",
    ("project_document", "create"): "added a document for the assistant",
    ("project_document", "delete"): "removed a document",
    ("experiment_sweep", "create"): "started a model sweep",
    ("share_link", "create"): "created a share link",
    ("share_link", "revoke"): "switched off a share link",
    ("report", "create"): "wrote a report",
    ("training_run", "update"): "edited a training run’s name or notes",
    ("training_run", "promote"): "promoted a trained model",
    ("training_run", "approve_hardware"): "approved a hardware run",
}


def describe(entity_type: str, action: str, before: dict | None, after: dict | None, subject: str | None = None) -> str:
    before, after = before or {}, after or {}
    if entity_type == "job" and action == "create":
        return f"started {JOB_WORDS.get(after.get('kind'), 'a job')}"
    if entity_type == "project_molecule" and action == "decision":
        what = subject or "a molecule"
        if not after.get("decision"):
            return f"cleared the decision on {what}"
        verb = "kept" if after["decision"] == "keep" else "dropped"
        return f"{verb} {what}" + (f": {after['reason']}" if after.get("reason") else "")
    if entity_type == "project_molecule" and action == "stage":
        stage = after.get("stage")
        return f"moved {subject or 'a molecule'}" + (f" to {stage}" if stage else "")
    return SIMPLE.get((entity_type, action), f"{action.replace('_', ' ')} · {entity_type.replace('_', ' ')}")
