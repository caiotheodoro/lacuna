"""A decision that is cited has an entry (AGENTS.md rule 1; docs/DECISIONS.md D150).

The wave-3 integration cited D150 in eight places of the tree and wrote no entry, and no
check said so. A change is a dated entry of `docs/DECISIONS.md`; a number with no entry
behind it points a reader at nothing. This reads the sources and the documents for `D<n>`
and fails on a number the log does not hold.

`D999` is the number tests use for an entry that must not exist, and is not counted.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs" / "DECISIONS.md"
FOLDERS = ("docs", "scripts", "src", "tests", "paper", "rig", ".github")
SUFFIXES = {".md", ".py", ".tex", ".toml", ".yml", ".yaml", ".txt", ".cff", ".sh"}
PLACEHOLDER = 999
_CITED = re.compile(r"(?<![A-Za-z0-9_])D([1-9][0-9]{0,2})(?![A-Za-z0-9_])")
_ENTRY = re.compile(r"^\*\*D([1-9][0-9]*)\. ", re.M)


def entries(text: str) -> list[int]:
    return [int(n) for n in _ENTRY.findall(text)]


def cited(text: str) -> set[int]:
    return {int(n) for n in _CITED.findall(text)} - {PLACEHOLDER}


def _sources() -> list[Path]:
    files = [
        p for p in ROOT.iterdir() if p.is_file() and (p.suffix in SUFFIXES or p.name == "Makefile")
    ]
    for folder in FOLDERS:
        files += [
            p
            for p in sorted((ROOT / folder).rglob("*"))
            if p.is_file() and p.suffix in SUFFIXES and "__pycache__" not in p.parts
        ]
    return files


def test_the_reader_of_the_log_finds_entries_and_citations():
    text = "**D1. One.**\nsee D2 and (D3), D150; not ID4, D5x, D0, D1000 or D999\n**D2. Two.** x\n"
    assert entries(text) == [1, 2]
    assert cited(text) == {1, 2, 3, 150}


def test_every_entry_of_the_log_has_its_own_number():
    if not LOG.is_file():
        pytest.skip("this copy of the tree has no decision log")
    have = entries(LOG.read_text())
    assert len(have) == len(set(have)), sorted(n for n in set(have) if have.count(n) > 1)
    assert set(have) == set(range(1, max(have) + 1)), "a number of the log is skipped"


def test_no_file_cites_a_decision_the_log_does_not_hold():
    if not LOG.is_file():
        pytest.skip("this copy of the tree has no decision log")
    have = set(entries(LOG.read_text()))
    missing = {}
    for path in _sources():
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        for n in sorted(cited(text) - have):
            missing.setdefault(f"D{n}", []).append(path.relative_to(ROOT).as_posix())
    assert not missing, f"cited and not written in docs/DECISIONS.md: {missing}"
