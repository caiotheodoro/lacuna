#!/usr/bin/env python3
"""Simulated coverage of `ll_bic_extended` beside `ll_bic` and `ll_independence` (D147).

    uv run python scripts/sim_ll_bic_extended.py --reps 3000 --seed 2026 --workers 4

Post hoc to every registration. D145 added `ll_bic_extended` and listed its simulated
coverage under the registered scenarios as not checked. This checks it, on the tables
`make sim` draws: for scenario number `i` the generator is `default_rng([seed, i])` and
only `Scenario.sample` draws from it, exactly as in `lacuna.coverage.sweep`, so the first
500 tables of each scenario at seed 2026 are the tables of `artifacts/sim_coverage.json`
and `ll_bic`'s coverage on them must equal that file's. `check_against_sim_coverage` in the
output says whether it does.

Each scenario runs in its own process and writes its part to `--parts`; a stopped sweep
resumes from the parts that exist.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from lacuna.coverage import label, summarise, witness_sets
from lacuna.estimators import existence, loglinear
from lacuna.histories import keep_witnesses
from lacuna.sim import SCENARIOS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "sim_ll_bic_extended.json"
ESTIMATORS = {
    "ll_bic": loglinear.best_bic,
    "ll_bic_extended": existence.best_bic_extended,
    "ll_independence": loglinear.independence,
}
REFERENCE_REPS = 500  # `make sim`


def same(a, b) -> bool:
    """Same interval ends and a point within 1e-6, or both without a finite point."""
    if not (math.isfinite(a.point) and math.isfinite(b.point)):
        return math.isfinite(a.point) == math.isfinite(b.point) and a.lo == b.lo and a.hi == b.hi
    return abs(a.point - b.point) <= 1e-6 and a.lo == b.lo and a.hi == b.hi


def one_scenario(args: tuple[int, str, int, int, str]) -> dict:
    i, name, reps, seed, parts = args
    part = Path(parts) / f"{name}-{seed}-{reps}.json"
    if part.exists():
        return json.loads(part.read_text())
    s = SCENARIOS[name]
    rng = np.random.default_rng([seed, i])
    rows: dict[str, list] = {}
    first: dict[str, list] = {}
    paired: dict[str, dict[str, int]] = {}
    for rep in range(reps):
        full = s.sample(rng)
        n_true = int(full.sum())
        observed = full.copy()
        observed[0] = 0
        for keep in witness_sets(s):
            table = keep_witnesses(observed, keep)
            got = {k: fn(table) for k, fn in ESTIMATORS.items()}
            for k, e in got.items():
                key = f"{k}@{label(keep)}"
                rows.setdefault(key, []).append((n_true, e))
                if rep < REFERENCE_REPS:
                    first.setdefault(key, []).append((n_true, e))
            p = paired.setdefault(label(keep), dict.fromkeys(
                ("same_estimate", "table_has_a_boundary_model", "both_cover", "only_ll_bic_covers",
                 "only_extended_covers", "neither_covers", "ll_bic_unbounded",
                 "extended_unbounded"), 0))  # fmt: skip
            a, b = got["ll_bic"], got["ll_bic_extended"]
            ca, cb = a.covers(n_true), b.covers(n_true)
            p["same_estimate"] += same(a, b)
            p["table_has_a_boundary_model"] += bool(existence.boundary_models(table))
            p["both_cover"] += ca and cb
            p["only_ll_bic_covers"] += ca and not cb
            p["only_extended_covers"] += cb and not ca
            p["neither_covers"] += not ca and not cb
            p["ll_bic_unbounded"] += not a.bounded
            p["extended_unbounded"] += not b.bounded
    out = {
        "level": s.level,
        "n_actions": s.n_actions,
        "estimators": {k: summarise(v) for k, v in rows.items()},
        "first_500": {k: summarise(v) for k, v in first.items()},
        "ll_bic_against_extended": paired,
    }
    part.parent.mkdir(parents=True, exist_ok=True)
    tmp = part.with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    tmp.replace(part)
    return out


def check(scenarios: dict, seed: int) -> dict:
    """`ll_bic` and `ll_independence` on the first 500 tables against `make sim`'s file."""
    ref = json.loads((ROOT / "artifacts" / "sim_coverage.json").read_text())
    if ref["seed"] != seed or ref["reps"] != REFERENCE_REPS:
        return {"comparable": False}
    differ = []
    cells = 0
    for name, sc in scenarios.items():
        for key, got in sc["first_500"].items():
            if key.startswith("ll_bic_extended"):
                continue
            cells += 1
            want = ref["scenarios"][name]["estimators"][key]
            if any(got[f] != want[f] for f in ("coverage", "unbounded_rate", "mean_width")):
                differ.append(f"{name}/{key}")
    return {"comparable": True, "cells": cells, "cells_that_differ": differ}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reps", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--parts", type=Path, default=Path("/tmp/lacuna-sim-ll-bic-extended"))
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    jobs = [(i, name, a.reps, a.seed, str(a.parts)) for i, name in enumerate(SCENARIOS)]
    with ProcessPoolExecutor(a.workers) as pool:
        parts = list(pool.map(one_scenario, jobs))
    scenarios = dict(zip(SCENARIOS, parts, strict=True))
    result = {
        "post_hoc": True,
        "decision": "D147",
        "reps": a.reps,
        "seed": a.seed,
        "nominal": 0.95,
        "numpy": np.__version__,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "check_against_sim_coverage": check(scenarios, a.seed) if a.reps >= REFERENCE_REPS
        else {"comparable": False},
        "scenarios": scenarios,
    }  # fmt: skip
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    for name, sc in scenarios.items():
        for key in sorted(sc["estimators"]):
            m = sc["estimators"][key]
            print(f"{name:26} {key:36} {m['coverage']:.4f} ±{m['coverage_mcse']:.4f} "
                  f"unb {m['unbounded_rate']:.3f}")  # fmt: skip
    print(json.dumps(result["check_against_sim_coverage"]))


if __name__ == "__main__":
    main()
