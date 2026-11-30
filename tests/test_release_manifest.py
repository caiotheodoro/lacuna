"""The release manifest records hashes of what a commit builds, and uploads nothing.

`scripts/release_manifest.py` builds the release bundle and the dataset of one commit twice
each and writes their hashes, with a comparison against the dataset's published revision.
The first tests hold its parts to small inputs made here and run in `make validate`. The
last rebuilds the commit the committed manifest names (about two minutes, and it needs that
commit in the clone's history), so it runs only under `make release-manifest-check`, which
sets `LACUNA_RELEASE_CHECK=1`.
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
        "source_date_epoch": 1,
        "uploaded": False,
        "bundle": {"files": {}, "components": {}, "frozen": {}},
        "dataset": {"files": 2, "digest": rm.digest(files), "listing": files},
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


# The committed manifest ---------------------------------------------------------------

MANIFEST = ROOT / "artifacts" / "release" / "manifest.json"


def _committed() -> dict:
    return json.loads(MANIFEST.read_text())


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
    """The lookup answered, and the build differs from the published revision in the card only."""
    h = _committed()["hub"]
    assert "error" not in h and h["revision"] == rm.HUB_REVISION and h["repo"] == rm.REPO
    assert h["changed"] == [rm.CARD]
    assert h["only_in_build"] == [] and h["only_on_hub"] == []
    assert h["counts"] == {k: len(h[k]) for k in h["counts"]}
    assert len(h["identical"]) + 1 == _committed()["dataset"]["files"]


@rebuilding
def test_the_committed_manifest_is_what_its_commit_builds():
    assert rm.problems(MANIFEST) == []
