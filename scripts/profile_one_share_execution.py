#!/usr/bin/env python3
"""D254's three choices for the one-share record of the dataset tests, as packages that
can be run, rehearsed and taken back (D265). No choice is taken here.

    (default)            write tests/fixtures/repro/profile_one_share_execution.json and
                         docs/PROFILE-ONE-SHARE-EXECUTION.md
    --check              run nothing, write nothing: fail if either is not what the tree gives
    --plan CHOICE        the package of one choice at this tree, with what holds now: whether
                         it would be refused, the lines owed by hand, and what the records on
                         file measured of the runs it owes. Runs nothing
    --rehearse           every choice run in a clone of HEAD inside the git directory, with
                         the profiler replaced by a function that writes a file: applied,
                         held to the package, taken back before the commit and after it, and
                         every byte compared. Writes tests/fixtures/repro/
                         profile_one_share_rehearsal.json if the working tree is clean
    --rehearsal-status   run nothing: is the rehearsal on file one of this package
    --apply CHOICE       the owner's. `remove` makes its mechanical stage in the working
                         tree; `refresh` is D254's own command; `keep-dated` moves nothing.
                         Refused without --decided-by and a --decision entry that names the
                         choice

D254 (`scripts/profile_one_share_decision.py`) wrote the choices `keep-dated`, `refresh`
and `remove` down with what each costs, in words and in figures of the records. The
verifier of the thirteenth wave (N1) found what words had not: the first real timing made
after D254 could not be placed, because a page moved with it. This script adds, for each
choice, what can be checked before it is taken:

  paths        every file the choice writes, removes or edits, found by doing the edit in
               memory and not typed; for a removal, the rows, targets and files that go
  left         for a removal, every file that still names what is gone, by what it is: a
               decision entry (not rewritten), a release record (the holder's), a generated
               file (its command), a module that loads the removed script, or prose by hand
  freshness    which records of the dataset (the rows of scripts/dataset_records_freshness.py)
               read a path the choice moves, by each record's own list of what it reads
  runs owed    how many runs of the dataset tests the choice owes, in how many shares, and
               when. A count, not a time
  rollback     the commands that take the choice back before its commit and after it

What the two generated files hold is fixed by the code and the committed text of the tree:
no figure of `artifacts/dataset_tests/profile.json` and no verdict about the tree's commit
is in either (D203), so a new timing placed in D202's order moves neither. Seconds are
printed by `--plan`, from the records, with the commit and load of each, and are never
stored here.

The rehearsal runs no dataset test. In the clone, `profile.json` is first written again as
a stand-in that is current for the clone (its commit and hashed files set, its figures
copied): without that a refresh is refused, as it is at any tree whose profile is stale.
The stand-in for the one-share run is the same record with its shares written as one.
Neither is a measurement and neither leaves the clone. What the rehearsal shows is that the
plumbing of each choice writes exactly the package's paths, what the records' own rules say
before and after, and that both rollbacks return every byte.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dataset_records_freshness as fresh  # noqa: E402
import dataset_tests_profile as profile  # noqa: E402
import hygiene  # noqa: E402
import profile_one_share_decision as dec  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D265"
DEEPENED = "D274"
OF = dec.DECISION
RECORD = "tests/fixtures/repro/profile_one_share_execution.json"
REHEARSAL = "tests/fixtures/repro/profile_one_share_rehearsal.json"
PAGE = "docs/PROFILE-ONE-SHARE-EXECUTION.md"
SELF = "scripts/profile_one_share_execution.py"
OWN_TEST = "tests/test_profile_one_share_execution.py"
DECISIONS = "docs/DECISIONS.md"
CHOICES = dec.OPTIONS
SCRATCH = "profile-one-share-rehearsal"
REFUSED_EXIT = 2

# ------------------------------------------------------------------ the removal, in memory

REPEAT_SCRIPT = "scripts/dataset_tests_profile_repeat.py"
REPEAT_TEST = "tests/test_dataset_profile_repeat.py"
GONE = (dec.ONE_SHARE, dec.PAIRED, dec.REPEAT, REPEAT_SCRIPT, REPEAT_TEST)
BUILDER = "scripts/build_dataset.py"
VALIDATOR = "scripts/validate_dataset.py"
MAKEFILE = "Makefile"
# The three records as the builder and the validator name them: under artifacts/.
ROWS = tuple(p.removeprefix("artifacts/") for p in (dec.ONE_SHARE, dec.PAIRED, dec.REPEAT))
# What a line holds if it still names something a removal took out.
NEEDLES = (
    "profile_one_share",
    "profile_eight_shares",
    "dataset_tests/repeat.json",
    "dataset_tests_profile_repeat",
    "test_dataset_profile_repeat",
)
# Files a script writes again, with the command. A removal leaves each of them naming the
# record until its script, which is prose by hand, is edited and run.
GENERATED = {
    dec.PAGE: "make dataset-tests-one-share-decision",
    "docs/OWNER-DECISION-PACKETS.md": "make owner-decision-packets",
    "tests/fixtures/repro/owner_decision_packets.json": "make owner-decision-packets",
    PAGE: "make dataset-tests-one-share-execution",
    RECORD: "make dataset-tests-one-share-execution",
}
KINDS_OF_LEFT = {
    "history": "an entry of the decisions: not rewritten; it would point at files of the history",
    "release-record": "a record of the release: the holder writes it again (D148)",
    "generated": "written by a script: edit the script, then run its command",
    "loads-the-removed-script": "Python that loads the removed script: it fails until edited",
    "by-hand": "sentences or code written by hand",
}


class Unplaced(ValueError):
    """The tree is not shaped as the removal expects; nothing is edited."""


def _drop_lines(text: str, spans: list[tuple[int, int]]) -> str:
    """`text` without the 1-based inclusive line spans."""
    gone = {n for a, b in spans for n in range(a, b + 1)}
    return "".join(
        line for n, line in enumerate(text.splitlines(keepends=True), 1) if n not in gone
    )


def _orphan_comments(text: str, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Comment lines directly above a removed span that would then stand over no row: the
    line after the span is a comment, a blank or a closing bracket."""
    lines = text.splitlines()
    gone = {n for a, b in spans for n in range(a, b + 1)}
    out = []
    for a, b in spans:
        if a - 1 in gone:
            continue
        end = b
        while end + 1 in gone:
            end += 1
        after = lines[end].strip() if end < len(lines) else ""
        if not (after == "" or after.startswith("#") or after[:1] in ")]}"):
            continue
        top = a
        while top - 1 >= 1 and lines[top - 2].strip().startswith("#"):
            top -= 1
        if top < a:
            out.append((top, a - 1))
    return out


def without_rows(text: str, rows: tuple[str, ...], path: str) -> tuple[str, list[str]]:
    """Python source without the entries of its tables that are one of `rows`: a key of a
    dictionary with its value, or a string of a tuple, list or set. Each must be found once
    and stand on lines of its own."""
    lines = text.splitlines()
    spans, found = [], []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Dict):
            pairs = [(k, v) for k, v in zip(node.keys, node.values, strict=True) if k is not None]
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            pairs = [(e, e) for e in node.elts]
        else:
            continue
        for key, value in pairs:
            if not (isinstance(key, ast.Constant) and key.value in rows):
                continue
            a, b = key.lineno, value.end_lineno
            before = lines[a - 1][: key.col_offset].strip()
            after = lines[b - 1][value.end_col_offset :].strip()
            if after == "" and b < len(lines) and lines[b].strip() in (")", "),"):
                b += 1  # a value in brackets of its own: the node ends before they close
            if before or after not in (",", ""):
                raise Unplaced(f"{path}: `{key.value}` does not stand on lines of its own")
            spans.append((a, b))
            found.append(key.value)
    if sorted(found) != sorted(rows):
        raise Unplaced(f"{path}: expected each of {sorted(rows)} once, found {sorted(found)}")
    spans += _orphan_comments(text, spans)
    return _drop_lines(text, spans), sorted(found)


TARGET = re.compile(r"^([a-z0-9][a-z0-9-]*):")


def without_targets(text: str, script: str) -> tuple[str, list[str]]:
    """A Makefile without the targets whose recipe runs `script`, and without their names
    on the .PHONY line."""
    lines = text.splitlines()
    spans, names = [], []
    n = 0
    while n < len(lines):
        m = TARGET.match(lines[n])
        if not m:
            n += 1
            continue
        end = n + 1
        while end < len(lines) and lines[end].startswith("\t"):
            end += 1
        if any(script in line for line in lines[n + 1 : end]):
            names.append(m.group(1))
            if end < len(lines) and not lines[end].strip():
                end += 1
            spans.append((n + 1, end))
        n = end
    if not names:
        raise Unplaced(f"{MAKEFILE}: no target runs {script}")
    out = _drop_lines(text, spans).splitlines(keepends=True)
    for i, line in enumerate(out):
        if line.startswith(".PHONY:"):
            words = [w for w in line.split() if w not in names]
            out[i] = " ".join(words) + "\n"
    return "".join(out), names


def removal(root: Path = ROOT) -> dict:
    """The mechanical stage of `remove`, computed and not written: the new text of each
    edited file, the files that go, and what was taken out of each."""
    for rel in GONE:
        if not (root / rel).is_file():
            raise Unplaced(f"{rel} is not in the tree")
    builder, rows_b = without_rows((root / BUILDER).read_text(), ROWS, BUILDER)
    validator, rows_v = without_rows((root / VALIDATOR).read_text(), ROWS, VALIDATOR)
    makefile, targets = without_targets((root / MAKEFILE).read_text(), REPEAT_SCRIPT)
    for rel, text in ((BUILDER, builder), (VALIDATOR, validator)):
        ast.parse(text, filename=rel)
    return {
        "removed": list(GONE),
        "edited": {BUILDER: builder, VALIDATOR: validator, MAKEFILE: makefile},
        "taken_out": {
            BUILDER: {"rows": rows_b},
            VALIDATOR: {"rows": rows_v},
            MAKEFILE: {"targets": targets},
        },
    }


def _git(*args: str, root: Path = ROOT, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, timeout=600, check=check
    )


def tracked(root: Path = ROOT) -> list[str] | None:
    """The files of the tree as git gives them, the untracked ones it does not ignore
    among them; None where git cannot be asked."""
    try:
        got = _git("ls-files", "-z", "-co", "--exclude-standard", root=root)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if got.returncode != 0:
        return None
    return sorted({p for p in got.stdout.split("\0") if p and (root / p).is_file()})


def _kind_of_left(rel: str) -> str:
    if rel == DECISIONS:
        return "history"
    if rel.startswith("artifacts/release/"):
        return "release-record"
    if rel in GENERATED:
        return "generated"
    return "by-hand"


def left_naming(root: Path = ROOT, plan: dict | None = None, lines: bool = False):
    """Every file that names something the removal took out, after its mechanical stage,
    with what each is. With `lines`, the lines too (for `--plan`; never stored: a line
    number moves with every edit above it)."""
    plan = removal(root) if plan is None else plan
    files = tracked(root)
    if files is None:
        return None
    needles = (*NEEDLES, *plan["taken_out"][MAKEFILE]["targets"])
    out = []
    for rel in files:
        if rel in plan["removed"] or rel == REHEARSAL:
            continue  # the rehearsal's record is not counted: it is made after the package
        if rel in plan["edited"]:
            text = plan["edited"][rel]
        else:
            try:
                text = (root / rel).read_text()
            except (UnicodeDecodeError, OSError):
                continue
        hits = [
            (n, line.strip())
            for n, line in enumerate(text.splitlines(), 1)
            if any(needle in line for needle in needles)
        ]
        if not hits:
            continue
        kind = _kind_of_left(rel)
        if kind == "by-hand" and rel.endswith(".py") and "dataset_tests_profile_repeat" in text:
            kind = "loads-the-removed-script"
        row = {"path": rel, "kind": kind, "hashed_by_the_profile": rel in profile.INPUTS}
        if kind == "generated":
            row["command"] = GENERATED[rel]
        if lines:
            row["lines"] = hits
        out.append(row)
    return out


# ------------------------------------------------------------------------------ the package


def _blob(rel: str, root: Path = ROOT) -> str:
    """The git blob id of a file, computed here (no git is asked)."""
    data = (root / rel).read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # noqa: S324


def freshness_by_rule(moved: list[str], removed: list[str], written: list[str]) -> list[dict]:
    """For each record of the dataset, which of the files it reads the choice moves. The
    lists of what a record reads are scripts/dataset_records_freshness.py's; where a record
    has no list (its rule is a build or the history), the rehearsal asks its rule instead."""
    out = []
    touched = set(moved) | set(removed) | set(written)
    for key, row in fresh.RECORDS.items():
        reads = row["reads"]
        out.append(
            {
                "record": key,
                "paths": list(row["paths"]),
                "asked": row["asked"],
                "decided_by_a_list_of_files": reads is not None,
                "reads_moved": None if reads is None else sorted(set(reads) & touched),
                "record_removed": any(p in removed for p in row["paths"]),
                "record_written": any(p in written for p in row["paths"]),
            }
        )
    return out


AFTER_ANY_COMMIT = (
    "A choice is written into docs/DECISIONS.md, which is a commit of work: the release "
    "holder is made again after it and `make validate` is run at the holder, as after any "
    "commit (D148). That run holds the dataset mutation tests once, in the publisher's "
    "shares. It is the same for the three choices and is not counted below."
)

# What one invocation of scripts/dataset_tests_profile.py is. These are shapes fixed by
# the code, not measurements: the collection size is known only after pytest collects.
COST_UNIT = {
    "validator_validations_of_a_clean_build": 1,
    "dataset_test_passes": 2,
    "pass_modes": list(dec.KINDS),
    "test_files": list(profile.publish.TESTS),
    "pytest_processes": "one collection process, then `shares` shard processes side by side",
    "tests_run": "every collected test exactly once in each pass",
    "collection_size": "unknown until pytest collects; a record says what it collected",
}

ATTESTATION = {
    "checked": [
        "--decided-by is a non-empty string",
        "--decision is the number of an entry of docs/DECISIONS.md",
        "the entry names the choice and profile_one_share",
        "neither D254, this package's entry, nor its deepening entry is taken as a choice",
    ],
    "not_checked": [
        "that the named person is the owner",
        "that the owner read the package or the current plan",
        "who wrote or committed the entry",
        "any signature, key, or external attestation",
    ],
    "boundary": "a guard against an assistant applying a choice by mistake; "
    "not proof of owner assent",
}

ROLLBACK_BOUNDARIES = [
    "before the commit, `git restore` returns the listed tracked bytes and discards any "
    "other uncommitted edit to the same paths",
    "after the commit, one `git revert` is exact only if the whole choice is one commit; "
    "otherwise its commits are reverted in reverse order",
    "after a new profile is placed, reverting the removal alone leaves that newer profile "
    "in place: either the profile commit is reverted too, with whatever else it held, or "
    "the profile is timed again",
    "a rollback returns the tracked tree's bytes; it does not erase the choice or the "
    "objects from history",
]

BYTES_NOT_IN_COUNT = (
    "the decision entry",
    "edits made by hand",
    "generated files after those edits",
    "records written after the choice",
)


def cost_shape(always: int, conditional: int = 0, rollback: int = 0) -> dict:
    """The exact invocation count of a choice, in units of COST_UNIT."""
    return {
        "profiler_invocations": {
            "always": always,
            "if_the_profile_on_file_is_not_current": conditional,
            "rollback_after_a_profile_was_timed_again": rollback,
        },
        "at_most": always + conditional + rollback,
    }


def evidence_effect(inputs_moved: list[str]) -> dict:
    """What a choice does to release evidence, apart from the ordinary holder after a commit."""
    return {
        "dataset_profile_inputs_moved": inputs_moved,
        "dataset_profile": "unchanged by the choice"
        if not inputs_moved
        else "stale until timed again",
        "one_share_counts_as_release_evidence": False,
        "repeated_and_repeated_agree": "unchanged: those claims count release-evidence records",
    }


def _file_size(root: Path, rel: str) -> int | None:
    try:
        return (root / rel).stat().st_size
    except OSError:
        return None


def removal_bytes(plan: dict, root: Path) -> dict:
    """The exact byte effect of the mechanical stage, and no more."""
    before, after, known = 0, 0, True
    for rel in plan["removed"]:
        size = _file_size(root, rel)
        known &= size is not None
        before += size or 0
    for rel, text in plan["edited"].items():
        size = _file_size(root, rel)
        known &= size is not None
        before += size or 0
        after += len(text.encode())
    out = {
        "exact_for": "the mechanical stage only",
        "files_added": 0,
        "files_removed": len(plan["removed"]),
        "not_in_this_count": list(BYTES_NOT_IN_COUNT),
    }
    if known:
        out.update(
            bytes_before=before,
            bytes_after=after,
            net_bytes=after - before,
        )
    else:
        out.update(bytes_before=None, bytes_after=None, net_bytes=None)
    return out


def refresh_bytes(root: Path) -> dict:
    """What is exact about a refresh's byte effect before the run exists."""
    sizes = [_file_size(root, p) for p in (dec.PAIRED, dec.ONE_SHARE, dec.REPEAT)]
    return {
        "exact_for": "the paths as they are before the run",
        "files_added": 0,
        "files_removed": 0,
        "record_bytes_before": sum(sizes) if all(s is not None for s in sizes) else None,
        "net_bytes": "unknown until the new record and the generated page exist",
        "known_after": f"{dec.PAIRED} is exactly the bytes of {dec.ON_FILE} at that time",
        "not_in_this_count": list(BYTES_NOT_IN_COUNT),
    }


def package(root: Path = ROOT) -> dict:
    """Everything the page says. From the code and the committed text of the tree alone:
    no figure of a timing, no answer about the tree's commit."""
    plan = removal(root)
    left = left_naming(root, plan)
    refresh_paths = [dec.PAIRED, dec.ONE_SHARE, dec.REPEAT]
    restore = "git restore --source=HEAD --staged --worktree -- "
    remove_paths = [*plan["removed"], *plan["edited"]]
    hashed_moved = sorted(p for p in plan["edited"] if p in profile.INPUTS)
    choices = {
        "keep-dated": {
            "what": "keep the three files as the record of one repeat at the commits they name",
            "refused_unless": [],
            "stages": [
                {
                    "stage": "the choice",
                    "commands": [],
                    "writes": [],
                    "note": "no file moves; the tree is in this state now",
                }
            ],
            "paths": [],
            "hashed_inputs_moved": [],
            "runs_owed": [],
            "cost": cost_shape(0),
            "evidence_effect": evidence_effect([]),
            "tree_bytes": {
                "exact_for": "the choice itself",
                "files_added": 0,
                "files_removed": 0,
                "net_bytes": 0,
                "not_in_this_count": ["the decision entry"],
            },
            "freshness": freshness_by_rule([], [], []),
            "owed_by_hand": [
                f"a decision entry that says the owner chose `keep-dated` ({DECISIONS})",
                "optionally, in that entry: that `make dataset-records-status` will go on "
                "printing STALE for the record, and that this fails nothing (D242)",
            ],
            "rollback": [
                {
                    "when": "at any time",
                    "commands": [],
                    "note": "nothing was moved. A later entry may choose otherwise; the "
                    "entry that chose is not rewritten",
                }
            ],
            "leaves": "one measured run in one share, of the tests of an earlier commit; "
            "none of the tests of this tree",
        },
        "refresh": {
            "what": "time the tests of the tree in one share and read that against the "
            "record on file",
            "refused_unless": [
                "the tree is at a clean commit",
                f"{dec.ON_FILE} is current for it (D203) and holds a run without the memo",
            ],
            "stages": [
                {
                    "stage": "the profile on file, first, only if it is not current",
                    "commands": [
                        "make release-evidence-run KIND=dataset-profile   # in D202's order",
                        "make release-evidence-commit",
                    ],
                    "writes": [dec.ON_FILE],
                    "note": "not this choice's own cost: owed by D203 whether or not the "
                    "owner refreshes. Whether it is owed is asked of the tree when the "
                    "plan is printed, and is not stored",
                },
                {
                    "stage": "the run",
                    "commands": ["make dataset-tests-one-share-refresh ONE_SHARE_ARGS=--run"],
                    "writes": refresh_paths,
                    "note": "the profiler's files stay in "
                    f"{dec.SCRATCH}/ of the git directory; the three files are written only "
                    "if the new record agrees with itself, was made in one share and hashes "
                    "the files of the record on file",
                },
                {
                    "stage": "the generated page",
                    "commands": ["make dataset-tests-one-share-decision"],
                    "writes": [dec.PAGE],
                    "note": "it prints figures of the three records",
                },
            ],
            "paths": [
                {
                    "path": dec.PAIRED,
                    "action": "overwritten",
                    "with": f"{dec.ON_FILE}, byte for byte",
                    "blob_before": _blob(dec.PAIRED, root),
                },
                {
                    "path": dec.ONE_SHARE,
                    "action": "overwritten",
                    "with": "the new record",
                    "blob_before": _blob(dec.ONE_SHARE, root),
                },
                {
                    "path": dec.REPEAT,
                    "action": "overwritten",
                    "with": "what scripts/dataset_tests_profile_repeat.py gives of the two",
                    "blob_before": _blob(dec.REPEAT, root),
                },
                {
                    "path": dec.PAGE,
                    "action": "generated again",
                    "with": "make dataset-tests-one-share-decision",
                },
            ],
            "hashed_inputs_moved": [],
            "runs_owed": [
                {
                    "what": "the refresh",
                    "runs": 2,
                    "of": "the dataset tests, once with the memo and once without",
                    "shares": 1,
                    "processes": 1,
                    "limit": f"LACUNA_DATASET_TESTS_TIMEOUT={dec.REFRESH_TIMEOUT_S}",
                    "when": "always",
                },
                {
                    "what": "the profile on file",
                    "runs": 2,
                    "of": "the dataset tests, once with the memo and once without",
                    "shares": "the publisher's",
                    "processes": 1,
                    "limit": "the publisher's default",
                    "when": f"only if {dec.ON_FILE} is not current for the tree at that time",
                },
            ],
            "cost": cost_shape(1, conditional=1),
            "evidence_effect": evidence_effect([]),
            "tree_bytes": refresh_bytes(root),
            "freshness": freshness_by_rule([], [], [*refresh_paths, dec.PAGE]),
            "owed_by_hand": [
                "commit the three files after the commit the new record names",
                "the sentences that name the commits of the two records replaced, in: "
                + ", ".join(dec.BY_HAND_AFTER_A_REFRESH)
                + " (`--plan refresh` prints the lines)",
                "the builder's description of "
                f'`{ROWS[1]}` ("as it was at an earlier commit") stays as it is: changing '
                f"it moves a hashed file ({OF})",
                f"a decision entry that says the owner chose `refresh` ({DECISIONS})",
            ],
            "rollback": [
                {
                    "when": "while the tests run, or after a run that placed nothing",
                    "commands": [
                        f'rm -r "$(git rev-parse --absolute-git-dir)/{dec.SCRATCH}"',
                    ],
                    "note": "nothing in the tree was written; what the profiler left is "
                    "not a record of a pass",
                },
                {
                    "when": "after the three files are written, before the commit",
                    "commands": [restore + " ".join([*refresh_paths, dec.PAGE])],
                    "note": "the records of the earlier commits return byte for byte",
                },
                {
                    "when": "after the commit",
                    "commands": ["git revert <the commit of the three files>"],
                    "note": "a commit of work: the holder is made again. The new record "
                    "stays in the history",
                },
            ],
            "leaves": "one measured run in one share of the tests of that tree, beside a "
            "copy of the profile of the same files; the records of the earlier commits "
            "are in the history alone; stale again with the next hashed file that moves",
        },
        "remove": {
            "what": "take the repeat out of the tree",
            "refused_unless": ["the tree is at a clean commit"],
            "stages": [
                {
                    "stage": "the mechanical stage",
                    "commands": [
                        f"uv run python {SELF} --apply remove --decided-by NAME --decision D000"
                    ],
                    "writes": remove_paths,
                    "note": "the files, the rows of the two tables and the Makefile "
                    "targets. The tree does not pass its tests after this stage alone",
                },
                {
                    "stage": "by hand",
                    "commands": [],
                    "writes": None
                    if left is None
                    else [
                        r["path"]
                        for r in left
                        if r["kind"] in ("by-hand", "loads-the-removed-script")
                    ],
                    "note": "every line that names what is gone (`--plan remove` prints "
                    "them); the scripts of the generated files among them",
                },
                {
                    "stage": "the generated files",
                    "commands": sorted(
                        {r["command"] for r in (left or []) if r["kind"] == "generated"}
                    ),
                    "writes": None
                    if left is None
                    else [r["path"] for r in left if r["kind"] == "generated"],
                    "note": "after their scripts are edited; a script whose subject is "
                    "gone goes with its file",
                },
                {
                    "stage": "the records that follow",
                    "commands": [
                        "make dataset-records-status DATASET_RECORDS_ARGS=--plan",
                        "make release-evidence-run KIND=dataset-profile   # in D202's order",
                        "make dataset-card-dry-run   # if the status says the build moved",
                    ],
                    "writes": [dec.ON_FILE],
                    "note": "the profile on file is stale by D203 once a hashed file "
                    "moved, and is timed again at the final tree",
                },
            ],
            "paths": [
                *(
                    {"path": p, "action": "removed", "blob_before": _blob(p, root)}
                    for p in plan["removed"]
                ),
                *(
                    {
                        "path": p,
                        "action": "edited",
                        "taken_out": plan["taken_out"][p],
                        "hashed_by_the_profile": p in profile.INPUTS,
                    }
                    for p in plan["edited"]
                ),
            ],
            "left_naming": left,
            "hashed_inputs_moved": hashed_moved,
            "runs_owed": [
                {
                    "what": "the profile on file",
                    "runs": 2,
                    "of": "the dataset tests, once with the memo and once without",
                    "shares": "the publisher's",
                    "processes": 1,
                    "limit": "the publisher's default",
                    "when": "always: " + ", ".join(hashed_moved) + " are hashed by it"
                    if hashed_moved
                    else "only if it is not current for the tree at that time",
                }
            ],
            "cost": cost_shape(1, rollback=1),
            "evidence_effect": evidence_effect(hashed_moved),
            "tree_bytes": removal_bytes(plan, root),
            "freshness": freshness_by_rule(list(plan["edited"]), plan["removed"], []),
            "owed_by_hand": [
                "the lines of the files under `left_naming` that are by hand or load the "
                "removed script",
                "scripts/dataset_records_freshness.py: its rows `one-share` and `repeat`, "
                "which judge files that are gone",
                f"{OF}'s script, page, targets and tests, whose subject is gone, and this "
                "script's with them",
                f"a decision entry that says the owner chose `remove` ({DECISIONS})",
            ],
            "rollback": [
                {
                    "when": "after the mechanical stage, before the commit",
                    "commands": [restore + " ".join(remove_paths)],
                    "note": "the removed files return byte for byte",
                },
                {
                    "when": "after the commit, before the profile is timed again",
                    "commands": ["git revert <the commit of the removal>"],
                    "note": "the hashed files return to their bytes, so a profile that was "
                    "current before the removal is current again (the rehearsal asks)",
                },
                {
                    "when": "after the profile was timed again at the tree without the repeat",
                    "commands": [
                        "git revert <the commit of the removal>",
                        "make release-evidence-run KIND=dataset-profile   # in D202's order",
                    ],
                    "note": "the revert moves the hashed files again: the new profile is "
                    "stale and the runs are owed a second time",
                },
            ],
            "leaves": "no measured run in one share and no repeat of the profile; D220 and "
            "D225 point at files of the history",
        },
    }
    return {
        "decision": DECISION,
        "deepened_by": DEEPENED,
        "of": OF,
        "written_by": SELF,
        "about": "The three choices of "
        f"{OF} for the one-share record of the dataset tests, each as a package: the paths "
        "it moves, what it leaves naming the record, which records read a moved path, the "
        "runs of the dataset tests it owes (counts, not seconds), and how it is taken "
        "back. Post hoc. Written by a script an AI assistant wrote. The owner has not "
        "chosen and nothing here chooses.",
        "holds_no": [
            f"figure of {dec.ON_FILE}",
            "answer about the commit of the tree (D203)",
            "seconds: `--plan` prints what the records measured",
        ],
        "after_any_commit": AFTER_ANY_COMMIT,
        "cost_unit": COST_UNIT,
        "owner_attestation": ATTESTATION,
        "rollback_boundaries": ROLLBACK_BOUNDARIES,
        "evidence_boundary": "The one-share pair is not a kind D202 counts; effects below "
        "are through the hashed inputs of the dataset profile, not through `repeated`",
        "kinds_of_left": KINDS_OF_LEFT,
        "choices": choices,
    }


def text_of(body: dict) -> str:
    # Compact because the tracked tree is at its byte limit; the page is the reading.
    return json.dumps(body, sort_keys=True, separators=(",", ":")) + "\n"


def digest(body: dict) -> str:
    return hashlib.sha256(text_of(body).encode()).hexdigest()


# --------------------------------------------------------------------------------- the page


def _ticks(paths) -> str:
    return ", ".join(f"`{p}`" for p in paths) if paths else "none"


def _freshness_lines(rows: list[dict]) -> list[str]:
    out = []
    for r in rows:
        moved = _ticks(r["reads_moved"]) if r["reads_moved"] else "no"
        if not r["decided_by_a_list_of_files"]:
            moved = "not decided by a list of files"
        itself = (
            "removed" if r["record_removed"] else "written" if r["record_written"] else "untouched"
        )
        if r["reads_moved"] or r["record_removed"] or r["record_written"]:
            out.append(f"  - `{r['record']}`: reads moved {moved}; the record is {itself}")
    return out or ["  - every record reads no moved path and is untouched"]


def _cost_line(c: dict) -> str:
    n = c["cost"]["profiler_invocations"]
    return (
        f"profiler invocations: {n['always']} always, "
        f"+{n['if_the_profile_on_file_is_not_current']} if the profile on file is stale, "
        f"+{n['rollback_after_a_profile_was_timed_again']} on the costliest rollback path; "
        f"at most {c['cost']['at_most']}"
    )


def _bytes_line(c: dict) -> str:
    b = c["tree_bytes"]
    if b.get("net_bytes") == 0 and b.get("files_added") == 0:
        return (
            "the choice itself adds and removes no file and no byte; "
            "the decision entry is not counted"
        )
    if isinstance(b.get("net_bytes"), int):
        return (
            f"the affected paths total exactly {b['bytes_before']} bytes before and "
            f"{b['bytes_after']} after the mechanical stage, net {b['net_bytes']}; "
            + ", ".join(b["not_in_this_count"])
            + " are not counted"
        )
    if "record_bytes_before" in b:
        return (
            f"no file is added or removed; the three records are {b['record_bytes_before']} "
            f"bytes before, and the net is {b['net_bytes']}"
        )
    return "the byte effect is not exact before the choice is made"


def _evidence_line(c: dict) -> str:
    e = c["evidence_effect"]
    moved = _ticks(e["dataset_profile_inputs_moved"])
    return (
        f"dataset-profile inputs moved: {moved}; the profile is {e['dataset_profile']}"
    )


def page(body: dict) -> str:
    lines = [
        "# The one-share record of the dataset tests: each choice as a package",
        "",
        f"<!-- Generated by {SELF} (`make dataset-tests-one-share-execution`). "
        "Do not edit by hand. -->",
        "",
        f"Post hoc ({body['decision']}, deepened in {body['deepened_by']}, on {body['of']}'s "
        "choices). Written by a script an AI "
        "assistant wrote; the owner has not chosen, and nothing on this page chooses. No "
        "result, estimator, table or sentence of the paper is touched by any choice: these "
        "are records about how long the dataset's own checks take.",
        "",
        f"`{dec.PAGE}` gives the choices and the figures of the records. This page gives what "
        "can be checked before one is taken: the paths, what a removal leaves, which records "
        "read a moved path, the runs owed, and the rollback. It holds no figure of "
        f"`{dec.ON_FILE}`, no seconds and no answer about the tree's commit, so a new timing "
        "placed in D202's order does not move it. For what holds at the tree in front of "
        "you, and for what the records measured of each run owed:",
        "",
        "```",
        "make dataset-tests-one-share-plan ONE_SHARE_CHOICE=keep-dated",
        "make dataset-tests-one-share-plan ONE_SHARE_CHOICE=refresh",
        "make dataset-tests-one-share-plan ONE_SHARE_CHOICE=remove",
        "```",
        "",
        "`make dataset-tests-one-share-rehearsal` runs the three in a clone inside the git "
        "directory with the profiler replaced by a function that writes a file, takes each "
        f"back twice and compares every byte; its record is `{REHEARSAL}`, a dated record of "
        "the commit it names. `make dataset-tests-one-share-rehearsal-status` says whether "
        "that record is of the package on this page. The rehearsal runs no dataset test and "
        "measures nothing about one.",
        "",
        body["after_any_commit"],
        "",
        "## Cost unit, tree bytes, evidence and attestation",
        "",
        "One profiler invocation is exactly "
        f"{COST_UNIT['validator_validations_of_a_clean_build']} validation of a clean build and "
        f"{COST_UNIT['dataset_test_passes']} full passes of {_ticks(COST_UNIT['test_files'])} "
        f"({', '.join(COST_UNIT['pass_modes'])}). Each pass collects once in one pytest process, "
        "then runs every collected test exactly once in `shares` shard processes side by side; "
        "the collection size is known only after collection. Seconds are measurements, "
        "never forecasts.",
        "",
        body["evidence_boundary"]
        + "; repeated and repeated-agree do not count it. `dry-run` and `release` have no "
        "list of files they read and are untouched except as the ordinary holder after a "
        "commit. Byte counts below are exact only for the stage they name; the decision entry, "
        "edits by hand, generated files after them and records written after the choice "
        "are not in them. "
        "The live byte count and headroom are printed by `--plan` and are not stored here.",
        "",
        "Owner-attestation boundary: the script checks only that "
        + "; ".join(ATTESTATION["checked"])
        + ". It cannot check "
        + "; ".join(ATTESTATION["not_checked"])
        + ". It is "
        + ATTESTATION["boundary"]
        + ".",
        "",
        "Rollback boundaries:",
        *[f"- {x}." for x in ROLLBACK_BOUNDARIES],
        "",
    ]
    for name in CHOICES:
        c = body["choices"][name]
        lines += [f"## `{name}`: {c['what']}", ""]
        lines.append(
            "- Refused, with nothing done, unless: "
            + ("; ".join(c["refused_unless"]) if c["refused_unless"] else "never refused")
            + "."
        )
        lines.append("- Stages:")
        for n, s in enumerate(c["stages"], 1):
            lines.append(f"  {n}. **{s['stage']}.** {s['note']}.")
            lines += [f"     - `{cmd}`" for cmd in s["commands"]]
        if name == "remove":
            lines.append("- Exactly what the mechanical stage moves:")
            for p in c["paths"]:
                if p["action"] == "removed":
                    lines.append(f"  - `{p['path']}` removed (blob `{p['blob_before'][:12]}`)")
                else:
                    out = p["taken_out"]
                    what = (
                        "rows " + _ticks(out["rows"])
                        if "rows" in out
                        else "targets " + _ticks(out["targets"])
                    )
                    lines.append(
                        f"  - `{p['path']}` edited: {what} taken out"
                        + (
                            "; a file the profile holds a hash of"
                            if p["hashed_by_the_profile"]
                            else ""
                        )
                    )
            left = c["left_naming"]
            if left is None:
                lines.append("- What still names what is gone: git cannot be asked in this copy.")
            else:
                lines.append(
                    f"- What still names what is gone after that stage: {len(left)} files."
                )
                for kind, words in body["kinds_of_left"].items():
                    rows = [r for r in left if r["kind"] == kind]
                    if rows:
                        lines.append(
                            f"  - {words} ({len(rows)}): " + _ticks(r["path"] for r in rows)
                        )
        elif c["paths"]:
            lines.append("- Exactly what moves:")
            for p in c["paths"]:
                was = f" (now blob `{p['blob_before'][:12]}`)" if "blob_before" in p else ""
                lines.append(f"  - `{p['path']}` {p['action']}: {p['with']}{was}")
        else:
            lines.append("- Exactly what moves: nothing.")
        lines.append(
            "- Files the profile holds a hash of that move: "
            + _ticks(c["hashed_inputs_moved"])
            + "."
        )
        if c["runs_owed"]:
            lines.append("- Runs of the dataset tests owed (a count; seconds are not stored):")
            for r in c["runs_owed"]:
                lines.append(
                    f"  - {r['what']}: {r['runs']} runs ({r['of']}), in "
                    f"{r['shares'] if r['shares'] != 1 else 'one'} share"
                    f"{'' if r['shares'] == 1 else 's'}, {r['processes']} profiler "
                    "invocation at a time, "
                    f"limit {r['limit']}; {r['when']}."
                )
        else:
            lines.append("- Runs of the dataset tests owed: none.")
        lines.append("- Exact cost shape: " + _cost_line(c) + ".")
        lines.append("- Tree bytes: " + _bytes_line(c) + ".")
        lines.append("- Evidence effect: " + _evidence_line(c) + ".")
        lines.append("- Dataset records touched (the JSON record holds the whole table):")
        lines += _freshness_lines(c["freshness"])
        lines += ["- Owed by hand:"]
        lines += [f"  - {o}" for o in c["owed_by_hand"]]
        lines.append("- Taken back:")
        for r in c["rollback"]:
            lines.append(f"  - **{r['when']}.** {r['note']}.")
            lines += [f"    - `{cmd}`" for cmd in r["commands"]]
        lines += [f"- What the tree then holds: {c['leaves']}.", ""]
    lines += [
        "## What this page does not say",
        "",
        "- Which choice is right. `" + dec.PAGE + "` ends with an AI assistant's reading, "
        "which the owner has not read.",
        "- How long a run takes. The records say what they measured, on one shared machine "
        "at the load each gives; `--plan` prints that and forecasts nothing.",
        "- That a refresh or a removal was ever made on this repository. Neither was. The "
        "rehearsal replaces the profiler, and a first real run may find what it does not.",
        "- That the lists of what a record reads are complete: they are the status script's "
        "own (D242), and for the dry-run record and the release records there is no list.",
        "",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------------- what holds now


def tree_pressure(root: Path = ROOT) -> dict | None:
    """The byte count `scripts/hygiene.py` uses, computed now and never stored."""
    try:
        files = hygiene.git_files(root)
    except (OSError, subprocess.SubprocessError):
        return None
    total = sum((root / rel).stat().st_size for rel in files if (root / rel).is_file())
    return {
        "tracked_bytes": total,
        "limit": hygiene.MAX_TREE_BYTES,
        "headroom": hygiene.MAX_TREE_BYTES - total,
    }


def _run_line(name: str, about: dict) -> list[str]:
    out = []
    for kind in dec.KINDS:
        run = about["runs"][kind]
        if not run:
            out.append(f"    {name}, {kind}: not run")
            continue
        out.append(
            f"    {name}, {kind}: {run['cpu_s']} processor s, {run['wall_s']} wall s, "
            f"{run['collected']} tests in {run['shards']} share(s), one-minute load "
            f"{run['load_average_1m_at_start']} at the start on {about['cpus']} processors, "
            f"inside the publisher's default limit: "
            f"{'yes' if run['finished_inside_default_timeout'] else 'no'}"
        )
    collected = [r["collected"] for r in about["runs"].values() if r]
    if collected:
        out.append(
            f"    {name}: exactly {sum(collected)} collected-test rows over "
            f"{len(collected)} passes, plus one validation of a clean build"
        )
    return out


def plan_said(choice: str, root: Path = ROOT) -> list[str]:
    """One choice at this tree. Computed, never stored."""
    body = package(root)
    c = body["choices"][choice]
    out = [f"one-share: the package of `{choice}` ({DECISION}); nothing is run or written"]
    pressure = tree_pressure(root)
    if pressure is None:
        out.append("  tree bytes now: git cannot be asked")
    else:
        out.append(
            "  tree bytes now: "
            f"{pressure['tracked_bytes']} tracked of {pressure['limit']}; "
            f"headroom {pressure['headroom']} bytes (the decision entry is not in any count below)"
        )
    out.append("  exact cost shape: " + _cost_line(c))
    out.append("  tree bytes: " + _bytes_line(c))
    out.append("  evidence effect: " + _evidence_line(c))
    out.append(
        "  owner-attestation boundary: "
        + ATTESTATION["boundary"]
        + "; not checked: "
        + "; ".join(ATTESTATION["not_checked"])
    )
    if choice == "refresh":
        refused = dec.preflight(root)
        for line in refused:
            out.append(f"  it would be refused now: {line}")
        if not refused:
            out.append("  it would not be refused now")
    if choice == "remove":
        dirty = _git("status", "--porcelain", root=root).stdout.strip()
        out.append(
            "  it would be refused now: the tree is not at a clean commit"
            if dirty
            else "  it would not be refused now (with --decided-by and a --decision entry)"
        )
    for n, s in enumerate(c["stages"], 1):
        out.append(f"  stage {n}, {s['stage']}: {s['note']}")
        out += [f"      $ {cmd}" for cmd in s["commands"]]
    if choice == "remove":
        for row in left_naming(root, lines=True) or []:
            out.append(f"  left naming what is gone: {row['path']} ({row['kind']})")
            if row["kind"] in ("by-hand", "loads-the-removed-script"):
                out += [f"      {row['path']}:{n}: {line[:140]}" for n, line in row["lines"]]
    if choice == "refresh":
        one, paired = (dec.about(r, root) for r in (dec.ONE_SHARE, dec.PAIRED))
        commits = sorted({str(one["commit"]), str(paired["commit"])})
        for rel in dec.BY_HAND_AFTER_A_REFRESH:
            for n, line in enumerate((root / rel).read_text().splitlines(), 1):
                if any(commit in line for commit in commits):
                    out.append(
                        "  a line that holds a commit of the two records (read it: some "
                        f"are of other runs at that commit): {rel}:{n}: {line.strip()[:140]}"
                    )
    for r in c["runs_owed"]:
        out.append(f"  owed: {r['what']}: {r['runs']} runs in {r['shares']} share(s); {r['when']}")
    if c["runs_owed"]:
        out.append(
            "  what the records on file measured of such runs (not a forecast; wall seconds "
            "are of one shared machine at the load given):"
        )
        out += _run_line(
            f"{dec.ON_FILE} of {dec.about(dec.ON_FILE, root)['commit']}",
            dec.about(dec.ON_FILE, root),
        )
        if choice == "refresh":
            out += _run_line(
                f"{dec.ONE_SHARE} of {dec.about(dec.ONE_SHARE, root)['commit']}",
                dec.about(dec.ONE_SHARE, root),
            )
    else:
        out.append("  owed: no run of the dataset tests")
    for r in c["rollback"]:
        out.append(f"  taken back {r['when']}: {r['note']}")
        out += [f"      $ {cmd}" for cmd in r["commands"]]
    out.append(f"  {body['after_any_commit']}")
    return out


# --------------------------------------------------------------------------------- apply


def decision_problems(choice: str, decision: str | None, by: str | None, root: Path = ROOT):
    """Why a choice is not applied; empty if it may be. An entry that decides nothing
    (D254, this one) is not a choice."""
    found = []
    if not (isinstance(by, str) and by.strip()):
        found.append("--decided-by is not given: a choice is the owner's")
    if not decision or not re.fullmatch(r"D[0-9]{3,}", decision):
        return [*found, "--decision is not the number of an entry (D000)"]
    if decision in (OF, DECISION, DEEPENED):
        return [*found, f"{decision} decides nothing: it lays the choices out"]
    text = (root / DECISIONS).read_text()
    m = re.search(rf"^\*\*{decision}\. .*$", text, flags=re.M)
    if not m:
        return [*found, f"{DECISIONS} has no entry {decision}"]
    end = re.search(r"^\*\*D[0-9]{3,}\. ", text[m.end() :], flags=re.M)
    entry = text[m.start() : m.end() + (end.start() if end else len(text))]
    if f"`{choice}`" not in entry or NEEDLES[0] not in entry:
        found.append(
            f"the entry {decision} does not name `{choice}` and the record "
            f"({NEEDLES[0]}): it is not a choice of this question"
        )
    return found


def write_removal(root: Path = ROOT) -> dict:
    """The mechanical stage of `remove`, written. The caller has asked whether it may be."""
    plan = removal(root)
    for rel in plan["removed"]:
        (root / rel).unlink()
    for rel, text in plan["edited"].items():
        (root / rel).write_text(text)
    return plan


def apply(choice: str, decision: str | None, by: str | None, extra: list[str]) -> int:
    refused = decision_problems(choice, decision, by)
    if choice == "remove" and _git("status", "--porcelain").stdout.strip():
        refused.append("the tree is not at a clean commit")
    if refused:
        for line in refused:
            print(f"one-share: refused, nothing was done: {line}")
        return REFUSED_EXIT
    if choice == "keep-dated":
        print(f"one-share: `keep-dated` under {decision}, by {by}: no file moves")
        return 0
    if choice == "refresh":
        return dec.refresh(extra, True)
    plan = write_removal()
    print(f"one-share: `remove` under {decision}, by {by}: the mechanical stage is written")
    for rel in [*plan["removed"], *plan["edited"]]:
        print(f"one-share:   {rel}")
    print("one-share: the tree does not pass its tests now; what is owed:")
    for line in plan_said("remove"):
        if "left naming" in line or line.startswith("      "):
            print(line)
    return 0


# ----------------------------------------------------------------------------- rehearsal

_STAND_IN_PROFILE = r"""
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
import build_dataset, dataset_tests_profile as p
path = Path("artifacts/dataset_tests/profile.json")
body = json.loads(path.read_text())
commit = build_dataset.git_commit()
assert not commit.endswith("-dirty") and commit != "unknown", commit
body["commit"] = body["commit_at_start"] = commit
body["inputs"] = p.input_hashes()
path.write_text(json.dumps(body, indent=1) + "\n")
"""

_STAND_IN_REFRESH = r"""
import copy, json, subprocess, sys
from pathlib import Path
sys.path.insert(0, "scripts")
import build_dataset, profile_one_share_decision as dec
body = json.loads(Path(dec.ON_FILE).read_text())
def stand_in(argv, cwd, env, check):
    out = copy.deepcopy(body)
    out["commit"] = out["commit_at_start"] = build_dataset.git_commit()
    for run in out["runs"].values():
        run["shards"] = 1
        run["per_shard"] = [{**run["per_shard"][0], "tests": run["collected"]}]
        run["quiet"] = dec.profile.quietness(run, out["quiet_rule"]["max_wall_over_cpu"])
    Path(argv[argv.index("--out") + 1]).write_text(json.dumps(out, indent=1) + "\n")
    return subprocess.CompletedProcess(argv, 0)
raise SystemExit(dec.refresh([], True, run=stand_in))
"""

STAND_INS = (
    "In the clone alone. `artifacts/dataset_tests/profile.json` is written again with the "
    "clone's commit and the hashes of the clone's files, its figures copied from the record "
    "on file: a refresh is refused unless the profile is current, and timing the tests is "
    "what this rehearsal does not do. The profiler of the refresh is replaced by a function "
    "that writes that record with its shares as one. Neither is a measurement; no figure of "
    "either is in this record."
)


class Clone:
    """A clone of HEAD where a choice can be made and taken back. Nothing leaves it."""

    def __init__(self, path: Path, source: Path = ROOT):
        self.path = path
        _git("clone", "--quiet", "--shared", str(source), str(path), root=source, check=True)
        for key, value in (
            ("user.email", "rehearsal@example.invalid"),
            ("user.name", "rehearsal"),
            ("commit.gpgsign", "false"),
            ("core.hooksPath", "/dev/null"),
        ):
            self.git("config", key, value)
        self.env = {
            **os.environ,
            "PYTHONPATH": str(path / "src"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }

    def git(self, *args: str) -> str:
        return _git(*args, root=self.path, check=True).stdout

    def py(self, *argv: str, timeout: int = 900) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, *argv],
            cwd=self.path,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def dirty(self) -> list[str]:
        """The paths `git status` gives, each once, a removed file as its path."""
        out = self.git("status", "--porcelain", "-z", "--untracked-files=all")
        return sorted({entry[3:] for entry in out.split("\0") if entry})

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "--quiet", "--no-verify", "-m", message)
        return self.head()

    def same_tree(self, a: str, b: str = "HEAD") -> bool:
        return _git("diff", "--quiet", a, b, root=self.path).returncode == 0

    def verdicts(self) -> dict:
        """What the clone's own status script says of each record, by each record's rule."""
        got = self.py("scripts/dataset_records_freshness.py", "--json")
        if got.returncode != 0:
            tail = (got.stderr or got.stdout).strip().splitlines()[-1:]
            return {"status_script_exit": got.returncode, "said": tail, "records": None}
        body = json.loads(got.stdout)
        return {
            "status_script_exit": 0,
            "records": {r["record"]: r["verdict"] for r in body["records"]},
            "profile_moved": [
                m["path"]
                for r in body["records"]
                if r["record"] == "profile"
                for m in r.get("moved") or []
            ],
        }

    def failing(self, files: list[str]) -> dict:
        """The tests of `files` that do not pass in the clone, a file at a time."""
        out = {}
        for rel in files:
            if not (self.path / rel).is_file():
                out[rel] = ["the file is gone"]
                continue
            got = self.py("-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rfE", rel)
            bad = sorted(
                line.split(" - ")[0].split(" ", 1)[1]
                for line in got.stdout.splitlines()
                if line.startswith(("FAILED ", "ERROR "))
            )
            if got.returncode not in (0, 1) and not bad:
                bad = [f"pytest ended with {got.returncode}"]
            out[rel] = bad
        return out


def _overlay(clone: Clone, source: Path) -> bool:
    """Make the clone's tree the working copy's, as a commit of its own. True if the
    working copy differed from HEAD."""
    files = set(tracked(source) or [])
    there = set(clone.git("ls-files", "-z").split("\0")) - {""}
    for rel in sorted(there - files):
        (clone.path / rel).unlink()
    for rel in sorted(files):
        dst = clone.path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / rel, dst)
    if not clone.dirty():
        return False
    clone.commit("rehearsal: the working copy as it is")
    return True


def tests_that_name(root: Path = ROOT) -> list[str]:
    """The test files that name the record, the dataset tests themselves and this
    script's own test (which would rehearse again) left out."""
    out = []
    for rel in tracked(root) or []:
        if not (rel.startswith("tests/test_") and rel.endswith(".py")):
            continue
        if rel in profile.INPUTS or rel == OWN_TEST:
            continue
        if any(n in (root / rel).read_text() for n in NEEDLES):
            out.append(rel)
    return out


def _stage(clone: Clone, base: str, expected: list[str], make, measure: bool, tests) -> dict:
    """One choice: made, held to the package's paths, taken back before the commit, made
    again, committed, asked, taken back with a revert."""
    got: dict = {"holds": {}}
    holds = got["holds"]
    clone.git("checkout", "--quiet", "-B", "rehearsal", base)
    made = make()
    got["made"] = made
    changed = clone.dirty()
    got["paths_changed"] = changed
    holds["the paths changed are the package's, no more and no fewer"] = changed == sorted(expected)
    if changed:
        clone.git("restore", "--source=HEAD", "--staged", "--worktree", "--", *changed)
        holds["taken back before the commit: the working copy is clean and is the base"] = (
            not clone.dirty() and clone.same_tree(base)
        )
        make()
        holds["made again: the same paths"] = clone.dirty() == changed
        commit = clone.commit("rehearsal: the choice")
    else:
        commit = base
    if measure:
        got["verdicts_after"] = clone.verdicts()
    if tests is not None:
        got["tests_not_passing_after"] = clone.failing(tests)
    got["checks_after"] = {}
    for name, argv in (
        (
            f"{OF}'s page is what the tree gives",
            ("scripts/profile_one_share_decision.py", "--check"),
        ),
        ("the comparison is what its records give", (REPEAT_SCRIPT, "--check")),
    ):
        if (clone.path / argv[0]).is_file():
            got["checks_after"][name] = clone.py(*argv).returncode == 0
        else:
            got["checks_after"][name] = None
    if commit != base:
        clone.git("revert", "--no-edit", "HEAD")
        holds["taken back after the commit (git revert): every byte of the tree is the base's"] = (
            clone.same_tree(base) and not clone.dirty()
        )
        if measure:
            got["verdicts_after_revert"] = clone.verdicts()
    return got


def rehearse(
    source: Path = ROOT,
    scratch: Path | None = None,
    measure: bool = True,
    run_tests: bool = True,
    keep: bool = False,
) -> dict:
    """Every choice in a clone. `measure` asks the clone's status script after each
    (a build each time, seconds); `run_tests` runs the test files that name the record."""
    if scratch is None:
        top = Path(_git("rev-parse", "--absolute-git-dir", root=source, check=True).stdout.strip())
        scratch = top / SCRATCH / str(os.getpid())
    scratch.parent.mkdir(parents=True, exist_ok=True)
    if scratch.exists():
        shutil.rmtree(scratch)
    head = _git("rev-parse", "HEAD", root=source, check=True).stdout.strip()
    clone = Clone(scratch, source)
    try:
        dirty = _overlay(clone, source)
        base0 = clone.head()
        pkg = package(clone.path)
        out: dict = {
            "decision": DECISION,
            "written_by": SELF,
            "commit": head,
            "working_copy_differed_from_the_commit": dirty,
            "package_sha256": digest(pkg),
            "stand_ins": STAND_INS,
            "measured": measure,
            "tests_run": run_tests,
            "choices": {},
        }
        tests = tests_that_name(clone.path) if run_tests else None
        if measure:
            out["verdicts_of_the_tree_as_it_is"] = clone.verdicts()
        # the stand-in profile, current for the clone, and the generated files that read it
        done = clone.py("-c", _STAND_IN_PROFILE)
        if done.returncode != 0:
            raise RuntimeError(f"the stand-in profile was not written: {done.stderr[-400:]}")
        base1 = clone.commit("rehearsal: a stand-in profile, not a measurement")
        clone.py("scripts/dataset_records_freshness.py", "--refresh-light")
        clone.py("scripts/profile_one_share_decision.py")
        if clone.dirty():
            base1 = clone.commit("rehearsal: the generated files that read the stand-in")
        if measure:
            out["verdicts_with_the_stand_in_profile"] = clone.verdicts()
        if tests is not None:
            out["tests_not_passing_before"] = clone.failing(tests)

        def keep_dated():
            return {"ran": None}

        def refresh():
            got = clone.py("-c", _STAND_IN_REFRESH)
            return {
                "ran": "profile_one_share_decision.refresh, the profiler replaced",
                "exit": got.returncode,
                "said_last": got.stdout.strip().splitlines()[-1:] if got.stdout else [],
            }

        def remove():
            plan = write_removal(clone.path)
            return {"ran": "write_removal", "taken_out": plan["taken_out"]}

        ch = pkg["choices"]
        out["choices"]["keep-dated"] = _stage(clone, base1, [], keep_dated, measure, tests)
        out["choices"]["refresh"] = _stage(
            clone,
            base1,
            [p["path"] for p in ch["refresh"]["paths"] if p["action"] == "overwritten"],
            refresh,
            measure,
            tests,
        )
        r = out["choices"]["refresh"]
        r["holds"]["the refresh's own preflight let it run and it placed a record (exit 0)"] = (
            r["made"]["exit"] == 0
        )
        out["choices"]["remove"] = _stage(
            clone, base1, [p["path"] for p in ch["remove"]["paths"]], remove, measure, tests
        )
        if tests is not None:
            before = out["tests_not_passing_before"]
            for c in out["choices"].values():
                after = c.pop("tests_not_passing_after")
                c["tests_that_stop_passing"] = {
                    rel: sorted(set(bad) - set(before.get(rel, [])))
                    for rel, bad in after.items()
                    if set(bad) - set(before.get(rel, []))
                }
        if measure:
            with_stand_in = out["verdicts_with_the_stand_in_profile"]
            for name, c in out["choices"].items():
                if "verdicts_after_revert" in c:
                    c["holds"][
                        "after the revert every record has the verdict it had before the choice"
                    ] = c["verdicts_after_revert"] == with_stand_in
                if name == "keep-dated":
                    c["holds"]["no verdict moved"] = c["verdicts_after"] == with_stand_in
        out["every_check_held"] = all(
            v for c in out["choices"].values() for v in c["holds"].values()
        )
        out["clone_at_the_start_is_the_commit"] = (not dirty) and base0 == head
        return out
    finally:
        if not keep:
            shutil.rmtree(scratch, ignore_errors=True)


def rehearsal_said(body: dict) -> list[str]:
    out = [
        f"one-share: rehearsed at {body['commit'][:7]}"
        + (
            " with the working copy's changes"
            if body["working_copy_differed_from_the_commit"]
            else ""
        )
        + "; no dataset test was run and nothing was measured of one"
    ]
    for name, c in body["choices"].items():
        out.append(f"one-share: `{name}`: {len(c['paths_changed'])} paths changed")
        for what, held in c["holds"].items():
            out.append(f"one-share:   {'held' if held else 'NOT HELD'}: {what}")
        if c["made"].get("exit"):
            out.append(
                f"one-share:   it ended with {c['made']['exit']}: "
                + " ".join(c["made"]["said_last"])[:300]
            )
        after = c.get("verdicts_after")
        if after:
            if after["records"] is None:
                out.append(
                    f"one-share:   the status script ended with {after['status_script_exit']} "
                    f"after the choice: {' '.join(after['said'])[:160]}"
                )
            else:
                out.append(
                    "one-share:   after it: "
                    + ", ".join(f"{k} {v}" for k, v in after["records"].items())
                )
        for rel, bad in (c.get("tests_that_stop_passing") or {}).items():
            out.append(f"one-share:   stops passing: {rel}: {len(bad)}")
        for what, ok in c["checks_after"].items():
            word = "gone" if ok is None else ("yes" if ok else "no")
            out.append(f"one-share:   after it, {what}: {word}")
    out.append(
        "one-share: every check held"
        if body["every_check_held"]
        else "one-share: a check did NOT hold"
    )
    return out


def rehearsal_problems(body: dict) -> list[str]:
    """Why the rehearsal on file contradicts itself; empty if it does not. Whether it is
    of this tree is another question (`rehearsal_status`)."""
    found = []
    if body.get("decision") != DECISION or body.get("written_by") != SELF:
        found.append("it is not this script's record")
    if not re.fullmatch(r"[0-9a-f]{40}", str(body.get("commit", ""))):
        found.append("it names no commit by its 40 characters")
    if body.get("working_copy_differed_from_the_commit") is not False:
        found.append("it is of a working copy that differed from its commit")
    choices = body.get("choices") or {}
    if tuple(choices) != CHOICES:
        found.append("it does not hold the three choices in order")
    held = [v for c in choices.values() for v in (c.get("holds") or {}).values()]
    if body.get("every_check_held") != (bool(held) and all(held)):
        found.append("every_check_held is not what its checks give")
    return found


def rehearsal_status(root: Path = ROOT) -> tuple[int, list[str]]:
    path = root / REHEARSAL
    if not path.is_file():
        return 1, [f"one-share: no rehearsal is on file ({REHEARSAL})"]
    body = json.loads(path.read_text())
    problems = rehearsal_problems(body)
    if problems:
        return 1, [f"one-share: the rehearsal on file contradicts itself: {p}" for p in problems]
    same = body["package_sha256"] == digest(package(root))
    out = [
        f"one-share: the rehearsal on file is of {body['commit'][:7]}; every check held: "
        f"{'yes' if body['every_check_held'] else 'NO'}",
        "one-share: it is a rehearsal of the package this tree gives"
        if same
        else "one-share: it is a rehearsal of ANOTHER package than this tree gives: a path, a "
        "row or a file that names the record has moved since; "
        "`make dataset-tests-one-share-rehearsal` at a clean commit makes it again",
    ]
    return (0 if same else 4), out


# -------------------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--check", action="store_true", help="write nothing; fail if stale")
    ap.add_argument("--json", action="store_true", help="print the package and write nothing")
    ap.add_argument("--plan", choices=CHOICES, help="one choice at this tree; runs nothing")
    ap.add_argument("--rehearse", action="store_true", help="every choice in a clone of HEAD")
    ap.add_argument(
        "--no-measure",
        action="store_true",
        help="with --rehearse: do not ask the status script or run tests in the clone; "
        "nothing is written to the tree",
    )
    ap.add_argument("--keep-clone", action="store_true", help="with --rehearse: leave the clone")
    ap.add_argument("--rehearsal-status", action="store_true")
    ap.add_argument("--apply", choices=CHOICES, help="the owner's: make a choice")
    ap.add_argument("--decided-by", help="with --apply: who chose")
    ap.add_argument("--decision", help="with --apply: the entry that says so (D000)")
    ap.add_argument("profiler_args", nargs="*", help="with --apply refresh, after `--`")
    args = ap.parse_args(argv)
    if args.profiler_args and args.apply != "refresh":
        ap.error("arguments for the profiler need --apply refresh")
    if args.apply:
        return apply(args.apply, args.decision, args.decided_by, args.profiler_args)
    if args.plan:
        print("\n".join(plan_said(args.plan)))
        return 0
    if args.rehearsal_status:
        rc, said = rehearsal_status()
        print("\n".join(said))
        return rc
    if args.rehearse:
        body = rehearse(
            measure=not args.no_measure, run_tests=not args.no_measure, keep=args.keep_clone
        )
        print("\n".join(rehearsal_said(body)))
        if args.no_measure or body["working_copy_differed_from_the_commit"]:
            print(
                f"one-share: {REHEARSAL} is not written: "
                + (
                    "nothing was measured"
                    if args.no_measure
                    else "the working copy is not a commit"
                )
            )
        else:
            (ROOT / REHEARSAL).write_text(text_of(body))
            print(f"one-share: wrote {REHEARSAL}; commit it after the commit it names")
        return 0 if body["every_check_held"] else 1
    body = package()
    if args.json:
        print(text_of(body), end="")
        return 0
    wanted = {RECORD: text_of(body), PAGE: page(body)}
    if args.check:
        stale = [
            rel
            for rel, text in wanted.items()
            if not (ROOT / rel).is_file() or (ROOT / rel).read_text() != text
        ]
        for rel in stale:
            print(
                f"one-share: {rel} is not what the tree gives: "
                "make dataset-tests-one-share-execution"
            )
        if stale:
            return 1
        print(f"one-share: {RECORD} and {PAGE} are what the tree gives")
        _, said = rehearsal_status()
        print("\n".join(said))
        return 0
    for rel, text in wanted.items():
        (ROOT / rel).write_text(text)
        print(f"one-share: wrote {rel}")
    print(f"one-share: no choice is taken ({OF}, {DECISION})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
