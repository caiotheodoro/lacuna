#!/usr/bin/env python3
"""The chain of commits on top of a release commit, which of their hosted runs are
recorded, and the last link, which no commit of the same tree can record.

  uv run python scripts/post_holder_chain.py chain             # every chain HEAD's tree and
                                                               # history name, link by link
  uv run python scripts/post_holder_chain.py chain --json      # the same as one JSON object
                                                               # on standard output
  GITHUB_TOKEN=... uv run python scripts/post_holder_chain.py last-link
                                                               # ask the host for the runs at
                                                               # each unrecorded last link;
                                                               # writes nothing
  GITHUB_TOKEN=... uv run python scripts/post_holder_chain.py note 46933104932
                                                               # keep the run's record as a
                                                               # git note on the commit it
                                                               # was of: no commit is made on
                                                               # the branch
  uv run python scripts/post_holder_chain.py note 46933104932 --from FILE
  uv run python scripts/post_holder_chain.py carry 46933104932 # later, at a commit of work:
                                                               # put the noted record in the
                                                               # tree (post_holder_record.py
                                                               # record --carried)
  uv run python scripts/post_holder_chain.py check             # the notes of this clone

Uploads nothing, pushes nothing and makes no tag, and has no code that could. `last-link`
and `note` read GitHub with scripts/ci_runs.py; the token is read from the environment
and written nowhere.

What it is for (docs/DECISIONS.md D217). scripts/post_holder_record.py (D201) records the
hosted run at a release holder in a commit on top of the holder, and the tip stays a
holder. That commit is sent, and the host runs the workflow at it too. A record of that
run would be one more commit, with one more run. So at any tip that is a holder, the run
at the tip is in no file of the tip's tree, whatever the order of work: this is not a
step someone forgot. The wave-9 verifier's fourth point is this run (46933104932 at
`3dfca81`).

Nothing here makes the last link recordable in its own tree. What it does:

- `chain` says it, from git alone. For each release commit that has a folder of
  observations, and for the commit HEAD releases, it lists the commits on top of that
  commit that release it (the links), what each added, and the runs recorded at each.
  Every link gets one word:
    recorded        a record of a run at it is in the tree of HEAD
    noted           no record in the tree; a note of this clone holds one (below)
    open-inherent   the last link, and HEAD is on this chain: a commit that recorded
                    its run would be the new last link
    open-carriable  the last link of a chain HEAD has left (work follows it): its run
                    can be put in the tree now, as ordinary work (`--carried`)
    open-earlier    not the last link and no run recorded: commits sent together get
                    one run, at the newest, so there may be none to record
  A chain is `closed` if its last link is recorded, and a chain HEAD is on is never
  closed.
- `last-link` asks the host what ran at each unrecorded last link and prints it. It is
  the reading a report outside the tree should quote; it writes nothing.
- `note` keeps the record without a commit on the branch. A git note
  (`refs/notes/lacuna-post-holder`) is attached to the commit the run was of. A note is
  not in any tree and changes no commit id, so the tip is the tip it was and a holder
  still, and there is no new commit for the host to run. The note's bytes are this
  script's, and `check` holds them: the record agrees with itself, the commit is a
  holder of the release commit named, and `tree_tip` is the last record of that
  release's folder in the commit's own tree.
- `carry` is the next wave's first step: with work on top, the noted record goes into
  the tree with `post_holder_record.py record --carried`, where the content hash of the
  next release holds it. The chain is then `closed`, one release late, by a rule and
  not by memory.

What a note is not. It is outside every content hash and every release archive. A
clone does not fetch it unless asked (`git fetch origin
'refs/notes/lacuna-post-holder:refs/notes/lacuna-post-holder'`), and it reaches the
host only if someone pushes that ref, which this script never does. Whoever can push
the ref can replace a note; `check` reads the history of the notes ref this clone has
and names a note changed or removed, and no more than that. So a note is a carrier
between two waves and a convenience for a reader, not evidence of the weight of a file
in a release. `make validate`, the holder checks and the manifest do not read it, on
purpose: a holder must not become one, or stop being one, by a ref outside its history.
Whether a push of a notes ref starts the workflow was not tried; GitHub documents the
push event for branches and tags.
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
import post_holder_record as ph  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

DECISION = "D217"
CHAIN_SCHEMA = "lacuna-post-holder-chain/1"
NOTE_SCHEMA = "lacuna-post-holder-note/1"
NOTES_REF = "refs/notes/lacuna-post-holder"
NOTE_KEYS = ("schema", "what", "release_commit", "holder", "tree_tip", "observed")
NOTE_WHAT = (
    "One run of this repository's validate workflow at a release holder, kept by "
    "scripts/post_holder_chain.py (docs/DECISIONS.md D217) as a git note on the commit the "
    "run was of, because a file that recorded it would be a later commit with a run of "
    "its own. `release_commit` is the commit the holder releases; `holder` is the commit "
    "the run was of and the commit this note is attached to; `tree_tip` names the last "
    "record of that release's folder of observations in the holder's own tree, by run "
    "and by the SHA-256 of its file, or is null if there is none; `observed` is the "
    "record scripts/ci_runs.py --fetch makes of the run, unchanged. A note is in no tree, "
    "no content hash and no release archive, and a clone has it only if it fetched the "
    "notes ref. It says what a run did, green or not, and nothing about what was released."
)
STATES = ("recorded", "noted", "open-inherent", "open-carriable", "open-earlier")
MEANING = {
    "recorded": "a record of a run at it is in this tree",
    "noted": "no record in this tree; a note of this clone holds one",
    "open-inherent": (
        "the last link, and HEAD is on this chain: a commit that recorded its run would "
        "be the new last link"
    ),
    "open-carriable": (
        "the last link of a chain HEAD has left: its run can be recorded now as ordinary "
        "work (--carried)"
    ),
    "open-earlier": (
        "not the last link and no run recorded: commits sent together get one run, at the "
        "newest, so there may be none"
    ),
}


class ChainError(Exception):
    pass


# The links of a chain -----------------------------------------------------------------------


def _added(repo: Path, parent: str, commit: str) -> str:
    """What a link added to its parent, in words."""
    names = rb._git(repo, "diff", "--name-only", "--no-renames", "-z", parent, commit, "--")
    runs, records = [], False
    for raw in names.split(b"\0"):
        path = raw.decode("utf-8", "surrogateescape")
        m = ph._PATH.fullmatch(path)
        if m:
            runs.append(int(m.group(2)))
        elif path:
            records = True
    said = ["the manifest and the rehearsal"] if records else []
    said += [f"the record of run {r}" for r in sorted(runs)]
    return " and ".join(said) or "nothing"


def links_of(repo: Path, ref: str, commit: str) -> list[tuple[str, str]]:
    """(link, its parent) for every commit in the history of `ref` that releases `commit`
    and is not it, oldest first. One call of git for the commits after `commit`, and
    release_holder's own answer for each whose one parent is already on the chain."""
    out = rb._git(
        repo, "rev-list", "--reverse", "--topo-order", "--parents", "--ancestry-path",
        f"{commit}..{ref}",
    ).decode()  # fmt: skip
    on, links = {commit}, []
    for line in out.splitlines():
        at, *ps = line.split()
        if len(ps) == 1 and ps[0] in on and rh.release_commit(repo, at) == commit:
            on.add(at)
            links.append((at, ps[0]))
    return links


def chain_of(repo: Path, ref: str, commit: str, noted: dict[str, dict] | None = None) -> dict:
    """One release commit's chain as `ref` has it: the links and what is recorded at each."""
    ref = rh.head_of(repo, ref)
    state = ph.history_state(repo, ref, commit)
    out: dict = {"release_commit": commit, "history": state, "head_is_on_it": False, "links": []}
    if state != "ancestor":
        out["closed"] = None
        return out
    noted = notes(repo) if noted is None else noted
    folder = ph.read_folder(repo, ref, commit)
    links = links_of(repo, ref, commit)
    parents_on = {p for _, p in links}
    out["head_is_on_it"] = ref == commit or any(at == ref for at, _ in links)
    for at, parent in links:
        runs = [
            {
                "run": run,
                "sequence": folder[run][0].get("sequence"),
                "conclusion": ((folder[run][0].get("observed") or {}).get("run") or {}).get(
                    "conclusion"
                ),
                "path": f"{rm.observation_prefix(commit)}{run}.json",
            }
            for run in ph.in_order(folder)
            if folder[run][0].get("holder") == at
        ]
        note = noted.get(at)
        last = at not in parents_on
        if runs:
            word = "recorded"
        elif note is not None:
            word = "noted"
        elif not last:
            word = "open-earlier"
        else:
            word = "open-inherent" if out["head_is_on_it"] else "open-carriable"
        out["links"].append(
            {
                "commit": at,
                "added": _added(repo, parent, at),
                "last": last,
                "state": word,
                "runs": runs,
                "note": None
                if note is None
                else {
                    "run": ((note.get("observed") or {}).get("run") or {}).get("id"),
                    "conclusion": ((note.get("observed") or {}).get("run") or {}).get("conclusion"),
                },
            }
        )
    ends = [link for link in out["links"] if link["last"]]
    out["closed"] = bool(ends) and all(link["state"] == "recorded" for link in ends)
    return out


def chains(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    """Every chain the tree and the history of a ref name, and the one the ref is on."""
    head = rh.head_of(repo, ref)
    try:
        releases = rh.release_commit(repo, head)
    except rh.HolderError:
        releases = None  # the clone is cut off under HEAD: said, and no chain is read
    names = {*ph.folders(repo, head), *ph.touched(repo, head)}
    if releases not in (None, head):
        names.add(releases)
    noted = notes(repo)
    return {
        "schema": CHAIN_SCHEMA,
        "what": (
            "The commits on top of each release commit that release it (links), what each "
            "added, the runs of the validate workflow recorded at each in the tree of "
            "`ref`, and one word for each link. Made from git by "
            "scripts/post_holder_chain.py chain --json and written to standard output "
            "only: a file of it in the tree would be a later commit. It names what is "
            "recorded, not what ran: the host is not read."
        ),
        "ref": head,
        "releases": releases,
        "ref_is_a_holder": None if releases is None else releases != head,
        "states": MEANING,
        "notes_ref": NOTES_REF,
        "chains": [chain_of(repo, head, c, noted) for c in sorted(names)],
    }


def open_ends(report: dict) -> list[tuple[str, dict]]:
    """(release commit, link) for every last link with no record in the tree."""
    return [
        (c["release_commit"], link)
        for c in report["chains"]
        for link in c["links"]
        if link["last"] and link["state"] != "recorded"
    ]


def say_chains(report: dict, say: Callable[[str], None] = print) -> None:
    say(f"HEAD: {report['ref']}")
    if report["releases"] is None:
        say("release commit: not told, the history is cut off under HEAD in this clone")
    else:
        say(
            f"release commit: {report['releases']}"
            + ("" if report["ref_is_a_holder"] else " (HEAD itself: no holder)")
        )
    if not report["chains"]:
        say("no chain: no folder of observations in the tree or the history, and no holder")
    for c in report["chains"]:
        if c["history"] != "ancestor":
            say(f"chain of {c['release_commit'][:12]}: not read, the commit is {c['history']}")
            continue
        end = (
            "closed: its last link is recorded in this tree"
            if c["closed"]
            else "HEAD is on it, so its last link is open and stays open in this tree"
            if c["head_is_on_it"]
            else "open: its last link can be carried into the tree"
        )
        say(f"chain of {c['release_commit'][:12]}: {len(c['links'])} link(s); {end}")
        for n, link in enumerate(c["links"], 1):
            runs = ", ".join(f"run {r['run']} ({r['conclusion']})" for r in link["runs"])
            if link["note"] is not None and not runs:
                runs = f"note: run {link['note']['run']} ({link['note']['conclusion']})"
            say(
                f"  {n}. {link['commit'][:12]} added {link['added']}: {link['state']}"
                + (f"; {runs}" if runs else "")
                + ("; the last link" if link["last"] else "")
            )
    for of, link in open_ends(report):
        at = link["commit"]
        if link["state"] == "open-inherent":
            say(
                f"the run at {at[:12]} is in no file of this tree and cannot be: read it "
                f"from the host (`last-link`), keep it as a note (`note RUN`), and carry it "
                f"into the tree after the next commit of work (`carry RUN`)"
            )
        elif link["state"] == "noted":
            say(
                f"the run at {at[:12]} is held by a note of this clone, not by the tree"
                + ("" if report["ref_is_a_holder"] else f": `carry {link['note']['run']}` files it")
            )
        else:
            say(
                f"the run at {at[:12]}, the last holder of {of[:12]}, is not recorded and can "
                "be: `post_holder_record.py record RUN --carried` while the host serves it "
                "(`last-link` says whether the host ran anything there)"
            )


# Notes ----------------------------------------------------------------------------------------


def _git_ok(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True)


def _note_blobs(repo: Path) -> dict[str, str]:
    """commit -> blob of its note under NOTES_REF; empty if this clone has no such ref."""
    r = _git_ok(repo, "notes", "--ref", NOTES_REF, "list")
    if r.returncode != 0:
        return {}
    return {
        commit: blob for blob, commit in (ln.split() for ln in r.stdout.decode().splitlines() if ln)
    }


def notes(repo: Path = ROOT) -> dict[str, dict]:
    """commit -> the note's record, for the notes that parse to an object."""
    out = {}
    for commit, blob in _note_blobs(repo).items():
        try:
            rec = json.loads(rb._git(repo, "cat-file", "blob", blob))
        except ValueError:
            continue
        if isinstance(rec, dict):
            out[commit] = rec
    return out


def tree_tip(repo: Path, holder: str, commit: str) -> dict | None:
    """The last record of a release commit's folder in a holder's own tree."""
    folder = ph.read_folder(repo, holder, commit)
    order = ph.in_order(folder)
    return {"run": order[-1], "sha256": ph._sha256(folder[order[-1]][1])} if order else None


def new_note(repo: Path, seen: dict, commit: str) -> dict:
    holder = seen["run"]["commit"]
    return {
        "schema": NOTE_SCHEMA,
        "what": NOTE_WHAT,
        "release_commit": commit,
        "holder": holder,
        "tree_tip": tree_tip(repo, holder, commit),
        "observed": seen,
    }


def note_problems(repo: Path, at: str, data: bytes) -> list[str]:
    """Why the note on one commit is not this script's record of a run at that commit."""
    where = f"note on {at[:12]}"
    try:
        rec = json.loads(data)
    except ValueError as e:
        return [f"{where}: {e}"]
    if not isinstance(rec, dict) or rec.get("schema") != NOTE_SCHEMA:
        return [f"{where}: not a record of schema {NOTE_SCHEMA}"]
    why = []
    if tuple(rec) != NOTE_KEYS:
        why.append(f"{where}: its keys are {list(rec)}, not {list(NOTE_KEYS)}")
    if data != ph.dump(rec):
        why.append(f"{where}: not the bytes the script writes for this record")
    if rec.get("what") != NOTE_WHAT:
        why.append(f"{where}: `what` is not the script's sentence")
    if rec.get("holder") != at:
        why.append(f"{where}: names holder {str(rec.get('holder'))[:12]}, not the commit it is on")
    seen, commit = rec.get("observed"), rec.get("release_commit")
    if not isinstance(seen, dict) or not isinstance((seen.get("run") or {}).get("id"), int):
        return [*why, f"{where}: no record of a run under `observed`"]
    why += [f"{where}: {w}" for w in ci.record_problems(seen["run"]["id"], seen)]
    if seen.get("repository") != ci.REPOSITORY:
        why.append(f"{where}: a run of {seen.get('repository')!r}, not of {ci.REPOSITORY}")
    if seen.get("workflow") != ph.WORKFLOW:
        why.append(f"{where}: a run of {seen.get('workflow')!r}, not of {ph.WORKFLOW}")
    if seen["run"].get("commit") != at:
        why.append(f"{where}: the run was of {str(seen['run'].get('commit'))[:12]}")
    if not isinstance(commit, str) or not ph._ID.fullmatch(commit):
        return [*why, f"{where}: release commit {commit!r} is not a commit's full id"]
    if not rm._has_commit(repo, at):
        return [*why, f"{where}: the commit is not in this clone"]
    bad = ph.holder_state(repo, at, commit)
    if bad:
        return [*why, f"{where}: {bad}"]
    if rec.get("tree_tip") != tree_tip(repo, at, commit):
        why.append(f"{where}: `tree_tip` is not the last record of the folder in that commit")
    return why


def notes_history_problems(repo: Path) -> list[str]:
    """Every change of the notes ref, in the history of it this clone has, that is not
    the adding of a note."""
    r = _git_ok(
        repo, "log", "--full-history", "-m", "--no-renames", "--name-status",
        "--format=commit %H", NOTES_REF, "--",
    )  # fmt: skip
    if r.returncode != 0:
        return []
    why, at = [], ""
    for line in r.stdout.decode().splitlines():
        if line.startswith("commit "):
            at = line.split()[1]
        elif line.strip():
            status, _, path = line.partition("\t")
            if status != "A":
                why.append(
                    f"{NOTES_REF}: its commit {at[:12]} did `{status}` to the note on "
                    f"{path.replace('/', '')[:12]}: a note is added once and never changed "
                    "or removed"
                )
    return why


def problems(repo: Path = ROOT, ref: str = "HEAD") -> list[str]:
    """Every check of the notes of this clone: each note, the history of the notes ref,
    and each note against the record of the same run in the tree of `ref`, if one is there."""
    why = []
    blobs = _note_blobs(repo)
    for at in sorted(blobs):
        data = rb._git(repo, "cat-file", "blob", blobs[at])
        found = note_problems(repo, at, data)
        why += found
        if found:
            continue
        rec = json.loads(data)
        if not rm._has_commit(repo, rec["release_commit"]):
            continue
        filed = ph.read_folder(repo, ref, rec["release_commit"]).get(rec["observed"]["run"]["id"])
        if filed is not None and filed[0].get("observed") != rec["observed"]:
            why.append(
                f"note on {at[:12]}: the tree's record of run {rec['observed']['run']['id']} "
                "is not the note's"
            )
    return why + notes_history_problems(repo)


def note_refusals(repo: Path, run_id: int, seen: dict) -> tuple[str, list[str]]:
    """The release commit a run's note names, and everything that stops `note`."""
    bad = ci.record_problems(run_id, seen) if seen.get("schema") == ci.SCHEMA else None
    if bad is None:
        return "", [f"not a record of schema {ci.SCHEMA}"]
    why = list(bad)
    if seen.get("repository") != ci.REPOSITORY:
        why.append(f"a run of {seen.get('repository')!r}, not of {ci.REPOSITORY}")
    if seen.get("workflow") != ph.WORKFLOW:
        why.append(f"a run of {seen.get('workflow')!r}, not of {ph.WORKFLOW}")
    at = str((seen.get("run") or {}).get("commit"))
    if not ph._ID.fullmatch(at):
        why.append(f"the run names commit {at!r}, not a full id")
    if why:
        return "", why
    head = rh.head_of(repo)
    if not rm._has_commit(repo, at) or not (at == head or ph._is_ancestor(repo, at, head)):
        return "", [f"the run was of {at[:12]}, which is not HEAD or in its history"]
    of = rh.release_commit(repo, at)
    if of == at:
        return of, [
            f"the run was of {at[:12]}, a commit of ordinary work or a merge and not a "
            "holder: its record is scripts/ci_runs.py's, under tests/fixtures/ci/runs/"
        ]
    bad = ph.holder_state(repo, at, of)
    if bad:
        return of, [bad]
    why = ph.problems(repo) + problems(repo)
    if why:
        return of, why
    if run_id in ph.read_folder(repo, "HEAD", of):
        return of, [f"run {run_id} is recorded in the tree already: it needs no note"]
    if at in _note_blobs(repo):
        return of, [
            f"{at[:12]} has a note already: a note is added once, and a second attempt of "
            "a run is recorded in the tree, not here"
        ]
    return of, []


def note(repo: Path, run_id: int, seen: dict, say: Callable[[str], None] = print) -> int:
    """Attach the record of a run to the commit it was of. 0 only if the note stands and
    HEAD, the index and the working copy are what they were."""
    of, why = note_refusals(repo, run_id, seen)
    if why:
        say("post-holder-chain: refused, nothing written:")
        for w in why:
            say(f"  - {w}")
        return 1
    at = seen["run"]["commit"]
    before = (rh.head_of(repo), rh._git(repo, "status", "--porcelain"))
    data = ph.dump(new_note(repo, seen, of))
    gitdir = Path(rh._git(repo, "rev-parse", "--absolute-git-dir").strip())
    with tempfile.NamedTemporaryFile(dir=gitdir, suffix=".note") as tmp:
        tmp.write(data)
        tmp.flush()
        blob = rh._git(repo, "hash-object", "-w", "--no-filters", tmp.name).strip()
    # -C takes the blob as it is; -F would strip its spaces.
    rh._git(repo, "notes", "--ref", NOTES_REF, "add", "-C", blob, at)
    why = problems(repo)
    if (rh.head_of(repo), rh._git(repo, "status", "--porcelain")) != before:
        why.append("HEAD or the working copy changed")
    if why:
        rh._git(repo, "notes", "--ref", NOTES_REF, "remove", at)
        say("the note was taken back:")
        for w in dict.fromkeys(why):
            say(f"  - {w}")
        return 1
    say(
        f"noted run {run_id} ({seen['run'].get('conclusion')}) on {at[:12]}, a holder of "
        f"{of[:12]}, under {NOTES_REF}; SHA-256 of the note {ph._sha256(data)}"
    )
    say(f"HEAD is {before[0][:12]} still; no commit was made on a branch and nothing was sent")
    return 0


def carry(repo: Path, run_id: int, say: Callable[[str], None] = print) -> int:
    """Put a noted record in the tree as ordinary work, with post_holder_record's rule."""
    found = [
        (at, rec)
        for at, rec in notes(repo).items()
        if ((rec.get("observed") or {}).get("run") or {}).get("id") == run_id
    ]
    if len(found) != 1:
        say(f"post-holder-chain: {len(found)} notes of this clone hold run {run_id}, not one")
        return 1
    at, rec = found[0]
    why = note_problems(repo, at, rb._git(repo, "cat-file", "blob", _note_blobs(repo)[at]))
    if why:
        say("post-holder-chain: the note does not check, nothing written:")
        for w in why:
            say(f"  - {w}")
        return 1
    return ph.record(repo, run_id, rec["observed"], carried=True, say=say)


# The host -------------------------------------------------------------------------------------


def runs_at(commit: str, token: str, get: Callable[[str, str], dict] = ci._json) -> list[dict]:
    """What the host says ran of the validate workflow at a commit, newest first."""
    body = get(f"{ci.API}/repos/{ci.REPOSITORY}/actions/runs?head_sha={commit}&per_page=100", token)
    rows = [
        {
            "id": r.get("id"),
            "attempt": r.get("run_attempt"),
            "event": r.get("event"),
            "branch": r.get("head_branch"),
            "status": r.get("status"),
            "conclusion": r.get("conclusion"),
            "started": r.get("run_started_at"),
        }
        for r in body.get("workflow_runs") or []
        if r.get("path") == ph.WORKFLOW and r.get("head_sha") == commit
    ]
    return sorted(rows, key=lambda r: -(r["id"] or 0))


def last_link(
    repo: Path,
    token: str,
    say: Callable[[str], None] = print,
    get: Callable[[str, str], dict] = ci._json,
) -> int:
    """Ask the host about every last link with no record in the tree. Writes nothing.
    0 if each has exactly one run and it ended in success.

    Two cases the count alone does not tell apart are said in words (D257). No run: the
    commit was sent together with later ones and the host ran the newest, so the link
    has nothing to record and stays open in every tree. Runs of more than one branch: the
    workflow starts on a push of any branch, so a branch cut at the holder and sent before
    it has a commit of its own starts a second run at the holder. The rule is not relaxed
    for either: a run of another branch is a run of the same commit, and if it is red the
    commit has a red run."""
    ends = open_ends(chains(repo))
    if not ends:
        say("post-holder-chain: every chain's last link is recorded in this tree")
        return 0
    code = 0
    for of, link in ends:
        at = link["commit"]
        rows = runs_at(at, token, get)
        say(f"{at}, the last holder of {of[:12]} ({link['state']}): {len(rows)} run(s) on the host")
        for r in rows:
            say(
                f"  run {r['id']}, attempt {r['attempt']}, {r['event']}: {r['status']}, "
                f"{r['conclusion']}, started {r['started']}, of the branch {r['branch']}"
            )
        if not rows:
            say(
                "  no run to record: if the commit was sent with later ones the host ran the "
                "newest alone, and this link stays open in every tree"
            )
        branches = sorted({str(r["branch"]) for r in rows})
        if len(branches) > 1:
            say(
                f"  the runs are of {len(branches)} branches ({', '.join(branches)}): a "
                "branch sent while its tip was this commit started a run here; each is a "
                "run of this commit, and a record of one does not say there was no other"
            )
        if len(rows) != 1 or rows[0]["conclusion"] != "success":
            code = 1
    say("read from the host now and written nowhere; a run's record is made by `note` or `record`")
    return code


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    sub = p.add_subparsers(dest="command", required=True)
    ch = sub.add_parser("chain", help="each chain, link by link, from git; writes nothing")
    ch.add_argument("--json", action="store_true", help="one JSON object on standard output")
    sub.add_parser("last-link", help="ask the host what ran at each unrecorded last link")
    nt = sub.add_parser("note", help="keep a run's record as a git note on its commit")
    nt.add_argument("run", type=int, help="the run's id on GitHub")
    nt.add_argument("--from", dest="source", type=Path, help="a record scripts/ci_runs.py wrote")
    ca = sub.add_parser("carry", help="put a noted record in the tree as ordinary work")
    ca.add_argument("run", type=int, help="the run's id on GitHub")
    sub.add_parser("check", help="exit 1 unless every note of this clone checks")
    a = p.parse_args(argv)
    try:
        if a.command == "chain":
            report = chains()
            if a.json:
                print(ci.dump(report), end="")
            else:
                say_chains(report)
            return 0
        if a.command == "last-link":
            return last_link(ROOT, os.environ.get("GITHUB_TOKEN", ""))
        if a.command == "note":
            if a.source is not None:
                seen = json.loads(a.source.read_text())
            else:
                seen = ci.fetch(a.run, os.environ.get("GITHUB_TOKEN", ""))
            return note(ROOT, a.run, seen)
        if a.command == "carry":
            return carry(ROOT, a.run)
        why = problems()
        for w in why:
            print(f"post-holder-chain: {w}", file=sys.stderr)
        n = len(_note_blobs(ROOT))
        print(f"POST-HOLDER NOTES: {'FAIL' if why else 'PASS'} ({n} notes, {len(why)} found)")
        return 1 if why else 0
    except (ChainError, ph.ObservationError, rh.HolderError, rb.BundleError, rm.ManifestError,
            OSError) as e:  # fmt: skip
        print(f"post-holder-chain: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
