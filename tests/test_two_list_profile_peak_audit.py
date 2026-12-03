"""scripts/two_list_profile_peak_audit.py: the top of the profile in D183's listing (D234)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_blocks_mnar as bm  # noqa: E402
import two_list_exact_coverage as tl  # noqa: E402
import two_list_profile_peak_audit as pa  # noqa: E402

from lacuna.estimators import bounds, loglinear  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "two-list-profile-peak-audit.json"
SMALL = 30


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ARTIFACT.read_text())


@pytest.fixture(scope="module")
def look() -> tl.Lookup:
    return tl.Lookup(loglinear.CAP_RATIO * SMALL + 3)


def test_the_quick_check_passes_on_the_committed_record():
    assert pa.cheap_check(json.loads(ARTIFACT.read_text())) == []


def test_the_walk_finds_the_top_over_every_whole_count(look):
    c = pa.cause(14, look, brute=True)
    b = c["every_whole_count_to_the_cap"]
    assert b["tables"] == c["tables_with_an_action_in_both_lists"] > 0
    assert b["profiles_with_more_than_one_peak"] == 0
    assert b["tables_where_the_walk_is_not_the_top"] == 0
    # the five counts do miss the top, and always from above
    assert c["top_outside_the_five_counts"] > 0 and c["top_above_the_five_counts"] == 0


def test_the_four_tables_of_d222_are_found_and_the_library_sides_with_the_walk(look):
    ts = pa.differing(SMALL, 1.0, look)
    assert sorted((t["a"], t["b"], t["m"]) for t in ts) == [
        (2, 25, 3),
        (7, 12, 1),
        (12, 7, 1),
        (25, 2, 3),
    ]
    for t in ts:
        assert t["listing_covers"] and not t["corrected_covers"]
        arr = np.zeros(8, dtype=np.int64)
        arr[3], arr[4], arr[7] = t["a"], t["b"], t["m"]
        e = bounds.anchor_bounds(arr, 1.0)
        assert not e.covers(SMALL) and e.lo > SMALL
        # the library's own search stops where the walk does
        prof = bounds._psi_profile(bounds.anchor_table(arr), 1.0)
        mle, _ = prof.maximise(t["estimate"])
        assert mle == t["top_of_the_profile"] != t["best_of_the_five_counts"]
    lib = pa.library_says(SMALL, 1.0, ts)
    assert lib["verdicts_agreeing_with_the_corrected_listing"] == 2 * len(ts)
    assert lib["verdicts_agreeing_with_d183s_listing"] == 0


def test_the_corrected_listing_is_d183s_wherever_no_table_differs(look):
    """At 12 actions, D183's own count of comparison, the two listings are one."""
    assert pa.differing(12, 1.0, look) == [] and pa.differing(12, 1.75, look) == []
    for m in range(13):
        _, _, valid, old = tl.verdicts(12, m, 1.0, look)
        _, _, _, new = pa.corrected_verdicts(12, m, 1.0, look)
        for e in tl.ESTIMATORS:
            for x, y in zip(old[e][:2], new[e][:2], strict=True):
                assert np.array_equal(np.asarray(x) & valid, np.asarray(y) & valid)


def test_the_corrected_listing_moves_only_the_tables_named(look):
    named = {(t["a"], t["b"], t["m"]) for t in pa.differing(SMALL, 1.0, look)}
    seen = set()
    for m in range(1, SMALL + 1):
        a0, b0, valid, old = tl.verdicts(SMALL, m, 1.0, look)
        _, _, _, new = pa.corrected_verdicts(SMALL, m, 1.0, look)
        assert all(
            np.array_equal(x, y) for x, y in zip(old["chapman"], new["chapman"], strict=True)
        )
        cov_old, cov_new = np.asarray(old["anchor_g1"][0]), np.asarray(new["anchor_g1"][0])
        for i, j in zip(*np.nonzero(valid & (cov_old != cov_new)), strict=True):
            seen.add((int(a0[i, 0]), int(b0[0, j]), m))
            assert cov_old[i, j] and not cov_new[i, j]
    assert seen == named


def test_d210s_copy_is_corrected_to_the_same_verdicts(look):
    for m in (1, 3, 9):
        a0, b0, valid, grid = pa.corrected_verdicts(SMALL, m, 1.0, look)
        a, b = np.where(valid, a0, 0), np.where(valid, b0, 0)
        flat = pa.corrected_verdict_tables(SMALL, a, b, np.full(a.shape, m), 1.0, look)
        for e in bm.ESTIMATORS:
            for x, y in zip(grid[e], flat[e], strict=True):
                assert np.array_equal(np.asarray(x) & valid, np.asarray(y) & valid)


def test_nothing_is_swapped_once_the_block_ends():
    before = (tl.verdicts, bm.verdict_tables)
    with pa.swapped([(tl, "verdicts", pa.corrected_verdicts)]):
        assert tl.verdicts is pa.corrected_verdicts
    assert (tl.verdicts, bm.verdict_tables) == before == (pa._LISTING, pa._LISTING_TABLES)


def test_the_copy_of_the_cards_cells_is_the_cards():
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())["two_list_exact"]
    mine = pa.card_cells(pa._on_file("D183"))
    s5 = card["study5_primary_condition"]
    assert mine["ll_sa_hom_at_dispersion_1"] == s5["ll_sa_hom_at_dispersion_1"]
    assert mine["ll_sa_hom_at_the_median_dispersion"] == s5["ll_sa_hom_at_the_median_dispersion"]
    for part in ("same_rates_other_counts", "grid_chosen_after_the_results"):
        assert mine[part].items() <= card[part].items()
    anchor = card["anchor_g1_where_its_assumption_holds"]
    assert mine["below_nominal"] == anchor["below_nominal"]
    assert mine["below_the_bar"] == anchor["below_the_bar"]
    assert mine["by_scenario"] == {k: v["exact"] for k, v in anchor["by_scenario"].items()}


def test_the_record_says_what_the_page_says_it_says(art):
    tp = art["tables"]
    assert tp["at_30_actions_the_tables_are_d222s"] is True
    for r in tp["rows"]:
        # the error has one direction: the listing covers a table the library does not
        assert r["listing_covers_and_corrected_does_not"] == r["tables_placed_otherwise"]
        if "library" in r:
            assert r["library"]["verdicts_agreeing_with_d183s_listing"] == 0
    for c in art["cause"]:
        assert c["top_above_the_five_counts"] == 0
        b = c.get("every_whole_count_to_the_cap")
        assert b is None or (
            b["profiles_with_more_than_one_peak"] == 0
            and b["tables_where_the_walk_is_not_the_top"] == 0
        )
    for key, w in art["what_if"].items():
        assert w["coverage_leaves_that_rise"] == 0, key
        assert w["would_pass_its_own_check"] == (
            not w["leaves_moved_past_the_check_tolerance"]
            and not w["leaves_that_are_not_numbers_and_differ"]
        )
        assert sum(w["leaves_that_differ_by_part_of_the_record"].values()) == w[
            "leaves_moved_past_the_check_tolerance"
        ] + len(w["leaves_that_are_not_numbers_and_differ"])
    # what D234's entry says in words
    assert "study5" not in art["what_if"]["D183"]["leaves_that_differ_by_part_of_the_record"]
    assert art["what_if"]["D210"]["would_pass_its_own_check"] is True
    assert art["what_if"]["D222"]["tables_d222_would_then_name"] == 0
    assert art["options"] == pa.options(art)
    assert [o["option"] for o in art["options"]] == ["A", "B", "C"]


def test_the_page_adopts_nothing_and_says_whose_it_is():
    text = pa.PAGE.read_text()
    for phrase in (
        "Post hoc (D234)",
        "the owner has not read it",
        "Nothing is adopted.",
        "## What this does not show",
    ):
        assert phrase in text


def test_the_audit_writes_no_file_of_the_records_it_is_about():
    text = (ROOT / "scripts" / "two_list_profile_peak_audit.py").read_text()
    assert text.count("write_text") == 4  # scratch copy, the artifact, the page twice
    assert "--scratch must not be under artifacts/" in text
    for p, h in json.loads(ARTIFACT.read_text())["pinned"].items():
        assert pa.sha256(ROOT / p) == h, p
