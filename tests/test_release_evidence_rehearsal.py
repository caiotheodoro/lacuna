"""The whole order of a release walked once on a toy repository, step by step (D240).

`docs/EVIDENCE-ORDER-RUNBOOK.md` lists the steps an integration takes from the last commit
of work to the note of the run at the tip: the first holder, the three runs, the commit of
their records, the second holder, the record of the hosted run on top of it, and the note
of the run at that commit. Each script has tests of its own part. This file takes every
step of the page in the page's order on one repository, with the calls the make targets
make, so that a step which only works after another is found here and not an hour into
the real walk.

What stands in for what. The holder is `release_holder.make` with the stand-ins of
tests/test_release_holder.py for the two builders. The three runs are functions that
write a small record of the right shape where the command says, as in
tests/test_release_evidence.py. A hosted run is a committed record of one given the toy's
commit id. Nothing here clones this repository, starts docker, runs a dataset test or
reads the network, and nothing here is evidence that the real runs pass: it is the order
and the words that are held.

Three calls are stopped on the way, each in the way a real one is: the clone leaves a
partial report, the process of the dataset profile is gone without a word, and the rig
fails and is run again. What `plan` and `collect` say of each is held.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import post_holder_chain as pc  # noqa: E402
import post_holder_notes as pn  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_evidence as ev  # noqa: E402
import release_holder as rh  # noqa: E402
import test_post_holder_record as tp  # noqa: E402
import test_release_evidence as te  # noqa: E402
import test_release_holder as th  # noqa: E402

toy = th.toy
_git, _commit = th._git, th._commit

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

RUNBOOK = ROOT / "docs" / "EVIDENCE-ORDER-RUNBOOK.md"
RUN_H2, RUN_O = 50000000001, 50000000002
# The files the stand-in runs read, as in tests/test_release_evidence.py, without the two
# release records: here the holder's own steps write those.
WORK = {k: v for k, v in te.WORK.items() if k not in (te.MANIFEST, te.REHEARSAL)}
# Each step of the page: its id, and what the cell of its command must name.
STEPS = (
    ("R0", "make release-evidence-plan"),
    ("R1", "make release-holder"),
    ("R2", "make validate"),
    ("R3", "make release-evidence-run KIND=repro-fresh"),
    ("R4", "make release-evidence-run KIND=dataset-profile"),
    ("R5", "make release-evidence-run KIND=rig-smoke"),
    ("R6", "make release-evidence-collect"),
    ("R7", "make release-evidence-register"),
    ("R8", "make release-evidence-commit"),
    ("R9", "make release-holder"),
    ("R10", "make release-evidence-status"),
    ("R11", "make post-holder-record RUN="),
    ("R12", "make post-holder-note RUN="),
    ("R13", "make post-holder-carry RUN="),
)


def _plan(repo: Path) -> str:
    return "\n".join(ev.plan_lines(repo))


def _stage(repo: Path) -> str | None:
    return ev.stage(repo)["stage"]


def _run(repo: Path, kind: str, runner, **kw) -> tuple[int, str]:
    said: list[str] = []
    return ev.run(repo, kind, runner=runner, say=said.append, **kw), "\n".join(said)


def _attempts(repo: Path, kind: str) -> list[dict]:
    return json.loads(ev.ledger_path(repo).read_text())["kinds"][kind]["attempts"]


def _gone() -> int:
    """The id of a process that has ended."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def _words(repo: Path) -> set[str]:
    report = ev.status(repo)
    return {
        r["relation"]["class"]
        for kind in ev.RUNNABLE
        for r in report["kinds"][kind]["records"].values()
    }


def _links(repo: Path, commit: str) -> list[str]:
    (c,) = [c for c in pc.chains(repo)["chains"] if c["release_commit"] == commit]
    return [link["state"] for link in c["links"]]


def test_the_whole_order_is_walked_in_the_order_of_the_page_with_three_calls_stopped(toy: Path):
    done: list[str] = []
    step = done.append

    # R0. The last commit of work.
    c = _commit(toy, WORK, "work")
    step("R0")
    assert _stage(toy) == "content" and "-> C, the last commit of work" in _plan(toy)
    # No run of the clone before the holder: the evidence order starts it at H1 (D202).
    code, said = _run(toy, "repro-fresh", te._runner(toy, []))
    assert code == 2 and "HEAD is not a holder" in said and not ev.ledger_path(toy).exists()

    # R1. The first holder.
    step("R1")
    assert th._make(toy)[0] == 0
    h1 = _git(toy, "rev-parse", "HEAD")
    assert rh.release_commit(toy) == c and rh.holders_of(toy) == [h1]

    # R2. The holder is checked before anything long is started at it or it is sent.
    step("R2")
    assert th._verify(toy)[0] == 0 and ev.dirty(toy) == []
    plan = _plan(toy)
    assert _stage(toy) == "runs" and "-> H1, a holder with no record of every run" in plan
    assert "to run here: repro-fresh, rig-smoke, dataset-profile" in plan
    assert "the note of the runs" not in plan  # no call was made yet

    # R3. The clone, stopped once with a partial report and taken up.
    step("R3")
    wrote: list = []
    clone = te._runner(toy, wrote, partial=True)
    code, said = _run(toy, "repro-fresh", clone)
    assert code == 3 and "left a partial report, which is never a pass" in said
    plan = _plan(toy)
    assert _stage(toy) == "runs" and ev.dirty(toy) == []
    assert "repro-fresh attempt 1: stopped (exit 3 with a partial report)" in plan
    assert "`run repro-fresh` takes it up" in plan
    # A stopped clone is not collected as a record: nothing is copied, and it is said.
    refused: list[str] = []
    assert ev.collect(toy, say=refused.append) == 1 and ev.dirty(toy) == []
    assert any("repro-fresh has no attempt that ended" in x for x in refused)
    code, said = _run(toy, "repro-fresh", clone)
    assert code == 0 and "taking up attempt 1" in said and "--resume" in wrote[-1]
    assert "repro-fresh attempt 1: ended, exit 0, reproduced; stopped and taken up 1 time(s)" in (
        _plan(toy)
    )

    # R4. The dataset profile, whose process went without a word: the note says `running`
    # and nothing else does. While the process is alive the attempt is not taken up.
    step("R4")
    profile = te._runner(toy, wrote)

    def killed(cmd, cwd):
        raise SystemExit(137)  # what is left when the session of the call is closed

    with pytest.raises(SystemExit):
        _run(toy, "dataset-profile", killed)
    (attempt,) = _attempts(toy, "dataset-profile")
    assert attempt["state"] == "running" and attempt["pid"] == os.getpid()
    note = json.loads(ev.ledger_path(toy).read_text())
    note["kinds"]["dataset-profile"]["attempts"][0]["pid"] = os.getppid()  # another, alive
    ev.ledger_path(toy).write_text(json.dumps(note))
    assert f"dataset-profile attempt 1: running in process {os.getppid()}" in _plan(toy)
    before = len(wrote)
    code, said = _run(toy, "dataset-profile", profile)
    assert code == 2 and f"is being run by process {os.getppid()}" in said and len(wrote) == before
    gone = _gone()
    note["kinds"]["dataset-profile"]["attempts"][0]["pid"] = gone
    ev.ledger_path(toy).write_text(json.dumps(note))
    plan = _plan(toy)
    assert f"dataset-profile attempt 1: began {attempt['started_utc']} and did not end" in plan
    assert f"process {gone} is gone and wrote no end. `run dataset-profile` takes it up" in plan
    # The clone ended, in the note: `plan` no longer asks for it, and says why.
    assert "repro-fresh ended at this tree (attempt 1, exit 0, reproduced): `collect`" in plan
    assert "to run here: rig-smoke, dataset-profile" in plan
    assert "release_evidence.py run repro-fresh" not in plan
    code, said = _run(toy, "dataset-profile", profile)
    assert code == 0 and "taking up attempt 1 of dataset-profile, which did not end" in said
    (attempt,) = _attempts(toy, "dataset-profile")
    assert attempt["state"] == "ended" and attempt["passed"] and len(attempt["taken_up_utc"]) == 1
    assert attempt["stops"][0]["why"] == f"process {gone} was gone and had written no end"

    # R5. The rig, which fails once and is run again: both attempts stay in the note.
    step("R5")
    code, said = _run(toy, "rig-smoke", te._runner(toy, wrote, code=1))
    assert code == 1 and "no record written" in said
    assert "rig-smoke attempt 1: ended, exit 1, no record written" in _plan(toy)
    code, said = _run(toy, "rig-smoke", te._runner(toy, wrote))
    assert code == 1 and "not run again without --again" in said
    assert _run(toy, "rig-smoke", te._runner(toy, wrote), again=True)[0] == 0
    assert ev.dirty(toy) == [] and _git(toy, "rev-parse", "HEAD") == h1
    plan = _plan(toy)
    assert "to run here: nothing; every kind asked for has an attempt that ended" in plan
    assert "rig-smoke attempt 2: ended, exit 0, passed" in plan and _stage(toy) == "runs"

    # R6. The records come into the working copy, and what the note alone knows is said.
    step("R6")
    said_: list[str] = []
    assert ev.collect(toy, say=said_.append) == 0
    text = "\n".join(said_)
    short = h1[:7]
    records = sorted([te.FRESH.format(short), te.RIG.format(short), te.PROFILE])
    assert ev.dirty(toy) == records
    assert "attempt 1 of repro-fresh stopped and was taken up 1 time(s) before it ended" in text
    assert "The report says which steps were not run again." in text
    assert "attempt 1 of dataset-profile stopped and was taken up 1 time(s)" in text
    assert "It was run again from its start, and the record does not say so." in text
    assert "not copied, and to be said where the record is registered: rig-smoke attempt 1" in text
    assert _stage(toy) == "collected"

    # R7. The registration in the paths the commit allows: the generated half by the
    # script, the written half by hand, and the script again (D261). The toy has none of
    # the scripts that write a generated file, which `register` says; the walk with
    # stand-ins for them is tests/test_release_evidence_register.py.
    step("R7")
    reg: list[str] = []
    assert ev.register(toy, say=reg.append) == 0
    assert reg[0] == "evidence: generated fixedpoint reached after 1 pass(es)"
    assert all("is not in this repository" in ln for ln in reg[1:-1]) and len(reg) > 2
    (toy / "docs/REPRODUCE.md").write_text(f"runs\nof {short}\n")
    (toy / "docs/DECISIONS.md").write_text("log\nthe walk, and each call that stopped\n")
    assert ev.register(toy, say=reg.append, check=True) == 0
    assert ev.commit_problems(toy) == [] and _stage(toy) == "collected"

    # R8. The commit of the records alone.
    step("R8")
    assert ev.commit(toy, say=said_.append) == 0
    e = _git(toy, "rev-parse", "HEAD")
    assert ev.evidence_only(toy, e) and rh.parents(toy, e) == [h1]
    assert _stage(toy) == "evidence" and not ev.status(toy)["ok"]
    assert rh.release_commit(toy) == e and rh.holders_of(toy) == []

    # R9. The second holder: the tip.
    step("R9")
    assert th._make(toy)[0] == 0
    h2 = _git(toy, "rev-parse", "HEAD")
    assert rh.release_commit(toy) == e and rh.parents(toy, h2) == [e]

    # R10. The checks of the tip before it is sent.
    step("R10")
    assert th._verify(toy)[0] == 0
    report = ev.status(toy)
    assert report["ok"] and report["is_holder"] and _stage(toy) == "final"
    assert _words(toy) == {"evidence-only"}
    plan = _plan(toy)
    assert "every kind asked for has a record that holds here and passed" in plan
    assert f"1 commit(s) release {e[:12]}, the hosted run of 0 recorded in this tree" in plan
    assert f"the run at {h2[:12]} (the last link) is in no file of this tree and cannot be" in plan
    # The note of the runs is of the first holder's tree, and says so: none of it is used.
    assert f"the note of the runs is of {h1[:12]}, whose files are not HEAD's" in plan
    assert _links(toy, e) == ["open-inherent"]

    # R11. After the send: the hosted run at the second holder, recorded on top of it.
    step("R11")
    assert tp._record(toy, tp._seen(h2, RUN_H2))[0] == 0
    o = _git(toy, "rev-parse", "HEAD")
    assert rh.parents(toy, o) == [h2] and rh.release_commit(toy) == e
    assert ev.status(toy)["ok"] and _stage(toy) == "final" and _words(toy) == {"evidence-only"}
    assert th._verify(toy)[0] == 0 and ph.problems(toy) == []
    assert _links(toy, e) == ["recorded", "open-inherent"]
    plan = _plan(toy)
    assert f"2 commit(s) release {e[:12]}, the hosted run of 1 recorded in this tree" in plan
    assert f"the run at {o[:12]} (the last link) is in no file of this tree and cannot be" in plan

    # R12. The run at that commit is the last link: a note, and no commit.
    step("R12")
    (owed,) = pn.status(toy)["owed"]
    assert (owed["holder"], owed["state"], owed["due"]) == (o, "open-inherent", False)
    assert pc.note(toy, RUN_O, tp._seen(o, RUN_O), say=lambda _: None) == 0
    assert _git(toy, "rev-parse", "HEAD") == o and ev.dirty(toy) == []
    assert ev.status(toy)["ok"] and th._verify(toy)[0] == 0 and pc.problems(toy) == []
    assert _links(toy, e) == ["recorded", "noted"]
    (owed,) = pn.status(toy)["owed"]
    assert owed["due"] is False and owed["noted_run"] == RUN_O
    plan = _plan(toy)
    assert f"the run at {o[:12]} (the last link) is held by a note of this clone" in plan
    assert f"(run {RUN_O}, success), not by the tree" in plan

    # R13. The next commit of work: the note falls due and is carried, and the chain closes.
    step("R13")
    _commit(toy, {"src/a.py": "a = 2\n"}, "the next work")
    (owed,) = pn.status(toy)["owed"]
    assert owed["due"] is True and f"carry {RUN_O}" in owed["how"]
    assert _stage(toy) == "content"  # the order begins again
    assert pc.carry(toy, RUN_O, say=lambda _: None) == 0
    assert pn.status(toy)["owed"] == [] and _links(toy, e) == ["recorded", "recorded"]
    assert ph.problems(toy) == [] and pc.problems(toy) == []

    assert done == [s for s, _ in STEPS]


# The page ---------------------------------------------------------------------------------


def _rows() -> list[tuple[str, str]]:
    """(step, the cell of its command) for every row of the page's table of steps."""
    out = []
    for line in RUNBOOK.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"R[0-9]+", cells[0]):
            out.append((cells[0], cells[2]))
    return out


def test_the_page_has_the_steps_of_the_walk_in_its_order_with_its_commands():
    rows = _rows()
    assert [step for step, _ in rows] == [step for step, _ in STEPS]
    for (step, cell), (_, names) in zip(rows, STEPS, strict=True):
        assert names in cell, (step, names)
    # The clone is not started before the holder is checked, and nothing is sent before
    # the tip is.
    text = RUNBOOK.read_text()
    steps = dict(rows)
    assert "make validate" in steps["R2"] and "make validate" in steps["R10"]
    assert text.index("| R2 |") < text.index("| R3 |") < text.index("| R10 |")
    assert "No script here sends it." in text


def test_every_target_the_page_names_is_in_the_makefile():
    make = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:")).split()
    named = set(re.findall(r"`make ([a-z0-9-]+)", RUNBOOK.read_text()))
    assert {"release-evidence-rehearsal", "release-holder-resume", "post-holder-last-link"} <= named
    for target in sorted(named):
        assert re.search(rf"^{re.escape(target)}:", make, re.M), target
        assert target in phony, target
    assert "tests/test_release_evidence_rehearsal.py" in make
    for page in ("docs/RELEASE.md", "docs/REPRODUCE.md"):
        assert "docs/EVIDENCE-ORDER-RUNBOOK.md" in (ROOT / page).read_text(), page


def test_the_page_names_each_thing_plan_prints_of_an_attempt_in_the_scripts_words():
    """The table of a call that stopped is `attempt_line`'s words, state by state."""
    text = RUNBOOK.read_text()
    gone = _gone()
    lines = {
        "ended": ev.attempt_line("k", {"n": 1, "state": "ended", "returncode": 0, "verdict": "v"}),
        "stopped": ev.attempt_line("k", {"n": 1, "state": "stopped", "why": "w"}),
        "gone": ev.attempt_line("k", {"n": 1, "state": "running", "pid": gone, "started_utc": "T"}),
        "alive": ev.attempt_line(
            "k", {"n": 1, "state": "running", "pid": os.getppid(), "started_utc": "T"}
        ),
    }
    assert lines["ended"] == "k attempt 1: ended, exit 0, v" and "`ended, exit 0, ...`" in text
    assert lines["stopped"] == "k attempt 1: stopped (w). `run k` takes it up"
    assert "`stopped (...)`" in text
    assert lines["gone"] == (
        f"k attempt 1: began T and did not end: process {gone} is gone and wrote no end. "
        "`run k` takes it up"
    )
    assert "`began ... and did not end: process N is gone and wrote no end`" in text
    assert lines["alive"] == f"k attempt 1: running in process {os.getppid()} since T"
    assert "`running in process N since ...`" in text
    # An attempt of a note written before D240 has no process id: it is not called alive.
    old = ev.attempt_line("k", {"n": 1, "state": "running", "started_utc": "T"})
    assert "process not noted is gone" in old


# What `plan` and `collect` say of the note, case by case -----------------------------------


@pytest.fixture
def held(toy: Path) -> Path:
    _commit(toy, WORK, "work")
    assert th._make(toy)[0] == 0
    return toy


def test_plan_reads_the_note_and_writes_nothing(held: Path):
    assert not ev.ledger_path(held).exists()
    _plan(held)
    assert not ev.ledger_path(held).exists()  # reading makes no note
    assert _run(held, "rig-smoke", te._runner(held, []))[0] == 0
    before = th._everything(held)
    plan = _plan(held)
    assert th._everything(held) == before
    assert "rig-smoke attempt 1: ended, exit 0, passed" in plan
    assert "rig-smoke ended at this tree (attempt 1, exit 0, passed): `collect` copies it" in plan
    assert "to run here: repro-fresh, dataset-profile" in plan
    ev.ledger_path(held).write_text("{not json")
    assert "is not JSON and is not read" in _plan(held)
    assert "to run here: repro-fresh, rig-smoke, dataset-profile" in _plan(held)


def test_a_kind_that_ended_and_did_not_pass_is_not_said_to_be_ready_to_collect(held: Path):
    assert _run(held, "repro-fresh", te._runner(held, [], "failed", 1))[0] == 1
    plan = _plan(held)
    assert "repro-fresh ended at this tree (attempt 1, exit 1, failed): it did not pass" in plan
    assert "`run repro-fresh --again` is another attempt" in plan


def test_an_interrupt_is_noted_with_its_reason_and_shown(held: Path):
    def stops(cmd, cwd):
        raise KeyboardInterrupt

    assert _run(held, "rig-smoke", stops)[0] == 3
    (attempt,) = _attempts(held, "rig-smoke")
    assert attempt["state"] == "stopped" and attempt["stops"][0]["why"] == "interrupted"
    assert "rig-smoke attempt 1: stopped (interrupted). `run rig-smoke` takes it up" in _plan(held)
    assert _run(held, "rig-smoke", te._runner(held, []))[0] == 0
    said: list[str] = []
    for kind in ("repro-fresh", "dataset-profile"):
        assert _run(held, kind, te._runner(held, []))[0] == 0
    assert ev.collect(held, say=said.append) == 0
    text = "\n".join(said)
    assert "attempt 1 of rig-smoke stopped and was taken up 1 time(s) before it ended" in text
    assert "(interrupted). It was run again from its start, and the record does not say so" in text
    # A kind that ended at its first call has no such line.
    assert "of repro-fresh stopped" not in text and "of dataset-profile stopped" not in text


def test_an_attempt_begun_after_the_record_that_is_copied_and_not_ended_is_named(held: Path):
    for kind in ev.RUNNABLE:
        assert _run(held, kind, te._runner(held, []))[0] == 0

    def stops(cmd, cwd):
        raise KeyboardInterrupt

    assert _run(held, "rig-smoke", stops, again=True)[0] == 3
    said: list[str] = []
    assert ev.collect(held, say=said.append) == 1  # the kind's last attempt did not end
    text = "\n".join(said)
    assert "is attempt 1 of rig-smoke: passed" in text
    assert "began after the record that was copied, and did not end: rig-smoke attempt 2" in text
    assert "the last attempt of rig-smoke did not end: `run rig-smoke`" in text
    assert "rig-smoke has no attempt that ended" not in text
