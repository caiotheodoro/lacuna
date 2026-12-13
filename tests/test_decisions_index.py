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


D166_ROW_WITH_D172_CITATION = (
    "| D166 | 2026-12-10 | heading | 3128 | pending | "
    "`artifacts/robustness/prior-tools-h2h.json` | D169, D170, D171, D172 | "
    "The invalid D165 prior-tools input and manifest are voided pre-outcome and replaced "
    "by the corrected input, runner-pin image and manifest as the only authorized "
    "measurement surface (2026-12-10 UTC). |"
)


def test_d172_directly_extends_only_the_d166_citation_set():
    by_number = {entry.number: entry for entry in entries()}
    assert by_number[166].cited_by == (169, 170, 171, 172)
    for number, entry in by_number.items():
        if number != 166:
            assert 172 not in entry.cited_by


def test_generated_d166_row_with_d172_citation_is_exact():
    rows = (ROOT / "docs" / "DECISIONS-INDEX.md").read_text()
    assert rows.count(D166_ROW_WITH_D172_CITATION) == 1
