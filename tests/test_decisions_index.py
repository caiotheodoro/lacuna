from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import decisions_index  # noqa: E402


def entries():
    return decisions_index.parse_entries((ROOT / "docs" / "DECISIONS.md").read_text())


def test_every_entry_is_in_the_index():
    proc = subprocess.run(
        [sys.executable, "scripts/decisions_index.py", "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_the_only_gap_is_d140():
    present = {entry.number for entry in entries()}
    missing = sorted(set(range(1, max(present) + 1)) - present)
    assert missing == [140]


def test_every_undated_entry_has_a_cached_date():
    cache = json.loads((ROOT / "docs" / "decisions-dates.json").read_text())
    for entry in entries():
        if entry.date_source == "cache":
            assert str(entry.number) in cache
            assert cache[str(entry.number)]["date"] == entry.date


def test_index_names_artifacts_and_later_citations():
    rows = (ROOT / "docs" / "DECISIONS-INDEX.md").read_text()
    header = (
        "| Decision | Date | Source | Line | Owner reading | Artifacts | Cited later by | Heading |"
    )
    assert header in rows
    d163 = next(entry for entry in entries() if entry.number == 163)
    assert "artifacts/external/swehero-r78/SUMMARY.json" in d163.artifacts


def test_cached_dates_match_git_when_history_is_available():
    cache = json.loads((ROOT / "docs" / "decisions-dates.json").read_text())
    probe = decisions_index.git_introduced_date(121)
    if probe is None:
        pytest.skip("shallow clone or unavailable git history")
    assert cache["121"]["date"] == probe


def test_git_introduced_date_is_absent_in_a_shallow_clone(tmp_path):
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "--depth", "1", f"file://{ROOT}", str(clone)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    (clone / "scripts" / "decisions_index.py").write_text(
        (ROOT / "scripts" / "decisions_index.py").read_text()
    )

    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "shallow_decisions_index", clone / "scripts" / "decisions_index.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    assert module.git_introduced_date(121) is None
