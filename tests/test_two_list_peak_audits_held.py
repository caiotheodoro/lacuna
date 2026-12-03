"""scripts/two_list_peak_audits_held.py: D233 and D234 held to each other and to a third
reading that uses neither audit's code (D239)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_peak_audits_held as held  # noqa: E402

from lacuna.estimators import loglinear  # noqa: E402


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(held.OUT.read_text())


def test_the_quick_check_passes_on_the_committed_record_and_page(art):
    assert held.quick_check(art) == []


def test_the_page_is_the_records_and_says_post_hoc(art):
    text = held.PAGE.read_text()
    assert text == held.page(art)
    assert f"Post hoc ({held.DECISION})" in text and "no verdict depends on it" in text
    assert "It does not ask the library" in text
    assert "## What this does and does not show" in text


def test_the_script_imports_neither_audit_nor_d183s_script():
    source = Path(held.__file__).read_text()
    for name in ("two_list_exact_peak_audit", "two_list_profile_peak_audit"):
        assert f"import {name}" not in source
    assert "import two_list_exact_coverage" not in source
    assert not hasattr(held, "climb")


def test_the_two_audits_agree_wherever_both_hold_a_figure(art):
    c = art["cross"]
    assert len(c["tables_moved"]) >= 12 and c["tables_moved_rows_unequal"] == []
    assert all(r["d233"] == r["d234"] for r in c["furthest_top"])
    assert all(
        r["d233_tables_with_an_overlap"] == r["d234_tables_with_an_action_in_both_lists"]
        for r in c["furthest_top"]
    )
    assert all(r["d233"] == r["d234"] for r in c["probability_of_the_moved_tables_at_study5"])
    m = c["coverage_figures_moved"]
    assert (
        m["d233_figures_the_library_puts_lower_at_six_places"]
        == m["d234_coverage_leaves_of_d183_moved"]
    )
    assert m["d233_figures_the_library_puts_higher"] == m["d234_coverage_leaves_that_rise"] == 0
    assert c["largest_move"]["d233"] == c["largest_move"]["d234"]


def test_where_the_audits_corrected_figures_differ_it_is_one_millionth_and_listed(art):
    """D233 subtracts from a figure D183 had rounded and rounds again; D234 sums and rounds
    once. The record names each leaf; none is further apart than the last place."""
    apart = art["cross"]["leaves_apart_at_six_places"]
    assert all(r["apart_at_six_places"] <= 1e-6 + 1e-12 for r in apart)
    # the sum made here sides with the audit that rounds once, on each such leaf
    by_row = {(w["part"], w["row"]): w for w in art["worlds"]}
    for r in apart:
        part, _, i, e, field = r["leaf"].split("/")
        assert field == "coverage"
        assert by_row[(part, int(i))]["corrected"][e] == r["d234_corrected"]


def test_no_profile_rises_again_and_every_count_is_the_audits(art):
    counts = art["whole"]["counts"]
    assert counts[-1]["n"] == art["largest_count_reached"]
    assert all(r["profiles_that_rise_again_after_falling"] == 0 for r in counts)
    assert all(r["top_above_the_five_counts"] == 0 for r in counts)
    h = art["held"]
    assert h["counts_unequal_at"] == [] and h["tables_moved_rows_unequal"] == []
    both = [r for r in h["tables_moved"] if r["d233"] is not None and r["d234"] is not None]
    reached = art["largest_count_reached"]
    assert len(both) == sum(r["n"] <= reached for r in art["cross"]["tables_moved"])
    moved = art["whole"]["moved"]
    assert all(r["listing_covers"] == r["tables"] for r in moved)
    assert all(r["within_the_knife"] == 0 for r in moved)


def test_the_listed_coverage_summed_here_is_d183s_and_the_corrected_is_never_above(art):
    f = art["held"]["figures"]
    assert f["listed_here_and_d183_apart_at_six_places"] == 0
    assert f["corrected_above_listed_here"] == 0
    assert f["largest_such_gap_corrected"] <= 1e-6 + 1e-12
    assert f["corrected_here_and_d233_apart_at_six_places"] == len(art["held"]["figures_apart"])
    # what is not decided here cannot reach the sixth place
    assert f["largest_mass_within_the_knife"] + f["largest_mass_past_the_cap"] < 5e-7
    assert f["largest_total_mass_error"] < 1e-9
    listed = json.loads(held.D183.read_text())
    assert f["worlds"] == len(held._worlds(listed, art["largest_count_reached"]))


def test_the_arithmetic_is_the_profile_one_table_at_a_time():
    """`whole` on every table of at most 9 actions, against a loop with `math.lgamma`."""
    n_true, phi = 9, 1.0
    w = held.whole(n_true, [(n_true, phi)], [], lambda *_: None)

    def ll(x, n, na, nb):
        xlx = lambda v: v * math.log(v) if v else 0.0  # noqa: E731
        return math.lgamma(x + 1) - math.lgamma(x - n + 1) + xlx(x - na) + xlx(x - nb) - 2 * xlx(x)

    tables = outside = moved = 0
    for m in range(1, n_true + 1):
        for a in range(n_true - m + 1):
            for b in range(n_true - m - a + 1):
                n = a + b + m
                cap = loglinear.CAP_RATIO * n
                xs = range(n, cap + 1)
                top = max(ll(x, n, a + m, b + m) for x in xs)
                start = min(max(round(n + a * b / m), n), cap)
                five = max(ll(min(max(start + d, n), cap), n, a + m, b + m) for d in held.WINDOW)
                tables += 1
                outside += top > five
                at = ll(n_true, n, a + m, b + m)
                cut = loglinear.CHI2_1_95 * phi / 2
                moved += (at >= five - cut) != (at >= top - cut)
    last = w["counts"][-1]
    assert last["tables_with_an_action_in_both_lists"] == tables
    assert last["top_outside_the_five_counts"] == outside
    assert w["moved"][0]["tables"] == moved


def test_a_changed_leaf_is_named(art):
    other = json.loads(json.dumps(art["cross"]))
    other["largest_move"]["d234"] += 1e-5
    assert held.differences(art["cross"], other) != []
    assert held.differences(art["cross"], art["cross"]) == []
