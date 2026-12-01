"""scripts/study5_exact_profile.py: the sealed intervals against the exact profile (D151)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_exact_profile as exact  # noqa: E402

from lacuna.estimators import loglinear  # noqa: E402
from lacuna.estimators import sa_hom as library  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "study5-exact-profile.json"
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
RECOMPUTE = ROOT / "artifacts" / "robustness" / "study5-recompute.json"

# A table with loss in every log, and the unstressed shape: nothing lost, five empty cells.
LOSSY = np.array([0, 9, 14, 30, 21, 6, 11, 240])
COMPLETE = np.array([0, 0, 0, 120, 0, 0, 0, 205])


@pytest.fixture(scope="module")
def built() -> dict:
    return json.loads(json.dumps(exact.build()))


@pytest.mark.parametrize("table", [LOSSY, COMPLETE])
def test_the_closed_form_is_the_iterated_profile_where_the_iteration_converges(table):
    """Differences of l between counts are what the interval reads. Where the registered
    iteration converges they are the closed form's, to the fit's own tolerance."""
    n = int(table[1:].sum())
    prof = loglinear.Profile(table, library.TELEMETRY_PAIR)
    counts = [n + 1, n + 2, n + 5, n + 40]
    try:
        fitted = [prof(v) - prof(n + 3) for v in counts]
    except FloatingPointError:
        pytest.skip("the iteration did not converge on this machine; that is the point")
    ll = exact.loglik(table, np.array([*counts, n + 3], dtype=float))
    assert [float(v - ll[-1]) for v in ll[:-1]] == pytest.approx(fitted, abs=1e-6)


def test_the_closed_form_is_the_library_s():
    grid = np.arange(int(LOSSY[1:].sum()), int(LOSSY[1:].sum()) + 60, dtype=float)
    lib_prof = library.ClosedFormProfile(LOSSY, library.TELEMETRY_PAIR)
    ours = exact.loglik(LOSSY, grid)
    theirs = np.array([lib_prof(float(v)) for v in grid])
    # They drop different constants; the differences are the likelihood.
    assert (ours - ours[0]) == pytest.approx(theirs - theirs[0], abs=1e-9)


def test_the_scan_takes_every_count_within_the_cutoff_and_no_other():
    got = exact.exact(LOSSY, 1.0)
    n = int(LOSSY[1:].sum())
    grid = np.arange(n, 2 * n, dtype=float)
    ll = exact.loglik(LOSSY, grid)
    cut = ll.max() - loglinear.CHI2_1_95 / 2
    inside = grid[ll >= cut]
    assert (got["lo"], got["hi"]) == (inside.min(), inside.max())
    assert got["point"] == n + LOSSY[4] * LOSSY[1:4].sum() / LOSSY[5:].sum()
    assert 0 < got["margin"] < loglinear.CHI2_1_95 / 2
    wider = exact.exact(LOSSY, 3.0)
    assert wider["lo"] <= got["lo"] and wider["hi"] > got["hi"]


def test_a_complete_log_has_an_interval_at_the_count():
    got = exact.exact(COMPLETE, 1.0)
    n = int(COMPLETE[1:].sum())
    assert got["point"] == n and got["lo"] == n and n <= got["hi"] <= n + 2


def test_no_overlap_and_a_point_past_the_cap_have_no_upper_end():
    none = exact.exact(np.array([0, 5, 5, 5, 9, 0, 0, 0]), 1.0)
    assert none["hi"] == math.inf and none["point"] == math.inf and none["margin"] is None
    far = exact.exact(np.array([0, 300, 0, 0, 300, 0, 0, 1]), 1.0)
    assert far["hi"] == math.inf and far["point"] == math.inf


def test_the_artifact_is_what_the_script_builds_from_the_sealed_record(built):
    stored = json.loads(ARTIFACT.read_text())
    assert exact.results(stored) == exact.results(built)
    assert stored["made_at"]["dirty"] is False


def test_the_artifact_says_it_is_post_hoc_and_what_it_does_not_check():
    note = json.loads(ARTIFACT.read_text())["note"]
    for words in ("Post hoc", "D151", "no registered criterion", "not checked here"):
        assert words in note
    assert ARTIFACT.parent.name == "robustness"  # not in the sealed directory (D131)


def test_every_scored_run_is_compared_and_the_two_implementations_agree(built):
    confirm = json.loads(CONFIRM.read_text())
    assert built["runs"] == len(confirm["runs"]) == built["search_same_as_scan"]
    assert sum(c["runs"] for c in built["by_condition"].values()) == built["runs"]
    assert built["sealed"]["analysis"]["sha256"] == exact._sha(CONFIRM)


def test_the_sealed_coverage_is_reread_not_recomputed(built):
    """The `sealed` half of each condition is the registered analysis's own counts."""
    confirm = json.loads(CONFIRM.read_text())
    for c, row in built["by_condition"].items():
        reg = confirm["by_condition"][c]["estimators"]["ll_sa_hom"]
        assert row["sealed"] == {k: reg[k] for k in row["sealed"]}


def test_what_it_found(built):
    """The finding, held: one sealed interval is not the model's, and it is the run the
    paper reports as the estimator's defect. If this changes, the paper's sentence does."""
    assert built["sealed_interval_is_the_exact_one"] == built["runs"] - 1
    (odd,) = built["differing_runs"]
    assert odd["run"] == "s5-s0-021" and odd["sealed"]["nonconverged"] is True
    assert odd["exact"]["bounded"] and odd["exact"]["covers"]
    for c in ("s1", "s2"):
        assert built["by_condition"][c]["differing"] == []
        assert built["by_condition"][c]["exact"] == built["by_condition"][c]["sealed"]
    # No end is near enough to its cutoff for rounding in lgamma or log to move it.
    assert built["smallest_margin"]["over_float_spacing_at_l"] > 1e6
    # Every unstressed table has the empty cells the failure was put down to.
    (cells,) = built["s0_runs_by_empty_cells"].values()
    assert cells == {"runs": 58, "sealed_with_a_point": 57}


def test_the_second_machine_s_registered_code_gave_the_exact_interval(built):
    again = built["against_the_second_machine"]
    assert again["sha256"] == exact._sha(RECOMPUTE)
    assert again["runs_it_found_differing"] == [d["run"] for d in built["differing_runs"]]
    assert [r["same_as_exact"] for r in again["runs"]] == [True]


def test_the_check_fails_on_a_stale_file(tmp_path):
    stale = json.loads(ARTIFACT.read_text())
    stale["sealed_interval_is_the_exact_one"] -= 1
    path = tmp_path / "stale.json"
    path.write_text(json.dumps(stale))
    with pytest.raises(SystemExit, match="stale"):
        exact.main(["--check", "--out", str(path)])
    exact.main(["--check"])


def test_nothing_sealed_is_written():
    text = (ROOT / "scripts" / "study5_exact_profile.py").read_text()
    assert "write_text" in text and text.count("write_text") == 1
    assert 'ROOT / "artifacts" / "robustness" / "study5-exact-profile.json"' in text
