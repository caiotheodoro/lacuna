#!/usr/bin/env python3
"""Other two-list intervals under the model, every table listed: do they reach nominal?

Post hoc; D201. Not registered, no criterion, written knowing every result, and no
verdict depends on it. Nothing registered, sealed or frozen is edited, and no estimator
is added to the library: the intervals below live in this script and nowhere else.
`artifacts/study5/confirm.json`, `artifacts/sim_coverage.json` and D183's record are
read; the output is `artifacts/robustness/two-list-alt-intervals.json`.

The item it works on. `docs/SIM-FINDINGS.md` point 5 found the two-list profile interval
(`anchor_g1`) under nominal where its own assumption holds, and left open whether "a
mid-p or Bayesian 2-list interval fixes it". D183 showed by listing every table that the
interval, not the scenario, is short, and tried no other. This script tries others, the
same way: under the model a table is one multinomial draw given the true count and the
two capture rates, so for each interval the probabilities of the tables on which it
holds the true count can be added up. That is the coverage, with no Monte Carlo error.

The intervals, all of the count N from a table (a: first list only, b: second only, m:
both; n1 = a + m, n2 = b + m, n = a + b + m):

- `profile`: the library's, as D183 lists it (`anchor_g1`, and `ll_sa_hom` at dispersion
  1). Not recomputed here except to check: the row is D183's.
- `profile_scaled`: the same with its cutoff multiplied by a fixed dispersion `phi`
  above 1, on tables the model draws with no overdispersion at all. This is "dispersion
  scaling" in the only sense the model allows: a wider cutoff used as a patch.
- `hyper_exact`: given the two list sizes the overlap m is hypergeometric and its
  distribution depends on N alone. The interval holds every N at which neither tail
  probability of the observed m is under 0.025. Conditionally on the list sizes, and so
  unconditionally, it covers at least 0.95 for every N and every pair of rates: that is
  a theorem (a test inverted), and the listing is a check of the code against it.
- `hyper_midp`: the same with half the probability of the observed m taken off each
  tail (Lancaster's mid-p). Narrower than `hyper_exact` and with no guarantee.
- `bayes_uniform`, `bayes_jeffreys`: the equal-tailed 95% interval of the posterior of N
  with the two rates integrated out under a Beta(1, 1) or Beta(1/2, 1/2) prior each and
  a prior on N proportional to 1/N, over n to the library's cap (20 n). The cap makes
  the support depend on the table; it is the library's own rule for "no idea".

With no action in both lists `hyper_exact` and `hyper_midp` have no upper end, as the
library's intervals have none. The Bayesian ones always have one: the prior supplies it.

Parts of the artifact:
1. `scenarios`: the simulator's scenarios in which the env diff is independent of the
   rest (D183's part 4), every interval, and the floor.
2. `study5`: the model's world at study 5's rates (D183's part 1), the same.
3. `dispersion`: `profile_scaled` over a grid of `phi` in those worlds, and the smallest
   `phi` of the grid at which each reaches nominal.
4. `curve`, `grid`: D183's parts 2 and 3 (its counts and rates, chosen by D183's author)
   beside the profile's rows read from D183's record. The grid has every interval; the
   curve has the two conditional ones and not the Bayesian.
5. `draws`: each scenario drawn from `sim.Scenario.sample` at a seed of this script's.
   Every interval is computed in full on every table (ends found by bisection, the
   posterior summed over its whole range), so the share covered checks the listing,
   and the ends give what the listing cannot: how wide each interval is and how far
   its lower end sits above the union count. The profile's ends are
   `bounds.anchor_bounds`' own. The check is whole for the two conditional intervals,
   whose listing never finds an end. It is partial for the Bayesian ones: both paths
   use `_log_posterior`, and the listing calls `bayes_interval` on the tables its
   window cannot settle (`tables_summed_to_the_cap`). The test file holds
   `_log_posterior` to a numerical integral of the likelihood instead.

What it does not do. It changes no estimator, table or verdict, and does not make any of
these intervals the reported one: `anchor_g1` is what the library computes. It says
nothing about any run, episode or log, and nothing about lists that depend on each
other (D193 treats those for the profile; none of these intervals is listed there).
The priors are two of many. The dispersion is fixed, not estimated.

    PYTHONPATH=src uv run python scripts/two_list_alt_intervals.py            # writes
    PYTHONPATH=src uv run python scripts/two_list_alt_intervals.py --check    # compares
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_dependence as td  # noqa: E402
import two_list_exact_coverage as tl  # noqa: E402

from lacuna import floor, sim  # noqa: E402
from lacuna.estimators import bounds, loglinear  # noqa: E402

D183 = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
OUT = ROOT / "artifacts" / "robustness" / "two-list-alt-intervals.json"
PAGE = ROOT / "docs" / "TWO-LIST-ALT-INTERVALS.md"
SIM_FINDINGS = ROOT / "docs" / "SIM-FINDINGS.md"
START = "<!-- two-list-alt-intervals:start -->"
END = "<!-- two-list-alt-intervals:end -->"
AFTER = "<!-- two-list-dependence:end -->"  # the block goes after D193's lines
PINNED = (
    *tl.PINNED,
    "src/lacuna/floor.py",
    "scripts/two_list_exact_coverage.py",
    "scripts/two_list_dependence.py",
    "artifacts/robustness/two-list-exact-coverage.json",
)
NOMINAL, BAR = tl.NOMINAL, tl.BAR
ALPHA = 1 - NOMINAL
CONDITIONAL = ("hyper_exact", "hyper_midp")
BAYES = {"bayes_uniform": 1.0, "bayes_jeffreys": 0.5}  # the Beta prior's two parameters
NEW = (*CONDITIONAL, *BAYES)
PROFILE = "profile"
# The design. Chosen by the author of D201 after every result was known.
PHIS = (1.0, 1.05, 1.1, 1.15, 1.2, 1.25, 1.3, 1.4, 1.5, 1.75, 2.0)
DRAW_PHIS = (1.25, 1.5)
DRAW_REPS = 2000
DRAW_SEED = 20261204
DRAW_SLACK = 3  # covered draws that --check lets another machine move (D169)
# A table less likely than this is not listed by the Bayesian intervals; its probability
# is added to `unlisted_mass`, which bounds the error of their rows.
MASS_FLOOR = 1e-13
WINDOW_TOL = 1e-12
CHUNK = 400
DIGITS = tl.DIGITS
SIDES = ("coverage", "ends_below_the_true_count", "starts_above_the_true_count")


class Look:
    """log k! and the two log-gamma tables each Beta prior needs, at whole k."""

    def __init__(self, top: int):
        k = np.arange(top + 3, dtype=float)
        self.top = top
        self.lg = np.array([math.lgamma(v + 1) for v in k])
        self.gb = {b: np.array([math.lgamma(v + b) for v in k]) for b in BAYES.values()}
        self.gab = {b: np.array([math.lgamma(v + 2 * b) for v in k]) for b in BAYES.values()}
        self.logk = np.log(np.maximum(k, 1.0))


def _binom_logpmf(n: int, p: float, look: Look) -> np.ndarray:
    k = np.arange(n + 1)
    return look.lg[n] - look.lg[k] - look.lg[n - k] + k * math.log(p) + (n - k) * math.log1p(-p)


def hyper_pmf(n_true: int, n1: int, look: Look) -> tuple[np.ndarray, np.ndarray]:
    """P(overlap = m | N, n1, n2) for every n2 (rows) and m (columns), and where it is defined."""
    n2 = np.arange(n_true + 1)[:, None]
    m = np.arange(n1 + 1)[None, :]
    ok = (m <= n2) & (n2 - m <= n_true - n1)
    b = np.where(ok, n2 - m, 0)
    logp = (
        look.lg[n1] - look.lg[m] - look.lg[n1 - m]
        + look.lg[n_true - n1] - look.lg[b] - look.lg[n_true - n1 - b]
        - (look.lg[n_true] - look.lg[n2] - look.lg[n_true - n2])
    )  # fmt: skip
    return np.where(ok, np.exp(logp), 0.0), ok


def conditional_verdicts(pmf: np.ndarray) -> dict:
    """For each (n2, m): does each conditional interval hold the true count, and if not, which side.

    `lower` is P(overlap <= m) and `upper` P(overlap >= m) at the true count. A small
    lower tail says the overlap is too small for this count: the interval starts above
    it. A small upper tail: the interval ends below it.
    """
    lower = np.cumsum(pmf, axis=1)
    upper = 1.0 - lower + pmf
    out = {}
    for name, off in (("hyper_exact", 0.0), ("hyper_midp", 0.5)):
        above = lower - off * pmf < ALPHA / 2
        below = upper - off * pmf < ALPHA / 2
        out[name] = (~above & ~below, below, above)
    return out


def _log_posterior(big_n, n, n1, n2, beta: float, look: Look):
    """log of the posterior of N up to a constant: rates integrated out, prior 1/N."""
    return (
        look.lg[big_n] - look.lg[big_n - n]
        + look.gb[beta][big_n - n1] + look.gb[beta][big_n - n2]
        - 2 * look.gab[beta][big_n] - look.logk[big_n]
    )  # fmt: skip


def bayes_verdicts(n_true: int, n1, n2, m, beta: float, look: Look) -> tuple:
    """For tables given as arrays: (covered, ends below, starts above, tables summed to the cap).

    The posterior is over n .. 20 n. It is first summed over a window of 2 N + 1 counts
    from n; where what the window leaves out could exceed `WINDOW_TOL` of the total
    (the last term times the counts left, the terms falling by then) the table is
    summed over the whole range instead.
    """
    n = n1 + n2 - m
    cov = np.zeros(len(n), dtype=bool)
    below = np.zeros(len(n), dtype=bool)
    above = np.zeros(len(n), dtype=bool)
    cap = loglinear.CAP_RATIO * n
    width = 2 * n_true + 1
    full = 0
    for s in range(0, len(n), CHUNK):
        sl = slice(s, s + CHUNK)
        k = np.arange(width)[None, :]
        big = np.minimum(n[sl, None] + k, cap[sl, None])
        inside = n[sl, None] + k <= cap[sl, None]
        lp = _log_posterior(big, n[sl, None], n1[sl, None], n2[sl, None], beta, look)
        top = lp.max(axis=1, keepdims=True)
        w = np.where(inside, np.exp(lp - top), 0.0)
        total = w.sum(axis=1)
        left = np.maximum(cap[sl] - (n[sl] + width - 1), 0)
        fine = (left == 0) | ((w[:, -1] <= w[:, -2]) & (w[:, -1] * left <= WINDOW_TOL * total))
        cum = np.cumsum(w, axis=1) / total[:, None]
        at = n_true - n[sl]  # 0 .. N - n, always inside the window
        rows = np.arange(len(at))
        c_at = cum[rows, at]
        c_before = np.where(at > 0, cum[rows, np.maximum(at - 1, 0)], 0.0)
        for i in np.nonzero(~fine)[0]:
            full += 1
            j = s + int(i)
            lo, hi = bayes_interval(int(n1[j] - m[j]), int(n2[j] - m[j]), int(m[j]), beta, look)
            # Written as the two cumulative sums the vector path compares.
            c_at[i] = 1.0 if n_true >= lo else 0.0
            c_before[i] = 1.0 if n_true > hi else 0.0
        above[sl] = c_at < ALPHA / 2
        below[sl] = c_before >= 1 - ALPHA / 2
        cov[sl] = ~above[sl] & ~below[sl]
    return cov, below, above, full


def exact(n_true: int, p1: float, p2: float, look: Look | None = None, bayes=True) -> dict:
    """Exact coverage of every new interval at one true count and one pair of rates."""
    look = look or Look(loglinear.CAP_RATIO * n_true + 2)
    lb1, lb2 = _binom_logpmf(n_true, p1, look), _binom_logpmf(n_true, p2, look)
    names = NEW if bayes else CONDITIONAL
    acc = {e: {s: [] for s in SIDES} for e in names}
    unlisted, mass, to_cap, listed = [], [], dict.fromkeys(BAYES, 0), 0
    for n1 in range(n_true + 1):
        pmf, ok = hyper_pmf(n_true, n1, look)
        p = pmf * np.exp(lb1[n1] + lb2)[:, None]
        mass.append(float(p.sum()))
        for e, (cov, below, above) in conditional_verdicts(pmf).items():
            for s, mask in zip(SIDES, (cov, below, above), strict=True):
                acc[e][s].append(float(p[mask & ok].sum()))
        if not bayes:
            continue
        keep = ok & (p >= MASS_FLOOR)
        unlisted.append(float(p[ok & ~keep].sum()))
        i2, im = np.nonzero(keep)
        if not len(i2):
            continue
        listed += len(i2)
        pk = p[i2, im]
        for e, beta in BAYES.items():
            cov, below, above, full = bayes_verdicts(
                n_true, np.full(len(i2), n1), i2, im, beta, look
            )
            to_cap[e] += full
            for s, mask in zip(SIDES, (cov, below, above), strict=True):
                acc[e][s].append(float(pk[mask].sum()))
    total = math.fsum(mass)
    res = {"n": n_true, "p_logs": p1, "p_state": p2}
    res["total_mass_error"] = float(f"{abs(total - 1):.1e}")
    for e in names:
        res[e] = {s: round(math.fsum(acc[e][s]), DIGITS) for s in SIDES}
        if e in BAYES:
            res[e]["unlisted_mass"] = float(f"{math.fsum(unlisted):.1e}")
            res[e]["tables_listed"] = listed
            res[e]["tables_summed_to_the_cap"] = to_cap[e]
    return res


# --- the intervals in full, one table at a time (used on the draws and by the tests) ---


def _tails(big_n: int, n1: int, n2: int, m: int, look: Look) -> tuple[float, float, float]:
    """(P(overlap <= m), P(overlap >= m), P(overlap = m)) at the count `big_n`."""
    lo, hi = max(0, n1 + n2 - big_n), min(n1, n2)
    k = np.arange(lo, hi + 1)
    logp = (
        look.lg[n1] - look.lg[k] - look.lg[n1 - k]
        + look.lg[big_n - n1] - look.lg[n2 - k] - look.lg[big_n - n1 - n2 + k]
        - (look.lg[big_n] - look.lg[n2] - look.lg[big_n - n2])
    )  # fmt: skip
    p = np.exp(logp)
    return float(p[: m - lo + 1].sum()), float(p[m - lo :].sum()), float(p[m - lo])


def hyper_interval(a: int, b: int, m: int, mid: bool, look: Look) -> tuple[int, float]:
    """The conditional interval's two ends, by bisection; no upper end past the library's cap."""
    n1, n2, n = a + m, b + m, a + b + m
    cap = loglinear.CAP_RATIO * max(n, 1)
    off = 0.5 if mid else 0.0

    def low_ok(x: int) -> bool:  # rises with x
        lower, _, at = _tails(x, n1, n2, m, look)
        return lower - off * at >= ALPHA / 2

    def high_ok(x: int) -> bool:  # falls with x
        _, upper, at = _tails(x, n1, n2, m, look)
        return upper - off * at >= ALPHA / 2

    if low_ok(n):
        lo = n
    elif not low_ok(cap):
        lo = cap
    else:
        x0, x1 = n, cap  # low_ok false at x0, true at x1
        while x1 - x0 > 1:
            mid_x = (x0 + x1) // 2
            x0, x1 = (x0, mid_x) if low_ok(mid_x) else (mid_x, x1)
        lo = x1
    if m == 0 or high_ok(cap):
        return lo, math.inf
    x0, x1 = n, cap  # high_ok true at x0, false at x1
    while x1 - x0 > 1:
        mid_x = (x0 + x1) // 2
        x0, x1 = (mid_x, x1) if high_ok(mid_x) else (x0, mid_x)
    return lo, float(x0)


def bayes_interval(a: int, b: int, m: int, beta: float, look: Look) -> tuple[int, float]:
    """The posterior's 0.025 and 0.975 quantiles, the whole range n .. 20 n summed."""
    n1, n2, n = a + m, b + m, a + b + m
    big = np.arange(n, loglinear.CAP_RATIO * max(n, 1) + 1)
    lp = _log_posterior(big, n, n1, n2, beta, look)
    w = np.exp(lp - lp.max())
    cum = np.cumsum(w) / w.sum()
    lo = int(big[np.searchsorted(cum, ALPHA / 2, side="left")])
    hi = int(big[min(np.searchsorted(cum, 1 - ALPHA / 2, side="left"), len(big) - 1)])
    return lo, float(hi)


def intervals(a: int, b: int, m: int, look: Look) -> dict[str, tuple[float, float]]:
    """Every interval of this script on one table, and the library's."""
    t = np.zeros(8, dtype=np.int64)
    t[3], t[4], t[7] = a, b, m
    e = bounds.anchor_bounds(t, 1.0)
    out = {PROFILE: (e.lo, e.hi)}
    for phi in DRAW_PHIS:
        s = tl.library_interval(a, b, m, phi)
        out[f"profile_scaled_{phi}"] = (s.lo, s.hi)
    out["hyper_exact"] = hyper_interval(a, b, m, False, look)
    out["hyper_midp"] = hyper_interval(a, b, m, True, look)
    for name, beta in BAYES.items():
        out[name] = bayes_interval(a, b, m, beta, look)
    return out


def draws(rows: list[dict], say=lambda *_: None, reps: int = DRAW_REPS) -> dict:
    """Each scenario drawn again; every interval in full on every table."""
    out = []
    for i, r in enumerate(rows):
        s = sim.SCENARIOS[r["scenario"]]
        n_true = s.n_actions
        look = Look(loglinear.CAP_RATIO * n_true + 2)
        rng = np.random.default_rng([DRAW_SEED, i])
        got: dict[str, dict[str, list]] = {}
        unions = []
        for _ in range(reps):
            t = tl._collapse(s.sample(rng), s.k)
            a, b, m = int(t[3] + t[1] + t[2]), int(t[4]), int(t[5] + t[6] + t[7])
            unions.append(a + b + m)
            for name, (lo, hi) in intervals(a, b, m, look).items():
                g = got.setdefault(name, {"cov": [], "lo": [], "hi": []})
                g["cov"].append(lo <= n_true <= hi)
                g["lo"].append(lo)
                g["hi"].append(hi)
        block = {"scenario": r["scenario"], "n": n_true, "mean_union_count": _mean(unions)}
        for name, g in got.items():
            covered = int(sum(g["cov"]))
            share = covered / reps
            mcse = math.sqrt(max(share * (1 - share), 1e-12) / reps)
            finite = [(lo, hi) for lo, hi in zip(g["lo"], g["hi"], strict=True) if hi < math.inf]
            row = {
                "covered": covered,
                "coverage": round(share, 4),
                "mcse": round(mcse, 4),
                "no_upper_end": reps - len(finite),
                "mean_lower_end": _mean(g["lo"]),
                "mean_lower_end_above_the_union_count": _mean(
                    [lo - u for lo, u in zip(g["lo"], unions, strict=True)]
                ),
                "lower_end_is_the_union_count": int(
                    sum(lo <= u for lo, u in zip(g["lo"], unions, strict=True))
                ),
                "mean_upper_end_where_there_is_one": _mean([hi for _, hi in finite]),
                "mean_width_where_there_is_an_upper_end": _mean([hi - lo for lo, hi in finite]),
            }
            ex = _exact_of(r, name)
            if ex is not None:
                row["exact"] = ex
                row["drawn_minus_exact_in_mcse"] = round((share - ex) / mcse, 2)
            block[name] = row
        out.append(block)
        say(f"  {r['scenario']}")
    return {"reps": reps, "seed": DRAW_SEED, "slack": DRAW_SLACK, "rows": out}


def _mean(xs) -> float | None:
    return round(float(np.mean(xs)), 3) if len(xs) else None


def _exact_of(r: dict, name: str) -> float | None:
    if name in r:
        return r[name]["coverage"]
    if name.startswith("profile_scaled_"):
        phi = float(name.rsplit("_", 1)[1])
        hit = [x for x in r["dispersion"] if x["phi"] == phi]
        return hit[0]["coverage"] if hit else None
    return None


# --- the worlds ------------------------------------------------------------------


def world(n: int, p1: float, p2: float, profile: dict) -> dict:
    """One world: D183's profile row, the new intervals, the dispersion grid, the floor."""
    c = td.cells(p1, p2, 1.0)
    new = exact(n, p1, p2)
    out = {"n": n, "p_logs": p1, "p_state": p2, "total_mass_error": new["total_mass_error"]}
    out[PROFILE] = {s: profile[s] for s in SIDES}
    out |= {e: new[e] for e in NEW}
    grid = []
    for phi in PHIS:
        got = tl.exact(n, p1, p2, phi)["ll_sa_hom"]
        grid.append({"phi": phi} | {s: got[s] for s in SIDES})
    if any(abs(grid[0][s] - profile[s]) > tl.CHECK_TOL for s in SIDES):
        raise SystemExit(f"n = {n}: the profile at dispersion 1 is not D183's row")
    out["dispersion"] = grid
    reach = [g["phi"] for g in grid if g["coverage"] >= NOMINAL]
    out["smallest_phi_of_the_grid_at_nominal"] = reach[0] if reach else None
    out |= td._floor_rows(n, c)
    out["against_union_bound"] = {
        e: floor.against_union_bound(out[e], out["union_bound"], NOMINAL) for e in (PROFILE, *NEW)
    }
    return out


def _tally(rows: list[dict], names) -> dict:
    out = {}
    for e in names:
        cov = [r[e]["coverage"] for r in rows]
        low = min(rows, key=lambda r: r[e]["coverage"])
        out[e] = {
            "cells": len(rows),
            "min": min(cov),
            "min_at": {k: low[k] for k in ("n", "p_logs", "p_state")},
            "max": max(cov),
            "below_nominal": sum(v < NOMINAL for v in cov),
            "below_the_bar": sum(v < BAR for v in cov),
            "more_mass_below_than_above": sum(
                r[e]["ends_below_the_true_count"] > r[e]["starts_above_the_true_count"]
                for r in rows
            ),
        }
    return out


def _design(rows: list[dict], say, label: str, bayes: bool) -> list[dict]:
    """D183's curve or grid: its profile rows beside the intervals listed here."""
    out = []
    look = Look(loglinear.CAP_RATIO * max(r["n"] for r in rows) + 2)
    for i, r in enumerate(rows):
        got = exact(r["n"], r["p_logs"], r["p_state"], look, bayes=bayes)
        row = {k: r[k] for k in ("n", "p_logs", "p_state")}
        row[PROFILE] = {s: r["anchor_g1"][s] for s in SIDES}
        row |= {e: got[e] for e in (NEW if bayes else CONDITIONAL)}
        out.append(row)
        if bayes and i % 25 == 24:
            say(f"  {label}: {i + 1} of {len(rows)}")
    say(f"  {label}")
    return out


def build(progress=None) -> dict:
    say = progress or (lambda *_: None)
    d183 = json.loads(D183.read_text())
    scenarios = []
    for r in d183["sim_anchor"]:
        if not r["independent"]:
            continue
        w = world(r["n"], r["p_rest"], r["p_env"], r["exact"])
        scenarios.append({"scenario": r["scenario"]} | w)
        say(f"  {r['scenario']}")
    s5 = d183["study5"]
    wd = s5["world"]
    study5 = world(wd["n"], wd["p_logs"], wd["p_state"], s5["exact"]["phi_1"]["anchor_g1"])
    say("  study 5's world")
    curve = _design(d183["curve"]["rows"], say, "the curve", bayes=False)
    grid = _design(d183["grid"]["rows"], say, "the grid", bayes=True)
    every = [*scenarios, study5]
    names = (PROFILE, *NEW)
    return {
        "note": (
            "Post hoc (D201): not registered, no criterion, no verdict depends on it, no "
            "estimator added or changed. Exact coverage of other two-list intervals when "
            "the two-list model is true, by listing every table; then seeded draws for "
            "their widths. Says nothing about any run, episode or log."
        ),
        "nominal": NOMINAL,
        "bar": BAR,
        "pinned": {p: tl.sha256(ROOT / p) for p in PINNED},
        "mass_floor": MASS_FLOOR,
        "window_tol": WINDOW_TOL,
        "priors": {
            e: f"each rate Beta({b:g}, {b:g}); N proportional to 1/N on n .. "
            f"{loglinear.CAP_RATIO} n"
            for e, b in BAYES.items()
        },
        "scenarios": scenarios,
        "study5": study5,
        "summary": {
            "worlds": len(every),
            "below_nominal": {e: sum(r[e]["coverage"] < NOMINAL for r in every) for e in names},
            "below_the_bar": {e: sum(r[e]["coverage"] < BAR for r in every) for e in names},
            "lowest": {
                e: min(
                    (
                        {
                            "where": r.get("scenario", "study 5's rates"),
                            "coverage": r[e]["coverage"],
                        }
                        for r in every
                    ),
                    key=lambda x: x["coverage"],
                )
                for e in names
            },
            "against_union_bound": {
                e: sorted({r["against_union_bound"][e] for r in every}) for e in names
            },
            "largest_smallest_phi_at_nominal": (
                None
                if any(r["smallest_phi_of_the_grid_at_nominal"] is None for r in every)
                else max(r["smallest_phi_of_the_grid_at_nominal"] for r in every)
            ),
        },
        "curve": {
            "p_logs": d183["curve"]["p_logs"],
            "p_state": d183["curve"]["p_state"],
            "summary": _tally(curve, (PROFILE, *CONDITIONAL)),
            "rows": curve,
        },
        "grid": {
            "summary": _tally(grid, names),
            "rows": grid,
        },
        "draws": draws(scenarios, say),
    }


# --- the page --------------------------------------------------------------------

LABEL = {
    PROFILE: "`profile` (`anchor_g1`)",
    "hyper_exact": "`hyper_exact`",
    "hyper_midp": "`hyper_midp`",
    "bayes_uniform": "`bayes_uniform`",
    "bayes_jeffreys": "`bayes_jeffreys`",
}


def _f(x: float | None, d: int = 4) -> str:
    return "none" if x is None else f"{x:.{d}f}"


def _where(r: dict) -> str:
    return r.get("scenario", "study 5's rates")


def _three(v: dict) -> str:
    return (
        f"{_f(v['coverage'])} ({_f(v['ends_below_the_true_count'])} / "
        f"{_f(v['starts_above_the_true_count'])})"
    )


def _count(k: int, of: int) -> str:
    return f"{k} of the {of}"


def _verdict_words(d: dict) -> list[str]:
    """What the listing says of each interval, in words chosen by the counts."""
    s = d["summary"]
    w = s["worlds"]
    g, c = d["grid"]["summary"], d["curve"]["summary"]
    out = []
    for e in (PROFILE, *NEW):
        line = (
            f"- {LABEL[e]}: under nominal in {_count(s['below_nominal'][e], w)} worlds of parts 1 "
            f"and 2 (lowest {_f(s['lowest'][e]['coverage'])}, at {s['lowest'][e]['where']}); "
            f"in {_count(g[e]['below_nominal'], g[e]['cells'])} cells of the grid "
            f"(lowest {_f(g[e]['min'])})"
        )
        if e in c:
            line += (
                f"; at {_count(c[e]['below_nominal'], c[e]['cells'])} counts of the curve "
                f"(lowest {_f(c[e]['min'])})"
            )
        out.append(line + ".")
    return out


def _all_clear(d: dict, e: str) -> bool:
    parts = [d["summary"]["below_nominal"][e], d["grid"]["summary"][e]["below_nominal"]]
    if e in d["curve"]["summary"]:
        parts.append(d["curve"]["summary"][e]["below_nominal"])
    return not any(parts)


def answer(d: dict) -> list[str]:
    """The answer to the open item, as the record gives it."""
    s = d["summary"]
    w = s["worlds"]
    if s["below_nominal"][PROFILE] != w:
        raise SystemExit("the profile is no longer under nominal in every world: rewrite `answer`")
    if not _all_clear(d, "hyper_exact"):
        raise SystemExit("`hyper_exact` is under nominal somewhere: the code is wrong")
    out = [
        f"The profile interval is under nominal in {_count(s['below_nominal'][PROFILE], w)} "
        "worlds listed here, as D183 found. That result is not changed by anything below: "
        "`anchor_g1` is what the library computes, and it is short.",
        "`hyper_exact` is at or above nominal in every world, cell and count listed. It must "
        "be: it is a test inverted, and the listing checks the code against the theorem.",
    ]
    for e in ("hyper_midp", *BAYES):
        if _all_clear(d, e):
            out.append(
                f"{LABEL[e]} is at or above nominal in every world, cell and count listed for it. "
                "Nothing guarantees that outside the list."
            )
        else:
            g = d["grid"]["summary"][e]
            bits = [
                f"{_count(s['below_nominal'][e], w)} worlds of parts 1 and 2",
                f"{_count(g['below_nominal'], g['cells'])} cells of the grid",
            ]
            if e in d["curve"]["summary"]:
                c = d["curve"]["summary"][e]
                bits.append(f"{_count(c['below_nominal'], c['cells'])} counts of the curve")
            low = min(
                [s["lowest"][e]["coverage"], g["min"]]
                + ([d["curve"]["summary"][e]["min"]] if e in d["curve"]["summary"] else [])
            )
            out.append(
                f"{LABEL[e]} is under nominal in {', '.join(bits)}; its lowest figure anywhere "
                f"listed is {_f(low)}. It does not fix the interval everywhere."
            )
    phi = s["largest_smallest_phi_at_nominal"]
    out.append(
        "Scaling the profile's cutoff reaches nominal in every world of parts 1 and 2 at "
        f"`phi` = {phi} of the grid tried, and the `phi` needed differs by world (part 3)."
        if phi is not None
        else "Scaling the profile's cutoff does not reach nominal in every world of parts 1 "
        "and 2 at any `phi` of the grid tried (part 3)."
    )
    return out


def _draw_row(b: dict, name: str) -> str:
    r = b[name]
    ex = "not listed | "
    if "exact" in r:
        ex = f"{_f(r['exact'])} | {r['drawn_minus_exact_in_mcse']:+.2f}"
    return (
        f"| {b['scenario']} | `{name}` | {_f(r['coverage'], 3)} ± {_f(r['mcse'], 3)} | {ex} | "
        f"{_f(r['mean_lower_end'], 1)} | {_f(r['mean_lower_end_above_the_union_count'], 2)} | "
        f"{r['lower_end_is_the_union_count']} | "
        f"{_f(r['mean_upper_end_where_there_is_one'], 1)} | "
        f"{_f(r['mean_width_where_there_is_an_upper_end'], 1)} | {r['no_upper_end']} |"
    )


def page(d: dict) -> str:
    every = [*d["scenarios"], d["study5"]]
    names = (PROFILE, *NEW)
    dr = d["draws"]
    lines = [
        "# Other two-list intervals, every table listed (D201, post hoc)",
        "",
        "Generated by `scripts/two_list_alt_intervals.py` from "
        "`artifacts/robustness/two-list-alt-intervals.json`; do not edit. "
        "`make two-list-alt-intervals-check` makes the record again and compares.",
        "",
        "Post hoc: not registered, no criterion, written knowing every result. No verdict, "
        "table or estimator is changed, and none of these intervals is in the library.",
        "",
        "## The question",
        "",
        "`docs/SIM-FINDINGS.md` point 5 left open whether a mid-p or Bayesian two-list "
        "interval fixes the profile interval's shortfall where its own assumption holds. "
        "`docs/TWO-LIST-EXACT-COVERAGE.md` (D183) showed the shortfall with every table "
        "listed and tried no other interval. This page tries four, and a wider cutoff, in "
        "the same worlds and the same way. Under the model there is nothing to simulate: "
        "the coverage of an interval is a sum of table probabilities.",
        "",
        "- `profile`: the library's interval (`anchor_g1`; `ll_sa_hom` at dispersion 1). "
        "Its rows are D183's.",
        "- `hyper_exact`: every count at which neither tail probability of the observed "
        "overlap, hypergeometric given the two list sizes, is under 0.025.",
        "- `hyper_midp`: the same with half the probability of the observed overlap taken "
        "off each tail.",
    ]
    lines += [f"- `{e}`: equal-tailed 95% posterior interval; {p}." for e, p in d["priors"].items()]
    lines += ["", "## The answer", ""]
    lines += [f"- {x}" for x in answer(d)]
    lines += [
        "- None of them is adopted. Each buys its coverage with width (part 5), and the "
        "open item's trigger stands: it is the owner's to choose an interval before "
        "`anchor_g1` is the reported lower end in any claim.",
        "",
        "## 1 and 2. The simulator's independent scenarios, and study 5's rates",
        "",
        "Coverage, then in brackets the probability that the interval ends below the true "
        "count and that it starts above it. Nominal is 0.95.",
        "",
        "| world | N | " + " | ".join(LABEL[e] for e in names) + " |",
        "|---|---|" + "---|" * len(names),
    ]
    for r in every:
        lines.append(
            f"| {_where(r)} | {r['n']} | " + " | ".join(_three(r[e]) for e in names) + " |"
        )
    lines += ["", "In counts, with D183's grid and curve (part 4):", ""]
    lines += _verdict_words(d)
    lines += [
        "",
        "The floor in the same worlds, and `lacuna.floor`'s reading of each interval "
        "against `union_bound` ([n, no upper end), which covers with probability 1 here "
        "because the union of two lists never exceeds the true count):",
        "",
        "| world | `trust_trace` covers | `union_count` covers | `union_bound` covers | "
        + " | ".join(LABEL[e] for e in names)
        + " |",
        "|---|---|---|---|" + "---|" * len(names),
    ]
    for r in every:
        lines.append(
            f"| {_where(r)} | {_f(r['trust_trace']['coverage'])} | "
            f"{_f(r['union_count']['coverage'])} | {_f(r['union_bound']['coverage'])} | "
            + " | ".join(r["against_union_bound"][e] for e in names)
            + " |"
        )
    lines += [
        "",
        f'By that rule the profile "{floor.LOSES}" where it is under nominal: the floor '
        "covers and it does not. The rule compares coverage only. `union_bound` has no "
        "upper end, and an interval that covers at nominal and has one says more than the "
        "floor; one that does not cover at nominal is not shown to.",
        "",
        "## 3. A wider cutoff (dispersion scaling) on tables with no overdispersion",
        "",
        "The profile's cutoff multiplied by `phi`, on the model's own tables. The model has "
        "no overdispersion, so this is a patch and not a correction for anything in the "
        "data. Coverage at each `phi`:",
        "",
        "| world | " + " | ".join(f"{p:g}" for p in PHIS) + " | smallest at nominal |",
        "|---|" + "---|" * (len(PHIS) + 1),
    ]
    for r in every:
        lines.append(
            f"| {_where(r)} | "
            + " | ".join(_f(g["coverage"]) for g in r["dispersion"])
            + f" | {r['smallest_phi_of_the_grid_at_nominal']} |"
        )
    need = sorted({r["smallest_phi_of_the_grid_at_nominal"] for r in every}, key=str)
    lines += [
        "",
        f"The smallest `phi` of the grid that reaches nominal is one of {need}, by world: "
        "no one factor is right for all. A factor large enough for the worst world "
        "over-covers the others, and a session-estimated dispersion (floored at 1) is not "
        "listed here.",
        "",
        "## 4. D183's grid and curve",
        "",
        "The grid is D183's 125 cells (counts 25 to 400, rates chosen by its author); the "
        "curve is study 5's rates at 154 true counts. Not this scenario set: a wider look "
        "at whether part 1's answer holds elsewhere.",
        "",
        "| design | interval | cells | lowest | at | highest | under nominal | under 0.90 | "
        "more often ends below than starts above |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for label, part in (("grid", d["grid"]), ("curve", d["curve"])):
        for e, t in part["summary"].items():
            at = t["min_at"]
            lines.append(
                f"| {label} | {LABEL[e]} | {t['cells']} | {_f(t['min'])} | N = {at['n']}, "
                f"{at['p_logs']}, {at['p_state']} | {_f(t['max'])} | {t['below_nominal']} | "
                f"{t['below_the_bar']} | {t['more_mass_below_than_above']} |"
            )
    lines += [
        "",
        "## 5. Seeded draws: the check of the listing, and what coverage costs",
        "",
        f"{dr['reps']} tables of each scenario from `sim.Scenario.sample` (seed {dr['seed']}). "
        "Each interval is computed in full on each table: ends by bisection, the posterior "
        "summed over its whole range. For the two conditional intervals that code shares "
        "nothing with the listing but the log-factorial table. For the two Bayesian ones "
        "it shares the posterior's formula, and the listing itself sums the whole range "
        f"on {_to_cap(d)} table verdicts, so the draws check less there; "
        "`tests/test_two_list_alt_intervals.py` holds the formula to a numerical integral. "
        "The profile's ends are `bounds.anchor_bounds`' own. `profile_scaled_x` is the "
        "profile at `phi` = x. These figures have Monte Carlo error; the listing has none. "
        "Every interval of a scenario is computed on the same tables, so the rows of a "
        "scenario move together and are not separate checks.",
        "",
        "| scenario | interval | drawn ± MCSE | exact | drawn minus exact, in MCSE | "
        "mean lower end | lower end above the union count, mean | draws whose lower end is "
        "the union count | mean upper end | mean width | no upper end |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    worst = 0.0
    for b in dr["rows"]:
        for name in b:
            if isinstance(b[name], dict):
                lines.append(_draw_row(b, name))
                if "exact" in b[name]:
                    worst = max(worst, abs(b[name]["drawn_minus_exact_in_mcse"]))
    lines += [
        "",
        f"The furthest a drawn share sits from its exact figure is {worst:.2f} MCSE. Mean "
        "union count by scenario: "
        + ", ".join(f"{b['scenario']} {b['mean_union_count']}" for b in dr["rows"])
        + " (the true count is "
        + ", ".join(sorted({str(b["n"]) for b in dr["rows"]}))
        + "). Upper ends and widths are means over the draws that have an upper end.",
        "",
        "## What this does not show",
        "",
        "- That any of these intervals should replace `anchor_g1`. None is added to the "
        "library; no table, verdict or sentence of the paper is changed.",
        "- Anything where the two lists depend on each other. `docs/TWO-LIST-DEPENDENCE.md` "
        "(D193) lists the profile there, and no interval that assumes independence is "
        "saved by being exact under it.",
        "- Anything about a run, an episode or a log. Study 5's row is the model's world at "
        "the runs' average rates, not the runs.",
        "- Other priors, a highest-density interval, a score interval, or a dispersion "
        "estimated from sessions.",
        "- More than these worlds. Outside them only `hyper_exact` is known to cover, and "
        "only when the model holds.",
        f"- The Bayesian rows leave out tables less likely than {d['mass_floor']:g} each; the "
        "largest probability left out of a world or cell is "
        + f"{_unlisted(d):.1e}"
        + ", which bounds their error.",
        "",
    ]
    return "\n".join(lines)


def _to_cap(d: dict) -> str:
    """The share of listed tables the Bayesian listing sums to the cap, as words."""
    rows = [*d["scenarios"], d["study5"], *d["grid"]["rows"]]
    full = sum(r[e]["tables_summed_to_the_cap"] for r in rows for e in BAYES)
    listed = sum(r[e]["tables_listed"] for r in rows for e in BAYES)
    return f"{full} of {listed} (both priors, every world and cell)"


def _unlisted(d: dict) -> float:
    rows = [*d["scenarios"], d["study5"], *d["grid"]["rows"]]
    return max(r[e]["unlisted_mass"] for r in rows for e in BAYES)


def sim_findings_note(d: dict) -> str:
    """The lines under point 5 of docs/SIM-FINDINGS.md, from the record."""
    sc = d["scenarios"]
    k = len(sc)

    def rng(e: str) -> str:
        cov = [r[e]["coverage"] for r in sc]
        return f"{_f(min(cov))} to {_f(max(cov))}"

    def under(e: str) -> int:
        return sum(r[e]["coverage"] < NOMINAL for r in sc)

    if under(PROFILE) != k:
        raise SystemExit("the profile is not under nominal in every scenario: rewrite the note")
    new = "; ".join(f"`{e}` {rng(e)} (under nominal in {under(e)})" for e in NEW)
    phis = sorted({r["smallest_phi_of_the_grid_at_nominal"] for r in sc}, key=str)
    g = d["grid"]["summary"]
    grid = "; ".join(f"`{e}` {g[e]['below_nominal']}" for e in (PROFILE, *NEW))
    lines = [
        START,
        "   - **Other intervals tried, post hoc (D201); generated by "
        "`scripts/two_list_alt_intervals.py`, not typed.** The lines above are D183's and "
        "D193's and say what those entries did. In the same "
        f"{k} scenarios, every table listed (`docs/TWO-LIST-ALT-INTERVALS.md`), `anchor_g1` "
        f"covers {rng(PROFILE)}, under nominal in {under(PROFILE)} of the {k}: that stands. "
        f"Four other intervals, none in the library: {new}.",
        "   - `hyper_exact` (the hypergeometric test of the overlap, inverted) cannot cover "
        "under nominal when the model holds. The other three have no such guarantee. On "
        f"D183's grid of {g[PROFILE]['cells']} cells the count under nominal is: {grid}.",
        "   - Multiplying the profile's cutoff by a fixed dispersion on these tables, which "
        f"have none, reaches nominal at a factor that differs by scenario ({phis} of the "
        "grid tried).",
        "   - Each of these is wider than `anchor_g1` (part 5 of the page, seeded draws). "
        "None is adopted, `anchor_g1` is unchanged and still short, and the trigger stands: "
        "the choice of interval is the owner's, before `anchor_g1` is the reported lower "
        "end in any claim.",
        END,
    ]
    return "\n".join(lines)


# --- checks ----------------------------------------------------------------------


def _noted(text: str) -> str | None:
    if START not in text or END not in text:
        return None
    return START + text.split(START, 1)[1].split(END, 1)[0] + END


def _draws_close(a: dict, b: dict) -> bool:
    """Two `draws` blocks: the same design and names, covered counts within the slack."""
    if {k: a[k] for k in ("reps", "seed")} != {k: b[k] for k in ("reps", "seed")}:
        return False
    if len(a["rows"]) != len(b["rows"]):
        return False
    for x, y in zip(a["rows"], b["rows"], strict=True):
        if x.keys() != y.keys() or x["scenario"] != y["scenario"]:
            return False
        for name, v in x.items():
            if isinstance(v, dict) and abs(v["covered"] - y[name]["covered"]) > DRAW_SLACK:
                return False
    return True


def cheap_check(d: dict) -> list[str]:
    """What can be held without listing again: pins, page, the quoted lines, D183's rows,
    and the first scenario listed again."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if tl.sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    if _noted(SIM_FINDINGS.read_text()) != sim_findings_note(d):
        problems.append(f"{SIM_FINDINGS.relative_to(ROOT)}: the generated lines are not current")
    d183 = json.loads(D183.read_text())
    theirs = {r["scenario"]: r["exact"] for r in d183["sim_anchor"] if r["independent"]}
    if [r["scenario"] for r in d["scenarios"]] != list(theirs):
        problems.append("the scenarios are not D183's independent ones")
    for r in d["scenarios"]:
        for s in SIDES:
            if r["scenario"] in theirs and r[PROFILE][s] != theirs[r["scenario"]][s]:
                problems.append(f"{r['scenario']}: the profile's {s} is not D183's")
    first = d["scenarios"][0]
    again = exact(first["n"], first["p_logs"], first["p_state"])
    for e in NEW:
        if not tl._close(again[e], first[e]):
            problems.append(f"{first['scenario']}: {e}, listed again, differs from the artifact")
    return problems


def write_note(d: dict) -> None:
    text = SIM_FINDINGS.read_text()
    note = sim_findings_note(d)
    if _noted(text) is not None:
        text = text.replace(_noted(text), note)
    elif text.count(AFTER) == 1:
        text = text.replace(AFTER, AFTER + "\n" + note)
    else:
        raise SystemExit(f"{SIM_FINDINGS.relative_to(ROOT)}: no place for the lines")
    SIM_FINDINGS.write_text(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="recompute everything and compare")
    ap.add_argument("--quick", action="store_true", help="with --check: what needs no listing")
    ap.add_argument(
        "--page", action="store_true", help="write the page and the lines from the artifact"
    )
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.check and a.quick:
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list other intervals (quick):", "STALE" if problems else "ok")
        return 1 if problems else 0
    if a.page:
        d = json.loads(a.out.read_text())
    else:
        d = build(progress=lambda s: print(s, file=sys.stderr, flush=True))
    if a.check:
        on_file = json.loads(a.out.read_text())
        if not _draws_close(d["draws"], on_file["draws"]):
            raise SystemExit(f"{a.out}: the draws differ by more than the slack")
        rest = {k: v for k, v in d.items() if k != "draws"}
        if not tl._close(rest, {k: v for k, v in on_file.items() if k != "draws"}):
            raise SystemExit(f"{a.out} is not what the listing gives")
        problems = cheap_check(on_file)
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list other intervals:", "STALE" if problems else "matches")
        return 1 if problems else 0
    if not a.page:
        a.out.write_text(json.dumps(d, indent=1) + "\n")
    if a.out == OUT:
        PAGE.write_text(page(d))
        write_note(d)
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
