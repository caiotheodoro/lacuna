#!/usr/bin/env python3
"""Record a rerun of `make sim` or `make rig-smoke` as a fixture under tests/fixtures/repro.

`make repro-fresh` does not rerun the simulator sweep or the rig. This writes what a
rerun of each gave on the machine that made it, read from the rerun's own files:

    sim        a sweep written elsewhere (`scripts/sim_coverage.py --out FILE`), compared
               with artifacts/sim_coverage.json: byte-identical or not, and if not, how
               many leaves differ and the largest absolute difference
    rig-smoke  a run of `make rig-smoke` (artifacts/rig/runs/smoke): the commit, the
               config hashes, the image digests, the parameters, the counts the target
               prints and the integrity check

The records are fixtures, not artifacts: no number in the paper, the README or the card
is sourced from them. `tests/test_repro_record.py` holds each to the tree it describes.

Usage: uv run python scripts/repro_record.py sim --rerun FILE [--out FILE]
       uv run python scripts/repro_record.py rig-smoke [--run DIR] [--note TEXT] [--out FILE]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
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


def sim_record(rerun: Path) -> dict:
    committed, again = json.loads(SIM.read_text()), json.loads(rerun.read_text())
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


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="what", required=True)
    s = sub.add_parser("sim")
    s.add_argument("--rerun", type=Path, required=True)
    s.add_argument("--out", type=Path, default=FIXTURES / "sim_rerun.json")
    r = sub.add_parser("rig-smoke")
    r.add_argument("--run", type=Path, default=ROOT / "artifacts" / "rig" / "runs" / "smoke")
    r.add_argument("--note")
    r.add_argument("--out", type=Path, default=FIXTURES / "rig_smoke.json")
    args = ap.parse_args(argv)
    record = sim_record(args.rerun) if args.what == "sim" else rig_record(args.run, args.note)
    args.out.write_text(json.dumps(record, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Fail closed at the command boundary; malformed input or setup exits 2."""
    try:
        return _main(argv)
    except Exception as exc:  # noqa: BLE001 - CLI boundary; no automation exception escapes
        print(f"repro-record: invalid or incomplete input/setup: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
