"""The table of recorded `make repro-fresh` runs in docs/REPRODUCE.md is what the reports
under tests/fixtures/repro give, cell for cell: a report replaced without the table being
rewritten fails here, and so does a row typed by hand."""

from __future__ import annotations

import importlib.util
import json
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
    assert cells[3] == "`failed`"
    assert cells[4:8] == ["`install`", "`dataset`", "`paper`", "none"]
    assert cells[8] == "not run"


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
    doc.write_text(f"before\n{rr.BEGIN}\nold\n{rr.END}\nafter\n")
    assert rr.main(["--check"]) == 1
    assert rr.main([]) == 0
    text = doc.read_text()
    assert text.startswith("before\n") and text.endswith("\nafter\n") and "old" not in text
    assert rr.main(["--check"]) == 0
    (fixtures / "fresh_clone_a.json").write_text(json.dumps(_report(verdict="incomplete")))
    assert rr.main(["--check"]) == 1


def test_no_report_and_no_markers_are_never_a_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(rr, "reports", lambda: [])
    assert rr.main(["--check"]) == 1
    with pytest.raises(SystemExit):
        rr.render("no markers here", [("r.json", _report())])


@pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
def test_since_says_when_a_commit_is_not_in_the_history():
    assert rr.since({"commit": "0" * 40}) == {"commit": "0" * 40, "known": False}
