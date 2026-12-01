"""The release bundle is a function of one commit, and it is checked as one.

`scripts/release_bundle.py` packs a commit into archives with checksums and an index, and
uploads nothing. These tests hold it to that on a small repository made here: two builds
give the same bytes, the working copy cannot reach an archive, members carry no owner and
no time but the commit's, the checksums are the files', a file NOTICE excepts from
Apache-2.0 or the dataset's privacy gate refuses is in no archive marked for Hugging
Face, a key-shaped string stops the build,
and `--check` names what was changed. One test packs this repository's HEAD.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_bundle as rb  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

EPOCH = 1700000000
FILES = {
    "LICENSE": "licence\n",
    "NOTICE": "notice\n",
    "CITATION.cff": "cff-version: 1.2.0\n",
    "README.md": "# toy\n",
    "MEASUREMENT_CARD.json": "{}\n",
    "src/lacuna/__init__.py": "",
    "scripts/study5_lib.py": "FROZEN = 1\n",
    "scripts/tool.sh": "#!/bin/sh\n",
    "docs/PRE-REGISTRATION.md": "frozen\n",
    "docs/PREREG-STUDY5.md": "frozen too\n",
    "docs/DECISIONS.md": "D1\n",
    "docs/GUIDE.md": "guide\n",
    "rig/map.toml": "x = 1\n",
    "paper/lacuna-v1.tex": "\\documentclass{article}\n",
    "artifacts/derived.json": '{"n": 1}\n',
    "artifacts/episodes/run-a/episodes.jsonl": '{"transcript": "model text"}\n',
    "artifacts/episodes/run-a/summary.json": "{}\n",
    "artifacts/study5/pools/p1/transcripts.jsonl": "{}\n",
    "artifacts/study5/pools/p1/sessions.json": "{}\n",
    "artifacts/study5/verdicts.json": "{}\n",
    # What the dataset's gate refuses and `make privacy-gate` does not: a host, a home path.
    "artifacts/study5/pools/p1/pool.json": '{"base_url": "api.mistral.ai"}\n',
    # Split so this file holds no home path of its own (scripts/hygiene.py refuses one).
    "artifacts/study5/confirm.json": '{"cwd": "/Users' + '/someone/lacuna"}\n',
    # The manifest of an earlier commit, which no archive of this one may carry.
    "artifacts/release/manifest.json": '{"commit": "an earlier one"}\n',
    "artifacts/release/rehearsal.json": '{"commit": "an earlier one"}\n',
    "artifacts/release/walk.json": '{"commit": "an earlier one"}\n',
}


def _git(repo: Path, *args: str) -> str:
    date = f"{EPOCH} +0000"
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str = "c") -> str:
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        if rel.endswith(".sh"):
            p.chmod(0o755)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--no-gpg-sign", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture()
def toy(tmp_path: Path) -> Path:
    repo = tmp_path / "toy"
    repo.mkdir()
    _git(repo, "init", "-q")
    _commit(repo, FILES)
    return repo


def _names(gz: bytes) -> list[str]:
    with tarfile.open(fileobj=io.BytesIO(gz), mode="r:gz") as tar:
        return tar.getnames()


def test_two_builds_of_one_commit_are_the_same_bytes(toy: Path, tmp_path: Path):
    a, b = tmp_path / "a", tmp_path / "b"
    rb.build(toy, "HEAD", a)
    rb.build(toy, "HEAD", b)
    names = sorted(p.name for p in a.iterdir())
    assert names == sorted(p.name for p in b.iterdir())
    assert len(names) == len(rb.COMPONENTS) + 3
    for n in names:
        assert (a / n).read_bytes() == (b / n).read_bytes(), n


def test_the_working_copy_cannot_reach_an_archive(toy: Path):
    before = rb.outputs(*rb.plan(toy))
    (toy / "artifacts" / "derived.json").write_text('{"n": 2}\n')
    (toy / "artifacts" / "untracked.json").write_text("{}\n")
    (toy / ".env").write_text("KEY=1\n")
    assert rb.outputs(*rb.plan(toy)) == before


def test_another_commit_is_another_bundle_and_says_which_file(toy: Path):
    first, _ = rb.plan(toy)
    _commit(toy, {"artifacts/derived.json": '{"n": 2}\n'})
    second, _ = rb.plan(toy)
    assert first["commit"] != second["commit"]
    changed = {p for p in first["files"] if first["files"][p] != second["files"][p]}
    assert changed == {"artifacts/derived.json"}
    for name in ("source", "artifacts", "artifacts-open"):
        assert first["components"][name]["tar_sha256"] != second["components"][name]["tar_sha256"]


def test_members_carry_the_commit_time_and_no_owner(toy: Path):
    index, archives = rb.plan(toy)
    assert index["source_date_epoch"] == EPOCH
    for name, gz in archives.items():
        # The gzip header: no file name flag, a zero time.
        assert gz[3] == 0 and gz[4:8] == bytes(4), name
        with tarfile.open(fileobj=io.BytesIO(gz), mode="r:gz") as tar:
            infos = tar.getmembers()
        paths = [i.name for i in infos]
        assert paths == sorted(paths, key=str.encode), name
        top = name.removesuffix(".tar.gz")
        for i in infos:
            assert i.isfile() and i.name.startswith(top + "/")
            assert (i.mtime, i.uid, i.gid, i.uname, i.gname) == (EPOCH, 0, 0, "", "")
            assert i.mode == (0o755 if i.name.endswith(".sh") else 0o644)


def test_the_index_and_the_sums_are_the_files(toy: Path, tmp_path: Path):
    out = tmp_path / "rel"
    index = rb.build(toy, "HEAD", out)
    assert json.loads((out / rb.INDEX).read_text()) == index
    assert index["commit"] == _git(toy, "rev-parse", "HEAD")
    assert index["tree"] == _git(toy, "rev-parse", "HEAD^{tree}")
    assert set(index["files"]) == set(FILES)
    for rel, f in index["files"].items():
        data = FILES[rel].encode()
        assert (f["sha256"], f["bytes"]) == (hashlib.sha256(data).hexdigest(), len(data))
        assert f["git_blob"] == _git(toy, "rev-parse", f"HEAD:{rel}")
    for c in index["components"].values():
        gz = (out / c["archive"]).read_bytes()
        assert (c["sha256"], c["bytes"]) == (hashlib.sha256(gz).hexdigest(), len(gz))
        tar = gzip.decompress(gz)
        assert (c["tar_sha256"], c["tar_bytes"]) == (hashlib.sha256(tar).hexdigest(), len(tar))
        assert c["files"] == len(_names(gz))
    sums = dict(reversed(line.split("  ")) for line in (out / rb.SUMS).read_text().splitlines())
    assert set(sums) == {p.name for p in out.iterdir()} - {rb.SUMS}
    for name, digest in sums.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    if shutil.which("sha256sum"):
        r = subprocess.run(["sha256sum", "-c", rb.SUMS], cwd=out, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


def test_every_archive_holds_what_its_component_names(toy: Path):
    index, archives = rb.plan(toy)
    for name, c in index["components"].items():
        top = c["archive"].removesuffix(".tar.gz")
        inside = {n.removeprefix(top + "/") for n in _names(archives[c["archive"]])}
        assert inside == {p for p, f in index["files"].items() if name in f["components"]}
        # An open archive has none of the four: the dataset's gate refuses a URL.
        assert not set(rb.COMMON) & inside if name == "artifacts-open" else set(rb.COMMON) <= inside
    by = {n: {p for p, f in index["files"].items() if n in f["components"]} for n in rb.COMPONENTS}
    assert by["source"] == set(FILES) - set(rb.NOT_PACKED)
    assert by["artifacts-open"] == {
        "MEASUREMENT_CARD.json",
        "artifacts/derived.json",
        "artifacts/episodes/run-a/summary.json",
        "artifacts/study5/verdicts.json",
    }
    assert by["registrations"] - set(rb.COMMON) == {
        "docs/PRE-REGISTRATION.md",
        "docs/PREREG-STUDY5.md",
        "docs/DECISIONS.md",
    }
    assert "paper/lacuna-v1.tex" in by["paper-source"] and "docs/GUIDE.md" not in by["paper-source"]
    assert "artifacts/study5/verdicts.json" in by["artifacts-open"]


def test_no_archive_carries_the_manifest_of_an_earlier_commit(toy: Path):
    """A commit's tree holds the manifest of a commit before it. It is listed and not packed."""
    index, archives = rb.plan(toy)
    assert rb.NOT_PACKED == (
        "artifacts/release/manifest.json",
        "artifacts/release/rehearsal.json",
        "artifacts/release/walk.json",
    )
    for path in rb.NOT_PACKED:
        assert path in FILES and index["files"][path]["components"] == []
        for c in index["components"].values():
            assert not [n for n in _names(archives[c["archive"]]) if n.endswith("/" + path)]
    # Nothing else is left out of the whole-commit archive.
    assert index["components"]["source"]["files"] == len(FILES) - len(rb.NOT_PACKED)


def test_no_file_under_a_notice_exception_is_marked_for_hugging_face(toy: Path):
    index, archives = rb.plan(toy)
    excepted = {p for p, f in index["files"].items() if f["license_exception"]}
    assert excepted == {
        "artifacts/episodes/run-a/episodes.jsonl",
        "artifacts/study5/pools/p1/transcripts.jsonl",
        "artifacts/study5/pools/p1/sessions.json",
    }
    for name, c in index["components"].items():
        held = {p for p in excepted if name in index["files"][p]["components"]}
        assert c["license_exception_files"] == len(held)
        if "huggingface" in c["targets"]:
            assert not held, name
            names = _names(archives[c["archive"]])
            assert not any("transcript" in n or "episodes.jsonl" in n for n in names)
    assert index["components"]["artifacts"]["license_exception_files"] == 3
    assert index["components"]["artifacts-open"]["targets"] == ["github-release", "huggingface"]


def test_what_the_dataset_gate_refuses_is_in_no_archive_marked_for_hugging_face(toy: Path):
    index, archives = rb.plan(toy)
    refused = {p for p, f in index["files"].items() if f["dataset_gate_refuses"]}
    assert refused == {"artifacts/study5/pools/p1/pool.json", "artifacts/study5/confirm.json"}
    for c in index["components"].values():
        top = c["archive"].removesuffix(".tar.gz")
        inside = {n.removeprefix(top + "/") for n in _names(archives[c["archive"]])}
        assert c["dataset_gate_refused_files"] == len(refused & inside)
        if "huggingface" in c["targets"]:
            assert not refused & inside
    # Left out of the open archive, not out of the release: byte for byte or not at all.
    assert index["components"]["artifacts"]["dataset_gate_refused_files"] == 2
    assert index["components"]["source"]["dataset_gate_refused_files"] == 2


def test_the_open_archive_passes_the_dataset_gate_as_the_validator_runs_it(toy: Path, tmp_path):
    index, archives = rb.plan(toy)
    c = index["components"]["artifacts-open"]
    with tarfile.open(fileobj=io.BytesIO(archives[c["archive"]]), mode="r:gz") as tar:
        tar.extractall(tmp_path / "x", filter="data")
    name, ok, detail = rb.gate.check_privacy(tmp_path / "x")
    assert ok, detail


@pytest.mark.parametrize(
    "path", ["artifacts/episodes/run-a/episodes.jsonl", "artifacts/study5/confirm.json"]
)
def test_a_component_for_hugging_face_that_holds_a_closed_file_stops_the_build(
    toy: Path, monkeypatch, path
):
    # A component marked for Hugging Face whose selection went wrong: the check after it holds.
    monkeypatch.setattr(rb, "members", lambda files, spec, closed=frozenset(): [path])
    with pytest.raises(rb.BundleError, match="Hugging Face and holds " + re.escape(path)):
        rb.plan(toy)


def test_the_frozen_files_are_marked(toy: Path):
    index, _ = rb.plan(toy)
    assert {p for p, f in index["files"].items() if f["frozen"]} == {
        "docs/PRE-REGISTRATION.md",
        "docs/PREREG-STUDY5.md",
        "rig/map.toml",
        "scripts/study5_lib.py",
    }


def test_the_privacy_pattern_is_the_makefiles():
    text = (ROOT / "Makefile").read_text()
    pattern = rb.privacy_pattern()
    assert pattern.pattern.decode() in text
    # One definition, and it is the one the privacy-gate recipe greps with.
    assert len(re.findall(r"(?m)^KEY_SHAPES := ", text)) == 1
    assert "grep -aHnE '$(KEY_SHAPES)'" in text
    for prefix in ("sk-", "hf_", "Bearer "):
        assert prefix in pattern.pattern.decode()
    assert pattern.search(b"AKIA" + b"0" * 16)


def test_a_key_shaped_string_in_the_commit_stops_the_build(toy: Path, tmp_path: Path):
    # Assembled here so this file holds no key-shaped string itself.
    _commit(toy, {"artifacts/leak.json": "hf" + "_" + "a" * 34 + "\n"})
    out = tmp_path / "rel"
    with pytest.raises(rb.BundleError, match=r"privacy gate.*artifacts/leak\.json"):
        rb.build(toy, "HEAD", out)
    assert not out.exists()


def test_a_symlink_in_the_commit_stops_the_build(toy: Path):
    (toy / "link").symlink_to("README.md")
    _git(toy, "add", "link")
    _git(toy, "commit", "-q", "--no-gpg-sign", "-m", "link")
    with pytest.raises(rb.BundleError, match="not a regular file"):
        rb.plan(toy)


def test_check_passes_on_a_build_and_names_each_change(toy: Path, tmp_path: Path):
    out = tmp_path / "rel"
    index = rb.build(toy, "HEAD", out)
    assert rb.problems(out, toy) == []
    # A later commit does not make the bundle of the earlier one wrong.
    _commit(toy, {"docs/GUIDE.md": "guide, edited\n"})
    assert rb.problems(out, toy) == []

    archive = out / index["components"]["artifacts"]["archive"]
    good = archive.read_bytes()
    archive.write_bytes(gzip.compress(gzip.decompress(good)[:-512] + bytes(512), mtime=0)[:-1])
    assert any("not the archive this commit builds" in w for w in rb.problems(out, toy))
    # The same tar under another compression level is reported as that, not as a pass.
    archive.write_bytes(gzip.compress(gzip.decompress(good), compresslevel=1, mtime=0))
    assert [w for w in rb.problems(out, toy) if "gzip bytes are not" in w]
    archive.write_bytes(good)

    (out / "extra.txt").write_text("x")
    assert rb.problems(out, toy) == ["extra.txt is not part of the bundle"]
    (out / "extra.txt").unlink()
    (out / rb.SUMS).unlink()
    assert rb.problems(out, toy) == [f"{rb.SUMS} is missing"]
    assert rb.problems(tmp_path / "nowhere", toy)


def test_check_refuses_an_index_of_a_commit_it_cannot_read(toy: Path, tmp_path: Path):
    out = tmp_path / "rel"
    index = rb.build(toy, "HEAD", out)
    index["commit"] = "0" * 40
    (out / rb.INDEX).write_bytes(rb.index_bytes(index))
    assert rb.problems(out, toy) and rb.INDEX in rb.problems(out, toy)[0]


def test_a_folder_that_is_not_a_bundle_is_not_replaced(toy: Path, tmp_path: Path):
    out = tmp_path / "mine"
    out.mkdir()
    (out / "notes.txt").write_text("keep")
    with pytest.raises(rb.BundleError, match="left as it is"):
        rb.build(toy, "HEAD", out)
    assert (out / "notes.txt").read_text() == "keep"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".release-build-")]


def test_the_script_has_nothing_to_upload_with():
    text = (ROOT / "scripts" / "release_bundle.py").read_text()
    assert not re.search(
        r"\b(urllib|requests|httpx|socket|huggingface_hub|HfApi|gh release|git push)\b|https?://",
        text,
    )
    assert "_TOKEN" not in text and "API_KEY" not in text


def test_the_bundle_of_this_repository(tmp_path: Path):
    """HEAD packs, twice to the same bytes, and the frozen files are the tree's."""
    r = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD^{commit}"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        pytest.skip("this copy is not a git checkout")
    index, archives = rb.plan(ROOT)
    again, archives_again = rb.plan(ROOT)
    assert rb.outputs(index, archives) == rb.outputs(again, archives_again)
    assert index["commit"] == r.stdout.strip()
    files = index["files"]
    frozen = {p for p, f in files.items() if f["frozen"]}
    assert {
        "docs/PRE-REGISTRATION.md",
        "scripts/study5_lib.py",
        "scripts/study5_posthoc3.py",
    } <= frozen
    assert any(p.startswith("rig/") for p in frozen) and any("PREREG-" in p for p in frozen)
    assert all(files[p]["license_exception"] is False for p in frozen)
    # NOTICE's patterns each name a file that is there: a pattern that matches nothing
    # would let an excepted file through under a new name unnoticed.
    for pattern in rb.LICENSE_EXCEPTIONS:
        assert any(rb._matches(p, (pattern,)) for p in files), pattern
    open_ = index["components"]["artifacts-open"]
    assert (open_["license_exception_files"], open_["dataset_gate_refused_files"]) == (0, 0)
    assert open_["files"] > len(rb.COMMON)
    with tarfile.open(fileobj=io.BytesIO(archives[open_["archive"]]), mode="r:gz") as tar:
        tar.extractall(tmp_path / "x", filter="data")
    _, ok, detail = rb.gate.check_privacy(tmp_path / "x")
    assert ok, detail
    assert index["components"]["artifacts"]["license_exception_files"] > 0
    assert index["components"]["source"]["files"] == len(set(files) - set(rb.NOT_PACKED))
