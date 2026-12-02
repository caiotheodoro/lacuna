"""scripts/availability_owner_decision.py: the arXiv record, the citation files and the
day on the draft, as facts read from committed files and choices left to the owner (D214).

The record and its page are built again here, with no network. Each option that has
edits is made on a copy of the files, never in the tree, and the copy is held to the
checks the tree is held to. No option is adopted.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "paper"))

import availability_owner_decision as aod  # noqa: E402
import build_manifest  # noqa: E402
import paper_versions  # noqa: E402
import test_availability as held  # noqa: E402

IDENT = "2611.41784"


def _record() -> dict:
    return json.loads((ROOT / aod.RECORD).read_text())


def _facts(texts: dict[str, str]) -> dict:
    return aod.facts(texts, paper_versions.tree_sources())


def _finding(texts: dict[str, str], name: str) -> bool:
    return {x["id"]: x["holds"] for x in aod.findings(_facts(texts))}[name]


def _availability_problems(texts: dict[str, str]) -> list[str]:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    return held.availability_problems(
        json.loads(texts["artifacts/availability.json"]),
        {name: texts[name] for name in held.PROSE},
        json.loads(texts[".zenodo.json"]),
        version,
    )


def _version_problems(texts: dict[str, str]) -> list[str]:
    meta = json.loads(texts[".zenodo.json"])
    label = meta["version"]
    docs = {n: texts[n] for n in ("README.md", "CITATION.cff", "llms.txt")}
    stated = docs | {aod.TEX: texts[aod.TEX]}
    stated |= {f".zenodo.json {k}": v for k, v in meta.items() if isinstance(v, str)}
    return paper_versions.version_problems(
        json.loads(texts["artifacts/paper_versions.json"]),
        label,
        paper_versions.tree_sources(),
        texts[aod.TEX],
        docs,
    ) + paper_versions.stated_version_problems(label, stated)


# --- the record and the page are what the files give ---------------------------


def test_the_record_and_the_page_are_what_the_committed_files_give():
    assert aod.check() == []
    assert _record() == aod.collect()
    assert (ROOT / aod.PAGE).read_text() == aod.page(_record())


def test_no_option_is_adopted_and_none_is_made_in_the_tree():
    rec = _record()
    assert rec["adopted"] is None and rec["decided_by"] is None and rec["default"] == "leave"
    assert rec["options"]["leave"]["edits"] == []
    assert sorted(rec["options_in_order"]) == sorted(rec["options"])
    texts = aod.read()
    for name, option in rec["options"].items():
        for edit in option["edits"]:
            assert texts[edit["file"]].count(edit["old"]) == 1, (name, edit["file"])
            assert edit["new"] not in texts[edit["file"]], f"{name} is already made"
    page = (ROOT / aod.PAGE).read_text()
    assert "**No option is adopted**" in page
    assert "Nothing was submitted, replaced or withdrawn at arXiv or Zenodo." in page


def test_the_script_reads_files_only():
    """No network, no git and no process: the lookup is check_availability.py's, read
    from its file, and the options that need arXiv have no edit."""
    source = (ROOT / "scripts" / "availability_owner_decision.py").read_text()
    for word in ("urllib", "subprocess", "socket", "http.client", "requests", "os.system"):
        assert word not in source, word
    rec = _record()
    for name, option in rec["options"].items():
        if option["needs_outside_the_tree"]:
            assert option["edits"] == [], name


# --- the findings are read from the files, and move when a file moves ---------


def test_the_findings_of_the_tree_as_it_stands():
    """Not a result: what each surface says today. A finding that moves is a change to a
    citation surface, the lookup or the paper, and the record is made again with it."""
    rec = _record()
    f, by_id = rec["facts"], {x["id"]: x["holds"] for x in rec["findings"]}
    lookup = json.loads((ROOT / "artifacts" / "availability.json").read_text())
    assert f["lookup_utc"] == lookup["checked_utc"]
    assert [r["identifier"] for r in f["arxiv"]["records"]] == lookup["arxiv"]["records"]
    assert f["arxiv"]["arxiv_own_search_answered"] is lookup["arxiv"]["search_complete"]
    assert by_id["one_label_on_every_surface"], f["tree"]
    assert by_id["one_day_on_every_surface"], f["days"]
    assert by_id["readme_and_llms_name_the_arxiv_record"]
    # The label arXiv's comment names is said of the record wherever the page names it.
    page = (ROOT / aod.PAGE).read_text()
    for r in f["arxiv"]["records"]:
        assert f"`arXiv:{r['identifier']}`" in page
        for label in r["labels_in_comment"]:
            assert f"`{label}` (its comment's)" in page


def test_the_four_surfaces_that_date_and_label_the_text_agree():
    """The gate this adds (D214): the paper's date line, CITATION.cff and .zenodo.json
    (its date and its notes) give one day and one label, whatever day the owner chooses.
    tests/test_zenodo_and_bib.py compared two of the four and not the paper."""
    f = _facts(aod.read())
    days = {k: v for k, v in f["days"].items() if not k.startswith(("last_", "paper_date_line_f"))}
    assert len(days) == 4 and len(set(days.values())) == 1, days
    assert len(set(f["tree"].values())) == 1, f["tree"]


@pytest.mark.parametrize(
    ("name", "old", "new", "finding"),
    [
        ("CITATION.cff", "date-released: 2026-11-30", "date-released: 2026-12-01", "day"),
        (aod.TEX, "this version 30 November", "this version 29 November", "day"),
        (".zenodo.json", "is of 30 November 2026 and", "is of 1 December 2026 and", "day"),
        (".zenodo.json", '"version": "paper-v2.3-draft"', '"version": "paper-v2.4-draft"', "label"),
    ],
)
def test_a_surface_that_gives_another_day_or_label_is_seen(name, old, new, finding):
    texts = aod.read()
    if old not in texts[name]:
        pytest.skip("the tree's day or label has moved; the parameters are of 30 November")
    texts[name] = texts[name].replace(old, new)
    assert _finding(texts, f"one_{finding}_on_every_surface") is False


def test_the_search_findings_follow_the_lookup():
    texts = aod.read()
    lookup = json.loads(texts["artifacts/availability.json"])
    refused = copy.deepcopy(lookup)
    refused["arxiv"]["search_complete"] = False
    refused["arxiv"]["searched"] = ["datacite"]
    refused["arxiv"]["searches"]["arxiv_api"] = {"http_status": 403, "error": "HTTP 403"}
    texts["artifacts/availability.json"] = json.dumps(refused)
    assert _finding(texts, "arxiv_s_own_title_search_answered") is False
    assert _finding(texts, "arxiv_s_own_search_gave_the_records_and_no_other") is False
    second = copy.deepcopy(lookup)
    second["arxiv"]["searches"]["arxiv_api"] = {"http_status": 200, "records": ["2612.00001"]}
    texts["artifacts/availability.json"] = json.dumps(second)
    assert _finding(texts, "arxiv_s_own_search_gave_the_records_and_no_other") is False


def test_a_record_whose_comment_names_the_tree_s_label_is_seen():
    texts = aod.read()
    lookup = json.loads(texts["artifacts/availability.json"])
    label = json.loads(texts[".zenodo.json"])["version"]
    for record in lookup["arxiv"]["confirmed"].values():
        record["comments"] = f"Version {label}"
    texts["artifacts/availability.json"] = json.dumps(lookup)
    assert _finding(texts, "arxiv_record_is_of_the_tree_s_text") is True
    assert _finding(texts, "arxiv_record_is_of_the_latest_deposited_version") is False


def test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree():
    """The day called the last source change is the build record's epoch. It is of these
    sources while every source has the hash the record holds (D162)."""
    epoch = _record()["facts"]["days"]["last_source_change_epoch"]
    assert build_manifest.recorded_epoch() == epoch, "a source changed: run `make paper`"
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if shallow.returncode != 0 or shallow.stdout.strip() != "false":
        pytest.skip("no git history to ask for the commit's time")
    if build_manifest.git_epoch() is None:
        pytest.skip("git gave no commit for the paper's sources")
    assert build_manifest.git_epoch() == epoch


# --- each option, made on a copy -----------------------------------------------


def test_citing_the_arxiv_record_on_a_copy_passes_the_checks_the_tree_is_held_to():
    texts = aod.read()
    assert _availability_problems(texts) == []
    option = aod.options(_facts(texts), texts)["cite_arxiv"]
    after = aod.apply(option, texts)
    assert {n for n in texts if after[n] != texts[n]} == {"CITATION.cff", ".zenodo.json"}
    assert _availability_problems(after) == []
    assert _version_problems(after) == []
    named = _facts(after)["names_an_arxiv_record_of_the_paper"]
    assert named["CITATION.cff"] == [IDENT] and named[".zenodo.json"] == [IDENT]
    assert named[aod.TEX] == [], "the option does not edit the paper"
    meta = json.loads(after[".zenodo.json"])
    added = [r for r in meta["related_identifiers"] if IDENT in r["identifier"]]
    assert added == [
        {
            "relation": "isNewVersionOf",
            "identifier": f"arXiv:{IDENT}",
            "resource_type": "publication-preprint",
            "scheme": "arxiv",
        }
    ]
    before = json.loads(texts[".zenodo.json"])
    meta["related_identifiers"].remove(added[0])
    assert meta == before, "nothing else of the deposit's metadata moves"
    # The identifier is given as a record of the text arXiv's comment names, not the tree's.
    block = after["CITATION.cff"].split(f'value: "arXiv:{IDENT}"\n', 1)[1].split("\n", 1)[0]
    assert "paper-v2.2" in block and "an earlier text than paper-v2.3-draft" in block
    # An identifier the lookup did not find, written the same way, is reported.
    wrong = dict(after)
    wrong["CITATION.cff"] = after["CITATION.cff"].replace(IDENT, "2611.99999")
    assert any("2611.99999" in p for p in _availability_problems(wrong))


@pytest.mark.parametrize("day", [None, "2027-01-05"])
def test_the_day_option_on_a_copy_moves_the_four_surfaces_together(day):
    texts = aod.read()
    f = _facts(texts)
    option = aod.options(f, texts, day)["day_of_source"]
    want = day or f["days"]["last_source_change_day_utc"]
    assert option["day"] == want
    if want == f["days"]["zenodo_publication_date"]:
        pytest.skip("the tree already carries this day")
    after = aod.apply(option, texts)
    assert {n for n in texts if after[n] != texts[n]} == {"CITATION.cff", ".zenodo.json", aod.TEX}
    got = _facts(after)["days"]
    for key in (
        "paper_date_line_this_version",
        "citation_cff_date_released",
        "zenodo_publication_date",
        "zenodo_notes_this_version",
    ):
        assert got[key] == want, key
    assert got["paper_date_line_first_version"] == f["days"]["paper_date_line_first_version"]
    assert _finding(after, "one_day_on_every_surface") is True
    assert _finding(after, "stated_day_is_the_day_of_the_last_source_change") is (day is None)
    assert _version_problems(after) == []
    assert _availability_problems(after) == []
    # One line of the paper moves and it is the date line: the option says a build follows.
    old, new = texts[aod.TEX].splitlines(), after[aod.TEX].splitlines()
    moved = [b for a, b in zip(old, new, strict=True) if a != b]
    assert len(moved) == 1 and moved[0].startswith("\\date{")
    assert any("make paper" in line for line in option["then"])


def test_an_edit_whose_text_is_not_there_once_stops():
    texts = aod.read()
    option = aod.options(_facts(texts), texts)["day_of_source"]
    texts["CITATION.cff"] = texts["CITATION.cff"].replace("date-released", "date-issued")
    with pytest.raises(SystemExit, match="occurs 0 times"):
        aod.apply(option, texts)


def test_the_days_are_read_both_ways():
    assert aod.iso("30 November 2026") == "2026-11-30"
    assert aod.in_words("2026-12-02") == "2 December 2026"
    assert aod.iso(aod.in_words("2027-02-09")) == "2027-02-09"


# --- the command -----------------------------------------------------------------


def _watched() -> dict[str, bytes]:
    return {n: (ROOT / n).read_bytes() for n in (*aod.FILES, str(aod.RECORD), str(aod.PAGE))}


def test_check_and_diff_write_nothing(capsys):
    before = _watched()
    assert aod.main(["--check"]) == 0
    assert aod.main(["--option", "cite_arxiv", "--diff"]) == 0
    out = capsys.readouterr().out
    assert f'+    value: "arXiv:{IDENT}"' in out and "+++ b/.zenodo.json" in out
    assert aod.main(["--option", "leave", "--diff"]) == 0
    assert "has no edit" in capsys.readouterr().out
    assert _watched() == before
    for bad in (["--option", "cite_arxiv"], ["--option", "nothing", "--diff"]):
        with pytest.raises(SystemExit):
            aod.main(bad)
    with pytest.raises(ValueError):
        aod.main(["--option", "day_of_source", "--day", "2 December", "--diff"])
    assert _watched() == before


def test_the_makefile_has_the_two_targets():
    make = (ROOT / "Makefile").read_text()
    for target, flag in (
        ("availability-owner-decision", ""),
        ("availability-owner-decision-check", " --check"),
    ):
        assert re.search(
            rf"(?m)^{target}:.*\n\tuv run python scripts/availability_owner_decision.py{flag}$",
            make,
        ), target
        assert target in make.split(".PHONY:", 1)[1].split("\n", 1)[0]


def test_the_documents_send_the_reader_to_the_page():
    for name in ("README.md", "llms.txt", "docs/REPRODUCE.md"):
        assert str(aod.PAGE) in (ROOT / name).read_text(), name
