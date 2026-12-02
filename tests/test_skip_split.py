"""Why each test that a clean clone skips is skipped, read from the record and the source.

Post hoc; D201. The wave-8 integration reported `make test` with two fewer skips than a
fresh clone and the hosted run of the same commit gave, the total being the same, and
neither figure came with a reason (the verifier's report of that wave, nonblocking 1).
pytest prints no reason under `-q`, and the recipe of `make test` is held as it is.

The hosted run's record names every test its shares skipped
(`tests/fixtures/ci/runs/<id>.json`). This file gives each of them one of five causes
and checks the cause against the test's own source, so that a skip nobody can explain
fails here, and so that the question "which skips go away in another working copy" has
an answer that is a function of the record:

    package   an optional package is not installed (a dependency group of pyproject.toml)
    target    the test belongs to a `make` target that sets a variable; `make test` does not
    asset     the test reads files that are not in the repository (a release asset)
    built     the test reads the built paper, which is not committed
    record    the test reads a record that this tree does not hold

Only `package` depends on which groups were installed, and `built` and `asset` on what
else lies in the working copy. None is a test of `make test` that a clean clone could
run and does not.

Not shown here: which two tests ran in the integration's working copy. That copy and
its log are not committed. What is shown is that the count of `package` skips is the
difference that was reported, which is one arrangement that gives it and not a finding
that it was the one.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "tests" / "fixtures" / "ci" / "runs"

# cause, what the test's own source (decorators included) must hold, and for a package
# the dependency group of pyproject.toml that installs it.
BY_FILE: dict[str, dict[str, tuple[str, str, str | None]]] = {
    "tests/test_clean_sidecars.py": {
        "test_every_sealed_run_folder_is_the_sealed_one_with_no_file_left_out": (
            "asset",
            "@raw_runs",
            None,
        ),
        "test_the_raw_runs_hold_no_sidecar": (
            "asset",
            "@raw_runs",
            None,
        ),
    },
    "tests/test_dataset.py": {
        "test_load_check_leaves_this_process_online": (
            "package",
            'importorskip("datasets")',
            "dataset",
        ),
    },
    "tests/test_dist.py": {
        "test_the_installed_command_lints_and_estimates_and_refuses_one_recorder": (
            "target",
            "@building",
            None,
        ),
        "test_the_installed_package_imports_without_httpx_or_any_extra": (
            "target",
            "@building",
            None,
        ),
        "test_the_sdist_holds_the_source_and_the_guide_and_no_study": (
            "target",
            "@building",
            None,
        ),
        "test_the_wheel_holds_the_package_and_nothing_else": (
            "target",
            "@building",
            None,
        ),
    },
    "tests/test_hygiene.py": {
        "test_a_sidecar_beside_the_source_reaches_neither_the_wheel_nor_the_sdist": (
            "target",
            "@building",
            None,
        ),
    },
    "tests/test_paper.py": {
        "test_paper_is_finished": (
            "target",
            'os.environ.get("PAPER_FINAL") != "1"',
            None,
        ),
        "test_the_built_paper_has_no_overfull_box_and_its_appendices_can_be_reached": (
            "built",
            "_not_there",
            None,
        ),
        "test_the_built_paper_is_the_one_the_manifest_records": (
            "built",
            "_not_there",
            None,
        ),
        "test_the_built_paper_prints_the_figures_the_source_has": (
            "built",
            "_built_text()",
            None,
        ),
        "test_the_failure_map_draws_its_rows": (
            "package",
            'importorskip("matplotlib")',
            "paper",
        ),
    },
    "tests/test_release_manifest.py": {
        "test_the_committed_manifest_is_what_its_commit_builds": (
            "target",
            "@rebuilding",
            None,
        ),
    },
    "tests/test_repro_record.py": {
        "test_the_sim_record_is_about_the_committed_sweep_and_is_consistent": (
            "record",
            "_load(",
            None,
        ),
    },
    "tests/test_study5_posthoc3.py": {
        "test_the_artifact_is_what_the_script_writes": (
            "asset",
            "the raw runs are a release asset",
            None,
        ),
    },
    "tests/test_study5_posthoc4.py": {
        "test_the_artifact_is_what_the_script_writes": (
            "asset",
            "the raw runs are a release asset",
            None,
        ),
    },
    "tests/test_study5_recompute.py": {
        "test_the_artifact_is_what_the_script_writes_from_the_archive": (
            "target",
            "skipif(not RAW",
            None,
        ),
    },
    "tests/test_zenodo_and_bib.py": {
        "test_the_built_paper_has_no_box_far_over_the_margin": (
            "built",
            "_not_there",
            None,
        ),
        "test_the_built_paper_has_no_unresolved_citation": (
            "built",
            "_not_there",
            None,
        ),
    },
}
CAUSES = {f"{file}::{name}": why for file, tests in BY_FILE.items() for name, why in tests.items()}

# What a marker or helper named above must itself say, in the same file.
BEHIND = {
    "@raw_runs": "the raw runs are a release asset",
    "@building": 'os.environ.get("LACUNA_DIST_CHECK") != "1"',
    "@rebuilding": 'os.environ.get("LACUNA_RELEASE_CHECK") != "1"',
    "_not_there": 'if os.environ.get("PAPER_FINAL") == "1":',
    "_built_text()": '_not_there("paper/lacuna-v1.pdf is not built, or pdftotext is not',
    "_load(": 'pytest.skip(f"no {name} on record")',
    "skipif(not RAW": 'RAW = os.environ.get("LACUNA_STUDY5_RAW_RUNS")',
}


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
