#!/usr/bin/env python3
"""The order of the evidence as data, and three checks that a change cannot break it unseen.

  uv run python scripts/evidence_order.py model              # the order, and whether the
                                                             # scripts and the runbook agree
  uv run python scripts/evidence_order.py walk [--ref REF] [--against OLD] [--json]
                                             # the commits of the walk under REF, what each
                                             # placed, and each kind that held at the tip
                                             # before this walk and does not hold now
  uv run python scripts/evidence_order.py predict [--ref REF] [--depth N] [--out FILE]
                                             # at a commit of work: the tests that pass
                                             # there and fail once a record is placed
  uv run python scripts/evidence_order.py closure            # between `collect` and
                                                             # `commit`: what a partial
                                                             # copy has left out
  uv run python scripts/evidence_order.py --check FILE       # a record of `predict`

Sends nothing, pushes nothing, makes no tag and no branch. `model`, `walk` and `closure`
run no test and write nothing. `predict` writes in a worktree inside the git directory,
removed after, and the file `--out` names. D268.

What it is for. D202 fixed an order: the last commit of work C, its holder H1, the runs
at H1, the commit E of their records and of the lines that register them and nothing
else, the holder H2 of E. The thirteenth wave walked it and could place neither of two
records it had made (D260). A second attempt of the clone could not be placed because a
test added by D253 held the tree to no real repeat; the timing of the dataset tests
could not because a page added by D254 prints figures of the record and is not a path E
may change. Both additions were commits of work that passed `make validate`. Nothing
failed until the records existed, hours into the walk, where the only repair is another
commit of work and the whole walk again. So the tip held less than the tip before it
(`make release-evidence-status` exit 1), and no check had said it would.

The rule that was broken, written down (`RULES`):

  A file whose bytes follow from a record of a run, or a test whose verdict follows from
  which records are on file, is either a path E may change (`release_evidence.path_class`)
  or is indifferent to a new record being placed. There is no third kind.

D246 holds the same rule for the holder's two records (`make release-holder-predict`).
This script holds it for the records of runs.

`model`. The order as a table (`STEPS`): each step, the steps it needs, where it writes,
and the rows of docs/EVIDENCE-ORDER-RUNBOOK.md that take it. `model_problems` fails if
the table has a loop or names a step that is not there, if a row of the page comes
before a row of a step it needs, if a row is in no step, if a kind `release_evidence`
runs has no step, if a path `collect` places is not a record by that script's own rule,
if a file a registering command writes (`GENERATORS`) is not one E may change, or if a
release record is. It reads the scripts' own tables, so a change to either side that
is not made on the other fails `make test`.

`walk`. Reads git. The commits under REF by role (`release_evidence.chain`) against the
grammar of the order; for each commit of records, the records it added or changed and
whether each is of the holder it was made on; for each kind, whether this walk placed a
record, and what counts for it at REF. Then the tip before this walk (the last commit
before C on its first-parent line that changed the manifest, or `--against`): a kind
that had a record that held and passed there and has none here is `regressed`. At a
commit of work, where no walk has been made, the same kind is `owed to the walk` and
nothing is judged. Exit 1 on a problem of order or a regression. It says what
`release-evidence-status` says of REF and adds the comparison; it does not replace it.

`predict`, at a commit of work, before the hour of the holder. In a worktree of the
commit it places made-up records as `collect` would (`PLACEMENTS`), runs the commands
that register one (`GENERATORS`), and runs the tests that can read a record, before and
after. A test that passes before and fails after is a test that fails at H2 once a real
record is placed, and E cannot repair it unless the file is one E may change. A path
the registering commands change that E may not change is said as well. The made-up
records, and what they do not show:

  profile   artifacts/dataset_tests/profile.json as on file, renamed to the commit: its
            commit, the hashes of its inputs as they are in the worktree, its time a day
            later. No second is changed: the record holds its own sums (`record_problems`
            of the profiler) and a made-up row would contradict it. A file that copies
            only a number of seconds is therefore not found by this; a file that copies
            the commit, the time or the hash of the record is.
  repeat    the newest report of a clone on file that passed, copied beside itself as
            `_attempt1` with every step's seconds one more: what `collect --repeats`
            leaves when a first attempt passed. `scripts/repro_repeat.py` must call the
            pair two attempts that agree, or nothing is predicted (exit 2).

A made-up record is not a run. Nothing here says a clone reproduces or a test of the
dataset passes; it says where a record could not be put. A new report of a clone and a
record of the rig also need lines written by hand (a test that names the report; the
rig record's name), so no stand-in of them is placed: a flip there would be the missing
hand, not a gap of the order.

Which tests. A test file reaches a record if it, or a script it names, or a script that
one names, and so on, holds the record's path (`reach`; a name matched as a word, so
it can only name too many). The count of names between is its distance. `--depth N`
(default 1) runs the files within N; `--depth all` runs every one. Left out at any
depth and named (`LEFT_OUT`): the dataset mutation tests and the file that runs them
in shares, which reach the timing only because the dataset ships it and are most of
the processor time of the suite, and the three files the holder's own command runs.
The report lists the files it did not run. `make validate` at H2 is still the whole.

`OWED` lists the tests known to flip, each with the entry that says so. `predict` exits
1 on a flip that is not listed, and names a listed test that passes at the commit and
no longer flips: its line is then taken out. A listed test that does not pass at the
commit cannot flip; it is named as not judged and never as settled. The list is not a
waiver of the rule: `walk` still says `regressed`.

`closure`, in a working copy after `collect`. A partial copy is a set of changes that
would make a commit of records which is not whole: a second attempt without the report
it repeats, a copy under another name given as a repeat, a record on file taken out, a
record cut short, a record without the generated lines that carry it, no entry in the
log, a file that follows from a record and is not a path of evidence. `closure_problems`
names each. It reads the files and runs the `--check` of each registering command; it
runs no test. `release_evidence.commit` still decides what is committed.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timedelta
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hygiene  # noqa: E402
import release_evidence as rel  # noqa: E402
import release_holder as rh  # noqa: E402
import release_holder_prevalidate as pv  # noqa: E402
import release_manifest as rm  # noqa: E402
import repro_repeat  # noqa: E402

SCHEMA = "lacuna-evidence-order/1"
DECISION = "D268"
RUNBOOK = "docs/EVIDENCE-ORDER-RUNBOOK.md"
PROFILE = rel.KINDS["dataset-profile"]["tree_path"]
FAILED = pv.FAILED

RULES = (
    "A run is of a holder and writes into the git directory, never into the tree.",
    "A second attempt of the clone follows a first that ended.",
    "`collect` copies records, and only records, into the working copy.",
    "A registering command writes only files a commit of records may change.",
    "A commit of records changes records and the files that register them, holds at "
    "least one record, and each record it adds is of the holder it is made on.",
    "A holder changes the two release records and nothing else.",
    "A file that follows from a record of a run, or a test whose verdict follows from "
    "which records are on file, is a path a commit of records may change or is "
    "indifferent to a new record being placed.",
    "A kind that had a record that held and passed at the tip before a walk has one "
    "at the tip after it.",
)

# The order. `needs`: the steps that must have ended. `writes`: `commit` (one commit of
# its own), `git-dir` (the note and the files of the runs) or `working-copy`. `kind`:
# the kind of `release_evidence.KINDS` the step runs. `rows`: the rows of the runbook.
STEPS: dict[str, dict] = {
    "work": {"needs": (), "writes": "commit", "rows": ("R0",)},
    "holder-1": {"needs": ("work",), "writes": "commit", "rows": ("R1", "R2")},
    "clone": {"needs": ("holder-1",), "writes": "git-dir", "kind": "repro-fresh", "rows": ("R3",)},
    "repeat": {"needs": ("clone",), "writes": "git-dir", "kind": "repro-fresh", "rows": ()},
    "profile": {
        "needs": ("holder-1",),
        "writes": "git-dir",
        "kind": "dataset-profile",
        "rows": ("R4",),
    },
    "rig": {"needs": ("holder-1",), "writes": "git-dir", "kind": "rig-smoke", "rows": ("R5",)},
    "collect": {
        "needs": ("clone", "repeat", "profile", "rig"),
        "writes": "working-copy",
        "rows": ("R6",),
    },
    "register": {"needs": ("collect",), "writes": "working-copy", "rows": ("R7",)},
    "evidence": {"needs": ("register",), "writes": "commit", "rows": ("R8",)},
    "holder-2": {"needs": ("evidence",), "writes": "commit", "rows": ("R9", "R10")},
    "observation": {"needs": ("holder-2",), "writes": "commit", "rows": ("R11", "R12", "R13")},
}
# A step that may be left out with the order kept: the second attempt, and the rig when
# `plan` does not ask for it (D229).
OPTIONAL = ("repeat", "rig", "observation")

# The commands that register a record, the make target of each, what each writes and
# the kinds whose records it reads. `--check` on each fails if its file is stale.
GENERATORS: dict[str, dict] = {
    "scripts/repro_runs.py": {
        "target": "repro-runs",
        "writes": ("docs/REPRODUCE.md",),
        "kinds": ("repro-fresh",),
    },
    "scripts/dataset_tests_profile_doc.py": {
        "target": "dataset-tests-profile-doc",
        "writes": ("docs/REPRODUCE.md",),
        "kinds": ("dataset-profile",),
    },
    "scripts/rig_inputs_equal.py": {
        "target": "rig-inputs-equal-doc",
        "args": ("doc",),
        "writes": ("docs/RIG-INPUTS-EQUAL.md",),
        "kinds": ("rig-smoke",),
    },
    "scripts/rig_run_envelope.py": {
        "target": "rig-run-envelope-doc",
        "args": ("doc",),
        "writes": ("docs/RIG-RUN-ENVELOPE.md",),
        "kinds": ("rig-smoke",),
    },
    # The two D261 put into release_evidence.GENERATED: D254's page reads the timing, and
    # the scan of D258's packets finds any record placed as a new holder of a hash (D270).
    # `make release-evidence-register` writes both; a prediction that left them out would
    # name the tests that hold them as flipping when the walk itself would not (D272).
    "scripts/profile_one_share_decision.py": {
        "target": "dataset-tests-one-share-decision",
        "writes": ("docs/PROFILE-ONE-SHARE-DECISION.md",),
        "kinds": ("dataset-profile",),
    },
    "scripts/owner_decision_packets.py": {
        "target": "owner-decision-packets",
        "writes": (
            "tests/fixtures/repro/owner_decision_packets.json",
            "docs/OWNER-DECISION-PACKETS.md",
        ),
        "kinds": ("repro-fresh", "dataset-profile", "rig-smoke"),
    },
}
LOG = "docs/DECISIONS.md"

# What marks a script or a test as holding the path of a record, by kind.
HOLDS: dict[str, Callable[[str], bool]] = {
    "dataset-profile": lambda t: (
        "dataset_tests" in t and re.search(r"(?<![\w-])profile\.json", t) is not None
    ),
    "repro-fresh": lambda t: re.search(r"fresh_clone(?!_repro)", t) is not None,
}
# Never run by `predict`, with why. Named in every report.
LEFT_OUT: dict[str, str] = {
    "tests/test_dataset_mutations.py": (
        "reaches the timing because the dataset ships it; most of the suite's processor "
        "time; the clone's dataset step and `make validate` at the second holder run it"
    ),
    "tests/test_mutations_in_validate.py": "runs the file above in shares",
    **{t: "run by `make release-holder` at the commit it makes" for t in rh.RECORD_TESTS},
}
# Tests known to pass at the commit of work and fail once a record is placed, with the
# placement and the entry that says so. A line is taken out when the test no longer
# flips; `predict` names it then.
# None is owed since the wave-14 integration (D271): D261 replaced the test of D253 that
# held the tree to no repeat by `repro_repeat.tree_problems`, and made D254's page a path
# a commit of records may change, written again by `make release-evidence-register`. The
# two lines D268 held here, both said in D260, are taken out as D268 says they are to be.
OWED: dict[str, dict] = {}
ATTEMPT = re.compile(r"^(?P<last>.+)_attempt(?P<n>[1-9][0-9]*)\.json$")
SHOWN = 10


class OrderError(Exception):
    """Nothing can be judged: exit 2, which is not a pass."""


# The model ------------------------------------------------------------------------------


def linear(steps: dict[str, dict] = STEPS) -> list[str]:
    """The steps in an order in which each follows the steps it needs. Raises on a loop
    or on a step that is needed and not there."""
    done: list[str] = []
    left = dict(steps)
    for name, spec in steps.items():
        for need in spec["needs"]:
            if need not in steps:
                raise OrderError(f"{name} needs {need}, which is no step")
    while left:
        ready = [n for n, s in left.items() if all(need in done for need in s["needs"])]
        if not ready:
            raise OrderError(f"a loop among {', '.join(sorted(left))}")
        done.append(ready[0])
        del left[ready[0]]
    return done


def runbook_rows(text: str) -> list[tuple[str, str]]:
    """The rows of the page's table of steps: (id, the cell of its command)."""
    out = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 4 and re.fullmatch(r"R[0-9]+", cells[1]):
            out.append((cells[1], cells[3]))
    return out


def model_problems(root: Path = ROOT, steps: dict[str, dict] = STEPS) -> list[str]:
    """Where the table, the scripts and the runbook do not say the same order."""
    try:
        order = linear(steps)
    except OrderError as e:
        return [str(e)]
    found = []
    rows = runbook_rows((root / RUNBOOK).read_text())
    at = {rid: i for i, (rid, _) in enumerate(rows)}
    of_row = {r: name for name, s in steps.items() for r in s["rows"]}
    for rid in at:
        if rid not in of_row:
            found.append(f"row {rid} of {RUNBOOK} is in no step of the order")
    for name in order:
        spec = steps[name]
        for rid in spec["rows"]:
            if rid not in at:
                found.append(f"{name} names row {rid}, which {RUNBOOK} does not have")
        mine = [at[r] for r in spec["rows"] if r in at]
        for need in spec["needs"]:
            theirs = [at[r] for r in steps[need]["rows"] if r in at]
            if mine and theirs and min(mine) < max(theirs):
                found.append(f"{RUNBOOK} takes {name} before {need}, which it needs")
    kinds = {s["kind"] for s in steps.values() if "kind" in s}
    for kind in rel.RUNNABLE:
        if kind not in kinds:
            found.append(f"{kind} is run by release_evidence and is in no step of the order")
    for name, spec in steps.items():
        kind = spec.get("kind")
        if kind is None:
            continue
        if kind not in rel.RUNNABLE:
            found.append(f"{name} runs {kind}, which release_evidence does not run")
            continue
        if spec["writes"] != "git-dir":
            found.append(f"{name} is a run and writes into the {spec['writes']}")
        if rel.KINDS[kind]["at_holder"] and not any(n.startswith("holder") for n in spec["needs"]):
            if not any("kind" in steps[n] for n in spec["needs"]):
                found.append(f"{name} is of a holder and needs none")
    placed = [rel.KINDS[k]["tree_path"].format(short="0" * 7) for k in rel.RUNNABLE]
    placed.append(str(rel.repeat_path(Path("."), "0" * 7, 1)))
    for path in placed:
        if rel.path_class(path) != "record":
            found.append(f"`collect` places {path}, which is not a record by path_class")
    targets = dict(rows).get("R7", "")
    # D272 was a divergence of these two tables. GENERATORS drives the prediction and
    # release_evidence.GENERATED drives the walk; the row check below can still pass when
    # one names a command the other does not. Compare the shared fields directly here.
    rel_generated = {g2[1]: g2 for g2 in rel.GENERATED}
    for script in sorted(set(GENERATORS) - set(rel_generated)):
        found.append(f"{script} is a prediction generator and is not in release_evidence.GENERATED")
    for script in sorted(set(rel_generated) - set(GENERATORS)):
        found.append(f"{script} is in release_evidence.GENERATED and no prediction generator")
    for script, g in GENERATORS.items():
        if script in rel_generated:
            name, _, write, _, paths = rel_generated[script]
            same = (
                g["target"] == name
                and tuple(g.get("args", ())) == tuple(write)
                and tuple(g["writes"]) == tuple(paths)
            )
            if not same:
                found.append(f"{script} differs in GENERATORS and release_evidence.GENERATED")
    for script, g in GENERATORS.items():
        if not (root / script).is_file():
            found.append(f"{script} registers a record and is not in the tree")
        for path in g["writes"]:
            if rel.path_class(path) != "registration":
                found.append(f"{script} writes {path}, which a commit of records may not change")
        for kind in g["kinds"]:
            if kind not in rel.RUNNABLE:
                found.append(f"{script} reads records of {kind}, which is no kind that is run")
        # Since D261 the row names one command, `make release-evidence-register`, which
        # runs every script of release_evidence.GENERATED; a generator is named by the
        # row if it is named itself or is one of those (D271).
        by_register = "make release-evidence-register" in targets and any(
            script == g2[1] for g2 in rel.GENERATED
        )
        named = f"make {g['target']}" in targets or by_register
        if "rig-smoke" not in g["kinds"] and not named:
            found.append(f"row R7 of {RUNBOOK} does not name `make {g['target']}`")
    if rel.path_class(LOG) != "registration":
        found.append(f"{LOG} is not a path a commit of records may change")
    for path in rm.RECORD_PATHS:
        if rel.path_class(path):
            found.append(f"{path} is a release record and a path of evidence at once")
    for test, why in OWED.items():
        if why["placement"] not in PLACEMENTS:
            found.append(f"{test} is owed to {why['placement']}, which is no placement")
    return found


def model_lines(root: Path = ROOT) -> list[str]:
    out = ["order: the steps, each after the steps it needs (D202, D268):"]
    for name in linear():
        s = STEPS[name]
        out.append(
            f"order:   {name:<12} needs {', '.join(s['needs']) or 'nothing':<28} "
            f"writes {s['writes']:<13} rows {', '.join(s['rows']) or 'none'}"
            + ("  (may be left out)" if name in OPTIONAL else "")
        )
    out += [f"order: rule {i}. {text}" for i, text in enumerate(RULES, 1)]
    problems = model_problems(root)
    out += [f"order: NOT THE SAME ORDER: {p}" for p in problems]
    if not problems:
        out.append(f"order: the table, release_evidence, the commands and {RUNBOOK} agree")
    return out


# The walk in the history ----------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise OrderError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def grammar_problems(roles: list[str]) -> list[str]:
    """`roles`, oldest first, of the commits above the last commit of work, against
    holder observation* (evidence holder observation*)*."""
    found, last = [], "work"
    follows = {
        "work": ("holder",),
        "holder": ("observation", "evidence"),
        "observation": ("observation", "evidence"),
        "evidence": ("holder",),
    }
    for i, role in enumerate(roles):
        if role not in follows[last]:
            found.append(f"commit {i + 1} above the work is `{role}` after `{last}`")
        last = role
    if last == "evidence":
        found.append("the commit of the records has no holder on it: the tip is no holder")
    return found


def before_this_walk(repo: Path, content: str) -> str | None:
    """The last commit on the first-parent line of the commit of work, before it, that
    changed the manifest: the holder at the tip of the walk before this one."""
    out = subprocess.run(
        ["git", "-C", str(repo), "log", "--first-parent", "-1", "--format=%H", content]
        + ["--", rm.RECORD_PATHS[0]],
        capture_output=True,
        text=True,
    ).stdout.strip()
    return out or None


def _placed(repo: Path, commit: str) -> list[dict]:
    """The records a commit of records added or changed, and whether each is of the
    commit it was made on."""
    parent = rh.parents(repo, commit)[0]
    out = []
    for path in rel.changed(repo, parent, commit):
        if rel.path_class(path) != "record":
            continue
        kind = next((k for k, s in rel.KINDS.items() if fnmatchcase(path, s["pattern"])), None)
        shown = subprocess.run(
            ["git", "-C", str(repo), "show", f"{commit}:{path}"], capture_output=True
        )
        row = {"path": path, "kind": kind, "of": None, "of_the_holder_under_it": None}
        if shown.returncode != 0:
            out.append(row | {"removed": True})
            continue
        try:
            named = (
                str(rel.KINDS[kind]["read"](json.loads(shown.stdout))["commit"] or "")
                if kind
                else ""
            )
        except (json.JSONDecodeError, KeyError, TypeError):
            named = ""
        full = rel.resolve(repo, named) if named else None
        row["of"] = full or named or None
        if full:
            released = rh.release_commit(repo, parent)
            row["of_the_holder_under_it"] = not rel.changed(repo, full, parent, observed=released)
        out.append(row)
    return out


def walk(repo: Path = ROOT, ref: str = "HEAD", against: str | None = None) -> dict:
    report = rel.status(repo, ref)
    steps = list(reversed(report["chain"]["steps"]))
    content = report["chain"]["content_commit"]
    problems = grammar_problems([s["role"] for s in steps])
    commits, placed_kinds, attempts = [], set(), []
    for s in steps:
        row = {"commit": s["commit"], "role": s["role"]}
        if s["role"] == "evidence":
            row["records"] = _placed(repo, s["commit"])
            for r in row["records"]:
                if r.get("removed"):
                    problems.append(f"{s['commit'][:12]} removes the record {r['path']}")
                    continue
                if r["of_the_holder_under_it"] is not True and r["kind"] in rel.RUNNABLE:
                    problems.append(
                        f"{r['path']}, placed by {s['commit'][:12]}, is of "
                        f"{str(r['of'])[:12]}, whose files are not those of the commit under it"
                    )
                placed_kinds.add(r["kind"])
                if ATTEMPT.match(r["path"]):
                    attempts.append(r["path"])
        commits.append(row)
    old = against or before_this_walk(repo, content)
    before = None
    if old:
        try:
            before = rel.status(repo, old)
        except (rel.EvidenceError, rh.HolderError) as e:
            problems.append(f"the tip before this walk, {old[:12]}, could not be read: {e}")
    # At a commit of work no walk has been made: what held before is owed, not lost.
    no_walk = not steps
    kinds, regressed, owed = {}, [], []
    for kind in rel.RUNNABLE:
        k = report["kinds"][kind]
        was = bool(before and before["kinds"][kind]["counting"])
        row = {
            "placed_in_this_walk": kind in placed_kinds,
            "counting": [
                {"path": p, "word": k["records"][p]["relation"]["class"]} for p in k["counting"]
            ],
            "held_before_this_walk": was if before else None,
        }
        row["state"] = (
            "placed"
            if row["placed_in_this_walk"] and row["counting"]
            else "stands on an earlier record"
            if row["counting"]
            else "none holds"
            if not was
            else "owed to the walk"
            if no_walk
            else "regressed"
        )
        if row["state"] == "regressed":
            regressed.append(kind)
        if row["state"] == "owed to the walk":
            owed.append(kind)
        kinds[kind] = row
    return {
        "schema": SCHEMA,
        "question": "walk",
        "ref": report["ref"],
        "content_commit": content,
        "is_holder": report["is_holder"],
        "commits": commits,
        "kinds": kinds,
        "repeat_placed": sorted(attempts),
        "before_this_walk": old,
        "before_was_ok": before["ok"] if before else None,
        "status_ok": report["ok"],
        "order_problems": problems,
        "regressed": regressed,
        "owed_to_the_walk": owed,
        "verdict": "out of order"
        if problems
        else "regressed"
        if regressed
        else "a commit of work: no walk is above it, and nothing is judged of one"
        if no_walk
        else "in order"
        if report["ok"]
        else "in order, and the tip does not hold every kind",
    }


def walk_lines(r: dict) -> list[str]:
    out = [f"order: {r['ref'][:12]}: the last commit of work is {r['content_commit'][:12]}"]
    for c in r["commits"]:
        out.append(f"order:   {c['commit'][:12]}  {c['role']}")
        for rec in c.get("records", ()):
            out.append(
                f"order:     placed {rec['path']}"
                + (
                    " (removed)"
                    if rec.get("removed")
                    else f", of {str(rec['of'])[:12]}, "
                    + (
                        "the holder under it"
                        if rec["of_the_holder_under_it"]
                        else "NOT the commit under it"
                    )
                )
            )
    for kind, k in r["kinds"].items():
        on = "; ".join(f"{c['path']} ({c['word']})" for c in k["counting"][:3]) or "no record"
        more = len(k["counting"]) - 3
        out.append(f"order: {kind}: {k['state']}: {on}" + (f" and {more} more" if more > 0 else ""))
    out.append(
        "order: a second attempt of the clone: "
        + (", ".join(r["repeat_placed"]) if r["repeat_placed"] else "none placed by this walk")
    )
    if r["before_this_walk"]:
        out.append(
            f"order: the tip before this walk is {r['before_this_walk'][:12]}"
            + ("" if r["before_was_ok"] else ", which did not hold every kind itself")
        )
    else:
        out.append("order: no tip before this walk is in this clone: nothing is compared")
    out += [f"order: OUT OF ORDER: {p}" for p in r["order_problems"]]
    out += [
        f"order: REGRESSED: {kind} had a record that held and passed at "
        f"{r['before_this_walk'][:12]} and has none here (rule 8)"
        for kind in r["regressed"]
    ]
    out += [
        f"order: owed: {kind} had a record that held and passed at "
        f"{r['before_this_walk'][:12]}; the walk above this commit places one or the "
        "tip regresses (rule 8)"
        for kind in r["owed_to_the_walk"]
    ]
    out.append(f"order: {r['verdict']}")
    return out


# Which tests a placed record can move ---------------------------------------------------


def reach(tree: Path) -> dict[str, dict[str, int]]:
    """test file -> kind -> how many names lie between the file and one that holds the
    path of a record of that kind (0: the file itself)."""
    texts = pv._texts(tree)
    words = {p: pv._words(t) for p, t in texts.items()}
    scripts = {p: Path(p).stem for p in texts if p.startswith("scripts/")}
    holders = {k: {p for p, t in texts.items() if holds(t)} for k, holds in HOLDS.items()}
    out: dict[str, dict[str, int]] = {}
    for test in sorted(p for p in texts if Path(p).name.startswith("test_")):
        dist, todo = {test: 0}, [test]
        while todo:
            cur = todo.pop(0)
            for script, stem in scripts.items():
                if script not in dist and stem in words[cur]:
                    dist[script] = dist[cur] + 1
                    todo.append(script)
        for kind, holding in holders.items():
            near = [dist[h] for h in holding if h in dist]
            if near:
                out.setdefault(test, {})[kind] = min(near)
    return out


def chosen(found: dict[str, dict[str, int]], depth: int | None) -> tuple[list[str], dict[str, str]]:
    """The files to run, and each file that reaches a record and is not run, with why."""
    run, left = [], {}
    for test, by in found.items():
        if test in LEFT_OUT:
            left[test] = LEFT_OUT[test]
        elif depth is not None and min(by.values()) > depth:
            left[test] = f"{min(by.values())} names from a record, beyond --depth {depth}"
        else:
            run.append(test)
    return sorted(run), left


# Made-up records ------------------------------------------------------------------------


def _later(stamp: str) -> str:
    then = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ") + timedelta(days=1)
    return then.strftime("%Y-%m-%dT%H:%M:%SZ")


def made_up_profile(tree: Path, commit: str) -> dict[str, str]:
    """The timing on file, renamed to the commit and to the files of the tree."""
    import dataset_tests_profile as profiler

    body = json.loads((tree / PROFILE).read_text())
    named = len(str(body.get("commit") or "")) or 7
    body["commit"] = body["commit_at_start"] = commit[:named]
    body["inputs"] = {
        rel_path: hashlib.sha256((tree / rel_path).read_bytes()).hexdigest()
        for rel_path in body.get("inputs") or {}
        if (tree / rel_path).is_file()
    }
    if isinstance(body.get("written_utc"), str):
        body["written_utc"] = _later(body["written_utc"])
    why = profiler.record_problems(body)
    if why:
        raise OrderError(
            "the made-up timing contradicts itself, so nothing is predicted: " + "; ".join(why)
        )
    return {PROFILE: json.dumps(body, indent=2) + "\n"}


def second_attempt(body: dict) -> dict:
    """A report as a second attempt of the same commit would give it: the same results,
    every step's seconds one more."""
    out = copy.deepcopy(body)
    for row in [*(out.get("steps") or []), *(out.get("lane_installs") or [])]:
        if isinstance(row.get("seconds"), (int, float)) and not isinstance(row["seconds"], bool):
            row["seconds"] = round(row["seconds"] + 1.0, 1)
    return out


def newest_passed_report(tree: Path) -> tuple[str, dict] | None:
    """The report of a clone on file that passed and is alone for its commit, of the
    commit nearest HEAD."""
    folder = tree / Path(rel.KINDS["repro-fresh"]["tree_path"]).parent
    by_commit: dict[str, list[tuple[str, dict]]] = {}
    for p in sorted(folder.glob("fresh_clone_lanes_*.json")):
        if ATTEMPT.match(p.name):
            continue
        body = json.loads(p.read_text())
        if body.get("verdict") == "reproduced" and body.get("commit"):
            by_commit.setdefault(str(body["commit"]), []).append((p.name, body))
    best = None
    for commit, found in by_commit.items():
        if len(found) != 1:
            continue
        r = subprocess.run(
            ["git", "-C", str(tree), "rev-list", "--count", f"{commit}..HEAD"],
            capture_output=True,
            text=True,
        )
        if r.returncode == 0 and (best is None or int(r.stdout) < best[0]):
            best = (int(r.stdout), found[0])
    return best[1] if best else None


def made_up_repeat(tree: Path, commit: str) -> dict[str, str]:
    found = newest_passed_report(tree)
    if found is None:
        raise OrderError("no report of a clone on file passed: no repeat can be made up")
    name, body = found
    again = second_attempt(body)
    said = repro_repeat.compare([(name, body), ("attempt", again)])
    if said["verdict"] != "agree":
        raise OrderError(
            f"the made-up second attempt of {name} is `{said['verdict']}` by "
            "scripts/repro_repeat.py, not two attempts that agree: nothing is predicted"
        )
    folder = Path(rel.KINDS["repro-fresh"]["tree_path"]).parent
    path = folder / f"{Path(name).stem}_attempt1.json"
    return {str(path): json.dumps(again, indent=2) + "\n"}


PLACEMENTS: dict[str, dict] = {
    "profile": {"kind": "dataset-profile", "make": made_up_profile},
    "repeat": {"kind": "repro-fresh", "make": made_up_repeat},
}


# predict --------------------------------------------------------------------------------


def run_tests(tree: Path, tests: list[str], python: str = sys.executable) -> dict[str, str]:
    """test id -> passed, failed, error or skipped, from one pytest process in the tree,
    as `release_holder_prevalidate.run_tests` gives it. A file that cannot be imported
    on this machine (a package of the dataset group that is not installed) is `error`
    under its own name and the others are still run; it cannot flip, and is listed."""
    import os

    if not tests:
        return {}
    env = {
        **os.environ,
        "PYTHONPATH": str(tree / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "LACUNA_RELEASE_CHECK": "",
    }
    r = subprocess.run(
        [python, "-m", "pytest", "-q", "-rA", "--no-header", "-p", "no:cacheprovider"]
        + ["--continue-on-collection-errors", *tests],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        timeout=pv.TEST_TIMEOUT_S,
    )
    out: dict[str, str] = {}
    for line in r.stdout.splitlines():
        m = re.match(r"(PASSED|FAILED|ERROR|SKIPPED)\s+(\S.*)$", line)
        if not m:
            continue
        word, rest = m.group(1).lower(), m.group(2)
        if word == "skipped":
            out[f"skipped {rest}"] = "skipped"
            continue
        out[rest.split(" - ", 1)[0].strip()] = word
    if r.returncode not in (0, 1) or not out:
        tail = "\n".join((r.stdout + r.stderr).splitlines()[-15:])
        raise OrderError(f"pytest exited {r.returncode} in {tree} and gave no verdicts:\n{tail}")
    return out


def register(tree: Path, kinds: set[str], python: str = sys.executable) -> list[str]:
    """Run each registering command of the kinds in the tree; what failed."""
    failed = []
    for script, g in GENERATORS.items():
        if not kinds.intersection(g["kinds"]):
            continue
        r = subprocess.run(
            [python, script, *g.get("args", ())], cwd=tree, capture_output=True, text=True
        )
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()[-1:]
            failed.append(f"{script} exited {r.returncode}: {' '.join(tail)}")
    return failed


def _restore(tree: Path) -> None:
    _git(tree, "reset", "-q", "--hard")
    _git(tree, "clean", "-q", "-fd")


def _flips(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(t for t, o in after.items() if o in FAILED and before.get(t) == "passed")


def predict(
    repo: Path = ROOT,
    ref: str = "HEAD",
    *,
    depth: int | None = 1,
    only: tuple[str, ...] = (),
    run: Callable[[Path, list[str]], dict[str, str]] = run_tests,
    registers: Callable[[Path, set[str]], list[str]] = register,
    placements: dict[str, dict] | None = None,
    owed: dict[str, dict] | None = None,
) -> dict:
    """The tests that pass at the commit and fail once a record is placed."""
    placements = PLACEMENTS if placements is None else placements
    owed = OWED if owed is None else owed
    names = [n for n in placements if not only or n in only]
    commit = _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
    out: dict = {"schema": SCHEMA, "question": "predict", "commit": commit, "depth": depth}
    with pv.worktree(repo, commit) as tree:
        found = reach(tree)
        files, left = chosen(found, depth)
        out["files"], out["not_run"] = files, left
        before = run(tree, files)
        out["at_the_commit"] = pv._counts(before)
        out["visible_tree_bytes_at_the_commit"] = hygiene.visible_tree_bytes(tree)
        out["slim_tree_limit_bytes"] = hygiene.MAX_TREE_BYTES
        out["not_collected"] = sorted(t for t, o in before.items() if o == "error" and t in files)
        out["placements"], flipped_by = {}, {}
        for name in names:
            spec = placements[name]
            made = spec["make"](tree, commit)
            for path, text in made.items():
                (tree / path).parent.mkdir(parents=True, exist_ok=True)
                (tree / path).write_text(text)
            failed = registers(tree, {spec["kind"]})
            moved = sorted(rel.dirty(tree))
            outside = [p for p in moved if not rel.path_class(p)]
            mine = sorted(t for t, by in found.items() if spec["kind"] in by and t in files)
            after = run(tree, mine)
            flips = _flips(before, after)
            visible_bytes = hygiene.visible_tree_bytes(tree)
            above_limit = max(0, visible_bytes - hygiene.MAX_TREE_BYTES)
            for t in flips:
                flipped_by.setdefault(t, []).append(name)
            out["placements"][name] = {
                "kind": spec["kind"],
                "placed": {p: hashlib.sha256(t.encode()).hexdigest() for p, t in made.items()},
                "registering_commands_failed": failed,
                "changed": moved,
                "changed_outside_the_paths_of_evidence": outside,
                "visible_tree_bytes": visible_bytes,
                "tree_bytes_above_slim_limit": above_limit,
                "files_run": len(mine),
                "with_the_record_placed": pv._counts(after),
                "pass_at_the_commit_and_fail_with_the_record_placed": flips,
            }
            _restore(tree)
    asked = {t for t, w in owed.items() if w["placement"] in names}
    not_judged = sorted(
        t
        for t in asked
        if t.split("::", 1)[0] not in files or t.split("::", 1)[0] in out["not_collected"]
    )
    out["flipped"] = {t: flipped_by[t] for t in sorted(flipped_by)}
    out["owed"] = {t: owed[t] for t in sorted(asked)}
    out["new"] = sorted(t for t in flipped_by if t not in owed)
    # A test that fails at the commit already cannot flip: it is not judged, and is
    # not called settled. Settled is passed at the commit and not failed with the record.
    failing = sorted(
        t
        for t in asked
        if t not in not_judged and t not in flipped_by and before.get(t) != "passed"
    )
    out["settled"] = sorted(
        t for t in asked if t not in flipped_by and t not in not_judged and t not in failing
    )
    out["owed_and_not_run"] = not_judged
    out["owed_and_not_passing_at_the_commit"] = failing
    out["outside"] = sorted(
        {p for v in out["placements"].values() for p in v["changed_outside_the_paths_of_evidence"]}
    )
    out["registering_commands_failed"] = sorted(
        {p for v in out["placements"].values() for p in v["registering_commands_failed"]}
    )
    out["placements_over_tree_limit"] = sorted(
        name for name, p in out["placements"].items() if p.get("tree_bytes_above_slim_limit")
    )
    out["verdict"] = verdict_of(out)
    return out


def verdict_of(r: dict) -> str:
    if (
        r["new"]
        or r["outside"]
        or r["registering_commands_failed"]
        or r.get("placements_over_tree_limit")
    ):
        return "a record cannot be placed, and no entry says so"
    if r["flipped"]:
        return "a record cannot be placed, as an entry says"
    return "every made-up record can be placed"


def exit_code(r: dict) -> int:
    return 1 if r["verdict"].endswith("no entry says so") else 0


def predict_lines(r: dict) -> list[str]:
    out = [
        f"order: {r['commit'][:12]}: {len(r['files'])} test files within "
        f"{'any distance' if r['depth'] is None else r['depth']} of a record, "
        f"{len(r['not_run'])} that reach one not run"
    ]
    out += [f"order:   not run: {t}: {why}" for t, why in sorted(r["not_run"].items())]
    c = r["at_the_commit"]
    out.append(f"order: at the commit: {c['passed']} passed, {c['failed'] + c['error']} failed")
    out += [
        f"order:   could not be collected on this machine, so judged by nothing here: {t}"
        for t in r["not_collected"]
    ]
    for name, p in r["placements"].items():
        c = p["with_the_record_placed"]
        out.append(
            f"order: {name}: {', '.join(p['placed'])} placed and registered; "
            f"{len(p['changed'])} paths changed; {p['files_run']} files run: "
            f"{c['passed']} passed, {c['failed'] + c['error']} failed"
        )
        if p.get("tree_bytes_above_slim_limit"):
            out.append(
                f"order:   VISIBLE TREE TOO LARGE WITH IT: {p['visible_tree_bytes']} bytes, "
                f"{p['tree_bytes_above_slim_limit']} above the slim-release limit"
            )
        out += [
            f"order:   CHANGED and not a path of evidence: {x}"
            for x in p["changed_outside_the_paths_of_evidence"]
        ]
        out += [
            f"order:   A REGISTERING COMMAND FAILED: {x}" for x in p["registering_commands_failed"]
        ]
        for t in p["pass_at_the_commit_and_fail_with_the_record_placed"]:
            said = r["owed"].get(t)
            out.append(
                f"order:   passes at the commit, fails with the record placed: {t}"
                + (f" (owed, {said['said_in']})" if said else " (NEW: in no entry)")
            )
    out += [
        f"order: owed and no longer flips; its line in OWED is taken out: {t}" for t in r["settled"]
    ]
    out += [f"order: owed, and its file was not run here: {t}" for t in r["owed_and_not_run"]]
    out += [
        f"order: owed, and does not pass at the commit, so it cannot flip and is not judged: {t}"
        for t in r.get("owed_and_not_passing_at_the_commit", ())
    ]
    out.append(f"order: {r['verdict']}")
    if r["flipped"]:
        out.append(
            "order: a test that flips fails at the second holder once the record is real, "
            "and the commit of records cannot repair it: a commit of work does, before the holder"
        )
    return out


# A record of a prediction ---------------------------------------------------------------


def check(path: Path, repo: Path = ROOT) -> list[str]:
    """What is wrong with a record of `predict` on file. Runs no test: the outcomes are
    of one run on one machine. The part the commit alone gives is made again."""
    try:
        body = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        return [f"{path.name}: not read: {e}"]
    if body.get("schema") != SCHEMA or body.get("question") != "predict":
        return [f"{path.name}: not a record of `predict` of {SCHEMA}"]
    found = []
    if body.get("verdict") != verdict_of(body):
        found.append(f"{path.name}: the verdict is not what its own lists give")
    flips = {
        t
        for p in body["placements"].values()
        for t in p["pass_at_the_commit_and_fail_with_the_record_placed"]
    }
    if flips != set(body["flipped"]):
        found.append(f"{path.name}: `flipped` is not the flips of its placements")
    if sorted(flips - set(body["owed"])) != body["new"]:
        found.append(f"{path.name}: `new` is not the flips that no entry names")
    commit = str(body.get("commit"))
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True
    )
    if r.returncode != 0:
        return [*found, f"{path.name}: its commit {commit[:12]} is not in this clone"]
    with pv.worktree(repo, commit) as tree:
        files, left = chosen(reach(tree), body.get("depth"))
    if files != body["files"] or left != body["not_run"]:
        found.append(f"{path.name}: the files it ran are not those its commit gives")
    if "placements_over_tree_limit" in body:
        over = sorted(
            name for name, p in body["placements"].items() if p.get("tree_bytes_above_slim_limit")
        )
        if over != body["placements_over_tree_limit"]:
            found.append(f"{path.name}: the tree-limit placements are not what its placements give")
    return found


# closure --------------------------------------------------------------------------------


def stale_generated(repo: Path, kinds: set[str], python: str = sys.executable) -> list[str]:
    """The registering commands of the kinds whose `--check` fails in the working copy."""
    out = []
    for script, g in GENERATORS.items():
        if not kinds.intersection(g["kinds"]):
            continue
        r = subprocess.run(
            [python, script, *g.get("args", ()), "--check"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            out.append(
                f"{', '.join(g['writes'])} does not carry the lines of the records on file: "
                f"`make {g['target']}`"
            )
    return out


def closure_problems(
    repo: Path = ROOT, stale: Callable[[Path, set[str]], list[str]] = stale_generated
) -> list[str]:
    """Why the changes in the working copy are not a whole commit of records."""
    paths = rel.dirty(repo)
    records = [p for p in paths if rel.path_class(p) == "record"]
    found = list(rel.commit_problems(repo))
    other = [p for p in paths if not rel.path_class(p)]
    if other and records:
        found.append(
            f"{', '.join(other[:SHOWN])}: changed with a record and not a path of evidence. "
            "If it follows from the record, the order cannot place the record (rule 7): "
            "that is a commit of work, before the holder, and the walk again"
        )
    kinds = set()
    for path in records:
        kind = next((k for k, s in rel.KINDS.items() if fnmatchcase(path, s["pattern"])), None)
        if kind and (repo / path).is_file():
            kinds.add(kind)
    if records and LOG not in paths:
        found.append(f"{LOG} is unchanged: a record is registered with an entry")
    if records:
        visible_bytes = hygiene.visible_tree_bytes(repo)
        if visible_bytes > hygiene.MAX_TREE_BYTES:
            found.append(
                f"the tree visible to git with these records is {visible_bytes} bytes, "
                f"{visible_bytes - hygiene.MAX_TREE_BYTES} above the slim-release limit: "
                "the evidence commit would fail hygiene"
            )
    for path in records:
        if not (repo / path).exists():
            found.append(
                f"{path} is a record on file and is taken out: a commit of records adds "
                "records and removes none"
            )
    folder = repo / Path(rel.KINDS["repro-fresh"]["tree_path"]).parent
    for path in records:
        m = ATTEMPT.match(Path(path).name)
        if not m or not (repo / path).is_file():
            continue
        last = folder / f"{m['last']}.json"
        if not last.is_file():
            found.append(
                f"{path} is an earlier attempt, and the report it repeats, "
                f"{last.relative_to(repo)}, is not there"
            )
            continue
        try:
            pair = [
                (last.name, json.loads(last.read_text())),
                (Path(path).name, json.loads((repo / path).read_text())),
            ]
        except json.JSONDecodeError:
            found.append(f"{path} or the report it repeats is not JSON")
            continue
        said = repro_repeat.compare(pair)
        if said["verdict"] != "agree":
            found.append(
                f"{path} beside {last.name} is `{said['verdict']}` by scripts/repro_repeat.py"
                + (f" ({said['why']})" if said.get("why") else "")
                + ": not a second attempt that agrees"
            )
    if kinds:
        found += stale(repo, kinds)
    return found


# The command ----------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("question", nargs="?", choices=("model", "walk", "predict", "closure"))
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--against", help="walk: the tip to compare with")
    ap.add_argument("--depth", default="1", help="predict: a number, or `all`")
    ap.add_argument("--only", action="append", default=[], choices=sorted(PLACEMENTS))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", type=Path, help="predict: write the report here as well")
    ap.add_argument("--check", type=Path, metavar="FILE", help="a record of `predict` on file")
    args = ap.parse_args(argv)
    try:
        if args.check:
            problems = check(args.check)
            for line in problems:
                print(f"order: {line}")
            if not problems:
                print(
                    f"order: {args.check.name}: its lists agree and its files are those its "
                    "commit gives. No test was run: the outcomes are of one run"
                )
            return 1 if problems else 0
        if args.question == "model":
            print("\n".join(model_lines()))
            return 1 if model_problems() else 0
        if args.question == "walk":
            r = walk(ROOT, args.ref, args.against)
            print(json.dumps(r, indent=2) if args.json else "\n".join(walk_lines(r)))
            return 1 if r["order_problems"] or r["regressed"] else 0
        if args.question == "predict":
            depth = None if args.depth == "all" else int(args.depth)
            r = predict(ROOT, args.ref, depth=depth, only=tuple(args.only))
            if args.out:
                args.out.write_text(json.dumps(r, indent=2) + "\n")
            print(json.dumps(r, indent=2) if args.json else "\n".join(predict_lines(r)))
            return exit_code(r)
        if args.question == "closure":
            problems = closure_problems()
            for line in problems:
                print(f"order: {line}")
            if not problems:
                print(
                    "order: the changes are a whole commit of records: "
                    "`make release-evidence-commit`"
                )
            return 1 if problems else 0
    except (OrderError, rel.EvidenceError, pv.PrevalidateError) as e:
        print(f"order: {e}", file=sys.stderr)
        return 2
    ap.error("a question, or --check FILE")
    return 2


if __name__ == "__main__":
    sys.exit(main())
