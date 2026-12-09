#!/usr/bin/env python3
"""Before a holder is sent: which committed files a holder leaves stale, and which tests say so.

  uv run python scripts/release_holder_prevalidate.py predict        # before the hour, at the
                                                                     # commit of work
  uv run python scripts/release_holder_prevalidate.py sweep          # at the holder, before
                                                                     # it is sent
  uv run python scripts/release_holder_prevalidate.py sweep --ref REF --against OLD
  uv run python scripts/release_holder_prevalidate.py tests          # the tests either runs
  uv run python scripts/release_holder_prevalidate.py --check FILE   # a record on file, its
                                                                     # part read from git

Sends nothing, pushes nothing, makes no tag and no branch, and has no code that could.
It writes nothing in the working copy but the file `--out` names.

What it is for (D246). A holder is the release commit plus artifacts/release/manifest.json
and artifacts/release/rehearsal.json and no other change (D148). So a third committed
file that holds a value copied out of those two is right until the next holder and wrong
at it, and the holder cannot repair it: writing the third file again would be a change
that is not the two records. `make validate` passes at the commit of work, the hour of
`make release-holder` is spent, and validate fails at the holder on a file nobody
touched. That happened at the wave-11 tip: scripts/availability_owner_execution.py copied
the rehearsal's read time of GitHub into a record and a page (D227), and the holder's
own tests (tests/test_release_manifest.py, tests/test_release_rehearsal.py,
tests/test_release_movement.py) do not read either.

Two questions, one before the hour and one after it.

`predict`, at a commit of work. It makes, in a worktree inside the git directory, the
least holder there can be after this one: the two records of HEAD with every time the
run itself writes (a key ending `_utc`) moved by one day, and the hash of the manifest
the rehearsal quotes worked out again; one commit of the two files on no branch. Then it
runs the tests that can read the records (below) at HEAD and at that commit. A test that
passes at HEAD and fails at the commit is a test that fails at every holder, whatever
the hour builds. It says nothing of a value that moves only when the commit of work
moves (the commit's id, the hashes of the archives): those are meant to move, and a file
that copies one is made again by the order of D202.

The made-up holder is a holder, or nothing is judged (D251). At a commit of work the
records on file are about an earlier commit. A commit that added them unchanged but for
the times would not be a holder by this repository's own rule: the walk of
scripts/release_holder.py would name the commit of work and the manifest the earlier
one, and a test that holds the two to each other fails there and at no real holder. That
is the one flip the first run at this repository gave (at fae7dfb). So the made-up
records are also made to be about the commit the holder would release, with what git
alone says of it (`named_records`): its id, its tree, the hash of its content, its
time, the names of its archives. Nothing is built: the hashes and sizes of the archives
and of the dataset stay the earlier commit's, and the report says so. Before any test
is run the made-up holder is put to the checks `make release-holder-status` makes of a
real one, none of which builds (`made_up_problems`); if it fails one, or the history is
cut off so that the commit a holder would release cannot be told, the command stops
with exit 2 and predicts nothing. Exit 2 is not a pass. A test that reads a built hash
against something other than the records could still fail at the made-up holder alone;
the report gives what is needed to tell (`made_up_holder`), and no such test is known.

`sweep`, at a holder. The values the records held before the holder (at the release
commit) that neither record holds now are superseded. Every other committed file that
still holds one is named a carrier. Most carriers are history and are right to be: a
record of a hosted run at an earlier holder, a decision entry. A carrier is stale only
if a test holds it to the records of HEAD, so the same tests are run at the holder, and
the sweep fails if any fails. A failing test is listed with the carriers its file reads.

Which tests. A holder changes two files, so a test whose verdict a holder can change is
one that reads them: its file, or a script its file names, or a script that one names,
holds the path of a record. `record_tests` works that out from the text of scripts/ and
tests/ (a name matched as a word: it can only name too many). The three files
`make release-holder` runs itself at the commit it makes, and takes the commit back
over, are left to it unless `--holder-tests` is given: one of them packs the archives
again and is most of the time of the rest together, and at a made-up holder they judge
records that were never built.

It is not `make validate` and does not stand for it: a test that reads git's HEAD and
not the records is not in it. The runbook (docs/RELEASE.md, "Before the holder is sent")
runs the sweep first because it is minutes, then `make validate` at the holder, and
only then sends.

What a record of a run holds (`--out`, `--check`). The part read from git alone: the
commits, where each superseded value was, the hash of it (never the value: a record that
quoted a read time would be a carrier at the next holder), the carriers. `--check` makes
that part again and compares. The outcomes of the tests are what one run on one machine
gave; `--check` does not run them and says so.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

SCHEMA = "lacuna-release-holder-prevalidate/2"
DECISION = "D246"
# The made-up holder names the commit it releases, and is refused unless it is a holder.
NAMING_DECISION = "D251"
RECORD_PATHS = rm.RECORD_PATHS
MANIFEST_PATH, REHEARSAL_PATH = RECORD_PATHS
# A value shorter than this is not looked for in other files: a count or a word would be
# found everywhere and say nothing. Numbers are not looked for at all.
MIN_LENGTH = 12
# The key of a time the run that makes the records writes itself, and how far `predict`
# moves each: a whole day, so the order of the times and the gaps between them stay.
RUN_TIME_KEY = re.compile(r"_utc$")
RUN_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
SHIFT = timedelta(days=1)
# How much of a commit's id the archives are named with (scripts/release_bundle.py).
ARCHIVE_ID = 12
# Where the worktrees are made: in the git directory, never in the working copy.
SCRATCH_NAME = "lacuna-holder-prevalidate"
# Who the commit `predict` makes is by. It is on no branch and is never sent.
SYNTHETIC_AUTHOR = ("lacuna-prevalidate", "prevalidate@example.invalid")
SYNTHETIC_SUBJECT = "prevalidate: a made-up holder, on no branch, never sent"
TEST_TIMEOUT_S = 3600
FAILED = ("failed", "error")


class PrevalidateError(Exception):
    pass


# The records and what a holder supersedes ----------------------------------------------


def _git(repo: Path, *args: str) -> str:
    return rb._git(repo, *args).decode("utf-8", "surrogateescape").strip()


def records_at(repo: Path, ref: str) -> dict[str, str]:
    """The text of each record a commit holds; a record it does not hold is left out."""
    out = {}
    for path in RECORD_PATHS:
        r = subprocess.run(
            ["git", "-C", str(repo), "show", f"{ref}:{path}"], capture_output=True, text=True
        )
        if r.returncode == 0:
            out[path] = r.stdout
    return out


def _named_leaves(value, at: str = "", key: str = "") -> Iterator[tuple[str, str, object]]:
    """(where, the key it is under, value) of every value that is not a list or an object."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _named_leaves(v, f"{at}/{k}", k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _named_leaves(v, f"{at}/{i}", key)
    else:
        yield at, key, value


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def superseded(old: dict[str, str], new: dict[str, str]) -> dict[str, list[str]]:
    """value -> where the old records held it, for each value neither new record holds.

    Only a string of one line and MIN_LENGTH characters or more. "Holds" is read of the
    whole text of the new records, so a value that moved from one key to another, or is
    part of a longer value now, is not superseded.
    """
    now = "".join(new.values())
    out: dict[str, list[str]] = {}
    for path, text in old.items():
        try:
            record = json.loads(text)
        except ValueError as e:
            raise PrevalidateError(f"{path} is not JSON: {e}") from e
        for where, _key, value in _named_leaves(record):
            if not isinstance(value, str) or len(value) < MIN_LENGTH or "\n" in value:
                continue
            if value in now or json.dumps(value)[1:-1] in now:
                continue
            out.setdefault(value, []).append(f"{Path(path).name}:{where}")
    return out


def _names_a_commit(repo: Path, path: str) -> bool:
    """True if the path has, in its own name, the id of a commit this clone holds."""
    for word in re.findall(r"(?<![0-9a-f])[0-9a-f]{7,40}(?![0-9a-f])", path):
        if not re.search(r"[a-f]", word) or not re.search(r"[0-9]", word):
            continue
        r = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{word}^{{commit}}"],
            capture_output=True,
        )
        if r.returncode == 0:
            return True
    return False


def carriers(repo: Path, ref: str, values: dict[str, list[str]]) -> list[dict]:
    """Every file of the commit, the records apart, that holds a superseded value."""
    commit = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    held: dict[str, list[str]] = {}
    for value in sorted(values):
        r = subprocess.run(
            ["git", "-C", str(repo), "grep", "-z", "-l", "-I", "-F", "-e", value, commit, "--"],
            capture_output=True,
        )
        if r.returncode not in (0, 1):
            raise PrevalidateError(f"git grep failed: {r.stderr.decode(errors='replace')}")
        for raw in r.stdout.split(b"\0"):
            if not raw:
                continue
            path = raw.decode("utf-8", "surrogateescape").split(":", 1)[1]
            if path not in RECORD_PATHS:
                held.setdefault(path, []).append(value)
    return [
        {
            "path": path,
            "named_for_a_commit": _names_a_commit(repo, path),
            "holds": sorted({w for v in held[path] for w in values[v]}),
            "value_sha256": sorted(digest(v) for v in held[path]),
        }
        for path in sorted(held)
    ]


def static_part(repo: Path, ref: str, old: dict[str, str], new: dict[str, str]) -> dict:
    """What git alone gives: the superseded values, by where they were, and who holds one."""
    values = superseded(old, new)
    return {
        "superseded": sorted(
            (
                {"at": sorted(where), "sha256": digest(v), "length": len(v)}
                for v, where in values.items()
            ),
            key=lambda e: (e["at"], e["sha256"]),
        ),
        "carriers": carriers(repo, ref, values),
    }


# The least holder after this one --------------------------------------------------------


def _moved(stamp: str) -> str:
    then = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return (then + SHIFT).strftime("%Y-%m-%dT%H:%M:%SZ")


def _requote(manifest_before: str, new: dict[str, str]) -> list[str]:
    """Put the hash of the manifest's bytes as they now are wherever the rehearsal quotes
    the hash of what they were; say where. Changes `new` in place."""
    before = hashlib.sha256(manifest_before.encode()).hexdigest()
    after = hashlib.sha256(new[MANIFEST_PATH].encode()).hexdigest()
    if before == after or before not in new[REHEARSAL_PATH]:
        return []
    where = [
        f"{Path(REHEARSAL_PATH).name}:{at}"
        for at, _key, value in _named_leaves(json.loads(new[REHEARSAL_PATH]))
        if isinstance(value, str) and before in value
    ]
    new[REHEARSAL_PATH] = new[REHEARSAL_PATH].replace(before, after)
    return where


def synthetic_records(old: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """The records of a second run a day later that found everything as the first did.

    Every time under a key ending `_utc` is moved by SHIFT, in the text, so no other byte
    of a record changes; then the hash of the manifest's bytes, wherever the rehearsal
    quotes it, is the new manifest's. Returns the records and where they were changed.
    """
    if set(old) != set(RECORD_PATHS):
        missing = sorted(set(RECORD_PATHS) - set(old))
        raise PrevalidateError(f"the commit does not hold {' or '.join(missing)}")
    new, moved = {}, []
    for path, text in old.items():
        for where, key, value in _named_leaves(json.loads(text)):
            if RUN_TIME_KEY.search(key) and isinstance(value, str) and RUN_TIME.fullmatch(value):
                text = text.replace(json.dumps(value), json.dumps(_moved(value)))
                moved.append(f"{Path(path).name}:{where}")
        new[path] = text
    moved += _requote(old[MANIFEST_PATH], new)
    if not moved:
        raise PrevalidateError(
            "the records hold no time the run writes (a key ending _utc): there is "
            "nothing a second run would change, and nothing to predict from"
        )
    return new, sorted(moved)


def released_by(repo: Path, commit: str) -> str:
    """The commit a holder made on top of `commit` releases, by the walk of
    scripts/release_holder.py: `commit` itself where it is a commit of work, and the
    commit under it where it is a holder already or a record on top of one."""
    try:
        return rh.release_commit(repo, commit)
    except (rb.BundleError, rh.HolderError) as e:
        raise PrevalidateError(
            f"which commit a holder of {commit[:12]} would release cannot be told, so "
            f"none is made up and nothing is predicted: {e}"
        ) from e


def named_records(
    repo: Path, release: str, records: dict[str, str]
) -> tuple[dict[str, str], list[str]]:
    """The same records, about `release`: what git alone says of that commit, and no more.

    A holder's manifest names the commit it releases. At a commit of work the manifest on
    file names an earlier one, and a made-up holder that kept it would be no holder: the
    walk would say one commit and the manifest another (the flip found at fae7dfb, D251).
    So wherever the records hold the id of the commit they are about, in full or as the
    twelve characters the archives are named with, it becomes `release`'s; and the
    manifest's `tree`, `content_sha256` and `source_date_epoch` become what git gives for
    `release`. Then the hash of the manifest the rehearsal quotes is worked out again.

    Nothing is built. The hashes, sizes and counts of the archives and of the dataset
    stay those of the commit the records were about, so the result passes every check of
    a holder that does not build (`made_up_problems`) and would fail one that does. With
    records that name `release` already nothing changes. Returns the records and where a
    value was named anew (the hash of the manifest, quoted again, is not among them).
    """
    try:
        m = json.loads(records[MANIFEST_PATH])
    except ValueError as e:
        raise PrevalidateError(f"{MANIFEST_PATH} is not JSON: {e}") from e
    about = m.get("commit") if isinstance(m, dict) else None
    if not isinstance(about, str) or not re.fullmatch(r"[0-9a-f]{40}", about):
        raise PrevalidateError(
            f"{MANIFEST_PATH} names no commit by its full id, so a holder cannot be made "
            "up from it and nothing is predicted"
        )
    if about == release:
        return dict(records), []
    tree, epoch = _git(repo, "show", "-s", "--format=%T %ct", release).split()
    pairs = [(about, release), (about[:ARCHIVE_ID], release[:ARCHIVE_ID])]
    given = {"tree": tree, "content_sha256": rm.content_digest(repo, release)}
    pairs += [(m[k], v) for k, v in given.items() if isinstance(m.get(k), str) and m[k]]
    new = dict(records)
    for was, now in pairs:
        for path in RECORD_PATHS:
            new[path] = new[path].replace(was, now)
    if isinstance(m.get("source_date_epoch"), int) and not isinstance(m["source_date_epoch"], bool):
        new[MANIFEST_PATH] = re.sub(
            r'("source_date_epoch": )-?\d+', rf"\g<1>{int(epoch)}", new[MANIFEST_PATH], count=1
        )
        if json.loads(new[MANIFEST_PATH]).get("source_date_epoch") != int(epoch):
            raise PrevalidateError(f"{MANIFEST_PATH}: source_date_epoch could not be set")
    named = []
    for path in RECORD_PATHS:
        # In the order of the text: a key that holds an archive's name is renamed too,
        # and what is under it is not a value named anew.
        was, now = (
            [(at, v) for at, _k, v in _named_leaves(json.loads(t))]
            for t in (records[path], new[path])
        )
        if len(was) != len(now):
            raise PrevalidateError(f"{path}: naming {release[:12]} changed the record's shape")
        named += [
            f"{Path(path).name}:{n[0]}" for w, n in zip(was, now, strict=True) if w[1] != n[1]
        ]
    _requote(records[MANIFEST_PATH], new)
    return new, sorted(named)


def made_up_problems(tree: Path, release: str) -> list[str]:
    """Why the commit a worktree is at is not a holder of `release` that passes the checks
    `make release-holder-status` makes of one: the walk, the commit's shape, the manifest
    against the tree, the history and the tags, the rehearsal against the manifest
    (scripts/release_holder.py, `holder_problems`). None of them builds."""
    try:
        return rh.holder_problems(tree, release)
    except (rb.BundleError, rh.HolderError, rm.ManifestError) as e:
        return [str(e)]
    except (KeyError, TypeError, AttributeError, ValueError, OSError) as e:
        return [f"the records are not of the shape the checks of a holder read: {e!r}"]


Accepts = Callable[[Path, str], list[str]]


def refuse_unless_a_holder(tree: Path, commit: str, made: str, release: str, accepts: Accepts):
    """A made-up holder that the repository's own rule would not call a holder is not
    judged: a test that fails at it says nothing of a real one."""
    changed = _git(tree, "diff", "--name-only", commit, made).splitlines()
    if sorted(changed) != sorted(RECORD_PATHS) or _git(tree, "status", "--porcelain"):
        raise PrevalidateError(
            f"the made-up holder is not the commit plus the two records: {changed}"
        )
    why = accepts(tree, release)
    if why:
        raise PrevalidateError(
            f"the made-up holder of {commit[:12]} is not a holder of {release[:12]} by the "
            "checks a real one passes without a build, so no test is judged at it and "
            "nothing is predicted:\n  " + "\n  ".join(why)
        )


def scratch_dir(repo: Path) -> Path:
    common = Path(_git(repo, "rev-parse", "--git-common-dir"))
    return (common if common.is_absolute() else repo / common) / SCRATCH_NAME


@contextlib.contextmanager
def worktree(repo: Path, commit: str) -> Iterator[Path]:
    """A clean, detached worktree of the commit in the git directory, removed after."""
    base = scratch_dir(repo)
    base.mkdir(parents=True, exist_ok=True)
    tree = base / f"{commit[:12]}-{os.getpid()}"
    if tree.exists():
        raise PrevalidateError(f"{tree} is there already: another run, or one that was killed")
    rb._git(repo, "worktree", "add", "--detach", "--force", str(tree), commit)
    try:
        yield tree
    finally:
        r = subprocess.run(
            ["git", "-C", str(repo), "worktree", "remove", "--force", str(tree)],
            capture_output=True,
        )
        if r.returncode != 0:
            shutil.rmtree(tree, ignore_errors=True)
        subprocess.run(["git", "-C", str(repo), "worktree", "prune"], capture_output=True)
        with contextlib.suppress(OSError):
            base.rmdir()


def commit_synthetic(tree: Path, records: dict[str, str]) -> str:
    """One commit of the two records in a detached worktree. No branch moves."""
    if _git(tree, "rev-parse", "--abbrev-ref", "HEAD") != "HEAD":
        raise PrevalidateError(f"{tree} is on a branch: the made-up holder goes on none")
    for path, text in records.items():
        (tree / path).write_text(text)
    name, email = SYNTHETIC_AUTHOR
    who = {
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
    }
    r = subprocess.run(
        ["git", "-C", str(tree), "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify"]
        + ["-m", SYNTHETIC_SUBJECT, "--", *RECORD_PATHS],
        env={**os.environ, **who},
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise PrevalidateError(f"the made-up holder could not be committed: {r.stderr.strip()}")
    return _git(tree, "rev-parse", "HEAD")


# Which tests a holder can move ----------------------------------------------------------


def _texts(tree: Path) -> dict[str, str]:
    out = {}
    for folder in ("scripts", "tests"):
        for p in sorted((tree / folder).glob("*.py")):
            out[f"{folder}/{p.name}"] = p.read_text(errors="replace")
    return out


def _words(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", text))


def reads(tree: Path) -> dict[str, list[str]]:
    """test file -> the scripts it reaches by name, itself first, for each test file that
    reaches the path of a record."""
    texts = _texts(tree)
    words = {p: _words(text) for p, text in texts.items()}
    scripts = {p: Path(p).stem for p in texts if p.startswith("scripts/")}
    holds = {p for p, text in texts.items() if any(path in text for path in RECORD_PATHS)}
    out = {}
    for test in sorted(p for p in texts if Path(p).name.startswith("test_")):
        seen, todo = [test], [test]
        while todo:
            named = words[todo.pop()]
            for script, stem in scripts.items():
                if script not in seen and stem in named:
                    seen.append(script)
                    todo.append(script)
        if holds.intersection(seen):
            out[test] = seen
    return out


def record_tests(tree: Path) -> list[str]:
    return sorted(reads(tree))


def chosen(reach: dict[str, list[str]], holder_tests: bool) -> tuple[list[str], list[str]]:
    """The files to run, and the holder's own tests left to the command that makes it."""
    left = [] if holder_tests else sorted(set(reach) & set(rh.RECORD_TESTS))
    return sorted(set(reach) - set(left)), left


def run_tests(tree: Path, tests: list[str], python: str = sys.executable) -> dict[str, str]:
    """test id -> passed, failed, error or skipped, from one pytest process in the tree."""
    if not tests:
        return {}
    env = {
        **os.environ,
        "PYTHONPATH": str(tree / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        # The rebuild of the manifest's commit is `make release-manifest-check`, not this.
        "LACUNA_RELEASE_CHECK": "",
    }
    r = subprocess.run(
        [python, "-m", "pytest", "-q", "-rA", "--no-header", "-p", "no:cacheprovider", *tests],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        timeout=TEST_TIMEOUT_S,
    )
    out: dict[str, str] = {}
    for line in r.stdout.splitlines():
        m = re.match(r"(PASSED|FAILED|ERROR|SKIPPED)\s+(\S.*)$", line)
        if not m:
            continue
        word, rest = m.group(1).lower(), m.group(2)
        if word == "skipped":
            # "[1] tests/x.py:12: why": a place, not an id; counted, not compared.
            out[f"skipped {rest}"] = "skipped"
            continue
        out[rest.split(" - ", 1)[0].strip()] = word
    if r.returncode not in (0, 1) or not out:
        tail = "\n".join((r.stdout + r.stderr).splitlines()[-15:])
        raise PrevalidateError(
            f"pytest exited {r.returncode} in {tree} and gave no verdicts:\n{tail}"
        )
    return out


def _counts(outcomes: dict[str, str]) -> dict[str, int]:
    return {w: sum(1 for o in outcomes.values() if o == w) for w in ("passed", *FAILED, "skipped")}


def _failing(outcomes: dict[str, str]) -> list[str]:
    return sorted(t for t, o in outcomes.items() if o in FAILED)


def blame(
    failing: list[str], reach: dict[str, list[str]], found: list[dict], tree: Path
) -> list[dict]:
    """For each failing test, the carriers a file it reaches names by path or file name."""
    texts = _texts(tree)
    out = []
    for test in failing:
        file = test.split("::", 1)[0]
        text = "".join(texts.get(p, "") for p in reach.get(file, [file]))
        out.append(
            {
                "test": test,
                "carriers_its_file_reads": [
                    c["path"] for c in found if c["path"] in text or Path(c["path"]).name in text
                ],
            }
        )
    return out


# The two questions ----------------------------------------------------------------------

Runner = Callable[[Path, list[str]], dict[str, str]]


def sweep(
    repo: Path = ROOT,
    ref: str = "HEAD",
    against: str | None = None,
    *,
    tests: bool = True,
    holder_tests: bool = False,
    run: Runner = run_tests,
) -> dict:
    """At a holder: the carriers of what it superseded, and the tests of the records."""
    commit = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    try:
        named = rh.release_commit(repo, commit)
    except (rb.BundleError, rh.HolderError) as e:
        raise PrevalidateError(str(e)) from e
    if against is None:
        if named == commit:
            raise PrevalidateError(
                f"{commit[:12]} is a commit of work with no holder: there is nothing a "
                "holder superseded yet. `predict` is the question before the holder"
            )
        against = named
    base = _git(repo, "rev-parse", "--verify", f"{against}^{{commit}}")
    old, new = records_at(repo, base), records_at(repo, commit)
    if set(new) != set(RECORD_PATHS):
        raise PrevalidateError(f"{commit[:12]} does not hold the two records")
    out = {
        "schema": SCHEMA,
        "question": "sweep",
        "commit": commit,
        "release_commit": named,
        "is_a_holder": named != commit,
        "against": base,
        **static_part(repo, commit, old, new),
    }
    if tests:
        with worktree(repo, commit) as tree:
            reach = reads(tree)
            files, left = chosen(reach, holder_tests)
            outcomes = run(tree, files)
            failing = _failing(outcomes)
            out["tests"] = {
                "files": files,
                "left_to_the_command_that_makes_the_holder": left,
                "at_the_commit": _counts(outcomes),
                "failing": blame(failing, reach, out["carriers"], tree),
            }
        out["verdict"] = "stale" if failing else "nothing stale found"
    else:
        out["verdict"] = "not judged: the tests were not run"
    return out


def made_up(repo: Path, commit: str) -> dict:
    """What `predict` commits on top of `commit`, and the part of its report git gives."""
    release = released_by(repo, commit)
    old = records_at(repo, commit)
    shifted, moved = synthetic_records(old)
    new, named = named_records(repo, release, shifted)
    return {
        "records": new,
        "release": release,
        "report": {
            "moved_in_the_made_up_holder": moved,
            "made_up_holder": {
                "releases": release,
                "named_anew": named,
                "built": False,
            },
            # What a second run of the same commit supersedes: the times. What moves
            # because the commit of work moved is D202's concern and is not looked for.
            **static_part(repo, commit, old, shifted),
        },
    }


def predict(
    repo: Path = ROOT,
    ref: str = "HEAD",
    *,
    holder_tests: bool = False,
    run: Runner = run_tests,
    accepts: Accepts = made_up_problems,
) -> dict:
    """Before the holder: the tests that pass at the commit and fail at the least holder."""
    commit = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    plan = made_up(repo, commit)
    new, release = plan["records"], plan["release"]
    out = {
        "schema": SCHEMA,
        "question": "predict",
        "commit": commit,
        "shift_seconds": int(SHIFT.total_seconds()),
        **plan["report"],
    }
    # Asked first, before the minutes of tests: is the made-up holder a holder at all.
    with worktree(repo, commit) as tree:
        refuse_unless_a_holder(tree, commit, commit_synthetic(tree, new), release, accepts)
    with worktree(repo, commit) as tree:
        reach = reads(tree)
        files, left = chosen(reach, holder_tests)
        before = run(tree, files)
        made = commit_synthetic(tree, new)
        refuse_unless_a_holder(tree, commit, made, release, accepts)
        after = run(tree, files)
        flipped = sorted(t for t, o in after.items() if o in FAILED and before.get(t) == "passed")
        out["tests"] = {
            "files": files,
            "left_to_the_command_that_makes_the_holder": left,
            "at_the_commit": _counts(before),
            "at_the_made_up_holder": _counts(after),
            "failing_at_both": sorted(set(_failing(before)) & set(_failing(after))),
            "pass_at_the_commit_and_fail_at_the_made_up_holder": blame(
                flipped, reach, out["carriers"], tree
            ),
        }
    out["verdict"] = "stale at every holder" if flipped else "nothing stale found"
    return out


def exit_code(report: dict) -> int:
    return 1 if report["verdict"].startswith("stale") else 0


# A record on file -----------------------------------------------------------------------

STATIC_KEYS = ("superseded", "carriers")


def check(path: Path, repo: Path = ROOT) -> list[str]:
    """Make the part of a record that git alone gives again; say where it differs."""
    try:
        record = egp.read_json_representation(path)
    except (OSError, ValueError, egp.PolicyError) as e:
        return [f"{path}: not read: {e}"]
    if record.get("schema") != SCHEMA:
        return [f"{path}: schema is {record.get('schema')!r}, not {SCHEMA!r}"]
    commit = record["commit"]
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True
    )
    if r.returncode != 0:
        return [f"{path}: this clone does not hold the commit {commit}"]
    old = records_at(repo, record["against"] if record["question"] == "sweep" else commit)
    if record["question"] == "sweep":
        new = records_at(repo, commit)
        again = static_part(repo, commit, old, new)
    else:
        again = made_up(repo, commit)["report"]
    return [
        f"{path}: `{key}` is not what git gives at {commit[:12]}"
        for key in again
        if record.get(key) != again[key]
    ]


# The command line -----------------------------------------------------------------------


def say_report(report: dict, say: Callable[[str], None] = print) -> None:
    q = report["question"]
    say(f"{q} at {report['commit']}")
    if q == "sweep":
        say(f"  release commit {report['release_commit']}; read against {report['against']}")
        if not report["is_a_holder"]:
            say("  the commit is not a holder: the two were named by hand")
    else:
        say(f"  made-up holder moves: {', '.join(report['moved_in_the_made_up_holder'])}")
        up = report["made_up_holder"]
        say(f"  made-up holder releases {up['releases']}")
        if up["named_anew"]:
            say(
                f"  the records on file are about another commit: {len(up['named_anew'])} "
                "values named anew from git (the id, the tree, the content hash, the "
                "commit's time, the archives' names)"
            )
            say(
                "  not built: the hashes, sizes and counts of the archives and of the "
                "dataset are those of the commit the records on file are about"
            )
        say("  it passes the checks of a holder that need no build (else nothing is judged)")
    say(f"superseded values ({MIN_LENGTH} characters or more): {len(report['superseded'])}")
    say(f"files that still hold one, the records apart: {len(report['carriers'])}")
    for c in report["carriers"]:
        kind = "named for a commit" if c["named_for_a_commit"] else "not named for a commit"
        say(f"  {c['path']}  ({kind}): {', '.join(c['holds'][:3])}")
    t = report.get("tests")
    if t is None:
        say("tests: not run (--no-tests); a carrier is stale only if a test holds it to HEAD")
    else:
        say(f"tests that can read the records: {len(t['files'])} files run")
        left = t["left_to_the_command_that_makes_the_holder"]
        if left:
            say(f"  not run here, run by `make release-holder` at the holder: {', '.join(left)}")
        for key in ("at_the_commit", "at_the_made_up_holder"):
            if key in t:
                say(f"  {key.replace('_', ' ')}: {t[key]}")
        if q == "predict" and t["failing_at_both"]:
            say(
                f"  {len(t['failing_at_both'])} fail at both and are not judged by this "
                "(at a commit that is not a holder the holder's own tests do; any other is "
                "the commit's or this machine's to answer for):"
            )
            for name in t["failing_at_both"]:
                say(f"    {name}")
        key = "failing" if q == "sweep" else "pass_at_the_commit_and_fail_at_the_made_up_holder"
        for f in t[key]:
            say(f"  STALE {f['test']}")
            for path in f["carriers_its_file_reads"]:
                say(f"        reads {path}")
    say(f"verdict: {report['verdict']}")
    if report["verdict"].startswith("stale"):
        say(
            "A holder cannot repair this: it may change the two records alone. Fix the "
            "commit of work (the file must not copy what every holder rewrites), then "
            "make the holder again."
        )
    elif t is not None:
        say("This is not `make validate`: run it at the holder before the holder is sent.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("question", nargs="?", choices=("predict", "sweep", "tests"))
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--against", help="sweep: the commit whose records were superseded")
    ap.add_argument("--no-tests", action="store_true", help="sweep: name the carriers only")
    ap.add_argument(
        "--holder-tests",
        action="store_true",
        help="run the holder's own three test files as well (a quarter of an hour more)",
    )
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", type=Path, help="write the report here as well")
    ap.add_argument("--check", type=Path, metavar="FILE")
    a = ap.parse_args(argv)
    try:
        if a.check:
            problems = check(a.check)
            for p in problems:
                print(p, file=sys.stderr)
            if not problems:
                print(f"{a.check}: the part git gives is as recorded; the tests were not run again")
            return 1 if problems else 0
        if a.question is None:
            ap.error("a question (predict, sweep, tests) or --check FILE")
        if a.question == "tests":
            for test, seen in reads(ROOT).items():
                print(f"{test}: {', '.join(seen[1:]) or 'itself'}")
            return 0
        if a.question == "sweep":
            report = sweep(
                ROOT, a.ref, a.against, tests=not a.no_tests, holder_tests=a.holder_tests
            )
        else:
            report = predict(ROOT, a.ref, holder_tests=a.holder_tests)
    except (PrevalidateError, rb.BundleError, subprocess.TimeoutExpired) as e:
        print(f"release-holder-prevalidate: {e}", file=sys.stderr)
        return 2
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        packed = egp.dumps_compressed_exact(text.encode(), egp.JSON_BYTES_SCHEMA, str(a.out))
        a.out.write_bytes(packed.encode())
    if a.json:
        print(text, end="")
    else:
        say_report(report)
    return exit_code(report)


if __name__ == "__main__":
    raise SystemExit(main())
