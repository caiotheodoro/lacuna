"""The holder of a release commit is made by one command, and only when every step holds.

`scripts/release_holder.py` (D169) is the steps of D148's rule with the checks between
them: which commit is released, what is refused before anything is built, what is refused
before anything is committed, the commit of the two records and of nothing else, and the
commit taken back if it does not pass. These tests run every step on a toy repository with
the two builders replaced by functions that write small records of the right shape; the
real builders are held by tests/test_release_manifest.py and tests/test_release_rehearsal.py.
Nothing here builds a bundle or a dataset, and nothing reads the network.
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

import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

GREEN = """RELEASE CHECK: PASS
TESTS: PASS (12 passed, 0 skipped, all 12 collected, in 8 shares, 189 s)
VALIDATION
  [PASS] files            2 files

========================================================================
o/r  (dataset, private)  2 files, 1.0KB
card built from lacuna commit abc1234; HEAD is abc1234
========================================================================
     5.0B  README.md
    1.0KB  rows/a.jsonl

pre-upload re-scan: [PASS] nothing found
upload gate: card matches a clean HEAD

Dry run. Nothing uploaded, no repo created on the Hub. Target: o/r.
"""


def _git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    r = subprocess.run(
        ["git", "-C", str(repo), *args], env=env, capture_output=True, text=True, check=True
    )
    return r.stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str = "c") -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _file(data: bytes) -> dict:
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "git_blob": rm.git_blob(data),
    }


def _manifest(repo: Path, commit: str, over: dict | None = None) -> dict:
    """A manifest of the shape scripts/release_manifest.py writes, for a commit of a toy."""
    listing = {"README.md": _file(b"card\n"), "rows/a.jsonl": _file(b"{}\n")}
    archives = {n: f"lacuna-{commit[:12]}-{n}.tar.gz" for n in ("artifacts-open", "source")}
    files = {
        a: {"sha256": hashlib.sha256(a.encode()).hexdigest(), "bytes": 1} for a in archives.values()
    }
    files["SHA256SUMS"] = {"sha256": "5" * 64, "bytes": 1}
    return {
        "schema": rm.SCHEMA,
        "commit": commit,
        "content_sha256": rm.content_digest(repo, commit),
        "builds_compared": 2,
        "uploaded": False,
        "hub_credentials_present": False,
        "bundle": {
            "files": files,
            "components": {n: {"archive": a} for n, a in archives.items()},
        },
        "dataset": {"listing": listing, "digest": rm.digest(listing), "files": 2},
        "hub": {"revision": "v1", "changed": ["README.md"]},
    } | (over or {})


def _rehearsal(manifest: dict, manifest_bytes: bytes, stdout: str = GREEN, **over) -> dict:
    """A rehearsal of the shape scripts/release_rehearsal.py writes, against that manifest."""
    d = {
        "exit_code": 0,
        **rr.parse_dry_run(stdout),
        "built_digest": manifest["dataset"]["digest"],
    }
    d["why_not"] = rr.dry_run_verdict(d, manifest["dataset"])
    d["would_upload"] = not d["why_not"]
    sha = hashlib.sha256(manifest_bytes).hexdigest()
    hub = {"revision": "v1"}
    return {
        "schema": rr.SCHEMA,
        "commit": manifest["commit"],
        "manifest_sha256": sha,
        "uploaded": False,
        "dry_run": d,
        "hub": hub,
        "github": {"tags_at_commit": []},
        "commands": rr.commands(manifest, hub, sha),
        **over,
    }


class Builders:
    """Stand-ins for the two scripts: they write records as the scripts do, and count."""

    def __init__(self, stdout: str = GREEN, manifest_over=None, rehearsal_over=None, during=None):
        self.stdout, self.calls, self.during = stdout, [], during
        self.manifest_over, self.rehearsal_over = manifest_over or {}, rehearsal_over or {}

    def manifest(self, repo: Path, commit: str) -> int:
        self.calls.append(("manifest", commit))
        path = repo / rh.MANIFEST_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(rm.manifest_bytes(_manifest(repo, commit, self.manifest_over)))
        return 0

    def rehearsal(self, repo: Path, keep_dry_run: bool) -> int:
        self.calls.append(("rehearsal", keep_dry_run))
        mpath = repo / rh.MANIFEST_PATH
        rec = _rehearsal(
            json.loads(mpath.read_text()), mpath.read_bytes(), self.stdout, **self.rehearsal_over
        )
        (repo / rh.REHEARSAL_PATH).write_bytes(rm.manifest_bytes(rec))
        if self.during:
            self.during(repo)
        return 0


def _make(repo: Path, b: Builders | None = None, tests=lambda repo: [], **kw) -> tuple[int, str]:
    b = b or Builders()
    said: list[str] = []
    code = rh.make(
        repo, manifest=b.manifest, rehearsal=b.rehearsal, tests=tests, say=said.append, **kw
    )
    return code, "\n".join(said)


@pytest.fixture()
def toy(tmp_path: Path, monkeypatch) -> Path:
    # No credential of the machine the tests run on is one of the toy's.
    for v in rm.TOKEN_VARS:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("HF_HOME", str(tmp_path / "no-hf-home"))
    monkeypatch.setenv("GIT_AUTHOR_NAME", "t")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    repo = tmp_path / "toy"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, {"a.txt": "a\n", "src/b.py": "b = 1\n", ".gitignore": "/release/\n"})
    return repo


def _hold(repo: Path, commit: str | None = None) -> str:
    """Commit the records of a commit by hand, as a holder."""
    commit = commit or _git(repo, "rev-parse", "HEAD")
    b = Builders()
    b.manifest(repo, commit)
    b.rehearsal(repo, False)
    return _commit(repo, {}, "records")


# Which commit is released --------------------------------------------------------------


def test_a_ref_releases_itself_or_the_commit_under_its_commits_of_records(toy: Path):
    root = _git(toy, "rev-parse", "HEAD")
    assert rh.release_commit(toy) == root and rh.holders_of(toy) == []
    work = _commit(toy, {"a.txt": "A\n"})
    assert rh.release_commit(toy) == work  # not walked: it changes a file that is no record
    holder = _hold(toy)
    assert rh.records_only(toy, holder) and not rh.records_only(toy, work)
    assert rh.release_commit(toy) == work and rh.holders_of(toy) == [holder]
    # The records made again: a second commit of records, about the same commit.
    (toy / rh.REHEARSAL_PATH).write_text("{}\n")
    second = _commit(toy, {}, "records again")
    assert rh.release_commit(toy) == work and rh.holders_of(toy) == [second, holder]
    assert rh.release_commit(toy, holder) == work and rh.release_commit(toy, work) == work
    # A commit that adds a record and another file is no holder.
    mixed = _commit(toy, {rh.MANIFEST_PATH: "{}\n", "a.txt": "AA\n"})
    assert rh.release_commit(toy) == mixed


def test_a_merge_is_never_walked_over_though_its_files_are_its_first_parents(toy: Path):
    base = _git(toy, "rev-parse", "HEAD")
    _git(toy, "checkout", "-q", "-b", "side")
    _commit(toy, {rh.MANIFEST_PATH: "{}\n"}, "records on a side branch")
    _git(toy, "checkout", "-q", "main")
    _commit(toy, {rh.REHEARSAL_PATH: "{}\n"}, "records on main")
    _git(toy, "merge", "-q", "--no-ff", "-m", "merge", "side")
    merge = _git(toy, "rev-parse", "HEAD")
    assert rm.content_digest(toy, merge) == rm.content_digest(toy, base)
    assert rh.release_commit(toy) == merge and rh.holders_of(toy) == []


def test_a_clone_cut_off_under_a_holder_says_it_cannot_tell(toy: Path, tmp_path: Path):
    _commit(toy, {"a.txt": "A\n"})
    _hold(toy)
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth", "1", f"file://{toy}", str(shallow))
    with pytest.raises(rh.HolderError, match="cut off"):
        rh.release_commit(shallow)
    assert any("cut off" in w for w in rh.preflight_problems(shallow))


# What is refused before anything is built ----------------------------------------------


def test_a_clean_branch_passes_and_each_thing_in_the_way_is_named(toy: Path, tmp_path: Path):
    assert rh.preflight_problems(toy) == []
    # The records may differ from HEAD's, and an ignored file is no change.
    (toy / rh.MANIFEST_PATH).parent.mkdir(parents=True)
    (toy / rh.MANIFEST_PATH).write_text("left by a run that stopped\n")
    (toy / "release").mkdir()
    (toy / "release" / "x.tar.gz").write_text("built\n")
    assert rh.preflight_problems(toy) == []
    assert rh.records_differ_from_head(toy) == [rh.MANIFEST_PATH]

    (toy / "a.txt").write_text("edited\n")
    (toy / "new.txt").write_text("untracked\n")
    (toy / "staged.txt").write_text("staged\n")
    _git(toy, "add", "staged.txt")
    (why,) = rh.preflight_problems(toy)
    assert "3 change(s)" in why and all(n in why for n in ("a.txt", "new.txt", "staged.txt"))
    _git(toy, "reset", "-q", "--hard")
    (toy / "new.txt").unlink()

    env = {"HF_TOKEN": "x", "HF_HOME": str(tmp_path / "none")}
    assert any("credential" in w for w in rh.preflight_problems(toy, env=env))
    home = tmp_path / "hf"
    home.mkdir()
    (home / "token").write_text("x")
    assert any("credential" in w for w in rh.preflight_problems(toy, env={"HF_HOME": str(home)}))

    head = _git(toy, "rev-parse", "HEAD")
    _git(toy, "checkout", "-q", "--detach", head)
    assert any("detached" in w for w in rh.preflight_problems(toy))
    _git(toy, "checkout", "-q", "main")


def test_an_unfinished_merge_and_a_tag_at_a_holder_are_refused(toy: Path):
    _git(toy, "checkout", "-q", "-b", "side")
    _commit(toy, {"a.txt": "side\n"})
    _git(toy, "checkout", "-q", "main")
    _commit(toy, {"a.txt": "main\n"})
    r = subprocess.run(["git", "-C", str(toy), "merge", "side"], capture_output=True)
    assert r.returncode != 0
    why = rh.preflight_problems(toy)
    assert any("a merge is in progress" in w for w in why)
    _git(toy, "merge", "--abort")
    assert rh.preflight_problems(toy) == []

    work = _git(toy, "rev-parse", "HEAD")
    holder = _hold(toy)
    _git(toy, "tag", "at-the-release-commit", work)
    assert rh.preflight_problems(toy) == []
    _git(toy, "tag", "at-the-holder", holder)
    (why,) = rh.preflight_problems(toy)
    assert "at-the-holder" in why and "at-the-release-commit" not in why


# The whole of it ------------------------------------------------------------------------


def test_make_commits_the_two_records_of_head_alone_and_the_commit_passes(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    b = Builders()
    ran = []
    code, said = _make(toy, b, tests=lambda repo: ran.append(repo) or [])
    assert code == 0, said
    assert b.calls == [("manifest", work), ("rehearsal", False)] and ran == [toy]
    holder = _git(toy, "rev-parse", "HEAD")
    assert _git(toy, "rev-parse", "HEAD^") == work
    assert sorted(_git(toy, "diff", "--name-only", work, holder).splitlines()) == sorted(
        rh.RECORD_PATHS
    )
    assert _git(toy, "log", "-1", "--format=%s") == rh.commit_message(work)
    assert work[:7] in rh.commit_message(work) and "D148" in rh.commit_message(work)
    assert _git(toy, "status", "--porcelain") == ""
    assert _git(toy, "symbolic-ref", "--short", "HEAD") == "main"
    assert rh.holder_problems(toy, work, work) == []
    assert rm.all_tip_problems(toy / rh.MANIFEST_PATH, toy) == []
    assert json.loads((toy / rh.MANIFEST_PATH).read_text())["commit"] == work
    assert holder in said and work in said and "nothing was uploaded, pushed or tagged" in said
    assert not (Path(_git(toy, "rev-parse", "--absolute-git-dir")) / rh.LOCK_NAME).exists()
    out: list[str] = []
    assert rh.status(toy, out.append) == 0 and "is a holder of it" in "\n".join(out)


def test_at_a_holder_nothing_is_built_and_again_names_the_same_commit_never_the_holder(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    assert _make(toy)[0] == 0
    holder = _git(toy, "rev-parse", "HEAD")
    b = Builders()
    code, said = _make(toy, b)
    assert code == 0 and b.calls == [] and "nothing to do" in said
    assert _git(toy, "rev-parse", "HEAD") == holder
    # Made again with the same answer: no empty commit.
    code, said = _make(toy, b, again=True)
    assert code == 0 and b.calls[0] == ("manifest", work) and "nothing to commit" in said
    assert _git(toy, "rev-parse", "HEAD") == holder
    # Made again when the public state has moved: a second commit of records about `work`.
    b = Builders(manifest_over={"hub": {"revision": "v1", "checked_utc": "later"}})
    code, said = _make(toy, b, again=True)
    assert code == 0, said
    second = _git(toy, "rev-parse", "HEAD")
    assert second != holder and _git(toy, "rev-parse", "HEAD^") == holder
    assert b.calls[0] == ("manifest", work)
    assert json.loads((toy / rh.MANIFEST_PATH).read_text())["commit"] == work
    assert rh.release_commit(toy) == work and rh.holders_of(toy) == [second, holder]
    assert rh.holder_problems(toy, work, holder) == []


def test_a_holder_whose_records_do_not_check_is_made_again_without_being_asked(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    Builders().manifest(toy, work)  # the manifest alone: no rehearsal beside it
    stale = _commit(toy, {}, "the manifest, no rehearsal")
    out: list[str] = []
    assert rh.status(toy, out.append) == 1 and "not a holder that checks" in "\n".join(out)
    b = Builders(manifest_over={"hub": {"revision": "v1", "checked_utc": "later"}})
    code, said = _make(toy, b)
    assert code == 0, said
    assert b.calls[0] == ("manifest", work) and _git(toy, "rev-parse", "HEAD^") == stale
    assert rh.holder_problems(toy, work, stale) == []


def test_nothing_is_built_where_the_working_copy_is_not_a_commit(toy: Path):
    head = _git(toy, "rev-parse", "HEAD")
    (toy / "a.txt").write_text("edited\n")
    b = Builders()
    code, said = _make(toy, b)
    assert code == 1 and b.calls == [] and "nothing was built or written" in said
    assert _git(toy, "rev-parse", "HEAD") == head
    assert not (toy / rh.MANIFEST_PATH).exists()


def test_a_commit_made_while_the_records_were_built_stops_the_commit(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})

    def someone_commits(repo: Path) -> None:
        (repo / "late.txt").write_text("late\n")
        _git(repo, "add", "late.txt")
        _git(repo, "commit", "-q", "-m", "work that arrived meanwhile", "--", "late.txt")

    code, said = _make(toy, Builders(during=someone_commits))
    assert code == 1 and "no longer the tip" in said
    late = _git(toy, "rev-parse", "HEAD")
    assert _git(toy, "rev-parse", "HEAD^") == work
    assert _git(toy, "diff", "--name-only", work, late) == "late.txt"
    # The records are on disk for the commit that was the tip, and are in no commit.
    assert json.loads((toy / rh.MANIFEST_PATH).read_text())["commit"] == work
    assert _git(toy, "ls-files", "--", *rh.RECORD_PATHS) == ""


def test_a_file_staged_while_the_records_were_built_stops_the_commit(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})

    def someone_stages(repo: Path) -> None:
        (repo / "staged.txt").write_text("staged\n")
        _git(repo, "add", "staged.txt")

    code, said = _make(toy, Builders(during=someone_stages))
    assert code == 1 and "changed meanwhile" in said and "staged.txt" in said
    assert _git(toy, "rev-parse", "HEAD") == work


REFUSED = {
    "the dry run would not upload": (
        {"stdout": GREEN.replace("TESTS: PASS", "TESTS: FAIL")},
        "would not upload",
    ),
    "the hub's listing failed": (
        {"manifest_over": {"hub": {"error": "OSError: no route"}}},
        "did not answer",
    ),
    "a credential was present": (
        {"manifest_over": {"hub_credentials_present": True}},
        "credential",
    ),
    "the manifest says uploaded": ({"manifest_over": {"uploaded": True}}, "uploaded"),
    "the manifest names another commit": (
        {"manifest_over": {"commit": "0" * 40}},
        "names 000000000000",
    ),
    "the content hash is not head's": (
        {"manifest_over": {"content_sha256": "0" * 64}},
        "is not that commit",
    ),
    "github did not answer": (
        {"rehearsal_over": {"github": {"error": "OSError: no route"}}},
        "did not answer",
    ),
    "the rehearsal is of another manifest": (
        {"rehearsal_over": {"manifest_sha256": "0" * 64}},
        "read against",
    ),
    "the rehearsal says uploaded": ({"rehearsal_over": {"uploaded": True}}, "uploaded"),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_records_that_do_not_check_stay_on_disk_and_out_of_the_history(toy: Path, case: str):
    how, word = REFUSED[case]
    work = _commit(toy, {"a.txt": "A\n"})
    code, said = _make(toy, Builders(**how))
    assert code == 1 and word in said, said
    assert "are not committed" in said and "git checkout HEAD --" in said
    assert _git(toy, "rev-parse", "HEAD") == work
    assert (toy / rh.MANIFEST_PATH).is_file() and (toy / rh.REHEARSAL_PATH).is_file()


def test_a_rehearsal_with_no_dry_run_or_no_public_state_is_not_committed(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    b = Builders()
    b.manifest(toy, work)
    b.rehearsal(toy, False)
    path = toy / rh.REHEARSAL_PATH
    whole = json.loads(path.read_text())
    assert rh.record_problems(toy, work) == []
    for part, word in (("dry_run", "no dry run"), ("hub", "`hub`"), ("github", "`github`")):
        rec = {k: v for k, v in whole.items() if k != part}
        if part == "hub":
            m = toy / rh.MANIFEST_PATH
            sha = hashlib.sha256(m.read_bytes()).hexdigest()
            rec["commands"] = rr.commands(json.loads(m.read_text()), None, sha)
        path.write_bytes(rm.manifest_bytes(rec))
        assert any(word in w for w in rh.record_problems(toy, work)), part


def test_a_commit_that_fails_the_records_tests_is_taken_back(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    seen = []

    def failing(repo: Path) -> list[str]:
        seen.append(_git(repo, "rev-parse", "HEAD"))
        return ["tests/test_release_manifest.py exited 1:", "1 failed"]

    code, said = _make(toy, tests=failing)
    assert code == 1 and "1 failed" in said and "taken back" in said
    assert seen and seen[0] != work  # the tests ran at the commit that was made
    assert _git(toy, "rev-parse", "HEAD") == work
    assert _git(toy, "symbolic-ref", "--short", "HEAD") == "main"
    assert _git(toy, "diff", "--cached", "--name-only") == ""
    assert json.loads((toy / rh.MANIFEST_PATH).read_text())["commit"] == work
    # And the next run, with tests that pass, makes the holder.
    code, said = _make(toy)
    assert code == 0, said
    assert _git(toy, "rev-parse", "HEAD^") == work


def test_a_commit_is_not_taken_back_once_head_has_moved_on(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    made = _hold(toy)
    on_top = _commit(toy, {"a.txt": "AA\n"})
    assert rh.take_back(toy, made, work) is False
    assert _git(toy, "rev-parse", "HEAD") == on_top


def test_no_commit_leaves_checked_records_on_disk(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    code, said = _make(toy, commit=False)
    assert code == 0 and "not committed" in said
    assert _git(toy, "rev-parse", "HEAD") == work
    assert rh.record_problems(toy, work) == []
    assert rh.records_differ_from_head(toy) == list(rh.RECORD_PATHS)
    # status says HEAD has no holder; the records on disk are no commit.
    out: list[str] = []
    assert rh.status(toy, out.append) == 1 and "no holder" in "\n".join(out)


def test_keep_dry_run_takes_only_a_rehearsal_of_the_same_commit(toy: Path):
    old = _commit(toy, {"a.txt": "A\n"})
    assert _make(toy, commit=False)[0] == 0  # a rehearsal of `old` on disk
    b = Builders()
    code, _ = _make(toy, b, keep_dry_run=True)
    assert code == 0 and b.calls == [("manifest", old), ("rehearsal", True)]
    _git(toy, "reset", "-q", "--hard", old)
    _commit(toy, {"a.txt": "AA\n"})
    b = Builders()
    code, said = _make(toy, b, keep_dry_run=True)
    assert code == 1 and b.calls == [] and "--keep-dry-run needs a rehearsal" in said


def test_a_builder_that_fails_commits_nothing(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    b = Builders()
    said: list[str] = []
    code = rh.make(toy, manifest=lambda repo, commit: 1, rehearsal=b.rehearsal, say=said.append)
    assert code == 1 and b.calls == [] and "the manifest was not written" in "\n".join(said)
    code = rh.make(toy, manifest=b.manifest, rehearsal=lambda repo, keep: 1, say=said.append)
    assert code == 1 and "the rehearsal was not written" in "\n".join(said)
    assert _git(toy, "rev-parse", "HEAD") == work


# The lock ------------------------------------------------------------------------------


def test_two_runs_in_one_clone_are_refused_and_a_dead_runs_lock_is_taken_over(toy: Path):
    work = _commit(toy, {"a.txt": "A\n"})
    lock = Path(_git(toy, "rev-parse", "--absolute-git-dir")) / rh.LOCK_NAME
    lock.write_text(json.dumps({"pid": os.getpid(), "started_utc": "then"}))
    b = Builders()
    with pytest.raises(rh.HolderError, match="another run"):
        _make(toy, b)
    assert b.calls == [] and lock.exists() and _git(toy, "rev-parse", "HEAD") == work

    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    lock.write_text(json.dumps({"pid": gone.pid, "started_utc": "then"}))
    code, said = _make(toy, b)
    assert code == 0 and "took over the lock" in said and not lock.exists()

    lock.write_text("not a lock\n")
    with pytest.raises(rh.HolderError, match="cannot be read"):
        _make(toy, again=True)
    lock.unlink()


def test_the_lock_is_let_go_when_a_step_raises(toy: Path):
    _commit(toy, {"a.txt": "A\n"})
    lock = Path(_git(toy, "rev-parse", "--absolute-git-dir")) / rh.LOCK_NAME

    def breaks(repo: Path, commit: str) -> int:
        assert lock.exists()
        raise rm.ManifestError("two builds differ")

    with pytest.raises(rm.ManifestError):
        rh.make(toy, manifest=breaks, say=lambda s: None)
    assert not lock.exists()


# The script and the tree ---------------------------------------------------------------


def test_the_script_has_no_code_that_uploads_pushes_or_tags():
    src = (ROOT / "scripts" / "release_holder.py").read_text()
    for word in ("huggingface_hub", "upload_folder", "create_repo", "urllib", "--yes-upload"):
        assert word not in src, word
    # No git word that sends, fetches, names a release or discards work.
    for word in ('"push"', '"tag"', '"fetch"', '"pull"', '"remote"', '"--force"', '"--hard"'):
        assert word not in src, word
    assert '"--no-verify"' not in src and '"--amend"' not in src


def test_the_real_builders_refuse_any_repository_but_their_own(toy: Path):
    with pytest.raises(rh.HolderError):
        rh.write_manifest(toy, "HEAD")
    with pytest.raises(rh.HolderError):
        rh.write_rehearsal(toy, False)


def test_the_records_are_the_two_no_archive_carries_and_the_tests_are_theirs():
    assert rh.RECORD_PATHS == rm.RECORD_PATHS
    assert (ROOT / rh.MANIFEST_PATH) == rm.OUT and (ROOT / rh.REHEARSAL_PATH) == rr.OUT
    for t in rh.RECORD_TESTS:
        assert (ROOT / t).is_file()


def test_the_makefile_and_the_page_name_the_command():
    makefile = (ROOT / "Makefile").read_text()
    assert "\nrelease-holder:" in makefile and "scripts/release_holder.py make" in makefile
    assert "\nrelease-holder-status:" in makefile
    phony = next(ln for ln in makefile.splitlines() if ln.startswith(".PHONY:")).split()
    assert "release-holder" in phony and "release-holder-status" in phony
    page = (ROOT / "docs" / "RELEASE.md").read_text()
    for word in ("make release-holder", "release-commit", "--keep-dry-run", "D169"):
        assert word in page, word


def test_in_this_checkout_the_commit_the_script_names_is_the_one_the_manifest_names():
    """Where the committed manifest is the tip's, the walk and the manifest agree."""
    r = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD^{commit}"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        pytest.skip("this copy is not a git checkout")
    head = r.stdout.strip()
    try:
        named = rh.release_commit(ROOT)
    except rh.HolderError:
        pytest.skip("this clone is cut off before the release commit")
    if rm.all_tip_problems(rm.OUT) == []:
        assert named == json.loads(rm.OUT.read_text())["commit"] != head
        assert rh.holders_of(ROOT)[0] == head
        if not rh.records_differ_from_head(ROOT):
            assert rh.holder_problems(ROOT, named) == []
    else:
        # A commit of ordinary work: it releases itself, and no holder is on it.
        assert named == head and rh.holders_of(ROOT) == []
