"""The typecheck gate's baseline holds only what the sealed modules already had.

The checker is locked in tools/typecheck (issue #13) so that `make lint` runs it
without touching the root uv.lock. The baseline exists because the registered
modules cannot be edited even to silence a finding: it records exactly what
mypy already reported on the registration-hashed lines, and scripts/typecheck.py
fails on anything new or anything outside them.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tests" / "fixtures" / "typecheck-sealed-baseline.json"


def _sealed() -> set[str]:
    """The src/ paths the study-6S and study-7S registrations hash."""
    sealed: set[str] = set()
    for reg in ("artifacts/study6s/registered.json", "artifacts/study7s/registered.json"):
        data = json.loads((ROOT / reg).read_text())
        sealed |= {p for p in data["files_sha256"] if p.startswith("src/")}
    return sealed


def test_the_baseline_holds_only_sealed_modules():
    baseline = json.loads(BASELINE.read_text())
    sealed = _sealed()
    assert baseline, "an empty baseline does not need to exist"
    for entry in baseline:
        assert entry["path"] in sealed, (
            f"{entry['path']} is not registration-hashed: a finding there must be "
            "fixed in the source, not baselined"
        )


def test_the_baseline_is_not_stale():
    """Each baselined finding's line still exists in its file at that line number."""
    baseline = json.loads(BASELINE.read_text())
    for entry in baseline:
        lines = (ROOT / entry["path"]).read_text().splitlines()
        assert int(entry["line"]) <= len(lines), (
            f"{entry['path']}:{entry['line']} is past the end of the file; "
            "the sealed module cannot have been edited, so the baseline is wrong"
        )


def test_the_tool_project_is_not_a_workspace_member():
    """The root pyproject must not make tools/typecheck a uv workspace member.

    A member would join the root resolution and the root uv.lock, which the
    study-6S and study-7S registrations hash.
    """
    text = (ROOT / "pyproject.toml").read_text()
    assert "[tool.uv.workspace]" not in text, (
        "the root pyproject declares a uv workspace; tools/typecheck must stay "
        "a separate project so the root uv.lock never carries mypy"
    )


def test_the_checker_runs_clean():
    """The gate itself: mypy over src/lacuna with only the baselined sealed findings."""
    proc = subprocess.run(
        [sys.executable, "scripts/typecheck.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_a_fatal_checker_failure_cannot_pass(monkeypatch):
    """A checker invocation failure must not look like an empty findings list."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import typecheck

    class Result:
        returncode = 2
        stdout = ""
        stderr = "mypy: cannot read configuration\n"

    monkeypatch.setattr(typecheck.subprocess, "run", lambda *a, **k: Result())
    with pytest.raises(typecheck.TypecheckFailure):
        typecheck.run_mypy()
