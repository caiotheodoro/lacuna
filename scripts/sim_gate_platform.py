#!/usr/bin/env python3
"""`lc_gated@trace+proxy+env` on another machine: which replicates it refuses there.

D165 left three values of artifacts/sim_coverage.json on `l0_auditor_copies_trace`
unreproduced and named two replicates, either of which, refused alone, gives the
committed summary. Which of them the artifact's machine refused could not be run: that
machine was not available. This script is what is run on a machine of another kind (a
hosted macOS runner, `.github/workflows/sim-gate-platform.yml`) to ask it.

It writes one record per machine. For each of the two scenarios D155 found to differ:

  - every replicate's table drawn again by `coverage.run_once` and `lc_gated` run on it,
    whole, in this process; the summary; whether it is the committed one; the replicates
    refused;
  - the fitted points on the tables the D165 record lists (its `--recheck`).

`--compare` reads two or more such records and says which replicates one machine refuses
and another does not. Nothing here is the estimator, nothing zeroes a cell, and no
artifact is written or replaced.

Usage: uv run python scripts/sim_gate_platform.py --out FILE [--jobs N]
       uv run python scripts/sim_gate_platform.py --compare FILE FILE [FILE ...]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_gate_indeterminate as gi  # noqa: E402
import sim_knife_edge as ke  # noqa: E402

from lacuna import coverage  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_indeterminate.json"


def arithmetic() -> dict:
    """What does the arithmetic in this process, as far as the process can say: the
    linear algebra library numpy was built against, the C library, the system's version.
    No host name, user or path."""
    deps = np.show_config(mode="dicts").get("Build Dependencies", {})
    blas = deps.get("blas", {})
    lapack = deps.get("lapack", {})
    simd = np.show_config(mode="dicts").get("SIMD Extensions", {})
    return {
        "blas": {k: blas.get(k) for k in ("name", "version", "openblas configuration")},
        "lapack": {k: lapack.get(k) for k in ("name", "version")},
        "simd_found": simd.get("found"),
        "libc": list(platform.libc_ver()),
        "mac_ver": platform.mac_ver()[0] or None,
        "processor": platform.processor() or None,
    }


def scenario(name: str, committed: dict, jobs: int) -> dict:
    rows = gi.replicates(name, committed["reps"], committed["seed"], jobs, with_lc=True)
    here = coverage.summarise([(r["n_true"], r["estimate"]) for r in rows])
    target = committed["scenarios"][name]["estimators"][gi.KEY]
    return {
        "summary_here": here,
        "summary_committed": target,
        "equal": here == target,
        "replicates": len(rows),
        "refused": [r["rep"] for r in rows if not r["estimate"].bounded],
        # A draw that differed between machines would make the comparison of decisions
        # meaningless; the tables' hash says they are the same tables.
        "tables_sha256": hashlib.sha256(
            json.dumps([r["table"] for r in rows]).encode()
        ).hexdigest(),
        "decided_by_an_indeterminate_model": [
            r["rep"] for r in rows if r["decided_by_an_indeterminate_model"]
        ],
    }


def record(jobs: int, label: str | None) -> dict:
    committed = json.loads(gi.SIM.read_text())
    return {
        "about": "Written by scripts/sim_gate_platform.py. lc_gated@trace+proxy+env run "
        "whole on every replicate of the two scenarios, in the process described under "
        "machine and arithmetic: the summary, whether it is the one in "
        "artifacts/sim_coverage.json, and the replicates refused. Not an artifact.",
        "commit": ke.head(),
        "label": label,
        "machine": ke.machine(),
        "arithmetic": arithmetic(),
        "reps": committed["reps"],
        "seed": committed["seed"],
        "estimator": gi.KEY,
        "sim_coverage_sha256": hashlib.sha256(gi.SIM.read_bytes()).hexdigest(),
        "scenarios": {name: scenario(name, committed, jobs) for name in gi.DEFAULT},
        "recheck_of_the_d165_record": {
            "record_sha256": hashlib.sha256(RECORD.read_bytes()).hexdigest(),
            "tables": gi.recheck(json.loads(RECORD.read_text())),
        },
    }


def compare(records: list[dict]) -> dict:
    """Per scenario: do the records hold the same tables, and against the first record,
    which replicates each other record refuses that the first does not, and the reverse."""
    out = {}
    first = records[0]
    for name, base in first["scenarios"].items():
        rows = []
        for r in records:
            sc = r["scenarios"][name]
            rows.append(
                {
                    "label": r.get("label"),
                    "machine": r["machine"],
                    "blas": r["arithmetic"]["blas"]["name"],
                    "equal_to_committed": sc["equal"],
                    "same_tables_as_first": sc["tables_sha256"] == base["tables_sha256"],
                    "refused_and_not_by_first": sorted(set(sc["refused"]) - set(base["refused"])),
                    "refused_by_first_only": sorted(set(base["refused"]) - set(sc["refused"])),
                }
            )
        out[name] = rows
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--jobs", type=int, default=1, help="worker processes")
    ap.add_argument("--label", help="a name for the machine, written into the record")
    ap.add_argument("--compare", type=Path, nargs="+", help="records of this script")
    args = ap.parse_args(argv)
    if args.compare:
        if len(args.compare) < 2:
            ap.error("--compare needs two records or more")
        text = gi._dump(compare([json.loads(p.read_text()) for p in args.compare]))
    else:
        text = gi._dump(record(args.jobs, args.label))
    if args.out:
        args.out.write_text(text)
        print(f"wrote {args.out}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
