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

The made-up holder is a holder, or nothing is judged (D251). The toy's records have the
shape the two scripts write, so the checks of a real holder can be put to them:
- a test that holds the walk to the manifest passes at a made-up holder of a commit of
  work, of a holder made by hand, and of a record on top of one;
- with the naming taken out the made-up holder is refused and no test is run; with the
  refusal taken out as well the false positive found at fae7dfb comes back;
- a history cut off below the commit, a manifest that names no commit and a made-up
  holder the checks do not pass are refused with exit 2, which is not a pass;
- in this checkout: what `predict` names anew at the two commits of work of the twelfth
  wave is what their real holders hold in those places.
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
sys.path.insert(0, str(ROOT / "tests"))

import evidence_growth_policy as egp  # noqa: E402
import release_holder as rh  # noqa: E402
import release_holder_prevalidate as pv  # noqa: E402
import release_manifest as rm  # noqa: E402
import test_release_holder as th  # noqa: E402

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


def _plain_records(times: tuple[str, str, str], tree: str = "a" * 40) -> dict[str, str]:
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


def _records(
    times: tuple[str, str, str], about: str = "a" * 40, content: str = "0" * 64
) -> dict[str, str]:
    """Records of the shape the two scripts write, about the commit `about`. The archives'
    hashes are of nothing: nothing here builds."""
    archives = {n: f"lacuna-{about[:12]}-{n}.tar.gz" for n in ("artifacts-open", "source")}
    files = {
        a: {"sha256": hashlib.sha256(a.encode()).hexdigest(), "bytes": 1} for a in archives.values()
    }
    files["SHA256SUMS"] = {"sha256": "5" * 64, "bytes": 1}
    listing = {"README.md": th._file(b"card\n"), "rows/a.jsonl": th._file(b"{}\n")}
    manifest = {
        "schema": rm.SCHEMA,
        "commit": about,
        "content_sha256": content,
        "tree": "1" * 40,
        "source_date_epoch": 1,
        "builds_compared": 2,
        "uploaded": False,
        "hub_credentials_present": False,
        "bundle": {"files": files, "components": {n: {"archive": a} for n, a in archives.items()}},
        "dataset": {"listing": listing, "digest": rm.digest(listing), "files": 2},
        "hub": {"checked_utc": times[0], "repo": "someone/toy", "revision": "v1"},
    }
    data = rm.manifest_bytes(manifest)
    rehearsal = th._rehearsal(
        manifest,
        data,
        hub={"checked_utc": times[1], "revision": "v1"},
        github={
            "checked_utc": times[2],
            "repo": "someone/toy",
            "releases": [{"published_at": PUBLISHED, "tag": "v1"}],
            "tags_at_commit": [],
        },
    )
    return {MANIFEST: data.decode(), REHEARSAL: rm.manifest_bytes(rehearsal).decode()}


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
    """A holder of HEAD made by hand: records about HEAD, committed alone."""
    work = rh.release_commit(repo)
    records = _records(times, work, rm.content_digest(repo, work))
    return _commit(repo, records, "the two records, alone")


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
    old = _plain_records(T0)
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
    still = {p: t.replace("checked_utc", "checked") for p, t in _plain_records(T0).items()}
    with pytest.raises(pv.PrevalidateError, match="nothing to predict from"):
        pv.synthetic_records(still)
    with pytest.raises(pv.PrevalidateError, match="does not hold"):
        pv.synthetic_records({MANIFEST: _plain_records(T0)[MANIFEST]})


# The made-up holder is a holder, or nothing is judged (D251) -------------------------------

# What tests/test_release_holder.py holds of this checkout, as a toy can: at a holder the
# manifest names the commit under it, and at a commit of work it names an earlier one.
TEST_WALK = """\
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDS = {"artifacts/release/manifest.json", "artifacts/release/rehearsal.json"}


def _git(*args):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def test_the_commit_the_walk_names_is_the_one_the_manifest_names():
    head = commit = _git("rev-parse", "HEAD")
    while True:
        under = _git("rev-parse", "--verify", "--quiet", f"{commit}^")
        changed = set((_git("diff", "--name-only", f"{commit}^", commit) or "x").splitlines())
        if not under or not changed <= RECORDS:
            break
        commit = under
    named = json.loads((ROOT / "artifacts/release/manifest.json").read_text())["commit"]
    if commit != head:
        assert named == commit
    else:
        assert named != head
"""
WALK = "tests/test_walk.py::test_the_commit_the_walk_names_is_the_one_the_manifest_names"


@pytest.fixture()
def honest(toy: Path) -> Path:
    """The toy with nothing a holder leaves stale, and the test of the walk."""
    _write(toy, {"scripts/copier.py": HONEST, "tests/test_walk.py": TEST_WALK})
    _regenerate(toy)
    _commit(toy, {})
    return toy


def _flipped(report: dict) -> list[str]:
    return [f["test"] for f in report["tests"]["pass_at_the_commit_and_fail_at_the_made_up_holder"]]


def _not_called(tree: Path, files: list[str]) -> dict[str, str]:
    raise AssertionError("a test was run")


def _as_d246(repo: Path, release: str, records: dict[str, str]):
    """The made-up holder as it was first shipped: the times moved, the commit not named."""
    return dict(records), []


def test_at_a_commit_of_work_the_made_up_holder_names_the_commit_and_the_walk_agrees(honest):
    work = _git(honest, "rev-parse", "HEAD")
    before = _everything(honest)
    report = pv.predict(honest)
    assert _everything(honest) == before
    assert report["verdict"] == "nothing stale found" and pv.exit_code(report) == 0
    # The test of the walk ran on both sides and passed on both.
    assert report["tests"]["files"] == ["tests/test_copier.py", "tests/test_walk.py"]
    assert report["tests"]["at_the_commit"] == report["tests"]["at_the_made_up_holder"]
    assert report["tests"]["at_the_commit"]["passed"] == 3
    up = report["made_up_holder"]
    assert up["releases"] == work and up["built"] is False
    assert "manifest.json:/commit" in up["named_anew"]
    assert "rehearsal.json:/commit" in up["named_anew"]
    # The carriers are of what a second run supersedes, and not of the commit's id.
    assert report["carriers"] == []


def test_without_the_naming_the_made_up_holder_is_refused_and_no_test_is_run(honest, monkeypatch):
    monkeypatch.setattr(pv, "named_records", _as_d246)
    before = _everything(honest)
    with pytest.raises(pv.PrevalidateError, match="is not a holder of") as e:
        pv.predict(honest, run=_not_called)
    assert "nothing is predicted" in str(e.value) and "a" * 12 in str(e.value)
    assert _everything(honest) == before and not pv.scratch_dir(honest).exists()


def test_without_the_naming_and_the_refusal_the_false_positive_comes_back(honest, monkeypatch):
    """The finding, on a toy: the control above has something to refuse."""
    monkeypatch.setattr(pv, "named_records", _as_d246)
    report = pv.predict(honest, accepts=lambda tree, release: [])
    assert report["verdict"] == "stale at every holder" and _flipped(report) == [WALK]
    # And it was false: at a holder made by hand the same test passes.
    _holder(honest)
    swept = pv.sweep(honest)
    assert swept["verdict"] == "nothing stale found" and swept["tests"]["failing"] == []


def test_the_copy_is_still_found_beside_a_test_of_the_walk_that_passes(toy: Path):
    """The repair does not buy the pass with blindness: the stale copy flips, alone."""
    _commit(toy, {"tests/test_walk.py": TEST_WALK})
    report = pv.predict(toy)
    assert report["verdict"] == "stale at every holder" and pv.exit_code(report) == 1
    assert _flipped(report) == ["tests/test_copier.py::test_the_file_is_what_the_script_writes"]
    # And the prediction is what a holder made by hand gives.
    _holder(toy)
    swept = pv.sweep(toy)
    assert [f["test"] for f in swept["tests"]["failing"]] == _flipped(report)


def test_at_a_holder_made_by_hand_nothing_is_named_and_the_prediction_is_the_sweeps(honest):
    work = _git(honest, "rev-parse", "HEAD")
    holder = _holder(honest)
    report = pv.predict(honest)
    assert report["commit"] == holder
    assert report["made_up_holder"] == {"releases": work, "named_anew": [], "built": False}
    assert report["verdict"] == "nothing stale found"
    assert report["tests"]["at_the_commit"] == report["tests"]["at_the_made_up_holder"]
    assert pv.sweep(honest)["verdict"] == "nothing stale found"
    # A record of a run on top of the holder is walked over too (D201).
    seen = f"{rm.OBSERVATIONS_DIR}/{work}/1.json"
    _commit(honest, {seen: "{}\n"}, "a record of a run at the holder")
    assert pv.released_by(honest, "HEAD") == work
    assert pv.made_up(honest, _git(honest, "rev-parse", "HEAD"))["release"] == work


def test_at_a_holder_made_by_hand_over_the_copy_the_test_fails_on_both_sides(toy: Path):
    """The holder is stale already, which is the sweep's to say; predict blames no holder."""
    _commit(toy, {"tests/test_walk.py": TEST_WALK})
    _holder(toy)
    report = pv.predict(toy)
    assert report["made_up_holder"]["named_anew"] == []
    assert report["verdict"] == "nothing stale found" and _flipped(report) == []
    assert report["tests"]["failing_at_both"] == [
        "tests/test_copier.py::test_the_file_is_what_the_script_writes"
    ]
    assert pv.sweep(toy)["verdict"] == "stale"


def test_what_is_named_anew_is_what_git_gives_of_the_commit_and_nothing_is_built(honest):
    work = _git(honest, "rev-parse", "HEAD")
    old = pv.records_at(honest, work)
    new, named = pv.named_records(honest, work, old)
    was, m, r = json.loads(old[MANIFEST]), json.loads(new[MANIFEST]), json.loads(new[REHEARSAL])
    tree, epoch = _git(honest, "show", "-s", "--format=%T %ct", work).split()
    assert (m["commit"], m["tree"], m["source_date_epoch"]) == (work, tree, int(epoch))
    assert m["content_sha256"] == rm.content_digest(honest, work)
    assert r["commit"] == work and r["commands"]["commit12"] == work[:12]
    names = {n: f"lacuna-{work[:12]}-{n}.tar.gz" for n in ("artifacts-open", "source")}
    assert {n: c["archive"] for n, c in m["bundle"]["components"].items()} == names
    # Not built: each archive keeps the hash it had under its old name, and the dataset
    # and the times are as they were.
    for n, archive in names.items():
        before = was["bundle"]["files"][was["bundle"]["components"][n]["archive"]]
        assert m["bundle"]["files"][archive] == before
    assert m["dataset"] == was["dataset"] and m["hub"] == was["hub"]
    # The rehearsal quotes the manifest beside it, and both are in the form on file.
    sha = hashlib.sha256(new[MANIFEST].encode()).hexdigest()
    assert r["manifest_sha256"] == sha == r["commands"]["manifest_sha256"]
    assert new[MANIFEST].encode() == rm.manifest_bytes(m)
    assert new[REHEARSAL].encode() == rm.manifest_bytes(r)
    assert named == sorted(named) and "manifest.json:/content_sha256" in named
    assert not any("sha256sum" in n or "/files/" in n or "/dataset/" in n for n in named)
    # Records that are about the commit already are returned as they are.
    assert pv.named_records(honest, work, new) == (new, [])


def test_a_manifest_that_names_no_commit_is_refused(honest):
    work = _git(honest, "rev-parse", "HEAD")
    records = pv.records_at(honest, work)
    for bad in ('"commit": "abc"', '"commit": 7'):
        broken = {**records, MANIFEST: records[MANIFEST].replace(f'"commit": "{"a" * 40}"', bad)}
        with pytest.raises(pv.PrevalidateError, match="names no commit"):
            pv.named_records(honest, work, broken)
    with pytest.raises(pv.PrevalidateError, match="not JSON"):
        pv.named_records(honest, work, {**records, MANIFEST: "{"})


def test_a_made_up_holder_the_checks_do_not_pass_is_refused_before_any_test(honest):
    before = _everything(honest)
    with pytest.raises(pv.PrevalidateError, match="no test is judged") as e:
        pv.predict(honest, run=_not_called, accepts=lambda tree, release: ["one reason", "two"])
    assert "one reason" in str(e.value) and "two" in str(e.value)
    assert _everything(honest) == before and not pv.scratch_dir(honest).exists()
    # The checks are those of a real holder: a rehearsal that would not upload is no holder.
    work = _git(honest, "rev-parse", "HEAD")
    red = _records(T0)
    r = json.loads(red[REHEARSAL])
    r["dry_run"]["would_upload"] = False
    _commit(honest, {**red, REHEARSAL: rm.manifest_bytes(r).decode()})
    assert _git(honest, "rev-parse", "HEAD") != work
    with pytest.raises(pv.PrevalidateError, match="is not a holder of"):
        pv.predict(honest, run=_not_called)


@pytest.fixture()
def cut_off(honest: Path, tmp_path: Path) -> Path:
    """A clone of the toy that holds its last commit and not the one under it."""
    _commit(honest, {"NOTES.md": "one more commit of work\n"})
    clone = tmp_path / "cut-off"
    _git(tmp_path, "clone", "-q", "--depth", "1", honest.as_uri(), str(clone))
    assert _git(clone, "rev-parse", "--is-shallow-repository") == "true"
    return clone


def test_a_history_cut_off_below_the_commit_is_refused_and_nothing_is_run(cut_off: Path):
    before = _everything(cut_off)
    with pytest.raises(pv.PrevalidateError, match="cannot be told") as e:
        pv.predict(cut_off, run=_not_called)
    assert "nothing is predicted" in str(e.value) and "cut off" in str(e.value)
    assert _everything(cut_off) == before and not pv.scratch_dir(cut_off).exists()


def test_the_command_exits_2_at_a_cut_off_history_which_is_not_a_pass(
    cut_off: Path, monkeypatch, capsys
):
    monkeypatch.setattr(pv, "ROOT", cut_off)
    assert pv.main(["predict"]) == 2
    err = capsys.readouterr().err
    assert "release-holder-prevalidate:" in err and "cannot be told" in err


def test_where_the_history_is_whole_the_cut_off_clones_commit_is_predicted(honest: Path):
    """The control of the two above: the same commits, the history kept, a verdict."""
    _commit(honest, {"NOTES.md": "one more commit of work\n"})
    report = pv.predict(honest)
    assert report["verdict"] == "nothing stale found"
    assert report["made_up_holder"]["releases"] == _git(honest, "rev-parse", "HEAD")


def test_the_report_says_what_was_named_and_that_nothing_was_built(honest: Path):
    lines: list[str] = []
    pv.say_report(pv.predict(honest), lines.append)
    text = "\n".join(lines)
    assert f"made-up holder releases {_git(honest, 'rev-parse', 'HEAD')}" in text
    assert "named anew from git" in text and "not built" in text
    _holder(honest)
    lines.clear()
    pv.say_report(pv.predict(honest), lines.append)
    assert "named anew" not in "\n".join(lines) and "not built" not in "\n".join(lines)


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
        record = egp.read_json_representation(path)
        assert record["schema"] == pv.SCHEMA and record["question"] in ("predict", "sweep")
        assert not pv.RUN_TIME.search(json.dumps(record)), path.name


@pytest.mark.parametrize("path", RECORDS, ids=lambda p: p.name)
def test_the_part_of_a_record_on_file_that_git_gives_is_what_git_gives(path: Path):
    commit = egp.read_json_representation(path)["commit"]
    if not _has(commit):
        pytest.skip(f"this clone does not hold {commit[:12]}")
    assert pv.check(path) == []


# The two commits of work of the twelfth wave and the holders that were made of them: the
# first run of `predict` at this repository was at the second (D247, D251).
REAL = (
    ("0ad8941e99b033e48c5bf5f1ab53b1b33e69457a", "8879672"),
    ("fae7dfb5b2b3b732267b9010f6d462d87caa0f0a", "19a12b1"),
)


def _leaves(text: str) -> dict[str, object]:
    return {at: v for at, _key, v in pv._named_leaves(json.loads(text))}


@pytest.mark.parametrize(("work", "holder"), REAL, ids=[w[:7] for w, _ in REAL])
def test_what_is_named_anew_at_a_real_commit_of_work_is_what_its_real_holder_holds(work, holder):
    """Read from git alone: no worktree, no test run, nothing written."""
    if not (_has(work) and _has(holder)):
        pytest.skip(f"this clone does not hold {work[:12]} and its holder")
    try:
        plan = pv.made_up(ROOT, work)
    except pv.PrevalidateError as e:
        pytest.skip(f"this clone is cut off: {e}")
    real = pv.records_at(ROOT, holder)
    assert rh.release_commit(ROOT, holder) == work == plan["release"]
    named = plan["report"]["made_up_holder"]["named_anew"]
    assert {"manifest.json:/commit", "manifest.json:/content_sha256", "manifest.json:/tree"} <= set(
        named
    )
    for path in pv.RECORD_PATHS:
        mine, theirs = _leaves(plan["records"][path]), _leaves(real[path])
        # Each place named anew is a place of the real holder, with the real one's value.
        # (The other places are the hour's: what was built and what the public state was.)
        for where in named:
            file, _, at = where.partition(":")
            if file == Path(path).name:
                assert at in theirs and mine[at] == theirs[at], where
    # What it does not hold is what the hour builds, and it says so.
    m, real_m = json.loads(plan["records"][MANIFEST]), json.loads(real[MANIFEST])
    assert m["bundle"]["files"] != real_m["bundle"]["files"]
    assert plan["report"]["made_up_holder"]["built"] is False


def test_at_the_commit_of_the_finding_the_first_made_up_holder_was_no_holder_and_this_one_is(
    tmp_path, monkeypatch
):
    """fae7dfb, in a clone made here so that this checkout's git directory is not written
    to. No test is run at either commit: the checks are those of release-holder-status."""
    work = REAL[1][0]
    shallow = _git(ROOT, "rev-parse", "--is-shallow-repository") == "true"
    if shallow or not _has(work):
        pytest.skip(f"this clone does not hold the history of {work[:12]}")
    for name in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(name, "t")
    for name in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(name, "t@example.invalid")
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(clone))
    old = pv.records_at(clone, work)
    shifted, _ = pv.synthetic_records(old)
    # As first shipped: the times moved and the manifest still about the commit before.
    _git(clone, "checkout", "-q", "--detach", work)
    pv.commit_synthetic(clone, shifted)
    why = pv.made_up_problems(clone, work)
    assert why and any("is not that commit plus the manifest" in w for w in why)
    # As it is made now.
    _git(clone, "checkout", "-q", "--detach", work)
    plan = pv.made_up(clone, work)
    made = pv.commit_synthetic(clone, plan["records"])
    assert pv.made_up_problems(clone, work) == []
    assert rh.release_commit(clone, made) == work and rh.holders_of(clone, made) == [made]


@pytest.mark.parametrize(("work", "holder"), REAL, ids=[h for _, h in REAL])
def test_at_a_real_holder_nothing_is_named_and_the_made_up_holder_is_a_holder_of_the_same_commit(
    work, holder, tmp_path, monkeypatch
):
    """The negative control at the holders that were sent: their records are about the
    commit they release already, so only the times move, and the made-up holder on top is
    a second holder of that commit by the checks that build nothing. In a clone made
    here; no test is run at either commit."""
    shallow = _git(ROOT, "rev-parse", "--is-shallow-repository") == "true"
    if shallow or not (_has(work) and _has(holder)):
        pytest.skip(f"this clone does not hold the history of {holder}")
    for name in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(name, "t")
    for name in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(name, "t@example.invalid")
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(clone))
    at = _git(clone, "rev-parse", holder)
    plan = pv.made_up(clone, at)
    assert plan["release"] == work
    assert plan["report"]["made_up_holder"] == {"releases": work, "named_anew": [], "built": False}
    # What it holds is the real holder's records with the run's own times moved.
    shifted, _ = pv.synthetic_records(pv.records_at(clone, at))
    assert plan["records"] == shifted
    _git(clone, "checkout", "-q", "--detach", at)
    made = pv.commit_synthetic(clone, plan["records"])
    assert pv.made_up_problems(clone, work) == []
    assert rh.release_commit(clone, made) == work
    assert rh.holders_of(clone, made) == [made, at]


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
