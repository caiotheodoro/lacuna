"""A decision that is cited has an entry (AGENTS.md rule 1; docs/DECISIONS.md D150).

The wave-3 integration cited D150 in eight places of the tree and wrote no entry, and no
check said so. A change is a dated entry of `docs/DECISIONS.md`; a number with no entry
behind it points a reader at nothing. This reads the sources and the documents for `D<n>`
and fails on a number the log does not hold.

`D999` is the number tests use for an entry that must not exist, and is not counted.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import decision_reference_audit as dra  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402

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


def test_wave16_reference_audit_is_current_and_clean():
    report = dra.scan(ROOT)
    stored = (ROOT / dra.OUT).read_text()
    assert report == egp.load_compressed_json(stored, dra.OUT)
    assert stored == dra.stored(report)
    assert report["bad"] == 0
    rows = {(r[0], r[2], r[3]) for r in report["reference_rows"]}

    def d(n):
        return "D" + n

    assert {
        ("tests/optional_feature_matrix.json", d("282"), "passcount"),
        ("tests/test_skip_split.py", d("282"), "passcount"),
        ("scripts/integration_counts.py", d("283"), "redholder"),
        ("scripts/evidence_out_of_tree.py", d("285"), "exact"),
        ("docs/EVIDENCE-OUT-OF-TREE.md", d("285"), "exact"),
    } <= rows


def test_reference_audit_follower_moves_with_references_not_with_file_counts(tmp_path):
    """D376: a tracked file that cites nothing leaves the follower current; a stale one does not."""

    def git(*a):
        subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)

    (tmp_path / "docs").mkdir()
    (tmp_path / dra.LOG).write_text(LOG.read_text())
    git("init", "-q")
    git("add", "-A")
    seen = {}
    before = dra.scan(tmp_path, seen)
    assert "scanned_files" not in before and "encoded_files" not in before
    (tmp_path / "record.json").write_text("{}\n")
    (tmp_path / "packed.json").write_text(egp.dumps_compressed({"note": "nothing cited"}))
    git("add", "-A")
    more = {}
    assert dra.stored(dra.scan(tmp_path, more)) == dra.stored(before)
    assert more == {
        "scanned_files": seen["scanned_files"] + 1,
        "encoded_files": seen["encoded_files"] + 1,
    }
    (tmp_path / "stale.md").write_text("red-holder " + "D" + "279\n")
    git("add", "-A")
    after = dra.scan(tmp_path)
    assert after["bad"] == before["bad"] + 1 and dra.stored(after) != dra.stored(before)


def test_reference_audit_detects_stale_repairs_and_preserves_the_tail():
    old, new = "D" + "279", "D" + "283"
    final = {"redholder": new}
    text = "before red-holder " + old + " after\nkept\n"
    rows = dra.scan_text("x.md", text, final)
    assert rows[0][2:] == [old, "redholder", "stale"]
    fixed, moved = dra.repair_text("x.md", text, final)
    assert (fixed, moved) == ("before red-holder " + new + " after\nkept\n", 1)
    plain = dra.scan_text("x.md", "plain " + old, final)
    assert plain[0][-1] == "unclassified"
    ballot = dra.scan_text(
        "docs/OWNER-DECISION-PACKETS.md",
        "Entries after D248 outside this ballot: " + old,
        {"growth": old},
    )
    assert ballot[0][-1] == "ok"


def test_compressed_payload_references_are_scanned_and_never_auto_repaired():
    final = {"redholder": "D" + "283"}
    encoded = dra.egp.dumps_compressed({"note": "red-holder " + "D" + "279"})
    rows, errors = dra.scan_encoded_text("x.json", encoded, final)
    assert errors == []
    assert rows[0][2:] == ["D" + "279", "redholder", "encoded-stale"]
    assert dra.repair_text("x.json", encoded, final) == (encoded, 0)
    good = dra.egp.dumps_compressed({"note": "red-holder " + "D283"})
    rows, errors = dra.scan_encoded_text("x.json", good, final)
    assert errors == [] and rows[0][-1] == "ok"
    broken = dra.egp.canonical(json.loads(encoded) | {"payload_sha256": "0" * 64})
    assert dra.scan_encoded_text("x.json", broken, final)[1]
    assert dra.ENCODED_SCHEMAS == tuple(sorted(egp.COMPRESSED_SCHEMAS))


def test_reference_audit_finds_unicode_escaped_and_nested_envelopes_structurally():
    encoded = egp.dumps_compressed({"note": "red-holder " + "D" + "279"})
    schema = egp.COMPRESSED_SCHEMA
    hidden = encoded.replace('"' + schema + '"', '"\\u006c' + schema[1:] + '"', 1)
    assert dra.top_level_envelope(hidden)
    rows, errors = dra.scan_encoded_text("x.json", hidden, {"redholder": "D" + "283"})
    assert rows == []
    assert any("canonical encoding" in x for x in errors)

    nested = egp.canonical({"wrapper": json.loads(encoded)})
    assert not dra.top_level_envelope(nested)
    rows = dra.compressed_envelope_rows(nested)
    assert len(rows) == 1 and rows[0]["location"] == "$.wrapper"
    citing = egp.canonical({"wrapper": json.loads(encoded), "note": "red-holder " + "D" + "279"})
    assert dra.repair_text("x.json", citing, {"redholder": "D" + "283"}) == (citing, 0)


def test_reference_repair_never_writes_immutable_paths():
    old, final = "D" + "279", {"redholder": "D" + "283"}
    text = "red-holder " + old + "\n"
    for path in (
        "docs/PRE-REGISTRATION.md",
        "docs/PREREG-STUDY5.md",
        "rig/x",
        "scripts/study5_lib.py",
        "scripts/study5_posthoc3.py",
        "artifacts/study5/x",
        "artifacts/robustness/x",
    ):
        assert dra.repair_text(path, text, final) == (text, 0)
    for schema in dra.ENCODED_SCHEMAS:
        encoded = '{"schema":"' + schema + '"} red-holder ' + old
        assert dra.repair_text("x.json", encoded, final) == (encoded, 0)
    assert not dra.encoded_envelope('{"schema":"lacuna-compressed-json/2"}')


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


def _bodies(text: str) -> dict[int, str]:
    marks = list(_ENTRY.finditer(text))
    return {
        int(m.group(1)): text[m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        for i, m in enumerate(marks)
    }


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
