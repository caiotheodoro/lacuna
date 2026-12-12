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

Usage: uv run python scripts/fresh_clone_repro.py [--ref REF] [--steps a,b,..]
           [--skip a,b,..] [--python X.Y] [--keep DIR] [--report FILE]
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
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Variables that would make the clone's make or uv act on the source tree's environment.
SCRUB = ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")
TAIL_LINES = 15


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
    if step.name == "test" or not ok:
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


def reproduce(
    source: Path, ref: str, steps: list[Step], python: str | None = None, keep: Path | None = None
) -> dict:
    env = clean_env(python)
    with tempfile.TemporaryDirectory(prefix="lacuna-fresh-") as tmp:
        clone = keep or Path(tmp) / "clone"
        if clone.exists() and any(clone.iterdir()):
            raise SystemExit(f"{clone} is not empty: a fresh clone needs an empty directory")
        sha = clone_commit(source, ref, clone)
        headline = Path(tmp) / "headline.json"
        records = []
        for step in steps:
            records.append(run_step(step, clone, env, headline))
            if records[-1]["status"] == "failed" and step.name == "install":
                break  # nothing after it can run
        status, word = verdict(records)
        return {
            "about": "Written by scripts/fresh_clone_repro.py. Seconds are wall-clock on "
            "this machine. `reproduced` covers the steps in `scope` and no others.",
            "evidence_status": (
                "local operational diagnostic provenance only; external reproduction evidence "
                "requires independent attestation"
            ),
            "attestation_boundary": (
                "Execution occurrence, byte custody, hardware truth, completeness, external "
                "retrievability, immutability, and independent review are external facts "
                "this report does not attest."
            ),
            "commit": sha,
            "source_worktree_dirty": bool(changed(source)),
            "verdict": word,
            "exit_status": status,
            "scope": [r["step"] for r in records],
            "not_requested": [n for n in NAMES if n not in {s.name for s in steps}],
            "machine": {
                "system": platform.system(),
                "machine": platform.machine(),
                "platform": platform.platform(),
            },
            "python_requested": python,
            "environment": clone_python(clone, env),
            "tools": tool_versions(),
            "steps": records,
        }


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--ref", default="HEAD", help="the commit to clone (default HEAD)")
    ap.add_argument("--steps", help=f"comma-separated; default {','.join(DEFAULT)}")
    ap.add_argument("--skip", help="comma-separated steps to leave out; they are recorded")
    ap.add_argument("--python", help="interpreter for uv in the clone (UV_PYTHON), e.g. 3.11")
    ap.add_argument("--keep", type=Path, help="clone here (an empty directory) and keep it")
    ap.add_argument("--report", type=Path, help="write the report as JSON here")
    args = ap.parse_args(argv)

    steps = select(args.steps, args.skip)
    for tool in ("git", "make", "uv"):
        if shutil.which(tool) is None:
            raise SystemExit(f"fresh-clone: needs {tool}")
    report = reproduce(ROOT, args.ref, steps, args.python, args.keep)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=1) + "\n")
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


def main(argv: list[str] | None = None) -> int:
    """Fail-closed command entry: reproduced 0, failed 1, incomplete/invalid 2."""
    try:
        return _main(argv)
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        print(f"fresh-clone: invalid or incomplete invocation: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - CLI boundary; no automation exception escapes
        print(f"fresh-clone: invalid or incomplete invocation: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
