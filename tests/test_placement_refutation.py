"""scripts/placement_refutation.py: the placement design attacked on made-up runs (D157).

What is held: the committed artifact and the generated half of the page are what the
script gives; nothing is registered or run and no study is read; each thing the
hand-written half and the design say came out is what the artifact holds; and the
arithmetic of PL-B's floor is right by enumeration.
"""

from __future__ import annotations

import itertools
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_dataset as build  # noqa: E402
import placement_design as pd  # noqa: E402
import placement_refutation as pr  # noqa: E402
import validate_dataset as gate  # noqa: E402

NAME = "placement/refutation.json"


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(pr.OUT.read_text())


# The committed files ----------------------------------------------------------------


def test_the_artifact_and_the_generated_half_are_what_the_script_gives():
    built = pr.build()
    assert pr.OUT.read_text() == json.dumps(built, indent=1) + "\n"
    assert pr.DOC.read_text() == pr.with_block(pr.DOC.read_text(), pr.render(built))


def test_nothing_is_registered_or_run_and_no_study_is_read(committed):
    assert committed["registered"] is False and committed["runs_of_the_experiment"] == 0
    assert committed["studies_read"] == []
    assert list(committed["inputs_sha256"]) == ["scripts/placement_design.py"]
    assert "Not registered" in committed["note"] and "no study is read" in committed["note"]
    assert not pd.REGISTERED.exists() and not pd.PREREG.exists()
    source = Path(pr.__file__).read_text()
    # The container tool's name is split, as in tests/test_placement_design.py.
    container = "dock" + "er"
    for word in ("subprocess", "rig_run", container, "openai", "requests", "urllib", "httpx"):
        assert word not in source, word
    # It opens no artifact of any study: the one file it reads is the design's script.
    for word in ("confirm.json", "artifacts/study", "CONFIRM", "posthoc"):
        assert word not in source, word
    assert "study5" not in source and "study6" not in source


def test_the_artifact_is_placed_as_not_shipped_in_both_scripts():
    assert NAME in build.NOT_SHIPPED and NAME in gate.NOT_SHIPPED
    assert NAME not in build.SHIPPED_RESULTS and NAME not in gate.SHIPPED_RESULTS
    assert "D157" in build.NOT_SHIPPED[NAME] and "in the code repository" in build.NOT_SHIPPED[NAME]
    build.check_results_accounted(ROOT / "artifacts")


def test_the_hand_written_half_states_no_measured_number():
    head = pr.DOC.read_text().split(pr.BEGIN)[0]
    # A decimal in the hand-written half is a level the design defines, never a reading.
    assert set(re.findall(r"\d+\.\d+", head)) <= {"0.025"}
    assert "no study is read" in head and "not a registration" in head
    for name in ("PD11", "PD12", "PD13"):
        assert name in head and name in pd.OWNER_DECISIONS
    design = pd.DOC.read_text().split(pd.BEGIN)[0]
    assert "docs/PLACEMENT-REFUTATION.md" in design and "D157" in design


# What the page says came out, held to the artifact -----------------------------------


def _over(rate: dict, se: float) -> bool:
    return rate["rate"] > pr.LEVEL + 3 * se


def test_what_broke_is_what_the_page_says_broke(committed):
    assert committed["what_broke"] == {
        "sign_flips_pass_above_the_level_with_expected_difference_zero": True,
        "sign_flips_pass_above_the_level_with_expected_difference_below_zero": True,
        "sign_flips_hold_the_level_on_the_symmetric_control": True,
        "an_interval_that_knows_only_the_dose_level_is_placed_as_designed_in_most_studies": True,
        "the_same_interval_passes_PL-C_within_level_above_the_level": False,
        "the_same_interval_passes_PL-A_within_level_above_the_level": True,
        "an_interval_that_knows_nothing_passes_PL-B_in_most_studies": True,
        "an_interval_that_follows_the_run_is_placed_with_the_clauses_within_level_in_most": True,
        "the_width_only_interval_never_passes_PL-B": True,
        "flipping_runs_passes_above_the_level_when_runs_share_a_part": True,
        "flipping_clusters_holds_the_level_everywhere": True,
        "flipping_runs_holds_the_level_when_runs_share_nothing": True,
    }
    assert committed["what_broke"] == pr.what_broke(committed)


def test_the_sign_flips_pass_wherever_a_study_with_no_loss_is_likely(committed):
    asym = committed["asymmetric_null"]
    se = asym["monte_carlo_se_at_the_level"]
    for r in asym["rows"]:
        assert r["expected_difference_times_one_in"] <= 0
        # A study with no loss in it has every difference for the interval and passes.
        assert r["reads_pass"]["passes"] >= r["studies_with_no_loss_in_them"]
        if r["chance_of_no_loss_by_arithmetic"] >= 0.1:
            assert _over(r["reads_pass"], se), r
        assert r["chance_of_no_loss_by_arithmetic"] == round(
            (1 - 1 / r["loss_one_run_in"]) ** r["runs"], 4
        )
    assert {r["expected_difference_times_one_in"] == 0 for r in asym["rows"]} == {True, False}


def test_an_all_positive_study_passes_and_a_rare_loss_makes_the_mean_zero():
    rng = np.random.RandomState(0)
    assert pd.reading(*pd.sign_flip(np.ones(100), rng, pr.DRAWS)) == "pass"
    d = np.array([1.0] * 99 + [-99.0])
    assert d.mean() == 0.0
    assert pd.reading(*pd.sign_flip(d, rng, pr.DRAWS)) == "not shown"


def test_the_floor_of_pl_b_is_right_by_enumeration(committed):
    def enumerated(k: int, against: int) -> float:
        d = np.array([1.0] * (k - against) + [-1.0] * against)
        sums = [float(np.dot(s, d)) for s in itertools.product((1.0, -1.0), repeat=k)]
        return sum(s >= d.sum() for s in sums) / len(sums)

    for row in committed["pl_b_floor"]["fewest_differing_runs"]:
        j, k = row["of_which_for_the_placebo"], row["fewest_runs_that_differ"]
        assert enumerated(k, j) == pr.exact_p(k, j) <= pr.LEVEL < pr.exact_p(k - 1, j)
        assert row["exact_p_there"] == round(pr.exact_p(k, j), 5)
    first = committed["pl_b_floor"]["fewest_differing_runs"][0]
    assert first["of_which_for_the_placebo"] == 0
    k0 = first["fewest_runs_that_differ"]
    assert 2.0**-k0 <= pr.LEVEL < 2.0 ** -(k0 - 1)
    # Sizes do not matter when every differing run is for the interval, and zeros do not move it.
    rng = np.random.RandomState(1)
    few = np.concatenate([rng.randint(1, 500, k0 - 1).astype(float), np.zeros(300)])
    assert pd.reading(*pd.sign_flip(few, rng, 9999)) == "not shown"
    assert pd.reading(*pd.sign_flip(-few, rng, 9999)) == "not shown"
    need = committed["pl_b_floor"]["runs_needed"]
    assert need["differing_runs_needed"] == k0
    runs = [r["fewest_runs"] for r in need["rows"]]
    assert runs == sorted(runs, reverse=True)  # the seldomer a run differs, the more runs
    for r in need["rows"]:
        n, rate = r["fewest_runs"], r["chance_a_run_differs"]
        assert (
            pr.chance_at_least(n, rate, k0) >= need["chance"] > pr.chance_at_least(n - 1, rate, k0)
        )


def test_the_dose_alone_is_placed_as_designed_and_not_by_the_permutation_within_level(committed):
    dose = committed["dose_only"]
    by = {r["interval"]: r for r in dose["rows"]}
    assert list(by) == list(pr.INTERVALS)
    know = by["knows the dose level"]
    for clause in ("PL-A", "PL-B", "PL-C"):
        assert know["reads_pass"][clause]["rate"] > 0.5, clause
    # Exactly, not on average: an interval that is the same for every run of a level is
    # unchanged by a move inside the level.
    assert know["reads_pass"]["PL-C within level"]["passes"] == 0
    assert by["knows nothing"]["reads_pass"]["PL-C"]["passes"] == 0
    assert by["knows nothing"]["placed_as_designed"]["passes"] == 0
    # Setting the constant placebo inside a level does not close the gap.
    assert _over(know["reads_pass"]["PL-A within level"], dose["monte_carlo_se_at_the_level"])
    follows = by["follows the run"]
    assert all(v["rate"] > 0.5 for v in follows["reads_pass"].values())
    width = by["width follows the run, starts at the union"]
    assert {c for c, v in width["reads_pass"].items() if v["passes"] == 0} == {"PL-B"}
    assert dose["fewest_calibration_runs_in_a_dose_level"] >= pd.MIN_CALIBRATION


def test_a_move_inside_a_level_leaves_a_dose_only_interval_where_it_was():
    rng = np.random.RandomState(2)
    w = pr.dose_world(rng, 240)
    a, b = pr.intervals(w, pr.oracle())["knows the dose level"]
    cells = [f"{p}|{lv}" for p, lv in zip(w["pool"], w["level"], strict=True)]
    inside = pd.transplant(a, b, w["h"], cells, rng, 99)
    assert inside["made"] == pytest.approx(inside["moved_mean"]) and inside["p_lower"] == 1.0
    across = pd.transplant(a, b, w["h"], w["pool"], rng, 99)
    assert across["made"] < across["moved_mean"] and across["p_lower"] == 0.01
    # The made-up interval reads the dealt level and no hidden count.
    again = pr.intervals({**w, "h": w["h"] * 0}, pr.oracle())["knows the dose level"]
    assert (again[0] == a).all() and (again[1] == b).all()


def test_flipping_runs_fails_and_flipping_clusters_holds_when_runs_share_a_part(committed):
    clus = committed["clusters"]
    se = clus["monte_carlo_se_at_the_level"]
    for r in clus["rows"]:
        assert not _over(r["reads_pass_flipping_clusters"], se), r
        if r["runs_in_a_cluster"] == 1 or r["shared_spread"] == 0:
            assert not _over(r["reads_pass_flipping_runs"], se), r
    worst = max(clus["rows"], key=lambda r: r["reads_pass_flipping_runs"]["rate"])
    assert worst["runs_in_a_cluster"] == max(pr.CLUSTER_SIZES) and _over(
        worst["reads_pass_flipping_runs"], se
    )
