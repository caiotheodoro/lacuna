#!/usr/bin/env python3
"""Find the replicates on which `lc_gated@trace+proxy+env` can differ between machines.

A whole rerun of the sweep differs from artifacts/sim_coverage.json in one estimator on
two scenarios, by one replicate in 500 each (tests/fixtures/repro/sim_rerun_checkpointed.json).
The machine that wrote the artifact kept no per-replicate rows, so the replicate cannot be
read off a diff. This script finds it from the two ends that do exist:

  1. It reruns only that estimator on the scenario's 500 tables (the tables are drawn by
     `coverage.run_once`, which is where the truth is hidden; nothing here zeroes a cell).
  2. For every replicate it asks: if this machine's gate had decided the other way here,
     would the scenario's summary be the committed one, to every printed digit? The
     replicates for which the answer is yes are the candidates.
  3. For every replicate it measures how far each comparison in the gate is from its
     threshold: a log-linear model's BIC against best + delta_bic, its point against the
     cap, its point against each end of the latent-class interval. A decision that sits at
     rounding distance from a threshold is one that two arithmetic libraries can decide
     differently; one that sits far from it is not.

It writes a record, not an artifact, and it replaces nothing.

Usage: uv run python scripts/sim_knife_edge.py [--out FILE] [--scenario NAME ...] [--jobs N]
       uv run python scripts/sim_knife_edge.py --recheck FILE   (the listed tables again, here)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import os
import platform
import subprocess
from pathlib import Path

import numpy as np

from lacuna import coverage
from lacuna.estimators import Estimate
from lacuna.estimators.diagnostics import DELTA_BIC, lc_gated
from lacuna.estimators.latent_class import latent_class
from lacuna.estimators.loglinear import CAP_RATIO, fit_conditional, model_space
from lacuna.histories import n_witnesses, observed_total
from lacuna.sim import SCENARIOS

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "artifacts" / "sim_coverage.json"
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_knife_edge.json"
KEY = "lc_gated@trace+proxy+env"
DEFAULT = ("l0_auditor_copies_trace", "l2_env_blind")
# How many of the closest decisions to list per scenario.
LISTED = 5


def gate_margins(table: np.ndarray, reported: Estimate) -> dict:
    """The gate of `diagnostics.lc_gated`, comparison by comparison, with the signed
    distance of each from its threshold. Positive is the side that keeps the model in
    (BIC), keeps it bounded (cap) or keeps the latent-class interval (ends)."""
    n = observed_total(table)
    fits = [fit_conditional(table, m) for m in model_space(n_witnesses(table))]
    conv = [f for f in fits if f.converged]
    out: dict = {"n_observed": n, "models": len(fits), "converged": len(conv), "margins": []}
    if not conv:
        return out
    best = min(f.bic for f in conv)
    supported = []
    for f in conv:
        gap = f.bic - best
        if gap != 0.0:
            out["margins"].append({"what": "bic", "pairs": f.pairs, "value": DELTA_BIC - gap})
        if gap <= DELTA_BIC:
            point = n + f.z0
            supported.append((f.pairs, point))
            if math.isfinite(point):
                out["margins"].append(
                    {"what": "cap", "pairs": f.pairs, "value": CAP_RATIO * n - point}
                )
    # A bounded `lc_gated` is the latent-class estimate itself; only a refusal needs it run.
    est = reported if reported.bounded else latent_class(table)
    out["lc"] = [float(est.point), float(est.lo), float(est.hi)]
    for pairs, point in supported:
        if math.isfinite(point):
            ends = {"pairs": pairs, "point": point}
            out["margins"].append({"what": "lc_lo", "value": point - est.lo, **ends})
            out["margins"].append({"what": "lc_hi", "value": est.hi - point, **ends})
    return out


def one_replicate(task: tuple[str, int, dict]) -> dict:
    """One replicate's table (as `run_once` hands it to the estimators), this machine's
    `lc_gated` on it, and the gate's margins."""
    name, rep, state = task
    seen: list[np.ndarray] = []

    def capture(table: np.ndarray) -> Estimate:
        seen.append(np.array(table))
        return lc_gated(table)

    per_set, gammas = coverage.PER_SET, coverage.ANCHOR_GAMMAS
    coverage.PER_SET, coverage.ANCHOR_GAMMAS = {"lc_gated": capture}, ()
    try:
        rng = np.random.default_rng()
        rng.bit_generator.state = state
        n_true, ests = coverage.run_once(SCENARIOS[name], rng)
    finally:
        coverage.PER_SET, coverage.ANCHOR_GAMMAS = per_set, gammas
    table = seen[0]  # the trace+proxy+env set is the first one run
    return {
        "rep": rep,
        "n_true": n_true,
        "table": [int(c) for c in table],
        "estimate": ests[KEY],
        **gate_margins(table, ests[KEY]),
    }


def replicates(name: str, reps: int, seed: int, jobs: int) -> list[dict]:
    index = list(SCENARIOS).index(name)
    states = coverage.stream_states(SCENARIOS[name], index, reps, seed)
    tasks = [(name, rep, state) for rep, state in enumerate(states)]
    if jobs == 1:
        return [one_replicate(t) for t in tasks]
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(one_replicate, tasks, chunksize=5))


def other_way(row: dict) -> Estimate:
    """What the gate reports on this replicate if it decides the other way: the
    latent-class interval where this machine refused, a refusal where it did not."""
    n = row["n_observed"]
    if row["estimate"].bounded:
        return Estimate("lc_gated", n, math.inf, float(n), math.inf, {})
    point, lo, hi = row["lc"]
    return Estimate("lc_gated", n, point, lo, hi, {})


def closest(row: dict) -> dict | None:
    finite = [m for m in row["margins"] if math.isfinite(m["value"])]
    if not finite:
        return None
    m = min(finite, key=lambda m: abs(m["value"]))
    out = {"what": m["what"], "pairs": [list(p) for p in m["pairs"]], "value": m["value"]}
    if "point" in m:
        out["model_point"] = m["point"]
    return out


def show(row: dict) -> dict:
    e = row["estimate"]
    return {
        "rep": row["rep"],
        "n_true": row["n_true"],
        "table": row["table"],
        "bounded_here": e.bounded,
        "interval_here": [e.lo, e.hi if e.bounded else "inf"],
        "lc_point_lo_hi": row.get("lc"),
        "models_converged": [row["converged"], row["models"]],
        "closest_margin": closest(row),
    }


def scenario_record(name: str, reps: int, seed: int, committed: dict, jobs: int) -> dict:
    rows = replicates(name, reps, seed, jobs)
    pairs = [(r["n_true"], r["estimate"]) for r in rows]
    here = coverage.summarise(pairs)
    target = committed["scenarios"][name]["estimators"][KEY]
    candidates = []
    if here != target:
        for i, row in enumerate(rows):
            if "lc" not in row:
                continue
            flipped = pairs[:i] + [(row["n_true"], other_way(row))] + pairs[i + 1 :]
            if coverage.summarise(flipped) == target:
                candidates.append(show(row))
    ranked = sorted(
        (r for r in rows if closest(r) is not None), key=lambda r: abs(closest(r)["value"])
    )
    return {
        "summary_here": here,
        "summary_committed": target,
        "equal": here == target,
        "single_flips_that_give_the_committed_summary": candidates,
        "closest_decisions": [show(r) for r in ranked[:LISTED]],
    }


def recheck(record: dict) -> dict:
    """The gate again, in this process, on the tables a record lists: the candidates and
    the closest decisions. Run under another interpreter, numpy or OPENBLAS_CORETYPE, it
    says whether the decision on a table depends on which arithmetic library ran it."""
    out = {}
    for name, sc in record["scenarios"].items():
        listed = sc["single_flips_that_give_the_committed_summary"] + sc["closest_decisions"]
        rows = {}
        for item in listed:
            table = np.array(item["table"])
            est = lc_gated(table)
            row = {"estimate": est, **gate_margins(table, est)}
            rows[str(item["rep"])] = {
                "bounded_in_record": item["bounded_here"],
                "bounded_now": est.bounded,
                "closest_margin_now": closest(row),
            }
        out[name] = rows
    return out


def machine() -> dict:
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "OPENBLAS_CORETYPE": os.environ.get("OPENBLAS_CORETYPE"),
    }


def head() -> str:
    got = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return got.stdout.strip() or "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", action="append", help=f"repeatable; default {DEFAULT}")
    ap.add_argument("--out", type=Path, help=f"default {OUT.relative_to(ROOT)}")
    ap.add_argument("--jobs", type=int, default=1, help="worker processes")
    ap.add_argument("--recheck", type=Path, help="a record of this script; rerun its tables")
    args = ap.parse_args(argv)
    if args.recheck:
        again = {
            "about": "Written by scripts/sim_knife_edge.py --recheck. The gate run again, in "
            "the process described under machine, on the tables another record of the "
            "script lists. Not an artifact.",
            "commit": head(),
            "machine": machine(),
            "record_sha256": hashlib.sha256(args.recheck.read_bytes()).hexdigest(),
            "tables": recheck(json.loads(args.recheck.read_text())),
        }
        text = json.dumps(again, indent=1) + "\n"
        if args.out:
            args.out.write_text(text)
        else:
            print(text, end="")
        return 0
    args.out = args.out or OUT
    committed = json.loads(SIM.read_text())
    reps, seed = committed["reps"], committed["seed"]
    scenarios = {
        name: scenario_record(name, reps, seed, committed, args.jobs)
        for name in args.scenario or DEFAULT
    }
    record = {
        "about": "Written by scripts/sim_knife_edge.py. Which replicates of "
        f"{KEY} decide the committed artifact's difference from a rerun, and how far the "
        "gate's comparisons on them are from their thresholds. Not an artifact.",
        "commit": head(),
        "machine": machine(),
        "reps": reps,
        "seed": seed,
        "estimator": KEY,
        "margin_units": {
            "bic": "delta_bic - (BIC - best BIC); a model is supported when >= 0",
            "cap": "CAP_RATIO * n - point; a supported model is bounded when >= 0",
            "lc_lo": "point - lc interval lower end; inside when >= 0",
            "lc_hi": "lc interval upper end - point; inside when >= 0",
        },
        "scenarios": scenarios,
    }
    args.out.write_text(json.dumps(record, indent=1) + "\n")
    for name, sc in scenarios.items():
        cands = sc["single_flips_that_give_the_committed_summary"]
        print(f"{name}: equal={sc['equal']} candidates={[c['rep'] for c in cands]}")
        for c in cands:
            print(f"  rep {c['rep']}: closest margin {c['closest_margin']}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
