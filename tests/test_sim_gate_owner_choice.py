"""`scripts/sim_gate_owner_choice.py`: the two options D182 left for the gate that compares
a 0/0 (D165), run as functions on the sweep's tables (D195). The page is the record's,
nothing is adopted, the sentences D195 states are held to the record, and the functions
are run here on a few of the listed tables. No sweep is run."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "sim_gate_owner_choice", ROOT / "scripts" / "sim_gate_owner_choice.py"
)
oc = importlib.util.module_from_spec(spec)
sys.modules["sim_gate_owner_choice"] = oc
spec.loader.exec_module(oc)
L0, L2 = "l0_auditor_copies_trace", "l2_env_blind"


@pytest.fixture(scope="module")
def doc() -> dict:
    text = oc.OUT.read_text()
    assert "/home/" not in text and "/Users/" not in text

    def constant(name: str):  # the prose names a NaN; no value of the record is one
        raise AssertionError(f"{name} is a value of the record")

    return json.loads(text, parse_constant=constant)


@pytest.fixture(scope="module")
def source() -> dict:
    return json.loads(oc.SOURCE.read_text())


def _listed(source: dict, scenario: str, seed: int, rep: int) -> dict:
    (row,) = [
        r
        for r in oc.listed_tables(source)
        if (r["scenario"], r["seed"], r["rep"]) == (scenario, seed, rep)
    ]
    return row


def test_the_page_is_the_records_and_the_pins_hold(doc):
    assert oc.PAGE.read_text() == oc.page(doc)
    assert doc["pins"] == oc.pins()
    assert oc.OUT.read_text() == oc.dump(doc)


def test_nothing_is_adopted_here_or_in_the_records_it_reads(doc, source):
    assert doc["adopted"] is None and doc["decided_by"] is None
    assert source["adopted"] is None
    assert json.loads(oc.OWNER.read_text())["adopted"] is None
    page = oc.PAGE.read_text()
    assert "**No option is adopted**" in page and "nothing is changed" in page
    assert doc["left_by_the_owner_decision_record"] == list(oc.CANDIDATES)


def test_the_candidates_are_not_in_src():
    from lacuna import coverage
    from lacuna.estimators import diagnostics

    for fn in oc.CANDIDATES.values():
        assert not hasattr(diagnostics, fn.__name__)
        assert fn.__name__ not in coverage.PER_SET
    assert list(coverage.PER_SET)[-1] == "lc_gated"


def test_the_sweep_is_either_held_to_the_prediction_or_said_not_to_have_run(doc, source):
    page = oc.PAGE.read_text()
    if doc["sweep"] is None:
        # the record of D195: the sweep's part was stopped, and no number of it is given
        assert doc["sweep_not_run"] == oc.NOT_RUN and "**Not run.**" in page
        assert doc["limits"][0] == oc.NOT_RUN
        assert "sweep_summary" not in doc and "four_witnesses" not in doc
        assert "is the part that was not run" in page
        return
    s = doc["sweep_summary"]
    assert s["replicates"] == source["reps"] * len(source["committed_seed"])
    assert s["every_summary_equals_the_source_records_prediction"] is True
    assert s["the_0/0_lists_equal_the_source_records"] is True
    for name, sc in doc["sweep"].items():
        for c, got in sc["candidates"].items():
            assert got["summary"] == source["committed_seed"][name]["options"][c]["summary"]
            want = source["committed_seed"][name]["options"][c]["cells_differing_from_committed"]
            assert got["cells_differing_from_the_artifact"] == want
    assert s["replicates_the_candidates_decide_differently"] == {
        L0: source["committed_seed"][L0]["with_a_supported_indeterminate_model"]
    }
    fw = doc["four_witnesses"]
    # Written before the sweep had run, this line held the test by a moving point to
    # finding the closed form's tables in every scenario. The sweep of D196 found one
    # replicate more in one scenario. What is held now: the record's word is the lists'
    # own, no table with a well-supported 0/0 is missed, and the page and the limits say
    # which of the two it was and never the sentence that it found the same tables when
    # it did not.
    same = True
    for sc in doc["sweep"].values():
        moving = sc["moving_point_3_witnesses"]["replicates"]
        closed = sc["with_a_supported_0/0_model"]
        assert sc["moving_point_3_witnesses"]["equals_the_closed_forms_list"] is (moving == closed)
        assert set(closed) <= set(moving)
        same = same and moving == closed
    assert fw["the_test_finds_the_closed_forms_tables_in_every_scenario"] is same
    assert doc["limits"] == oc.limits(same)
    assert (oc.LIMITS[2] in doc["limits"]) is same
    assert (oc.MOVING_POINT_DIFFERS in doc["limits"]) is (not same)
    assert ("exactly the replicates with a well-supported 0/0 model: yes" in page) is same
    assert ("and no well-supported 0/0 model [" in page) is (not same)
    # Also written before the sweep: a thousand times clear of the line on each side. Over
    # the line that holds. Under it the sweep of D196 came within a factor of 827 (one
    # table of l0_heterogeneous), so that side is held to the line itself, and the two
    # sides to being a million times apart, which is what the script's own comment on
    # SPREAD_LINE claims and no more.
    assert fw["largest_spread_under_the_line"] < fw["line"]
    assert fw["smallest_spread_over_the_line"] > fw["line"] * 1e3
    assert fw["smallest_spread_over_the_line"] > fw["largest_spread_under_the_line"] * 1e6
    for sc in fw["four_witness_scenarios"].values():
        assert sc["largest_spread_under_the_line"] < fw["line"]
        assert sc["smallest_spread_over_the_line"] > fw["line"] * 1e3
    assert list(fw["four_witness_scenarios"]) == [L0]


def test_the_two_readings_give_the_two_options(doc):
    li = doc["listed"]
    assert li["tables"] == len(li["rows"]) and li["with_a_supported_0/0_model"] > 0
    for c in oc.CANDIDATES:
        assert li["candidates"][c]["decides_as_the_source_record_on"] == li["tables"]
    nan, prof = li["registered_function_with_nan"], li["profile"]
    assert nan["decides_as_option_refuse_on"] == li["tables"]
    assert nan["refuses_of_those_with_a_supported_0/0_model"] == li["with_a_supported_0/0_model"]
    assert nan["decides_as_option_drop_tolerant_among_those"] == 0
    assert prof["models_the_profile_fitted"] == prof["models"] >= li["with_a_supported_0/0_model"]
    assert prof["maximum_is_the_observed_count"] == prof["models"]
    assert prof["interval_bounded"] == prof["models"]
    assert prof["gate_on_the_maximum_decides_as_drop_tolerant_on_all_tables"] == li["tables"]
    assert prof["gate_on_the_maximum_decides_as_refuse_tolerant_among_those"] == 0
    assert doc["readings"] == {
        "registered_function_with_nan_is_option_refuse": True,
        "gate_on_the_profile_maximum_is_option_drop_tolerant": True,
    }
    assert "it is not made here" in oc.PAGE.read_text()


def test_the_unreproduced_values_stay_unreproduced(doc, source):
    un = doc["unreproduced"]
    here = source["committed_seed"][L0]
    assert un["scenario"] == L0 and here["here_equals_committed"] is False
    assert un["cells_no_rerun_gives"]
    for k, (was, now) in un["cells_no_rerun_gives"].items():
        assert here["summary_committed"][k] == was and here["summary_here"][k] == now
        for c in oc.CANDIDATES:  # neither option's predicted summary has the artifact's value
            assert here["options"][c]["cells_differing_from_committed"][k][0] == was
    page = oc.PAGE.read_text()
    assert "The unreproduced values stay unreproduced" in page
    assert "Nothing on this page makes the committed values reproducible" in page
    if doc["sweep"] is None:
        assert un["options_the_source_record_finds_giving_the_artifacts_summary"] == []
        assert "giving the artifact's summary: none." in page
    else:
        assert un["a_candidate_gives_the_artifacts_summary"] is False


def test_what_holds_a_row_is_in_the_tree_and_none_of_it_is_frozen(doc):
    co = doc["consumers"]
    tracked = set(
        subprocess.run(
            ["git", "ls-files", "--", "artifacts", "src"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
    )
    assert co["artifacts_holding_a_row"] and set(co["artifacts_holding_a_row"]) <= tracked
    assert "artifacts/sim_coverage.json" in co["artifacts_holding_a_row"]
    assert co["of_those_frozen_or_sealed"] == []
    assert sum(co["artifacts_by_directory"].values()) == len(co["artifacts_holding_a_row"])
    for call in co["calls_in_src"]:
        rel, line = call.rsplit(":", 1)
        assert "diagnostics.lc_gated" in (ROOT / rel).read_text().splitlines()[int(line) - 1]
    assert {c.rsplit(":", 1)[0] for c in co["calls_in_src"]} == {
        "src/lacuna/coverage.py",
        "src/lacuna/thinning.py",
    }


# --- the functions, run here on a few of the listed tables -----------------------------------


def test_the_candidates_differ_on_a_table_with_a_supported_zero_over_zero_model(source):
    row = _listed(source, L0, source["seed"], 30)
    table = np.array(row["table"])
    refuse, drop = oc.lc_gated_refuse_tol(table), oc.lc_gated_drop_tol(table)
    assert not refuse.bounded and "0/0" in refuse.detail["refused"]
    assert refuse.lo == refuse.n_observed == int(table.sum())
    assert drop.bounded and [drop.point, drop.lo, drop.hi] == row["lc_point_lo_hi"]
    assert drop.detail["models_with_a_0/0_cell"] > 0
    assert (refuse.name, drop.name) == ("lc_gated_refuse_tol", "lc_gated_drop_tol")


def test_the_tolerance_reports_the_tie_under_both_and_without_it_neither(source):
    row = _listed(source, L2, source["seed"], 346)
    table = np.array(row["table"])
    for c, fn in oc.CANDIDATES.items():
        assert fn(table).bounded is row["decisions"][c] is True
        # with no tolerance the comparison is the estimator's, which this record's
        # machine and the artifact's decide differently (D155): only its type is held
        assert isinstance(fn(table, tol=0.0).bounded, bool)


def test_a_candidate_refuses_to_run_on_four_witnesses():
    with pytest.raises(ValueError, match="three witnesses"):
        oc.lc_gated_refuse_tol(np.arange(16))


def test_the_registered_lines_refuse_on_a_nan_and_are_left_as_they_were(source):
    from lacuna.estimators import diagnostics, loglinear

    table = np.array(_listed(source, L0, source["seed"], 30)["table"])
    with oc._exact_cell():
        got = diagnostics.lc_gated(table)
        assert "inf" in got.detail["supported_points"]
    assert not got.bounded and got.detail["refused"] == "a well-supported model is unbounded"
    assert diagnostics.fit_conditional is loglinear.fit_conditional


def test_the_full_table_likelihood_puts_the_model_at_the_observed_count(source):
    from lacuna.estimators import loglinear

    table = np.array(_listed(source, L0, source["seed"], 30)["table"])
    n = int(table.sum())
    (model,) = [m for m in oc.gi._supported(oc.gi.models(table)) if m["indeterminate"]]
    pairs = tuple(tuple(p) for p in model["pairs"])
    mle, lo, hi = oc._profile_point(table, pairs)
    assert mle == lo == n and n < hi < loglinear.CAP_RATIO * n
    assert oc._profile_gate(table).bounded


def test_a_moving_point_is_found_without_the_closed_form(source):
    moving = np.array(_listed(source, L0, source["seed"], 30)["table"])
    tie = np.array(_listed(source, L2, source["seed"], 346)["table"])
    assert oc.spread(moving, np.random.default_rng(1)) > oc.SPREAD_LINE * 1e3
    assert oc.spread(tie, np.random.default_rng(1)) < oc.SPREAD_LINE / 1e3
    from lacuna.estimators import loglinear

    assert loglinear.np is np  # the moved digits are put back


def test_the_two_predictions_d196_replaced_are_held_here_as_failed(doc):
    """D211. D196 replaced two assertions that the sweep contradicted with ones the record
    passes, so a green suite no longer showed that anything had been predicted and had
    failed, and the replacement holds for any number of extra replicates. This test states
    the two predictions as they were written (D195) and holds the committed record to
    failing both, by how much, so that the negative is a line of the suite and a record
    made again that changes either one fails here and has to be read, not waved through.
    Nothing is adopted by it and no number of the record is changed.
    """
    if doc["sweep"] is None:
        return  # the record holds no sweep: neither prediction was put to it
    fw = doc["four_witnesses"]
    # 1. as written before the sweep: the test by a moving point finds the closed form's
    # tables in every scenario. It did not.
    assert fw["the_test_finds_the_closed_forms_tables_in_every_scenario"] is False
    extra = {
        name: sorted(
            set(sc["moving_point_3_witnesses"]["replicates"])
            - set(sc["with_a_supported_0/0_model"])
        )
        for name, sc in doc["sweep"].items()
    }
    moving = sum(len(sc["moving_point_3_witnesses"]["replicates"]) for sc in doc["sweep"].values())
    closed = sum(len(sc["with_a_supported_0/0_model"]) for sc in doc["sweep"].values())
    assert fw["three_witness_tables_with_a_moving_point"] == moving
    # how far it failed: one scenario, and one replicate more than the closed form there
    assert [name for name, more in extra.items() if more] == [L0]
    assert len(extra[L0]) == moving - closed == 1
    assert f"{extra[L0]}" in oc.PAGE.read_text()
    # 2. as written before the sweep: the largest spread under the line is a thousandth of
    # the line or less. It was more.
    assert not fw["largest_spread_under_the_line"] < fw["line"] / 1e3
    # and the factor the decision log gives for it (D196) is the record's
    factor = int(fw["line"] / fw["largest_spread_under_the_line"])
    entry = next(
        line
        for line in (ROOT / "docs" / "DECISIONS.md").read_text().splitlines()
        if line.startswith("- **What did not hold, second.**")
    )
    assert f"the line is about {factor} times it" in entry
    # neither failure moved a choice: none was made
    assert doc["adopted"] is None and doc["decided_by"] is None
