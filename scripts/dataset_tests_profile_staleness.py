#!/usr/bin/env python3
"""Is artifacts/dataset_tests/profile.json a record of this tree, or of another one?

    (default)       say, and exit 0 if current, 4 if stale, 1 if the record contradicts itself
    --allow-stale   say, and exit 0 on a stale record too (`make dataset-tests-profile-status`)
    --rev REV       judge against the files of a commit, read from git, not the working tree:
                    what the record would be at a branch before it is merged
    --json          print the whole answer as JSON
    --branches PAT  judge against each branch git lists for PAT (as `git for-each-ref`
                    reads it, e.g. 'refs/remotes/origin/hillclimb/w10/*'), one line each,
                    and say what a merge of them leaves: before an integration (D219)
    --record PATH   another record of the profiler than the committed one

Runs no test and writes nothing. The answer is computed each time and never stored: a
stored "current" would be a claim about a tree that the next commit could make false.

The rule (D203). The record names one commit and holds the SHA-256 of the files that
decide which tests there are and what they cost (`inputs`, fixed by
`scripts/dataset_tests_profile.py`). It can only be committed after the commit it names,
so no tree ever holds a record that names its own head. A record is therefore CURRENT
for a tree when

1. it does not contradict itself (`record_problems` of the profiler),
2. every hashed input of that tree has the bytes the record was made with, and
3. the commit it names is an ancestor of that tree's commit, where git can say.

and STALE otherwise. Current means: what was measured is what this tree would run. It
does not mean the wall times are this machine's, and it says nothing of files the record
holds no hash of (`src/`, `artifacts/`, the lock file): those are counted for the reader
(`unhashed_files_changed`) and decide nothing, as in D197.

A stale record is not false. It is a record of another tree, and the lines on it in
docs/REPRODUCE.md stay what was measured at its commit. Each moved input is named with
what it is: `measured` (a test file, the builder, the validator, the publisher, the
sharding plugin: the tests are no longer the ones timed) or `measuring` (the profiler:
the tests may be the same, the script that timed and judged them is not), and with the
commits that touched it since the record's.

The final tree. An integration that merges a branch touching any hashed input ends on a
tree the record is stale for, and the profile must be run again there, in a clean clone
of that tree, and committed after it:

    make dataset-tests-profile && make dataset-tests-profile-doc

A merge that touches none of them leaves the record current, and nothing is to be run
again. Commits that follow the record and touch no input (the record's own commit, a
release holder) do not make it stale.

Before the merges (D219). `--branches PAT` asks the same rule of every branch at once and
adds one sentence on their merge, which is an inference and not a reading: a branch for
which the record is current holds every hashed input with the record's bytes and descends
from the record's commit, so a merge of such branches alone has no side that changed one
of those files, and git leaves a file no side changed as it was. The sentence says
nothing of what an integration edits by hand after the merges, and nothing where a branch
does not descend from the record's commit. It never replaces the question at the final
tree, and says so each time.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dataset_tests_profile as profile  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECORD = profile.OUT
MEASURING = ("scripts/dataset_tests_profile.py",)
# Not hashed by the record, so they decide nothing; counted so a reader sees them.
UNHASHED = ("src", "artifacts", "uv.lock", "pyproject.toml", "tests/conftest.py")
RECORD_REL = "artifacts/dataset_tests/profile.json"
STALE_EXIT = 4
RERUN = (
    "run `make dataset-tests-profile` in a clean clone of this tree, then "
    "`make dataset-tests-profile-doc`, and commit the record after the commit it names"
)

# Said with every CURRENT, so the word is never read as a property the record keeps.
WHILE = (
    "it is current only while no hashed input moves: a merge or commit that moves one "
    "makes it stale, and the profile is then run again at the final tree"
)


def kind(rel: str) -> str:
    return "measuring" if rel in MEASURING else "measured"


def _git(*args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True)
    except OSError:
        return None


def _known(rev: str) -> str | None:
    """The short name git gives a commit, or None if this copy does not hold it."""
    got = _git("rev-parse", "--short", "--verify", "--quiet", f"{rev}^{{commit}}")
    if got is None or got.returncode != 0:
        return None
    return got.stdout.decode().strip() or None


def hashes_at(rev: str) -> dict[str, str | None]:
    """SHA-256 of each hashed input as the commit holds it; None for one it does not hold."""
    out: dict[str, str | None] = {}
    for rel in profile.INPUTS:
        blob = _git("show", f"{rev}:{rel}")
        ok = blob is not None and blob.returncode == 0
        out[rel] = hashlib.sha256(blob.stdout).hexdigest() if ok else None
    return out


def _lines(*args: str) -> list[str] | None:
    got = _git(*args)
    if got is None or got.returncode != 0:
        return None
    return [ln for ln in got.stdout.decode().splitlines() if ln]


def history(record_commit: str, tree_rev: str) -> dict:
    """What git can say of the way from the record's commit to the tree's. Every value is
    None where it cannot (no git, a shallow clone, an archive)."""
    then, now = _known(record_commit), _known(tree_rev)
    if then is None or now is None:
        return {"tree_commit": now, "record_commit_known": False, "ancestor": None,
                "commits_since_the_record": None, "unhashed_files_changed": None}  # fmt: skip
    ancestor = _git("merge-base", "--is-ancestor", then, now)
    since = _lines("rev-list", f"{then}..{now}")
    changed = _lines("diff", "--name-only", then, now, "--", *UNHASHED)
    return {
        "tree_commit": now,
        "record_commit_known": True,
        "ancestor": None if ancestor is None else ancestor.returncode == 0,
        "commits_since_the_record": None if since is None else len(since),
        "unhashed_files_changed": (
            None if changed is None else len([p for p in changed if p != RECORD_REL])
        ),
    }


def status(
    body: dict, rev: str | None = None, tree_hashes: dict | None = None, record: str = RECORD_REL
) -> dict:
    """The answer, from the record, the tree's hashed inputs and git. `rev` None is the
    working tree (its files as they are on disk, its commit HEAD)."""
    problems = profile.record_problems(body)
    if tree_hashes is None:
        tree_hashes = profile.input_hashes() if rev is None else hashes_at(rev)
    then = body.get("inputs") or {}
    record_commit = str(body.get("commit", ""))
    past = history(record_commit, rev or "HEAD")
    moved = []
    for rel in sorted(set(tree_hashes) | set(then)):
        if tree_hashes.get(rel) == then.get(rel):
            continue
        touched = None
        if past["record_commit_known"] and past["tree_commit"]:
            touched = _lines(
                "log", "--format=%h", f"{record_commit}..{past['tree_commit']}", "--", rel
            )
        moved.append(
            {
                "path": rel,
                "kind": kind(rel),
                "in_the_tree": tree_hashes.get(rel) is not None,
                "commits_since_the_record": touched,
            }
        )
    reasons = []
    measured = [m["path"] for m in moved if m["kind"] == "measured"]
    measuring = [m["path"] for m in moved if m["kind"] == "measuring"]
    if measured:
        reasons.append(
            "the tests timed are not the ones this tree would run: " + ", ".join(measured)
        )
    if measuring:
        reasons.append(
            "the script that timed and judged the runs is not this tree's: " + ", ".join(measuring)
        )
    if past["ancestor"] is False:
        reasons.append(
            f"the record's commit {record_commit} is not an ancestor of {past['tree_commit']}"
        )
    verdict = "contradicts itself" if problems else ("stale" if reasons else "current")
    return {
        "record": record,
        "record_commit": record_commit,
        "record_written_utc": body.get("written_utc"),
        "judged_against": "the working tree" if rev is None else rev,
        **past,
        "record_problems": problems,
        "moved_inputs": moved,
        "verdict": verdict,
        "reasons": reasons,
        "must_run_again": verdict != "current",
        "what_to_do": None if verdict == "current" else RERUN,
        "current_only_while": WHILE if verdict == "current" else None,
    }


def said(answer: dict) -> list[str]:
    head = f"profile: the record of {answer['record_commit']}"
    where = answer["judged_against"]
    if answer["tree_commit"]:
        where += f" at {answer['tree_commit']}" if where == "the working tree" else ""
    out = [f"profile: {line}" for line in answer["record_problems"]]
    if answer["verdict"] == "contradicts itself":
        return [*out, f"{head} contradicts itself; it is not a record of any tree"]
    for m in answer["moved_inputs"]:
        by = m["commits_since_the_record"]
        out.append(
            f"profile: {m['path']} ({m['kind']}) is not the file the record was made with"
            + ("" if m["in_the_tree"] else "; the tree does not hold it")
            + (f"; touched since by {', '.join(by)}" if by else "")
        )
    if answer["verdict"] == "stale":
        out += [f"profile: {reason}" for reason in answer["reasons"]]
        out.append(f"{head} is STALE for {where}: it is a record of another tree.")
        out.append(f"profile: to have one of this tree, {RERUN}.")
        return out
    n, other = answer["commits_since_the_record"], answer["unhashed_files_changed"]
    out.append(
        f"{head} is CURRENT for {where}: every hashed input is the file it was made with"
        + ("" if not n else f"; {n} commits since touch none of them")
        + ("" if answer["ancestor"] is not None else "; git cannot say whether it is an ancestor")
    )
    out.append(f"profile: {WHILE}.")
    if other:
        out.append(
            f"profile: {other} files the record holds no hash of ({', '.join(UNHASHED)}) "
            "differ from its commit's; that decides nothing here"
        )
    return out


AFTER_THE_MERGES = (
    "this is said before the merges and of the branches as they are now: ask again at the "
    "final tree (`make dataset-tests-profile-status`), which alone decides"
)


def branches(pattern: str) -> list[str]:
    """The refs git lists for `pattern`, by name; empty where git cannot say."""
    return sorted(_lines("for-each-ref", "--format=%(refname)", pattern) or [])


def forecast(body: dict, refs: list[str], record: str = RECORD_REL) -> dict:
    """The rule asked of each of `refs`, and what a merge of them leaves by inference.

    `merge` is `current` only if the record is current for every ref (each then descends
    from the record's commit with every hashed input unchanged, so no side of a merge
    changed one); `stale` if some ref moved a hashed input; `unknown` with no ref, or
    where the only reason against a ref is that it does not descend from the record's
    commit, of which a merge into a tree that does is not judged here. A ref the record's
    commit itself descends from is `behind`: its files are older ones, a merge of it into
    a tree that holds the record's commit changes nothing, and it is counted on no side.
    """
    rows = []
    record_commit = str(body.get("commit", ""))
    for ref in refs:
        answer = status(body, ref, record=record)
        older = _git("merge-base", "--is-ancestor", ref, record_commit)
        behind = older is not None and older.returncode == 0 and answer["ancestor"] is not True
        rows.append(
            {
                "branch": ref,
                "tree_commit": answer["tree_commit"],
                "verdict": answer["verdict"],
                "ancestor": answer["ancestor"],
                "behind": behind,
                "moved_inputs": [
                    {"path": m["path"], "kind": m["kind"]} for m in answer["moved_inputs"]
                ],
            }
        )
    ahead = [row for row in rows if not row["behind"]]
    moving = sorted({m["path"] for row in ahead for m in row["moved_inputs"]})
    if rows and rows[0]["verdict"] == "contradicts itself":
        merge = "contradicts itself"
    elif moving:
        merge = "stale"
    elif ahead and all(row["verdict"] == "current" for row in ahead):
        merge = "current"
    else:
        merge = "unknown"
    return {
        "record": record,
        "record_commit": record_commit,
        "branches": rows,
        "inputs_moved_by_a_branch": moving,
        "branches_moving_an_input": [row["branch"] for row in ahead if row["moved_inputs"]],
        "merge": merge,
        "must_run_again_after_the_merges": {"stale": True, "current": False}.get(merge),
        "what": "an inference from the branches, not a reading of a merged tree",
        "then": AFTER_THE_MERGES,
    }


def forecast_said(got: dict) -> list[str]:
    head = f"profile: the record of {got['record_commit']}"
    out = []
    for row in got["branches"]:
        moved = ", ".join(f"{m['path']} ({m['kind']})" for m in row["moved_inputs"])
        line = f"profile: {row['branch']} at {row['tree_commit']}: {row['verdict'].upper()}"
        if row["behind"]:
            line = (
                f"profile: {row['branch']} at {row['tree_commit']}: BEHIND the record's "
                "commit, which descends from it; a merge of it changes no file"
            )
        elif moved:
            line += f": moves {moved}"
        elif row["ancestor"] is False:
            line += ": moves no hashed input, and does not descend from the record's commit"
        out.append(line)
    n = len([row for row in got["branches"] if not row["behind"]])
    if got["merge"] == "contradicts itself":
        out.append(f"{head} contradicts itself; it is not a record of any tree")
    elif got["merge"] == "stale":
        out.append(
            f"{head} will be STALE for a merge that takes "
            f"{', '.join(got['branches_moving_an_input'])}: the profile is then run again "
            "at the final tree."
        )
    elif got["merge"] == "current":
        out.append(
            f"{head} stays CURRENT for a merge of these {n} branches that are not behind, "
            "alone: none moves a hashed input and each descends from the record's commit."
        )
    else:
        out.append(
            f"{head}: nothing can be said of a merge of these {n} branches"
            + ("" if n else ": git lists none for the pattern that is not behind it")
        )
    out.append(f"profile: {got['then']}.")
    return out


def _named(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return path.name


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--record", type=Path, default=RECORD)
    ap.add_argument("--rev", help="judge against this commit's files, read from git")
    ap.add_argument("--allow-stale", action="store_true", help="exit 0 on a stale record")
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--branches",
        metavar="PATTERN",
        help="judge against every branch `git for-each-ref PATTERN` lists, and say what a "
        "merge of them leaves; exit 4 if one moves a hashed input, unless --allow-stale",
    )
    args = ap.parse_args(argv)
    if not args.record.is_file():
        print(f"profile: {args.record} is not in the tree: no record, of this tree or another")
        return 1
    if args.rev is not None and _known(args.rev) is None:
        print(f"profile: {args.rev} is not a commit this copy holds: nothing can be said of it")
        return 2
    body, name = egp.read_json_representation(args.record), _named(args.record)
    if args.branches is not None:
        got = forecast(body, branches(args.branches), name)
        print(json.dumps(got, indent=1) if args.json else "\n".join(forecast_said(got)))
        if got["merge"] == "contradicts itself":
            return 1
        return STALE_EXIT if got["merge"] == "stale" and not args.allow_stale else 0
    answer = status(body, args.rev, record=name)
    print(json.dumps(answer, indent=1) if args.json else "\n".join(said(answer)))
    if answer["verdict"] == "contradicts itself":
        return 1
    if answer["verdict"] == "stale" and not args.allow_stale:
        return STALE_EXIT
    return 0


if __name__ == "__main__":
    sys.exit(main())
