"""Cluster-level bootstrap support for episode or machine tables (D154).

This is deliberately narrow. It resamples whole tables, so a table must be one
independent cluster: one session, episode, machine or other unit whose rows belong
together. It estimates how much the chosen point statistic moves when those clusters
are resampled. It does not include profile-likelihood uncertainty inside the estimator,
does not repair dependence between clusters, and is not a registered estimator. Runs in
studies 5, 6S and 7S share machines or generated sessions in ways this function cannot
model; its presence is not a claim that those analyses became cluster-correct.

The percentile rule is fail-closed. If the observed statistic or any bootstrap draw is
not finite, `lo` and `hi` are `None`: omitting non-finite draws and conditioning on the
finite remainder could hide exactly the unbounded upper-tail case the diagnostic must
not erase. `nonfinite_draws` and `nonfinite_mass` report the empirical frequency of
non-finite Monte Carlo draws that caused that refusal, not the exact resampling mass.
Interpolation is exact rational arithmetic over the finite float64 draws, rather than
floating subtraction that can overflow at opposite-signed finite extremes. The emitted
endpoints are postvalidated for finiteness and ordering. When every statistic is finite
and those postconditions hold, the endpoints are only a finite-draw sensitivity
diagnostic, not a validated coverage interval.
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import numpy as np

from lacuna._count_validation import INT64_MAX, strict_int64_array
from lacuna.estimators import Estimate


@dataclass(frozen=True)
class ClusterBootstrap:
    statistic_name: str
    level: float
    reps: int
    clusters: int
    point: float | None
    lo: float | None
    hi: float | None
    finite_draws: int
    nonfinite_draws: int
    nonfinite_mass: float
    interval_status: str
    degenerate: bool
    scope: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "statistic_name": self.statistic_name,
            "level": self.level,
            "reps": self.reps,
            "clusters": self.clusters,
            "point": self.point,
            "lo": self.lo,
            "hi": self.hi,
            "finite_draws": self.finite_draws,
            "nonfinite_draws": self.nonfinite_draws,
            "nonfinite_mass": self.nonfinite_mass,
            "interval_status": self.interval_status,
            "degenerate": self.degenerate,
            "scope": self.scope,
        }


SCOPE = (
    "whole-cluster percentile bootstrap of the point statistic only; clusters must be "
    "independent; estimator/profile uncertainty is not included; few clusters make "
    "this a sensitivity diagnostic rather than validated uncertainty; any non-finite "
    "observed statistic or draw closes the interval rather than conditioning on the "
    "finite remainder"
)


def _tables(episode_tables: Sequence[Sequence[int]]) -> np.ndarray:
    raw = np.asarray(episode_tables, dtype=object)
    if raw.ndim != 2:
        raise ValueError("episode_tables must be a sequence of one-dimensional count tables")
    if raw.shape[0] < 2:
        raise ValueError("a cluster bootstrap needs at least two independent clusters")
    if raw.shape[1] < 2 or raw.shape[1] & (raw.shape[1] - 1):
        raise ValueError("a count table's length must be a power of two")
    arr = strict_int64_array(raw)
    # A resample sums arr.shape[0] rows with replacement. Row totals and cross-cell
    # pooled totals are summed as Python integers, not through numpy, so validation itself
    # cannot overflow. The observed pool is checked explicitly. For resamples, the exact
    # worst case is every draw choosing the row with the largest total; accepting only
    # when that total fits int64 proves that every possible pooled table fits as well.
    row_totals = [sum(int(x) for x in row) for row in arr]
    if sum(row_totals) > INT64_MAX:
        raise ValueError("pooled count totals must fit in int64")
    if arr.shape[0] * max(row_totals) > INT64_MAX:
        raise ValueError("resampled count totals must fit in int64")
    if any(arr.shape[0] * int(arr[:, i].max()) > INT64_MAX for i in range(arr.shape[1])):
        raise ValueError("resampled count totals must fit in int64")
    if np.any(arr[:, 0] != 0):
        raise ValueError("cell 0 is the never-observed cell and must be zero in every table")
    return arr


def _exact_linear_quantile(sorted_finite: np.ndarray, q: float) -> float:
    """Linearly interpolate one quantile without floating-point subtraction overflow.

    `q` is the exact binary value already produced from `level`. The virtual index,
    interpolation weight and two endpoint values are converted to exact fractions, so
    the mathematical convex combination of finite float64 endpoints is formed without
    an intermediate `b - a` that can overflow. Conversion of the exact result to float
    is correctly rounded by Python. This is percentile interpolation, not clipping: a
    value between finite endpoints is finite by construction.
    """
    n = len(sorted_finite)
    if n == 1:
        return float(sorted_finite[0])
    position = Fraction(float(q)) * (n - 1)
    lower = position.numerator // position.denominator
    weight = position - lower
    if weight == 0:
        return float(sorted_finite[lower])
    a = Fraction(float(sorted_finite[lower]))
    b = Fraction(float(sorted_finite[lower + 1]))
    return float((1 - weight) * a + weight * b)


def _percentile_endpoints(finite: np.ndarray, alpha: float) -> tuple[float, float] | None:
    """Overflow-safe endpoints, postvalidated before they can carry the finite label."""
    ordered = np.sort(finite)
    lo = _exact_linear_quantile(ordered, alpha)
    hi = _exact_linear_quantile(ordered, 1.0 - alpha)
    if not math.isfinite(lo) or not math.isfinite(hi) or not lo <= hi:
        return None
    return lo, hi


def _value(x: object) -> float:
    value = x.point if isinstance(x, Estimate) else x
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
        raise ValueError("a bootstrap statistic must return a real number or an Estimate")
    try:
        # A finite extended-precision statistic outside float64's range converts to
        # infinity. numpy spells that conversion as a RuntimeWarning, but infinity is
        # already this helper's explicit fail-closed non-finite-statistic signal; the
        # warning must not escape as an undocumented error under warnings-as-errors.
        with np.errstate(over="ignore", invalid="ignore"):
            return float(value)
    except (TypeError, ValueError, OverflowError) as e:
        raise ValueError("a bootstrap statistic must return a real number or an Estimate") from e


def cluster_bootstrap(
    episode_tables: Sequence[Sequence[int]],
    statistic: Callable[[np.ndarray], object],
    *,
    reps: int = 1000,
    seed: int = 0,
    level: float = 0.95,
) -> ClusterBootstrap:
    """Percentile bootstrap of `statistic` over independent whole-cluster tables.

    `statistic` is called with the summed table of one resampled set of clusters. It may
    return a number or an `Estimate`, whose point is used. The observed point is the
    statistic on the sum of all clusters. The percentile endpoints use exact rational
    linear interpolation when the observed statistic and every draw are finite. If any
    statistic is non-finite, or defensive postvalidation finds a non-finite or inverted
    interpolated endpoint, the interval is closed (`lo` and `hi` are `None`). The former
    status is `refused-nonfinite-statistic`; the latter is
    `refused-invalid-interpolated-endpoints`.
    """
    arr = _tables(episode_tables)
    if not callable(statistic):
        raise ValueError("statistic must be callable")
    if not isinstance(reps, int) or reps < 20:
        raise ValueError("reps must be an integer of at least 20")
    if not 0.5 < level < 1.0:
        raise ValueError("level must be strictly between 0.5 and 1")
    observed = _value(statistic(arr.sum(axis=0)))
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(reps):
        chosen = rng.integers(0, arr.shape[0], arr.shape[0])
        draws.append(_value(statistic(arr[chosen].sum(axis=0))))
    finite = np.array([x for x in draws if math.isfinite(x)], dtype=float)
    nonfinite_draws = reps - int(len(finite))
    alpha = (1.0 - level) / 2.0
    if nonfinite_draws == 0 and math.isfinite(observed):
        endpoints = _percentile_endpoints(finite, alpha)
        degenerate = bool(np.all(finite == finite[0]))
        if endpoints is None:
            out_lo = out_hi = None
            interval_status = "refused-invalid-interpolated-endpoints"
        else:
            out_lo, out_hi = endpoints
            interval_status = "finite-draw-sensitivity"
    else:
        out_lo = out_hi = None
        degenerate = False
        interval_status = "refused-nonfinite-statistic"
    return ClusterBootstrap(
        statistic_name=getattr(statistic, "__name__", type(statistic).__name__),
        level=level,
        reps=reps,
        clusters=int(arr.shape[0]),
        point=observed if math.isfinite(observed) else None,
        lo=out_lo,
        hi=out_hi,
        finite_draws=int(len(finite)),
        nonfinite_draws=nonfinite_draws,
        nonfinite_mass=nonfinite_draws / reps,
        interval_status=interval_status,
        degenerate=degenerate,
        scope=SCOPE,
    )
