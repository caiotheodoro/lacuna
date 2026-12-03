"""scripts/card_floor_block_consequences.py: the card's floor rows, tried in a copy (D249).

The record is made by copying the tree and running its checks there, about a minute. That
is `make card-floor-block-consequences-check`. Here: the record's pins, its page, what it
says held to itself, the block's function on the card as it is, and that nothing of the
prototype is in the tree.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import card_floor_block_consequences as cf  # noqa: E402

CARD = ROOT / "MEASUREMENT_CARD.json"


@pytest.fixture(scope="module")
def rec() -> dict:
    return json.loads(cf.OUT.read_text())


@pytest.fixture(scope="module")
def peak() -> dict:
    return json.loads((ROOT / cf.D233).read_text())


@pytest.fixture(scope="module")
def block() -> dict:
    return json.loads(CARD.read_text())["two_list_exact"]


def test_the_record_was_made_from_the_files_on_disk(rec):
    assert set(rec["pinned"]) == set(cf.PINNED)
    stale = [p for p, h in rec["pinned"].items() if cf.sha(ROOT / p) != h]
    assert not stale, f"made from other bytes of {stale}: run the script again"


def test_the_page_is_the_records(rec):
    assert cf.PAGE.read_text() == cf.page(rec)
    text = cf.PAGE.read_text()
    for phrase in (
        "Post hoc (D249)",
        "the owner has not read it",
        "Nothing is adopted",
        "## What this does not show",
    ):
        assert phrase in text


def test_nothing_of_the_prototype_is_in_the_tree(rec, block):
    assert cf.BLOCK not in block and "union_bound" not in json.dumps(block)
    assert "card_floor_block_consequences" not in (ROOT / cf.MAKE_CARD).read_text()
    d234 = json.loads((ROOT / cf.D234).read_text())
    assert cf.NARROW_KEY not in d234 and cf.CARD in d234["pinned"]
    assert cf.NARROW_KEY not in (ROOT / cf.D234_SCRIPT).read_text()
    assert rec["d234s_pin"]["the_record_pins_the_card_whole"] is True
    # the script writes its own record and page and no other file of the tree
    text = (ROOT / cf.ME).read_text()
    main = text.split("def main()", 1)[1]
    assert main.count("OUT.write_text(") == 1 and main.count("PAGE.write_text(") == 2
    assert "must not be inside the working tree" in main


def test_the_block_changes_no_leaf_the_card_has(block, peak):
    new = cf.with_floor_rows(block, peak)
    assert {k: v for k, v in new.items() if k != cf.BLOCK} == block
    assert list(new)[-1] == cf.BLOCK
    floor = new[cf.BLOCK]
    rows = [
        *floor["study5_primary_condition"].values(),
        floor["same_rates_other_counts"]["lowest"],
        floor["grid_chosen_after_the_results"]["lowest"],
        *floor["anchor_g1_where_its_assumption_holds"].values(),
    ]
    for r in rows:
        assert set(cf.FLOORS) < set(r) and r["against_union_bound"] in ("loses", "beats", "ties")
        assert r["library"] <= r["listed"]  # D233, D234: no figure rises
    assert set(floor["anchor_g1_where_its_assumption_holds"]) == set(
        block["anchor_g1_where_its_assumption_holds"]["by_scenario"]
    )


def test_the_block_is_refused_twice_and_beside_a_figure_that_is_not_the_cards(block, peak):
    with pytest.raises(cf.Refused):
        cf.with_floor_rows(cf.with_floor_rows(block, peak), peak)
    other = copy.deepcopy(peak)
    other["study5"][0]["ll_sa_hom"]["listed_coverage"] -= 0.001
    with pytest.raises(cf.Refused):
        cf.with_floor_rows(block, other)


def test_the_figures_of_the_record_are_the_blocks(rec, block, peak):
    new = {"two_list_exact": cf.with_floor_rows(block, peak)}
    assert rec["figures"] == json.loads(json.dumps(cf.figures(new, peak)))
    f = rec["figures"]
    assert f["library_above_the_listing"] == 0
    assert f["worlds"] == len(f["rows"])
    assert f["library_differs_at_the_cards_places"] == sum(
        r["library_differs_at_the_cards_places"] for r in f["rows"]
    )


def test_the_edits_still_fit_the_sources_they_are_made_to():
    assert (ROOT / cf.MAKE_CARD).read_text().count(cf.MAKE_CARD_ANCHOR) == 1
    text = (ROOT / cf.D234_SCRIPT).read_text()
    for old, _ in cf.NARROW_EDITS:
        assert text.count(old) == 1, old
    with pytest.raises(cf.Refused):
        cf.edit_once("a b a", "a", "c", "x")
    with pytest.raises(cf.Refused):
        cf.edit_once("b", "a", "c", "x")
    assert cf.edit_once("a b", "a", "c", "x") == "c b"


def test_the_rounds_follow_holders_and_leave_out_the_edge_named():
    held_by = {"card": ["a", "b"], "a": ["c"], "c": ["card", "d"], "b": []}
    assert cf.reach(held_by, "card", None) == [["a", "b"], ["c"], ["d"]]
    assert cf.reach(held_by, "card", ("card", "a")) == [["b"]]
    assert cf.reach({}, "card", None) == []


def test_what_the_record_says_in_words(rec):
    assert rec["unchanged_copy"]["checks_failing"] == []
    c = rec["card"]
    assert c["top_level_blocks_that_differ"] == ["two_list_exact"]
    assert c["leaves_it_had_that_changed_or_went"] == [] and c["lines_removed"] == 0
    assert rec["readme_gate"]["removed"] == []
    only = rec["with_the_card_written_and_nothing_else"]["checks_failing"]
    assert "D234's quick check" in only and "D243's check" in only
    r, n = rec["route_R_the_record_made_again"], rec["route_N_the_pin_narrowed"]
    for route in (r, n):
        assert "D234's quick check" not in route["checks_failing_once_d234s_record_says_it"]
        end = route["checks"]["at_the_end"]
        assert all(v["passes"] for k, v in end.items() if not k.startswith("tests/"))
        # every test that still fails has its reason on the page
        for v in end.values():
            assert set(v.get("tests_that_fail", [])) <= set(cf.STILL_FAILS)
        assert cf.SCRIPT_CHECKS.keys() <= end.keys() and set(cf.TEST_FILES) <= set(end)
    on_r, on_n = (list(x["later_edits_of_the_card"].values()) for x in (r, n))
    assert all(e["the_card_differs"] for e in on_r + on_n)
    # each list: an edit outside the cells D234 copies, then an edit of one of them.
    # R: either reaches D234's record. N: only the edit of a copied cell does.
    assert [e["D234's quick check passes"] for e in on_r] == [False, False]
    assert [e["D234's quick check passes"] for e in on_n] == [True, False]
    assert not any(e["D243's check passes"] for e in on_r + on_n)
    h = rec["held_by_value"]
    flat = [f for xs in h["from_the_card"] for f in xs]
    assert cf.D234 in h["holders_of_the_card"] and cf.CAVEATS in flat
    assert cf.D234 not in [f for xs in h["from_the_card_without_d234s_pin"] for f in xs]
    assert cf.OUT.relative_to(ROOT).as_posix() not in flat


def test_the_holders_named_are_the_holders(rec):
    held_by = cf.holders(cf.tracked())
    h = rec["held_by_value"]
    assert h["holders_of_the_card"] == held_by.get(cf.CARD, [])
    assert h["holders_of_d234s_record"] == held_by.get(cf.D234, [])
    assert h["from_the_card"] == cf.reach(held_by, cf.CARD, None)
