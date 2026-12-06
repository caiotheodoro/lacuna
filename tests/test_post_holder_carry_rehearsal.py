"""The carry of a noted run, rehearsed in a clone that is thrown away (D249).

`scripts/post_holder_carry_rehearsal.py` walks `make post-holder-notes-import` and `make
post-holder-carry` in a clone of HEAD and names the file the real carry will write. These
tests hold, on the toy repositories of tests/test_release_holder.py: at a holder and at a
commit of work the rehearsal passes and the clone it was asked in has no new commit, note,
ref or file; the path and the SHA-256 it prints are those of the carry made afterwards;
a file changed by one byte, a hash that is not the file's, another run's id, a run already
recorded and a folder that grew are each a failed step; and the script has no call that
sends. Nothing reads the network.
"""

from __future__ import annotations

import inspect
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import post_holder_carry_rehearsal as cr  # noqa: E402
import post_holder_chain as pc  # noqa: E402
import post_holder_notes as pn  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_holder as rh  # noqa: E402
import test_post_holder_notes as tn  # noqa: E402
import test_post_holder_record as tp  # noqa: E402
import test_release_holder as th  # noqa: E402

_commit, _git = th._commit, th._git
_seen, _record, _held = tp._seen, tp._record, tp._held
_noted, _clone, _run = tn._noted, tn._clone, tn._run
toy = th.toy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

RUN_A, RUN_B, RUN_C = tn.RUN_A, tn.RUN_B, tn.RUN_C


def _exported(toy: Path, run: int = RUN_B) -> tuple[str, str, Path]:
    """A toy at a holder with a note of the run at its tip, and the note as a file."""
    work, tip = _noted(toy, run)
    out = toy.parent / "report" / f"post-holder-note-{run}.json"
    assert _run(pn.export, toy, run, out)[0] == 0
    return work, tip, out


def _all(repo: Path) -> tuple[str, str, str]:
    return cr._state(repo)


def _failed(report: dict) -> list[str]:
    return [s["step"] for s in report["steps"] if not s["ok"]]


def _steps(report: dict) -> list[str]:
    return [s["step"] for s in report["steps"]]


def test_at_a_holder_the_rehearsal_passes_and_this_clone_is_untouched(toy: Path):
    work, tip, out = _exported(toy)
    clone = _clone(toy, "next-wave")  # the clone of the next wave: it has no note
    before = _all(clone)
    data = out.read_bytes()
    report = cr.rehearse(
        clone, RUN_B, out,
        file_sha256=ph._sha256(data),
        note_sha256=json.loads(data)["sha256"],
    )  # fmt: skip
    assert report["ok"] is True and _failed(report) == []
    assert _all(clone) == before and pc._note_blobs(clone) == {}
    assert report["schema"] == cr.SCHEMA and report["what"] == cr.WHAT
    assert report["head"] == tip and report["head_is_a_holder"] is True
    assert report["note_commit"] == tip and report["release_commit"] == work
    assert report["file_sha256"] == ph._sha256(data)
    assert report["note_sha256"] == json.loads(data)["sha256"]
    # HEAD is a holder: the real carry is refused there, the rehearsal shows it and says
    # that the commit of work under its carry is its own.
    assert "while HEAD is a holder the carry is refused and nothing is written" in _steps(report)
    assert report["work_commit"].startswith("made in the clone")
    assert report["still_owed"] == []
    assert "kept" not in report
    said: list[str] = []
    cr.say_report(report, said.append)
    assert said[-1].startswith("POST-HOLDER CARRY REHEARSAL: PASS")
    assert any("the real carry is refused here" in s for s in said)
    assert json.loads(ph.dump(report)) == report  # one JSON object, as --json prints it


def test_the_record_foretold_is_the_record_the_carry_writes(toy: Path):
    """At the holder and again at the commit of work: the same path and the same bytes,
    and the carry made for real writes them."""
    work, tip, out = _exported(toy)
    clone = _clone(toy, "next-wave")
    at_holder = cr.rehearse(clone, RUN_B, out)
    assert at_holder["ok"] is True
    _commit(clone, {"a.txt": "the next wave's work\n"})
    before = _all(clone)
    at_work = cr.rehearse(clone, RUN_B, out)
    assert at_work["ok"] is True and _all(clone) == before
    assert at_work["head_is_a_holder"] is False and at_work["work_commit"] == "HEAD"
    assert "while HEAD is a holder the carry is refused and nothing is written" not in _steps(
        at_work
    )
    assert at_work["record"] == at_holder["record"] and at_work["message"] == at_holder["message"]
    # The real carry, by the two steps the rehearsal stands for.
    assert _run(pn.import_, clone, out)[0] == 0
    assert _run(pc.carry, clone, RUN_B)[0] == 0
    path = at_work["record"]["path"]
    written = (clone / path).read_bytes()
    assert ph._sha256(written) == at_work["record"]["sha256"]
    assert len(written) == at_work["record"]["bytes"]
    assert _git(clone, "log", "-1", "--format=%s") == at_work["message"]
    assert _git(clone, "show", "--name-status", "--format=", "HEAD") == f"A\t{path}"
    assert ph.problems(clone) == [] and pc.problems(clone) == []
    # After it there is nothing left to rehearse, and the rehearsal says why.
    again = cr.rehearse(clone, RUN_B, out)
    assert again["ok"] is False
    assert "no record of the run is in HEAD's tree" in _failed(again)


def test_the_rehearsal_reads_the_clone_that_made_the_note_too(toy: Path):
    """The clone that noted the run has the note already; the rehearsal's clone starts
    without it all the same, and the note of the asking clone is not touched."""
    work, tip, out = _exported(toy)
    before = _all(toy)
    report = cr.rehearse(toy, RUN_B, out)
    assert report["ok"] is True and _all(toy) == before
    assert list(pc._note_blobs(toy)) == [tip]


def test_a_wrong_hash_a_changed_file_or_another_run_fails_and_nothing_is_written(toy: Path):
    work, tip, out = _exported(toy)
    clone = _clone(toy, "next-wave")
    before = _all(clone)
    good = out.read_bytes()

    wrong = cr.rehearse(clone, RUN_B, out, file_sha256="0" * 64)
    assert wrong["ok"] is False and _failed(wrong) == ["the file's SHA-256 is the one given"]
    wrong = cr.rehearse(clone, RUN_B, out, note_sha256="0" * 64)
    assert wrong["ok"] is False and _failed(wrong) == ["the note's SHA-256 is the one given"]

    other = cr.rehearse(clone, RUN_C, out)
    assert other["ok"] is False and _failed(other) == ["the note is of the run asked for"]
    assert other["record"] is None

    rec = json.loads(good)
    rec["note"]["observed"]["run"]["conclusion"] = "failure"  # a green run made red, or back
    changed = out.with_name("changed.json")
    changed.write_bytes(ph.dump(rec))
    bad = cr.rehearse(clone, RUN_B, changed)
    assert bad["ok"] is False and bad["record"] is None
    assert _failed(bad) == [
        "the file is an export in the script's bytes and its note checks in this clone"
    ]
    assert "`sha256` is not the hash of the note's bytes" in bad["steps"][0]["said"]

    changed.write_bytes(good + b"\n")
    assert cr.rehearse(clone, RUN_B, changed)["ok"] is False
    missing = cr.rehearse(clone, RUN_B, out.with_name("no-such-file.json"))
    assert missing["ok"] is False and _failed(missing) == ["the file is read"]
    assert _all(clone) == before and pc._note_blobs(clone) == {}


def test_a_note_that_is_not_the_last_link_or_whose_folder_grew_fails(toy: Path):
    """One more record on top of the noted holder: the holder is no longer the last link
    and its folder has a record the note's `tree_tip` does not name."""
    work, tip, out = _exported(toy)
    assert _record(toy, _seen(tip, RUN_C))[0] == 0  # the noted run's own commit, recorded
    report = cr.rehearse(toy, RUN_B, out)
    assert report["ok"] is False and report["record"] is None
    failed = _failed(report)
    assert "the note's commit is the last link of its release commit's chain" in failed
    assert (
        "the folder has not grown since the holder: the note's `tree_tip` is its last record"
        in failed
    )
    assert "no record of any run at the note's commit is in HEAD's tree" in failed


def test_a_note_of_a_commit_this_history_does_not_have_fails(toy: Path):
    work, tip, out = _exported(toy)
    clone = _clone(toy, "next-wave")
    _git(clone, "checkout", "-q", "-b", "elsewhere", work)
    _commit(clone, {"a.txt": "another line of work\n"})
    report = cr.rehearse(clone, RUN_B, out)
    assert report["ok"] is False
    assert _failed(report) == ["the note's commit is HEAD or in its history"]


def test_a_last_link_of_an_older_chain_is_named_as_owed_all_the_same(toy: Path):
    """An older release whose holder's run was recorded on top of it, and work after
    that: the commit of the record is the last link of that chain and nothing was noted
    at it (sent with later commits, it has no run of its own). Its chain stays open after
    the carry of another run, and the rehearsal names it and does not call it paid."""
    _, old_holder = _held(toy)
    assert _record(toy, _seen(old_holder, RUN_A))[0] == 0
    old_tip = rh.head_of(toy)
    _commit(toy, {"a.txt": "work between\n"})
    work, tip, out = _exported(toy, RUN_C)
    report = cr.rehearse(toy, RUN_C, out)
    assert report["ok"] is True
    (o,) = report["still_owed"]
    assert (o["holder"], o["state"], o["noted_run"], o["due"]) == (
        old_tip, "open-carriable", None, True,
    )  # fmt: skip
    said: list[str] = []
    cr.say_report(report, said.append)
    (line,) = [s for s in said if s.startswith("owed after the carry all the same")]
    assert old_tip[:12] in line and f"no carry of run {RUN_C} pays it" in line


def test_keep_leaves_the_clone_with_the_carry_in_it(toy: Path):
    work, tip, out = _exported(toy)
    kept = toy.parent / "kept"
    report = cr.rehearse(toy, RUN_B, out, keep=kept)
    assert report["ok"] is True and report["kept"] == str(kept)
    assert _git(kept, "symbolic-ref", "--short", "HEAD") == cr.BRANCH
    assert (kept / report["record"]["path"]).is_file()
    assert _git(kept, "log", "-1", "--format=%s") == report["message"]


def test_the_command_refuses_a_kept_clone_inside_the_working_copy(capsys):
    code = cr.main(["1", "--file", "no-such-file.json", "--keep", str(ROOT / "kept-here")])
    assert code == 1 and "inside the working copy" in capsys.readouterr().err
    assert not (ROOT / "kept-here").exists()


def test_the_script_has_no_call_that_sends_and_reads_no_network():
    source = inspect.getsource(cr)
    code = source.split('"""', 2)[2]
    for word in ("push", "urllib", "GITHUB_TOKEN", "requests", "httpx"):
        assert word not in code, word
    assert not re.search(r'"(tag|remote|send-pack)"', code)


def test_the_rehearsal_is_in_the_makefile_and_the_documents():
    make = (ROOT / "Makefile").read_text()
    line = next(ln for ln in make.splitlines() if ln.startswith("post-holder-carry-rehearsal:"))
    assert "Writes nothing in this clone" in line and "Not part of validate" in line
    assert "post-holder-carry-rehearsal" in make.split(".PHONY:", 1)[1].splitlines()[0]
    assert "scripts/post_holder_carry_rehearsal.py $(RUN) --file $(FILE)" in make
    validate = next(ln for ln in make.splitlines() if ln.startswith("validate:"))
    assert "post-holder-carry-rehearsal" not in validate
    for page in ("docs/RELEASE.md", "docs/POST-HOLDER-NOTES-POLICY.md"):
        text = (ROOT / page).read_text()
        assert "make post-holder-carry-rehearsal" in text and cr.DECISION in text, page
    log = (ROOT / "docs" / "DECISIONS.md").read_text()
    assert f"**{cr.DECISION}. " in log


def test_tree_cap_pricing_and_the_cap_refusal_exit(monkeypatch, capsys):
    monkeypatch.setattr(cr.hygiene, "MAX_TREE_BYTES", 100)
    for visible, verdict, after in ((95, "cap_blocked", -5), (90, "fits_at_rehearsal_head", 0)):
        monkeypatch.setattr(cr.hygiene, "visible_tree_bytes", lambda repo, v=visible: v)
        cap = cr.tree_cap(ROOT, 10)
        assert cap["verdict"] == verdict and cap["headroom_after_record_bytes"] == after
        assert cap["future_work_bytes_priced"] is False
        assert "not a verdict after the ordinary work" in cap["meaning"]
    assert any("reprice the record in that tree" in step for step in cr.ORDER)
    report = {"ok": True, "steps": [], "tree_cap": {"verdict": "cap_blocked"}}
    monkeypatch.setattr(cr, "rehearse", lambda *a, **k: report)
    assert cr.main(["1", "--file", "x", "--json"]) == 3
    capsys.readouterr()


def test_an_export_inside_the_working_copy_is_refused_before_it_is_read():
    report = cr.rehearse(ROOT, 1, ROOT / "note-export.json")
    assert report["ok"] is False
    assert _failed(report) == ["the exported file is outside the working copy"]
