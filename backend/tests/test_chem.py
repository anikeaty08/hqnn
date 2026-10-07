import pytest

pytest.importorskip("rdkit")
from rdkit import Chem  # noqa: E402

from app.chem import constraints as c  # noqa: E402
from app.chem import descriptors  # noqa: E402
from app.chem.upload_validation import Limits, validate_upload  # noqa: E402
from app.core.csvsafe import escape_cell, write_csv  # noqa: E402


# ---- constraints -------------------------------------------------------------------------
def R(key, kind="hard", op="lt", lo=None, hi=None, **kw):
    return c.Rule(key, kind, op, lo, hi, **kw)


def test_rule_validation():
    for bad in (
        dict(kind="maybe", op="lt", hi=1), dict(kind="hard", op="between", hi=1), dict(kind="hard", op="lt"),
        dict(kind="hard", op="gt"), dict(kind="hard", op="range", lo=2, hi=1), dict(kind="hard", op="lt", hi=1, direction="minimize"),
        dict(kind="soft", op="lt", hi=1, direction="sideways"), dict(kind="soft", op="lt", hi=1, weight=-1),
    ):  # fmt: skip
        with pytest.raises(c.ConstraintError):
            R("x", bad.pop("kind"), bad.pop("op"), bad.pop("lo", None), bad.pop("hi", None), **bad)


def test_operators_boundaries():
    assert not c.holds(R("x", op="lt", hi=500), 500) and c.holds(R("x", op="lte", hi=500), 500)
    assert not c.holds(R("x", op="gt", lo=1), 1) and c.holds(R("x", op="gte", lo=1), 1)
    r = R("x", op="range", lo=1, hi=3)
    assert c.holds(r, 1) and c.holds(r, 3) and not c.holds(r, 3.01) and not c.holds(r, 0.99)


def test_hard_failure_rejects_and_names_the_rule_with_actual_and_limit():
    ev = c.evaluate([R("mol_weight", hi=500), R("logp", "soft", "lt", hi=3, weight=1)], {"mol_weight": 612, "logp": 5.7})
    assert not ev.passed_hard and ev.failed_hard[0].actual == 612
    text = ev.explain()
    assert "mol_weight: actual 612 (must < 500)" in text and "logp: actual 5.7 (preferred < 3)" in text


def test_soft_rules_lower_the_score_but_never_reject():
    rules = [R("mol_weight", hi=500), R("logp", "soft", "lt", hi=3, weight=1), R("qed", "soft", "gte", lo=0.5, weight=3)]
    good = c.evaluate(rules, {"mol_weight": 300, "logp": 2, "qed": 0.8})
    meh = c.evaluate(rules, {"mol_weight": 300, "logp": 6, "qed": 0.3})
    assert good.passed_hard and meh.passed_hard and good.soft_score == 1.0 and 0.0 < meh.soft_score < good.soft_score


def test_weights_matter():
    a = [R("a", "soft", "lt", hi=1, weight=9), R("b", "soft", "lt", hi=1, weight=1)]
    only_b_fails = c.evaluate(a, {"a": 0, "b": 5}).soft_score
    only_a_fails = c.evaluate(a, {"a": 5, "b": 0}).soft_score
    assert only_b_fails > only_a_fails


def test_missing_value_fails_hard_and_scores_zero_soft():
    ev = c.evaluate([R("herg", hi=0.5), R("qed", "soft", "gte", lo=0.5)], {"herg": None})
    assert not ev.passed_hard and ev.results[0].reason == "no value available" and ev.soft_score == 0.0
    assert not c.evaluate([R("x", hi=1)], {"x": float("nan")}).passed_hard


def test_directional_soft_rule_normalises_between_anchors():
    maximise = R("binding", "soft", "range", 0.0, 10.0, direction="maximize")
    assert c.evaluate([maximise], {"binding": 10}).soft_score == 1.0
    assert c.evaluate([maximise], {"binding": 5}).soft_score == pytest.approx(0.5)
    minimise = R("tox", "soft", "range", 0.0, 1.0, direction="minimize")
    assert c.evaluate([minimise], {"tox": 0.0}).soft_score == 1.0 and c.evaluate([minimise], {"tox": 2.0}).soft_score == 0.0


def test_no_soft_rules_means_no_score_and_ranking_prefers_hard_pass():
    ev = c.evaluate([R("x", hi=1)], {"x": 0})
    assert ev.soft_score is None and ev.explain() == "all constraints satisfied"
    a = c.evaluate([R("x", hi=1), R("y", "soft", "lt", hi=1)], {"x": 5, "y": 0})
    b = c.evaluate([R("x", hi=1), R("y", "soft", "lt", hi=1)], {"x": 0, "y": 9})
    assert c.rank_key(b) > c.rank_key(a)  # a hard-passing molecule outranks a better soft score


def test_flip_failed_rules_into_generation_objectives():
    ev = c.evaluate([R("mol_weight", hi=500), R("logp", "soft", "lt", hi=3), R("tpsa", hi=140)], {"mol_weight": 612, "logp": 5.7, "tpsa": 90})
    assert {r.property_key for r in c.flip_failed_to_objectives(ev)} == {"mol_weight", "logp"}


def test_presets_are_valid_and_aspirin_is_oral_drug_like():
    vals = descriptors.compute(Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O"))["values"]
    for name, rules in c.PRESETS.items():
        assert rules and c.evaluate(rules, vals).passed_hard, name
    big = {**vals, "mol_weight": 700.0}
    assert not c.evaluate(c.PRESETS["Drug-like"], big).passed_hard


# ---- descriptors -------------------------------------------------------------------------
def test_descriptors_match_known_values_for_aspirin():
    d = descriptors.compute(Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O"))
    v = d["values"]
    assert v["mol_weight"] == pytest.approx(180.16, abs=0.01) and v["hbd"] == 1 and v["hba"] == 3
    assert v["tpsa"] == pytest.approx(63.6, abs=0.1) and v["ring_count"] == 1 and v["heavy_atoms"] == 13
    assert d["rules"]["lipinski"]["passed"] and d["rules"]["veber"]["passed"] and d["boiled_egg"]["gi_absorbed"]
    assert d["alerts"]["pains"] == [] and "phenol_ester" in d["alerts"]["brenk"]
    assert v["lipinski_violations"] == 0 and 0 < v["qed_exact"] < 1 and 1 <= v["sa_score"] <= 10


def test_rule_violations_are_listed():
    d = descriptors.compute(Chem.MolFromSmiles("CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC"))  # C40 alkane
    assert not d["rules"]["lipinski"]["passed"] and "LogP > 5" in d["rules"]["lipinski"]["violations"]
    assert not d["boiled_egg"]["bbb_permeant"]


# ---- csv safety --------------------------------------------------------------------------
@pytest.mark.parametrize("cell", ["=1+1", "+cmd", "-2+3", "@SUM(A1)", "\tx", "\rx"])
def test_formula_cells_are_escaped(cell):
    assert escape_cell(cell).startswith("'")


def test_normal_cells_and_numbers_untouched():
    assert escape_cell("CCO") == "CCO" and escape_cell(-3.5) == -3.5 and escape_cell(None) is None
    assert write_csv(["a", "=b"], [["=1", 2]]) == "a,'=b\n'=1,2\n"


# ---- upload validation -------------------------------------------------------------------
def V(data, name="x.csv", **kw):
    return validate_upload(data if isinstance(data, bytes) else data.encode(), name, **kw)


def codes(rep, sev):
    return {i.code for i in rep.issues if i.severity == sev}


def test_happy_path_and_summary_counts():
    rep = V("id,smiles\na,CCO\nb,c1ccccc1\n")
    assert (rep.total_rows, rep.valid, rep.errors, rep.warnings) == (2, 2, 0, 0) and not rep.fatal
    assert rep.smiles_column == "smiles" and rep.rows[0].name == "a"


@pytest.mark.parametrize(
    "data,name,code",
    [(b"", "a.csv", "empty_file"), (b"   \n", "a.csv", "empty_file"), (b"smiles\nCCO\n", "a.xlsx", "bad_extension"),
     (b"smiles\nCCO\n", "a", "bad_extension"), (b"\x00\x01\x02smiles", "a.csv", "content_mismatch"),
     (b"just text", "a.sdf", "content_mismatch")],
)  # fmt: skip
def test_file_level_errors_stop_the_pipeline(data, name, code):
    rep = V(data, name)
    assert rep.fatal and code in codes(rep, "error") and rep.valid == 0


def test_size_and_row_limits_state_the_limit():
    assert "too_large" in codes(V("smiles\nCCO\n", limits=Limits(max_bytes=5)), "error")
    rep = V("smiles\n" + "CCO\n" * 10, limits=Limits(max_rows=5))
    assert rep.fatal and "5" in rep.issues[0].message


def test_missing_smiles_column_asks_user_to_choose_then_accepts_choice():
    data = "id,structure_text\na,CCO\n"
    rep = V(data)
    assert rep.fatal and rep.needs_column_choice == ["id", "structure_text"]
    ok = V(data, smiles_column="structure_text")
    assert not ok.fatal and ok.valid == 1
    assert V(data, smiles_column="nope").fatal


@pytest.mark.parametrize("delim", [",", ";", "\t", "|"])
def test_delimiter_is_detected_not_assumed(delim):
    rep = V(f"smiles{delim}name\nCCO{delim}ethanol\nCCN{delim}ethylamine\n")
    assert rep.valid == 2 and rep.rows[1].name == "ethylamine"


def test_quoted_fields_with_embedded_commas_and_newlines():
    rep = V('smiles,notes\nCCO,"a, b"\nCCN,"line1\nline2"\nCCC,ok\n')
    assert rep.valid == 3 and rep.rows[0].extra["notes"] == "a, b" and "line2" in rep.rows[1].extra["notes"]


def test_ragged_rows_are_reported_with_row_number_and_do_not_lose_the_rest():
    rep = V("smiles,name\nCCO,a\nCCN\nCCC,c,extra\nCCCC,d\n")
    assert rep.valid == 2 and rep.error_breakdown == {"ragged_row": 2}
    assert [i.row_no for i in rep.issues if i.code == "ragged_row"] == [3, 4]


def test_bad_rows_reported_good_rows_kept():
    rep = V("smiles\nCCO\n\nnot_a_smiles\nC1CC\n")  # blank line skipped; ring never closed
    assert rep.valid == 1 and rep.error_breakdown == {"unparseable_smiles": 2}
    assert all(i.message.startswith("RDKit could not parse") for i in rep.issues)


def test_empty_smiles_cell():
    rep = V("smiles,name\n,a\nCCO,b\n")
    assert rep.valid == 1 and rep.error_breakdown == {"empty_smiles": 1}


def test_exact_duplicates_and_same_molecule_two_ways_collapse_keeping_row_numbers():
    rep = V("id,smiles\na,OCC\nb,C(O)C\nc,OCC\nd,CCO\n")
    assert rep.valid == 1 and rep.duplicates_collapsed == 3
    assert sorted(rep.rows[0].duplicate_rows) == [3, 4, 5] and "same_molecule" in codes(rep, "warning")


def test_standardisation_strips_salts_and_warns_on_mixtures():
    rep = V("smiles\nCC(=O)[O-].[Na+]\n")
    assert rep.rows[0].smiles == "CC(=O)O" and "mixture" in codes(rep, "warning")


def test_molecule_warnings_do_not_block_the_run():
    big = "C" * 120
    rep = V(f"smiles\n{big}\nc1ccccc1[As](c1ccccc1)c1ccccc1\n")
    assert rep.valid == 2 and {"many_heavy_atoms", "non_organic_element"} <= codes(rep, "warning")


def test_formula_injection_cells_are_flagged_and_escaped_in_issue_download():
    rep = V("smiles,label\nCCO,=HYPERLINK(\"http://evil\")\n")
    assert rep.valid == 1 and "formula_injection" in codes(rep, "warning")
    csv_out = rep.issues_csv()
    assert csv_out.splitlines()[0] == "row_no,severity,code,message"
    assert not any(line.startswith(("=", "+", "-", "@")) for line in csv_out.splitlines())


def test_duplicate_ids_warn_and_ids_are_dropped():
    rep = V("id,smiles\na,CCO\na,CCN\n")
    assert "duplicate_ids" in codes(rep, "warning") and rep.rows[0].name is None


def test_numeric_columns_with_bad_cells_warn_per_cell():
    rep = V("smiles,ic50\n" + "".join(f"C{'C' * i},{i}\n" for i in range(1, 12)) + "CCCCCCCCCCCCC,oops\n")
    assert "bad_number" in codes(rep, "warning") and rep.valid == 12


def test_latin1_fallback_warns():
    rep = V("smiles,name\nCCO,caf\xe9\n".encode("latin-1"))
    assert rep.encoding == "latin-1" and "latin1_fallback" in codes(rep, "warning") and rep.valid == 1


def test_utf8_bom_header_is_handled():
    rep = V(b"\xef\xbb\xbfsmiles,name\nCCO,a\n")
    assert rep.valid == 1 and not rep.fatal


def test_smi_file_without_header():
    rep = V("CCO ethanol\nCCN ethylamine\n".replace(" ", ","), "a.smi")
    assert rep.valid == 2


SDF = """
  RDKit          2D

  3  2  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.2990    0.7500    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.5981    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
  2  3  1  0
M  END
>  <ACTIVITY>
12.5

$$$$
BROKEN RECORD WITH NO ATOM BLOCK
M  END
$$$$
"""


def test_sdf_is_parsed_record_by_record_so_one_bad_record_keeps_the_rest():
    rep = V(SDF, "a.sdf")
    assert rep.total_rows == 2 and rep.valid == 1 and rep.rows[0].smiles == "CCO"
    assert rep.rows[0].extra.get("ACTIVITY") == "12.5" and "sdf_record_unparseable" in codes(rep, "error")


def test_progress_and_cancellation_hooks():
    seen = []
    rep = V("smiles\n" + "CCO\nCCN\n" * 300, progress=lambda d, t: seen.append((d, t)))
    assert seen and seen[-1] == (600, 600) and rep.valid == 2
    stopped = V("smiles\n" + "".join(f"{'C' * i}O\n" for i in range(1, 1200)), should_cancel=lambda: True)
    assert stopped.valid == 0
