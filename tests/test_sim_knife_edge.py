"""`scripts/sim_knife_edge.py` and its records: which replicate of the sweep two machines
decide differently, and that the decision there sits at rounding distance from the gate's
threshold while every other decision does not (D155)."""

from __future__ import annotations

import importlib.util
import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from lacuna.estimators import Estimate
from lacuna.estimators.diagnostics import lc_gated

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
SIM = ROOT / "artifacts" / "sim_coverage.json"
# A decision closer to its threshold than this is one rounding can make either way; the
# next closest decisions in the records are many orders of magnitude further.
ROUNDING = 1e-9

spec = importlib.util.spec_from_file_location(
    "sim_knife_edge", ROOT / "scripts" / "sim_knife_edge.py"
)
ke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ke)


def _load(name: str) -> dict:
    text = (FIXTURES / name).read_text()
    assert "/home/" not in text and "/Users/" not in text
    return json.loads(text)


RECORDS = ("sim_knife_edge.json", "sim_knife_edge_nehalem.json")


@pytest.mark.parametrize("name", RECORDS)
def test_the_record_is_about_the_committed_sweep(name):
    rec = _load(name)
    committed = json.loads(SIM.read_text())
    assert (rec["reps"], rec["seed"]) == (committed["reps"], committed["seed"])
    assert set(rec["scenarios"]) == set(ke.DEFAULT)
    for scenario, sc in rec["scenarios"].items():
        assert sc["summary_committed"] == committed["scenarios"][scenario]["estimators"][ke.KEY]
        assert sc["equal"] == (sc["summary_here"] == sc["summary_committed"])
        if sc["equal"]:
            assert sc["single_flips_that_give_the_committed_summary"] == []


def test_where_the_rerun_differs_a_single_decision_at_rounding_distance_explains_it():
    rec = _load("sim_knife_edge.json")
    assert rec["machine"]["OPENBLAS_CORETYPE"] is None
    differing = [name for name, sc in rec["scenarios"].items() if not sc["equal"]]
    assert differing, "the record was written where the rerun differs"
    for scenario in differing:
        candidates = rec["scenarios"][scenario]["single_flips_that_give_the_committed_summary"]
        near = [c for c in candidates if abs(c["closest_margin"]["value"]) < ROUNDING]
        assert near, scenario
        # Every one of them is a model's point against the latent-class lower end.
        assert {c["closest_margin"]["what"] for c in near} == {"lc_lo"}


def test_on_l2_env_blind_the_replicate_is_one_and_nothing_else_is_near_a_threshold():
    sc = _load("sim_knife_edge.json")["scenarios"]["l2_env_blind"]
    (c,) = sc["single_flips_that_give_the_committed_summary"]
    assert abs(c["closest_margin"]["value"]) < ROUNDING
    ranked = sc["closest_decisions"]
    assert ranked[0]["rep"] == c["rep"]
    assert all(abs(r["closest_margin"]["value"]) > 1e6 * ROUNDING for r in ranked[1:])


def test_the_other_kernel_gives_the_committed_summary_on_one_scenario_and_not_the_other():
    here, other = _load("sim_knife_edge.json"), _load("sim_knife_edge_nehalem.json")
    assert other["machine"]["OPENBLAS_CORETYPE"] == "Nehalem"
    for key in ("system", "machine", "python", "numpy"):
        assert other["machine"][key] == here["machine"][key]
    assert not here["scenarios"]["l2_env_blind"]["equal"]
    assert other["scenarios"]["l2_env_blind"]["equal"]
    # The negative half stays on record: neither kernel gives the committed summary here.
    assert not here["scenarios"]["l0_auditor_copies_trace"]["equal"]
    assert not other["scenarios"]["l0_auditor_copies_trace"]["equal"]


def test_the_tie_is_exact_in_exact_arithmetic():
    """Where the model that decides is `trace` and `proxy` independent given `env`, its
    missing cell has a closed form, and on the candidate's table that form puts the point
    exactly on the latent-class interval's lower end: the comparison is an equality that
    floating point settles either way."""
    sc = _load("sim_knife_edge.json")["scenarios"]["l2_env_blind"]
    (c,) = sc["single_flips_that_give_the_committed_summary"]
    m = c["closest_margin"]
    assert (m["what"], m["pairs"]) == ("lc_lo", [[0, 2], [1, 2]])
    t = c["table"]
    exact = sum(t) + Fraction(t[1] * t[2], t[3])
    assert exact.denominator == 1 and exact == Fraction(c["lc_point_lo_hi"][1])
    assert m["model_point"] < exact and exact - Fraction(m["model_point"]) < ROUNDING
    assert not c["bounded_here"]


# A table with enough overlap that the gate reports, and one so siloed that it refuses.
TABLES = ([0, 18, 2, 36, 13, 26, 12, 61], [0, 60, 60, 1, 60, 1, 1, 0])


@pytest.mark.parametrize("table", TABLES)
def test_the_margins_have_the_sign_of_the_gates_decision(table):
    table = np.array(table)
    est = lc_gated(table)
    got = ke.gate_margins(table, est)
    inside = [m["value"] >= 0 for m in got["margins"] if m["what"] in ("lc_lo", "lc_hi")]
    supported_unbounded = any(m["what"] == "cap" and m["value"] < 0 for m in got["margins"])
    if est.bounded:
        assert all(inside) and not supported_unbounded
        assert got["lc"] == [est.point, est.lo, est.hi]
    else:
        assert got["converged"] == 0 or supported_unbounded or not all(inside)


def test_the_other_way_is_a_refusal_for_an_interval_and_the_interval_for_a_refusal():
    kept = {"n_observed": 10, "estimate": Estimate("lc_gated", 10, 12.0, 11.0, 15.0, {})}
    flipped = ke.other_way(kept)
    assert not flipped.bounded and flipped.lo == 10.0 and math.isinf(flipped.point)
    refused = {
        "n_observed": 10,
        "estimate": Estimate("lc_gated", 10, math.inf, 10.0, math.inf, {}),
        "lc": [12.0, 11.0, 15.0],
    }
    back = ke.other_way(refused)
    assert (back.point, back.lo, back.hi) == (12.0, 11.0, 15.0)


def test_the_script_zeroes_no_cell_itself():
    # The truth is hidden in `coverage.run_once` and nowhere else (AGENTS rule 3).
    source = (ROOT / "scripts" / "sim_knife_edge.py").read_text()
    assert "[0] = 0" not in source and "run_once(" in source
