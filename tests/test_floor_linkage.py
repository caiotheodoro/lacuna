"""A summary keyed by linkage cannot be left without the floor in silence (rule 5, D227).

`scripts/floor_linkage.py` gives every such summary the floor of its own draw or a reason
in words. These tests hold the committed ledger and page to the artifacts, hold each floor
to the draw it is said to be of, and show that a new summary, a moved draw, or a dropped
loss is refused.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

from lacuna import floor

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"


def _script(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def fl():
    return _script("floor_linkage")


@pytest.fixture(scope="module")
def ledger(fl):
    return fl.build()


def test_the_committed_ledger_and_page_are_what_the_script_writes(fl, ledger):
    assert fl.OUT_JSON.read_text() == json.dumps(ledger, indent=1) + "\n"
    assert fl.OUT_MD.read_text() == fl.markdown(ledger)
    assert ledger["post_hoc"] is True


def test_every_summary_has_a_floor_of_its_own_draw_or_a_reason(fl, ledger):
    names = {fl.ident(rel, path, key) for rel, path, key, _s, _d in fl.found(ART)}
    with_floor = {
        fl.ident(s["artifact"].removeprefix("artifacts/"), s["path"], s["key"])
        for s in ledger["summaries"]
    }
    without = set(fl.no_floor_entries())
    assert names == with_floor | without and not with_floor & without
    c = ledger["counts"]
    assert c["summaries"] == len(names)
    assert c["with_a_floor_of_their_own_draw"] == len(with_floor) > 0
    assert c["without_a_floor_said_in_words"] == len(without) == len(ledger["no_floor"])
    for s in ledger["summaries"]:
        assert list(s["floor"]) == list(floor.FLOOR)
        assert s["vs_union_bound"] in (floor.BEATS, floor.NO_MORE, floor.NOT_WORSE, floor.LOSES)


def test_the_walk_sees_what_the_census_lists_and_the_blocks_of_one_summary_it_does_not(fl):
    """The census lists a key only in a block of two summaries or more (`floor_cells`)."""
    import floor_report

    listed = floor_report.not_read()
    seen: dict[str, int] = {}
    for rel, _p, key, _s, _d in fl.found(ART):
        if fl.LINKAGE.match(key):
            seen[f"artifacts/{rel}"] = seen.get(f"artifacts/{rel}", 0) + 1
    for artifact, kinds in listed.items():
        if "linkage" in kinds:
            name = artifact if artifact.startswith("artifacts/") else f"artifacts/{artifact}"
            assert seen.get(name, 0) >= kinds["linkage"]["summaries"], artifact
    alone = [
        (rel, path)
        for rel, path, key, _s, doc in fl.found(ART)
        if key != fl.HEADLINE and path.endswith("parsed_scripts_control/headline")
    ]
    assert alone, "a headline block that holds one summary is read here"


def test_a_copied_headline_is_the_stored_cell_and_its_floor_is_of_that_cell(ledger):
    copies = [s for s in ledger["summaries"] if "copied_fields_equal" in s["held"]]
    assert copies and all("study4" in s["artifact"] for s in copies)
    for s in copies:
        rel, *keys = s["method_from"].removeprefix("artifacts/").split(" ", 1)
        obj = json.loads((ART / rel).read_text())
        # cell names hold a slash (`fin_mid/callid`), so the path is walked greedily
        rest = keys[0]
        while rest:
            k = next(k for k in sorted(obj, key=len, reverse=True) if rest.startswith(k))
            obj, rest = obj[k], rest[len(k) :].lstrip("/")
        assert obj["coverage"] == s["summary"]["coverage"]
        assert "coverage" in s["held"]["copied_fields_equal"]
        assert s["floor"]["union_count"]["coverage"] is not None


def test_a_drawn_floor_is_matched_on_fields_of_the_draw(fl, ledger):
    drawn = [s for s in ledger["summaries"] if "copied_fields_equal" not in s["held"]]
    assert {s["artifact"].rsplit("/", 1)[1] for s in drawn} == {
        "transfer-density.json",
        "transfer-falsegap.json",
        "transfer-mechanism.json",
    }
    for s in drawn:
        src = json.loads((ROOT / s["artifact"]).read_text())
        obj = src
        for k in [p for p in s["path"].split("/") if p] + [s["key"]]:
            obj = obj[k]
        assert all(obj[f] == v for f, v in s["held"].items()), s["key"]
        assert {"reps", "hidden"} <= set(s["held"])
        assert obj["coverage"] == s["summary"]["coverage"]


def test_the_drawn_files_agree_with_their_sources():
    rows = _script("floor_rows_linkage")
    assert rows.check() == []
    for name, artifact in rows.SOURCES.items():
        doc = json.loads((rows.OUT / f"{name}.json").read_text())
        assert doc["post_hoc"] is True and doc["decision"] == rows.DECISION
        assert doc["source_sha256"] == rows.fr.sha256(ART / artifact)
        assert doc["draw_check"]["mismatched"] == 0


def test_no_loss_is_dropped_from_the_page(fl, ledger):
    lost = [s for s in ledger["summaries"] if s["vs_union_bound"] == floor.LOSES]
    assert lost, "the unflattering rows are in the ledger"
    assert ledger["vs_union_bound_tally"][floor.LOSES] == len(lost)
    page = fl.OUT_MD.read_text()
    part = page.split("## 3. The summaries that lose")[1].split("## 4.")[0]
    assert f"({len(lost)})" in part.splitlines()[0]
    assert sum(line.startswith("- `artifacts/") for line in part.splitlines()) == len(lost)
    for s in lost:
        assert f"`{s['artifact']}` `{s['path'] or '/'}` `{s['key']}`: coverage" in part
        assert s["summary"]["coverage"] < s["floor"]["union_bound"]["coverage"]
    # a method that covers less than the count where nothing is hidden is among them
    assert any(
        s["held"].get("hidden") == 0.0 and s["floor"]["union_count"]["coverage"] == 1.0
        for s in lost
    )


def test_the_verdict_is_the_library_s(fl, ledger):
    for s in ledger["summaries"]:
        again = floor.against_union_bound(s["summary"], s["floor"]["union_bound"], fl.NOMINAL)
        assert again == s["vs_union_bound"]


# --- what is refused --------------------------------------------------------------------


@pytest.fixture
def tree(tmp_path, fl):
    """The artifacts the ledger reads, copied, with the list of exemptions."""
    art = tmp_path / "artifacts"
    for sub in ("robustness", "floor"):
        shutil.copytree(ART / sub, art / sub)
    listed = tmp_path / "no_floor.json"
    listed.write_text(fl.NO_FLOOR.read_text())
    assert fl.build(art, listed)["counts"] == fl.build()["counts"]
    return art, listed


def _edit(path: Path, fn) -> None:
    doc = json.loads(path.read_text())
    fn(doc)
    path.write_text(json.dumps(doc, indent=2) + "\n")


def test_a_new_summary_keyed_by_linkage_is_refused(fl, tree):
    art, listed = tree
    (art / "robustness" / "new-battery.json").write_text(
        json.dumps({"cells": {"a": {"signature": {"coverage": 0.5, "reps": 10}}}})
    )
    with pytest.raises(fl.Unresolved, match=r"new-battery\.json#/cells/a/signature"):
        fl.build(art, listed)


def test_a_new_place_in_a_known_artifact_is_refused(fl, tree):
    art, listed = tree

    def add(doc):
        doc["another_control"] = {"headline": {"callid": {"coverage": 0.99}}}

    _edit(art / "robustness" / "study4-adversary-s4-l2.json", add)
    with pytest.raises(fl.Unresolved, match="another_control/headline/callid"):
        fl.build(art, listed)


def test_a_headline_that_is_no_longer_the_stored_cell_is_refused(fl, tree):
    art, listed = tree
    p = art / "robustness" / "study4-replication-s4-qwen-backoffice.json"
    text = p.read_text()
    doc = json.loads(text)
    doc["headline"]["signature"]["coverage"] += 0.01
    p.write_text(json.dumps(doc, indent=2) + "\n")
    with pytest.raises(fl.Unresolved, match="headline/signature"):
        fl.build(art, listed)


def test_a_source_changed_after_its_floor_was_drawn_is_refused(fl, tree):
    art, listed = tree
    p = art / "robustness" / "transfer-density.json"
    p.write_text(p.read_text() + "\n")
    with pytest.raises(fl.Unresolved, match="changed since"):
        fl.build(art, listed)


def test_a_floor_of_another_draw_is_refused(fl, tree):
    art, listed = tree

    def move(doc):
        doc["rows"]["runs"]["transfer"]["variants"]["signature"]["draw"]["mean_union"] += 1

    _edit(art / "floor" / "linkage" / "transfer-falsegap.json", move)
    with pytest.raises(fl.Unresolved, match="is not this summary's draw"):
        fl.build(art, listed)


def test_a_missing_floor_file_is_refused_and_an_entry_with_words_is_listed_not_read(fl, tree):
    art, listed = tree
    (art / "floor" / "linkage" / "transfer-density.json").unlink()
    with pytest.raises(fl.Unresolved, match="does not exist"):
        fl.build(art, listed)
    name = "robustness/transfer-density.json#/cells/10x10/signature"
    rest = [
        n
        for rel, path, key, _s, _d in fl.found(art)
        if rel == "robustness/transfer-density.json" and (n := fl.ident(rel, path, key))
    ]

    def add(doc):
        for n in rest:
            doc["no_floor"][n] = {"why": "w", "closes": "c", "decision": "D999"}

    _edit(listed, add)
    got = fl.build(art, listed)
    assert name in rest
    assert got["counts"]["without_a_floor_said_in_words"] == len(fl.no_floor_entries()) + len(rest)
    assert not [s for s in got["summaries"] if "transfer-density" in s["artifact"]]
    assert "transfer-density" in fl.markdown(got).split("## 5.")[1]


def test_an_entry_for_no_summary_or_for_one_with_a_floor_is_refused(fl, tree):
    art, listed = tree
    keep = listed.read_text()
    entry = {"why": "w", "closes": "c", "decision": "D999"}
    _edit(listed, lambda d: d["no_floor"].update({"robustness/gone.json#/x/signature": entry}))
    with pytest.raises(fl.Unresolved, match="no such summary"):
        fl.build(art, listed)
    listed.write_text(keep)
    has = "robustness/transfer-density.json#/cells/10x10/oracle"
    _edit(listed, lambda d: d["no_floor"].update({has: entry}))
    with pytest.raises(fl.Unresolved, match="a rule gives it one"):
        fl.build(art, listed)


@pytest.mark.parametrize("field", ["why", "closes", "decision"])
def test_an_entry_without_its_words_is_refused(fl, tree, field):
    _art, listed = tree

    def blank(doc):
        next(iter(doc["no_floor"].values()))[field] = " "

    _edit(listed, blank)
    with pytest.raises(SystemExit, match=field):
        fl.no_floor_entries(listed)


def test_the_entries_name_a_decision_that_exists(fl):
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    for name, e in fl.no_floor_entries().items():
        assert f"**{e['decision']}." in decisions, name
