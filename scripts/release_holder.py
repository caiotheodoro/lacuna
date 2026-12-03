#!/usr/bin/env python3
"""Make the holder of a release commit: the two records about it, checked and committed alone.

  uv run python scripts/release_holder.py status                 # what HEAD is; exit 1 unless
                                                                 # it is a holder that checks
  uv run python scripts/release_holder.py release-commit [REF]   # the commit REF releases:
                                                                 # REF without its holders
  uv run --group dataset python scripts/release_holder.py make   # the manifest, the rehearsal,
                                                                 # the checks, one commit
  uv run --group dataset python scripts/release_holder.py make --keep-dry-run
                                                                 # after a run that stopped
                                                                 # past the dry run
  uv run --group dataset python scripts/release_holder.py make --no-commit
  uv run --group dataset python scripts/release_holder.py preflight [--network]
                                                                 # what would stop `make`,
                                                                 # found before the hour
  uv run --group dataset python scripts/release_holder.py make --resume
                                                                 # after a run that stopped
                                                                 # anywhere: keep what it
                                                                 # finished
  uv run python scripts/release_holder.py verify                 # at the holder: its checks,
                                                                 # its tests, the steps after

Uploads nothing, pushes nothing and makes no tag, and has no code that could. It runs
scripts/release_manifest.py and scripts/release_rehearsal.py, which read public state and
upload nothing either, and makes one local commit.

The rule it works to is D148's (docs/RELEASE.md, "Which commit the manifest names"). A
commit cannot hold its own manifest, so the records about a release commit C are added by
the next commit, the holder, which is C plus artifacts/release/manifest.json and
artifacts/release/rehearsal.json and no other change. `make validate` passes at a holder
and fails at every commit of ordinary work until the records are made again. Made by hand
that is three commands, a wait of most of an hour between two of them, and a commit that
must stage two paths and nothing else. Each wave of this repository's work did it by
hand, and each of these went wrong at least once: a holder made before the last change
(c60db37, D168), records committed with another file, a branch merged with its holder so
that two sets of records met in a conflict. This script is those steps with the checks
between them.

Which commit is released. A commit that differs from its one parent in the two records
alone (the same `content_sha256`) releases nothing of its own: it is a holder, or a commit
that made the records again. `release_commit` walks back from a ref over such commits and
stops at the first that is not one: a commit that changes another file, a merge, a root.
So `make` at a holder names the commit the holder names and never the holder, and a
second `make` adds a second commit of records about the same commit, which the rule allows.
A merge is never walked over, even one whose result has its first parent's files: it has
two histories and is a commit of its own.

Observations (D201). A commit on top of a holder that adds only files under
artifacts/release/observations/<the release commit's id>/ is walked over as a commit of
records is: it releases nothing, the tip under it stays a holder, and `status` and
`verify` pass there when scripts/post_holder_record.py passes its files. A commit that
touches the folder of any other release commit is ordinary work and is not walked over.
`make` never writes such a file; `scripts/post_holder_record.py record` does, alone.

`release-commit REF` prints that commit for any ref. It is what an integration merges
from a branch that ends in a holder: the branch without its records, so that the records
of two branches never meet (they would conflict in every line that carries a hash, and
neither side would be the merge's). The records of the merge are made after it.

What `make` refuses before it builds anything (`preflight_problems`):
- a HEAD that is not on a branch, since the commit would belong to none;
- a merge, rebase, cherry-pick, revert or bisect in progress;
- a working copy with any change or untracked file other than the two records. Ignored
  files are let be. The records themselves may differ from HEAD's: they are what a run
  that stopped left, and they are written again;
- a shallow clone that does not reach the release commit: it is rebuilt from its tree;
- a credential for the Hub in the environment. The manifest would record that one was
  present and tests/test_release_manifest.py refuses that manifest: the records are made
  where nothing could have been uploaded;
- a tag of this clone at a commit that has the release commit's files and is not it;
- another run of this script in the same clone (a lock in the git directory, which names
  the process; a lock whose process is gone is taken over and said).

What it does then, in order:
1. writes the manifest of the release commit (two builds of the bundle and of the dataset
   in clean worktrees of the commit, and the Hub's public listing);
2. writes the rehearsal against that manifest (the publisher's dry run in a clean
   worktree, the Hub's bytes, GitHub's refs and releases). `--keep-dry-run` keeps the dry
   run of a rehearsal already on disk when that rehearsal is of the same commit, for a
   run that stopped at a lookup; the dry run's verdict is worked out again against the
   new manifest either way;
3. checks what was written (`record_problems`): both name the release commit, the
   manifest's `content_sha256` is HEAD's, the rehearsal is read against these bytes of the
   manifest, every lookup answered, the dry run would upload, nothing says uploaded. A
   record that fails is left on disk, not committed, and the reasons are printed;
4. checks that HEAD, the branch and the rest of the working copy are as they were when it
   started. A commit made meanwhile, by a person or another job, means the records are of
   a commit that is no longer the tip: nothing is committed;
5. commits the two paths and nothing else, by path, so a file staged meanwhile stays out;
6. checks the commit (`holder_problems`): its parent is the HEAD it started from, it
   changes the two records and nothing else, every check of the tip passes, the rehearsal
   agrees with the manifest; then runs tests/test_release_manifest.py,
   tests/test_release_rehearsal.py and tests/test_release_movement.py (D190: the tars of
   the bundle packed again, the records held against the last holder's), the tests
   `make validate` holds the records to. If
   any of this fails and HEAD is still the commit it made, the commit is taken back
   (`git reset --soft`), the records stay on disk and the branch is where it was.

It does not run `make validate`, `make release-manifest-check` or anything that sends.
Those are the next steps, and `status` prints them.

Before, during and after the hour (D191). The run is most of an hour of every processor,
and before D191 a run that was killed, or that found at its last step that it could not
commit, left nothing but the files it happened to have written.

`preflight` builds nothing and writes nothing. It asks what `make` refuses, and what
`make` would find out only by failing: the builders' packages cannot be imported by this
interpreter, git has no one to commit as, the disk does not hold one worktree of the
commit, and with `--network` a public source the rehearsal reads does not answer now. It
then says what the last run left. Exit 0 means nothing in the way was found, not that
the hour will end in a holder: no build, test or full lookup is run by it.

`make` writes a note of its progress into the git directory (`PROGRESS_NAME`, beside the
lock; never in the working copy, never committed): the release commit, the stage that is
running, and for each stage that ended the hash of what it wrote. From the command line
the rehearsal is written in two halves, the dry run first with no lookup and the public
state after it, so the dry run is on disk before the network is asked anything.

`make --resume` reads that note. A stage is kept only if the note is of the same release
commit and the file the stage wrote is on disk with the hash the note has; the manifest
kept must pass every check a new one must, and the dry run kept must be one that would
upload. The public state is never kept. What is kept and what is not is printed before
anything is built. Everything after the stages is as without `--resume`: the same checks
of the records, the same commit, the same tests, the same taking back. With no note, or
one of another commit, `--resume` is `make`.

`verify` is for the holder once it exists, from this run or another: `holder_problems`,
a working copy that is the commit, and the two records' tests, with no build and no
network; then the steps that follow in order with the holder's ids in them
(`make release-holder-sweep` and `make validate` at the holder before it is sent, D246;
send it; `make release-manifest-check`, `make release-drift`, the hosted run and its
record). It runs none of those and has no code that could send.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_bundle as rb  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402

RECORD_PATHS = rm.RECORD_PATHS
MANIFEST_PATH, REHEARSAL_PATH = RECORD_PATHS
LOCK_NAME = "lacuna-release-holder.lock"
# What a run of `make` has finished, kept in the git directory beside the lock: never in
# the working copy, never committed, never in an archive.
PROGRESS_NAME = "lacuna-release-holder.progress.json"
PROGRESS_SCHEMA = "lacuna-release-holder-progress/1"
STAGES = ("manifest", "dry_run", "public_state", "checked", "committed", "tested")
# The dependency group of pyproject.toml the builders import from, and the packages of
# it whose module is not named as the package is.
DATASET_GROUP = "dataset"
MODULE_OF = {"pyyaml": "yaml"}
# The decision that holds the rule, and the one that holds this script.
DECISIONS = "D148, D174"
RECORD_TESTS = (
    "tests/test_release_manifest.py",
    "tests/test_release_rehearsal.py",
    # What moved since the last holder, and that the records are not stale ones (D190).
    "tests/test_release_movement.py",
)
# What git leaves in its directory while an operation that moves HEAD is unfinished.
IN_PROGRESS = {
    "MERGE_HEAD": "a merge",
    "CHERRY_PICK_HEAD": "a cherry-pick",
    "REVERT_HEAD": "a revert",
    "BISECT_LOG": "a bisect",
    "rebase-merge": "a rebase",
    "rebase-apply": "a rebase or an am",
}


class HolderError(Exception):
    pass


def _git(repo: Path, *args: str) -> str:
    return rb._git(repo, *args).decode().strip()


def _try_git(repo: Path, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def head_of(repo: Path, ref: str = "HEAD") -> str:
    return _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")


def branch_of(repo: Path) -> str | None:
    """The branch HEAD is on, or None when HEAD is detached."""
    return _try_git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")


def parents(repo: Path, commit: str) -> list[str]:
    """The parents the commit itself names. A shallow clone hides them from `git log`
    at its edge, where a holder would then read as a root; the commit's own lines do not."""
    header = _git(repo, "cat-file", "commit", commit).split("\n\n", 1)[0]
    return [ln.split()[1] for ln in header.splitlines() if ln.startswith("parent ")]


# Which commit is released --------------------------------------------------------------


def records_only(repo: Path, commit: str) -> bool:
    """True if the commit has one parent and differs from it in the two records at most."""
    ps = parents(repo, commit)
    return len(ps) == 1 and rm.content_digest(repo, commit) == rm.content_digest(repo, ps[0])


_OBSERVATION = re.compile(re.escape(rm.OBSERVATIONS_DIR) + r"/([0-9a-f]{40})/.+")


def _step(repo: Path, commit: str) -> tuple[str, set[str]] | None:
    """The one parent of a commit that differs from it in the two records and in folders
    of observations at most, with the release commits those folders are named for; None
    for any other commit."""
    ps = parents(repo, commit)
    if len(ps) != 1:
        return None
    names = rb._git(repo, "diff", "--name-only", "--no-renames", "-z", ps[0], commit, "--")
    of: set[str] = set()
    for raw in names.split(b"\0"):
        path = raw.decode("utf-8", "surrogateescape")
        if not path or path in RECORD_PATHS:
            continue
        m = _OBSERVATION.fullmatch(path)
        if m is None:
            return None
        of.add(m.group(1))
    return ps[0], of


def release_commit(repo: Path, ref: str = "HEAD") -> str:
    """The commit `ref` releases: `ref`, walked back over commits that add records only.

    A commit that adds observations is walked over when they are of the commit found
    under it and of no other (D201): going back up from the first commit that changes
    another file, a commit that touches the folder of another release commit is ordinary
    work, and is the commit released from there on.
    """
    commit, walked = head_of(repo, ref), []
    while True:
        try:
            step = _step(repo, commit)
        except rb.BundleError as e:
            # A shallow clone names a parent it does not hold.
            raise HolderError(
                f"the history of {commit[:12]} is cut off in this clone, so the commit it "
                f"releases cannot be told: {e}"
            ) from e
        if step is None:
            break
        walked.append((commit, step[1]))
        commit = step[0]
    for above, of in reversed(walked):
        if of - {commit}:
            commit = above
    return commit


def holders_of(repo: Path, ref: str = "HEAD") -> list[str]:
    """The commits between `ref` and the commit it releases, newest first: its holders."""
    out, commit, stop = [], head_of(repo, ref), release_commit(repo, ref)
    while commit != stop:
        out.append(commit)
        commit = parents(repo, commit)[0]
    return out


# What is on disk and at HEAD -----------------------------------------------------------


def paths_of(repo: Path) -> tuple[Path, Path]:
    return repo / MANIFEST_PATH, repo / REHEARSAL_PATH


def other_changes(repo: Path) -> list[str]:
    """Every changed, staged or untracked path of the working copy but the two records."""
    out = rb._git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all").decode()
    paths, fields = [], iter(out.split("\0"))
    for entry in fields:
        if not entry:
            continue
        code, path = entry[:2], entry[3:]
        if code[0] in "RC":
            next(fields, None)  # the path it was renamed or copied from
        if path not in RECORD_PATHS:
            paths.append(path)
    return sorted(paths)


def records_differ_from_head(repo: Path) -> list[str]:
    """The records whose bytes on disk are not the ones HEAD holds."""
    out = []
    for rel in RECORD_PATHS:
        r = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "blob", f"HEAD:{rel}"], capture_output=True
        )
        held = r.stdout if r.returncode == 0 else None
        p = repo / rel
        on_disk = p.read_bytes() if p.is_file() else None
        if held != on_disk:
            out.append(rel)
    return out


def in_progress(repo: Path) -> list[str]:
    git_dir = Path(_git(repo, "rev-parse", "--absolute-git-dir"))
    return sorted({what for name, what in IN_PROGRESS.items() if (git_dir / name).exists()})


def preflight_problems(repo: Path, env: dict[str, str] | None = None) -> list[str]:
    """Why the records cannot be made and committed here. Builds nothing, writes nothing."""
    why = []
    try:
        head_of(repo)
    except rb.BundleError as e:
        return [f"{repo} has no HEAD: {e}"]
    if branch_of(repo) is None:
        why.append(
            "HEAD is detached: the commit that holds the records would be on no branch. "
            "Check out the branch to release."
        )
    for what in in_progress(repo):
        why.append(f"{what} is in progress: finish or abort it first")
    changed = other_changes(repo)
    if changed:
        more = f" and {len(changed) - 5} more" if len(changed) > 5 else ""
        why.append(
            f"the working copy has {len(changed)} change(s) or untracked file(s) besides the "
            f"records: {', '.join(changed[:5])}{more}. The records are made for a commit; "
            "commit or remove these first."
        )
    try:
        commit = release_commit(repo)
    except HolderError as e:
        return [*why, str(e)]
    if rm.credentials_present(env):
        why.append(
            "a credential for the Hub is configured here (a token variable or the token "
            "file). The manifest records that, and the records are made where nothing "
            "could have been uploaded: run without it."
        )
    want = rm.content_digest(repo, commit)
    refs = _git(repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/tags")
    for line in refs.splitlines():
        name, _, obj = line.rpartition(" ")
        at = _try_git(repo, "rev-parse", "--verify", "--quiet", f"{obj}^{{commit}}")
        if at and at != commit and rm.content_digest(repo, at, observed=commit) == want:
            why.append(
                f"tag {name} is at {at[:12]}, which has the files of the release commit "
                f"{commit[:12]} and is not it: a release is tagged at the release commit"
            )
    # Before the build and not after it (D215): a holder made over a history in which an
    # observation was changed or removed, or over a clone that reads another history, is
    # refused by its own checks, hours later.
    import post_holder_record as ph

    why += [f"the observations do not check: {w}" for w in ph.problems(repo)]
    return why


def manifest_record_problems(repo: Path, commit: str) -> list[str]:
    """Why the manifest on disk is not one to commit in the holder of `commit`."""
    manifest_path = paths_of(repo)[0]
    try:
        m = json.loads(manifest_path.read_text())
    except (OSError, ValueError) as e:
        return [f"{MANIFEST_PATH}: {e}"]
    why = []
    if m.get("schema") != rm.SCHEMA:
        return [f"{MANIFEST_PATH}: schema is {m.get('schema')!r}, not {rm.SCHEMA!r}"]
    if m.get("commit") != commit:
        why.append(
            f"{MANIFEST_PATH} names {str(m.get('commit'))[:12]} and the commit to release "
            f"is {commit[:12]}"
        )
    if manifest_path.read_bytes() != rm.manifest_bytes(m):
        why.append(f"{MANIFEST_PATH} is not in the form artifacts are written in")
    why += rm.tip_problems(manifest_path, repo)
    if m.get("uploaded") is not False:
        why.append(f"{MANIFEST_PATH}: `uploaded` is not false")
    if m.get("hub_credentials_present") is not False:
        why.append(f"{MANIFEST_PATH}: a credential for the Hub was present when it was made")
    if m.get("builds_compared") != 2:
        why.append(f"{MANIFEST_PATH}: two builds were not compared")
    hub = m.get("hub")
    if not isinstance(hub, dict):
        why.append(f"{MANIFEST_PATH}: no comparison with the published dataset")
    elif "error" in hub:
        why.append(f"{MANIFEST_PATH}: the Hub's listing did not answer: {hub['error']}")
    return why


def record_problems(repo: Path, commit: str) -> list[str]:
    """Why the records on disk are not ones to commit as the holder of `commit`."""
    manifest_path, rehearsal_path = paths_of(repo)
    why = manifest_record_problems(repo, commit)
    if why:
        return why  # the rehearsal is read against a manifest that has been refused
    try:
        r = json.loads(rehearsal_path.read_text())
    except (OSError, ValueError) as e:
        return [f"{REHEARSAL_PATH}: {e}"]
    why += [f"{REHEARSAL_PATH}: {w}" for w in rr.problems(rehearsal_path, manifest_path)]
    if why:
        return why
    d = r.get("dry_run")
    if not isinstance(d, dict):
        why.append(f"{REHEARSAL_PATH}: no dry run of the publisher")
    elif d.get("would_upload") is not True:
        why.append(
            f"{REHEARSAL_PATH}: the dry run would not upload: "
            + "; ".join(d.get("why_not") or ["no reason recorded"])
        )
    for part in ("hub", "github"):
        block = r.get(part)
        if not isinstance(block, dict):
            why.append(f"{REHEARSAL_PATH}: no `{part}`: the public state was not read")
            continue
        for key in ("error", "releases_error"):
            if key in block:
                why.append(f"{REHEARSAL_PATH}: `{part}` did not answer: {block[key]}")
    return why


def holder_problems(repo: Path, commit: str, before: str | None = None) -> list[str]:
    """Why HEAD is not a holder of `commit` that passes what `make validate` holds it to.

    `before` is the commit HEAD was when the records were made: HEAD's one parent.
    """
    try:
        head = head_of(repo)
        ps = parents(repo, head)
        named = release_commit(repo, head)
    except (rb.BundleError, HolderError) as e:
        return [str(e)]
    if head == commit or named != commit:
        return [
            f"HEAD ({head[:12]}) is not a holder of {commit[:12]}: it releases {named[:12]}"
            + (" itself and holds no records about it" if head == named else "")
        ]
    why = []
    if before is not None and ps != [before]:
        why.append(f"HEAD's parent is not {before[:12]}, the commit the records were made at")
    changed = _git(repo, "diff", "--name-only", ps[0], head, "--").splitlines()
    # A commit of observations of this release commit's holders is on top of a holder
    # and leaves it one (D201); rm.all_tip_problems below holds its files.
    seen = rm.observation_prefix(commit)
    if not changed or {c for c in changed if not c.startswith(seen)} - set(RECORD_PATHS):
        why.append(f"HEAD changes {changed or 'nothing'}, not the records alone")
    manifest_path, rehearsal_path = paths_of(repo)
    why += rm.all_tip_problems(manifest_path, repo)
    for rel in records_differ_from_head(repo):
        why.append(f"{rel} on disk is not the file HEAD holds")
    why += record_problems(repo, commit)
    return list(dict.fromkeys(why))


# The lock ------------------------------------------------------------------------------


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Lock:
    """One run of `make` in a clone at a time: a file in the git directory, made exclusively."""

    def __init__(self, repo: Path):
        self.path = Path(_git(repo, "rev-parse", "--absolute-git-dir")) / LOCK_NAME
        self.took_over: str | None = None

    def __enter__(self) -> Lock:
        text = json.dumps(
            {"pid": os.getpid(), "started_utc": time.strftime("%FT%TZ", time.gmtime())}
        )
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError:
                try:
                    held = json.loads(self.path.read_text())
                    pid = int(held["pid"])
                except (OSError, ValueError, KeyError, TypeError):
                    raise HolderError(
                        f"{self.path} exists and cannot be read: if no other run is at work "
                        "in this clone, remove it"
                    ) from None
                if _alive(pid):
                    raise HolderError(
                        f"another run of this script is at work in this clone (process {pid}, "
                        f"since {held.get('started_utc')}): two would write the same records"
                    ) from None
                self.took_over = f"process {pid}, since {held.get('started_utc')}"
                self.path.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w") as f:
                f.write(text + "\n")
            return self
        raise HolderError(f"{self.path} could not be taken")

    def __exit__(self, *exc) -> None:
        self.path.unlink(missing_ok=True)


# What a run leaves behind it -----------------------------------------------------------


def progress_path(repo: Path) -> Path:
    return Path(_git(repo, "rev-parse", "--absolute-git-dir")) / PROGRESS_NAME


def read_progress(repo: Path) -> dict | None:
    """The note the last run of `make` in this clone left, or None if there is none to read."""
    try:
        rec = json.loads(progress_path(repo).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(rec, dict) or rec.get("schema") != PROGRESS_SCHEMA:
        return None
    return rec if isinstance(rec.get("stages"), dict) else None


def manifest_digest(repo: Path) -> str | None:
    """The hash of the manifest on disk."""
    try:
        return rr._sha256(paths_of(repo)[0].read_bytes())
    except OSError:
        return None


def dry_run_digest(repo: Path) -> str | None:
    """The hash of the dry run in the rehearsal on disk, as that script recorded it."""
    try:
        d = json.loads(paths_of(repo)[1].read_text())["dry_run"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return rr._sha256(json.dumps(d, sort_keys=True).encode())


class Progress:
    """The note of one run: which stage is running and what each finished stage wrote.

    Written whole after every change, to a file beside it and moved into place, so a run
    that is killed leaves the note of the last stage that ended and the name of the one
    that did not.
    """

    def __init__(self, repo: Path, commit: str, head: str, branch: str | None):
        self.path = progress_path(repo)
        self.rec: dict = {
            "schema": PROGRESS_SCHEMA,
            "about": "Left by scripts/release_holder.py make. Not a record of the release: "
            "the two files under artifacts/release are. Removing it loses nothing but "
            "what --resume would have kept.",
            "release_commit": commit,
            "head": head,
            "branch": branch,
            "pid": os.getpid(),
            "started_utc": _utc(),
            "stages": {},
        }

    def _write(self) -> None:
        tmp = self.path.with_name(self.path.name + f".{os.getpid()}")
        tmp.write_text(json.dumps(self.rec, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, self.path)

    def keep(self, stage: str, entry: dict) -> None:
        """A stage an earlier run finished and this one does not run again."""
        self.rec["stages"][stage] = {**entry, "kept": True}
        self._write()

    def start(self, stage: str) -> None:
        self.rec["running"] = {"stage": stage, "since_utc": _utc()}
        self.rec.pop("stopped", None)
        self._write()

    def done(self, stage: str, **facts: object) -> None:
        self.rec["stages"][stage] = {"done_utc": _utc(), **facts}
        self.rec.pop("running", None)
        self._write()

    def stop(self, stage: str, why: str) -> None:
        self.rec["stopped"] = {"stage": stage, "utc": _utc(), "why": why}
        self.rec.pop("running", None)
        self._write()

    def end(self, holder: str) -> None:
        self.rec["ended"] = {"holder": holder, "utc": _utc()}
        self.rec.pop("running", None)
        self._write()


def _utc() -> str:
    return time.strftime("%FT%TZ", time.gmtime())


def resume_plan(repo: Path, commit: str) -> dict:
    """What `make --resume` keeps of the last run's work for `commit`, and why not the rest.

    `manifest` and `dry_run` say whether that stage is kept; `stages` holds the note's
    entries for the kept ones; `notes` are sentences for the person. Builds nothing and
    writes nothing. A stage is kept only if the file it wrote is on disk with the hash
    the note has: a file edited or written since is not the one that run made.

    The manifest kept is one this script built for this commit; the Hub's listing in it
    is of the time it was read, which the file says. The dry run kept is checked against
    the manifest again, as --keep-dry-run's is. The public state is never kept: it is
    read anew by every run.
    """
    plan: dict = {"manifest": False, "dry_run": False, "stages": {}, "notes": []}
    note = read_progress(repo)
    if note is None:
        plan["notes"].append("no run of `make` left a note in this clone: nothing to keep")
        return plan
    if note.get("release_commit") != commit:
        plan["notes"].append(
            f"the last run's note is of {str(note.get('release_commit'))[:12]}, not of "
            f"{commit[:12]}: nothing of it is kept"
        )
        return plan
    stages = note["stages"]
    if "ended" in note:
        plan["notes"].append(
            f"the last run ended with the holder {str(note['ended'].get('holder'))[:12]}"
        )
    elif "running" in note:
        r = note["running"]
        plan["notes"].append(
            f"the last run did not end: it was in the stage `{r.get('stage')}` "
            f"(since {r.get('since_utc')})"
        )
    elif "stopped" in note:
        st = note["stopped"]
        plan["notes"].append(f"the last run stopped at `{st.get('stage')}`: {st.get('why')}")
    m = stages.get("manifest")
    if not isinstance(m, dict):
        plan["notes"].append("manifest: not finished by that run; it is built")
    elif manifest_digest(repo) != m.get("sha256"):
        plan["notes"].append(
            f"manifest: {MANIFEST_PATH} on disk is not the file that run wrote; it is built"
        )
    elif why := manifest_record_problems(repo, commit):
        plan["notes"].append(f"manifest: the one on disk is refused ({why[0]}); it is built")
    else:
        plan["manifest"], plan["stages"]["manifest"] = True, m
        plan["notes"].append(f"manifest: kept, built {m.get('done_utc')} (sha256 {m['sha256']})")
    d = stages.get("dry_run")
    if not isinstance(d, dict):
        plan["notes"].append("dry run: not finished by that run; it is run")
    elif dry_run_digest(repo) != d.get("sha256"):
        plan["notes"].append(
            f"dry run: the one in {REHEARSAL_PATH} on disk is not the one that run wrote; it is run"
        )
    elif d.get("would_upload") is not True:
        plan["notes"].append("dry run: that run's would not upload; it is run again")
    else:
        try:
            of = json.loads(paths_of(repo)[1].read_text()).get("commit")
        except (OSError, ValueError):
            of = None
        if of != commit:
            plan["notes"].append(f"dry run: {REHEARSAL_PATH} is not of {commit[:12]}; it is run")
        else:
            plan["dry_run"], plan["stages"]["dry_run"] = True, d
            plan["notes"].append(f"dry run: kept, finished {d.get('done_utc')}")
    plan["notes"].append("public state (the Hub, GitHub): read anew")
    return plan


# The steps -----------------------------------------------------------------------------


def write_manifest(repo: Path, commit: str) -> int:
    """scripts/release_manifest.py for the commit, with the Hub's listing."""
    if repo.resolve() != ROOT.resolve():
        raise HolderError("the manifest is built by the script of the repository it is in")
    return rm.main(["--ref", commit, "--hub"])


def write_rehearsal(repo: Path, keep_dry_run: bool) -> int:
    """scripts/release_rehearsal.py against the manifest on disk."""
    if repo.resolve() != ROOT.resolve():
        raise HolderError("the rehearsal is run by the script of the repository it is in")
    return rr.main(["--no-dry-run"] if keep_dry_run else [])


def write_dry_run(repo: Path) -> int:
    """The first half of the rehearsal: the publisher's dry run, written before any lookup.

    `--no-remote` keeps whatever public state a rehearsal of the same commit on disk has
    and reads none; `write_rehearsal(repo, True)` then reads it anew and keeps this dry
    run. So the hour of the dry run is on disk before the network is asked anything.
    """
    if repo.resolve() != ROOT.resolve():
        raise HolderError("the rehearsal is run by the script of the repository it is in")
    return rr.main(["--no-remote"])


def run_record_tests(repo: Path) -> list[str]:
    """The tests `make validate` holds the committed records to, run at the new commit."""
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *RECORD_TESTS],
        cwd=repo,
        env={**os.environ, "PYTHONPATH": str(repo / "src"), "LACUNA_RELEASE_CHECK": ""},
        capture_output=True,
        text=True,
    )
    if r.returncode == 0:
        return []
    tail = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()][-12:]
    return [f"{' '.join(RECORD_TESTS)} exited {r.returncode}:", *tail]


def commit_message(commit: str) -> str:
    return f"release: the manifest and the rehearsal of {commit[:7]}, alone ({DECISIONS})"


def commit_records(repo: Path, commit: str) -> str:
    """One commit of the two paths and of nothing else, whatever else is staged."""
    _git(repo, "add", "--", *RECORD_PATHS)
    _git(repo, "commit", "-q", "-m", commit_message(commit), "--only", "--", *RECORD_PATHS)
    return head_of(repo)


def take_back(repo: Path, made: str, before: str) -> bool:
    """Undo the commit this run made, if HEAD is still it. The records stay on disk."""
    if head_of(repo) != made or parents(repo, made) != [before]:
        return False
    _git(repo, "reset", "--soft", before)
    _git(repo, "reset", "-q", "--", *RECORD_PATHS)
    return True


def make(
    repo: Path = ROOT,
    *,
    commit: bool = True,
    keep_dry_run: bool = False,
    again: bool = False,
    resume: bool = False,
    manifest: Callable[[Path, str], int] = write_manifest,
    rehearsal: Callable[[Path, bool], int] = write_rehearsal,
    dry_run: Callable[[Path], int] | None = None,
    tests: Callable[[Path], list[str]] = run_record_tests,
    say: Callable[[str], None] = print,
) -> int:
    """The whole of `make`. 0 only if HEAD ends a checked holder, or with --no-commit the
    records on disk pass.

    `dry_run`, when given, is run before `rehearsal` and writes the rehearsal with the dry
    run and no new lookup; `rehearsal` is then asked to keep it. Without it `rehearsal`
    does both, as before D191. `resume` keeps what `resume_plan` says of the last run.
    """
    why = preflight_problems(repo)
    if why:
        say("release-holder: nothing was built or written:")
        for w in why:
            say(f"  - {w}")
        return 1
    with Lock(repo) as lock:
        if lock.took_over:
            say(f"took over the lock of a run that is gone ({lock.took_over})")
        before, branch = head_of(repo), branch_of(repo)
        named = release_commit(repo)
        say(f"release commit: {named}")
        if named != before:
            say(f"HEAD ({before[:12]}) adds records only; the records are made for {named[:12]}")
            if not again and not holder_problems(repo, named):
                say(
                    "HEAD is already a holder of it and every check passes: nothing to do. "
                    "`--again` makes the records again (the public state is read anew)."
                )
                say("`verify` runs the records' tests at it and prints the steps that follow")
                return 0
        if keep_dry_run:
            try:
                old = json.loads(paths_of(repo)[1].read_text())
            except (OSError, ValueError):
                old = {}
            if old.get("commit") != named or "dry_run" not in old:
                say(
                    f"release-holder: --keep-dry-run needs a rehearsal of {named[:12]} with a "
                    f"dry run in {REHEARSAL_PATH}; there is none. Nothing was built or written."
                )
                return 1
        plan = resume_plan(repo, named) if resume else {"manifest": False, "dry_run": False}
        if resume:
            say("--resume:")
            for n in plan["notes"]:
                say(f"  - {n}")
        note = Progress(repo, named, before, branch)
        if plan["manifest"]:
            note.keep("manifest", plan["stages"]["manifest"])
        else:
            note.start("manifest")
            if manifest(repo, named) != 0:
                note.stop("manifest", "the manifest was not written")
                say("release-holder: the manifest was not written; nothing is committed")
                return 1
            note.done("manifest", sha256=manifest_digest(repo))
        keep = keep_dry_run or plan["dry_run"]
        if plan["dry_run"]:
            note.keep("dry_run", plan["stages"]["dry_run"])
        elif not keep and dry_run is not None:
            note.start("dry_run")
            if dry_run(repo) != 0:
                note.stop("dry_run", "the dry run was not written")
                say(
                    "release-holder: the dry run was not written; nothing is committed. "
                    f"{MANIFEST_PATH} on disk is the new one, and --resume keeps it."
                )
                return 1
            note.done("dry_run", **_dry_run_facts(repo))
            keep = True
        note.start("public_state" if keep else "dry_run")
        if rehearsal(repo, keep) != 0:
            note.stop("public_state" if keep else "dry_run", "the rehearsal was not written")
            say(
                "release-holder: the rehearsal was not written; nothing is committed. "
                f"{MANIFEST_PATH} on disk is the new one."
            )
            return 1
        if "dry_run" not in note.rec["stages"]:
            note.done("dry_run", **_dry_run_facts(repo))
        note.done("public_state", rehearsal_sha256=_file_digest(paths_of(repo)[1]))
        why = record_problems(repo, named)
        now, now_branch, changed = head_of(repo), branch_of(repo), other_changes(repo)
        if now != before or now_branch != branch:
            why.append(
                f"HEAD was {before[:12]} on {branch} when this started and is {now[:12]} on "
                f"{now_branch}: the records are of a commit that is no longer the tip"
            )
        if changed:
            why.append(f"the working copy changed meanwhile: {', '.join(changed[:5])}")
        if why:
            note.stop("checked", why[0])
            say("release-holder: the records are on disk and are not committed:")
            for w in why:
                say(f"  - {w}")
            say(f"to put back HEAD's: git checkout HEAD -- {' '.join(RECORD_PATHS)}")
            say("`make --resume` keeps what of them can be kept and reads the rest again")
            return 1
        note.done("checked")
        if not commit:
            say(f"the records of {named[:12]} are on disk and pass; --no-commit: not committed")
            return 0
        if not records_differ_from_head(repo):
            say("the records made are byte for byte the ones HEAD holds: nothing to commit")
            return 0 if not holder_problems(repo, named) else 1
        note.start("committed")
        made = commit_records(repo, named)
        note.done("committed", commit=made)
        note.start("tested")
        why = holder_problems(repo, named, before) or tests(repo)
        if why:
            back = take_back(repo, made, before)
            note.stop("tested", why[0])
            say(f"release-holder: the commit {made[:12]} does not pass:")
            for w in why:
                say(f"  - {w}")
            say(
                f"it was taken back: HEAD is {before[:12]} again and the records are on disk"
                if back
                else "HEAD has moved since, so it was not taken back"
            )
            return 1
        note.done("tested")
        note.end(made)
        say(f"holder: {made} ({commit_message(named)})")
        say(f"release commit (tag it, archives are named for it): {named}")
        say("nothing was uploaded, pushed or tagged")
        say("next: make validate; make release-manifest-check (both at the holder)")
        say("`make release-holder-verify` checks the holder and prints every step after it")
        return 0


def _file_digest(path: Path) -> str | None:
    try:
        return rr._sha256(path.read_bytes())
    except OSError:
        return None


def _dry_run_facts(repo: Path) -> dict:
    """What the note keeps of the dry run on disk: its hash and whether it would upload."""
    try:
        d = json.loads(paths_of(repo)[1].read_text())["dry_run"]
    except (OSError, ValueError, KeyError, TypeError):
        return {"sha256": None, "would_upload": None}
    return {"sha256": dry_run_digest(repo), "would_upload": d.get("would_upload")}


# Before the hour, and after it ---------------------------------------------------------


def dataset_modules(pyproject: Path | None = None) -> dict[str, str]:
    """Module -> package, for each package pyproject.toml lists in the dataset group."""
    text = (pyproject or ROOT / "pyproject.toml").read_text()
    group = tomllib.loads(text).get("dependency-groups", {}).get(DATASET_GROUP, [])
    out = {}
    for spec in group:
        package = re.split(r"[\s<>=!~;\[]", spec, maxsplit=1)[0].lower()
        out[MODULE_OF.get(package, package.replace("-", "_"))] = package
    return out


def missing_modules(modules: dict[str, str] | None = None) -> list[str]:
    """The packages of the dataset group this interpreter cannot import."""
    out = []
    for name, package in (dataset_modules() if modules is None else modules).items():
        try:
            found = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            out.append(package)
    return out


def checkout_bytes(repo: Path, commit: str) -> int:
    """The bytes of the files of one clean worktree of the commit."""
    total = 0
    for line in _git(repo, "ls-tree", "-r", "-l", commit).splitlines():
        size = line.split("\t", 1)[0].split()[-1]
        total += int(size) if size.isdigit() else 0
    return total


def stale_worktrees(repo: Path) -> list[str]:
    """Worktrees git still lists whose folder is gone: what a killed build leaves."""
    out, path = [], None
    for line in (_try_git(repo, "worktree", "list", "--porcelain") or "").splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree ") :]
        elif line.startswith("prunable") and path:
            out.append(path)
    return out


def lock_holder(repo: Path) -> str | None:
    """The living process that holds the lock, or None."""
    path = Path(_git(repo, "rev-parse", "--absolute-git-dir")) / LOCK_NAME
    try:
        held = json.loads(path.read_text())
        pid = int(held["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return f"process {pid}, since {held.get('started_utc')}" if _alive(pid) else None


def probe_public(env: dict[str, str] | None = None) -> dict[str, str | None]:
    """Ask each public source the rehearsal reads one question; the error, or None.

    GitHub's API is asked as the rehearsal asks it: with the token of GH_TOKEN or
    GITHUB_TOKEN when one is set, since without one the host allows few questions an
    hour from one address, and the rehearsal records which it was.
    """
    env = dict(os.environ) if env is None else env
    token = next((env[v] for v in rr.GITHUB_TOKEN_VARS if env.get(v)), None)
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    how = "with a token" if token else "with no token"

    def ask(f: Callable[[], object]) -> str | None:
        try:
            f()
        except Exception as e:  # any failure of a lookup is the answer here
            return f"{type(e).__name__}: {e}"
        return None

    api = f"{rr.GITHUB_API}/repos/{rr.GITHUB_REPO}"
    return {
        "the Hub's listing": ask(lambda: rm.hub_listing(rm.REPO, rm.HUB_REVISION)),
        "GitHub's refs": ask(lambda: rr._ls_remote(rr.GITHUB_URL)),
        f"GitHub's API, asked {how}": ask(lambda: rr._get_json(api, headers)),
    }


def preflight(
    repo: Path = ROOT,
    *,
    network: bool = False,
    probe: Callable[[], dict[str, str | None]] = probe_public,
    modules: dict[str, str] | None = None,
    free_bytes: Callable[[str], int] = lambda where: shutil.disk_usage(where).free,
    say: Callable[[str], None] = print,
) -> int:
    """Everything that can be known before the hour is spent. 0 if `make` could start.

    Builds nothing and writes nothing. It asks what `make` asks before it builds
    (`preflight_problems`, the lock) and what `make` finds out only by failing: that the
    builders' packages can be imported, that a commit can be made as someone, that the
    disk holds one worktree of the commit, and with `network` that each public source
    the rehearsal reads answers now. Then it says what the last run left and what
    `make --resume` would keep of it.
    """
    try:
        head, named = head_of(repo), release_commit(repo)
    except (rb.BundleError, HolderError) as e:
        say(f"release-holder: {e}")
        return 1
    say(f"HEAD: {head}" + (f" on {b}" if (b := branch_of(repo)) else " (detached)"))
    say(f"release commit: {named}")
    if named != head and not holder_problems(repo, named):
        say("HEAD is already a holder of it and every check passes: `make` would build nothing")
        say("next: make release-holder-verify")
        return 0
    stops = preflight_problems(repo)
    if held := lock_holder(repo):
        stops.append(f"another run of this script is at work in this clone ({held})")
    if missing := missing_modules(modules):
        stops.append(
            f"this interpreter cannot import {', '.join(missing)}: the builders need the "
            "dataset group (`uv run --group dataset ...`, as the Makefile's target does)"
        )
    if _try_git(repo, "var", "GIT_COMMITTER_IDENT") is None:
        stops.append("git has no name and email to commit as here: the last step would fail")
    where = tempfile.gettempdir()
    need, free = checkout_bytes(repo, named), free_bytes(where)
    if free < need:
        stops.append(
            f"{where} has {free} bytes free and one clean worktree of {named[:12]} alone "
            f"is {need} bytes of files: the builds are made there"
        )
    say(f"free where the builds are made ({where}): {free} bytes; one worktree: {need} bytes")
    if network:
        for what, error in probe().items():
            if error:
                stops.append(
                    f"{what} did not answer: {error}"
                    + (
                        f". The rehearsal reads it with {' or '.join(rr.GITHUB_TOKEN_VARS)} "
                        "when one is set, and records that it did."
                        if what.endswith("no token")
                        else ""
                    )
                )
            else:
                say(f"{what}: answered")
    else:
        say("the network was not asked (`--network` asks each public source one question)")
    try:
        one, five, _ = os.getloadavg()
        say(
            f"load average now: {one:.2f} (1 min), {five:.2f} (5 min), on "
            f"{os.cpu_count()} processors: the dry run's tests run in shares on all of them"
        )
    except OSError:
        pass
    for path in stale_worktrees(repo):
        say(f"a worktree git lists is gone ({path}): `git worktree prune` forgets it")
    say("what `make --resume` would keep:")
    for n in resume_plan(repo, named)["notes"]:
        say(f"  - {n}")
    if stops:
        say("`make` would not get to a holder here:")
        for w in stops:
            say(f"  - {w}")
        return 1
    say("nothing in the way was found. This is not a promise the hour ends in a holder:")
    say("the builds, the dataset tests and the lookups are not run by a preflight.")
    say("next: make release-holder   (or `make release-holder-resume` after a run that stopped)")
    return 0


def upstream_state(repo: Path, head: str) -> str:
    """Where the branch's upstream is, as this clone last read it. Asks no network."""
    up = _try_git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if not up:
        return "the branch has no upstream in this clone: whether the holder was sent is not known"
    at = _try_git(repo, "rev-parse", "--verify", "--quiet", f"{up}^{{commit}}")
    if at == head:
        return f"{up} was at the holder when this clone last read it"
    return (
        f"{up} was at {str(at)[:12]} when this clone last read it, not at the holder: "
        "the holder is not sent, or the branch has moved"
    )


def after_steps(head: str, named: str, branch: str | None) -> list[str]:
    """The steps that follow a holder, in order, with its ids in them. Runs none."""
    b = branch or "<branch>"
    return [
        "The steps after the holder, in order. This script runs none of them.",
        f"  holder {head}",
        f"  release commit {named}",
        "1. Before it is sent (D246). What the holder left stale (minutes), then the exit",
        "   condition, both here, at the holder, in a clone with the history and the tags.",
        "   A holder that fails either is not sent: a holder may change the two records",
        "   alone, so the repair is a commit of work and the holder is made again.",
        "     make release-holder-sweep",
        "     make validate",
        "2. Send the holder, and nothing after it. Any later commit of ordinary work is a",
        "   release commit with no holder, and the records are made again.",
        f"     git push origin {b}",
        f"     git ls-remote origin refs/heads/{b}    # expect {head}",
        "3. The commit the manifest names builds the manifest's hashes (no network):",
        "     make release-manifest-check",
        "4. What is public has not moved since the rehearsal read it (network, no key):",
        "     make release-drift",
        f"5. The hosted workflow's run at {head[:12]} ends; then it is recorded, green or",
        "   not, since a document may cite a run only from its record (D178). On top of",
        "   the holder, as one commit that adds the record alone and leaves the tip a",
        "   holder of the same release commit (D201):",
        '     make post-holder-record RUN="<id of the run>"',
        "     make post-holder-check",
        "   or as ordinary work, on a later branch or before the next holder:",
        '     make ci-runs RUNS="<id of the run>"',
        "     make ci-runs-check",
        "   A record under tests/fixtures/ci/ on top of a holder unmakes it.",
        "6. Not to be done at a holder: amending it, rebasing it, squashing it into its",
        "   parent, or merging a branch that carries its own records.",
        "Publishing is not among these steps: `make release-runbook TAG=...` writes those.",
    ]


def verify(
    repo: Path = ROOT,
    *,
    tests: Callable[[Path], list[str]] = run_record_tests,
    say: Callable[[str], None] = print,
) -> int:
    """After the holder is made: check it as `make` did, and print what follows.

    No build and no network. 0 only if HEAD is a holder whose records check, the working
    copy is that commit, and the two records' tests pass at it. It is what a second
    person, or the same run after it was killed in its last step, can ask of a holder
    they did not watch being made.
    """
    try:
        head, named = head_of(repo), release_commit(repo)
    except (rb.BundleError, HolderError) as e:
        say(f"release-holder: {e}")
        return 1
    branch = branch_of(repo)
    say(f"HEAD: {head}" + (f" on {branch}" if branch else " (detached)"))
    say(f"release commit: {named}")
    hs = holders_of(repo)
    if not hs:
        say("HEAD is a release commit with no holder: there is nothing to verify yet")
        say("next: make release-holder-preflight; make release-holder")
        return 1
    why = holder_problems(repo, named)
    changed = other_changes(repo)
    if changed:
        why.append(f"the working copy is not the holder: {', '.join(changed[:5])}")
    if not why:
        why = tests(repo)
    if why:
        say("HEAD is not a holder that checks:")
        for w in why:
            say(f"  - {w}")
        return 1
    say(f"HEAD is a holder of it: {len(hs)} commit(s) of records, every check of them passes")
    say(f"{' and '.join(RECORD_TESTS)} pass at it")
    note = read_progress(repo)
    if note and (note.get("ended") or {}).get("holder") == head:
        say(f"this clone's own run made it (ended {note['ended'].get('utc')})")
    elif note and (note["stages"].get("committed") or {}).get("commit") == head:
        say(
            "this clone's run made the commit and did not end after it: the checks it "
            "would have run are the ones above"
        )
    else:
        say("no note of this clone says it made this holder: it was made elsewhere or by hand")
    say(upstream_state(repo, head))
    for line in after_steps(head, named, branch):
        say(line)
    return 0


def status(repo: Path = ROOT, say: Callable[[str], None] = print) -> int:
    """What HEAD is under the rule, and what is wrong. Builds nothing, writes nothing."""
    try:
        head, named = head_of(repo), release_commit(repo)
    except (rb.BundleError, HolderError) as e:
        say(f"release-holder: {e}")
        return 1
    say(f"HEAD: {head}" + (f" on {b}" if (b := branch_of(repo)) else " (detached)"))
    say(f"release commit: {named}")
    hs = holders_of(repo)
    if not hs:
        say("HEAD is a release commit with no holder: its tree holds an earlier commit's records")
        say("`make release-holder` makes the records and commits them alone")
        for w in preflight_problems(repo):
            say(f"  - would be refused: {w}")
        return 1
    say(f"commits of records after it: {len(hs)} ({', '.join(h[:12] for h in hs)})")
    why = holder_problems(repo, named)
    if why:
        say("HEAD is not a holder that checks:")
        for w in why:
            say(f"  - {w}")
        return 1
    say("HEAD is a holder of it and every check of the records passes")
    say("next: make validate; make release-manifest-check (both at the holder)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="what HEAD is under the rule; exit 1 unless a holder that checks")
    rc = sub.add_parser("release-commit", help="print the commit a ref releases")
    rc.add_argument("ref", nargs="?", default="HEAD")
    mk = sub.add_parser("make", help="write the records, check them, commit them alone")
    mk.add_argument("--no-commit", action="store_true", help="leave the checked records on disk")
    mk.add_argument(
        "--keep-dry-run",
        action="store_true",
        help="keep the dry run of the rehearsal on disk, if it is of the same commit",
    )
    mk.add_argument(
        "--again", action="store_true", help="make the records again at a holder that passes"
    )
    mk.add_argument(
        "--resume",
        action="store_true",
        help="keep the manifest and the dry run the last run finished, if they are its files",
    )
    pf = sub.add_parser("preflight", help="what would stop `make`, found before the hour")
    pf.add_argument("--network", action="store_true", help="ask each public source one question")
    sub.add_parser("verify", help="check the holder at HEAD and print the steps after it")
    a = p.parse_args(argv)
    try:
        if a.command == "status":
            return status()
        if a.command == "preflight":
            return preflight(network=a.network)
        if a.command == "verify":
            return verify()
        if a.command == "release-commit":
            print(release_commit(ROOT, a.ref))
            return 0
        return make(
            commit=not a.no_commit,
            keep_dry_run=a.keep_dry_run,
            again=a.again,
            resume=a.resume,
            dry_run=write_dry_run,
        )
    except (HolderError, rb.BundleError, rm.ManifestError, OSError) as e:
        print(f"release-holder: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
