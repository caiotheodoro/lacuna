"""What moves between two holders is read from git, and a stale holder is refused.

`scripts/release_movement.py` (D190). Every archive of the bundle carries the release
commit's id and time, so every hash moves when the holder is made again; these tests hold
the script to telling a change of content from a change of label, and to refusing records
that were copied from the last holder, made at another commit, edited in part, or read
from the public state at another time. The toys are small git repositories with a real
bundle (scripts/release_bundle.py packs them) and a made-up dataset listing; nothing here
builds a dataset or reads the network. The last tests read this checkout and its history.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_movement as mv  # noqa: E402
import release_rehearsal as rr  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

CHAIN = ROOT / "tests" / "fixtures" / "release" / "holder_chain_7e63ea4.json"
# The same record made later, through the holder of the wave-8 tree (D211).
CHAIN_LATER = CHAIN.with_name("holder_chain_2e8523e.json")
T0 = 1_800_000_000
FILES = {
    "README.md": "readme\n",
    "LICENSE": "licence\n",
    "docs/PRE-REGISTRATION.md": "registered\n",
    "docs/DECISIONS.md": "D1\n",
    "artifacts/x.json": '{"x": 1}\n',
    "MEASUREMENT_CARD.json": "{}\n",
    "paper/p.tex": "paper\n",
    "scripts/build_dataset.py": "pass\n",
    "tests/test_a.py": "pass\n",
}


def _utc(t: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _file(data: bytes) -> dict:
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "git_blob": rm.git_blob(data),
    }


def _served(listing: dict) -> dict:
    """What the Hub serves in the toy: the build's files, under a card of its own."""
    return {**listing, rm.CARD: _file(b"the published card\n")}


class Toy:
    """A repository whose commits are a minute apart, and the records of its commits."""

    def __init__(self, path: Path):
        self.repo, self.now = path, T0
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit(FILES)

    def git(self, *args: str) -> str:
        when = f"{self.now} +0000"
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_DATE": when,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        }
        r = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return r.stdout.strip()

    def commit(self, files: dict[str, str | bytes], message: str = "work") -> str:
        self.now += 60
        for rel, data in files.items():
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data if isinstance(data, bytes) else data.encode())
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def manifest(self, commit: str, at: int | None = None) -> dict:
        """The real bundle of the commit, and a dataset that copies artifacts/x.json."""
        index, archives = rb.plan(self.repo, commit)
        x = rb._git(self.repo, "cat-file", "blob", f"{commit}:artifacts/x.json")
        listing = {
            "README.md": _file(f"card of {commit}\n".encode()),
            "results/x.json": _file(x),
            "runs.jsonl": _file(b"{}\n"),
        }
        hub = rr.compare_bytes(listing, _served(listing), ignore=(".gitattributes",))
        return {
            "schema": rm.SCHEMA,
            "commit": commit,
            "content_sha256": rm.content_digest(self.repo, commit),
            "tree": index["tree"],
            "source_date_epoch": index["source_date_epoch"],
            "builds_compared": 2,
            "uploaded": False,
            "hub_credentials_present": False,
            "bundle": rm.bundle_record(index, archives),
            "dataset": {
                "listing": listing,
                "digest": rm.digest(listing),
                "digest_without_card": rm.digest(
                    {p: f for p, f in listing.items() if p != rm.CARD}
                ),
                "files": len(listing),
            },
            "hub": {
                **hub,
                "checked_utc": _utc(at or self.now + 10),
            },
        }

    def rehearsal(self, manifest: dict, at: int | None = None) -> dict:
        commit, at = manifest["commit"], at or self.now + 20
        sha = hashlib.sha256(rm.manifest_bytes(manifest)).hexdigest()
        d = {
            "exit_code": 0,
            "release_check": "RELEASE CHECK: PASS",
            "tests": "TESTS: PASS (3 passed, 0 skipped, all 3 collected, in 1 shares)",
            "validation": ["[PASS] files"],
            "card": f"card built from lacuna commit {commit[:7]}; HEAD is {commit[:7]}",
            "listed": sorted(manifest["dataset"]["listing"]),
            "rescan": "pre-upload re-scan: [PASS] nothing found",
            "upload_gate": "upload gate: card matches a clean HEAD",
            "built_digest": manifest["dataset"]["digest"],
        }
        d["why_not"] = rr.dry_run_verdict(d, manifest["dataset"])
        d["would_upload"] = not d["why_not"]
        served = _served(manifest["dataset"]["listing"])
        diff = rr.compare_bytes(manifest["dataset"]["listing"], served, ignore=(".gitattributes",))
        hub = {
            "checked_utc": _utc(at),
            "downloaded": {"listing": served, "digest": rm.digest(served), "files": len(served)},
            "against_build": {"counts": {k: len(v) for k, v in diff.items()}, **diff},
            "agrees_with_comparison_by_listing": True,
        }
        return {
            "schema": rr.SCHEMA,
            "commit": commit,
            "manifest_sha256": sha,
            "uploaded": False,
            "dry_run": d,
            "hub": hub,
            "github": {
                "checked_utc": _utc(at + 1),
                "branches": {"main": commit, "old": "0" * 40},
                "tags": {"v0": "1" * 40},
                "branches_at_commit": ["main"],
                "tags_at_commit": [],
                "releases": [{"tag": "v0", "assets": [{"name": "lacuna-old-source.tar.gz"}]}],
                "archives_already_released": [],
            },
            "commands": rr.commands(manifest, hub, sha),
        }

    def hold(self, manifest: dict | None = None, rehearsal: dict | None = None) -> str:
        """Commit records as a holder: of the commit HEAD releases, unless given."""
        if manifest is None:
            manifest = self.manifest(rh.release_commit(self.repo))
        if rehearsal is None:
            rehearsal = self.rehearsal(manifest)
        return self.commit(
            {
                rm.RECORD_PATHS[0]: rm.manifest_bytes(manifest),
                rm.RECORD_PATHS[1]: rm.manifest_bytes(rehearsal),
            },
            "records",
        )


@pytest.fixture()
def toy(tmp_path: Path) -> Toy:
    """A release commit and its holder, then one commit of work that moves the paper alone."""
    t = Toy(tmp_path / "toy")
    t.hold()
    t.commit({"paper/p.tex": "paper, revised\n"})
    return t


def _problems(t: Toy) -> str:
    return "\n".join(mv.holder_report(t.repo)["problems"])


# What moves ------------------------------------------------------------------------------


def test_an_honest_holder_passes_and_content_is_told_from_label(toy: Toy):
    first = rh.release_commit(toy.repo, "HEAD~1")
    commit = rh.head_of(toy.repo)
    toy.hold()
    rep = mv.holder_report(toy.repo)
    assert rep["problems"] == [] and rep["holder"] is True
    assert (rep["commit"], rep["previous"], rep["previous_is"]) == (commit, first, "ancestor")
    moved = {n: c["moved"] for n, c in rep["components"].items()}
    assert moved == {
        "source": "content",
        "paper-source": "content",
        "artifacts": "label",
        "artifacts-open": "label",
        "registrations": "label",
    }
    assert rep["components"]["paper-source"]["paths"] == ["paper/p.tex"]
    assert rep["components"]["source"]["changed"] == 1
    assert rep["dataset"]["moved"] == [rm.CARD] and rep["dataset"]["card_only"] is True
    # Every hash of the bundle moved all the same: that is what a reader of two manifests sees.
    old = mv.record_at(toy.repo, commit, rm.RECORD_PATHS[0])[0]["bundle"]["components"]
    new = mv.record_at(toy.repo, "HEAD", rm.RECORD_PATHS[0])[0]["bundle"]["components"]
    assert all(old[n]["tar_sha256"] != new[n]["tar_sha256"] for n in new)
    assert all(old[n]["sha256"] != new[n]["sha256"] for n in new)


def test_a_commit_with_no_holder_is_told_what_will_move_and_the_old_manifest_is_held(toy: Toy):
    rep = mv.holder_report(toy.repo)
    assert rep["holder"] is False and rep["problems"] == []
    assert rep["components"]["paper-source"]["moved"] == "content"
    assert rep["components"]["artifacts-open"]["moved"] == "label"
    assert rep["files_moved"] == 1 and rep["dataset_expected"] == "the card alone"
    said: list[str] = []
    mv.say_report(rep, said.append)
    text = "\n".join(said)
    assert "this commit has no holder" in text and "paper/p.tex" in text
    toy.commit({"artifacts/x.json": '{"x": 2}\n'})
    rep = mv.holder_report(toy.repo)
    assert rep["components"]["artifacts-open"]["moved"] == "content"
    assert rep["dataset_expected"].startswith("the card, and")


def test_an_earlier_manifest_that_misstates_a_tar_fails_the_label_check(tmp_path: Path):
    t = Toy(tmp_path / "toy")
    m = t.manifest(rh.head_of(t.repo))
    m["bundle"]["components"]["registrations"]["tar_sha256"] = "0" * 64
    t.hold(m)
    t.commit({"paper/p.tex": "paper, revised\n"})
    why = "\n".join(mv.holder_report(t.repo)["problems"])
    assert "registrations: no member moved" in why
    assert "earlier manifest: registrations: `tar_sha256` is not the tar" in why


def test_a_frozen_file_that_moved_is_named_before_and_after_the_holder(toy: Toy):
    toy.commit({"docs/PRE-REGISTRATION.md": "registered, edited\n"})
    assert "frozen file docs/PRE-REGISTRATION.md is not the file" in _problems(toy)
    toy.hold()
    assert "frozen file docs/PRE-REGISTRATION.md is not the file" in _problems(toy)


# A stale holder --------------------------------------------------------------------------


def _relabelled(old: dict, t: Toy, commit: str) -> dict:
    """The last holder's manifest with the new commit's id written over it, as a copy would."""
    m = copy.deepcopy(old)
    m["commit"], m["content_sha256"] = commit, rm.content_digest(t.repo, commit)
    c = rb.read_commit(t.repo, commit)
    m["tree"], m["source_date_epoch"] = c["tree"], c["epoch"]
    m["hub"]["checked_utc"] = _utc(t.now + 10)
    return m


def _renamed(m: dict, was: str, commit: str) -> dict:
    """The archives of a copied manifest named for the new commit, with the old hashes."""
    text = json.dumps(m).replace(f"lacuna-{was[:12]}-", f"lacuna-{commit[:12]}-")
    return json.loads(text)


def test_records_copied_from_the_last_holder_pass_the_tip_check_and_fail_here(toy: Toy):
    was, commit = rh.release_commit(toy.repo, "HEAD~1"), rh.head_of(toy.repo)
    old = mv.record_at(toy.repo, commit, rm.RECORD_PATHS[0])[0]
    m = _relabelled(old, toy, commit)
    toy.hold(m, toy.rehearsal(m))
    # What `make validate` held the tip to before this script: all of it passes.
    path = toy.repo / rm.RECORD_PATHS[0]
    assert rm.all_tip_problems(path, toy.repo) == []
    assert rr.problems(toy.repo / rm.RECORD_PATHS[1], path) == []
    why = _problems(toy)
    assert "archives of the earlier commit are listed" in why
    assert "the bundle recorded is stale" in why
    assert "the dataset's digest is the earlier commit's" in why
    assert f"the archive is lacuna-{was[:12]}-source.tar.gz" in why


def test_a_copy_with_its_archives_renamed_fails_on_the_tars(toy: Toy):
    was, commit = rh.release_commit(toy.repo, "HEAD~1"), rh.head_of(toy.repo)
    old = mv.record_at(toy.repo, commit, rm.RECORD_PATHS[0])[0]
    m = _renamed(_relabelled(old, toy, commit), was, commit)
    toy.hold(m, toy.rehearsal(m))
    assert rm.all_tip_problems(toy.repo / rm.RECORD_PATHS[0], toy.repo) == []
    why = _problems(toy)
    assert "archives of the earlier commit" not in why
    for name in rb.COMPONENTS:
        assert f"{name}: `tar_sha256` is not the tar commit {commit[:12]} packs" in why
        assert f"{name}: `tar_sha256` is the earlier commit's" in why


def test_a_bundle_of_this_commit_with_the_last_dataset_is_refused(toy: Toy):
    commit = rh.head_of(toy.repo)
    old = mv.record_at(toy.repo, commit, rm.RECORD_PATHS[0])[0]
    m = toy.manifest(commit)
    m["dataset"] = old["dataset"]
    toy.hold(m, toy.rehearsal(m))
    why = _problems(toy)
    assert "the dataset's digest is the earlier commit's" in why
    assert f"the dataset's {rm.CARD} is the earlier commit's card" in why
    assert "tar_sha256" not in why


def test_records_made_at_a_commit_with_the_same_files_and_another_id_are_refused(toy: Toy):
    """A rebase keeps every file: the manifest of the commit before it names no commit here."""
    files = rh.head_of(toy.repo)
    m = toy.manifest(files)
    toy.git("commit", "-q", "--amend", "-m", "work, reworded")
    assert rh.head_of(toy.repo) != files and m["content_sha256"] == rm.content_digest(toy.repo)
    toy.hold(m, toy.rehearsal(m))
    assert f"the manifest names {files[:12]}" in _problems(toy)


def test_a_dataset_file_that_moved_with_nothing_to_move_it_is_refused(toy: Toy):
    m = toy.manifest(rh.head_of(toy.repo))
    listing = m["dataset"]["listing"]
    listing["results/x.json"] = _file(b'{"x": 3}\n')
    m["dataset"]["digest"] = rm.digest(listing)
    toy.hold(m, toy.rehearsal(m))
    rep = mv.holder_report(toy.repo)
    assert rep["dataset"]["moved"] == [rm.CARD, "results/x.json"]
    assert rep["dataset"]["sources"]["results/x.json"] == {
        "copy_of": ["artifacts/x.json"],
        "source_moved": False,
    }
    why = "\n".join(rep["problems"])
    assert "nothing moved between the two commits outside tests/, paper/, .github/" in why
    assert "results/x.json was a copy of artifacts/x.json, which did not move" in why


def test_a_dataset_file_whose_source_moved_is_explained_and_passes(toy: Toy):
    toy.commit({"artifacts/x.json": '{"x": 2}\n'})
    toy.hold()
    rep = mv.holder_report(toy.repo)
    assert rep["problems"] == []
    assert rep["dataset"]["sources"]["results/x.json"]["source_moved"] is True
    assert rep["components"]["artifacts-open"]["moved"] == "content"


@pytest.mark.parametrize(
    ("case", "said"),
    [
        ("card", "the dry run's card line"),
        ("branches", "`branches_at_commit` is ['old']"),
        ("released", "`archives_already_released` is not what"),
        ("listing", "`changed` is not the manifest's"),
        ("commands", "the commands are not the ones"),
        ("sha", "the manifest is not the one the rehearsal was read against"),
        ("commit", "the rehearsal and the manifest name different commits"),
    ],
)
def test_a_rehearsal_that_is_stale_in_one_part_is_refused(toy: Toy, case: str, said: str):
    was = rh.release_commit(toy.repo, "HEAD~1")
    m = toy.manifest(rh.head_of(toy.repo))
    r = toy.rehearsal(m)
    if case == "card":
        r["dry_run"]["card"] = f"card built from lacuna commit {was[:7]}; HEAD is {was[:7]}"
    elif case == "branches":
        r["github"]["branches_at_commit"] = ["old"]
    elif case == "released":
        archive = m["bundle"]["components"]["source"]["archive"]
        r["github"]["releases"][0]["assets"].append({"name": archive})
    elif case == "listing":
        r["hub"]["against_build"]["changed"] = []
        r["commands"] = rr.commands(m, r["hub"], r["manifest_sha256"])
    elif case == "commands":
        r["commands"]["commit12"] = was[:12]
    elif case == "sha":
        r["manifest_sha256"] = "0" * 64
    else:
        r["commit"] = was
    toy.hold(m, r)
    assert said in _problems(toy)


def test_a_lookup_from_before_the_commit_or_after_its_holder_is_refused(toy: Toy):
    commit = rh.head_of(toy.repo)
    committed = toy.now
    m = toy.manifest(commit, at=committed - mv.SLACK_S - 1)
    r = toy.rehearsal(m, at=committed + 3600)
    toy.hold(m, r)
    why = _problems(toy)
    assert f"manifest hub: read at {_utc(committed - mv.SLACK_S - 1)}" in why
    assert "before the release commit was made" in why
    assert "rehearsal hub: read at" in why and "after the commit that holds it was made" in why
    # Inside the slack on either side, and a time that is no time.
    ok = {"hub": {"checked_utc": _utc(committed - mv.SLACK_S)}}
    assert mv.time_problems(ok, None, committed, committed) == []
    late = {"hub": {"checked_utc": _utc(committed + mv.SLACK_S)}}
    assert mv.time_problems(late, None, committed, committed) == []
    assert mv.time_problems(late, None, committed, None) == []
    assert "not a time" in mv.time_problems({"hub": {"checked_utc": "soon"}}, None, 0, 0)[0]


def test_records_made_again_at_a_holder_are_held_to_the_first_ones(toy: Toy):
    commit = rh.head_of(toy.repo)
    first = toy.hold()
    toy.hold()  # the public state read anew: the lookups' times differ, the build does not
    assert rh.release_commit(toy.repo) == commit and len(rh.holders_of(toy.repo)) == 2
    assert mv.holder_report(toy.repo)["problems"] == []
    m = toy.manifest(commit)
    m["dataset"]["listing"]["runs.jsonl"] = _file(b'{"n": 1}\n')
    m["dataset"]["digest"] = rm.digest(m["dataset"]["listing"])
    toy.hold(m, toy.rehearsal(m))
    assert f"{first[:12]}: two manifests of {commit[:12]} differ in `dataset`" in _problems(toy)


def test_two_manifests_are_compared_without_git():
    a = {
        "commit": "a" * 40,
        "bundle": {
            "files": {"lacuna-aaa-source.tar.gz": {"sha256": "1"}, "SHA256SUMS": {"sha256": "2"}},
            "components": {"source": {"sha256": "1", "tar_sha256": "3"}},
            "frozen": {"rig/x": "4", "docs/PREREG-A.md": "5"},
        },
        "dataset": {"digest": "6", "listing": {"README.md": {"sha256": "7"}}},
    }
    b = copy.deepcopy(a)
    assert mv.stale_problems(a, b) == []  # one commit, the same build
    b["commit"] = "b" * 40
    why = "\n".join(mv.stale_problems(a, b))
    for word in ("archives of the earlier", "`sha256`", "`tar_sha256`", "SHA256SUMS", "digest"):
        assert word in why, word
    b["bundle"] = {
        "files": {"lacuna-bbb-source.tar.gz": {"sha256": "8"}, "SHA256SUMS": {"sha256": "9"}},
        "components": {"source": {"sha256": "8", "tar_sha256": "10"}},
        "frozen": {"rig/x": "4", "docs/PREREG-A.md": "5", "docs/PREREG-B.md": "11"},
    }
    b["dataset"] = {"digest": "12", "listing": {"README.md": {"sha256": "13"}}}
    assert mv.stale_problems(a, b) == []  # a registration added is not one moved
    del b["bundle"]["frozen"]["rig/x"]
    b["bundle"]["frozen"]["docs/PREREG-A.md"] = "14"
    assert mv.stale_problems(a, b) == [
        "frozen file docs/PREREG-A.md is not the file the earlier manifest recorded",
        "frozen file rig/x is no longer in the commit",
    ]


# The chain -------------------------------------------------------------------------------


def test_the_chain_is_the_holders_of_a_ref_and_is_made_again_from_the_history(
    toy: Toy, tmp_path: Path
):
    first = rh.head_of(toy.repo, "HEAD~1")
    second = toy.hold()
    toy.commit({"tests/test_a.py": "pass  # more\n"})
    old = toy.manifest(rh.head_of(toy.repo)) | {"schema": "lacuna-release-manifest/2"}
    aged = toy.hold(old, toy.rehearsal(old))
    rec = mv.chain(toy.repo, "HEAD")
    assert [r["holder"] for r in rec["holders"]] == [first, second]
    assert rec["left_out"] == [
        {"holder": aged, "schemas": ["lacuna-release-manifest/2", rr.SCHEMA]}
    ]
    assert rec["holders_with_problems"] == 0 and rec["through"] == aged
    assert rec["holders"][0]["previous"] is None and rec["holders"][0]["not_checked"]
    assert rec["holders"][1]["dataset_moved"] == [rm.CARD]
    path = tmp_path / "chain.json"
    path.write_bytes(rm.manifest_bytes(rec))
    assert mv.chain_check(path, toy.repo) == []
    # The record ends at a named commit: a holder made later does not change it.
    toy.commit({"paper/p.tex": "paper, again\n"})
    toy.hold()
    assert mv.chain_check(path, toy.repo) == []
    rec["holders"][1]["components"]["source"]["moved"] = "label"
    path.write_bytes(rm.manifest_bytes(rec))
    assert mv.chain_check(path, toy.repo) == ["`holders` is not what the history gives"]


# The script and this checkout -----------------------------------------------------------


def test_the_script_has_no_code_that_uploads_fetches_or_commits():
    src = (ROOT / "scripts" / "release_movement.py").read_text()
    for word in ("huggingface_hub", "upload_folder", "create_repo", "urllib", "--yes-upload"):
        assert word not in src, word
    # No git word that sends, fetches, names a release, stages or moves a branch.
    for word in ('"push"', '"tag"', '"fetch"', '"pull"', '"remote"', '"add"', '"reset"'):
        assert word not in src, word
    for word in ('"-m"', '"checkout"', '"worktree"', '"--force"', '"--hard"', '"--amend"'):
        assert word not in src, word


def test_the_holder_runs_these_tests_and_the_makefile_and_the_page_name_the_command():
    assert "tests/test_release_movement.py" in rh.RECORD_TESTS
    makefile = (ROOT / "Makefile").read_text()
    assert "\nrelease-movement:" in makefile and "\nrelease-movement-chain-check:" in makefile
    phony = next(ln for ln in makefile.splitlines() if ln.startswith(".PHONY:")).split()
    assert "release-movement" in phony and "release-movement-chain-check" in phony
    page = (ROOT / "docs" / "RELEASE.md").read_text()
    for word in ("make release-movement", "scripts/release_movement.py", "D190", CHAIN.name):
        assert word in page, word


def _head() -> str | None:
    r = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD^{commit}"],
        capture_output=True,
        text=True,
    )
    return r.stdout.strip() if r.returncode == 0 else None


def test_in_this_checkout_the_records_and_the_commit_agree():
    """At a holder, every check of the holder; at any other commit, the manifest in the tree
    against the files it shares with this commit. Skipped only where there is no HEAD.

    A clone that does not reach the earlier release commit says so under `not_checked`
    and is held to the rest.
    """
    if _head() is None:
        pytest.skip("this copy is not a git checkout")
    try:
        rep = mv.holder_report(ROOT)
    except rh.HolderError:
        pytest.skip("this clone is cut off before the release commit")
    assert rep["problems"] == []
    if rep["holder"]:
        assert rep["commit"] == json.loads(rm.OUT.read_text())["commit"]
        assert rh.records_differ_from_head(ROOT) == [] or rm.worktree_problems(rm.OUT) != []


def test_the_chain_on_record_is_what_the_history_gives():
    rec = egp.read_json_representation(CHAIN)
    assert rec["schema"] == mv.SCHEMA and egp.read_json_payload(CHAIN)[0] == rm.manifest_bytes(rec)
    assert rec["through"].startswith(CHAIN.stem.rsplit("_", 1)[1])
    assert rec["holders"] and rec["holders"][-1]["holder"] == rec["through"]
    assert rec["holders_with_problems"] == sum(1 for r in rec["holders"] if r["problems"])
    for row in rec["holders"]:
        assert row["previous_is"] == "ancestor" and row["components"] is not None
    if _head() is None:
        pytest.skip("this copy is not a git checkout")
    assert mv.chain_check(CHAIN) == []


def test_the_later_chain_keeps_the_earlier_one_and_is_what_the_history_gives():
    """D211: the record that ends at `7e63ea4` does not hold the holder made after it. The
    later record is the earlier one, row for row, and then the holders since; it is held
    to the history like the earlier, and to naming no holder with a problem."""
    early = egp.read_json_representation(CHAIN)
    late = egp.read_json_representation(CHAIN_LATER)
    payload = egp.read_json_payload(CHAIN_LATER)[0]
    assert late["schema"] == mv.SCHEMA and payload == rm.manifest_bytes(late)
    assert late["through"].startswith(CHAIN_LATER.stem.rsplit("_", 1)[1])
    n = len(early["holders"])
    assert late["holders"][:n] == early["holders"] and len(late["holders"]) > n
    assert late["left_out"] == early["left_out"] and late["about"] == early["about"]
    assert late["holders"][-1]["holder"] == late["through"]
    assert late["holders_with_problems"] == sum(1 for r in late["holders"] if r["problems"]) == 0
    for row in late["holders"][n:]:
        assert row["previous_is"] == "ancestor" and row["components"] is not None
        assert row["problems"] == [] and row["not_checked"] == []
    # each holder releases the commit after the one the holder before it released
    released = [row["commit"] for row in late["holders"]]
    assert [row["previous"] for row in late["holders"][1:]] == released[:-1]
    if _head() is None:
        pytest.skip("this copy is not a git checkout")
    assert mv.chain_check(CHAIN_LATER) == []
