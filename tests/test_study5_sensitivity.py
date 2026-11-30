"""scripts/study5_sensitivity.py: intervals on a share by four methods, the runs set aside as
a tipping point, resampling within pools, paired comparisons and the intervals' slack.
Post hoc (D126). On small inputs, then against the artifact and the generated tables."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study5_sensitivity as post  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"


@pytest.fixture(scope="module")
def confirm() -> dict:
    return json.loads(CONFIRM.read_text())


@pytest.fixture(scope="module")
def made() -> dict:
    return json.loads(post.OUT.read_text())


@pytest.fixture(scope="module")
def again(confirm) -> dict:
    return post.summarise(confirm)


def _est(point, lo, hi, n, covers=None):
    covers = (lo <= n <= (math.inf if hi == "inf" else hi)) if covers is None else covers
    finite = point not in (None, "inf")
    return {
        "point": point,
        "lo": lo,
        "hi": hi,
        "covers": covers,
        "bounded": hi != "inf",
        "error": float(point) - n if finite else None,
    }


def _run(pool, n, **ests):
    return {"pool": pool, "actions": n, "condition": "s1", "estimates": ests}


# --- A. intervals on a share ---------------------------------------------------------


@pytest.mark.parametrize(("k", "n"), [(269, 277), (10, 277), (49, 51), (1, 7), (0, 5), (5, 5)])
def test_wilson_is_the_frozen_one_and_clopper_pearson_its_exact_bound(k, n):
    assert post.wilson(k, n) == pytest.approx(lib.wilson(k, n), abs=1e-12)
    lo, hi = post.clopper_pearson(k, n)
    assert lo == pytest.approx(lib.exact_lower(k, n), abs=1e-9)
    assert hi == pytest.approx(lib.exact_upper(k, n), abs=1e-9)


def test_clopper_pearson_at_the_ends_has_its_closed_form():
    assert post.clopper_pearson(0, 20) == pytest.approx((0.0, 1 - 0.025 ** (1 / 20)), abs=1e-9)
    assert post.clopper_pearson(20, 20) == pytest.approx((0.025 ** (1 / 20), 1.0), abs=1e-9)


def test_clopper_pearson_holds_its_level_and_contains_wilson_near_the_edge():
    lo, hi = post.clopper_pearson(269, 277)
    assert 1 - post.binom_cdf(268, 277, lo) == pytest.approx(0.025, abs=1e-9)
    assert post.binom_cdf(269, 277, hi) == pytest.approx(0.025, abs=1e-9)


def test_binom_cdf_sums_the_mass():
    assert post.binom_cdf(2, 4, 0.5) == pytest.approx(11 / 16)
    assert post.binom_cdf(-1, 4, 0.5) == 0.0
    assert post.binom_cdf(4, 4, 0.3) == 1.0


def test_agresti_coull_and_wald_by_hand():
    z = lib.Z
    lo, hi = post.wald(8, 10)
    assert (lo, hi) == pytest.approx((0.8 - z * math.sqrt(0.016), 1.0))
    nn, p = 10 + z * z, (8 + z * z / 2) / (10 + z * z)
    assert post.agresti_coull(8, 10)[0] == pytest.approx(p - z * math.sqrt(p * (1 - p) / nn))


def test_share_intervals_say_when_the_methods_part_at_the_bar():
    both = post.share_intervals(269, 277)
    assert both["methods_agree_on_the_bar"] and both["wilson"]["lo_at_or_above_bar"]
    split = post.share_intervals(49, 51)  # Wald's lower end is above 0.9, Wilson's is not
    assert not split["methods_agree_on_the_bar"]
    assert split["wald"]["lo_at_or_above_bar"] and not split["wilson"]["lo_at_or_above_bar"]


# --- B. the runs set aside ------------------------------------------------------------


def test_tipping_point_runs_from_all_covered_to_all_missed():
    t = post.tipping_point(269, 277, 300)
    assert len(t["rows"]) == 24
    assert (t["rows"][0]["covered"], t["rows"][-1]["covered"]) == (292, 269)
    for name in post.METHODS:
        los = [r[name + "_lo"] for r in t["rows"]]
        assert los == sorted(los, reverse=True)
        m = t["largest_m_at_or_above_bar"][name]
        assert t["rows"][m][name + "_lo"] >= 0.9 > t["rows"][m + 1][name + "_lo"]


def test_tipping_point_with_no_m_that_keeps_the_bar():
    t = post.tipping_point(5, 10, 12)
    assert set(t["largest_m_at_or_above_bar"].values()) == {None}


# --- C. resampling --------------------------------------------------------------------


def _toy_runs():
    return [
        _run("a", 100, x=_est(98.0, 95.0, 104.0, 100), u=_est(90, 90, "inf", 100)),
        _run("a", 100, x=_est(103.0, 101.0, 106.0, 100), u=_est(95, 95, "inf", 100)),
        _run("b", 50, x=_est("inf", 40.0, "inf", 50), u=_est(50, 50, "inf", 50)),
        _run("b", 50, x=_est(50.0, 49.0, 52.0, 50), u=_est(48, 48, "inf", 50)),
    ]


def test_columns_leave_out_what_is_not_finite():
    c = post.columns(_toy_runs(), "x")
    assert c["covers"].tolist() == [1.0, 0.0, 1.0, 1.0]
    assert np.isnan(c["error"][2]) and np.isnan(c["width"][2])
    assert c["error"][[0, 1, 3]].tolist() == [-2.0, 3.0, 0.0]
    assert c["width"][[0, 1, 3]].tolist() == [9.0, 5.0, 3.0]


def test_resampling_values_are_the_plain_statistics_and_draws_stay_in_their_pool():
    runs = _toy_runs()
    r = post.resampling(runs, ["x", "u"], draws=200, seed=1)
    x = r["estimators"]["x"]
    assert x["runs_with_a_finite_point"] == 3 and x["bounded"] == 3
    assert x["coverage"]["value"] == 0.75
    assert x["mean_error"]["value"] == pytest.approx(1 / 3, abs=1e-4)
    assert x["rmse"]["value"] == pytest.approx(math.sqrt(13 / 3), abs=1e-4)
    assert x["leave_one_pool_out"]["a"]["coverage"] == 1.0
    assert x["leave_one_run_out"]["coverage"] == {"min": 0.6667, "max": 1.0}
    assert r["estimators"]["u"]["mean_width_bounded"]["value"] is None
    idx = post.stratified_draws(post.pool_index(runs), 50, 3)
    assert idx.shape == (50, 4)
    assert set(idx[:, :2].ravel()) <= {0, 1} and set(idx[:, 2:].ravel()) <= {2, 3}
    assert r == post.resampling(runs, ["x", "u"], draws=200, seed=1)


# --- D. paired ------------------------------------------------------------------------


def test_exact_two_sided_p_and_holm():
    assert post.two_sided_binomial_half(0, 5) == pytest.approx(2 / 32)
    assert post.two_sided_binomial_half(2, 4) == 1.0
    assert post.two_sided_binomial_half(0, 0) == 1.0
    h = post.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert h == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


def test_paired_counts_discordant_runs_and_who_is_closer():
    d = post.paired(_toy_runs(), "x", ["u"], draws=100, seed=2)["against"]["u"]
    assert d["coverage"]["only_other_covers"] == 1 and d["coverage"]["only_primary_covers"] == 0
    assert d["coverage"]["both_cover"] == 3
    a = d["abs_error"]
    assert a["runs_both_have_a_finite_point"] == 3
    assert (a["primary_closer"], a["other_closer"], a["ties"]) == (3, 0, 0)
    assert a["mean_difference"] == pytest.approx((2 - 10 + 3 - 5 + 0 - 2) / 3, abs=1e-4)


# --- E. slack -------------------------------------------------------------------------


def test_required_scale_is_the_miss_over_the_reach_on_its_side():
    assert post.required_scale(_est(100.0, 90.0, 110.0, 105), 105) == pytest.approx(0.5)
    assert post.required_scale(_est(100.0, 90.0, 110.0, 80), 80) == pytest.approx(2.0)
    assert post.required_scale(_est(100.0, 90.0, 110.0, 100), 100) == 0.0
    assert post.required_scale(_est(100.0, 90.0, "inf", 500), 500) == 0.0


def test_required_scale_where_there_is_nothing_to_scale_follows_the_record():
    assert post.required_scale(_est("inf", 90.0, "inf", 95), 95) == 0.0
    assert post.required_scale(_est("inf", 90.0, "inf", 80), 80) == math.inf
    outside = _est(120.0, 90.0, 110.0, 100)  # a point outside its own interval
    assert post.nothing_to_scale(outside) and post.required_scale(outside, 100) == 0.0
    assert post.required_scale(_est(100, 100, 100, 104), 104) == math.inf


def test_required_scale_never_contradicts_the_record_at_one():
    # A miss by less than the record's rounding: the ends as rounded hold the count.
    e = {"point": 209.0, "lo": 209.0, "hi": 209.0, "covers": False, "error": 5e-11}
    assert post.required_scale(e, 209) == post.JUST_OVER_ONE
    # Covered with the count at an end; the rounded point would give a factor over 1.
    e = {"point": 325.389, "lo": 324.0, "hi": 330.0, "covers": True, "error": 1.3894736842}
    assert post.required_scale(e, 324) <= 1.0


# --- the artifact ---------------------------------------------------------------------


def test_the_artifact_is_what_the_script_gives(made, again):
    assert made == json.loads(json.dumps(again))


def test_the_tables_are_what_the_script_writes(made):
    assert post.DOC.read_text() == post.render(made)


def test_the_artifact_says_it_is_post_hoc_and_what_it_read(made, confirm):
    assert made["post_hoc"] is True and "D126" in made["note"]
    assert made["source"] == "artifacts/study5/confirm.json"
    assert made["source_commit"] == confirm["summarised_at"]["commit"]
    doc = post.DOC.read_text()
    assert "post hoc" in doc.splitlines()[0] and "D126" in doc
    assert "Every table here is post hoc" in doc


def test_the_artifact_agrees_with_the_registered_analysis(made, confirm):
    for cond in post.STRESSED:
        reg = confirm["by_condition"][cond]["estimators"]
        for name, e in made["interval_methods"][cond].items():
            assert (e["covered"], e["runs"]) == (reg[name]["covered"], reg[name]["runs"])
            assert e["wilson"]["lo"] == pytest.approx(reg[name]["wilson_lo"], abs=1e-4)
            assert e["wilson"]["hi"] == pytest.approx(reg[name]["wilson_hi"], abs=1e-4)
        for name, s in made["interval_slack"][cond]["estimators"].items():
            assert s["agrees_with_the_record"] and s["covered_at_1"] == reg[name]["covered"]
            assert s["coverage_at_scale"]["1.0"] == pytest.approx(reg[name]["coverage"], abs=1e-4)
    reg = confirm["by_condition"]["s1"]["estimators"]
    for name, e in made["resampling"]["estimators"].items():
        assert e["runs_with_a_finite_point"] == reg[name]["runs_with_a_point"]
        assert e["mean_error"]["value"] == pytest.approx(reg[name]["mean_error"], abs=1e-3)
        assert e["median_abs_error"]["value"] == pytest.approx(
            reg[name]["median_abs_error"], abs=1e-3
        )
        for stat in ("coverage", "mean_error", "rmse"):
            assert e[stat]["lo_2_5"] <= e[stat]["value"] <= e[stat]["hi_97_5"]


def test_the_tipping_point_is_on_the_registered_counts(made, confirm):
    t = made["runs_set_aside"]
    aside = sum(r["condition"] == "s1" for r in confirm["runs_set_aside"])
    assert (t["planned"], t["tested"], t["set_aside"]) == (300, 300 - aside, aside)
    prim = confirm["by_condition"]["s1"]["estimators"][post.PRIMARY]
    assert t["covered_in_test"] == prim["covered"]
    assert t["rows"][-1]["covered"] == prim["covered"]
    assert t["rows"][-1]["wilson_lo"] == pytest.approx(
        lib.wilson(prim["covered"], 300)[0], abs=1e-4
    )


def test_the_floors_are_in_every_table_of_estimators(made):
    tables = [made["resampling"]["estimators"], made["paired"]["against"]]
    tables += [made["interval_methods"][c] for c in post.STRESSED]
    tables += [made["interval_slack"][c]["estimators"] for c in post.STRESSED]
    for t in tables:
        assert set(lib.FLOORS) <= set(t)


def test_the_paired_table_matches_the_registered_pairing_where_they_meet(made, confirm):
    """The registered P2 counts a strict win over seq_gap_tail; so does `primary_closer`."""
    reg = confirm["by_condition"]["s1"]["paired"][post.PRIMARY]["seq_gap_tail"]
    a = made["paired"]["against"]["seq_gap_tail"]["abs_error"]
    assert a["primary_closer"] == reg["wins"] and a["ties"] == reg["ties"]


def test_the_script_writes_two_files_and_no_sealed_one(tmp_path):
    before = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    out, doc = tmp_path / "o.json", tmp_path / "d.md"
    post.main(["--out", str(out), "--doc", str(doc), "--draws", "50"])
    after = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    assert before == after
    assert json.loads(out.read_text())["resampling"]["draws"] == 50
    assert doc.read_text().startswith("# Study 5")
