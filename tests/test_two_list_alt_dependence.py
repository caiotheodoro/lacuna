"""scripts/two_list_alt_dependence.py: D208's intervals with the two lists dependent (D222)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_alt_dependence as ad  # noqa: E402
import two_list_alt_intervals as ai  # noqa: E402
import two_list_dependence as td  # noqa: E402

from lacuna import floor  # noqa: E402
from lacuna.estimators import bounds, loglinear  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "two-list-alt-dependence.json"
D193 = ROOT / "artifacts" / "robustness" / "two-list-dependence.json"
D208 = ROOT / "artifacts" / "robustness" / "two-list-alt-intervals.json"
SMALL = 11
TINY = 6


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ARTIFACT.read_text())


@pytest.fixture(scope="module")
def look() -> ai.Look:
    return ai.Look(loglinear.CAP_RATIO * 80 + 2)


@pytest.fixture(scope="module")
def tiny() -> dict:
    return ad.small_ends(TINY)


def _tables(n_true: int, c: list[float]):
    """Every table of a small count with its probability under four cell probabilities."""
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


def _brute(n_true: int, c: list[float], look: ai.Look) -> dict[str, dict[str, float]]:
    """Coverage from the intervals in full, one table at a time: no line of the listing."""
    got = {e: dict.fromkeys(ad.SIDES, 0.0) for e in ad.NEW}
    for a, b, m, p in _tables(n_true, c):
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


@pytest.mark.parametrize(("p1", "p2", "psi"), [(0.8, 0.6, 3.0), (0.5, 0.3, 0.4), (0.9, 0.7, 1.5)])
def test_the_listing_is_the_intervals_in_full_when_the_lists_are_dependent(p1, p2, psi, look):
    c = td.cells(p1, p2, psi)
    assert td.odds_ratio(c) == pytest.approx(psi)
    listed = ad.exact_cells(SMALL, c)
    want = _brute(SMALL, c, look)
    assert listed["total_mass_error"] < 1e-12
    for e in ad.NEW:
        for s in ad.SIDES:
            assert listed[e][s] == pytest.approx(want[e][s], abs=2e-6), (e, s)
        assert sum(listed[e][s] for s in ad.SIDES) == pytest.approx(1.0, abs=1e-5)


def test_with_independent_cells_the_listing_is_d208s():
    p1, p2 = 0.7, 0.45
    ours = ad.exact_cells(40, td.cells(p1, p2, 1.0))
    theirs = ai.exact(40, p1, p2)
    for e in ad.NEW:
        for s in ad.SIDES:
            assert ours[e][s] == pytest.approx(theirs[e][s], abs=2e-6), (e, s)


def test_cells_that_are_not_probabilities_are_refused():
    with pytest.raises(ValueError):
        ad.exact_cells(5, [0.5, 0.5, 0.0, 0.0])
    with pytest.raises(ValueError):
        ad.exact_cells(5, [0.3, 0.3, 0.3, 0.3])


def test_the_small_world_is_every_table_weighed_once(tiny, look):
    c = td.cells(0.75, 0.5, 2.5)
    got = ad.small_world(tiny, c)
    assert got["total_mass_error"] < 1e-12
    assert len(tiny["a"]) == math.comb(TINY + 3, 3)
    want = _brute(TINY, c, look)
    for e in ad.NEW:
        for s in ad.SIDES:
            assert got[e][s] == pytest.approx(want[e][s], abs=2e-6), (e, s)
    for e in tiny["ends"]:
        assert sum(got[e][s] for s in ad.SIDES) == pytest.approx(1.0, abs=1e-5)
        lo, hi = tiny["ends"][e][:, 0], tiny["ends"][e][:, 1]
        # No interval starts below what the two lists hold between them: the floor's lower end.
        assert (lo >= tiny["a"] + tiny["b"] + tiny["m"]).all(), e
        assert (hi >= lo).all(), e
    # The widths and lower ends are means of the ends, by hand for one interval.
    lo, hi = tiny["ends"]["bayes_uniform"][:, 0], tiny["ends"]["bayes_uniform"][:, 1]
    p = np.array([q for *_, q in _tables(TINY, c)])
    order = sorted(range(len(p)), key=lambda i: (tiny["m"][i], tiny["a"][i], tiny["b"][i]))
    assert order == list(range(len(p)))  # the two enumerations run in the same order
    v = got["bayes_uniform"]
    assert v["no_upper_end"] == 0.0
    assert v["mean_width_where_there_is_an_upper_end"] == pytest.approx(
        float((p * (hi - lo)).sum()), abs=1e-3
    )
    assert v["mean_lower_end"] == pytest.approx(float((p * lo).sum()), abs=1e-3)


def test_pins_page_quoted_lines_and_the_rows_of_d193_and_d208_hold(art):
    assert ad.cheap_check(art) == []


def test_the_negative_results_stand(art):
    d193 = json.loads(D193.read_text())
    d208 = json.loads(D208.read_text())
    top = art["ladder"][-1]
    theirs = {r["psi"]: r for r in d193["dependence"]["rows"]}
    for r in top["rows"]:
        for s in ad.SIDES:
            assert r[ad.PROFILE][s] == pytest.approx(theirs[r["psi"]]["anchor_g1"][s], abs=2e-6)
    # D183's and D208's: the profile is under nominal with its model true, and loses.
    one = next(r for r in top["rows"] if r["psi"] == 1.0)
    assert one[ad.PROFILE]["coverage"] == d208["study5"][ad.PROFILE]["coverage"]
    assert one[ad.PROFILE]["coverage"] < art["nominal"]
    assert one["against_union_bound"][ad.PROFILE] == floor.LOSES
    # D193's: the profile is far under nominal in the simulator's dependent scenarios.
    by_name = {r["scenario"]: r for r in d193["sim"]["rows"]}
    assert [r["scenario"] for r in art["sim"]] == [
        n for n, r in by_name.items() if not r["independent"]
    ]
    for r in art["sim"]:
        assert r[ad.PROFILE]["coverage"] < art["bar"]
        assert r["against_union_bound"][ad.PROFILE] == floor.LOSES
    # The page and the quoted lines say that none is adopted, and D208's lines are still there.
    page = ad.page(art)
    assert "None of the intervals is adopted, here or in D208" in page
    assert "none of these intervals is in the library" in page
    text = (ROOT / "docs" / "SIM-FINDINGS.md").read_text()
    assert "**Open:** check whether a mid-p or Bayesian 2-list interval fixes it." in text
    assert "`anchor_g1` is unchanged and still short" in ai._noted(text)
    assert "None of the intervals is adopted" in ad._noted(text)
    assert text.index(ai.END) < text.index(ad.START)


def test_the_summary_and_the_words_are_the_rows(art):
    every = [r for blk in art["ladder"] for r in blk["rows"] if r["psi"] != 1.0] + art["sim"]
    s = art["summary"]
    assert s["dependent_worlds"] == len(every)
    for e in ad.NAMES:
        assert s["below_nominal"][e] == sum(r[e]["coverage"] < art["nominal"] for r in every)
        assert s["below_the_bar"][e] == sum(r[e]["coverage"] < art["bar"] for r in every)
        assert s["loses_to_union_bound"][e] == sum(
            r["against_union_bound"][e] == floor.LOSES for r in every
        )
        # With exact figures the rule has no Monte Carlo error to allow for.
        for r in every:
            want = floor.BEATS if r[e]["coverage"] >= art["nominal"] else floor.LOSES
            assert r["against_union_bound"][e] == want
    assert s["no_phi_of_the_grid_at_nominal"] == sum(
        r["smallest_phi_of_the_grid_at_nominal"] is None for r in every
    )
    for r in every:
        reach = [g["phi"] for g in r["dispersion"] if g["coverage"] >= art["nominal"]]
        assert r["smallest_phi_of_the_grid_at_nominal"] == (reach[0] if reach else None)
        assert [g["phi"] for g in r["dispersion"]] == art["phis"]
        # The floor: the union of two lists never exceeds the true count.
        assert r["union_bound"]["coverage"] == 1.0
        assert r["union_count"]["coverage"] == pytest.approx(
            (1 - r["cells"][0]) ** r["n"], abs=1e-5
        )
    for blk in art["ladder"]:
        assert [r["psi"] for r in blk["rows"]] == art["psi"]
        for e in ad.NAMES:
            assert blk["summary"][e]["psi_at_nominal"] == [
                r["psi"] for r in blk["rows"] if r[e]["coverage"] >= art["nominal"]
            ]
    # The guarantee of the inverted test is of the model: the page says so only if it failed.
    said = "its guarantee is conditional on the model" in ad.page(art)
    assert said == (s["below_nominal"]["hyper_exact"] > 0)


def test_the_small_count_and_the_draws_agree_with_the_listing(art):
    sm = art["small"]
    assert sm["tables"] == math.comb(sm["n"] + 3, 3)
    assert sm["furthest_from_the_listing"] <= ad.FULL_TOL
    for w in sm["worlds"]:
        assert [r["psi"] for r in w["rows"]] == art["psi"]
        for r in w["rows"]:
            assert r["furthest_from_the_listing"] <= ad.FULL_TOL
            # The profile is the library's; it leaves D183's listing only by tables named.
            assert (
                r["profile_from_the_listing"]
                <= r["mass_of_the_tables_the_listing_misplaces"] + ad.FULL_TOL
            )
            for e in sm["intervals"]:
                assert sum(r[e][s] for s in ad.SIDES) == pytest.approx(1.0, abs=1e-5)
            # The posterior always has an upper end; the others have none with no overlap.
            for e in ad.BAYES:
                assert r[e]["no_upper_end"] == 0.0
    assert sm["profile_furthest_from_the_listing"] == max(
        r["profile_from_the_listing"] for w in sm["worlds"] for r in w["rows"]
    )
    for t in sm["profile_tables_the_listing_misplaces"]:
        # Each is a table whose profile peaks further from the estimate than the listing looks.
        assert abs(t["profile_peak"] - round(t["estimate"])) > 2
        box = np.zeros(8, dtype=np.int64)
        box[3], box[4], box[7] = t["a"], t["b"], t["m"]
        e = bounds.anchor_bounds(box, 1.0)
        assert e.lo == t["library_lower_end"]
        assert e.covers(sm["n"]) != t["listing_covers"]
    assert ("places" in ad.page(art)) == bool(sm["profile_tables_the_listing_misplaces"])
    dr = art["draws"]
    assert len(dr["rows"]) == len(ad.DRAW_PSI) + len(art["sim"])
    for b in dr["rows"]:
        for name, v in b.items():
            if isinstance(v, dict):
                assert v["covered"] == round(v["coverage"] * dr["reps"])
                assert abs(v["drawn_minus_exact_in_se_of_the_exact"]) < 4, (b["world"], name)


def test_nothing_sealed_is_read_for_writing_and_no_estimator_is_added():
    assert "study5" not in ARTIFACT.relative_to(ROOT / "artifacts").parts[0]
    text = (ROOT / "scripts" / "two_list_alt_dependence.py").read_text()
    assert "study5_lib" not in text and "study5_posthoc3" not in text
    for name in ad.NEW:
        for p in (ROOT / "src").rglob("*.py"):
            assert name not in p.read_text(), f"{name} is in the library ({p.name})"
