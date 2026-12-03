"""D239: the options on the top of the profile in D183's listing, carried out in scratch
clones. The run was stopped before its end, and the record on file is the partial one.
These tests hold what needs no clone: nothing was adopted, the patches are what the
record says and come back off, and the patched listings are the record's at a small count."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import profile_peak_options as ppo  # noqa: E402


@pytest.fixture(scope="module")
def record() -> dict:
    return json.loads(ppo.PARTIAL.read_text())


def test_the_record_says_it_is_partial(record):
    assert record["complete"] is False
    assert not ppo.OUT.exists() and not ppo.PAGE.exists()
    for opt, x in record["options"].items():
        for key, r in x["records"].items():
            assert set(r) == {"made_again"} or r["made_again"], (opt, key)


def test_nothing_was_adopted(record):
    for path, digest in record["pinned"].items():
        assert ppo.sha256((ROOT / path).read_bytes()) == digest, path
    for path in ppo.PATCHED:
        text = (ROOT / path).read_text()
        assert "off_peak" not in text and "for step in (-1, 1)" not in text, path


def test_the_patches_are_the_records_and_come_back_off(record):
    facts = ppo.patch_facts()
    assert facts == record["patches"]
    assert set(facts) == {"B", "C"}
    for opt, f in facts.items():
        assert f["applies_to_the_scripts_of_this_tree"], opt
        assert f["in_reverse_gives_the_first_bytes_back"], opt


def test_the_listings_at_a_small_count(record):
    n = ppo.SMALL[0]
    assert ppo.listings(counts=(n,)) == [r for r in record["listings"] if r["n"] == n]
    for r in record["listings"]:
        assert r["verdicts_where_b_is_not_d234s_corrected_listing"] == 0
        assert r["verdicts_c_gives_by_itself_that_are_not_bs"] == 0


def test_c_adds_the_tables_d234_counted(record):
    audit = json.loads((ROOT / "artifacts/robustness/two-list-profile-peak-audit.json").read_text())
    outside = {c["n"]: c["top_outside_the_five_counts"] for c in audit["cause"]}
    for r in record["listings"]:
        assert r["tables_c_adds_to_the_librarys"] == outside[r["n"]]


def test_no_coverage_rises_in_a_record_made_again(record):
    for opt, x in record["options"].items():
        for key, r in x["records"].items():
            if r["made_again"]:
                assert r["against_the_file"]["of_which_rise"] == 0, (opt, key)
    a = record["options"]["A"]["records"]
    assert all(r["byte_for_byte_the_file"] for r in a.values() if r["made_again"])
