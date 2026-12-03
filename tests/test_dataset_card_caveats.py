"""The shipped page on study 5's interval, the card's sentence that names it, and the
record of a dry run of the dataset (D236). Runs no model, no network, no upload."""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dataset_card_caveats as caveats  # noqa: E402
import dataset_card_dry_run as dry  # noqa: E402


def test_the_page_is_what_the_six_records_give():
    assert caveats.PAGE.read_text() == caveats.page()
    assert caveats.main(["--check"]) == 0


def test_the_page_names_each_record_by_its_hash_and_each_entry():
    text = caveats.PAGE.read_text()
    for entry, (name, doc) in caveats.SOURCES.items():
        assert entry in text and f"`artifacts/robustness/{name}`" in text and doc in text
    for name, sha in caveats.hashes().items():
        assert f"`artifacts/robustness/{name}` |" in text and sha in text
    assert "Post hoc" in text and "No verdict, table, estimator or row" in text
    assert "None is adopted" in text and "not a variance estimate" in text


def _numbers(o) -> set[str]:
    """Every number a record holds, as it or a page could print it."""
    out: set[str] = set()
    if isinstance(o, dict):
        for k, v in o.items():
            out |= _numbers(v) | set(re.findall(r"\d+(?:\.\d+)?", str(k)))
    elif isinstance(o, list):
        for v in o:
            out |= _numbers(v)
    elif isinstance(o, bool) or o is None:
        pass
    elif isinstance(o, (int, float)):
        out |= {str(o), f"{o:.4f}", f"{o:.0%}".rstrip("%"), str(abs(o))}
    else:
        out |= set(re.findall(r"\d+(?:\.\d+)?", str(o)))
    return out


def test_no_figure_on_the_page_is_typed():
    """Every number in the page's prose is a number of a record, or a count of things the
    page itself lists. The table of hashes and the entry numbers are left out."""
    known = _numbers(caveats.load()) | _numbers(caveats.load_audits())
    f = caveats.facts(caveats.load())
    known |= {str(len(f["others"])), str(len(caveats.SOURCES)), "0", "1", "5"}
    # the records the second audit builds again that this page reads, and the rest of them
    known |= {str(n) for n in range(len(caveats.SOURCES))}
    # the tolerance of the second audit, printed in full and not as a power of ten
    known |= {f"{caveats.load_audits()['D234']['check_tolerance']:.6f}"}
    prose = caveats.PAGE.read_text().split("## The records")[0]
    prose = re.sub(r"\bD\d+\b|`[^`]*`|\bs[0-9]\b", " ", prose)
    typed = [
        n for n in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", prose) if n.lstrip("-") not in known
    ]
    assert typed == [], typed


MUTATIONS = [
    ("D183", ("sim_anchor_summary", "exact_below_nominal"), 3),
    ("D193", ("floor", "blocks_where_union_bound_covers_1"), 36),
    ("D193", ("record", "mantel_haenszel_interval"), [1.01, 1.07]),
    ("D208", ("summary", "below_nominal", "hyper_exact"), 1),
    ("D222", ("summary", "below_nominal", "hyper_exact"), 0),
    ("D222", ("summary", "union_bound_lowest_coverage"), 0.99),
    ("D209", ("floor", "blocks_where_union_bound_covers_1"), 66),
    ("D209", ("record", "recorded_dispersion", "runs_above_1"), 276),
    ("D223", ("validation", "s2", "runs_whose_count_of_actions_is_the_plans"), 1),
]


@pytest.mark.parametrize(
    "entry,path,value", MUTATIONS, ids=[f"{m[0]}-{m[1][-1]}" for m in MUTATIONS]
)
def test_a_record_that_changes_its_answer_stops_the_page(entry, path, value):
    """A sentence that says every, none or no of a record is not written once the record
    says otherwise: the page fails to build and its words are not left standing."""
    rec = copy.deepcopy(caveats.load())
    node = rec[entry]
    for key in path[:-1]:
        node = node[key]
    assert node[path[-1]] != value
    node[path[-1]] = value
    with pytest.raises(caveats.CaveatError):
        caveats.facts(rec)


def _seen() -> dict:
    return {d: caveats._Seen(r) for d, r in caveats.load().items()}


def test_the_page_reports_the_two_audits_of_the_listing_and_what_it_reads_does_not_move():
    """D233 and D234 audit the listing four of the six records use. The page says what
    they found from their records, names both by hash, and says that the parts it reads
    hold no leaf the second audit found to move: the parts are those `facts` read."""
    text = caveats.PAGE.read_text()
    for entry, (name, doc) in caveats.AUDITS.items():
        assert entry in text and f"`artifacts/robustness/{name}`" in text and doc in text
    for sha in caveats.hashes(sources=caveats.AUDITS).values():
        assert sha in text
    rec = _seen()
    caveats.facts(rec)
    audits = caveats.load_audits()
    au = caveats.audit_facts(rec, audits, caveats.hashes())
    assert set(au["what_if"]) == {"D183", "D193", "D208", "D222"}
    for d, parts in au["read"].items():
        assert parts and not set(parts) & set(
            audits["D234"]["what_if"][d]["leaves_that_differ_by_part_of_the_record"]
        )
        assert all(f"`{k}`" in text for k in parts)
    assert "Every coverage that moves, moves down." in text
    assert "The\nrecords are not written again: that choice is the owner's and is open" in text


AUDIT_MUTATIONS = [
    ("D233", ("totals", "figures_the_library_puts_higher"), 1),
    ("D234", ("what_if", "D208", "coverage_leaves_that_rise"), 1),
    (
        "D234",
        ("what_if", "D183", "leaves_that_differ_by_part_of_the_record"),
        {"grid": 1, "sim_anchor_summary": 1},
    ),
    ("D234", ("pinned", "artifacts/robustness/two-list-dependence.json"), "0" * 64),
]


@pytest.mark.parametrize(
    "entry,path,value", AUDIT_MUTATIONS, ids=[f"{m[0]}-{m[1][-1]}" for m in AUDIT_MUTATIONS]
)
def test_an_audit_that_changes_its_answer_stops_the_page(entry, path, value):
    rec = _seen()
    caveats.facts(rec)
    audits = copy.deepcopy(caveats.load_audits())
    node = audits[entry]
    for key in path[:-1]:
        node = node[key]
    assert node[path[-1]] != value
    node[path[-1]] = value
    with pytest.raises(caveats.CaveatError):
        caveats.audit_facts(rec, audits, caveats.hashes())


def test_a_changed_figure_changes_the_page(tmp_path):
    for name, _ in list(caveats.SOURCES.values()) + list(caveats.AUDITS.values()):
        (tmp_path / name).write_bytes((caveats.ROBUSTNESS / name).read_bytes())
    p = tmp_path / caveats.SOURCES["D222"][0]
    rec = json.loads(p.read_text())
    rec["summary"]["below_nominal"]["hyper_midp"] += 1
    rec["summary"]["loses_to_union_bound"]["hyper_midp"] += 1
    p.write_text(json.dumps(rec))
    # D234 pins that record by hash: once it is another file the audit is not of it, and
    # the page is not written with the audit's words standing
    with pytest.raises(caveats.CaveatError, match="D234 audits the record"):
        caveats.page(tmp_path)
    p.write_bytes((caveats.ROBUSTNESS / p.name).read_bytes())
    assert caveats.page(tmp_path) == caveats.PAGE.read_text()
    # a record no audit pins: a changed figure is a changed page
    p = tmp_path / caveats.SOURCES["D223"][0]
    rec = json.loads(p.read_text())
    rec["record"]["dispersion_by_condition"]["s0"]["runs"] += 1
    p.write_text(json.dumps(rec))
    assert caveats.page(tmp_path) != caveats.PAGE.read_text()


def test_the_card_names_the_page_and_the_page_ships():
    import build_dataset as build
    import validate_dataset as gate

    source = (ROOT / "scripts" / "build_dataset.py").read_text()
    assert " ".join(source.split()).count(caveats.CARD_SENTENCE) == 1
    assert "DATASET-CAVEATS.md" in build.SHIPPED_DOCS and "DATASET-CAVEATS.md" in gate.SHIPPED_DOCS
    assert gate.privacy_findings(caveats.PAGE.read_text(), "docs/DATASET-CAVEATS.md")[0] == []
    # the six records stay where they were: placed as not shipped, each with its reason
    for name, _ in caveats.SOURCES.values():
        assert (
            f"robustness/{name}" in build.NOT_SHIPPED and f"robustness/{name}" in gate.NOT_SHIPPED
        )
    # every entry the sentence cites is a heading of the log
    log = (ROOT / "docs" / "DECISIONS.md").read_text()
    for n in re.findall(r"\bD(\d+)\b", caveats.CARD_SENTENCE):
        assert f"\n**D{n}." in log


def test_the_readme_and_llms_txt_send_a_reader_to_the_later_pages():
    """The wave-10 verifier's surface lag: D222 and D223 had rows of commands and no line
    where a reader of the limitations or of llms.txt meets them."""
    readme, llms = (ROOT / "README.md").read_text(), (ROOT / "llms.txt").read_text()
    for doc in ("TWO-LIST-ALT-DEPENDENCE.md", "STUDY5-DISPERSION-LAW.md", "DATASET-CAVEATS.md"):
        assert f"docs/{doc}" in readme.split("## Layout")[0] and f"docs/{doc}" in llms
    # The branch's item also said again what D222 and D223 found; D228's two items above it
    # say that, each clause held to its artifact (tests/test_framing_surfaces.py), so the
    # integration kept of this item what is the dataset's.
    head = "- **What the dataset ships of the later pages on the two-list interval"
    item = " ".join(readme.split(head, 1)[1].split("\n\n")[0].split())
    assert "Post hoc" in item and "D236" in item and "`docs/DATASET-CAVEATS.md`" in item
    assert re.findall(r"\d+\.\d+", item) == []  # words alone: the figures are on the pages
    for entry, start in (
        ("D222", "- **Those other intervals where"),
        ("D223", "- **Why the dispersion"),
    ):
        assert readme.index(start) < readme.index(head)
        assert f"({entry})" in readme.split(start, 1)[1].split("\n\n")[0]


def test_fix_stamp_replaces_both_stamps_and_nothing_else():
    card = "x from lacuna commit `abc1234-dirty`; see\n  built from commit abc1234 of GitHub y\n"
    fixed, found = dry.fix_stamp(card)
    assert found == ["abc1234-dirty", "abc1234"]
    assert fixed == card.replace("abc1234-dirty", dry.PLACEHOLDER).replace(
        "abc1234", dry.PLACEHOLDER
    )
    assert dry.fix_stamp(fixed) == (fixed, [dry.PLACEHOLDER] * 2)


def test_the_record_of_the_dry_run_holds_to_itself():
    rec = json.loads(dry.RECORD.read_text())
    assert dry.record_problems(rec) == []
    assert rec["uploaded"] is False and rec["two_builds_agree_byte_for_byte"] is True
    assert rec["not_run"] == dry.NOT_RUN and "not run" in rec["not_run"]["dataset_tests"]
    files = rec["files_with_the_stamp_fixed"]
    assert rec["files"] == len(files) and "docs/DATASET-CAVEATS.md" in files
    assert files["docs/DATASET-CAVEATS.md"]["sha256"] == dry._sha(caveats.PAGE.read_bytes())
    words = rec["card_words"]
    assert words["body"] <= words["budget"][0] and words["before_details"] <= words["budget"][1]
    assert not re.search(r"/home/|/Users/|hf_[A-Za-z0-9]{8}", dry.RECORD.read_text())


BREAKS = {
    "a file's hash": lambda r: r["files_with_the_stamp_fixed"]["README.md"].update(sha256="0" * 64),
    "uploaded": lambda r: r.update(uploaded=True),
    "a failed check": lambda r: r["dry_run"]["validator_checks"][0].update(passed=False),
    "no checks": lambda r: r["dry_run"].update(validator_checks=[]),
    "builds differ": lambda r: r.update(two_builds_agree_byte_for_byte=False),
    "tests claimed": lambda r: r.update(not_run={"upload": dry.NOT_RUN["upload"]}),
    "another stamp": lambda r: r.update(card_stamps=["1234567", "1234567"]),
    "a refusal": lambda r: r["dry_run"].update(upload_gate="would refuse: dirty"),
}


@pytest.mark.parametrize("name", sorted(BREAKS))
def test_a_record_edited_by_hand_contradicts_itself(name):
    rec = json.loads(dry.RECORD.read_text())
    BREAKS[name](rec)
    assert dry.record_problems(rec)


def test_a_build_of_this_tree_is_the_recorded_one_or_is_said_to_be_stale(tmp_path, monkeypatch):
    """One build (seconds). If it is the recorded one, file for file with the stamp fixed,
    the record is of this tree. If not, `status` names each file: that is a stale record,
    which `make dataset-card-dry-run-status` says and a new record cures, not a failure of
    the suite (as D203 has it for the profile). An edit to a shipped file is then caught."""
    pytest.importorskip("yaml")
    current, said = dry.status(tmp_path)
    assert said and (current or all("first: the record" in s for s in said)), said
    if not current:
        pytest.skip(f"stale record: {said[:3]}")
    # the same build with one shipped byte changed is named
    rec = json.loads(dry.RECORD.read_text())
    now = dry.listing(tmp_path / "now", fixed=True)
    (tmp_path / "now" / "docs" / "DATASET-CAVEATS.md").write_text("edited\n")
    apart = dry.differences(
        rec["files_with_the_stamp_fixed"], dry.listing(tmp_path / "now", fixed=True)
    )
    assert (
        apart == ["docs/DATASET-CAVEATS.md: differs"]
        and dry.digest(now) == rec["digest_with_the_stamp_fixed"]
    )
