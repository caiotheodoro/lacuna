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


def paired_delta(primary_score: float, floor_score: float) -> float:
    """Floor minus primary interval score under the issue-16 ordering.

    An unbounded primary is ``-inf`` even when the floor is unbounded too. The
    ordering matters for ``placebo_width``: that floor borrows the primary's
    width, so an unbounded primary makes both interval scores infinite. Treating
    the pair as a tie would erase exactly the failure the rule is meant to expose.
    """
    if math.isinf(primary_score):
        return -math.inf
    if math.isinf(floor_score):
        return math.inf
    return floor_score - primary_score


def deltas(by_index: Mapping[int, dict], planned: int, floor: str) -> np.ndarray:
    """Floor minus primary interval score, with planned-but-not-analysed runs as zero."""
    if floor not in FLOORS:
        raise KeyError(floor)
    d = np.zeros(planned, dtype=float)
    for i, record in by_index.items():
        if not 0 <= i < planned:
            raise IndexError(f"run index {i} outside planned denominator {planned}")
        primary = s6.interval_score(record["estimates"][PRIMARY], record["actions"])
        other = s6.interval_score(record["estimates"][floor], record["actions"])
        d[i] = paired_delta(primary, other)
    return d


def _sum_with_infinity(values: np.ndarray) -> float:
    # Negative infinity is reported first: an unbounded primary must not be
    # hidden by an infinite floor score elsewhere in the paired vector.
    arr = np.asarray(values, dtype=float)
    if np.any(arr == -math.inf):
        return -math.inf
    if np.any(arr == math.inf):
        return math.inf
    return float(arr.sum())


def _mean_with_infinity(values: np.ndarray) -> float:
    arr = np.asarray(values, dtype=float)
    if np.any(arr == -math.inf):
        return -math.inf
    if np.any(arr == math.inf):
        return math.inf
    return float(arr.mean())


def _quantile_with_infinity(values: np.ndarray, q: float) -> float:
    """Linear quantile extended conservatively to infinite values.

    NumPy's interpolation produces NaN when the two order statistics around the
    quantile are both the same infinity (``inf - inf``). The analysis instead
    treats any interpolation touching ``-inf`` as ``-inf`` and otherwise any
    interpolation touching ``+inf`` as ``+inf``. Finite-only input is delegated
    to NumPy unchanged.
    """
    arr = np.asarray(values, dtype=float)
    if np.all(np.isfinite(arr)):
        return float(np.quantile(arr, q))
    ordered = np.sort(arr)
    position = (len(ordered) - 1) * q
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return float(ordered[low])
    a, b = ordered[low], ordered[high]
    if a == -math.inf or b == -math.inf:
        return -math.inf
    if a == math.inf or b == math.inf:
        return math.inf
    return float(a + (b - a) * (position - low))


def paired(
    d: np.ndarray, block: int = s6.BLOCK, draws: int = s6.BOOT_DRAWS, seed: int = BOOT_SEED
) -> dict:
    """Block bootstrap over plan order for a paired mean difference."""
    arr = np.asarray(d, dtype=float)
    if arr.size == 0:
        raise ValueError("empty difference vector")
    blocks = [arr[i : i + block] for i in range(0, len(arr), block)]
    sums = np.array([_sum_with_infinity(b) for b in blocks], dtype=float)
    sizes = np.array([len(b) for b in blocks], dtype=float)
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(blocks), size=(draws, len(blocks)))
    picked_sums = sums[pick]
    picked_sizes = sizes[pick]
    stats = np.empty(draws, dtype=float)
    for j in range(draws):
        if np.any(picked_sums[j] == -math.inf):
            stats[j] = -math.inf
        elif np.any(picked_sums[j] == math.inf):
            stats[j] = math.inf
        else:
            stats[j] = picked_sums[j].sum() / picked_sizes[j].sum()
    mean = _mean_with_infinity(arr)
    lo = _quantile_with_infinity(stats, 0.025)
    hi = _quantile_with_infinity(stats, 0.975)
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
