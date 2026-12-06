"""The rehearsal of a release records a dry run and a public state, and uploads nothing.

`scripts/release_rehearsal.py` runs the publisher's dry run in a clean worktree of the
commit the manifest names, downloads the published dataset and hashes it, and reads
GitHub's refs and releases. The first tests hold its parts to inputs made here, with no
network and no build. The last hold the committed file to the manifest beside it and to
what `docs/RELEASE.md` and D149 say of it. The commands are held to the rule of the two
commits (D148, D151): no command is told to run where that rule makes it fail.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402


def _file(data: bytes) -> dict:
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "git_blob": rm.git_blob(data),
    }


GREEN = """RELEASE CHECK: PASS
TESTS: PASS (12 passed in 345.67s (0:05:45))
VALIDATION
  [PASS] files            2 files
  [PASS] privacy          nothing found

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


def _dataset() -> dict:
    files = {"README.md": _file(b"card\n"), "rows/a.jsonl": _file(b"{}\n")}
    return {"listing": files, "digest": rm.digest(files), "files": 2}


def _dry(stdout: str = GREEN, code: int = 0) -> dict:
    return {"exit_code": code, **rr.parse_dry_run(stdout), "built_digest": _dataset()["digest"]}


def test_the_publishers_lines_are_kept_and_the_seconds_are_not():
    d = rr.parse_dry_run(GREEN)
    assert d["release_check"] == "RELEASE CHECK: PASS"
    assert d["tests"] == "TESTS: PASS (12 passed)"
    assert d["validation"] == [
        "[PASS] files            2 files",
        "[PASS] privacy          nothing found",
    ]
    assert d["listed"] == ["README.md", "rows/a.jsonl"]
    assert d["target"] == "o/r  (dataset, private)  2 files, 1.0KB"
    assert d["upload_gate"] == "upload gate: card matches a clean HEAD"
    assert d["last_line"].startswith("Dry run. Nothing uploaded")
    # The publisher runs the tests in shares and ends the line with the seconds they took.
    shared = GREEN.replace(
        "12 passed in 345.67s (0:05:45)",
        "12 passed, 0 skipped, all 12 collected, in 8 shares, 189 s",
    )
    assert shared != GREEN
    assert (
        rr.parse_dry_run(shared)["tests"]
        == "TESTS: PASS (12 passed, 0 skipped, all 12 collected, in 8 shares)"
    )


def test_a_green_dry_run_of_the_manifests_build_would_upload_and_nothing_less_would():
    assert rr.dry_run_verdict(_dry(), _dataset()) == []
    cases = {
        "exited 1": _dry(code=1),
        "release check": _dry(GREEN.replace("RELEASE CHECK: PASS", "RELEASE CHECK: FAIL")),
        "dataset tests": _dry(GREEN.replace("TESTS: PASS (12 passed", "TESTS: FAIL (1 failed")),
        "validator": _dry(GREEN.replace("[PASS] privacy", "[FAIL] privacy")),
        "re-scan": _dry(GREEN.replace("re-scan: [PASS]", "re-scan: [FAIL]")),
        "upload gate": _dry(
            GREEN.replace("card matches a clean HEAD", "would refuse: the working tree is dirty")
        ),
        "listed": _dry(GREEN.replace("    1.0KB  rows/a.jsonl\n", "")),
        "by hash": {**_dry(), "built_digest": "0" * 64},
    }
    for word, rec in cases.items():
        why = rr.dry_run_verdict(rec, _dataset())
        assert why and any(word in w for w in why), (word, why)
    # A run that printed nothing shows nothing.
    assert len(rr.dry_run_verdict(_dry(""), _dataset())) >= 5


def test_the_served_bytes_are_hashed_and_held_to_the_hubs_own_listing():
    blobs = {"a.md": b"same\n", "dir/b c.jsonl": b"rows\n"}
    seen = []

    def get(url):
        seen.append(url)
        return blobs[url.split("/resolve/v1/")[1].replace("%20", " ")]

    served = rr.hub_served("o/r", "v1", sorted(blobs), get)
    assert seen == [
        "https://huggingface.co/datasets/o/r/resolve/v1/a.md",
        "https://huggingface.co/datasets/o/r/resolve/v1/dir/b%20c.jsonl",
    ]
    assert served == {p: _file(b) for p, b in blobs.items()}
    listing = {
        "a.md": {"git_blob": rm.git_blob(b"same\n"), "bytes": 5, "lfs_sha256": None},
        "dir/b c.jsonl": {
            "git_blob": "0" * 40,
            "bytes": 5,
            "lfs_sha256": hashlib.sha256(b"rows\n").hexdigest(),
        },
    }
    assert rr.served_against_listing(served, listing) == []
    listing["a.md"]["git_blob"] = "1" * 40
    listing["dir/b c.jsonl"]["lfs_sha256"] = "2" * 64
    listing["gone.md"] = {"git_blob": "3" * 40, "bytes": 1, "lfs_sha256": None}
    assert rr.served_against_listing(served, listing) == ["a.md", "dir/b c.jsonl", "gone.md"]


def test_the_comparison_with_the_hub_is_by_the_bytes():
    local = {"same": _file(b"1"), "card": _file(b"new"), "new": _file(b"n")}
    served = {"same": _file(b"1"), "card": _file(b"old"), "gone": _file(b"g"), ".x": _file(b"")}
    assert rr.compare_bytes(local, served, ignore=(".x",)) == {
        "identical": ["same"],
        "changed": ["card"],
        "only_in_build": ["new"],
        "only_on_hub": ["gone"],
    }


def test_a_hub_that_does_not_answer_is_an_error_and_not_a_state():
    def down(url, headers=None):
        raise OSError("no route")

    rec = rr.hub_state({"a": _file(b"a")}, "o/r", "v1", get_json=down, get_bytes=down)
    assert rec["error"] == "OSError: no route"
    assert not {"public", "downloaded", "against_build", "tags"} & set(rec)


def test_refs_are_read_from_ls_remote_and_a_signed_tag_is_its_commit():
    refs = ["heads/main", "heads/w/one", "tags/v1", "tags/v1^{}", "tags/light", "pull/1/head"]
    text = "".join(f"{c * 40}\trefs/{ref}\n" for c, ref in zip("abcdef", refs, strict=True))
    assert rr.parse_ls_remote(text) == {
        "branches": {"main": "a" * 40, "w/one": "b" * 40},
        "tags": {"v1": "d" * 40, "light": "e" * 40},
    }


def _release(tag: str, assets: list[str]) -> dict:
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "published_at": "2026-01-01T00:00:00Z",
        "assets": [{"name": n, "size": 3, "digest": "sha256:" + "0" * 64} for n in assets],
        "body": "not kept",
    }


def test_githubs_state_names_what_holds_the_commit_and_what_is_already_released():
    text = (
        "a" * 40
        + "\trefs/heads/w\n"
        + "a" * 40
        + "\trefs/tags/v2\n"
        + "b" * 40
        + "\trefs/tags/v1\n"
    )
    sent = []

    def get(url, headers=None):
        sent.append((url, dict(headers or {})))
        if url.endswith("/releases?per_page=100"):
            return [_release("v1", ["x.tar.gz", "paper.pdf"])]
        return {"private": False, "default_branch": "main"}

    g = rr.github_state(
        "a" * 40, ["x.tar.gz", "y.tar.gz"], ls_remote=lambda url: text, get_json=get, env={}
    )
    assert g["branches_at_commit"] == ["w"] and g["tags_at_commit"] == ["v2"]
    assert g["public"] is True and g["releases_read_with_a_token"] is False
    assert [r["tag"] for r in g["releases"]] == ["v1"] and "body" not in g["releases"][0]
    assert g["tags_with_no_release"] == ["v2"]
    assert g["archives_already_released"] == ["x.tar.gz"]
    assert all("Authorization" not in h for _, h in sent)

    # A token is sent when one is set, and the file says so; its value is not in the record.
    sent.clear()
    g = rr.github_state(
        "a" * 40, [], ls_remote=lambda url: text, get_json=get, env={"GH_TOKEN": "secret-value"}
    )
    assert g["releases_read_with_a_token"] is True
    assert all(h["Authorization"] == "Bearer secret-value" for _, h in sent)
    assert "secret-value" not in json.dumps(g)


def test_a_github_that_does_not_answer_is_an_error_at_the_part_that_failed():
    def no_remote(url):
        raise OSError("could not read from remote")

    g = rr.github_state("a" * 40, [], ls_remote=no_remote, get_json=None, env={})
    assert g["error"].startswith("OSError") and "branches" not in g

    def limited(url, headers=None):
        raise OSError("HTTP Error 403: rate limit exceeded")

    g = rr.github_state("a" * 40, [], ls_remote=lambda url: "", get_json=limited, env={})
    assert g["releases_error"].startswith("OSError") and "releases" not in g
    assert g["branches"] == {} and "archives_already_released" not in g
    with pytest.raises(ValueError):
        rr.release_rows({"message": "rate limit"})
    with pytest.raises(ValueError):
        rr.release_rows([_release("v", [])] * 100)


def test_the_script_has_no_code_that_uploads_or_writes_to_a_remote():
    src = (ROOT / "scripts" / "release_rehearsal.py").read_text()
    for word in ("huggingface_hub", "upload_folder", "create_repo", "POST", "PUT", "data="):
        assert word not in src, word
    # git is asked for refs and worktrees and for nothing that sends.
    assert (
        '"ls-remote"' in src
        and '"push"' not in src
        and "--yes-upload"
        not in src.replace(
            '"uv run --group dataset python scripts/publish_dataset.py --yes-upload --public"', ""
        )
    )
    assert '"--dry-run"]' in src


# The commands, and what lies built -----------------------------------------------------


def _toy_manifest(tars: dict[str, bytes], dataset: dict[str, bytes]) -> tuple[dict, dict]:
    """A manifest of the shape scripts/release_manifest.py writes, and the bundle's files."""
    commit = "c" * 40
    files, components = {}, {}
    for name, tar in tars.items():
        archive = f"lacuna-{commit[:12]}-{name}.tar.gz"
        files[archive] = gzip.compress(tar, mtime=0)
        components[name] = {"archive": archive, "tar_sha256": hashlib.sha256(tar).hexdigest()}
    files["SHA256SUMS"] = b"sums\n"
    files["RELEASE-INDEX.json"] = b"{}\n"
    files["RELEASE-INDEX.md"] = b"index\n"
    listing = {p: _file(b) for p, b in sorted(dataset.items())}
    m = {
        "schema": rm.SCHEMA,
        "commit": commit,
        "bundle": {
            "files": {
                n: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
                for n, b in sorted(files.items())
            },
            "components": components,
        },
        "dataset": {
            "listing": listing,
            "digest": rm.digest(listing),
            "files": len(listing),
            "bytes": sum(f["bytes"] for f in listing.values()),
        },
    }
    return m, files


TOY_TARS = {"artifacts-open": b"open tar", "source": b"source tar"}
TOY_DATASET = {"README.md": b"card\n", "rows/a.jsonl": b"{}\n"}


def _lay(tmp_path: Path, files: dict[str, bytes], dataset: dict[str, bytes]) -> tuple[Path, Path]:
    release, data = tmp_path / "release", tmp_path / "dataset"
    for folder, content in ((release, files), (data, dataset)):
        for name, b in content.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(b)
    return release, data


def test_the_commands_put_each_check_where_the_rule_of_the_two_commits_lets_it_pass():
    m, _ = _toy_manifest(TOY_TARS, TOY_DATASET)
    c = rr.commands(m, {"main_holds_the_revisions_files": True, "against_build": {}}, "f" * 64)
    holder, release = c["check_at_the_holder"], c["check_at_the_release_commit"]
    # The release's own validation is asked for at the holder, where the two records are
    # the tip's; the release commit still holds an earlier release's records, so its
    # command list carries neither validate nor the checks of those records (D148, D310).
    assert holder[0] == "git checkout --detach <holder>"
    assert holder[1:] == [
        "make validate",
        "make release-manifest-check",
        "make release-rehearsal-check",
    ]
    assert release[0] == f"git checkout --detach {m['commit']}"
    assert not any(
        re.search(r"make (validate|test|release-manifest-check|release-rehearsal-check)\b", ln)
        for ln in release
    )
    assert "check" not in c
    # The build is held to the hashes the file carries, and to the holder's manifest.
    sums = m["bundle"]["files"]["SHA256SUMS"]["sha256"]
    assert f'echo "{sums}  release/SHA256SUMS" | sha256sum -c' in release
    assert f"git show <holder>:{rm.MANIFEST_PATH} > {rr.MANIFEST_COPY}" in release
    assert f'echo "{"f" * 64}  {rr.MANIFEST_COPY}" | sha256sum -c' in release
    assert release[-1] == f"uv run python scripts/release_rehearsal.py --built {rr.MANIFEST_COPY}"
    assert release.index("make release-bundle") < release.index("make dataset") < len(release) - 3
    # The manifest published beside the archives is that copy, not the release commit's own
    # file, which is of an earlier commit.
    gh = c["github_release"][-1]
    assert f" {rr.MANIFEST_COPY} " in gh and rm.MANIFEST_PATH not in gh
    assert all(f"release/{a}" in gh for a in c["archives"])
    assert c["manifest_sha256"] == "f" * 64 and c["sha256sums"] == sums
    # The copy lies where git ignores it, or the publisher would not see a clean HEAD.
    assert rr.MANIFEST_COPY.startswith("release/")
    assert "/release/" in (ROOT / ".gitignore").read_text().splitlines()
    # No line of any block uploads but the ones marked as the owner's.
    for block in ("check_at_the_holder", "check_at_the_release_commit", "login"):
        assert not any("upload" in ln or "gh release" in ln or "push" in ln for ln in c[block])


def test_built_holds_release_and_dataset_to_a_manifest_and_builds_nothing(tmp_path):
    m, files = _toy_manifest(TOY_TARS, TOY_DATASET)
    release, data = _lay(tmp_path, files, TOY_DATASET)
    assert rr.built_problems(m, release, data) == []
    # The holder's manifest copied beside the archives is not counted as a file of the bundle.
    (release / Path(rr.MANIFEST_COPY).name).write_bytes(rm.manifest_bytes(m))
    assert rr.built_problems(m, release, data) == []

    def after(change) -> list[str]:
        root = tmp_path / f"case{len(list(tmp_path.iterdir()))}"
        r, d = _lay(root, files, TOY_DATASET)
        change(r, d)
        return rr.built_problems(m, r, d)

    archive = m["bundle"]["components"]["source"]["archive"]
    assert any(
        "not the file" in w and "SHA256SUMS" in w
        for w in after(lambda r, d: (r / "SHA256SUMS").write_bytes(b"other\n"))
    )
    assert any("missing" in w and archive in w for w in after(lambda r, d: (r / archive).unlink()))
    assert any(
        "not a file of the manifest's bundle" in w
        for w in after(lambda r, d: (r / "stray.tar.gz").write_bytes(b"x"))
    )
    # The same tar under another compression is named as that, and is still a difference:
    # the archive hash the manifest carries is then not the hash of the file to upload.
    regz = after(lambda r, d: (r / archive).write_bytes(gzip.compress(b"source tar", 1, mtime=0)))
    assert len(regz) == 1 and "another zlib" in regz[0]
    other = after(lambda r, d: (r / archive).write_bytes(gzip.compress(b"another tar", mtime=0)))
    assert len(other) == 1 and "not the file the manifest names" in other[0]
    assert any(
        "dataset/README.md is not the file" in w
        for w in after(lambda r, d: (d / "README.md").write_bytes(b"another card\n"))
    )
    assert any(
        "dataset/rows/a.jsonl is missing" in w
        for w in after(lambda r, d: (d / "rows" / "a.jsonl").unlink())
    )
    assert any(
        "not a file of the manifest's dataset" in w
        for w in after(lambda r, d: (d / "extra.txt").write_bytes(b"x"))
    )
    # Nothing built is two problems, each naming the target that builds it.
    empty = rr.built_problems(m, tmp_path / "no-release", tmp_path / "no-dataset")
    assert len(empty) == 2 and "make release-bundle" in empty[0] and "make dataset" in empty[1]


def test_built_report_exits_on_a_difference_and_on_a_checkout_of_another_commit(tmp_path, capsys):
    m, files = _toy_manifest(TOY_TARS, TOY_DATASET)
    release, data = _lay(tmp_path, files, TOY_DATASET)
    path = tmp_path / "manifest.json"
    path.write_bytes(rm.manifest_bytes(m))
    # tmp_path is no git repository: there is no HEAD to compare, and the files decide.
    assert rr.built_report(path, release, data, repo=tmp_path) == 0
    out = capsys.readouterr().out
    assert hashlib.sha256(path.read_bytes()).hexdigest() in out and m["dataset"]["digest"] in out
    assert "nothing uploaded" in out
    (data / "README.md").write_bytes(b"another card\n")
    assert rr.built_report(path, release, data, repo=tmp_path) == 1
    (data / "README.md").write_bytes(TOY_DATASET["README.md"])
    # In this repository HEAD is not the toy's commit: an upload from here would carry a
    # card that names another commit than the manifest does.
    if (ROOT / ".git").exists():
        assert rr.built_report(path, release, data, repo=ROOT) == 1
        assert "the manifest names cccccccccccc" in capsys.readouterr().out
    # A file that is not a manifest is refused, not read as one.
    path.write_text(json.dumps({"schema": "lacuna-release-rehearsal/2"}))
    assert rr.built_report(path, release, data, repo=tmp_path) == 1
    assert rr.built_report(tmp_path / "absent.json", release, data, repo=tmp_path) == 1


# The committed file --------------------------------------------------------------------


def _committed() -> dict:
    return json.loads(rr.OUT.read_text())


def _manifest() -> dict:
    return json.loads(rm.OUT.read_text())


def test_the_committed_rehearsal_agrees_with_the_manifest_beside_it():
    assert rr.problems() == []
    r = _committed()
    assert r["commit"] == _manifest()["commit"]
    assert r["uploaded"] is False and r["credentials_present"]["hub"] is False


def test_check_names_what_is_wrong_with_a_rehearsal(tmp_path):
    path = tmp_path / "rehearsal.json"

    def problems_of(change) -> list[str]:
        r = _committed()
        change(r)
        path.write_bytes(rm.manifest_bytes(r))
        return rr.problems(path)

    assert problems_of(lambda r: None) == []
    assert any("uploaded" in w for w in problems_of(lambda r: r.update(uploaded=True)))
    assert any("different commits" in w for w in problems_of(lambda r: r.update(commit="0" * 40)))
    assert any("manifest" in w for w in problems_of(lambda r: r.update(manifest_sha256="0")))
    assert any(
        "would_upload" in w
        for w in problems_of(lambda r: r["dry_run"].update(tests="TESTS: FAIL (1 failed)"))
    )
    assert any(
        "comparison" in w
        for w in problems_of(lambda r: r["hub"]["against_build"].update(changed=[]))
    )
    assert any(
        "commands" in w
        for w in problems_of(lambda r: r["commands"]["github_release"].append("gh release delete"))
    )
    assert any("schema" in w for w in problems_of(lambda r: r.update(schema="other/1")))
    path.write_text(json.dumps(_committed()))
    assert any("form" in w for w in rr.problems(path))
    assert rr.problems(tmp_path / "absent.json")


# The one file the build has and the published revision does not (D236). Exactly this
# file: another, or none, fails until the page and this line say what is so.
NOT_YET_ON_THE_HUB = "docs/DATASET-CAVEATS.md"


def test_what_docs_release_md_says_of_the_rehearsal_is_what_the_file_holds():
    """The dry run was green on the manifest's build; the Hub serves it but for the card
    and the one page the build has had since D236, which nothing has uploaded."""
    r, m = _committed(), _manifest()
    d = r["dry_run"]
    assert d["would_upload"] is True and d["why_not"] == [] and d["exit_code"] == 0
    assert d["built_digest"] == m["dataset"]["digest"] and d["built_files"] == m["dataset"]["files"]
    h = r["hub"]
    assert "error" not in h and h["repo"] == rm.REPO and h["revision"] == rm.HUB_REVISION
    assert h["public"] is True and h["main_holds_the_revisions_files"] is True
    assert h["downloaded"]["not_what_the_listing_says"] == []
    assert h["against_build"]["changed"] == [rm.CARD]
    assert h["against_build"]["only_in_build"] == [NOT_YET_ON_THE_HUB]
    assert h["against_build"]["only_on_hub"] == []
    assert f"`{NOT_YET_ON_THE_HUB}`" in (ROOT / "docs" / "RELEASE.md").read_text()
    assert h["agrees_with_comparison_by_listing"] is True
    # The manifest's own comparison, by the Hub's listing, said the same of the same files.
    assert h["against_build"]["identical"] == m["hub"]["identical"]
    g = r["github"]
    assert "error" not in g and "releases_error" not in g and g["public"] is True
    assert g["tags_at_commit"] == [] and g["archives_already_released"] == []
    assert r["commands"]["dataset_files_to_delete_by_hand"] == []


def test_the_committed_commands_are_the_ones_docs_release_md_gives():
    """The page and the file name the same lines; `make validate` is the holder's."""
    c = _committed()["commands"]
    page = (ROOT / "docs" / "RELEASE.md").read_text()
    assert c["check_at_the_holder"][1:] and "make validate" in c["check_at_the_holder"]
    assert "make validate" not in c["check_at_the_release_commit"]
    generic = {
        _committed()["commit"]: "<commit>",
        c["sha256sums"]: "<sha256 of SHA256SUMS>",
        c["manifest_sha256"]: "<sha256 of the manifest>",
    }
    for block in ("check_at_the_holder", "check_at_the_release_commit"):
        for ln in c[block]:
            for word, name in generic.items():
                ln = ln.replace(word, name)
            assert ln in page, ln
    assert c["manifest_sha256"] == _committed()["manifest_sha256"]
    assert rr.MANIFEST_COPY in page
