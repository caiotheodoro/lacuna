"""scripts/two_list_dependence.py: exact coverage when the two lists depend (D187)."""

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

import two_list_dependence as td  # noqa: E402
import two_list_exact_coverage as tl  # noqa: E402

from lacuna import floor  # noqa: E402
from lacuna.estimators import baselines, loglinear, sa_hom  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "two-list-dependence.json"
D183 = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ARTIFACT.read_text())


def _brute(n_true: int, c: list[float]) -> dict[str, float]:
    """Coverage of the library functions themselves, every table listed, nothing vectorised."""
    got = {"ll_sa_hom": 0.0, "chapman": 0.0}
    for m in range(n_true + 1):
        for a in range(n_true - m + 1):
            for b in range(n_true - m - a + 1):
                z = n_true - a - b - m
                if a + b + m == 0:
                    continue
                lp = (
                    math.lgamma(n_true + 1)
                    - sum(math.lgamma(k + 1) for k in (a, b, m, z))
                    + sum(k * math.log(p) for k, p in zip((z, a, b, m), c, strict=True))
                )
                t = np.zeros(8, dtype=np.int64)
                t[3], t[4], t[7] = a, b, m
                if sa_hom.sa_hom(t, ()).covers(n_true):
                    got["ll_sa_hom"] += math.exp(lp)
                if baselines.chapman(np.array([0, a, b, m]), 0, 1).covers(n_true):
                    got["chapman"] += math.exp(lp)
    return got


def test_the_cells_have_the_margins_and_the_odds_ratio_asked_for():
    for psi in (0.25, 1.0, 1.0358, 4.0):
        c = td.cells(0.832, 0.6028, psi)
        assert sum(c) == pytest.approx(1.0, abs=1e-12)
        assert min(c) > 0
        assert c[1] + c[3] == pytest.approx(0.832, abs=1e-12)
        assert c[2] + c[3] == pytest.approx(0.6028, abs=1e-12)
        assert td.odds_ratio(c) == pytest.approx(psi, rel=1e-9)
    assert td.cells(0.8, 0.6, 1.0)[3] == pytest.approx(0.48)


def test_a_class_difference_in_one_list_alone_is_independence():
    one = td.mixed([(0.5, 0.95, 0.6), (0.5, 0.65, 0.6)])
    assert td.odds_ratio(one) == pytest.approx(1.0, abs=1e-12)
    both = td.mixed([(0.5, 0.95, 0.8), (0.5, 0.65, 0.4)])
    assert td.odds_ratio(both) > 1
    assert td.odds_ratio(td.mixed([(0.5, 0.95, 0.4), (0.5, 0.65, 0.8)])) < 1


def test_the_listing_under_dependence_is_the_library_on_every_table_of_a_small_count():
    look = tl.Lookup(loglinear.CAP_RATIO * 7 + 3)
    for psi in (0.5, 3.0):
        c = td.cells(0.8, 0.6, psi)
        got = td.exact_cells(7, c, 1.0, look)
        want = _brute(7, c)
        assert got["total_mass_error"] < 1e-12
        for e in ("ll_sa_hom", "chapman"):
            assert got[e]["coverage"] == pytest.approx(want[e], abs=2e-6), (psi, e)
            v = got[e]
            parts = (
                v["coverage"] + v["ends_below_the_true_count"] + v["starts_above_the_true_count"]
            )
            assert parts == pytest.approx(1.0, abs=1e-5)


def test_at_independence_the_listing_is_d183s_function():
    look = tl.Lookup(loglinear.CAP_RATIO * 40 + 3)
    mine = td.exact_cells(40, td.cells(0.8, 0.6, 1.0), 1.0, look)
    theirs = tl.exact(40, 0.8, 0.6)
    for e in tl.ESTIMATORS:
        for k in ("coverage", "ends_below_the_true_count", "starts_above_the_true_count"):
            assert mine[e][k] == pytest.approx(theirs[e][k], abs=2e-6)


def test_the_floor_rows_are_the_closed_forms_and_the_floor_never_overcounts():
    c = td.cells(0.8, 0.6, 2.0)
    rows = td._floor_rows(9, c)
    assert rows["union_bound"]["coverage"] == 1.0
    assert rows["union_bound"]["unbounded_rate"] == 1.0
    # The union count is the true count only when no action is in the first cell.
    assert rows["union_count"]["coverage"] == pytest.approx((1 - c[0]) ** 9, abs=1e-6)
    assert rows["trust_trace"]["coverage"] == pytest.approx(0.8**9, abs=1e-6)
    assert rows["union_count"]["bias"] == pytest.approx(-9 * c[0], abs=1e-4)
    assert not floor.missing_floor(rows)


def test_pins_page_quoted_lines_and_part_one_hold(art):
    assert td.cheap_check(art) == []


def test_part_one_is_read_from_the_sealed_record(art):
    confirm = json.loads(tl.CONFIRM.read_text())
    rec = art["record"]
    runs = [r for r in confirm["runs"] if r["condition"] == "s1"]
    assert (
        rec["runs"] == len(runs) == confirm["by_condition"]["s1"]["estimators"]["ll_sa_hom"]["runs"]
    )
    assert sum(rec["pooled_cells"].values()) == sum(r["actions"] for r in runs)
    lo, hi = rec["mantel_haenszel_interval"]
    assert lo < rec["mantel_haenszel_odds_ratio"] < hi
    q = rec["run_odds_ratio_quartiles"]
    assert q == sorted(q)
    # The world of part 2 is D183's.
    theirs = json.loads(D183.read_text())["study5"]["world"]
    for k, v in art["world"].items():
        assert theirs[k] == v


def test_every_block_carries_the_floor_and_its_reading(art):
    dep = art["dependence"]
    every = (
        dep["rows"]
        + [dep["at_the_records_odds_ratio"]]
        + art["classes"]["rows"]
        + art["sim"]["rows"]
    )
    assert art["floor"]["blocks"] == len(every)
    tally: dict[str, int] = {}
    for r in every:
        assert not floor.missing_floor(r)
        assert r["union_bound"]["coverage"] == 1.0
        assert r["total_mass_error"] < 1e-9
        for e, said in r["against_union_bound"].items():
            assert said == floor.against_union_bound(r[e], r["union_bound"], art["nominal"])
            tally[said] = tally.get(said, 0) + 1
            assert r[e]["undecided_mass"] < 1e-9
    assert {k: v for k, v in art["floor"]["readings"].items() if v} == tally
    assert art["floor"]["interval_readings"] == sum(tally.values())


def test_the_summaries_are_the_rows(art):
    dep = art["dependence"]
    assert [r["psi"] for r in dep["rows"]] == dep["psi"] == list(td.PSI_GRID)
    for e, s in dep["summary"].items():
        ok = [r["psi"] for r in dep["rows"] if r[e]["coverage"] >= art["bar"]]
        assert s["at_or_above_the_bar"] == len(ok)
        assert s["those_are_one_run_of_the_grid"]
        if ok:
            assert (s["at_or_above_the_bar_from"], s["at_or_above_the_bar_to"]) == (ok[0], ok[-1])
        assert s["highest"] == max(r[e]["coverage"] for r in dep["rows"])
    for v in dep["against_the_runs"].values():
        lo, hi = v["wilson"]
        assert v["where"] == (
            "below" if v["exact"] < lo else "above" if v["exact"] > hi else "inside"
        )
    for r in dep["rows"]:
        assert r["odds_ratio"] == pytest.approx(r["psi"], abs=1e-3)
        # A cutoff scaled by a dispersion above 1 can only widen the interval.
        assert r["ll_sa_hom_scaled"]["coverage"] >= r["ll_sa_hom"]["coverage"]
        # Past independence the estimate's target is under the true count, before it over.
        assert (r["target_over_truth"] < 1) == (r["psi"] > 1) or r["psi"] == 1.0


def test_one_list_classes_give_the_models_row_and_the_simulator_rows_agree_with_the_sweep(art):
    rows = {r["name"]: r for r in art["classes"]["rows"]}
    at_one = next(r for r in art["dependence"]["rows"] if r["psi"] == 1.0)
    for name in ("first_list_only", "second_list_only"):
        assert rows[name]["odds_ratio"] == 1.0
        for e in ("ll_sa_hom", "chapman", "ll_sa_hom_scaled"):
            assert rows[name][e]["coverage"] == pytest.approx(at_one[e]["coverage"], abs=2e-6)
    theirs = {r["scenario"]: r for r in json.loads(D183.read_text())["sim_anchor"]}
    assert {r["scenario"] for r in art["sim"]["rows"]} == set(theirs)
    for r in art["sim"]["rows"]:
        assert r["independent"] == theirs[r["scenario"]]["independent"]
        if r["independent"]:
            assert r["anchor_g1"]["coverage"] == pytest.approx(
                theirs[r["scenario"]]["exact"]["coverage"], abs=2e-6
            )
        # A sweep of 500 draws is within four of its standard errors of the exact figure,
        # where the sweep has a standard error at all.
        if r["simulated_minus_exact_in_mcse"] is not None and r["simulated_mcse"] > 0.002:
            assert abs(r["simulated_minus_exact_in_mcse"]) < 4, r["scenario"]


def test_the_readme_sentence_says_what_the_two_records_hold(art):
    """The README's limitation is in words and holds no figure; each of its words is checked."""
    text = " ".join((ROOT / "README.md").read_text().split())
    m = re.search(
        r"\*\*The two-list interval under its own model, and off it\.\*\*.*?\(D183, D187\)", text
    )
    assert m, "the README's limitation on the two-list interval is gone"
    said = m.group()
    assert not re.search(r"\d\.\d", re.sub(r"`[^`]*`|\bD\d+\b", "", said))
    ex = json.loads(D183.read_text())
    ss = ex["sim_anchor_summary"]
    # "under nominal in every simulator scenario where its assumption holds"
    assert "under nominal in every simulator scenario where its assumption holds" in said
    assert ss["exact_below_nominal"] == ss["independent"]
    # "under the bar in one of them"
    assert "under the bar in one of them" in said
    assert len(ss["exact_below_the_bar"]) == 1
    # "a scenario whose simulated share was over the bar"
    assert "a scenario whose simulated share was over the bar" in said
    assert ss["simulated_below_the_bar"] == []
    # "every scored run scaled the cutoff by a dispersion above one"
    assert "every scored run scaled the cutoff by a dispersion above one" in said
    # "is a widened interval ... above the runs' share"
    assert "widened" in said
    ag = ex["study5"]["exact"]["against_the_runs"]
    assert ag["ll_sa_hom_at_the_median_dispersion"]["where"] == "above"
    assert ex["study5"]["world"]["phi_runs_at_1"] == 0
    # "a table of two lists cannot show dependence ... the misses are undercounts"
    assert "undercount" in said
    for r in art["dependence"]["rows"]:
        if r["psi"] > 1:
            for e in ("ll_sa_hom", "chapman"):
                assert r[e]["ends_below_the_true_count"] > r[e]["starts_above_the_true_count"]
    # "loses to `union_bound` under the repository's own rule wherever it is under nominal"
    assert "`union_bound`" in said
    assert art["floor"]["blocks_where_union_bound_covers_1"] == art["floor"]["blocks"]


def test_the_artifact_and_page_are_outside_the_sealed_directory():
    assert "study5" not in ARTIFACT.relative_to(ROOT / "artifacts").parts[0]
    text = (ROOT / "scripts" / "two_list_dependence.py").read_text()
    assert "study5_lib" not in text and "study5_posthoc3" not in text
