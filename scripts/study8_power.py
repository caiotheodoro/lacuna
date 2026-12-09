#!/usr/bin/env python3
"""Study-8 sample-size arithmetic from committed per-run rows.

Writes ``artifacts/study8/power.json``. This is pre-outcome design arithmetic;
it neither runs nor predicts away the future measurement. The simulation is a
sensitivity check over committed paired placebo differences and is labelled as
such.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import study5_lib as lib
import study6s_lib as s6

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "study8" / "power.json"
Z = 1.959964 + 0.841621
SET_ASIDE = 6 / 60
LANES_MULTIPLE = 24
BOOT_SEED = 20261209


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def interval(lo: float, hi: float) -> dict[str, Any]:
    return {"lo": lo, "hi": hi, "bounded": math.isfinite(hi)}


def placebo_delta_from_primary(primary: dict[str, Any], union: float, truth: int) -> float:
    hi = primary["hi"]
    if hi == "inf" or not primary.get("bounded", False):
        width = math.inf
    else:
        width = float(hi) - float(primary["lo"])
    placebo = interval(union, union + width)
    return s6.interval_score(placebo, truth) - s6.interval_score(primary, truth)


def study5_deltas(root: Path = ROOT) -> list[float]:
    data = json.loads((root / "artifacts" / "study5" / "confirm.json").read_text())
    return [
        placebo_delta_from_primary(r["estimates"]["ll_sa_hom"], r["union_count"], r["actions"])
        for r in data["runs"]
        if r["condition"] == "s1"
    ]


def record_deltas(root: Path, study: str, floor: str = "placebo_width") -> list[float]:
    rows = json.loads((root / "artifacts" / study / "records.json").read_text())
    return [
        s6.interval_score(r["estimates"][floor], r["actions"])
        - s6.interval_score(r["estimates"]["ll_sa_hom"], r["actions"])
        for r in rows
        if r["condition"] == "s1"
    ]


def summarize(deltas: Sequence[float]) -> dict[str, Any]:
    arr = np.asarray(deltas, dtype=float)
    return {
        "runs": int(arr.size),
        "mean": round(float(arr.mean()), 6),
        "sd": round(float(arr.std(ddof=1)), 6),
        "positive": int((arr > 0).sum()),
        "zero": int((arr == 0).sum()),
        "negative": int((arr < 0).sum()),
    }


def n_itt(deltas: Sequence[float], set_aside: float) -> dict[str, float | int]:
    arr = np.asarray(deltas, dtype=float)
    mean = float(arr.mean())
    sd = float(arr.std(ddof=1))
    adjusted_mean = (1 - set_aside) * mean
    adjusted_variance = (1 - set_aside) * (sd * sd + mean * mean) - adjusted_mean * adjusted_mean
    adjusted_sd = math.sqrt(adjusted_variance)
    raw = (Z * adjusted_sd / adjusted_mean) ** 2
    return {
        "delta_adjusted": round(adjusted_mean, 6),
        "sd_adjusted": round(adjusted_sd, 6),
        "n_real": round(raw, 3),
        "n": math.ceil(raw),
    }


def binomial_power_at_least(k_min: int, n: int, p: float) -> float:
    # math.comb keeps this exact in integer arithmetic before conversion to float.
    return float(sum(math.comb(n, x) * (p**x) * ((1 - p) ** (n - x)) for x in range(k_min, n + 1)))


def coverage_clause(n: int) -> dict[str, Any]:
    threshold = None
    for covered in range(n + 1):
        lo, _hi = lib.wilson(covered, n)
        if lo >= 0.90:
            threshold = covered
            break
    if threshold is None:
        raise AssertionError("no Wilson threshold found")
    below_lo, _ = lib.wilson(threshold - 1, n)
    rates = {
        "study6s": {"covered": 144, "planned": 150},
        "study5": {"covered": 269, "planned": 300},
        "study7s": {"covered": 51, "planned": 60},
    }
    rows = {}
    for name, row in rates.items():
        p = row["covered"] / row["planned"]
        rows[name] = {
            **row,
            "rate": round(p, 6),
            "expected_covered": round(n * p, 3),
            "power_at_threshold": round(binomial_power_at_least(threshold, n, p), 6),
        }
    return {
        "planned": n,
        "wilson_lower_threshold_covered": threshold,
        "wilson_lower_at_threshold": round(lib.wilson(threshold, n)[0], 6),
        "wilson_lower_one_below": round(below_lo, 6),
        "power_using_committed_itt_rates": rows,
    }


def paired_block_lower(deltas: np.ndarray, draws: int, seed: int, block: int = 10) -> float:
    blocks = [deltas[i : i + block] for i in range(0, len(deltas), block)]
    sums = np.array([b.sum() for b in blocks])
    sizes = np.array([len(b) for b in blocks])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(blocks), size=(draws, len(blocks)))
    stat = sums[pick].sum(axis=1) / sizes[pick].sum(axis=1)
    return float(np.quantile(stat, 0.025))


def simulate_power(
    pooled: Sequence[float],
    n: int,
    set_aside: float,
    reps: int = 500,
    boot_draws: int = 1000,
    seed: int = BOOT_SEED,
) -> dict[str, Any]:
    """Monte Carlo sensitivity check, resampling committed deltas plus ITT zeros.

    This wave-1 artifact uses 500 outer replicates and 1,000 bootstrap draws so
    it stays cloud-feasible. It is explicitly not the frozen final simulation;
    the pre-freeze continuation must rerun the same code at the registered
    precision (2,000 outer replicates and 10,000 bootstrap draws).
    """
    arr = np.asarray(pooled, dtype=float)
    rng = np.random.default_rng(seed)
    hits = 0
    lowers: list[float] = []
    zero_share = []
    for rep in range(reps):
        sample = rng.choice(arr, size=n, replace=True)
        zeros = rng.random(n) < set_aside
        sample = sample.copy()
        sample[zeros] = 0.0
        lower = paired_block_lower(sample, boot_draws, seed + rep + 1)
        lowers.append(lower)
        zero_share.append(float(zeros.mean()))
        hits += lower > 0
    power = hits / reps
    return {
        "status": "wave1_reduced_precision_not_registered",
        "registered_precision_required_before_freeze": {"reps": 2000, "bootstrap_draws": 10000},
        "reps": reps,
        "bootstrap_draws": boot_draws,
        "seed": seed,
        "n": n,
        "set_aside": set_aside,
        "power_placebo_only": round(power, 4),
        "mean_lower": round(float(np.mean(lowers)), 4),
        "zero_share_mean": round(float(np.mean(zero_share)), 5),
    }


def build(root: Path = ROOT) -> dict[str, Any]:
    inputs = {
        "study5": study5_deltas(root),
        "study6s": record_deltas(root, "study6s"),
        "study7s": record_deltas(root, "study7s"),
    }
    need = {name: n_itt(values, SET_ASIDE) for name, values in inputs.items()}
    raw_max = max(int(v["n"]) for v in need.values())
    n_formula = math.ceil(raw_max / LANES_MULTIPLE) * LANES_MULTIPLE
    pooled = [v for values in inputs.values() for v in values]
    simulation = simulate_power(pooled, n_formula, SET_ASIDE)
    other_floors = {}
    for floor in ("rule_add", "rule_ratio", "seq_gap_tail", "union_count"):
        # Committed 7S rows are the nearest complete registered source for these floors.
        values = record_deltas(root, "study7s", floor)
        other_floors[floor] = {
            "analysed_only": summarize(values),
            "n_itt": n_itt(values, SET_ASIDE),
        }
    return {
        "kind": "study8_power",
        "status": "pre-outcome design arithmetic; no study-8 run exists",
        "post_hoc_inputs": True,
        "seed": BOOT_SEED,
        "z_two_sided_5_power_80": round(Z, 6),
        "set_aside_rate": {
            "value": SET_ASIDE,
            "source": "artifacts/study7s/confirm.json conditions.q1 planned/analysed",
        },
        "input_sha256": {
            "study5": sha256_file(root / "artifacts" / "study5" / "confirm.json"),
            "study6s": sha256_file(root / "artifacts" / "study6s" / "records.json"),
            "study7s": sha256_file(root / "artifacts" / "study7s" / "records.json"),
            "study7s_confirm": sha256_file(root / "artifacts" / "study7s" / "confirm.json"),
        },
        "placebo_inputs": {name: summarize(values) for name, values in inputs.items()},
        "placebo_need": need,
        "lanes_multiple": LANES_MULTIPLE,
        "n_r1_formula": n_formula,
        "n_r1_wave1": n_formula,
        "n_r0": 60,
        "other_floors_7s": other_floors,
        "coverage_clause": coverage_clause(n_formula),
        "simulation": simulation,
    }


def write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    value = build()
    if args.check:
        if not OUT.exists():
            print("missing artifacts/study8/power.json", file=sys.stderr)
            return 1
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td) / "power.json"
            write(tmp, value)
            if tmp.read_bytes() != OUT.read_bytes():
                print("artifacts/study8/power.json is stale", file=sys.stderr)
                return 1
        print("study8 power artifact current")
        return 0
    write(OUT, value)
    print(f"wrote {OUT.relative_to(ROOT)}: n_r1={value['n_r1_wave1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
