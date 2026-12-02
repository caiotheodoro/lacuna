"""The two options D182 left for the indeterminate gate, for any number of witnesses.

`scripts/sim_gate_owner_choice.py` wrote the two as functions for three witnesses, where a
0/0 is a closed form. These are the same two rules with the exact test of
`sim_gate_exact_cell` in the place of the closed form, so they also run on four. On three
witnesses they decide as those functions do (tests/test_sim_gate_owner_package.py).

Neither is the registered estimator, neither is in `coverage.PER_SET`, and no artifact
holds a row of theirs. This file reads no record and no artifact, so that it can be copied
into `src/lacuna/estimators/` as it is if the owner chooses a new name (D206).
"""

from __future__ import annotations

import math

import numpy as np
import sim_gate_exact_cell as exact_cell

from lacuna.estimators import Estimate
from lacuna.estimators.latent_class import latent_class
from lacuna.estimators.loglinear import CAP_RATIO, fit_conditional, model_space
from lacuna.histories import n_witnesses, observed_total

DELTA_BIC = 6.0  # `diagnostics.DELTA_BIC`
# The ends of the latent-class interval: a point within this of an end is inside (D155).
TOLERANCE = 1e-9
RULES = ("refuse", "drop", "none")

_LC: dict = {}


def _lc(counts: np.ndarray, lc_kw: dict) -> Estimate:
    """`latent_class`, kept for the last table. It is a function of the table."""
    key = (np.asarray(counts).tobytes(), tuple(sorted(lc_kw.items())))
    if _LC.get("key") != key:
        _LC["key"], _LC["est"] = key, latent_class(counts, **lc_kw)
    return _LC["est"]


def gate(
    counts: np.ndarray, rule: str, name: str, delta_bic: float, tol: float, lc_kw: dict
) -> Estimate:
    """`diagnostics.lc_gated`'s two rules with `tol` at the ends of the interval, and for
    a model whose missing cell is 0/0 in exact arithmetic: `refuse` refuses if one is well
    supported, `drop` takes the family without them, `none` does nothing about them."""
    if rule not in RULES:
        raise ValueError(rule)
    n = observed_total(counts)
    k = n_witnesses(counts)
    fits = [f for f in (fit_conditional(counts, m) for m in model_space(k)) if f.converged]
    undefined = {
        f.pairs for f in fits if exact_cell.classify(counts, f.pairs) == exact_cell.UNDEFINED
    }
    detail = {"rule": rule, "tolerance": tol, "models_with_a_0/0_cell": len(undefined)}

    def refuse(why: str) -> Estimate:
        return Estimate(name, n, math.inf, float(n), math.inf, {**detail, "refused": why})

    if rule == "drop":
        fits = [f for f in fits if f.pairs not in undefined]
    if not fits:
        return refuse("no model is left")
    best = min(f.bic for f in fits)
    supported = [f for f in fits if f.bic - best <= delta_bic]
    if rule == "refuse" and any(f.pairs in undefined for f in supported):
        return refuse("a well-supported model's missing cell is 0/0")
    points = [n + f.z0 for f in supported]
    if any(not (math.isfinite(p) and p <= CAP_RATIO * n) for p in points):
        return refuse("a well-supported model is unbounded")
    est = _lc(counts, lc_kw)
    if not all(est.lo - tol <= p <= est.hi + tol for p in points):
        return refuse("well-supported models fall outside the lc interval")
    return Estimate(name, n, est.point, est.lo, est.hi, {**detail, **est.detail})


def lc_gated_refuse_exact(
    counts: np.ndarray, delta_bic: float = DELTA_BIC, tol: float = TOLERANCE, **lc_kw
) -> Estimate:
    """Option `refuse_tolerant` on any number of witnesses."""
    return gate(counts, "refuse", "lc_gated_refuse_exact", delta_bic, tol, lc_kw)


def lc_gated_drop_exact(
    counts: np.ndarray, delta_bic: float = DELTA_BIC, tol: float = TOLERANCE, **lc_kw
) -> Estimate:
    """Option `drop_tolerant` on any number of witnesses."""
    return gate(counts, "drop", "lc_gated_drop_exact", delta_bic, tol, lc_kw)


CANDIDATES = {"refuse_tolerant": lc_gated_refuse_exact, "drop_tolerant": lc_gated_drop_exact}
