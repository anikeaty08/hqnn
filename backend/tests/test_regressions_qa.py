"""Regressions found by the manual QA pass."""

from __future__ import annotations

import pytest


def test_job_runner_class_has_its_loop():
    """A refactor once left run_forever outside the class, so no worker could start."""
    from app.jobs.runner import JobRunner

    assert callable(getattr(JobRunner, "run_forever", None))
    assert callable(getattr(JobRunner, "handle", None))


def test_receptor_cleaning_keeps_one_alternate_location_and_drops_ligands():
    from app.docking import prep

    pdb = (
        "ATOM      1  N  AALA A   1      11.000  12.000  13.000  0.50 10.00           N\n"
        "ATOM      2  N  BALA A   1      11.500  12.500  13.500  0.50 10.00           N\n"
        "ATOM      3  CA AALA A   1      12.000  12.000  13.000  1.00 10.00           C\n"
        "HETATM    4  O   HOH A 100       1.000   1.000   1.000  1.00 10.00           O\n"
    )
    out = prep.clean_receptor(pdb)
    lines = [ln for ln in out.splitlines() if ln.startswith("ATOM")]
    assert len(lines) == 2 and all(ln[16] == " " for ln in lines)  # one conformer, location code blanked
    assert "HOH" not in out


def test_estimate_of_unknown_job_kind_is_a_validation_error():
    from app.core.errors import Invalid
    from app.services.jobs import estimate_cents

    with pytest.raises(Invalid):
        estimate_cents("nope", {})
