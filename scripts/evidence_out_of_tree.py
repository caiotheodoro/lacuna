#!/usr/bin/env python3
"""Reports of runs kept outside the tree: what one is worth at a commit, when two are two
attempts, and where such a report may ever be committed.

  uv run python scripts/evidence_out_of_tree.py [FILE ...] [--ref REF] [--json]
                                [--require a,b,..] [--another-machine NAME ...]
                                [--out RECEIPT]      # RECEIPT outside the clone
  uv run python scripts/evidence_out_of_tree.py --verify RECEIPT [FILE ...]
  uv run python scripts/evidence_out_of_tree.py --doc     # rewrite the generated block of
                                                          # docs/EVIDENCE-OUT-OF-TREE.md
  uv run python scripts/evidence_out_of_tree.py --check   # fail if that block is not the
                                                          # one this script writes

Reads git, the records in the commit, and the files named. Runs no clone, no rig, no
test; no network. Writes nothing but the receipt with `--out` (never inside the clone)
and the block of the document with `--doc`. D230.

`scripts/evidence_completeness.py` (D216) says of the records in the tree of a holder
that none is `exact` and that none is `repeated`, and names the step for each: a report
made at the last holder and kept outside the tree, a second report made again or on
another machine. It reads no such file. This script is the reader, and the rule it holds
a file to is written here so that a file is not counted for more than it shows.

FILE is a record one of the three runs of D202 wrote (the report of a clone, the record
of a rig run, the dataset tests timed), in a place outside the clone. It is read with
the reader `scripts/release_evidence.py` has for its kind and given the word that script
gives a record in the tree (`exact` .. `stale`), at REF.

A file is REFUSED, and counts for nothing, when it
  - is inside the clone (the working copy or the git directory): a file there is a
    record in the tree, or will be, and is read by D216's command, not this one;
  - is not a JSON object, or is of no kind this script knows;
  - names its commit by anything but the forty characters of its id: a shorter name can
    be made to match (see IMPOSSIBLE below). One kind is read by a shorter name, and
    for less (see A SHORT NAME below);
  - names a commit this clone does not have.
A refused file is printed with the reason, and the command exits 1: none is left out
without being said.

A file that is read COUNTS when its record holds at REF and passed, by the rules of
D202. Two files are two ATTEMPTS only if what each measured differs (MEASURED: the
seconds and the times of writing a run records). A file with the bytes of a record in
the tree, a copy, a copy written out again with other spacing, and a file with another
name and the same measurements are one attempt. A run that left no measurement is not
told from a copy and is not a second attempt. This catches a file named twice and a
copy made in error. It does not catch a forgery: a report is not signed, and one who
writes the seconds can write others.

The claims (CLAIMS), each true or false with its reason, over the records in the tree
and the files together:

  no-impossible-record   no record in the tree, of a kind a person runs, reads as of the
                         whole content of REF. See IMPOSSIBLE.
  exact-out-of-tree      every kind has a file that counts and is `exact` or
                         `same-content` at REF: a run that saw every file REF holds.
                         `exact-out-of-tree:<kind>` asks it of one kind.
  repeated               every kind has two attempts that passed in its strongest
                         class, and no attempt on hand in that class that did not pass.
                         D216's `repeated` counts records that passed; an attempt that
                         holds and did not pass is counted against here, and so is a
                         file of a run that did not pass which the tree keeps under
                         another name than a record's (NOT_PASSED_PATTERNS).
                         `repeated:<kind>` asks it of one kind.
  second-environment     every kind has two such attempts whose records differ in what
                         they hold of where they ran (ENVIRONMENT). It is not `second
                         machine`: no record holds a name of a machine, on purpose, and
                         two machines built alike give the same fields. That a file is of
                         another machine is said by the one who made it
                         (`--another-machine NAME`), is written into the receipt as
                         said, and makes no claim true.

IMPOSSIBLE. A record in the tree of a commit that is of that commit's whole content
cannot have been written by a run of it: the id of a commit is a hash of its files, so
a file cannot hold the id of a commit that holds the file. `relation` gives `exact`
when the name resolves to the ref, and a record may name its commit by a few characters
(D202: "some name it by seven"); a commit can be made again, with another message or
time, until its id begins with characters chosen before. Seven characters are some
hundred million tries. `tests/test_evidence_out_of_tree.py` does it with five on a toy
repository: before D230 `evidence_completeness.py` read that tip as `exact`. Both
scripts now read such a record as impossible and count it for nothing.

A SHORT NAME (D262). `scripts/dataset_tests_profile.py` writes the commit of its record
as `git rev-parse --short` gives it, seven characters or a few more, and no other field
of the record holds the id. Until D262 every such file was refused, so no record of
the timed dataset tests kept outside the tree could be read here. The record is not
changed and the writer is not: the name is read, under four conditions, and the file
is then counted for less than a file that names its commit whole.
  - the kind is one of SHORT_NAMED: its record holds the SHA-256 of each file its run
    read (`inputs`). A report of a clone and a record of a rig run hold no such hashes
    and their writers give forty characters; one that gives fewer is refused as before;
  - the name is SHORT_MIN to thirty-nine characters of 0-9a-f, as git writes them: no
    `-dirty`, no `unknown`, no capital;
  - one commit of this clone, and only one, has an id that begins so. Two is refused,
    with the count: the script does not choose;
  - `inputs` is not empty, and every file it names has, in that commit, the bytes whose
    hash the record holds. A record whose hashes are of other files is not of that
    commit, whatever it is called.
The file is then read as of that commit, and the entry says so (`short_name`: the
characters written, how many, the id they were read as, the class the name alone would
have given, and the class the file is given). Its class is never above SHORT_CAP,
`inputs-equal`: the files the run hashed are the files of REF. That is shown by the
hashes in the record, read against REF, whichever commit the characters are of. What the
stronger classes say, that the run saw every file of a commit, would rest on the
characters alone, and a commit can be made whose id begins with them. So such a file is
never of the whole content, makes `exact-out-of-tree` true for nothing, and is not a
second attempt beside a record of a stronger class. What the name still decides is
which commit under REF the run is said to be of, and so whether the file holds at all:
one who can put a commit into the history REF has can choose that, here as in the tree.

The RECEIPT (`--out`) is the JSON this script prints: REF, the hash of its content, each
file's name without its folder, its SHA-256 and what it was read as, the claims, and the
hash of this script. It holds no time and no path, so the same files at the same commit
give the same bytes. `--verify RECEIPT FILE ..` makes it again and exits 1 if anything
differs, saying what. It is what an integration's report can carry. A receipt shows a
reader nothing without the files: a hash is the name of a file, not its content.

Where a report kept outside the tree may be committed is PLACES; the tests show each.

Exit 0 if no file was refused and every claim named by `--require` is true (default:
`no-impossible-record`), 1 if not, 2 if the question cannot be asked.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_completeness as ec  # noqa: E402
import release_evidence as ev  # noqa: E402
import release_holder as rh  # noqa: E402

SCHEMA = "lacuna-evidence-out-of-tree/1"
DECISION = "D230"
DOC = ROOT / "docs" / "EVIDENCE-OUT-OF-TREE.md"
# The commit the block of the document is written for: the tip of the second walk of
# D202's order (D226), its second holder with one hosted run recorded on top (D201). No
# file is named for the block: no report of that tip is kept outside the tree.
DOC_REF = "8f963e57e8657c71f8aeead29add6c64c5035b5a"
BEGIN = "<!-- generated by scripts/evidence_out_of_tree.py: begin -->"
END = "<!-- generated by scripts/evidence_out_of_tree.py: end -->"
FULL_ID = re.compile(r"[0-9a-f]{40}")
# A name of a commit shorter than its id that is read at all (D262). Seven is what
# `git rev-parse --short` writes at the least; the kinds are those whose record holds a
# hash of every file its run read, and the class such a file is given is never above
# SHORT_CAP.
SHORT_DECISION = "D262"
SHORT_MIN = 7
SHORT_NAMED = ("dataset-profile",)
SHORT_CAP = "inputs-equal"
SHA256 = re.compile(r"[0-9a-f]{64}")
NOT_FULL = "names its commit by something other than the 40 characters of its id"
WHOLE = ec.WHOLE
RANK = ec.RANK
LOCAL = ev.RUNNABLE
BASE_CLAIMS = ("no-impossible-record", "exact-out-of-tree", "repeated", "second-environment")
PER_KIND = ("exact-out-of-tree", "repeated")
CLAIMS = BASE_CLAIMS + tuple(f"{c}:{k}" for c in PER_KIND for k in LOCAL)
# What a run measures and a copy repeats: the last key of a leaf of the record.
MEASURED = re.compile(r"(seconds|_s|elapsed_wall_clock|written_utc|started_utc|ended_utc)$")
# What a record holds of where it ran. None of these is a name of a machine.
ENVIRONMENT = ("machine", "environment", "python", "python_requested", "tools", "docker_server")
# Files in the tree that are of a run of a kind which did not pass, under names the status
# of D202 does not read as that kind's records. Read here so that an attempt on file that
# did not pass is counted against `repeated`, and only for that: none of them can count.
NOT_PASSED_PATTERNS = {
    "repro-fresh": ("tests/fixtures/repro/unfinished_*.json",),
    "rig-smoke": ("tests/fixtures/repro/rig_failed_*.json",),
    "dataset-profile": (),
}
SAID = "said by the one who named the file; no record shows it"

# Where a report kept outside the tree may be committed. `may` is one of MAY. Each is
# shown by the test named, on a toy repository.
MAY = ("never", "not as the rules stand", "yes, and it is then another thing", "yes")
PLACES = (
    {
        "place": "the tree of the commit the report names",
        "may": "never",
        "why": "the id of a commit is a hash of its files; a commit that held the report "
        "would be another commit, and the report would name its parent",
        "shown_by": "test_a_report_committed_at_the_tip_it_names_leaves_another_tip",
    },
    {
        "place": "a later commit of evidence, under a name `release_evidence.py` reads "
        "as a record (tests/fixtures/repro/fresh_clone_<name>_<short>.json), registered "
        "like the others",
        "may": "yes, and it is then another thing",
        "why": "it stays a report of the whole content of the commit it names, which is "
        "then a past holder; at the new tip it is `evidence-only` at best, as every "
        "record in the tree is. The tip of the day has no `exact` record in its tree "
        "again",
        "shown_by": "test_a_report_committed_later_is_whole_of_its_commit_and_not_of_the_tip",
    },
    {
        "place": "the folder of observations on top of the holder (D201)",
        "may": "not as the rules stand",
        "why": "that folder holds records of hosted runs alone, each of which anyone can "
        "read again from the host (`make post-holder-live`); a report of a local run "
        "there is refused and the tip is no longer held. A local report has no host to "
        "be read again from: to admit it is to widen what a holder is, and is the "
        "owner's (D215 narrowed it)",
        "shown_by": "test_a_local_report_in_the_folder_of_observations_is_refused",
    },
    {
        "place": "the receipt, in the integration's report outside the repository",
        "may": "yes",
        "why": "it changes no commit. It is a name and a hash: it shows a reader nothing "
        "until the file is handed over, and `--verify` then says whether it is the file",
        "shown_by": "test_a_receipt_is_made_again_from_the_files_and_a_changed_file_is_told",
    },
    {
        "place": "the receipt, as a git note on the holder (D217 keeps the last hosted run so)",
        "may": "yes",
        "why": "a note changes no commit and is in no tree; it reaches a reader only if "
        "the notes are sent, which nothing here does",
        "shown_by": "test_a_receipt_is_made_again_from_the_files_and_a_changed_file_is_told",
    },
)


class OutOfTreeError(Exception):
    pass


# One file ------------------------------------------------------------------------------


def detect(body: dict) -> str | None:
    """The kind of record a file is, from the fields each of the three writers leaves."""
    if isinstance(body.get("steps"), list) and "verdict" in body:
        return "repro-fresh"
    if isinstance(body.get("integrity"), dict) and "agent_exit_codes" in body:
        return "rig-smoke"
    if isinstance(body.get("runs"), dict) and "validator" in body:
        return "dataset-profile"
    return None


def _leaves(node, at: str = ""):
    if isinstance(node, dict):
        for k in sorted(node):
            yield from _leaves(node[k], f"{at}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _leaves(v, f"{at}[{i}]")
    else:
        yield at, node


def _digest(value) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode()).hexdigest()


def measured(body: dict) -> str | None:
    """One hash of what the run measured, or None for a record with no measurement."""
    found = [(at, v) for at, v in _leaves(body) if MEASURED.search(at) and v is not None]
    return _digest(found) if found else None


def environment(body: dict) -> dict:
    return {k: body[k] for k in ENVIRONMENT if body.get(k) is not None}


def inside(repo: Path, path: Path) -> bool:
    """True if the file is in the working copy or the git directory of the clone."""
    where = path.resolve()
    top = Path(ev._git(repo, "rev-parse", "--show-toplevel").strip()).resolve()
    return any(where == d or d in where.parents for d in (top, ev.git_dir(repo).resolve()))


def commits_beginning(repo: Path, prefix: str) -> list[str]:
    """The ids of the commits of the clone that begin with `prefix` (four characters or
    more of 0-9a-f). Objects that are not commits are left out."""
    found = ev._try(repo, "rev-parse", f"--disambiguate={prefix}") or ""
    return sorted(
        i for i in found.split() if (ev._try(repo, "cat-file", "-t", i) or "").strip() == "commit"
    )


def inputs_not_of(repo: Path, body: dict, commit: str) -> list[str] | None:
    """The files a record holds a hash of whose bytes in `commit` are others, or are not
    there. None if the record holds no hash, or something that is not one."""
    inputs = body.get("inputs")
    if not isinstance(inputs, dict) or not inputs:
        return None
    if not all(
        isinstance(k, str) and isinstance(v, str) and SHA256.fullmatch(v) for k, v in inputs.items()
    ):
        return None
    return ev._profile_moved(repo, body, commit, commit)


def short_name(repo: Path, kind: str, body: dict, named: str) -> tuple[str | None, str]:
    """The one commit a name shorter than an id is read as (D262), or None and why not."""
    if kind not in SHORT_NAMED:
        return None, NOT_FULL
    if not re.fullmatch(rf"[0-9a-f]{{{SHORT_MIN},39}}", named):
        return None, (
            f"{NOT_FULL}, and not by {SHORT_MIN} to 39 characters of 0-9a-f that begin it"
        )
    found = commits_beginning(repo, named)
    if not found:
        return None, f"names a commit this clone does not have ({named[:12]})"
    if len(found) > 1:
        return None, (
            f"names its commit by {len(named)} characters ({named}) that begin the ids of "
            f"{len(found)} commits of this clone: none is chosen"
        )
    wrong = inputs_not_of(repo, body, found[0])
    if wrong is None:
        return None, (
            f"names its commit by {len(named)} characters and holds no hash of a file its "
            "run read: nothing but the characters says which commit it is of"
        )
    if wrong:
        return None, (
            f"names its commit by {len(named)} characters ({named}), and the one commit "
            f"here that begins so ({found[0][:12]}) does not hold the files the record has "
            f"hashes of: {', '.join(wrong[: ev.SHOWN])}"
            + (f" and {len(wrong) - ev.SHOWN} more" if len(wrong) > ev.SHOWN else "")
        )
    return found[0], ""


def read_file(repo: Path, path: Path, ref: str) -> dict:
    """One file outside the clone, read as a record at `ref`; `refused` says why not."""
    out: dict = {"name": path.name}

    def refuse(why: str) -> dict:
        return out | {"refused": why}

    if inside(repo, path):
        return refuse("inside the clone: a record in the tree is read by evidence_completeness.py")
    try:
        data = path.read_bytes()
    except OSError as e:
        return refuse(f"not read: {e.strerror or type(e).__name__}")
    out |= {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    try:
        body = json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return refuse("not JSON")
    if not isinstance(body, dict):
        return refuse("not a JSON object")
    kind = detect(body)
    if kind is None:
        return refuse(f"of no kind this script reads ({', '.join(LOCAL)})")
    named = ev.KINDS[kind]["read"](body)["commit"]
    if not isinstance(named, str):
        return refuse(NOT_FULL)
    short = None
    if FULL_ID.fullmatch(named):
        commit = named
        if ev.resolve(repo, named) != named:
            return refuse(f"names a commit this clone does not have ({named[:12]})")
    else:
        commit, why = short_name(repo, kind, body, named)
        if commit is None:
            return refuse(why)
    # Read by the id, so that the reader of the kind and the script agree on the commit
    # whatever else the characters could be taken for (a branch of that name, say). The
    # file is not written; `body` is this call's own.
    as_read = body
    if commit != named:
        as_read = body | {"commit": commit}
        if body.get("commit_at_start") == named:
            as_read["commit_at_start"] = commit
    r = ev.read_record(repo, kind, as_read, ref)
    rel = r["relation"]
    cls, holds = rel["class"], bool(rel["holds"])
    if commit != named:
        by_name = cls
        if cls in ev.HOLDS and RANK.index(cls) < RANK.index(SHORT_CAP):
            # The stronger classes say the run saw every file of a commit. Only the
            # characters say which commit; the hashes say the files it read are REF's.
            cls = SHORT_CAP if rel.get("inputs_moved") == [] else "stale"
            holds = cls in ev.HOLDS and bool(rel["in_history"])
        short = {
            "decision": SHORT_DECISION,
            "written": named,
            "characters": len(named),
            "read_as": commit,
            "class_by_the_name": by_name,
            "class_given": cls,
            "why": "the one commit of the clone whose id begins so, and whose files have "
            "the hashes the record holds; counted for no more than the hashes show",
        }
    return out | {
        "kind": kind,
        "commit": commit,
        "short_name": short,
        "class": cls,
        "in_history": bool(rel["in_history"]),
        "holds": holds,
        "passed": bool(r["passed"]),
        "verdict": r["verdict"],
        "says": r["says"],
        "counts": bool(holds and r["passed"]),
        "not_seen": ec.unseen(rel) if cls == "evidence-only" else None,
        "canonical_sha256": _digest(body),
        "measured_sha256": measured(body),
        "environment_sha256": _digest(environment(body)),
        "environment": ec.environment(kind, body),
    }


# The records in the tree and the files, kind by kind -------------------------------------


def not_passed_at(repo: Path, at: str, kind: str) -> dict[str, tuple[dict, dict]]:
    """The files of NOT_PASSED_PATTERNS in the commit `at`, each read as a record of the
    kind. One that reads as passed is left out: it is not what the name says, and a
    file under such a name is never a pass."""
    out = {}
    for pattern in NOT_PASSED_PATTERNS[kind]:
        folder = str(Path(pattern).parent)
        names = ev._git(repo, "ls-tree", "-r", "--name-only", "-z", at, "--", folder)
        for path in sorted(p for p in names.split("\0") if p):
            if not fnmatchcase(path, pattern) or path.count("/") != pattern.count("/"):
                continue
            try:
                body = json.loads(ev._git(repo, "show", f"{at}:{path}"))
            except json.JSONDecodeError:
                continue
            if isinstance(body, dict):
                r = ev.read_record(repo, kind, body, at)
                if not r["passed"]:
                    out[path] = (r, body)
    return out


def in_tree(repo: Path, at: str, kind: str, status: dict) -> list[dict]:
    """The records of a kind in the commit `at` that hold there, passed or not, and the
    files of runs of that kind that did not pass and hold there."""
    bodies = ev.records_at(repo, at, kind)
    found = {p: (r, bodies[p]) for p, r in status["kinds"][kind]["records"].items()}
    found |= not_passed_at(repo, at, kind)
    out = []
    for path, (r, body) in sorted(found.items()):
        if not r["relation"]["holds"]:
            continue
        out.append(
            {
                "path": path,
                "commit": r["relation"]["commit"],
                "class": r["relation"]["class"],
                "passed": bool(r["passed"]),
                "canonical_sha256": _digest(body),
                "measured_sha256": measured(body),
                "environment_sha256": _digest(environment(body)),
            }
        )
    return out


def kind_report(tree: list[dict], files: list[dict]) -> dict:
    impossible = [t["path"] for t in tree if t["class"] in WHOLE]
    pool = [t | {"where": t["path"]} for t in tree if t["class"] not in WHOLE]
    pool += [f | {"where": f"outside the tree: {f['name']}"} for f in files if f["holds"]]
    passing = [p for p in pool if p["passed"]]
    best = min((p["class"] for p in passing), key=RANK.index) if passing else None
    attempts: dict[str, dict] = {}
    not_told_apart = []
    for p in (p for p in passing if p["class"] == best):
        key = p["measured_sha256"]
        if key is None or key in attempts:
            # Without a measurement a second file is not told from a copy of the first.
            if attempts:
                not_told_apart.append(p["where"])
                continue
            key = key or "no measurement"
        attempts[key] = p
    failed = [p["where"] for p in pool if p["class"] == best and not p["passed"]]
    whole = [f["name"] for f in files if f["counts"] and f["class"] in WHOLE]
    environments = {p["environment_sha256"] for p in attempts.values()}
    return {
        "impossible_in_tree": impossible,
        "strongest_class": best,
        "attempts": [p["where"] for p in attempts.values()],
        "commits_of_the_attempts": sorted({p["commit"] for p in attempts.values()}),
        "one_attempt_with_another": not_told_apart,
        "held_and_not_passed_in_that_class": failed,
        "whole_outside_the_tree": whole,
        "repeated": len(attempts) >= 2 and not failed,
        "environments_recorded": len(environments),
    }


def report(
    repo: Path = ROOT,
    ref: str = "HEAD",
    files: list[Path] | tuple[Path, ...] = (),
    another_machine: list[str] | tuple[str, ...] = (),
) -> dict:
    if ev.resolve(repo, ref) is None:
        raise OutOfTreeError(f"{ref} is not a commit of this clone")
    head = rh.head_of(repo, ref)
    names = [p.name for p in files]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise OutOfTreeError(f"two files of one name ({', '.join(twice)}): a receipt names a file")
    stray = sorted(set(another_machine) - set(names))
    if stray:
        raise OutOfTreeError(f"--another-machine names no file given: {', '.join(stray)}")
    at, over = ec.evidence_ref(repo, ref)
    status = ev.status(repo, at)
    # The records are read at the holder under the observations, as D216's command reads
    # them. Whether the observations are ones the holder's rule admits is asked of the
    # ref, as the status of D202 asks it (D214): D216's `held` does not ask.
    refused_above = ev.observation_problems(repo, head) if over else []
    read = [read_file(repo, p, head) for p in sorted(files, key=lambda p: p.name)]
    refused = [f for f in read if "refused" in f]
    good = [f for f in read if "refused" not in f]
    tree = {k: in_tree(repo, at, k, status) for k in LOCAL}
    for f in good:
        same = [
            t["path"] for t in tree[f["kind"]] if t["canonical_sha256"] == f["canonical_sha256"]
        ]
        f["a_copy_of_the_record_in_the_tree"] = same[0] if same else None
        f["another_machine"] = SAID if f["name"] in another_machine else None
    kinds = {k: kind_report(tree[k], [f for f in good if f["kind"] == k]) for k in LOCAL}

    def over(key: str, true_if) -> tuple[bool, str, dict[str, bool]]:
        each = {k: bool(true_if(v)) for k, v in kinds.items()}
        no = [k for k, t in each.items() if not t]
        return not no, (f"not for: {', '.join(no)}" if no else "for every kind"), each

    impossible = [p for v in kinds.values() for p in v["impossible_in_tree"]]
    exact = over("exact", lambda v: v["whole_outside_the_tree"])
    repeated = over("repeated", lambda v: v["repeated"])
    second = over("env", lambda v: v["repeated"] and v["environments_recorded"] >= 2)
    claims = {
        "no-impossible-record": (
            not impossible,
            "a record in the tree reads as of the whole content of the commit that holds "
            f"it, which no run of that commit can have written: {', '.join(impossible)}"
            if impossible
            else "no record in the tree reads as of the whole content",
        ),
        "exact-out-of-tree": exact[:2],
        "repeated": repeated[:2],
        "second-environment": second[:2],
    }
    for name, each in (("exact-out-of-tree", exact[2]), ("repeated", repeated[2])):
        for k, t in each.items():
            v = kinds[k]
            if name == "repeated":
                why = (
                    f"{len(v['attempts'])} attempt(s) that passed in the class "
                    f"`{v['strongest_class']}`, {len(v['held_and_not_passed_in_that_class'])} "
                    "that did not"
                )
            else:
                why = f"{len(v['whole_outside_the_tree'])} file(s) of the whole content that count"
            claims[f"{name}:{k}"] = (t, why)
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "rule_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "ref": head,
        "read_at": at,
        "content_sha256": ev.tree_digest(repo, head),
        "is_holder": status["is_holder"],
        "held_in_tree": bool(status["ok"]) and not refused_above,
        "files": good,
        "refused": refused,
        "kinds": kinds,
        "claims": {name: {"true": bool(t), "why": why} for name, (t, why) in claims.items()},
        "places": [{k: p[k] for k in ("place", "may", "why")} for p in PLACES],
    }


def lines(r: dict) -> list[str]:
    out = [
        f"out-of-tree: {r['ref'][:12]} "
        + ("is a holder" if r["is_holder"] else "is not a holder")
        + f"; content {r['content_sha256'][:12]}; "
        + ("held" if r["held_in_tree"] else "not held")
        + " by the records in its tree (D202)"
    ]
    out.append(f"out-of-tree: files read: {len(r['files'])}; refused: {len(r['refused'])}")
    for f in r["refused"]:
        out.append(f"out-of-tree:   REFUSED {f['name']}: {f['refused']}")
    for f in r["files"]:
        out.append(
            f"out-of-tree:   {f['name']} sha256 {f['sha256']}: {f['kind']}, of "
            f"{f['commit'][:12]}, `{f['class']}`"
            + ("" if f["holds"] else ", does not hold here")
            + f", {f['verdict']}; "
            + ("counts" if f["counts"] else "does not count")
        )
        if f["short_name"]:
            n = f["short_name"]
            out.append(
                f"out-of-tree:     names its commit by {n['characters']} characters "
                f"({n['written']}), read as {n['read_as'][:12]} ({n['decision']}): "
                f"{n['why']}; `{n['class_given']}`, where the name alone would give "
                f"`{n['class_by_the_name']}`"
            )
        if f["a_copy_of_the_record_in_the_tree"]:
            out.append(
                "out-of-tree:     the content of the record in the tree "
                f"{f['a_copy_of_the_record_in_the_tree']}: not another attempt"
            )
        if f["not_seen"]:
            u = f["not_seen"]
            out.append(
                f"out-of-tree:     not seen by the run: {len(u['records'])} record(s), "
                f"{len(u['documents'])} document(s), {len(u['code'])} file(s) of code"
            )
        if f["another_machine"]:
            out.append(f"out-of-tree:     of another machine: {f['another_machine']}")
    for kind, k in r["kinds"].items():
        out.append(
            f"out-of-tree: {kind}: "
            + (
                f"strongest class `{k['strongest_class']}`; "
                if k["strongest_class"]
                else "nothing that holds and passed; "
            )
            + f"{len(k['attempts'])} attempt(s) that passed in it, of "
            f"{len(k['commits_of_the_attempts'])} commit(s), "
            f"{len(k['held_and_not_passed_in_that_class'])} that did not; "
            f"{len(k['whole_outside_the_tree'])} file(s) of the whole content; "
            f"{k['environments_recorded']} environment(s) recorded among the attempts"
        )
        for where in k["one_attempt_with_another"]:
            out.append(f"out-of-tree:   not told from an attempt already counted: {where}")
        for where in k["held_and_not_passed_in_that_class"]:
            out.append(f"out-of-tree:   held and did not pass: {where}")
        for where in k["impossible_in_tree"]:
            out.append(f"out-of-tree:   IMPOSSIBLE in the tree, counted for nothing: {where}")
    for name in BASE_CLAIMS:
        c = r["claims"][name]
        out.append(f"out-of-tree: {'yes' if c['true'] else 'no ':<3} {name}: {c['why']}")
    out.append(
        "out-of-tree: machines: no record holds a name of one. `second-environment` is of "
        "what the records hold; that a file is of another machine is said, not shown."
    )
    out.append("out-of-tree: where a report kept outside the tree may be committed:")
    for p in r["places"]:
        out.append(f"out-of-tree:   {p['may']}: {p['place']}")
    return out


# The receipt ---------------------------------------------------------------------------


def dump(r: dict) -> str:
    return json.dumps(r, indent=1, sort_keys=True) + "\n"


def write_receipt(repo: Path, r: dict, out: Path) -> None:
    if inside(repo, out):
        raise OutOfTreeError(
            "the receipt is not written inside the clone: a commit that held it would be "
            "another commit than the one it names"
        )
    out.write_text(dump(r))


def verify(repo: Path, receipt: Path, files: list[Path]) -> list[str]:
    """What differs between a receipt and the one made now from the files given."""
    try:
        then = json.loads(receipt.read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise OutOfTreeError(f"the receipt is not read: {type(e).__name__}") from e
    if not isinstance(then, dict) or then.get("schema") != SCHEMA:
        raise OutOfTreeError(f"not a receipt of this script ({SCHEMA})")
    ref = str(then.get("ref") or "")
    if not FULL_ID.fullmatch(ref) or ev.resolve(repo, ref) != ref:
        raise OutOfTreeError(f"the receipt names a commit this clone does not have ({ref[:12]})")
    said = [f["name"] for f in then.get("files") or [] if f.get("another_machine")]
    now = report(repo, ref, files, [n for n in said if n in {p.name for p in files}])
    why = []
    if then.get("rule_sha256") != now["rule_sha256"]:
        why.append("made by another version of this script: its rule is not the one here")
    was = {f["name"]: f for f in (then.get("files") or []) + (then.get("refused") or [])}
    are = {f["name"]: f for f in now["files"] + now["refused"]}
    for name in sorted(set(was) | set(are)):
        if name not in are:
            why.append(f"{name}: named by the receipt and not given")
        elif name not in was:
            why.append(f"{name}: given and not named by the receipt")
        elif was[name].get("sha256") != are[name].get("sha256"):
            why.append(f"{name}: not the bytes the receipt names")
        elif was[name] != are[name]:
            keys = sorted(
                k for k in set(was[name]) | set(are[name]) if was[name].get(k) != are[name].get(k)
            )
            why.append(f"{name}: read otherwise now ({', '.join(keys)})")
    for key in sorted(set(then) | set(now)):
        if key not in ("files", "refused", "rule_sha256") and then.get(key) != now.get(key):
            why.append(f"`{key}` is not what the files give now")
    return why


# The block of the document ---------------------------------------------------------------


def block(r: dict) -> str:
    body = [
        BEGIN,
        "",
        f"`uv run python scripts/evidence_out_of_tree.py --ref {r['ref'][:12]}`, with no "
        "file named, unedited:",
        "",
        "```",
        *[re.sub(r"^out-of-tree: ?", "", line) for line in lines(r)],
        "```",
        "",
        END,
    ]
    return "\n".join(body)


def doc_block(text: str) -> str | None:
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        return None
    return text[text.index(BEGIN) : text.index(END) + len(END)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("files", nargs="*", type=Path, metavar="FILE")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--require",
        default="no-impossible-record",
        help=f"comma-separated claims; of {', '.join(CLAIMS)}",
    )
    ap.add_argument(
        "--another-machine",
        action="append",
        default=[],
        metavar="NAME",
        help="the name of a FILE its maker says is of another machine; written as said",
    )
    ap.add_argument("--out", type=Path, metavar="RECEIPT", help="outside the clone")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--verify", type=Path, metavar="RECEIPT")
    mode.add_argument("--doc", action="store_true", help=f"rewrite the block for {DOC_REF[:12]}")
    mode.add_argument("--check", action="store_true", help="fail if the block is not current")
    args = ap.parse_args(argv)
    try:
        if args.doc or args.check:
            if ev.resolve(ROOT, DOC_REF) is None:
                raise OutOfTreeError(f"{DOC_REF[:12]} is not in this clone")
            text = DOC.read_text()
            old, new = doc_block(text), block(report(ROOT, DOC_REF))
            if old is None:
                raise OutOfTreeError(f"{DOC.name} has not one generated block")
            if args.check:
                same = old == new
                print(f"out-of-tree: the block of {DOC.name} is {'' if same else 'not '}current")
                return 0 if same else 1
            DOC.write_text(text.replace(old, new))
            return 0
        if args.verify:
            why = verify(ROOT, args.verify, args.files)
            for line in why:
                print(f"out-of-tree: {line}")
            print(
                "out-of-tree: the receipt is "
                + ("not " if why else "")
                + "what these files give at the commit it names"
            )
            return 1 if why else 0
        wanted = [w for w in args.require.split(",") if w]
        unknown = [w for w in wanted if w not in CLAIMS]
        if unknown:
            raise OutOfTreeError(f"not a claim: {', '.join(unknown)} (of {', '.join(CLAIMS)})")
        r = report(ROOT, args.ref, args.files, args.another_machine)
        if args.out:
            write_receipt(ROOT, r, args.out)
    except (OutOfTreeError, ec.CompletenessError, ev.EvidenceError, rh.HolderError) as e:
        print(f"out-of-tree: {e}", file=sys.stderr)
        return 2
    print(dump(r) if args.json else "\n".join(lines(r)), end="" if args.json else "\n")
    failed = [w for w in wanted if not r["claims"][w]["true"]]
    if not args.json:
        if failed:
            print(f"out-of-tree: asked for and not true: {', '.join(failed)}")
        if r["refused"]:
            print(f"out-of-tree: {len(r['refused'])} file(s) refused and counted for nothing")
    return 1 if failed or r["refused"] else 0


if __name__ == "__main__":
    sys.exit(main())
