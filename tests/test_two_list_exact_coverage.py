"""scripts/two_list_exact_coverage.py: exact coverage of the two-list interval (D183)."""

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

import two_list_exact_coverage as tl  # noqa: E402

from lacuna.estimators import sa_hom  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ARTIFACT.read_text())


def _brute(n_true: int, p1: float, p2: float) -> float:
    """Coverage of `sa_hom.sa_hom` itself, every table listed, nothing vectorised."""
    probs = [(1 - p1) * (1 - p2), p1 * (1 - p2), (1 - p1) * p2, p1 * p2]
    total = 0.0
    for m in range(n_true + 1):
        for a in range(n_true - m + 1):
            for b in range(n_true - m - a + 1):
                z = n_true - a - b - m
                if a + b + m == 0:
                    continue
                t = np.zeros(8, dtype=np.int64)
                t[3], t[4], t[7] = a, b, m
                e = sa_hom.sa_hom(t, ())
                if e.covers(n_true):
                    lp = (
                        math.lgamma(n_true + 1)
                        - sum(math.lgamma(k + 1) for k in (a, b, m, z))
                        + sum(k * math.log(p) for k, p in zip((z, a, b, m), probs, strict=True))
                    )
                    total += math.exp(lp)
    return total


def test_the_listing_is_the_library_on_every_table_of_a_small_count():
    got = tl.exact(7, 0.8, 0.6)
    assert got["ll_sa_hom"]["coverage"] == pytest.approx(_brute(7, 0.8, 0.6), abs=2e-6)
    assert got["total_mass_error"] < 1e-12
    for e in tl.ESTIMATORS:
        v = got[e]
        parts = v["coverage"] + v["ends_below_the_true_count"] + v["starts_above_the_true_count"]
        assert parts == pytest.approx(1.0, abs=1e-5)


def test_the_recorded_comparison_with_the_library_found_no_difference(art):
    v = art["validation"]
    assert v["verdicts_that_differ"] == []
    assert all(n > 0 for n in v["verdicts_compared"].values())
    assert v["tables_with_an_empty_overlap"] > 0
    for part in ("curve", "grid"):
        for row in art[part]["rows"]:
            for e in tl.ESTIMATORS:
                assert row[e]["undecided_mass"] < 1e-9


def test_pins_page_and_part_one_hold(art):
    assert tl.cheap_check(art) == []


def test_part_one_is_read_from_the_sealed_record_and_not_the_ledger(art):
    w = art["study5"]["world"]
    confirm = json.loads(tl.CONFIRM.read_text())
    block = confirm["by_condition"]["s1"]["estimators"]["ll_sa_hom"]
    assert w["observed"]["ll_sa_hom"]["covered"] == block["covered"]
    assert w["runs"] == block["runs"]
    # A dispersion floored at 1 can only widen the interval.
    at = art["study5"]["exact"]
    assert at["phi_median"]["ll_sa_hom"]["coverage"] >= at["phi_1"]["ll_sa_hom"]["coverage"]


def test_the_simulator_rows_are_the_independent_scenarios_and_agree_with_the_draws(art):
    rows = {r["scenario"]: r for r in art["sim_anchor"]}
    assert not rows["l0_heterogeneous"]["independent"]
    assert not rows["l2_env_blind"]["independent"]
    assert rows["l0_independent"]["independent"]
    for r in rows.values():
        if r["independent"]:
            # A sweep of 500 draws is within four of its standard errors of the truth.
            assert abs(r["simulated_minus_exact_in_mcse"]) < 4


def test_fresh_draws_with_the_library_agree_with_the_listing(art):
    fd = art["fresh_draws"]
    independent = [r["scenario"] for r in art["sim_anchor"] if r["independent"]]
    assert [r["scenario"] for r in fd["rows"]] == independent
    assert fd["reps"] >= 2000
    for r in fd["rows"]:
        assert r["coverage"] == pytest.approx(r["covered"] / fd["reps"], abs=5e-5)
        assert abs(r["drawn_minus_exact_in_mcse"]) < 4, r


def test_the_summaries_are_the_rows(art):
    rows = [r for r in art["sim_anchor"] if r["independent"]]
    ss = art["sim_anchor_summary"]
    assert ss["independent"] == len(rows)
    assert ss["exact_below_the_bar"] == [
        r["scenario"] for r in rows if r["exact"]["coverage"] < art["bar"]
    ]
    assert ss["simulated_below_the_bar"] == [
        r["scenario"] for r in rows if r["simulated_coverage"] < art["bar"]
    ]
    for v in art["study5"]["exact"]["against_the_runs"].values():
        lo, hi = v["wilson"]
        want = "below" if v["exact"] < lo else "above" if v["exact"] > hi else "inside"
        assert v["where"] == want
    w = art["study5"]["world"]
    span = art["study5"]["exact"]["every_count_of_the_runs"]
    assert span["ll_sa_hom"]["counts"] == w["n_max"] - w["n_min"] + 1
    at = art["study5"]["exact"]["phi_1"]
    for e in tl.ESTIMATORS:
        assert span[e]["min"] <= at[e]["coverage"] <= span[e]["max"]


def test_the_artifact_and_page_are_outside_the_sealed_directory():
    assert "study5" not in ARTIFACT.relative_to(ROOT / "artifacts").parts[0]
    text = (ROOT / "scripts" / "two_list_exact_coverage.py").read_text()
    assert "study5_lib" not in text and "study5_posthoc3" not in text


# --- D194: the README and docs/SIM-FINDINGS.md say what the record found, in words ---


def test_the_readme_and_the_simulator_page_say_what_the_record_found(art):
    """The two sentences carry no figure (the README's Status figures are the card's), so
    each word of them that counts something is held to the record here."""
    readme = " ".join((ROOT / "README.md").read_text().split())
    status = readme.split("## Status", 1)[1].split("## Quickstart", 1)[0]
    assert "is not a nominal interval doing better than nominal (D183, post hoc" in status
    assert "docs/TWO-LIST-EXACT-COVERAGE.md" in status

    world = art["study5"]["world"]
    # "Every scored run ... had its cutoff widened by a dispersion above one".
    assert "Every scored run of the primary condition" in status
    assert world["condition"] == "s1" and world["phi_runs_at_1"] == 0
    # "covers under its nominal level at every true count tried".
    assert "under its nominal level at every true count tried" in status
    curve = art["curve"]["summary"]["ll_sa_hom"]
    assert curve["below_nominal"] == curve["cells"] > 0
    assert art["study5"]["exact"]["phi_1"]["ll_sa_hom"]["coverage"] < art["nominal"]
    # "under the bar, exactly, in one of the scenarios where its assumption holds, though
    # the sweep's estimate there was over it".
    assert "under the bar, exactly, in one of the scenarios" in status
    summary = art["sim_anchor_summary"]
    assert len(summary["exact_below_the_bar"]) == 1
    assert summary["simulated_below_the_bar"] == []
    # "its misses there are almost all intervals that end below the true count".
    assert "its misses there are almost all intervals that end below the true count" in status
    low = next(r for r in art["sim_anchor"] if r["scenario"] == summary["exact_below_the_bar"][0])
    assert (
        low["exact"]["ends_below_the_true_count"]
        > 100 * low["exact"]["starts_above_the_true_count"]
    )
    assert art["curve"]["summary"]["anchor_g1"]["more_mass_below_than_above"] == curve["cells"]

    # Point 5 of docs/SIM-FINDINGS.md: the branch that wrote this test added one line of
    # words there. In the integrated tree the whole of point 5 is the block that
    # scripts/two_list_exact_surface.py writes from the same record (D192), figure for
    # figure, and tests/test_two_list_exact_surface.py holds it; the line would have said
    # the same a third time and was not merged (D196). What it said is asked of the block.
    page = (ROOT / "docs" / "SIM-FINDINGS.md").read_text()
    block = page.split("<!-- two-list-exact:begin", 1)[1].split("<!-- two-list-exact:end -->", 1)[0]
    assert summary["exact_below_nominal"] == summary["independent"]
    n = summary["independent"]
    assert f"under the nominal 0.95 in {n} of the {n}" in block
    assert f"under the bar of 0.90 in 1 (`{summary['exact_below_the_bar'][0]}`)" in block
    assert "so the item stays open" in block


def test_the_paper_is_said_not_to_carry_it_only_while_it_does_not():
    """The README says the paper does not say this yet. The paper would have to name the
    interval's own model or the listing to say it; while it names neither, the sentence
    stands, and when it does the sentence must go."""
    readme = " ".join((ROOT / "README.md").read_text().split())
    tex = " ".join((ROOT / "paper" / "lacuna-v1.tex").read_text().split())
    says_absent = "The paper's text does not say this yet." in readme
    in_paper = bool(re.search(r"(?i)exact coverage|its own model|anchor\\_g1", tex))
    assert says_absent != in_paper, "the README's sentence on the paper is out of date"
