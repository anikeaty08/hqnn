"""What an API key may do. A browser sign-in is never limited by this.

Two independent limits:
* scope: `read` (look only), `run` (look and start work), `full` (everything your account can do).
* project: a key tied to one project cannot see or touch anything outside it. The check lives in
  `get_role`, so every service that asks about project access obeys it without knowing about keys."""

from __future__ import annotations

import re
import uuid
from contextvars import ContextVar

SCOPES = ("read", "run", "full")
bound_project: ContextVar[uuid.UUID | None] = ContextVar("bound_project", default=None)

_READS = ("GET", "HEAD", "OPTIONS")
# POSTs a "run" key may make: starting and managing work, and adding the molecules that work needs
_RUN_POSTS = tuple(re.compile(p) for p in (
    r"^/predict(/runs/[^/]+/save)?$",
    r"^/generation(/from-failed)?$",
    r"^/(docking|retrosynthesis)$",
    r"^/quantum/(preview|estimate|runs|sweeps)$",
    r"^/quantum/runs/[^/]+/test$",
    r"^/uploads(/[^/]+/(complete|confirm))?$",
    r"^/jobs/[^/]+/(cancel|retry)$",
    r"^/projects/[^/]+/(molecules|screening/reapply)$",
    r"^/molecules/standardise$",
    r"^/constraints/[^/]+/evaluate$",
    r"^/local-files/",
))  # fmt: skip
# account matters a limited key must never reach: it could otherwise mint itself a stronger one
_ACCOUNT = re.compile(r"^/(api-keys|auth|share|memory|me)(/|$)")
# what a project-limited key may reach at all; the project itself is then enforced by get_role
_PROJECT_AREAS = re.compile(r"^/(projects/[0-9a-fA-F-]{36}|predict|generation|docking|retrosynthesis|quantum|uploads|jobs|molecules|constraints|models|local-files)(/|$)|^/projects$")


def refusal(method: str, path: str, scope: str, project_id: uuid.UUID | None) -> str | None:
    """Why this key may not make this request, or None when it may."""
    method = method.upper()
    limited = scope != "full" or project_id is not None
    if limited and _ACCOUNT.match(path) and not (method in _READS and path == "/me"):
        return "this key cannot manage your account; use a full-access key or sign in"
    if project_id is not None:
        if not _PROJECT_AREAS.match(path) or (path == "/projects" and method not in _READS):
            return "this key is limited to one project"
    if scope == "full" or method in _READS:
        return None
    if scope == "run" and method == "POST" and any(p.match(path) for p in _RUN_POSTS):
        return None
    return "this key is read-only" if scope == "read" else "this key can start work but not change or delete things"
