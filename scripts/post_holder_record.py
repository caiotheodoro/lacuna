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
  GITHUB_TOKEN=... uv run python scripts/post_holder_record.py live   # against the host now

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
  the first names the run before it and the SHA-256 of that record's file.
release_manifest.tip_problems runs this whenever the tip holds a file of the folder left
out, so the folder cannot carry anything the content hash would have refused.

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
  as well as from the tree, so a tree with no observation is checked too.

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
host keeps the run (14 days for the shares' reports). That the run was green: a red run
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
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

SCHEMA = "lacuna-post-holder-observation/1"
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


def read_folder(repo: Path, ref: str, commit: str) -> dict[int, tuple[dict, bytes]]:
    """run id -> (record, bytes) of the well-named files of one release commit's folder.
    A file that does not parse to an object is left out; `tree_problems` names it."""
    out = {}
    for _, blob, path in entries(repo, ref):
        m = _PATH.fullmatch(path)
        if m and m.group(1) == commit:
            data = rb._git(repo, "cat-file", "blob", blob)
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


def record_problems(run_id: int, commit: str, rec: dict, data: bytes) -> list[str]:
    """Why one file is not an observation record of its folder's commit. Reads no history."""
    where = f"{FOLDER}/{commit[:12]}../{run_id}.json"
    if rec.get("schema") != SCHEMA:
        return [f"{where}: schema {rec.get('schema')!r}, not {SCHEMA!r}"]
    why = []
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
        data = rb._git(repo, "cat-file", "blob", blob)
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
        why = []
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
    bad = ci.record_problems(run_id, seen) if seen.get("schema") == ci.SCHEMA else None
    if bad is None:
        return "", [*why, f"not a record of schema {ci.SCHEMA}"]
    why += bad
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


def live(repo: Path, token: str, fetch=ci.fetch) -> list[str]:
    """Each observation against the host now. A run the host no longer serves is named."""
    import urllib.error

    out = []
    for commit in folders(repo):
        for run, (rec, _) in read_folder(repo, "HEAD", commit).items():
            seen = rec["observed"]
            try:
                now = fetch(run, token, seen["repository"], read_at=seen["read_at"])
            except urllib.error.HTTPError as err:
                out.append(f"run {run}: the host answered HTTP {err.code}; not compared")
                continue
            if now != seen:
                keys = [k for k in seen if seen.get(k) != now.get(k)]
                out.append(f"run {run}: the host now gives another {', '.join(keys)}")
    return out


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
    sub.add_parser("live", help="compare every observation with the host (GITHUB_TOKEN)")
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
            found = live(ROOT, os.environ.get("GITHUB_TOKEN", ""))
            for line in found:
                print(f"post-holder-record: {line}", file=sys.stderr)
            if not found:
                print("post-holder-record: every observation is what the host gives now")
            return 1 if found else 0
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
