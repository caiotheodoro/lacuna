#!/usr/bin/env python3
"""How old the record of the rig is at a release, where in the order a run of it goes,
and one command that makes the run and holds what it wrote before it is collected.

  uv run python scripts/rig_current_evidence.py age [--ref REF] [--json] [--require a,b]
                                                    [--max-holders N] [--max-days D]
        # each rig-smoke record in REF: the commits, the holders and the days between
        # its commit and REF, and whether it is of this release. Reads git.
  uv run python scripts/rig_current_evidence.py plan
        # where HEAD is in the order of a release (D202), what a run of the rig costs
        # from there, and what must not run beside it. Runs nothing, writes nothing.
  uv run python scripts/rig_current_evidence.py accept FILE [--ref REF] [--json]
        # every reason FILE is not the record of a run of the rig at REF, or none
  uv run python scripts/rig_current_evidence.py controls [--ref REF] [--json]
        # the acceptance check asked of records broken one way each, made in memory
        # from the commit; exit 1 unless each is refused for its own reason and the
        # unbroken one is taken. No docker, nothing written.
  uv run python scripts/rig_current_evidence.py run [--dry-run] [--again]
                                                    [--require-quiet] [--beside]
        # the gate, the controls, then `release_evidence.py run rig-smoke`, then the
        # acceptance check on the file that attempt wrote. Docker. The only command
        # here that starts anything.
  uv run python scripts/rig_current_evidence.py doc [--check]
        # docs/RIG-CURRENT-EVIDENCE.md, written from the lists below

D261. The thirteenth wave ended with no run of the rig: `make release-evidence-plan`
asks for a kind only when no record in HEAD holds there and passed, a rig record of an
earlier release holds as `inputs-equal` (D229), and so the plan never named the rig and
the wave walked the order without it. Nothing was wrong in any one step. What was
missing is here:

  age       `inputs-equal` has no age. A record 50 commits back and one 366 back read
            the same word. `age` counts, from git, the commits between a record's
            commit and the ref, the commits among them that wrote the release manifest
            (two for each release walked by D202's order: its two holders), and the
            days between the two commits' dates. No number here is a rule: a limit is
            given on the command line (`--max-holders`, `--max-days`) or not at all,
            and which limit a release should hold itself to is the owner's.
  plan      the order of a release has one place where a run of the rig costs nothing
            more: at H1, with the other runs. After the commit of the records it costs
            a second commit of records and a third holder. `plan` says which of the
            two HEAD is at.
  accept    `release_evidence.py` counts a rig record when its integrity check is ok,
            every agent exited 0 and src, rig and scripts had no change (`_rig`). It
            does not ask that the hashes in the record are its commit's, that the
            parameters are the target's, that the images are the pinned ones, that the
            command was timed and exited 0, or that any session ran. Each is asked
            here (CHECKS), of one file, at one ref.
  controls  a check that refuses nothing would pass every one of these. So the check
            is given, before a run, a record made in memory from the commit that it
            must take, and that record broken one way at a time (CONTROLS), each of
            which it must refuse for the reason the break gives. This is what can be
            shown without docker.
  run       the gate (D241), the controls, the run by the script that keeps the note
            of the runs (D202), and the acceptance check on the file the note names by
            its hash. It refuses to start beside another run of the evidence, since
            the rig is timed against the wall clock and one attempt on a busy machine
            did not pass with nothing changed (tests/fixtures/repro/rig_failed_7e63ea4.json).

The record made in memory is a stand-in: it says so in a field (`stand_in`), `accept`
refuses any file that has that field unless it is told the file is a control, nothing
here writes it to disk, and it is not evidence of anything but the check.

Not done here: the registration of a record, the commit of the records, the holder
(`make rig-run-steps` has those, in order). Nothing here changes what
`release_evidence.py` counts or what its plan asks for.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_evidence as ev  # noqa: E402
import release_manifest as rm  # noqa: E402
import rig_inputs_equal as rie  # noqa: E402
import rig_run_envelope as env  # noqa: E402

SCHEMA = "lacuna-rig-current-evidence/1"
DECISION = "D261"
DOC = ROOT / "docs" / "RIG-CURRENT-EVIDENCE.md"
KIND = "rig-smoke"
LOG_NAME = "lacuna-rig-current-evidence"
FULL_ID = re.compile(r"[0-9a-f]{40}")
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
STAND_IN = "stand_in"
# The fields of a record that say which run it was and not what the run gave.
NAMING = ("commit", "note")

CLAIMS = (
    "record-holds",
    "run-at-this-holder",
    "read-is-accepted",
    "within-holders",
    "within-days",
)
# What `accept` asks of a record, in the order it asks. Each name is the first word of
# the reason it gives.
CHECKS = (
    ("shape", "the file is a JSON object and does not say of itself that it is a stand-in"),
    ("commit", "it names a commit by the 40 characters of its id, and the commit is in the clone"),
    (
        "release",
        "the files of that commit are the ref's, or differ from them in the release "
        "records, the records of runs and their registration alone (`exact`, "
        "`same-content`, `evidence-only`), and the commit is in the ref's history",
    ),
    (
        "verdict",
        "the integrity check is ok with no problem listed, there is an agent and every "
        "agent exited 0, and src, rig and scripts had no change (what `release_evidence.py` "
        "asks)",
    ),
    (
        "hashes",
        "the four things its manifest hashes (the source, the files of rig/, the driver, "
        "uv.lock) are the ones the blobs of its commit give",
    ),
    (
        "parameters",
        "it ran with every number the recipe of `rig-smoke` at its commit passes to the "
        "driver, and under no stress condition",
    ),
    (
        "images",
        "the services built from the tree ran one image, named by a whole id, and every "
        "other image is one rig/compose.yaml at its commit pins by that digest",
    ),
    (
        "timing",
        "it holds what GNU time said of `make rig-smoke`: that command, exit status 0, "
        "an elapsed time",
    ),
    ("sessions", "the ledger holds at least one action: a session ran"),
    ("docker", "it names the version of the docker server it ran on"),
    (
        "copy",
        "it is not, field for field but the commit and the note, a record already on "
        "file at the ref under another name",
    ),
)
# One break each. `expect` is the check that must refuse it.
CONTROLS = (
    (
        "of-another-commit",
        "release",
        "it is the stand-in of the nearest commit below that is not of this release, whole "
        "and unbroken as a record of that one",
    ),
    ("unknown-commit", "commit", "the commit is forty zeros"),
    ("short-commit", "commit", "the commit is named by its first seven characters"),
    ("integrity-not-ok", "verdict", "the integrity check is not ok, with a problem listed"),
    ("agent-failed", "verdict", "one agent exited 1"),
    ("no-agent", "verdict", "no agent is listed"),
    ("dirty-source", "verdict", "src, rig or scripts had a change"),
    ("source-hash", "hashes", "the hash of the source is another"),
    ("lock-hash", "hashes", "the hash of uv.lock is another"),
    ("config-hash", "hashes", "the hash of one file of rig/ is another"),
    ("other-sessions", "parameters", "it ran with one session more than the target asks"),
    ("stressed", "parameters", "it ran under a stress condition"),
    ("unpinned-image", "images", "one service ran an image compose does not pin"),
    ("built-by-tag", "images", "the built image is named by a tag and not an id"),
    ("untimed", "timing", "nothing of GNU time is in it"),
    ("exit-status", "timing", "the timed command exited 1"),
    ("no-session", "sessions", "the ledger holds no action"),
    ("no-docker-version", "docker", "the docker server is not named"),
    ("stand-in", "shape", "it is the stand-in itself, given as a record and not as a control"),
    ("empty", "shape", "it is an empty object"),
)
NOT_SAID = (
    "that the rig runs, or would pass: `age`, `plan`, `accept`, `controls` and `doc` start "
    "nothing, and `run` says only what its one run gave",
    "that a file `accept` takes was written by a run: it reads a file. What ties a record "
    "to a run is the note of the runs in the git directory, which holds the hash of the "
    "file each attempt wrote; `run` asks that, and a file handed to `accept` by name is "
    "not asked it",
    "that the stand-in of `controls` is a record: it is made from the commit and from "
    "nothing a run left, and is never written to disk",
    "which age is too old: no limit is in this script, and none is applied unless given",
    "anything of study 5, whose runs are stressed, sealed and not compared with a smoke run",
)


class CurrentError(Exception):
    pass


# The age of a record ----------------------------------------------------------------------


def _date(repo: Path, commit: str) -> int:
    return int(ev._git(repo, "show", "-s", "--format=%ct", commit).strip())


def age_of(repo: Path, commit: str, at: str) -> dict:
    """What lies between a record's commit and `at`, counted by git."""
    span = f"{commit}..{at}"
    holders = ev._git(repo, "rev-list", "--count", span, "--", rm.MANIFEST_PATH).strip()
    return {
        "commits_since": int(ev._git(repo, "rev-list", "--count", span).strip()),
        "release_manifests_written_since": int(holders),
        "days_between_commit_dates": round((_date(repo, at) - _date(repo, commit)) / 86400, 2),
    }


def age(
    repo: Path = ROOT,
    ref: str = "HEAD",
    max_holders: int | None = None,
    max_days: float | None = None,
) -> dict:
    base = rie.status(repo, ref)
    bodies = ev.records_at(repo, ref, KIND)
    rows = []
    for r in base["records"]:
        row = {k: r.get(k) for k in ("record", "commit", "word", "counts", "run_at_this_holder")}
        commit = ev.resolve(repo, str(r.get("commit") or ""))
        if commit:
            row.update(age_of(repo, commit, base["ref"]))
        rows.append(row)
    best = next((r for r in rows if r["record"] == base["read"]), None)
    accepted = accept(repo, bodies[best["record"]], ref, name=best["record"]) if best else None

    def within(key: str, limit: float | None) -> bool | None:
        if limit is None:
            return None
        return bool(best and key in best and best[key] <= limit)

    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "ran_the_rig": False,
        "ref": base["ref"],
        "is_holder": base["is_holder"],
        "records": rows,
        "read": base["read"],
        "read_refusals": accepted["refusals"] if accepted else None,
        "limits": {"max_holders": max_holders, "max_days": max_days},
        "claims": {
            "record-holds": base["claims"]["record-holds"],
            "run-at-this-holder": base["claims"]["run-at-this-holder"],
            "read-is-accepted": bool(accepted and accepted["accepted"]),
            "within-holders": within("release_manifests_written_since", max_holders),
            "within-days": within("days_between_commit_dates", max_days),
        },
        "not_said": list(NOT_SAID),
    }


def age_lines(report: dict) -> list[str]:
    lines = [f"current: at {report['ref'][:12]} ({DECISION}); nothing was run to say this"]
    for r in report["records"]:
        tail = (
            f"{r['commits_since']} commits, {r['release_manifests_written_since']} release "
            f"manifests and {r['days_between_commit_dates']} days back"
            if "commits_since" in r
            else "its commit is not in this clone"
        )
        mark = "counts" if r["counts"] else "does not count"
        lines.append(
            f"current:   {r['record']}: of {str(r['commit'])[:12]}, {r['word']}, {mark}; {tail}"
        )
    if report["read"] is None:
        lines.append("current: no rig-smoke record holds at this commit and passed")
    else:
        lines.append(
            f"current: read here: {report['read']}: "
            + (
                "of this release"
                if report["claims"]["run-at-this-holder"]
                else "NOT of this release; as a run of this release it is refused:"
            )
        )
        if not report["claims"]["run-at-this-holder"]:
            lines += [f"current:   {why}" for why in report["read_refusals"]]
    for name in CLAIMS:
        value = report["claims"][name]
        said = "no limit given" if value is None else "yes" if value else "no"
        lines.append(f"current: {name}: {said}")
    lines += [f"current: not said: {x}" for x in report["not_said"]]
    return lines


# The acceptance check ---------------------------------------------------------------------


def _same_but_naming(a: dict, b: dict) -> bool:
    return {k: v for k, v in a.items() if k not in NAMING} == {
        k: v for k, v in b.items() if k not in NAMING
    }


def accept(
    repo: Path,
    body: object,
    ref: str = "HEAD",
    *,
    control: bool = False,
    name: str | None = None,
) -> dict:
    """Every reason `body` is not the record of a run of the rig at `ref`. Each reason
    begins with the name of the check (CHECKS) that gives it. `control` is for the
    stand-in of `controls` alone. `name` is the path the record has at the ref, if it is
    one of the records there, so that it is not taken for a copy of itself."""
    at = ev.rh.head_of(repo, ref)
    out = {"schema": SCHEMA, "ref": at, "ran_the_rig": False, "checked": [c for c, _ in CHECKS]}
    refusals: list[str] = []

    def done() -> dict:
        return {**out, "refusals": refusals, "accepted": not refusals}

    if not isinstance(body, dict) or not body:
        refusals.append("shape: the file is not a JSON object with fields")
        return done()
    if STAND_IN in body and not control:
        refusals.append(
            f"shape: it has the field `{STAND_IN}`: it was made from a commit by this script "
            "to try the check, and no run wrote it"
        )
    named = body.get("commit")
    if not isinstance(named, str) or not FULL_ID.fullmatch(named):
        refusals.append(
            "commit: it names its commit by something other than the 40 characters of its id"
        )
        return done()
    commit = ev.resolve(repo, named)
    if commit is None:
        refusals.append(f"commit: {named[:12]} is not a commit of this clone")
        return done()
    rel = ev.relation(repo, named, ref, ev._rig_moved(repo, body, commit, at))
    out["commit"], out["word"] = commit, rel["class"]
    if rel["class"] not in rie.RAN_HERE or not rel["holds"]:
        refusals.append(
            f"release: it is of {commit[:12]}, `{rel['class']}` at {at[:12]}"
            + ("" if rel["in_history"] else ", and not in its history")
            + ": a record of another tree, whatever it says of that one"
        )
    integrity, codes = body.get("integrity") or {}, body.get("agent_exit_codes") or {}
    if integrity.get("ok") is not True or integrity.get("problems"):
        refusals.append(
            f"verdict: the integrity check is not ok ({integrity.get('problems') or 'no word'})"
        )
    if not codes:
        refusals.append("verdict: no agent is listed with an exit status")
    elif any(codes.values()):
        refusals.append(f"verdict: an agent did not exit 0 ({codes})")
    if body.get("source_worktree_dirty") is not False:
        refusals.append("verdict: it does not say src, rig and scripts had no change")
    then = env.envelope(repo, commit)
    differs = [k for k in env.MANIFEST_KEYS if body.get(k) != then["manifest"][k]]
    if differs:
        refusals.append(
            f"hashes: {', '.join(differs)} are not what the blobs of {commit[:12]} give: the "
            "run read other bytes than the commit's"
        )
    asked, ran = then["smoke_params"], body.get("params") or {}
    if not asked:
        refusals.append("parameters: the recipe of rig-smoke at its commit passes none")
    else:
        other = {k: ran.get(k) for k, v in asked.items() if k not in ran or float(ran[k]) != v}
        if other:
            refusals.append(f"parameters: it ran with {other} and the target asks {asked}")
    if ran.get("condition", "none") != "none":
        refusals.append(
            f"parameters: it ran under the condition `{ran['condition']}`: not a smoke run"
        )
    images = body.get("images") or {}
    built = images.get("kernel")
    pinned = rie.pinned(rie._show(repo, commit, "rig/compose.yaml") or "")
    others = sorted({i for i in images.values() if i != built})
    if not (isinstance(built, str) and IMAGE_ID.fullmatch(built)):
        refusals.append(f"images: the built image is not named by a whole id ({built!r})")
    if not others:
        refusals.append("images: no image but the built one is listed")
    elif any(i not in pinned for i in others):
        loose = [i for i in others if i not in pinned]
        refusals.append(
            f"images: {len(loose)} images it ran are not pinned by rig/compose.yaml at its "
            f"commit ({', '.join(str(i)[:19] for i in loose)})"
        )
    timing = body.get("timing") or {}
    if (
        timing.get("command") != "make rig-smoke"
        or timing.get("exit_status") != 0
        or not (timing.get("gnu_time") or {}).get("elapsed_wall_clock")
    ):
        refusals.append(
            "timing: it does not hold GNU time's word that `make rig-smoke` exited 0 "
            f"(command {timing.get('command')!r}, exit status {timing.get('exit_status')!r})"
        )
    actions = (body.get("headline") or {}).get("actions_in_ledger")
    if not isinstance(actions, int) or isinstance(actions, bool) or actions < 1:
        refusals.append(f"sessions: the ledger holds no action ({actions!r}): no session ran")
    if not body.get("docker_server"):
        refusals.append("docker: the version of the docker server is not in it")
    for path, on_file in sorted(ev.records_at(repo, ref, KIND).items()):
        if path != name and on_file.get("commit") != named and _same_but_naming(body, on_file):
            refusals.append(
                f"copy: it is {path} in every field but the commit and the note, the times "
                "included: a record on file under another name"
            )
    return done()


def accept_lines(report: dict, what: str) -> list[str]:
    lines = [f"accept: {what} at {report['ref'][:12]}; nothing was run to say this"]
    lines += [f"accept: REFUSED: {r}" for r in report["refusals"]]
    lines.append(
        "accept: taken: none of the checks refuses it. That a run wrote it is the note's to "
        "say (`run`), not this command's"
        if report["accepted"]
        else f"accept: not taken: {len(report['refusals'])} reasons above"
    )
    return lines


# The controls -----------------------------------------------------------------------------


def stand_in(repo: Path, ref: str = "HEAD") -> dict:
    """A record as a passing run at `ref` would leave it, made from the commit and from
    no run: the hashes are the commit's blobs', the parameters the recipe's, the pinned
    images the compose file's. It carries STAND_IN and is never written to disk."""
    at = ev.rh.head_of(repo, ref)
    here = env.envelope(repo, at)
    pinned = sorted(rie.pinned(rie._show(repo, at, "rig/compose.yaml") or ""))
    if not pinned or not here["smoke_params"]:
        raise CurrentError(
            f"{at[:12]} has no pinned image in rig/compose.yaml or no recipe of rig-smoke: "
            "no stand-in can be made of it"
        )
    built = "sha256:" + hashlib.sha256(f"stand-in {at}".encode()).hexdigest()
    images = {"kernel": built, "mcp-a": built, "mcp-b": built}
    images.update({f"pinned-{i}": digest for i, digest in enumerate(pinned)})
    return {
        STAND_IN: f"Made by scripts/rig_current_evidence.py from the commit {at} to try its "
        "acceptance check. NOT a record of a run of the rig: nothing was built or started.",
        "commit": at,
        "source_worktree_dirty": False,
        "docker_server": "0.0.0-stand-in",
        "note": None,
        **here["manifest"],
        "images": images,
        "params": {**here["smoke_params"], "condition": "none"},
        "agent_exit_codes": {"agent-a": 0, "agent-b": 0},
        "integrity": {"ok": True, "problems": []},
        "headline": {"actions_in_ledger": 1},
        "timing": {
            "command": "make rig-smoke",
            "exit_status": 0,
            "gnu_time": {"elapsed_wall_clock": "0:00.00"},
        },
    }


def _another_tree(repo: Path, at: str, most: int = 200) -> str:
    """The nearest commit under `at`, by first parents, that is not of its release: the
    holder under a commit of observations, the commit of the records and the commit a
    holder releases are all `at`'s own release and a record of one of them is rightly
    taken, so the first parent will not do."""
    commit = at
    for _ in range(most):
        parents = ev.rh.parents(repo, commit)
        if not parents:
            break
        commit = parents[0]
        if ev.relation(repo, commit, at, ev._rig_moved(repo, {}, commit, at))["class"] not in (
            rie.RAN_HERE
        ):
            return commit
    raise CurrentError(
        f"no commit under {at[:12]} is of another release: the control `of-another-commit` "
        "cannot be made here"
    )


def _break(repo: Path, body: dict, how: str) -> tuple[dict, bool]:
    """`body` broken one way, and whether it is still to be read as a control."""
    b, control = copy.deepcopy(body), True
    other = "sha256:" + "0" * 64
    if how == "of-another-commit":
        b = stand_in(repo, _another_tree(repo, body["commit"]))
    elif how == "unknown-commit":
        b["commit"] = "0" * 40
    elif how == "short-commit":
        b["commit"] = body["commit"][:7]
    elif how == "integrity-not-ok":
        b["integrity"] = {"ok": False, "problems": ["a problem, for the control"]}
    elif how == "agent-failed":
        b["agent_exit_codes"]["agent-b"] = 1
    elif how == "no-agent":
        b["agent_exit_codes"] = {}
    elif how == "dirty-source":
        b["source_worktree_dirty"] = True
    elif how == "source-hash":
        b["source_sha256"] = "0" * 64
    elif how == "lock-hash":
        b["lock_sha256"] = "0" * 64
    elif how == "config-hash":
        first = sorted(b["configs"])[0]
        b["configs"][first] = "0" * 64
    elif how == "other-sessions":
        key = "sessions" if "sessions" in b["params"] else sorted(b["params"])[0]
        b["params"][key] = float(b["params"][key]) + 1
    elif how == "stressed":
        b["params"]["condition"] = "a-condition"
    elif how == "unpinned-image":
        b["images"]["pinned-0"] = other
    elif how == "built-by-tag":
        for service in ("kernel", "mcp-a", "mcp-b"):
            b["images"][service] = rie.BUILT_TAG
    elif how == "untimed":
        del b["timing"]
    elif how == "exit-status":
        b["timing"]["exit_status"] = 1
    elif how == "no-session":
        b["headline"]["actions_in_ledger"] = 0
    elif how == "no-docker-version":
        b["docker_server"] = None
    elif how == "stand-in":
        control = False
    elif how == "empty":
        b = {}
    else:
        raise CurrentError(f"{how} is not a control")
    return b, control


def controls(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    """The acceptance check tried at `ref`: the stand-in must be taken, each break of it
    refused by the check the break is of, and by no reason of another check: a break
    that is refused for a reason it did not give shows nothing of its own check."""
    base = stand_in(repo, ref)
    whole = accept(repo, base, ref, control=True)
    rows = []
    for how, expect, what in CONTROLS:
        broken, control = _break(repo, base, how)
        got = accept(repo, broken, ref, control=control)
        by = sorted({r.split(":", 1)[0] for r in got["refusals"]})
        rows.append(
            {
                "control": how,
                "what": what,
                "expect": expect,
                "refused_by": by,
                "held": by == [expect],
            }
        )
    asked = {c for c, _ in CHECKS}
    tried = {r["expect"] for r in rows}
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "about": "Written by scripts/rig_current_evidence.py controls. NOT a record of a run "
        "of the rig: every record read was made in memory from a commit.",
        "ran_the_rig": False,
        "ref": base["commit"],
        "stand_in_taken": whole["accepted"],
        "stand_in_refusals": whole["refusals"],
        "controls": rows,
        "checks_with_no_control": sorted(asked - tried),
        "ok": whole["accepted"] and all(r["held"] for r in rows),
    }


def controls_lines(report: dict) -> list[str]:
    lines = [
        f"controls: at {report['ref'][:12]}; records made in memory, nothing run or written",
        "controls: the stand-in, unbroken: "
        + ("taken" if report["stand_in_taken"] else f"REFUSED ({report['stand_in_refusals']})"),
    ]
    for r in report["controls"]:
        lines.append(
            f"controls:   {r['control']}: "
            + (
                f"refused by `{r['expect']}`"
                if r["held"]
                else f"NOT HELD: wanted `{r['expect']}` alone, got {r['refused_by'] or 'none'}"
            )
        )
    for check in report["checks_with_no_control"]:
        lines.append(f"controls: no control here for `{check}`: its tests are on a toy repository")
    held = sum(r["held"] for r in report["controls"])
    lines.append(
        f"controls: {held} of {len(report['controls'])} held; "
        + ("the check may be read" if report["ok"] else "the check is NOT to be read here")
    )
    return lines


# The order --------------------------------------------------------------------------------

# For each place HEAD can be in D202's order: what a run of the rig is there.
PLACES = {
    "content": (
        "C, a commit of work: not the place. Make the holder first (`make "
        "release-holder-preflight`, `make release-holder`): the clone's run needs it, and "
        "the rig's is made with the others so that one commit of records holds all three",
    ),
    "runs": (
        "H1, the holder before the records: the place. `make rig-current-evidence-run` "
        "here, alone on the machine, before or after the other two runs and not beside "
        "them; then `make rig-run-steps` from its third step",
        "`make release-evidence-plan` does not ask for the rig while a record of an "
        "earlier release holds as `inputs-equal` (D229): it is run here because this "
        "page says so, or not at all",
    ),
    "collected": (
        "the records are in the working copy: no run can be made (the working copy has "
        "changes). If the rig's record is not among them, either commit these and take "
        "the cost below, or put them back (`git stash -u` keeps them) and run at H1",
    ),
    "evidence": (
        "E, the commit of the records: a run here is of E's files, which the holder made "
        "next holds (`same-content`). It still needs a second commit of records after "
        "that holder, and a third holder",
    ),
    "final": (
        "H2, the tip: a run here costs a second commit of records E2 and a third holder "
        "H3, with that holder's `make validate` and its hosted run. Or it is left to the "
        "next release, at whose H1 it costs nothing more. Which, is the owner's",
    ),
}
BESIDE = (
    "The rig is timed against the wall clock (the lead, the warm-up, the lag allowed). "
    "`run` refuses while an attempt of another kind is being run at this tree, and with "
    "`--require-quiet` while the load is over the clone's own rule."
)


def plan(repo: Path = ROOT) -> dict:
    here = ev.stage(repo)
    report = rie.status(repo)
    best = next((r for r in report["records"] if r["record"] == report["read"]), None)
    return {
        "schema": SCHEMA,
        "ran_the_rig": False,
        "head": report["ref"],
        "stage": here["stage"],
        "run_at_this_holder": report["claims"]["run-at-this-holder"],
        "read": report["read"],
        "read_word": best["word"] if best else None,
        "read_age": age_of(repo, best["commit"], report["ref"]) if best else None,
        "note": ev.note_lines(repo),
    }


def plan_lines(body: dict) -> list[str]:
    lines = [f"plan: HEAD {body['head'][:12]} ({DECISION}); nothing was run to say this"]
    if body["run_at_this_holder"]:
        lines.append(f"plan: a record of this release is on file ({body['read']}): nothing is owed")
    elif body["read"]:
        a = body["read_age"]
        lines.append(
            f"plan: no record of this release. The one read is {body['read']}, "
            f"`{body['read_word']}`: {a['commits_since']} commits, "
            f"{a['release_manifests_written_since']} release manifests and "
            f"{a['days_between_commit_dates']} days back"
        )
    else:
        lines.append("plan: no rig-smoke record holds here and passed")
    for name, said in PLACES.items():
        mark = "->" if name == body["stage"] else "  "
        lines.append(f"plan: {mark} {said[0]}")
        lines += [f"plan:      {more}" for more in said[1:] if name == body["stage"]]
    if body["stage"] is None:
        lines.append("plan: the working copy has changes that are not records: commit the work")
    lines.append(f"plan: {BESIDE}")
    lines += [f"plan: {line}" for line in body["note"]]
    return lines


# The run ----------------------------------------------------------------------------------


def _others_running(repo: Path) -> list[str]:
    note = ev._note_of_this_tree(repo) or {}
    out = []
    for kind, held in (note.get("kinds") or {}).items():
        for a in held.get("attempts") or []:
            if kind != KIND and a.get("state") == "running" and ev._alive(a.get("pid")):
                out.append(f"attempt {a['n']} of {kind} is being run by process {a.get('pid')}")
    return out


def run(
    repo: Path = ROOT,
    *,
    again: bool = False,
    dry_run: bool = False,
    require_quiet: bool = False,
    beside: bool = False,
    docker: Callable[..., tuple[int, str]] = rie._docker,
    gnu_time: Path = env.GNU_TIME,
    runner: Callable[[list[str], Path], int] | None = None,
    load: Callable[[], dict] = ev.load_now,
    say: Callable[[str], None] = print,
) -> int:
    """The gate, the controls, the run, the acceptance check. Exit 0: a run ended and
    its record is taken. 1: a run ended and is not a pass, or its record is refused. 2:
    nothing was started. 3: the run stopped. 4: not quiet."""
    head = ev.rh.head_of(repo)
    log: dict = {"schema": SCHEMA, "head": head, "began_utc": ev._utc(), "dry_run": dry_run}

    def end(code: int, why: str) -> int:
        log.update(exit=code, why=why, ended_utc=ev._utc())
        if not dry_run:
            folder = ev.git_dir(repo) / LOG_NAME
            folder.mkdir(exist_ok=True)
            name = f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{head[:12]}.json"
            (folder / name).write_text(json.dumps(log, indent=1) + "\n")
            say(f"current: what was done is in the git directory, {LOG_NAME}/{name}")
        say(f"current: {why}")
        return code

    gate = env.gate(repo, docker, gnu_time)
    log["gate"] = {k: gate[k] for k in ("go", "refusals", "notes", "fingerprint")}
    for line in env.gate_lines(gate):
        say(line)
    others = _others_running(repo)
    log["others_running"], log["load"] = others, load()
    if others and not beside:
        for line in others:
            say(f"current: REFUSED: {line}: the rig is timed against the wall clock")
    if not gate["go"] or (others and not beside):
        if not dry_run:
            return end(2, "nothing was started")
        say("current: a run would be refused here; the rest is printed for the reading")
    if not gate["refusals"] or dry_run:
        tried = controls(repo)
        log["controls"] = tried
        for line in controls_lines(tried):
            say(line)
        if not tried["ok"] and not dry_run:
            return end(2, "the acceptance check did not hold its controls: nothing was started")
    if require_quiet and not dry_run and not log["load"]["quiet"]:
        return end(
            4,
            f"the load averages are {log['load']['loadavg']} on {log['load']['cpus']} "
            "processor(s), which is not quiet by the clone's rule: nothing was started",
        )
    code = ev.run(repo, KIND, again=again, dry_run=dry_run, runner=runner, say=say, load=load)
    log["release_evidence_run_exit"] = code
    if dry_run:
        say("current: dry run: nothing was started and nothing written")
        return 0 if gate["go"] and not (others and not beside) and log["controls"]["ok"] else 2
    if code in (2, 3):
        return end(code, "the run did not end: `make release-evidence-plan` prints the note")
    last = (ev._note_of_this_tree(repo) or {}).get("kinds", {}).get(KIND, {}).get("attempts", [])
    attempt = last[-1] if last else {}
    log["attempt"] = {
        k: attempt.get(k) for k in ("n", "state", "returncode", "verdict", "passed", "sha256")
    }
    file = Path(str(attempt.get("file") or ""))
    if not attempt.get("file") or not file.is_file():
        return end(1, f"attempt {attempt.get('n')} wrote no record: {attempt.get('verdict')}")
    if ev._sha256(file) != attempt.get("sha256"):
        return end(1, f"{file.name} is not the file attempt {attempt['n']} wrote: not read")
    try:
        body = json.loads(file.read_text())
    except json.JSONDecodeError:
        body = None
    taken = accept(repo, body, "HEAD")
    log["accept"] = {k: taken[k] for k in ("accepted", "refusals")}
    for line in accept_lines(taken, f"the record of attempt {attempt['n']}"):
        say(line)
    if not (taken["accepted"] and attempt.get("passed") and code == 0):
        return end(
            1,
            "the run ended and its record is not one of a pass of this tree: it stays in "
            "the note and is named where a record is registered; `--again` is another "
            "attempt, not a replacement",
        )
    return end(
        0,
        "a run of the rig at this tree, and its record taken. Next: `make "
        "release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-run=rig-smoke`, then "
        "`make rig-run-steps` from its fourth step",
    )


# The page ---------------------------------------------------------------------------------


def doc_text() -> str:
    """The page. It is made from the lists of this script alone: no record on file, no
    commit and no date is in it, so a new record of the rig, or a new commit, leaves it
    byte for byte and it need not go into a commit of records."""
    lines = [
        "# The rig at a release: how old its record is, and a run that is held",
        "",
        f"Written by `scripts/rig_current_evidence.py doc` ({DECISION}) from the lists in "
        "that script; `tests/test_rig_current_evidence.py` holds it to them. No run of the "
        "rig was made to write it, and it holds no figure of any run: the ages are printed "
        "by `make rig-current-evidence`, at the commit it is asked at.",
        "",
        "## Why",
        "",
        "`make release-evidence-plan` asks for a run of a kind when no record in HEAD "
        "holds there and passed. A rig record of an earlier release holds as "
        "`inputs-equal` (D229) for as long as nothing its manifest hashes moves, so the "
        "plan stops naming the rig after its first record, and a release can be walked "
        "by the plan to its end with no run of the rig. The word has no age. This page is "
        "the order that makes the run, and what is asked of what it writes.",
        "",
        "## Where a run goes in the order (D202)",
        "",
        "| HEAD is at | a run of the rig there |",
        "|---|---|",
    ]
    for name, said in PLACES.items():
        lines.append(f"| `{name}` | {' '.join(said)} |")
    lines += [
        "",
        BESIDE,
        "",
        "## The commands",
        "",
        "| command | starts | what it does |",
        "|---|---|---|",
        "| `make rig-current-evidence` | nothing | each rig record in HEAD with the "
        "commits, the release manifests written and the days between its commit and "
        'HEAD; whether one is of this release; `RIG_CURRENT_EVIDENCE_ARGS="--require '
        'run-at-this-holder"` or `"--max-holders N --require within-holders"` makes '
        "an age a failure |",
        "| `make rig-current-evidence-plan` | nothing | the table above with HEAD's row marked |",
        "| `make rig-current-evidence-controls` | nothing | the acceptance check tried on "
        "records made in memory |",
        "| `make rig-current-evidence-accept FILE=...` | nothing | every reason one file "
        "is not the record of a run at HEAD |",
        "| `make rig-current-evidence-run` | the rig (docker) | the gate, the controls, "
        "`release_evidence.py run rig-smoke`, the acceptance check on the file the note "
        "names; `RIG_CURRENT_EVIDENCE_ARGS=--dry-run` starts nothing |",
        "",
        "Exit status of the run: 0 a run ended and its record is taken; 1 it ended and is "
        "not a pass of this tree; 2 nothing was started; 3 it stopped; 4 the machine was "
        "not quiet and `--require-quiet` was given.",
        "",
        "## What is asked of a record",
        "",
        "| check | a record is refused unless |",
        "|---|---|",
    ]
    lines += [f"| `{name}` | {what} |" for name, what in CHECKS]
    lines += [
        "",
        "## The controls",
        "",
        "A record is made in memory from the commit (its hashes from the blobs, its "
        "parameters from the recipe, its pinned images from the compose file). The check "
        "must take it. Then it is broken one way at a time, and each break must be "
        "refused by the check named and by no other.",
        "",
        "| control | the break | refused by |",
        "|---|---|---|",
    ]
    lines += [f"| `{how}` | {what} | `{expect}` |" for how, expect, what in CONTROLS]
    tried = {expect for _, expect, _ in CONTROLS}
    untried = [name for name, _ in CHECKS if name not in tried]
    lines += [
        "",
        "No control in memory for: "
        + (", ".join(f"`{u}`" for u in untried) or "none")
        + ". It needs a record on file to be a copy of, and is tried on a toy repository "
        "in the tests.",
        "",
        "## Not said",
        "",
    ]
    lines += [f"- {x[0].upper()}{x[1:]}." for x in NOT_SAID]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="what", required=True)
    a = sub.add_parser("age")
    a.add_argument("--ref", default="HEAD")
    a.add_argument("--json", action="store_true")
    a.add_argument("--require", default="record-holds", metavar="CLAIM[,CLAIM]")
    a.add_argument("--max-holders", type=int, default=None)
    a.add_argument("--max-days", type=float, default=None)
    sub.add_parser("plan").add_argument("--json", action="store_true")
    c = sub.add_parser("accept")
    c.add_argument("file", type=Path)
    c.add_argument("--ref", default="HEAD")
    c.add_argument("--json", action="store_true")
    k = sub.add_parser("controls")
    k.add_argument("--ref", default="HEAD")
    k.add_argument("--json", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--again", action="store_true")
    r.add_argument("--require-quiet", action="store_true")
    r.add_argument("--beside", action="store_true")
    sub.add_parser("doc").add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    def show(body: dict, lines: list[str]) -> None:
        print(json.dumps(body, indent=1) if args.json else "\n".join(lines))

    try:
        if args.what == "age":
            wanted = [x for x in args.require.split(",") if x]
            unknown = [x for x in wanted if x not in CLAIMS]
            if unknown:
                raise CurrentError(
                    f"--require: {', '.join(unknown)} is not one of {', '.join(CLAIMS)}"
                )
            report = age(ROOT, args.ref, args.max_holders, args.max_days)
            no_limit = [x for x in wanted if report["claims"][x] is None]
            if no_limit:
                raise CurrentError(
                    f"--require {', '.join(no_limit)} needs its limit (--max-holders, --max-days)"
                )
            show(report, age_lines(report))
            return 0 if all(report["claims"][x] for x in wanted) else 1
        if args.what == "plan":
            body = plan(ROOT)
            show(body, plan_lines(body))
            return 0
        if args.what == "accept":
            try:
                body = json.loads(args.file.read_text())
            except (OSError, json.JSONDecodeError) as e:
                raise CurrentError(f"{args.file}: not read as JSON ({e})") from e
            try:
                name = args.file.resolve().relative_to(ROOT).as_posix()
            except ValueError:
                name = None
            report = accept(ROOT, body, args.ref, name=name)
            show(report, accept_lines(report, str(args.file)))
            return 0 if report["accepted"] else 1
        if args.what == "controls":
            report = controls(ROOT, args.ref)
            show(report, controls_lines(report))
            return 0 if report["ok"] else 1
        if args.what == "run":
            return run(
                ROOT,
                again=args.again,
                dry_run=args.dry_run,
                require_quiet=args.require_quiet,
                beside=args.beside,
            )
        text = doc_text()
        if args.check:
            if not DOC.is_file() or DOC.read_text() != text:
                print(f"{DOC.relative_to(ROOT)} is not what the script writes: run `doc`")
                return 1
            print(f"{DOC.relative_to(ROOT)} is what the script writes")
            return 0
        DOC.write_text(text)
        print(f"wrote {DOC.relative_to(ROOT)}")
        return 0
    except (
        CurrentError,
        env.EnvelopeError,
        rie.RigError,
        ev.EvidenceError,
        ev.rh.HolderError,
    ) as e:
        print(f"current: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
