"""Why each validation skip is skipped, held to a machine-readable matrix (D211, D282).

`package` moves with optional dependency groups; `target`, `asset`, `built` and `record`
do not. A raw passed count is therefore not a bare cross-clone comparison. The counterfactual
split checked here is only matrix consistency, never a corrected count or proof of cause.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as ci  # noqa: E402
import optional_features as features  # noqa: E402

RUNS = ROOT / "tests" / "fixtures" / "ci" / "runs"
MATRIX = features.load_matrix()
ROWS = features.rows(MATRIX)
CAUSES = {r["id"]: (r["cause"], r["needle"], r["group"]) for r in ROWS}
BEHIND = MATRIX["markers"]


def _records() -> list[dict]:
    return [ci.load_record_text(p.read_text(), str(p)) for p in sorted(RUNS.glob("*.json"))]


def _newest_green() -> dict:
    green = [
        r
        for r in _records()
        if r["run"]["conclusion"] == "success"
        and r["shares"]
        and all(s["finished"] for s in r["shares"])
    ]
    assert green, "no green run with its shares is on record"
    return max(green, key=lambda r: r["run"]["started"])


def _plain(test_id: str) -> str:
    return re.sub(r"\[.*\]$", "", test_id)


def _source(test_id: str) -> tuple[str, str]:
    file, name = _plain(test_id).split("::")
    text = (ROOT / file).read_text()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            lines = text.splitlines()
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            return text, "\n".join(lines[first - 1 : node.end_lineno])
    raise AssertionError(f"{test_id}: no such test in {file}")


def split(record: dict, installed_groups: set[str]) -> dict[str, int]:
    """Recorded counts; unblocked package skips are counted, with no outcome assigned."""
    skipped = [t for s in record["shares"] for t in s["skipped"]]
    unblocked = [t for t in skipped if CAUSES[_plain(t)][2] in installed_groups]
    return {
        "passed": sum(s["passed"] for s in record["shares"]),
        "skipped": len(skipped) - len(unblocked),
        "unblocked_unknown_outcome": len(unblocked),
    }


def test_the_matrix_decision_is_the_final_optional_pass_count_entry():
    log = (ROOT / "docs" / "DECISIONS.md").read_text()
    entries = [
        line
        for line in log.splitlines()
        if line.startswith("**D") and "optional-pass-count" in line.lower()
    ]
    assert len(entries) == 1
    assert entries[0].startswith("**D282. ")
    assert MATRIX["decision"] == "D282"


def test_the_matrix_is_machine_readable_and_internally_consistent():
    assert MATRIX["schema"] == features.SCHEMA
    assert MATRIX["test_fields"] == ["id", "cause", "needle", "group"]
    assert MATRIX["comparison"].startswith("raw pass counts are not comparable bare")
    ids = [r["id"] for r in ROWS]
    assert len(ids) == len(set(ids)) and ids == sorted(ids)
    assert {r["cause"] for r in ROWS} <= set(MATRIX["moves_with_installed_groups"])
    groups = set(MATRIX["optional_features"])
    for row in ROWS:
        assert (row["group"] in groups) is (row["cause"] == "package")
        assert MATRIX["moves_with_installed_groups"][row["cause"]] is (row["cause"] == "package")
    for name, feature in MATRIX["optional_features"].items():
        assert feature["group"] == name and feature["packages"]
        assert any(r["group"] == name for r in ROWS), name
    assert set(BEHIND) <= {r["needle"] for r in ROWS}


def test_every_skip_of_the_newest_green_run_has_a_cause_its_source_shows():
    record = _newest_green()
    skipped = sorted(_plain(t) for s in record["shares"] for t in s["skipped"])
    assert len(skipped) == sum(len(s["skipped"]) for s in record["shares"])
    assert skipped == sorted(CAUSES), "a skip with no cause written here, or a cause with no skip"
    for test_id, (cause, needle, group) in CAUSES.items():
        text, own = _source(test_id)
        assert needle in own
        if needle in BEHIND:
            assert BEHIND[needle] in text
        assert (group is not None) is (cause == "package")


def test_a_package_skip_names_a_group_that_installs_the_package():
    project = (ROOT / "pyproject.toml").read_text()
    dev = re.search(r"^dev = \[(.*?)^\]", project, re.M | re.S)
    for _test_id, (cause, needle, group) in CAUSES.items():
        if cause != "package":
            continue
        package = re.search(r'importorskip\("([a-z_]+)"\)', needle).group(1)
        line = re.search(rf"^{group} = \[(.*)\]$", project, re.M)
        assert line and f'"{package}' in line.group(1)
        assert dev and f'"{package}' not in dev.group(1)
        assert package in MATRIX["optional_features"][group]["packages"]


def test_the_split_moves_by_the_package_skips_and_by_nothing_else_here():
    record = _newest_green()
    bare = split(record, set())
    assert bare == {
        "passed": sum(s["passed"] for s in record["shares"]),
        "skipped": sum(len(s["skipped"]) for s in record["shares"]),
        "unblocked_unknown_outcome": 0,
    }
    packages = sorted({g for _, _, g in CAUSES.values() if g})
    both = split(record, set(packages))
    total = bare["passed"] + bare["skipped"]
    assert both["passed"] + both["skipped"] + both["unblocked_unknown_outcome"] == total
    by_package = [g for _, _, g in CAUSES.values() if g]
    assert both["unblocked_unknown_outcome"] == len(by_package)
    one = split(record, {packages[0]})
    assert one["unblocked_unknown_outcome"] == by_package.count(packages[0])


def test_the_probe_uses_find_spec_and_labels_skips_without_importing(monkeypatch):
    calls = []

    def found(package):
        calls.append(package)
        return object() if package == "datasets" else None

    monkeypatch.setattr(features.importlib.util, "find_spec", found)
    state = features.probe()
    assert state["matrix_schema"] == features.SCHEMA
    assert state["decision"] == MATRIX["decision"] == "D282"
    assert calls == ["datasets", "huggingface_hub", "matplotlib"]
    assert state["features"]["dataset"] == {"installed": False, "missing": ["huggingface_hub"]}
    assert state["features"]["paper"] == {"installed": False, "missing": ["matplotlib"]}
    known = next(iter(CAUSES))
    causes = features.skip_causes([known + "[x]", "tests/x.py::test_y"])
    assert causes[CAUSES[known][0]] == [known + "[x]"]
    assert causes["unknown"] == ["tests/x.py::test_y"]


def test_the_probe_command_prints_the_live_matrix_decision_and_hash():
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "optional_features.py"), "--probe"],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    state = json.loads(done.stdout)
    assert state["matrix_schema"] == features.SCHEMA
    assert state["decision"] == MATRIX["decision"] == "D282"
    raw = (ROOT / "tests" / "optional_feature_matrix.json").read_bytes()
    assert state["matrix_sha256"] == hashlib.sha256(raw).hexdigest()
