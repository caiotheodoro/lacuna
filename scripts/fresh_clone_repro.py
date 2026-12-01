#!/usr/bin/env python3
"""Clone a commit of this repository into an empty directory and reproduce it there.

What a reader does with a clone is `make install`, `make validate`, `make paper`. This
runs those, and the other targets that regenerate something committed, in a clone that
has nothing but the committed tree: no `.venv`, no built PDF, no ignored file. After each
step that rewrites committed files the clone is asked `git status --porcelain`; a step
that leaves a difference has not regenerated the committed file, and fails.

    install         make install (uv sync from uv.lock); uv.lock must not change
    lint            make lint
    test            make test
    privacy-gate    make privacy-gate
    card            make card; MEASUREMENT_CARD.json must come out as committed
    tables          scripts/paper_tables.py; paper/tables must come out as committed
    figures         scripts/paper_figures.py; paper/figures must come out as committed
    paper           make paper (tectonic); paper/lacuna-v1.build.json must come out as
                    committed, which says the PDF has the recorded SHA-256
    paper-check     make paper-check (pdftotext)
    dist-check      make dist-check
    repro-headline  scripts/repro_headline.py, its own report embedded
    dataset         make dataset (builds dataset/, dry-run of the publish; uploads nothing)

`validate` is lint, test and privacy-gate, run one at a time so each is recorded.
`install`, `figures`, `paper` and `dataset` use the network (packages, the TeX bundle);
the rest do not. The clone is local: nothing is fetched from a remote and nothing is
pushed.

A step whose tool is not on this machine (tectonic for `paper`, pdftotext for
`paper-check`) is recorded as `unavailable`, never as passed, and the verdict is then
`incomplete` and the exit status 2. A step that fails makes the verdict `failed` and the
exit status 1. `reproduced` needs every requested step to pass, and its `scope` says
which steps those were.

The report (`--report`) records the commit, the machine, the versions of the tools and
each step's command, exit status and wall-clock seconds. The seconds are how long the
command ran on that machine, not effort. Nothing is written under the source tree
unless `--report` points there.

`--lanes` runs the steps in up to four clones of the same commit at once (LANES below):
the steps that regenerate and build stay in one clone, in their order, and `test`,
`repro-headline` and `dataset`, which read nothing an earlier step leaves behind, get a
clone each. Every clone is made the same way and is given its own `make install`, held
to the same rule as the `install` step (exit 0, `uv.lock` unchanged); a lane whose
install fails has its steps recorded as failed, not run. No step is dropped, shortened
or given another command; what changes is that a step no longer starts from the files
the steps before it left in the clone, and that the wall-clock is the longest lane's and
not the sum. The report says `"lanes": true` and names each step's lane.

With `--report`, the state is also written to `<report>.partial` after every step, with
the verdict `unfinished` and exit status 3, and removed when the run ends. A run that is
stopped therefore leaves what it had established and what was pending; it is never a
pass and is not a report (`tests/test_fresh_clone_repro.py`).

The variables of DECLARED that are set where the run is started reach the clone like
the rest of the environment, and the report records their values: they change how long
the dataset tests may take, how many shares run them and which BLAS kernel is used.

Usage: uv run python scripts/fresh_clone_repro.py [--ref REF] [--steps a,b,..]
           [--skip a,b,..] [--python X.Y] [--keep DIR] [--report FILE] [--lanes]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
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
# What a state written before the run ended says of itself. `verdict` never returns these.
UNFINISHED = (3, "unfinished")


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


def run_step(step: Step, clone: Path, env: dict[str, str], headline: Path) -> dict:
    cmd = [headline.as_posix() if a == "{headline}" else a for a in step.cmd]
    shown = " ".join("<tmp>/headline.json" if a == "{headline}" else a for a in step.cmd)
    rec: dict = {"step": step.name, "command": shown}
    missing = [t for t in step.needs if shutil.which(t) is None]
    if missing:
        rec |= {"status": "unavailable", "missing": missing}
        return rec
    print(f"fresh-clone: {step.name}: {shown}", flush=True)
    start = time.monotonic()
    r = subprocess.run(
        cmd, cwd=clone, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    rec["seconds"] = round(time.monotonic() - start, 1)
    rec["exit_status"] = r.returncode
    ok = r.returncode == 0
    if step.regenerates:
        rec["changed"] = changed(clone)
        ok = ok and not rec["changed"]
    rec["status"] = "passed" if ok else "failed"
    tail = r.stdout.strip().splitlines()[-TAIL_LINES:]
    if step.name in ("test", "dataset") or not ok:
        # The counts of passed and skipped tests, or what went wrong.
        rec["output_tail"] = [line.replace(str(clone), "<clone>") for line in tail]
    if step.name == "repro-headline" and headline.exists():
        rec["headline"] = json.loads(headline.read_text())
    print(f"fresh-clone: {step.name}: {rec['status']} ({rec['seconds']} s)", flush=True)
    return rec


def verdict(records: list[dict]) -> tuple[int, str]:
    """(exit status, verdict). A step not run for want of a tool is never a pass."""
    states = {r["status"] for r in records}
    if "failed" in states:
        return 1, "failed"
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
) -> dict | None:
    """Run one lane's steps in its clone, calling `done(record)` after each.

    With `own_install`, a lane that does not hold the `install` step installs first; that
    record is returned and is not one of the steps. If it fails, the lane's steps are
    failed without running.
    """
    run = run_step
    installed = None
    if own_install and INSTALL not in steps:
        installed = run(INSTALL, clone, env, headline) | {"lane": lane}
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
        rec = run(step, clone, env, headline) | {"lane": lane}
        done(rec)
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
) -> dict:
    env = clean_env(python)
    lanes_planned = plan(steps, lanes)
    with tempfile.TemporaryDirectory(prefix="lacuna-fresh-") as tmp:
        base = keep or Path(tmp) / "clone"
        if base.exists() and any(base.iterdir()):
            raise SystemExit(f"{base} is not empty: a fresh clone needs an empty directory")
        clones = {lane: (base / lane if lanes else base) for lane, _ in lanes_planned}
        sha = ""
        for clone in clones.values():
            sha = clone_commit(source, ref, clone)
        if not sha:
            sha = git(["rev-parse", "--verify", f"{ref}^{{commit}}"], source).strip()
        dirty = bool(changed(source))
        headline = Path(tmp) / "headline.json"
        records: list[dict] = []
        installs: dict[str, dict] = {}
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
            if lanes:
                out["lanes"] = True
                out["lane_installs"] = [installs[k] for k in sorted(installs)]
            out["declared_environment"] = declared(env)
            out["steps"] = recs
            return out

        def done(rec: dict) -> None:
            with lock:
                records.append(rec)
                if partial:
                    partial.parent.mkdir(parents=True, exist_ok=True)
                    partial.write_text(json.dumps(state(False), indent=1) + "\n")

        def installed(rec: dict) -> None:
            with lock:
                installs[rec["lane"]] = rec

        def work(lane: str, mine: list[Step]) -> None:
            try:
                run_lane(lane, mine, clones[lane], env, headline, done, lanes, installed)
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
        return state(True) | {
            "machine": {
                "system": platform.system(),
                "machine": platform.machine(),
                "platform": platform.platform(),
            },
            "python_requested": python,
            "environment": clone_python(first, env) if first else None,
            "tools": tool_versions(),
        }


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
    ap.add_argument("--skip", help="comma-separated steps to leave out; they are recorded")
    ap.add_argument("--python", help="interpreter for uv in the clone (UV_PYTHON), e.g. 3.11")
    ap.add_argument("--keep", type=Path, help="clone here (an empty directory) and keep it")
    ap.add_argument("--report", type=Path, help="write the report as JSON here")
    ap.add_argument(
        "--lanes",
        action="store_true",
        help="run test, repro-headline and dataset each in a clone of their own, at once",
    )
    args = ap.parse_args(argv)

    steps = select(args.steps, args.skip)
    for tool in ("git", "make", "uv"):
        if shutil.which(tool) is None:
            raise SystemExit(f"fresh-clone: needs {tool}")
    partial = args.report.with_name(args.report.name + ".partial") if args.report else None
    report = reproduce(ROOT, args.ref, steps, args.python, args.keep, args.lanes, partial)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=1) + "\n")
        partial.unlink(missing_ok=True)
    for r in report["steps"]:
        extra = f" missing {r['missing']}" if r["status"] == "unavailable" else ""
        extra += f" changed {r['changed']}" if r.get("changed") else ""
        print(f"fresh-clone: {r['step']:<15}{r['status']}{extra}")
    left_out = f"; not requested: {', '.join(report['not_requested'])}"
    print(
        f"fresh-clone: {report['verdict'].upper()} at {report['commit'][:12]} "
        f"({len(report['steps'])} steps{left_out if report['not_requested'] else ''})"
    )
    return report["exit_status"]


if __name__ == "__main__":
    sys.exit(main())
