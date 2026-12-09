"""Pure analysis machinery drafted for study 8.

No study-8 run exists. This module contains only deterministic paired-difference,
block-bootstrap and intention-to-treat logic. It imports the sealed study 6S/7S
libraries and never edits them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
import study6s_lib as s6
import study7s_lib as s7

PRIMARY = "ll_sa_hom"
FLOORS = ("union_count", "seq_gap_tail", "rule_add", "rule_ratio", "placebo_width")
FLOORS_ONLY = ("union_count", "seq_gap_tail", "rule_add", "rule_ratio")
BOOT_SEED = 20261209


def add_rows(record: dict) -> dict:
    """Add placebo/table estimators and the 7S rules to one record by composition."""
    return s7.add_rows(s6.add_table_estimators(record))


def _finite_or_inf(value: float) -> float:
    return float(value)


def deltas(by_index: Mapping[int, dict], planned: int, floor: str) -> np.ndarray:
    """Floor minus primary interval score, with planned-but-not-analysed runs as zero.

    An unbounded primary interval makes the comparison ``-inf`` exactly as the
    draft protocol requires. Infinite floor intervals give ``+inf``.
    """
    if floor not in FLOORS:
        raise KeyError(floor)
    d = np.zeros(planned, dtype=float)
    for i, record in by_index.items():
        if not 0 <= i < planned:
            raise IndexError(f"run index {i} outside planned denominator {planned}")
        primary = s6.interval_score(record["estimates"][PRIMARY], record["actions"])
        other = s6.interval_score(record["estimates"][floor], record["actions"])
        if math.isinf(primary) and math.isinf(other):
            value = 0.0
        elif math.isinf(primary):
            value = -math.inf
        elif math.isinf(other):
            value = math.inf
        else:
            value = other - primary
        d[i] = value
    return d


def _mean_with_infinity(values: np.ndarray) -> float:
    if np.any(values == math.inf):
        return math.inf
    if np.any(values == -math.inf):
        return -math.inf
    return float(values.mean())


def paired(
    d: np.ndarray, block: int = s6.BLOCK, draws: int = s6.BOOT_DRAWS, seed: int = BOOT_SEED
) -> dict:
    """Block bootstrap over plan order for a paired mean difference."""
    arr = np.asarray(d, dtype=float)
    if arr.size == 0:
        raise ValueError("empty difference vector")
    blocks = [arr[i : i + block] for i in range(0, len(arr), block)]
    sums = np.array([b.sum() for b in blocks], dtype=float)
    sizes = np.array([len(b) for b in blocks], dtype=float)
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(blocks), size=(draws, len(blocks)))
    picked_sums = sums[pick]
    picked_sizes = sizes[pick]
    stats = np.empty(draws, dtype=float)
    for j in range(draws):
        if np.any(picked_sums[j] == math.inf):
            stats[j] = math.inf
        elif np.any(picked_sums[j] == -math.inf):
            stats[j] = -math.inf
        else:
            stats[j] = picked_sums[j].sum() / picked_sizes[j].sum()
    mean = _mean_with_infinity(arr)
    lo = float(np.quantile(stats, 0.025))
    hi = float(np.quantile(stats, 0.975))
    return {
        "mean": mean,
        "lo": lo,
        "hi": hi,
        "block": block,
        "draws": draws,
        "seed": seed,
        "wins": int((arr > 0).sum()),
        "losses": int((arr < 0).sum()),
        "zeroes": int((arr == 0).sum()),
        "positive_infinite": int(np.sum(arr == math.inf)),
        "negative_infinite": int(np.sum(arr == -math.inf)),
    }


def floors_only_reading(floors: Mapping[str, Mapping[str, float]]) -> str:
    subset = {name: floors[name] for name in FLOORS_ONLY}
    if all(value["lo"] > 0 for value in subset.values()):
        return "pass"
    if any(value["hi"] < 0 for value in subset.values()):
        return "missed"
    return "not shown"


def primary(by_index: Mapping[int, dict], planned: int) -> dict:
    """The draft primary reading over every planned run."""
    floor_results = {floor: paired(deltas(by_index, planned, floor)) for floor in FLOORS}
    coverage = s6.itt(list(by_index.values()), planned)
    if all(value["lo"] > 0 for value in floor_results.values()) and coverage["reading"] == "pass":
        reading = "pass"
    elif (
        any(value["hi"] < 0 for value in floor_results.values()) or coverage["reading"] == "missed"
    ):
        reading = "missed"
    else:
        reading = "not shown"
    return {
        "floors": floor_results,
        "itt": coverage,
        "reading": reading,
        "floors_only": floors_only_reading(floor_results),
    }
