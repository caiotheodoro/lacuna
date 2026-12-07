"""The small public API of the installed package (D154).

The scientific registrations call the estimator modules directly and are not changed by
this module. This API is for downstream use. Its stable contract is:

- `API_VERSION` is an integer. A breaking change to these functions raises it.
- `count_table` validation is strict: cells are whole non-negative counts, the table
  length is a power of two, at most five witnesses, the total must fit in int64, and
  cell 0 (the action no witness saw) must be zero because no caller can observe it.
- `Estimate` is exported at the package top level as the stable extension return type.
- `estimate_table` defaults to `ll_bic_extended`, the boundary-aware numerical path.
  `ll_bic` is available only when named explicitly because its boundary fits are known
  to depend on floating-point convergence. A callable may be supplied as an extension:
  it receives the validated table and must return `Estimate`. Numeric fields are real
  numbers whose floor and interval ordering are checked exactly before they are normalised
  to float64; finite values outside float64's finite range and objects merely implementing
  `__float__` are rejected. Infinity is explicit unboundedness, not conversion overflow.
  The registration-hashed named estimators encode an exact observed-count floor as
  `float(n)`; that encoding is translated back to exact `n` at this boundary before
  validation, without changing their frozen output or its float64 normalization. Float64
  normalization is the nearest representable approximation, so the normalized float can be
  below an exact input that passed the floor check. This API never returns such an object:
  after normalization the exactness postcondition is re-checked in exact float64/integer
  arithmetic, and a return whose normalized point or lower endpoint fell below the observed
  count — or whose upper endpoint did — is refused rather than approximated. At observed
  counts above 2**53 that are not themselves representable in float64, no float64 value is
  exactly the observed count, so floor-hugging returns are outside this API's exactness
  domain and are rejected with a documented error instead of a `covers(n)`-false object.
  Structurally incoherent intervals are rejected exactly, before normalization: an infinite
  or NaN lower endpoint, a lower end above the upper end, or a point outside its own
  interval. Positive infinity is coherent only as an unbounded point or upper endpoint.
- the behavioural numerical gate runs before the fit. If it fails, the result is
  unbounded with `detail["numeric_gate"]["ok"] == False` rather than a plausible number.
  `numerical_report` exposes a copy of the same report.

Nothing here registers a new scientific estimator or changes a registered analysis.
"""

from __future__ import annotations

import json
import math
import numbers
import sys
from collections.abc import Callable, Sequence
from copy import deepcopy
from importlib import resources
from typing import Any

import numpy as np

from lacuna._count_validation import INT64_MAX, exact_real_ratio, strict_int64_array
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

_FLOAT64_MAX_NUMERATOR, _FLOAT64_MAX_DENOMINATOR = sys.float_info.max.as_integer_ratio()


def _fits_float64(numerator: int, denominator: int) -> bool:
    """Whether an exact finite ratio is inside float64's finite range."""
    return abs(numerator) * _FLOAT64_MAX_DENOMINATOR <= _FLOAT64_MAX_NUMERATOR * denominator


def _exact_less_equal(left: object, right: object) -> bool:
    """Exact `left <= right` for values already accepted by `_extension_real`."""
    left_ratio = exact_real_ratio(left)
    right_ratio = exact_real_ratio(right)
    if left_ratio is None:
        left_sign = -1 if float(left) < 0 else 1
        if right_ratio is None:
            right_sign = -1 if float(right) < 0 else 1
            return left_sign <= right_sign
        return left_sign < 0
    if right_ratio is None:
        right_sign = -1 if float(right) < 0 else 1
        return right_sign > 0
    left_numerator, left_denominator = left_ratio
    right_numerator, right_denominator = right_ratio
    return left_numerator * right_denominator <= right_numerator * left_denominator


def _extension_real(value: object, observed: int) -> tuple[float, bool]:
    """Normalize an extension field and exact-check it against the observed floor.

    The floor comparison uses the value's exact integer ratio before normalization, so
    int64 and extended-precision inputs are not first rounded through float64. Finite
    inputs outside float64's finite range are rejected: in this API infinity means an
    intentionally unbounded quantity, never an accidental conversion overflow. The
    returned boolean is true when the original exact value is below `observed`.
    """
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
        raise ValueError("an estimator extension returned a non-numeric value")
    if isinstance(value, (float, np.floating)) and np.isnan(value):
        raise ValueError("an estimator extension returned NaN")
    try:
        ratio = exact_real_ratio(value)
    except ValueError as e:
        raise ValueError("an estimator extension returned a non-numeric value") from e
    if ratio is None:
        normalised = float(value)
        return normalised, bool(normalised < 0)
    numerator, denominator = ratio
    below_floor = numerator < observed * denominator
    if not _fits_float64(numerator, denominator):
        raise ValueError(
            "an estimator extension returned a finite value outside float64's finite range"
        )
    try:
        normalised = float(value)
    except (TypeError, ValueError, OverflowError) as e:
        raise ValueError("an estimator extension returned a non-numeric value") from e
    if not math.isfinite(normalised):
        raise ValueError(
            "an estimator extension returned a finite value outside float64's finite range"
        )
    return normalised, below_floor


def _restore_named_estimator_floor(est: Estimate, observed: int) -> Estimate:
    """Restore the exact observed-count floor in a frozen named estimator's output.

    The frozen estimator modules are hashed by the study registrations and represent that
    exact floor as `float(n)`. Above 2**53 this representation is not the integer they
    constructed. At the public boundary a finite float exactly equal to `float(n)` in one
    of their numeric fields is therefore interpreted as the exact observed count before
    validation. Normalization then returns the same float64 approximation, so this does
    not rewrite the frozen estimate; it only keeps its encoding from being misread as a
    floor violation. Callable extensions do not need this translation because they can
    return exact integers themselves.
    """
    encoded = float(observed)

    def translate(value: object) -> object:
        if isinstance(value, (float, np.floating)):
            as_float = float(value)
            if math.isfinite(as_float) and as_float == encoded:
                return observed
        return value

    return Estimate(
        est.name,
        est.n_observed,
        translate(est.point),
        translate(est.lo),
        translate(est.hi),
        est.detail,
    )


def _validated_numeric_fields(est: Estimate, n: int) -> tuple[float, float, float]:
    """Exact structural validation, then float64 normalization, then exact postconditions.

    The floor, interval ordering and point containment are proven on the exact input
    ratios before any rounding. Structural coherence is part of the type contract: the
    lower endpoint must be finite (an infinite lower end is empty over finite counts and
    makes `width` NaN), the point must lie inside its own interval, and positive infinity
    is coherent only as an unbounded point or upper endpoint. After normalization the
    postcondition is re-checked in exact float64/integer arithmetic: a normalized point or
    endpoint below the observed count is refused, never silently truncated, rounded back
    up or otherwise approximated. This is the documented exactness limit of a float64
    output type at counts above 2**53 that are not themselves representable in float64.
    """
    checked = [_extension_real(v, n) for v in (est.point, est.lo, est.hi)]
    numeric = [value for value, _ in checked]
    if any(math.isnan(v) for v in numeric):
        raise ValueError("an estimator extension returned NaN")
    point, lo, hi = numeric
    if checked[0][1] or checked[1][1]:
        raise ValueError("an estimator extension reported fewer actions than were observed")
    if exact_real_ratio(est.lo) is None:
        raise ValueError(
            "an estimator extension returned an infinite lower endpoint, which is "
            "structurally empty over finite counts"
        )
    if not _exact_less_equal(est.lo, est.hi):
        raise ValueError("an estimator extension returned an interval with low above high")
    if not _exact_less_equal(est.lo, est.point) or not _exact_less_equal(est.point, est.hi):
        raise ValueError("an estimator extension returned a point outside its interval")
    if point < n or lo < n or hi < n:
        raise ValueError(
            "float64 normalization of an exact return fell below the observed count; "
            "exact inputs above 2**53 that are not representable in float64 are outside "
            "this API's exactness domain, and the API refuses rather than returning an "
            "object whose covers(n) is false (see docs/EXTENSIONS.md)"
        )
    return point, lo, hi


def count_table(counts: Sequence[int] | np.ndarray) -> np.ndarray:
    """Validate and copy a capture-history count table for the public API."""
    raw = np.asarray(counts, dtype=object)
    if raw.ndim != 1:
        raise ValueError("a count table is one-dimensional")
    if len(raw) < 4 or len(raw) & (len(raw) - 1):
        raise ValueError("a count table's length must be a power of two, at least 4")
    k = int(math.log2(len(raw)))
    if k > MAX_WITNESSES:
        raise ValueError(f"more than {MAX_WITNESSES} witnesses is outside the public API")
    arr = strict_int64_array(raw)
    if sum(int(x) for x in arr) > INT64_MAX:
        raise ValueError("count totals must fit in int64")
    if arr[0] != 0:
        raise ValueError("cell 0 is the never-observed cell and must be zero")
    return arr.copy()


def _with_api_detail(est: Estimate, estimator: object, gate: dict[str, Any]) -> Estimate:
    detail = deepcopy(est.detail)
    detail["public_api"] = {
        "version": API_VERSION,
        "estimator": estimator if isinstance(estimator, str) else "callable",
        "post_hoc_to_registrations": True,
    }
    detail["numeric_gate"] = {"ok": bool(gate["ok"]), "checks": deepcopy(gate["checks"])}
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
        refusal = Estimate(
            "numeric_gate_refusal",
            n,
            math.inf,
            n,
            math.inf,
            {
                "unbounded": True,
                "public_api": {"version": API_VERSION, "post_hoc_to_registrations": True},
                "numeric_gate": {"ok": False, "checks": deepcopy(gate["checks"])},
                "reason": "the numerical behaviour gate failed; no plausible estimate is printed",
            },
        )
        # The refusal is validated like any other return: at an observed count whose exact
        # floor is not representable in float64 even the refusal is refused, rather than
        # handing out an object whose covers(n) is false.
        point, lo, hi = _validated_numeric_fields(refusal, n)
        return Estimate(refusal.name, n, point, lo, hi, refusal.detail)
    if isinstance(estimator, str):
        if estimator not in ESTIMATORS:
            raise ValueError(f"estimator must be one of {sorted(ESTIMATORS)} or a callable")
        fn = ESTIMATORS[estimator]
    elif callable(estimator):
        fn = estimator
    else:
        raise ValueError("estimator must be a named public estimator or a callable")
    est = fn(table)
    if isinstance(estimator, str) and isinstance(est, Estimate):
        est = _restore_named_estimator_floor(est, n)
    if not isinstance(est, Estimate):
        raise ValueError("an estimator extension must return the stable lacuna.Estimate type")
    if not isinstance(est.name, str):
        raise ValueError("an estimator extension returned a non-string name")
    if isinstance(est.n_observed, (bool, np.bool_)) or not isinstance(
        est.n_observed, numbers.Integral
    ):
        raise ValueError("an estimator extension returned a non-integral observed count")
    if int(est.n_observed) != n:
        raise ValueError("an estimator extension reported the wrong observed count")

    point, lo, hi = _validated_numeric_fields(est, n)
    normalised = Estimate(est.name, n, point, lo, hi, deepcopy(est.detail))
    return _with_api_detail(normalised, estimator, gate)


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
    tables = doc.get("tables", {})
    for label, item in tables.items():
        counts = count_table(item["counts"])
        if item.get("witnesses") != 3 or len(counts) != 8:
            raise ValueError(f"fixture table {label} is not a three-witness table")
    cluster = doc.get("clusters", {}).get("three_sessions", {})
    rows = [count_table(row) for row in cluster.get("tables", [])]
    if cluster.get("witnesses") != 3 or any(len(row) != 8 for row in rows):
        raise ValueError("fixture cluster three_sessions is not a three-witness cluster")
    sums_to = cluster.get("sums_to")
    if sums_to is not None:
        try:
            target = count_table(tables[sums_to]["counts"])
        except (KeyError, TypeError) as e:
            raise ValueError(f"fixture cluster three_sessions names missing table {sums_to}") from e
        summed = [sum(int(row[i]) for row in rows) for i in range(8)]
        if not rows or summed != [int(x) for x in target]:
            raise ValueError(f"fixture cluster three_sessions does not sum to {sums_to}")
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
    "Estimate",
    "count_table",
    "estimate_table",
    "load_fixture",
    "numerical_report",
    "cluster_bootstrap_point",
    "stable_point",
]
