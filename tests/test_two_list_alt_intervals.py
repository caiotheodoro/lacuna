"""scripts/two_list_alt_intervals.py: other two-list intervals under the model (D208)."""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_alt_intervals as ai  # noqa: E402

from lacuna import floor  # noqa: E402
from lacuna.estimators import loglinear  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "two-list-alt-intervals.json"
D183 = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
SMALL = 11


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ARTIFACT.read_text())


@pytest.fixture(scope="module")
def look() -> ai.Look:
    return ai.Look(loglinear.CAP_RATIO * 80 + 2)


def _tables(n_true: int, p1: float, p2: float):
    """Every table of a small count with its probability under the model."""
    c = ((1 - p1) * (1 - p2), p1 * (1 - p2), (1 - p1) * p2, p1 * p2)
    for m in range(n_true + 1):
        for a in range(n_true - m + 1):
            for b in range(n_true - m - a + 1):
                z = n_true - a - b - m
                lp = (
                    math.lgamma(n_true + 1)
                    - sum(math.lgamma(k + 1) for k in (a, b, m, z))
                    + sum(k * math.log(p) for k, p in zip((z, a, b, m), c, strict=True))
                )
                yield a, b, m, math.exp(lp)


def _brute(n_true: int, p1: float, p2: float, look: ai.Look) -> dict[str, dict[str, float]]:
    """Coverage from the intervals in full, one table at a time: no line of the listing."""
    got = {e: dict.fromkeys(ai.SIDES, 0.0) for e in ai.NEW}
    for a, b, m, p in _tables(n_true, p1, p2):
        ends = {
            "hyper_exact": ai.hyper_interval(a, b, m, False, look),
            "hyper_midp": ai.hyper_interval(a, b, m, True, look),
        } | {e: ai.bayes_interval(a, b, m, beta, look) for e, beta in ai.BAYES.items()}
        for e, (lo, hi) in ends.items():
            side = (
                "starts_above_the_true_count"
                if n_true < lo
                else "ends_below_the_true_count"
                if n_true > hi
                else "coverage"
            )
            got[e][side] += p
    return got


@pytest.mark.parametrize(("p1", "p2"), [(0.8, 0.6), (0.5, 0.2), (0.95, 0.9)])
def test_the_listing_is_the_intervals_in_full_on_every_table_of_a_small_count(p1, p2, look):
    listed = ai.exact(SMALL, p1, p2)
    want = _brute(SMALL, p1, p2, look)
    assert listed["total_mass_error"] < 1e-12
    for e in ai.NEW:
        for s in ai.SIDES:
            assert listed[e][s] == pytest.approx(want[e][s], abs=2e-6), (e, s)
        assert sum(listed[e][s] for s in ai.SIDES) == pytest.approx(1.0, abs=1e-5)


def test_the_inverted_test_covers_at_nominal_given_any_two_list_sizes(look):
    """The theorem behind `hyper_exact`: conditional on the list sizes, whatever the rates."""
    n_true = 30
    for n1 in range(1, n_true + 1, 3):
        for n2 in range(1, n_true + 1, 4):
            covered = 0.0
            for m in range(max(0, n1 + n2 - n_true), min(n1, n2) + 1):
                _, _, at = ai._tails(n_true, n1, n2, m, look)
                lo, hi = ai.hyper_interval(n1 - m, n2 - m, m, False, look)
                covered += at * (lo <= n_true <= hi)
            assert covered >= ai.NOMINAL - 1e-12, (n1, n2)


def test_mid_p_is_inside_the_inverted_test_and_no_overlap_leaves_no_upper_end(look):
    rng = np.random.default_rng(7)
    for _ in range(60):
        a, b, m = (int(v) for v in rng.integers(0, 25, size=3))
        if a + b + m == 0:
            continue
        lo_e, hi_e = ai.hyper_interval(a, b, m, False, look)
        lo_m, hi_m = ai.hyper_interval(a, b, m, True, look)
        assert a + b + m <= lo_e <= lo_m <= hi_m <= hi_e
        if m == 0:
            assert hi_e == math.inf and hi_m == math.inf
    assert ai.hyper_interval(5, 4, 0, False, look)[1] == math.inf


def test_the_posterior_interval_starts_at_or_above_the_union_count_and_always_ends(look):
    for a, b, m in ((5, 4, 0), (0, 0, 9), (12, 3, 20), (1, 1, 1)):
        for beta in ai.BAYES.values():
            lo, hi = ai.bayes_interval(a, b, m, beta, look)
            assert a + b + m <= lo <= hi <= loglinear.CAP_RATIO * (a + b + m)
    # Every action in both lists: nothing suggests a hidden one.
    assert ai.bayes_interval(0, 0, 9, 1.0, look)[0] == 9


@pytest.mark.parametrize(("a", "b", "m"), [(3, 2, 4), (0, 5, 2), (6, 1, 0)])
def test_the_posterior_is_the_likelihood_integrated_over_the_two_rates(a, b, m, look):
    """`_log_posterior` against a numerical integral: the draws cannot check it, since the
    listing and the intervals in full both call it."""
    from scipy import integrate

    n1, n2, n = a + m, b + m, a + b + m

    def integral(big_n: int, n_list: int, beta: float) -> float:
        got, _ = integrate.quad(
            lambda p: p ** (n_list + beta - 1) * (1 - p) ** (big_n - n_list + beta - 1),
            0,
            1,
            epsabs=0,
            epsrel=1e-10,
            limit=200,
        )
        return got

    for beta in ai.BAYES.values():
        counts = np.arange(n, n + 12)
        want = np.array(
            [
                math.exp(math.lgamma(k + 1) - math.lgamma(k - n + 1))
                * integral(int(k), n1, beta)
                * integral(int(k), n2, beta)
                / k
                for k in counts
            ]
        )
        got = np.exp(ai._log_posterior(counts, n, n1, n2, beta, look))
        # Equal up to the constant the posterior leaves out.
        assert got / got[0] == pytest.approx(want / want[0], rel=1e-6)


def test_pins_page_quoted_lines_and_the_first_scenario_hold(art):
    assert ai.cheap_check(art) == []


def test_the_negative_result_stands_and_the_profile_rows_are_d183s(art):
    d183 = json.loads(D183.read_text())
    theirs = {r["scenario"]: r for r in d183["sim_anchor"] if r["independent"]}
    assert [r["scenario"] for r in art["scenarios"]] == list(theirs)
    for r in art["scenarios"]:
        for s in ai.SIDES:
            assert r[ai.PROFILE][s] == theirs[r["scenario"]]["exact"][s]
        assert r[ai.PROFILE]["coverage"] < art["nominal"]
        assert r["against_union_bound"][ai.PROFILE] == floor.LOSES
    s5 = art["study5"]
    assert s5[ai.PROFILE]["coverage"] == d183["study5"]["exact"]["phi_1"]["anchor_g1"]["coverage"]
    every = [*art["scenarios"], s5]
    assert art["summary"]["below_nominal"][ai.PROFILE] == len(every) == art["summary"]["worlds"]
    for row, their in zip(art["grid"]["rows"], d183["grid"]["rows"], strict=True):
        assert row[ai.PROFILE]["coverage"] == their["anchor_g1"]["coverage"]
    # The page and the quoted lines say so in words, and the open item is still there.
    assert "it is short" in ai.page(art)
    text = (ROOT / "docs" / "SIM-FINDINGS.md").read_text()
    assert "**Open:** check whether a mid-p or Bayesian 2-list interval fixes it." in text
    assert "`anchor_g1` is unchanged and still short" in ai._noted(text)


def test_the_readme_bullet_holds_no_figure_and_says_what_the_record_holds(art):
    text = " ".join((ROOT / "README.md").read_text().split())
    m = re.search(r"\*\*Other two-list intervals, tried and not adopted\.\*\*.*?\(D208\)", text)
    assert m, "the README's bullet on the other two-list intervals is gone"
    said = m.group()
    assert not re.search(r"\d", re.sub(r"`[^`]*`|\bD\d+\b", "", said))
    every = [*art["scenarios"], art["study5"]]
    # "each is at or above nominal in every scenario, cell and count listed for it"
    assert "each is at or above nominal in every scenario, cell and count listed for it" in said
    for e in ai.NEW:
        assert ai._all_clear(art, e), e
    # "the profile interval is under nominal in every scenario"
    assert "the profile interval is under nominal in every scenario" in said
    assert art["summary"]["below_nominal"][ai.PROFILE] == len(every)
    # "Each is wider than the profile interval in seeded draws"
    assert "Each is wider than the profile interval in seeded draws" in said
    for b in art["draws"]["rows"]:
        for name in ai.NEW:
            assert (
                b[name]["mean_width_where_there_is_an_upper_end"]
                > b[ai.PROFILE]["mean_width_where_there_is_an_upper_end"]
            )
    # "reaches nominal at a factor that differs by scenario"
    assert "reaches nominal at a factor that differs by scenario" in said
    factors = {r["smallest_phi_of_the_grid_at_nominal"] for r in art["scenarios"]}
    assert None not in factors and len(factors) > 1
    assert "`anchor_g1` is unchanged and still short" in said


def test_every_world_carries_the_floor_and_its_reading(art):
    for r in [*art["scenarios"], art["study5"]]:
        assert not floor.missing_floor(r)
        assert r["union_bound"]["coverage"] == 1.0
        assert r["total_mass_error"] < 1e-9
        assert set(r["against_union_bound"]) == {ai.PROFILE, *ai.NEW}
        for e, said in r["against_union_bound"].items():
            assert said == floor.against_union_bound(r[e], r["union_bound"], art["nominal"])


def test_the_theorem_holds_in_every_listed_cell_and_the_summaries_are_the_rows(art):
    every = [*art["scenarios"], art["study5"]]
    for r in [*every, *art["grid"]["rows"], *art["curve"]["rows"]]:
        assert r["hyper_exact"]["coverage"] >= art["nominal"]
        # Mid-p takes probability off each tail, so it can only cover less.
        assert r["hyper_midp"]["coverage"] <= r["hyper_exact"]["coverage"] + 1e-9
        for e in ai.NEW:
            if e in r:
                assert sum(r[e][s] for s in ai.SIDES) == pytest.approx(1.0, abs=1e-5)
                assert r[e].get("unlisted_mass", 0.0) < 1e-6
    names = (ai.PROFILE, *ai.NEW)
    for e in names:
        assert art["summary"]["below_nominal"][e] == sum(
            r[e]["coverage"] < art["nominal"] for r in every
        )
    assert art["grid"]["summary"] == ai._tally(art["grid"]["rows"], names)
    assert art["curve"]["summary"] == ai._tally(art["curve"]["rows"], (ai.PROFILE, *ai.CONDITIONAL))


def test_a_wider_cutoff_only_widens_and_starts_at_the_profile(art):
    for r in [*art["scenarios"], art["study5"]]:
        grid = r["dispersion"]
        assert [g["phi"] for g in grid] == list(ai.PHIS)
        assert grid[0]["coverage"] == pytest.approx(r[ai.PROFILE]["coverage"], abs=2e-6)
        cov = [g["coverage"] for g in grid]
        assert cov == sorted(cov)
        reach = [g["phi"] for g in grid if g["coverage"] >= art["nominal"]]
        assert r["smallest_phi_of_the_grid_at_nominal"] == (reach[0] if reach else None)


def test_the_draws_agree_with_the_listing_and_say_what_coverage_costs(art):
    dr = art["draws"]
    assert (dr["reps"], dr["seed"]) == (ai.DRAW_REPS, ai.DRAW_SEED)
    assert [b["scenario"] for b in dr["rows"]] == [r["scenario"] for r in art["scenarios"]]
    for b in dr["rows"]:
        for name in (ai.PROFILE, *ai.NEW, *(f"profile_scaled_{p}" for p in ai.DRAW_PHIS)):
            row = b[name]
            assert row["covered"] == round(row["coverage"] * dr["reps"])
            # Drawn by other code than the listing: within four standard errors of it.
            assert abs(row["drawn_minus_exact_in_mcse"]) < 4, (b["scenario"], name)
        # No interval starts under the union count, and the inverted test starts lowest.
        for name in (ai.PROFILE, *ai.NEW):
            assert b[name]["mean_lower_end"] >= b["mean_union_count"]
        assert b["hyper_exact"]["mean_lower_end"] <= b["hyper_midp"]["mean_lower_end"]
        # "Each of these is wider than `anchor_g1`": the quoted lines say it, the draws hold it.
        for name in (*ai.NEW, *(f"profile_scaled_{p}" for p in ai.DRAW_PHIS)):
            assert b[name]["no_upper_end"] == b[ai.PROFILE]["no_upper_end"] == 0
            assert (
                b[name]["mean_width_where_there_is_an_upper_end"]
                > b[ai.PROFILE]["mean_width_where_there_is_an_upper_end"]
            )


def test_a_small_seeded_draw_is_the_same_twice(art):
    rows = art["scenarios"][:1]
    one, two = ai.draws(rows, reps=25), ai.draws(rows, reps=25)
    assert one == two
    assert one["rows"][0]["profile"]["covered"] <= 25


def test_nothing_sealed_is_read_for_writing_and_no_estimator_is_added():
    assert "study5" not in ARTIFACT.relative_to(ROOT / "artifacts").parts[0]
    text = (ROOT / "scripts" / "two_list_alt_intervals.py").read_text()
    assert "study5_lib" not in text and "study5_posthoc3" not in text
    for name in ai.NEW:
        for p in (ROOT / "src").rglob("*.py"):
            assert name not in p.read_text(), f"{name} is in the library ({p.name})"
