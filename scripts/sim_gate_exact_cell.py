#!/usr/bin/env python3
"""Whether a log-linear model's fitted missing cell is defined, in exact arithmetic, for
any number of witnesses.

`scripts/sim_gate_indeterminate.py` answers this for three witnesses from a closed form
(a ratio of products of observed cells that is 0/0). No closed form is written for four,
and D196 found that the substitute tried there, a point that moves when the fit's last
digits are moved, does not name the same tables as the closed form on three. This module
is the answer that needs neither a closed form nor a fit.

The model is the one `loglinear.fit_conditional` fits: Poisson counts on the observed
cells, log mean = X beta, the first column of X the intercept, and the missing cell is
exp(intercept). Write P for the cells with a positive count and Z for the cells with a
zero. A direction d with X_P d = 0 and X_Z d <= 0 is a direction of recession: moving
beta along it never lowers the likelihood. The likelihood's supremum is approached along
such directions, and the intercept moves with d[0]. So, over all such d:

  d[0] = 0 for every d            the missing cell is the same number however the
                                  supremum is approached: "defined"
  d[0] <= 0 for every d, < 0 for some    it goes to zero: "zero"
  d[0] >= 0 for every d, > 0 for some    it grows without limit: "inf"
  d[0] > 0 for one d and < 0 for another the data do not say: "0/0"

Each of the two questions (is there a d with d[0] > 0; with d[0] < 0) is whether a vector
lies in the cone spanned by finitely many integer vectors, and by Caratheodory's theorem
that is decided by solving finitely many square linear systems in fractions. Nothing is
rounded and nothing is fitted. The answer depends on which cells are zero and on nothing
else about the table, so it is computed once for each pattern of zeros.

On three witnesses the four words are the closed form's four cases (a positive ratio, 0/x,
x/0, 0/0), and `exhaustive_three` compares them on every pattern of zeros of every model
that has a closed form: 127 patterns with an observation, 7 models. That comparison is
the evidence that this is the same notion; it is run by tests/test_sim_gate_exact_cell.py
and recorded by scripts/sim_gate_owner_package.py.

Nothing here is an estimator and nothing in `src/` is changed.
"""

from __future__ import annotations

from fractions import Fraction
from functools import cache
from itertools import combinations

from lacuna.estimators.loglinear import model_space

DEFINED, ZERO, INF, UNDEFINED = "defined", "zero", "inf", "0/0"


def _bits(h: int, k: int) -> list[int]:
    return [(h >> i) & 1 for i in range(k)]


def design_rows(k: int, pairs) -> list[list[int]]:
    """`loglinear.design` on the observed cells 1 .. 2^k - 1, in integers."""
    out = []
    for h in range(1, 2**k):
        x = _bits(h, k)
        out.append([1, *x, *(x[a] * x[b] for a, b in pairs)])
    return out


def _nullspace(rows: list[list[int]], ncols: int) -> list[list[Fraction]]:
    """A basis of {d : rows d = 0}, by elimination in fractions."""
    m = [[Fraction(v) for v in r] for r in rows]
    pivots: list[int] = []
    r = 0
    for c in range(ncols):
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
    basis = []
    for free in (c for c in range(ncols) if c not in pivots):
        v = [Fraction(0)] * ncols
        v[free] = Fraction(1)
        for i, c in enumerate(pivots):
            v[c] = -m[i][free]
        basis.append(v)
    return basis


def _solve(cols: list[list[Fraction]], target: list[Fraction]) -> list[Fraction] | None:
    """The v with sum_j v[j] * cols[j] = target if the columns are independent and the
    target is in their span; else None."""
    n, m = len(target), len(cols)
    a = [[cols[j][i] for j in range(m)] + [target[i]] for i in range(n)]
    r = 0
    for c in range(m):
        p = next((i for i in range(r, n) if a[i][c] != 0), None)
        if p is None:
            return None  # dependent columns
        a[r], a[p] = a[p], a[r]
        piv = a[r][c]
        a[r] = [v / piv for v in a[r]]
        for i in range(n):
            if i != r and a[i][c] != 0:
                f = a[i][c]
                a[i] = [x - f * y for x, y in zip(a[i], a[r], strict=True)]
        r += 1
    if any(a[i][m] != 0 for i in range(r, n)):
        return None  # not in the span
    return [a[j][m] for j in range(m)]


def in_cone(generators: list[list[Fraction]], target: list[Fraction]) -> bool:
    """Whether `target` is a combination of `generators` with coefficients >= 0.
    Caratheodory: if it is, it is one of an independent subset, where the coefficients
    are unique; every independent subset is tried."""
    if all(v == 0 for v in target):
        return True
    dim = len(target)
    for size in range(1, min(dim, len(generators)) + 1):
        for subset in combinations(generators, size):
            v = _solve(list(subset), target)
            if v is not None and all(c >= 0 for c in v):
                return True
    return False


@cache
def classify_pattern(k: int, pairs: tuple, zero_cells: frozenset) -> str:
    """One of DEFINED, ZERO, INF, UNDEFINED for the model `pairs` on a table of `k`
    witnesses whose observed cells with a zero count are `zero_cells` (cell numbers,
    1 .. 2^k - 1)."""
    rows = design_rows(k, pairs)
    p = len(rows[0])
    pos = [rows[h - 1] for h in range(1, 2**k) if h not in zero_cells]
    zero = [rows[h - 1] for h in sorted(zero_cells)]
    basis = _nullspace(pos, p)  # d = sum_j t[j] * basis[j]
    if not basis:
        return DEFINED
    # In the coordinates t: the cone is {t : A t <= 0}, A's rows the zero cells; d[0] = g.t.
    a = [[sum(Fraction(x) * b[i] for i, x in enumerate(row)) for b in basis] for row in zero]
    g = [b[0] for b in basis]
    # Farkas: no t with A t <= 0 and g.t > 0 exactly when g is in the cone of A's rows.
    up = not in_cone(a, g)
    down = not in_cone(a, [-v for v in g])
    if up and down:
        return UNDEFINED
    if up:
        return INF
    if down:
        return ZERO
    return DEFINED


def classify(table, pairs) -> str:
    """`classify_pattern` for a table of counts (cell 0, the missing one, is not read)."""
    t = [int(c) for c in table]
    k = (len(t)).bit_length() - 1
    if 2**k != len(t):
        raise ValueError("a table of 2^k cells")
    zero = frozenset(h for h in range(1, len(t)) if t[h] == 0)
    return classify_pattern(k, tuple(tuple(sorted(q)) for q in pairs), zero)


def closed_form_word(closed) -> str | None:
    """The word for a value of `sim_gate_indeterminate.closed_form`."""
    if closed is None:
        return None
    if closed == "0/0":
        return UNDEFINED
    if closed == "inf":
        return INF
    return ZERO if closed == 0 else DEFINED


def exhaustive_three(closed_form) -> dict:
    """Every pattern of zeros of a three-witness table with at least one observation,
    under every model of the gate's family: this module's word beside the closed form's
    (a count of 1 stands for any positive count: both depend on the pattern alone)."""
    out = {
        "patterns": 0,
        "models_with_a_closed_form": 0,
        "comparisons": 0,
        "agree": 0,
        "disagreements": [],
        "words": {DEFINED: 0, ZERO: 0, INF: 0, UNDEFINED: 0},
        "independence": {DEFINED: 0, ZERO: 0, INF: 0, UNDEFINED: 0},
    }
    space = model_space(3)
    out["models_with_a_closed_form"] = sum(1 for m in space if m)
    for mask in range(1, 2**7):  # bit h-1 set: cell h is positive
        table = [0] + [1 if mask >> (h - 1) & 1 else 0 for h in range(1, 8)]
        out["patterns"] += 1
        for pairs in space:
            word = classify(table, pairs)
            if not pairs:
                out["independence"][word] += 1
                continue
            want = closed_form_word(closed_form(table, pairs))
            out["comparisons"] += 1
            out["words"][word] += 1
            if word == want:
                out["agree"] += 1
            else:
                out["disagreements"].append(
                    {
                        "table": table,
                        "pairs": [list(q) for q in pairs],
                        "here": word,
                        "closed": want,
                    }
                )
    return out
