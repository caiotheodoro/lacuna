"""The small public API of the installed package (D154).

The scientific registrations call the estimator modules directly and are not changed by
this module. This API is for downstream use. Its stable contract is:

- `API_VERSION` is an integer. A breaking change to these functions raises it.
- `count_table` validation is strict: cells are whole non-negative counts, the table
  length is a power of two, at most five witnesses, and cell 0 (the action no witness
  saw) must be zero because no caller can observe it.
- `estimate_table` defaults to `ll_bic_extended`, the boundary-aware numerical path.
  `ll_bic` is available only when named explicitly because its boundary fits are known
  to depend on floating-point convergence. A callable may be supplied as an extension:
  it receives the validated table and must return `Estimate`.
- the behavioural numerical gate runs before the fit. If it fails, the result is
  unbounded with `detail["numeric_gate"]["ok"] == False` rather than a plausible number.
  `numerical_report` exposes a copy of the same report.

Nothing here registers a new scientific estimator or changes a registered analysis.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from copy import deepcopy
from importlib import resources
from typing import Any

import numpy as np

from lacuna.estimators import Estimate, existence, loglinear
from lacuna.histories import observed_total
from lacuna.numerics import validate_numerics
from lacuna.uncertainty import ClusterBootstrap, cluster_bootstrap

API_VERSION = 1
FIXTURE_SCHEMA = "lacuna.public-fixture/v1"
MAX_WITNESSES = 5

ESTIMATORS: dict[str, Callable[[np.ndarray], Estimate]] = {
    "ll_bic_extended": existence.best_bic_extended,
    "ll_bic": loglinear.best_bic,
}

NUMERIC_SCOPE = (
    "boundary structure is exact; floating endpoints are not bitwise-portable across "
    "Python, numpy, BLAS or CPU"
)


def count_table(counts: Sequence[int] | np.ndarray) -> np.ndarray:
    """Validate and copy a capture-history count table for the public API."""
    arr = np.asarray(counts)
    if arr.ndim != 1:
        raise ValueError("a count table is one-dimensional")
    if len(arr) < 4 or len(arr) & (len(arr) - 1):
        raise ValueError("a count table's length must be a power of two, at least 4")
    k = int(math.log2(len(arr)))
    if k > MAX_WITNESSES:
        raise ValueError(f"more than {MAX_WITNESSES} witnesses is outside the public API")
    if not np.issubdtype(arr.dtype, np.number) or np.issubdtype(arr.dtype, np.complexfloating):
        raise ValueError("counts must be real numbers")
    if not np.all(np.isfinite(arr)) or np.any(arr < 0):
        raise ValueError("counts must be finite and non-negative")
    if not np.all(arr == np.floor(arr)):
        raise ValueError("counts must be whole numbers")
    if np.any(arr > np.iinfo(np.int64).max):
        raise ValueError("counts must fit in int64")
    if arr[0] != 0:
        raise ValueError("cell 0 is the never-observed cell and must be zero")
    return arr.astype(np.int64, copy=True)


def _with_api_detail(est: Estimate, estimator: object, gate: dict[str, Any]) -> Estimate:
    detail = dict(est.detail)
    detail["public_api"] = {
        "version": API_VERSION,
        "estimator": estimator if isinstance(estimator, str) else "callable",
        "post_hoc_to_registrations": True,
    }
    detail["numeric_gate"] = {"ok": gate["ok"], "checks": gate["checks"]}
    detail["numerics_scope"] = NUMERIC_SCOPE
    if estimator == "ll_bic":
        detail["numerical_warning"] = (
            "ll_bic is the frozen legacy path; on boundary tables its fit choice can depend "
            "on floating-point convergence. Use the default ll_bic_extended unless reproducing it."
        )
    return Estimate(est.name, est.n_observed, est.point, est.lo, est.hi, detail)


def estimate_table(
    counts: Sequence[int] | np.ndarray,
    estimator: str | Callable[[np.ndarray], Estimate] = "ll_bic_extended",
    *,
    require_numeric_gate: bool = True,
) -> Estimate:
    """Estimate total actions from one validated count table.

    The default is the boundary-aware extended-MLE path. A callable extension receives
    the validated `numpy.int64` table and must return an `Estimate` whose observed count
    is the table's. A wrong-shaped or dishonest return is refused.
    """
    table = count_table(counts)
    gate = validate_numerics()
    n = observed_total(table)
    if require_numeric_gate and not gate["ok"]:
        return Estimate(
            "numeric_gate_refusal",
            n,
            math.inf,
            float(n),
            math.inf,
            {
                "unbounded": True,
                "public_api": {"version": API_VERSION, "post_hoc_to_registrations": True},
                "numeric_gate": {"ok": False, "checks": gate["checks"]},
                "reason": "the numerical behaviour gate failed; no plausible estimate is printed",
            },
        )
    if isinstance(estimator, str):
        if estimator not in ESTIMATORS:
            raise ValueError(f"estimator must be one of {sorted(ESTIMATORS)} or a callable")
        fn = ESTIMATORS[estimator]
    elif callable(estimator):
        fn = estimator
    else:
        raise ValueError("estimator must be a named public estimator or a callable")
    est = fn(table)
    if not isinstance(est, Estimate):
        raise ValueError("an estimator extension must return lacuna.estimators.Estimate")
    if est.n_observed != n:
        raise ValueError("an estimator extension reported the wrong observed count")
    try:
        numeric = [float(v) for v in (est.point, est.lo, est.hi)]
    except (TypeError, ValueError) as e:
        raise ValueError("an estimator extension returned a non-numeric value") from e
    if any(math.isnan(v) for v in numeric):
        raise ValueError("an estimator extension returned NaN")
    point, lo, hi = numeric
    if point < n or lo < n:
        raise ValueError("an estimator extension reported fewer actions than were observed")
    if not lo <= hi:
        raise ValueError("an estimator extension returned an interval with low above high")
    return _with_api_detail(est, estimator, gate)


def load_fixture(name: str = "three-witness-tables") -> dict[str, Any]:
    """Load and validate the versioned synthetic fixture packaged in the wheel."""
    if name != "three-witness-tables":
        raise ValueError("the only public fixture in API version 1 is 'three-witness-tables'")
    path = resources.files("lacuna").joinpath("fixtures/v1/three-witness-tables.json")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ValueError("the packaged fixture is missing") from e
    if doc.get("schema") != FIXTURE_SCHEMA or doc.get("fixture_version") != 1:
        raise ValueError("the packaged fixture is not lacuna.public-fixture/v1")
    for label, item in doc.get("tables", {}).items():
        count_table(item["counts"])
        if item.get("witnesses") != 3:
            raise ValueError(f"fixture table {label} is not a three-witness table")
    for row in doc.get("clusters", {}).get("three_sessions", {}).get("tables", []):
        count_table(row)
    return doc


def numerical_report() -> dict[str, Any]:
    """A copy of the numerical-behaviour gate and toolchain report."""
    return deepcopy(validate_numerics())


def stable_point(counts: np.ndarray) -> float:
    """The default public estimator's point, with the same validation and gate."""
    return float(estimate_table(counts).point)


def cluster_bootstrap_point(
    episode_tables: Sequence[Sequence[int]],
    statistic: Callable[[np.ndarray], object] = stable_point,
    *,
    reps: int = 1000,
    seed: int = 0,
    level: float = 0.95,
) -> ClusterBootstrap:
    """Whole-cluster bootstrap of a point statistic; see `lacuna.uncertainty` for scope."""
    return cluster_bootstrap(episode_tables, statistic, reps=reps, seed=seed, level=level)


__all__ = [
    "API_VERSION",
    "ClusterBootstrap",
    "count_table",
    "estimate_table",
    "load_fixture",
    "numerical_report",
    "cluster_bootstrap_point",
    "stable_point",
]
