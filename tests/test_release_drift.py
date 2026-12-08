"""Release-drift attacks, runbook and publisher guards, resilience and records (D180).

No test here uses the network. Hub/GitHub attacks must block; ordinary movement must not.
Stand-in programs and a stand-in Hub client prove the runbook and upload refusals. The
last tests hold backoff/cache/offline typing and each committed record to itself.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import types
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import publish_dataset as publish  # noqa: E402
import release_drift as rd  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402

COMMIT, HOLDER, OTHER, ELSEWHERE = "c" * 40, "d" * 40, "e" * 40, "f" * 40
HEAD, MOVED = "1" * 40, "2" * 40
CONTENT = "content-of-the-release-commit"
ARCHIVE = f"lacuna-{COMMIT[:12]}-source.tar.gz"
ARCHIVE_SHA = hashlib.sha256(b"archive").hexdigest()
RECORDS = sorted((ROOT / "tests" / "fixtures" / "release").glob("drift_*.json"))


def _file(data: bytes) -> dict:
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "git_blob": rm.git_blob(data),
    }


def _record_value(path: Path) -> dict:
    return rd.record_value_and_writer_bytes(path)[0]


FILES = {"README.md": b"card of the build\n", "rows/a.jsonl": b"{}\n"}
PUBLISHED = {**FILES, "README.md": b"card of the published\n", ".gitattributes": b"x\n"}
BUILD = {p: _file(b) for p, b in FILES.items()}
SERVED = {p: _file(b) for p, b in PUBLISHED.items()}


def _listed(served: dict) -> dict:
    """The Hub's own listing of files it serves: none of these is in LFS."""
    return {
        p: {"git_blob": f["git_blob"], "bytes": f["bytes"], "lfs_sha256": None}
        for p, f in served.items()
    }


def _manifest() -> dict:
    return {
        "commit": COMMIT,
        "content_sha256": CONTENT,
        "bundle": {
            "components": {"source": {"archive": ARCHIVE}},
            "files": {ARCHIVE: {"sha256": ARCHIVE_SHA}},
        },
        "dataset": {"listing": BUILD},
    }


def _asset(name: str, data: bytes) -> dict:
    return {
        "name": name,
        "bytes": len(data),
        "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
    }


def _hub_then() -> dict:
    diff = rr.compare_bytes(BUILD, SERVED, ignore=(".gitattributes",))
    return {
        "public": True,
        "head": HEAD,
        "tags": {"v1.0.0": "a" * 40},
        "branches": {"main": HEAD},
        "main_holds_the_revisions_files": True,
        "downloaded": {"listing": SERVED},
        "against_build": {"counts": {k: len(v) for k, v in diff.items()}, **diff},
    }


def _hub_now() -> dict:
    return {
        "revision": "v1.0.0",
        "public": True,
        "head": HEAD,
        "tags": {"v1.0.0": "a" * 40},
        "branches": {"main": HEAD},
        "listing_at_revision": _listed(SERVED),
        "listing_at_main": _listed(SERVED),
    }


def _github() -> dict:
    return {
        "public": True,
        "branches": {"main": OTHER, "work": COMMIT},
        "tags": {"v1.0.0": OTHER},
        "tags_at_commit": [],
        "releases": [{"tag": "v1.0.0", "assets": [_asset("paper.pdf", b"pdf")]}],
    }


def _content_of(sha: str) -> str | None:
    """A clone that holds the release commit, its holder and one other commit."""
    return {COMMIT: CONTENT, HOLDER: CONTENT, OTHER: "other content"}.get(sha)


def _findings(hub=None, github=None, then_hub=None, then_github=None) -> list[dict]:
    rehearsal = {"hub": then_hub or _hub_then(), "github": then_github or _github()}
    return rd.compare(_manifest(), rehearsal, hub or _hub_now(), github or _github(), _content_of)


def _blocking(findings: list[dict], where: str) -> list[str]:
    return [f["what"] for f in findings if f["blocks"] and f["where"] == where]


def test_a_public_state_that_has_not_moved_gives_no_finding():
    assert _findings() == []
    assert rd.verdict([], [_hub_now(), _github()]) == "unmoved"


# The Hub -------------------------------------------------------------------------------


def _hub_head_moved(h):
    h["head"] = h["branches"]["main"] = MOVED


def _hub_tag_moved(h):
    h["tags"]["v1.0.0"] = MOVED


def _hub_tag_deleted(h):
    h["tags"] = {}


def _hub_made_private(h):
    h["public"] = False


def _hub_revision_file_replaced(h):
    h["listing_at_revision"]["rows/a.jsonl"] = _listed({"x": _file(b"other rows\n")})["x"]


def _hub_revision_file_removed(h):
    del h["listing_at_revision"]["rows/a.jsonl"]


def _hub_main_gained_a_file(h):
    h["listing_at_main"]["rows/stale.jsonl"] = _listed({"x": _file(b"stale\n")})["x"]


def _hub_main_is_already_the_build(h):
    h["listing_at_main"] = _listed({**BUILD, ".gitattributes": SERVED[".gitattributes"]})


@pytest.mark.parametrize(
    ("attack", "says"),
    [
        (_hub_head_moved, "main was at 111111111111 and is at 222222222222"),
        (_hub_tag_moved, "tag v1.0.0 moved"),
        (_hub_tag_deleted, "tag v1.0.0 was at aaaaaaaaaaaa and is gone"),
        (_hub_made_private, "was public and is not public"),
        (_hub_revision_file_replaced, "no longer lists the files the rehearsal downloaded"),
        (_hub_revision_file_removed, "no longer lists the files the rehearsal downloaded"),
        (_hub_main_gained_a_file, "main no longer holds the files of v1.0.0"),
        (_hub_main_gained_a_file, "only_on_hub: 0 then, 1 now"),
        (_hub_main_is_already_the_build, "changed: 1 then, 0 now"),
    ],
)
def test_each_move_on_the_hub_that_a_command_depends_on_blocks(attack, says):
    hub = _hub_now()
    attack(hub)
    found = _blocking(_findings(hub=hub), "hub")
    assert any(says in what for what in found), found
    assert rd.verdict(_findings(hub=hub), [hub, _github()]) == "moved"


def test_a_new_tag_on_the_hub_is_said_and_does_not_block():
    hub = _hub_now()
    hub["tags"]["v0.9.0"] = MOVED
    found = _findings(hub=hub)
    assert [f["blocks"] for f in found] == [False] and "tag v0.9.0 is new" in found[0]["what"]


# GitHub --------------------------------------------------------------------------------


def _gh_tag_at_the_release_commit(g):
    g["tags"]["v2.0.0"] = COMMIT


def _gh_tag_at_the_holder(g):
    g["tags"]["v2.0.0"] = HOLDER


def _gh_tag_at_a_commit_the_clone_lacks(g):
    g["tags"]["v2.0.0"] = ELSEWHERE


def _gh_tag_moved_to_the_holder(g):
    g["tags"]["v1.0.0"] = HOLDER


def _gh_tag_deleted(g):
    g["tags"] = {}


def _gh_archive_name_with_other_bytes(g):
    g["releases"].append({"tag": "v2.0.0", "assets": [_asset(ARCHIVE, b"not the archive")]})


def _gh_archive_already_released(g):
    g["releases"][0]["assets"].append(_asset(ARCHIVE, b"archive"))


def _gh_asset_replaced(g):
    g["releases"][0]["assets"] = [_asset("paper.pdf", b"another pdf")]


def _gh_asset_removed(g):
    g["releases"][0]["assets"] = []


def _gh_release_deleted(g):
    g["releases"] = []


def _gh_made_private(g):
    g["public"] = False


@pytest.mark.parametrize(
    ("attack", "says"),
    [
        (_gh_tag_at_the_release_commit, "tag v2.0.0 is at the release commit"),
        (_gh_tag_at_the_holder, "holds the records of cccccccccccc and is not that commit"),
        (_gh_tag_at_a_commit_the_clone_lacks, "which this clone does not hold"),
        (_gh_tag_moved_to_the_holder, "tag v1.0.0 moved from eeeeeeeeeeee to dddddddddddd"),
        (_gh_tag_moved_to_the_holder, "holds the records of cccccccccccc"),
        (_gh_tag_deleted, "tag v1.0.0 was at eeeeeeeeeeee and is gone"),
        (_gh_archive_name_with_other_bytes, "with other bytes than the manifest's"),
        (_gh_archive_already_released, "with the manifest's bytes: this commit is released"),
        (_gh_asset_replaced, "paper.pdf was replaced by other bytes"),
        (_gh_asset_removed, "release v1.0.0 no longer has paper.pdf"),
        (_gh_release_deleted, "release v1.0.0 is gone"),
        (_gh_made_private, "visibility changed"),
    ],
)
def test_each_move_on_github_that_a_command_depends_on_blocks(attack, says):
    github = _github()
    attack(github)
    found = _blocking(_findings(github=github), "github")
    assert any(says in what for what in found), found


def test_ordinary_work_on_github_is_said_and_does_not_block():
    github = _github()
    github["branches"]["work"] = HOLDER  # the branch went on to its holder
    github["branches"]["another"] = OTHER
    github["tags"]["paper-v9"] = OTHER  # a new tag at a commit that is not a holder
    github["releases"].append({"tag": "paper-v9", "assets": [_asset("paper.pdf", b"v9")]})
    github["releases"][0]["assets"].append(_asset("notes.txt", b"notes"))
    found = _findings(github=github)
    assert found and not any(f["blocks"] for f in found), found
    said = " | ".join(f["what"] for f in found)
    for part in (
        "branch work was at cccccccccccc and is at dddddddddddd",
        "1 new branches, the first another",
        "tag paper-v9 is new",
        "release paper-v9 is new",
        "release v1.0.0 gained notes.txt",
    ):
        assert part in said, part


def test_a_tag_the_rehearsal_saw_at_the_release_commit_is_not_news():
    then = _github()
    then["tags"]["v2.0.0"] = COMMIT
    then["tags_at_commit"] = ["v2.0.0"]
    assert _findings(github=copy.deepcopy(then), then_github=then) == []


# Lookups that fail, and records of another commit --------------------------------------


def test_a_lookup_that_fails_is_unknown_and_never_unmoved():
    hub = {"error": "URLError: no route"}
    found = _findings(hub=hub)
    assert _blocking(found, "hub") == ["the Hub did not answer: URLError: no route"]
    assert rd.verdict(found, [hub, _github()]) == "unknown"
    github = {**_github(), "releases_error": "HTTPError: 403"}
    assert rd.verdict(_findings(github=github), [_hub_now(), github]) == "unknown"
    assert "GitHub did not answer: HTTPError: 403" in _blocking(_findings(github=github), "github")
    # A rehearsal whose own lookup failed has nothing to hold the present to.
    assert _blocking(_findings(then_hub={"error": "x"}), "hub")
    assert _blocking(_findings(then_github={"error": "x"}), "github")
    assert _blocking(_findings(then_github={**_github(), "releases_error": "x"}), "github")


def test_hub_now_reads_listings_and_downloads_no_file():
    asked = []
    rows = [{"type": "file", "path": "README.md", "oid": "b" * 40, "size": 3}]

    def get(url, headers=None):
        asked.append(url)
        if "/tree/" in url:
            return rows
        if url.endswith("/refs"):
            return {
                "tags": [{"name": "v1.0.0", "targetCommit": "a" * 40}],
                "branches": [{"name": "main", "targetCommit": HEAD}],
            }
        return {"private": False, "sha": HEAD, "lastModified": "t"}

    now = rd.hub_now("o/r", "v1.0.0", get)
    assert now["public"] is True and now["head"] == HEAD and now["tags"] == {"v1.0.0": "a" * 40}
    assert now["listing_at_revision"] == now["listing_at_main"] != {}
    assert not any("/resolve/" in url for url in asked)

    def down(url, headers=None):
        raise OSError("no route")

    assert rd.hub_now("o/r", "v1.0.0", down)["error"] == "OSError: no route"


def test_records_of_an_earlier_commit_block_and_so_does_a_commit_with_no_record():
    m = _manifest()
    assert rd.record_drift(m, COMMIT, [HOLDER], HOLDER) == []
    stale = rd.record_drift(m, OTHER, [], OTHER)
    assert stale[0]["blocks"] and "the records are of cccccccccccc" in stale[0]["what"]
    assert rd.record_drift(m, COMMIT, [], COMMIT)[0]["blocks"]


def test_the_script_has_no_code_that_uploads_or_writes_to_a_remote():
    src = (ROOT / "scripts" / "release_drift.py").read_text()
    for word in ("huggingface_hub", "upload_folder", "create_repo", "POST", "PUT", "data="):
        assert word not in src, word
    assert '"push"' not in src and "subprocess" not in src and "os.system" not in src
    # The runbook's upload lines come from the rehearsal's `commands`; the one word this
    # script adds to them is the guard.
    assert "--yes-upload" not in src and src.count("--expect-hub-head") == 2


# The runbook ---------------------------------------------------------------------------


def _records() -> tuple[dict, dict, str]:
    """A manifest and a rehearsal of the shapes the scripts write, for one toy commit."""
    m = _manifest()
    m["bundle"]["components"] = {
        n: {"archive": f"lacuna-{COMMIT[:12]}-{n}.tar.gz"} for n in ("artifacts-open", "source")
    }
    m["bundle"]["files"] = {
        c["archive"]: {"sha256": hashlib.sha256(c["archive"].encode()).hexdigest()}
        for c in m["bundle"]["components"].values()
    }
    m["bundle"]["files"]["SHA256SUMS"] = {"sha256": hashlib.sha256(b"sums").hexdigest()}
    m["dataset"]["digest"] = rm.digest(BUILD)
    sha = hashlib.sha256(b"the manifest").hexdigest()
    hub = {**_hub_then(), "checked_utc": "2026-01-01T00:00:00Z"}
    r = {
        "commit": COMMIT,
        "manifest_sha256": sha,
        "dry_run": {"would_upload": True},
        "hub": hub,
        "github": {**_github(), "checked_utc": "2026-01-01T00:00:01Z"},
        "commands": rr.commands(m, hub, sha),
    }
    return m, r, sha


def test_no_runbook_is_written_from_records_that_do_not_carry_a_release():
    m, r, sha = _records()
    assert rd.runbook_problems(m, r, sha, "v2.0.0", None) == []

    def why(change, tag="v2.0.0", hub_tag=None, sha=sha):
        m2, r2 = copy.deepcopy(m), copy.deepcopy(r)
        change(m2, r2)
        return " | ".join(rd.runbook_problems(m2, r2, sha, tag, hub_tag))

    assert "different commits" in why(lambda m, r: r.update(commit=OTHER))
    assert "not the one the rehearsal was read against" in why(lambda m, r: None, sha="0" * 64)
    assert "no dry run that would upload" in why(lambda m, r: r["dry_run"].update(would_upload=0))
    assert "no dry run that would upload" in why(lambda m, r: r.pop("dry_run"))
    assert "no answer from the Hub" in why(lambda m, r: r.update(hub={"error": "x"}))
    assert "not a commit id" in why(lambda m, r: r["hub"].update(head=None))
    assert "no answer from GitHub" in why(lambda m, r: r["github"].update(releases_error="x"))
    assert "already attached" in why(
        lambda m, r: r["github"].update(archives_already_released=["a"])
    )
    assert "already has a tag" in why(lambda m, r: r["github"].update(tags_at_commit=["v2"]))
    # A tag that exists, and names that would be more than a name in a shell.
    assert "tag v1.0.0 exists on GitHub" in why(lambda m, r: None, tag="v1.0.0")
    for bad in ("v2; rm -rf x", "$(id)", "-f", "v2 x", "", "a..b", "v2.lock", "`id`", "v2\nx"):
        assert "is not a tag name" in why(lambda m, r: None, tag=bad), bad

    # When main has no tag of its state, the state is tagged first, under a new name.
    def untagged(m, r):
        r["commands"]["dataset_current_state_is_the_tagged_revision"] = False

    assert "give --hub-tag" in why(untagged)
    assert "not a new tag name" in why(untagged, hub_tag="v1.0.0")
    assert why(untagged, hub_tag="before-v2") == ""


def test_the_runbook_is_the_rehearsals_commands_with_the_hubs_head_on_the_upload():
    m, r, _ = _records()
    text = rd.runbook(m, r, HOLDER, "v2.0.0", None)
    c = r["commands"]
    for line in c["check_at_the_holder"] + c["check_at_the_release_commit"] + c["github_release"]:
        want = line.replace("<holder>", HOLDER).replace("<tag>", "v2.0.0")
        assert f"  {want}\n" in text, want
    assert "<" not in text.replace("PUBLISH:-}", "")  # no placeholder is left
    upload = [ln.strip() for ln in text.splitlines() if "--yes-upload" in ln]
    assert upload == [f"{c['dataset'][-1]} --expect-hub-head {HEAD}"]
    # main holds the tagged revision here, so no tag is made on the Hub.
    assert "hf repos tag create" not in text
    # Every line that sends comes after the guard and the check of HEAD, in its stage.
    for stage, sends in (
        ("dataset", "--yes-upload"),
        ("github", "git push"),
        ("github", "gh release"),
    ):
        body = text.split(f"\n{stage})\n")[1].split(";;")[0]
        assert sends in body
        assert body.index("publish_guard") < body.index("at_release_commit") < body.index(sends)
    check = text.split("\ncheck)\n")[1].split(";;")[0]
    for word in ("--yes-upload", "git push", "gh release", "git tag", "hf repos"):
        assert word not in check, word
    assert check.index("make release-drift") < check.index(f"git checkout --detach {COMMIT}")

    # With no tag of main's state, the state is tagged before the upload, and files the
    # build does not have are named, since the publisher removes none.
    r["commands"]["dataset_current_state_is_the_tagged_revision"] = False
    r["commands"]["dataset_files_to_delete_by_hand"] = ["rows/stale.jsonl"]
    text = rd.runbook(m, r, HOLDER, "v2.0.0", "before-v2")
    body = text.split("\ndataset)\n")[1].split(";;")[0]
    assert body.index("hf repos tag create") < body.index("--yes-upload")
    assert "before-v2 --repo-type dataset" in body and "#   rows/stale.jsonl" in text


needs_sh = pytest.mark.skipif(shutil.which("sh") is None, reason="no sh on this machine")


def _stage(
    tmp_path: Path,
    stage: list[str],
    head: str = COMMIT,
    env: dict | None = None,
    failing: str | None = None,
):
    """Run the runbook with stand-ins for every program it names; return what was called."""
    m, r, _ = _records()
    script = tmp_path / "PUBLISH.sh"
    script.write_text(rd.runbook(m, r, HOLDER, "v2.0.0", None))
    bin_, log = tmp_path / "bin", tmp_path / "called.log"
    bin_.mkdir(exist_ok=True)
    (tmp_path / "release").mkdir(exist_ok=True)
    log.unlink(missing_ok=True)
    for name in ("git", "make", "uv", "gh", "sha256sum"):
        body = f'#!/bin/sh\necho "{name} $*" >> "{log}"\n'
        if name == "git":
            body += f'if [ "$1" = rev-parse ]; then echo {head}; fi\n'
        (bin_ / name).write_text(body + ("exit 1\n" if name == failing else ""))
        (bin_ / name).chmod(stat.S_IRWXU)
    sh = shutil.which("sh")
    keep = {"PATH": f"{bin_}{os.pathsep}{Path(sh).parent}", **(env or {})}
    done = subprocess.run(
        [sh, str(script), *stage], cwd=tmp_path, env=keep, capture_output=True, text=True
    )
    return done, log.read_text().splitlines() if log.exists() else []


@needs_sh
def test_the_runbook_sends_nothing_without_the_publishers_word_or_at_another_commit(tmp_path):
    m, r, _ = _records()
    script = tmp_path / "PUBLISH.sh"
    script.write_text(rd.runbook(m, r, HOLDER, "v2.0.0", None))
    assert subprocess.run([shutil.which("sh"), "-n", str(script)]).returncode == 0

    done, called = _stage(tmp_path, [])
    assert done.returncode == 2 and called == [] and "usage" in done.stderr
    for stage in ("dataset", "github"):
        # No word, and a word that is another commit's.
        for env in ({}, {"LACUNA_PUBLISH": "yes"}, {"LACUNA_PUBLISH": OTHER[:12]}):
            done, called = _stage(tmp_path, [stage], env=env)
            assert done.returncode == 2 and called == [], (stage, env, called)
            assert "nothing was run" in done.stderr
        # The word, at a commit that is not the release commit (the holder, say).
        done, called = _stage(tmp_path, [stage], head=HOLDER, env={"LACUNA_PUBLISH": COMMIT[:12]})
        assert done.returncode == 1 and called == ["git rev-parse HEAD"], called


@needs_sh
def test_the_runbooks_stages_call_what_the_rehearsal_names_in_its_order(tmp_path):
    word = {"LACUNA_PUBLISH": COMMIT[:12]}
    built = "uv run python scripts/release_rehearsal.py --built release/manifest.json"
    done, called = _stage(tmp_path, ["dataset"], env=word)
    assert done.returncode == 0, done.stderr
    assert called == [
        "git rev-parse HEAD",
        built,
        "uv run --group dataset python scripts/publish_dataset.py --yes-upload --public "
        f"--expect-hub-head {HEAD}",
    ]
    done, called = _stage(tmp_path, ["github"], env=word)
    assert done.returncode == 0, done.stderr
    assert called[:4] == [
        "git rev-parse HEAD",
        built,
        f"git tag -s v2.0.0 {COMMIT}",
        "git push origin v2.0.0",
    ]
    assert len(called) == 5 and called[4].startswith("gh release create v2.0.0 release/lacuna-")
    assert called[4].endswith("--notes-file release/RELEASE-INDEX.md --verify-tag")

    # The check stage needs no word and calls nothing that sends.
    done, called = _stage(tmp_path, ["check"])
    assert done.returncode == 0, done.stderr
    assert called[:5] == [
        f"git checkout --detach {HOLDER}",
        "make validate",
        "make release-manifest-check",
        "make release-rehearsal-check",
        "make release-drift",
    ]
    assert f"git checkout --detach {COMMIT}" in called and called[-1] == built
    assert not any(
        c.startswith(("gh ", "git push", "git tag")) or "--yes-upload" in c for c in called
    )


@needs_sh
def test_a_stage_stops_at_the_first_command_that_fails(tmp_path):
    done, called = _stage(tmp_path, ["check"], failing="make")
    assert done.returncode != 0
    assert called == [f"git checkout --detach {HOLDER}", "make validate"]
    # The same in a stage that sends: the tag that cannot be made is not pushed.
    done, called = _stage(tmp_path, ["github"], env={"LACUNA_PUBLISH": COMMIT[:12]}, failing="uv")
    assert done.returncode != 0 and called[0] == "git rev-parse HEAD" and len(called) == 2


# The publisher's upload ----------------------------------------------------------------


class _Hub:
    """A stand-in for huggingface_hub.HfApi that keeps what it was asked."""

    calls: list[tuple]
    private = False
    sha = HEAD
    moves_before_the_commit = False

    def __init__(self):
        type(self).calls.append(("HfApi",))

    def create_repo(self, repo, **kw):
        self.calls.append(("create_repo", repo, kw))

    def dataset_info(self, repo):
        self.calls.append(("dataset_info", repo))
        return types.SimpleNamespace(private=self.private, sha=self.sha)

    def upload_folder(self, **kw):
        self.calls.append(("upload_folder", kw))
        # As the Hub does: a commit whose parent is not the head is refused.
        head = MOVED if self.moves_before_the_commit else self.sha
        if kw.get("parent_commit") not in (None, head):
            raise RuntimeError("412 Precondition Failed: parent commit is not the head")


@pytest.fixture()
def hub(monkeypatch):
    class Fake(_Hub):
        calls = []

    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(HfApi=Fake))
    return Fake


def _sent(hub) -> list[dict]:
    return [c[1] for c in hub.calls if c[0] == "upload_folder"]


def test_an_upload_names_the_head_it_was_rehearsed_against_and_the_hub_holds_it_to_it(
    hub, tmp_path
):
    publish.upload("o/r", tmp_path, False, "abc1234", expect_head=HEAD)
    assert [c[0] for c in hub.calls] == ["HfApi", "create_repo", "dataset_info", "upload_folder"]
    assert _sent(hub)[0]["parent_commit"] == HEAD and _sent(hub)[0]["repo_type"] == "dataset"
    assert _sent(hub)[0]["folder_path"] == str(tmp_path)

    # The Hub has moved since the rehearsal: refused here, with nothing sent.
    hub.calls.clear()
    hub.sha = MOVED
    with pytest.raises(SystemExit, match="the Hub has moved since it was read"):
        publish.upload("o/r", tmp_path, False, "abc1234", expect_head=HEAD)
    assert _sent(hub) == []

    # It moves between the reading and the sending: the Hub refuses the commit, since it
    # was sent with its parent named.
    hub.calls.clear()
    hub.sha, hub.moves_before_the_commit = HEAD, True
    with pytest.raises(RuntimeError, match="parent commit is not the head"):
        publish.upload("o/r", tmp_path, False, "abc1234", expect_head=HEAD)


def test_an_upload_with_no_expected_head_is_sent_as_before(hub, tmp_path):
    hub.private = True
    publish.upload("o/r", tmp_path, True, "abc1234")
    assert "parent_commit" not in _sent(hub)[0]
    assert _sent(hub)[0]["commit_message"] == "lacuna capture histories from commit abc1234"


def test_an_upload_is_refused_when_the_repo_is_not_as_visible_as_asked(hub, tmp_path):
    # Asked for private, and the repo that exists is public: nothing is sent.
    with pytest.raises(SystemExit, match="o/r is public; refusing to upload"):
        publish.upload("o/r", tmp_path, True, "abc1234", expect_head=HEAD)
    hub.private = True
    with pytest.raises(SystemExit, match="o/r is private; refusing to upload"):
        publish.upload("o/r", tmp_path, False, "abc1234")
    assert _sent(hub) == []
    assert [c[2]["exist_ok"] for c in hub.calls if c[0] == "create_repo"] == [True, True]


def test_the_expected_head_is_a_whole_commit_id_and_belongs_to_an_upload(capsys):
    a = publish.parse_args(["--yes-upload", "--public", "--expect-hub-head", HEAD])
    assert a.expect_hub_head == HEAD and not a.dry_run and not a.private
    assert publish.parse_args([]).expect_hub_head is None
    for argv in (
        ["--expect-hub-head", HEAD],  # a dry run reads no Hub
        ["--dry-run", "--expect-hub-head", HEAD],
        ["--yes-upload", "--expect-hub-head", "main"],
        ["--yes-upload", "--expect-hub-head", HEAD[:12]],
        ["--yes-upload", "--expect-hub-head", HEAD.upper().replace("1", "A")],
    ):
        with pytest.raises(SystemExit):
            publish.parse_args(argv)
    capsys.readouterr()


def _green_publisher(monkeypatch, tmp_path, card: str, head: str):
    """The publisher with every check before the upload passing, and none of them run."""
    (tmp_path / "README.md").write_text("card\n")
    monkeypatch.setattr(publish, "run_tests", lambda: (True, "stand-in"))
    monkeypatch.setattr(publish, "validate", lambda folder: [])
    monkeypatch.setattr(publish, "report", lambda results: True)
    monkeypatch.setattr(publish, "check_privacy", lambda folder: ("privacy", True, "clean"))
    monkeypatch.setattr(publish, "card_commit", lambda folder: card)
    monkeypatch.setattr(publish, "git_commit", lambda: head)


def test_the_publisher_sends_only_a_card_of_a_clean_head_and_passes_the_head_on(
    hub, monkeypatch, tmp_path, capsys
):
    argv = ["--yes-upload", "--public", "--dataset-dir", str(tmp_path), "--expect-hub-head", HEAD]
    # A card built from an earlier commit, a stale build: refused, and the Hub is not asked.
    _green_publisher(monkeypatch, tmp_path, "abc1234", "def5678")
    assert publish.main(argv) == 1 and hub.calls == []
    _green_publisher(monkeypatch, tmp_path, "abc1234", "abc1234-dirty")
    assert publish.main(argv) == 1 and hub.calls == []
    # A privacy scan that fails on the bytes about to leave: the same.
    _green_publisher(monkeypatch, tmp_path, "abc1234", "abc1234")
    monkeypatch.setattr(publish, "check_privacy", lambda folder: ("privacy", False, "a key"))
    assert publish.main(argv) == 1 and hub.calls == []
    # A dry run of a green build asks the Hub nothing either.
    _green_publisher(monkeypatch, tmp_path, "abc1234", "abc1234")
    assert publish.main(["--dry-run", "--dataset-dir", str(tmp_path)]) == 0 and hub.calls == []
    # Green, and asked to upload: one commit, with the expected head as its parent.
    assert publish.main(argv) == 0
    assert [s["parent_commit"] for s in _sent(hub)] == [HEAD]
    assert "uploaded 1 files" in capsys.readouterr().out


# Rate limits, cache and degraded evidence -----------------------------------------------


def _http_error(code=403, retry="2", remaining="0") -> urllib.error.HTTPError:
    headers = Message()
    if retry is not None:
        headers["Retry-After"] = retry
    if remaining is not None:
        headers["x-ratelimit-remaining"] = remaining
    return urllib.error.HTTPError("https://api.github.test", code, "limited", headers, None)


def test_rate_limit_backoff_retries_within_its_budget_and_counts_every_attempt():
    calls, sleeps = [], []

    def get(url, headers=None):
        calls.append(url)
        if len(calls) == 1:
            raise _http_error()
        return {"ok": True}

    backoff = rd.BackoffJSON(get, max_sleep=5.0, sleeper=sleeps.append)
    assert backoff("https://api.github.test/x") == {"ok": True}
    assert calls == ["https://api.github.test/x"] * 2 and sleeps == [2.0]
    assert backoff.report() == {
        "http_attempts": 2,
        "rate_limit_retries": 1,
        "slept_seconds": 2.0,
    }

    plain = rd.BackoffJSON(
        lambda url, headers=None: (_ for _ in ()).throw(_http_error(retry=None, remaining=None)),
        sleeper=sleeps.append,
    )
    with pytest.raises(urllib.error.HTTPError):
        plain("https://api.github.test/x")
    assert plain.report()["rate_limit_retries"] == 0  # a plain 403 is not retried

    sleeps.clear()
    capped = rd.BackoffJSON(
        lambda url, headers=None: (_ for _ in ()).throw(_http_error(retry="10")),
        max_sleep=3.0,
        sleeper=sleeps.append,
    )
    with pytest.raises(urllib.error.HTTPError):
        capped("https://api.github.test/x")
    assert sleeps == [3.0]  # the server's longer delay is capped, not obeyed unboundedly
    reset = _http_error(retry=None)
    reset.headers["x-ratelimit-reset"] = "100"
    assert rd.rate_limit_delay(reset, now=95.0) == 5.0


def test_a_live_answer_is_cached_and_a_cached_answer_is_only_degraded_evidence(tmp_path):
    path, key = tmp_path / "cache.json", rd.cache_key({"context": "one"})
    backoff = rd.BackoffJSON(lambda url, headers=None: {}, sleeper=lambda seconds: None)
    live = {"checked_utc": "then", "public": True, "releases": []}
    state = rd.state_with_cache("github", key, lambda: live, path, False, backoff)
    assert state["evidence"]["type"] == rd.EVIDENCE_LIVE and path.exists()
    assert rd.verdict([], [state]) == "unmoved"

    failed = {"checked_utc": "now", "releases_error": "HTTPError: 403 rate limit"}
    cached = rd.state_with_cache("github", key, lambda: failed, path, False, backoff)
    assert cached["public"] is True and "releases_error" not in cached
    evidence = cached["evidence"]
    assert evidence["type"] == rd.EVIDENCE_CACHED and evidence["current"] is False
    assert evidence["observed_utc"] == "then" and "403" in evidence["live_error"]
    assert rd.verdict([], [cached]) == "degraded"  # never a pass

    offline = rd.state_with_cache("github", key, lambda: failed, path, True, backoff)
    assert offline["evidence"]["type"] == rd.EVIDENCE_CACHED
    assert rd.verdict([], [offline]) == "degraded"
    miss = rd.state_with_cache(
        "github", rd.cache_key({"context": "two"}), lambda: failed, path, True, backoff
    )
    assert miss["evidence"]["type"] == rd.EVIDENCE_UNAVAILABLE and "error" in miss
    assert rd.verdict([], [miss]) == "unknown"
    path.write_text('{"schema":"lacuna-release-drift-cache/1","states":{"github":"corrupt"}}')
    corrupt = rd.state_with_cache("github", key, lambda: failed, path, True, backoff)
    assert corrupt["evidence"]["type"] == rd.EVIDENCE_UNAVAILABLE
    assert rd.verdict([], [corrupt]) == "unknown"  # a corrupt cache is absence, not evidence


def test_findings_from_degraded_evidence_are_typed_and_an_empty_comparison_is_not_unmoved():
    github = _github()
    github["evidence"] = {"type": rd.EVIDENCE_CACHED, "current": False}
    assert _findings(github=github) == []
    assert rd.verdict([], [github]) == "degraded"

    moved = copy.deepcopy(github)
    moved["public"] = False
    found = _findings(github=moved)
    assert found[0]["blocks"] and "visibility changed" in found[0]["what"]
    assert found[0]["evidence"] == {"type": rd.EVIDENCE_CACHED, "current": False}
    assert rd.verdict(found, [moved]) == "degraded"


def test_cache_and_backoff_arguments_refuse_incoherent_use(monkeypatch):
    with pytest.raises(SystemExit):
        rd.main(["--offline", "--no-cache"])
    with pytest.raises(SystemExit):
        rd.main(["--backoff-seconds", "-1"])

    seen = {}

    def fake_read(repo, **kwargs):
        seen.update(kwargs)
        evidence = {"type": rd.EVIDENCE_UNAVAILABLE, "current": False, "degraded": True}
        return {
            "findings": [],
            "blocking": 0,
            "verdict": "degraded",
            "commit": COMMIT,
            "hub": {"evidence": evidence},
            "github": {"evidence": evidence},
        }

    monkeypatch.setattr(rd, "read", fake_read)
    assert rd.main(["--offline", "--cache", "c.json", "--backoff-seconds", "0.5"]) == 2
    assert seen == {
        "cache_path": Path("c.json"),
        "offline": True,
        "backoff_seconds": 0.5,
        "use_cache": True,
    }


# The committed record ------------------------------------------------------------------


def test_a_record_of_a_live_reading_is_committed():
    assert RECORDS, "no record under tests/fixtures/release"


@pytest.mark.parametrize("path", RECORDS, ids=lambda p: p.name)
def test_a_committed_record_says_what_its_stored_states_give(path: Path):
    d = _record_value(path)
    assert d["uploaded"] is False and d["credentials_present"]["hub"] is False
    assert d["verdict"] in ("unmoved", "moved")  # a lookup that failed is not committed
    assert "error" not in d["hub"] and "releases_error" not in d["github"]
    if shutil.which("git") is None or not rm._has_commit(ROOT, d["head"]):
        pytest.skip("this clone does not hold the commit the record was read at")
    assert rd.record_problems(path) == []


@pytest.mark.parametrize("path", RECORDS[:1], ids=lambda p: p.name)
def test_a_record_whose_findings_or_states_were_edited_is_refused(path: Path, tmp_path):
    d = _record_value(path)
    if shutil.which("git") is None or not rm._has_commit(ROOT, d["head"]):
        pytest.skip("this clone does not hold the commit the record was read at")

    def why(change) -> str:
        e = copy.deepcopy(d)
        change(e)
        out = tmp_path / "edited.json"
        out.write_bytes(rm.manifest_bytes(e))
        return " | ".join(rd.record_problems(out))

    assert why(lambda e: None) == ""
    assert "`uploaded` is not false" in why(lambda e: e.update(uploaded=True))
    assert "the verdict is not" in why(lambda e: e.update(verdict="moved"))
    assert "`blocking` is not the count" in why(lambda e: e.update(blocking=7))
    # The Hub's head changed in the stored state and no finding added: a state that
    # moved, written as one that did not.
    assert "the findings are not what the stored states" in why(
        lambda e: e["hub"].update(head=MOVED)
    )
    assert "the findings are not what the stored states" in why(lambda e: e["findings"].clear())
    assert "not the ones the file names by hash" in why(lambda e: e.update(rehearsal_sha256="0"))
    out = tmp_path / "loose.json"
    out.write_text(json.dumps(d))
    assert "not in the form artifacts are written in" in " | ".join(rd.record_problems(out))


def test_the_runbook_of_the_committed_records_is_written_at_their_holder_and_nowhere_else(
    tmp_path, capsys
):
    if not RECORDS or shutil.which("git") is None:
        pytest.skip("no record, or no git")
    d = _record_value(RECORDS[0])
    holder, commit = d["head"], d["commit"]
    if not rm._has_commit(ROOT, holder):
        pytest.skip("this clone does not hold the holder the record was read at")
    out = tmp_path / "PUBLISH.sh"
    assert rd.write_runbook(ROOT, out, "v9.9.9", None, holder) == 0
    text = out.read_text()
    assert f"# Release commit {commit}" in text and f"git checkout --detach {holder}" in text
    assert f"--expect-hub-head {d['hub']['head']}" in text
    assert f"git tag -s v9.9.9 {commit}" in text
    # The release commit holds the records of an earlier commit: no runbook from there.
    out.unlink()
    assert rd.write_runbook(ROOT, out, "v9.9.9", None, commit) == 1 and not out.exists()
    # A tag that GitHub already has.
    taken = sorted(d["github"]["tags"])[0]
    assert rd.write_runbook(ROOT, out, taken, None, holder) == 1 and not out.exists()
    assert "no runbook written" in capsys.readouterr().err
