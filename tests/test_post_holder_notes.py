"""The policy for post-holder notes, and a note's way from one clone to the next (D231).

`scripts/post_holder_notes.py` holds the owner's choices as data, says what this clone
owes, writes a note to a file outside the working copy and attaches it in another clone,
reads a remote's notes ref, and prints the one command of a send only if the owner chose
it. These tests hold, on the toy repositories of tests/test_release_holder.py: the default
never sends; an exported note attached in a second clone is the first clone's note byte
for byte and is carried there; every way of changing the file is refused with nothing
written; each relation to a remote gets its word; `send-plan` refuses by default and runs
no send when it does not; `trigger-check` does not take an empty answer as evidence when
the host has no such ref. The remote is a bare repository on disk and the host's API is a
function: nothing reads the network.
"""

from __future__ import annotations

import inspect
import json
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
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import test_post_holder_record as tp  # noqa: E402
import test_release_holder as th  # noqa: E402

_commit, _git = th._commit, th._git
_seen, _record, _held, _tip = tp._seen, tp._record, tp._held, tp._tip
toy = th.toy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

RUN_A, RUN_B, RUN_C = 50000000001, 50000000002, 50000000003


def _noted(repo: Path, run: int = RUN_B) -> tuple[str, str]:
    """A holder with one record on top and a note of the run at that tip."""
    work, holder = _held(repo)
    assert _record(repo, _seen(holder))[0] == 0
    tip = _git(repo, "rev-parse", "HEAD")
    assert pc.note(repo, run, _seen(tip, run), say=lambda s: None) == 0
    return work, tip


def _run(fn, *args, **kw) -> tuple[int, str]:
    said: list[str] = []
    code = fn(*args, say=said.append, **kw)
    return (code[0] if isinstance(code, tuple) else code), "\n".join(said)


def _clone(repo: Path, name: str = "clone") -> Path:
    clone = repo.parent / name
    _git(repo.parent, "clone", "-q", f"file://{repo}", str(clone))
    return clone


def _bare(repo: Path) -> Path:
    """A bare repository that has the toy's branch, as the toy's `origin`."""
    bare = repo.parent / "host.git"
    _git(repo.parent, "init", "-q", "--bare", "-b", "main", str(bare))
    _git(repo, "remote", "add", "origin", f"file://{bare}")
    _git(repo, "push", "-q", "origin", "main")
    return bare


def _refs(repo: Path) -> str:
    return _git(repo, "for-each-ref")


# The policy -----------------------------------------------------------------------------------


def test_the_default_sends_nothing_and_only_the_owner_can_choose_a_send(monkeypatch):
    assert pn.policy_problems() == []
    assert pn.DEFAULT in pn.CHOICES and pn.DEFAULT != "send-ref"
    assert set(pn.CHOICES) == {"no-notes", "keep-local", "file-beside-report", "send-ref"}
    p = pn.policy()
    assert p["schema"] == pn.POLICY_SCHEMA and p["notes_ref"] == pc.NOTES_REF
    assert p["in_force"] == (pn.OWNER_CHOICE or pn.DEFAULT)
    assert p["ref_may_be_sent"] is (pn.OWNER_CHOICE == "send-ref")
    said: list[str] = []
    pn.say_policy(said.append)
    assert sum("(default)" in s for s in said) == 1
    # A default that sends, and a choice that is not one, are named.
    monkeypatch.setattr(pn, "DEFAULT", "send-ref")
    assert any("only the owner's choice can" in w for w in pn.policy_problems())
    monkeypatch.setattr(pn, "DEFAULT", "file-beside-report")
    monkeypatch.setattr(pn, "OWNER_CHOICE", "whatever")
    assert any("not one of the choices" in w for w in pn.policy_problems())
    monkeypatch.setattr(pn, "OWNER_CHOICE", "keep-local")
    assert pn.policy()["in_force"] == "keep-local" and pn.policy()["ref_may_be_sent"] is False
    monkeypatch.setattr(pn, "OWNER_CHOICE", "send-ref")
    assert pn.policy()["ref_may_be_sent"] is True and pn.policy_problems() == []


def test_the_tree_as_committed_has_no_owner_choice_without_an_entry_that_says_so():
    # The owner's choice is one line of the script and one entry of the log, together.
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    if pn.OWNER_CHOICE is None:
        assert pn.in_force() == pn.DEFAULT
    else:
        assert f'OWNER_CHOICE = "{pn.OWNER_CHOICE}"' in decisions


# What is owed ---------------------------------------------------------------------------------


def test_status_says_what_is_owed_and_when_it_falls_due(toy: Path):
    work, holder = _held(toy)
    s = pn.status(toy)
    assert s["schema"] == pn.STATUS_SCHEMA and s["notes"] == [] and s["problems"] == []
    assert s["notes_ref_commit"] is None and s["ref_is_a_holder"] is True
    (o,) = s["owed"]
    assert (o["holder"], o["state"], o["due"], o["noted_run"]) == (
        holder, "open-inherent", False, None,
    )  # fmt: skip
    assert "`note RUN`" in o["how"]
    # Noted at the tip: still not due, and the next step is the file.
    assert pc.note(toy, RUN_A, _seen(holder), say=lambda s: None) == 0
    s = pn.status(toy)
    (n,) = s["notes"]
    assert n["commit"] == holder and n["run"] == RUN_A and n["conclusion"] == "success"
    assert n["checks"] is True and n["in_tree"] is False and n["release_commit"] == work
    assert n["sha256"] == ph._sha256(pn._note_bytes(toy, holder))
    assert s["notes_ref_commit"] == _git(toy, "rev-parse", pc.NOTES_REF)
    (o,) = s["owed"]
    assert o["due"] is False and o["noted_run"] == RUN_A and "export" in o["how"]
    # Work on top: due, and the way to pay is `carry`.
    _commit(toy, {"a.txt": "later\n"})
    (o,) = pn.status(toy)["owed"]
    assert o["due"] is True and o["state"] == "noted" and f"carry {RUN_A}" in o["how"]
    assert pc.carry(toy, RUN_A, say=lambda s: None) == 0
    s = pn.status(toy)
    assert s["owed"] == [] and s["notes"][0]["in_tree"] is True and s["problems"] == []
    said: list[str] = []
    pn.say_status(s, said.append)
    assert any("owed: nothing" in x for x in said) and any("in this tree too" in x for x in said)


def test_a_noted_holder_under_a_head_that_is_a_holder_still_is_owed_and_not_due(toy: Path):
    """D249. A commit that changes no file leaves HEAD a holder, and the noted holder is no
    longer the last link. `carry` refuses at a holder, so `status` must not call the run
    due there; with a commit of work on top it is due, and the carry pays it."""
    work, tip = _noted(toy)
    _git(toy, "commit", "-q", "--allow-empty", "-m", "nothing changed")
    assert rh.release_commit(toy) == work and rh.head_of(toy) != tip
    code, said = _run(pc.carry, toy, RUN_B)
    assert code == 1 and "without --carried" in said
    s = pn.status(toy)
    assert s["ref_is_a_holder"] is True
    (o,) = [o for o in s["owed"] if o["holder"] == tip]
    assert (o["state"], o["noted_run"], o["due"]) == ("noted", RUN_B, False)
    assert "not yet" in o["how"] and "carry" in o["how"] and "refused" in o["how"]
    assert not [o for o in s["owed"] if o["due"]]
    _commit(toy, {"a.txt": "later\n"})
    (o,) = [o for o in pn.status(toy)["owed"] if o["holder"] == tip]
    assert o["due"] is True and f"carry {RUN_B}" in o["how"]
    assert pc.carry(toy, RUN_B, say=lambda s: None) == 0
    assert not [o for o in pn.status(toy)["owed"] if o["holder"] == tip]


def test_a_clone_without_the_note_owes_the_run_and_is_told_both_ways_to_pay(toy: Path):
    work, tip = _noted(toy)
    clone = _clone(toy)
    _commit(clone, {"a.txt": "next wave\n"})
    s = pn.status(clone)
    assert s["notes"] == [] and s["notes_ref_commit"] is None
    (o,) = s["owed"]
    assert o["state"] == "open-carriable" and o["due"] is True and o["holder"] == tip
    assert "import FILE" in o["how"] and "--carried" in o["how"]


# A note as a file -----------------------------------------------------------------------------


def test_an_exported_note_is_attached_in_another_clone_byte_for_byte_and_carried(toy: Path):
    work, tip = _noted(toy)
    refs, head = _refs(toy), _git(toy, "rev-parse", "HEAD")
    # Not inside the working copy, under any name.
    for inside in (toy / "note.json", toy / "release" / "note.json", toy / ".git" / "note.json"):
        code, said = _run(pn.export, toy, RUN_B, inside)
        assert code == 1 and "inside the working copy" in said and not inside.exists()
    out = toy.parent / "report" / "note.json"
    code, said = _run(pn.export, toy, RUN_C, out)
    assert code == 1 and "0 notes" in said and not out.exists()
    code, said = _run(pn.export, toy, RUN_B, out)
    assert code == 0 and said.endswith("nothing was sent and no commit was made"), said
    data = out.read_bytes()
    rec = json.loads(data)
    assert tuple(rec) == pn.EXPORT_KEYS and data == ph.dump(rec)
    assert rec["schema"] == pn.EXPORT_SCHEMA and rec["what"] == pn.EXPORT_WHAT
    assert rec["commit"] == tip and rec["note"] == pc.notes(toy)[tip]
    assert rec["sha256"] == ph._sha256(pn._note_bytes(toy, tip))
    assert rec["sha256"] in said and ph._sha256(data) in said
    # A second reading of the same run is other bytes: the hash names a reading.
    again = _seen(tip, RUN_B) | {"read_at": "2001-01-01T00:00:00Z"}
    assert again["read_at"] != rec["note"]["observed"]["read_at"]
    assert ph._sha256(ph.dump(pc.new_note(toy, again, work))) != rec["sha256"]
    # The export changed nothing of the clone it was made in.
    assert _refs(toy) == refs and _git(toy, "rev-parse", "HEAD") == head
    assert _git(toy, "status", "--porcelain") == ""

    clone = _clone(toy)
    assert pc.notes(clone) == {} and pn.export_problems(clone, data)[1] == []
    before = _git(clone, "rev-parse", "HEAD")
    code, said = _run(pn.import_, clone, out)
    assert code == 0 and f"HEAD is {before[:12]} still" in said, said
    assert pn._note_bytes(clone, tip) == pn._note_bytes(toy, tip)
    assert pc.problems(clone) == [] and ph.problems(clone) == [] and _tip(clone) == []
    assert _git(clone, "rev-parse", "HEAD") == before == tip
    assert _git(clone, "status", "--porcelain") == ""
    assert rh.release_commit(clone) == work and rh.holder_problems(clone, work) == []
    # Twice is once.
    at = _git(clone, "rev-parse", pc.NOTES_REF)
    code, said = _run(pn.import_, clone, out)
    assert code == 0 and "already, byte for byte" in said
    assert _git(clone, "rev-parse", pc.NOTES_REF) == at
    # The next release's first step, in the clone that did not make the note.
    later = _commit(clone, {"a.txt": "next wave\n"})
    assert pc.carry(clone, RUN_B, say=lambda s: None) == 0
    path = f"{rm.observation_prefix(work)}{RUN_B}.json"
    assert _git(clone, "diff", "--name-only", later, "HEAD").splitlines() == [path]
    assert json.loads((clone / path).read_text())["observed"] == rec["note"]["observed"]
    assert pn.status(clone)["owed"] == [] and pc.problems(clone) == []
    # Once the run is in the tree an import has nothing to do.
    third = _clone(clone, "third")
    code, said = _run(pn.import_, third, out)
    assert code == 1 and "it needs no note" in said and pc.notes(third) == {}


def test_a_changed_export_is_refused_and_nothing_is_written(toy: Path):
    work, tip = _noted(toy)
    out = toy.parent / "note.json"
    assert _run(pn.export, toy, RUN_B, out)[0] == 0
    rec = json.loads(out.read_bytes())
    clone = _clone(toy)
    refs = _refs(clone)

    def refused(changed: dict | bytes) -> str:
        bad = toy.parent / "bad.json"
        bad.write_bytes(changed if isinstance(changed, bytes) else ph.dump(changed))
        code, said = _run(pn.import_, clone, bad)
        assert code == 1 and _refs(clone) == refs and pc.notes(clone) == {}, said
        assert _git(clone, "status", "--porcelain") == ""
        return said

    def note_with(**kw) -> dict:
        note = json.loads(json.dumps(rec["note"]))
        note.update(kw)
        return {**rec, "note": note, "sha256": ph._sha256(ph.dump(note))}

    assert "not JSON" in refused(b"green, trust me")
    assert "not a file of schema" in refused({"schema": "x"})
    assert "not a file of schema" in refused(rec["note"])  # the note itself is not an export
    assert "its keys are" in refused({**rec, "verdict": "released"})
    assert "not the bytes the script writes" in refused(json.dumps(rec).encode())
    assert "`what` is not the script's sentence" in refused({**rec, "what": "a release"})
    assert "names the ref" in refused({**rec, "notes_ref": "refs/notes/commits"})
    assert "not a commit's full id" in refused({**rec, "commit": tip[:12]})
    assert "is not in this clone" in refused({**rec, "commit": "1" * 40})
    # One word of the run changed: with the old hash, and with a hash made to match.
    red = json.loads(json.dumps(rec["note"]))
    red["observed"]["run"]["conclusion"] = "failure"
    assert "`sha256` is not the hash" in refused({**rec, "note": red})
    said = refused({**rec, "note": red, "sha256": ph._sha256(ph.dump(red))})
    assert f"note on {tip[:12]}" in said  # ci_runs' own check of the record names it
    # The note on another commit, the release commit named wrongly, a lie about the tree.
    assert "names holder" in refused({**rec, "commit": work})
    assert "`tree_tip`" in refused(note_with(tree_tip=None))
    assert f"note on {tip[:12]}" in refused(note_with(release_commit=tip))
    assert "its keys are" in refused(note_with(verdict="released"))
    # The file as written is still good, and a clone that has another note on the commit
    # keeps it.
    assert pn.export_problems(clone, out.read_bytes())[1] == []
    assert pc.note(clone, RUN_C, _seen(tip, RUN_C), say=lambda s: None) == 0
    kept = pn._note_bytes(clone, tip)
    code, said = _run(pn.import_, clone, out)
    assert code == 1 and "added once and never replaced" in said
    assert pn._note_bytes(clone, tip) == kept


# The remote -----------------------------------------------------------------------------------


def test_each_way_the_ref_stands_to_a_remote_has_its_word(toy: Path):
    _bare(toy)
    assert set(pn.RELATIONS) >= set(pn.SENDABLE)
    assert _run(pn.remote, toy)[1].splitlines()[2].startswith("absent-both")
    work, holder = _held(toy)
    assert pc.note(toy, RUN_A, _seen(holder), say=lambda s: None) == 0
    first = _git(toy, "rev-parse", pc.NOTES_REF)
    refs = _refs(toy)
    code, said = _run(pn.remote, toy)
    assert code == 0 and "local-only" in said and first in said
    assert said.endswith("nothing was fetched, sent or written") and _refs(toy) == refs
    assert pn.ls_remote(toy, "origin") is None
    # The test sends the ref to a directory on disk; the script has no way to.
    _git(toy, "push", "-q", "origin", "main", f"{pc.NOTES_REF}:{pc.NOTES_REF}")
    assert pn.ls_remote(toy, "origin") == first and pn.relation(toy, first) == "equal"
    assert _record(toy, _seen(holder))[0] == 0
    tip = _git(toy, "rev-parse", "HEAD")
    assert pc.note(toy, RUN_B, _seen(tip, RUN_B), say=lambda s: None) == 0
    second = _git(toy, "rev-parse", pc.NOTES_REF)
    assert pn.relation(toy, first) == "local-ahead"
    # A clone with no ref, with the older ref, and with a note of its own.
    clone = _clone(toy)
    _git(clone, "remote", "set-url", "origin", _git(toy, "remote", "get-url", "origin"))
    assert pn.relation(clone, first) == "remote-only"
    assert pn.relation(clone, None) == "absent-both"
    _git(clone, "fetch", "-q", "origin", f"{pc.NOTES_REF}:{pc.NOTES_REF}")
    assert pn.relation(clone, first) == "equal"
    assert pn.relation(clone, second) == "remote-unread"  # not fetched: cannot be compared
    _git(clone, "fetch", "-q", f"file://{toy}", f"{pc.NOTES_REF}:refs/seen/notes")
    assert pn.relation(clone, second) == "remote-ahead"
    assert pc.note(clone, RUN_C, _seen(tip, RUN_C), say=lambda s: None) == 0
    assert pn.relation(clone, second) == "diverged"
    # A remote that cannot be read is an error, not `absent`.
    with pytest.raises(pn.NotesError):
        pn.ls_remote(toy, "nowhere")
    code, said = _run(pn.remote, toy, "nowhere")
    assert code == 1 and "ls-remote nowhere" in said


def test_send_plan_refuses_by_default_and_never_runs_a_send(toy: Path, monkeypatch):
    bare = _bare(toy)
    work, holder = _held(toy)
    assert pc.note(toy, RUN_A, _seen(holder), say=lambda s: None) == 0
    calls: list[list[str]] = []
    real = subprocess.run

    def spy(args, *a, **kw):
        calls.append([str(x) for x in args])
        return real(args, *a, **kw)

    monkeypatch.setattr(subprocess, "run", spy)
    # As committed: the owner has not chosen, and that alone refuses.
    monkeypatch.setattr(pn, "OWNER_CHOICE", None)
    code, said = _run(pn.send_plan, toy)
    assert code == 1 and "the owner has not chosen `send-ref`" in said
    assert "git push" not in said
    for choice in ("no-notes", "keep-local", "file-beside-report"):
        monkeypatch.setattr(pn, "OWNER_CHOICE", choice)
        code, said = _run(pn.send_plan, toy)
        assert code == 1 and "git push" not in said, choice
    # The owner's choice, a ref that checks, and a remote without it: the command, printed.
    monkeypatch.setattr(pn, "OWNER_CHOICE", "send-ref")
    code, said = _run(pn.send_plan, toy)
    assert code == 0, said
    command = pn.send_command()
    assert f"  {command}" in said.splitlines() and said.endswith("this script ran no send")
    assert command == f"git push origin {pc.NOTES_REF}:{pc.NOTES_REF}"
    assert "+" not in command and "force" not in command and "--mirror" not in command
    # Nothing was sent: the remote has no such ref, and no call of git was a push.
    assert calls and all("push" not in c for c in calls)
    monkeypatch.setattr(subprocess, "run", real)
    assert _git(bare, "for-each-ref", "refs/notes") == ""
    # Nothing to send; already there; a note that does not check; a ref that would lose.
    first = _git(toy, "rev-parse", pc.NOTES_REF)
    code, said = _run(pn.send_plan, toy, read=lambda repo, name: first)
    assert code == 1 and "`equal`" in said and "git push" not in said
    _git(toy, "notes", "--ref", pc.NOTES_REF, "add", "-f", "-m", "green, trust me", holder)
    code, said = _run(pn.send_plan, toy)
    assert code == 1 and "do not check" in said and "git push" not in said
    code, said = _run(pn.send_plan, toy, read=lambda repo, name: "1" * 40)
    assert code == 1 and "`remote-unread`" in said
    _git(toy, "update-ref", "-d", pc.NOTES_REF)
    code, said = _run(pn.send_plan, toy)
    assert code == 1 and "nothing to send" in said


def test_the_script_has_no_call_that_sends():
    source = (ROOT / "scripts" / "post_holder_notes.py").read_text()
    # `push` is a word of one printed command and of no argument list.
    assert '"push"' not in source and "'push'" not in source
    assert [m.start() for m in re.finditer(r"git push", source)] != []
    body = inspect.getsource(pn.send_command)
    assert source.count("git push") == body.count("git push") == 1
    for fn in (pn.remote, pn.send_plan, pn.trigger_check, pn.export, pn.import_, pn.status):
        assert "push" not in inspect.getsource(fn), fn.__name__


# Did a send start a run -----------------------------------------------------------------------


def test_trigger_check_asks_only_when_the_host_has_the_ref_and_names_a_run(toy: Path):
    work, holder = _held(toy)
    asked: list[str] = []

    def none(url: str, token: str) -> dict:
        asked.append(url)
        return {"workflow_runs": []}

    # No ref here, and a ref here that the host lacks: an empty answer would say nothing.
    code, said = _run(pn.trigger_check, toy, "", read=lambda r, n: None, get=none)
    assert code == 2 and "no evidence" in said and asked == []
    assert pc.note(toy, RUN_A, _seen(holder), say=lambda s: None) == 0
    first = _git(toy, "rev-parse", pc.NOTES_REF)
    code, said = _run(pn.trigger_check, toy, "", read=lambda r, n: None, get=none)
    assert code == 2 and asked == []
    # The host has it: each commit of the ref is asked about, by its id.
    assert _record(toy, _seen(holder))[0] == 0
    tip = _git(toy, "rev-parse", "HEAD")
    assert pc.note(toy, RUN_B, _seen(tip, RUN_B), say=lambda s: None) == 0
    second = _git(toy, "rev-parse", pc.NOTES_REF)
    assert pn.ref_commits(toy) == [second, first]
    refs = _refs(toy)
    code, said = _run(pn.trigger_check, toy, "", read=lambda r, n: second, get=none)
    assert code == 0 and "0 run(s)" in said and "2 commit(s) asked about" in said
    assert [u.split("head_sha=")[1].split("&")[0] for u in asked] == [second, first]
    assert all(u.startswith(f"{pn.ci.API}/repos/{pn.ci.REPOSITORY}/actions/runs?") for u in asked)

    def one(url: str, token: str) -> dict:
        rows = [
            {"id": 7, "head_sha": first, "path": ".github/workflows/validate.yml",
             "event": "push", "status": "completed", "conclusion": "failure"},
            {"id": 8, "head_sha": "2" * 40, "path": "x.yml", "event": "push"},
        ]  # fmt: skip
        return {"workflow_runs": rows if first in url else []}

    code, said = _run(pn.trigger_check, toy, "", read=lambda r, n: second, get=one)
    assert code == 1 and "run 7 of .github/workflows/validate.yml" in said
    assert "run 8" not in said and "1 run(s)" in said
    assert _refs(toy) == refs and _git(toy, "status", "--porcelain") == ""


# The documents --------------------------------------------------------------------------------


def test_the_policy_is_in_the_documents_and_the_makefile():
    make = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:"))
    for target, command in (
        ("post-holder-notes-policy", "scripts/post_holder_notes.py policy"),
        ("post-holder-notes-status", "scripts/post_holder_notes.py status"),
        ("post-holder-notes-export", "scripts/post_holder_notes.py export $(RUN) --out $(OUT)"),
        ("post-holder-notes-import", "scripts/post_holder_notes.py import $(FILE)"),
        ("post-holder-notes-remote", "scripts/post_holder_notes.py remote"),
        ("post-holder-notes-send-plan", "scripts/post_holder_notes.py send-plan"),
        ("post-holder-notes-trigger-check", "scripts/post_holder_notes.py trigger-check"),
    ):
        assert f"\n{target}:" in make and command in make and f" {target} " in f"{phony} "
    # None is part of validate: a holder is not made or unmade by a ref outside its history.
    validate = next(ln for ln in make.splitlines() if ln.startswith("validate:"))
    assert "post-holder" not in validate
    page = (ROOT / pn.PAGE).read_text()
    for name in pn.CHOICES:
        assert f"`{name}`" in page, name
    for word in pn.RELATIONS:
        assert f"`{word}`" in page, word
    assert f"default is `{pn.DEFAULT}`" in page and pc.NOTES_REF in page
    assert pn.send_command() in page
    assert "OWNER_CHOICE" in page and pn.DECISION in page and pc.DECISION in page
    release = (ROOT / "docs" / "RELEASE.md").read_text()
    assert str(pn.PAGE) in release and f"({pn.DECISION})" in release
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    assert f"**{pn.DECISION}. " in decisions and pn.DECISION in pn.EXPORT_WHAT
