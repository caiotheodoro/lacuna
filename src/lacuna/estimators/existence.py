"""Whether a log-linear fit has a maximum at all, decided in exact arithmetic (D145).

A Poisson log-linear model fitted to a table with empty cells may have no finite
maximum-likelihood estimate: some coefficients run to minus infinity and some empty
cells are fitted as exactly zero (Haberman 1974; Fienberg & Rinaldo 2012). `_irls` in
`loglinear.py` then stops when the deviance stops moving or at its step cap, and which
of the two happens turns on the last bits of the linear solves, which belong to the
BLAS kernel (D121, D142 to D144). That is where `ll_bic` differs between machines.

Whether the maximum exists does not depend on any of that. It depends on the design
matrix and on *which* cells are empty, both integer, and is answered here in rational
arithmetic with no BLAS call:

    The MLE exists iff no coefficient vector b has (Xb)_i = 0 on every cell with a
    positive count, (Xb)_i <= 0 on every empty cell, and (Xb)_i < 0 on at least one.

An empty cell that some such b makes negative is fitted as zero by the extended MLE;
those cells are the model's *boundary cells* for the table. By Stiemke's theorem cell i
is not a boundary cell iff some lam >= 0 with lam_i > 0 solves A' lam = 0, where A is
X on the empty cells times a basis of the null space of X on the positive cells. The
solutions with sum(lam) = 1 form a polytope; its vertices are enumerated exactly and
the union of their supports is the set of empty cells that are not boundary cells.

The answer is a property of the zero pattern, so it is cached on it. Nothing in
`loglinear.py` calls this module: the registered estimators are unchanged. The two
estimators below are opt-in and post hoc to every registration. `ll_bic_extended` is
the one to use; `ll_bic_interior` is the cruder rule tried first and kept as a record.
"""

from __future__ import annotations

import math
from fractions import Fraction
from functools import cache
from itertools import combinations

import numpy as np

from lacuna.estimators import Estimate
from lacuna.estimators import loglinear as ll
from lacuna.histories import bits, n_witnesses

Rows = list[list[Fraction]]


def _rref(rows: Rows) -> tuple[Rows, list[int]]:
    """Reduced row echelon form over the rationals, and the pivot columns."""
    m = [r[:] for r in rows]
    pivots: list[int] = []
    r = 0
    ncol = len(m[0]) if m else 0
    for c in range(ncol):
        p = next((i for i in range(r, len(m)) if m[i][c] != 0), None)
        if p is None:
            continue
        m[r], m[p] = m[p], m[r]
        piv = m[r][c]
        m[r] = [v / piv for v in m[r]]
        for i in range(len(m)):
            if i != r and m[i][c] != 0:
                f = m[i][c]
                m[i] = [a - f * b for a, b in zip(m[i], m[r], strict=True)]
        pivots.append(c)
        r += 1
        if r == len(m):
            break
    return m[:r], pivots


def _null_space(rows: Rows, ncol: int) -> Rows:
    """A basis of {v : rows @ v = 0}, exact. With no rows it is the identity."""
    red, pivots = _rref(rows) if rows else ([], [])
    free = [c for c in range(ncol) if c not in pivots]
    basis = []
    for f in free:
        v = [Fraction(0)] * ncol
        v[f] = Fraction(1)
        for row, p in zip(red, pivots, strict=True):
            v[p] = -row[f]
        basis.append(v)
    return basis


def _unique_solution(a: Rows, b: list[Fraction]) -> list[Fraction] | None:
    """The x with a @ x = b if there is exactly one, else None."""
    n = len(a[0])
    red, pivots = _rref([row + [rhs] for row, rhs in zip(a, b, strict=True)])
    if n in pivots or len([p for p in pivots if p < n]) < n:
        return None
    return [red[i][n] for i in range(n)]


@cache
def _boundary_cells(
    k: int, pairs: ll.Pairs, empty: tuple[int, ...], never_seen: str = "absent"
) -> tuple[int, ...]:
    """Exact boundary cells among `empty` for the model on the observed cells.

    `never_seen` says what cell 0, whose design row is the intercept alone, is:
    "absent" (the conditional fit: it is not in the table), "positive" (the profile's
    fit at N > n), "empty" (it is one more empty cell, reported as 0 if it is a boundary
    cell: the coefficients can run off with the intercept falling) or "rising" (as
    "empty" with the row negated, reported as 0 if the intercept can rise without end).
    """
    cells = range(1, 2**k)
    x = {
        h: [
            Fraction(v)
            for v in (1, *bits(h, k), *(bits(h, k)[a] * bits(h, k)[b] for a, b in pairs))
        ]
        for h in cells
    }
    p = len(x[1])
    e0 = [Fraction(1)] + [Fraction(0)] * (p - 1)
    positive = [x[h] for h in cells if h not in empty]
    zero_rows = [x[h] for h in empty]
    labels = list(empty)
    if never_seen == "positive":
        positive.append(e0)
    elif never_seen == "empty":
        zero_rows.append(e0)
        labels.append(0)
    elif never_seen == "rising":
        zero_rows.append([-v for v in e0])
        labels.append(0)
    elif never_seen != "absent":
        raise ValueError(never_seen)
    null = _null_space(positive, p)
    if not zero_rows or not null:
        return ()
    # a[i][j] = (row_i @ null_j)
    a = [[sum(xi * nj for xi, nj in zip(row, v, strict=True)) for v in null] for row in zero_rows]
    d = len(null)
    interior: set[int] = set()
    for size in range(1, min(len(zero_rows), d + 1) + 1):
        for s in combinations(range(len(zero_rows)), size):
            if interior.issuperset(s):
                continue
            # A_s' lam = 0 and sum(lam) = 1, lam on the cells of s.
            system = [[a[i][j] for i in s] for j in range(d)] + [[Fraction(1)] * size]
            lam = _unique_solution(system, [Fraction(0)] * d + [Fraction(1)])
            if lam is not None and all(v > 0 for v in lam):
                interior.update(s)
    return tuple(h for i, h in enumerate(labels) if i not in interior)


def _empty(counts, k: int) -> tuple[int, ...]:
    return tuple(h for h in range(1, 2**k) if counts[h] == 0)


def hidden_count_status(counts, pairs: ll.Pairs) -> str:
    """What the model's (extended) MLE says of the never-seen cell, exactly.

    "finite": the intercept is determined and finite. "zero": the coefficients run off
    and the intercept falls with them on every such path, so the never-seen cell is
    fitted as zero (one log, or the logs a kept interaction joins, saw every action any
    log saw). "none": the intercept can rise without end, or is not determined by the
    cells that remain. Decided in rational arithmetic; no fit is run.
    """
    k = n_witnesses(counts)
    pairs = tuple(tuple(p) for p in pairs)
    empty = _empty(counts, k)
    falls = 0 in _boundary_cells(k, pairs, empty, "empty")
    rises = 0 in _boundary_cells(k, pairs, empty, "rising")
    if rises:
        return "none"
    if falls:
        return "zero"
    return "finite" if _face(k, pairs, counts)[2] else "none"


def boundary_cells(counts, pairs: ll.Pairs) -> tuple[int, ...]:
    """The empty observed cells the model `pairs` can only fit as exactly zero.

    Cells are history indices (1 .. 2**K - 1). Empty means the MLE exists. `counts[0]`,
    the cell no witness saw, is not read.
    """
    k = n_witnesses(counts)
    if 1 + k + len(pairs) > 2**k - 1:
        raise ValueError(f"{len(pairs)} interactions are not identifiable with K={k}")
    return _boundary_cells(k, tuple(tuple(p) for p in pairs), _empty(counts, k))


def mle_exists(counts, pairs: ll.Pairs) -> bool:
    """True iff the conditional log-linear fit of `pairs` to `counts` has a finite MLE."""
    return not boundary_cells(counts, pairs)


def boundary_models(counts) -> list[ll.Pairs]:
    """The models of `model_space` whose MLE does not exist on `counts`, in its order."""
    return [m for m in ll.model_space(n_witnesses(counts)) if not mle_exists(counts, m)]


def best_bic_interior(counts: np.ndarray) -> Estimate:
    """`ll_bic` restricted to the models whose MLE exists. Opt-in; post hoc (D145).

    Kept as the record of a dead end; `best_bic_extended` is the rule to use. On the
    boundary table of D121 this picks independence at BIC 1091 where the boundary model
    W1:W2 has 54, and gives 726 where the extended fit gives 823.5.

    `ll_bic` ranks every model whose IRLS happened to stop inside the step cap, which on
    a table with empty cells is the BLAS kernel's choice. This ranks the models whose
    maximum exists, which is the table's. A boundary model is not fitted at all and is
    named in `detail["boundary_models"]`. With no model left there is no estimate: the
    point is infinite and the interval is `[n, inf)`.

    What it gives up: a boundary model can be the right one (two logs that never
    disagree make every model without their interaction wrong and the model with it a
    boundary fit), and then this estimator picks a wrong model that it can fit. It is a
    rule that is the same on every machine, not a better estimator; its coverage was not
    measured in any registered study.
    """
    counts = np.asarray(counts)
    k = n_witnesses(counts)
    n = ll.observed_total(counts)
    space = ll.model_space(k)
    out = [m for m in space if not mle_exists(counts, m)]
    extra = {"boundary_models": [[list(p) for p in m] for m in out]}
    fits = [ll.fit_conditional(counts, m) for m in space if m not in out]
    fits = [f for f in fits if f.converged]
    if n == 0 or not fits:
        return Estimate(
            "ll_bic_interior",
            n,
            float("inf"),
            float(n),
            float("inf"),
            {"pairs": [], "unbounded": True, **extra},
        )
    best = min(fits, key=lambda f: f.bic)
    return ll._single(counts, best.pairs, "ll_bic_interior", {"bic": best.bic, **extra})


def _columns(k: int, pairs: ll.Pairs, cells: list[int]) -> list[int]:
    """Independent columns of the design on `cells`: the pivots of its exact rref."""
    rows = [[Fraction(float(v)) for v in r] for r in ll.design(k, pairs, cells)]
    return _rref(rows)[1] if rows else []


def _face(k: int, pairs: ll.Pairs, counts) -> tuple[list[int], list[int], bool]:
    """The observed cells the extended MLE keeps, independent design columns on them,
    and whether the intercept is in the row space there. All three exact."""
    out = set(boundary_cells(counts, pairs))
    keep = [h for h in range(1, 2**k) if h not in out]
    cols = _columns(k, pairs, keep)
    estimable = bool(keep) and cols == _columns(k, pairs, [*keep, 0])
    return keep, cols, estimable


class _FaceProfile(ll.Profile):
    """`Profile` on the cells the extended MLE keeps, with a full-rank design.

    At N > n the never-seen cell is positive and the cells kept are those that are not
    boundary cells of that table. At N = n it is empty; if the model's status is "zero"
    it is then a boundary cell itself, and the fit is the conditional one with it left out.
    """

    def __init__(self, counts: np.ndarray, pairs: ll.Pairs, status: str):
        super().__init__(counts, pairs)
        k = self.k
        out = set(_boundary_cells(k, pairs, _empty(counts, k), "positive"))
        cells = [0, *(h for h in range(1, 2**k) if h not in out)]
        self.y = np.asarray(counts, dtype=float)[cells].copy()
        self.x = ll.design(k, pairs, cells)[:, _columns(k, pairs, cells)]
        self._at_n: float | None = None
        if status == "zero":
            keep, cols, _ = _face(k, pairs, counts)
            y = np.asarray(counts, dtype=float)[keep]
            fit = ll.fit_poisson(ll.design(k, pairs, keep)[:, cols], y)
            if not fit.converged:
                raise ll.ConvergenceError("IRLS did not converge on the conditional face")
            self._at_n = math.lgamma(self.n + 1) + float(np.sum(ll._xlogy(y, fit.mu / self.n)))

    def __call__(self, big_n: float) -> float:
        if big_n == self.n and self._at_n is not None:
            return self._at_n
        return super().__call__(big_n)


def best_bic_extended(counts: np.ndarray, charge: str = "coefficients") -> Estimate:
    """`ll_bic` with boundary models fitted as extended MLEs. Opt-in; post hoc (D145).

    For each model the boundary cells are found exactly and dropped (the extended MLE
    fits them as zero, and an empty cell fitted as zero adds nothing to the likelihood);
    the model is fitted to the cells that remain with an exactly chosen full-rank subset
    of its columns. That fit has a finite maximum, so IRLS stops because it converged
    and not because of a step cap. What the model says of the never-seen cell is
    `hidden_count_status`, also exact: a finite count exp(intercept); zero, and then the
    point is the observed count; or nothing, and then the model is listed in
    `detail["no_hidden_count"]` and cannot be chosen, on any machine.

    BIC charges a model every coefficient it has, as `ll_bic` does, including those the
    data send to infinity: the criterion is `ll_bic`'s and only the fit is replaced. On
    a table with no boundary model the two estimators are the same computation.
    `charge="rank"` charges the rank of the design on the remaining cells instead, the
    dimension of what was fitted (Fienberg & Rinaldo 2012). It is kept because it was
    tried and is worse on study 5's tables: a boundary model becomes cheap, and the cheap
    ones there are those that fit the never-seen cell as zero (D145 has the counts).
    BICs are compared rounded to 1e-6 and ties go to the earlier model of `model_space`,
    so that a tie is not broken by rounding noise.

    The profile interval is on the reduced table (`_FaceProfile`). It treats the model
    as chosen in advance, as `ll_bic` does. Coverage was not measured in any registered
    study.
    """
    if charge not in ("coefficients", "rank"):
        raise ValueError(f"charge must be 'coefficients' or 'rank', not {charge!r}")
    counts = np.asarray(counts)
    k = n_witnesses(counts)
    n = ll.observed_total(counts)
    y = np.asarray(counts[1:], dtype=float)
    ranked = []
    boundary, nothing, failed = [], [], []
    for order, m in enumerate(ll.model_space(k)):
        keep, cols, _ = _face(k, m, counts)
        if len(keep) < 2**k - 1:
            boundary.append([list(p) for p in m])
        status = hidden_count_status(counts, m) if keep else "none"
        if status == "none":
            nothing.append([list(p) for p in m])
            continue
        fit = ll.fit_poisson(ll.design(k, m, keep)[:, cols], y[[h - 1 for h in keep]])
        if not fit.converged:
            failed.append([list(p) for p in m])
            continue
        dim = len(cols) if charge == "rank" else 1 + k + len(m)
        bic = -2 * fit.loglik + dim * math.log(max(n, 1))
        z0 = 0.0 if status == "zero" else (math.exp(fit.beta[0]) if fit.beta[0] < 700 else math.inf)
        ranked.append((round(bic, 6), order, m, status, z0, bic))
    extra = {"boundary_models": boundary, "no_hidden_count": nothing, "nonconverged_models": failed}
    name = "ll_bic_extended"
    if n == 0 or not ranked:
        detail = {"pairs": [], "unbounded": True, **extra}
        return Estimate(name, n, math.inf, float(n), math.inf, detail)
    _, _, pairs, status, z0, bic = min(ranked)
    detail = {
        "pairs": [list(p) for p in pairs],
        "z0": z0,
        "bic": bic,
        "hidden_count_status": status,
        **extra,
    }
    if not math.isfinite(z0) or n + z0 > ll.CAP_RATIO * max(n, 1):
        return Estimate(name, n, math.inf, float(n), math.inf, {**detail, "unbounded": True})
    try:
        prof = _FaceProfile(counts, pairs, status)
        mle, mle_ll = prof.maximise(n + z0)
        lo, hi = prof.interval(mle, mle_ll)
    except (ll.ConvergenceError, FloatingPointError):
        return Estimate(name, n, math.inf, float(n), math.inf, {**detail, "nonconverged": True})
    return Estimate(name, n, n + z0, lo, hi, detail)
