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


def test_standardisation_keeps_stereochemistry():
    """Canonical-tautomer clean-up must not turn (S)- and (R)- (or E/Z) into the same molecule."""
    from app.chem.standardize import standardise_with_stats as std

    s, r = std("C[C@H](N)C(=O)O"), std("C[C@@H](N)C(=O)O")
    assert s.smiles != r.smiles and s.inchikey != r.inchikey
    # a stereocentre beside a ketone (a movable proton) is the case RDKit's default flattens
    a, b = std("C[C@H](CC)C(=O)C"), std("C[C@@H](CC)C(=O)C")
    assert a.inchikey != b.inchikey
    e, z = std("C/C=C/C(=O)O"), std("C/C=C\C(=O)O")
    assert e.inchikey != z.inchikey
