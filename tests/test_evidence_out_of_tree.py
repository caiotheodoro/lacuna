"""Reports of runs kept outside the tree, and the records in it, read together (D230).

`scripts/evidence_out_of_tree.py` reads a report of one of D202's three runs from a
place outside the clone and gives it the word a record in the tree has. These tests
make the order of D202 on a toy repository with the helpers of
`tests/test_evidence_completeness.py`, and hold the script to what it says it refuses:
a file inside the clone, a file named twice, a copy, a run that did not pass and is on
hand, a record in the tree made to read as of its own commit, and each place a report
kept outside may or may not be committed. Then they read this repository at the tip of
the tenth wave. No test clones, starts docker, runs a dataset test or reads the network,
and no report of this repository was made for them: every file "kept outside" here is
written by the test, or is a copy of a record the tree already holds.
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
