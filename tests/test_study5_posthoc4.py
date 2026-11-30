"""scripts/study5_posthoc4.py: where the primary estimate's error comes from, a dependence
bound beside the registered interval, and the design effect's upper limit without the
normal approximation. Post hoc. On small inputs, then against the artifact."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402
import study5_posthoc4 as post  # noqa: E402
import study5_runs  # noqa: E402

from lacuna.estimators.bounds import anchor_bounds  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "study5" / "posthoc4.json"
RUNS = ROOT / "artifacts" / "rig" / "runs"


def _art(rel: str) -> dict:
    return json.loads((ROOT / "artifacts" / rel).read_text())


@pytest.fixture(scope="module")
def made() -> dict:
    return json.loads(ARTIFACT.read_text())


@pytest.fixture(scope="module")
def s1() -> list[dict]:
    return post.condition_runs(_art("study5/confirm.json"))


def _draws(rng, pools: int, runs: int, sessions: int, per_run: int):
    member = np.zeros((pools * runs, pools * sessions))
    pool = np.repeat(np.arange(pools), runs)
    for r in range(pools * runs):
        member[r, rng.choice(sessions, per_run, replace=False) + pool[r] * sessions] = 1
    k = member @ member.T
    k[pool[:, None] != pool[None, :]] = 0
    np.fill_diagonal(k, 0)
    return member, pool, k


# --- A. where the error comes from ---------------------------------------------------


def test_the_identity_is_the_two_list_estimate_less_the_true_count():
    lost = {"actions": 40, "shown_by_end_state": 30, "rest": 160, "rest_shown": 80, "no_link": 0}
    # Telemetry saw the 160: 80 in both lists, 80 in telemetry only; the end state alone
    # holds 30. The two-list missing cell is 30 * 80 / 80 and the true one is 40 - 30.
    assert post.identity_error(lost) == pytest.approx(30 * 80 / 80 - 10)
    assert post.identity_error(lost | {"actions": 0, "shown_by_end_state": 0}) == 0.0
    assert post.identity_error(lost | {"rest_shown": 0}) is None


def test_the_split_sums_to_the_gap_and_puts_a_pure_mix_in_the_mix():
    # The end state shows 0.2 of early actions and 0.8 of late ones, lost or not; the
    # outage took early actions only.
    cells = {"early": [50, 10, 100, 20], "late": [0, 0, 100, 80]}
    s = post.split(cells)
    assert s["gap"] == pytest.approx(10 / 50 - 100 / 200)
    assert s["mix"] == pytest.approx(s["gap"]) and s["within"] == pytest.approx(0.0)
    # The outage took both ends alike, and what it took the end state shows less of.
    cells = {"early": [50, 5, 100, 20], "late": [50, 30, 100, 80]}
    s = post.split(cells)
    assert s["mix"] == pytest.approx(0.0)
    assert s["within"] == pytest.approx(s["gap"]) == pytest.approx(35 / 100 - 100 / 200)
    rng = np.random.default_rng(4)
    for _ in range(50):
        cells = {}
        for g in range(5):
            lost, rest = int(rng.integers(0, 30)), int(rng.integers(1, 80))
            cells[str(g)] = [lost, int(rng.integers(0, lost + 1)), rest,
                             int(rng.integers(0, rest + 1))]  # fmt: skip
        d, d_shown = sum(c[0] for c in cells.values()), sum(c[1] for c in cells.values())
        r, r_shown = sum(c[2] for c in cells.values()), sum(c[3] for c in cells.values())
        s = post.split(cells)
        if d == 0:
            assert s is None
            continue
        assert s["mix"] + s["within"] == pytest.approx(s["gap"])
        assert s["gap"] == pytest.approx(d_shown / d - r_shown / r)


def test_no_split_where_the_rate_to_hold_a_group_to_is_not_defined():
    assert post.split({"a": [0, 0, 10, 5]}) is None
    assert post.split({"a": [3, 1, 0, 0], "b": [1, 1, 10, 5]}) is None


def test_actions_are_counted_by_group():
    actions = [(0, "x", True, True), (0, "y", False, True), (4, "x", False, False)]
    assert post.cells_by(actions, 0) == {"0": [1, 1, 1, 1], "4": [0, 0, 1, 0]}
    assert post.cells_by(actions, 1) == {"x": [1, 1, 1, 0], "y": [0, 0, 1, 1]}


def test_the_chance_yardstick_is_a_two_sample_z():
    lost = {"actions": 50, "shown_by_end_state": 20, "rest": 200, "rest_shown": 130}
    p = 150 / 250
    z = (20 / 50 - 130 / 200) / (p * (1 - p) * (1 / 50 + 1 / 200)) ** 0.5
    assert post.chance_z(lost) == pytest.approx(z)
    assert post.chance_z(lost | {"actions": 0}) is None


def test_the_identity_holds_on_every_run_of_the_artifact(made, s1):
    a = made["where_the_error_comes_from"]["from_the_analysis"]
    assert a == post.from_the_analysis(s1)
    assert a["identity"]["runs"] == a["identity"]["runs_it_is_defined_on"] == len(s1)
    assert a["identity"]["largest_difference_from_the_recorded_error"] < 1e-3
    # By hand, apart from the script, from the pooled tables.
    for r in s1:
        t = np.sum([np.asarray(x) for x in r["tables"].values()], axis=0)
        z0 = t[4] * (t[1] + t[2] + t[3]) / (t[5] + t[6] + t[7])
        truth_missing = r["actions"] - int(t[1:].sum())
        assert r["estimates"]["ll_sa_hom"]["error"] == pytest.approx(z0 - truth_missing)
        assert post.identity_error(r["lost_by_both"]) == pytest.approx(z0 - truth_missing)


def test_the_runs_missed_are_the_runs_the_registered_interval_missed(made, s1):
    a = made["where_the_error_comes_from"]["from_the_analysis"]
    v = _art("robustness/study5-verdicts.json")["primary"]["coverage"]
    missed = {r["run"] for r in s1 if not r["estimates"]["ll_sa_hom"]["covers"]}
    assert {r["run"] for r in a["runs_missed"]} == missed
    assert a["missed"]["runs"] == len(missed) == v["runs"] - v["covered"]
    assert a["covered"]["runs"] == v["covered"]
    assert a["all"]["runs"] == v["runs"]
    for r in a["runs_missed"]:
        assert r["miss"] in ("interval below the true count", "interval above the true count")
        assert (r["miss"] == "interval below the true count") == (r["actions"] > r["hi"])
    # The pooled shares are posthoc2's, from the same four counts.
    was = _art("study5/posthoc2.json")
    flat = json.dumps(was)
    assert str(a["pooled"]["shown_of_lost"]) in flat and str(a["pooled"]["shown_of_rest"]) in flat


def test_the_gradient_is_the_pooled_share_by_fifth(made, s1):
    g = made["where_the_error_comes_from"]["from_the_analysis"]["shown_by_fifth_of_a_session"]
    first = [r["shown_by_position"][0] for r in s1]
    last = [r["shown_by_position"][-1] for r in s1]
    assert g["first"] == round(sum(s for _, s in first) / sum(n for n, _ in first), 4)
    assert g["last"] == round(sum(s for _, s in last) / sum(n for n, _ in last), 4)
    assert g["first"] < g["last"]
    assert "not a run" in g["if_every_lost_action_sat_in_one_fifth"]["reading"]


def test_the_split_in_the_artifact_adds_up(made):
    f = made["where_the_error_comes_from"]["from_the_run_folders"]
    n_missed = made["where_the_error_comes_from"]["from_the_analysis"]["missed"]["runs"]
    for label in ("by_fifth_of_a_session", "by_kind_of_action"):
        b = f[label]
        assert b["runs_split"] + sum(b["runs_not_split"].values()) == b["runs"]
        assert len(b["missed"]) == b["interval_moved"]["missed_runs"] == n_missed
        assert (
            b["interval_moved"]["missed_runs"] + b["interval_moved"]["covered_runs"]
            == (b["runs_split"])
        )
        shares = b["share_of_the_variance_of_the_gap"]
        assert shares["mix"] + shares["within"] == pytest.approx(1, abs=2e-4)
        assert sum(b["pooled"]["share_of_the_lost"]) == pytest.approx(1, abs=1e-3)
        assert b["pooled"]["mix"] + b["pooled"]["within"] == pytest.approx(
            b["pooled"]["gap"], abs=2e-4
        )
        for r in b["missed"]:
            assert r["mix"] + r["within"] == pytest.approx(r["gap"], abs=2e-4)
            assert r["error_from_mix"] + r["error_from_within"] == pytest.approx(
                r["error"], abs=2e-3
            )
    # Both groupings split the same pooled gap, which is the analysis's.
    a = made["where_the_error_comes_from"]["from_the_analysis"]["pooled"]
    assert f["by_fifth_of_a_session"]["pooled"]["gap"] == a["gap"]
    assert f["by_kind_of_action"]["pooled"]["gap"] == a["gap"]
    assert sum(f["by_fifth_of_a_session"]["pooled"]["lost"]) == a["lost_by_both"]


# --- B. a dependence bound beside the registered interval ----------------------------


def test_the_bound_is_post_hoc_and_scored_as_the_registered_interval_is(made, s1):
    b = made["dependence_bounds"]
    assert b["post_hoc"] is True and "chosen after" in b["reading"]
    v = _art("robustness/study5-verdicts.json")["primary"]["coverage"]
    reg = b["registered"]
    assert (reg["covered"], reg["runs"]) == (v["covered"], v["runs"])
    assert reg["wilson"] == [v["wilson_lo"], v["wilson_hi"]]
    assert reg["median_abs_error"] == v["median_abs_error"]
    assert reg["missed_below"] + reg["missed_above"] == reg["runs"] - reg["covered"]
    assert list(b["anchor_bounds"]) == [f"{g:g}" for g in post.GAMMAS]
    widths, covered = [], []
    for row in b["anchor_bounds"].values():
        assert row["runs"] == len(s1)
        assert row["covered"] + len(row["missed"]) == row["runs"]
        assert row["missed_below"] + row["missed_above"] == len(row["missed"])
        assert row["wilson"] == [round(x, 4) for x in lib.wilson(row["covered"], row["runs"])]
        # The bound's point is the registered point.
        assert row["mean_abs_error"] == reg["mean_abs_error"]
        widths.append(row["mean_width"])
        covered.append(row["covered"])
    # A larger gamma only raises the upper end.
    assert widths == sorted(widths) and covered == sorted(covered)


def test_the_bound_in_the_artifact_is_anchor_bounds_on_the_pooled_table(made, s1):
    again = post.dependence_bounds(s1[:40], gammas=(1.5,))["anchor_bounds"]["1.5"]
    by_hand = []
    for r in s1[:40]:
        t = np.asarray(r["tables"]["a"]) + np.asarray(r["tables"]["b"])
        e = anchor_bounds(t, gamma=1.5, anchor=2)
        assert e.point == pytest.approx(r["estimates"]["ll_sa_hom"]["point"], abs=1e-3)
        by_hand.append(e.lo <= r["actions"] <= e.hi)
    assert again["covered"] == sum(by_hand)
    full = made["dependence_bounds"]["anchor_bounds"]["1.5"]
    assert set(again["missed"]) == set(full["missed"]) & {r["run"] for r in s1[:40]}


# --- C. the design effect without the normal approximation ---------------------------


def test_the_permutations_are_the_ones_posthoc3_drew():
    rng = np.random.default_rng(5)
    _, pool, k = _draws(rng, pools=2, runs=20, sessions=12, per_run=4)
    y = rng.normal(size=len(pool))
    was = post3.dependence(y, pool, k, per_run=4, permutations=300, seed=9)
    rho, permuted = post.permuted_rho(y, pool, k, per_run=4, permutations=300, seed=9)
    assert round(rho, 4) == was["rho"]
    assert round(float(permuted.std(ddof=1)), 4) == was["sd_of_permuted_rho"]
    assert round(float((1 + (permuted >= rho).sum()) / 301), 4) == was["p_one_sided"]


def test_rho_over_pairs_is_posthoc3s_when_no_run_is_drawn_twice():
    rng = np.random.default_rng(6)
    _, pool, k = _draws(rng, pools=3, runs=15, sessions=12, per_run=4)
    y = rng.normal(size=len(pool))
    was = post3.dependence(y, pool, k, per_run=4, permutations=2, seed=1)
    assert post.pair_rho(y, pool, k, np.arange(len(y)), 4) == pytest.approx(was["rho"], abs=1e-4)
    # A run drawn twice shares nothing with itself that the regression may read.
    take = np.array([0, 0, 1, 2, 3, 4])
    twice = post.pair_rho(y[take], pool[take], k[np.ix_(take, take)], take, 4)
    assert twice is not None and np.isfinite(twice)
    assert post.pair_rho(np.ones(len(y)), pool, k, np.arange(len(y)), 4) is None


def test_the_bootstrap_centres_on_the_dependence_that_was_put_in():
    rng = np.random.default_rng(8)
    member, pool, k = _draws(rng, pools=3, runs=60, sessions=72, per_run=24)
    rho = 0.4
    y = np.sqrt(rho / 24) * (member @ rng.normal(size=member.shape[1])) + np.sqrt(
        1 - rho
    ) * rng.normal(size=len(pool))
    estimate = post.pair_rho(y, pool, k, np.arange(len(y)), 24)
    boot, undefined = post.bootstrap_rho(y, pool, k, per_run=24, bootstraps=300, seed=3)
    assert undefined == 0
    assert float(np.median(boot)) == pytest.approx(estimate, abs=0.1)
    assert np.quantile(boot, 0.05) < estimate < np.quantile(boot, 0.95)
    again, _ = post.bootstrap_rho(y, pool, k, per_run=24, bootstraps=300, seed=3)
    assert np.array_equal(boot, again)


def test_quantiles_are_order_statistics():
    values = np.arange(1.0, 101.0)
    assert post.order_quantile(values, 0.95) == 95.0
    assert post.order_quantile(values, 0.05) == 5.0
    lo, hi = post.quantile_band(values, 0.95)
    assert lo <= 95.0 <= hi and (lo, hi) == (90.0, 100.0)


def test_the_normal_limit_in_the_artifact_is_posthoc3s(made):
    t = made["design_effect_tail"]
    was = _art("study5/posthoc3.json")["dependence_between_runs"]
    assert t["post_hoc"] is True and "assumption" in t["model"].lower()
    assert t["design_effect_the_bound_bears"] == was["design_effect_the_bound_bears"]
    assert (t["runs"], t["covered"]) == (was["runs"], was["covered"])
    for label, old in was["by_outcome"].items():
        new = t["by_outcome"][label]
        assert new["estimate"]["rho"] == old["rho"]
        assert new["estimate"]["design_effect"] == old["design_effect"]
        assert new["normal"]["sd_of_permuted_rho"] == old["sd_of_permuted_rho"]
        assert new["normal"]["upper_95"]["rho"] == old["rho_upper_95"]
        assert new["normal"]["upper_95"]["design_effect"] == old["design_effect_upper_95"]
        assert new["permutation"]["p_one_sided"] == old["p_one_sided"]
        assert (new["permutation"]["permutations"], new["permutation"]["seed"]) == (
            old["permutations"],
            old["seed"],
        )
        assert new["mean_shared_weight"] == old["mean_shared_weight"]
    miss = t["by_outcome"]["miss"]
    assert miss["normal"]["upper_95"]["wilson_lo"] == was["wilson_lo_at_its_upper_limit"]
    assert miss["estimate"]["wilson_lo"] == was["wilson_lo_at_the_design_effect_for_misses"]
    assert t["posthoc3"]["design_effect_upper_95"] == miss["normal"]["upper_95"]["design_effect"]


def test_each_upper_limit_is_what_its_rho_gives(made):
    t = made["design_effect_tail"]
    share = t["covered"] / t["runs"]
    for o in t["by_outcome"].values():
        p, b = o["permutation"], o["bootstrap"]
        lo, hi = p["percentile_95_monte_carlo_band"]
        assert p["percentile_5"] < p["percentile_95"] and lo <= p["percentile_95"] <= hi
        assert p["upper_95_by_the_null_percentile"]["rho"] == pytest.approx(
            o["estimate"]["rho"] + p["percentile_95"], abs=2e-4
        )
        assert p["upper_95_by_inverting_the_test"]["rho"] == pytest.approx(
            o["estimate"]["rho"] - p["percentile_5"], abs=2e-4
        )
        assert b["upper_95"]["rho"] == b["rho"]["percentile_95"]
        assert b["upper_95"]["design_effect"] == b["design_effect"]["percentile_95"]
        assert b["upper_95"]["effective_runs"] == b["effective_runs"]["percentile_95"]
        for u in (
            o["normal"]["upper_95"],
            p["upper_95_by_the_null_percentile"],
            p["upper_95_by_inverting_the_test"],
            b["upper_95"],
        ):
            deff = 1 + max(u["rho"], 0) * o["mean_shared_weight"]
            assert u["design_effect"] == pytest.approx(deff, abs=0.02)
            assert u["effective_runs"] == pytest.approx(o["runs"] / u["design_effect"], abs=0.3)
            assert u["wilson_lo"] == pytest.approx(
                post.wilson_lower(share, o["runs"] / u["design_effect"]), abs=5e-4
            )
            if "normal_limit_is_the_higher" in u:
                assert u["normal_limit_is_the_higher"] == (
                    o["normal"]["upper_95"]["design_effect"] > u["design_effect"]
                )
    m = t["misses"]
    for v in m["upper_95"].values():
        assert v["above_what_the_bound_bears"] == (
            v["design_effect"] > t["design_effect_the_bound_bears"]
        )
        assert v["wilson_lo_below_the_bar"] == (v["wilson_lo"] < t["bar"])
    effects = [v["design_effect"] for v in m["upper_95"].values()]
    assert m["normal_limit_is_the_highest"] == (m["upper_95"]["normal"]["design_effect"]
                                                == max(effects))  # fmt: skip
    assert m["normal_limit_is_the_lowest"] == (m["upper_95"]["normal"]["design_effect"]
                                               == min(effects))  # fmt: skip


def test_the_permutation_part_is_what_the_repository_gives(made):
    """Needs no run folder. Fewer bootstrap resamples than the artifact, so only what
    does not depend on them is compared."""
    confirm = _art("study5/confirm.json")
    bearable = _art("study5/posthoc.json")["dependence_between_runs"][
        "largest_design_effect_at_or_above_the_bar"
    ]
    pools = study5_runs.load_pools(study5_runs.POOLS_DIR)
    again = post.design_effect_tail(
        confirm, pools, bearable, _art("study5/posthoc3.json"), bootstraps=20
    )
    t = made["design_effect_tail"]
    for label in t["by_outcome"]:
        for part in ("estimate", "normal", "permutation"):
            assert again["by_outcome"][label][part] == t["by_outcome"][label][part]


# --- the artifact --------------------------------------------------------------------


def test_the_artifact_says_it_is_post_hoc(made):
    assert made["post_hoc"] is True
    assert made["note"].startswith("Post hoc") and "no registered criterion" in made["note"]
    assert "No verdict depends on it" in made["note"]
    for part in ("where_the_error_comes_from", "dependence_bounds", "design_effect_tail"):
        assert made[part]["post_hoc"] is True
    f = made["where_the_error_comes_from"]["from_the_run_folders"]
    assert "not a witness" in f["split"]
    assert "not a test" in f["by_fifth_of_a_session"]["interval_moved"]["reading"]


def test_nothing_frozen_is_written_by_the_script():
    source = (ROOT / "scripts" / "study5_posthoc4.py").read_text()
    assert source.count("write_text") == 1 and "args.out.write_text" in source


@pytest.mark.skipif(not (RUNS / "s5-s1-219").exists(), reason="the raw runs are a release asset")
def test_the_artifact_is_what_the_script_writes(tmp_path, made):
    post.main(["--out", str(tmp_path / "p.json")])
    assert json.loads((tmp_path / "p.json").read_text()) == made
