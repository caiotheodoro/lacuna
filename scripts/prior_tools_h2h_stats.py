"""Deterministic comparative readings for the prior-tools harness.

Moved verbatim out of scripts/prior_tools_h2h.py; no scoring semantics change.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

import numpy as np
import study6s_lib as s6
from prior_tools_h2h_common import (
    BOOT_DRAWS,
    BOOT_SEED,
    NOMINAL_INFERENCE_NOTE,
    TOOLS,
    model_labels,
    table_existence,
)


def paired_differences(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]]
) -> list[float]:
    """Interval-score differences tool − ll_sa_hom, one per analysed row."""
    differences: list[float] = []
    for row in rows:
        key = f"{row['study']}:{row['run']}"
        if key not in tool_rows:
            raise KeyError(f"missing tool row for {key}")
        truth = int(row["truth"])
        primary = s6.interval_score(row["ll_sa_hom"], truth)
        tool = s6.interval_score(tool_rows[key], truth)
        if math.isinf(primary) and math.isinf(tool):
            diff = 0.0
        elif math.isinf(tool):
            diff = math.inf
        elif math.isinf(primary):
            diff = -math.inf
        else:
            diff = tool - primary
        differences.append(float(diff))
    return differences


def extended_linear_quantile(sorted_values: Sequence[float], q: float) -> float:
    """One linear-interpolated percentile of sorted values, exact where finite.

    This is the repository's percentile convention (numpy's default linear
    interpolation), with the interpolation weight and finite endpoints converted
    to rational arithmetic as in ``lacuna.uncertainty``. The extended-real cases
    are explicit because this head-to-head deliberately does not cap an infinite
    interval-score penalty: interpolating toward ``+inf`` is ``+inf`` and toward
    ``-inf`` is ``-inf``; interpolation between opposite infinities is undefined.
    """
    values = list(sorted_values)
    if not values:
        raise ValueError("no values")
    if not 0.0 <= q <= 1.0:
        raise ValueError("q must be in [0, 1]")
    if len(values) == 1:
        return float(values[0])
    position = Fraction(float(q)) * (len(values) - 1)
    lower = position.numerator // position.denominator
    weight = position - lower
    a = float(values[lower])
    if weight == 0:
        return a
    b = float(values[lower + 1])
    if math.isnan(a) or math.isnan(b):
        return math.nan
    if a == b:
        return a
    if math.isinf(a) or math.isinf(b):
        if a == -math.inf and b == math.inf:
            return math.nan
        return -math.inf if a == -math.inf else math.inf
    exact = (1 - weight) * Fraction(a) + weight * Fraction(b)
    return float(exact)


def _extended_mean(values: np.ndarray) -> float:
    """Mean on the extended reals, undefined when both infinite signs occur."""
    positive = bool(np.any(values == math.inf))
    negative = bool(np.any(values == -math.inf))
    if positive and negative:
        return math.nan
    if positive:
        return math.inf
    if negative:
        return -math.inf
    return float(np.mean(values))


def paired_bootstrap(
    differences: Sequence[float], draws: int = BOOT_DRAWS, seed: int = BOOT_SEED
) -> dict[str, Any]:
    """Percentile paired bootstrap over runs, with uncapped infinite penalties.

    A resample containing only positive infinite differences has mean ``+inf``;
    only negative infinite differences give ``-inf``. One containing both signs
    is undefined rather than being decided by iteration order. Any undefined
    bootstrap draw closes the interval as undefined, matching the repository's
    fail-closed treatment of non-finite bootstrap mass.
    """
    if not differences:
        raise ValueError("no paired differences")
    if draws < 1:
        raise ValueError("draws must be positive")
    arr = np.asarray(differences, dtype=float)
    finite = arr[np.isfinite(arr)]
    mean = _extended_mean(arr)
    rng = np.random.default_rng(seed)
    # One vectorized draw consumes the generator in the same row-major order as
    # the original explicit per-draw loop, while keeping deterministic offline
    # validation cheap enough to run in the normal test suite.
    sample = rng.choice(arr, size=(draws, len(arr)), replace=True)
    positive = np.any(sample == math.inf, axis=1)
    negative = np.any(sample == -math.inf, axis=1)
    nan = np.any(np.isnan(sample), axis=1)
    stats = np.empty(draws, dtype=float)
    stats[positive & negative] = math.nan
    stats[positive & ~negative] = math.inf
    stats[negative & ~positive] = -math.inf
    finite_rows = ~(positive | negative | nan)
    stats[finite_rows] = np.mean(sample[finite_rows], axis=1)
    stats[nan] = math.nan

    if any(math.isnan(v) for v in stats):
        lo = hi = math.nan
    else:
        lo, hi = (
            extended_linear_quantile(sorted(stats), 0.025),
            extended_linear_quantile(sorted(stats), 0.975),
        )
    if math.isnan(lo) or math.isnan(hi):
        reading = "undefined"
    elif lo > 0:
        reading = "ll_sa_hom lower interval score"
    elif hi < 0:
        reading = "tool lower interval score"
    else:
        reading = "not separated"
    return {
        "runs": len(arr),
        "draws": draws,
        "seed": seed,
        "mean": encode_extended(mean, allow_undefined=True),
        "finite_differences": len(finite),
        "infinite_positive": int(np.sum(arr == math.inf)),
        "infinite_negative": int(np.sum(arr == -math.inf)),
        "ci95": [
            encode_extended(lo, allow_undefined=True),
            encode_extended(hi, allow_undefined=True),
        ],
        "reading": reading,
        "interpretation": NOMINAL_INFERENCE_NOTE,
    }


def sign_summary(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    wins = losses = ties = 0
    for row in rows:
        key = f"{row['study']}:{row['run']}"
        truth = int(row["truth"])
        a = s6.interval_score(row["ll_sa_hom"], truth)
        b = s6.interval_score(tool_rows[key], truth)
        wins += a < b
        losses += a > b
        ties += a == b
    return {
        "ll_sa_hom_wins": wins,
        "tool_wins": losses,
        "ties": ties,
        "nominal_sign_p_dependence_ignoring": s6.binom_two_sided(wins, wins + losses),
        "interpretation": (
            "paired counts only; the exact sign calculation is nominal and dependence-ignoring"
        ),
    }


def encode_extended(value: float, allow_undefined: bool = False) -> float | str:
    """The artifact's strict-JSON encoding of an extended-real scalar."""
    if math.isnan(value):
        if allow_undefined:
            return "undefined"
        raise ValueError("NaN has no artifact encoding")
    if value == math.inf:
        return "inf"
    if value == -math.inf:
        return "-inf"
    return float(value)


def coverage_summary(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]] | None = None
) -> dict[str, Any]:
    """Coverage with every planned run in the denominator.

    A row absent from the analysed tables is not covered. The conditional
    analysed-run coverage and the unbounded share among analysed rows are
    carried beside it, with names that say which denominator they use.
    """
    studies: dict[str, dict[str, int]] = {}
    for row in rows:
        study = str(row["study"])
        item = studies.setdefault(
            study, {"planned": int(row["planned"]), "analysed": 0, "covered": 0, "unbounded": 0}
        )
        if item["planned"] != int(row["planned"]):
            raise ValueError(f"inconsistent planned count for {study}")
        estimate = (
            row["ll_sa_hom"] if tool_rows is None else tool_rows[f"{row['study']}:{row['run']}"]
        )
        item["analysed"] += 1
        item["covered"] += int(bool(estimate["covers"]))
        item["unbounded"] += int(not bool(estimate["bounded"]))

    def finish(counts: Mapping[str, int]) -> dict[str, Any]:
        analysed = counts["analysed"]
        planned = counts["planned"]
        return {
            "planned": planned,
            "analysed": analysed,
            "not_analysed": planned - analysed,
            "covered": counts["covered"],
            "unbounded": counts["unbounded"],
            "itt_coverage": counts["covered"] / planned if planned else math.nan,
            "analysed_coverage": counts["covered"] / analysed if analysed else math.nan,
            "unbounded_share_analysed": counts["unbounded"] / analysed if analysed else math.nan,
        }

    by_study = {study: finish(counts) for study, counts in sorted(studies.items())}
    total = {
        "planned": sum(c["planned"] for c in studies.values()),
        "analysed": sum(c["analysed"] for c in studies.values()),
        "covered": sum(c["covered"] for c in studies.values()),
        "unbounded": sum(c["unbounded"] for c in studies.values()),
    }
    out = finish(total)
    out["by_study"] = by_study
    return out


def reading_summary(
    rows: Sequence[Mapping[str, Any]], tool_rows: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Every deterministic comparative reading for one external tool."""
    differences = paired_differences(rows, tool_rows)
    return {
        "paired_differences": [encode_extended(v) for v in differences],
        "paired_bootstrap": paired_bootstrap(differences),
        "sign_summary": sign_summary(rows, tool_rows),
        "coverage": coverage_summary(rows, tool_rows),
        "ll_sa_hom_coverage": coverage_summary(rows),
    }


def expected_readings(tables: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Recompute the four tool readings from artifact per-table rows."""
    out: dict[str, Any] = {}
    for tool in TOOLS:
        tool_rows = {f"{row['study']}:{row['run']}": row["tools"][tool] for row in tables}
        out[tool] = reading_summary(tables, tool_rows)
    return out


def existence_agreement_rows(tables: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Per-table, per-model agreement of MSE's and lacuna's MLE-existence bits.

    ``check_extended_MLE`` returns status bits: 1 marks failure of the
    Fienberg--Rinaldo existence condition and 2 marks failure of the separate
    rank/identifiability condition. The comparison uses only MSE's existence bit,
    so statuses 0 and 2 are existence-positive for its boundary-adjusted extended
    fit. Lacuna's bit is finite conditional-MLE existence with no boundary cells.
    These are related but distinct estimands: disagreement is descriptive, not
    automatic proof of a bug. The raw status remains in every row so the
    identifiability bit is not erased.
    """
    rows: list[dict[str, Any]] = []
    for row in tables:
        lacuna = table_existence(row["table"])
        mse = row["existence"]["mse"]
        for model in model_labels():
            status = mse[model]
            mse_exists = status in (0, 2)
            rows.append(
                {
                    "study": row["study"],
                    "run": row["run"],
                    "model": model,
                    "lacuna_exists": lacuna[model],
                    "mse_status": status,
                    "mse_exists": mse_exists,
                    "agree": lacuna[model] == mse_exists,
                }
            )
    return rows
