"""Several carries owed at once, rehearsed one after another in clones that are thrown
away (D261).

`scripts/post_holder_carry_sequence.py` calls the rehearsal of one carry (D249) for each
run and then makes the carries in one clone of HEAD, in the order given and in every
other. These tests hold, on the toy repositories of tests/test_release_holder.py with two
holders and a note at the last link of each: at a holder and at a commit of work the
sequence passes and the clone it was asked in has no new commit, note, ref or file; the
paths and the SHA-256 it prints are those of the carries made afterwards, in either
order; one carry, a run given twice, the newest holder given first, a hash that is not
the file's and a run already carried are each a failed step; and the script has no call
that sends. Nothing reads the network.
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
import post_holder_carry_sequence as cs  # noqa: E402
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

RUN_B, RUN_C = tn.RUN_B, tn.RUN_C
RUN_D = 50000000004  # the run at the second holder, recorded on top of it


def _two(toy: Path) -> tuple[list[dict], str, str]:
    """A toy as a wave with two holders leaves it: a holder, the record of its run on
    top with a note of the run at that commit; work; a second holder, the record of its
    run on top with a note of the run at that tip. Both notes as files, oldest first."""
    _, tip1 = _noted(toy, RUN_B)
    report = toy.parent / "report"
    out1 = report / f"post-holder-note-{RUN_B}.json"
    assert _run(pn.export, toy, RUN_B, out1)[0] == 0
    _commit(toy, {"b.txt": "the evidence of the first holder\n"})
    _, holder2 = _held(toy)
    assert _record(toy, _seen(holder2, RUN_D))[0] == 0
    tip2 = rh.head_of(toy)
    assert pc.note(toy, RUN_C, _seen(tip2, RUN_C), say=lambda s: None) == 0
    out2 = report / f"post-holder-note-{RUN_C}.json"
    assert _run(pn.export, toy, RUN_C, out2)[0] == 0
    return [_asked(RUN_B, out1), _asked(RUN_C, out2)], tip1, tip2


def _asked(run: int, out: Path, *, hashes: bool = True) -> dict:
    data = out.read_bytes()
    return {
        "run": run,
        "file": out,
        "file_sha256": ph._sha256(data) if hashes else None,
        "note_sha256": json.loads(data)["sha256"] if hashes else None,
    }


def _failed(report: dict) -> list[str]:
    return [s["step"] for s in report["steps"] if not s["ok"]]


def _steps(report: dict) -> list[str]:
    return [s["step"] for s in report["steps"]]


def test_at_a_holder_both_orders_pass_and_this_clone_is_untouched(toy: Path):
    asked, tip1, tip2 = _two(toy)
    clone = _clone(toy, "next-wave")  # the clone of the next wave: it has no note
    before = cr._state(clone)
    report = cs.rehearse(clone, asked)
    assert report["ok"] is True and _failed(report) == []
    assert cr._state(clone) == before and pc._note_blobs(clone) == {}
    assert report["schema"] == cs.SCHEMA and report["what"] == cs.WHAT
    assert report["head"] == tip2 and report["head_is_a_holder"] is True
    one, two = report["carries"]
    assert (one["run"], one["note_commit"]) == (RUN_B, tip1)
    assert (two["run"], two["note_commit"]) == (RUN_C, tip2)
    assert one["release_commit"] != two["release_commit"]
    assert one["record"]["path"] != two["record"]["path"]
    assert one["hashes_given"] == two["hashes_given"] == {"file": True, "note": True}
    # Both orders were walked, each made both commits, and the trees are one tree.
    assert [o["runs"] for o in report["orders"]] == [[RUN_B, RUN_C], [RUN_C, RUN_B]]
    assert [o["commits"] for o in report["orders"]] == [2, 2]
    assert len({o["tree"] for o in report["orders"]}) == 1
    assert report["still_owed"] == []
    steps = _steps(report)
    for order in (f"{RUN_B}, {RUN_C}", f"{RUN_C}, {RUN_B}"):
        assert (
            f"the order {order}: while HEAD is a holder every carry is refused and nothing "
            "is written" in steps
        )
    assert "kept" not in report
    said: list[str] = []
    cs.say_report(report, said.append)
    assert said[-1].startswith("POST-HOLDER CARRY SEQUENCE: PASS")
    assert any("the real carries are refused here" in s for s in said)
    assert json.loads(ph.dump(report)) == report  # one JSON object, as --json prints it


@pytest.mark.parametrize("real_order", [(0, 1), (1, 0)])
def test_the_records_foretold_are_the_records_the_carries_write(toy: Path, real_order):
    """At a commit of work: the same paths and bytes as at the holder, and the carries
    made for real, in either order, write them."""
    asked, tip1, tip2 = _two(toy)
    clone = _clone(toy, "next-wave")
    at_holder = cs.rehearse(clone, asked)
    assert at_holder["ok"] is True
    _commit(clone, {"a.txt": "the next wave's work\n"})
    before = cr._state(clone)
    at_work = cs.rehearse(clone, asked)
    assert at_work["ok"] is True and cr._state(clone) == before
    assert at_work["head_is_a_holder"] is False
    assert not [s for s in _steps(at_work) if "while HEAD is a holder" in s]
    for a, b in zip(at_holder["carries"], at_work["carries"], strict=True):
        assert a["record"] == b["record"] and a["message"] == b["message"]
    # The real carries, by the two steps the rehearsal stands for.
    for i in real_order:
        c = at_work["carries"][i]
        assert _run(pn.import_, clone, asked[i]["file"])[0] == 0
        assert _run(pc.carry, clone, c["run"])[0] == 0
        written = (clone / c["record"]["path"]).read_bytes()
        assert ph._sha256(written) == c["record"]["sha256"]
        assert len(written) == c["record"]["bytes"]
        assert _git(clone, "log", "-1", "--format=%s") == c["message"]
        assert _git(clone, "show", "--name-status", "--format=", "HEAD") == (
            f"A\t{c['record']['path']}"
        )
        assert ph.problems(clone) == []
    assert pc.problems(clone) == []
    assert _git(clone, "rev-parse", "HEAD^{tree}") == at_work["orders"][0]["tree"]
    assert pn.status(clone)["owed"] == []
    # After them there is nothing left to rehearse, and the sequence says for which run.
    again = cs.rehearse(clone, asked)
    assert again["ok"] is False and again["orders"] == []
    assert _failed(again) == [
        f"the carry of run {RUN_B} alone passes its rehearsal (D249)",
        f"the carry of run {RUN_C} alone passes its rehearsal (D249)",
    ]


def test_one_made_already_fails_for_that_run_alone(toy: Path):
    asked, tip1, tip2 = _two(toy)
    _commit(toy, {"a.txt": "the next wave's work\n"})
    assert _run(pc.carry, toy, RUN_B)[0] == 0  # the toy made the notes and has them
    before = cr._state(toy)
    report = cs.rehearse(toy, asked)
    assert report["ok"] is False and report["orders"] == []
    assert _failed(report) == [f"the carry of run {RUN_B} alone passes its rehearsal (D249)"]
    assert "no record of the run is in HEAD's tree" in report["steps"][2]["said"]
    assert cr._state(toy) == before


def test_one_carry_a_run_twice_or_the_newest_first_fails_and_nothing_is_written(toy: Path):
    asked, tip1, tip2 = _two(toy)
    clone = _clone(toy, "next-wave")
    before = cr._state(clone)

    one = cs.rehearse(clone, asked[:1])
    assert one["ok"] is False and _failed(one) == ["more than one carry is asked for"]
    assert one["carries"] == []

    twice = cs.rehearse(clone, [asked[0], asked[0]])
    assert twice["ok"] is False and twice["orders"] == []
    assert _failed(twice) == ["no run is given twice"]

    newest_first = cs.rehearse(clone, asked[::-1])
    assert newest_first["ok"] is False and newest_first["orders"] == []
    assert _failed(newest_first) == [
        "the carries are given oldest holder first: each note's commit is in the history "
        "of the next one's"
    ]
    # Each alone had passed: what is refused is the order, and the records are named.
    assert [c["alone_ok"] for c in newest_first["carries"]] == [True, True]
    assert cr._state(clone) == before and pc._note_blobs(clone) == {}


def test_a_wrong_hash_or_a_changed_file_fails_for_its_run_and_nothing_is_written(toy: Path):
    asked, tip1, tip2 = _two(toy)
    clone = _clone(toy, "next-wave")
    before = cr._state(clone)

    wrong = cs.rehearse(clone, [asked[0], asked[1] | {"file_sha256": "0" * 64}])
    assert wrong["ok"] is False and wrong["orders"] == []
    assert _failed(wrong) == [f"the carry of run {RUN_C} alone passes its rehearsal (D249)"]
    assert "the file's SHA-256 is the one given" in wrong["steps"][3]["said"]

    rec = json.loads(asked[0]["file"].read_bytes())
    rec["note"]["observed"]["run"]["conclusion"] = "failure"  # a green run made red
    changed = asked[0]["file"].with_name("changed.json")
    changed.write_bytes(ph.dump(rec))
    bad = cs.rehearse(clone, [_asked(RUN_B, changed, hashes=False), asked[1]])
    assert bad["ok"] is False and bad["orders"] == []
    assert _failed(bad) == [f"the carry of run {RUN_B} alone passes its rehearsal (D249)"]

    # The two files given to each other's run.
    crossed = cs.rehearse(
        clone,
        [asked[0] | {"file": asked[1]["file"]}, asked[1] | {"file": asked[0]["file"]}],
    )
    assert crossed["ok"] is False and crossed["orders"] == []
    assert cr._state(clone) == before and pc._note_blobs(clone) == {}


def test_without_the_hashes_the_report_says_the_files_were_not_held_to_any(toy: Path):
    asked, tip1, tip2 = _two(toy)
    bare = [_asked(a["run"], a["file"], hashes=False) for a in asked]
    report = cs.rehearse(toy, bare)
    assert report["ok"] is True
    assert [c["hashes_given"] for c in report["carries"]] == [{"file": False, "note": False}] * 2
    assert [c["file_sha256"] for c in report["carries"]] == [a["file_sha256"] for a in asked]
    said: list[str] = []
    cs.say_report(report, said.append)
    assert sum("(not held to a hash given)" in s for s in said) == 2


def test_keep_leaves_the_clone_of_the_order_given_with_both_carries_in_it(toy: Path):
    asked, tip1, tip2 = _two(toy)
    kept = toy.parent / "kept"
    report = cs.rehearse(toy, asked, keep=kept)
    assert report["ok"] is True and report["kept"] == str(kept)
    assert _git(kept, "symbolic-ref", "--short", "HEAD") == cr.BRANCH
    subjects = _git(kept, "log", "-2", "--format=%s").splitlines()
    assert subjects == [c["message"] for c in report["carries"]][::-1]
    for c in report["carries"]:
        assert ph._sha256((kept / c["record"]["path"]).read_bytes()) == c["record"]["sha256"]


def test_a_carry_is_read_from_one_word_of_the_command_line():
    h, g = "a" * 64, "B" * 64
    assert cs.parse_carry(f"7:/x/n.json:{h}:{g}") == {
        "run": 7, "file": Path("/x/n.json"), "file_sha256": h, "note_sha256": g.lower(),
    }  # fmt: skip
    assert cs.parse_carry("7:n.json") == {
        "run": 7, "file": Path("n.json"), "file_sha256": None, "note_sha256": None,
    }  # fmt: skip
    for bad in (
        "7",
        "x:n.json",
        "7:",
        f"7:n.json:{h}:{g}:more",
        "7:n.json:abc",
        "7:n.json:" + "z" * 64,
    ):
        with pytest.raises(cs.SequenceError):
            cs.parse_carry(bad)


def test_the_orders_walked_are_all_of_them_up_to_three_and_two_past_that():
    assert cs._orders(2) == [(0, 1), (1, 0)]
    assert len(cs._orders(3)) == 6 and cs._orders(3)[0] == (0, 1, 2)
    assert cs._orders(4) == [(0, 1, 2, 3), (3, 2, 1, 0)]


def test_the_command_refuses_a_bad_word_and_a_kept_clone_inside_the_working_copy(capsys):
    assert cs.main(["--carry", "not-a-carry"]) == 1
    assert "is not RUN:FILE" in capsys.readouterr().err
    code = cs.main(
        ["--carry", "1:a.json", "--carry", "2:b.json", "--keep", str(ROOT / "kept-here")]
    )
    assert code == 1 and "inside the working copy" in capsys.readouterr().err
    assert not (ROOT / "kept-here").exists()


def test_the_script_has_no_call_that_sends_and_reads_no_network():
    source = inspect.getsource(cs)
    code = source.split('"""', 2)[2]
    for word in ("push", "urllib", "GITHUB_TOKEN", "requests", "httpx"):
        assert word not in code, word
    assert not re.search(r'"(tag|remote|send-pack)"', code)


def test_the_sequence_is_in_the_makefile_and_the_documents():
    make = (ROOT / "Makefile").read_text()
    line = next(ln for ln in make.splitlines() if ln.startswith("post-holder-carry-sequence:"))
    assert "Writes nothing in this clone" in line and "Not part of validate" in line
    assert "post-holder-carry-sequence" in make.split(".PHONY:", 1)[1].splitlines()[0]
    assert "scripts/post_holder_carry_sequence.py $(foreach c,$(CARRIES),--carry $(c))" in make
    validate = next(ln for ln in make.splitlines() if ln.startswith("validate:"))
    assert "post-holder-carry-sequence" not in validate
    for page in ("docs/RELEASE.md", "docs/POST-HOLDER-NOTES-POLICY.md"):
        text = (ROOT / page).read_text()
        assert "make post-holder-carry-sequence" in text and cs.DECISION in text, page
    log = (ROOT / "docs" / "DECISIONS.md").read_text()
    assert f"**{cs.DECISION}. " in log
