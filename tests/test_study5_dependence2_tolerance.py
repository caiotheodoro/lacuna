"""scripts/study5_dependence2_tolerance.py: what a tolerance in the sealed comparison would
count, measured and not applied (D201)."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence2_tolerance as tol  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402

envs, kern, rep = tol.envs, tol.kern, tol.rep
RECORD = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_tolerance.json"
WORKFLOW = ROOT / ".github" / "workflows" / "kernel-tolerance.yml"
REPEAT = ROOT / ".github" / "workflows" / "kernel-repeat.yml"
FROZEN = ROOT / "tests" / "fixtures" / "frozen-sha256.json"
SEALED = "scripts/study5_posthoc3.py"


@pytest.fixture(scope="module")
def rec() -> dict:
    return json.loads(RECORD.read_text())


def _ran(rec):
    return [(e, r) for e in rec["environments"] for r in e["runs"] if r["ran"]]


def _small(seed: int = 3, n: int = 12) -> dict:
    """A call with ties: a 0/1 outcome in two pools, whole shared sessions."""
    rng = np.random.default_rng(seed)
    pool = np.array(["a"] * (n // 2) + ["b"] * (n - n // 2))
    k = rng.integers(0, 5, size=(n, n)).astype(float)
    k = np.triu(k, 1) + np.triu(k, 1).T
    return {"y": (rng.random(n) < 0.4).astype(float), "pool": pool, "k": k, "seed": seed}


# --- the sealed file is read and not edited ----------------------------------------------


def test_the_sealed_script_is_the_frozen_one_and_holds_the_comparison_once():
    digest = hashlib.sha256((ROOT / SEALED).read_bytes()).hexdigest()
    assert digest in json.dumps(json.loads(FROZEN.read_text()))
    assert (ROOT / SEALED).read_text().count(tol.COMPARISON) == 1


def test_the_patch_is_one_line_of_the_sealed_function_and_is_applied_nowhere():
    before = (ROOT / SEALED).read_bytes()
    lines = [x for x in tol.patch().splitlines() if x[:1] in "+-" and x[:3] not in ("+++", "---")]
    assert len(lines) == 2
    assert lines[0][1:].replace(tol.COMPARISON, "X") == lines[1][1:].replace(
        tol.REPLACEMENT.format(tolerance=tol.TOLERANCE), "X"
    )
    assert '"p_one_sided"' in lines[0]
    mod = tol.patched(tol.TOLERANCE)
    assert mod is not post3 and sys.modules["study5_posthoc3"] is post3
    assert mod.__name__ not in sys.modules
    assert (ROOT / SEALED).read_bytes() == before
    # The module the tests and the scripts import still compares with no tolerance.
    import inspect

    assert tol.COMPARISON in inspect.getsource(post3.dependence)


def test_with_a_tolerance_of_nothing_the_patched_function_is_the_sealed_one():
    for seed in (3, 4, 5):
        call = _small(seed)
        sealed = post3.dependence(
            call["y"], call["pool"], call["k"], per_run=24, permutations=300, seed=seed
        )
        assert tol.dependence(call, 0.0, per_run=24, permutations=300) == sealed


def test_with_the_tolerance_it_counts_every_tie_and_changes_no_other_cell():
    """On small cases with ties, against D169's count in whole numbers."""
    with_ties = 0
    for seed in (3, 4, 5):
        call = _small(seed)
        e = kern.exact(call["y"], call["pool"], call["k"], 24, 300, seed)
        sealed = post3.dependence(
            call["y"], call["pool"], call["k"], per_run=24, permutations=300, seed=seed
        )
        for t in (tol.TOLERANCE, tol.CUSTOMARY):
            got = tol.dependence(call, t, per_run=24, permutations=300)
            assert got["p_one_sided"] == e["p_one_sided_with_every_tie_counted"]
            assert {k for k in got if got[k] != sealed[k]} <= {"p_one_sided"}
        with_ties += e["tied_with_the_observed"] > 0
    assert with_ties


def test_what_is_measured_of_a_call_is_the_exact_count_and_the_sealed_count():
    call = _small(3)
    m = tol.measured(call, per_run=24, permutations=300)
    e = kern.exact(call["y"], call["pool"], call["k"], 24, 300, call["seed"])
    assert int((m["side"] > 0).sum()) == e["above_the_observed"]
    assert int((m["side"] == 0).sum()) == e["tied_with_the_observed"] == len(m["tied"])
    sealed = post3.dependence(
        call["y"], call["pool"], call["k"], per_run=24, permutations=300, seed=call["seed"]
    )
    assert kern._p(int((m["delta"] >= 0).sum()), 300) == sealed["p_one_sided"]
    w = tol.window(call, m, per_run=24)
    assert 0 < w["counts_every_tie_from"] < w["counts_nothing_else_below"]
    # Inside the window the count is the count with every tie; that is what it proves.
    inside = [
        t for t in tol.LADDER if w["counts_every_tie_from"] <= t < w["counts_nothing_else_below"]
    ]
    assert inside
    for t in inside:
        assert (
            int((m["delta"] >= -t).sum()) == e["above_the_observed"] + e["tied_with_the_observed"]
        )
    # The nearest permutation below is below, and is the nearest.
    below = m["delta"][m["side"] < 0]
    d = m["cf"][m["below"]]
    assert (
        post3.slope(d, m["xf"], m["ss"]) / m["variance"]
        - (post3.slope(m["cf"], m["xf"], m["ss"]) / m["variance"])
        == below.max()
    )


def test_rounding_of_a_distance_never_flatters():
    for x in (1.234e-13, 9.99e-5, 5.0, 2.3e-16):
        assert tol._sig(x, tol.ROUND_CEILING) >= x >= tol._sig(x, tol.ROUND_FLOOR)
        assert tol._sig(x, tol.ROUND_CEILING) <= x * 1.1
    assert tol._sig(0.0, tol.ROUND_CEILING) == 0.0


def test_the_tolerances_named_are_on_the_ladder_and_the_other_is_the_tree_s():
    assert tol.TOLERANCE in tol.LADDER and tol.CUSTOMARY in tol.LADDER and tol.LADDER[0] == 0.0
    assert list(tol.LADDER) == sorted(tol.LADDER)
    assert f"- {tol.CUSTOMARY!r}" in (ROOT / "scripts" / "study5_dependence.py").read_text()


# --- the record ---------------------------------------------------------------------------

# What docs/DECISIONS.md D201 quotes of the record.
QUOTED = {
    "runs": (9, 24, 23),
    "moves_without": 8,
    "window": (5.9e-12, 4.1e-07),
    "tie": 5e-16,
    "sealed_figures_between_runs": [1, 4, 10],
    "two_of_one_text": 1,
    "count_made_again_differs": 3,
    "below": 4.1e-07,
    "hold_in_every_run": [1e-15, 1e-14, 1e-13, 1e-12, 1e-11, 1e-10, 1e-09, 1e-08, 1e-07],
    "moved": {"s1": (0.4452, 0.4455), "s2": (0.3529, 0.354), "d145": (0.2033, 0.2034)},
}


def test_the_record_is_what_the_script_makes_of_its_runs(rec):
    assert tol.problems(rec) == []


def test_it_says_it_is_post_hoc_and_puts_no_tolerance_in(rec):
    assert rec["post_hoc"] is True
    assert rec["note"].startswith("Post hoc") and "No verdict depends on it" in rec["note"]
    assert "it changes no figure" in rec["note"] and "it puts none in" in rec["note"]
    assert any("the owner's to make" in x for x in rec["limits"])
    assert any("is in no artifact" in x for x in rec["limits"])


def test_run_by_run_the_tolerance_gave_the_count_with_every_tie(rec):
    """Read from the runs and D169's record, not from the summary: in every process, every
    call of the patched function gave the count with every tie, the patch with no
    tolerance gave the sealed result, no other cell of a result moved, and no placing of
    the buffers changed what the tolerance counted."""
    ref = envs._reference()
    ran = _ran(rec)
    assert ran
    for e, r in ran:
        where = (e["label"], r["setting"])
        assert set(r["cells"]) == set(ref)
        for name, c in r["cells"].items():
            f = c["functions"]
            want = ref[name]["p_one_sided_with_every_tie_counted"]
            assert set(f["patched_with_the_tolerance"]) == {want}, (where, name)
            assert set(f["cells_of_the_result_the_tolerance_changes"]) <= {"p_one_sided"}
            lo, hi = ref[name]["envelope"]["lowest"], ref[name]["envelope"]["highest"]
            assert lo <= f["sealed"] <= hi, (where, name)
            for t in (tol.TOLERANCE, tol.CUSTOMARY):
                assert tol.holds(c, t), (where, name, t)
            if not c["tied_with_the_observed"]:
                assert f["cells_of_the_result_the_tolerance_changes"] == []
            assert c["placing"]["same_bits_every_time_at_one_pair"] is True
    s = rec["summary"]
    n = s["runs_that_ran"]
    assert n == len(ran)
    assert s["runs_where_the_tolerance_gave_the_count_with_every_tie_in_every_cell_and_call"] == n
    # With no tolerance one text run twice in a process gave two results only where D189
    # saw two programs give two: Accelerate on the Intel Mac. Elsewhere it is the sealed result.
    two = s["runs_where_the_patch_with_no_tolerance_did_not_give_the_sealed_result"]
    again = s["runs_where_the_sealed_figure_is_not_the_count_made_again_with_no_tolerance"]
    assert all("macos-x86-64-accelerate" in x for x in two + again)
    assert s[
        "runs_where_the_patch_with_no_tolerance_gave_the_sealed_result_in_every_cell"
    ] == n - len(two)
    for e, r in ran:
        if "macos-x86-64-accelerate" not in e["label"]:
            for c in r["cells"].values():
                assert c["functions"]["patched_with_no_tolerance_is_the_sealed_result"] is True
    assert s["runs_where_it_did_not"] == []
    assert s["runs_where_placing_moves_the_count_with_the_tolerance"] == []
    assert s["runs_where_the_tolerance_moved_a_figure_of_a_cell_with_no_tie"] == []
    assert s["runs_where_the_tolerance_changed_a_cell_of_a_result_other_than_p_one_sided"] == []


def test_the_runs_include_the_libraries_d189_found_to_move_and_they_move_here_too(rec):
    """The tolerance is tried where the figure cannot be pinned: with no tolerance the
    placing of the buffers changes the count on Accelerate and on MKL left to itself, as
    in D189's record, and on no other library."""
    s = rec["summary"]
    moves = s["runs_where_placing_moves_the_count_with_no_tolerance"]
    assert moves and all("accelerate" in x or "conda-mkl" in x for x in moves)
    assert not any("MKL_CBWR" in x for x in moves)
    assert any("macos-x86-64-accelerate" in x for x in moves)
    assert any("macos-arm64-accelerate" in x for x in moves)
    assert any("conda-mkl" in x for x in moves)
    old = json.loads(rep.OUT.read_text())["summary"]
    kinds = {x.split("@")[0].split(" {")[0] for x in moves}
    assert kinds == {
        x.split("@")[0].split(" {")[0]
        for x in old["runs_where_a_value_moves_with_where_a_buffer_begins"]
    }


def test_what_the_bound_proves_is_kept_apart_from_what_was_measured(rec):
    """The tolerance is inside the window D179's bound proves in every cell of every run.
    The tree's other tolerance worked in every run and is under the window: measured, not
    proved."""
    s = rec["summary"]
    w = s["window_over_every_cell_and_run"]
    assert w["the_tolerance_is_inside"] is True
    assert w["counts_every_tie_from"] <= tol.TOLERANCE < w["counts_nothing_else_below"]
    for _, r in _ran(rec):
        for c in r["cells"].values():
            assert c["window"]["counts_every_tie_from"] <= tol.TOLERANCE
            assert tol.TOLERANCE < c["window"]["counts_nothing_else_below"]
            # No tie was seen further than the bound allows, and no permutation below nearer.
            assert c["here"]["largest_distance_of_a_tie"] <= c["window"]["counts_every_tie_from"]
            assert c["placing"]["largest_distance_of_a_tie"] <= c["window"]["counts_every_tie_from"]
            assert c["here"]["nearest_not_tied_below"] >= c["window"]["counts_nothing_else_below"]
    other = s["the_tolerance_the_tree_uses_elsewhere"]
    assert other["tolerance"] == tol.CUSTOMARY
    assert other["runs_where_it_counted_every_tie_and_nothing_else"] == s["runs_that_ran"]
    assert other["is_inside_the_window"] is False
    assert tol.CUSTOMARY < w["counts_every_tie_from"]


def test_the_figures_that_would_move_are_three_and_none_is_sealed(rec):
    s = rec["summary"]
    moved = s["committed_figures_that_would_move"]
    assert len(moved) == 3 and s["sealed_artifact_figures_that_would_move"] == []
    assert not any(n.startswith("artifacts/study5/") for n in moved)
    for n, v in s["by_cell"].items():
        assert v["figures_with_the_tolerance"] == [v["with_every_tie"]]
        assert (n in moved) == (v["tied_with_the_observed"] > 0)
        if n.startswith("artifacts/study5/"):
            assert v["figures_of_the_sealed_function"] == [v["committed"]] == [v["with_every_tie"]]
    # With no tolerance the cell with 34 ties gave more than one figure between the runs.
    s2 = next(v for n, v in s["by_cell"].items() if v["tied_with_the_observed"] == 34)
    assert len(s2["figures_of_the_sealed_function"]) > 1


def test_a_changed_figure_or_a_path_is_a_problem_of_the_record(rec):
    changed = copy.deepcopy(rec)
    run = next(r for e in changed["environments"] for r in e["runs"] if r["ran"])
    name = next(n for n, c in run["cells"].items() if c["tied_with_the_observed"])
    run["cells"][name]["functions"]["patched_with_the_tolerance"][0] = 0.5
    assert any("not what the script makes" in x for x in tol.problems(changed))
    changed["summary"] = tol.summary(changed["environments"])
    assert any("a figure with the tolerance is not the count" in x for x in tol.problems(changed))
    assert changed["summary"]["runs_where_it_did_not"]
    pathed = copy.deepcopy(rec)
    run = next(r for e in pathed["environments"] for r in e["runs"] if r["ran"])
    run["identity"]["processor"] = "/home/someone"
    assert any("a path in the identity" in x for x in tol.problems(pathed))


def test_the_figures_d201_quotes_are_the_record_s(rec):
    """docs/DECISIONS.md D201 quotes these; a record made again that moves one fails here."""
    s = rec["summary"]
    assert (s["environments"], s["runs"], s["runs_that_ran"]) == QUOTED["runs"]
    assert (s["cells"], s["cells_with_a_tie"]) == (11, 3)
    assert len(s["runs_where_placing_moves_the_count_with_no_tolerance"]) == QUOTED["moves_without"]
    assert (
        len(s["runs_where_the_patch_with_no_tolerance_did_not_give_the_sealed_result"])
        == QUOTED["two_of_one_text"]
    )
    assert (
        len(s["runs_where_the_sealed_figure_is_not_the_count_made_again_with_no_tolerance"])
        == QUOTED["count_made_again_differs"]
    )
    w = s["window_over_every_cell_and_run"]
    assert (w["counts_every_tie_from"], w["counts_nothing_else_below"]) == QUOTED["window"]
    assert s["largest_distance_of_a_tie_in_any_run"] == QUOTED["tie"]
    assert s["nearest_not_tied_below_in_any_run"] == QUOTED["below"]
    assert (
        s["tolerances_that_counted_every_tie_and_nothing_else_in_every_run"]
        == QUOTED["hold_in_every_run"]
    )
    assert (
        sorted(
            len(v["figures_of_the_sealed_function"])
            for v in s["by_cell"].values()
            if v["tied_with_the_observed"]
        )
        == QUOTED["sealed_figures_between_runs"]
    )
    assert s["runs_by_tolerance_that_counted_every_tie_and_nothing_else"]["1e-06"] == 0
    assert len(s["tolerances_tried"]) == 16
    got = sorted(
        (v["committed"], v["with_every_tie"])
        for v in s["by_cell"].values()
        if v["the_committed_figure_would_move"]
    )
    assert got == sorted(QUOTED["moved"].values())


# --- the workflow -------------------------------------------------------------------------


def test_the_workflow_is_started_by_hand_and_is_not_a_gate():
    text = WORKFLOW.read_text()
    on = text[text.index("\non:") : text.index("\npermissions:")]
    assert "workflow_dispatch" in on and "push" not in on and "pull_request" not in on
    assert "contents: read" in text and "secrets." not in text
    assert "fail-fast: false" in text
    assert "scripts/study5_dependence2_tolerance.py" in text and "--add" in text
    for name in re.findall(r"--setting (\w+)=", text):
        assert name in envs.KNOBS
    labels = re.findall(r"- label: (\S+)", text)
    assert len(labels) == len(set(labels)) and all(lab.startswith("hosted-") for lab in labels)
    assert "kernel-tolerance" not in (WORKFLOW.parent / "validate.yml").read_text()
    # The same jobs and settings as D189's workflow: the same kinds of process.
    assert labels == re.findall(r"- label: (\S+)", REPEAT.read_text())
    assert re.findall(r"--setting \S+", text) == re.findall(r"--setting \S+", REPEAT.read_text())


def test_every_environment_of_another_machine_is_a_job_of_the_workflow(rec):
    labels = set(re.findall(r"- label: (\S+)", WORKFLOW.read_text()))
    for e in rec["environments"]:
        assert e["host"] != tol.LOCAL
        job, _, run = e["label"].partition("@run-")
        assert job in labels
        assert not run or f"run {run}" in e["host"]
