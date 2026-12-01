#!/usr/bin/env python3
"""Which decisions of `lc_gated@trace+proxy+env` rest on a number no arithmetic defines.

D155 left three values of artifacts/sim_coverage.json untraced: on `l0_auditor_copies_trace`
a rerun bounds one replicate more than the artifact, and the replicate was not identified.
This script asks a different question from scripts/sim_knife_edge.py. Not "how close is a
comparison to its threshold" but "is the number being compared defined at all".

  1. Exact. For three witnesses every log-linear model but independence has its missing
     cell in closed form, a ratio of products of observed cells. Where that ratio is 0/0
     the conditional likelihood is flat in the intercept: the data say nothing about the
     cell under that model, and the fit returns whatever its last iteration left. Such a
     model is called indeterminate here. Each replicate is classified in exact fractions.
  2. Empirical. The gate is run again many times on every replicate with the last digits
     of the fit's `exp`, `log` and `solve` moved by up to a set number of units in the last
     place. A decision that changes is fragile. Nothing about the classification in (1) is
     used in (2), so each checks the other.
  3. What the scenario's summary would be under gates that do not compare an undefined
     number: one that refuses when a well-supported model is indeterminate, one that leaves
     such a model out of the family, each with and without a tolerance at the ends of the
     latent-class interval. None of them is the estimator; `src/` is not changed.

The tables are drawn by `coverage.run_once`, which is where the truth is hidden; nothing
here zeroes a cell. It writes a record, not an artifact, and it replaces nothing.

Usage: uv run python scripts/sim_gate_indeterminate.py [--out FILE] [--jobs N] [--trials N]
       uv run python scripts/sim_gate_indeterminate.py --recheck FILE [--out FILE]
       uv run python scripts/sim_gate_indeterminate.py --kernels FILE [--out FILE]
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import os
import subprocess
import sys
import types
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_knife_edge as ke  # noqa: E402

from lacuna import coverage  # noqa: E402
from lacuna.estimators import Estimate, loglinear  # noqa: E402
from lacuna.estimators.diagnostics import DELTA_BIC, lc_gated  # noqa: E402
from lacuna.estimators.latent_class import latent_class  # noqa: E402
from lacuna.estimators.loglinear import CAP_RATIO, fit_conditional, model_space  # noqa: E402
from lacuna.histories import observed_total  # noqa: E402
from lacuna.sim import SCENARIOS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "artifacts" / "sim_coverage.json"
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_indeterminate.json"
KERNELS_OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_indeterminate_kernels.json"
KEY = ke.KEY
DEFAULT = ke.DEFAULT
# The tolerance of the what-if gates at the ends of the latent-class interval. The ties
# on record are within 1e-9 of an end and the next closest decisions are many orders of
# magnitude further (tests/test_sim_knife_edge.py).
TOLERANCE = 1e-9
JITTER_TRIALS = 40
JITTER_ULPS = 1
JITTER_SEED = 2026
# The arithmetic kernels OpenBLAS can be told to use on x86_64, for --kernels. One the
# library does not know, or the processor cannot run, is recorded as such.
CORETYPES = (
    None,
    "Prescott",
    "Core2",
    "Nehalem",
    "Sandybridge",
    "Haswell",
    "Zen",
    "SkylakeX",
)


# --- exact: the missing cell in closed form -------------------------------------------


def closed_form(table, pairs) -> Fraction | str | None:
    """The fitted missing cell of a three-witness log-linear model with the pairwise
    interactions `pairs`, from the observed cells alone: a Fraction, "inf" (x/0, x > 0),
    "0/0", or None where there is no closed form (independence).

    One interaction (a, b): the third witness c is independent of the pair, so the cell
    is n(c alone) * n(seen, not by c) / n(seen by c and by a or b). Two interactions
    sharing a: b and c are independent given a, so it is n(b alone) * n(c alone) /
    n(b and c, not a). All three: the no-three-way-interaction model, the product of the
    odd cells over the product of the even ones.
    """
    t = [int(c) for c in table]
    if len(t) != 8:
        raise ValueError("closed forms are written for three witnesses")
    pairs = tuple(sorted(tuple(sorted(p)) for p in pairs))
    if len(pairs) == 0:
        return None
    if len(pairs) == 1:
        (a, b) = pairs[0]
        (c,) = set(range(3)) - {a, b}
        only_c = 1 << c
        num = t[only_c] * sum(t[h] for h in range(1, 8) if not h & only_c)
        den = sum(t[h] for h in range(1, 8) if h & only_c and h != only_c)
    elif len(pairs) == 2:
        (shared,) = set(pairs[0]) & set(pairs[1])
        b, c = sorted(set(range(3)) - {shared})
        num = t[1 << b] * t[1 << c]
        den = t[(1 << b) | (1 << c)]
    else:
        num = t[1] * t[2] * t[4] * t[7]
        den = t[3] * t[5] * t[6]
    if den == 0:
        return "0/0" if num == 0 else "inf"
    return Fraction(num, den)


def _closed_text(c) -> str | None:
    return c if c is None or isinstance(c, str) else f"{c.numerator}/{c.denominator}"


def models(table: np.ndarray) -> list[dict]:
    """Every model of the gate's family on this table, as this process's arithmetic fits
    it, beside its closed form."""
    fits = [fit_conditional(table, m) for m in model_space(3)]
    conv = [f for f in fits if f.converged]
    best = min((f.bic for f in conv), default=math.inf)
    out = []
    for f in fits:
        closed = closed_form(table, f.pairs)
        out.append(
            {
                "pairs": [list(p) for p in f.pairs],
                "converged": f.converged,
                "bic_gap": f.bic - best if f.converged else None,
                "point": f.n + f.z0 if f.converged else None,
                "closed_form_missing_cell": _closed_text(closed),
                "indeterminate": closed == "0/0",
            }
        )
    return out


def _supported(ms: list[dict]) -> list[dict]:
    return [m for m in ms if m["converged"] and m["bic_gap"] <= DELTA_BIC]


def _point_ok(point: float, n: int) -> bool:
    return math.isfinite(point) and point <= CAP_RATIO * n


def gate(ms: list[dict], n: int, lo: float, hi: float, tol: float = 0.0) -> tuple[bool, str]:
    """`diagnostics.lc_gated`'s two rules on fitted models and a latent-class interval:
    (reports, why not). With tol = 0 it is the estimator's decision."""
    sup = _supported(ms)
    if not sup or any(not _point_ok(m["point"], n) for m in sup):
        return False, "unbounded"
    if not all(lo - tol <= m["point"] <= hi + tol for m in sup):
        return False, "outside"
    return True, ""


def classify(ms: list[dict], n: int, lo: float, hi: float) -> dict:
    sup = _supported(ms)
    ind = [m for m in sup if m["indeterminate"]]
    rest = [m for m in sup if not m["indeterminate"]]
    rest_inside = all(_point_ok(m["point"], n) and lo <= m["point"] <= hi for m in rest)
    conv = [m for m in ms if m["converged"]]
    best = min(conv, key=lambda m: m["bic_gap"]) if conv else None
    return {
        "supported_indeterminate": len(ind),
        # Every well-supported model whose point is defined is inside the interval, so
        # the decision is whatever the fit left in the undefined one.
        "decided_by_an_indeterminate_model": bool(ind) and rest_inside,
        "best_bic_is_indeterminate": bool(best and best["indeterminate"]),
    }


# --- the tables, as the sweep draws them ----------------------------------------------


def one_replicate(task: tuple[str, int, dict, bool]) -> dict:
    """One replicate's trace+proxy+env table as `run_once` hands it to the estimators,
    and, if asked, this machine's `lc_gated` on it with the latent-class interval."""
    name, rep, state, with_lc = task
    seen: list[np.ndarray] = []
    got: list[Estimate] = []

    def capture(table: np.ndarray) -> Estimate:
        n = observed_total(table)
        if len(table) != 8:  # the four-witness set is not this script's subject
            return Estimate("lc_gated", n, math.inf, float(n), math.inf, {})
        seen.append(np.array(table))
        if with_lc:
            got.append(lc_gated(table))
            return got[0]
        return Estimate("lc_gated", n, math.inf, float(n), math.inf, {})

    per_set, gammas = coverage.PER_SET, coverage.ANCHOR_GAMMAS
    coverage.PER_SET, coverage.ANCHOR_GAMMAS = {"lc_gated": capture}, ()
    try:
        rng = np.random.default_rng()
        rng.bit_generator.state = state
        n_true, _ = coverage.run_once(SCENARIOS[name], rng)
    finally:
        coverage.PER_SET, coverage.ANCHOR_GAMMAS = per_set, gammas
    (table,) = seen
    row = {"rep": rep, "n_true": n_true, "table": [int(c) for c in table]}
    row["n_observed"] = observed_total(table)
    row["models"] = models(table)
    if with_lc:
        est = got[0]
        lc = est if est.bounded else latent_class(table)
        row["estimate"] = est
        row["lc"] = [float(lc.point), float(lc.lo), float(lc.hi)]
        row.update(classify(row["models"], row["n_observed"], row["lc"][1], row["lc"][2]))
    else:
        row.update(classify(row["models"], row["n_observed"], -math.inf, math.inf))
    return row


def replicates(name: str, reps: int, seed: int, jobs: int, with_lc: bool) -> list[dict]:
    index = list(SCENARIOS).index(name)
    states = coverage.stream_states(SCENARIOS[name], index, reps, seed)
    tasks = [(name, rep, state, with_lc) for rep, state in enumerate(states)]
    if jobs == 1:
        return [one_replicate(t) for t in tasks]
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(one_replicate, tasks, chunksize=5))


# --- empirical: the fit with its last digits moved --------------------------------------


class _Jitter:
    """Moves each finite value by a whole number of units in the last place, drawn
    uniformly from -ulps..ulps."""

    def __init__(self, rng: np.random.Generator, ulps: int):
        self.rng, self.ulps = rng, ulps

    def __call__(self, v):
        a = np.asarray(v, dtype=float)
        k = self.rng.integers(-self.ulps, self.ulps + 1, size=a.shape)
        with np.errstate(invalid="ignore"):
            out = np.where(np.isfinite(a), a + k * np.spacing(a), a)
        return out if a.shape else float(out)


class _NoisyNumpy:
    """numpy as `estimators/loglinear.py` sees it, with `exp`, `log` and `linalg.solve`
    (its inputs and its result) jittered. Everything else is numpy's."""

    def __init__(self, jitter: _Jitter):
        self._j = jitter
        self.linalg = types.SimpleNamespace(
            solve=lambda a, r: jitter(np.linalg.solve(jitter(a), jitter(r))),
            lstsq=np.linalg.lstsq,
            LinAlgError=np.linalg.LinAlgError,
        )

    def exp(self, v):
        return self._j(np.exp(v))

    def log(self, v):
        return self._j(np.log(v))

    def __getattr__(self, name):
        return getattr(np, name)


class _NoisyMath:
    def __init__(self, jitter: _Jitter):
        self._j = jitter

    def exp(self, v):
        return self._j(math.exp(v))

    def __getattr__(self, name):
        return getattr(math, name)


def jitter_replicate(task: tuple[int, dict, int, int, int]) -> dict | None:
    """The gate on one replicate's table, `trials` times, each with the fit's last digits
    moved; the latent-class interval is the row's and is not perturbed. None if no trial
    decides differently from the row; else the trials that did and the range each model's
    point took."""
    index, row, trials, ulps, seed = task
    table, n = np.array(row["table"]), row["n_observed"]
    _, lo, hi = row["lc"]
    here = row["estimate"].bounded
    rng = np.random.default_rng([seed, index, row["rep"]])
    jitter = _Jitter(rng, ulps)
    real = loglinear.np, loglinear.math
    loglinear.np, loglinear.math = _NoisyNumpy(jitter), _NoisyMath(jitter)
    flips, why = 0, {}
    span: dict[int, list[float]] = {}
    try:
        with np.errstate(all="ignore"):
            for _ in range(trials):
                ms = models(table)
                for i, m in enumerate(ms):
                    if m["converged"] and math.isfinite(m["point"]):
                        s = span.setdefault(i, [m["point"], m["point"]])
                        s[0], s[1] = min(s[0], m["point"]), max(s[1], m["point"])
                reports, reason = gate(ms, n, lo, hi)
                if reports != here:
                    flips += 1
                    why[reason or "reports"] = why.get(reason or "reports", 0) + 1
    finally:
        loglinear.np, loglinear.math = real
    if not flips:
        return None
    return {"rep": row["rep"], "flips": flips, "why": why, "point_range": span}


# --- the record -------------------------------------------------------------------------


def _show_models(ms: list[dict], span: dict | None = None) -> list[dict]:
    out = []
    for i, m in enumerate(ms):
        shown = dict(m)
        if span is not None:
            shown["point_range_under_jitter"] = span.get(i)
        out.append(shown)
    return out


def show(row: dict, span: dict | None = None) -> dict:
    e = row["estimate"]
    return {
        "rep": row["rep"],
        "n_true": row["n_true"],
        "table": row["table"],
        "bounded_here": e.bounded,
        "lc_point_lo_hi": row["lc"],
        "decided_by_an_indeterminate_model": row["decided_by_an_indeterminate_model"],
        "models": _show_models(row["models"], span),
    }


def _refusal(row: dict) -> Estimate:
    n = row["n_observed"]
    return Estimate("lc_gated", n, math.inf, float(n), math.inf, {})


def _interval(row: dict) -> Estimate:
    point, lo, hi = row["lc"]
    return Estimate("lc_gated", row["n_observed"], point, lo, hi, {})


def what_if(rows: list[dict], rule: str, tol: float) -> dict:
    """The scenario's summary under a gate that does not compare an undefined number.
    `refuse`: a well-supported indeterminate model is a refusal, as an unbounded one is.
    `drop`: an indeterminate model is left out of the family before the best BIC is taken.
    `as_is`: the estimator's rules on this machine's fits. The latent-class interval is
    the one this machine computed in every case."""
    pairs = []
    for row in rows:
        n, (_, lo, hi) = row["n_observed"], row["lc"]
        ms = row["models"]
        if rule == "refuse" and row["supported_indeterminate"]:
            reports = False
        else:
            if rule == "drop":
                kept = [dict(m) for m in ms if m["converged"] and not m["indeterminate"]]
                best = min((m["bic_gap"] for m in kept), default=0.0)
                for m in kept:
                    m["bic_gap"] -= best
                ms = kept
            reports = gate(ms, n, lo, hi, tol)[0]
        pairs.append((row["n_true"], _interval(row) if reports else _refusal(row)))
    return coverage.summarise(pairs)


def scenario_record(
    name: str, rows: list[dict], committed: dict, jobs: int, trials: int, ulps: int
) -> dict:
    index = list(SCENARIOS).index(name)
    pairs = [(r["n_true"], r["estimate"]) for r in rows]
    here = coverage.summarise(pairs)
    target = committed["scenarios"][name]["estimators"][KEY]
    for r in rows:  # the gate as written here is the estimator's, on every replicate
        assert (
            gate(r["models"], r["n_observed"], r["lc"][1], r["lc"][2])[0] == r["estimate"].bounded
        )

    def flip_gives_committed(i: int) -> bool:
        other = _refusal(rows[i]) if rows[i]["estimate"].bounded else _interval(rows[i])
        return (
            coverage.summarise(pairs[:i] + [(rows[i]["n_true"], other)] + pairs[i + 1 :]) == target
        )

    tasks = [(index, r, trials, ulps, JITTER_SEED) for r in rows]
    if jobs == 1:
        jittered = [jitter_replicate(t) for t in tasks]
    else:
        with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
            jittered = list(pool.map(jitter_replicate, tasks, chunksize=5))
    fragile = []
    for i, j in enumerate(jittered):
        if j is None:
            continue
        row = rows[i]
        margin = ke.closest(ke.gate_margins(np.array(row["table"]), row["estimate"]))
        tie = margin is not None and margin["what"] in ("lc_lo", "lc_hi")
        tie = tie and abs(margin["value"]) < TOLERANCE
        if row["decided_by_an_indeterminate_model"]:
            kind = "indeterminate"
        elif tie:
            kind = "tie"
        else:
            kind = "other"
        fragile.append(
            {
                **show(row, j["point_range"]),
                "trials_deciding_the_other_way": j["flips"],
                "why": j["why"],
                "class": kind,
                "closest_margin": margin,
                "flip_gives_the_committed_summary": flip_gives_committed(i),
            }
        )
    decided = [i for i, r in enumerate(rows) if r["decided_by_an_indeterminate_model"]]
    suspects = [i for i in decided if not here == target and flip_gives_committed(i)]
    return {
        "summary_here": here,
        "summary_committed": target,
        "equal": here == target,
        "exact": {
            "replicates": len(rows),
            "with_a_supported_indeterminate_model": sum(
                1 for r in rows if r["supported_indeterminate"]
            ),
            "decided_by_an_indeterminate_model": {
                "bounded_here": [rows[i]["rep"] for i in decided if rows[i]["estimate"].bounded],
                "refused_here": [
                    rows[i]["rep"] for i in decided if not rows[i]["estimate"].bounded
                ],
            },
            "best_bic_is_indeterminate": sum(1 for r in rows if r["best_bic_is_indeterminate"]),
        },
        "suspects": [show(rows[i]) for i in suspects],
        "jitter_fragile": fragile,
        "what_if": {
            f"{rule}{'_tolerant' if tol else ''}": (
                lambda s: {"summary": s, "equals_committed": s == target, "equals_here": s == here}
            )(what_if(rows, rule, tol))
            for rule in ("as_is", "refuse", "drop")
            for tol in (0.0, TOLERANCE)
        },
    }


def exposure(name: str, reps: int, seed: int, jobs: int) -> dict:
    rows = replicates(name, reps, seed, jobs, with_lc=False)
    zero = sum(1 for r in rows if 0 in r["table"][1:])
    return {
        "replicates": len(rows),
        "with_a_zero_cell": zero,
        "with_a_supported_indeterminate_model": sum(
            1 for r in rows if r["supported_indeterminate"]
        ),
        "best_bic_is_indeterminate": sum(1 for r in rows if r["best_bic_is_indeterminate"]),
    }


def recheck(record: dict) -> dict:
    """`lc_gated` again, whole, in this process, on the tables a record lists: the
    suspects and the fragile replicates. And the scenario's summary if those tables alone
    are decided as this process decides them and every other replicate as in the record
    (the other replicates are not run here)."""
    out = {}
    for name, sc in record["scenarios"].items():
        listed = {r["rep"]: r for r in sc["suspects"] + sc["jitter_fragile"]}
        tables = {}
        changed = []
        for rep, item in sorted(listed.items()):
            table = np.array(item["table"])
            est = lc_gated(table)
            ms = models(table)
            tables[str(rep)] = {
                "bounded_in_record": item["bounded_here"],
                "bounded_now": est.bounded,
                "lc_interval_now": [est.lo, est.hi] if est.bounded else None,
                "points_now": [m["point"] for m in ms],
                "indeterminate": [m["indeterminate"] for m in ms],
            }
            if est.bounded != item["bounded_here"]:
                changed.append(rep)
        suspects = {r["rep"] for r in sc["suspects"]}
        out[name] = {
            "tables": tables,
            "decisions_changed": len(changed),
            # A suspect is a replicate whose flip alone gives the committed summary.
            "gives_the_committed_summary_if_the_rest_is_as_in_the_record": sc["equal"]
            if not changed
            else len(changed) == 1 and changed[0] in suspects,
        }
    return out


def kernels(path: Path) -> dict:
    """--recheck in a fresh process per OpenBLAS kernel, same interpreter and numpy."""
    runs = []
    for core in CORETYPES:
        env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_CORETYPE"}
        if core:
            env["OPENBLAS_CORETYPE"] = core
        got = subprocess.run(
            [sys.executable, __file__, "--recheck", str(path)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if got.returncode != 0:
            runs.append({"OPENBLAS_CORETYPE": core, "ran": False})
            continue
        again = json.loads(got.stdout)
        runs.append({"OPENBLAS_CORETYPE": core, "ran": True, "tables": again["tables"]})
    return {
        "about": "Written by scripts/sim_gate_indeterminate.py --kernels. --recheck of the "
        "record named by record_sha256, once per OpenBLAS kernel, each in its own process "
        "on the machine described. Not an artifact.",
        "commit": ke.head(),
        "machine": {k: v for k, v in ke.machine().items() if k != "OPENBLAS_CORETYPE"},
        "record_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "runs": runs,
    }


def _clean(v):
    """JSON has no infinity: a non-finite number is written as its name."""
    if isinstance(v, float) and not math.isfinite(v):
        return "nan" if math.isnan(v) else ("inf" if v > 0 else "-inf")
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def _dump(v) -> str:
    return json.dumps(_clean(v), indent=1, allow_nan=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--jobs", type=int, default=1, help="worker processes")
    ap.add_argument("--trials", type=int, default=JITTER_TRIALS)
    ap.add_argument("--ulps", type=int, default=JITTER_ULPS)
    ap.add_argument("--recheck", type=Path, help="a record of this script; its tables again")
    ap.add_argument("--kernels", type=Path, help="a record; --recheck under each kernel")
    args = ap.parse_args(argv)
    if args.recheck:
        again = {
            "about": "Written by scripts/sim_gate_indeterminate.py --recheck. lc_gated run "
            "again, in the process described under machine, on the tables another record "
            "of the script lists. Not an artifact.",
            "commit": ke.head(),
            "machine": ke.machine(),
            "record_sha256": hashlib.sha256(args.recheck.read_bytes()).hexdigest(),
            "tables": recheck(json.loads(args.recheck.read_text())),
        }
        text = _dump(again)
        if args.out:
            args.out.write_text(text)
        else:
            print(text, end="")
        return 0
    if args.kernels:
        out = args.out or KERNELS_OUT
        out.write_text(_dump(kernels(args.kernels)))
        print(f"wrote {out}")
        return 0
    out = args.out or OUT
    committed = json.loads(SIM.read_text())
    reps, seed = committed["reps"], committed["seed"]
    scenarios = {}
    for name in DEFAULT:
        rows = replicates(name, reps, seed, args.jobs, with_lc=True)
        scenarios[name] = scenario_record(name, rows, committed, args.jobs, args.trials, args.ulps)
    record = {
        "about": "Written by scripts/sim_gate_indeterminate.py. Which decisions of "
        f"{KEY} rest on a fitted missing cell that is 0/0 in exact arithmetic, which "
        "decisions change when the fit's last digits are moved, and the summary under "
        "gates that do not compare an undefined number. Not an artifact.",
        "commit": ke.head(),
        "machine": ke.machine(),
        "reps": reps,
        "seed": seed,
        "estimator": KEY,
        "jitter": {
            "trials": args.trials,
            "ulps": args.ulps,
            "seed": JITTER_SEED,
            "perturbed": "exp, log and linalg.solve (inputs and result) inside "
            "estimators/loglinear.py, and math.exp of the intercept; the latent-class "
            "interval is this machine's and is not perturbed",
        },
        "tolerance_of_the_tolerant_what_ifs": TOLERANCE,
        "scenarios": scenarios,
        "exposure_all_scenarios": {
            name: exposure(name, reps, seed, args.jobs) for name in SCENARIOS
        },
    }
    out.write_text(_dump(record))
    for name, sc in scenarios.items():
        print(
            f"{name}: equal={sc['equal']} suspects={[s['rep'] for s in sc['suspects']]} "
            f"fragile={[(f['rep'], f['class']) for f in sc['jitter_fragile']]}"
        )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
