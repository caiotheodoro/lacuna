#!/usr/bin/env python3
"""Clone a commit into an empty directory and reproduce it there.

The clone holds the committed tree alone: no `.venv`, built PDF or ignored file. Steps:

    install lint test privacy-gate card tables figures paper paper-check dist-check
    repro-headline dataset

`validate` is lint, test and privacy-gate. Each step that regenerates committed files
must leave `git status --porcelain` empty (`card` rebuilds MEASUREMENT_CARD.json).
`install`, `figures`, `paper` and `dataset` use the network; the clone itself is local.
`dataset` is not one of the defaults.

A missing tool (tectonic, pdftotext) is `unavailable`, never passed; the verdict is
`incomplete` and exit 2. A failed step is `failed`, exit 1. `reproduced` and exit 0
cover the steps in `scope` and no others. The report records machine, tools, commands,
statuses and wall-clock seconds; seconds are of that machine, not effort.

`--lanes` puts the build/regeneration sequence in one clone and `test`,
`repro-headline` and `dataset` in one clone each, with a checked `make install` in
each. No step is dropped or altered. `--report FILE` also writes `FILE.partial` after
each step; a run cut short is `unfinished`, exit 3, never a pass. A step ended by an
outside signal is `stopped`, stays pending, and its lane runs nothing after it.
`--resume` with `--keep` and `--report` checks the same commit, steps, lanes and clean
clones, then runs only pending steps; an ended step is never retried, passed or failed.
`--logs DIR` keeps each step's whole output. The `test` record keeps pytest's progress
marks and failure ids where printed, or names positions from collection.

Variables in DECLARED reach the clone and are recorded. The `dataset` record keeps the
sharding count, the publisher dry-run as `release_rehearsal.parse_dry_run` reads it,
and the built files' hashes with and without the card, so the build can be held to the
release manifest. It is read from the whole output.

`load` holds the processors and load averages before the first step, before each start,
at step boundaries and after the last. Only `quiet_at_start` is a judgement: the
one-minute reading before each start must be at most QUIET_START_LOAD_PER_CPU per
processor. Later readings include the run's own work and are not judged. Busy starts
affect seconds and time limits, not what a passing command established.
`--disclose TEXT` records what the starter says else was running; `--disclose-none`
records the explicit statement that nothing else was known. Neither is evidence of
itself. `--require-quiet` exits 4 before cloning on a non-quiet reading. `--with-dataset` asks for every step, dataset included, and is refused with `--steps`.

Because a quiet start can be selected by waiting or repeated asking, the selection is
part of the report (D267): `--wait-quiet SECONDS` polls every QUIET_POLL_S seconds and
records asked/elapsed time, readings, first/least/last load and whether quiet was
found. A wait that finds none does not make the start quiet; without `--require-quiet`
the run starts under that load. `--refusals FILE` appends every refusal as one JSON
line (time, commit, kind, load, processors, rule, wait). A report made with the file
carries its matching refusals under `load.refused_before` with the file hash; no file
is `kept: false`, not "none". A malformed line stops the run and is not repaired.
`clock` holds the UTC time of each start and of the end, read from this machine.

Usage: uv run python scripts/fresh_clone_repro.py [--ref REF] [--steps a,b,..]
           [--skip a,b,..] [--python X.Y] [--keep DIR] [--report FILE] [--lanes]
           [--resume] [--logs DIR] [--disclose TEXT .. | --disclose-none]
           [--require-quiet] [--wait-quiet SECONDS] [--refusals FILE]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Variables that would make the clone's make or uv act on the source tree's environment.
SCRUB = ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")
TAIL_LINES = 15
# Set by the caller, handed to the clone with the rest of the environment, and recorded.
DECLARED = (
    "LACUNA_DATASET_TESTS_TIMEOUT",
    "LACUNA_DATASET_TESTS_SHARDS",
    "OPENBLAS_CORETYPE",
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
)
# What a state written before the run ended says of itself. `verdict` returns these only for
# records that hold a step a signal stopped, which a report's `steps` never do.
UNFINISHED = (3, "unfinished")
# Signals that come from outside the step. One of these says nothing of the commit; any
# other signal (a crash) is the step's own failure.
OUTSIDE = {"SIGHUP": 1, "SIGINT": 2, "SIGKILL": 9, "SIGTERM": 15}
MAKE_SIGNAL = re.compile(
    r"\*\*\* \[[^\]]*\] (Hangup|Interrupt|Killed|Terminated|Error (129|130|137|143))\b"
)
MAKE_WORD = {
    "Hangup": "SIGHUP",
    "Interrupt": "SIGINT",
    "Killed": "SIGKILL",
    "Terminated": "SIGTERM",
}
# The machine is quiet at the start when the one-minute load average before the first step
# is at most this for each processor: the number scripts/dataset_tests_profile.py waits
# for (tests/test_fresh_clone_repro.py holds the two equal). Fixed before any run read by it.
QUIET_START_LOAD_PER_CPU = 0.25
NOT_QUIET = 4  # the exit status of --require-quiet on a machine that is not: nothing ran
QUIET_POLL_S = 20.0  # --wait-quiet reads the load this often
REFUSAL_SCHEMA = "lacuna-repro-fresh-refusal/1"
NOTHING_ELSE = "the one who started the run knew of nothing else running"
# The last line of a pytest run under -q, without the seconds: a time is not a result.
PYTEST_END = re.compile(r"^(\d+ [a-z]+(?:, \d+ [a-z]+)*) in [0-9.]+s(?: \([0-9:]+\))?$")
# One line of pytest's progress under -q: marks, then perhaps "[ 43%]".
# A pytest that is killed leaves its last line unended, and make's message follows on it.
PROGRESS = re.compile(r"^([.FEsxX]+)(?:\s+\[\s*(\d+)%\]$|$|(?=make(?:\[\d+\])?: \*\*\* ))")


def stopped_by(returncode: int, tail: list[str]) -> str | None:
    """The outside signal that ended a command, from its exit or make's last lines."""
    numbers = {n: name for name, n in OUTSIDE.items()}
    if returncode < 0:
        return numbers.get(-returncode)
    if returncode > 128 and returncode - 128 in numbers:
        return numbers[returncode - 128]
    for line in tail[-3:]:
        m = MAKE_SIGNAL.search(line)
        if m:
            return numbers[int(m[2]) - 128] if m[2] else MAKE_WORD[m[1]]
    return None


def pytest_marks(lines: list[str]) -> dict | None:
    """What pytest's progress lines and FAILED lines say; None when there are no marks."""
    stream, last, ids, progress = "", None, [], True
    for line in lines:
        # The marks end where pytest's first section begins. Under it, a failure's lines
        # begin with `E` and spaces, and one of those with nothing after is not a mark:
        # the line is read as printed, spaces and all.
        progress = progress and not line.startswith("=====")
        m = PROGRESS.match(line.rstrip("\r\n")) if progress else None
        if m:
            stream += m[1]
            last = int(m[2]) if m[2] else last
        elif line.startswith(("FAILED ", "ERROR ")):
            ids.append(line.split(" ", 1)[1].split(" - ")[0].strip())
    if not stream:
        return None
    return {
        "marks": len(stream),
        "failure_marks": stream.count("F"),
        "error_marks": stream.count("E"),
        "failure_positions": [i for i, c in enumerate(stream) if c in "FE"],
        "last_percent": last,
        "failed_ids": ids,
    }


def load_reading() -> list[float] | None:
    """The 1, 5 and 15 minute load averages, or None where the system keeps none."""
    try:
        return [round(x, 2) for x in os.getloadavg()]
    except (OSError, AttributeError):
        return None


def cpus() -> int | None:
    """The processors this process may run on, or the machine's where that is not told."""
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count()


def quiet(reading: list[float] | None, n: int | None) -> bool | None:
    """Whether a reading taken before a run is quiet by the rule; None if it cannot be said."""
    if not reading or not n:
        return None
    return reading[0] <= QUIET_START_LOAD_PER_CPU * n


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def wait_for_quiet(asked_s: float, sleep=time.sleep, load=None, clock=time.monotonic) -> dict:
    """Read the load until it is quiet by the rule or `asked_s` have passed. Runs nothing.

    What is returned is kept in the report whether or not quiet was found: the first
    reading is the load that was waited out."""
    load = load or load_reading
    n = cpus()
    started = clock()
    seen: list[float] = []
    while True:
        now = load()
        waited = clock() - started
        if now is not None:
            seen.append(now[0])
        found = quiet(now, n)
        if found or waited >= asked_s:
            return {
                "asked_s": asked_s,
                "waited_s": round(waited, 1),
                "readings": len(seen),
                "load_1m_first": seen[0] if seen else None,
                "load_1m_least": min(seen) if seen else None,
                "load_1m_last": seen[-1] if seen else None,
                "found": found,  # None where the rule cannot be asked: never read as quiet
            }
        sleep(min(QUIET_POLL_S, max(0.0, asked_s - waited)))


def refusal(sha: str, reading: list[float] | None, waited: dict | None) -> dict:
    """One refusal of --require-quiet, as the line --refusals keeps."""
    return {
        "schema": REFUSAL_SCHEMA,
        "utc": utc(),
        "commit": sha,
        "kind": "repro-fresh",
        "load": reading,
        "cpus": cpus(),
        "rule": {"quiet_start_load_1m_per_cpu_at_most": QUIET_START_LOAD_PER_CPU},
        "waited": waited,
    }


def note_refusal(path: Path, line: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")


def refused_before(path: Path | None, sha: str) -> dict:
    """What a file of refusals says of the commit `sha`; SystemExit on a line not ours.

    No file named is `kept: false`: nothing is known of refusals, which is not none."""
    if path is None:
        return {"kept": False}
    if not path.exists():
        return {
            "kept": True,
            "file_sha256": None,
            "times": 0,
            "each": [],
            "of_other_commits": 0,
            "of_other_kinds": 0,
        }
    raw = path.read_bytes()
    lines = []
    for i, text in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
        try:
            line = json.loads(text)
        except json.JSONDecodeError:
            line = None
        if (
            not isinstance(line, dict)
            or line.get("schema") != REFUSAL_SCHEMA
            or not isinstance(line.get("utc"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", str(line.get("commit")))
        ):
            raise SystemExit(
                f"fresh-clone: line {i} of {path.name} is not a refusal this script wrote; "
                "the file is not repaired and nothing was started"
            )
        lines.append(line)
    # A line without a kind predates the kind field and is of this script: repro-fresh.
    own = [x for x in lines if x.get("kind", "repro-fresh") == "repro-fresh"]
    mine = [x for x in own if x["commit"] == sha]
    return {
        "kept": True,
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "times": len(mine),
        "each": [{"utc": x["utc"], "load": x.get("load"), "cpus": x.get("cpus")} for x in mine],
        "of_other_commits": len(own) - len(mine),
        "of_other_kinds": len(lines) - len(own),
    }


def load_block(
    starts: list[list[float] | None],
    after,
    records: list[dict],
    waits: list[dict | None] | None = None,
    refused: dict | None = None,
) -> dict:
    """The `load` of a report: what was read, and the one judgement the rule gives.

    `starts` are the readings before the first step of each start of the run (one, or
    one more for each time it was taken up). A run is quiet at the start only if every
    start was. `waits` holds, for each start, the wait asked for before it or None;
    `refused` what a file of refusals says. Neither is read by the judgement."""
    n = cpus()
    during = [x for r in records for x in (r.get("load_1m") or []) if x is not None]
    words = [quiet(s, n) for s in starts]
    more = {}
    if waits is not None:
        more["waits"] = waits
    if refused is not None:
        more["refused_before"] = refused
    return more | {
        "about": "Load averages as the system gave them. Only `quiet_at_start` is a "
        "judgement, of the readings before the first step; the others hold the run's "
        "own work as well as whatever else ran.",
        "cpus": n,
        "rule": {"quiet_start_load_1m_per_cpu_at_most": QUIET_START_LOAD_PER_CPU},
        "before": starts[0] if starts else None,
        "before_each_start": starts,
        "after": after,
        "step_readings_1m": len(during),
        "greatest_step_reading_1m": max(during) if during else None,
        "quiet_at_start": None if None in words or not words else all(words),
    }


def dataset_reading(lines: list[str], clone: Path) -> dict | None:
    """What the `dataset` step printed and built, or None if the readers are not to be had.

    The dry run's lines are read by the rehearsal's own reader, so the two records hold
    the same fields; the folder is hashed as the manifest hashes its build."""
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        import release_manifest as rm
        import release_rehearsal as rr
    except Exception:  # a tree without them: the step's own status stands, unread
        return None
    text = "\n".join(lines)
    head = text.split("RELEASE CHECK: ")[0].splitlines()
    shards = next((m[1] for ln in head if (m := PYTEST_END.match(ln.strip()))), None)
    built = rm.folder_files(clone / "dataset") if (clone / "dataset").is_dir() else {}
    return {
        "shards_tests": shards,
        **rr.parse_dry_run(text),
        "built_files": len(built),
        "built_digest": rm.digest(built) if built else None,
        "built_digest_without_card": rm.digest({p: f for p, f in built.items() if p != rm.CARD})
        if built
        else None,
    }


def name_marks(clone: Path, env: dict[str, str], positions: list[int]) -> list[str] | None:
    """The tests at `positions` of the clone's collection, or None if it cannot be had."""
    try:
        r = subprocess.run(
            ["uv", "run", "--no-sync", "pytest", "--collect-only", "-q"],
            cwd=clone,
            env=env,
            capture_output=True,
            text=True,
            timeout=1800,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    ids = [line.strip() for line in r.stdout.splitlines() if "::" in line]
    if r.returncode != 0 or not ids or max(positions) >= len(ids):
        return None
    return [ids[i] for i in positions]


@dataclass(frozen=True)
class Step:
    name: str
    cmd: tuple[str, ...]
    needs: tuple[str, ...] = ()  # executables beyond git, make and uv
    regenerates: bool = False  # the clone must be unchanged afterwards


STEPS: tuple[Step, ...] = (
    Step("install", ("make", "install"), regenerates=True),
    Step("lint", ("make", "lint")),
    Step("test", ("make", "test")),
    Step("privacy-gate", ("make", "privacy-gate")),
    Step("card", ("make", "card"), regenerates=True),
    Step("tables", ("uv", "run", "python", "scripts/paper_tables.py"), regenerates=True),
    Step(
        "figures",
        ("uv", "run", "--group", "paper", "python", "scripts/paper_figures.py"),
        regenerates=True,
    ),
    Step("paper", ("make", "paper"), needs=("tectonic",), regenerates=True),
    Step("paper-check", ("make", "paper-check"), needs=("pdftotext",)),
    Step("dist-check", ("make", "dist-check")),
    Step(
        "repro-headline",
        ("uv", "run", "python", "scripts/repro_headline.py", "--report", "{headline}"),
    ),
    Step("dataset", ("make", "dataset"), regenerates=True),
)
NAMES = tuple(s.name for s in STEPS)
# `--lanes`: the steps of one lane share a clone and keep the order of STEPS. `paper-check`
# needs the PDF `paper` builds, and the steps that regenerate are checked one after another
# against one tree; the other three lanes hold one step each.
LANES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "build",
        (
            "install",
            "lint",
            "privacy-gate",
            "card",
            "tables",
            "figures",
            "paper",
            "paper-check",
            "dist-check",
        ),
    ),
    ("test", ("test",)),
    ("headline", ("repro-headline",)),
    ("dataset", ("dataset",)),
)
INSTALL = STEPS[0]
# `dataset` runs the dataset tests inside the publish dry-run (long), so it is asked for by name.
DEFAULT = tuple(n for n in NAMES if n != "dataset")


def select(steps: str | None, skip: str | None) -> list[Step]:
    """The steps to run, in the order of STEPS whatever order they were named in."""
    want = _names(steps) if steps else list(DEFAULT)
    drop = _names(skip) if skip else []
    return [s for s in STEPS if s.name in want and s.name not in drop]


def _names(arg: str) -> list[str]:
    names = [n.strip() for n in arg.split(",") if n.strip()]
    unknown = [n for n in names if n not in NAMES and n != "validate"]
    if unknown:
        raise SystemExit(f"unknown step(s) {unknown}; steps are {', '.join(NAMES)}")
    out: list[str] = []
    for n in names:
        out += ["lint", "test", "privacy-gate"] if n == "validate" else [n]
    return out


def clean_env(python: str | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in SCRUB}
    if python:
        env["UV_PYTHON"] = python
    return env


def git(args: list[str], cwd: Path) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return r.stdout


def changed(clone: Path) -> list[str]:
    """Lines of `git status --porcelain`: tracked files that differ, files not ignored."""
    return [line for line in git(["status", "--porcelain"], clone).splitlines() if line.strip()]


def clone_commit(source: Path, ref: str, dest: Path) -> str:
    """A clone of `source` at `ref` with the committed tree and nothing else."""
    sha = git(["rev-parse", "--verify", f"{ref}^{{commit}}"], source).strip()
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(source), str(dest)], check=True)
    subprocess.run(["git", "checkout", "-q", "--detach", sha], cwd=dest, check=True)
    return sha


def _first_line(cmd: list[str], cwd: Path | None = None, env: dict | None = None) -> str | None:
    if shutil.which(cmd[0]) is None:
        return None
    try:
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = (r.stdout or r.stderr).strip().splitlines()
    return lines[0].strip() if lines else None


def tool_versions() -> dict[str, str | None]:
    return {
        "git": _first_line(["git", "--version"]),
        "make": _first_line(["make", "--version"]),
        "uv": _first_line(["uv", "--version"]),
        "tectonic": _first_line(["tectonic", "--version"]),
        # pdftotext prints its version on stderr.
        "pdftotext": _first_line(["pdftotext", "-v"]),
    }


def clone_python(clone: Path, env: dict[str, str]) -> dict | None:
    """The interpreter and numpy the clone's environment got, asked of that environment."""
    code = (
        "import json, platform, numpy; "
        "print(json.dumps({'python': platform.python_version(), "
        "'implementation': platform.python_implementation(), 'numpy': numpy.__version__}))"
    )
    line = _first_line(["uv", "run", "--no-sync", "python", "-c", code], cwd=clone, env=env)
    try:
        return json.loads(line) if line else None
    except json.JSONDecodeError:
        return None


def run_step(
    step: Step,
    clone: Path,
    env: dict[str, str],
    headline: Path,
    logs: Path | None = None,
    lane: str = "all",
) -> dict:
    cmd = [headline.as_posix() if a == "{headline}" else a for a in step.cmd]
    shown = " ".join("<tmp>/headline.json" if a == "{headline}" else a for a in step.cmd)
    rec: dict = {"step": step.name, "command": shown}
    missing = [t for t in step.needs if shutil.which(t) is None]
    if missing:
        rec |= {"status": "unavailable", "missing": missing}
        return rec
    print(f"fresh-clone: {step.name}: {shown}", flush=True)
    began = load_reading()
    start = time.monotonic()
    if logs:
        logs.mkdir(parents=True, exist_ok=True)
        rec["log"] = f"{lane}-{step.name}.log"
        out = (logs / rec["log"]).open("w+", errors="replace")
    else:
        out = tempfile.TemporaryFile("w+", errors="replace")
    with out:
        # Written as the command prints, so a run that is stopped leaves what it printed.
        r = subprocess.run(cmd, cwd=clone, env=env, stdout=out, stderr=subprocess.STDOUT)
        out.seek(0)
        lines = out.read().strip().splitlines()
    rec["seconds"] = round(time.monotonic() - start, 1)
    ended = load_reading()
    rec["load_1m"] = [began[0] if began else None, ended[0] if ended else None]
    rec["exit_status"] = r.returncode
    ok = r.returncode == 0
    if step.regenerates:
        rec["changed"] = changed(clone)
        ok = ok and not rec["changed"]
    rec["status"] = "passed" if ok else "failed"
    tail = lines[-TAIL_LINES:]
    sig = None if r.returncode == 0 else stopped_by(r.returncode, tail)
    if sig:
        rec |= {"status": "stopped", "signal": sig}
    if step.name in ("test", "dataset") or not ok:
        # The counts of passed and skipped tests, or what went wrong.
        rec["output_tail"] = [line.replace(str(clone), "<clone>") for line in tail]
    if step.name == "test":
        marks = pytest_marks(lines)
        if marks:
            rec["pytest"] = marks
            if marks["failure_positions"] and not marks["failed_ids"]:
                # pytest did not live to name them: name them by where they stand.
                marks["named_by_position"] = name_marks(clone, env, marks["failure_positions"])
    if step.name == "dataset":
        rec["dataset"] = dataset_reading(lines, clone)
    if step.name == "repro-headline" and headline.exists():
        rec["headline"] = json.loads(headline.read_text())
    print(f"fresh-clone: {step.name}: {rec['status']} ({rec['seconds']} s)", flush=True)
    return rec


def verdict(records: list[dict]) -> tuple[int, str]:
    """(exit status, verdict). A step not run for want of a tool is never a pass."""
    states = {r["status"] for r in records}
    if "failed" in states:
        return 1, "failed"
    if "stopped" in states:  # a signal from outside ended it: nothing is known of the step
        return UNFINISHED
    if "unavailable" in states or not records:
        return 2, "incomplete"
    return 0, "reproduced"


def plan(steps: list[Step], lanes: bool) -> list[tuple[str, list[Step]]]:
    """(lane, its steps in the order of STEPS). Without `lanes`, one lane with every step."""
    if not lanes:
        return [("all", list(steps))]
    out = []
    for lane, names in LANES:
        mine = [s for s in steps if s.name in names]
        if mine:
            out.append((lane, mine))
    return out


def declared(env: dict[str, str]) -> dict[str, str]:
    return {k: env[k] for k in DECLARED if env.get(k)}


def run_lane(
    lane: str,
    steps: list[Step],
    clone: Path,
    env: dict[str, str],
    headline: Path,
    done,
    own_install: bool = False,
    on_install=None,
    logs: Path | None = None,
) -> dict | None:
    """Run one lane's steps in its clone, calling `done(record)` after each.

    With `own_install`, a lane that does not hold the `install` step installs first; that
    record is returned and is not one of the steps. If it fails, the lane's steps are
    failed without running.
    """

    def run(step: Step) -> dict:
        return run_step(step, clone, env, headline, logs, lane) | {"lane": lane}

    installed = None
    if own_install and INSTALL not in steps:
        installed = run(INSTALL)
        if installed["status"] == "stopped":
            done(installed | {"lane_install": True})  # the lane's steps stay pending
            return installed
        if on_install:
            on_install(installed)  # before the lane's first step, so every state has it
        if installed["status"] != "passed":
            for step in steps:
                done(
                    {
                        "step": step.name,
                        "command": " ".join(step.cmd).replace("{headline}", "<tmp>/headline.json"),
                        "status": "failed",
                        "reason": f"`make install` failed in the clone of lane {lane}",
                        "lane": lane,
                    }
                )
            return installed
    for i, step in enumerate(steps):
        rec = run(step)
        done(rec)
        if rec["status"] == "stopped":
            break  # what follows in this lane stays pending; it is not run after a signal
        if rec["status"] == "failed" and step.name == "install":
            for later in steps[i + 1 :]:  # nothing after it can run
                done(
                    {
                        "step": later.name,
                        "command": " ".join(later.cmd),
                        "status": "failed",
                        "reason": "`make install` failed",
                        "lane": lane,
                    }
                )
            break
    return installed


def reproduce(
    source: Path,
    ref: str,
    steps: list[Step],
    python: str | None = None,
    keep: Path | None = None,
    lanes: bool = False,
    partial: Path | None = None,
    resume: bool = False,
    logs: Path | None = None,
    disclosed: list[str] | None = None,
    waited: dict | None = None,
    refusals: Path | None = None,
) -> dict:
    env = clean_env(python)
    before = load_reading()
    began = utc()
    lanes_planned = plan(steps, lanes)
    with tempfile.TemporaryDirectory(prefix="lacuna-fresh-") as tmp:
        base = keep or Path(tmp) / "clone"
        clones = {lane: (base / lane if lanes else base) for lane, _ in lanes_planned}
        sha = git(["rev-parse", "--verify", f"{ref}^{{commit}}"], source).strip()
        prior = None
        if resume and partial and partial.exists():
            if not keep:
                raise SystemExit("fresh-clone: --resume needs --keep, the clones of the run")
            prior = prior_state(partial, sha, steps, lanes, clones)
        else:
            if base.exists() and any(base.iterdir()):
                raise SystemExit(f"{base} is not empty: a fresh clone needs an empty directory")
            for clone in clones.values():
                clone_commit(source, ref, clone)
        dirty = bool(changed(source))
        headline = Path(tmp) / "headline.json"
        records: list[dict] = []
        stops: list[dict] = []
        installs: dict[str, dict] = {}
        resumed: dict | None = None
        starts = [before]
        waits: list[dict | None] = [waited]
        began_each: list[str | None] = [began]
        refused = refused_before(refusals, sha)
        said = list(disclosed or [])
        if prior:
            # The readings of the starts before this one, and what was said then, are kept.
            earlier = (prior.get("load") or {}).get("before_each_start") or [None]
            starts = [*earlier, before]
            # A state written before D267 holds no wait and no time: None, never a guess.
            held = (prior.get("load") or {}).get("waits") or []
            waits = [*held, *[None] * (len(earlier) - len(held)), waited]
            times = (prior.get("clock") or {}).get("each_start_utc") or []
            began_each = [*times, *[None] * (len(earlier) - len(times)), began]
            was = (prior.get("load") or {}).get("refused_before")
            if refusals is None and was:
                refused = was  # what an earlier start read of a file this start was not given
            said = [
                *(prior.get("disclosed") or []),
                *(d for d in said if d not in set(prior.get("disclosed") or [])),
            ]
            dirty = dirty or prior["source_worktree_dirty"]
            records += [r | {"carried": True} for r in prior["steps"]]
            stops += prior.get("stopped") or []
            installs |= {i["lane"]: i | {"carried": True} for i in prior.get("lane_installs") or []}
            before = prior.get("resumed") or {"times": 0, "states_sha256": []}
            resumed = {
                "times": before["times"] + 1,
                "carried_steps": [r["step"] for r in _ordered(records, True)],
                "states_sha256": [
                    *before["states_sha256"],
                    hashlib.sha256(partial.read_bytes()).hexdigest(),
                ],
            }
        ended = {r["step"] for r in records}
        lock = threading.Lock()

        def state(finished: bool) -> dict:
            recs = _ordered(records, lanes)
            status, word = verdict(recs) if finished else UNFINISHED
            out = {
                "about": "Written by scripts/fresh_clone_repro.py. Seconds are wall-clock on "
                "this machine. `reproduced` covers the steps in `scope` and no others.",
                "commit": sha,
                "source_worktree_dirty": dirty,
                "verdict": word,
                "exit_status": status,
                "scope": [r["step"] for r in recs],
                "not_requested": [n for n in NAMES if n not in {s.name for s in steps}],
            }
            if not finished:
                seen = {r["step"] for r in recs}
                out["pending"] = [s.name for s in steps if s.name not in seen]
            if stops:
                out["stopped"] = list(stops)
            if resumed:
                out["resumed"] = resumed
            if lanes:
                out["lanes"] = True
                out["lane_installs"] = [installs[k] for k in sorted(installs)]
            out["declared_environment"] = declared(env)
            out["load"] = load_block(
                starts, load_reading() if finished else None, recs, waits, refused
            )
            out["clock"] = {
                "about": "UTC by this machine's clock: each start, and the end.",
                "each_start_utc": list(began_each),
                "ended_utc": utc() if finished else None,
            }
            out["disclosed"] = list(said)
            out["steps"] = recs
            return out

        def done(rec: dict) -> None:
            with lock:
                (stops if rec["status"] == "stopped" else records).append(rec)
                if partial:
                    partial.parent.mkdir(parents=True, exist_ok=True)
                    partial.write_text(json.dumps(state(False), indent=1) + "\n")

        def installed(rec: dict) -> None:
            with lock:
                installs[rec["lane"]] = rec

        def work(lane: str, planned: list[Step]) -> None:
            mine = [s for s in planned if s.name not in ended]
            if not mine:
                return
            # A lane that holds `install`, or already has its own on record, does not repeat it.
            own = lanes and INSTALL not in planned and lane not in installs
            try:
                run_lane(lane, mine, clones[lane], env, headline, done, own, installed, logs)
            except Exception as exc:  # a lane that dies is a failure of its steps, never silence
                seen = {r["step"] for r in records}
                for step in mine:
                    if step.name not in seen:
                        done(
                            {
                                "step": step.name,
                                "command": " ".join(step.cmd),
                                "status": "failed",
                                "reason": f"the lane stopped: {type(exc).__name__}",
                                "lane": lane,
                            }
                        )
                return

        threads = [threading.Thread(target=work, args=lane) for lane in lanes_planned]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        first = next(iter(clones.values()), None)
        # A step that a signal stopped is still pending: the run did not end.
        whole = {r["step"] for r in records} >= {s.name for s in steps}
        return state(whole) | {
            "machine": {
                "system": platform.system(),
                "machine": platform.machine(),
                "platform": platform.platform(),
            },
            "python_requested": python,
            "environment": clone_python(first, env) if first else None,
            "tools": tool_versions(),
        }


def prior_state(
    partial: Path, sha: str, steps: list[Step], lanes: bool, clones: dict[str, Path]
) -> dict:
    """The state a stopped run left, if this run may take it up; SystemExit if it may not."""
    prior = json.loads(partial.read_text())
    asked = sorted(prior["scope"] + prior.get("pending", []))
    problems = []
    if prior.get("verdict") != UNFINISHED[1]:
        problems.append("it is not the state of an unfinished run")
    if prior.get("commit") != sha:
        problems.append(f"it is of {str(prior.get('commit'))[:12]}, not {sha[:12]}")
    if asked != sorted(s.name for s in steps):
        problems.append("its steps are not the steps asked for now")
    if bool(prior.get("lanes")) != lanes:
        problems.append("it and this run do not agree on --lanes")
    for lane, clone in clones.items():
        if not (clone / ".git").exists():
            problems.append(f"the clone of lane {lane} is not there")
        elif git(["rev-parse", "HEAD"], clone).strip() != sha:
            problems.append(f"the clone of lane {lane} is at another commit")
        elif changed(clone):
            problems.append(f"the clone of lane {lane} differs from the commit: {changed(clone)}")
    if problems:
        raise SystemExit(f"fresh-clone: cannot resume from {partial.name}: " + "; ".join(problems))
    return prior


def _ordered(records: list[dict], lanes: bool) -> list[dict]:
    order = {n: i for i, n in enumerate(NAMES)}
    recs = sorted(records, key=lambda r: order[r["step"]])
    return recs if lanes else [{k: v for k, v in r.items() if k != "lane"} for r in recs]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--ref", default="HEAD", help="the commit to clone (default HEAD)")
    ap.add_argument("--steps", help=f"comma-separated; default {','.join(DEFAULT)}")
    ap.add_argument(
        "--with-dataset",
        action="store_true",
        help="ask for every step, dataset included; not with --steps",
    )
    ap.add_argument("--skip", help="comma-separated steps to leave out; they are recorded")
    ap.add_argument("--python", help="interpreter for uv in the clone (UV_PYTHON), e.g. 3.11")
    ap.add_argument("--keep", type=Path, help="clone here (an empty directory) and keep it")
    ap.add_argument("--report", type=Path, help="write the report as JSON here")
    ap.add_argument(
        "--lanes",
        action="store_true",
        help="run test, repro-headline and dataset each in a clone of their own, at once",
    )
    ap.add_argument(
        "--resume",
        action="store_true",
        help="take up the run that left REPORT.partial and its clones in --keep; "
        "only pending steps run, and a step that ended is never run again",
    )
    ap.add_argument("--logs", type=Path, help="write each step's whole output under here")
    ap.add_argument(
        "--disclose",
        action="append",
        default=[],
        metavar="TEXT",
        help="what else the machine is doing, as the one who starts the run says it; "
        "kept in the report as said (may be given more than once)",
    )
    ap.add_argument(
        "--disclose-none",
        action="store_true",
        help="say in the report that the one who starts it knew of nothing else running",
    )
    ap.add_argument(
        "--require-quiet",
        action="store_true",
        help=f"start nothing unless the one-minute load average is at most "
        f"{QUIET_START_LOAD_PER_CPU} for each processor (exit {NOT_QUIET})",
    )
    ap.add_argument(
        "--wait-quiet",
        type=float,
        metavar="SECONDS",
        help="before the first step, wait at most this long for the load to be quiet by "
        "the rule; the report keeps the wait and what it found, and a wait that found "
        "none starts the run under load unless --require-quiet is given",
    )
    ap.add_argument(
        "--refusals",
        type=Path,
        metavar="FILE",
        help="keep every refusal of --require-quiet as a line of FILE (outside the "
        "tree), and carry the refusals of this commit in the report",
    )
    args = ap.parse_args(argv)
    if args.resume and not (args.keep and args.report):
        ap.error("--resume needs --keep and --report")
    if args.wait_quiet is not None and args.wait_quiet < 0:
        ap.error("--wait-quiet takes a number of seconds that is not negative")
    if args.disclose_none and args.disclose:
        ap.error("--disclose-none and --disclose do not go together")
    if args.with_dataset and args.steps:
        ap.error("--with-dataset asks for every step; it is not given with --steps")

    steps = select(",".join(NAMES) if args.with_dataset else args.steps, args.skip)
    for tool in ("git", "make", "uv"):
        if shutil.which(tool) is None:
            raise SystemExit(f"fresh-clone: needs {tool}")
    partial = args.report.with_name(args.report.name + ".partial") if args.report else None
    sha = None
    if args.refusals:
        sha = git(["rev-parse", "--verify", f"{args.ref}^{{commit}}"], ROOT).strip()
        refused_before(args.refusals, sha)  # a file that is not read stops the run here
    waited = None if args.wait_quiet is None else wait_for_quiet(args.wait_quiet)
    if waited:
        print(
            f"fresh-clone: waited {waited['waited_s']} s of {waited['asked_s']} for a quiet "
            f"machine: {waited['readings']} reading(s), first {waited['load_1m_first']}, "
            f"least {waited['load_1m_least']}, last {waited['load_1m_last']}: "
            + ("quiet was found" if waited["found"] else "quiet was not found")
        )
    now = load_reading()
    if args.require_quiet and not quiet(now, cpus()):
        if args.refusals:
            note_refusal(args.refusals, refusal(sha, now, waited))
        print(
            f"fresh-clone: not started: the load averages are {now} on {cpus()} "
            f"processor(s), and --require-quiet asks for at most {QUIET_START_LOAD_PER_CPU} "
            "for each. "
            + (
                f"Nothing was cloned or run; the refusal is a line of {args.refusals.name}."
                if args.refusals
                else "Nothing was cloned, run or written."
            )
        )
        return NOT_QUIET
    report = reproduce(
        ROOT,
        args.ref,
        steps,
        args.python,
        args.keep,
        args.lanes,
        partial,
        args.resume,
        args.logs,
        [*args.disclose, *([NOTHING_ELSE] if args.disclose_none else [])],
        waited,
        args.refusals,
    )
    unfinished = report["verdict"] == UNFINISHED[1]
    if args.report:
        # A run that a signal cut short writes no report: its state stays, to be resumed.
        out = partial if unfinished else args.report
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=1) + "\n")
        if not unfinished:
            partial.unlink(missing_ok=True)
    for r in report.get("stopped") or []:
        print(f"fresh-clone: {r['step']:<15}stopped by {r['signal']} (lane {r.get('lane')})")
    for name in report.get("pending") or []:
        print(f"fresh-clone: {name:<15}pending")
    for r in report["steps"]:
        extra = f" missing {r['missing']}" if r["status"] == "unavailable" else ""
        extra += f" changed {r['changed']}" if r.get("changed") else ""
        print(f"fresh-clone: {r['step']:<15}{r['status']}{extra}")
    load = report.get("load") or {}
    word = {True: "quiet", False: "not quiet", None: "not told"}[load.get("quiet_at_start")]
    print(
        f"fresh-clone: load before the first step {load.get('before')} on {load.get('cpus')} "
        f"processor(s): {word} at the start by the rule (at most "
        f"{QUIET_START_LOAD_PER_CPU} for each)"
    )
    if waited and not waited["found"]:
        print(
            "fresh-clone: the wait found no quiet and the run was started under the load "
            "above: the report says both"
        )
    told = load.get("refused_before") or {"kept": False}
    print(
        "fresh-clone: refusals before this start: "
        + (
            f"{told['times']} of this commit on file"
            if told.get("kept")
            else "not kept (no --refusals): not known, which is not none"
        )
    )
    for text in report.get("disclosed") or []:
        print(f"fresh-clone: said of the machine by the one who started the run: {text}")
    left_out = f"; not requested: {', '.join(report['not_requested'])}"
    print(
        f"fresh-clone: {report['verdict'].upper()} at {report['commit'][:12]} "
        f"({len(report['steps'])} steps{left_out if report['not_requested'] else ''})"
    )
    return report["exit_status"]


if __name__ == "__main__":
    sys.exit(main())
