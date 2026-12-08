"""paper/refs.bib is held to what the public registries answered for each work
(tests/fixtures/paper/bibliography.json, written by scripts/check_bibliography.py).

No network here. The record is read; every comparison in it is made again from the
answer it stores and from refs.bib as it is now, so an entry edited after its lookup
fails until the script is run again, and a record edited by hand fails against its own
stored answers. What the record cannot say is written out: the entries no registry was
asked about and the one no registry holds are named below, and are not passes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_bibliography as cb  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402

RECORD = ROOT / "tests" / "fixtures" / "paper" / "bibliography.json"

# The cited entries the record does not show to be the registry's record in every
# compared field, each with what the record says of it. A change here is a change to
# what was verified and is made with the record, not instead of it.
NOT_LOOKED_UP = {
    # a book, a report, a regulation or a web page with no DOI and no arXiv number
    "euaiact",
    "kansal2026labels",
    "mccullagh1989glm",
    "seber1982estimation",
    "yang2012completeness",
}
NOT_FOUND = {"chapman1951"}  # University of California Publications in Statistics
IN_PART = {
    "chao1987": ["doi:pages:first_page_only"],
    "cormack1989loglinear": ["search:pages:first_page_only"],
    "cormack1992interval": ["search:pages:first_page_only"],
    "dulcerubio2024": ["arxiv:author:family_name_split"],
    "fienberg1972": ["search:pages:first_page_only"],
    "haeberlen2007peerreview": ["search:title:record_is_main_title"],
    "vet2025": ["arxiv:author:family_name_split"],
    "wedderburn1974quasi": ["search:pages:first_page_only"],
}


@pytest.fixture(scope="module")
def record() -> dict:
    return egp.load_compressed_json(RECORD.read_text(), str(RECORD))


@pytest.fixture(scope="module")
def entries() -> dict[str, dict[str, str]]:
    return cb.bib_entries(cb.BIB.read_text())


def test_the_writer_emits_the_exact_byte_compressed_record(tmp_path):
    doc = {"schema": cb.SCHEMA, "entries": {}}
    out = tmp_path / "bibliography.json"
    cb.write_record(out, doc)
    raw = egp.decode_compressed(out.read_text(), str(out)).decode()
    assert raw == cb.json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    assert egp.load_compressed_json(out.read_text(), str(out)) == doc


def test_the_committed_record_is_the_writer_representation(record, tmp_path):
    out = tmp_path / "bibliography.json"
    cb.write_record(out, record)
    assert out.read_bytes() == RECORD.read_bytes()


# --- the comparisons ----------------------------------------------------------


def test_a_title_is_the_same_only_when_every_letter_is():
    assert cb.title_relation("{VET} Your Agent: Towards X", "VET your agent: towards X") == "same"
    assert cb.title_relation("{VET} Your Agent", "VET Your Agent: Towards X") == "bib_is_main_title"
    assert cb.title_relation("A Study---Theory and Use", "A Study") == "record_is_main_title"
    assert cb.title_relation("A Study -- Theory", "A Study") == "record_is_main_title"
    assert cb.title_relation("A Study of X", "A Study of Y") == "differs"
    # one unspaced dash joins a compound word and cuts no title
    assert cb.title_relation("Capture", "Capture\u2013recapture surveys") == "differs"
    assert cb.title_relation("Gauss", "Gauss--Newton methods") == "differs"
    assert cb.title_relation("A Study", "A study\u2013\u2013theory") == "bib_is_main_title"
    # a subtitle that differs is not a main title left out
    assert cb.title_relation("A Study: Theory", "A Study: Practice") == "differs"


def test_names_are_compared_in_order_and_a_cut_compound_name_is_not_the_same():
    assert cb.family_relation(["Petersson", "Thelin"], ["petersson", "Thelin"]) == "same"
    assert cb.family_relation(["Thelin", "Petersson"], ["Petersson", "Thelin"]) == "differs"
    assert cb.family_relation(["Dulce Rubio"], ["Rubio"]) == "family_name_split"
    assert cb.family_relation(["Rubio"], ["Rubio", "Chao"]) == "differs"
    assert cb.bib_families("Petersson, H{\\aa}kan and Schroeder de Witt, Christian and others") == (
        ["Petersson", "Schroeder de Witt"],
        True,
    )
    assert cb.bib_families("{{European Parliament}} and Seber, G. A. F.") == (
        ["{{European Parliament}}", "Seber"],
        False,
    )
    assert cb.norm('H{\\aa}kan Sj\\"{o}berg') == "hakansjoberg"


def test_pages_agree_whole_or_by_the_first_page_alone():
    assert cb.pages_norm("783--791") == cb.pages_norm("783-791") == "783-791"
    assert cb.pages_relation("783-791", "783-791") == "same"
    assert cb.pages_relation("783-791", "783") == "first_page_only"
    assert cb.pages_relation("783-791", "784") == "differs"
    assert cb.pages_relation("783-791", "783-790") == "differs"


def test_identifiers_are_read_from_the_fields_that_print_them():
    e = {"@": "misc", "eprint": "2512.15892", "archiveprefix": "arXiv", "note": "arXiv:2512.15892"}
    assert cb.identifiers(e) == {"arxiv": "2512.15892", "doi": None}
    e = {"@": "article", "note": "arXiv:2401.00001. DOI 10.1000/xyz.1."}
    assert cb.identifiers(e) == {"arxiv": "2401.00001", "doi": "10.1000/xyz.1"}
    assert cb.identifiers({"@": "book", "title": "x"}) == {"arxiv": None, "doi": None}


def test_a_failed_lookup_is_an_error_and_never_an_answer():
    base = {"cited": True, "type": "article", "identifiers": {}}
    assert cb.status({**base, "lookups": []}) == "not_looked_up"
    assert cb.status({**base, "lookups": [{"what": "doi", "error": "URLError: x"}]}) == "error"
    slow = {"what": "doi", "record": {"http_status": 429, "found": False}}
    assert cb.status({**base, "lookups": [slow]}) == "error"
    gone = {"what": "doi", "record": {"http_status": 404, "found": False}}
    assert cb.status({**base, "lookups": [gone]}) == "not_found"

    def found(relation: str) -> dict:
        return {
            "what": "doi",
            "record": {"http_status": 200, "found": True},
            "compared": {"title": {"relation": relation}},
        }

    assert cb.status({**base, "lookups": [found("same")]}) == "agrees"
    assert cb.status({**base, "lookups": [found("first_page_only")]}) == "agrees_in_part"
    assert cb.status({**base, "lookups": [found("same"), found("differs")]}) == "differs"
    # an error beside a found record is still an error: the entry was not wholly asked about
    assert cb.status({**base, "lookups": [found("same"), slow]}) == "error"


# --- the record ---------------------------------------------------------------


def test_the_record_is_of_refs_bib_as_it_is(record, entries):
    """Every entry of refs.bib is in the record and no other, each with the hash of the
    fields that print: an entry edited since its lookup is stale."""
    assert record["schema"] == cb.SCHEMA
    assert set(record["entries"]) == set(entries)
    stale = [
        k for k, e in entries.items() if record["entries"][k]["entry_sha256"] != cb.entry_sha256(e)
    ]
    assert not stale, (
        f"edited since they were looked up; run scripts/check_bibliography.py: {stale}"
    )
    cited = cb.cited_keys(cb.TEX.read_text())
    assert {k for k, r in record["entries"].items() if r["cited"]} == cited & set(entries)
    assert cited <= set(entries), sorted(cited - set(entries))


def test_the_hash_moves_with_a_printed_field_and_not_with_spacing(entries):
    e = entries["petersson2004inspection"]
    assert cb.entry_sha256({**e, "title": e["title"] + "  "}) == cb.entry_sha256(e)
    assert cb.entry_sha256({**e, "title": e["title"] + "s"}) != cb.entry_sha256(e)
    assert cb.entry_sha256({**e, "pages": "1--2"}) != cb.entry_sha256(e)
    assert cb.entry_sha256({**e, "abstract": "x"}) == cb.entry_sha256(e)


def test_every_comparison_of_the_record_is_made_again_from_its_stored_answer(record, entries):
    """`compared`, `status`, `differences` and the tally are functions of refs.bib and of
    the registry's answer the record stores. Each is computed here and must be what the
    record says: a relation typed into the record by hand does not pass."""
    for key, r in record["entries"].items():
        entry = entries[key]
        ids = cb.identifiers(entry)
        assert r["identifiers"] == ids, key
        published = cb.is_published(entry)
        want_lookups = (["arxiv"] if ids["arxiv"] else []) + (
            ["doi"] if ids["doi"] else ["search"] if published else []
        )
        assert [row["what"] for row in r["lookups"]] == want_lookups, key
        for row in r["lookups"]:
            if "error" in row or not row["record"].get("found"):
                assert "compared" not in row, key
                continue
            fields = cb.ALL
            if row["what"] == "arxiv":
                fields = ("author",) if published else ("title", "author", "year")
            assert row["compared"] == cb.compare(entry, row["record"], fields), (key, row["what"])
        assert r["status"] == cb.status(r), key
        assert r["differences"] == cb.differences(r), key
        assert ("not_looked_up" in r) == (not r["lookups"]), key
    tally: dict[str, int] = {}
    for r in record["entries"].values():
        if r["cited"]:
            tally[r["status"]] = tally.get(r["status"], 0) + 1
    assert record["cited_status_counts"] == dict(sorted(tally.items()))


def test_a_record_found_by_identifier_is_the_identifier_asked_for(record):
    for key, r in record["entries"].items():
        for row in r["lookups"]:
            rec = row.get("record", {})
            if not rec.get("found"):
                continue
            if row["what"] == "arxiv":
                assert rec["doi"].lower() == f"10.48550/arxiv.{r['identifiers']['arxiv']}", key
            if row["what"] == "doi":
                assert rec["doi"].lower() == r["identifiers"]["doi"].lower(), key


def test_no_entry_differs_from_its_record_and_no_lookup_failed(record):
    bad = {
        k: r["status"] for k, r in record["entries"].items() if r["status"] in ("differs", "error")
    }
    assert not bad, bad


def test_what_the_record_does_not_verify_is_exactly_what_is_named_here(record):
    """The cited entries that are not `agrees`, by kind. `not_looked_up` and `not_found`
    are entries nothing was verified about; `agrees_in_part` agrees in every field but
    the one named, which the registry's answer does not decide."""
    cited = {k: r for k, r in record["entries"].items() if r["cited"]}
    by = lambda s: {k for k, r in cited.items() if r["status"] == s}  # noqa: E731
    assert by("not_looked_up") == NOT_LOOKED_UP
    assert by("not_found") == NOT_FOUND
    assert {k: cited[k]["differences"] for k in by("agrees_in_part")} == IN_PART
    rest = set(cited) - NOT_LOOKED_UP - NOT_FOUND - set(IN_PART)
    assert rest and all(
        cited[k]["status"] == "agrees" and not cited[k]["differences"] for k in rest
    )


def test_every_cited_arxiv_preprint_was_found_with_its_title_authors_and_year(record):
    """A preprint has no other record than arXiv's: its three fields are all compared."""
    seen = 0
    for key, r in record["entries"].items():
        if not (r["cited"] and r["identifiers"]["arxiv"] and r["type"] == "misc"):
            continue
        seen += 1
        (row,) = [x for x in r["lookups"] if x["what"] == "arxiv"]
        assert row["record"]["found"], key
        assert set(row["compared"]) == {"title", "author", "year"}, key
        assert row["compared"]["title"]["relation"] == "same", key
        assert row["compared"]["year"]["relation"] == "same", key
    assert seen
