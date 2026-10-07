"""Importing this package registers every job handler with the runner."""

from app.jobs.handlers import (  # noqa: F401
    agent_run, batch_screen, docking, generation, purge, render, report, retrosynthesis, training, validation,
)
