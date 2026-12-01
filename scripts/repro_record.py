#!/usr/bin/env python3
"""Record a rerun of `make sim` or `make rig-smoke` as a fixture under tests/fixtures/repro.

`make repro-fresh` does not rerun the simulator sweep or the rig. This writes what a
rerun of each gave on the machine that made it, read from the rerun's own files:

    sim        a sweep written elsewhere (`scripts/sim_coverage.py --out FILE`), compared
               with artifacts/sim_coverage.json: byte-identical or not, and if not, how
               many leaves differ and the largest absolute difference. With --timing
               (the file `scripts/sim_coverage.py --timing` wrote) or --log (the run's
               captured output, whose last line carries the seconds) the record also
               says how long the rerun took on that machine: wall-clock and CPU seconds
               of the command, not effort
    rig-smoke  a run of `make rig-smoke` (artifacts/rig/runs/smoke): the commit, the
               config hashes, the image digests, the parameters, the counts the target
               prints and the integrity check

The records are fixtures, not artifacts: no number in the paper, the README or the card
is sourced from them. `tests/test_repro_record.py` holds each to the tree it describes.

Usage: uv run python scripts/repro_record.py sim --rerun FILE [--timing FILE | --log FILE]
                                                   [--note TEXT] [--out FILE]
       uv run python scripts/repro_record.py rig-smoke [--run DIR] [--note TEXT] [--out FILE]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
SIM = ROOT / "artifacts" / "sim_coverage.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def leaves(node, at: str = ""):
    if isinstance(node, dict):
        for k in sorted(node):
            yield from leaves(node[k], f"{at}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from leaves(v, f"{at}/{i}")
    else:
        yield at, node


def compare(committed, rerun) -> dict:
    """How two JSON documents differ, leaf by leaf."""
    a, b = dict(leaves(committed)), dict(leaves(rerun))
    differing = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
    numeric = [
        abs(a[k] - b[k])
        for k in differing
        if all(isinstance(v, int | float) and not isinstance(v, bool) for v in (a[k], b[k]))
    ]
    return {
        "leaves": len(a),
        "only_in_committed": len(a.keys() - b.keys()),
        "only_in_rerun": len(b.keys() - a.keys()),
        "differing": len(differing),
        "max_abs_difference": max(numeric) if numeric else None,
        "first_differing": differing[:10],
    }


def machine() -> dict:
    import numpy

    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "numpy": numpy.__version__,
    }


def head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


WROTE_IN = re.compile(r"^wrote \S+ in ([0-9]+(?:\.[0-9]+)?)s$", re.M)
GNU_TIME = {
    "elapsed_wall_clock": re.compile(r"Elapsed \(wall clock\) time.*: ([0-9:.]+)$", re.M),
    "user_seconds": re.compile(r"User time \(seconds\): ([0-9.]+)$", re.M),
    "system_seconds": re.compile(r"System time \(seconds\): ([0-9.]+)$", re.M),
    "percent_of_cpu": re.compile(r"Percent of CPU this job got: ([0-9]+)%$", re.M),
}


def timing_from_log(text: str) -> dict:
    """What the plain sweep's own output says it took: the seconds on its last line and,
    if the run was under GNU `time -v`, that report's lines. No path is kept."""
    wrote = WROTE_IN.findall(text)
    if len(wrote) != 1:
        raise SystemExit("the log does not hold exactly one 'wrote FILE in Ns' line")
    out: dict = {"mode": "serial", "jobs": 1, "wall_seconds_this_session": float(wrote[0])}
    gnu = {k: m.group(1) for k, rx in GNU_TIME.items() if (m := rx.search(text))}
    if gnu:
        out["gnu_time"] = {k: v if k == "elapsed_wall_clock" else float(v) for k, v in gnu.items()}
    return out


def sim_record(
    rerun: Path, timing: Path | None = None, log: Path | None = None, note: str | None = None
) -> dict:
    committed, again = json.loads(SIM.read_text()), json.loads(rerun.read_text())
    took = None
    if timing:
        took = json.loads(timing.read_text())
    elif log:
        took = timing_from_log(log.read_text())
    return {
        "about": "Written by scripts/repro_record.py sim. A rerun of the simulator sweep "
        "compared with artifacts/sim_coverage.json. Not an artifact.",
        "commit": head(),
        "machine": machine(),
        "reps": again["reps"],
        "seed": again["seed"],
        "committed_sha256": sha256(SIM),
        "rerun_sha256": sha256(rerun),
        "byte_identical": SIM.read_bytes() == rerun.read_bytes(),
        "difference": compare(committed, again),
        "note": note,
        "timing": took,
    }


def rig_record(run: Path, note: str | None) -> dict:
    manifest = json.loads((run / "manifest.json").read_text())
    events = json.loads((run / "events.json").read_text())
    summary = json.loads((run / "summary.json").read_text())
    docker = subprocess.run(
        ["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True
    ).stdout.strip()
    return {
        "about": "Written by scripts/repro_record.py rig-smoke from one run of "
        "`make rig-smoke`: unstressed, scripted sessions, no model. A check that the rig "
        "runs on this machine, not a measurement. Not an artifact.",
        "commit": manifest["commit"],
        "source_worktree_dirty": manifest["dirty"],
        "machine": {"system": platform.system(), "machine": platform.machine()},
        "docker_server": docker or None,
        "note": note,
        "configs": manifest["configs"],
        "source_sha256": manifest["source_sha256"],
        "driver_sha256": manifest["driver_sha256"],
        "lock_sha256": manifest["lock_sha256"],
        "images": manifest["images"],
        "params": manifest["params"],
        "agent_exit_codes": events["agent_exit_codes"],
        "integrity": events["integrity"],
        "headline": summary["headline"],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="what", required=True)
    s = sub.add_parser("sim")
    s.add_argument("--rerun", type=Path, required=True)
    how = s.add_mutually_exclusive_group()
    how.add_argument("--timing", type=Path, help="written by sim_coverage.py --timing")
    how.add_argument("--log", type=Path, help="the plain sweep's captured output")
    s.add_argument("--note")
    s.add_argument("--out", type=Path, default=FIXTURES / "sim_rerun.json")
    r = sub.add_parser("rig-smoke")
    r.add_argument("--run", type=Path, default=ROOT / "artifacts" / "rig" / "runs" / "smoke")
    r.add_argument("--note")
    r.add_argument("--out", type=Path, default=FIXTURES / "rig_smoke.json")
    args = ap.parse_args(argv)
    if args.what == "sim":
        record = sim_record(args.rerun, args.timing, args.log, args.note)
    else:
        record = rig_record(args.run, args.note)
    args.out.write_text(json.dumps(record, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
