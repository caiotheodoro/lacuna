"""The order of the evidence and the holders, and what a record is worth at a commit.

`scripts/release_evidence.py` (D201) says in which order the last commit of work, its
holder, the runs, the commit of their records and the second holder come, keeps a note of
the runs that a stopped run is taken up from, and reads from git what a record on file is
still worth at a ref. These tests make that order on a toy repository with the three runs
replaced by functions that write small records of the right shape. Nothing here clones,
starts docker or runs a dataset test, and nothing reads the network. The last tests read
this repository's own tree.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_evidence as ev  # noqa: E402
import release_holder as rh  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

MANIFEST, REHEARSAL = "artifacts/release/manifest.json", "artifacts/release/rehearsal.json"
FRESH = "tests/fixtures/repro/fresh_clone_lanes_{}.json"
RIG = "tests/fixtures/repro/rig_smoke_{}.json"
PROFILE = "artifacts/dataset_tests/profile.json"
WORK = {
    "src/a.py": "a = 1\n",
    "uv.lock": "lock\n",
    "rig/compose.yaml": "services: {}\n",
    "scripts/rig_run.py": "run = 1\n",
    "scripts/build_dataset.py": "build = 1\n",
    "docs/REPRODUCE.md": "runs\n",
    "docs/DECISIONS.md": "log\n",
    "README.md": "read\n",
    MANIFEST: "{}\n",
    REHEARSAL: "{}\n",
    PROFILE: "{}\n",
}


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str = "c") -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _holder(repo: Path, of: str) -> str:
    return _commit(repo, {MANIFEST: f'{{"commit": "{of}"}}\n', REHEARSAL: f'{{"of": "{of}"}}\n'})


def _fresh(commit: str, verdict: str = "reproduced") -> str:
    body = {
        "commit": commit,
        "verdict": verdict,
        "exit_status": 0 if verdict == "reproduced" else 1,
        "source_worktree_dirty": False,
        "scope": ["install", "test"],
        "not_requested": ["dataset"],
    }
    return json.dumps(body) + "\n"


def _rig(commit: str) -> str:
    body = {"commit": commit, "integrity": {"ok": True, "problems": []}}
    return json.dumps(body | {"agent_exit_codes": {"a": 0}, "source_worktree_dirty": False}) + "\n"


def _profile(repo: Path, commit: str) -> str:
    rel = "scripts/build_dataset.py"
    body = {
        "commit": commit[:7],
        "commit_at_start": commit[:7],
        "inputs": {rel: hashlib.sha256((repo / rel).read_bytes()).hexdigest()},
        "validator": {"failed": []},
        "runs": {"memo": {"ok": True}, "no_memo": None},
        "comparison": None,
    }
    return json.dumps(body) + "\n"


def _records(repo: Path, of: str, verdict: str = "reproduced") -> dict[str, str]:
    return {
        FRESH.format(of[:7]): _fresh(of, verdict),
        RIG.format(of[:7]): _rig(of),
        PROFILE: _profile(repo, of),
        "docs/REPRODUCE.md": f"runs\nof {of[:7]}\n",
    }


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "t")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    path = tmp_path / "toy"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    _commit(path, {"README.md": "first\n"})
    return path


@pytest.fixture
def order(repo):
    """C, H1, E, H2: the order the script works to, with records that passed."""
    c = _commit(repo, WORK, "work")
    h1 = _holder(repo, c)
    e = _commit(repo, _records(repo, h1), "evidence")
    h2 = _holder(repo, e)
    return {"repo": repo, "C": c, "H1": h1, "E": e, "H2": h2}


# Paths ---------------------------------------------------------------------------------


def test_a_record_of_a_run_and_a_file_that_registers_one_are_told_from_work():
    assert ev.path_class(FRESH.format("abc1234")) == "record"
    assert ev.path_class("tests/fixtures/repro/rig_failed_abc1234.json") == "record"
    assert ev.path_class("tests/fixtures/ci/runs/1.json") == "record"
    assert ev.path_class(PROFILE) == "record"
    assert ev.path_class("docs/REPRODUCE.md") == "registration"
    # Other fixtures of the same folder are results, not records of a run of the tree.
    assert ev.path_class("tests/fixtures/repro/sim_profile.json") is None
    assert ev.path_class("tests/fixtures/repro/deeper/fresh_clone_x.json") is None
    assert ev.path_class("scripts/release_evidence.py") is None
    assert ev.path_class(MANIFEST) is None


def test_the_release_records_are_never_among_the_paths_of_evidence():
    assert not any(ev.path_class(p) for p in ev.rm.RECORD_PATHS)


# The chain and the relation --------------------------------------------------------------


def test_the_chain_walks_over_holders_and_evidence_commits_to_the_last_commit_of_work(order):
    walked = ev.chain(order["repo"])
    assert walked["content_commit"] == order["C"]
    assert [(s["commit"], s["role"]) for s in walked["steps"]] == [
        (order["H2"], "holder"),
        (order["E"], "evidence"),
        (order["H1"], "holder"),
    ]
    # The holder's own rule is not changed: H2 releases E, not C.
    assert rh.release_commit(order["repo"]) == order["E"]


def test_a_commit_that_adds_a_record_and_changes_work_is_not_an_evidence_commit(order):
    repo = order["repo"]
    mixed = _commit(repo, {FRESH.format("zzzzzzz"): _fresh(order["H2"]), "src/a.py": "a = 2\n"})
    assert not ev.evidence_only(repo, mixed)
    assert ev.chain(repo)["content_commit"] == mixed
    assert not ev.evidence_only(repo, order["H2"])  # records of the release alone: a holder
    assert ev.evidence_only(repo, order["E"])


def test_what_a_record_is_worth_is_one_of_six_words_read_from_git(order):
    repo, at = order["repo"], order
    assert ev.relation(repo, at["H2"], "HEAD")["class"] == "exact"
    assert ev.relation(repo, at["C"], at["H1"])["class"] == "same-content"
    assert ev.relation(repo, at["E"], at["H2"])["class"] == "same-content"
    rel = ev.relation(repo, at["H1"], at["H2"])
    assert rel["class"] == "evidence-only" and rel["holds"] and rel["other_moved"] == 0
    assert rel["registration_moved"] == ["docs/REPRODUCE.md"]
    assert rel["records_moved"] == sorted(
        [FRESH.format(at["H1"][:7]), RIG.format(at["H1"][:7]), PROFILE]
    )
    # A commit named by seven characters, as the dataset profile names its own.
    assert ev.relation(repo, at["H1"][:7], at["H2"])["commit"] == at["H1"]
    assert ev.relation(repo, "0" * 40, "HEAD") == {
        "class": "unknown",
        "holds": False,
        "named": "0" * 40,
        "in_history": None,
    }
    work = _commit(repo, {"README.md": "read again\n"})
    rel = ev.relation(repo, at["H1"], work)
    assert rel["class"] == "stale" and not rel["holds"]
    assert rel["other_moved"] == 1 and rel["other_moved_first"] == ["README.md"]
    assert ev.relation(repo, at["H1"], work, inputs_moved=[])["class"] == "inputs-equal"
    assert ev.relation(repo, at["H1"], work, inputs_moved=["src/a.py"])["class"] == "stale"


def test_a_holder_only_commit_never_changes_what_a_record_is_worth(order):
    repo = order["repo"]
    before = ev.status(repo)
    again = _holder(repo, order["E"] + " again")
    after = ev.status(repo)
    assert before["ok"] and after["ok"] and after["ref"] == again
    assert rh.release_commit(repo) == order["E"]
    for kind in ("repro-fresh", "rig-smoke", "dataset-profile"):
        a, b = before["kinds"][kind]["records"], after["kinds"][kind]["records"]
        assert {p: r["relation"]["class"] for p, r in a.items()} == {
            p: r["relation"]["class"] for p, r in b.items()
        }
        assert before["kinds"][kind]["counting"] == after["kinds"][kind]["counting"]


def test_a_record_whose_commit_left_the_history_does_not_hold(order):
    """A squash keeps the files and loses the commit, as D152 says of the manifest."""
    repo = order["repo"]
    tree = _git(repo, "rev-parse", "HEAD^{tree}")
    squashed = _git(repo, "commit-tree", tree, "-m", "squashed")
    rel = ev.relation(repo, order["H1"], squashed)
    assert rel["class"] == "evidence-only" and rel["in_history"] is False and not rel["holds"]
    report = ev.status(repo, squashed)
    assert not report["ok"] and "repro-fresh" in report["missing"]
    assert any("not in the history" in line for line in ev.status_lines(report))


# The status ------------------------------------------------------------------------------


def test_at_the_second_holder_every_kind_has_a_record_that_holds_and_passed(order):
    report = ev.status(order["repo"])
    assert report["ok"] and report["is_holder"] and report["missing"] == []
    assert report["releases"] == order["E"]
    fresh = report["kinds"]["repro-fresh"]["records"][FRESH.format(order["H1"][:7])]
    assert fresh["relation"]["class"] == "evidence-only" and fresh["counts"]
    assert "not requested: dataset" in fresh["says"]  # a pass is of its scope and says so
    text = "\n".join(ev.status_lines(report))
    assert "evidence-only (4 paths" in text and "is a holder of" in text


def test_the_evidence_commit_itself_is_not_a_release(order):
    report = ev.status(order["repo"], order["E"])
    assert not report["is_holder"] and not report["ok"] and report["missing"] == []


def test_a_failed_report_that_holds_is_a_failed_report_of_this_tree(repo):
    c = _commit(repo, WORK, "work")
    h1 = _holder(repo, c)
    e = _commit(repo, _records(repo, h1, verdict="failed"))
    _holder(repo, e)
    report = ev.status(repo)
    assert not report["ok"] and report["missing"] == ["repro-fresh"]
    path = FRESH.format(h1[:7])
    assert report["kinds"]["repro-fresh"]["held_and_not_passed"] == [path]
    assert f"{path} is of this tree and did not pass" in "\n".join(ev.status_lines(report))


def test_work_after_the_records_makes_a_report_stale_and_leaves_a_rig_record_whose_inputs_stand(
    order,
):
    repo = order["repo"]
    w = _commit(repo, {"README.md": "read again\n"}, "work")
    _holder(repo, w)
    report = ev.status(repo)
    assert report["missing"] == ["repro-fresh"]  # of the whole tree, and the tree moved
    rig = report["kinds"]["rig-smoke"]["records"][RIG.format(order["H1"][:7])]
    assert rig["relation"]["class"] == "inputs-equal" and rig["counts"]
    profile = report["kinds"]["dataset-profile"]["records"][PROFILE]
    assert profile["relation"]["class"] == "inputs-equal" and profile["counts"]
    # A file the rig hashes, and one the profile holds a hash of.
    w2 = _commit(repo, {"src/a.py": "a = 2\n", "scripts/build_dataset.py": "build = 2\n"})
    _holder(repo, w2)
    report = ev.status(repo)
    assert report["missing"] == ["repro-fresh", "rig-smoke", "dataset-profile"]
    rig = report["kinds"]["rig-smoke"]["records"][RIG.format(order["H1"][:7])]
    assert rig["relation"]["inputs_moved"] == ["src/a.py"]
    profile = report["kinds"]["dataset-profile"]["records"][PROFILE]
    assert profile["relation"]["inputs_moved"] == ["scripts/build_dataset.py"]


def test_the_status_reads_the_commit_and_not_the_working_copy(order):
    repo = order["repo"]
    (repo / FRESH.format(order["H1"][:7])).write_text(_fresh(order["H1"], "failed"))
    (repo / FRESH.format("0000000")).write_text(_fresh(order["H2"]))
    assert ev.status(repo)["ok"]
    assert list(ev.status(repo)["kinds"]["repro-fresh"]["records"]) == [
        FRESH.format(order["H1"][:7])
    ]


# The runs and their note -----------------------------------------------------------------


def _runner(repo: Path, wrote: list, verdict: str = "reproduced", code: int = 0, partial=False):
    """What stands in for a run: it writes the record its command names, outside the tree."""

    def run(cmd: list[str], cwd: Path) -> int:
        wrote.append(cmd)
        head = _git(repo, "rev-parse", "HEAD")
        if "--report" in cmd:
            out = Path(cmd[cmd.index("--report") + 1])
            if partial and "--resume" not in cmd:
                out.with_name(out.name + ".partial").write_text("{}\n")
                return 3
            out.with_name(out.name + ".partial").unlink(missing_ok=True)
            out.write_text(_fresh(head, verdict))
        elif cmd[:2] == ["make", "rig-smoke-record"]:
            if code == 0:
                Path(cmd[2].split("=", 1)[1]).write_text(_rig(head))
        else:
            Path(cmd[cmd.index("--out") + 1]).write_text(_profile(repo, head))
        return code

    return run


@pytest.fixture
def at_holder(repo):
    c = _commit(repo, WORK, "work")
    return {"repo": repo, "C": c, "H1": _holder(repo, c)}


def test_a_run_is_refused_in_a_working_copy_that_is_not_the_commit(at_holder):
    repo, said, wrote = at_holder["repo"], [], []
    (repo / "notes.txt").write_text("x\n")
    assert ev.run(repo, "rig-smoke", runner=_runner(repo, wrote), say=said.append) == 2
    assert wrote == [] and "the working copy has 1 changes (notes.txt)" in said[0]
    assert not ev.ledger_path(repo).exists()


def test_the_clone_is_reproduced_at_a_holder_and_nowhere_else(repo):
    """D188: at a commit that is not a holder the report is `failed` on the holder tests."""
    _commit(repo, WORK, "work")
    said, wrote = [], []
    assert ev.run(repo, "repro-fresh", runner=_runner(repo, wrote), say=said.append) == 2
    assert wrote == [] and "HEAD is not a holder" in said[0]
    # The rig and the profile read no holder test and run at either commit.
    assert ev.run(repo, "rig-smoke", runner=_runner(repo, wrote), say=said.append) == 0


def test_every_run_writes_outside_the_tree_and_the_note_says_what_it_wrote(at_holder):
    repo, wrote = at_holder["repo"], []
    for kind in ev.RUNNABLE:
        assert ev.run(repo, kind, runner=_runner(repo, wrote), say=lambda _: None) == 0
    assert ev.dirty(repo) == []
    note = json.loads(ev.ledger_path(repo).read_text())
    assert note["commit"] == at_holder["H1"] and set(note["kinds"]) == set(ev.RUNNABLE)
    for kind in ev.RUNNABLE:
        (attempt,) = note["kinds"][kind]["attempts"]
        out = Path(attempt["file"])
        assert attempt["state"] == "ended" and attempt["passed"] and attempt["returncode"] == 0
        assert ev.git_dir(repo) in out.parents
        assert not str(out).startswith(str(repo / "tests")) and ".git" in out.parts
        assert hashlib.sha256(out.read_bytes()).hexdigest() == attempt["sha256"]
    for cmd in wrote:  # no path a command is given is in the working copy
        given = [a.split("=", 1)[-1] for a in cmd if a.startswith(("/", "RIG_"))]
        assert given and all(".git" in Path(g).parts for g in given)


def test_a_kind_that_ended_is_not_run_again_and_another_attempt_keeps_the_first(at_holder):
    repo, wrote, said = at_holder["repo"], [], []
    assert (
        ev.run(repo, "repro-fresh", runner=_runner(repo, wrote, "failed", 1), say=said.append) == 1
    )
    assert ev.run(repo, "repro-fresh", runner=_runner(repo, wrote), say=said.append) == 1
    assert len(wrote) == 1 and "not run again without --again" in said[-1]
    assert (
        ev.run(repo, "repro-fresh", again=True, runner=_runner(repo, wrote), say=said.append) == 0
    )
    first, second = json.loads(ev.ledger_path(repo).read_text())["kinds"]["repro-fresh"]["attempts"]
    assert (first["n"], first["verdict"], first["passed"]) == (1, "failed", False)
    assert (second["n"], second["verdict"], second["passed"]) == (2, "reproduced", True)
    assert first["file"] != second["file"] and Path(first["file"]).is_file()


def test_a_run_that_stopped_is_taken_up_and_a_partial_report_is_never_a_pass(at_holder):
    repo, wrote, said = at_holder["repo"], [], []
    stopped = _runner(repo, wrote, partial=True)
    assert ev.run(repo, "repro-fresh", runner=stopped, say=said.append) == 3
    note = json.loads(ev.ledger_path(repo).read_text())
    (attempt,) = note["kinds"]["repro-fresh"]["attempts"]
    assert attempt["state"] == "stopped" and "passed" not in attempt and "file" not in attempt
    assert ev.run(repo, "repro-fresh", runner=stopped, say=said.append) == 0
    assert "--resume" not in wrote[0] and "--resume" in wrote[1]
    # The same attempt, the same clone and the same report: nothing that ended ran twice.
    keep = [c[c.index("--keep") + 1] for c in wrote]
    assert keep[0] == keep[1]
    (attempt,) = json.loads(ev.ledger_path(repo).read_text())["kinds"]["repro-fresh"]["attempts"]
    assert attempt["state"] == "ended" and attempt["passed"] and len(attempt["taken_up_utc"]) == 1


def test_a_run_during_which_head_moved_is_of_no_commit(at_holder):
    repo, said = at_holder["repo"], []

    def moves(cmd, cwd):
        _commit(repo, {"README.md": "moved\n"})
        Path(cmd[2].split("=", 1)[1]).write_text(_rig(at_holder["H1"]))
        return 0

    assert ev.run(repo, "rig-smoke", runner=moves, say=said.append) == 3
    assert "HEAD moved" in said[-1]


def test_a_rig_run_that_failed_ends_with_no_record_and_is_not_a_pass(at_holder):
    repo, said = at_holder["repo"], []
    assert ev.run(repo, "rig-smoke", runner=_runner(repo, [], code=1), say=said.append) == 1
    (attempt,) = json.loads(ev.ledger_path(repo).read_text())["kinds"]["rig-smoke"]["attempts"]
    assert attempt["state"] == "ended" and attempt["verdict"] == "no record written"
    assert not attempt["passed"] and "file" not in attempt


def test_the_note_of_another_tree_is_not_used_and_not_written_over(at_holder):
    repo, wrote = at_holder["repo"], []
    assert ev.run(repo, "rig-smoke", runner=_runner(repo, wrote), say=lambda _: None) == 0
    old = ev.ledger_path(repo).read_text()
    w = _commit(repo, {"README.md": "more work\n"})
    with pytest.raises(ev.EvidenceError, match="whose files are not HEAD's"):
        ev.run(repo, "rig-smoke", runner=_runner(repo, wrote), say=lambda _: None)
    assert ev.ledger_path(repo).read_text() == old and len(wrote) == 1
    assert ev.run(repo, "rig-smoke", new=True, runner=_runner(repo, wrote), say=lambda _: None) == 0
    aside = [p for p in ev.git_dir(repo).glob(ev.LEDGER_NAME + ".*") if p.suffix != ".tmp"]
    assert len(aside) == 1 and aside[0].read_text() == old
    assert json.loads(ev.ledger_path(repo).read_text())["commit"] == w


def test_a_holder_made_again_keeps_the_note_since_the_files_are_the_same(at_holder):
    repo, wrote = at_holder["repo"], []
    assert ev.run(repo, "rig-smoke", runner=_runner(repo, wrote), say=lambda _: None) == 0
    _holder(repo, at_holder["C"] + " again")
    said = []
    assert ev.run(repo, "rig-smoke", runner=_runner(repo, wrote), say=said.append) == 0
    assert len(wrote) == 1 and "not run again" in said[-1]


def test_a_dry_run_prints_the_command_and_leaves_no_note(at_holder):
    repo, said = at_holder["repo"], []
    assert ev.run(repo, "dataset-profile", dry_run=True, say=said.append) == 0
    assert "scripts/dataset_tests_profile.py --out" in said[-1]
    assert not ev.ledger_path(repo).exists()


# Collect and commit ----------------------------------------------------------------------


def _all_runs(repo: Path) -> None:
    for kind in ev.RUNNABLE:
        assert ev.run(repo, kind, runner=_runner(repo, []), say=lambda _: None) == 0


def test_the_whole_order_from_the_runs_to_the_second_holder(at_holder):
    repo, h1, said = at_holder["repo"], at_holder["H1"], []
    assert ev.stage(repo)["stage"] == "runs"
    assert ev.plan_lines(repo)[-1].endswith("release_evidence.py collect")
    _all_runs(repo)
    assert ev.collect(repo, say=said.append) == 0
    assert ev.dirty(repo) == sorted([FRESH.format(h1[:7]), RIG.format(h1[:7]), PROFILE])
    (repo / "docs/REPRODUCE.md").write_text(f"runs\nof {h1[:7]}\n")
    assert ev.stage(repo)["stage"] == "collected"
    assert ev.commit(repo, say=said.append) == 0
    e = _git(repo, "rev-parse", "HEAD")
    assert ev.dirty(repo) == [] and ev.evidence_only(repo, e) and rh.parents(repo, e) == [h1]
    assert DECISION_IN(_git(repo, "log", "-1", "--format=%s"))
    assert ev.stage(repo)["stage"] == "evidence" and not ev.status(repo)["ok"]
    assert (
        "-> E, the commit of the records alone: `make release-holder` again"
        in ev.plan_lines(repo)[4]
    )
    _holder(repo, e)
    assert ev.stage(repo)["stage"] == "final" and ev.status(repo)["ok"]


def DECISION_IN(subject: str) -> bool:
    return ev.DECISION in subject and "alone" in subject


def test_collect_names_every_attempt_it_does_not_copy(at_holder):
    repo, said = at_holder["repo"], []
    ev.run(repo, "repro-fresh", runner=_runner(repo, [], "failed", 1), say=lambda _: None)
    ev.run(repo, "repro-fresh", again=True, runner=_runner(repo, []), say=lambda _: None)
    ev.run(repo, "rig-smoke", runner=_runner(repo, [], code=1), say=lambda _: None)
    assert ev.collect(repo, say=said.append) == 1  # the profile was not run
    text = "\n".join(said)
    assert (
        "not copied, and to be said where the record is registered: repro-fresh attempt 1" in text
    )
    assert "rig-smoke attempt 1 (exit 1) wrote no record" in text
    assert "dataset-profile has no attempt that ended" in text
    assert ev.dirty(repo) == [FRESH.format(at_holder["H1"][:7])]


def test_collect_refuses_a_file_that_is_not_the_one_the_run_wrote(at_holder):
    repo = at_holder["repo"]
    _all_runs(repo)
    note = json.loads(ev.ledger_path(repo).read_text())
    Path(note["kinds"]["rig-smoke"]["attempts"][0]["file"]).write_text(_rig("0" * 40))
    with pytest.raises(ev.EvidenceError, match="is not the file attempt 1 of rig-smoke wrote"):
        ev.collect(repo, say=lambda _: None)


def test_commit_refuses_work_and_records_of_another_tree(at_holder):
    repo, h1 = at_holder["repo"], at_holder["H1"]
    _all_runs(repo)
    ev.collect(repo, say=lambda _: None)
    (repo / "src/a.py").write_text("a = 3\n")
    assert any(
        "1 changes outside the paths of evidence: src/a.py" in p for p in ev.commit_problems(repo)
    )
    said = []
    assert ev.commit(repo, say=said.append) == 1 and _git(repo, "rev-parse", "HEAD") == h1
    _git(repo, "checkout", "--", "src/a.py")
    assert ev.commit_problems(repo) == []
    first = _git(repo, "rev-list", "--max-parents=0", "HEAD")
    (repo / RIG.format("0000000")).write_text(_rig(first))
    (problem,) = ev.commit_problems(repo)
    assert "whose files are not HEAD's" in problem and RIG.format("0000000") in problem
    (repo / RIG.format("0000000")).unlink()
    for rel in ev.dirty(repo):
        if ev.path_class(rel) == "record":
            _git(repo, "checkout", "--", rel) if rel == PROFILE else (repo / rel).unlink()
    (repo / "docs/REPRODUCE.md").write_text("words alone\n")
    assert ev.commit_problems(repo) == ["no record of a run is added or changed"]


# This repository's tree ------------------------------------------------------------------


def test_the_paths_the_script_names_are_paths_of_this_tree():
    for rel in (*ev.REGISTRATION, *ev.RIG_PATHS):
        assert (ROOT / rel).exists(), rel
    for kind in ev.RUNNABLE:
        assert ev.path_class(ev.KINDS[kind]["tree_path"].format(short="abc1234")) == "record"
    assert [k for k, s in ev.KINDS.items() if s["required"]] == list(ev.RUNNABLE)
    # The rig's four inputs are the ones scripts/repro_record.py compares a record on.
    import repro_record

    assert set(repro_record.RIG_INPUTS) == {
        "source_sha256",
        "configs",
        "driver_sha256",
        "lock_sha256",
    }
    # The profile's own check and this one read the same key of the record.
    assert "inputs" in json.loads((ROOT / PROFILE).read_text())


def test_the_commands_are_the_ones_the_makefile_and_the_scripts_have():
    make = (ROOT / "Makefile").read_text()
    scratch = Path("/x")
    fresh = ev.command("repro-fresh", scratch / "r.json", scratch, 1)
    assert "scripts/fresh_clone_repro.py" in fresh and "--resume" not in fresh
    source = (ROOT / "scripts" / "fresh_clone_repro.py").read_text()
    for flag in ("--lanes", "--keep", "--report", "--logs", "--resume"):
        assert f'"{flag}"' in source
    rig = ev.command("rig-smoke", scratch / "g.json", scratch, 1)
    assert rig[:2] == ["make", "rig-smoke-record"] and "\nrig-smoke-record:" in make
    assert {a.split("=")[0] for a in rig[2:]} == {"RIG_RECORD_OUT", "RIG_RECORD_LOG"}
    assert "RIG_RECORD_OUT ?=" in make and "RIG_RECORD_LOG ?=" in make
    profile = ev.command("dataset-profile", scratch / "p.json", scratch, 1)
    source = (ROOT / "scripts" / "dataset_tests_profile.py").read_text()
    assert '"--out"' in source and '"--progress"' in source and "--progress" in profile
    assert " ".join(profile[:6]) in make  # uv run --group dataset python <script>


def test_the_records_on_file_in_this_tree_are_read_and_each_gets_one_of_the_six_words():
    if ev._try(ROOT, "rev-parse", "--is-shallow-repository") != "false\n":
        pytest.skip("no git history here: a record's commit cannot be compared")
    report = ev.status(ROOT)
    words = {"exact", "same-content", "evidence-only", "inputs-equal", "stale", "unknown"}
    for kind in ev.KINDS:
        records = report["kinds"][kind]["records"]
        assert records, kind
        assert {r["relation"]["class"] for r in records.values()} <= words
        for path in records:
            assert ev.path_class(path) == "record"
    assert report["ok"] == (report["is_holder"] and not report["missing"])
    assert ev.status_lines(report)


W8_TIP = "2e8523e12e0a450f849073f2e2d8e3a4e0ef4a4f"


def test_what_docs_release_says_of_the_wave_8_tip_is_what_the_status_gives_there():
    """D201, docs/RELEASE.md: no report of a clone and no profile held at that holder."""
    if ev.resolve(ROOT, W8_TIP) is None:
        pytest.skip("the wave-8 tip is not in this clone")
    report = ev.status(ROOT, W8_TIP)
    assert report["is_holder"] and not report["ok"]
    assert report["missing"] == ["repro-fresh", "dataset-profile"]
    rig = report["kinds"]["rig-smoke"]
    assert len(rig["counting"]) == 3
    assert {rig["records"][p]["relation"]["class"] for p in rig["counting"]} == {"inputs-equal"}
    assert W8_TIP[:7] in (ROOT / "docs" / "RELEASE.md").read_text()
