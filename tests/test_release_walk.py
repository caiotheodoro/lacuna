"""The walk of a release's checks names the holder, runs the two lists and nothing else.

`scripts/release_walk.py` clones the repository, reads the holder's own manifest and
rehearsal, and runs the rehearsal's `check_at_the_holder` and
`check_at_the_release_commit` in order (D162). The first tests hold its parts to a toy
repository and a runner made here: no line of a real release is run, and no network is
used. The last hold the committed file, when there is one, to the two records beside it
and to what `docs/RELEASE.md` says of it. A holder that has not been walked has no file,
and the commit after it adds one.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402
import release_walk as rw  # noqa: E402

git_only = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
EPOCH = 1700000000


def _git(repo: Path, *args: str) -> str:
    date = f"{EPOCH} +0000"
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "HOME": str(repo),
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    r = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=True
    )
    return r.stdout.strip()


def _commit(repo: Path, files: dict[str, bytes], message: str = "c") -> str:
    for rel, data in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(data)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _manifest_of(repo: Path, commit: str) -> dict:
    """As much of a manifest as the walk and the rehearsal's commands read."""
    c12 = commit[:12]
    names = ("artifacts-open", "source")
    return {
        "schema": rm.SCHEMA,
        "commit": commit,
        "content_sha256": rm.content_digest(repo, commit),
        "bundle": {
            "components": {n: {"archive": f"lacuna-{c12}-{n}.tar.gz"} for n in names},
            "files": {
                "SHA256SUMS": {"sha256": "5" * 64},
                **{f"lacuna-{c12}-{n}.tar.gz": {"sha256": "a" * 64} for n in names},
            },
        },
        "dataset": {"digest": "d" * 64},
    }


def _records(repo: Path, commit: str, change=lambda cmds: None) -> dict[str, bytes]:
    m_bytes = rm.manifest_bytes(_manifest_of(repo, commit))
    sha = rw._sha256(m_bytes)
    hub = {"main_holds_the_revisions_files": True, "against_build": {"only_on_hub": []}}
    cmds = rr.commands(json.loads(m_bytes), hub, sha)
    change(cmds)
    rehearsal = {
        "schema": rr.SCHEMA,
        "commit": commit,
        "manifest_sha256": sha,
        "hub": hub,
        "commands": cmds,
    }
    return {rm.MANIFEST_PATH: m_bytes, rw.REHEARSAL_PATH: rm.manifest_bytes(rehearsal)}


@pytest.fixture()
def toy(tmp_path: Path) -> tuple[Path, str, str]:
    """A repository, its release commit and the holder of that commit's two records."""
    repo = tmp_path / "toy"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    commit = _commit(repo, {"a.txt": b"a\n", "src/b.py": b"b = 1\n"})
    holder = _commit(repo, _records(repo, commit), "the records of the commit")
    return repo, commit, holder


class Runner:
    """Stands in for bash: remembers each line and answers with a status and some output."""

    def __init__(self, fail: str | None = None):
        self.lines: list[str] = []
        self.fail = fail

    def __call__(self, line: str, cwd: Path, env: dict[str, str]) -> tuple[int, str]:
        self.lines.append(line)
        self.env = env
        if line.endswith("--help"):
            return 0, "usage: --repo-type --dry-run --yes-upload --public --notes-file"
        if self.fail and self.fail in line:
            return 2, f"make: *** [{cwd}/Makefile:1: x] Error 2\n"
        return 0, f"first\n3 passed in 12.34s (0:00:12)\nwrote {cwd}/out\n\n"


# The holder ----------------------------------------------------------------------------


@git_only
def test_a_holder_is_the_named_commit_plus_its_records_and_nothing_else_is_walked(toy):
    repo, commit, holder = toy
    manifest, m_bytes, rehearsal, _ = rw.holder_records(repo, holder)
    assert manifest["commit"] == commit and rehearsal["manifest_sha256"] == rw._sha256(m_bytes)
    # The release commit holds no records of itself.
    with pytest.raises(rw.WalkError, match="does not hold the two records"):
        rw.holder_records(repo, commit)
    # A commit after the holder that changes another file is not a holder.
    later = _commit(repo, {"a.txt": b"changed\n"})
    with pytest.raises(rw.WalkError, match="is not a holder"):
        rw.holder_records(repo, later)


@git_only
def test_a_rehearsal_that_carries_another_line_is_refused_and_not_run(toy):
    repo, commit, _ = toy
    _git(repo, "reset", "-q", "--hard", commit)
    for change in (
        lambda c: c["check_at_the_holder"].append("git push origin HEAD"),
        lambda c: c["check_at_the_release_commit"].__setitem__(1, "make something-else"),
        lambda c: c["dataset"].append("anything"),
    ):
        bad = _commit(repo, _records(repo, commit, change), "records with an edited line")
        with pytest.raises(rw.WalkError, match="nothing is run"):
            rw.holder_records(repo, bad)
        _git(repo, "reset", "-q", "--hard", commit)
    # A rehearsal read against another manifest is refused as well.
    files = _records(repo, commit)
    files[rm.MANIFEST_PATH] = files[rm.MANIFEST_PATH].replace(b"d" * 64, b"e" * 64)
    bad = _commit(repo, files, "a manifest changed after the rehearsal")
    with pytest.raises(rw.WalkError, match="not read against its manifest"):
        rw.holder_records(repo, bad)


# The lines -----------------------------------------------------------------------------


@git_only
def test_the_two_lists_are_run_in_order_with_the_holder_filled_in(toy, tmp_path):
    repo, commit, holder = toy
    cmds = json.loads((repo / rw.REHEARSAL_PATH).read_text())["commands"]
    run = Runner()
    steps = rw.walk_lines(cmds, holder, tmp_path / "clone", {}, run, tmp_path / "logs")
    want = [ln for name in rw.WALKED for ln in cmds[name]]
    assert [s["line"] for name in rw.WALKED for s in steps[name]] == want
    assert run.lines == [ln.replace("<holder>", holder) for ln in want]
    assert run.lines[0] == f"git checkout --detach {holder}"
    assert f"git checkout --detach {commit}" in run.lines
    assert not any("<holder>" in ln for ln in run.lines)
    assert all(s["exit_code"] == 0 for name in rw.WALKED for s in steps[name])
    assert rw.all_passed(steps)
    # The clone's path is not kept; the whole output is, where it was asked for.
    assert {s["last_line"] for name in rw.WALKED for s in steps[name]} == {"wrote <clone>/out"}
    assert len(list((tmp_path / "logs").iterdir())) == len(want)
    # No line that logs in, uploads, tags or releases is among them.
    for name in rw.NOT_WALKED:
        assert not set(cmds[name]) & set(run.lines), name


@git_only
def test_the_walk_stops_at_the_first_line_that_fails(toy, tmp_path):
    repo, _, holder = toy
    cmds = json.loads((repo / rw.REHEARSAL_PATH).read_text())["commands"]
    run = Runner(fail="release-manifest-check")
    steps = rw.walk_lines(cmds, holder, tmp_path / "clone", {}, run)
    codes = [s["exit_code"] for name in rw.WALKED for s in steps[name]]
    assert codes[:3] == [0, 0, 2] and set(codes[3:]) == {None}
    assert run.lines[-1] == "make release-manifest-check" and len(run.lines) == 3
    assert (
        steps["check_at_the_holder"][2]["last_line"] == "make: *** [<clone>/Makefile:1: x] Error 2"
    )
    assert not rw.all_passed(steps)
    assert not rw.all_passed({})


def test_seconds_are_not_kept_in_a_last_line():
    clone = Path("/tmp/x")
    assert rw.last_line("a\n1699 passed, 21 skipped in 512.03s (0:08:32)\n", clone) == (
        "1699 passed, 21 skipped"
    )
    assert rw.last_line("TESTS: PASS (2 passed, in 8 shares, 189 s)\n\n", clone) == (
        "TESTS: PASS (2 passed, in 8 shares)"
    )
    assert rw.last_line("\n \n", clone) is None


def test_no_credential_and_no_pointer_to_this_checkout_reaches_a_line():
    env = {v: "x" for v in rw.WITHHELD} | {"PATH": "/usr/bin", "HOME": "/h"}
    clean, taken = rw.clean_env(env)
    assert clean == {"PATH": "/usr/bin", "HOME": "/h"} and taken == sorted(rw.WITHHELD)
    for v in (*rm.TOKEN_VARS, *rr.GITHUB_TOKEN_VARS, "PYTHONPATH", "PYTEST_ADDOPTS"):
        assert v in rw.WITHHELD, v
    assert rw.clean_env({"PATH": "/usr/bin"}) == ({"PATH": "/usr/bin"}, [])


def test_a_tools_help_is_read_and_a_tool_that_is_absent_is_said_to_be(tmp_path):
    run = Runner()
    forms = rw.read_forms(tmp_path, {}, run, which=lambda t: None if t == "gh" else "/bin/" + t)
    assert all(ln.endswith(" --help") for ln, _ in rw.FORMS)
    assert run.lines == [ln for ln, _ in rw.FORMS if not ln.startswith("gh ")]
    by = {f["read"]: f for f in forms}
    assert by["gh release create --help"] == {
        "read": "gh release create --help",
        "exit_code": None,
        "why_not": "gh is not installed here",
    }
    assert by["uv run --group dataset hf repos tag create --help"]["has"] == {"--repo-type": True}
    # A word the tool does not print is recorded as absent, not passed over.
    forms = rw.read_forms(tmp_path, {}, lambda *a: (0, "usage: --notes-file"), which=lambda t: t)
    assert {f["read"]: f["has"] for f in forms}["gh release create --help"] == {
        "--notes-file": True,
        "--verify-tag": False,
    }


def test_the_script_has_no_code_that_uploads_or_writes_to_a_remote():
    src = (ROOT / "scripts" / "release_walk.py").read_text()
    for word in ("huggingface_hub", "upload_folder", "create_repo", "urllib", '"push"'):
        assert word not in src, word
    # The one place the publisher's upload flag is written is the list of words looked for
    # in its --help.
    assert src.count("--yes-upload") == 1
    assert '("--dry-run", "--yes-upload", "--public")' in src
    # What is run is taken from the two lists and from no other key of the commands.
    assert set(rw.WALKED) | set(rw.NOT_WALKED) == {
        "check_at_the_holder",
        "check_at_the_release_commit",
        "login",
        "dataset",
        "github_release",
    }
    assert not set(rw.WALKED) & set(rw.NOT_WALKED)


# The file ------------------------------------------------------------------------------


@git_only
def test_a_walk_of_a_toy_names_its_holder_and_check_names_what_is_wrong_with_it(toy, tmp_path):
    repo, commit, holder = toy
    run = Runner()
    rec = rw.walk(str(repo), holder, False, run=run, which=lambda t: "/bin/" + t)
    assert rec["schema"] == rw.SCHEMA and rec["uploaded"] is False
    assert rec["commit"] == commit and rec["holder"] == holder and rec["all_passed"] is True
    assert rec["clone_of"] != rr.GITHUB_URL
    assert rec["cloned_with_no_git_configuration_and_no_credential"] is False
    assert rec["manifest_sha256"] == rw._sha256((repo / rm.MANIFEST_PATH).read_bytes())
    assert set(rec["not_run"]) == set(rw.NOT_WALKED)
    assert [f["exit_code"] for f in rec["forms_read"]] == [0] * len(rw.FORMS)
    for v in rw.WITHHELD:
        assert v not in run.env, v

    path = repo / rm.WALK_PATH

    def problems_of(change) -> list[str]:
        w = json.loads(rm.manifest_bytes(rec))
        change(w)
        path.write_bytes(rm.manifest_bytes(w))
        return rw.problems(path, repo / rm.MANIFEST_PATH, repo / rw.REHEARSAL_PATH, repo)

    assert problems_of(lambda w: None) == []
    assert any("uploaded" in y for y in problems_of(lambda w: w.update(uploaded=True)))
    assert any("different commits" in y for y in problems_of(lambda w: w.update(commit="0" * 40)))
    assert any("manifest" in y for y in problems_of(lambda w: w.update(manifest_sha256="0")))
    assert any("rehearsal" in y for y in problems_of(lambda w: w.update(rehearsal_sha256="0")))
    assert any("no holder" in y for y in problems_of(lambda w: w.update(holder="HEAD")))
    assert any("its own manifest" in y for y in problems_of(lambda w: w.update(holder=commit)))
    assert any("not in this clone" in y for y in problems_of(lambda w: w.update(holder="1" * 40)))
    steps = "check_at_the_holder"
    assert any(
        "all_passed" in y for y in problems_of(lambda w: w["steps"][steps][1].update(exit_code=1))
    )
    assert any("not the rehearsal's" in y for y in problems_of(lambda w: w["steps"][steps].pop()))
    assert any(
        "not run as written" in y
        for y in problems_of(lambda w: w["steps"][steps][0].update(ran="git checkout main"))
    )

    def after_a_failure(w):
        w["steps"][steps][0]["exit_code"] = 1
        w["all_passed"] = False

    assert any("after one that failed" in y for y in problems_of(after_a_failure))
    assert any(
        "lines not run" in y
        for y in problems_of(lambda w: w["not_run"]["dataset"].update(lines=[]))
    )
    assert any("schema" in y for y in problems_of(lambda w: w.update(schema="other/1")))
    path.write_text(json.dumps(rec))
    assert any(
        "form" in y
        for y in rw.problems(path, repo / rm.MANIFEST_PATH, repo / rw.REHEARSAL_PATH, repo)
    )
    assert rw.problems(tmp_path / "absent.json")

    # Committed after the holder, alone, it is still the walk of the tip's holder.
    path.write_bytes(rm.manifest_bytes(rec))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "the walk of the holder")
    records = (path, repo / rm.MANIFEST_PATH, repo / rw.REHEARSAL_PATH, repo)
    assert rw.problems(*records) == [] and rm.tip_problems(repo / rm.MANIFEST_PATH, repo) == []
    # A branch moved off the holder (a rebase, a reset) no longer has it behind HEAD.
    _git(repo, "checkout", "-q", "--detach", commit)
    for rel in (rm.MANIFEST_PATH, rw.REHEARSAL_PATH, rm.WALK_PATH):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(
            subprocess.run(
                ["git", "-C", str(repo), "show", f"main:{rel}"], capture_output=True, check=True
            ).stdout
        )
    assert any("not HEAD or an ancestor" in y for y in rw.problems(*records))


@git_only
def test_a_holder_that_is_not_in_the_source_is_not_walked(toy, tmp_path):
    repo, _, _ = toy
    run = Runner()
    with pytest.raises(rw.WalkError, match="push the holder first"):
        rw.walk(str(repo), "2" * 40, False, run=run)
    with pytest.raises(rw.WalkError, match="the clone failed"):
        rw.walk(str(tmp_path / "no-such-repository"), "2" * 40, False, run=run)
    assert run.lines == []


def test_a_new_manifest_removes_the_walk_of_the_holder_before_it(tmp_path, monkeypatch, capsys):
    out = tmp_path / "artifacts" / "release" / "manifest.json"
    walk = tmp_path / rm.WALK_PATH
    walk.parent.mkdir(parents=True)
    walk.write_text("{}\n")
    toy_manifest = {
        "commit": "c" * 40,
        "bundle": {"components": {}},
        "dataset": {"digest": "d", "files": 0, "bytes": 0, "listing": {}},
    }
    monkeypatch.setattr(rm, "ROOT", tmp_path)
    monkeypatch.setattr(rm, "OUT", out)
    monkeypatch.setattr(rm, "plan", lambda ref="HEAD": dict(toy_manifest))
    monkeypatch.setattr(rm, "content_digest", lambda repo=None, ref="HEAD": "same")
    # Written elsewhere, the manifest of another commit leaves the walk alone.
    assert rm.main(["--out", str(tmp_path / "elsewhere.json")]) == 0 and walk.is_file()
    assert rm.main(["--out", str(out)]) == 0
    assert not walk.exists() and "removed" in capsys.readouterr().out


# The committed file --------------------------------------------------------------------

walked = pytest.mark.skipif(
    not rw.OUT.is_file(),
    reason="no walk is committed: the holder of the manifest has not been walked, or this "
    "is the holder itself, which the walk is committed after",
)


@walked
def test_the_committed_walk_is_of_the_holder_of_the_two_records_beside_it():
    assert rw.problems() == []
    w = json.loads(rw.OUT.read_text())
    assert w["commit"] == json.loads(rm.OUT.read_text())["commit"] != w["holder"]
    assert w["uploaded"] is False and w["credentials_present"]["hub"] is False


@walked
def test_what_docs_release_md_says_of_the_walk_is_what_the_file_holds():
    """Every line of the two lists returned 0 in a clone of GitHub; no other line was run."""
    w = json.loads(rw.OUT.read_text())
    assert w["all_passed"] is True and w["clone_of"] == rr.GITHUB_URL
    assert w["cloned_with_no_git_configuration_and_no_credential"] is True
    for name in rw.WALKED:
        assert w["steps"][name] and all(s["exit_code"] == 0 for s in w["steps"][name])
    assert set(w["not_run"]) == set(rw.NOT_WALKED)
    for v in (*rm.TOKEN_VARS, *rr.GITHUB_TOKEN_VARS):
        assert v in rw.WITHHELD
    # The words the unrun `hf` and publisher lines use are words those tools have.
    by = {f["read"]: f for f in w["forms_read"]}
    for line in (
        "uv run --group dataset hf repos tag create --help",
        "uv run --group dataset python scripts/publish_dataset.py --help",
    ):
        assert by[line]["exit_code"] == 0 and all(by[line]["has"].values()), line


def test_the_page_names_the_walk_and_its_place_after_the_holder():
    page = (ROOT / "docs" / "RELEASE.md").read_text()
    for word in ("make release-walk", rm.WALK_PATH, "make release-walk-check", "D162"):
        assert word in page, word
