"""`scripts/sim_gate_decision.py` and its record: what each way of settling the gate that
compares a 0/0 (D165) would change, that none of them is adopted, and that the artifact
and the estimator are the ones the record was made on (D175)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
SIM = ROOT / "artifacts" / "sim_coverage.json"
L0, L2 = "l0_auditor_copies_trace", "l2_env_blind"

sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location(
    "sim_gate_decision", ROOT / "scripts" / "sim_gate_decision.py"
)
gd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gd)
gi = gd.gi


def _load(name: str) -> dict:
    text = (FIXTURES / name).read_text()
    assert "/home/" not in text and "/Users/" not in text
    assert "Infinity" not in text and "NaN" not in text
    return json.loads(text)


@pytest.fixture(scope="module")
def rec() -> dict:
    return _load("sim_gate_decision.json")


@pytest.fixture(scope="module")
def d165() -> dict:
    return _load("sim_gate_indeterminate.json")


# --- nothing is adopted -----------------------------------------------------------------


def test_no_option_is_adopted_and_the_files_are_the_ones_the_record_was_made_on(rec):
    """A change to the gate, or a regenerated artifact, fails here until the record is
    made again and a decision entry says what was adopted (`requirements` in the record)."""
    assert rec["adopted"] is None
    assert set(rec["pins"]) == set(gd.PINNED)
    assert rec["pins"] == gd.pins(), "\n".join(rec["requirements"])


def test_the_estimator_is_the_option_called_as_is():
    """`lc_gated` has no rule for a 0/0: on a table with a well-supported indeterminate
    model it reports where `refuse` would not."""
    from lacuna.estimators.diagnostics import lc_gated
    from lacuna.estimators.latent_class import latent_class

    t = np.array([0, 60, 60, 1, 60, 1, 1, 0])
    est = lc_gated(t)
    lc = est if est.bounded else latent_class(t)
    got = gd.decisions(gi.models(t), int(t.sum()), lc.lo, lc.hi)
    assert got["as_is"] == est.bounded
    assert gd.OPTIONS["as_is"] == ("as_is", 0.0)


def test_the_requirements_name_what_the_tree_holds(rec):
    assert rec["requirements"] == gd.REQUIREMENTS
    for doc in ("PRE-REGISTRATION.md", "PREREG-TRANSFER.md"):
        assert "`lc_gated`" in (ROOT / "docs" / doc).read_text()
    for src in ("estimators/stratified.py", "thinning.py"):
        assert "lc_gated" in (ROOT / "src" / "lacuna" / src).read_text()
    assert "do not add a scenario, estimator, or witness after the freeze" in (
        (ROOT / "AGENTS.md").read_text().lower()
    )
    # Four witnesses are outside the closed forms the options are written with.
    with pytest.raises(ValueError):
        gi.closed_form([0] * 16, ((0, 1),))


def test_the_script_zeroes_no_cell_and_writes_only_its_record_and_its_page():
    source = (ROOT / "scripts" / "sim_gate_decision.py").read_text()
    assert "[0] = 0" not in source
    writes = [line.strip() for line in source.splitlines() if ".write_text(" in line]
    for line in writes:
        assert line.startswith(("path.write_text", "out.write_text", "REPORT.write_text")), line


# --- the options, on models written by hand ----------------------------------------------


def _m(gap: float, point: float, indeterminate: bool = False) -> dict:
    return {"converged": True, "bic_gap": gap, "point": point, "indeterminate": indeterminate}


def test_refuse_and_drop_differ_from_the_estimator_only_on_an_indeterminate_model():
    lo, hi, n = 100.0, 110.0, 100
    plain = [_m(0.0, 105.0), _m(3.0, 104.0), _m(9.0, 500.0)]
    assert set(gd.decisions(plain, n, lo, hi).values()) == {True}
    # A supported 0/0 model that happens to sit inside: reported as is, refused by refuse.
    inside = [_m(0.0, 105.0), _m(3.0, 107.3, True)]
    got = gd.decisions(inside, n, lo, hi)
    assert (got["as_is"], got["refuse"], got["drop"]) == (True, False, True)
    # The same model one unit outside: refused as is, reported once it is dropped.
    outside = [_m(0.0, 105.0), _m(3.0, 111.0, True)]
    got = gd.decisions(outside, n, lo, hi)
    assert (got["as_is"], got["refuse"], got["drop"]) == (False, False, True)
    # A 0/0 model outside the BIC window decides nothing under any option.
    far = [_m(0.0, 105.0), _m(6.5, 111.0, True)]
    assert set(gd.decisions(far, n, lo, hi).values()) == {True}


def test_dropping_the_best_model_moves_the_window():
    """The window is measured from the best model that is left. A model 7 above an
    indeterminate best is unsupported as is and supported once the best is dropped."""
    ms = [_m(0.0, 105.0, True), _m(7.0, 150.0)]
    got = gd.decisions(ms, 100, 100.0, 110.0)
    assert (got["as_is"], got["refuse"], got["drop"]) == (True, False, False)


def test_a_tolerance_reports_a_point_at_the_end_and_never_refuses():
    ms = [_m(0.0, 105.0), _m(1.0, 100.0 - 5e-10)]
    got = gd.decisions(ms, 100, 100.0, 110.0)
    assert (got["as_is"], got["as_is_tolerant"]) == (False, True)
    assert gd.outside_by(ms, 100, 100.0, 110.0) == pytest.approx(5e-10, rel=1e-3)
    assert gd.outside_by([_m(0.0, 105.0)], 100, 100.0, 110.0) is None
    assert gd.outside_by([_m(0.0, float("inf"))], 100, 100.0, 110.0) is None


def test_the_share_of_the_average_on_indeterminate_models():
    assert gd.average_weight([_m(0.0, 1.0), _m(0.0, 1.0, True)]) == pytest.approx(0.5)
    assert gd.average_weight([_m(0.0, 1.0), _m(3.0, 1.0)]) == 0.0


def test_wilson():
    lo, hi = gd.wilson(0, 500)
    assert lo == pytest.approx(0.0, abs=1e-12) and 0.005 < hi < 0.01
    lo, hi = gd.wilson(250, 500)
    assert lo == pytest.approx(1 - hi)


# --- the record ----------------------------------------------------------------------------


def test_the_record_is_about_the_committed_sweep_and_every_scenario(rec):
    committed = json.loads(SIM.read_text())
    assert (rec["reps"], rec["seed"]) == (committed["reps"], committed["seed"])
    # Every scenario of the artifact and no other. Not their order: the artifact's keys
    # are sorted and the record's are in the order the sweep runs them (D177).
    assert sorted(rec["committed_seed"]) == sorted(committed["scenarios"])
    assert len(rec["committed_seed"]) == len(committed["scenarios"])
    assert rec["estimator"] == gd.KEY
    assert rec["options"] == {
        name: {"rule": rule, "tolerance": tol} for name, (rule, tol) in gd.OPTIONS.items()
    }
    for name, sc in rec["committed_seed"].items():
        assert sc["replicates"] == committed["reps"]
        assert sc["summary_committed"] == committed["scenarios"][name]["estimators"][gd.KEY]
        assert sc["options"]["as_is"]["summary"] == sc["summary_here"]
        assert sc["here_equals_committed"] == (sc["summary_here"] == sc["summary_committed"])
        for o in sc["options"].values():
            assert o["equals_committed"] == (not o["cells_differing_from_committed"])
            assert o["equals_committed"] == (o["summary"] == sc["summary_committed"])


def test_it_agrees_with_d165_where_d165_looked(rec, d165):
    """Made on its own, by another script: the two scenarios D165 has, option by option,
    and its count of replicates with a well-supported 0/0 model on all seven."""
    for name, sc in d165["scenarios"].items():
        mine = rec["committed_seed"][name]
        assert mine["summary_here"] == sc["summary_here"]
        for opt, w in sc["what_if"].items():
            assert mine["options"][opt]["summary"] == w["summary"], (name, opt)
        decided = sc["exact"]["decided_by_an_indeterminate_model"]
        assert sorted(mine["with_a_supported_indeterminate_model"]) == sorted(
            decided["bounded_here"] + decided["refused_here"]
        )
    for name, e in d165["exposure_all_scenarios"].items():
        assert (
            len(rec["committed_seed"][name]["with_a_supported_indeterminate_model"])
            == e["with_a_supported_indeterminate_model"]
        )


def test_what_each_option_can_and_cannot_do(rec):
    for name, sc in rec["committed_seed"].items():
        opts = sc["options"]
        ind = set(sc["with_a_supported_indeterminate_model"])
        assert opts["as_is"]["replicates_decided_otherwise_than_as_is"] == []
        # A tolerance only reports; its count is the one the distances give.
        t = opts["as_is_tolerant"]
        assert (
            t["replicates_decided_otherwise_than_as_is"]
            == (t["of_those_reported_under_the_option"])
        )
        assert (
            len(t["replicates_decided_otherwise_than_as_is"])
            == (sc["interval_rule"]["refusals_a_tolerance_would_report"][repr(gd.TOLERANCE)])
        )
        counts = list(sc["interval_rule"]["refusals_a_tolerance_would_report"].values())
        assert counts == sorted(counts) and counts[-1] <= sc["interval_rule"]["refusals"]
        # Refusing only refuses, and only where a supported model is 0/0.
        r = opts["refuse"]
        assert r["of_those_reported_under_the_option"] == []
        assert set(r["replicates_decided_otherwise_than_as_is"]) <= ind, name
        assert set(opts["drop"]["replicates_decided_otherwise_than_as_is"]) <= ind, name
        listed = {row["rep"] for row in sc["listed"]}
        for o in opts.values():
            assert set(o["replicates_decided_otherwise_than_as_is"]) <= listed
            assert set(o["replicates_a_moved_digit_decides_otherwise"]) <= listed
        assert ind <= listed


def test_the_listed_tables_are_classified_and_decided_again_here(rec):
    """The exact class of every listed table, and the decision of the options that do not
    compare an undefined number, from the table and the interval on record. Seconds."""
    rows = [(name, r) for name, sc in rec["committed_seed"].items() for r in sc["listed"]]
    rows += [(name, r) for name, sc in rec["replication"]["scenarios"].items()
             for r in sc["listed"]]  # fmt: skip
    assert rows
    for name, r in rows:
        t = np.array(r["table"])
        ms = gi.models(t)
        assert sum(m["indeterminate"] for m in gi._supported(ms)) == r["supported_indeterminate"]
        _, lo, hi = r["lc_point_lo_hi"]
        again = gd.decisions(ms, int(t.sum()), lo, hi)
        fragile = r.get("moved_digit_trials_deciding_otherwise", {})
        for opt in ("refuse", "refuse_tolerant"):
            if not fragile.get(opt):
                assert again[opt] == r["decisions"][opt], (name, r["rep"], opt)
        assert r["covers_if_reported"] == (lo <= r["n_true"] <= hi)


def test_the_other_seeds(rec):
    rep = rec["replication"]
    assert rep["seeds"] == list(gd.SEEDS) and rec["seed"] not in rep["seeds"]
    assert list(rep["scenarios"]) == list(rec["committed_seed"])
    for sc in rep["scenarios"].values():
        assert sc["replicates"] == rep["reps_per_seed"] * len(rep["seeds"])
        k = sc["with_a_supported_indeterminate_model"]
        assert k == len(sc["listed"]) == sum(sc["per_seed"].values())
        assert sc["rate"] == k / sc["replicates"]
        lo, hi = sc["rate_wilson_95"]
        assert lo <= sc["rate"] <= hi
        assert {r["seed"] for r in sc["listed"]} <= set(rep["seeds"])
        for opt in gd.OPTIONS:
            assert sc["reported_under"][opt] == sum(r["decisions"][opt] for r in sc["listed"])
        # Refusing reports none of them.
        assert sc["reported_under"]["refuse"] == 0


def test_the_kernels(rec):
    ker = rec["kernels"]
    assert ker["tables"] == len(gd.all_tables(rec)) > 0
    assert None in ker["kernels_run"] and len(ker["kernels_run"]) >= 3
    assert set(ker["count"]) == set(gd.OPTIONS)
    for opt, rows in ker["tables_decided_differently_between_kernels"].items():
        assert ker["count"][opt] == len(rows)
        for row in rows:
            assert len(set(row["reported_by_kernel"].values())) == 2


def test_the_quick_parts_made_again_agree(rec):
    """The pins, the artifact's cells, and the tables built from each option's summaries
    (the paper's tables are built into a scratch folder; the tree is not written)."""
    assert gd.check(rec) == []


def test_the_page_is_the_records(rec):
    assert (ROOT / "docs" / "SIM-GATE-DECISION.md").read_text() == gd.report(rec)
