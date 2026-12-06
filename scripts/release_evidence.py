#!/usr/bin/env python3
"""The order of release evidence and what a record is still worth.

  uv run python scripts/release_evidence.py status [--ref REF] [--json]
  uv run python scripts/release_evidence.py plan
  uv run python scripts/release_evidence.py run KIND [--again] [--dry-run] [--with-dataset]
      [--disclose TEXT .. | --disclose-none] [--require-quiet] [--wait-quiet SECONDS]
      [--refusals FILE]
  uv run python scripts/release_evidence.py collect [--require-run KIND[,KIND]]
      [--require-dataset-step] [--repeats]
  uv run python scripts/release_evidence.py register [--check]
  uv run python scripts/release_evidence.py commit

Uploads nothing, pushes nothing, makes no tag. `status` and `plan` run nothing and
write nothing. `run` starts one of the repository's three evidence commands
(`repro-fresh`, `rig-smoke`, `dataset-profile`) with its output under the git
directory. D202.

The order is C (last work), H1 (its holder), the runs at H1 with a clean working copy,
E (one evidence commit: the records and their registration alone), H2. Commits of
hosted-run observations (D201) may sit on top of a holder and are walked over as
observations. The order costs two holders because a passing clone report must be of a
holder and committing that report necessarily makes a later commit.

`status` reads records in the commit, not the working copy, and classifies each record's
commit against the ref: `exact`, `same-content` (release records alone moved),
`evidence-only` (only records, registration paths and chain observations moved),
`inputs-equal` (nothing the kind reads moved), `stale`, or `unknown`. The first four
hold, and only in the ref's history. `evidence-only` names the records, documents and
code the run did not see; a test file among them matters because the run did not run
that version of it. `status` is exit 0 only at a holder with every required kind
holding and passed; `--require-in-order` also refuses clone/profile records that did
not enter by the evidence order.

The ledger in the git directory is operational state, never a committed record: tree
hash, attempts, states, commands, process ids, files and hashes. A kind that ended is
not rerun without `--again`. A stopped attempt is taken up: the clone by its own
`--resume`, the other kinds from their start. A live process is not duplicated. A
note for another tree is never overwritten; `--new` moves it aside. `plan` prints the
attempts, and `collect` names every attempt it does not copy, including stopped and
unfinished ones.

Load and disclosure. Every attempt notes load at each start and end. Other kinds with
live running attempts at its start are disclosed. For repro-fresh those disclosures,
`--disclose` text, `--wait-quiet`, `--require-quiet` and `--refusals` are handed to
`scripts/fresh_clone_repro.py`; its own gate decides immediately before cloning, so
its wait and refusal lines are the authoritative ones. `--disclose-none` adds the
explicit statement that nothing else was known to run. A refusal is not an attempt:
no evidence attempt is left in the ledger. The default refusal file is in the git
directory; `--refusals FILE` must stay outside the working copy. For rig-smoke and
dataset-profile, which have no such child gate, this script's preflight refusal is
written in the same schema with their kind. Lines of other kinds are not counted as
clone refusals.

`collect` copies the last ended attempt of each kind into the tree. With `--repeats`
it also copies earlier passing repro-fresh attempts under the `attempt<n>` names and
prints `scripts/repro_repeat.py`'s comparison; anything copied imperfectly is a
problem, not silent evidence. `--require-dataset-step` refuses a clone record without
a passing dataset step; `--require-run` refuses excuses for kinds that must have run
here. A kind not asked by `plan` may stand on an older record only where D229 permits,
and is labelled as such.

`register` regenerates every file in GENERATED from the working copy, in dependency
components iterated to a byte fixedpoint (compressed envelopes included); `--check`
writes nothing and fails if copied records and generated registrations disagree. `commit`
commits only evidence paths after the same checks and refuses partial repeats
(`repro_repeat.tree_problems`). The manual half of registration remains manual: test
names and the dated decision entry.
"""

from __future__ import annotations

import argparse
import copy
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import post_holder_record as phr  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402

SCHEMA = "lacuna-release-evidence/1"
LEDGER_NAME = "lacuna-release-evidence.progress.json"
SCRATCH_NAME = "lacuna-release-evidence"
DECISION = "D202"

# The records of runs. A commit that adds or changes these says what was run, and
# changes nothing a run reads.
RECORD_PATTERNS = (
    "tests/fixtures/repro/fresh_clone*.json",
    "tests/fixtures/repro/unfinished_*.json",
    "tests/fixtures/repro/rig_smoke_*.json",
    "tests/fixtures/repro/rig_failed_*.json",
    "tests/fixtures/ci/runs/*.json",
    "artifacts/dataset_tests/profile.json",
)
# The files that had to change in every commit that put such a record on file (42adba5,
# 7160f2c, 2dfbfbd, 9fa6d84): the documents that carry its generated lines, the log, and
# the two test files that name the records they hold. A run did read these.
# The last two are pages written from the rig records on file (D229, D241), which did
# not exist when a rig record was last committed: a new record changes both, a test
# holds each to what its script writes, and a commit of records that could not carry
# them would leave a holder at which that test fails (D241).
REGISTRATION = (
    "docs/REPRODUCE.md",
    "docs/CI-RUNS.md",
    "docs/DECISIONS.md",
    "tests/test_repro_record.py",
    "tests/test_repro_runs.py",
    "docs/RIG-INPUTS-EQUAL.md",
    "docs/RIG-RUN-ENVELOPE.md",
    # D261: D258's record and page list which records hold the present hash of a file,
    # the profile among them; D254's page scans that record and prints figures of the
    # profile. Each is written by a script and held to it by a test and by `commit`.
    "docs/PROFILE-ONE-SHARE-DECISION.md",
    "tests/fixtures/repro/owner_decision_packets.json",
    "docs/OWNER-DECISION-PACKETS.md",
)
# The files a script writes from the records on file, in the order in which each comes
# after what it reads: (name, script, arguments to write, arguments to check, paths).
# The packets precede D254's page: that page scans the packet record's exact payload.
GENERATED = (
    ("repro-runs", "scripts/repro_runs.py", (), ("--check",), ("docs/REPRODUCE.md",)),
    (
        "dataset-tests-profile-doc",
        "scripts/dataset_tests_profile_doc.py",
        (),
        ("--check",),
        ("docs/REPRODUCE.md",),
    ),
    (
        "rig-inputs-equal-doc",
        "scripts/rig_inputs_equal.py",
        ("doc",),
        ("doc", "--check"),
        ("docs/RIG-INPUTS-EQUAL.md",),
    ),
    (
        "rig-run-envelope-doc",
        "scripts/rig_run_envelope.py",
        ("doc",),
        ("doc", "--check"),
        ("docs/RIG-RUN-ENVELOPE.md",),
    ),
    (
        "owner-decision-packets",
        "scripts/owner_decision_packets.py",
        (),
        ("--check",),
        ("tests/fixtures/repro/owner_decision_packets.json", "docs/OWNER-DECISION-PACKETS.md"),
    ),
    (
        "dataset-tests-one-share-decision",
        "scripts/profile_one_share_decision.py",
        (),
        ("--check",),
        ("docs/PROFILE-ONE-SHARE-DECISION.md",),
    ),
)
REGISTER_DECISION = "D261"


# Cross-output dependencies inside GENERATED. The owner-packet scan and the one-share
# page's scan for files naming `profile_one_share` both read the working copy, compressed
# payloads included, so every other generated file can move either of them. That makes
# the last two a cycle in the worst case, not an order a hand-written row can promise.
# Registration therefore walks dependency components to a byte fixedpoint instead of
# trusting one pass.
def _generated_dependencies(generated=GENERATED) -> dict[str, set[str]]:
    scripts = [g[1] for g in generated]
    owner = "scripts/owner_decision_packets.py"
    one_share = "scripts/profile_one_share_decision.py"
    deps = {scan: set(scripts) - {scan} for scan in (owner, one_share) if scan in scripts}
    producer = {}
    for script in scripts:
        for path in next(g[4] for g in generated if g[1] == script):
            if path in producer and producer[path] != script:
                deps.setdefault(script, set()).add(producer[path])
            producer.setdefault(path, script)
    return {s: d & set(scripts) for s, d in deps.items() if d & set(scripts)}


def generated_components(generated=GENERATED) -> list[tuple[list[str], bool]]:
    """Dependency components of GENERATED, upstream first; each cyclic one is marked."""
    scripts = [g[1] for g in generated]
    deps = {s: _generated_dependencies(generated).get(s, set()) for s in scripts}
    index, low, at, stack, on, out = {}, {}, [0], [], set(), []

    def visit(n: str) -> None:
        index[n] = low[n] = at[0]
        at[0] += 1
        stack.append(n)
        on.add(n)
        for d in deps[n]:
            if d not in index:
                visit(d)
                low[n] = min(low[n], low[d])
            elif d in on:
                low[n] = min(low[n], index[d])
        if low[n] == index[n]:
            comp = []
            while stack and (x := stack.pop()) != n:
                comp.append(x)
                on.remove(x)
            if stack or x == n:
                comp.append(n)
                on.discard(n)
            out.append(comp)

    for s in scripts:
        if s not in index:
            visit(s)
    where = {s: i for i, comp in enumerate(out) for s in comp}
    comp_deps = {
        i: {where[d] for s in comp for d in deps[s] if where[d] != i} for i, comp in enumerate(out)
    }
    done, ordered = set(), []
    while len(ordered) < len(out):
        ready = [i for i in comp_deps if i not in done and comp_deps[i] <= done]
        if not ready:  # a cycle the Tarjan pass did not nest; keep the declared order
            ready = [i for i in comp_deps if i not in done]
        i = min(ready, key=lambda x: min(scripts.index(s) for s in out[x]))
        ordered.append(out[i])
        done.add(i)
    return [
        ([s for s in scripts if s in comp], len(comp) > 1 or comp[0] in deps[comp[0]])
        for comp in ordered
    ]


def _generated_state(repo: Path, generated=GENERATED) -> dict[str, str | None]:
    return {
        path: _sha256(repo / path) if (repo / path).is_file() else None
        for *_, paths in generated
        for path in paths
    }


def regenerate_fixedpoint(
    repo: Path,
    say: Callable[[str], None],
    runner: Callable[[Path, str, tuple[str, ...]], tuple[int, str]],
    generated=GENERATED,
    max_passes: int = 5,
) -> int:
    """Write GENERATED in dependency order until a whole pass moves no output byte."""
    dependencies = _generated_dependencies(generated)
    rows = {g[1]: g for g in generated}
    stale = set(rows)
    for pass_n in range(1, max_passes + 1):
        before = _generated_state(repo, generated)
        moved_scripts = set()
        for component, cyclic in generated_components(generated):
            for script in component:
                if script not in stale:
                    continue
                name, _, write, _, paths = rows[script]
                have = {p: _sha256(repo / p) if (repo / p).is_file() else None for p in paths}
                code, text = runner(repo, script, write)
                if code != 0:
                    last = text.splitlines()[-1] if text else "no output"
                    say(
                        f"evidence: {script} did not write {', '.join(paths)} (exit {code}): {last}"
                    )
                    return 1
                moved = [
                    p
                    for p in paths
                    if (_sha256(repo / p) if (repo / p).is_file() else None) != have[p]
                ]
                if moved:
                    moved_scripts.add(script)
                    say(
                        f"evidence: {name}: wrote {', '.join(moved)} again"
                        + (f" (pass {pass_n}, cyclic component)" if cyclic else f" (pass {pass_n})")
                    )
                elif pass_n == 1:
                    say(f"evidence: {name}: nothing moved")
        if not moved_scripts or _generated_state(repo, generated) == before:
            say(f"evidence: generated fixedpoint reached after {pass_n} pass(es)")
            return 0
        stale = set()
        for component, cyclic in generated_components(generated):
            inside = set(component)
            if cyclic and inside & moved_scripts:
                stale.update(inside)
            else:
                stale.update(s for s in inside if dependencies.get(s, set()) & moved_scripts)
        if not stale:
            say(f"evidence: generated fixedpoint reached after {pass_n} pass(es)")
            return 0
    say(f"evidence: generated files still move after {max_passes} passes: no fixedpoint")
    return 1


# The record and the page of scripts/owner_decision_packets.py (D258) list, for each file
# an option edits, the working-copy files git sees that hold its hash. A record of a run holds the
# hashes of what it read, so a record placed here is a new holder there, a test holds
# both files to what their script writes, and a commit of records that could not carry
# them leaves a holder at which that test fails: D241's reason, found for these two by
# placing the timing of the thirteenth wave's first holder (D270).
HOLDER_SCAN = (
    "tests/fixtures/repro/owner_decision_packets.json",
    "docs/OWNER-DECISION-PACKETS.md",
)
# D261 put both among REGISTRATION already, with D254's page; the name is kept for the
# test that places a timing (tests/test_evidence_placement.py), and nothing is listed twice.
REGISTRATION += tuple(p for p in HOLDER_SCAN if p not in REGISTRATION)
# What a rig run's manifest hashes (scripts/repro_record.py, RIG_INPUTS), as paths.
RIG_PATHS = (
    "src",
    "rig/compose.yaml",
    "rig/Dockerfile",
    "rig/requirements.txt",
    "rig/config",
    "scripts/rig_run.py",
    "uv.lock",
)
HOLDS = ("exact", "same-content", "evidence-only", "inputs-equal")
# A record of a hosted run at a holder (D201, scripts/post_holder_record.py): the folder
# is named for the commit the holder releases, the file for the run.
OBSERVATION = re.compile(re.escape(rm.OBSERVATIONS_DIR) + r"/([0-9a-f]{40})/[1-9][0-9]*\.json")
# The roles of a commit that is a holder still: the commit of the two release records,
# and a commit on top of it that adds observations of it.
HELD = ("holder", "observation")
SHOWN = 10

# Where HEAD can be in the order, and the step that follows from there.
ORDER = (
    (
        "content",
        "C, the last commit of work",
        "`make release-holder-preflight`, `make release-holder`",
    ),
    ("runs", "H1, a holder with no record of every run", "`run KIND` for each, then `collect`"),
    (
        "collected",
        "the records are in the working copy",
        "`register`, the names and the entry by hand, `register` again, then `commit`",
    ),
    ("evidence", "E, the commit of the records alone", "`make release-holder` again"),
    (
        "final",
        "H2, a holder whose records hold and passed, with or without observations of it on top",
        "`make release-holder-verify`",
    ),
)


class EvidenceError(Exception):
    pass


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise EvidenceError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def _try(repo: Path, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve(repo: Path, name: str) -> str | None:
    """The full id of a commit a record names (some name it by seven characters)."""
    out = _try(repo, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    return out.strip() if out else None


# Paths ---------------------------------------------------------------------------------


def path_class(path: str) -> str | None:
    """`record`, `registration`, or None for a file a run reads and no record explains."""
    for pattern in RECORD_PATTERNS:
        if fnmatchcase(path, pattern) and path.count("/") == pattern.count("/"):
            return "record"
    return "registration" if path in REGISTRATION else None


def changed(repo: Path, a: str, b: str, *only: str, observed: str | None = None) -> list[str]:
    """The paths whose bytes or mode differ between two commits, the two release records
    left out: those are the holder's, and say nothing of what a run read.

    `observed` is the full id of a release commit: the folder of the observations of its
    holders is left out as well, as `release_manifest.content_digest` leaves it out for
    the holder's own rule (D201), and no other folder of observations is.
    """
    out = _git(repo, "diff", "--name-only", "-z", "--no-renames", a, b, "--", *only)
    left_out = rm.observation_prefix(observed) if observed else None
    return sorted(
        p
        for p in out.split("\0")
        if p and p not in rm.RECORD_PATHS and not (left_out and p.startswith(left_out))
    )


def evidence_only(repo: Path, commit: str) -> bool:
    """True if the commit has one parent, differs from it in EVIDENCE_PATHS alone, and in
    at least one record of a run: a commit of records of runs. A commit that changes
    only the files that register one (a line of the log, say) is work."""
    ps = rh.parents(repo, commit)
    if len(ps) != 1:
        return False
    classes = [path_class(p) for p in changed(repo, ps[0], commit)]
    return "record" in classes and all(classes)


def _observes(repo: Path, commit: str) -> bool:
    """True if a commit with one parent changes a file under the folder of observations."""
    prefix = rm.OBSERVATIONS_DIR + "/"
    ps = rh.parents(repo, commit)
    out = _git(repo, "diff", "--name-only", "-z", "--no-renames", ps[0], commit, "--")
    return any(p.startswith(prefix) for p in out.split("\0"))


def chain(repo: Path, ref: str = "HEAD") -> dict:
    """`ref` walked back over holders, observations and evidence commits to the last
    commit of work.

    Which commits are a holder's is not decided here: `release_holder.release_commit`
    says which commit a commit releases and `release_holder.holders_of` which commits
    lie between the two, so a commit of observations is walked over exactly when the
    holder's rule walks over it (D201): one that adds files under the folder of the
    commit released under it and nothing else. Such a commit has the role `observation`
    and the commit of the two release records `holder`; each names the commit it is
    `of`. A commit that touches the folder of any other release commit is work here as
    it is there.
    """
    top = commit = rh.head_of(repo, ref)
    steps: list[dict] = []
    while True:
        released = rh.release_commit(repo, commit)
        for held in rh.holders_of(repo, commit):
            role = "observation" if _observes(repo, held) else "holder"
            steps.append({"commit": held, "role": role, "of": released})
        commit = released
        if not evidence_only(repo, commit):
            return {"ref": top, "steps": steps, "content_commit": commit}
        steps.append({"commit": commit, "role": "evidence"})
        commit = rh.parents(repo, commit)[0]


def _held_length(walked: dict) -> int:
    """How many steps, from the ref down, are the holder's (HELD)."""
    n = 0
    for step in walked["steps"]:
        if step["role"] not in HELD:
            break
        n += 1
    return n


def observation_problems(repo: Path, ref: str = "HEAD") -> list[str]:
    """What scripts/post_holder_record.py says against the observations `ref` holds of
    the commit it releases: the files, then the history. Reads git and nothing else."""
    at = rh.head_of(repo, ref)
    released = rh.release_commit(repo, at)
    why = phr.tree_problems(repo, at, only=released)
    return why if why else phr.history_problems(repo, at, only=released)


def holds_records(walked: dict) -> bool:
    """True if the ref of a walked chain is a holder: the commits from it down to the
    commit it releases are the holder's (HELD), and one of them is the commit of the two
    release records. Observations on a commit that has no such commit under them make no
    holder, and `release_holder.py status` says the same of that tip."""
    return "holder" in [s["role"] for s in walked["steps"][: _held_length(walked)]]


@functools.lru_cache(maxsize=256)
def _released(repo: str, at: str) -> tuple[str, frozenset[str]]:
    """For a commit by its full id: the commit it releases, and every commit released by
    a holder in the chain under it. A commit's history does not change, so this is kept."""
    walked = chain(Path(repo), at)
    return rh.release_commit(Path(repo), at), frozenset(
        s["of"] for s in walked["steps"] if "of" in s
    )


def tree_digest(repo: Path, ref: str = "HEAD") -> str:
    """One hash for the files a run at `ref` is a run of: every file but the two release
    records and the observations of the commit `ref` releases. The same at a holder and
    at a commit of observations on top of it, as the holder's rule has it."""
    at = rh.head_of(repo, ref)
    return rm.content_digest(repo, at, observed=rh.release_commit(repo, at))


# What a record is worth at a ref --------------------------------------------------------


def relation(repo: Path, named: str, ref: str, inputs_moved: list[str] | None = None) -> dict:
    """How the files of the commit a record names differ from those of `ref`.

    `inputs_moved` is, for a kind that reads a known set of files, the ones of that set
    that differ; None for a kind that reads the whole tree.
    """
    at = rh.head_of(repo, ref)
    commit = resolve(repo, named)
    if commit is None:
        return {"class": "unknown", "holds": False, "named": named, "in_history": None}
    in_history = (
        subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, at],
            capture_output=True,
        ).returncode
        == 0
    )
    released, in_chain = _released(str(repo), at)
    paths = changed(repo, commit, at, observed=released)

    def klass(path: str) -> str | None:
        m = OBSERVATION.fullmatch(path)
        return "observation" if m and m.group(1) in in_chain else path_class(path)

    by = {
        k: [p for p in paths if klass(p) == k]
        for k in ("record", "registration", "observation", None)
    }
    other = by[None]
    if commit == at:
        cls = "exact"
    elif not paths:
        cls = "same-content"
    elif not other:
        cls = "evidence-only"
    elif inputs_moved is not None and not inputs_moved:
        cls = "inputs-equal"
    else:
        cls = "stale"
    out = {
        "class": cls,
        "holds": cls in HOLDS and in_history,
        "named": named,
        "commit": commit,
        "in_history": in_history,
        "records_moved": by["record"],
        "registration_moved": by["registration"],
        "observations_moved": by["observation"],
        "other_moved": len(other),
        "other_moved_first": other[:SHOWN],
    }
    if inputs_moved is not None:
        out["inputs_moved"] = inputs_moved
    return out


# The kinds of record --------------------------------------------------------------------


def _fresh(body: dict) -> dict:
    passed = (
        body.get("verdict") == "reproduced"
        and body.get("exit_status") == 0
        and body.get("source_worktree_dirty") is False
    )
    return {
        "commit": body.get("commit"),
        "passed": passed,
        "verdict": body.get("verdict"),
        "says": f"{len(body.get('scope') or [])} steps"
        + (
            f", not requested: {', '.join(body['not_requested'])}"
            if body.get("not_requested")
            else ""
        )
        + ("; made from a working copy with changes" if body.get("source_worktree_dirty") else ""),
    }


def _rig(body: dict) -> dict:
    integrity = body.get("integrity") or {}
    codes = body.get("agent_exit_codes") or {}
    passed = (
        integrity.get("ok") is True
        and bool(codes)
        and not any(codes.values())
        and body.get("source_worktree_dirty") is False
    )
    return {
        "commit": body.get("commit"),
        "passed": passed,
        "verdict": "passed" if passed else "not passed",
        "says": f"integrity ok: {integrity.get('ok')}",
    }


def _profile(body: dict) -> dict:
    runs = body.get("runs") or {}
    memo, no_memo, cmp = runs.get("memo") or {}, runs.get("no_memo"), body.get("comparison")
    passed = (
        memo.get("ok") is True
        and (body.get("validator") or {}).get("failed") == []
        and body.get("commit_at_start") == body.get("commit")
        and (cmp is None or cmp.get("same_outcomes") is True)
    )
    return {
        "commit": body.get("commit"),
        "passed": passed,
        "verdict": "passed" if passed else "not passed",
        "says": "the run with the memo"
        + (" alone" if no_memo is None else " and the run without it")
        + "; whether the record agrees with itself is `make dataset-tests-profile-check`'s to say",
    }


def _ci(body: dict) -> dict:
    run = body.get("run") or {}
    passed = run.get("conclusion") == "success"
    return {
        "commit": run.get("commit"),
        "passed": passed,
        "verdict": run.get("conclusion"),
        "says": f"hosted run {run.get('id')}, attempt {run.get('attempt')}",
    }


def _rig_moved(repo: Path, body: dict, commit: str | None, at: str) -> list[str] | None:
    return changed(repo, commit, at, *RIG_PATHS) if commit else None


def _profile_moved(repo: Path, body: dict, commit: str | None, at: str) -> list[str] | None:
    """The files the record holds a hash of whose bytes at `at` are others. Read from the
    record, so it answers when the record's commit is not in the clone."""
    moved = []
    for rel, then in sorted((body.get("inputs") or {}).items()):
        r = subprocess.run(["git", "-C", str(repo), "show", f"{at}:{rel}"], capture_output=True)
        if r.returncode != 0 or hashlib.sha256(r.stdout).hexdigest() != then:
            moved.append(rel)
    return moved


KINDS: dict[str, dict] = {
    "repro-fresh": {
        "pattern": "tests/fixtures/repro/fresh_clone*.json",
        "read": _fresh,
        "inputs": None,
        "required": True,
        "at_holder": True,
        "tree_path": "tests/fixtures/repro/fresh_clone_lanes_{short}.json",
    },
    "rig-smoke": {
        "pattern": "tests/fixtures/repro/rig_smoke_*.json",
        "read": _rig,
        "inputs": _rig_moved,
        "required": True,
        "at_holder": False,
        "tree_path": "tests/fixtures/repro/rig_smoke_{short}.json",
    },
    "dataset-profile": {
        "pattern": "artifacts/dataset_tests/profile.json",
        "read": _profile,
        "inputs": _profile_moved,
        "required": True,
        "at_holder": False,
        "tree_path": "artifacts/dataset_tests/profile.json",
    },
    # Read when on file, never asked for: a hosted run is of a commit that was sent, and
    # this script sends nothing.
    "ci-run": {
        "pattern": "tests/fixtures/ci/runs/*.json",
        "read": _ci,
        "inputs": None,
        "required": False,
        "at_holder": True,
        "tree_path": None,
    },
}
RUNNABLE = tuple(k for k, v in KINDS.items() if v["tree_path"])


def records_at(repo: Path, ref: str, kind: str) -> dict[str, dict]:
    """The records of one kind in the commit `ref`: read from git, not the working copy."""
    pattern = KINDS[kind]["pattern"]
    names = _git(repo, "ls-tree", "-r", "--name-only", "-z", ref, "--", str(Path(pattern).parent))
    out = {}
    for path in sorted(p for p in names.split("\0") if p):
        if fnmatchcase(path, pattern) and path.count("/") == pattern.count("/"):
            try:
                out[path] = json.loads(_git(repo, "show", f"{ref}:{path}"))
            except json.JSONDecodeError:
                out[path] = {}
    return out


def read_record(repo: Path, kind: str, body: dict, ref: str) -> dict:
    spec, at = KINDS[kind], rh.head_of(repo, ref)
    facts = spec["read"](body)
    named = str(facts["commit"] or "")
    commit = resolve(repo, named) if named else None
    moved = spec["inputs"](repo, body, commit, at) if spec["inputs"] else None
    rel = relation(repo, named, ref, moved) if named else {"class": "unknown", "holds": False}
    if (
        rel["class"] == "unknown"
        and moved is not None
        and not moved
        and spec["inputs"] is _profile_moved
    ):
        # The hashes are in the record: they hold against the ref without the commit. But
        # a commit no reader can fetch is not in the history, so the record does not hold.
        rel["inputs_moved"] = moved
    return {**facts, "relation": rel, "counts": bool(rel["holds"] and facts["passed"])}


def entered(repo: Path, path: str, named: str, ref: str = "HEAD") -> dict:
    """The commit of `ref`'s history that last wrote `path`, and whether the record came
    in by the order: in a commit of records alone, made on the files of the commit the
    record names. Anything else is `out-of-order`: a record copied into a commit of work,
    or into a commit of records of another tree. Reads git."""
    out = _try(repo, "log", "-1", "--format=%H", rh.head_of(repo, ref), "--", path)
    commit = (out or "").strip()
    if not commit:
        return {"commit": None, "word": "unknown"}
    ps, of = rh.parents(repo, commit), resolve(repo, named)
    in_order = (
        of is not None
        and len(ps) == 1
        and evidence_only(repo, commit)
        and not changed(repo, of, ps[0], observed=rh.release_commit(repo, ps[0]))
    )
    return {"commit": commit, "word": "in-order" if in_order else "out-of-order"}


def status(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    """Every record on file at `ref` and what it is worth there. `ok` needs a holder and,
    for each kind that is asked for, a record that holds and passed."""
    at, walked = rh.head_of(repo, ref), chain(repo, ref)
    kinds, missing = {}, []
    for kind, spec in KINDS.items():
        found = {
            path: read_record(repo, kind, body, ref)
            for path, body in records_at(repo, ref, kind).items()
        }
        counting = sorted(p for p, r in found.items() if r["counts"])
        for p in counting:
            found[p]["entered"] = entered(repo, p, str(found[p]["commit"]), ref)
        failed_here = sorted(
            p for p, r in found.items() if r["relation"]["holds"] and not r["passed"]
        )
        kinds[kind] = {
            "required": spec["required"],
            "counting": counting,
            "out_of_order": [p for p in counting if found[p]["entered"]["word"] != "in-order"],
            "held_and_not_passed": failed_here,
            "records": found,
        }
        if spec["required"] and not counting:
            missing.append(kind)
    is_holder = holds_records(walked)
    # The holder's rule leaves the folder of its observations out of the content hash and
    # has scripts/post_holder_record.py say what the folder may hold. The same here: a
    # tip that holds observations of the commit it releases is ok only if they check.
    held = walked["steps"][: _held_length(walked)]
    observed = [s["commit"] for s in held if s["role"] == "observation"]
    bad = observation_problems(repo, at) if observed else []
    return {
        "schema": SCHEMA,
        "ref": at,
        "is_holder": is_holder,
        "releases": rh.release_commit(repo, ref),
        "chain": walked,
        "kinds": kinds,
        "missing": missing,
        "observations": observed,
        "observation_problems": bad,
        "ok": is_holder and not missing and not bad,
    }


def status_lines(report: dict) -> list[str]:
    lines = [
        f"evidence: {report['ref'][:12]} "
        + (
            f"is a holder of {report['releases'][:12]}"
            if report["is_holder"]
            else "is not a holder"
        )
    ]
    for step in report["chain"]["steps"]:
        of = f" of {step['of'][:12]}" if "of" in step else ""
        lines.append(f"evidence:   {step['commit'][:12]} {step['role']}{of}")
    lines.append(f"evidence:   {report['chain']['content_commit'][:12]} the last commit of work")
    for kind, k in report["kinds"].items():
        asked = "" if k["required"] else " (not asked for)"
        lines.append(
            f"evidence: {kind}{asked}: {len(k['counting'])} of {len(k['records'])} hold and passed"
        )
        for path, r in k["records"].items():
            rel = r["relation"]
            if not rel["holds"] and (k["counting"] or not k["required"]):
                continue  # records of earlier trees: counted above, listed only when a
                # kind that is asked for has nothing else
            what = f"  {path}: of {str(r['commit'])[:12]}, {rel['class']}"
            if rel.get("in_history") is False:
                what += ", its commit is not in the history (does not hold)"
            moved = (
                rel.get("records_moved", [])
                + rel.get("registration_moved", [])
                + rel.get("observations_moved", [])
            )
            if rel["class"] == "evidence-only":
                what += f" ({len(moved)} paths: {', '.join(moved[:SHOWN])})"
            if rel["class"] == "inputs-equal":
                what += f" ({rel['other_moved']} other paths moved, none it reads)"
            if rel["class"] == "stale":
                moved = rel.get("inputs_moved") or rel["other_moved_first"]
                n = len(rel.get("inputs_moved") or []) or rel["other_moved"]
                what += f" ({n} paths it read moved: {', '.join(moved[:3])}"
                what += ", ...)" if n > 3 else ")"
            lines.append(f"evidence: {what}; {r['verdict']}; {r['says']}")
            came = r.get("entered")
            if came and came["word"] != "in-order":
                lines.append(
                    f"evidence:     it came into the tree in {str(came['commit'])[:12]}, which is "
                    "not a commit of records made on the files of the commit it names "
                    f"({came['word']}): the order was not walked for it ({REGISTER_DECISION})"
                )
        for path in k["held_and_not_passed"]:
            lines.append(f"evidence:   {path} is of this tree and did not pass")
    for kind in report["missing"]:
        lines.append(f"evidence: no record of {kind} that holds at this commit and passed")
    if report.get("observations"):
        n = len(report["observations"])
        lines.append(
            f"evidence: {n} commits of observations on top of the holder (D201), left out of "
            "every comparison as the holder's rule leaves them out"
            + (": their files check" if not report["observation_problems"] else "")
        )
    for why in report.get("observation_problems", []):
        lines.append(f"evidence: an observation does not check: {why}")
    return lines


# The note of the runs -------------------------------------------------------------------


def git_dir(repo: Path) -> Path:
    return (repo / _git(repo, "rev-parse", "--git-common-dir").strip()).resolve()


def ledger_path(repo: Path) -> Path:
    return git_dir(repo) / LEDGER_NAME


def dirty(repo: Path) -> list[str]:
    out = _git(repo, "status", "--porcelain", "-z", "--untracked-files=all")
    return sorted(e[3:] for e in out.split("\0") if e)


class Ledger:
    """What was run at one tree, attempt by attempt, kept beside the clone's git files."""

    def __init__(self, repo: Path, body: dict):
        self.repo, self.body = repo, body

    @classmethod
    def open(cls, repo: Path, new: bool = False) -> Ledger:
        head, path = rh.head_of(repo), ledger_path(repo)
        digest = tree_digest(repo, head)
        if path.exists():
            body = json.loads(path.read_text())
            if body.get("schema") == SCHEMA and body.get("content_sha256") == digest:
                return cls(repo, body)
            if not new:
                raise EvidenceError(
                    f"the note of the runs is of {str(body.get('commit'))[:12]}, whose files are "
                    f"not HEAD's: nothing of it is used. --new moves it aside and starts one."
                )
            aside = path.with_name(
                f"{path.name}.{str(body.get('content_sha256'))[:12]}.{int(time.time())}"
            )
            path.rename(aside)
            print(f"evidence: the note of another tree is now {aside.name}")
        body = {
            "schema": SCHEMA,
            "what": "The runs made at one tree for scripts/release_evidence.py. Not a record: "
            "the records are the files it names.",
            "commit": head,
            "content_sha256": digest,
            "started_utc": _utc(),
            "kinds": {},
        }
        ledger = cls(repo, body)
        ledger.save()
        return ledger

    def save(self) -> None:
        path = ledger_path(self.repo)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(self.body, indent=1) + "\n")
        tmp.replace(path)

    @property
    def scratch(self) -> Path:
        return git_dir(self.repo) / SCRATCH_NAME / self.body["content_sha256"][:12]

    def attempts(self, kind: str) -> list[dict]:
        return self.body["kinds"].setdefault(kind, {"attempts": []})["attempts"]

    def last(self, kind: str) -> dict | None:
        return (self.attempts(kind) or [None])[-1]

    def file_holds(self, attempt: dict) -> bool:
        """The file the attempt wrote is on disk with the bytes the note has."""
        f = attempt.get("file")
        return bool(f) and Path(f).is_file() and _sha256(Path(f)) == attempt.get("sha256")


def _alive(pid: object) -> bool:
    return isinstance(pid, int) and not isinstance(pid, bool) and pid > 0 and rh._alive(pid)


def attempt_line(kind: str, a: dict) -> str:
    """One attempt of the note in one line: what it is now and every time it stopped."""
    stops = a.get("stops") or []
    if a["state"] == "ended":
        now = f"ended, exit {a.get('returncode')}, {a.get('verdict')}"
    elif a["state"] == "running" and _alive(a.get("pid")):
        now = f"running in process {a['pid']} since {a.get('started_utc')}"
    elif a["state"] == "running":
        now = (
            f"began {a.get('started_utc')} and did not end: process {a.get('pid', 'not noted')} "
            f"is gone and wrote no end. `run {kind}` takes it up"
        )
    else:
        now = f"stopped ({a.get('why') or (stops[-1]['why'] if stops else 'no reason noted')}). "
        now += f"`run {kind}` takes it up"
    taken = len(a.get("taken_up_utc") or [])
    more = f"; stopped and taken up {taken} time(s)" if taken else ""
    return f"{kind} attempt {a['n']}: {now}{more}"


def _note_of_this_tree(repo: Path) -> dict | None:
    """The note of the runs if it is of HEAD's files; never made, never changed."""
    path = ledger_path(repo)
    try:
        body = json.loads(path.read_text()) if path.exists() else None
    except json.JSONDecodeError:
        return None
    if not body or body.get("schema") != SCHEMA or body.get("content_sha256") != tree_digest(repo):
        return None
    return body


def ended_in_note(repo: Path) -> dict[str, dict]:
    """For each kind whose last attempt at this tree ended: that attempt."""
    body = _note_of_this_tree(repo) or {}
    last = {k: (v.get("attempts") or [None])[-1] for k, v in (body.get("kinds") or {}).items()}
    return {k: a for k, a in last.items() if a and a["state"] == "ended"}


def note_lines(repo: Path) -> list[str]:
    """What the note of the runs holds, attempt by attempt. Reads one file, writes nothing.

    The note is in the git directory, so nothing in the working copy or in `status`
    shows a run that stopped. Without this the only sign of one was the next `run`."""
    path = ledger_path(repo)
    if not path.exists():
        return []
    try:
        body = json.loads(path.read_text())
    except json.JSONDecodeError:
        return [f"evidence: the note of the runs ({path.name}) is not JSON and is not read"]
    if body.get("schema") != SCHEMA or body.get("content_sha256") != tree_digest(repo):
        return [
            f"evidence: the note of the runs is of {str(body.get('commit'))[:12]}, whose files "
            "are not HEAD's: nothing of it is used (`run KIND --new` moves it aside)"
        ]
    lines = [f"evidence: the note of the runs at this tree (began {body.get('started_utc')}):"]
    for kind in RUNNABLE:
        for a in (body.get("kinds") or {}).get(kind, {}).get("attempts", []):
            lines.append(f"evidence:   {attempt_line(kind, a)}")
    if len(lines) == 1:
        lines.append("evidence:   no attempt")
    return lines


def load_now() -> dict:
    """The load averages and the processors, as the clone's script reads them."""
    import fresh_clone_repro as fc

    reading, n = fc.load_reading(), fc.cpus()
    return {"loadavg": reading, "cpus": n, "quiet": fc.quiet(reading, n)}


def running_beside(ledger: Ledger, kind: str) -> list[str]:
    """The other kinds with an attempt a live process is running now, as sentences."""
    out = []
    for other in RUNNABLE:
        # Read, not `attempts`: that would write a kind nothing ran into the note.
        for a in (ledger.body["kinds"].get(other) or {}).get("attempts") or []:
            if other != kind and a.get("state") == "running" and _alive(a.get("pid")):
                out.append(
                    f"began while attempt {a['n']} of {other} was running on the same "
                    "machine (noted by release_evidence.py)"
                )
    return out


def command(
    kind: str,
    out: Path,
    scratch: Path,
    n: int,
    with_dataset: bool = False,
    disclosed: tuple[str, ...] = (),
    require_quiet: bool = False,
    wait_quiet: float | None = None,
    refusals: Path | None = None,
) -> list[str]:
    """The command of one run. Every path it writes is under `scratch`, outside the tree.

    `with_dataset` asks the clone for every step it has, `dataset` included, which is not
    one of its defaults (D216): the report then says nothing under `not_requested`."""
    if kind == "repro-fresh":
        cmd = ["uv", "run", "python", "scripts/fresh_clone_repro.py", "--lanes"]
        if with_dataset:
            import fresh_clone_repro

            cmd += ["--steps", ",".join(fresh_clone_repro.NAMES)]
        cmd += ["--keep", str(scratch / f"clone-{n}"), "--report", str(out)]
        cmd += ["--logs", str(scratch / f"logs-{n}")]
        for text in disclosed:
            cmd += ["--disclose", text]
        if wait_quiet is not None:
            cmd += ["--wait-quiet", str(wait_quiet)]
        if require_quiet:
            cmd.append("--require-quiet")
        if refusals is not None:
            cmd += ["--refusals", str(refusals)]
        if out.with_name(out.name + ".partial").exists():
            cmd.append("--resume")
        return cmd
    if kind == "rig-smoke":
        return [
            "make",
            "rig-smoke-record",
            f"RIG_RECORD_OUT={out}",
            f"RIG_RECORD_LOG={scratch / f'rig-smoke-{n}.log'}",
        ]
    if kind == "dataset-profile":
        cmd = ["uv", "run", "--group", "dataset", "python", "scripts/dataset_tests_profile.py"]
        return [
            *cmd,
            "--out",
            str(out),
            "--progress",
            str(scratch / f"dataset-profile-{n}.progress.json"),
        ]
    raise EvidenceError(f"{kind} is not a kind this script runs")


def run_problems(repo: Path, kind: str) -> list[str]:
    """Why a run is not started."""
    found = []
    if kind not in RUNNABLE:
        return [f"{kind} is not one of {', '.join(RUNNABLE)}"]
    if rh.in_progress(repo):
        found.append(f"{', '.join(rh.in_progress(repo))} in progress")
    paths = dirty(repo)
    if paths:
        found.append(
            f"the working copy has {len(paths)} changes ({', '.join(paths[:5])}): a record names a "
            "commit, and the runs write nothing into the tree"
        )
    if KINDS[kind]["at_holder"] and not rh.holders_of(repo):
        found.append(
            "HEAD is not a holder: `make validate` fails here on the two holder tests, so the "
            "report would be `failed` whatever else is true (D188). `make release-holder` first"
        )
    return found


def run(
    repo: Path,
    kind: str,
    again: bool = False,
    new: bool = False,
    dry_run: bool = False,
    runner: Callable[[list[str], Path], int] | None = None,
    say: Callable[[str], None] = print,
    with_dataset: bool = False,
    disclose: tuple[str, ...] = (),
    disclose_none: bool = False,
    require_quiet: bool = False,
    wait_quiet: float | None = None,
    refusals: Path | None = None,
    load: Callable[[], dict] = load_now,
) -> int:
    problems = run_problems(repo, kind)
    if with_dataset and kind != "repro-fresh":
        problems.append("--with-dataset is a step of the clone: it goes with repro-fresh alone")
    if disclose_none and disclose:
        problems.append("--disclose-none and --disclose do not go together")
    if wait_quiet is not None and kind != "repro-fresh":
        problems.append("--wait-quiet is a step of the clone: it goes with repro-fresh alone")
    if wait_quiet is not None and wait_quiet < 0:
        problems.append("--wait-quiet takes a number of seconds that is not negative")
    if problems:
        for line in problems:
            say(f"evidence: {line}")
        return 2
    # The clone's own quiet gate decides at its start, after its wait; a refusal it writes
    # is not an attempt here either. The other kinds have no such gate, so their preflight
    # refusal is written to the same file in the clone's schema.
    refusals = refusals or git_dir(repo) / "lacuna-release-refusals.jsonl"
    place = refusals.resolve()
    if place.is_relative_to(repo.resolve()) and not place.is_relative_to(git_dir(repo)):
        say(f"evidence: --refusals is inside the working copy: {refusals}")
        return 2
    refusals = place
    now = load()
    if require_quiet and kind != "repro-fresh" and not dry_run and not now["quiet"]:
        import fresh_clone_repro as fc

        head = rh.head_of(repo)
        fc.refused_before(refusals, head)  # a malformed file stops before it is appended to
        line = fc.refusal(head, now["loadavg"], None)
        line["cpus"], line["kind"] = now["cpus"], kind
        fc.note_refusal(refusals, line)
        say(
            f"evidence: {kind} is not started: the load averages are {now['loadavg']} on "
            f"{now['cpus']} processor(s), which is not quiet by the clone's rule. No "
            f"attempt is written; the refusal is a line of {refusals.name}."
        )
        return 4
    existed = ledger_path(repo).exists()
    ledger = Ledger.open(repo, new)
    head, last = rh.head_of(repo), ledger.last(kind)
    if last and last["state"] == "ended" and not again:
        say(
            f"evidence: {kind} ended at this tree (attempt {last['n']}, exit {last['returncode']}, "
            f"{last.get('verdict')}). It is not run again without --again, and the attempt "
            "stays in the note."
        )
        return 0 if last.get("passed") else 1
    if last and last["state"] != "ended":
        attempt = last
        before_attempt = copy.deepcopy(attempt)
        pid = attempt.get("pid")
        if attempt["state"] == "running" and _alive(pid) and pid != os.getpid():
            say(
                f"evidence: attempt {attempt['n']} of {kind} is being run by process {pid} "
                f"(since {attempt.get('started_utc')}): two runs would write the same files. "
                "It is taken up when that process is gone."
            )
            return 2
        if attempt["state"] == "running" and not dry_run:
            # The process that began it ended without a word (a signal, a closed session).
            attempt.setdefault("stops", []).append(
                {"seen_utc": _utc(), "why": f"process {pid} was gone and had written no end"}
            )
        attempt["taken_up_utc"] = attempt.get("taken_up_utc", []) + [_utc()]
        say(f"evidence: taking up attempt {attempt['n']} of {kind}, which did not end")
    else:
        attempt = {"n": len(ledger.attempts(kind)) + 1, "state": "running", "started_utc": _utc()}
        attempt["commit"] = head
        if kind == "repro-fresh":
            attempt["with_dataset"] = with_dataset
        ledger.attempts(kind).append(attempt)
        before_attempt = None
    # A run that is taken up keeps the steps it was started with: the report's own
    # --resume refuses another list, and a step is not added to a run that began without.
    asked = bool(attempt.get("with_dataset"))
    if kind == "repro-fresh" and asked != with_dataset:
        say(
            f"evidence: attempt {attempt['n']} was started "
            f"{'with' if asked else 'without'} the dataset step and is taken up so"
        )
    if disclose_none:
        import fresh_clone_repro as fc

        disclose = (*disclose, fc.NOTHING_ELSE)
    # What is said of the machine at each start is kept, and handed to the clone's report.
    said = attempt.setdefault("disclosed", [])
    said += [t for t in (*disclose, *running_beside(ledger, kind)) if t not in said]
    out = ledger.scratch / f"{kind}-{attempt['n']}.json"
    cmd = command(
        kind,
        out,
        ledger.scratch,
        attempt["n"],
        asked,
        tuple(said),
        require_quiet=require_quiet,
        wait_quiet=wait_quiet,
        refusals=refusals if kind == "repro-fresh" else None,
    )
    attempt["command"] = cmd
    say(f"evidence: {' '.join(cmd)}")
    if dry_run:
        if not existed:
            ledger_path(repo).unlink()
        return 0
    ledger.scratch.mkdir(parents=True, exist_ok=True)
    attempt["state"] = "running"
    attempt["pid"] = os.getpid()
    attempt.setdefault("load_at_each_start", []).append(load())
    ledger.save()
    runner = runner or (lambda c, cwd: subprocess.run(c, cwd=cwd).returncode)
    try:
        code = runner(cmd, repo)
    except KeyboardInterrupt:
        attempt["state"] = "stopped"
        attempt.setdefault("stops", []).append({"seen_utc": _utc(), "why": "interrupted"})
        ledger.save()
        say(f"evidence: {kind} stopped; `run {kind}` takes it up")
        return 3
    partial = out.with_name(out.name + ".partial")
    if kind == "repro-fresh" and require_quiet and code == 4 and not out.exists():
        # fresh_clone_repro's exit 4 is its refusal before cloning: no evidence attempt.
        mine = ledger.attempts(kind)
        if before_attempt is None:
            mine.pop()
        else:
            mine[mine.index(attempt)] = before_attempt
        if not any((v.get("attempts") or []) for v in ledger.body["kinds"].values()):
            ledger.body["kinds"] = {}
        ledger.save()
        if not existed and not ledger.body["kinds"]:
            ledger_path(repo).unlink(missing_ok=True)
        say(
            f"evidence: {kind} was refused by the clone's quiet gate before anything was "
            f"cloned. No attempt is written; the refusal is a line of {refusals.name}."
        )
        return 4
    attempt["returncode"] = code
    attempt["ended_utc"] = _utc()
    attempt["load_at_end"] = load()
    if rh.head_of(repo) != head or dirty(repo):
        attempt["state"] = "stopped"
        attempt["why"] = "HEAD moved or the working copy changed while it ran"
        attempt.setdefault("stops", []).append({"seen_utc": _utc(), "why": attempt["why"]})
        ledger.save()
        say(f"evidence: {attempt['why']}: the run is of no one commit and is not kept as ended")
        return 3
    if partial.exists() and not out.exists():
        attempt["state"] = "stopped"
        attempt.setdefault("stops", []).append(
            {"seen_utc": _utc(), "why": f"exit {code} with a partial report"}
        )
        ledger.save()
        say(
            f"evidence: {kind} left a partial report, which is never a pass; "
            f"`run {kind}` takes it up"
        )
        return 3
    attempt["state"] = "ended"
    attempt["passed"], attempt["verdict"] = False, "no record written"
    if out.is_file():
        facts = KINDS[kind]["read"](json.loads(out.read_text()))
        named = resolve(repo, str(facts["commit"] or ""))
        of_this_tree = named is not None and not changed(repo, named, head)
        attempt.update(file=str(out), sha256=_sha256(out), record_commit=facts["commit"])
        attempt["verdict"] = facts["verdict"] if of_this_tree else "of another tree"
        attempt["passed"] = bool(facts["passed"] and of_this_tree and code == 0)
    ledger.save()
    say(f"evidence: {kind} attempt {attempt['n']} ended: exit {code}, {attempt['verdict']}")
    return 0 if attempt["passed"] else 1


def stands_on(repo: Path, kind: str, report: dict | None = None) -> list[str]:
    """For a kind that was not run at HEAD: the records in HEAD that `status` counts for
    it (they hold there and passed), each with the commit it ran and its word. Empty if
    none does. What `plan` reads when it does not ask for a kind (D229)."""
    k = (report or status(repo))["kinds"][kind]
    return [
        f"{path}, of {str(k['records'][path]['commit'])[:12]}, "
        f"{k['records'][path]['relation']['class']} here"
        for path in k["counting"]
    ]


def repeat_path(repo: Path, short: str, n: int) -> Path:
    """Where `collect --repeats` puts an earlier attempt of the clone that passed."""
    last = Path(KINDS["repro-fresh"]["tree_path"].format(short=short))
    return repo / last.with_name(f"{last.stem}_attempt{n}.json")


def collect(
    repo: Path,
    say: Callable[[str], None] = print,
    require_run: tuple[str, ...] = (),
    require_dataset_step: bool = False,
    repeats: bool = False,
) -> int:
    """Copy the last ended attempt of each kind into the tree, and name every other one.

    A kind with no attempt in the note is not a failure of the collection when `plan`
    did not ask for it: when a record in HEAD holds there and passed (`stands_on`). It is
    then said, with the record, its commit and its word, that the kind was not run at
    this tree, and the exit status is 0 if every other kind was copied (D229). Until
    D229 the exit status was 1 for such a kind, whatever `plan` had asked for, which is
    what D226 met for the rig. A kind in `require_run` is not excused by a record; an
    attempt that began and did not end never is.
    """
    ledger = Ledger.open(repo)
    short = _git(repo, "rev-parse", "--short=7", ledger.body["commit"]).strip()
    copied, left, pending, unfinished = [], [], [], []
    without_dataset: list[str] = []
    beside: list[tuple[str, dict]] = []
    for kind in RUNNABLE:
        ended = [a for a in ledger.attempts(kind) if a["state"] == "ended"]
        if not ended or ledger.attempts(kind)[-1]["state"] != "ended":
            pending.append(kind)
        if ended and ledger.attempts(kind)[-1]["state"] != "ended":
            unfinished.append(attempt_line(kind, ledger.attempts(kind)[-1]))
        for a in ended[:-1]:
            if repeats and kind == "repro-fresh" and a.get("passed") and a.get("file"):
                if not ledger.file_holds(a):
                    raise EvidenceError(
                        f"{a['file']} is not the file attempt {a['n']} of {kind} wrote"
                    )
                dest = repeat_path(repo, short, a["n"])
                if dest.exists() and _sha256(dest) != a["sha256"]:
                    raise EvidenceError(
                        f"{dest.relative_to(repo)} exists and is another file: not written over"
                    )
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(a["file"], dest)
                beside.append((dest.name, json.loads(dest.read_text())))
                say(
                    f"evidence: {dest.relative_to(repo)} is attempt {a['n']} of {kind}, "
                    f"which ended before the last and passed: {a['verdict']} (--repeats)"
                )
                continue
            left.append(
                f"{kind} attempt {a['n']} (exit {a['returncode']}, {a['verdict']}): {a.get('file')}"
            )
        if not ended:
            continue
        a = ended[-1]
        if not a.get("file"):
            left.append(f"{kind} attempt {a['n']} (exit {a['returncode']}) wrote no record")
            continue
        if not ledger.file_holds(a):
            raise EvidenceError(f"{a['file']} is not the file attempt {a['n']} of {kind} wrote")
        dest = repo / KINDS[kind]["tree_path"].format(short=short)
        tracked = _try(repo, "ls-files", "--error-unmatch", str(dest.relative_to(repo))) is not None
        if dest.exists() and not tracked and _sha256(dest) != a["sha256"]:
            raise EvidenceError(
                f"{dest.relative_to(repo)} exists and is another file: not written over"
            )
        if dest.exists() and tracked and kind != "dataset-profile" and _sha256(dest) != a["sha256"]:
            raise EvidenceError(f"{dest.relative_to(repo)} is a record on file: not written over")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(a["file"], dest)
        copied.append(str(dest.relative_to(repo)))
        say(f"evidence: {dest.relative_to(repo)} is attempt {a['n']} of {kind}: {a['verdict']}")
        if kind == "repro-fresh":
            body = json.loads(dest.read_text())
            beside.append((dest.name, body))
            step = next((s for s in body.get("steps") or [] if s.get("step") == "dataset"), {})
            if step.get("status") != "passed":
                without_dataset.append(
                    f"{dest.relative_to(repo)} "
                    + (
                        f"ran `dataset` and it ended `{step.get('status')}`"
                        if step
                        else "was not asked for `dataset`"
                    )
                )
            for text in body.get("disclosed") or []:
                say(f"evidence:   said of the machine in that report: {text}")
            load = body.get("load") or {}
            if load.get("quiet_at_start") is not True:
                say(
                    "evidence:   that report "
                    + (
                        f"was not quiet at the start by its rule (load {load.get('before')} "
                        f"on {load.get('cpus')} processor(s))"
                        if load
                        else "says nothing of the load"
                    )
                    + ": to be said where the record is registered"
                )
        if a.get("taken_up_utc"):
            whys = "; ".join(s["why"] for s in a.get("stops") or []) or "no reason noted"
            say(
                f"evidence: attempt {a['n']} of {kind} stopped and was taken up "
                f"{len(a['taken_up_utc'])} time(s) before it ended ({whys}). "
                + (
                    "The report says which steps were not run again."
                    if kind == "repro-fresh"
                    else "It was run again from its start, and the record does not say so."
                )
                + " To be said where the record is registered."
            )
    if repeats:
        if len(beside) > 1:
            import repro_repeat

            for line in repro_repeat.lines(repro_repeat.compare(beside)):
                say(f"evidence: {line}")
        else:
            say(
                "evidence: --repeats: repro-fresh has no earlier attempt that ended and "
                "passed, so one report is copied and nothing is compared"
            )
    for line in without_dataset:
        say(
            f"evidence: {line}"
            + (
                ": --require-dataset-step makes this exit 1"
                if require_dataset_step
                else " (--require-dataset-step would make this exit 1)"
            )
        )
    if require_dataset_step and not any(n for n, _ in beside):
        say("evidence: --require-dataset-step: no report of a clone was copied")
    for line in left:
        say(f"evidence: not copied, and to be said where the record is registered: {line}")
    for line in unfinished:
        say(f"evidence: began after the record that was copied, and did not end: {line}")
    report = status(repo) if pending else None
    not_run = []
    for kind in pending:
        on = [] if ledger.attempts(kind) or kind in require_run else stands_on(repo, kind, report)
        if not on:
            if any(line.startswith(f"{kind} attempt") for line in unfinished):
                say(f"evidence: the last attempt of {kind} did not end: `run {kind}`")
            else:
                say(f"evidence: {kind} has no attempt that ended: `run {kind}`")
            continue
        not_run.append(kind)
        say(
            f"evidence: {kind} was not run at this tree, and no record of it is copied. "
            f"`plan` did not ask for it: {'; '.join(on)}. That is a record of another "
            "commit, not a run of this one, and is to be said so where the records are "
            f"registered. `run {kind}` makes one; --require-run {kind} makes this exit 1."
        )
    pending = [k for k in pending if k not in not_run]
    say("evidence: now register what was copied, in the paths `commit` allows:")
    say(
        "evidence:   make release-evidence-register (every generated file that reads a "
        f"record, written again; {REGISTER_DECISION})"
    )
    say(
        "evidence:   by hand: the rig record's name in docs/REPRODUCE.md and "
        "tests/test_repro_record.py; a test of a new report of a clone in "
        "tests/test_repro_runs.py; an entry in docs/DECISIONS.md"
    )
    say(
        "evidence:   then make release-evidence-register again (the packets read the log), "
        "and make release-evidence-commit, which refuses what is not registered whole"
    )
    say(
        "evidence:   for any record that holds a hash of a file it read (the timing, the "
        "rig): make owner-decision-packets (its page lists who holds a hash of whom; D270)"
    )
    if require_dataset_step and (without_dataset or not beside):
        return 1
    return 0 if copied and not pending else 1


def commit_problems(repo: Path) -> list[str]:
    """Why the working copy is not committed as an evidence commit."""
    found, paths = [], dirty(repo)
    if rh.branch_of(repo) is None:
        found.append("HEAD is on no branch")
    if rh.in_progress(repo):
        found.append(f"{', '.join(rh.in_progress(repo))} in progress")
    other = [p for p in paths if not path_class(p)]
    if other:
        found.append(
            f"{len(other)} changes outside the paths of evidence: {', '.join(other[:SHOWN])}"
        )
    records = [p for p in paths if path_class(p) == "record"]
    if not records:
        found.append("no record of a run is added or changed")
    head = rh.head_of(repo)
    for rel in records:
        kind = next((k for k, s in KINDS.items() if fnmatchcase(rel, s["pattern"])), None)
        if kind is None or not (repo / rel).is_file():
            continue
        try:
            named = str(KINDS[kind]["read"](json.loads((repo / rel).read_text()))["commit"] or "")
        except json.JSONDecodeError:
            found.append(f"{rel} is not JSON")
            continue
        commit = resolve(repo, named) if named else None
        if commit is None or changed(repo, commit, head, observed=rh.release_commit(repo, head)):
            found.append(
                f"{rel} is of {named[:12] or 'no commit'}, whose files are not HEAD's: an evidence "
                "commit holds records of the commit it is made on"
            )
    return found


def _script(repo: Path, script: str, args: tuple[str, ...]) -> tuple[int, str]:
    """One script of GENERATED run in `repo` with the interpreter that runs this one."""
    r = subprocess.run(
        [sys.executable, str(repo / script), *args], cwd=repo, capture_output=True, text=True
    )
    return r.returncode, (r.stdout + r.stderr).strip()


def _fresh_reports(repo: Path) -> list[tuple[str, dict]]:
    out = []
    for p in sorted((repo / "tests/fixtures/repro").glob("fresh_clone*.json")):
        try:
            out.append((p.name, json.loads(p.read_text())))
        except (json.JSONDecodeError, UnicodeDecodeError):
            out.append((p.name, {}))
    return out


def registration_problems(
    repo: Path,
    runner: Callable[[Path, str, tuple[str, ...]], tuple[int, str]] = _script,
    absent: list[str] | None = None,
) -> list[str]:
    """Why the working copy is not registered whole: a generated file that is not what
    its script gives with the records now in the working copy, or reports of a clone
    that are a part of a repeat. Runs each script's own check and writes nothing. A
    script the repository does not have is appended to `absent` and is no problem."""
    import repro_repeat

    found = []
    for name, script, _, check, paths in GENERATED:
        if not (repo / script).is_file():
            if absent is not None:
                absent.append(script)
            continue
        code, text = runner(repo, script, check)
        if code != 0:
            last = text.splitlines()[-1] if text else "no output"
            found.append(
                f"{', '.join(paths)} is not what {script} gives with the records in the "
                f"working copy (`make {name}`, or `make release-evidence-register` for "
                f"all; its check said: {last})"
            )
    found += [
        f"the reports of a clone are a part of a repeat: {why}"
        for why in repro_repeat.tree_problems(_fresh_reports(repo))
    ]
    return found


def register(
    repo: Path,
    say: Callable[[str], None] = print,
    check: bool = False,
    runner: Callable[[Path, str, tuple[str, ...]], tuple[int, str]] = _script,
) -> int:
    """Write again every file of GENERATED from the working copy, in order, and say
    which moved; then check all of them. With `check`, write nothing."""
    absent: list[str] = []
    if not check:
        present = tuple(g for g in GENERATED if (repo / g[1]).is_file())
        if regenerate_fixedpoint(repo, say, runner, present):
            return 1
    problems = registration_problems(repo, runner, absent)
    for script in absent:
        say(f"evidence: {script} is not in this repository: nothing of it is written or checked")
    for line in problems:
        say(f"evidence: {line}")
    if problems:
        return 1
    other = [p for p in dirty(repo) if not path_class(p)]
    if other:
        say(
            f"evidence: {len(other)} changes outside the paths of evidence, which `commit` "
            f"refuses: {', '.join(other[:SHOWN])}"
        )
        return 1
    say(
        "evidence: every generated file that reads a record is what its script gives. "
        "Left by hand: the names in tests/test_repro_record.py and tests/test_repro_runs.py, "
        "the entry in docs/DECISIONS.md; then this again, then `commit`"
    )
    return 0


def commit(
    repo: Path,
    say: Callable[[str], None] = print,
    runner: Callable[[Path, str, tuple[str, ...]], tuple[int, str]] = _script,
) -> int:
    problems = commit_problems(repo)
    if not problems:
        # Asked only of a working copy the paths allow: the checks run scripts.
        problems = registration_problems(repo, runner)
    if problems:
        for line in problems:
            say(f"evidence: {line}")
        return 1
    before, paths = rh.head_of(repo), dirty(repo)
    _git(repo, "add", "--", *paths)
    message = (
        f"evidence: the records of the runs at {before[:7]}, and their registration, "
        f"alone ({DECISION})"
    )
    _git(repo, "commit", "-q", "-m", message, "--", *paths)
    made = rh.head_of(repo)
    if not evidence_only(repo, made) or rh.parents(repo, made) != [before]:
        _git(repo, "reset", "--soft", before)
        say("evidence: the commit was not one of records alone and is taken back")
        return 1
    say(
        f"evidence: {made[:12]} holds {len(paths)} paths and nothing else. "
        "Next: make release-holder"
    )
    return 0


# Where HEAD is in the order -------------------------------------------------------------


def stage(repo: Path) -> dict:
    paths = dirty(repo)
    walked, report = chain(repo), status(repo)
    top = walked["steps"][0]["role"] if walked["steps"] else None
    if paths and all(path_class(p) for p in paths):
        name = "collected"
    elif paths:
        name = None
    elif top is None:
        name = "content"
    elif top == "evidence" or not report["is_holder"]:
        # The commit of the records, or observations with no holder under them: the
        # holder is what is missing.
        name = "evidence" if top == "evidence" else "content"
    elif report["ok"]:
        name = "final"
    else:
        name = "runs"
    return {"stage": name, "dirty": paths, "chain": walked, "status": report}


def plan_lines(repo: Path) -> list[str]:
    here = stage(repo)
    lines = [f"evidence: the order ({DECISION}); HEAD {here['chain']['ref'][:12]}"]
    for name, where, then in ORDER:
        lines.append(f"evidence: {'->' if name == here['stage'] else '  '} {where}: {then}")
    if here["stage"] is None:
        other = [p for p in here["dirty"] if not path_class(p)]
        lines.append(
            f"evidence: the working copy has {len(other)} changes that are not records: "
            "commit the work first"
        )
    if here["stage"] == "runs":
        pending, ended = here["status"]["missing"], ended_in_note(repo)
        for k in pending:
            if k in ended:
                a = ended[k]
                lines.append(
                    f"evidence: {k} ended at this tree (attempt {a['n']}, exit "
                    f"{a.get('returncode')}, {a.get('verdict')}): "
                    + (
                        "`collect` copies it; it is run again only with --again"
                        if a.get("passed")
                        else f"it did not pass, and `run {k} --again` is another attempt"
                    )
                )
        pending = [k for k in pending if k not in ended]
        lines.append(
            f"evidence: to run here: {', '.join(pending)}"
            if pending
            else "evidence: to run here: nothing; every kind asked for has an attempt that ended"
        )
        lines += [
            f"evidence:   uv run python scripts/release_evidence.py run {k}"
            for k in pending
            if k in RUNNABLE
        ]
        lines.append("evidence:   uv run python scripts/release_evidence.py collect")
    lines += note_lines(repo)
    for why in here["status"]["observation_problems"]:
        lines.append(f"evidence: an observation on top of the holder does not check: {why}")
    if here["stage"] == "final":
        lines.append("evidence: every kind asked for has a record that holds here and passed")
        lines += last_link_lines(repo)
    return lines


def last_link_lines(repo: Path) -> list[str]:
    """At a holder: what the tree can and cannot hold of the hosted run at this commit.

    The words are scripts/post_holder_chain.py's (D217), read from git and from the notes
    of this clone; no host is asked. They are here because the order ends at a commit
    that is sent, and what follows a send (a record on top, then a note) is not a step
    of the order and was named nowhere in `plan`."""
    import post_holder_chain as pc

    try:
        report = pc.chains(repo)
    except (pc.ChainError, phr.ObservationError, rh.HolderError) as e:
        return [f"evidence: the chain on top of the release commit was not read: {e}"]
    on = [c for c in report["chains"] if c.get("head_is_on_it") and c.get("links")]
    lines = []
    for c in on:
        last = c["links"][-1]
        at = last["commit"][:12]
        recorded = sum(1 for link in c["links"] if link["state"] == "recorded")
        lines.append(
            f"evidence: after a send: {len(c['links'])} commit(s) release "
            f"{c['release_commit'][:12]}, the hosted run of {recorded} recorded in this tree"
        )
        if last["state"] == "noted":
            lines.append(
                f"evidence:   the run at {at} (the last link) is held by a note of this clone "
                f"(run {last['note']['run']}, {last['note']['conclusion']}), not by the tree: "
                "`make post-holder-notes-status`; it is carried after the next commit of work"
            )
        else:
            lines.append(
                f"evidence:   the run at {at} (the last link) is in no file of this tree and "
                "cannot be. Once it has ended on the host: `make post-holder-record RUN=<id>` "
                "puts it on top (the tip is a holder still, and that commit is the new last "
                "link), or `make post-holder-note RUN=<id>` keeps it with no commit"
            )
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="what", required=True)
    s = sub.add_parser("status")
    s.add_argument("--ref", default="HEAD")
    s.add_argument("--json", action="store_true")
    sub.add_parser("plan")
    r = sub.add_parser("run")
    r.add_argument("kind", choices=RUNNABLE)
    r.add_argument("--again", action="store_true", help="another attempt at a kind that ended")
    r.add_argument("--new", action="store_true", help="move the note of another tree aside")
    r.add_argument("--dry-run", action="store_true", help="print the command, run nothing")
    r.add_argument(
        "--with-dataset",
        action="store_true",
        help="repro-fresh alone: ask the clone for its `dataset` step as well (D216)",
    )
    r.add_argument(
        "--disclose",
        action="append",
        default=[],
        metavar="TEXT",
        help="what else the machine is doing, as said by the one who starts the run; "
        "kept in the note, and in the report of a clone (D253)",
    )
    r.add_argument(
        "--disclose-none",
        action="store_true",
        help="say that the one who starts the run knew of nothing else running",
    )
    r.add_argument(
        "--require-quiet",
        action="store_true",
        help="start nothing and write no attempt unless the machine is quiet by the "
        "clone's rule (exit 4; D253). repro-fresh asks the clone's own gate, after its wait",
    )
    r.add_argument(
        "--wait-quiet",
        type=float,
        metavar="SECONDS",
        help="repro-fresh alone: hand the clone this wait for a quiet start (D267)",
    )
    r.add_argument(
        "--refusals",
        type=Path,
        metavar="FILE",
        help="keep refusals here instead of the note's default file in the git directory",
    )
    c = sub.add_parser("collect")
    c.add_argument(
        "--require-dataset-step",
        action="store_true",
        help="exit 1 unless the report of a clone that is copied ran `dataset` and "
        "passed it (D253)",
    )
    c.add_argument(
        "--repeats",
        action="store_true",
        help="also copy each earlier attempt of repro-fresh that ended and passed, and "
        "print what scripts/repro_repeat.py says of them beside the last (D253)",
    )
    c.add_argument(
        "--require-run",
        default="",
        metavar="KIND[,KIND]",
        help="exit 1 unless each of these kinds has an attempt that ended at this tree, "
        "whatever record of another commit holds here (D229)",
    )
    g = sub.add_parser("register")
    g.add_argument("--check", action="store_true", help="write nothing: exit 1 if not whole")
    sub.add_parser("commit")
    s.add_argument(
        "--require-in-order",
        action="store_true",
        help="exit 1 as well if a record that counts for the clone or the dataset "
        "profile came into the tree otherwise than by the order (D261)",
    )
    args = ap.parse_args(argv)
    try:
        if args.what == "status":
            report = status(ROOT, args.ref)
            print(json.dumps(report, indent=1) if args.json else "\n".join(status_lines(report)))
            late = [
                p
                for k in ("repro-fresh", "dataset-profile")
                for p in report["kinds"][k]["out_of_order"]
            ]
            if args.require_in_order and late:
                print(f"evidence: --require-in-order: out of order: {', '.join(late)}")
                return 1
            return 0 if report["ok"] else 1
        if args.what == "register":
            return register(ROOT, check=args.check)
        if args.what == "plan":
            print("\n".join(plan_lines(ROOT)))
            return 0
        if args.what == "run":
            return run(
                ROOT,
                args.kind,
                args.again,
                args.new,
                args.dry_run,
                with_dataset=args.with_dataset,
                disclose=tuple(args.disclose),
                disclose_none=args.disclose_none,
                require_quiet=args.require_quiet,
                wait_quiet=args.wait_quiet,
                refusals=args.refusals,
            )
        if args.what == "collect":
            wanted = tuple(k for k in args.require_run.split(",") if k)
            unknown = [k for k in wanted if k not in RUNNABLE]
            if unknown:
                raise EvidenceError(f"--require-run: {', '.join(unknown)} is not a kind run here")
            return collect(
                ROOT,
                require_run=wanted,
                require_dataset_step=args.require_dataset_step,
                repeats=args.repeats,
            )
        return commit(ROOT)
    except (EvidenceError, rh.HolderError) as e:
        print(f"evidence: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
