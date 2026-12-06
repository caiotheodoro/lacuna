"""Cluster-level bootstrap support for episode or machine tables (D154).

This is deliberately narrow. It resamples whole tables, so a table must be one
independent cluster: one session, episode, machine or other unit whose rows belong
together. It estimates how much the chosen point statistic moves when those clusters
are resampled. It does not include profile-likelihood uncertainty inside the estimator,
does not repair dependence between clusters, and is not a registered estimator. Runs in
studies 5, 6S and 7S share machines or generated sessions in ways this function cannot
model; its presence is not a claim that those analyses became cluster-correct.

The percentile rule is the plain empirical one over finite bootstrap statistics. A
draw whose statistic is not finite is not silently zero-filled: it is counted in
`nonfinite_draws` and omitted from the percentile calculation.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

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
            "degenerate": self.degenerate,
            "scope": self.scope,
        }


SCOPE = (
    "whole-cluster percentile bootstrap of the point statistic only; clusters must be "
    "independent; estimator/profile uncertainty is not included, and few clusters make "
    "this a sensitivity diagnostic rather than validated uncertainty"
)


def _tables(episode_tables: Sequence[Sequence[int]]) -> np.ndarray:
    arr = np.asarray(episode_tables)
    if arr.ndim != 2:
        raise ValueError("episode_tables must be a sequence of one-dimensional count tables")
    if arr.shape[0] < 2:
        raise ValueError("a cluster bootstrap needs at least two independent clusters")
    if arr.shape[1] < 2 or arr.shape[1] & (arr.shape[1] - 1):
        raise ValueError("a count table's length must be a power of two")
    if not np.issubdtype(arr.dtype, np.number) or np.issubdtype(arr.dtype, np.complexfloating):
        raise ValueError("counts must be real numbers")
    if not np.all(np.isfinite(arr)) or np.any(arr < 0):
        raise ValueError("counts must be finite and non-negative")
    if not np.all(arr == np.floor(arr)):
        raise ValueError("counts must be whole numbers")
    if np.any(arr > np.iinfo(np.int64).max):
        raise ValueError("counts must fit in int64")
    if np.any(arr[:, 0] != 0):
        raise ValueError("cell 0 is the never-observed cell and must be zero in every table")
    return arr.astype(np.int64)


def _value(x: object) -> float:
    if isinstance(x, Estimate):
        return float(x.point)
    try:
        return float(x)  # type: ignore[arg-type]
    except (TypeError, ValueError) as e:
        raise ValueError("a bootstrap statistic must return a number or an Estimate") from e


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
    statistic on the sum of all clusters. The percentile endpoints are `numpy.quantile`
    with linear interpolation over the finite draws.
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
    alpha = (1.0 - level) / 2.0
    if len(finite):
        lo, hi = np.quantile(finite, [alpha, 1.0 - alpha])
        out_lo, out_hi = float(lo), float(hi)
        degenerate = bool(np.all(finite == finite[0]))
    else:
        out_lo = out_hi = None
        degenerate = False
    return ClusterBootstrap(
        statistic_name=getattr(statistic, "__name__", type(statistic).__name__),
        level=level,
        reps=reps,
        clusters=int(arr.shape[0]),
        point=observed if math.isfinite(observed) else None,
        lo=out_lo,
        hi=out_hi,
        finite_draws=int(len(finite)),
        nonfinite_draws=reps - int(len(finite)),
        degenerate=degenerate,
        scope=SCOPE,
    )
