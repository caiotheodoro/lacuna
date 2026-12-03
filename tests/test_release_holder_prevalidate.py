"""The questions asked of a holder before it is sent (scripts/release_holder_prevalidate.py, D246).

Every test but the last few runs on a toy repository made here: two records, a script
that copies a read time out of one of them into a third file, a test that holds the
third file to the script, and beside them the things that must not be taken for it. The
toy's tests are run by pytest in a process of their own, as the script runs the real
ones; nothing here builds a release, reads the network or runs the suite.

The controls, by name:
- the copy is found before the holder (`predict`) and at it (`sweep`);
- a script that reads the records and copies nothing a holder rewrites is not;
- a file that holds an earlier holder's value and that no test holds to HEAD is named a
  carrier and is not a failure;
- a test that fails before the holder too is not blamed on the holder;
- a value that did not move, a short value and a number are not looked for;
- the working copy, the branch and the refs are as they were, also when the run breaks.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_holder as rh  # noqa: E402
import release_holder_prevalidate as pv  # noqa: E402

MANIFEST, REHEARSAL = pv.RECORD_PATHS
T0 = ("2031-01-01T10:00:00Z", "2031-01-01T10:05:00Z", "2031-01-01T10:06:00Z")
T1 = ("2031-02-01T10:00:00Z", "2031-02-01T10:05:00Z", "2031-02-01T10:06:00Z")
PUBLISHED = "2030-06-01T00:00:00Z"

COPIER = '''\
"""Writes fixtures/copy.json. {what}"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    rehearsal = json.loads((ROOT / "artifacts/release/rehearsal.json").read_text())
    return {{"repo": rehearsal["github"]["repo"]{extra}}}


if __name__ == "__main__":
    (ROOT / "fixtures").mkdir(exist_ok=True)
    (ROOT / "fixtures/copy.json").write_text(json.dumps(build()))
'''
COPIES = COPIER.format(
    what="Copies the read time.", extra=', "read_utc": rehearsal["github"]["checked_utc"]'
)
HONEST = COPIER.format(what="Copies nothing a holder rewrites.", extra="")
TEST_COPIER = """\
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import copier


def test_the_file_is_what_the_script_writes():
    assert json.loads((ROOT / "fixtures/copy.json").read_text()) == copier.build()


def test_something_else_of_the_script():
    assert copier.build()["repo"] == "someone/toy"
"""
TEST_UNRELATED = "def test_nothing_of_the_records():\n    assert 1 + 1 == 2\n"
TEST_BROKEN = """\
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_fails_at_any_commit():
    record = json.loads((ROOT / "artifacts/release/manifest.json").read_text())
    assert record["never"] == "true"
"""


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _records(times: tuple[str, str, str], tree: str = "a" * 40) -> dict[str, str]:
    manifest = json.dumps(
        {"commit": tree, "files": 77, "hub": {"checked_utc": times[0], "repo": "someone/toy"}},
        indent=1,
    )
    sha = hashlib.sha256(manifest.encode()).hexdigest()
    rehearsal = json.dumps(
        {
            "manifest_sha256": sha,
            "commands": {"check": f"sha256sum -c # {sha}"},
            "hub": {"checked_utc": times[1]},
            "github": {
                "checked_utc": times[2],
                "repo": "someone/toy",
                "releases": [{"published_at": PUBLISHED, "tag": "v1"}],
            },
        },
        indent=1,
    )
    return {MANIFEST: manifest, REHEARSAL: rehearsal}


def _write(repo: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)


def _commit(repo: Path, files: dict[str, str], message: str = "work") -> str:
    _write(repo, files)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _regenerate(repo: Path) -> None:
    subprocess.run([sys.executable, "scripts/copier.py"], cwd=repo, check=True)


@pytest.fixture()
def toy(tmp_path: Path, monkeypatch) -> Path:
    for name in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(name, "t")
    for name in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(name, "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    repo = tmp_path / "toy"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _write(
        repo,
        {
            **_records(T0),
            "scripts/copier.py": COPIES,
            "tests/test_copier.py": TEST_COPIER,
            "tests/test_unrelated.py": TEST_UNRELATED,
            ".gitignore": "__pycache__/\n",
        },
    )
    _regenerate(repo)
    _commit(repo, {})
    return repo


def _everything(repo: Path) -> tuple:
    return (
        _git(repo, "rev-parse", "HEAD"),
        _git(repo, "status", "--porcelain", "--untracked-files=all"),
        _git(repo, "for-each-ref"),
        _git(repo, "worktree", "list", "--porcelain").count("worktree "),
        pv.scratch_dir(repo).exists(),
    )


def _holder(repo: Path, times: tuple[str, str, str] = T1) -> str:
    return _commit(repo, _records(times), "the two records, alone")


# Before the holder ------------------------------------------------------------------------


def test_predict_finds_the_copy_and_names_the_test_and_the_file(toy: Path):
    before = _everything(toy)
    report = pv.predict(toy)
    assert _everything(toy) == before
    assert report["verdict"] == "stale at every holder" and pv.exit_code(report) == 1
    flipped = report["tests"]["pass_at_the_commit_and_fail_at_the_made_up_holder"]
    assert [f["test"] for f in flipped] == [
        "tests/test_copier.py::test_the_file_is_what_the_script_writes"
    ]
    assert flipped[0]["carriers_its_file_reads"] == ["fixtures/copy.json"]
    assert [c["path"] for c in report["carriers"]] == ["fixtures/copy.json"]
    assert report["carriers"][0]["holds"] == ["rehearsal.json:/github/checked_utc"]
    # The test of the same file that the holder does not move is not blamed, and the
    # test that reads no record is not run at all.
    assert report["tests"]["files"] == ["tests/test_copier.py"]
    assert report["tests"]["at_the_commit"]["passed"] == 2
    assert report["tests"]["at_the_made_up_holder"] == {
        "passed": 1,
        "failed": 1,
        "error": 0,
        "skipped": 0,
    }
    # No value is in the report: one that quoted a read time would carry it.
    assert not any(t in json.dumps(report) for t in T0)


def test_predict_passes_a_script_that_copies_nothing_a_holder_rewrites(toy: Path):
    _write(toy, {"scripts/copier.py": HONEST})
    _regenerate(toy)
    _commit(toy, {})
    report = pv.predict(toy)
    assert report["verdict"] == "nothing stale found" and pv.exit_code(report) == 0
    assert report["carriers"] == []
    # It was asked: the file that reads the record ran, and passed on both sides.
    assert report["tests"]["files"] == ["tests/test_copier.py"]
    assert report["tests"]["at_the_commit"] == report["tests"]["at_the_made_up_holder"]
    assert report["tests"]["at_the_commit"]["passed"] == 2


def test_predict_does_not_blame_the_holder_for_a_test_that_failed_before_it(toy: Path):
    _write(toy, {"scripts/copier.py": HONEST, "tests/test_broken.py": TEST_BROKEN})
    _regenerate(toy)
    _commit(toy, {})
    report = pv.predict(toy)
    assert report["verdict"] == "nothing stale found"
    assert report["tests"]["failing_at_both"] == ["tests/test_broken.py::test_fails_at_any_commit"]
    assert report["tests"]["pass_at_the_commit_and_fail_at_the_made_up_holder"] == []


def test_predict_reads_the_commit_and_not_the_working_copy(toy: Path):
    """A repair that is on disk and not committed is not a repair of the commit."""
    _write(toy, {"scripts/copier.py": HONEST})
    _regenerate(toy)
    assert pv.predict(toy)["verdict"] == "stale at every holder"
    assert "copier.py" in _git(toy, "status", "--porcelain")


def test_the_made_up_holder_is_the_commit_plus_the_two_records_and_is_on_no_branch(toy: Path):
    head = _git(toy, "rev-parse", "HEAD")
    seen = {}

    def run(tree: Path, files: list[str]) -> dict[str, str]:
        at = _git(tree, "rev-parse", "HEAD")
        if at != head:
            seen["made"] = at
            seen["parents"] = _git(tree, "rev-list", "--parents", "-1", at).split()[1:]
            seen["changed"] = sorted(_git(tree, "diff", "--name-only", head, at).splitlines())
            seen["branch"] = _git(tree, "rev-parse", "--abbrev-ref", "HEAD")
            seen["author"] = _git(tree, "log", "-1", "--format=%an <%ae>")
            seen["holder"] = rh.release_commit(tree, at) == head
        return {"tests/test_copier.py::t": "passed"}

    pv.predict(toy, run=run)
    assert seen["parents"] == [head] and seen["changed"] == sorted(pv.RECORD_PATHS)
    assert seen["branch"] == "HEAD" and seen["author"] == "{} <{}>".format(*pv.SYNTHETIC_AUTHOR)
    # By the rule of scripts/release_holder.py it is a holder of the commit.
    assert seen["holder"]
    # And it is reachable from nothing once the run ends.
    assert _git(toy, "for-each-ref", "--contains", seen["made"]) == ""
    assert _git(toy, "rev-parse", "HEAD") == head


def test_the_made_up_records_move_the_runs_own_times_and_keep_the_rest(toy: Path):
    old = _records(T0)
    new, moved = pv.synthetic_records(old)
    assert moved == [
        "manifest.json:/hub/checked_utc",
        "rehearsal.json:/commands/check",
        "rehearsal.json:/github/checked_utc",
        "rehearsal.json:/hub/checked_utc",
        "rehearsal.json:/manifest_sha256",
    ]
    m, r = json.loads(new[MANIFEST]), json.loads(new[REHEARSAL])
    assert m["hub"]["checked_utc"] == "2031-01-02T10:00:00Z"
    assert r["hub"]["checked_utc"] == "2031-01-02T10:05:00Z"
    assert r["github"]["checked_utc"] == "2031-01-02T10:06:00Z"
    # A time the run did not write (a release's date) stays, and so does every other value.
    assert r["github"]["releases"] == [{"published_at": PUBLISHED, "tag": "v1"}]
    assert m["commit"] == "a" * 40 and m["files"] == 77
    # The rehearsal still quotes the hash of the manifest beside it.
    now = hashlib.sha256(new[MANIFEST].encode()).hexdigest()
    assert r["manifest_sha256"] == now and r["commands"]["check"].endswith(now)
    # Line for line, nothing else: one line of the manifest, four of the rehearsal.
    for path, lines in ((MANIFEST, 1), (REHEARSAL, 4)):
        a, b = old[path].splitlines(), new[path].splitlines()
        assert len(a) == len(b) and sum(x != y for x, y in zip(a, b, strict=True)) == lines


def test_records_with_no_time_of_the_run_are_refused_and_a_missing_record_is(toy: Path):
    still = {p: t.replace("checked_utc", "checked") for p, t in _records(T0).items()}
    with pytest.raises(pv.PrevalidateError, match="nothing to predict from"):
        pv.synthetic_records(still)
    with pytest.raises(pv.PrevalidateError, match="does not hold"):
        pv.synthetic_records({MANIFEST: _records(T0)[MANIFEST]})


# At the holder ----------------------------------------------------------------------------


def test_sweep_at_a_holder_finds_the_stale_copy(toy: Path):
    work = _git(toy, "rev-parse", "HEAD")
    holder = _holder(toy)
    before = _everything(toy)
    report = pv.sweep(toy)
    assert _everything(toy) == before
    assert report["commit"] == holder and report["release_commit"] == work
    assert report["against"] == work and report["is_a_holder"]
    assert report["verdict"] == "stale" and pv.exit_code(report) == 1
    assert [c["path"] for c in report["carriers"]] == ["fixtures/copy.json"]
    assert report["tests"]["failing"] == [
        {
            "test": "tests/test_copier.py::test_the_file_is_what_the_script_writes",
            "carriers_its_file_reads": ["fixtures/copy.json"],
        }
    ]


def test_sweep_passes_a_holder_over_a_script_that_copies_nothing(toy: Path):
    _write(toy, {"scripts/copier.py": HONEST})
    _regenerate(toy)
    _commit(toy, {})
    _holder(toy)
    report = pv.sweep(toy)
    assert report["verdict"] == "nothing stale found" and pv.exit_code(report) == 0
    assert report["carriers"] == [] and report["tests"]["failing"] == []
    assert report["tests"]["at_the_commit"]["passed"] == 2


def test_a_file_that_keeps_an_earlier_holders_value_is_a_carrier_and_not_a_failure(toy: Path):
    """History is right to hold the old value: only a test that holds it to HEAD fails."""
    first = _git(toy, "rev-parse", "HEAD")
    _write(toy, {"scripts/copier.py": HONEST})
    _regenerate(toy)
    _commit(toy, {f"fixtures/runs/{first}.json": json.dumps({"read": T0[2]}), "NOTES.md": T0[0]})
    _holder(toy)
    report = pv.sweep(toy)
    assert report["verdict"] == "nothing stale found" and pv.exit_code(report) == 0
    by = {c["path"]: c for c in report["carriers"]}
    assert sorted(by) == ["NOTES.md", f"fixtures/runs/{first}.json"]
    assert by[f"fixtures/runs/{first}.json"]["named_for_a_commit"]
    assert not by["NOTES.md"]["named_for_a_commit"]
    assert by["NOTES.md"]["holds"] == ["manifest.json:/hub/checked_utc"]


def test_sweep_fails_on_any_failing_test_of_the_records_and_says_it_reads_no_carrier(toy: Path):
    _write(toy, {"scripts/copier.py": HONEST, "tests/test_broken.py": TEST_BROKEN})
    _regenerate(toy)
    _commit(toy, {})
    _holder(toy)
    report = pv.sweep(toy)
    assert report["verdict"] == "stale"
    assert report["tests"]["failing"] == [
        {"test": "tests/test_broken.py::test_fails_at_any_commit", "carriers_its_file_reads": []}
    ]


def test_sweep_refuses_a_commit_of_work_and_takes_two_commits_named_by_hand(toy: Path):
    work = _git(toy, "rev-parse", "HEAD")
    with pytest.raises(pv.PrevalidateError, match="`predict` is the question"):
        pv.sweep(toy)
    holder = _holder(toy)
    later = _commit(toy, {"NOTES.md": "work after the holder\n"})
    named = pv.sweep(toy, holder, work, tests=False)
    assert named["verdict"].startswith("not judged") and pv.exit_code(named) == 0
    assert [c["path"] for c in named["carriers"]] == ["fixtures/copy.json"]
    assert "tests" not in named
    # At the commit of work after it the records are the holder's: nothing superseded.
    assert pv.sweep(toy, later, holder, tests=False)["superseded"] == []


def test_a_second_holder_of_the_same_commit_is_read_against_the_commit_of_work(toy: Path):
    work = _git(toy, "rev-parse", "HEAD")
    _holder(toy, T1)
    _holder(toy, ("2031-03-01T10:00:00Z", "2031-03-01T10:05:00Z", "2031-03-01T10:06:00Z"))
    report = pv.sweep(toy, tests=False)
    assert report["release_commit"] == work and report["against"] == work
    assert [c["path"] for c in report["carriers"]] == ["fixtures/copy.json"]


# What is looked for -----------------------------------------------------------------------


def test_what_counts_as_superseded():
    old = {
        "a/manifest.json": json.dumps(
            {
                "moved": "2031-01-01T10:00:00Z",
                "stayed": "a-value-that-stays-put",
                "short": "v1.0.0",
                "count": 123456789012345,
                "lines": "two\nlines of text here",
                "part": "0123456789abcdef",
                "list": ["x" * 20, "x" * 20],
            }
        )
    }
    new = {
        "a/manifest.json": json.dumps(
            {
                "moved": "2031-02-01T10:00:00Z",
                "stayed": "a-value-that-stays-put",
                "short": "v2.0.0",
                "count": 2,
                "lines": "",
                "longer": "see 0123456789abcdef there",
            }
        )
    }
    assert pv.superseded(old, new) == {
        "2031-01-01T10:00:00Z": ["manifest.json:/moved"],
        "x" * 20: ["manifest.json:/list/0", "manifest.json:/list/1"],
    }
    with pytest.raises(pv.PrevalidateError, match="not JSON"):
        pv.superseded({"a/manifest.json": "{"}, new)


def test_which_tests_can_read_the_records(toy: Path):
    _write(
        toy,
        {
            "scripts/far.py": "import copier\n",
            "tests/test_far.py": "import far\n\n\ndef test_x():\n    assert far\n",
            # A name that only contains the script's is not the script.
            "tests/test_near.py": "import copiers_other\n",
            "tests/test_direct.py": f'P = "{REHEARSAL}"\n',
            "tests/helper.py": f'P = "{MANIFEST}"\n',
        },
    )
    assert pv.reads(toy) == {
        "tests/test_copier.py": ["tests/test_copier.py", "scripts/copier.py"],
        "tests/test_direct.py": ["tests/test_direct.py"],
        "tests/test_far.py": ["tests/test_far.py", "scripts/far.py", "scripts/copier.py"],
    }
    assert pv.record_tests(toy) == [
        "tests/test_copier.py",
        "tests/test_direct.py",
        "tests/test_far.py",
    ]


# What it leaves ---------------------------------------------------------------------------


def test_a_run_that_breaks_leaves_no_worktree_no_ref_and_the_branch_where_it_was(toy: Path):
    before = _everything(toy)

    def run(tree: Path, files: list[str]) -> dict[str, str]:
        if _git(tree, "rev-parse", "HEAD") != before[0]:
            raise RuntimeError("killed at the made-up holder")
        return {"t": "passed"}

    with pytest.raises(RuntimeError):
        pv.predict(toy, run=run)
    assert _everything(toy) == before and not pv.scratch_dir(toy).exists()
    _holder(toy)
    before = _everything(toy)
    with pytest.raises(RuntimeError):
        pv.sweep(toy, run=lambda tree, files: (_ for _ in ()).throw(RuntimeError("killed")))
    assert _everything(toy) == before


def test_a_pytest_that_gives_no_verdict_is_an_error_and_not_a_pass(toy: Path):
    _commit(toy, {"tests/test_copier.py": "import nothing_there\n" + TEST_COPIER})
    with pytest.raises(pv.PrevalidateError, match="gave no verdicts|exited"):
        pv.predict(toy)
    assert not pv.scratch_dir(toy).exists()


def test_the_script_has_no_command_that_sends_tags_or_moves_a_branch():
    source = (ROOT / "scripts" / "release_holder_prevalidate.py").read_text()
    code = source.split('"""', 2)[2]
    for word in ('"push"', '"tag"', '"branch"', '"update-ref"', '"reset"', '"checkout"', '"fetch"'):
        assert word not in code, word
    assert "import httpx" not in code and "urllib" not in code and "requests" not in code


# A record on file -------------------------------------------------------------------------


def test_check_makes_the_part_git_gives_again_and_refuses_one_that_was_changed(toy: Path, tmp_path):
    report = pv.predict(toy)
    path = tmp_path / "record.json"
    path.write_text(json.dumps(report))
    assert pv.check(path, toy) == []
    for key, bad in (
        ("carriers", []),
        ("superseded", report["superseded"][:-1]),
        ("moved_in_the_made_up_holder", ["manifest.json:/hub/checked_utc"]),
    ):
        path.write_text(json.dumps({**report, key: bad}))
        assert pv.check(path, toy) == [
            f"{path}: `{key}` is not what git gives at {report['commit'][:12]}"
        ]
    path.write_text(json.dumps({**report, "commit": "0" * 40}))
    assert "does not hold the commit" in pv.check(path, toy)[0]
    path.write_text(json.dumps({**report, "schema": "other/1"}))
    assert "schema" in pv.check(path, toy)[0]
    _holder(toy)
    swept = pv.sweep(toy, tests=False)
    path.write_text(json.dumps(swept))
    assert pv.check(path, toy) == []
    path.write_text(json.dumps({**swept, "against": swept["commit"]}))
    assert len(pv.check(path, toy)) == 2


# This checkout ----------------------------------------------------------------------------

RECORDS = sorted((ROOT / "tests" / "fixtures" / "release").glob("prevalidate_*.json"))


def _has(commit: str) -> bool:
    r = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True
    )
    return r.returncode == 0


def test_a_record_on_file_holds_hashes_and_where_and_never_a_value():
    # None is on file on the branch that wrote this (D246 says which runs ended); one
    # written later with --out to tests/fixtures/release/ is held to this and the next.
    for path in RECORDS:
        record = json.loads(path.read_text())
        assert record["schema"] == pv.SCHEMA and record["question"] in ("predict", "sweep")
        assert not pv.RUN_TIME.search(json.dumps(record)), path.name


@pytest.mark.parametrize("path", RECORDS, ids=lambda p: p.name)
def test_the_part_of_a_record_on_file_that_git_gives_is_what_git_gives(path: Path):
    commit = json.loads(path.read_text())["commit"]
    if not _has(commit):
        pytest.skip(f"this clone does not hold {commit[:12]}")
    assert pv.check(path) == []


def test_the_holders_own_tests_are_among_the_tests_that_can_read_the_records():
    files = pv.record_tests(ROOT)
    assert set(rh.RECORD_TESTS) <= set(files)
    # The sweep is a part of the suite and says so; the mutation tests are not in it.
    assert "tests/test_dataset_mutations.py" not in files
    # They are left to the command that makes the holder unless asked for.
    reach = pv.reads(ROOT)
    run, left = pv.chosen(reach, holder_tests=False)
    assert left == sorted(rh.RECORD_TESTS) and not set(run) & set(left)
    assert pv.chosen(reach, holder_tests=True) == (files, [])
    assert len(files) < len(list((ROOT / "tests").glob("test_*.py")))


def test_the_makefile_the_page_and_the_steps_after_a_holder_name_it():
    makefile = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in makefile.splitlines() if ln.startswith(".PHONY:")).split()
    for target, command in (
        ("release-holder-predict", "scripts/release_holder_prevalidate.py predict"),
        ("release-holder-sweep", "scripts/release_holder_prevalidate.py sweep"),
        ("release-holder-prevalidate-check", "scripts/release_holder_prevalidate.py --check"),
    ):
        assert f"\n{target}:" in makefile and command in makefile and target in phony
    # None of them is part of validate: validate does not make worktrees or run itself.
    validate = next(ln for ln in makefile.splitlines() if ln.startswith("validate:"))
    assert "release-holder-predict" not in validate and "release-holder-sweep" not in validate
    page = " ".join((ROOT / "docs" / "RELEASE.md").read_text().split())
    for word in (
        "Before the holder is sent",
        "make release-holder-predict",
        "make release-holder-sweep",
        pv.DECISION,
    ):
        assert word in page, word
    steps = rh.after_steps("h" * 40, "c" * 40, "main")
    text = "\n".join(steps)
    order = ["make release-holder-sweep", "make validate", "git push origin main"]
    at = [text.index(w) for w in order]
    assert at == sorted(at)
    # Validate is asked for once, before the holder is sent, and not after.
    assert text.count("make validate") == 1
