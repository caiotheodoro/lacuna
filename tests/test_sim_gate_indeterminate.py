"""`scripts/sim_gate_indeterminate.py` and its records: the replicates of the sweep on which
the gate of `lc_gated` compares a fitted missing cell that is 0/0 in exact arithmetic, that
those are the decisions a moved last digit changes, and that the three values of
`l0_auditor_copies_trace` are narrowed to them and not reproduced (D165)."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
SIM = ROOT / "artifacts" / "sim_coverage.json"
L0, L2 = "l0_auditor_copies_trace", "l2_env_blind"

sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location(
    "sim_gate_indeterminate", ROOT / "scripts" / "sim_gate_indeterminate.py"
)
gi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gi)


def _load(name: str) -> dict:
    text = (FIXTURES / name).read_text()
    assert "/home/" not in text and "/Users/" not in text
    assert "Infinity" not in text and "NaN" not in text
    return json.loads(text)


@pytest.fixture(scope="module")
def rec() -> dict:
    return _load("sim_gate_indeterminate.json")


def test_the_record_is_about_the_committed_sweep(rec):
    committed = json.loads(SIM.read_text())
    assert (rec["reps"], rec["seed"]) == (committed["reps"], committed["seed"])
    assert set(rec["scenarios"]) == {L0, L2}
    for name, sc in rec["scenarios"].items():
        assert sc["summary_committed"] == committed["scenarios"][name]["estimators"][gi.KEY]
        assert sc["equal"] == (sc["summary_here"] == sc["summary_committed"])
        assert sc["exact"]["replicates"] == committed["reps"]
    assert set(rec["exposure_all_scenarios"]) == set(committed["scenarios"])


# A table with every cell positive: each closed form is a number.
POSITIVE = [0, 18, 2, 36, 13, 26, 12, 61]


def test_the_closed_forms_are_the_fits():
    ms = gi.models(np.array(POSITIVE))
    assert [m["closed_form_missing_cell"] for m in ms].count(None) == 1  # independence
    for m in ms:
        if m["closed_form_missing_cell"] is None:
            assert m["pairs"] == []
            continue
        exact = sum(POSITIVE) + Fraction(m["closed_form_missing_cell"])
        assert m["converged"] and abs(m["point"] - exact) < 1e-6, m["pairs"]
        assert not m["indeterminate"]


def test_a_closed_form_names_zero_over_zero_and_a_division_by_zero_apart():
    # proxy alone 3, env alone 0, proxy and env without trace 0.
    t = [0, 24, 3, 51, 0, 38, 0, 84]
    assert gi.closed_form(t, ((0, 1), (0, 2))) == "0/0"
    assert gi.closed_form(t, ((0, 1), (0, 2), (1, 2))) == "0/0"
    assert gi.closed_form(t, ((0, 1),)) == 0  # env alone is 0 and the divisor is not
    assert gi.closed_form([0, 5, 3, 0, 2, 4, 6, 9], ((0, 2), (1, 2))) == "inf"
    assert gi.closed_form(t, ()) is None
    with pytest.raises(ValueError):
        gi.closed_form([0, 1, 2, 3], ((0, 1),))


def _exact_class(item: dict) -> bool:
    """From a listed replicate's table and interval alone: a well-supported model is 0/0
    and every other well-supported point is inside the latent-class interval."""
    table, (_, lo, hi) = item["table"], item["lc_point_lo_hi"]
    sup = [m for m in item["models"] if m["converged"] and m["bic_gap"] <= 6.0]
    ind = [m for m in sup if gi.closed_form(table, m["pairs"]) == "0/0"]
    assert [m["indeterminate"] for m in sup] == [m in ind for m in sup]
    rest = [m for m in sup if m not in ind]
    return bool(ind) and all(lo <= m["point"] <= hi for m in rest)


def test_on_l0_auditor_copies_trace_the_suspects_are_the_undefined_decisions(rec):
    sc = rec["scenarios"][L0]
    decided = sc["exact"]["decided_by_an_indeterminate_model"]
    suspects = sc["suspects"]
    assert suspects and {s["rep"] for s in suspects} <= set(decided["bounded_here"])
    for s in suspects:
        assert s["bounded_here"] and _exact_class(s)
    # Every replicate with a well-supported 0/0 model is decided by it, and is few.
    n_decided = len(decided["bounded_here"]) + len(decided["refused_here"])
    assert sc["exact"]["with_a_supported_indeterminate_model"] == n_decided
    assert n_decided < 0.02 * sc["exact"]["replicates"]


def test_the_negative_result_stays(rec):
    """The replicate is not identified and no gate tried gives the committed summary."""
    sc = rec["scenarios"][L0]
    assert not sc["equal"]
    assert len(sc["suspects"]) > 1
    assert not any(w["equals_committed"] for w in sc["what_if"].values())
    # The rerun has one bounded replicate more than the artifact.
    here, committed = sc["summary_here"], sc["summary_committed"]
    assert here["finite_points"] == committed["finite_points"] + 1


def test_the_decisions_a_moved_digit_changes_are_the_ones_the_exact_classes_name(rec):
    """The jitter knows nothing of the closed forms. What it finds fragile is, on one
    scenario, only replicates decided by a 0/0 model, and on the other the one exact tie
    of D155."""
    assert rec["jitter"]["trials"] >= 20 and rec["jitter"]["ulps"] >= 1
    l0, l2 = rec["scenarios"][L0], rec["scenarios"][L2]
    assert l0["jitter_fragile"]
    for f in l0["jitter_fragile"]:
        assert f["class"] == "indeterminate" and _exact_class(f)
    decided = l0["exact"]["decided_by_an_indeterminate_model"]
    fragile = {f["rep"] for f in l0["jitter_fragile"]}
    assert fragile <= set(decided["bounded_here"]) | set(decided["refused_here"])
    assert {s["rep"] for s in l0["suspects"]} <= fragile
    (tie,) = l2["jitter_fragile"]
    assert (tie["rep"], tie["class"]) == (346, "tie")
    assert l2["exact"]["with_a_supported_indeterminate_model"] == 0


def test_an_undefined_point_moves_by_units_and_a_defined_one_does_not(rec):
    for f in rec["scenarios"][L0]["jitter_fragile"]:
        widths = {
            m["indeterminate"]: [] for m in f["models"] if m["point_range_under_jitter"] is not None
        }
        for m in f["models"]:
            if m["point_range_under_jitter"] is not None:
                lo, hi = m["point_range_under_jitter"]
                widths[m["indeterminate"]].append(hi - lo)
        assert max(widths[True]) > 1.0
        assert max(widths[False]) < 1e-6


def test_the_what_ifs(rec):
    l0, l2 = rec["scenarios"][L0]["what_if"], rec["scenarios"][L2]["what_if"]
    assert set(l0) == {"as_is", "as_is_tolerant", "refuse", "refuse_tolerant", "drop",
                       "drop_tolerant"}  # fmt: skip
    for sc in (L0, L2):
        w = rec["scenarios"][sc]["what_if"]
        assert w["as_is"]["summary"] == rec["scenarios"][sc]["summary_here"]
    # The tie of l2_env_blind is closed by a tolerance and by nothing else tried.
    assert [k for k, w in l2.items() if w["equals_committed"]] == [
        "as_is_tolerant", "refuse_tolerant", "drop_tolerant"]  # fmt: skip
    # Refusing where a supported model is 0/0 refuses every such replicate.
    sc = rec["scenarios"][L0]
    n = len(sc["exact"]["decided_by_an_indeterminate_model"]["bounded_here"])
    assert l0["refuse"]["summary"]["finite_points"] == sc["summary_here"]["finite_points"] - n


def test_the_gate_here_is_the_estimators():
    from lacuna.estimators.diagnostics import lc_gated

    for table in (POSITIVE, [0, 60, 60, 1, 60, 1, 1, 0], [0, 24, 3, 51, 0, 38, 0, 84]):
        t = np.array(table)
        est = lc_gated(t)
        if est.bounded:
            lo, hi = est.lo, est.hi
        else:
            from lacuna.estimators.latent_class import latent_class

            lc = latent_class(t)
            lo, hi = lc.lo, lc.hi
        assert gi.gate(gi.models(t), int(t.sum()), lo, hi)[0] == est.bounded


def test_the_jitter_leaves_the_estimator_as_it_found_it():
    from lacuna.estimators import loglinear

    before = gi.models(np.array(POSITIVE))
    row = {
        "rep": 0,
        "table": POSITIVE,
        "n_observed": sum(POSITIVE),
        "lc": [170.0, 0.0, 1e9],
        "estimate": type("E", (), {"bounded": True})(),
    }
    assert gi.jitter_replicate((0, row, 5, 1, 1)) is None
    assert loglinear.np is np and loglinear.math is math
    assert gi.models(np.array(POSITIVE)) == before


def test_non_finite_numbers_are_written_as_names():
    assert json.loads(gi._dump({"a": [math.inf, -math.inf, math.nan, 1.5]})) == {
        "a": ["inf", "-inf", "nan", 1.5]
    }


def test_the_kernels_record(rec):
    """Every kernel tried on this machine is on record with what it decided on the listed
    tables. One kernel moves both suspects at once, which is not the committed summary."""
    names = ["sim_gate_indeterminate_kernels.json"]
    if (FIXTURES / "sim_gate_indeterminate_aarch64.json").exists():
        names.append("sim_gate_indeterminate_aarch64.json")
    for name in names:
        k = _load(name)
        runs = k["runs"] if "runs" in k else [{"ran": True, "tables": k["tables"]}]
        assert any(r["ran"] for r in runs)
        for r in runs:
            if not r["ran"]:
                continue
            listed = {
                f["rep"] for f in rec["scenarios"][L0]["suspects"]
                + rec["scenarios"][L0]["jitter_fragile"]
            }  # fmt: skip
            assert {int(rep) for rep in r["tables"][L0]["tables"]} == listed
            for t in r["tables"][L0]["tables"].values():
                assert isinstance(t["bounded_now"], bool)
            changed = sum(
                t["bounded_now"] != t["bounded_in_record"]
                for t in r["tables"][L0]["tables"].values()
            )
            assert r["tables"][L0]["decisions_changed"] == changed
            assert not r["tables"][L0][
                "gives_the_committed_summary_if_the_rest_is_as_in_the_record"
            ]
        if "runs" in k:
            moved = [r for r in runs if r["ran"] and r["tables"][L0]["decisions_changed"]]
            assert moved, "no kernel of this machine moved a decision"


def test_the_script_zeroes_no_cell_itself():
    # The truth is hidden in `coverage.run_once` and nowhere else (AGENTS rule 3).
    source = (ROOT / "scripts" / "sim_gate_indeterminate.py").read_text()
    assert "[0] = 0" not in source and "run_once(" in source
