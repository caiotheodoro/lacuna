"""Why each test a clean validation run skips is skipped (D211; matrix machine-readable D274).

pytest prints no reason under `-q`. The hosted run's record names every test its shares
skipped, and `tests/optional_feature_matrix.json` gives each one a cause checked here
against the test's own source: `package` (an optional dependency group is absent),
`target` (a make target's variable), `asset` (a release asset), `built` (the uncommitted
paper), or `record` (a record this tree does not hold). Only `package` moves with the
groups installed, so a bare passed count is not a cross-clone comparison.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import optional_features as features  # noqa: E402

RUNS = ROOT / "tests" / "fixtures" / "ci" / "runs"
MATRIX = features.load_matrix()
ROWS = features.rows(MATRIX)
CAUSES = {r["id"]: (r["cause"], r["needle"], r["group"]) for r in ROWS}
BEHIND = MATRIX["markers"]


def _records() -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(RUNS.glob("*.json"))]


def _newest_green() -> dict:
    """The latest run on record that ended green with every share's report read."""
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
    """The id without the parameter pytest appends."""
    return re.sub(r"\[.*\]$", "", test_id)


def _source(test_id: str) -> tuple[str, str]:
    """The whole file and the test's own source, decorators included."""
    file, name = _plain(test_id).split("::")
    text = (ROOT / file).read_text()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            lines = text.splitlines()
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            return text, "\n".join(lines[first - 1 : node.end_lineno])
    raise AssertionError(f"{test_id}: no such test in {file}")


def split(record: dict, installed_groups: set[str]) -> dict[str, int]:
    """Passed and skipped of the record's run, had these groups also been installed."""
    skipped = [t for s in record["shares"] for t in s["skipped"]]
    run_too = [t for t in skipped if CAUSES[_plain(t)][2] in installed_groups]
    passed = sum(s["passed"] for s in record["shares"])
    return {"passed": passed + len(run_too), "skipped": len(skipped) - len(run_too)}


def test_the_matrix_is_machine_readable_and_internally_consistent():
    assert MATRIX["schema"] == features.SCHEMA
    assert MATRIX["test_fields"] == ["id", "cause", "needle", "group"]
    ids = [r["id"] for r in ROWS]
    assert len(ids) == len(set(ids)) and ids == sorted(ids)
    assert {r["cause"] for r in ROWS} <= set(MATRIX["causes"])
    groups = set(MATRIX["optional_features"])
    for row in ROWS:
        assert (row["group"] in groups) is (row["cause"] == "package")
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
        assert needle in own, f"{test_id}: its source does not hold {needle!r}"
        if needle in BEHIND:
            assert BEHIND[needle] in text, f"{test_id}: {needle} is not what it was"
        assert (group is not None) is (cause == "package")


def test_a_package_skip_names_a_group_that_installs_the_package():
    project = (ROOT / "pyproject.toml").read_text()
    for test_id, (cause, needle, group) in CAUSES.items():
        if cause != "package":
            continue
        package = re.search(r'importorskip\("([a-z_]+)"\)', needle).group(1)
        line = re.search(rf"^{group} = \[(.*)\]$", project, re.M)
        assert line, f"{test_id}: pyproject.toml has no group {group}"
        assert f'"{package}' in line.group(1), f"{group} does not install {package}"
        dev = re.search(r"^dev = \[(.*?)^\]", project, re.M | re.S)
        assert dev and f'"{package}' not in dev.group(1), f"{package} is in the dev group now"
        assert package in MATRIX["optional_features"][group]["packages"]


def test_the_split_moves_by_the_package_skips_and_by_nothing_else_here():
    record = _newest_green()
    bare = split(record, set())
    assert bare == {
        "passed": sum(s["passed"] for s in record["shares"]),
        "skipped": sum(len(s["skipped"]) for s in record["shares"]),
    }
    packages = sorted({g for _, _, g in CAUSES.values() if g})
    both = split(record, set(packages))
    assert both["passed"] + both["skipped"] == bare["passed"] + bare["skipped"]
    by_package = [g for _, _, g in CAUSES.values() if g]
    assert bare["skipped"] - both["skipped"] == len(by_package)
    one = split(record, {packages[0]})
    assert bare["skipped"] - one["skipped"] == by_package.count(packages[0])
