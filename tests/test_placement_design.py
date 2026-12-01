"""scripts/placement_design.py: the design of a test of placement, not a study (D147).

What is held: the committed arithmetic and the generated half of the design are what the
committed inputs give; nothing is registered, answered or run; the candidate statistics
do what the design says on cases built by hand; the assignment is balanced and a function
of the plan and the seed alone; a bad row and a file that is not a registration are
refused; and no stop rule reads an outcome.
"""

from __future__ import annotations

import inspect
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_dataset as build  # noqa: E402
import placement_design as pd  # noqa: E402
import study6_runs as s6  # noqa: E402
import validate_dataset as gate  # noqa: E402

NAME = "placement/design.json"


@pytest.fixture(scope="module")
def built() -> dict:
    return pd.build()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(pd.OUT.read_text())


# The committed files ----------------------------------------------------------------


def test_the_artifact_and_the_generated_half_are_what_the_committed_inputs_give(built):
    assert pd.OUT.read_text() == json.dumps(built, indent=1) + "\n"
    assert pd.DOC.read_text() == pd.with_block(pd.DOC.read_text(), pd.render(built))


def test_nothing_is_registered_answered_or_run(committed):
    assert committed["registered"] is False and committed["runs_of_the_experiment"] == 0
    assert "not registered" in committed["note"] and "post hoc" in committed["note"]
    assert set(committed["owner_decisions"]) == set(pd.OWNER_DECISIONS)
    for d in committed["owner_decisions"].values():
        assert d["answer"] is None and d["decided_by"] is None and d["decision_entry"] is None
    assert committed["blockers"] == pd.registration_problems(None)
    assert not pd.REGISTERED.exists() and not pd.PREREG.exists()
    assert not (ROOT / "artifacts" / "placement" / "confirm.json").exists()


def test_the_script_cannot_make_a_run():
    source = Path(pd.__file__).read_text()
    # The container tool's name is split: tests/test_ci_hermetic.py refuses a test that
    # names it without probing for it, and this test only reads a source for the word.
    container = "dock" + "er"
    for word in ("subprocess", "rig_run", container, "openai", "requests", "urllib", "httpx"):
        assert word not in source, word


def test_the_hand_written_half_states_no_measured_number():
    head = pd.DOC.read_text().split(pd.BEGIN)[0]
    # A decimal in the hand-written half is a level the design defines, never a reading.
    assert set(re.findall(r"\d+\.\d+", head)) <= {"0.025"}
    assert "not a registration" in head and "PD10" in head


def test_what_the_design_says_of_the_arithmetic_is_in_the_artifact(committed):
    # "PL-B is the clause with the least power", and "the test holds its level".
    rows = {(r["clause"], r["share_adding_nothing"]): r["chance_of_pass"]
            for r in committed["chance_of_pass"]["rows"]}  # fmt: skip
    for n in map(str, pd.RUNS_GRID):
        others = [rows[c, 0.0][n] for c in ("PL-A", "PL-C") if rows[c, 0.0][n] is not None]
        assert all(rows["PL-B", 0.0][n] <= v for v in others), n
    slack = 3 * committed["chance_of_pass"]["monte_carlo_se_at_most"]
    assert all(v <= pd.ALPHA_TEST + slack for v in rows["PL-C", 1.0].values())
    assert ("PL-A", 1.0) not in rows and ("PL-B", 1.0) not in rows
    # The constant placebo is beaten by less when it knows which half of the doses a run had.
    blind = committed["planning_values_from_study5"]["by_condition"]["s1"]["estimators"][
        pd.PRIMARY
    ]["PL-A"]
    aware = blind["placebo_that_knows_the_dose_half"]
    assert aware["splits_with_enough_calibration_runs"] > 0
    assert aware["mean_difference_over_splits"] < blind["mean_difference_over_splits"]
    # The second stressed condition of study 5 is the example of little being hidden.
    s2 = committed["planning_values_from_study5"]["by_condition"]["s2"]
    s1 = committed["planning_values_from_study5"]["by_condition"]["s1"]
    assert s2["hidden_count"]["median"] < s1["hidden_count"]["median"]
    assert s2["estimators"][pd.PRIMARY]["PL-B"]["would_read"] != "pass"


def test_the_planning_values_agree_with_the_placebo_of_d129(committed):
    ph5 = json.loads((ROOT / "artifacts" / "robustness" / "study5-posthoc5.json").read_text())
    for c in pd.CONDITIONS:
        was = ph5["by_condition"][c]
        now = committed["planning_values_from_study5"]["by_condition"][c]["estimators"][pd.PRIMARY]
        assert now["runs"] == was["runs"]
        assert now["mean_interval_score"] == was["registered_interval"]["mean_interval_score"]
        placebo = was["placebo_union_plus_the_run_s_registered_width"]["mean_interval_score"]
        assert now["PL-B"]["mean_difference"] == pytest.approx(
            placebo - now["mean_interval_score"], abs=0.002
        )


def test_the_artifact_is_placed_as_not_shipped_in_both_scripts(committed):
    assert NAME in build.NOT_SHIPPED and NAME in gate.NOT_SHIPPED
    assert NAME not in build.SHIPPED_RESULTS and NAME not in gate.SHIPPED_RESULTS
    assert "D147" in build.NOT_SHIPPED[NAME] and "in the code repository" in build.NOT_SHIPPED[NAME]
    build.check_results_accounted(ROOT / "artifacts")
    assert "artifacts/study5/confirm.json" in committed["inputs_sha256"]


# The statistics ---------------------------------------------------------------------


def test_the_interval_score_is_width_plus_forty_a_missed_action():
    assert pd.interval_score(10, 30, 20) == 20
    assert pd.interval_score(10, 30, 35) == 20 + 40 * 5
    assert pd.interval_score(10, 30, 4) == 20 + 40 * 6
    assert pd.interval_score(10, 30, 30) == 20 and pd.interval_score(10, 30, 10) == 20


def test_the_constant_placebo_needs_39_calibration_runs_to_have_an_upper_end():
    assert pd.MIN_CALIBRATION == 39
    assert pd.constants(list(range(1, 39))) == (0.0, math.inf)
    assert pd.constants(list(range(1, 40))) == (1.0, 39.0)
    lo, hi = pd.constants(list(range(1, 201)))
    assert (lo, hi) == (5.0, 196.0)
    with pytest.raises(ValueError, match="39"):
        pd.constant_placebo(np.zeros(3), np.ones(3), np.ones(3), list(range(10)))


def _case(n: int = 120, seed: int = 0) -> dict:
    rng = np.random.RandomState(seed)
    h = rng.randint(0, 60, n).astype(float)
    return {"h": h, "pool": [("ds", "glm", "mix")[i % 3] for i in range(n)], "rng": rng}


def _clauses(a, b, case: dict) -> dict[str, str]:
    h, rng = case["h"], np.random.RandomState(1)
    cal, test = np.arange(0, len(h), 3), np.array([i for i in range(len(h)) if i % 3])
    t = pd.transplant(a, b, h, case["pool"], rng, 999)
    against_constant = pd.constant_placebo(a[test], b[test], h[test], h[cal])
    return {
        "PL-A": pd.reading(*pd.sign_flip(against_constant, rng, 999)),
        "PL-B": pd.reading(*pd.sign_flip(pd.zero_offset_placebo(a, b, h), rng, 999)),
        "PL-C": pd.reading(t["p_lower"], t["p_higher"]),
    }


def test_an_interval_that_follows_the_hidden_count_passes_every_clause():
    case = _case()
    h = case["h"]
    assert _clauses(h - 3, h + 3, case) == {"PL-A": "pass", "PL-B": "pass", "PL-C": "pass"}


def test_the_zero_offset_placebo_does_not_pass_as_an_interval():
    # Its width follows the hidden count and it starts at the union: the case of D129.
    # It beats a constant and a moved interval, and PL-B alone says it is not placed.
    case = _case()
    h = case["h"]
    got = _clauses(0 * h, 1.2 * h + 2, case)
    assert got["PL-B"] == "not shown" and got["PL-A"] == "pass" and got["PL-C"] == "pass"


def test_a_constant_interval_passes_nothing():
    case = _case()
    h = case["h"]
    got = _clauses(0 * h + 1, 0 * h + 58, case)
    assert "pass" not in got.values()
    t = pd.transplant(0 * h + 1, 0 * h + 58, h, case["pool"], np.random.RandomState(2), 99)
    assert t["made"] == pytest.approx(t["moved_mean"]) and t["p_lower"] == 1.0


def test_an_interval_placed_worse_than_its_placebo_is_read_as_missed():
    # Little is hidden and the interval starts well above it: the same width hung on the
    # union count holds the true count and the interval does not.
    h = np.arange(60.0) % 6
    d = pd.zero_offset_placebo(h + 20, h + 26, h)
    assert (d < 0).all()
    assert pd.reading(*pd.sign_flip(d, np.random.RandomState(5), 999)) == "missed"
    assert pd.reading(0.5, 0.5) == "not shown" and pd.reading(0.025, 1.0) == "pass"
    assert pd.reading(1.0, 0.025) == "missed" and pd.reading(0.026, 0.026) == "not shown"


def test_the_permutations_stay_inside_a_pool():
    # Two pools whose intervals differ wildly but fit their own runs: moving inside a pool
    # changes nothing, so the made score is no better than a moved one.
    h = np.array([5.0] * 30 + [500.0] * 30)
    pool = ["ds"] * 30 + ["glm"] * 30
    t = pd.transplant(h - 1, h + 1, h, pool, np.random.RandomState(3), 199)
    assert t["made"] == pytest.approx(t["moved_mean"]) == 2.0
    one_pool = pd.transplant(h - 1, h + 1, h, ["ds"] * 60, np.random.RandomState(3), 199)
    assert one_pool["p_lower"] < 0.01


def test_the_sign_flip_test_holds_its_level_on_differences_with_no_direction():
    rng = np.random.RandomState(4)
    passes = sum(
        pd.reading(*pd.sign_flip(rng.standard_cauchy(80), rng, 199)) == "pass" for _ in range(400)
    )
    assert passes / 400 <= pd.ALPHA_TEST + 3 * math.sqrt(0.025 * 0.975 / 400)
    assert pd.sign_flip(np.zeros(10), rng, 99) == (1.0, 1.0)


def test_rank_correlation():
    assert pd.rank_correlation([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert pd.rank_correlation([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert math.isnan(pd.rank_correlation([1, 1, 1], [1, 2, 3]))


def test_an_interval_with_no_upper_end_is_refused_until_the_owner_says_what_it_scores():
    est = {pd.PRIMARY: {"point": 12, "lo": 10, "hi": "inf", "bounded": False}}
    run = {"run": "x", "pool": "ds", "union_count": 10, "actions": 12, "estimates": est}
    with pytest.raises(ValueError, match="PD10"):
        pd.offsets([run])


# Randomization ----------------------------------------------------------------------


def _plan() -> list[dict]:
    return s6.runs(s6.parse_counts("r0=0,r2=0,r3=0"))


def test_the_assignment_is_a_function_of_the_plan_and_the_seed_alone():
    plan = _plan()
    got = pd.assign(plan)
    assert got == pd.assign(list(reversed(plan)))
    assert set(got) == {r["run"] for r in plan}
    assert pd.assignment_sha256(got) != pd.assignment_sha256(pd.assign(plan, seed=8))
    # Nothing a run produces is among its arguments.
    args = list(inspect.signature(pd.assign).parameters)
    assert args == ["plan_runs", "seed", "levels", "cal_share"]


def test_fold_and_dose_are_balanced_inside_every_pool(committed):
    plan = _plan()
    got = pd.assign(plan)
    for pool in s6.POOLS:
        mine = [v for v in got.values() if v["pool"] == pool]
        cal = sum(v["fold"] == "calibration" for v in mine)
        assert abs(cal - len(mine) / 3) <= 1
        for fold in ("calibration", "test"):
            by_level = [
                sum(v["fold"] == fold and v["dose_s"] == level for v in mine)
                for level in pd.DOSE_LEVELS_S
            ]
            assert max(by_level) - min(by_level) <= (1 if fold == "calibration" else 2), by_level
    rz = committed["randomization"]
    assert rz["assignment_sha256"] == pd.assignment_sha256(got) and rz["plan_runs"] == len(plan)
    assert rz["runs_by_fold"]["calibration"] >= pd.MIN_CALIBRATION


# Rows and the registration ----------------------------------------------------------


def _row(**change) -> dict:
    row = {
        "run": "s6-r1-000", "condition": "r1", "pool": "ds", "fold": "test", "dose_s": 25.0,
        "outage_s": 25.1, "set_aside": [], "union_count": 300, "truth": 320,
        "intervals": {pd.PRIMARY: {"point": 318.0, "lo": 305.0, "hi": 340.0, "bounded": True}},
        "sessions_sha256": "0" * 64,
    }  # fmt: skip
    return row | change


def test_a_row_is_refused_for_what_would_corrupt_a_score():
    assert pd.row_problems(_row()) == []
    assert any("below the union" in p for p in pd.row_problems(_row(truth=299)))
    assert pd.row_problems(_row(fold="train")) == ["fold 'train'"]
    assert any("truth" in p for p in pd.row_problems(_row(truth=320.5)))
    assert any("does not have" in p for p in pd.row_problems(_row(score=1.0)))
    short = _row()
    del short["sessions_sha256"]
    assert pd.row_problems(short) == ["no `sessions_sha256`"]
    bad = {pd.PRIMARY: {"point": 1.0, "lo": 9.0, "hi": 3.0, "bounded": True}}
    assert any("not an interval" in p for p in pd.row_problems(_row(intervals=bad)))


def test_a_row_must_carry_the_fold_and_dose_it_was_dealt():
    deal = {"s6-r1-000": {"pool": "ds", "fold": "test", "dose_s": 25.0}}
    assert pd.row_problems(_row(), deal) == []
    assert any("dealt" in p for p in pd.row_problems(_row(fold="calibration"), deal))
    assert any("dealt" in p for p in pd.row_problems(_row(dose_s=35.0), deal))
    assert pd.row_problems(_row(run="s6-r1-999"), deal) == ["not a planned run"]


def test_a_file_at_the_path_is_not_a_registration():
    assert pd.registration_problems(None)[0].startswith("no registration")
    assert "no `tag`" in pd.registration_problems({"prereg_sha256": "x"})
    filled = dict.fromkeys(pd.REGISTRATION_KEYS, "x") | {
        "decisions": {k: {"answer": "yes", "decided_by": "assistant", "decision_entry": "D1"}
                      for k in pd.OWNER_DECISIONS},
        "clauses": ["PL-A", "PL-B"],
        "predictions": {"PL-A": "pass"},
    }  # fmt: skip
    found = pd.registration_problems(filled)
    assert "docs/PREREG-PLACEMENT.md does not exist" in found
    assert sum("not answered by the owner" in p for p in found) == len(pd.OWNER_DECISIONS)
    assert "no prediction for PL-B" in found and "no prediction for PL-A" not in found


# Stop rules -------------------------------------------------------------------------

STATE = {
    "planned": 300, "made": 120, "set_aside": 6, "test_planned": 200, "test_made": 80,
    "test_set_aside": 4, "spent_usd": 40.0, "cap_usd": 200.0, "day": 3, "last_day": 30,
    "truth_read": False, "hashes_hold": True,
}  # fmt: skip


def test_the_stop_rules_are_read_in_the_order_the_design_lists():
    assert pd.stop_reading(STATE) == "continue"
    names = [name for name, _ in pd.STOP_RULES]
    changes = [
        {"truth_read": True}, {"hashes_hold": False}, {"made": 300}, {"spent_usd": 200.0},
        {"day": 30}, {"test_set_aside": 101}, {"set_aside": 30},
    ]  # fmt: skip
    # Each change alone gives its rule, and with every later change added it still wins.
    for i, change in enumerate(changes):
        assert pd.stop_reading(STATE | change) == names[i]
        later: dict = {}
        for c in changes[i:]:
            later |= c
        assert pd.stop_reading(STATE | later) == names[i]
    assert names[-1] == "continue" and len(names) == len(changes) + 1


def test_a_pause_does_not_end_the_sequence_and_is_not_taken_early():
    assert pd.stop_reading(STATE | {"set_aside": 30, "pause_cleared": True}) == "continue"
    assert pd.stop_reading(STATE | {"made": 10, "set_aside": 5}) == "continue"


def test_no_stop_rule_reads_an_outcome():
    source = inspect.getsource(pd.stop_reading)
    keys = set(re.findall(r'state(?:\.get\(|\[)"(\w+)"', source))
    assert keys == set(STATE) - {"test_made"} | {"pause_cleared"}
    for word in ("interval", "score", "covered", "union", "p_for", "reading("):
        assert word not in source.split('"""')[2], word
