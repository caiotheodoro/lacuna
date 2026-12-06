"""The release manifest records hashes of what a commit builds, and uploads nothing.

`scripts/release_manifest.py` builds the release bundle and the dataset of one commit twice
each and writes their hashes, with a comparison against the dataset's published revision.
The first tests hold its parts to small inputs made here and run in `make validate`. So do
the holder/manifest reconciliation tests. At a holder they keep the strict rule that HEAD
is the commit the manifest names plus its records and no other change. At ordinary work
they instead require the machine-readable reconciliation state to name the inherited
manifest soundly, to keep the strict mismatch visible, and to block release until a
holder is made; a malformed or unanchored inherited manifest still fails. The last
rebuilds the commit the committed manifest names (about two minutes, and it needs that
commit in the clone's history), so it runs only under `make release-manifest-check`,
which sets `LACUNA_RELEASE_CHECK=1`.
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
REHEARSAL_PATH = "artifacts/release/rehearsal.json"
sys.path.insert(0, str(ROOT / "scripts"))

import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

rebuilding = pytest.mark.skipif(
    os.environ.get("LACUNA_RELEASE_CHECK") != "1" or shutil.which("git") is None,
    reason="rebuilds a commit: run `make release-manifest-check`",
)


def _file(data: bytes) -> dict:
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "git_blob": rm.git_blob(data),
    }


def _hub(data: bytes, lfs: bool = False) -> dict:
    f = _file(data)
    return {
        "git_blob": "0" * 40 if lfs else f["git_blob"],
        "bytes": f["bytes"],
        "lfs_sha256": f["sha256"] if lfs else None,
    }


@pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
def test_the_blob_id_is_gits(tmp_path):
    for data in (b"", b"one\n", bytes(range(256)) * 3):
        (tmp_path / "f").write_bytes(data)
        r = subprocess.run(
            ["git", "hash-object", str(tmp_path / "f")], capture_output=True, text=True, check=True
        )
        assert rm.git_blob(data) == r.stdout.strip()


def test_a_folder_is_listed_by_path_and_its_digest_moves_with_any_byte_or_name(tmp_path):
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "x.json").write_bytes(b"{}\n")
    (tmp_path / "a.txt").write_bytes(b"a\n")
    files = rm.folder_files(tmp_path)
    assert list(files) == ["a.txt", "b/x.json"]
    assert files["a.txt"] == _file(b"a\n")
    first = rm.digest(files)
    assert first == rm.digest(rm.folder_files(tmp_path))
    (tmp_path / "a.txt").write_bytes(b"A\n")
    assert rm.digest(rm.folder_files(tmp_path)) != first
    (tmp_path / "a.txt").write_bytes(b"a\n")
    (tmp_path / "a.txt").rename(tmp_path / "c.txt")
    assert rm.digest(rm.folder_files(tmp_path)) != first


def test_the_comparison_reads_the_lfs_hash_where_there_is_one_and_the_blob_id_where_not():
    local = {
        "same.md": _file(b"same\n"),
        "same.jsonl": _file(b"rows\n"),
        "card.md": _file(b"new card\n"),
        "big.jsonl": _file(b"new rows\n"),
        "new.json": _file(b"{}\n"),
    }
    hub = {
        "same.md": _hub(b"same\n"),
        "same.jsonl": _hub(b"rows\n", lfs=True),
        "card.md": _hub(b"old card\n"),
        "big.jsonl": _hub(b"old rows\n", lfs=True),
        "gone.json": _hub(b"{}\n"),
        ".gitattributes": _hub(b"*.jsonl filter=lfs\n"),
    }
    assert rm.compare(local, hub, ignore=(".gitattributes",)) == {
        "identical": ["same.jsonl", "same.md"],
        "changed": ["big.jsonl", "card.md"],
        "only_in_build": ["new.json"],
        "only_on_hub": ["gone.json"],
    }
    # Not ignored unless asked: a file on the Hub that the build lacks is reported.
    assert ".gitattributes" in rm.compare(local, hub)["only_on_hub"]


def test_the_listing_is_read_from_the_hubs_rows_and_a_truncated_one_is_refused():
    rows = [
        {"type": "directory", "oid": "d" * 40, "size": 0, "path": "docs"},
        {"type": "file", "oid": "a" * 40, "size": 3, "path": "docs/a.md"},
        {
            "type": "file",
            "oid": "b" * 40,
            "size": 130,
            "path": "rows.jsonl",
            "lfs": {"oid": "c" * 64, "size": 9000, "pointerSize": 130},
        },
    ]
    seen = []
    got = rm.hub_listing("o/r", "v1", get=lambda url: seen.append(url) or rows)
    assert seen == ["https://huggingface.co/api/datasets/o/r/tree/v1?recursive=1"]
    assert got == {
        "docs/a.md": {"git_blob": "a" * 40, "bytes": 3, "lfs_sha256": None},
        "rows.jsonl": {"git_blob": "b" * 40, "bytes": 9000, "lfs_sha256": "c" * 64},
    }
    with pytest.raises(rm.ManifestError):
        rm.hub_listing("o/r", "v1", get=lambda url: rows[1:2] * 1000)
    with pytest.raises(rm.ManifestError):
        rm.hub_listing("o/r", "v1", get=lambda url: {"error": "not found"})


def test_a_lookup_that_fails_is_an_error_and_not_an_answer():
    def down(url):
        raise OSError("no route")

    rec = rm.hub_record({"a": _file(b"a")}, "o/r", "v1", get=down)
    assert rec["error"] == "OSError: no route"
    assert not {"identical", "changed", "counts", "files_on_hub"} & set(rec)


def test_a_credential_is_a_yes_or_no_and_its_value_is_not_read(tmp_path):
    assert rm.credentials_present({}, tmp_path) is False
    assert rm.credentials_present({"HF_TOKEN": ""}, tmp_path) is False
    for var in rm.TOKEN_VARS:
        assert rm.credentials_present({var: "x"}, tmp_path) is True
    token = tmp_path / ".cache" / "huggingface" / "token"
    token.parent.mkdir(parents=True)
    token.write_text("x")
    token.chmod(0)  # unreadable: existence is all that is asked
    assert rm.credentials_present({}, tmp_path) is True
    assert rm.credentials_present({"HF_HOME": str(tmp_path / "elsewhere")}, tmp_path) is False


def _toy() -> dict:
    files = {"README.md": _file(b"card\n"), "a.json": _file(b"{}\n")}
    return {
        "schema": rm.SCHEMA,
        "commit": "c" * 40,
        "tree": "t" * 40,
        "content_sha256": "5" * 64,
        "source_date_epoch": 1,
        "uploaded": False,
        "bundle": {"files": {}, "components": {}, "frozen": {}},
        "dataset": {"files": 2, "bytes": 8, "digest": rm.digest(files), "listing": files},
    }


def test_check_names_the_part_that_is_not_what_the_commit_builds(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "plan", lambda repo, ref: _toy())
    path = tmp_path / "manifest.json"
    path.write_bytes(rm.manifest_bytes({**_toy(), "hub": {"error": "x"}}))
    assert rm.problems(path) == []

    changed = _toy()
    changed["dataset"]["listing"]["a.json"]["sha256"] = "0" * 64
    path.write_bytes(rm.manifest_bytes(changed))
    assert rm.problems(path) == [f"dataset is not what commit {'c' * 12} builds"]

    path.write_bytes(rm.manifest_bytes({**_toy(), "uploaded": True}))
    assert rm.problems(path) == ["`uploaded` is not false: this script uploads nothing"]

    path.write_bytes(rm.manifest_bytes({**_toy(), "schema": "other/1"}))
    assert "schema" in rm.problems(path)[0]
    path.write_text("not json")
    assert rm.problems(path)[0].startswith("manifest.json: ")
    assert rm.problems(tmp_path / "absent.json")


def test_the_manifest_is_written_as_artifacts_are():
    data = rm.manifest_bytes({"b": 1, "a": [2]})
    assert data.endswith(b"\n") and b"\r" not in data
    assert list(json.loads(data)) == ["a", "b"]


def test_the_script_has_no_code_that_uploads():
    src = (ROOT / "scripts" / "release_manifest.py").read_text()
    for word in ("huggingface_hub", "upload_folder", "create_repo", "Authorization", "POST"):
        assert word not in src, word
    assert "urllib.request.Request(url, headers=" in src and "data=" not in src


# The manifest is the tip's ------------------------------------------------------------

git_only = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")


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


def _manifest_of(repo: Path, commit: str) -> str:
    """As much of a manifest as the tip check reads, for one commit of a toy repository."""
    m = {"schema": rm.SCHEMA, "commit": commit, "content_sha256": rm.content_digest(repo, commit)}
    return rm.manifest_bytes(m).decode()


@pytest.fixture()
def toy(tmp_path: Path) -> Path:
    repo = tmp_path / "toy"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, {"a.txt": "a\n", "src/b.py": "b = 1\n"})
    return repo


@git_only
def test_the_content_hash_moves_with_any_file_but_the_manifest(toy: Path):
    first = rm.content_digest(toy)
    assert first == rm.content_digest(toy, _git(toy, "rev-parse", "HEAD"))
    # The manifest's own bytes, and its arrival, change nothing.
    _commit(toy, {rm.MANIFEST_PATH: "{}\n"})
    assert rm.content_digest(toy) == first
    _commit(toy, {rm.MANIFEST_PATH: '{"other": 1}\n'})
    assert rm.content_digest(toy) == first
    # The same for the rehearsal read against it, the other record about a commit.
    _commit(toy, {REHEARSAL_PATH: "{}\n"})
    assert rm.content_digest(toy) == first
    # A byte, a name, a mode and a file beside the manifest each change it.
    seen = {first}
    _commit(toy, {"a.txt": "A\n"})
    seen.add(rm.content_digest(toy))
    _git(toy, "mv", "a.txt", "c.txt")
    _commit(toy, {})
    seen.add(rm.content_digest(toy))
    _git(toy, "update-index", "--chmod=+x", "src/b.py")
    _git(toy, "commit", "-q", "-m", "mode")
    seen.add(rm.content_digest(toy))
    _commit(toy, {"artifacts/release/other.json": "{}\n"})
    seen.add(rm.content_digest(toy))
    assert len(seen) == 5


@git_only
def test_the_commit_that_holds_the_manifest_is_the_named_commit_plus_the_manifest(toy: Path):
    path = toy / rm.MANIFEST_PATH
    c = _git(toy, "rev-parse", "HEAD")
    # The named commit itself holds no manifest of its own.
    assert rm.tip_problems(path, toy)
    _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, c)}, "the manifest of c")
    assert rm.tip_problems(path, toy) == []

    # The rehearsal of c beside it, in the same commit or a later one, is no other change.
    _commit(toy, {REHEARSAL_PATH: "{}\n"}, "the rehearsal of c")
    assert rm.tip_problems(path, toy) == []

    # A commit on top that changes another file: the manifest names a commit that is not the tip.
    d = _commit(toy, {"a.txt": "changed\n", "new.txt": "n\n"})
    (why,) = rm.tip_problems(path, toy)
    assert c[:12] in why and d[:12] in why
    assert "2 other file(s) differ: a.txt, new.txt" in why and "make release-manifest" in why

    # Regenerated for d and committed alone, it is the tip's again.
    _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, d)})
    assert rm.tip_problems(path, toy) == []

    # A manifest that names the tip's parent but was committed with another change.
    e = _git(toy, "rev-parse", "HEAD")
    _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, e), "src/b.py": "b = 2\n"})
    (why,) = rm.tip_problems(path, toy)
    assert "1 other file(s) differ: src/b.py" in why

    # Reverting the other change makes the tip's content e's again.
    _commit(toy, {"src/b.py": "b = 1\n"})
    assert rm.tip_problems(path, toy) == []


@git_only
def test_a_manifest_that_names_an_ancestor_or_a_wrong_hash_is_refused(toy: Path):
    path = toy / rm.MANIFEST_PATH
    old = _git(toy, "rev-parse", "HEAD")
    for i in range(7):
        _commit(toy, {f"f{i}.txt": "x\n"})
    # The grandparent's manifest, as an integration that forgot to regenerate would leave it.
    _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, old)})
    (why,) = rm.tip_problems(path, toy)
    assert "7 other file(s) differ" in why and "and 2 more" in why

    # The tip's parent named, with a content hash that is not that commit's.
    parent = _git(toy, "rev-parse", "HEAD")
    forged = {"schema": rm.SCHEMA, "commit": parent, "content_sha256": "0" * 64}
    _commit(toy, {rm.MANIFEST_PATH: rm.manifest_bytes(forged).decode()})
    (why,) = rm.tip_problems(path, toy)
    assert "no other file differs" in why

    # The schema before the content hash, a field missing, no file: each is a problem.
    v1 = {"schema": "lacuna-release-manifest/1", "commit": parent}
    path.write_bytes(rm.manifest_bytes(v1))
    assert "schema" in rm.tip_problems(path, toy)[0]
    path.write_bytes(rm.manifest_bytes({"schema": rm.SCHEMA, "commit": parent}))
    assert "content_sha256" in rm.tip_problems(path, toy)[0]
    path.unlink()
    assert rm.tip_problems(path, toy)


@git_only
def test_the_tip_is_checked_from_head_alone_so_a_shallow_clone_can_check_it(toy: Path, tmp_path):
    c = _git(toy, "rev-parse", "HEAD")
    _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, c)})
    good = tmp_path / "good"
    _git(tmp_path, "clone", "-q", "--depth", "1", toy.as_uri(), str(good))
    assert _git(good, "rev-list", "--count", "HEAD") == "1"
    assert rm.tip_problems(good / rm.MANIFEST_PATH, good) == []

    _commit(toy, {"a.txt": "later\n"})
    stale = tmp_path / "stale"
    _git(tmp_path, "clone", "-q", "--depth", "1", toy.as_uri(), str(stale))
    (why,) = rm.tip_problems(stale / rm.MANIFEST_PATH, stale)
    assert "is not in this clone" in why and c[:12] in why

    # Not a repository at all: a problem, never a pass.
    bare = tmp_path / "copy"
    shutil.copytree(good, bare, ignore=shutil.ignore_patterns(".git"))
    assert rm.tip_problems(bare / rm.MANIFEST_PATH, bare)


@git_only
def test_the_committed_path_takes_only_the_manifest_of_the_tip(
    toy: Path, tmp_path, monkeypatch, capsys
):
    """`--ref` of a commit that is not HEAD's content cannot overwrite the committed manifest."""
    old = _git(toy, "rev-parse", "HEAD")
    _commit(toy, {"a.txt": "later\n"})
    built = []

    def plan(repo=toy, ref="HEAD"):
        built.append(ref)
        commit = _git(toy, "rev-parse", ref)
        return {**_toy(), "commit": commit, "content_sha256": rm.content_digest(toy, commit)}

    monkeypatch.setattr(rm, "ROOT", toy)
    monkeypatch.setattr(rm, "OUT", toy / rm.MANIFEST_PATH)
    monkeypatch.setattr(rm, "plan", plan)
    assert rm.main(["--ref", old, "--out", str(toy / rm.MANIFEST_PATH)]) == 1
    assert "is not HEAD's content" in capsys.readouterr().err
    assert built == [] and not (toy / rm.MANIFEST_PATH).exists()
    # Elsewhere it may be written, and the tip's own goes to the committed path.
    assert rm.main(["--ref", old, "--out", str(tmp_path / "elsewhere.json")]) == 0
    assert rm.main(["--out", str(toy / rm.MANIFEST_PATH)]) == 0
    assert "commit it alone" in capsys.readouterr().out
    _commit(toy, {})
    assert rm.tip_problems(toy / rm.MANIFEST_PATH, toy) == []
    assert rm.main(["--tip", "--out", str(toy / rm.MANIFEST_PATH)]) == 0
    _commit(toy, {"a.txt": "after the manifest\n"})
    assert rm.main(["--tip", "--out", str(toy / rm.MANIFEST_PATH)]) == 1


# What the content hash does not say (D152) --------------------------------------------


@git_only
def test_a_manifest_whose_commit_was_rebased_away_is_refused_though_every_file_agrees(
    toy: Path, tmp_path
):
    """The same files under another commit id: the content check passes, the history's does not."""
    path = toy / rm.MANIFEST_PATH
    _commit(toy, {"a.txt": "work\n"})
    c = _git(toy, "rev-parse", "HEAD")
    _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, c)}, "the manifest of c")
    assert rm.history_state(path, toy) == "ancestor"
    assert rm.all_tip_problems(path, toy) == []

    # The branch squashed into one commit, as a squash merge or a rebase leaves it.
    tree = _git(toy, "rev-parse", "HEAD^{tree}")
    squashed = _git(toy, "commit-tree", tree, "-m", "squashed")
    _git(toy, "checkout", "-q", "-b", "squashed", squashed)
    assert rm.tip_problems(path, toy) == []  # every file is still c's
    assert rm.history_state(path, toy) == "not-ancestor"
    (why,) = rm.history_problems(path, toy)
    assert c[:12] in why and "not an ancestor of HEAD" in why and "make release-manifest" in why
    assert rm.all_tip_problems(path, toy) == [why]

    # A whole clone of the squashed branch alone does not have c at all: the same answer.
    alone = tmp_path / "alone"
    _git(tmp_path, "clone", "-q", "--single-branch", "-b", "squashed", toy.as_uri(), str(alone))
    assert _git(alone, "rev-parse", "--is-shallow-repository") == "false"
    assert rm.history_state(alone / rm.MANIFEST_PATH, alone) == "absent"
    (why,) = rm.all_tip_problems(alone / rm.MANIFEST_PATH, alone)
    assert "is not in this clone, which is not a shallow one" in why

    # A shallow clone cannot tell, and says so by its state and not by a failure.
    cut = tmp_path / "cut"
    _git(tmp_path, "clone", "-q", "--depth", "1", "-b", "squashed", toy.as_uri(), str(cut))
    assert rm.history_state(cut / rm.MANIFEST_PATH, cut) == "shallow"
    assert rm.all_tip_problems(cut / rm.MANIFEST_PATH, cut) == []

    # Regenerated on the squashed branch, the manifest names a commit of that history.
    _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, squashed)})
    assert rm.all_tip_problems(path, toy) == []


@git_only
def test_a_manifest_taken_from_another_branch_with_the_same_files_is_refused(toy: Path):
    path = toy / rm.MANIFEST_PATH
    base = _git(toy, "rev-parse", "HEAD")
    _commit(toy, {"a.txt": "one way\n"})
    c = _git(toy, "rev-parse", "HEAD")
    manifest = _manifest_of(toy, c)
    # A second branch reaches the same files by its own commits and copies the manifest in.
    _git(toy, "checkout", "-q", "-b", "other", base)
    _commit(toy, {"a.txt": "one way\n"}, "the same change, another commit")
    _commit(toy, {rm.MANIFEST_PATH: manifest})
    assert rm.tip_problems(path, toy) == []
    (why,) = rm.all_tip_problems(path, toy)
    assert c[:12] in why and "not an ancestor" in why


@git_only
def test_a_manifest_written_and_not_committed_is_not_the_one_head_holds(toy: Path, tmp_path):
    path = toy / rm.MANIFEST_PATH
    c = _git(toy, "rev-parse", "HEAD")
    # Written, never committed: HEAD holds none.
    path.parent.mkdir(parents=True)
    path.write_text(_manifest_of(toy, c))
    assert rm.tip_problems(path, toy) == []  # the file on disk does describe HEAD's files
    (why,) = rm.worktree_problems(path, toy)
    assert "HEAD holds no" in why
    assert rm.all_tip_problems(path, toy) == [why]
    _commit(toy, {})
    assert rm.all_tip_problems(path, toy) == []

    # Work on top, the manifest regenerated on disk and left uncommitted: HEAD's is stale
    # and the working copy would pass without this check.
    d = _commit(toy, {"a.txt": "later\n"})
    assert rm.tip_problems(path, toy)
    path.write_text(_manifest_of(toy, d))
    assert rm.tip_problems(path, toy) == []
    (why,) = rm.all_tip_problems(path, toy)
    assert "on disk is not the file HEAD holds" in why
    _commit(toy, {})
    assert rm.all_tip_problems(path, toy) == []
    # A manifest outside the repository is not asked this (`--out` elsewhere).
    out = tmp_path / "elsewhere.json"
    out.write_text(_manifest_of(toy, d))
    assert rm.all_tip_problems(out, toy) == []
    assert "is not in" in rm.worktree_problems(out, toy)[0]


@git_only
def test_a_tag_at_the_holder_is_refused_and_a_tag_at_the_release_commit_is_not(toy: Path):
    path = toy / rm.MANIFEST_PATH
    old = _git(toy, "rev-parse", "HEAD")
    _commit(toy, {"a.txt": "work\n"})
    c = _git(toy, "rev-parse", "HEAD")
    h = _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, c)})
    _git(toy, "tag", "earlier", old)
    _git(toy, "tag", "v1", c)
    _git(toy, "tag", "-a", "v1-signed-like", "-m", "annotated", c)
    assert rm.tag_problems(path, toy) == []
    # The holder has the release commit's files and another id.
    _git(toy, "tag", "v1-wrong", h)
    (why,) = rm.tag_problems(path, toy)
    assert "tag v1-wrong" in why and h[:12] in why and c[:12] in why
    assert rm.all_tip_problems(path, toy) == [why]
    # An annotated tag is read through to its commit; a second holder is a holder too.
    h2 = _commit(toy, {REHEARSAL_PATH: "{}\n"})
    _git(toy, "tag", "-a", "v1-wrong-too", "-m", "annotated", h2)
    assert len(rm.tag_problems(path, toy)) == 2
    _git(toy, "tag", "-d", "v1-wrong")
    _git(toy, "tag", "-d", "v1-wrong-too")
    # A tag of a blob is no commit and is passed over.
    _git(toy, "tag", "a-blob", _git(toy, "rev-parse", "HEAD:a.txt"))
    assert rm.all_tip_problems(path, toy) == []


def test_a_release_folder_is_held_to_the_manifests_list_by_name_and_hash(tmp_path):
    files = {"lacuna-cccccccccccc-source.tar.gz": b"archive\n", "SHA256SUMS": b"sums\n"}
    m = _toy()
    m["bundle"]["files"] = {
        n: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in files.items()
    }
    path = tmp_path / "manifest.json"
    path.write_bytes(rm.manifest_bytes(m))
    folder = tmp_path / "release"
    folder.mkdir()
    for n, b in files.items():
        (folder / n).write_bytes(b)
    assert rm.bundle_problems(folder, path) == []
    assert rm.main(["--bundle", str(folder), "--out", str(path)]) == 0

    # The same bytes packed at the holder are named for the holder: refused by name.
    (folder / "lacuna-cccccccccccc-source.tar.gz").rename(
        folder / "lacuna-dddddddddddd-source.tar.gz"
    )
    assert rm.bundle_problems(folder, path) == [
        "lacuna-cccccccccccc-source.tar.gz is missing",
        f"lacuna-dddddddddddd-source.tar.gz is not a file of the bundle of commit {'c' * 12}",
    ]
    assert rm.main(["--bundle", str(folder), "--out", str(path)]) == 1
    (folder / "lacuna-dddddddddddd-source.tar.gz").rename(
        folder / "lacuna-cccccccccccc-source.tar.gz"
    )
    (folder / "SHA256SUMS").write_bytes(b"other\n")
    assert rm.bundle_problems(folder, path) == [
        f"SHA256SUMS is not the file the manifest lists for commit {'c' * 12}"
    ]
    # No folder, no manifest: a problem, never a pass.
    assert rm.bundle_problems(tmp_path / "absent", path)
    assert rm.bundle_problems(folder, tmp_path / "absent.json")


@git_only
def test_the_tip_flag_runs_every_check_of_the_tip(toy: Path, monkeypatch, capsys):
    path = toy / rm.MANIFEST_PATH
    monkeypatch.setattr(rm, "ROOT", toy)
    monkeypatch.setattr(rm, "OUT", path)
    c = _git(toy, "rev-parse", "HEAD")
    h = _commit(toy, {rm.MANIFEST_PATH: _manifest_of(toy, c)})
    assert rm.main(["--tip", "--out", str(path)]) == 0
    out = capsys.readouterr().out
    assert f"release commit (tag it, archives are named for it): {c}" in out
    assert "it is an ancestor of HEAD" in out
    _git(toy, "tag", "v-wrong", h)
    assert rm.main(["--tip", "--out", str(path)]) == 1
    assert "tag v-wrong" in capsys.readouterr().out
    _git(toy, "tag", "-d", "v-wrong")
    path.write_text(path.read_text() + " ")
    assert rm.main(["--tip", "--out", str(path)]) == 1
    assert "on disk is not the file HEAD holds" in capsys.readouterr().out


# The committed manifest ---------------------------------------------------------------

MANIFEST = ROOT / "artifacts" / "release" / "manifest.json"


def _committed() -> dict:
    return json.loads(MANIFEST.read_text())


def _head_or_skip() -> str:
    r = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD^{commit}"],
        capture_output=True,
        text=True,
    )
    if shutil.which("git") is None or r.returncode != 0:
        pytest.skip("this copy is not a git checkout")
    return r.stdout.strip()


def test_the_committed_manifest_says_nothing_was_uploaded_and_no_credential_was_present():
    m = _committed()
    assert m["schema"] == rm.SCHEMA
    assert m["uploaded"] is False and m["hub_credentials_present"] is False
    assert m["builds_compared"] == 2
    assert MANIFEST.read_bytes() == rm.manifest_bytes(m)


def test_the_committed_manifest_adds_up():
    m = _committed()
    d = m["dataset"]
    assert d["files"] == len(d["listing"])
    assert d["bytes"] == sum(f["bytes"] for f in d["listing"].values())
    assert d["digest"] == rm.digest(d["listing"])
    rest = {p: f for p, f in d["listing"].items() if p != rm.CARD}
    assert rm.CARD in d["listing"] and d["digest_without_card"] == rm.digest(rest)
    # Every archive is named for the commit and is among the bundle's files with its hash.
    for c in m["bundle"]["components"].values():
        assert c["archive"].startswith(f"lacuna-{m['commit'][:12]}-")
        assert m["bundle"]["files"][c["archive"]]["sha256"] == c["sha256"]
    # What may go to Hugging Face is the open archive and nothing else.
    hf = [n for n, c in m["bundle"]["components"].items() if "huggingface" in c["targets"]]
    assert hf == ["artifacts-open"]


def test_the_frozen_files_are_the_ones_the_manifests_commit_held():
    """A frozen file edited since the manifest was made fails here, byte for byte."""
    frozen = _committed()["bundle"]["frozen"]
    assert {"docs/PRE-REGISTRATION.md", "docs/PREREG-STUDY5.md", "scripts/study5_lib.py"} <= set(
        frozen
    )
    assert "scripts/study5_posthoc3.py" in frozen and any(p.startswith("rig/") for p in frozen)
    for path, sha in frozen.items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == sha, path


def test_what_docs_release_md_says_of_the_comparison_is_what_the_manifest_holds():
    """The lookup answered, and the build differs from the published revision in the card
    and in the one page D236 added to the build, which nothing has uploaded."""
    h = _committed()["hub"]
    assert "error" not in h and h["revision"] == rm.HUB_REVISION and h["repo"] == rm.REPO
    assert h["changed"] == [rm.CARD]
    assert h["only_in_build"] == ["docs/DATASET-CAVEATS.md"] and h["only_on_hub"] == []
    assert h["counts"] == {k: len(h[k]) for k in h["counts"]}
    assert len(h["identical"]) + 2 == _committed()["dataset"]["files"]


def test_the_committed_manifest_is_reconciled_with_the_tip():
    """At a holder, HEAD is the named commit plus records; at work, the gap is explicit.

    The strict content test is unchanged at a holder. At a commit of ordinary work the
    inherited manifest is expected to fail it, so validation instead requires the
    reconciliation report to be sound, to keep that failure visible, and to say release
    is blocked until `make release-holder`. Anything outside those two truthful states
    fails here. Skipped only where there is no HEAD to compare with (an unpacked archive).
    """
    head = _head_or_skip()
    rec = rh.reconciliation(ROOT)
    m = _committed()
    assert m["commit"] != head, "a commit cannot hold its own manifest"
    if rec["state"] == "holder-current":
        assert rec["integrity_problems"] == []
        assert rm.tip_problems(MANIFEST) == []
        # HEAD's content but for the observations of that commit's holders (D201), which
        # `tip_problems` above has held to be records and nothing else. No folder of the
        # named commit can be in the commit itself, so the hash is that commit's as it stands.
        assert m["content_sha256"] == rm.content_digest(ROOT, "HEAD", observed=m["commit"])
        if rm._has_commit(ROOT, m["commit"]):
            assert m["content_sha256"] == rm.content_digest(ROOT, m["commit"])
    elif rec["state"] == "release-commit-missing-holder":
        assert rec["integrity_problems"] == []
        assert rec["release_commit"] == head and rec["holders"] == []
        assert rec["manifest"]["commit"] == m["commit"]
        assert rec["manifest"]["tip_problems"] == rm.tip_problems(MANIFEST)
        assert rec["manifest"]["tip_problems"], "the inherited manifest is not HEAD's"
        assert rec["holder_manifest_blocked"] is True
        assert rec["diagnostic"] == {
            "writes": False,
            "creates_holder": False,
            "creates_evidence": False,
        }
        assert "make release-holder" in rec["action"]["commands"]
    else:
        pytest.fail(
            f"unreconciled holder/manifest state: {rec['state']}: {rec['integrity_problems']}"
        )


def test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds():
    """The provenance invariants hold in both phases; the tip rule remains explicit.

    The named commit is an ancestor of HEAD wherever the clone reaches it (a shallow clone
    that does not is passed, and `--tip` says it was not checked), the manifest on disk is
    the one HEAD holds, and no tag of this clone is at a holder. At a holder the whole tip
    check passes. At ordinary work it must not pass: its failure is the visible release
    blocker that the reconciliation report carries, not a hidden or repaired mismatch.
    """
    _head_or_skip()
    assert rm.history_problems(MANIFEST) == []
    assert rm.history_state(MANIFEST) in ("ancestor", "shallow")
    assert rm.worktree_problems(MANIFEST) == []
    assert rm.tag_problems(MANIFEST) == []
    rec = rh.reconciliation(ROOT)
    if rec["state"] == "holder-current":
        assert rm.all_tip_problems(MANIFEST) == []
    elif rec["state"] == "release-commit-missing-holder":
        assert rm.tip_problems(MANIFEST) != []
        assert rm.all_tip_problems(MANIFEST) == rm.tip_problems(MANIFEST)
    else:
        pytest.fail(f"unreconciled holder/manifest state: {rec['state']}")


def test_no_archive_of_the_named_commit_carries_a_manifest():
    assert rm.MANIFEST_PATH == MANIFEST.relative_to(ROOT).as_posix()
    # The rehearsal read against the manifest is the other record of a commit (D149, D150).
    assert rm.RECORD_PATHS == rm.rb.NOT_PACKED == (rm.MANIFEST_PATH, REHEARSAL_PATH)


@rebuilding
def test_the_committed_manifest_is_what_its_commit_builds():
    assert rm.problems(MANIFEST) == []
