#!/usr/bin/env python3
"""Record what was observed at a release holder after it was sent, and leave it a holder.

  uv run python scripts/post_holder_record.py status          # the observations in HEAD's
                                                               # tree and what is wrong
  uv run python scripts/post_holder_record.py check           # the same checks; exit 1 on any
  GITHUB_TOKEN=... uv run python scripts/post_holder_record.py record 46851635938
                                                               # at a holder: read the run,
                                                               # write its record, commit it
                                                               # alone
  uv run python scripts/post_holder_record.py record 46851635938 --from FILE
                                                               # the same from a record
                                                               # scripts/ci_runs.py wrote
  ... record RUN --carried                                     # a run at a holder of an
                                                               # earlier release commit, as
                                                               # ordinary work
  ... record RUN --no-commit                                   # write and check, commit nothing
  GITHUB_TOKEN=... uv run python scripts/post_holder_record.py live --record FILE
                                                               # against the host now, with
                                                               # host-read evidence
  uv run python scripts/post_holder_record.py live --check FILE  # that evidence, no network

Uploads nothing, pushes nothing and makes no tag, and has no code that could. `record`
reads GitHub with scripts/ci_runs.py (the token is read from the environment and written
nowhere) and makes one local commit.

What it is for (docs/DECISIONS.md D201). The hosted workflow runs at a commit after the
commit is sent. For a release holder (D148, D174) that leaves no place for the run's
record: the holder is the release commit C plus the two records about C and no other
change, so the holder cannot hold it, and a commit on top that adds a file under
tests/fixtures/ci/ changes C's content and the tip is no holder any more. Each wave's
final run therefore went unrecorded, or was recorded a wave later by whoever remembered.

The rule. One folder is left out of the comparison of a tip with C:
artifacts/release/observations/<C>/, with C's full id as its name
(release_manifest.observation_prefix). A commit on top of a holder of C that adds a file
there and nothing else has C's content still, and the tip is a holder of C as before.
Nothing of a manifest changes: C's own tree cannot hold a folder named for C, so every
`content_sha256` is the hash it was. From the next release commit on, the folder is
ordinary content: hashed by that commit's manifest and packed in its archives. So an
observation is outside the release it observes and inside every later one.

What the folder may hold, and nothing else (`tree_problems`, read from the tree alone):
- files named <run id>.json, mode 100644, each the exact bytes this script writes for
  the record it parses to, with this schema, this script's sentence and no other key;
- `release_commit` is the folder's name; `holder` is a full id that is not it;
- `observed` is a record of scripts/ci_runs.py that agrees with itself (its own check),
  of this repository's validate workflow, at the commit `holder` names;
- the records of one folder are a chain: `sequence` 1, 2, ... each once, and each after
  the first names the run before it and the SHA-256 of that record's file;
- `observed` has the keys scripts/ci_runs.py --fetch writes and no other, at every
  level, in the script's order at the top; every string is one line of printable
  characters, MAX_STRING at most; every number is finite; the file is MAX_BYTES at most
  (`shape_problems`, D215). ci_runs' own check holds a record to agree with itself and
  not to its keys, so until D215 a record with one more key, of any size and content,
  was passed, and the folder left out of the hash could carry a file of source in it.
  The two bounds are conventions, set above the largest record committed at the time.
release_manifest.tip_problems runs this whenever the tip holds a file of the folder left
out. What a record can still carry that the hash would have refused is what fits in the
strings the script does write (names of jobs, steps and tests, the lines of a log), one
line each and bounded; whether they are the host's is `live`'s question.

What the history must say (`history_problems`; a clone cut off above C is not checked,
and `status` says so):
- C and the holder are ancestors of the ref, and the holder releases C
  (release_holder.release_commit) and holds a manifest that names C. A run at a commit
  of ordinary work, at C itself, or at the holder of another release commit is refused
  under C's folder: that is the stale holder, a green run of an old tip filed as this
  one's;
- the file was added once, by a commit the holder is an ancestor of: a record cannot be
  in the commit it observes or before it;
- no commit since has changed or removed a file of the folder. The chain says the same
  from the tree for every record but the last; the history says it for the last, and
  for a folder whose every file was taken out: the folders are read from the history
  as well as from the tree, so a tree with no observation is checked too;
- each record after the first was added by a commit after the one that added the record
  before it (D215): two records in one commit, or the second committed ahead of the
  first, are a chain in the tree and were never one written on top of the other;
- the history read is the one stored (`clone_problems`, D215): a clone that holds a
  replacement (`git replace`) or a file of grafts shows git another history, in which
  the commit that removed a record need not appear. Such a clone is refused whole,
  with or without an observation in its tree. A push sends neither and a clone makes
  neither, so this is a check of the clone the command runs in and of no other.
Since D215 a release holder is held to all of this for every folder in its tree and its
history, not for its own alone (release_manifest.observation_history_problems): the
folder of an earlier release commit is content of the next, and a record of it removed
or rewritten in a commit of ordinary work moved no hash the next holder compared.
scripts/release_holder.py's preflight says the same before anything is built.

Removal (D215). There is none. A commit that removes or changes a record is refused,
and is never made good by a later commit: not by a revert, not by the same bytes added
again (the file is then added twice), not by a new record in its place, not by a new
release on top. Every holder of that history fails from then on, and so does `make
test`. The way back is a branch without the commit, which is possible until it is
sent. A record that must go after that (a record should hold nothing private: it is
counts, names of tests and times) needs the history rewritten, or a dated decision
that changes this rule; the script has no switch for it.

`record` refuses, before it writes: a HEAD on no branch, an operation in progress, any
change in the working copy, a record of the run that already exists, a run that is not
completed or whose record does not agree with itself, a run of another repository or
workflow. Without `--carried`, HEAD must be a holder whose every check passes and the
run's commit must be one of HEAD's commits of records for the commit HEAD releases;
the file goes under that commit's folder. With `--carried` the run's commit must be an
ancestor of HEAD that is a holder of an earlier release commit, the file goes under that
commit's folder, and HEAD must not be a holder: the file is ordinary work there and
would unmake one. After the commit the checks are run again on it, and it is taken back
(`git reset --soft`) if HEAD no longer releases what it did or any check fails; the file
stays on disk and is named.

What it does not show. That a record is what GitHub held: `live` asks again while the
host keeps the run (14 days for the shares' reports); a record forged whole, in the
script's bytes and of a run that never was, passes every check that reads the clone.
`live --record` writes the public URL, status, body hash and rate-limit headers of every
read, never the token or a signed query; a refusal, rate limit or incomplete read makes
the verdict unknown (exit 2), never a mismatch.
That the last record of a folder is the one first written: no later record names it,
and a commit amended or dropped before it was sent is in no history, so a last record
rewritten that way passes; the next record, or the next release's content hash, is what
fixes it. That the run was green: a red run
is recorded as it was, and `status` prints each conclusion. The run of the commit that
holds an observation is, again, a run after it: the last link of the chain is always
unrecorded, and `status` says which commit that is. A tree of observations says nothing
about the release itself; the manifest and the rehearsal do.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as ci  # noqa: E402
import host_read as hr  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

SCHEMA = "lacuna-post-holder-observation/1"
LIVE_SCHEMA = "lacuna-post-holder-live/1"
FOLDER = rm.OBSERVATIONS_DIR
WORKFLOW = ".github/workflows/validate.yml"
KEYS = ("schema", "what", "release_commit", "holder", "sequence", "previous", "observed")
DECISION = "D201"
WHAT = (
    "One run of this repository's validate workflow at a release holder, recorded after "
    "the holder was sent by scripts/post_holder_record.py (docs/DECISIONS.md D201). "
    "`release_commit` is the commit the holder releases and the name of this file's "
    "folder; `holder` is the commit the run was of: the release commit plus the records "
    "about it, and observations like this one, and no other change. `observed` is the "
    "record scripts/ci_runs.py --fetch makes of the run, unchanged. `sequence` counts the "
    "records of this folder from 1 and `previous` names the run before this one and the "
    "SHA-256 of its file. The file is not part of the release it observes: the content "
    "hash of that release's manifest leaves this folder out, and that of every later "
    "release holds it. It says what a run did, green or not, and nothing about what was "
    "released."
)
HARDENING = "D215"
# The bounds of a record (D215). Conventions of this script, not measurements: the largest
# record committed when they were set was under 20 kB and its longest string under 900
# characters.
MAX_BYTES = 1 << 20
MAX_STRING = 1024
_PATH = re.compile(re.escape(FOLDER) + r"/([0-9a-f]{40})/([1-9][0-9]*)\.json")
_FOLDER = re.compile(re.escape(FOLDER) + r"/([0-9a-f]{40})/")
_ID = re.compile(r"[0-9a-f]{40}")


class ObservationError(Exception):
    pass


def dump(record: dict) -> bytes:
    """The bytes of a record's file: the form scripts/ci_runs.py writes its own in."""
    return ci.dump(record).encode()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_ancestor(repo: Path, old: str, new: str) -> bool:
    r = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", old, new], capture_output=True
    )
    return r.returncode == 0


# What a tree holds -----------------------------------------------------------------------


def entries(repo: Path, ref: str = "HEAD") -> list[tuple[str, str, str]]:
    """(mode, blob id, path) of every file of a commit under the folder of observations."""
    listing = rb._git(repo, "ls-tree", "-r", "-z", "--full-tree", f"{ref}^{{commit}}", "--", FOLDER)
    out = []
    for rec in listing.split(b"\0"):
        if rec:
            meta, raw = rec.split(b"\t", 1)
            mode, _, blob = meta.decode().split()
            out.append((mode, blob, raw.decode("utf-8", "surrogateescape")))
    return out


def _blob(repo: Path, mode: str, blob: str) -> bytes | None:
    """The bytes of a tree's entry, or None for one that is no file: a commit of another
    repository (mode 160000) has no bytes here."""
    if mode == "160000":
        return None
    return rb._git(repo, "cat-file", "blob", blob)


def read_folder(repo: Path, ref: str, commit: str) -> dict[int, tuple[dict, bytes]]:
    """run id -> (record, bytes) of the well-named files of one release commit's folder.
    A file that does not parse to an object is left out; `tree_problems` names it."""
    out = {}
    for mode, blob, path in entries(repo, ref):
        m = _PATH.fullmatch(path)
        if m and m.group(1) == commit:
            data = _blob(repo, mode, blob)
            if data is None:
                continue
            try:
                rec = json.loads(data)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out[int(m.group(2))] = (rec, data)
    return out


def in_order(folder: dict[int, tuple[dict, bytes]]) -> list[int]:
    """The runs of a folder by `sequence`, those without a whole one last."""

    def key(run: int) -> tuple[int, int]:
        seq = folder[run][0].get("sequence")
        return (seq if isinstance(seq, int) and not isinstance(seq, bool) else 1 << 62, run)

    return sorted(folder, key=key)


def folders(repo: Path, ref: str = "HEAD") -> list[str]:
    """The release commits that have a folder in the tree, by name."""
    return sorted({m.group(1) for _, _, p in entries(repo, ref) if (m := _PATH.fullmatch(p))})


# The shape of what scripts/ci_runs.py --fetch writes (D215). ci_runs.record_problems
# holds a record to agree with itself and does not hold it to these keys: a record with
# one more key, of any size, agreed with itself, and the folder left out of the content
# hash could carry it. Each name maps to (required keys, optional keys); a key's value is
# a type, a tuple of types, a list of one type, or the name of another shape.
_INT, _NUM, _STR, _OPT_STR = "int", "number", "string", "string or null"
_TIME, _OPT_INT, _OPT_NUM = "time", "int or null", "number or null"
_OPT_TIME = "time or null"
_SHAPES: dict[str, tuple[dict, dict]] = {
    "record": (
        {
            "schema": _STR,
            "what": _STR,
            "read_at": _TIME,
            "repository": _STR,
            "workflow": _STR,
            "run": "run",
            "jobs": ["job"],
            "shares": ["share"],
            "totals": "totals",
        },
        {},
    ),
    "run": (
        {
            "id": _INT,
            "attempt": _INT,
            "event": _STR,
            "branch": _OPT_STR,
            "commit": _STR,
            "started": _TIME,
            "conclusion": _STR,
        },
        {},
    ),
    "job": (
        {
            "name": _STR,
            "conclusion": _OPT_STR,
            "started": _OPT_TIME,
            "completed": _OPT_TIME,
            "wall_s": _OPT_INT,
            "steps": ["step"],
            "log": _STR,
        },
        {
            "image": _STR,
            "image_version": _STR,
            "python": _STR,
            "lines": "lines",
            "pytest_wall_s": _NUM,
        },
    ),
    "step": ({"name": _STR, "conclusion": _OPT_STR, "wall_s": _OPT_INT}, {}),
    "lines": ({}, {"pytest": _STR, "mutation_gate": _STR, "test_shares": _STR}),
    "share": (
        {"index": _INT, "artifact": "artifact"},
        {
            "of": _INT,
            "by": _OPT_STR,
            "finished": "bool",
            "exit": _OPT_INT,
            "collected": _INT,
            "collected_sha256": _STR,
            "tests": _INT,
            "passed": _INT,
            "skipped": [_STR],
            "failed": [_STR],
            "not_run": [_STR],
            "wall_s_in_tests": _NUM,
            "cpu_s_in_tests": _NUM,
            "report_bytes": _INT,
            "report_sha256": _STR,
            "mutation_gate": "gate",
            "report": _STR,
        },
    ),
    "artifact": (
        {
            "name": _STR,
            "id": _INT,
            "digest": _OPT_STR,
            "bytes": _OPT_INT,
            "created": _OPT_STR,
            "expires": _OPT_STR,
        },
        {},
    ),
    "gate": ({"outcome": _OPT_STR, "wall_s": _OPT_NUM, "cpu_s": _OPT_NUM}, {}),
    "totals": (
        {
            "wall_s_first_job_start_to_last_job_end": _OPT_INT,
            "share_job_wall_s_min": _OPT_INT,
            "share_job_wall_s_max": _OPT_INT,
            "share_job_wall_s_sum": _OPT_INT,
            "pytest_wall_s_min": _OPT_NUM,
            "pytest_wall_s_max": _OPT_NUM,
        },
        {
            "shares": _INT,
            "collected": _INT,
            "tests": _INT,
            "passed": _INT,
            "skipped": _INT,
            "failed": _INT,
            "wall_s_in_tests_all_shares": _NUM,
            "cpu_s_in_tests_all_shares": _NUM,
            "wall_s_in_tests_min": _NUM,
            "wall_s_in_tests_max": _NUM,
        },
    ),
}
_TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 1 << 63


def _is_number(v: object) -> bool:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    return v == v and abs(v) < 1e15  # not a NaN and not an infinity, which JSON has no word for


def _is_string(v: object) -> bool:
    # One line of text: no character that ends a line or that a terminal acts on.
    return isinstance(v, str) and len(v) <= MAX_STRING and v.isprintable()


_LEAF: dict[str, Callable[[object], bool]] = {
    _INT: _is_int,
    _NUM: _is_number,
    _STR: _is_string,
    _TIME: lambda v: isinstance(v, str) and _TIMESTAMP.fullmatch(v) is not None,
    _OPT_TIME: lambda v: v is None or (isinstance(v, str) and _TIMESTAMP.fullmatch(v) is not None),
    "bool": lambda v: isinstance(v, bool),
    _OPT_STR: lambda v: v is None or _is_string(v),
    _OPT_INT: lambda v: v is None or _is_int(v),
    _OPT_NUM: lambda v: v is None or _is_number(v),
}


def _shape(value: object, want: object, at: str, why: list[str]) -> None:
    if isinstance(want, list):
        if not isinstance(value, list):
            why.append(f"`{at}` is not a list")
            return
        for i, v in enumerate(value):
            _shape(v, want[0], f"{at}[{i}]", why)
    elif want in _LEAF:
        if not _LEAF[want](value):
            shown = repr(value) if len(repr(value)) <= 40 else repr(value)[:37] + "..."
            why.append(f"`{at}` is {shown}, not {want}")
    else:
        if not isinstance(value, dict):
            why.append(f"`{at}` is not an object")
            return
        need, may = _SHAPES[want]
        for key in value:
            if key not in need and key not in may:
                why.append(f"`{at}` has the key {str(key)[:40]!r}, which the script never writes")
        for key in need:
            if key not in value:
                why.append(f"`{at}` has no `{key}`")
        for key, sub in (need | may).items():
            if key in value:
                _shape(value[key], sub, f"{at}.{key}" if at else key, why)


def shape_problems(seen: object) -> list[str]:
    """Why a record of a run is not of the shape scripts/ci_runs.py --fetch writes (D215).

    Keys, types and bounds only: every key is one the script writes, every string is one
    line of at most MAX_STRING characters, every number is finite. It does not say that
    a string is what the host gave; `live` asks the host.
    """
    why: list[str] = []
    _shape(seen, "record", "observed", why)
    if not why and isinstance(seen, dict) and list(seen) != list(_SHAPES["record"][0]):
        why.append("the keys of `observed` are not in the order the script writes them")
    return why


def record_problems(run_id: int, commit: str, rec: dict, data: bytes) -> list[str]:
    """Why one file is not an observation record of its folder's commit. Reads no history."""
    where = f"{FOLDER}/{commit[:12]}../{run_id}.json"
    if rec.get("schema") != SCHEMA:
        return [f"{where}: schema {rec.get('schema')!r}, not {SCHEMA!r}"]
    why = []
    if len(data) > MAX_BYTES:
        return [f"{where}: {len(data)} bytes, and a record is {MAX_BYTES} at most"]
    if tuple(rec) != KEYS:
        why.append(f"{where}: its keys are {list(rec)}, not {list(KEYS)}")
    if data != dump(rec):
        why.append(f"{where}: not the bytes the script writes for this record")
    if rec.get("what") != WHAT:
        why.append(f"{where}: `what` is not the script's sentence")
    if rec.get("release_commit") != commit:
        why.append(f"{where}: names release commit {str(rec.get('release_commit'))[:12]}")
    holder = rec.get("holder")
    if not isinstance(holder, str) or not _ID.fullmatch(holder):
        why.append(f"{where}: holder {holder!r} is not a commit's full id")
    elif holder == commit:
        why.append(f"{where}: the holder it names is the release commit, which holds no records")
    seen = rec.get("observed")
    if not isinstance(seen, dict):
        return [*why, f"{where}: no record of a run under `observed`"]
    shape = shape_problems(seen)
    if shape:
        # ci_runs' own check reads the keys it needs and raises on a record without them.
        return [*why, *(f"{where}: {w}" for w in shape)]
    why += [f"{where}: {w}" for w in ci.record_problems(run_id, seen)]
    if seen.get("repository") != ci.REPOSITORY:
        why.append(f"{where}: a run of {seen.get('repository')!r}, not of {ci.REPOSITORY}")
    if seen.get("workflow") != WORKFLOW:
        why.append(f"{where}: a run of {seen.get('workflow')!r}, not of {WORKFLOW}")
    at = (seen.get("run") or {}).get("commit")
    if at != holder:
        why.append(
            f"{where}: the run was of {str(at)[:12]} and the record names holder {str(holder)[:12]}"
        )
    return why


def chain_problems(commit: str, folder: dict[int, tuple[dict, bytes]]) -> list[str]:
    """Why the records of one folder are not one chain from sequence 1."""
    why, before = [], None
    for n, run in enumerate(in_order(folder), 1):
        rec = folder[run][0]
        where = f"{FOLDER}/{commit[:12]}../{run}.json"
        if rec.get("sequence") != n or isinstance(rec.get("sequence"), bool):
            why.append(
                f"{where}: sequence {rec.get('sequence')!r}, and it is record {n} of its folder"
            )
        want = None if before is None else {"run": before, "sha256": _sha256(folder[before][1])}
        if rec.get("previous") != want:
            why.append(
                f"{where}: `previous` is not "
                + (
                    "null, and it is the first"
                    if want is None
                    else f"run {before} and its file's hash"
                )
            )
        before = run
    return why


def tree_problems(repo: Path = ROOT, ref: str = "HEAD", only: str | None = None) -> list[str]:
    """Why the observations a commit's tree holds are not records, from the tree alone.

    `only` keeps the check to one release commit's folder; files outside any folder of a
    full id are named either way, since no content hash leaves them out and no record
    can be there.
    """
    try:
        found = entries(repo, ref)
    except rb.BundleError as e:
        return [f"{FOLDER}: {e}"]
    why, named = [], set()
    for mode, blob, path in found:
        m = _PATH.fullmatch(path)
        if m is None:
            why.append(
                f"{path}: not a file named <release commit's full id>/<run id>.json: the "
                "folder of observations holds records and nothing else"
            )
            continue
        commit, run = m.group(1), int(m.group(2))
        if only is not None and commit != only:
            continue
        named.add(commit)
        if mode != "100644":
            why.append(f"{path}: mode {mode}, not a plain file")
        data = _blob(repo, mode, blob)
        if data is None:
            continue
        try:
            rec = json.loads(data)
        except ValueError as e:
            why.append(f"{path}: {e}")
            continue
        if not isinstance(rec, dict):
            why.append(f"{path}: not a JSON object")
            continue
        why += record_problems(run, commit, rec, data)
    for commit in sorted(named):
        why += chain_problems(commit, read_folder(repo, ref, commit))
    return why


# What the history says -------------------------------------------------------------------


def _touches(repo: Path, ref: str, commit: str) -> list[tuple[str, str, str]]:
    """(commit, status, path) of every change to a folder in the history of a ref,
    newest first. A merge is compared with each of its parents."""
    out = rb._git(
        repo,
        "log",
        "--full-history",
        "-m",
        "--no-renames",
        "--name-status",
        "--format=commit %H %P",
        ref,
        "--",
        rm.observation_prefix(commit),
    ).decode("utf-8", "surrogateescape")
    rows, at, merge = [], "", False
    for line in out.splitlines():
        if line.startswith("commit "):
            parts = line.split()
            at, merge = parts[1], len(parts) > 3
        elif line.strip():
            status, _, path = line.partition("\t")
            rows.append((at, ("merge " if merge else "") + status, path))
    return rows


def _undone(touches: list[tuple[str, str, str]]) -> list[str]:
    """Every change to a folder that is not the adding of a file."""
    return [
        f"{path}: commit {at[:12]} did `{status}` to it: an observation is added once and "
        "never changed or removed"
        for at, status, path in touches
        if status.removeprefix("merge ") != "A"
    ]


def touched(repo: Path, ref: str = "HEAD") -> list[str]:
    """The release commits whose folder some commit in the history of a ref changed,
    whether or not the tree holds a file of it now."""
    out = rb._git(
        repo,
        "log",
        "--full-history",
        "-m",
        "--no-renames",
        "--name-only",
        "--format=",
        ref,
        "--",
        FOLDER,
    ).decode("utf-8", "surrogateescape")
    found = (_FOLDER.match(line) for line in out.splitlines())
    return sorted({m.group(1) for m in found if m})


def clone_problems(repo: Path = ROOT) -> list[str]:
    """Why the history git shows in this clone may not be the one its objects hold (D215).

    A replacement (`git replace`, refs/replace/) or a graft (info/grafts) makes git read
    one commit as another: `git log` then never reaches the commit that removed or
    changed a record, and every check of the history passes. Neither is sent by a push or
    made by a clone, so a new clone does not have them; here they are named, not read
    around, and the history is not called checked while one is there.
    """
    why = []
    try:
        # Asked of the refs and not of `git replace -l`: the names are the same, and this
        # answers when GIT_NO_REPLACE_OBJECTS is set too.
        base = os.environ.get("GIT_REPLACE_REF_BASE") or "refs/replace/"
        refs = rb._git(repo, "for-each-ref", "--format=%(refname)", base).decode().split()
        if refs:
            why.append(
                f"{FOLDER}: this clone holds {len(refs)} replacement(s) ({refs[0]}"
                + (", ..." if len(refs) > 1 else "")
                + "): git reads one commit as another here, so its history is not what "
                "the objects say and was not trusted. `git replace -d` removes one"
            )
        common = rb._git(repo, "rev-parse", "--git-common-dir").decode().strip()
        grafts = (repo / common) / "info" / "grafts"
        if grafts.is_file() and grafts.read_text(errors="replace").strip():
            why.append(
                f"{FOLDER}: this clone has a file of grafts ({grafts.name} under "
                "info/): git reads other parents than the commits name, so its history "
                "was not trusted"
            )
    except (rb.BundleError, OSError) as e:
        why.append(f"{FOLDER}: {e}")
    return why


def history_state(repo: Path, ref: str, commit: str) -> str:
    """Where a release commit is for a ref: `ancestor`, `not-ancestor`, `absent`, `shallow`."""
    if not rm._has_commit(repo, commit):
        shallow = rb._git(repo, "rev-parse", "--is-shallow-repository").decode().strip()
        return "shallow" if shallow == "true" else "absent"
    return "ancestor" if _is_ancestor(repo, commit, ref) else "not-ancestor"


def holder_state(repo: Path, holder: str, commit: str) -> str | None:
    """Why `holder` is not a holder of `commit`, or None if it is one."""
    if not rm._has_commit(repo, holder):
        return f"holder {holder[:12]} is not in this clone"
    try:
        releases = rh.release_commit(repo, holder)
    except rh.HolderError as e:
        return str(e)
    if releases == holder:
        return (
            f"{holder[:12]} is a commit of ordinary work or a merge, not a holder: it "
            "holds no records about itself"
        )
    if releases != commit:
        return (
            f"{holder[:12]} is a holder of {releases[:12]}, not of {commit[:12]}: a run at "
            "the holder of another release commit is not an observation of this one"
        )
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "blob", f"{holder}:{rm.MANIFEST_PATH}"],
        capture_output=True,
    )
    try:
        named = json.loads(r.stdout).get("commit") if r.returncode == 0 else None
    except (ValueError, AttributeError):
        named = None
    if named != commit:
        return (
            f"the manifest {holder[:12]} holds names {str(named)[:12]}, not {commit[:12]}: "
            "it has the release commit's files and not its records"
        )
    return None


def history_problems(repo: Path = ROOT, ref: str = "HEAD", only: str | None = None) -> list[str]:
    """What the history of a ref says against the observations its tree holds."""
    try:
        ref = rh.head_of(repo, ref)
        names = [only] if only is not None else sorted({*folders(repo, ref), *touched(repo, ref)})
        why = clone_problems(repo)
        if why:
            return why  # what follows would read a history that is not the stored one
        for commit in names:
            folder = read_folder(repo, ref, commit)
            if not folder:
                # Nothing of the folder is in the tree. If the history this clone has
                # says a file was there, it was taken out, and the tree alone would
                # never say so: the last record of a folder has no record after it.
                why += _undone(_touches(repo, ref, commit))
                continue
            where = f"{FOLDER}/{commit[:12]}../"
            state = history_state(repo, ref, commit)
            if state == "shallow":
                continue  # the clone is cut off above the commit: said by `status`
            if state != "ancestor":
                why.append(
                    f"{where}: release commit {commit[:12]} is "
                    + ("not in this clone" if state == "absent" else "not an ancestor of the ref")
                    + ": the observations are of another history"
                )
                continue
            touches = _touches(repo, ref, commit)
            why += _undone(touches)
            before: tuple[int, str] | None = None  # the record before, and its commit
            for run in in_order(folder):
                rec = folder[run][0]
                path, holder = f"{rm.observation_prefix(commit)}{run}.json", rec.get("holder")
                if not isinstance(holder, str) or not _ID.fullmatch(holder):
                    continue  # named by tree_problems
                bad = holder_state(repo, holder, commit)
                if bad is None and not _is_ancestor(repo, holder, ref):
                    bad = f"holder {holder[:12]} is not an ancestor of the ref"
                if bad:
                    why.append(f"{path}: {bad}")
                    continue
                added = [at for at, status, p in touches if p == path and status == "A"]
                if len(added) != 1:
                    why.append(f"{path}: added by {len(added)} commits of this history, not by one")
                elif added[0] == holder or not _is_ancestor(repo, holder, added[0]):
                    why.append(
                        f"{path}: added by {added[0][:12]}, which is not after the holder "
                        f"{holder[:12]} it observes"
                    )
                elif before is not None and (
                    added[0] == before[1] or not _is_ancestor(repo, before[1], added[0])
                ):
                    # The chain says what the folder held when a record was written. A
                    # record committed with the one before it, or ahead of it, was not
                    # written on top of it: the tree in between was no chain (D215).
                    why.append(
                        f"{path}: added by {added[0][:12]}, which is not after "
                        f"{before[1][:12]}, the commit that added run {before[0]}, the "
                        "record before it: each record is committed alone, on top of the "
                        "one it names"
                    )
                if len(added) == 1:
                    before = (run, added[0])
        return why
    except (rb.BundleError, rm.ManifestError, rh.HolderError, OSError) as e:
        return [f"{FOLDER}: {e}"]


def problems(repo: Path = ROOT, ref: str = "HEAD") -> list[str]:
    """Every check of the observations in a commit's tree: the files, then the history."""
    why = tree_problems(repo, ref)
    return why if why else history_problems(repo, ref)


# Making a record -------------------------------------------------------------------------


def target(repo: Path, seen: dict, carried: bool = False) -> tuple[str, list[str]]:
    """The release commit a run's record goes under, and why it cannot be recorded here."""
    head = rh.head_of(repo)
    releases, holders = rh.release_commit(repo), rh.holders_of(repo)
    at = str((seen.get("run") or {}).get("commit"))
    if not _ID.fullmatch(at):
        return releases, [f"the run names commit {at!r}, not a full id"]
    if not rm._has_commit(repo, at) or not _is_ancestor(repo, at, head):
        return releases, [
            f"the run was of {at[:12]}, which is not in HEAD's history: it is a run of "
            "another branch, or of a commit this clone has not fetched"
        ]
    of = rh.release_commit(repo, at)
    if of == at:
        return releases, [
            f"the run was of {at[:12]}, a commit of ordinary work or a merge and not a "
            "holder: its record is scripts/ci_runs.py's, under tests/fixtures/ci/runs/"
        ]
    if not carried:
        if not holders:
            return releases, [
                f"HEAD ({head[:12]}) is a release commit with no holder; the run was of a "
                f"holder of {of[:12]}, an earlier one: its record is ordinary work here, "
                "made with --carried"
            ]
        if of != releases:
            return releases, [
                f"the run was of {at[:12]}, a holder of {of[:12]}; HEAD releases "
                f"{releases[:12]}. A record of it under this release's folder would call a "
                "stale holder this one's, and under its own folder it is ordinary work and "
                "unmakes the holder: record it with --carried before the next holder"
            ]
        why = rh.holder_problems(repo, releases)
        return releases, [f"HEAD is not a holder that checks: {w}" for w in why]
    if of == releases and holders:
        return of, [
            f"the run was of a holder of {of[:12]}, which HEAD releases: it is recorded on "
            "top of the holder, without --carried"
        ]
    if holders:
        return of, [
            f"HEAD ({head[:12]}) is a holder of {releases[:12]}, and a record under the "
            f"folder of {of[:12]} is ordinary work that would unmake it: record it before "
            "the holder is made"
        ]
    return of, []


def new_record(repo: Path, seen: dict, commit: str, ref: str = "HEAD") -> tuple[str, dict]:
    """The path and the record of a run, next in the chain of a release commit's folder."""
    folder = read_folder(repo, ref, commit)
    order = in_order(folder)
    last = order[-1] if order else None
    run = int(seen["run"]["id"])
    return f"{rm.observation_prefix(commit)}{run}.json", {
        "schema": SCHEMA,
        "what": WHAT,
        "release_commit": commit,
        "holder": seen["run"]["commit"],
        "sequence": len(order) + 1,
        "previous": None if last is None else {"run": last, "sha256": _sha256(folder[last][1])},
        "observed": seen,
    }


def refusals(repo: Path, run_id: int, seen: dict, carried: bool) -> tuple[str, list[str]]:
    """The folder's commit and everything that stops `record` before it writes."""
    why = []
    if rh.branch_of(repo) is None:
        why.append("HEAD is detached: the commit that holds the record would be on no branch")
    for what in rh.in_progress(repo):
        why.append(f"{what} is in progress: finish or abort it first")
    changed = sorted(set(rh.other_changes(repo)) | set(rh.records_differ_from_head(repo)))
    if changed:
        why.append(
            f"the working copy is not HEAD: {', '.join(changed[:5])}"
            + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
        )
    if not isinstance(seen, dict) or seen.get("schema") != ci.SCHEMA:
        return "", [*why, f"not a record of schema {ci.SCHEMA}"]
    shape = shape_problems(seen)
    if shape:
        return "", [*why, *shape]
    why += ci.record_problems(run_id, seen)
    if seen.get("repository") != ci.REPOSITORY:
        why.append(f"a run of {seen.get('repository')!r}, not of {ci.REPOSITORY}")
    if seen.get("workflow") != WORKFLOW:
        why.append(f"a run of {seen.get('workflow')!r}, not of {WORKFLOW}")
    if why:
        return "", why
    commit, why = target(repo, seen, carried)
    if not why:
        why = problems(repo)  # nothing is added to a chain that does not check
    if not why and run_id in read_folder(repo, "HEAD", commit):
        attempt = read_folder(repo, "HEAD", commit)[run_id][0]["observed"]["run"].get("attempt")
        why.append(
            f"run {run_id} is already recorded for {commit[:12]} (attempt {attempt}): a "
            "record is never written twice"
        )
    return commit, why


def record(
    repo: Path,
    run_id: int,
    seen: dict,
    *,
    carried: bool = False,
    commit: bool = True,
    say: Callable[[str], None] = print,
) -> int:
    """Write the record of a run and commit it alone. 0 only if the commit stands."""
    of, why = refusals(repo, run_id, seen, carried)
    if why:
        say("post-holder-record: refused, nothing written:")
        for w in why:
            say(f"  - {w}")
        return 1
    before, released = rh.head_of(repo), rh.release_commit(repo)
    path, rec = new_record(repo, seen, of)
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_bytes(dump(rec))
    concl = seen["run"].get("conclusion")
    say(f"wrote {path}: run {run_id} at {rec['holder'][:12]}, {concl}, record {rec['sequence']}")
    if not commit:
        say("not committed (--no-commit): the checks of the tree read what is committed")
        return 0
    what = "carried from an earlier holder" if carried else "on top of the holder"
    message = (
        f"release: the hosted run {run_id} at {rec['holder'][:12]}, a holder of {of[:12]}, "
        f"recorded {what}, alone ({DECISION})"
    )
    rh._git(repo, "add", "--", path)
    rh._git(repo, "commit", "-q", "-m", message, "--only", "--", path)
    made = rh.head_of(repo)
    why = problems(repo)
    if not carried:
        if rh.release_commit(repo) != released:
            why.append(f"HEAD no longer releases {released[:12]}")
        why += rh.holder_problems(repo, released)
    if why:
        if rh.head_of(repo) == made:
            rh._git(repo, "reset", "-q", "--soft", before)
            rh._git(repo, "reset", "-q", "--", path)
        say(f"the commit was taken back; {path} is left on disk, uncommitted:")
        for w in dict.fromkeys(why):
            say(f"  - {w}")
        return 1
    say(
        f"committed {made}: "
        + ("ordinary work" if carried else f"HEAD is a holder of {of[:12]} still")
    )
    return 0


# Reading what is there -------------------------------------------------------------------


def status(repo: Path = ROOT, say: Callable[[str], None] = print) -> int:
    """The observations in HEAD's tree, in order, and every problem. Writes nothing."""
    try:
        head, releases = rh.head_of(repo), rh.release_commit(repo)
        names = folders(repo)
    except (rb.BundleError, rh.HolderError) as e:
        say(f"post-holder-record: {e}")
        return 1
    say(f"HEAD: {head}")
    say(
        f"release commit: {releases}" + ("" if rh.holders_of(repo) else " (HEAD itself: no holder)")
    )
    count = 0
    for commit in names:
        folder = read_folder(repo, "HEAD", commit)
        kind = (
            "left out of this release's content hash"
            if commit == releases
            else "content of this tree"
        )
        say(f"{FOLDER}/{commit}/: {len(folder)} record(s), {kind}")
        if history_state(repo, head, commit) == "shallow":
            say("  this clone is cut off above that commit: the history was not checked")
        for run in in_order(folder):
            rec = folder[run][0]
            seen = rec.get("observed") or {}
            r, t = seen.get("run") or {}, seen.get("totals") or {}
            count += 1
            say(
                f"  {rec.get('sequence')}. run {run} at {str(rec.get('holder'))[:12]}: "
                f"{r.get('conclusion')}, attempt {r.get('attempt')}, started {r.get('started')}; "
                f"{t.get('passed')} passed, {t.get('skipped')} skipped, {t.get('failed')} failed, "
                f"{t.get('collected')} collected; read {seen.get('read_at')}"
            )
    if not count:
        say("no observation is recorded in this tree")
    seen_here = {
        rec.get("holder") for c in names for rec, _ in read_folder(repo, "HEAD", c).values()
    }
    if head not in seen_here:
        say(
            f"no run at HEAD ({head[:12]}) is recorded, and none can be in it: its record "
            "is a later commit"
        )
    why = problems(repo)
    for w in why:
        say(f"  - {w}")
    say(f"POST-HOLDER RECORDS: {'FAIL' if why else 'PASS'} ({count} records, {len(why)} found)")
    return 1 if why else 0


def live_scan(repo: Path, token: str, fetch=ci.fetch) -> dict:
    """Read every observation's run again and write down exactly how the host was read.

    A run is `match` only when every read answered and the record made now is the same object
    as the stored one, key for key. A rate limit, refusal, network failure or incomplete read is
    `unread`, never a mismatch: the comparison is unknown, not adverse evidence.
    """
    import urllib.error

    started = hr.now()
    rows = []
    for commit in folders(repo):
        for run, (rec, data) in read_folder(repo, "HEAD", commit).items():
            seen = rec["observed"]
            reads: list[dict] = []
            error = None
            try:
                now = fetch(
                    run,
                    token,
                    seen["repository"],
                    read_at=seen["read_at"],
                    provenance=reads,
                )
            except urllib.error.HTTPError as err:
                now, error = None, f"HTTP {err.code}"
            except (urllib.error.URLError, OSError) as err:
                now, error = None, f"{type(err).__name__}: {hr.clean_error(err)}"
            except (SystemExit, ValueError, KeyError, TypeError) as err:
                now, error = None, f"{type(err).__name__}: {hr.clean_error(err)}"
            bad = [r for r in reads if hr.failed(r)]
            limited = any(hr.rate_limited(r) for r in bad)
            if error or bad:
                first = hr.summary(reads).get("first_failure") or {}
                outcome = "unread"
                detail = error or first.get("error") or "the host did not answer"
                if limited:
                    rl = next((r.get("rate_limit") or {} for r in bad if hr.rate_limited(r)), {})
                    rem = rl.get("x-ratelimit-remaining")
                    reset = rl.get("x-ratelimit-reset")
                    retry = rl.get("retry-after")
                    detail += (
                        " (rate-limited"
                        + (f", remaining {rem}" if rem else "")
                        + (f", reset {reset}" if reset else "")
                        + (f", retry-after {retry}" if retry else "")
                        + ")"
                    )
                mismatched = []
            elif now != seen:
                outcome, detail = "mismatch", "the host now gives another record"
                mismatched = [k for k in seen if seen.get(k) != now.get(k)]
            else:
                outcome, detail, mismatched = "match", "the host gives the stored record", []
            rows.append(
                {
                    "run": run,
                    "release_commit": commit,
                    "holder": rec["holder"],
                    "record_sha256": _sha256(data),
                    "read_at_of_record": seen["read_at"],
                    "outcome": outcome,
                    "detail": detail,
                    "rate_limited": limited,
                    "mismatched_keys": mismatched,
                    "reads": reads,
                }
            )
    all_reads = [r for row in rows for r in row["reads"]]
    unread = sum(row["outcome"] == "unread" for row in rows)
    mismatches = sum(row["outcome"] == "mismatch" for row in rows)
    verdict = "unknown" if unread else "mismatch" if mismatches else "match"
    return {
        "schema": LIVE_SCHEMA,
        "about": "Written by scripts/post_holder_record.py live --record: each observation "
        "in the tree read from GitHub again. The rows under `reads` are the host-read "
        "provenance (URL, status, body hash, rate-limit headers); credentials and signed "
        "queries are not written. A run unread for a refusal or rate limit is unknown, "
        "not a mismatch.",
        "started_utc": started,
        "finished_utc": hr.now(),
        "head": rh.head_of(repo),
        "token_present": bool(token),
        "token_written": False,
        "observations": len(rows),
        "compared": sum(row["outcome"] != "unread" for row in rows),
        "mismatches": mismatches,
        "unread": unread,
        "verdict": verdict,
        "host_read_summary": hr.summary(all_reads),
        "runs": rows,
    }


def live_lines(scan: dict) -> list[str]:
    out = []
    for row in scan["runs"]:
        if row["outcome"] == "mismatch":
            out.append(
                f"run {row['run']}: the host now gives another {', '.join(row['mismatched_keys'])}"
            )
        elif row["outcome"] == "unread":
            out.append(f"run {row['run']}: {row['detail']}; not compared")
    return out


def live(repo: Path, token: str, fetch=ci.fetch) -> list[str]:
    """The mismatch/refusal lines of `live_scan`, kept for the command's first callers."""
    return live_lines(live_scan(repo, token, fetch))


def live_record_problems(path: Path, repo: Path = ROOT) -> list[str]:
    """What is wrong with a record `live --record` wrote. No network."""
    try:
        data, d = path.read_bytes(), json.loads(path.read_text())
    except (OSError, ValueError) as e:
        return [f"{path.name}: {e}"]
    if d.get("schema") != LIVE_SCHEMA:
        return [f"schema is {d.get('schema')!r}, not {LIVE_SCHEMA!r}"]
    why = []
    if data != rm.manifest_bytes(d):
        why.append("the file is not in the form artifacts are written in")
    if d.get("token_written") is not False:
        why.append("`token_written` is not false")
    runs = d.get("runs")
    if not isinstance(runs, list):
        return [*why, "`runs` is not a list"]
    if any(not isinstance(row, dict) for row in runs):
        return [*why, "a run row is not an object"]
    need = {
        "run",
        "release_commit",
        "holder",
        "record_sha256",
        "read_at_of_record",
        "outcome",
        "detail",
        "rate_limited",
        "mismatched_keys",
        "reads",
    }
    rows = []
    for row in runs:
        missing = sorted(need - set(row))
        if missing:
            why.append(f"run {row.get('run')}: no {', '.join(missing)}")
            continue
        if row["outcome"] not in ("match", "mismatch", "unread"):
            why.append(f"run {row.get('run')}: outcome is not match, mismatch or unread")
        if not isinstance(row["reads"], list) or not isinstance(row["mismatched_keys"], list):
            why.append(f"run {row.get('run')}: reads or mismatched_keys is not a list")
            continue
        rows += row["reads"]
        limited = any(hr.failed(r) and hr.rate_limited(r) for r in row["reads"])
        if row["rate_limited"] != limited:
            why.append(f"run {row.get('run')}: rate_limited is not what its reads give")
        if row["outcome"] == "match" and row["mismatched_keys"]:
            why.append(f"run {row.get('run')}: a match names keys that differ")
    why += hr.reads_problems(rows)
    if d.get("host_read_summary") != hr.summary(rows):
        why.append("`host_read_summary` is not what the rows give")
    unread = sum(row.get("outcome") == "unread" for row in runs)
    mismatches = sum(row.get("outcome") == "mismatch" for row in runs)
    compared = sum(row.get("outcome") != "unread" for row in runs)
    if (d.get("observations"), d.get("compared"), d.get("mismatches"), d.get("unread")) != (
        len(runs),
        compared,
        mismatches,
        unread,
    ):
        why.append("the counts are not what the runs give")
    want = "unknown" if unread else "mismatch" if mismatches else "match"
    if d.get("verdict") != want:
        why.append("the verdict is not what the outcomes give")
    ref = d.get("head")
    if isinstance(ref, str) and rm._has_commit(repo, ref):
        for row in runs:
            if not isinstance(row, dict):
                why.append("a run row is not an object")
                continue
            folder = read_folder(repo, ref, str(row.get("release_commit")))
            run = row.get("run")
            if run in folder and row.get("record_sha256") != _sha256(folder[run][1]):
                why.append(f"run {run}: the record hash is not the observed file's at `head`")
    return why


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="the observations in HEAD's tree and what is wrong")
    sub.add_parser("check", help="exit 1 unless every observation in HEAD's tree checks")
    rec = sub.add_parser("record", help="record a run at a holder and commit the record alone")
    rec.add_argument("run", type=int, help="the run's id on GitHub")
    rec.add_argument("--from", dest="source", type=Path, help="a record scripts/ci_runs.py wrote")
    rec.add_argument("--carried", action="store_true", help="a holder of an earlier release commit")
    rec.add_argument("--no-commit", action="store_true", help="write the record, commit nothing")
    live_p = sub.add_parser("live", help="compare every observation with the host (GITHUB_TOKEN)")
    live_p.add_argument("--record", type=Path, help="write the scan and its host-read provenance")
    live_p.add_argument(
        "--check", type=Path, metavar="FILE", help="verify a written scan; no network"
    )
    a = p.parse_args(argv)
    try:
        if a.command == "status":
            return status()
        if a.command == "check":
            why = problems()
            for w in why:
                print(f"post-holder-record: {w}", file=sys.stderr)
            n = sum(len(read_folder(ROOT, "HEAD", c)) for c in folders(ROOT))
            print(
                f"POST-HOLDER RECORDS: {'FAIL' if why else 'PASS'} ({n} records, {len(why)} found)"
            )
            return 1 if why else 0
        if a.command == "live":
            if a.check:
                why = live_record_problems(a.check)
                if why:
                    print("\n".join(why))
                else:
                    print(f"{a.check.name}: the live evidence agrees with itself")
                return 1 if why else 0
            scan = live_scan(ROOT, os.environ.get("GITHUB_TOKEN", ""))
            for line in live_lines(scan):
                print(f"post-holder-record: {line}", file=sys.stderr)
            if a.record:
                a.record.parent.mkdir(parents=True, exist_ok=True)
                a.record.write_bytes(rm.manifest_bytes(scan))
                print(f"wrote {a.record}")
            host = scan["host_read_summary"]
            print(
                f"post-holder-record: {scan['verdict']} ({scan['compared']} compared, "
                f"{scan['mismatches']} mismatches, {scan['unread']} unread; host reads "
                f"{host['requests']}, failed {host['failed']}, rate-limited {host['rate_limited']})"
            )
            if scan["verdict"] == "match":
                print("post-holder-record: every observation is what the host gives now")
            return {"match": 0, "mismatch": 1, "unknown": 2}[scan["verdict"]]
        if a.source is not None:
            seen = json.loads(a.source.read_text())
        else:
            seen = ci.fetch(a.run, os.environ.get("GITHUB_TOKEN", ""))
        return record(ROOT, a.run, seen, carried=a.carried, commit=not a.no_commit)
    except (ObservationError, rh.HolderError, rb.BundleError, rm.ManifestError, OSError) as e:
        print(f"post-holder-record: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
