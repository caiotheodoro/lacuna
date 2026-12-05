"""Reports kept outside the tree, read with the records in it (D230). Toy repositories
only: no clone, docker, dataset test or network; files "kept outside" are written by the
test or copied from records the tree already holds. `docs/EVIDENCE-OUT-OF-TREE.md` is
the rule.
"""

# ruff: noqa: F811
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_completeness as ec  # noqa: E402
import evidence_out_of_tree as oot  # noqa: E402
import release_evidence as ev  # noqa: E402
import release_holder as rh  # noqa: E402
import test_evidence_completeness as base  # noqa: E402
from test_evidence_completeness import order, repo  # noqa: E402, F401

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

REAL_FRESH = "tests/fixtures/repro/fresh_clone_lanes_7675755.json"
REAL_NOT_PASSED = "tests/fixtures/repro/rig_failed_7e63ea4.json"


def _fresh(commit: str, seconds: float | None = 1.0, verdict: str = "reproduced", **more) -> str:
    body = json.loads(base._fresh(commit)) | {"verdict": verdict} | more
    if verdict != "reproduced":
        body["exit_status"] = 1
    if seconds is not None:
        for i, step in enumerate(body["steps"]):
            step["seconds"] = seconds + i
    return json.dumps(body) + "\n"


def _rig(commit: str, user_seconds: float = 2.5) -> str:
    body = json.loads(base._rig(commit))
    return json.dumps(body | {"timing": {"gnu_time": {"user_seconds": user_seconds}}}) + "\n"


def _profile(repo: Path, commit: str, wall_s: float = 3.0) -> str:
    body = json.loads(base._profile(repo, commit)) | {"commit": commit, "commit_at_start": commit}
    body["runs"]["memo"]["wall_s"] = wall_s
    return json.dumps(body) + "\n"


@pytest.fixture
def outside(tmp_path):
    path = tmp_path / "outside"
    path.mkdir()
    return path


def _put(folder: Path, name: str, text: str) -> Path:
    (folder / name).write_text(text)
    return folder / name


def _true(r: dict, claim: str) -> bool:
    return r["claims"][claim]["true"]


# What a file kept outside is worth ---------------------------------------------------------


def test_a_report_of_the_last_holder_kept_outside_is_exact_there_and_no_record_in_its_tree_is(
    order, outside
):
    repo, h2 = order["repo"], order["H2"]
    f = _put(outside, "fresh.json", _fresh(h2))
    r = oot.report(repo, h2, [f])
    (entry,) = r["files"]
    assert entry["class"] == "exact" and entry["counts"] and entry["commit"] == h2
    assert entry["sha256"] == hashlib.sha256(f.read_bytes()).hexdigest()
    assert _true(r, "exact-out-of-tree:repro-fresh")
    # One kind is not every kind, and the tree's own claim does not move.
    assert not _true(r, "exact-out-of-tree")
    assert r["claims"]["exact-out-of-tree"]["why"] == "not for: rig-smoke, dataset-profile"
    assert not ec.report(repo, h2)["claims"]["exact"]["true"]
    assert _true(r, "no-impossible-record") and r["held_in_tree"]
    files = [
        f,
        _put(outside, "rig.json", _rig(h2)),
        _put(outside, "profile.json", _profile(repo, h2)),
    ]
    assert _true(oot.report(repo, h2, files), "exact-out-of-tree")


def _dataset_holder(repo: Path) -> str:
    """A second holder whose manifest names base.DATASET, as in the tests of D253."""
    c = base._commit(repo, base.WORK, "work")
    h1 = base._holder(repo, c)
    e = base._commit(repo, base._records(repo, h1), "evidence")
    manifest = {"commit": e, "dataset": base.DATASET}
    rehearsal = {"commit": e, "dry_run": base._dry()}
    return base._commit(
        repo,
        {
            base.MANIFEST: json.dumps(manifest) + "\n",
            base.REHEARSAL: json.dumps(rehearsal) + "\n",
        },
    )


def test_an_exact_clone_report_is_held_to_the_manifests_artifact_hashes(
    repo, outside, monkeypatch, capsys
):
    h2 = _dataset_holder(repo)
    body = base._exact_fresh(h2)
    f = _put(outside, "exact.json", json.dumps(body) + "\n")
    r = oot.report(repo, h2, [f])
    (entry,) = r["files"]
    assert entry["commit"] == h2 and len(h2) == 40 and entry["class"] == "exact"
    assert entry["dataset_artifacts"]["exact"] and entry["dataset_artifacts"]["problems"] == []
    assert entry["dataset_artifacts"]["built_files"] == base.DATASET["files"]
    assert (
        entry["dataset_artifacts"]["built_digest_without_card"]
        == base.DATASET["digest_without_card"]
    )
    assert (
        entry["dataset_artifacts"]["manifest"]["digest_without_card"]
        == base.DATASET["digest_without_card"]
    )
    assert _true(r, "clone-dataset-exact")
    monkeypatch.setattr(oot, "ROOT", repo)
    receipt = outside / "receipt.json"
    args = [str(f), "--ref", h2, "--require", "exact-out-of-tree:repro-fresh,clone-dataset-exact"]
    assert oot.main([*args, "--out", str(receipt)]) == 0
    held = json.loads(receipt.read_text())
    assert (
        held["ref"] == h2
        and held["files"][0]["sha256"] == hashlib.sha256(f.read_bytes()).hexdigest()
    )
    assert held["files"][0]["dataset_artifacts"]["built_digest_without_card"] == "d" * 64
    assert oot.main(["--verify", str(receipt), str(f)]) == 0
    capsys.readouterr()


def test_a_hash_of_the_dataset_that_is_not_the_manifests_refuses_the_claim(repo, outside):
    h2 = _dataset_holder(repo)
    body = base._exact_fresh(h2, built_digest_without_card="e" * 64)
    f = _put(outside, "bad.json", json.dumps(body) + "\n")
    r = oot.report(repo, h2, [f])
    assert r["files"][0]["class"] == "exact" and r["files"][0]["counts"]
    assert not r["files"][0]["dataset_artifacts"]["exact"]
    assert not _true(r, "clone-dataset-exact")
    assert "by hash without the card" in r["claims"]["clone-dataset-exact"]["why"]


def test_a_report_of_the_first_holder_kept_outside_is_evidence_only_at_the_last(order, outside):
    r = oot.report(order["repo"], order["H2"], [_put(outside, "fresh.json", _fresh(order["H1"]))])
    (entry,) = r["files"]
    assert entry["class"] == "evidence-only" and entry["counts"]
    assert entry["not_seen"]["code"] == ["tests/test_repro_record.py"]
    assert not _true(r, "exact-out-of-tree:repro-fresh")


def test_under_a_commit_of_observations_a_report_of_the_holder_is_of_the_same_content(
    order, outside
):
    repo = order["repo"]
    top = base._observed(repo, order["E"], 7, order["H2"])
    r = oot.report(repo, top, [_put(outside, "fresh.json", _fresh(order["H2"]))])
    assert r["read_at"] == order["H2"] and r["ref"] == top
    assert r["files"][0]["class"] == "same-content" and r["files"][0]["counts"]
    assert _true(r, "exact-out-of-tree:repro-fresh")
    assert r["content_sha256"] == oot.report(repo, order["H2"])["content_sha256"]


def test_a_report_that_did_not_pass_or_is_of_a_commit_not_under_the_ref_does_not_count(
    order, outside
):
    repo = order["repo"]
    failed = _put(outside, "failed.json", _fresh(order["H2"], verdict="failed"))
    base._git(repo, "checkout", "-q", "-b", "side", order["C"])
    side = base._commit(repo, {"src/a.py": "a = 2\n"}, "other work")
    elsewhere = _put(outside, "elsewhere.json", _fresh(side))
    r = oot.report(repo, order["H2"], [failed, elsewhere])
    by = {f["name"]: f for f in r["files"]}
    assert by["failed.json"]["class"] == "exact" and not by["failed.json"]["counts"]
    assert not by["elsewhere.json"]["in_history"] and not by["elsewhere.json"]["counts"]
    assert not _true(r, "exact-out-of-tree:repro-fresh")


# What is refused ---------------------------------------------------------------------------

REFUSED = {
    "in the working copy": "inside the clone",
    "in the git directory": "inside the clone",
    "not JSON": "not JSON",
    "a list": "not a JSON object",
    "of no kind": "of no kind",
    "a short name": "40 characters",
    "a commit not here": "does not have",
    "no file": "not read",
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_a_file_that_cannot_be_read_as_a_report_kept_outside_is_refused_and_said(
    order, outside, case, monkeypatch, capsys
):
    repo, h2 = order["repo"], order["H2"]
    text = {
        "not JSON": "{",
        "a list": "[]\n",
        "of no kind": json.dumps({"commit": h2}),
        "a short name": _fresh(h2[:7]),
        "a commit not here": _fresh("12" * 20),
    }.get(case, _fresh(h2))
    folder = {"in the working copy": repo, "in the git directory": repo / ".git"}.get(case, outside)
    f = folder / "fresh.json"
    if case != "no file":
        f.write_text(text)
    r = oot.report(repo, h2, [f])
    assert r["files"] == [] and REFUSED[case] in r["refused"][0]["refused"]
    assert not _true(r, "exact-out-of-tree:repro-fresh")
    monkeypatch.setattr(oot, "ROOT", repo)
    assert oot.main([str(f), "--ref", h2]) == 1
    said = capsys.readouterr().out
    assert "REFUSED fresh.json" in said and "1 file(s) refused and counted for nothing" in said


def test_a_question_that_cannot_be_asked_exits_two(order, outside, monkeypatch, capsys):
    repo, h2 = order["repo"], order["H2"]
    monkeypatch.setattr(oot, "ROOT", repo)
    a = _put(outside, "fresh.json", _fresh(h2))
    (outside / "again").mkdir()
    b = _put(outside / "again", "fresh.json", _fresh(h2, 9.0))
    assert oot.main([str(a), str(b), "--ref", h2]) == 2
    assert oot.main([str(a), "--ref", h2, "--another-machine", "other.json"]) == 2
    assert oot.main(["--ref", "no-such-ref"]) == 2
    assert oot.main(["--ref", h2, "--require", "exact"]) == 2
    assert oot.main([str(a), "--ref", h2, "--out", str(repo / "receipt.json")]) == 2
    assert not (repo / "receipt.json").exists()
    assert "not written inside the clone" in capsys.readouterr().err


# A name of a commit shorter than its id (D262) ---------------------------------------------


def _short(repo: Path, of: str, n: int = 7, wall_s: float = 3.0, **more) -> str:
    """The timed dataset tests' record as its writer leaves it: the commit by `n`
    characters, and the hash of the file the toy run read as that commit holds it."""
    body = json.loads(_profile(repo, of, wall_s)) | {
        "commit": of[:n],
        "commit_at_start": of[:n],
    }
    return json.dumps(body | more) + "\n"


def test_the_timed_dataset_tests_named_by_seven_characters_are_read_and_for_less(
    order, outside, monkeypatch, capsys
):
    """Until D262 this file was refused: its writer gives `git rev-parse --short`."""
    repo, h1, h2 = order["repo"], order["H1"], order["H2"]
    text = _short(repo, h2)
    f = _put(outside, "profile.json", text)
    r = oot.report(repo, h2, [f])
    assert r["refused"] == []
    (entry,) = r["files"]
    assert entry["commit"] == h2 and entry["kind"] == "dataset-profile"
    assert entry["short_name"] == {
        "decision": oot.SHORT_DECISION,
        "written": h2[:7],
        "characters": 7,
        "read_as": h2,
        "class_by_the_name": "exact",
        "class_given": "inputs-equal",
        "why": entry["short_name"]["why"],
    }
    # Read, and counted: but never as of the whole content of a commit.
    assert entry["class"] == oot.SHORT_CAP == "inputs-equal" and entry["counts"]
    assert entry["not_seen"] is None
    kind = r["kinds"]["dataset-profile"]
    assert kind["whole_outside_the_tree"] == []
    assert not _true(r, "exact-out-of-tree:dataset-profile")
    # The same record with the forty characters is of the whole content, as before.
    whole = _put(outside, "whole.json", _profile(repo, h2))
    full = oot.report(repo, h2, [whole])
    assert full["files"][0]["class"] == "exact" and full["files"][0]["short_name"] is None
    assert _true(full, "exact-out-of-tree:dataset-profile")
    # A weaker class is not a second attempt beside a stronger one: the record in the
    # tree is `evidence-only` at the second holder, and stays the one attempt.
    assert kind["strongest_class"] == "evidence-only" and kind["attempts"] == [base.PROFILE]
    # The file is read and is not written.
    assert f.read_text() == text and entry["sha256"] == hashlib.sha256(text.encode()).hexdigest()
    # Of the first holder: the name alone would say `evidence-only`.
    g = _put(outside, "first.json", _short(repo, h1, 9))
    first = oot.report(repo, h2, [g])["files"][0]
    assert first["commit"] == h1 and first["short_name"]["characters"] == 9
    assert first["short_name"]["class_by_the_name"] == "evidence-only"
    assert first["class"] == "inputs-equal" and first["counts"]
    # The command says it, exits 0, and the receipt is made again from the file.
    monkeypatch.setattr(oot, "ROOT", repo)
    receipt = outside / "receipt.json"
    assert oot.main([str(f), "--ref", h2, "--out", str(receipt)]) == 0
    said = capsys.readouterr().out
    assert f"names its commit by 7 characters ({h2[:7]}), read as {h2[:12]}" in said
    assert "REFUSED" not in said
    assert json.loads(receipt.read_text())["files"][0]["short_name"]["written"] == h2[:7]
    assert oot.main(["--verify", str(receipt), str(f)]) == 0
    f.write_text(_short(repo, h2, 8))
    assert oot.main(["--verify", str(receipt), str(f)]) == 1
    capsys.readouterr()


def test_a_short_name_at_a_commit_where_a_hashed_file_moved_is_stale_and_does_not_count(
    order, outside
):
    repo, h2 = order["repo"], order["H2"]
    f = _put(outside, "profile.json", _short(repo, h2))
    later = base._commit(repo, {"scripts/build_dataset.py": "build = 2\n"}, "work")
    (entry,) = oot.report(repo, later, [f])["files"]
    assert entry["commit"] == h2 and entry["in_history"]
    assert entry["class"] == "stale" and not entry["holds"] and not entry["counts"]
    assert entry["short_name"]["class_by_the_name"] == entry["short_name"]["class_given"] == "stale"


def test_a_short_name_of_a_run_that_did_not_pass_or_of_a_commit_aside_does_not_count(
    order, outside
):
    repo, h2 = order["repo"], order["H2"]
    failed = _put(outside, "failed.json", _short(repo, h2, validator={"failed": ["a check"]}))
    moved = _put(outside, "moved.json", _short(repo, h2, commit_at_start=order["H1"][:7]))
    base._git(repo, "checkout", "-q", "-b", "side", order["C"])
    side = base._commit(repo, {"src/a.py": "a = 2\n"}, "other work")
    aside = _put(outside, "aside.json", _short(repo, side))
    r = oot.report(repo, h2, [failed, moved, aside])
    by = {f["name"]: f for f in r["files"]}
    assert r["refused"] == [] and set(by) == {"failed.json", "moved.json", "aside.json"}
    for name in ("failed.json", "moved.json"):
        assert by[name]["class"] == "inputs-equal" and by[name]["holds"], name
        assert not by[name]["passed"] and not by[name]["counts"], name
    assert not by["aside.json"]["in_history"] and not by["aside.json"]["counts"]
    # A run on hand in the class that did not pass is counted against `repeated`, short
    # name or not: nothing is left out for having been read by D262.
    again = _put(outside, "again.json", _short(repo, h2, wall_s=9.0))
    base._git(repo, "checkout", "-q", "main")
    top = base._commit(repo, {base.PROFILE: "{}\n"}, "the record taken out")
    r = oot.report(repo, top, [failed, again])
    kind = r["kinds"]["dataset-profile"]
    assert kind["strongest_class"] == "inputs-equal"
    assert kind["held_and_not_passed_in_that_class"] == ["outside the tree: failed.json"]
    assert not kind["repeated"]


SHORT_REFUSED = {
    "a report of a clone": "40 characters of its id",
    "a record of a rig run": "40 characters of its id",
    "six characters": "and not by 7 to 39 characters",
    "thirty-nine and one that is no digit": "and not by 7 to 39 characters",
    "capitals": "and not by 7 to 39 characters",
    "a tree with changes": "and not by 7 to 39 characters",
    "unknown": "and not by 7 to 39 characters",
    "the name of a branch": "and not by 7 to 39 characters",
    "not a string": "40 characters of its id",
    "a commit not here": "does not have",
    "a tree, not a commit": "does not have",
    "no hash of a file": "holds no hash of a file",
    "something that is no hash": "holds no hash of a file",
    "hashes of other bytes": "has hashes of: scripts/build_dataset.py",
    "a hash of a file the commit has not": "has hashes of: scripts/no_such.py",
}


@pytest.mark.parametrize("case", sorted(SHORT_REFUSED))
def test_a_short_name_that_shows_too_little_is_refused_and_said(
    order, outside, case, monkeypatch, capsys
):
    repo, h2 = order["repo"], order["H2"]
    good = json.loads(_short(repo, h2))["inputs"]
    tree = base._git(repo, "rev-parse", f"{h2}^{{tree}}")
    text = {
        "a report of a clone": lambda: _fresh(h2[:7]),
        "a record of a rig run": lambda: _rig(h2[:7]),
        "six characters": lambda: _short(repo, h2, 6),
        "thirty-nine and one that is no digit": lambda: _short(repo, h2, commit=h2[:39] + "g"),
        "capitals": lambda: _short(repo, h2, commit=h2[:7].upper() + "A"),
        "a tree with changes": lambda: _short(repo, h2, commit=h2[:7] + "-dirty"),
        "unknown": lambda: _short(repo, h2, commit="unknown"),
        "the name of a branch": lambda: _short(repo, h2, commit="main"),
        "not a string": lambda: _short(repo, h2, commit=int(h2[:7], 16)),
        "a commit not here": lambda: _short(repo, h2, commit="1212121"),
        "a tree, not a commit": lambda: _short(repo, h2, commit=tree[:10]),
        "no hash of a file": lambda: _short(repo, h2, inputs={}),
        "something that is no hash": lambda: _short(repo, h2, inputs={"src/a.py": "a = 1"}),
        "hashes of other bytes": lambda: _short(
            repo, h2, inputs={k: hashlib.sha256(b"other").hexdigest() for k in good}
        ),
        "a hash of a file the commit has not": lambda: _short(
            repo, h2, inputs=good | {"scripts/no_such.py": hashlib.sha256(b"").hexdigest()}
        ),
    }[case]()
    f = _put(outside, "run.json", text)
    r = oot.report(repo, h2, [f])
    assert r["files"] == [] and SHORT_REFUSED[case] in r["refused"][0]["refused"]
    for kind in ev.RUNNABLE:
        assert r["kinds"][kind] == oot.report(repo, h2)["kinds"][kind], kind
    assert r["claims"] == oot.report(repo, h2)["claims"]
    monkeypatch.setattr(oot, "ROOT", repo)
    assert oot.main([str(f), "--ref", h2]) == 1
    said = capsys.readouterr().out
    assert "REFUSED run.json" in said and "1 file(s) refused and counted for nothing" in said
    assert f.read_text() == text


def test_a_short_name_that_begins_the_ids_of_two_commits_is_refused_and_none_is_chosen(
    repo, outside, monkeypatch
):
    """A commit made again until its id begins with the characters of another, as the
    IMPOSSIBLE test makes one. Four characters here, so that the test is quick: the rule
    asks seven, and is the same rule."""
    if base._git(repo, "rev-parse", "--show-object-format") != "sha1":
        pytest.skip("the toy repository is not of SHA-1 objects")
    o = base._order(repo)
    h2 = o["H2"]
    monkeypatch.setattr(oot, "SHORT_MIN", 4)
    f = _put(outside, "profile.json", _short(repo, h2, 4))
    assert oot.report(repo, h2, [f])["files"][0]["commit"] == h2
    twin = _made_until(repo, o["E"], h2[:4])
    assert twin != h2 and twin.startswith(h2[:4])
    assert oot.commits_beginning(repo, h2[:4]) == sorted([h2, twin])
    # Asked at either: the twin holds the same files, so nothing but the count tells.
    for ref in (h2, twin):
        r = oot.report(repo, ref, [f])
        assert r["files"] == [], ref
        assert (
            "begin the ids of 2 commits of this clone: none is chosen"
            in (r["refused"][0]["refused"])
        )
    # One character more tells them apart, if the ids differ there.
    n = next(i for i in range(4, 40) if h2[i] != twin[i]) + 1
    g = _put(outside, "longer.json", _short(repo, h2, max(n, 5)))
    assert oot.report(repo, h2, [g])["files"][0]["commit"] == h2


def test_a_short_name_is_read_by_the_id_and_not_as_a_branch_of_that_name(order, outside):
    """`git rev-parse` reads a name of a branch before the beginning of an id."""
    repo, h1, h2 = order["repo"], order["H1"], order["H2"]
    base._git(repo, "branch", h2[:7], order["C"])
    f = _put(outside, "profile.json", _short(repo, h2))
    (entry,) = oot.report(repo, h2, [f])["files"]
    assert entry["commit"] == h2 and entry["short_name"]["class_by_the_name"] == "exact"
    assert h1 != h2


def test_the_page_and_the_log_say_what_a_short_name_is_read_for():
    text = oot.DOC.read_text()
    for word in ("## A name shorter than the id", oot.SHORT_DECISION, f"`{oot.SHORT_CAP}`"):
        assert word in text, word
    assert f"**{oot.SHORT_DECISION}." in (ROOT / "docs" / "DECISIONS.md").read_text()
    assert set(oot.SHORT_NAMED) <= set(ev.RUNNABLE)
    assert oot.RANK.index(oot.SHORT_CAP) > max(oot.RANK.index(w) for w in oot.WHOLE)
    for kind in oot.SHORT_NAMED:
        assert ev.KINDS[kind]["inputs"] is ev._profile_moved, kind


# One attempt and two -----------------------------------------------------------------------

ONE_ATTEMPT = {
    "the same bytes under another name": lambda t: t,
    "written out again with other spacing": lambda t: json.dumps(json.loads(t), indent=2),
    "another name in it and the same seconds": lambda t: json.dumps(json.loads(t) | {"about": "b"}),
}


@pytest.mark.parametrize("case", sorted(ONE_ATTEMPT))
def test_a_copy_of_a_report_is_not_a_second_attempt(order, outside, case):
    first = _fresh(order["H2"])
    files = [_put(outside, "a.json", first), _put(outside, "b.json", ONE_ATTEMPT[case](first))]
    r = oot.report(order["repo"], order["H2"], files)
    k = r["kinds"]["repro-fresh"]
    assert all(f["counts"] for f in r["files"])
    assert k["attempts"] == ["outside the tree: a.json"]
    assert k["one_attempt_with_another"] == ["outside the tree: b.json"]
    assert not _true(r, "repeated:repro-fresh")


def test_a_run_that_left_no_measurement_is_not_told_from_a_copy(order, outside):
    files = [
        _put(outside, "a.json", _fresh(order["H2"], None)),
        _put(outside, "b.json", _fresh(order["H2"], None, about="another")),
    ]
    r = oot.report(order["repo"], order["H2"], files)
    assert len(r["kinds"]["repro-fresh"]["attempts"]) == 1
    assert not _true(r, "repeated:repro-fresh")


def test_a_copy_of_the_record_in_the_tree_is_named_as_that_record(order, outside):
    repo, h2 = order["repo"], order["H2"]
    path = base.FRESH.format(order["H1"][:7])
    f = _put(outside, "copy.json", base._git(repo, "show", f"{h2}:{path}") + "\n")
    r = oot.report(repo, h2, [f])
    assert r["files"][0]["a_copy_of_the_record_in_the_tree"] == path
    assert r["kinds"]["repro-fresh"]["attempts"] == [path]
    assert not _true(r, "repeated:repro-fresh")


def test_two_runs_that_passed_are_two_attempts_and_one_that_did_not_is_counted_against(
    order, outside
):
    repo, h2 = order["repo"], order["H2"]
    two = [_put(outside, "a.json", _fresh(h2, 1.0)), _put(outside, "b.json", _fresh(h2, 4.0))]
    r = oot.report(repo, h2, two)
    assert len(r["kinds"]["repro-fresh"]["attempts"]) == 2
    assert _true(r, "repeated:repro-fresh") and not _true(r, "repeated")
    assert r["claims"]["repeated"]["why"] == "not for: rig-smoke, dataset-profile"
    # The third attempt on hand did not pass: two passes are then not `repeated`.
    third = _put(outside, "c.json", _fresh(h2, 6.0, verdict="failed"))
    r = oot.report(repo, h2, [*two, third])
    k = r["kinds"]["repro-fresh"]
    assert len(k["attempts"]) == 2
    assert k["held_and_not_passed_in_that_class"] == ["outside the tree: c.json"]
    assert not _true(r, "repeated:repro-fresh")


def test_a_failed_attempt_in_a_stronger_class_is_not_hidden_by_weaker_passes(order, outside):
    repo, h1, h2 = order["repo"], order["H1"], order["H2"]
    files = [
        _put(outside, "a.json", _fresh(h1, 1.0)),
        _put(outside, "b.json", _fresh(h1, 4.0)),
        _put(outside, "failed.json", _fresh(h2, 6.0, verdict="failed")),
    ]
    r = oot.report(repo, h2, files)
    k = r["kinds"]["repro-fresh"]
    assert k["strongest_class"] == "exact"
    assert k["held_and_not_passed_in_that_class"] == ["outside the tree: failed.json"]
    assert not _true(r, "repeated:repro-fresh")


def test_a_run_in_the_tree_that_did_not_pass_under_another_name_is_counted_against(repo):
    """`rig_failed_*` is not a name the status of D202 reads as a record of the rig."""

    def more(h1: str) -> dict[str, str]:
        failed = json.loads(_rig(h1)) | {"integrity": {"ok": False, "problems": ["stopped"]}}
        return {
            base.RIG.format(h1[:7]): _rig(h1, 2.5),
            "tests/fixtures/repro/rig_smoke_again.json": _rig(h1, 7.5),
            f"tests/fixtures/repro/rig_failed_{h1[:7]}.json": json.dumps(failed) + "\n",
        }

    o = base._order(repo, extra=more)
    assert ec.report(repo, o["H2"])["kinds"]["rig-smoke"]["attempts_in_strongest_class"] == 2
    r = oot.report(repo, o["H2"])
    k = r["kinds"]["rig-smoke"]
    assert len(k["attempts"]) == 2
    assert k["held_and_not_passed_in_that_class"] == [
        f"tests/fixtures/repro/rig_failed_{o['H1'][:7]}.json"
    ]
    assert not _true(r, "repeated:rig-smoke")


def test_a_second_environment_is_what_the_records_hold_and_a_machine_is_only_said(order, outside):
    repo, h2 = order["repo"], order["H2"]
    a = _put(outside, "a.json", _fresh(h2, 1.0))
    same = _put(outside, "b.json", _fresh(h2, 4.0))
    r = oot.report(repo, h2, [a, same], another_machine=["b.json"])
    assert r["kinds"]["repro-fresh"]["environments_recorded"] == 1
    said = {f["name"]: f["another_machine"] for f in r["files"]}
    assert said == {"a.json": None, "b.json": oot.SAID}
    # What is said of a machine makes no claim true.
    assert r["claims"] == oot.report(repo, h2, [a, same])["claims"]
    other = _put(outside, "c.json", _fresh(h2, 4.0, environment={"python": "3.11.9"}))
    r = oot.report(repo, h2, [a, other])
    assert r["kinds"]["repro-fresh"]["environments_recorded"] == 2
    assert not _true(r, "second-environment")  # the other two kinds have one attempt
    for f in r["files"]:
        assert not {"node", "hostname", "host"} & set(f["environment"])


# A record in the tree made to read as of its own commit ------------------------------------


def _made_until(repo: Path, of: str, prefix: str) -> str:
    """A holder of `of` made again, with another message, until its id begins `prefix`."""
    holder = base._holder(repo, of)
    tree = base._git(repo, "rev-parse", f"{holder}^{{tree}}")
    who = "t <t@example.invalid> 0 +0000"
    head = f"tree {tree}\nparent {of}\nauthor {who}\ncommitter {who}\n\nholder "
    n = 0
    while True:
        body = f"{head}{n}\n".encode()
        made = hashlib.sha1(b"commit %d\0" % len(body) + body).hexdigest()  # noqa: S324
        if made.startswith(prefix):
            break
        n += 1
    wrote = (
        subprocess.run(
            ["git", "-C", str(repo), "hash-object", "-t", "commit", "-w", "--stdin"],
            input=body,
            capture_output=True,
            check=True,
        )
        .stdout.decode()
        .strip()
    )
    assert wrote == made
    base._git(repo, "reset", "-q", "--hard", made)
    return made


def test_a_record_in_the_tree_made_to_name_its_own_commit_is_impossible_and_counts_for_nothing(
    repo,
):
    """Before D230 `evidence_completeness.py` read this tip as `exact`."""
    if base._git(repo, "rev-parse", "--show-object-format") != "sha1":
        pytest.skip("the toy repository is not of SHA-1 objects")
    prefix = "c0de5"
    c = base._commit(repo, base.WORK, "work")
    h1 = base._holder(repo, c)
    records = {
        base.FRESH.format("forged"): base._fresh(prefix),
        base.RIG.format("forged"): base._rig(prefix),
        base.PROFILE: base._profile(repo, prefix),
    }
    e = base._commit(repo, records, "evidence")
    tip = _made_until(repo, e, prefix)
    assert tip.startswith(prefix) and tip != h1 and rh.release_commit(repo, tip) == e
    # What the rule of D216 saw: a holder, held, and every kind's strongest record `exact`.
    status = ev.status(repo, tip)
    assert status["ok"]
    r = ec.report(repo, tip)
    assert {k["strongest_class"] for k in r["kinds"].values()} == {"exact"}
    # What it says now.
    assert not r["claims"]["exact"]["true"]
    assert "no run of that commit can have written" in r["claims"]["exact"]["why"]
    assert r["impossible_in_tree"] == sorted(records)
    mine = oot.report(repo, tip)
    assert not _true(mine, "no-impossible-record")
    for kind in ev.RUNNABLE:
        k = mine["kinds"][kind]
        assert len(k["impossible_in_tree"]) == 1 and k["attempts"] == [], kind
        assert k["strongest_class"] is None and not k["repeated"], kind


def test_no_record_in_the_tree_of_the_order_reads_as_impossible(order):
    for name in ("H1", "E", "H2"):
        r = oot.report(order["repo"], order[name])
        assert _true(r, "no-impossible-record"), name
        assert ec.report(order["repo"], order[name])["impossible_in_tree"] == [], name


# Where a report kept outside may be committed ----------------------------------------------


def test_a_report_committed_at_the_tip_it_names_leaves_another_tip(order):
    repo, h2 = order["repo"], order["H2"]
    path = base.FRESH.format("tip_" + h2[:7])
    tip = base._commit(repo, {path: _fresh(h2)}, "the report of the tip, in the tip")
    assert tip != h2 and rh.parents(repo, tip) == [h2]
    status = ev.status(repo, tip)
    assert not status["is_holder"] and not status["ok"]
    assert status["kinds"]["repro-fresh"]["records"][path]["relation"]["class"] == "evidence-only"


def test_a_report_committed_later_is_whole_of_its_commit_and_not_of_the_tip(order, outside):
    repo, h2 = order["repo"], order["H2"]
    text = _fresh(h2)
    kept = _put(outside, "fresh.json", text)
    path = base.FRESH.format("tip_" + h2[:7])
    e2 = base._commit(repo, {path: text}, "evidence")
    h3 = base._holder(repo, e2, base._dry())
    then = ec.report(repo, h3)
    assert then["claims"]["held"]["true"] and not then["claims"]["exact"]["true"]
    assert then["kinds"]["repro-fresh"]["strongest_class"] == "evidence-only"
    now = oot.report(repo, h3, [kept])
    assert _true(now, "no-impossible-record") and not _true(now, "exact-out-of-tree:repro-fresh")
    assert now["files"][0]["a_copy_of_the_record_in_the_tree"] == path
    # Of the commit it names it is what it was.
    assert oot.report(repo, h2, [kept])["files"][0]["class"] == "exact"


@pytest.mark.parametrize("name", ["7.json", "fresh_clone.json"])
def test_a_local_report_in_the_folder_of_observations_is_refused(order, name):
    repo, h2 = order["repo"], order["H2"]
    assert ev.status(repo, h2)["ok"]
    path = f"artifacts/release/observations/{order['E']}/{name}"
    tip = base._commit(repo, {path: _fresh(h2)}, "a local report among the observations")
    assert not ev.status(repo, tip)["ok"]
    assert not oot.report(repo, tip)["held_in_tree"]
    if name == "7.json":
        # Left as it is, and said (D230): D216's command reads the holder under such a
        # commit and does not ask whether the observations above it are admitted.
        assert ec.report(repo, tip)["claims"]["held"]["true"]


def test_a_receipt_is_made_again_from_the_files_and_a_changed_file_is_told(
    order, outside, monkeypatch, capsys, tmp_path
):
    repo, h2 = order["repo"], order["H2"]
    monkeypatch.setattr(oot, "ROOT", repo)
    a, b = _put(outside, "a.json", _fresh(h2, 1.0)), _put(outside, "b.json", _fresh(h2, 4.0))
    receipt = outside / "receipt.json"
    args = [str(a), str(b), "--ref", h2, "--another-machine", "b.json"]
    assert oot.main([*args, "--out", str(receipt), "--require", "repeated:repro-fresh"]) == 0
    text = receipt.read_text()
    held = json.loads(text)
    assert held["schema"] == oot.SCHEMA and held["ref"] == h2
    assert held["content_sha256"] == ev.tree_digest(repo, h2)
    assert held["rule_sha256"] == hashlib.sha256(Path(oot.__file__).read_bytes()).hexdigest()
    # The same files at the same commit give the same bytes: no time, no path.
    assert text == oot.dump(oot.report(repo, h2, [b, a], ["b.json"]))
    assert str(tmp_path) not in text and "utc" not in text.lower().replace("written_utc", "")
    assert oot.verify(repo, receipt, [a, b]) == []
    assert oot.main(["--verify", str(receipt), str(a), str(b)]) == 0
    # A file left out, a file changed, a file added, a receipt edited.
    assert oot.verify(repo, receipt, [a])[0] == "b.json: named by the receipt and not given"
    b.write_text(_fresh(h2, 5.0))
    assert "b.json: not the bytes the receipt names" in oot.verify(repo, receipt, [a, b])
    assert oot.main(["--verify", str(receipt), str(a), str(b)]) == 1
    b.write_text(_fresh(h2, 4.0))
    c = _put(outside, "c.json", _fresh(h2, 8.0))
    assert "c.json: given and not named by the receipt" in oot.verify(repo, receipt, [a, b, c])
    held["claims"]["exact-out-of-tree"]["true"] = True
    receipt.write_text(json.dumps(held))
    assert oot.verify(repo, receipt, [a, b]) == ["`claims` is not what the files give now"]
    held["rule_sha256"] = "0" * 64
    receipt.write_text(json.dumps(held))
    assert "another version of this script" in oot.verify(repo, receipt, [a, b])[0]
    receipt.write_text("{}")
    assert oot.main(["--verify", str(receipt)]) == 2
    capsys.readouterr()


def test_every_place_names_a_test_of_this_file_and_a_word_of_the_list():
    source = Path(__file__).read_text()
    assert len({p["place"] for p in oot.PLACES}) == len(oot.PLACES)
    for p in oot.PLACES:
        assert p["may"] in oot.MAY, p["place"]
        assert f"\ndef {p['shown_by']}(" in source, p["shown_by"]
    assert oot.PLACES[0]["may"] == "never"


# This repository ---------------------------------------------------------------------------


def _doc_ref() -> str:
    if ev._try(ROOT, "rev-parse", "--is-shallow-repository") != "false\n":
        pytest.skip("no git history here: a record's commit cannot be compared")
    if ev.resolve(ROOT, oot.DOC_REF) is None:
        pytest.skip("the tip of the tenth wave is not in this clone")
    return oot.DOC_REF


def test_the_tip_of_the_tenth_wave_has_no_file_outside_and_one_rig_run_that_did_not_pass():
    r = oot.report(ROOT, _doc_ref())
    assert r["is_holder"] and r["held_in_tree"] and r["files"] == [] and r["refused"] == []
    assert {n: r["claims"][n]["true"] for n in oot.BASE_CLAIMS} == {
        "no-impossible-record": True,
        "exact-out-of-tree": False,
        "clone-dataset-exact": False,
        "repeated": False,
        "second-environment": False,
    }
    rig = r["kinds"]["rig-smoke"]
    # D216's count of the rig's records that passed, and the run it does not read.
    assert (
        len(rig["attempts"])
        == ec.report(ROOT, oot.DOC_REF)["kinds"]["rig-smoke"]["attempts_in_strongest_class"]
    )
    assert len(rig["attempts"]) >= 2 and rig["strongest_class"] == "inputs-equal"
    assert rig["held_and_not_passed_in_that_class"] == [REAL_NOT_PASSED]
    assert not rig["repeated"]
    for kind in ("repro-fresh", "dataset-profile"):
        assert len(r["kinds"][kind]["attempts"]) == 1, kind
        assert r["kinds"][kind]["strongest_class"] == "evidence-only", kind


def test_a_copy_of_a_record_of_this_tree_is_exact_of_its_commit_and_no_second_attempt(tmp_path):
    """The one file of this repository these tests read from outside it is a copy of a
    record the tree holds: no report of the tip was made."""
    ref = _doc_ref()
    body = ev._git(ROOT, "show", f"{ref}:{REAL_FRESH}")
    f = _put(tmp_path, "copy.json", body)
    named = json.loads(body)["commit"]
    at_its_commit = oot.report(ROOT, named, [f])["files"][0]
    assert at_its_commit["class"] == "exact" and at_its_commit["counts"]
    assert at_its_commit["a_copy_of_the_record_in_the_tree"] is None
    r = oot.report(ROOT, ref, [f])
    entry = r["files"][0]
    assert entry["class"] == "evidence-only" and entry["measured_sha256"]
    assert entry["a_copy_of_the_record_in_the_tree"] == REAL_FRESH
    assert r["kinds"]["repro-fresh"]["attempts"] == [REAL_FRESH]
    assert r["kinds"]["repro-fresh"]["one_attempt_with_another"] == ["outside the tree: copy.json"]
    assert r["claims"] == oot.report(ROOT, ref)["claims"]


def test_the_block_of_the_document_is_what_the_script_writes_for_that_tip():
    ref = _doc_ref()
    text = oot.DOC.read_text()
    assert oot.doc_block(text) == oot.block(oot.report(ROOT, ref))
    assert ref[:12] in text and oot.DECISION in text
    for claim in oot.BASE_CLAIMS:
        assert f"`{claim}`" in text, claim
    for p in oot.PLACES:
        assert p["may"] in oot.doc_block(text)


def test_the_page_the_makefile_and_the_log_name_what_the_script_does():
    make = (ROOT / "Makefile").read_text()
    for target in ("evidence-out-of-tree", "evidence-out-of-tree-doc"):
        assert f"\n{target}:" in make
    assert (
        "evidence-out-of-tree" in ec.NEXT["exact"] and "evidence-out-of-tree" in ec.NEXT["repeated"]
    )
    text = oot.DOC.read_text()
    for word in ("--verify", "--another-machine", "For the owner", "not signed"):
        assert word in text, word
    assert f"**{oot.DECISION}." in (ROOT / "docs" / "DECISIONS.md").read_text()
    for pattern in sum(oot.NOT_PASSED_PATTERNS.values(), ()):
        assert ev.path_class(pattern.replace("*", "x")) == "record", pattern
    assert set(oot.NOT_PASSED_PATTERNS) == set(ev.RUNNABLE)


def test_the_command_exits_on_what_is_asked_for(capsys):
    ref = _doc_ref()
    assert oot.main(["--ref", ref]) == 0
    assert oot.main(["--ref", ref, "--require", "repeated:rig-smoke"]) == 1
    assert "asked for and not true: repeated:rig-smoke" in capsys.readouterr().out
    assert oot.main(["--ref", ref, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == oot.SCHEMA
