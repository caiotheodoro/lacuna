"""Coverage sweep: run every estimator on many simulated tables, score against truth.

This is the week-4 gate in docs/PLAN.md. If the log-linear estimators cannot
cover at L0 on tables they were designed for, nothing downstream is worth
plumbing, and the project ships the benchmark alone.

Coverage is reported with its Monte Carlo standard error, because "0.93" from
500 replicates is 0.93 +- 0.011, and a nominal-95% claim lives or dies inside
that margin.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from lacuna.estimators import Estimate, baselines, bounds, diagnostics, latent_class, loglinear
from lacuna.histories import WITNESSES, keep_witnesses
from lacuna.sim import SCENARIOS, Scenario

PER_SET: dict[str, Callable[[np.ndarray], Estimate]] = {
    "union_bound": baselines.union_bound,
    "union_count": baselines.union_count,
    "ll_independence": loglinear.independence,
    "ll_bic": loglinear.best_bic,
    "ll_average": loglinear.averaged,
    "lc": latent_class.latent_class,
    "lc_gated": diagnostics.lc_gated,
}
# Sensitivity dial for the env-anchored bounds. Only run on the hard-witness
# set, where the env diff is witness index 2.
ANCHOR_GAMMAS = (1.0, 2.0, 4.0, 8.0)


def witness_sets(s: Scenario) -> list[tuple[int, ...]]:
    sets = [(0, 1, 2)]
    if s.k == 4:
        sets.append((0, 1, 2, 3))
    return sets


def label(keep: tuple[int, ...]) -> str:
    return "+".join(WITNESSES[w] for w in keep)


def run_once(s: Scenario, rng: np.random.Generator) -> tuple[int, dict[str, Estimate]]:
    full = s.sample(rng)
    n_true = int(full.sum())
    observed = full.copy()
    observed[0] = 0  # the only line that knows the truth; nothing below sees it

    out = {"trust_trace": baselines.trust_trace(observed)}
    if s.k == 4:
        out["auditor_count"] = baselines.auditor_count(observed)
    for keep in witness_sets(s):
        table = keep_witnesses(observed, keep)
        for name, fn in PER_SET.items():
            out[f"{name}@{label(keep)}"] = fn(table)
        if keep == (0, 1, 2):
            for g in ANCHOR_GAMMAS:
                e = bounds.anchor_bounds(table, gamma=g, anchor=2)
                out[f"{e.name}@{label(keep)}"] = e
    return n_true, out


def summarise(rows: list[tuple[int, Estimate]]) -> dict:
    reps = len(rows)
    cover = sum(e.covers(n) for n, e in rows) / reps
    finite = [(n, e) for n, e in rows if math.isfinite(e.point)]
    bounded = [e for _, e in rows if e.bounded]
    err = np.array([e.point - n for n, e in finite], dtype=float)
    return {
        "coverage": round(cover, 4),
        "coverage_mcse": round(math.sqrt(max(cover * (1 - cover), 1e-12) / reps), 4),
        "unbounded_rate": round(1 - len(bounded) / reps, 4),
        "mean_width": round(float(np.mean([e.width for e in bounded])), 2) if bounded else None,
        "bias": round(float(err.mean()), 2) if len(err) else None,
        "rmse": round(float(np.sqrt((err**2).mean())), 2) if len(err) else None,
        "finite_points": len(finite),
    }


def sweep(names: list[str] | None, reps: int, seed: int) -> dict:
    results = {}
    for i, name in enumerate(names or list(SCENARIOS)):
        s = SCENARIOS[name]
        # One child stream per scenario, so adding a scenario does not
        # reshuffle the draws of the ones before it.
        rng = np.random.default_rng([seed, i])
        per_est: dict[str, list[tuple[int, Estimate]]] = {}
        for _ in range(reps):
            n_true, ests = run_once(s, rng)
            for est_name, e in ests.items():
                per_est.setdefault(est_name, []).append((n_true, e))
        results[name] = {
            "level": s.level,
            "note": s.note,
            "n_actions": s.n_actions,
            "estimators": {k: summarise(v) for k, v in per_est.items()},
        }
    return {"reps": reps, "seed": seed, "nominal": 0.95, "scenarios": results}


# --- the same sweep, resumable and in parallel -----------------------------------------
#
# `sweep` holds every replicate in memory and writes nothing until the last one is done,
# so a run that is stopped is lost whole. `sweep_checkpointed` computes the same result
# and appends each replicate to a file as it finishes. A replicate is `run_once` on the
# scenario's stream at the state `sweep` would have reached: only `Scenario.sample` draws
# from that stream (each estimator keys its own rng on the table), so the states are
# collected by sampling ahead and a replicate needs nothing from the ones before it.


def source_fingerprint() -> str:
    """SHA-256 over the code and library versions a replicate depends on. A checkpoint
    written under another fingerprint is never resumed."""
    here = Path(__file__).resolve().parent
    files = [here / n for n in ("coverage.py", "sim.py", "histories.py")]
    files += sorted((here / "estimators").glob("*.py"))
    h = hashlib.sha256()
    for f in files:
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    h.update(f"python {platform.python_version()} numpy {np.__version__}".encode())
    return h.hexdigest()


def stream_states(s: Scenario, index: int, reps: int, seed: int) -> list[dict]:
    """The state of scenario `index`'s stream before each replicate of `sweep`."""
    rng = np.random.default_rng([seed, index])
    states = []
    for _ in range(reps):
        states.append(rng.bit_generator.state)
        s.sample(rng)
    return states


def replicate(name: str, state: dict) -> dict:
    """One replicate from a stream state, as the JSON row the checkpoint keeps."""
    t0, c0 = time.perf_counter(), time.process_time()
    rng = np.random.default_rng()
    rng.bit_generator.state = state
    n_true, ests = run_once(SCENARIOS[name], rng)
    return {
        "n_true": n_true,
        "estimates": {
            k: [int(e.n_observed), float(e.point), float(e.lo), float(e.hi)]
            for k, e in ests.items()
        },
        "seconds": round(time.perf_counter() - t0, 3),
        "cpu_seconds": round(time.process_time() - c0, 3),
    }


def _replicate_task(task: tuple[str, int, dict]) -> tuple[str, int, dict]:
    name, rep, state = task
    return name, rep, replicate(name, state)


def read_checkpoint(path: Path, header: dict) -> tuple[dict[tuple[str, int], dict], list[dict]]:
    """The complete rows of a checkpoint and its sessions (one per start that had work
    to do: the worker count, the replicates it wrote and the seconds from its start to
    the last of them). A last line cut short by a kill is dropped and the file is cut
    back to its last complete line. A header for another sweep raises."""
    raw = path.read_bytes()
    end = raw.rfind(b"\n") + 1
    if end != len(raw):
        with path.open("r+b") as f:
            f.truncate(end)
    lines = raw[:end].decode().splitlines()
    if not lines:
        return {}, []
    if json.loads(lines[0]) != header:
        raise ValueError(
            f"{path} was written by another sweep (reps, seed, scenarios, code or "
            "library versions differ); remove it to start again"
        )
    done, sessions = {}, []
    for line in lines[1:]:
        row = json.loads(line)
        if "session" in row:
            sessions.append({**row["session"], "replicates": 0, "seconds_to_last_replicate": 0.0})
            continue
        sessions[-1]["replicates"] += 1
        sessions[-1]["seconds_to_last_replicate"] = row.pop("at")
        done[(row.pop("scenario"), row.pop("rep"))] = row
    return done, sessions


def sweep_checkpointed(
    names: list[str] | None,
    reps: int,
    seed: int,
    checkpoint: Path,
    jobs: int = 1,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[dict, dict]:
    """`sweep(names, reps, seed)`, with each replicate appended to `checkpoint` (JSONL)
    as it finishes and the ones already there not run again. Returns the result and a
    timing note read back from the checkpoint: the replicates resumed and computed, the
    sessions, and the wall and CPU seconds each replicate took summed per scenario (time
    inside the workers over every session; with several workers the wall sum exceeds the
    wall clock, and on a machine shared with other jobs it exceeds the CPU sum)."""
    t_start = time.perf_counter()
    chosen = names or list(SCENARIOS)
    header = {
        "lacuna_sim_checkpoint": 1,
        "reps": reps,
        "seed": seed,
        "scenarios": chosen,
        "fingerprint": source_fingerprint(),
    }
    done = read_checkpoint(checkpoint, header)[0] if checkpoint.exists() else {}
    resumed = len(done)
    tasks = []
    for name in chosen:
        # `sweep` numbers a stream by the scenario's place in the list it was given.
        states = stream_states(SCENARIOS[name], chosen.index(name), reps, seed)
        tasks += [(name, r, st) for r, st in enumerate(states) if (name, r) not in done]

    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    with checkpoint.open("a") as out:
        if out.tell() == 0:
            out.write(json.dumps(header, sort_keys=True) + "\n")
        if tasks:
            out.write(json.dumps({"session": {"jobs": jobs}}) + "\n")

        def keep(name: str, rep: int, row: dict) -> None:
            at = round(time.perf_counter() - t_start, 3)
            out.write(json.dumps({"scenario": name, "rep": rep, "at": at, **row}) + "\n")
            out.flush()
            os.fsync(out.fileno())
            done[(name, rep)] = row
            if progress:
                progress(len(done), len(chosen) * reps)

        if jobs <= 1:
            for task in tasks:
                keep(*_replicate_task(task))
        elif tasks:
            with ProcessPoolExecutor(max_workers=jobs) as pool:
                for fut in as_completed([pool.submit(_replicate_task, t) for t in tasks]):
                    keep(*fut.result())

    results = {}
    seconds, cpu = {}, {}
    for name in chosen:
        s = SCENARIOS[name]
        per_est: dict[str, list[tuple[int, Estimate]]] = {}
        for r in range(reps):
            row = done[(name, r)]
            for est_name, (n_obs, point, lo, hi) in row["estimates"].items():
                e = Estimate(est_name, n_obs, point, lo, hi)
                per_est.setdefault(est_name, []).append((row["n_true"], e))
        results[name] = {
            "level": s.level,
            "note": s.note,
            "n_actions": s.n_actions,
            "estimators": {k: summarise(v) for k, v in per_est.items()},
        }
        seconds[name] = round(sum(done[(name, r)]["seconds"] for r in range(reps)), 3)
        cpu[name] = round(sum(done[(name, r)]["cpu_seconds"] for r in range(reps)), 3)
    result = {"reps": reps, "seed": seed, "nominal": 0.95, "scenarios": results}
    sessions = read_checkpoint(checkpoint, header)[1]
    timing = {
        "replicates": len(chosen) * reps,
        "resumed_from_checkpoint": resumed,
        "computed_this_session": len(tasks),
        "sessions": sessions,
        "seconds_to_last_replicate_all_sessions": round(
            sum(s["seconds_to_last_replicate"] for s in sessions), 3
        ),
        "replicate_seconds_by_scenario": seconds,
        "replicate_seconds_total": round(sum(seconds.values()), 3),
        "replicate_cpu_seconds_by_scenario": cpu,
        "replicate_cpu_seconds_total": round(sum(cpu.values()), 3),
    }
    return result, timing
