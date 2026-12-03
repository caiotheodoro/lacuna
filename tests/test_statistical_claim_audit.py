"""scripts/statistical_claim_audit.py: the printed statistical claims against later records.

Post hoc; D243. The record, the page and the README's block are what the script writes
from the committed records; the findings the entry states in words are held to the record;
and the card's new block is D233's record, cell for cell, beside cells it leaves alone.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import statistical_claim_audit as sa  # noqa: E402


@pytest.fixture(scope="module")
def rec() -> dict:
    return json.loads(sa.OUT.read_text())


def test_the_record_the_page_and_the_block_are_what_the_script_writes(rec):
    built = sa.build(rec["d222_printed_zero"]["measured_before_rounding"])
    assert built == rec
    assert sa.PAGE.read_text() == sa.page(rec)
    assert sa.block(rec) in (ROOT / "README.md").read_text()
    assert rec["pinned"] == {p: sa.sha(p) for p in sa.PINNED}


def test_no_printed_figure_is_under_the_librarys_and_the_one_that_moves_is_the_grids(rec):
    rows = rec["printed_from_d183"]["rows"]
    assert {r["surface"] for r in rows} == {"paper", "README.md", "card"}
    assert all(r["library"] <= r["listed"] for r in rows)
    moved = [r for r in rows if r["moves_at_the_printed_places"]]
    assert {(r["surface"], r["world"]) for r in moved} == {
        ("README.md", "lowest of the grid"),
        ("card", "lowest of the grid"),
    }
    # D234 said the same of the paper and of the card, from its own copy of their cells
    p = rec["printed_from_d183"]
    assert p["d234_says_of_the_paper"] == {}
    assert list(p["d234_says_of_the_card"]) == ["grid_chosen_after_the_results/lowest"]
    for r in moved:
        assert float(r["library_at_the_printed_places"]) < float(r["printed"])
    for v in p["counts_the_surfaces_print"].values():
        assert all(x["listed"] == x["library"] for x in v.values())


def test_every_printed_figure_has_its_floor_and_union_bound_covers(rec):
    for r in rec["printed_from_d183"]["rows"]:
        assert set(r["floor"]) == set(sa.FLOORS) and r["floor"]["union_bound"] == 1.0
        assert r["against_union_bound"] in ("loses", "beats")
        assert (r["library"] < 0.95) == (r["against_union_bound"] == "loses")


def test_rounding_hides_no_verdict_in_the_record(rec):
    r = rec["rounding"]
    assert r["library_above_the_listing"] == 0
    assert r["listed_and_library_on_two_sides_of_the_nominal"] == 0
    assert r["listed_and_library_on_two_sides_of_the_bar"] == 0


def test_the_zero_of_d222s_page_is_between_rounded_figures(rec):
    z = rec["d222_printed_zero"]
    assert z["both_sides_are_rounded_first"] and z["on_file"] == 0.0
    assert z["smallest_gap_the_line_can_print_above_zero"] == 10 ** -z["places_the_record_keeps"]
    m = z["measured_before_rounding"]
    if m is not None:  # a gap the rounding hid is under half the last place on each side
        assert 0 <= m["furthest_before_rounding"] <= z["smallest_gap_the_line_can_print_above_zero"]
        assert z["holds_as_the_page_reads"] == (m["furthest_before_rounding"] == 0.0)


def test_the_status_figures_are_each_read_or_given_a_reason(rec):
    s = rec["readme_status_against_the_floor"]
    assert s["figures"] == len(s["rows"]) == s["with_a_ledger_reading"] + s["without"]
    assert sum(s["tally"].values()) == s["with_a_ledger_reading"] > 0
    for r in s["rows"]:
        if r["ledger"] is None:
            assert r["why"]
        else:
            assert set(r["floor"]) == set(sa.FLOORS) and r["cells"]
    # a method that loses to the floor is reported as losing (rule 5): the block says how many
    block = " ".join(sa.block(rec).split())
    assert f"by its rule {s['tally']['loses']} lose to `union_bound`" in block
    assert f"prints {s['figures']} simulated coverages" in block


def test_the_card_is_left_as_d234_pins_it(rec):
    # D234's record pins the card whole; this entry found the omission and did not write it
    assert rec["card_is_pinned_whole_by_d234"] is True
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert "union_bound" not in json.dumps(card["two_list_exact"])
    b = rec["printed_from_d183"]["by_surface"]["card"]
    assert b["names_union_bound_in_the_same_item"] is False and b["lose_to_union_bound"] > 0


def test_a_surface_that_stops_saying_a_figure_stops_the_script(monkeypatch):
    monkeypatch.setattr(
        sa, "PRINTED", (("paper", "study 5, cutoff unscaled", "says [[0.948]] now"),)
    )
    with pytest.raises(SystemExit):
        sa.printed(json.loads((ROOT / sa.PEAK).read_text()))


def test_llms_txt_names_the_page_in_words():
    line = next(
        x for x in (ROOT / "llms.txt").read_text().splitlines() if "STATISTICAL-CLAIM-AUDIT.md" in x
    )
    assert (
        "post hoc" in line
        and "no verdict" in line
        and (ROOT / "docs/STATISTICAL-CLAIM-AUDIT.md").exists()
    )
