"""The table of recorded `make repro-fresh` runs in docs/REPRODUCE.md is what the reports
under tests/fixtures/repro give, cell for cell: a report replaced without the table being
rewritten fails here, and so does a row typed by hand."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("repro_runs", ROOT / "scripts/repro_runs.py")
rr = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rr
spec.loader.exec_module(rr)


def _report(**over) -> dict:
    base = {
        "commit": "ab" * 20,
        "verdict": "failed",
        "not_requested": [],
        "environment": {"python": "3.11.0", "implementation": "CPython", "numpy": "2.0.0"},
        "steps": [
            {"step": "install", "status": "passed"},
            {"step": "paper", "status": "unavailable"},
            {"step": "dataset", "status": "failed"},
        ],
    }
    return base | over


def test_the_committed_table_is_the_one_the_reports_give():
    found = rr.reports()
    assert found, "no recorded report"
    doc = rr.DOC.read_text()
    assert rr.render(doc, found) == doc
    assert rr.main(["--check"]) == 0


def test_every_recorded_report_has_a_row_with_its_commit_and_verdict():
    doc = rr.DOC.read_text()
    block = doc.split(rr.BEGIN)[1].split(rr.END)[0]
    for name, report in rr.reports():
        (line,) = [ln for ln in block.splitlines() if f"`{name}`" in ln]
        assert f"`{report['commit'][:12]}`" in line and f"`{report['verdict']}`" in line


def test_a_row_puts_each_step_under_its_own_status_and_never_under_passed():
    cells = [c.strip() for c in rr.row("r.json", _report()).strip("|").split("|")]
    assert cells[0] == "`r.json`" and cells[1] == "`abababababab`"
    assert cells[3] == "one" and cells[4] == "`failed`"
    assert cells[5:9] == ["`install`", "`dataset`", "`paper`", "none"]
    assert cells[9] == "not run" and cells[10] == "not run"
    assert len(cells) == rr.HEAD.count("|") - 1


def test_a_run_in_lanes_is_shown_as_one_and_counts_the_clones_its_steps_ran_in():
    report = _report() | {"lanes": True}
    lanes = iter(["build", "dataset", "build", "test"])
    report["steps"] = [s | {"lane": next(lanes)} for s in report["steps"]]
    used = len({s["lane"] for s in report["steps"]})
    cells = [c.strip() for c in rr.row("r.json", report).strip("|").split("|")]
    assert cells[3] == f"{used}, `--lanes`"


def _test_step(tail: list[str] | None, status: str = "passed") -> dict:
    step = {"step": "test", "status": status}
    return step if tail is None else step | {"output_tail": tail}


def test_the_test_cell_is_the_count_pytest_printed_and_never_a_bare_pass():
    tail = ["", "-- Docs: https://docs.pytest.org/", "1091 passed, 18 skipped, 8 warnings in 9.27s"]
    cells = [c.strip() for c in rr.row("r.json", _report(steps=[_test_step(tail)])).split("|")]
    assert cells[10] == "1091 passed, 18 skipped"
    # The time and the warnings are not carried: the table has no seconds.
    assert "9.27" not in cells[10] and "warnings" not in cells[10]
    failed = ["FAILED tests/test_x.py::test_y - assert 1 == 2", "2 failed, 40 passed in 3.1s"]
    assert rr._tests(_report(steps=[_test_step(failed, "failed")])) == "2 failed, 40 passed"
    # A report that kept no count is not given one, and a step that did not run has none.
    assert rr._tests(_report(steps=[_test_step(None)])) == "passed, no count kept"
    assert rr._tests(_report(steps=[_test_step(["Killed"], "failed")])) == "failed, no count kept"
    assert rr._tests(_report(steps=[_test_step(None, "unavailable")])) == "not run"
    assert rr._tests(_report()) == "not run"
    report = _report(steps=[_test_step(tail)])
    report["environment"]["optional_features"] = {
        "features": {"dataset": {"installed": False}, "paper": {"installed": True}}
    }
    assert rr._tests(report) == (
        "1091 passed, 18 skipped; features: dataset missing, paper present"
    )


def test_the_committed_test_cell_is_in_the_report_it_is_read_from():
    doc = rr.DOC.read_text()
    block = doc.split(rr.BEGIN)[1].split(rr.END)[0]
    for name, report in rr.reports():
        (line,) = [ln for ln in block.splitlines() if f"`{name}`" in ln]
        cell = [c.strip() for c in line.split("|")][10]
        (step,) = [s for s in report["steps"] if s["step"] == "test"] or [None]
        if step is None or "no count kept" in cell or cell == "not run":
            continue
        last = [ln for ln in step["output_tail"] if " passed" in ln or " failed" in ln][-1]
        for part in cell.split(", "):
            assert part in last, (part, last)


def test_a_headline_that_differs_inside_the_envelope_is_not_shown_as_exact():
    step = {
        "step": "repro-headline",
        "status": "passed",
        "headline": {"outcome": "envelope", "failures": [], "drift_within_envelope": [1, 2]},
    }
    line = rr.row("r.json", _report(steps=[step], verdict="reproduced"))
    assert "`envelope`, 2 cell(s) differ inside the envelope" in line
    step["headline"] = {"outcome": "exact", "failures": [], "drift_within_envelope": []}
    line = rr.row("r.json", _report(steps=[step], verdict="reproduced"))
    assert line.rstrip(" |").endswith("`exact`")


def test_a_stale_table_fails_the_check(tmp_path, monkeypatch):
    doc = tmp_path / "REPRODUCE.md"
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "fresh_clone_a.json").write_text(json.dumps(_report()))
    monkeypatch.setattr(rr, "DOC", doc)
    monkeypatch.setattr(rr, "FIXTURES", fixtures)
    monkeypatch.setattr(rr, "reports", lambda: rr._reports(fixtures))
    doc.write_text(
        f"before\n{rr.BEGIN}\nold\n{rr.END}\nbetween\n{rr.CMP_BEGIN}\nold\n{rr.CMP_END}\nafter\n"
    )
    assert rr.main(["--check"]) == 1
    assert rr.main([]) == 0
    text = doc.read_text()
    assert text.startswith("before\n") and text.endswith("\nafter\n") and "old" not in text
    assert "\nbetween\n" in text
    assert rr.main(["--check"]) == 0
    (fixtures / "fresh_clone_a.json").write_text(json.dumps(_report(verdict="incomplete")))
    assert rr.main(["--check"]) == 1


def test_no_report_and_no_markers_are_never_a_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(rr, "reports", lambda: [])
    assert rr.main(["--check"]) == 1
    with pytest.raises(SystemExit):
        rr.render("no markers here", [("r.json", _report())])
    # The second table has markers of its own, and a document without them is refused.
    with pytest.raises(SystemExit):
        rr.render(f"{rr.BEGIN}\n{rr.END}\n", [("r.json", _report())])


@pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
@pytest.mark.parametrize("name", [name for name, _ in rr.reports()])
def test_a_recorded_report_names_a_commit_this_history_leads_from(name):
    """A report of a commit HEAD does not descend from says nothing about HEAD's past. A
    clone too shallow to hold the commit cannot tell, and is skipped, not passed."""
    s = rr.since(dict(rr.reports())[name])
    if not s["known"]:
        pytest.skip(f"commit {s['commit'][:12]} is not in this clone's history")
    assert s["ancestor_of_head"], f"{name} names {s['commit'][:12]}, not an ancestor of HEAD"


@pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
def test_since_says_when_a_commit_is_not_in_the_history():
    assert rr.since({"commit": "0" * 40}) == {"commit": "0" * 40, "known": False}


# The reports set beside one another (D185).


def _whole(lanes: bool, drift: list[str], test_s: float, tail: list[str] | None = None) -> dict:
    steps = [
        {"step": "install", "status": "passed", "seconds": 1.0},
        {"step": "test", "status": "passed", "seconds": test_s, "output_tail": tail or []},
        {
            "step": "repro-headline",
            "status": "passed",
            "seconds": 30.0,
            "headline": {
                "outcome": "envelope" if drift else "exact",
                "failures": [],
                "drift_within_envelope": drift,
                "numerics": {"blas_kernel": "Haswell"},
            },
        },
    ]
    report = _report(steps=steps, verdict="reproduced")
    if lanes:
        names = iter(["build", "test", "headline"])
        report["steps"] = [s | {"lane": next(names)} for s in steps]
        report |= {
            "lanes": True,
            "lane_installs": [
                {"step": "install", "status": "passed", "seconds": 2.0, "lane": "test"},
                {"step": "install", "status": "passed", "seconds": 4.0, "lane": "headline"},
            ],
            "declared_environment": {"LACUNA_DATASET_TESTS_SHARDS": "4"},
        }
    return report


def _cmp_cells(name: str, found: list[tuple[str, dict]]) -> list[str]:
    return [c.strip() for c in rr.compare_row(name, found).strip().strip("|").split("|")]


def test_the_compared_row_sums_seconds_by_lane_and_never_calls_the_sum_a_wait():
    found = [
        ("a.json", _whole(True, ["x: 1 != 2"], 100.0)),
        ("b.json", _whole(False, ["x: 1 != 2"], 50.0)),
    ]
    a, b = _cmp_cells("a.json", found), _cmp_cells("b.json", found)
    assert len(a) == len(b) == rr.CMP_HEAD.count("|") - 1
    # Every step and every lane's install is in the sum; the longest lane has its install.
    assert a[8] == "137" and a[9] == "102"
    assert b[8] == "81" and b[9] == "one clone: the sum"
    assert a[2] == "3, `--lanes`" and b[2] == "one"
    assert a[3] == b[3] == f"3 of {rr.N_STEPS}"
    assert a[10] == "`LACUNA_DATASET_TESTS_SHARDS=4`" and b[10] == "not recorded"
    assert a[7] == b[7] == "Haswell"


def test_the_compared_row_names_the_reports_with_the_same_cells_and_no_others():
    found = [
        ("a.json", _whole(True, ["x: 1 != 2", "y: 3 != 4"], 1.0)),
        ("b.json", _whole(False, ["x: 1 != 2", "y: 3 != 4"], 1.0)),
        ("c.json", _whole(False, ["x: 1 != 2", "y: 3 != 5"], 1.0)),  # one value differs
        ("d.json", _report()),  # no headline step
    ]
    assert _cmp_cells("a.json", found)[5:7] == ["2", "`b.json`"]
    assert _cmp_cells("c.json", found)[5:7] == ["2", "no other report"]
    assert _cmp_cells("d.json", found)[5:7] == ["not run", "not run"]
    assert _cmp_cells("d.json", found)[4] == "not run"
    assert _cmp_cells("d.json", found)[7] == "not recorded"


def test_the_mutation_cell_is_the_line_the_clone_printed_without_its_seconds():
    line = rr.MUTATIONS + "9 passed, 0 skipped, all 9 collected, in 4 shares, 77 s"
    found = [("a.json", _whole(False, [], 1.0, ["x", line, "12 passed in 3s"]))]
    assert _cmp_cells("a.json", found)[4] == "9 passed, 0 skipped, all 9 collected, in 4 shares"
    found = [("a.json", _whole(False, [], 1.0, ["12 passed in 3s"]))]
    assert _cmp_cells("a.json", found)[4] == "no such line kept"


def test_the_committed_compared_table_is_read_from_the_reports():
    doc = rr.DOC.read_text()
    found = rr.reports()
    block = doc.split(rr.CMP_BEGIN)[1].split(rr.CMP_END)[0]
    assert block.strip() == rr.compare_table(found)
    for name, report in found:
        (line,) = [ln for ln in block.splitlines() if ln.startswith(f"| `{name}`")]
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        assert cells[1] == f"`{report['commit'][:12]}`"
        seconds = [r.get("seconds", 0.0) for r in report["steps"]]
        seconds += [r["seconds"] for r in report.get("lane_installs") or []]
        assert cells[8] == f"{sum(seconds):.0f}"


def test_the_count_of_steps_is_the_scripts():
    spec = importlib.util.spec_from_file_location(
        "fc_for_rr", ROOT / "scripts/fresh_clone_repro.py"
    )
    fc = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = fc
    spec.loader.exec_module(fc)
    assert rr.N_STEPS == len(fc.NAMES)


def test_the_stopped_run_at_the_tip_is_kept_and_is_not_a_report():
    """D185: lanes killed by SIGTERM say nothing about the commit; the record stays visible."""
    path = rr.FIXTURES / "stopped_lanes_7e63ea4.json"
    record = json.loads(path.read_text())
    assert path.name not in [name for name, _ in rr.reports()]
    assert record["verdict"] != "reproduced" and record["source_report_committed"] is False
    killed = [s for s in record["steps"] if s["status"] != "passed"]
    assert killed and all(s["output_tail_names_sigterm"] is True for s in killed)
    # No tail is kept, so no path of the machine that ran it is.
    assert all("output_tail" not in s for s in record["steps"])


def test_a_report_of_a_run_taken_up_again_says_so_in_both_tables():
    """D188: a resumed run's steps did not all run in one go, and the tables do not hide it."""
    plain = _report()
    again = _report(resumed={"times": 2, "carried_steps": ["install"], "states_sha256": ["a", "b"]})
    assert "taken up" not in rr.row("r.json", plain)
    assert "| one, taken up 2 time(s) with `--resume` |" in rr.row("r.json", again)
    lanes = again | {"lanes": True, "steps": [s | {"lane": "build"} for s in again["steps"]]}
    assert "| 1, `--lanes`, taken up 2 time(s) with `--resume` |" in rr.row("r.json", lanes)
    assert "taken up 2 time(s)" in rr.compare_row("r.json", [("r.json", lanes)])
    # No report on record was made that way; one that is says so in its own text.
    for _name, report in rr.reports():
        assert ("resumed" in report) == any(s.get("carried") for s in report["steps"])


def test_the_unfinished_run_at_the_wave_7_tip_is_kept_and_is_not_a_report():
    """D188: `test` failed on the two release-holder tests; `repro-headline` had not ended."""
    path = rr.FIXTURES / "unfinished_lanes_f00de30.json"
    record = json.loads(path.read_text())
    assert path.name not in [name for name, _ in rr.reports()]
    assert record["commit"].startswith("f00de30") and record["verdict"] == "unfinished"
    assert record["pending"] == ["repro-headline"] and record["not_requested"] == ["dataset"]
    by = {s["step"]: s for s in record["steps"]}
    assert [n for n, s in by.items() if s["status"] != "passed"] == ["test"]
    test = by["test"]
    assert test["status"] == "failed" and "signal" not in test
    marks = test["pytest"]
    assert (
        sorted(i.split("::")[0] for i in marks["failed_ids"])
        == ["tests/test_release_manifest.py"] * 2
    )
    assert marks["failure_marks"] == 2 == len(marks["failed_ids"])
    # The fault D188 names: two lines of the failure section were counted as E marks.
    last = [ln for ln in test["output_tail"] if " passed" in ln and " failed" in ln][-1]
    ran = sum(int(n) for n, w in re.findall(r"(\d+) (failed|passed|skipped)", last))
    assert marks["error_marks"] == 2 and marks["marks"] == ran + 2
    assert marks["failure_positions"][2:] == [ran, ran + 1]
    assert "/home/" not in path.read_text()


def test_the_report_of_the_wave_7_tip_is_failed_and_agrees_with_its_state_file():
    """D188: the run ended `failed` on `test` alone, and its report is in the tables as that."""
    report = dict(rr.reports())["fresh_clone_lanes_f00de30.json"]
    state = json.loads((rr.FIXTURES / "unfinished_lanes_f00de30.json").read_text())
    assert report["verdict"] == "failed" and report["commit"] == state["commit"]
    assert "resumed" not in report and "pending" not in report
    by = {s["step"]: s for s in report["steps"]}
    assert [n for n, s in by.items() if s["status"] != "passed"] == ["test"]
    assert by["test"] == next(s for s in state["steps"] if s["step"] == "test")
    assert by["repro-headline"]["headline"]["failures"] == []
    assert "| `failed` |" in rr.row("fresh_clone_lanes_f00de30.json", report)


def test_the_report_of_the_first_wave_9_holder_is_reproduced_and_says_what_it_was_not_asked():
    """D213: the first report of a clone made at a release holder (D202's order). Every
    step it was asked for passed, the two holder tests among the tests; `dataset` was not
    asked for and the report says so."""
    report = dict(rr.reports())["fresh_clone_lanes_a729ad9.json"]
    assert report["verdict"] == "reproduced" and report["exit_status"] == 0
    assert report["commit"].startswith("a729ad9") and report["source_worktree_dirty"] is False
    assert report["not_requested"] == ["dataset"]
    assert "resumed" not in report and "pending" not in report
    by = {s["step"]: s for s in report["steps"]}
    assert len(by) == 11 and all(s["status"] == "passed" for s in by.values())
    assert by["repro-headline"]["headline"]["failures"] == []
    assert "| `reproduced` |" in rr.row("fresh_clone_lanes_a729ad9.json", report)
    path = rr.FIXTURES / "fresh_clone_lanes_a729ad9.json"
    assert "/home/" not in path.read_text()


def test_the_report_of_the_first_wave_10_holder_is_reproduced_with_the_dataset_step():
    """D226: the report of a clone made at a release holder (D202's order) that was asked
    for every step, `dataset` among them (D216). Every step passed, the two holder tests
    among the tests, and nothing was left unasked."""
    report = dict(rr.reports())["fresh_clone_lanes_7675755.json"]
    assert report["verdict"] == "reproduced" and report["exit_status"] == 0
    assert report["commit"].startswith("7675755") and report["source_worktree_dirty"] is False
    assert report["not_requested"] == []
    assert "resumed" not in report and "pending" not in report
    by = {s["step"]: s for s in report["steps"]}
    assert len(by) == 12 and all(s["status"] == "passed" for s in by.values())
    assert by["repro-headline"]["headline"]["failures"] == []
    assert "| `reproduced` |" in rr.row("fresh_clone_lanes_7675755.json", report)
    path = rr.FIXTURES / "fresh_clone_lanes_7675755.json"
    assert "/home/" not in path.read_text()


def test_the_report_of_the_first_wave_12_holder_is_reproduced_and_says_what_it_was_not_asked():
    """D248: the report of a clone made at the first holder of the twelfth wave (D202's
    order). Every step it was asked for passed, the holder tests among the tests;
    `dataset` was not asked for and the report says so."""
    report = dict(rr.reports())["fresh_clone_lanes_8879672.json"]
    assert report["verdict"] == "reproduced" and report["exit_status"] == 0
    assert report["commit"].startswith("8879672") and report["source_worktree_dirty"] is False
    assert report["not_requested"] == ["dataset"]
    assert "resumed" not in report and "pending" not in report
    by = {s["step"]: s for s in report["steps"]}
    assert len(by) == 11 and all(s["status"] == "passed" for s in by.values())
    assert by["repro-headline"]["headline"]["failures"] == []
    assert "| `reproduced` |" in rr.row("fresh_clone_lanes_8879672.json", report)
    path = rr.FIXTURES / "fresh_clone_lanes_8879672.json"
    assert "/home/" not in path.read_text()


def test_the_report_of_the_first_wave_13_holder_is_reproduced_with_the_dataset_step_and_its_load():
    """D260: the report of a clone made at the first holder of the thirteenth wave (D202's
    order), the second of two attempts there. Every step passed, `dataset` among them
    with its reading (D253); the report holds the load it began under, which was not
    quiet by its own rule, and what was said of the machine."""
    report = dict(rr.reports())["fresh_clone_lanes_d8d5b6c.json"]
    assert report["verdict"] == "reproduced" and report["exit_status"] == 0
    assert report["commit"].startswith("d8d5b6c") and report["source_worktree_dirty"] is False
    assert report["not_requested"] == []
    assert "resumed" not in report and "pending" not in report
    by = {s["step"]: s for s in report["steps"]}
    assert len(by) == 12 and all(s["status"] == "passed" for s in by.values())
    assert by["repro-headline"]["headline"]["failures"] == []
    assert by["dataset"]["dataset"]["release_check"] == "RELEASE CHECK: PASS"
    assert report["load"]["quiet_at_start"] is False and report["disclosed"]
    assert "| `reproduced` |" in rr.row("fresh_clone_lanes_d8d5b6c.json", report)
    path = rr.FIXTURES / "fresh_clone_lanes_d8d5b6c.json"
    assert "/home/" not in path.read_text()


def test_the_report_of_the_first_wave_14_holder_is_reproduced_with_the_dataset_step():
    """D273: the second of two attempts at the first holder of the fourteenth wave.
    Every step passed, `dataset` among them; it holds its load, which was not quiet by
    its own rule, what was said of the machine, and the times of its start and end."""
    name = "fresh_clone_lanes_43c0f17.json"
    report = dict(rr.reports())[name]
    assert report["verdict"] == "reproduced" and report["exit_status"] == 0
    assert report["commit"].startswith("43c0f17") and report["source_worktree_dirty"] is False
    assert report["not_requested"] == [] and "resumed" not in report
    by = {s["step"]: s for s in report["steps"]}
    assert len(by) == 12 and all(s["status"] == "passed" for s in by.values())
    assert by["dataset"]["dataset"]["release_check"] == "RELEASE CHECK: PASS"
    assert report["load"]["quiet_at_start"] is False and report["disclosed"]
    assert len(report["clock"]["each_start_utc"]) == 1 and report["clock"]["ended_utc"]
    assert "/home/" not in (rr.FIXTURES / name).read_text()
