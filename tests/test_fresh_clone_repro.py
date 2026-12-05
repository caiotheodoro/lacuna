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


def test_the_test_step_runs_every_test_file_and_none_skips_itself_whole():
    """Until D163 `tests/test_dataset_mutations.py` skipped itself whole in the `dev` group
    `make install` gives a clone, and only the `dataset` step ran it. The `test` step now
    runs it (in shares; tests/test_mutations_in_validate.py, which also holds that no test
    file skips itself whole), and `docs/REPRODUCE.md` says which reports were made before."""
    (step,) = [s for s in fc.STEPS if s.name == "test"]
    assert step.cmd == ("make", "test")
    guard = (ROOT / "tests/test_mutations_in_validate.py").read_text()
    assert "def test_every_dataset_mutation_test_runs_once_and_passes_in_shares(" in guard
    assert "def test_no_test_file_skips_itself_whole_for_want_of_a_package(" in guard
    doc = (ROOT / "docs/REPRODUCE.md").read_text()
    assert "`tests/test_dataset_mutations.py`" in doc and "D163" in doc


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


def test_the_clone_environment_record_carries_the_optional_feature_probe(monkeypatch, tmp_path):
    calls = []

    def fake(cmd, cwd=None, env=None):
        calls.append(cmd)
        if any("optional_features.py" in part for part in cmd):
            return '{"features":{"dataset":{"installed":false}}}'
        return '{"python":"3.11.0","implementation":"CPython","numpy":"2.0.0"}'

    monkeypatch.setattr(fc, "_first_line", fake)
    got = fc.clone_python(tmp_path, {})
    assert got["optional_features"]["features"]["dataset"]["installed"] is False
    assert any(any("optional_features.py" in part for part in cmd) for cmd in calls)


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


# --lanes, the state a stopped run leaves, and the declared environment (D176).


def _toy(name: str, code: str = "pass", regenerates: bool = False):
    return fc.Step(name, _py(code), regenerates=regenerates)


def test_the_lanes_hold_every_step_once_and_keep_what_must_share_a_clone_together():
    in_lanes = [n for _, names in fc.LANES for n in names]
    assert sorted(in_lanes) == sorted(fc.NAMES)
    by_step = {n: lane for lane, names in fc.LANES for n in names}
    # `paper-check` reads the PDF `paper` builds; every regenerating step but `dataset`
    # is checked against the one tree the ones before it left.
    assert by_step["paper"] == by_step["paper-check"] == by_step["install"]
    assert {by_step[s.name] for s in fc.STEPS if s.regenerates} == {"build", "dataset"}
    for lane, steps in fc.plan(list(fc.STEPS), lanes=True):
        assert [s.name for s in steps] == [n for n in fc.NAMES if by_step[n] == lane]
    assert fc.plan(list(fc.STEPS), lanes=False) == [("all", list(fc.STEPS))]
    assert fc.INSTALL.cmd == ("make", "install") and fc.INSTALL.regenerates


@needs_git
def test_each_lane_runs_in_a_clone_of_its_own_with_its_own_install(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "INSTALL", _toy("install", "open('built.pdf','a').write('i')", True))
    alone = (
        "import os; "
        "assert sorted(os.listdir('.')) == ['.git', '.gitignore', 'built.pdf', 'table.tex']"
    )
    steps = [
        fc.INSTALL,
        _toy("card", "open('note.aux','w')"),
        _toy("test", alone),
        _toy("dataset", "assert open('built.pdf').read() == 'i'", True),
    ]
    keep = tmp_path / "keep"
    report = fc.reproduce(repo, "HEAD", steps, keep=keep, lanes=True)
    assert (report["exit_status"], report["verdict"]) == (0, "reproduced"), report
    assert report["lanes"] is True
    assert report["scope"] == ["install", "test", "card", "dataset"]
    assert [s["lane"] for s in report["steps"]] == ["build", "test", "build", "dataset"]
    assert sorted(p.name for p in keep.iterdir()) == ["build", "dataset", "test"]
    # The lanes without the `install` step installed once each, and that is on record.
    assert [(i["lane"], i["step"], i["status"]) for i in report["lane_installs"]] == [
        ("dataset", "install", "passed"),
        ("test", "install", "passed"),
    ]
    for lane in ("build", "dataset", "test"):
        assert (keep / lane / "built.pdf").read_text() == "i"
    assert (report["exit_status"], report["verdict"]) == fc.verdict(report["steps"])


@needs_git
def test_a_lane_whose_install_fails_fails_its_steps_and_runs_none(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "INSTALL", _toy("install", "open('uv.lock','w').write('x')", True))
    steps = [_toy("lint"), _toy("test", "open('ran','w')")]
    keep = tmp_path / "keep"
    report = fc.reproduce(repo, "HEAD", steps, keep=keep, lanes=True)
    assert (report["exit_status"], report["verdict"]) == (1, "failed")
    assert {s["step"]: s["status"] for s in report["steps"]} == {"lint": "failed", "test": "failed"}
    assert all("exit_status" not in s and "install" in s["reason"] for s in report["steps"])
    assert not (keep / "test" / "ran").exists()
    assert {i["status"] for i in report["lane_installs"]} == {"failed"}
    assert report["lane_installs"][0]["changed"] == ["?? uv.lock"]


@needs_git
def test_without_lanes_there_is_one_clone_no_install_of_its_own_and_no_lane(repo, tmp_path):
    keep = tmp_path / "keep"
    report = fc.reproduce(repo, "HEAD", [_toy("lint"), _toy("test")], keep=keep)
    assert report["verdict"] == "reproduced" and "lanes" not in report
    assert "lane_installs" not in report and all("lane" not in s for s in report["steps"])
    assert (keep / ".git").is_dir()


@needs_git
def test_a_run_that_is_stopped_leaves_a_state_that_is_never_a_pass(repo, tmp_path):
    partial, seen = tmp_path / "out" / "r.json.partial", tmp_path / "seen.json"
    copy = f"import shutil; shutil.copy({str(partial)!r}, {str(seen)!r})"
    report = fc.reproduce(repo, "HEAD", [_toy("lint"), _toy("test", copy)], partial=partial)
    assert report["verdict"] == "reproduced" and "pending" not in report
    # What the second step saw: the first step passed, and the state does not say reproduced.
    state = json.loads(seen.read_text())
    assert [s["status"] for s in state["steps"]] == ["passed"] and state["scope"] == ["lint"]
    assert (state["exit_status"], state["verdict"]) == fc.UNFINISHED == (3, "unfinished")
    assert state["pending"] == ["test"]
    # It cannot be committed as a report: the test of recorded reports asks for `verdict(steps)`.
    assert fc.verdict(state["steps"]) != (state["exit_status"], state["verdict"])
    for states in (["passed"], ["failed"], ["unavailable"], []):
        assert fc.verdict([{"status": s} for s in states]) != fc.UNFINISHED
    assert json.loads(partial.read_text())["pending"] == []
    # In lanes, a state written after a lane's first step already holds that lane's install.
    lane_state = tmp_path / "out" / "l.json.partial"
    fc.reproduce(repo, "HEAD", [_toy("test")], lanes=True, partial=lane_state)
    assert [i["lane"] for i in json.loads(lane_state.read_text())["lane_installs"]] == ["test"]
    assert json.loads(partial.read_text())["verdict"] == "unfinished"


@needs_git
def test_the_declared_variables_reach_the_clone_and_are_recorded(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("LACUNA_DATASET_TESTS_TIMEOUT", "7200")
    monkeypatch.delenv("LACUNA_DATASET_TESTS_SHARDS", raising=False)
    monkeypatch.delenv("OPENBLAS_CORETYPE", raising=False)
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    step = _toy("lint", "import os; assert os.environ['LACUNA_DATASET_TESTS_TIMEOUT'] == '7200'")
    report = fc.reproduce(repo, "HEAD", [step])
    assert report["verdict"] == "reproduced"
    assert report["declared_environment"] == {"LACUNA_DATASET_TESTS_TIMEOUT": "7200"}


@pytest.mark.parametrize("path", REPORTS, ids=lambda p: p.name)
def test_a_recorded_report_made_in_lanes_says_which_and_shows_their_installs(path):
    report = json.loads(path.read_text())
    assert "pending" not in report and report["verdict"] != "unfinished"
    if not report.get("lanes"):
        assert all("lane" not in s for s in report["steps"])
        return
    by_step = {n: lane for lane, names in fc.LANES for n in names}
    assert all(s["lane"] == by_step[s["step"]] for s in report["steps"])
    used = {s["lane"] for s in report["steps"]}
    home = by_step["install"] if "install" in report["scope"] else None
    assert {i["lane"] for i in report["lane_installs"]} == used - {home}
    for i in report["lane_installs"]:
        steps = [s for s in report["steps"] if s["lane"] == i["lane"]]
        if i["status"] != "passed":
            assert all(s["status"] == "failed" for s in steps)
        else:
            assert i["exit_status"] == 0 and not i["changed"]


# A step ended by a signal from outside, --resume, --logs and pytest's marks (D188).

_KILL = "import os, signal; print('..F. [ 43%]', flush=True); os.kill(os.getpid(), signal.{})"


@pytest.mark.parametrize(
    ("code", "tail", "want"),
    [
        (-15, [], "SIGTERM"),
        (-9, [], "SIGKILL"),
        (143, [], "SIGTERM"),
        (130, [], "SIGINT"),
        (2, ["...F.", "make: *** [Makefile:24: test] Error 143"], "SIGTERM"),
        (2, ["make: *** [Makefile:24: test] Terminated"], "SIGTERM"),
        (2, ["make: *** [Makefile:24: test] Killed"], "SIGKILL"),
        (2, ["make: *** [Makefile:24: test] Error 1"], None),
        (2, ["make: *** [Makefile:24: test] Error 143", "a", "b", "c"], None),
        (1, ["2 failed, 2119 passed"], None),
        (-11, [], None),  # a crash is the step's own
        (-6, [], None),
        (139, [], None),
    ],
)
def test_only_a_signal_from_outside_is_told_apart_from_a_failure(code, tail, want):
    assert fc.stopped_by(code, tail) == want


def test_the_marks_pytest_printed_are_counted_and_placed():
    lines = [
        "fresh text that is not a progress line",
        "..F.s [ 10%]",
        "FAILED to do something else entirely",  # not marks: letters outside the set follow
        "x.E.",
        "FAILED tests/test_a.py::test_b - AssertionError: 1 != 2",
        "ERROR tests/test_c.py::test_d",
        "1 failed, 6 passed, 1 skipped, 1 error in 2.00s",
    ]
    got = fc.pytest_marks(lines)
    assert got == {
        "marks": 9,
        "failure_marks": 1,
        "error_marks": 1,
        "failure_positions": [2, 7],
        "last_percent": 10,
        "failed_ids": [
            "to do something else entirely",
            "tests/test_a.py::test_b",
            "tests/test_c.py::test_d",
        ],
    }
    assert fc.pytest_marks(["no marks here", "FAILED tests/test_a.py::test_b - x"]) is None
    # A killed pytest's last line has no end, so make's message stands on it; its marks count.
    cut = [
        "...F [ 43%]",
        "..F.make: *** [Makefile:24: test] Error 143",
        "..F.makeshift",
        "..F. [ 9%] x",
    ]
    got = fc.pytest_marks(cut)
    assert (got["marks"], got["failure_positions"], got["last_percent"]) == (8, [3, 6], 43)
    assert fc.stopped_by(2, cut[:2]) == "SIGTERM"
    # Under a failure pytest prints lines of `E` and spaces, and lines of its own after the
    # marks: neither is a mark. The first report made with `pytest` counted two such lines.
    told = [
        "..F. [ 50%]",
        "..s.                                                              [100%]",
        "=================================== FAILURES ===================================",
        "E         ",
        "E",
        "....",
        "FAILED tests/test_a.py::test_b - x",
    ]
    got = fc.pytest_marks(told)
    assert (got["marks"], got["failure_marks"], got["error_marks"]) == (8, 1, 0)
    assert got["failure_positions"] == [2] and got["failed_ids"] == ["tests/test_a.py::test_b"]
    assert fc.pytest_marks(["E         ", "..F"])["failure_positions"] == [2]


@needs_git
def test_a_step_a_signal_stopped_is_neither_passed_nor_failed_and_keeps_its_marks(repo, tmp_path):
    step = fc.Step("test", _py(_KILL.format("SIGTERM")))
    rec = fc.run_step(step, repo, fc.clean_env(), tmp_path / "h.json", tmp_path / "logs", "test")
    assert (rec["status"], rec["signal"], rec["exit_status"]) == ("stopped", "SIGTERM", -15)
    assert rec["log"] == "test-test.log"
    assert (tmp_path / "logs" / rec["log"]).read_text() == "..F. [ 43%]\n"
    assert rec["pytest"]["failure_marks"] == 1 and rec["pytest"]["last_percent"] == 43
    assert rec["pytest"]["failure_positions"] == [2] and rec["pytest"]["failed_ids"] == []
    # The toy repository has no pytest collection to name the mark from, and says so.
    assert rec["pytest"]["named_by_position"] is None
    # A crash is still a failure, and so is a plain non-zero exit.
    crash = fc.run_step(
        fc.Step("lint", _py(_KILL.format("SIGSEGV"))), repo, fc.clean_env(), tmp_path / "h.json"
    )
    assert crash["status"] == "failed" and "signal" not in crash and "log" not in crash
    # Never a pass, and never a failure of the commit, wherever such a record turns up.
    for states in (["stopped"], ["passed", "stopped"], ["unavailable", "stopped"]):
        assert fc.verdict([{"status": s} for s in states]) == fc.UNFINISHED
    assert fc.verdict([{"status": s} for s in ("failed", "stopped")]) == (1, "failed")


@needs_git
def test_a_stopped_run_ends_unfinished_and_resumes_without_rerunning_what_ended(
    repo, tmp_path, monkeypatch
):
    monkeypatch.setattr(fc, "INSTALL", _toy("install", "open('built.pdf','a').write('i')", True))
    monkeypatch.setattr(fc, "ROOT", repo)
    flag = tmp_path / "flag"
    die = (
        f"import os, signal, pathlib; p = pathlib.Path({str(flag)!r}); "
        "open('built.pdf','a').write('t'); "
        "p.exists() or (p.write_text('x'), os.kill(os.getpid(), signal.SIGTERM))"
    )
    steps = (
        fc.INSTALL,
        _toy("lint", "import sys; open('built.pdf','a').write('l'); sys.exit(1)"),
        _toy("test", die),
        _toy("card", "open('built.pdf','a').write('c')"),
    )
    monkeypatch.setattr(fc, "STEPS", steps)
    monkeypatch.setattr(fc, "NAMES", tuple(s.name for s in steps))
    monkeypatch.setattr(fc, "DEFAULT", fc.NAMES)
    monkeypatch.setattr(fc, "LANES", (("build", ("install", "lint", "card")), ("test", ("test",))))
    keep, report = tmp_path / "keep", tmp_path / "r.json"
    partial = report.with_name("r.json.partial")
    args = ["--lanes", "--keep", str(keep), "--report", str(report), "--resume"]
    args += ["--logs", str(tmp_path / "logs")]
    # No state to take up: --resume starts the run. The test lane is stopped by SIGTERM.
    assert fc.main(args) == 3
    assert not report.exists()
    state = json.loads(partial.read_text())
    assert (state["exit_status"], state["verdict"]) == fc.UNFINISHED and state["pending"] == [
        "test"
    ]
    assert {s["step"]: s["status"] for s in state["steps"]} == {
        "install": "passed",
        "lint": "failed",
        "card": "passed",
    }
    (stopped,) = state["stopped"]
    assert (stopped["step"], stopped["signal"], stopped["lane"]) == ("test", "SIGTERM", "test")
    assert fc.verdict(state["steps"]) != (state["exit_status"], state["verdict"])
    assert (keep / "build" / "built.pdf").read_text() == "ilc"
    assert (keep / "test" / "built.pdf").read_text() == "it"
    # Taken up: only `test` runs. `lint` failed and stays failed; nothing in `build` reruns.
    assert fc.main(args) == 1
    assert not partial.exists()
    out = json.loads(report.read_text())
    assert (out["exit_status"], out["verdict"]) == fc.verdict(out["steps"]) == (1, "failed")
    assert {s["step"]: (s["status"], s.get("carried", False)) for s in out["steps"]} == {
        "install": ("passed", True),
        "lint": ("failed", True),
        "test": ("passed", False),
        "card": ("passed", True),
    }
    assert out["resumed"]["times"] == 1 and len(out["resumed"]["states_sha256"]) == 1
    assert out["resumed"]["carried_steps"] == ["install", "lint", "card"]
    assert [s["step"] for s in out["stopped"]] == ["test"]  # the stop stays on record
    assert [(i["lane"], i.get("carried")) for i in out["lane_installs"]] == [("test", True)]
    assert (keep / "build" / "built.pdf").read_text() == "ilc"
    assert (keep / "test" / "built.pdf").read_text() == "itt"  # no second install in the lane
    assert "pending" not in out


@needs_git
def test_a_state_of_another_commit_other_steps_or_a_changed_clone_is_not_resumed(repo, tmp_path):
    keep, partial = tmp_path / "keep", tmp_path / "r.json.partial"
    stop = _toy("test", "import os, signal; os.kill(os.getpid(), signal.SIGTERM)")
    steps = [_toy("lint"), stop]

    def again(steps=steps, **kw):
        return fc.reproduce(repo, "HEAD", steps, keep=keep, partial=partial, resume=True, **kw)

    first = again()
    assert first["verdict"] == "unfinished" and first["pending"] == ["test"]
    partial.write_text(json.dumps(first))
    with pytest.raises(SystemExit, match="steps are not the steps asked for now"):
        again(steps=[_toy("lint"), stop, _toy("card")])
    with pytest.raises(SystemExit, match="do not agree on --lanes"):
        fc.reproduce(repo, "HEAD", steps, keep=keep, partial=partial, resume=True, lanes=True)
    (keep / "table.tex").write_text("edited\n")
    with pytest.raises(SystemExit, match="differs from the commit"):
        again()
    _git(keep, "checkout", "-q", "--", "table.tex")
    (repo / "table.tex").write_text("3 & 4\n")
    _git(repo, "commit", "-q", "-am", "two")
    with pytest.raises(SystemExit, match="cannot resume"):
        again()
    # A finished report is not a state to take up, and without --keep nothing is resumed.
    done = first | {"verdict": "failed", "exit_status": 1}
    partial.write_text(json.dumps(done))
    with pytest.raises(SystemExit, match="cannot resume"):
        again()
    with pytest.raises(SystemExit, match="--resume needs --keep"):
        fc.reproduce(repo, "HEAD", steps, partial=partial, resume=True)


# The reading of the dataset step, and the load (D253) -------------------------------------

DRY_RUN_LINES = """\
2 passed in 0.31s
RELEASE CHECK: PASS
TESTS: PASS (2 passed, 0 skipped, all 2 collected, in 1 shares, 3 s)
VALIDATION
[PASS]  file allowlist
[PASS]  datasets loads every config

========================================================================
toy/toy  (dataset, PUBLIC)  2 files, 6B
card built from lacuna commit abc1234; HEAD is abc1234
========================================================================
        3B  README.md
        3B  runs.jsonl

pre-upload re-scan: [PASS] 2 files clean
upload gate: card matches a clean HEAD

Dry run. Nothing uploaded, no repo created on the Hub. Target: toy/toy.
"""


def _dataset_step() -> tuple[str, str]:
    """A toy `dataset` step: builds two files in the ignored folder and prints the lines
    of a dry run. Returns (the code, the lines)."""
    code = (
        "import os; os.makedirs('dataset', exist_ok=True); "
        "open('dataset/README.md','w').write('c1\\n'); "
        "open('dataset/runs.jsonl','w').write('{}\\n'); "
        f"print({DRY_RUN_LINES!r}, end='')"
    )
    return code, DRY_RUN_LINES


@needs_git
def test_the_dataset_step_keeps_what_it_printed_and_built_and_not_its_last_lines_alone(
    repo, tmp_path
):
    (repo / ".gitignore").write_text("built.pdf\ndataset/\n")
    _git(repo, "commit", "-q", "-am", "ignore the build")
    code, _ = _dataset_step()
    report = fc.reproduce(repo, "HEAD", [_toy("dataset", code, True)], keep=tmp_path / "keep")
    assert report["verdict"] == "reproduced", report
    (step,) = report["steps"]
    d = step["dataset"]
    # The sharding tests' count and the publisher's lines, none of them a time.
    assert d["shards_tests"] == "2 passed"
    assert d["release_check"] == "RELEASE CHECK: PASS"
    assert d["tests"] == "TESTS: PASS (2 passed, 0 skipped, all 2 collected, in 1 shares)"
    assert d["validation"] == ["[PASS]  file allowlist", "[PASS]  datasets loads every config"]
    assert d["listed"] == ["README.md", "runs.jsonl"]
    assert d["upload_gate"] == "upload gate: card matches a clean HEAD"
    assert d["last_line"].startswith("Dry run. Nothing uploaded")
    # The folder, hashed as the manifest hashes its build; the card is left out of one.
    sys.path.insert(0, str(ROOT / "scripts"))
    import release_manifest as rm

    built = rm.folder_files(tmp_path / "keep" / "dataset")
    assert d["built_files"] == 2 and d["built_digest"] == rm.digest(built)
    assert d["built_digest_without_card"] == rm.digest({"runs.jsonl": built["runs.jsonl"]})
    assert d["built_digest_without_card"] != d["built_digest"]
    # The lines the report kept before D253 hold neither the tests nor the validator.
    assert not any("TESTS:" in line or "[PASS]  " in line for line in step["output_tail"][-5:])


@needs_git
def test_a_dataset_step_that_fails_keeps_the_reading_of_what_it_got_to(repo, tmp_path):
    code = "print('RELEASE CHECK: PASS'); print('TESTS: FAIL (1 failed in 2.00s)'); "
    code += "raise SystemExit(1)"
    report = fc.reproduce(repo, "HEAD", [_toy("dataset", code, True)], keep=tmp_path / "keep")
    (step,) = report["steps"]
    assert report["verdict"] == "failed" and step["status"] == "failed"
    assert step["dataset"]["tests"] == "TESTS: FAIL (1 failed)"
    assert step["dataset"]["built_files"] == 0 and step["dataset"]["built_digest"] is None
    assert step["dataset"]["validation"] == [] and step["dataset"]["shards_tests"] is None


def test_the_rule_of_quiet_is_the_profilers_and_is_asked_of_the_start_alone():
    sys.path.insert(0, str(ROOT / "scripts"))
    text = (ROOT / "scripts/dataset_tests_profile.py").read_text()
    theirs = re.search(r"^QUIET_START_LOAD_PER_CPU = ([0-9.]+)$", text, re.M)
    assert theirs and float(theirs[1]) == fc.QUIET_START_LOAD_PER_CPU
    assert fc.quiet([2.0, 9.0, 9.0], 8) is True  # the one-minute average alone
    assert fc.quiet([2.01, 0.0, 0.0], 8) is False
    assert fc.quiet(None, 8) is None and fc.quiet([0.0, 0.0, 0.0], None) is None
    # The readings of the steps hold the run's own work: they are kept and not judged.
    steps = [{"load_1m": [0.5, 30.0]}, {"load_1m": [30.0, None]}, {"status": "unavailable"}]
    block = fc.load_block([[0.5, 1.0, 1.0]], [30.0, 9.0, 3.0], steps)
    assert block["quiet_at_start"] is (0.5 <= fc.QUIET_START_LOAD_PER_CPU * block["cpus"])
    assert block["greatest_step_reading_1m"] == 30.0 and block["step_readings_1m"] == 3
    assert block["rule"] == {"quiet_start_load_1m_per_cpu_at_most": fc.QUIET_START_LOAD_PER_CPU}


@needs_git
@pytest.mark.parametrize("before, word", [([0.0, 5.0, 5.0], True), ([64.0, 1.0, 1.0], False)])
def test_a_report_holds_the_load_it_began_under_and_what_was_said_of_the_machine(
    repo, tmp_path, monkeypatch, before, word
):
    monkeypatch.setattr(fc, "cpus", lambda: 8)
    monkeypatch.setattr(fc, "load_reading", lambda: list(before))
    said = ["`make validate` is running in another clone"]
    report = fc.reproduce(repo, "HEAD", [_toy("lint"), _toy("test")], disclosed=said)
    assert report["verdict"] == "reproduced"  # the load takes nothing from a step that passed
    load = report["load"]
    assert load["before"] == before and load["after"] == before and load["cpus"] == 8
    assert load["quiet_at_start"] is word and load["before_each_start"] == [before]
    assert [s["load_1m"] for s in report["steps"]] == [[before[0], before[0]]] * 2
    assert report["disclosed"] == said


@needs_git
def test_a_system_that_keeps_no_load_average_is_not_read_as_quiet(repo, monkeypatch):
    monkeypatch.setattr(fc, "load_reading", lambda: None)
    report = fc.reproduce(repo, "HEAD", [_toy("lint")])
    assert report["load"]["quiet_at_start"] is None and report["load"]["before"] is None
    assert report["steps"][0]["load_1m"] == [None, None] and report["disclosed"] == []


def test_require_quiet_starts_nothing_on_a_busy_machine(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fc, "cpus", lambda: 8)
    monkeypatch.setattr(fc, "load_reading", lambda: [9.5, 9.0, 8.0])
    monkeypatch.setattr(fc, "reproduce", lambda *a, **k: pytest.fail("a run was started"))
    out = tmp_path / "r.json"
    assert fc.main(["--require-quiet", "--report", str(out)]) == fc.NOT_QUIET
    assert fc.NOT_QUIET not in (0, 1, 2, fc.UNFINISHED[0])
    assert not out.exists() and not list(tmp_path.iterdir())
    assert "Nothing was cloned, run or written" in capsys.readouterr().out


@needs_git
def test_a_run_taken_up_keeps_the_load_of_each_start_and_is_quiet_only_if_each_was(
    repo, tmp_path, monkeypatch
):
    monkeypatch.setattr(fc, "cpus", lambda: 8)
    monkeypatch.setattr(fc, "load_reading", lambda: [0.1, 0.1, 0.1])
    keep, partial = tmp_path / "keep", tmp_path / "r.json.partial"
    flag = tmp_path / "second"
    stop = (
        f"import os, signal; os.path.exists({str(flag)!r}) or os.kill(os.getpid(), signal.SIGTERM)"
    )
    steps = [_toy("lint"), _toy("test", stop)]
    first = fc.reproduce(repo, "HEAD", steps, keep=keep, partial=partial, disclosed=["a"])
    assert first["verdict"] == "unfinished" and first["load"]["quiet_at_start"] is True
    partial.write_text(json.dumps(first))
    flag.write_text("")
    monkeypatch.setattr(fc, "load_reading", lambda: [40.0, 9.0, 3.0])
    again = fc.reproduce(
        repo, "HEAD", steps, keep=keep, partial=partial, resume=True, disclosed=["a", "b"]
    )
    assert again["verdict"] == "reproduced"
    assert again["load"]["before_each_start"] == [[0.1, 0.1, 0.1], [40.0, 9.0, 3.0]]
    assert again["load"]["before"] == [0.1, 0.1, 0.1] and again["load"]["quiet_at_start"] is False
    assert again["disclosed"] == ["a", "b"]
