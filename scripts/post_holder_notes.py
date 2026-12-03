#!/usr/bin/env python3
"""Who keeps a post-holder note, whether its ref is sent, and how it reaches the next clone.

  uv run python scripts/post_holder_notes.py policy            # the choices, the default, and
                                                               # the owner's choice if made
  uv run python scripts/post_holder_notes.py status            # the notes of this clone, and
                                                               # every last link still owed
  uv run python scripts/post_holder_notes.py status --require-carried
                                                               # exit 1 if a chain HEAD has
                                                               # left has an unrecorded end
  uv run python scripts/post_holder_notes.py export RUN --out FILE
                                                               # the note of a run as a file
                                                               # outside the working copy
  uv run python scripts/post_holder_notes.py import FILE       # attach that note in another
                                                               # clone, checked first
  uv run python scripts/post_holder_notes.py remote            # git ls-remote of the notes
                                                               # ref, and one word for how
                                                               # this clone's ref stands to it
  uv run python scripts/post_holder_notes.py send-plan         # everything that stops a
                                                               # send of the ref, or the one
                                                               # command; it is not run
  GITHUB_TOKEN=... uv run python scripts/post_holder_notes.py trigger-check
                                                               # after a send: did the host
                                                               # start a run at a commit of
                                                               # the notes ref

Sends nothing, makes no tag and no commit on a branch, and has no code that could send:
`send-plan` prints a command for a person. `remote` and `trigger-check` read (git
ls-remote; GET with scripts/ci_runs.py); the token is read from the environment and
written nowhere. `import` writes one note under refs/notes/lacuna-post-holder of this
clone; `export` writes one file, and refuses a path inside the working copy.

What it is for (docs/DECISIONS.md D231, docs/POST-HOLDER-NOTES-POLICY.md).
scripts/post_holder_chain.py (D217) keeps the hosted run at the last holder as a git
note and carries it into the tree after the next commit of work. It left three things
to the owner and to whoever does the next release: whether the notes ref is ever sent
to the host; what a send would start there; and how the note gets from the clone that
made it to the clone that carries it, when they are not the same clone. The wave-10
verifier's fourth nonblocking point is the third: the note of the tip run was in the
integrator's clone, and a fresh clone has no notes.

The policy is data here (`CHOICES`, `DEFAULT`, `OWNER_CHOICE`), so the commands can hold
to it. `DEFAULT` sends nothing and is in force until the owner sets `OWNER_CHOICE` in
this file, with an entry in the decision log. `send-plan` refuses unless the owner's
choice is `send-ref`; the default can never be that, and a test holds it.

What none of this changes. The run at a tip that is a holder is in no file of that
tip's tree (D201, D217). A note, an exported file and a ref on the host are all outside
every content hash and every release archive. `make validate`, the holder checks and
the manifest read none of them.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as ci  # noqa: E402
import post_holder_chain as pc  # noqa: E402
import post_holder_record as ph  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

DECISION = "D231"
PAGE = Path("docs/POST-HOLDER-NOTES-POLICY.md")
POLICY_SCHEMA = "lacuna-post-holder-notes-policy/1"
STATUS_SCHEMA = "lacuna-post-holder-notes-status/1"
EXPORT_SCHEMA = "lacuna-post-holder-note-export/1"
EXPORT_KEYS = ("schema", "what", "notes_ref", "commit", "sha256", "note")
EXPORT_WHAT = (
    "One git note of refs/notes/lacuna-post-holder, written to a file by "
    "scripts/post_holder_notes.py export (docs/DECISIONS.md D231) so that a clone other "
    "than the one that made the note can attach it with `import` and carry the run into "
    "its tree. `commit` is the commit the note is on; `note` is the note's record, and "
    "`sha256` is of the bytes scripts/post_holder_chain.py writes for it. The file is kept "
    "outside every working copy, beside the report of the release. It is in no tree, no "
    "content hash and no archive, and it is evidence of nothing the host does not confirm."
)

# The owner's choices. Each says where a note lives after the clone that made it is gone.
CHOICES = {
    "no-notes": (
        "No note is made. The run at the last holder is read from the host and recorded "
        "in the tree after the next commit of work (`post_holder_record.py record RUN "
        "--carried`). Depends on the host still serving the run and on someone knowing "
        "its id."
    ),
    "keep-local": (
        "A note is made in the clone that made the holder and stays there. It helps only "
        "if the same clone does the next release."
    ),
    "file-beside-report": (
        "A note is made, exported to a file kept beside the report written outside the "
        "tree, and imported by whichever clone does the next release, which carries it. "
        "Nothing is sent to the host and no ref is added there."
    ),
    "send-ref": (
        "The notes ref is sent to the host, without force, after `send-plan` passes, and "
        "`trigger-check` is run after. The host then holds a second statement about a "
        "release, outside every hash, that whoever can send the ref can replace."
    ),
}
# In force until the owner chooses. It sends nothing, so it needs no permission to follow.
DEFAULT = "file-beside-report"
# The owner's choice: one of CHOICES, set here by the owner with a decision entry. None
# means the owner has not chosen.
OWNER_CHOICE: str | None = None

RELATIONS = {
    "absent-both": "neither this clone nor the remote has the ref",
    "local-only": "this clone has the ref and the remote does not",
    "remote-only": "the remote has the ref and this clone does not",
    "equal": "both have the ref at the same commit",
    "local-ahead": "the remote's commit is in the history of this clone's ref",
    "remote-ahead": "this clone's commit is in the history of the remote's ref",
    "diverged": "each has a commit of the ref the other's history lacks",
    "remote-unread": (
        "the remote's commit of the ref is not in this clone, so the two cannot be compared"
    ),
}
# The only relations from which a send without force adds notes and replaces none.
SENDABLE = ("local-only", "local-ahead")


class NotesError(Exception):
    pass


# The policy ---------------------------------------------------------------------------------


def in_force() -> str:
    return DEFAULT if OWNER_CHOICE is None else OWNER_CHOICE


def policy() -> dict:
    return {
        "schema": POLICY_SCHEMA,
        "what": (
            "The choices for where a post-holder note lives, the default, and the owner's "
            f"choice, as scripts/post_holder_notes.py holds them ({DECISION}). The default "
            "sends nothing and is in force until the owner chooses."
        ),
        "notes_ref": pc.NOTES_REF,
        "choices": CHOICES,
        "default": DEFAULT,
        "owner_choice": OWNER_CHOICE,
        "in_force": in_force(),
        "ref_may_be_sent": OWNER_CHOICE == "send-ref",
    }


def policy_problems() -> list[str]:
    """Why the constants above are not a policy this script can hold to."""
    why = []
    if DEFAULT not in CHOICES:
        why.append(f"the default {DEFAULT!r} is not one of the choices")
    if DEFAULT == "send-ref":
        why.append("the default sends the ref: only the owner's choice can")
    if OWNER_CHOICE is not None and OWNER_CHOICE not in CHOICES:
        why.append(f"the owner's choice {OWNER_CHOICE!r} is not one of the choices")
    return why


def say_policy(say: Callable[[str], None] = print) -> None:
    for name, text in CHOICES.items():
        mark = " (default)" if name == DEFAULT else ""
        mark += " (the owner's choice)" if name == OWNER_CHOICE else ""
        say(f"{name}{mark}: {text}")
    say(
        f"in force: {in_force()}"
        + ("" if OWNER_CHOICE else ", the default: the owner has not chosen")
    )
    say(
        f"the ref {pc.NOTES_REF} may be sent: "
        + ("yes, by the owner's choice" if OWNER_CHOICE == "send-ref" else "no")
    )


# The notes of this clone, and what is owed ---------------------------------------------------


def _ref_commit(repo: Path) -> str | None:
    r = pc._git_ok(repo, "rev-parse", "--verify", "--quiet", f"{pc.NOTES_REF}^{{commit}}")
    return r.stdout.decode().strip() if r.returncode == 0 else None


def _note_bytes(repo: Path, at: str) -> bytes:
    return rb._git(repo, "cat-file", "blob", pc._note_blobs(repo)[at])


def status(repo: Path = ROOT) -> dict:
    """The notes of this clone and every last link the tree of HEAD does not record."""
    report = pc.chains(repo)
    rows = []
    for at in sorted(pc._note_blobs(repo)):
        data = _note_bytes(repo, at)
        bad = pc.note_problems(repo, at, data)
        row: dict = {"commit": at, "sha256": ph._sha256(data), "checks": not bad}
        if not bad:
            rec = json.loads(data)
            run = rec["observed"]["run"]
            row |= {
                "run": run["id"],
                "conclusion": run.get("conclusion"),
                "release_commit": rec["release_commit"],
                "in_tree": run["id"] in ph.read_folder(repo, "HEAD", rec["release_commit"]),
            }
        rows.append(row)
    owed = []
    for of, link in pc.open_ends(report):
        state, note = link["state"], link["note"]
        if state == "open-inherent" or (state == "noted" and report["ref_is_a_holder"]):
            due, how = (
                False,
                (
                    "not yet: HEAD is on this chain. "
                    + (
                        "The note is made; export it beside the report"
                        if note
                        else "Read the run from the host (`last-link`) and keep it (`note RUN`)"
                    )
                ),
            )
        elif state == "noted":
            due, how = True, f"`post_holder_chain.py carry {note['run']}`, one commit, alone"
        else:
            due, how = (
                True,
                (
                    "`post_holder_notes.py import FILE` then `post_holder_chain.py carry RUN` "
                    "if the note was exported; else `post_holder_record.py record RUN "
                    "--carried` while the host serves the run; if the host ran nothing at "
                    "it (`post_holder_chain.py last-link` says), there is nothing to carry "
                    "and it stays owed in every tree (D257)"
                ),
            )
        owed.append(
            {
                "release_commit": of,
                "holder": link["commit"],
                "state": state,
                "noted_run": None if note is None else note["run"],
                "due": due,
                "how": how,
            }
        )
    # `chain` lists a release commit only if the tree has a folder of observations for it
    # or HEAD releases it (D217, Limits). A note on a holder that no record followed is on
    # neither list once work is on top, and is owed all the same.
    listed = {o["holder"] for o in owed}
    head = report["ref"]
    for row in rows:
        at = row["commit"]
        if not row["checks"] or row["in_tree"] or at in listed:
            continue
        if at != head and ph._is_ancestor(repo, at, head):
            # A holder under HEAD while HEAD is a holder still (a commit on top that changes
            # no file, or one more commit of records): `carry` refuses there, so the run is
            # not due, whatever the list above made of the link (D249).
            due = not report["ref_is_a_holder"]
            owed.append(
                {
                    "release_commit": row["release_commit"],
                    "holder": at,
                    "state": "noted",
                    "noted_run": row["run"],
                    "due": due,
                    "how": f"`post_holder_chain.py carry {row['run']}`, one commit, alone"
                    if due
                    else "not yet: HEAD is a holder, and the carry is refused at one. The "
                    "note is made; export it beside the report",
                }
            )
    return {
        "schema": STATUS_SCHEMA,
        "what": (
            "The notes of this clone under the notes ref, whether each checks and whether "
            "the tree of HEAD records its run, and every last link of a chain with no "
            "record in that tree: `due` is true when HEAD has left the chain, so the run "
            "can be carried now. Made from git by scripts/post_holder_notes.py status; "
            "the host is not read and nothing is written."
        ),
        "ref": report["ref"],
        "ref_is_a_holder": report["ref_is_a_holder"],
        "notes_ref": pc.NOTES_REF,
        "notes_ref_commit": _ref_commit(repo),
        "policy_in_force": in_force(),
        "notes": rows,
        "owed": owed,
        "problems": pc.problems(repo),
    }


def say_status(report: dict, say: Callable[[str], None] = print) -> None:
    say(f"HEAD: {report['ref']}" + (" (a holder)" if report["ref_is_a_holder"] else ""))
    at = report["notes_ref_commit"]
    say(f"{report['notes_ref']}: " + (f"at {at}" if at else "not in this clone"))
    for n in report["notes"]:
        if not n["checks"]:
            say(f"  note on {n['commit'][:12]}: does not check; SHA-256 {n['sha256']}")
            continue
        say(
            f"  note on {n['commit'][:12]}: run {n['run']} ({n['conclusion']}), a holder of "
            f"{n['release_commit'][:12]}; "
            + ("recorded in this tree too" if n["in_tree"] else "not in this tree")
            + f"; SHA-256 {n['sha256']}"
        )
    for o in report["owed"]:
        say(
            f"owed: the run at {o['holder'][:12]}, the last holder of "
            f"{o['release_commit'][:12]} ({o['state']}): {o['how']}"
        )
    if not report["owed"]:
        say("owed: nothing; every chain's last link is recorded in this tree")
    for w in report["problems"]:
        say(f"problem: {w}")
    say(f"policy in force: {report['policy_in_force']} (`policy` lists the choices)")


# A note as a file, between two clones ---------------------------------------------------------


def _inside(repo: Path, path: Path) -> bool:
    top = Path(rh._git(repo, "rev-parse", "--show-toplevel")).resolve()
    return path.resolve().is_relative_to(top)


def new_export(repo: Path, run_id: int) -> dict:
    found = [
        at
        for at, rec in pc.notes(repo).items()
        if ((rec.get("observed") or {}).get("run") or {}).get("id") == run_id
    ]
    if len(found) != 1:
        raise NotesError(f"{len(found)} notes of this clone hold run {run_id}, not one")
    (at,) = found
    data = _note_bytes(repo, at)
    bad = pc.note_problems(repo, at, data)
    if bad:
        raise NotesError("the note does not check: " + "; ".join(bad))
    return {
        "schema": EXPORT_SCHEMA,
        "what": EXPORT_WHAT,
        "notes_ref": pc.NOTES_REF,
        "commit": at,
        "sha256": ph._sha256(data),
        "note": json.loads(data),
    }


def export(repo: Path, run_id: int, out: Path, say: Callable[[str], None] = print) -> int:
    """Write the note of a run to a file outside the working copy. 0 if written."""
    if _inside(repo, out):
        say(
            f"post-holder-notes: refused: {out} is inside the working copy. A file of the "
            "note in the tree would be a commit, with a run of its own"
        )
        return 1
    try:
        rec = new_export(repo, run_id)
    except NotesError as e:
        say(f"post-holder-notes: refused, nothing written: {e}")
        return 1
    data = ph.dump(rec)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    say(
        f"wrote {out}: the note of run {run_id} on {rec['commit'][:12]}; SHA-256 of the note "
        f"{rec['sha256']}, of the file {ph._sha256(data)}"
    )
    say("nothing was sent and no commit was made")
    return 0


def export_problems(repo: Path, data: bytes) -> tuple[dict | None, list[str]]:
    """The export a file holds, and why it is not one this clone can attach."""
    try:
        rec = json.loads(data)
    except ValueError as e:
        return None, [f"not JSON: {e}"]
    if not isinstance(rec, dict) or rec.get("schema") != EXPORT_SCHEMA:
        return None, [f"not a file of schema {EXPORT_SCHEMA}"]
    why = []
    if tuple(rec) != EXPORT_KEYS:
        why.append(f"its keys are {list(rec)}, not {list(EXPORT_KEYS)}")
    if data != ph.dump(rec):
        why.append("not the bytes the script writes for this file")
    if rec.get("what") != EXPORT_WHAT:
        why.append("`what` is not the script's sentence")
    if rec.get("notes_ref") != pc.NOTES_REF:
        why.append(f"names the ref {rec.get('notes_ref')!r}, not {pc.NOTES_REF}")
    at, note = rec.get("commit"), rec.get("note")
    if not isinstance(at, str) or not ph._ID.fullmatch(at):
        return rec, [*why, f"commit {at!r} is not a commit's full id"]
    if not isinstance(note, dict):
        return rec, [*why, "no note under `note`"]
    body = ph.dump(note)
    if rec.get("sha256") != ph._sha256(body):
        why.append("`sha256` is not the hash of the note's bytes")
    if not rm._has_commit(repo, at):
        return rec, [*why, f"the commit {at[:12]} is not in this clone"]
    return rec, why + pc.note_problems(repo, at, body)


def import_(repo: Path, source: Path, say: Callable[[str], None] = print) -> int:
    """Attach an exported note to its commit in this clone. 0 if the note stands (or
    stood already, byte for byte) and HEAD and the working copy are what they were."""
    try:
        data = source.read_bytes()
    except OSError as e:
        say(f"post-holder-notes: {e}")
        return 1
    rec, why = export_problems(repo, data)
    if not why:
        why = ph.problems(repo) + pc.problems(repo)
    if why:
        say("post-holder-notes: refused, nothing written:")
        for w in why:
            say(f"  - {w}")
        return 1
    assert rec is not None
    at, body = rec["commit"], ph.dump(rec["note"])
    run = rec["note"]["observed"]["run"]["id"]
    if at in pc._note_blobs(repo):
        if _note_bytes(repo, at) == body:
            say(f"the note of run {run} on {at[:12]} is in this clone already, byte for byte")
            return 0
        say(
            f"post-holder-notes: refused: {at[:12]} has another note in this clone. A note "
            "is added once and never replaced"
        )
        return 1
    if run in ph.read_folder(repo, "HEAD", rec["note"]["release_commit"]):
        say(f"post-holder-notes: refused: run {run} is recorded in the tree: it needs no note")
        return 1
    before = (rh.head_of(repo), rh._git(repo, "status", "--porcelain"))
    gitdir = Path(rh._git(repo, "rev-parse", "--absolute-git-dir").strip())
    with tempfile.NamedTemporaryFile(dir=gitdir, suffix=".note") as tmp:
        tmp.write(body)
        tmp.flush()
        blob = rh._git(repo, "hash-object", "-w", "--no-filters", tmp.name).strip()
    rh._git(repo, "notes", "--ref", pc.NOTES_REF, "add", "-C", blob, at)
    why = pc.problems(repo)
    if (rh.head_of(repo), rh._git(repo, "status", "--porcelain")) != before:
        why.append("HEAD or the working copy changed")
    if why:
        rh._git(repo, "notes", "--ref", pc.NOTES_REF, "remove", at)
        say("the note was taken back:")
        for w in dict.fromkeys(why):
            say(f"  - {w}")
        return 1
    say(
        f"attached the note of run {run} to {at[:12]} under {pc.NOTES_REF}; SHA-256 of the "
        f"note {rec['sha256']}"
    )
    say(f"HEAD is {before[0][:12]} still; `post_holder_chain.py carry {run}` files it after work")
    return 0


# The remote, read only ------------------------------------------------------------------------


def ls_remote(repo: Path, remote: str) -> str | None:
    """The commit of the notes ref on a remote, or None if it has no such ref."""
    r = pc._git_ok(repo, "ls-remote", remote, pc.NOTES_REF)
    if r.returncode != 0:
        raise NotesError(
            f"git ls-remote {remote}: {r.stderr.decode(errors='replace').strip() or 'failed'}"
        )
    for line in r.stdout.decode().splitlines():
        commit, _, name = line.partition("\t")
        if name == pc.NOTES_REF:
            return commit
    return None


def relation(repo: Path, theirs: str | None) -> str:
    """One word of RELATIONS for this clone's notes ref against a remote's commit of it."""
    ours = _ref_commit(repo)
    if ours is None:
        return "absent-both" if theirs is None else "remote-only"
    if theirs is None:
        return "local-only"
    if ours == theirs:
        return "equal"
    if not rm._has_commit(repo, theirs):
        return "remote-unread"
    if ph._is_ancestor(repo, theirs, ours):
        return "local-ahead"
    if ph._is_ancestor(repo, ours, theirs):
        return "remote-ahead"
    return "diverged"


def remote(
    repo: Path,
    name: str = "origin",
    say: Callable[[str], None] = print,
    read: Callable[[Path, str], str | None] = ls_remote,
) -> tuple[int, str]:
    try:
        theirs = read(repo, name)
    except NotesError as e:
        say(f"post-holder-notes: {e}")
        return 1, ""
    word = relation(repo, theirs)
    say(f"{pc.NOTES_REF} here: {_ref_commit(repo) or 'none'}")
    say(f"{pc.NOTES_REF} on {name}: {theirs or 'none'}")
    say(f"{word}: {RELATIONS[word]}")
    say("read with git ls-remote; nothing was fetched, sent or written")
    return 0, word


def send_refusals(repo: Path, word: str) -> list[str]:
    """Everything that stops a send of the notes ref, given its relation to the remote."""
    why = [f"the policy is not one this script can hold to: {w}" for w in policy_problems()]
    if OWNER_CHOICE != "send-ref":
        why.append(
            "the owner has not chosen `send-ref` (OWNER_CHOICE of this script is "
            f"{OWNER_CHOICE!r}; in force: {in_force()}): the ref is not sent"
        )
    if _ref_commit(repo) is None:
        why.append(f"this clone has no {pc.NOTES_REF}: there is nothing to send")
    why += [f"the notes of this clone do not check: {w}" for w in pc.problems(repo)]
    if word not in SENDABLE and _ref_commit(repo) is not None:
        why.append(
            f"the ref stands to the remote as `{word}` ({RELATIONS.get(word, 'not read')}): "
            "only " + " and ".join(f"`{w}`" for w in SENDABLE) + " add notes and replace none"
        )
    return why


def send_command(name: str = "origin") -> str:
    """The one command a person runs. No `+` and no --force: the host refuses a send that
    would drop a commit of the ref."""
    return f"git push {name} {pc.NOTES_REF}:{pc.NOTES_REF}"


def send_plan(
    repo: Path,
    name: str = "origin",
    say: Callable[[str], None] = print,
    read: Callable[[Path, str], str | None] = ls_remote,
) -> int:
    """Say what stops a send, or print the command. Runs no send either way."""
    code, word = remote(repo, name, say, read)
    if code:
        return 1
    why = send_refusals(repo, word)
    if why:
        say("send-plan: the ref is not to be sent:")
        for w in why:
            say(f"  - {w}")
        return 1
    say("send-plan: nothing stops a send. The command, for a person to run, is:")
    say(f"  {send_command(name)}")
    say(
        "after it: `post_holder_notes.py remote` (expect `equal`), then `post_holder_notes.py "
        "trigger-check` once the host has had time to start a run"
    )
    say("this script ran no send")
    return 0


# Did a send start a run -----------------------------------------------------------------------


def ref_commits(repo: Path) -> list[str]:
    """Every commit of the notes ref's own history in this clone, newest first."""
    r = pc._git_ok(repo, "rev-list", pc.NOTES_REF)
    return r.stdout.decode().split() if r.returncode == 0 else []


def trigger_check(
    repo: Path,
    token: str,
    name: str = "origin",
    say: Callable[[str], None] = print,
    read: Callable[[Path, str], str | None] = ls_remote,
    get: Callable[[str, str], dict] = ci._json,
) -> int:
    """Ask the host whether any workflow ran at a commit of the notes ref. 0: the ref is
    on the host and no run names one of its commits. 1: a run does. 2: the ref is not on
    the host as this clone has it, so the answer would say nothing."""
    code, word = remote(repo, name, say, read)
    if code:
        return 1
    if word not in ("equal", "remote-ahead"):
        say(
            "trigger-check: not asked. The host does not hold this clone's commit of the "
            "ref, so no run could name it: an empty answer would be no evidence"
        )
        return 2
    found = []
    for at in ref_commits(repo):
        body = get(f"{ci.API}/repos/{ci.REPOSITORY}/actions/runs?head_sha={at}&per_page=100", token)
        found += [
            (at, r.get("id"), r.get("path"), r.get("event"), r.get("status"), r.get("conclusion"))
            for r in body.get("workflow_runs") or []
            if r.get("head_sha") == at
        ]
    for at, run, path, event, state, concl in found:
        say(
            f"  run {run} of {path} at {at[:12]}, a commit of the notes ref: {event}, "
            f"{state}, {concl}"
        )
    say(
        f"trigger-check: {len(found)} run(s) on the host name a commit of {pc.NOTES_REF} "
        f"({len(ref_commits(repo))} commit(s) asked about). Read now and written nowhere"
    )
    return 1 if found else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    sub = p.add_subparsers(dest="command", required=True)
    po = sub.add_parser("policy", help="the choices, the default and the owner's choice")
    po.add_argument("--json", action="store_true", help="one JSON object on standard output")
    st = sub.add_parser("status", help="the notes of this clone and every last link owed")
    st.add_argument("--json", action="store_true", help="one JSON object on standard output")
    st.add_argument(
        "--require-carried",
        action="store_true",
        help="exit 1 if a last link can be carried now and is not, or a note does not check",
    )
    ex = sub.add_parser("export", help="write the note of a run to a file outside the tree")
    ex.add_argument("run", type=int, help="the run's id on GitHub")
    ex.add_argument("--out", type=Path, required=True, help="a path outside the working copy")
    im = sub.add_parser("import", help="attach an exported note to its commit in this clone")
    im.add_argument("file", type=Path, help="a file `export` wrote")
    for name, text in (
        ("remote", "git ls-remote of the notes ref, and how this clone's ref stands to it"),
        ("send-plan", "what stops a send of the ref, or the command; runs no send"),
        ("trigger-check", "after a send: did the host start a run at a commit of the ref"),
    ):
        sp = sub.add_parser(name, help=text)
        sp.add_argument("--remote", default="origin", help="the remote's name (origin)")
    a = p.parse_args(argv)
    try:
        if a.command == "policy":
            bad = policy_problems()
            if a.json:
                print(ci.dump(policy()), end="")
            else:
                say_policy()
            for w in bad:
                print(f"post-holder-notes: {w}", file=sys.stderr)
            return 1 if bad else 0
        if a.command == "status":
            report = status()
            if a.json:
                print(ci.dump(report), end="")
            else:
                say_status(report)
            due = [o for o in report["owed"] if o["due"]]
            return 1 if a.require_carried and (due or report["problems"]) else 0
        if a.command == "export":
            return export(ROOT, a.run, a.out)
        if a.command == "import":
            return import_(ROOT, a.file)
        if a.command == "remote":
            return remote(ROOT, a.remote)[0]
        if a.command == "send-plan":
            return send_plan(ROOT, a.remote)
        return trigger_check(ROOT, os.environ.get("GITHUB_TOKEN", ""), a.remote)
    except (NotesError, pc.ChainError, ph.ObservationError, rh.HolderError, rb.BundleError,
            rm.ManifestError, OSError, subprocess.SubprocessError) as e:  # fmt: skip
        print(f"post-holder-notes: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
