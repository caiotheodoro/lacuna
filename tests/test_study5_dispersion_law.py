"""scripts/study5_dispersion_law.py: the dispersion and the statistic between the lists (D223)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dispersion_law as dl  # noqa: E402

from lacuna.estimators import loglinear  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "study5-dispersion-law.json"


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ARTIFACT.read_text())


@pytest.fixture(scope="module")
def confirm() -> dict:
    return json.loads(dl.CONFIRM.read_text())


@pytest.fixture(scope="module")
def pools() -> dict:
    return dl.load_pools()


def _run(confirm: dict, condition: str, k: int = 0) -> dict:
    return [r for r in confirm["runs"] if r["condition"] == condition][k]


def test_the_quick_check_passes_on_the_committed_artifact_and_page(art):
    assert dl.cheap_check(art) == []


def test_the_page_is_the_artifacts_and_says_post_hoc(art):
    text = dl.PAGE.read_text()
    assert text == dl.page(art)
    assert "Post hoc (D223)" in text and "no verdict depends on it" in text
    assert "## Unidentified" in text


def test_nothing_sealed_is_an_output():
    for p in (dl.OUT, dl.PAGE):
        rel = p.relative_to(ROOT).as_posix()
        assert not rel.startswith("artifacts/study5/") and not rel.startswith("rig/")


def test_a_plan_with_no_loss_is_the_control_runs_tables_and_dispersion(confirm, pools):
    """Not through the script's own validation: one control run, cell by cell."""
    r = _run(confirm, dl.CONTROL, 3)
    p = dl.Plan(pools[r["pool"]], r["stress_seed"])
    none = np.zeros(p.n, dtype=bool)
    t = p.tables(none, none)
    assert p.n == r["actions"]
    assert (
        t.sum(axis=0).tolist()
        == (np.asarray(r["tables"]["a"]) + np.asarray(r["tables"]["b"])).tolist()
    )
    assert p.phi(none, none) == pytest.approx(r["estimates"]["ll_sa_hom"]["detail"]["phi"])
    assert int(p.shown.sum()) == sum(v[1] for v in r["shown_by_op"].values())


def test_the_plan_is_the_record_in_every_run_of_the_two_conditions(art):
    v = art["validation"]
    for cond in (dl.CONTROL, dl.PRIMARY):
        assert v[cond]["runs_whose_count_of_actions_is_the_plans"] == v[cond]["runs"]
        assert v[cond]["runs_whose_shown_by_op_is_the_plans"] == v[cond]["runs"]
    assert v[dl.CONTROL]["runs_whose_tables_per_plane_are_the_plans"] == v[dl.CONTROL]["runs"]
    assert v[dl.CONTROL]["runs_whose_dispersion_is_the_plans"] == v[dl.CONTROL]["runs"]


def test_the_records_statistic_is_d209s(art):
    s = art["record"]["statistic_between_the_lists"]
    assert s["mean_square"] == pytest.approx(s["d209s_mean_square_at_independence"], abs=1e-4)
    assert s["runs_with_a_statistic"] == s["d209s_runs_with_a_statistic"]
    by = art["record"]["dispersion_by_condition"][dl.PRIMARY]
    assert by["dispersion_above_1"] == by["runs"] == 277


def test_the_identity_is_the_listing_on_made_up_flags():
    rng = np.random.default_rng(7)
    for n, length in ((40, 1), (40, 7), (61, 30), (25, 24)):
        shown = rng.random(n) < 0.6
        law = dl.circular_law(shown, length)
        n2 = int(shown.sum())
        brute = []
        for k in range(n):
            lost = (k + np.arange(length)) % n
            keep = np.ones(n, dtype=bool)
            keep[lost] = False
            brute.append(dl.statistic(n, n - length, n2, int(shown[keep].sum())))
        brute = np.asarray(brute)
        assert law["mean"] == pytest.approx(0.0, abs=1e-12)
        assert law["mean_square"] == pytest.approx(float((brute**2).mean()))
        assert law["mean_square_by_the_identity"] == pytest.approx(law["mean_square"])


def test_flags_in_blocks_inflate_the_statistic_and_alternating_flags_deflate_it():
    n, length = 60, 10
    blocks = np.arange(n) % 20 < 10
    alternating = np.arange(n) % 2 == 0
    assert dl.circular_law(blocks, length)["mean_square"] > 3
    assert dl.circular_law(alternating, length)["mean_square"] < 0.1


def test_the_statistic_is_hypergeometric():
    # N = 10, margins 6 and 5, 4 in both: mean 3, variance 6 * 5 * 4 * 5 / (100 * 9).
    assert dl.statistic(10, 6, 5, 4) == pytest.approx(1 / math.sqrt(600 / 900))
    assert dl.statistic(10, 10, 5, 5) is None


def test_a_burst_raises_the_dispersion_and_scattering_the_same_count_does_not(confirm, pools):
    """The mechanism on one plan: the library's function, the same number lost two ways."""
    r = _run(confirm, dl.PRIMARY, 0)
    p = dl.Plan(pools[r["pool"]], r["stress_seed"])
    c = dl.record_counts(r)
    none = np.zeros(p.n, dtype=bool)
    base = p.phi(none, none)
    bursts = [p.phi(*dl.lost_masks(p, k, c, dl.LAW_PLACING)[:2]) for k in range(0, p.n, 17)]
    rng = np.random.default_rng(3)
    total = c["both"] + c["access_only"] + c["spans_only"]
    scattered = []
    for _ in range(20):
        pick = rng.choice(p.n, size=total, replace=False)
        spans, access = none.copy(), none.copy()
        spans[pick[: c["both"]]] = access[pick[: c["both"]]] = True
        access[pick[c["both"] : c["both"] + c["access_only"]]] = True
        spans[pick[c["both"] + c["access_only"] :]] = True
        scattered.append(p.phi(spans, access))
    assert min(bursts) > max(1.0, base)
    assert np.median(bursts) > np.median(scattered) + 0.3


def test_the_tables_are_what_the_library_is_given(confirm, pools):
    r = _run(confirm, dl.PRIMARY, 1)
    p = dl.Plan(pools[r["pool"]], r["stress_seed"])
    spans, access, both = dl.lost_masks(p, 5, dl.record_counts(r), dl.LAW_PLACING)
    t = p.tables(spans, access)
    assert t[:, 0].sum() == 0
    held = int((~both).sum())
    assert t[:, [1, 2, 3, 5, 6, 7]].sum() == held  # every action some log holds is in a cell
    assert t.sum() <= p.n
    assert p.phi(spans, access) == loglinear.homogeneity_dispersion(list(t[t.sum(axis=1) > 0]))


def test_the_law_and_the_ladder_say_what_the_page_says(art):
    law, lad = art["law"], art["ladder"]
    s, d = law["statistic"], law["dispersion"]
    # Each is taken before rounding (D233): two figures rounded to six places differ by 0
    # or a millionth, and the page printed that 0 as the gap. Neither is 0 on a machine.
    assert 0 < s["largest_gap_between_the_listing_and_the_identity"] < dl.RAW_CEILING
    assert 0 < s["largest_absolute_mean_over_starts"] < dl.RAW_CEILING
    worst = max(x["gap_between_the_listing_and_the_identity"] for x in art["law"]["per_run"])
    assert s["largest_gap_between_the_listing_and_the_identity"] == worst
    assert abs(s["recorded_less_expected_in_standard_deviations"]) < 2
    assert d["starts_with_dispersion_above_1"] / d["starts"] > 0.99
    one, burst = lad["one_action_at_a_time"], lad["one_burst"]
    assert one["dispersion_median"] < 1.1 < burst["dispersion_median"]
    assert (
        abs(one["statistic_mean_square"] - 1)
        < 3 * one["statistic_mean_square_rough_standard_error"]
    )
    assert len(law["per_run"]) == law["runs"]


def test_one_runs_law_is_the_artifacts(art, confirm, pools):
    row = art["law"]["per_run"][10]
    r = next(x for x in confirm["runs"] if x["run"] == row["run"])
    p = dl.Plan(pools[r["pool"]], r["stress_seed"])
    law = dl.circular_law(p.shown, dl.record_counts(r)["both"])
    assert law["mean_square"] == pytest.approx(row["mean_square"], abs=1e-5)
    assert row["burst"] == r["lost_by_both"]["actions"]


def test_the_page_does_not_say_one_plans_mean_square_is_exactly_one():
    """Until D239 the page said that with flags in no order related to time every `rho_j`
    is `-1 / (N - 1)` and the mean square "exactly 1". That is the average over orders; in
    one order the mean square is not 1. Every order of 3 flags among 7, a burst of 3."""
    import itertools

    text = (ROOT / "docs" / "STUDY5-DISPERSION-LAW.md").read_text()
    assert "is exactly 1" not in text
    assert "on average over the orders" in text
    n, k, burst = 7, 3, 3
    p = k / n
    var = burst * p * (1 - p) * (n - burst) / (n - 1)
    squares = []
    for ones in itertools.combinations(range(n), k):
        sums = [sum((i + j) % n in ones for j in range(burst)) for i in range(n)]
        squares.append(sum((v - burst * p) ** 2 for v in sums) / n / var)
    assert abs(sum(squares) / len(squares) - 1) < 1e-12
    assert min(squares) < 0.9 and max(squares) > 1.1
