"""`make repro-fresh` on small inputs: the target itself clones the repository, installs,
runs the suite and builds the paper, which takes most of an hour. What is held here is
what makes its verdict mean something: a step that rewrites a committed file differently
fails though it exited 0, a step whose tool is absent is never a pass, the clone holds
the committed tree only, and the recorded reports say no more than their steps do."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "fresh_clone_repro", ROOT / "scripts/fresh_clone_repro.py"
)
fc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = fc  # dataclasses looks the module up while the class is built
spec.loader.exec_module(fc)

REPORTS = sorted((ROOT / "tests/fixtures/repro").glob("fresh_clone*.json"))
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")


def _git(cwd: Path, *args: str) -> None:
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", *ident, *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    _git(src, "init", "-q")
    (src / "table.tex").write_text("1 & 2\n")
    (src / ".gitignore").write_text("built.pdf\n")
    _git(src, "add", ".")
    _git(src, "commit", "-q", "-m", "one")
    return src


def _py(code: str) -> tuple[str, ...]:
    return (sys.executable, "-c", code)


def test_the_default_leaves_out_only_the_dataset_and_keeps_the_order():
    assert [s.name for s in fc.select(None, None)] == [n for n in fc.NAMES if n != "dataset"]
    assert [s.name for s in fc.select("paper,install", None)] == ["install", "paper"]
    assert [s.name for s in fc.select("validate", None)] == ["lint", "test", "privacy-gate"]
    assert "test" not in [s.name for s in fc.select(None, "test")]
    with pytest.raises(SystemExit):
        fc.select("instal", None)


def test_every_make_step_names_a_target_the_makefile_has():
    makefile = (ROOT / "Makefile").read_text()
    for step in fc.STEPS:
        if step.cmd[0] == "make":
            assert re.search(rf"(?m)^{re.escape(step.cmd[1])}:", makefile), step
        else:
            script = next(a for a in step.cmd if a.startswith("scripts/"))
            assert (ROOT / script).exists(), step


def test_a_test_file_the_dev_group_skips_whole_is_run_by_the_dataset_step():
    """`make install` gives the `dev` group. A test file that skips itself whole for want
    of a package of another group is not run by the `test` step, in a clone or in CI, so
    another step has to run it by name: the `dataset` target's recipe, or the list the
    publish dry-run runs under that target."""
    whole = [
        p
        for p in sorted((ROOT / "tests").glob("test_*.py"))
        if re.search(r"(?m)^(\w+ = )?pytest\.importorskip\(", p.read_text())
    ]
    assert whole, "no such file: this test and the sentence in docs/REPRODUCE.md go"
    makefile = (ROOT / "Makefile").read_text()
    recipe = re.search(r"(?m)^dataset:.*\n((?:\t.*\n)+)", makefile).group(1)
    assert "scripts/publish_dataset.py --dry-run" in recipe
    publisher = (ROOT / "scripts/publish_dataset.py").read_text()
    listed = re.search(r"(?m)^TESTS = \((.*)\)$", publisher).group(1)
    doc = (ROOT / "docs/REPRODUCE.md").read_text()
    for path in whole:
        name = f"tests/{path.name}"
        assert name in recipe or f'"{name}"' in listed, f"{name} is run by no step"
        assert f"`{name}`" in doc, f"docs/REPRODUCE.md does not say {name} is skipped"


def test_the_steps_that_rewrite_committed_files_are_checked_for_a_difference():
    regenerating = {s.name for s in fc.STEPS if s.regenerates}
    assert {"install", "card", "tables", "figures", "paper"} <= regenerating


@pytest.mark.parametrize(
    ("states", "want"),
    [
        (["passed", "passed"], (0, "reproduced")),
        (["passed", "unavailable"], (2, "incomplete")),
        (["unavailable", "failed"], (1, "failed")),
        ([], (2, "incomplete")),
    ],
)
def test_the_verdict_never_counts_a_step_that_did_not_run(states, want):
    assert fc.verdict([{"status": s} for s in states]) == want


def test_the_environment_of_the_source_tree_is_not_handed_to_the_clone(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/somewhere/src")
    monkeypatch.setenv("VIRTUAL_ENV", "/somewhere/.venv")
    monkeypatch.setenv("MAKEFLAGS", "-n")
    monkeypatch.delenv("UV_PYTHON", raising=False)
    env = fc.clean_env("3.11")
    assert not {"PYTHONPATH", "VIRTUAL_ENV", "MAKEFLAGS"} & set(env)
    assert env["UV_PYTHON"] == "3.11" and "UV_PYTHON" not in fc.clean_env()


@needs_git
def test_the_clone_has_the_committed_tree_and_nothing_else(repo, tmp_path):
    (repo / "built.pdf").write_text("ignored")
    (repo / "note.txt").write_text("untracked")
    (repo / "table.tex").write_text("uncommitted edit\n")
    clone = tmp_path / "clone"
    sha = fc.clone_commit(repo, "HEAD", clone)
    assert len(sha) == 40
    assert sorted(p.name for p in clone.iterdir()) == [".git", ".gitignore", "table.tex"]
    assert (clone / "table.tex").read_text() == "1 & 2\n"
    assert fc.changed(clone) == [] and fc.changed(repo)


@needs_git
def test_a_step_that_regenerates_a_different_file_fails_though_it_exits_zero(repo, tmp_path):
    same = fc.Step("tables", _py("open('table.tex','w').write('1 & 2\\n')"), regenerates=True)
    other = fc.Step("tables", _py("open('table.tex','w').write('1 & 3\\n')"), regenerates=True)
    rec = fc.run_step(same, repo, fc.clean_env(), tmp_path / "h.json")
    assert rec["status"] == "passed" and rec["changed"] == [] and rec["exit_status"] == 0
    rec = fc.run_step(other, repo, fc.clean_env(), tmp_path / "h.json")
    assert rec["status"] == "failed" and rec["exit_status"] == 0
    assert rec["changed"] == [" M table.tex"] and rec["output_tail"] == []


@needs_git
def test_a_new_file_that_is_not_ignored_is_a_difference_and_an_ignored_one_is_not(repo, tmp_path):
    pdf = fc.Step("paper", _py("open('built.pdf','w').write('x')"), regenerates=True)
    stray = fc.Step("paper", _py("open('stray.json','w').write('x')"), regenerates=True)
    assert fc.run_step(pdf, repo, fc.clean_env(), tmp_path / "h.json")["status"] == "passed"
    rec = fc.run_step(stray, repo, fc.clean_env(), tmp_path / "h.json")
    assert rec["status"] == "failed" and rec["changed"] == ["?? stray.json"]


@needs_git
def test_a_failing_command_fails_and_keeps_its_last_lines(repo, tmp_path):
    step = fc.Step("lint", _py("import sys; print('E501 too long'); sys.exit(3)"))
    rec = fc.run_step(step, repo, fc.clean_env(), tmp_path / "h.json")
    assert rec["status"] == "failed" and rec["exit_status"] == 3
    assert rec["output_tail"] == ["E501 too long"] and "changed" not in rec


def test_a_step_whose_tool_is_absent_is_unavailable_and_runs_nothing(tmp_path):
    step = fc.Step("paper", _py("open('ran','w')"), needs=("no-such-typesetter-xyz",))
    rec = fc.run_step(step, tmp_path, fc.clean_env(), tmp_path / "h.json")
    assert rec["status"] == "unavailable" and rec["missing"] == ["no-such-typesetter-xyz"]
    assert not (tmp_path / "ran").exists() and "exit_status" not in rec


@pytest.mark.parametrize("path", REPORTS, ids=lambda p: p.name)
def test_a_recorded_report_claims_no_more_than_its_steps(path):
    report = json.loads(path.read_text())
    steps = report["steps"]
    assert report["scope"] == [s["step"] for s in steps]
    assert (report["exit_status"], report["verdict"]) == fc.verdict(steps)
    assert set(report["scope"]) | set(report["not_requested"]) == set(fc.NAMES)
    assert re.fullmatch(r"[0-9a-f]{40}", report["commit"])
    assert report["source_worktree_dirty"] is False
    for s in steps:
        if s["status"] == "passed":
            assert s["exit_status"] == 0 and not s.get("changed"), s
        if s["step"] == "repro-headline" and s["status"] == "passed":
            # An inexact rerun is recorded as inexact, with the cells that differ.
            h = s["headline"]
            assert h["outcome"] in ("exact", "envelope") and not h["failures"]
            assert (h["outcome"] == "envelope") == bool(h["drift_within_envelope"])
    # No path of the machine that ran it, and no user name, is in the record.
    assert "/home/" not in path.read_text() and "/Users/" not in path.read_text()
