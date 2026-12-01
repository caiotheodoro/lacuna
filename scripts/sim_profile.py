#!/usr/bin/env python3
"""Where the simulator sweep (`make sim`) spends its time, estimator by estimator.

Draws the first replicates of each scenario from the sweep's own streams and times every
estimator `coverage.run_once` calls on them, in CPU seconds of this process
(`time.process_time`), so other jobs on the machine do not enter the figure. Writes a
fixture, not an artifact: no number in the paper, the README or the card is sourced from
it. `projected_cpu_seconds` is the per-replicate mean times the sweep's replicate count,
a projection from these few replicates and not a measurement of the sweep.

Usage: uv run python scripts/sim_profile.py [--reps 5] [--seed 2026] [--sweep-reps 500]
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

from lacuna import coverage
from lacuna.estimators import baselines, bounds
from lacuna.histories import keep_witnesses
from lacuna.sim import SCENARIOS

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "repro" / "sim_profile.json"


def calls(s, observed):
    """Every estimator call of `coverage.run_once` on one observed table, by name."""
    yield "trust_trace", lambda: baselines.trust_trace(observed)
    if s.k == 4:
        yield "auditor_count", lambda: baselines.auditor_count(observed)
    for keep in coverage.witness_sets(s):
        table = keep_witnesses(observed, keep)
        for name, fn in coverage.PER_SET.items():
            yield f"{name}@{coverage.label(keep)}", lambda fn=fn, table=table: fn(table)
        if keep == (0, 1, 2):
            for g in coverage.ANCHOR_GAMMAS:
                yield (
                    f"anchor_g{g:g}@{coverage.label(keep)}",
                    lambda g=g, table=table: bounds.anchor_bounds(table, gamma=g, anchor=2),
                )


def profile(reps: int, seed: int, sweep_reps: int) -> dict:
    scenarios = {}
    for i, (name, s) in enumerate(SCENARIOS.items()):
        rng = np.random.default_rng([seed, i])
        cpu: dict[str, float] = {}
        for _ in range(reps):
            observed = s.sample(rng)
            observed[0] = 0
            for est, call in calls(s, observed):
                c0 = time.process_time()
                call()
                cpu[est] = cpu.get(est, 0.0) + time.process_time() - c0
        per_rep = {k: round(v / reps, 4) for k, v in cpu.items()}
        scenarios[name] = {
            "witnesses": s.k,
            "cpu_seconds_per_replicate": round(sum(cpu.values()) / reps, 4),
            "by_estimator": dict(sorted(per_rep.items(), key=lambda kv: -kv[1])),
        }
    total = sum(sc["cpu_seconds_per_replicate"] for sc in scenarios.values())
    family: dict[str, float] = {}
    for sc in scenarios.values():
        for est, v in sc["by_estimator"].items():
            fam = est.split("@")[0]
            fam = "anchor" if fam.startswith("anchor_") else fam
            family[fam] = family.get(fam, 0.0) + v
    return {
        "about": "Written by scripts/sim_profile.py. CPU seconds of each estimator call of "
        "the simulator sweep, on the sweep's first replicates. Not an artifact.",
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "seed": seed,
        "replicates_timed_per_scenario": reps,
        "cpu_seconds_per_replicate_all_scenarios": round(total, 4),
        "share_by_estimator_family": {
            k: round(v / total, 4) for k, v in sorted(family.items(), key=lambda kv: -kv[1])
        },
        "projection": {
            "sweep_reps": sweep_reps,
            "projected_cpu_seconds": round(total * sweep_reps, 1),
        },
        "scenarios": scenarios,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--sweep-reps", type=int, default=500)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    args.out.write_text(json.dumps(profile(args.reps, args.seed, args.sweep_reps), indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
