#!/usr/bin/env python3
"""Study-8 sample-size arithmetic from committed per-run rows.

Writes ``artifacts/study8/power.json``. This is pre-outcome design arithmetic;
it neither runs nor predicts away the future measurement. The simulation is a
sensitivity check over committed paired differences and is labelled as such.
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
import study7s_lib as s7
import study8_lib as s8

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "study8" / "power.json"
Z = 1.959964 + 0.841621
SET_ASIDE = 6 / 60
LANES_MULTIPLE = 24
BOOT_SEED = 20261209
REGISTERED_REPS = 2_000
REGISTERED_BOOT_DRAWS = 10_000
POWER_TARGET = 0.80
# A finite stop only for non-converging design inputs. The committed inputs do
# not approach it; if it ever fires the script fails rather than writing an N.
MAX_SEARCH_STEPS = 200


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def interval(lo: float, hi: float) -> dict[str, Any]:
    return {"lo": lo, "hi": hi, "bounded": math.isfinite(hi)}


def power_floor_estimates(record: dict[str, Any]) -> dict[str, Any]:
    """The five issue-16 floors for one committed row, by their fixed formulas."""
    est = dict(record["estimates"])
    truth = record["actions"]
    union = record["union_count"]
    primary = est[s8.PRIMARY]
    if primary["bounded"] and primary["hi"] != "inf":
        width = float(primary["hi"]) - float(primary["lo"])
        est["placebo_width"] = s6.interval_row(union + width / 2, union, union + width, truth)
    else:
        est["placebo_width"] = s6.interval_row(math.inf, union, math.inf, truth)
    est["rule_ratio"] = s6.interval_row(
        union * (1 + s7.RULE_RATIO) / 2, union, s7.RULE_RATIO * union, truth
    )
    est["rule_add"] = s6.interval_row(union + s7.RULE_ADD / 2, union, union + s7.RULE_ADD, truth)
    return est


def floor_delta(record: dict[str, Any], floor: str) -> float:
    """One committed row's paired floor difference under the issue-16 ordering."""
    if floor not in s8.FLOORS:
        raise KeyError(floor)
    est = power_floor_estimates(record)
    primary_score = s6.interval_score(est[s8.PRIMARY], record["actions"])
    floor_score = s6.interval_score(est[floor], record["actions"])
    return s8.paired_delta(primary_score, floor_score)


def placebo_delta_from_primary(primary: dict[str, Any], union: float, truth: int) -> float:
    """The placebo input used in the issue, kept as a narrow public helper."""
    hi = primary["hi"]
    if hi == "inf" or not primary.get("bounded", False):
        placebo = interval(union, math.inf)
    else:
        width = float(hi) - float(primary["lo"])
        placebo = interval(union, union + width)
    return s8.paired_delta(s6.interval_score(primary, truth), s6.interval_score(placebo, truth))


def _study5_s1_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    data = json.loads((root / "artifacts" / "study5" / "confirm.json").read_text())
    return [r for r in data["runs"] if r["condition"] == "s1"]


def _record_s1_rows(root: Path, study: str) -> list[dict[str, Any]]:
    rows = json.loads((root / "artifacts" / study / "records.json").read_text())
    return [r for r in rows if r["condition"] == "s1"]


def study5_deltas(root: Path = ROOT) -> list[float]:
    return [floor_delta(r, "placebo_width") for r in _study5_s1_rows(root)]


def record_deltas(root: Path, study: str, floor: str = "placebo_width") -> list[float]:
    return [floor_delta(r, floor) for r in _record_s1_rows(root, study)]


def floor_delta_matrix(root: Path = ROOT) -> np.ndarray:
    """Aligned per-row differences for every floor, preserving within-row pairing."""
    rows = [*_study5_s1_rows(root), *_record_s1_rows(root, "study6s"),
            *_record_s1_rows(root, "study7s")]  # fmt: skip
    return np.asarray([[floor_delta(r, floor) for floor in s8.FLOORS] for r in rows], float)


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
    """One sample's block-bootstrap lower end, retained for focused tests."""
    blocks = [deltas[i : i + block] for i in range(0, len(deltas), block)]
    sums = np.array([b.sum() for b in blocks])
    sizes = np.array([len(b) for b in blocks])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(blocks), size=(draws, len(blocks)))
    stat = sums[pick].sum(axis=1) / sizes[pick].sum(axis=1)
    return float(np.quantile(stat, 0.025))


def _bootstrap_counts(nblocks: int, draws: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Selection counts for the exact draw matrix the registered bootstrap uses."""
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, nblocks, size=(draws, nblocks))
    counts = np.zeros((draws, nblocks), dtype=float)
    row_index = np.arange(draws)[:, None]
    np.add.at(counts, (row_index, pick), 1.0)
    return counts, pick


def evaluate_power_at_n(
    delta_rows: np.ndarray,
    n: int,
    set_aside: float,
    reps: int,
    boot_draws: int,
    seed: int,
    block: int = s6.BLOCK,
    rep_chunk: int = 250,
) -> dict[str, Any]:
    """Monte Carlo power of the registered all-five-floors bootstrap rule at one N.

    Outer rows are resampled with their floor differences kept aligned. A run set
    aside zeroes every floor difference for that run, as the registered intention-
    to-treat rule does. Inside each outer replicate the bootstrap selection matrix
    is the fixed-seed matrix the analysis itself uses; the same matrix applies to
    every floor because ``study8_lib.paired`` uses the same registered seed.
    """
    arr = np.asarray(delta_rows, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != len(s8.FLOORS):
        raise ValueError("delta_rows must be rows by the five study-8 floors")
    if not np.all(np.isfinite(arr)):
        raise ValueError("power inputs must be finite committed differences")
    nblocks = math.ceil(n / block)
    padded_len = nblocks * block
    rng = np.random.default_rng(seed)
    row_pick = rng.integers(0, len(arr), size=(reps, n))
    zero_mask = rng.random((reps, n)) < set_aside
    sampled = arr[row_pick]
    sampled[zero_mask] = 0.0
    padded = np.zeros((reps, padded_len, arr.shape[1]), dtype=float)
    padded[:, :n, :] = sampled
    block_sums = padded.reshape(reps, nblocks, block, arr.shape[1]).sum(axis=2)

    counts, _pick = _bootstrap_counts(nblocks, boot_draws, BOOT_SEED)
    sizes = np.array(
        [len(range(i * block, min((i + 1) * block, n))) for i in range(nblocks)], dtype=float
    )
    denominators = counts @ sizes
    hits = np.zeros((reps, arr.shape[1]), dtype=bool)
    lower_sum = np.zeros((reps, arr.shape[1]), dtype=float)
    for start in range(0, reps, rep_chunk):
        stop = min(start + rep_chunk, reps)
        for j in range(arr.shape[1]):
            stats = (counts @ block_sums[start:stop, :, j].T) / denominators[:, None]
            lower = np.quantile(stats, 0.025, axis=0)
            lower_sum[start:stop, j] = lower
            hits[start:stop, j] = lower > 0

    floor_power = hits.mean(axis=0)
    mean_lower = lower_sum.mean(axis=0)
    floors = {
        floor: {
            "power": round(float(floor_power[j]), 4),
            "mean_lower": round(float(mean_lower[j]), 4),
        }
        for j, floor in enumerate(s8.FLOORS)
    }
    joint_hits = hits.all(axis=1)
    return {
        "n": n,
        "power_all_floors": round(float(joint_hits.mean()), 4),
        "power_by_floor": floors,
        "power_placebo_only": floors["placebo_width"]["power"],
        "zero_share_mean": round(float(zero_mask.mean()), 5),
        "outer_replicates": reps,
        "bootstrap_draws": boot_draws,
        "bootstrap_seed": BOOT_SEED,
    }


def simulate_power(
    delta_rows: np.ndarray,
    n: int,
    set_aside: float,
    reps: int = REGISTERED_REPS,
    boot_draws: int = REGISTERED_BOOT_DRAWS,
    seed: int = BOOT_SEED,
) -> dict[str, Any]:
    """Power at the issue's required precision, with the N-rising rule.

    The first evaluation is at the formula N. If its all-five-floors power is
    below 0.80, the candidate rises by the registered lane multiple (24 runs) and
    is evaluated again. ``n_80`` is the first candidate whose simulated power is
    at least 0.80. This is deterministic local computation: 2,000 outer
    replicates and 10,000 bootstrap draws at every candidate.
    """
    evaluations = []
    candidate = n
    for _step in range(MAX_SEARCH_STEPS):
        value = evaluate_power_at_n(delta_rows, candidate, set_aside, reps, boot_draws, seed)
        evaluations.append(value)
        if value["power_all_floors"] >= POWER_TARGET:
            n_80 = candidate
            break
        candidate += LANES_MULTIPLE
    else:
        raise RuntimeError("simulated power did not reach 0.80 within the search guard")

    first = evaluations[0]
    final = evaluations[-1]
    return {
        "status": "required_precision_preoutcome_sensitivity_check",
        "reps": reps,
        "bootstrap_draws": boot_draws,
        "seed": seed,
        "bootstrap_seed": BOOT_SEED,
        "target_power": POWER_TARGET,
        "n": n,
        "set_aside": set_aside,
        "floors": list(s8.FLOORS),
        "power": first["power_all_floors"],
        "power_placebo_only": first["power_placebo_only"],
        "mean_lower": first["power_by_floor"]["placebo_width"]["mean_lower"],
        "power_by_floor": first["power_by_floor"],
        "zero_share_mean": first["zero_share_mean"],
        "n_80": n_80,
        "power_at_n_80": final["power_all_floors"],
        "rose_above_formula_n": n_80 > n,
        "search_rule": (
            "first power_all_floors >= 0.80, scanning upward in steps of "
            "LANES_MULTIPLE=24 at the same required precision"
        ),
        "evaluations": evaluations,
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
    delta_rows = floor_delta_matrix(root)
    simulation = simulate_power(delta_rows, n_formula, SET_ASIDE)
    n_r1 = max(n_formula, int(simulation["n_80"]))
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
        "n_r1": n_r1,
        "n_r0": 60,
        "other_floors_7s": other_floors,
        "coverage_clause": coverage_clause(n_r1),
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
    print(f"wrote {OUT.relative_to(ROOT)}: n_r1={value['n_r1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
