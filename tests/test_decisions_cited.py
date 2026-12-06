"""A decision that is cited has an entry (AGENTS.md rule 1; docs/DECISIONS.md D150).

The wave-3 integration cited D150 in eight places of the tree and wrote no entry, and no
check said so. A change is a dated entry of `docs/DECISIONS.md`; a number with no entry
behind it points a reader at nothing. This reads the sources and the documents for `D<n>`
and fails on a number the log does not hold.

`D999` is the number tests use for an entry that must not exist, and is not counted.

A citation that is a record's own provenance must also cite the entry that names what is
cited: the wave-16 integration renumbered the decision entries but left D279, the number
one lane of that wave had drafted under, in the skip matrix, the red-holder ancestry
semantics, the exact-path preparation report and their tests and help text, where the
final entries were D282, D283, D285 and D286. The gates below read the machine-readable
decision constants and emissions of the scripts, the first decision field of each JSON
record under `tests`, and the named prose sites, and fail a citation whose entry never
names what cites it. An authority citation -- the entry a row cites as its policy, not
its own provenance -- is exempt only where it is named here, with the reason.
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


def _bodies(text: str) -> dict[int, str]:
    marks = list(_ENTRY.finditer(text))
    return {
        int(m.group(1)): text[m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        for i, m in enumerate(marks)
    }


# Authority citations, not self-provenance: the entry is the policy a row or constant
# cites, and it is not required to name the file. Anything else a provenance position
# cites must name what cites it.
AUTHORITY = {
    ("study5_lock_envelope", 163): "D163 authorizes the pyyaml group addition the row cites",
    (
        "two_list_profile_peak_full_check",
        247,
    ): "D247 records why the partial run could not be recorded",
}

# Prose and help-text provenance: (file, pattern with one group for the number, a word
# the entry must carry). These are the sites a renumbering must move with the entries.
PROSE = [
    ("Makefile", r"inside the counted range \(D(\d+)\)", "integration_counts"),
    ("Makefile", r"outcome to the final holder \(D(\d+)\)", "integration_counts"),
    ("docs/EVIDENCE-OUT-OF-TREE.md", r"prepared by D(\d+)", "prepare"),
    ("scripts/integration_counts.py", r"ancestry semantics are D(\d+)'s", "integration_counts"),
    ("scripts/tree_size_owner_execution.py", r"byte limit \(D(\d+)\)", "tree_size_owner_execution"),
    ("tests/test_skip_split.py", r"matrix \(D211, D(\d+)\)", "optional_feature_matrix"),
    ("tests/test_repro_exact_readiness.py", r"repro-fresh run \(D(\d+)\)", "prepare"),
]

_GROUP = re.compile(r'(?m)^[A-Z_]*DECISION[A-Z_]* = "((?:D\d+, )*D\d+)"')
_FIELD = re.compile(r'"decision": "D(\d+)"')


def test_a_provenance_decision_names_what_cites_it():
    if not LOG.is_file():
        pytest.skip("this copy of the tree has no decision log")
    bodies = _bodies(LOG.read_text())
    fails = []
    for path in sorted((ROOT / "scripts").glob("*.py")):
        text = path.read_text()
        groups = [
            [int(n) for n in re.findall(r"D(\d+)", m.group(1))] for m in _GROUP.finditer(text)
        ] + [[int(n)] for n in _FIELD.findall(text)]
        for group in groups:
            if any(path.stem in bodies.get(n, "") for n in group):
                continue
            if any((path.stem, n) in AUTHORITY for n in group):
                continue
            fails.append(f"scripts/{path.name}: D{group[0]} never names {path.stem}")
    for path in sorted((ROOT / "tests").rglob("*.json")) + sorted(ROOT.glob("*.json")):
        first = _FIELD.search(path.read_text())
        if first is None:
            continue
        n = int(first.group(1))
        if path.stem not in bodies.get(n, "") and (path.stem, n) not in AUTHORITY:
            fails.append(f"{path.relative_to(ROOT)}: D{n} never names {path.stem}")
    for name, pattern, word in PROSE:
        text = (ROOT / name).read_text()
        m = re.search(pattern, text)
        if m is None:
            fails.append(f"{name}: the provenance site {pattern!r} is gone; move this pin with it")
            continue
        n = int(m.group(1))
        if word not in bodies.get(n, ""):
            fails.append(f"{name}: D{n} never carries {word!r}")
    assert not fails, "provenance cites an entry that does not name what cites it:\n" + "\n".join(
        fails
    )
