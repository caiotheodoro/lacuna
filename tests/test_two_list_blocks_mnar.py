"""scripts/two_list_blocks_mnar.py: blocks, bursts and loss not at random (D201)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_blocks_mnar as bm  # noqa: E402
import two_list_dependence as td  # noqa: E402
import two_list_exact_coverage as tl  # noqa: E402

from lacuna import floor  # noqa: E402
from lacuna.estimators import baselines, sa_hom  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "two-list-blocks-mnar.json"


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ARTIFACT.read_text())


@pytest.fixture(scope="module")
def small() -> bm.Tables:
    return bm.Tables(12)


def _library(n_true: int, a: int, b: int, m: int) -> dict[str, bool]:
    t = np.zeros(8, dtype=np.int64)
    t[3], t[4], t[7] = a, b, m
    return {
        "ll_sa_hom": bool(sa_hom.sa_hom(t, ()).covers(n_true)),
        "chapman": bool(baselines.chapman(np.array([0, a, b, m]), 0, 1).covers(n_true)),
    }


def test_the_table_verdicts_are_the_librarys_on_every_table_of_a_small_count(small):
    v = small.verdicts(1.0)
    checked = 0
    for i in range(small.a.size):
        a, b, m = int(small.a[i]), int(small.b[i]), int(small.m[i])
        if a + b + m == 0:
            continue
        want = _library(small.n, a, b, m)
        for e, w in want.items():
            assert bool(v[e][0][i]) == w, (e, a, b, m)
        checked += 1
    assert checked == small.a.size - 1


def test_every_law_is_a_law_and_has_the_margins_asked_for(small):
    c = td.cells(0.8, 0.6, 1.5)
    laws = {
        "multinomial": bm.law_multinomial(small, c),
        "first_blocks_1": bm.law_first_list_blocks(small, 1, c),
        "first_blocks_4": bm.law_first_list_blocks(small, 4, c),
        "burst": bm.law_one_burst(small, 3, 0.7, 0.4),
    }
    blocks = bm.Tables(12, 3)
    assert blocks.units == 4 and set(np.unique(blocks.a % 3)) == {0}
    assert bm.law_multinomial(blocks, c).sum() == pytest.approx(1.0, abs=1e-12)
    for name, p in laws.items():
        assert p.sum() == pytest.approx(1.0, abs=1e-12), name
        assert (p >= 0).all()
    # Blocks of one action in the first list are the multinomial itself.
    assert np.allclose(laws["multinomial"], laws["first_blocks_1"], atol=1e-13)
    n1 = small.a + small.m
    for name in ("multinomial", "first_blocks_4"):
        assert laws[name] @ n1 == pytest.approx(12 * 0.8, abs=1e-9), name
        assert laws[name] @ (small.b + small.m) == pytest.approx(12 * 0.6, abs=1e-9), name
    # Whole blocks of four: the first list's count is a multiple of four with certainty.
    assert laws["first_blocks_4"][n1 % 4 != 0].sum() == 0.0
    assert laws["burst"][n1 != 9].sum() == 0.0
    with pytest.raises(ValueError):
        bm.Tables(13, 3)
    with pytest.raises(ValueError):
        bm.law_one_burst(small, 12, 0.5, 0.5)


def test_blocks_in_both_lists_scale_the_statistics_mean_square_by_the_block():
    c = td.cells(0.8, 0.6, 1.0)
    one = bm.evaluate(bm.Tables(24), bm.law_multinomial(bm.Tables(24), c), {"scaled": 1.5})
    t = bm.Tables(24, 3)
    three = bm.evaluate(t, bm.law_multinomial(t, c), {"scaled": 1.5})
    assert one["conditional_statistic"]["mean"] == pytest.approx(0.0, abs=1e-3)
    assert one["conditional_statistic"]["mean_square"] == pytest.approx(1.0, abs=1e-3)
    assert three["conditional_statistic"]["mean_square"] == pytest.approx(3.0, rel=0.15)
    assert three["mean_hidden_from_both"] == one["mean_hidden_from_both"]
    for r in (one, three):
        assert not floor.missing_floor(r)
        assert r["union_bound"]["coverage"] == 1.0


def test_a_run_given_its_margins_is_hypergeometric_at_independence():
    row = {"n": 20, "n1": 15, "n2": 9, "both": 7, "phi": 1.3,
           "covers": {}, "by_op": {}}  # fmt: skip
    run = bm.Run(row)
    p = run.law(1.0)
    want = [math.comb(15, m) * math.comb(5, 9 - m) / math.comb(20, 9) for m in run.m.tolist()]
    assert np.allclose(p, want, atol=1e-12)
    mean, var = run.moments(1.0)
    assert mean == pytest.approx(15 * 9 / 20)
    assert var == pytest.approx(15 * 9 * 5 * 11 / (20 * 20 * 19))
    assert run.moments(2.0)[0] > mean > run.moments(0.5)[0]
    assert run.m[run.at] == 7
    # The verdict on each count the margins allow is the library's.
    for i, m in enumerate(run.m.tolist()):
        want_v = _library(20, 15 - m, 9 - m, m)
        assert bool(run.cov["chapman"][i]) == want_v["chapman"]
        assert bool(run.cov["ll_sa_hom_at_dispersion_1"][i]) == want_v["ll_sa_hom"]


def test_the_count_of_covered_runs_has_the_poisson_binomial_law():
    pmf = bm.poisson_binomial([0.3] * 6)
    want = [math.comb(6, k) * 0.3**k * 0.7 ** (6 - k) for k in range(7)]
    assert np.allclose(pmf, want, atol=1e-14)
    got = bm._count_against([0.9] * 50, 30)
    assert got["where"] == "below" and got["expected"] == 45.0
    assert bm._count_against([0.9] * 50, 45)["where"] == "inside"
    assert bm._count_against([1.0] * 5, 5)["where"] == "inside"


def test_pins_page_part_one_and_the_rows_shared_with_d183_and_d193_hold(art):
    assert bm.cheap_check(art) == []


def test_part_one_is_the_sealed_records(art):
    confirm = json.loads(tl.CONFIRM.read_text())
    rec = art["record"]
    runs = [r for r in confirm["runs"] if r["condition"] == tl.CONDITION]
    assert rec["runs"] == len(runs)
    ag = rec["the_reading_agrees_with_the_record_in"]
    for k in ("ll_sa_hom_at_the_runs_dispersion", "chapman", "union_count", "union_bound"):
        assert ag[k] == rec["runs"], k
    lo, hi = rec["conditional_odds_ratio_interval"]
    assert lo < rec["conditional_odds_ratio"] < hi
    # D193's Mantel-Haenszel figure is another estimator of the same odds ratio.
    d193 = json.loads(bm.D193.read_text())["record"]
    assert rec["conditional_odds_ratio"] == pytest.approx(
        d193["mantel_haenszel_odds_ratio"], abs=0.01
    )
    obs = art["world"]["observed"]
    assert not floor.missing_floor(obs)
    assert obs == json.loads(bm.D183.read_text())["study5"]["world"]["observed"] | (
        bm.observed_floor(confirm)
    )
    assert obs["union_bound"]["covered"] == rec["runs"]
    for x in rec["at"]:
        assert x["ll_sa_hom_at_the_runs_dispersion"]["observed"] == obs["ll_sa_hom"]["covered"]
        assert x["chapman"]["observed"] == obs["chapman_te"]["covered"]
        assert x["union_bound"]["expected"] == rec["runs"]
        assert x["union_bound"]["where"] == "inside"
        assert not floor.missing_floor(x)
        assert x["trust_trace"]["observed"] == sum(
            r["estimates"]["trust_trace"]["covers"] for r in runs
        )
        for k in ("ll_sa_hom_at_the_runs_dispersion", "chapman", "union_count"):
            lo_c, hi_c = x[k]["central_range"]
            o = x[k]["observed"]
            assert x[k]["where"] == ("below" if o < lo_c else "above" if o > hi_c else "inside")
    psis = [x["psi"] for x in rec["at"]]
    assert psis == sorted(psis) and set(bm.RECORD_PSI) <= set(psis)
    # The total in both lists falls as the odds ratio it is set against rises.
    zs = [x["z_of_the_total"] for x in rec["at"]]
    assert zs == sorted(zs, reverse=True)
    at_hat = next(x for x in rec["at"] if x["psi"] == rec["conditional_odds_ratio"])
    assert abs(at_hat["z_of_the_total"]) < 0.05
    ops = rec["second_list_by_op"]
    assert sum(v["actions"] for v in ops.values()) == sum(r["actions"] for r in runs)
    fits = rec["odds_ratios_that_fit_all_three"]
    for psi in fits:
        assert lo <= psi <= hi


def test_every_world_carries_the_floor_and_its_reading(art):
    mix = art["mixtures"]
    every = (
        art["blocks"]["both_lists"]
        + art["blocks"]["first_list_alone"]
        + art["blocks"]["one_burst"]
        + art["mnar"]["rows"]
        + [mix["independent"]]
        + mix["kinds"]
    )
    assert art["floor"]["blocks"] == len(every) == art["floor"]["blocks_where_union_bound_covers_1"]
    tally: dict[str, int] = {}
    for r in every:
        assert not floor.missing_floor(r)
        assert r["union_bound"]["coverage"] == 1.0
        assert r["total_mass_error"] < 1e-9
        assert r["against_union_bound"]
        for e, said in r["against_union_bound"].items():
            assert said == floor.against_union_bound(r[e], r["union_bound"], art["nominal"])
            tally[said] = tally.get(said, 0) + 1
        # A cutoff scaled by a dispersion above 1 can only widen the interval.
        assert r["ll_sa_hom_scaled"]["coverage"] >= r["ll_sa_hom"]["coverage"]
    assert {k: v for k, v in art["floor"]["readings"].items() if v} == tally
    assert art["floor"]["interval_readings"] == sum(tally.values())


def test_the_mnar_rows_the_tipping_points_and_the_mixtures_are_arithmetic_on_the_rows(art):
    rows = art["mnar"]["rows"]
    assert len(rows) == len(bm.MNAR_SHARES) * len(bm.MNAR_STRENGTHS)
    for r in rows:
        # Both lists losing the same class is positive dependence and an undercount.
        assert r["odds_ratio"] > 1 and r["target_over_truth"] < 1
    assert art["mnar"]["tipping"] == bm.mnar_tipping(rows)
    for v in art["mnar"]["tipping"]:
        mine = [r for r in rows if r["strength"] == v["strength"]]
        under = [r["share"] for r in mine if r[v["interval"]]["coverage"] < art["bar"]]
        assert v["first_share_under_the_bar"] == (under[0] if under else None)
    mix = art["mixtures"]
    base = mix["independent"]
    target = mix["target"]["chapman_runs_share"]
    assert target == art["world"]["observed"]["chapman_te"]["coverage"]
    for r in mix["rows"]:
        if r["share_of_bad_runs"] is None:
            continue
        assert 0 <= r["share_of_bad_runs"] <= 1
        assert r["mixture_covers"]["chapman"] == pytest.approx(target, abs=2e-6)
        s = r["share_of_bad_runs"]
        got = (1 - s) * base["chapman"]["coverage"] + s * r["bad_runs_chapman"]
        assert got == pytest.approx(target, abs=1e-4)
        assert r["mixture_union_bound_covers"] == 1.0
    rd = bm.readings(art)
    assert rd["mixtures"] == len(mix["rows"])
    assert rd["mixtures_solved"] == sum(r["share_of_bad_runs"] is not None for r in mix["rows"])


def test_the_artifact_and_page_are_outside_the_sealed_directory():
    assert ARTIFACT.relative_to(ROOT / "artifacts").parts[0] == "robustness"
    text = (ROOT / "scripts" / "two_list_blocks_mnar.py").read_text()
    assert "import study5_lib" not in text and "import study5_posthoc3" not in text
    assert "CONFIRM.write" not in text
