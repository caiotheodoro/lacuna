"""The records under tests/fixtures/repro that hold a coverage are out of the floor census
by a rule, not by an omission (rule 5, D269).

`scripts/floor_census_fixtures.py` lists every such record with its floor rows or with the
block of an artifact where they are. These tests hold the committed record and page to the
folder, count the figures again by a route the script does not take, and show that a new
record, a dropped floor row, a moved cell or a false reason is refused.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"


def _script(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def fc():
    return _script("floor_census_fixtures")


@pytest.fixture(scope="module")
def record(fc):
    return fc.build()


@pytest.fixture()
def copy(fc, tmp_path):
    """The records the rules name, one record of the rig, and the rules, in a folder of
    their own: (folder, rules path)."""
    folder = tmp_path / "repro"
    folder.mkdir()
    rules = json.loads(fc.RULES.read_text())
    for name in [*rules["files"], "rig_smoke.json"]:
        shutil.copy(FIXTURES / name, folder / name)
    shutil.copy(fc.RULES, tmp_path / "rules.json")
    return folder, tmp_path / "rules.json"


def _edit(path: Path, change) -> None:
    doc = json.loads(path.read_text())
    change(doc)
    path.write_text(json.dumps(doc, indent=1) + "\n")


# --- the committed files ------------------------------------------------------------------


def test_the_record_and_the_page_are_current(fc, record):
    assert fc.OUT_JSON.read_text() == fc.egp.dumps_compressed(record)
    assert fc.OUT_MD.read_text() == fc.markdown(record)


def test_a_copy_of_the_folder_gives_the_same_record(fc, record, copy):
    """The record depends on the files with a figure and on nothing else in the folder: a
    record of a run added beside them (as a walk of the release adds) does not move it."""
    folder, rules = copy
    again = fc.build(folder, rules)
    for key in ("totals", "files", "if_the_census_read_the_folder"):
        assert again[key] == record[key], key


def test_the_record_holds_no_figure_of_its_own(fc):
    """The script skips its own record; that is safe only while the record has no figure
    and no number that says cover."""
    doc = json.loads(fc.egp.decode_compressed(fc.OUT_JSON.read_text(), str(fc.OUT_JSON)))
    assert fc.figures(doc, []) == []
    assert fc.cover_words(doc, {}) == []
    assert not fc.TEXT_FIGURE.findall(fc.OUT_JSON.read_text())


def test_the_floor_report_names_the_page_and_reads_no_file_of_the_folder(fc):
    md = (ROOT / "docs" / "FLOOR-REPORT.md").read_text()
    assert "docs/FLOOR-CENSUS-FIXTURES.md" in md and fc.DECISION in md
    assert not [p for p in fc.report.artifacts() if FIXTURES in p.parents]
    census = json.loads(fc.report.OUT_JSON.read_text())["census"]
    assert not [rel for rel in census if "fixtures" in rel]


# --- the counts, by another route ---------------------------------------------------------


def test_the_counts_are_the_ones_the_text_of_the_files_gives(record):
    """Counted here from the bytes: every `"coverage": <number>` and `"cover": <number>` of
    every file of the folder, and the floor rows as the names in front of them. No function
    of the script or of the library is called."""
    figure = re.compile(r'"(?:coverage|cover)":\s*-?[0-9]')
    floor_row = re.compile(
        r'"(?:trust_trace|union_count|union_bound|auditor_count)(?:@[^"]*)?":\s*\{[^{}]*?'
        r'"(?:coverage|cover)":\s*-?[0-9]'
    )
    per_file, rows = {}, {}
    for p in sorted(FIXTURES.glob("*.json")):
        if p.name == "floor_census_fixtures.json":
            continue
        n = len(figure.findall(p.read_text()))
        if n:
            per_file[p.name] = n
            rows[p.name] = len(floor_row.findall(p.read_text()))
    keyed = {
        name: sum(n for shape, n in f["by_shape"].items() if shape.startswith("a dict"))
        for name, f in record["files"].items()
    }
    assert {k: v for k, v in keyed.items() if v} == per_file
    assert {n: f["floor_rows"] for n, f in record["files"].items() if n in rows} == rows
    # the rows a rule names are fields of a row, which the text count above cannot see
    in_rows = sum(record["files"][n]["figures"] - keyed[n] for n in keyed)
    assert sum(per_file.values()) + in_rows == record["totals"]["figures"]


def test_the_totals_add_up(record):
    t, files = record["totals"], record["files"]
    assert t["files_with_a_figure"] == len(files) == sum(t["files_by_kind"].values())
    assert t["figures"] == (
        t["floor_rows"] + t["methods_with_the_floor_beside"] + t["figures_with_no_floor_beside"]
    )
    for name, f in files.items():
        assert f["figures"] == sum(f["by_shape"].values()), name
        assert f["figures_with_no_floor_beside"] == sum(
            r["figures"] for r in f["no_floor_beside"]
        ), name
    assert t["figures_with_no_floor_beside"] == (
        t["of_them_with_the_floor_in_an_artifact_the_census_reads"]
        + t["of_them_not_a_coverage_of_an_interval"]
    )


def test_every_block_with_methods_and_the_floor_has_all_three_rows(fc):
    """Read from the files here: wherever a floor row is a figure, the other two are in
    the same dict. So no record of the folder holds part of a floor."""
    names = {"trust_trace", "union_count", "union_bound"}
    for name in json.loads(fc.RULES.read_text())["files"]:
        for path, d, _parent in fc.dicts(json.loads((FIXTURES / name).read_text())):
            got = {
                k.split("@")[0]
                for k, v in d.items()
                if isinstance(v, dict)
                and k.split("@")[0] in names
                and fc.numeric(v.get("coverage"))
            }
            assert got in (set(), names), f"{name}#{path}"


def test_what_the_census_would_add_is_what_its_own_functions_give(fc, record):
    """Section 3 against the census's functions called on one file here."""
    from lacuna import floor

    c = record["if_the_census_read_the_folder"]
    doc = json.loads((FIXTURES / "sim_gate_owner_attack.json").read_text())
    blocks = fc.report._blocks(doc)
    assert c["files"]["sim_gate_owner_attack.json"]["blocks"] == len(blocks)
    assert all(not floor.missing_floor(rows) for _path, rows in blocks)
    # a gate the record weighs is no estimator of the census, and of no kind it lists
    assert "refuse_tolerant" in c["keys_of_no_kind"]
    assert not fc.report.ESTIMATOR.match("refuse_tolerant")
    assert c["tests_test_floor_would_fail_on_them"]
    assert c["blocks_it_would_add"] == sum(f["blocks"] for f in c["files"].values())


# --- what is refused ----------------------------------------------------------------------


def test_a_new_record_with_a_coverage_and_no_rule_is_refused(fc, copy):
    folder, rules = copy
    (folder / "new_record.json").write_text(
        json.dumps({"cells": {"a": {"ll_bic": {"coverage": 0.5}}}})
    )
    with pytest.raises(SystemExit, match="new_record.json holds a figure"):
        fc.build(folder, rules)


def test_a_new_record_without_a_coverage_changes_nothing(fc, record, copy):
    folder, rules = copy
    (folder / "fresh_clone_lanes_0000000.json").write_text(json.dumps({"steps": [1, 2]}))
    assert fc.build(folder, rules)["files"] == record["files"]


def test_a_dropped_floor_row_is_refused(fc, copy):
    """A block that loses a floor row leaves its methods with no floor beside them and no
    reason: the script stops and does not count them as covered."""
    folder, rules = copy

    def drop(doc):
        world = next(iter(doc["seeded"].values()))
        del world["estimators"]["union_bound"]

    _edit(folder / "sim_gate_owner_attack.json", drop)
    with pytest.raises(SystemExit, match="no floor beside it and no reason"):
        fc.build(folder, rules)


def test_a_reason_for_a_figure_that_has_its_floor_is_refused(fc, copy):
    folder, rules = copy

    def add(doc):
        doc["files"]["sim_gate_owner_attack.json"]["no_floor_beside"] = [
            {"at": "/seeded/*/estimators/lc", "what": "x", "why": "x", "floor_in": None}
        ]

    _edit(rules, add)
    with pytest.raises(SystemExit, match="has its floor, and a rule gives a reason"):
        fc.build(folder, rules)


def test_a_reason_that_matches_nothing_and_a_rule_with_no_file_are_refused(fc, copy):
    folder, rules = copy
    original = rules.read_text()

    def stale_reason(doc):
        doc["files"]["sim_knife_edge.json"]["no_floor_beside"].append(
            {"at": "/scenarios/*/gone", "what": "x", "why": "x", "floor_in": None}
        )

    _edit(rules, stale_reason)
    with pytest.raises(SystemExit, match="matches no figure"):
        fc.build(folder, rules)
    rules.write_text(original)
    (folder / "sim_knife_edge.json").write_text("{}\n")
    with pytest.raises(SystemExit, match="which holds no figure"):
        fc.build(folder, rules)


def test_a_copy_that_is_not_the_artifacts_cell_is_refused(fc, copy):
    folder, rules = copy

    def move(doc):
        cell = next(iter(doc["scenarios"].values()))["summary_committed"]
        cell["coverage"] = round(cell["coverage"] - 0.001, 6)

    _edit(folder / "sim_knife_edge.json", move)
    with pytest.raises(SystemExit, match="is not the figure the rule calls a copy"):
        fc.build(folder, rules)


def test_a_record_of_another_seed_is_refused(fc, copy):
    """`the same tables as the artifact's cell` is held on the seed and the count of
    replicates the record names."""
    folder, rules = copy
    _edit(folder / "sim_gate_owner_choice.json", lambda doc: doc.update(seed=doc["seed"] + 1))
    with pytest.raises(SystemExit, match="is not the artifact's `seed`"):
        fc.build(folder, rules)


def test_a_floor_said_to_be_in_a_block_that_lacks_it_is_refused(fc, copy):
    folder, rules = copy

    def elsewhere(doc):
        for r in doc["files"]["sim_gate_owner_choice.json"]["no_floor_beside"]:
            r["floor_in"]["artifact"] = "robustness/selection-coverage.json"
            r["floor_in"]["block"] = "/nowhere/{1}"

    _edit(rules, elsewhere)
    with pytest.raises(SystemExit, match="no such block"):
        fc.build(folder, rules)

    def other_set(doc):
        for r in doc["files"]["sim_gate_owner_choice.json"]["no_floor_beside"]:
            r["floor_in"]["artifact"] = "sim_coverage.json"
            r["floor_in"]["block"] = "/scenarios/{1}"

    _edit(rules, other_set)
    with pytest.raises(SystemExit, match="not the three"):
        fc.build(folder, rules)


def test_a_fraction_under_a_key_that_says_cover_is_refused_until_a_rule_names_it(fc, copy):
    folder, rules = copy
    (folder / "new_record.json").write_text(json.dumps({"lc": {"interval_coverage": 0.91}}))
    with pytest.raises(SystemExit, match="a number under a key that says cover"):
        fc.build(folder, rules)
    # the rig's own such number is named by a rule; without the rule it is refused too
    (folder / "new_record.json").unlink()
    _edit(rules, lambda doc: doc["numbers_that_say_cover_and_are_not_a_coverage"].clear())
    with pytest.raises(SystemExit, match="rig_smoke.json#/headline/plane_a/link_coverage"):
        fc.build(folder, rules)


def test_the_second_walk_is_a_check_that_can_fail(fc, copy, monkeypatch):
    folder, rules = copy
    real = fc.recount

    def one_less(doc):
        counts = real(doc)
        counts[fc.BESIDE] -= 1
        return counts

    monkeypatch.setattr(fc, "recount", one_less)
    with pytest.raises(SystemExit, match="a second walk counts"):
        fc.build(folder, rules)


def test_the_census_reading_the_folder_is_refused(fc, copy, monkeypatch):
    """If the census is ever pointed at the folder, the figures would be counted in both
    places: the script stops until one of the two is changed."""
    folder, rules = copy
    monkeypatch.setattr(fc.report, "artifacts", lambda: [folder / "kernel_sensitivity.json"])
    with pytest.raises(SystemExit, match="would be counted here and there"):
        fc.build(folder, rules)


def test_a_stale_record_fails_the_check(fc, record, tmp_path, monkeypatch, capsys):
    out = tmp_path / "record.json"
    doc = json.loads(json.dumps(record))
    doc["totals"]["figures"] += 1
    out.write_text(json.dumps(doc, indent=1) + "\n")
    monkeypatch.setattr(fc, "OUT_JSON", out)
    with pytest.raises(SystemExit, match="is stale"):
        fc.main(["--check"])
    # and the check passes on the record as built (the page's first line names the record's
    # path, so the page is made for this path first)
    out.write_text(fc.egp.dumps_compressed(record))
    page = tmp_path / "page.md"
    monkeypatch.setattr(fc, "OUT_MD", page)
    page.write_text(fc.markdown(record))
    fc.main(["--check"])
    assert "current" in capsys.readouterr().out
