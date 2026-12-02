#!/usr/bin/env python3
"""D208's other two-list intervals when the two lists depend on each other.

Post hoc; D214. Not registered, no criterion, written knowing every result, and no
verdict depends on it. Nothing registered, sealed or frozen is edited, and no estimator
is added to the library: the intervals are D208's, imported from
`scripts/two_list_alt_intervals.py`, and live nowhere else. D183's, D193's and D208's
records are read; the output is `artifacts/robustness/two-list-alt-dependence.json`.

The item it works on. D208 tried four other two-list intervals and a wider cutoff where
the profile interval (`anchor_g1`) is short with its model true, and its page says what
it left out: "Anything where the two lists depend on each other". D193 listed the
profile there and no other interval. This script lists D208's intervals in D193's
worlds, the same way: with the true count N and four cell probabilities (seen by
neither list, the first only, the second only, both) a table is one multinomial draw,
whatever makes the cells differ from the product of their margins, so the probabilities
of the tables on which an interval holds the true count can be added up.

What is asked. (a) How much dependence each interval stands before it is under nominal,
and whether the width an interval pays for coverage under the model buys any tolerance
of dependence. (b) Whether a wider cutoff (a fixed dispersion `phi`) does, and at what
`phi`. (c) How each reads against the floor: `union_bound` ([n, no upper end)) covers
with probability 1 in every world here, dependent or not, because the union of two
lists never exceeds the true count.

Parts of the artifact:
1. `ladder`: study 5's two rates held as margins, the odds ratio `psi` between the lists
   moved over a part of D193's grid, at three true counts. Every interval, the grid of
   `phi`, the floor. At the largest count the profile's row must be D193's and, at
   `psi` = 1, every row must be D208's; `cheap_check` holds both.
2. `sim`: the simulator's three scenarios in which the env diff is not independent of
   "trace or proxy" (the ones D183 and D208 left out and D193 listed for the profile).
3. `small`: one small true count, with every interval computed in full (both ends, by
   D208's bisection and the library's own functions) on every table. The ends do not
   depend on the world, so one pass gives, for any cell probabilities, the coverage and
   also what a listing of verdicts cannot: the width, the share of tables with no upper
   end, and how far the lower end sits above the union count. All of it exact. The
   coverage found this way is compared with the listing's, which shares no verdict code
   with it for the two conditional intervals.
4. `draws`: seeded tables at study 5's count for three `psi`, and of the three
   scenarios of part 2 from `sim.Scenario.sample`; every interval in full on each.
   These have Monte Carlo error. They check the listing and give widths at a count too
   large to compute every table's ends.

What it does not do. It changes no estimator, table or verdict and adopts no interval.
It says nothing about any run, episode or log. Dependence is one odds ratio or a
mixture of classes, one action at a time: blocks and bursts (D209) are not here. The
dispersion is fixed, not estimated. The counts, rates, `psi` and `phi` were chosen by
the author of D214 after every result was known.

    PYTHONPATH=src uv run python scripts/two_list_alt_dependence.py            # writes
    PYTHONPATH=src uv run python scripts/two_list_alt_dependence.py --check    # compares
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

import two_list_alt_intervals as ai  # noqa: E402
import two_list_dependence as td  # noqa: E402
import two_list_exact_coverage as tl  # noqa: E402

from lacuna import floor, sim  # noqa: E402
from lacuna.estimators import bounds, loglinear  # noqa: E402

D183 = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
D193 = ROOT / "artifacts" / "robustness" / "two-list-dependence.json"
D208 = ROOT / "artifacts" / "robustness" / "two-list-alt-intervals.json"
OUT = ROOT / "artifacts" / "robustness" / "two-list-alt-dependence.json"
PAGE = ROOT / "docs" / "TWO-LIST-ALT-DEPENDENCE.md"
SIM_FINDINGS = ROOT / "docs" / "SIM-FINDINGS.md"
START = "<!-- two-list-alt-dependence:start -->"
END = "<!-- two-list-alt-dependence:end -->"
AFTER = ai.END  # the block goes after D208's lines
PINNED = (
    *ai.PINNED,
    "scripts/two_list_alt_intervals.py",
    "artifacts/robustness/two-list-dependence.json",
    "artifacts/robustness/two-list-alt-intervals.json",
)
NOMINAL, BAR = tl.NOMINAL, tl.BAR
PROFILE, NEW, BAYES, SIDES = ai.PROFILE, ai.NEW, ai.BAYES, ai.SIDES
NAMES = (PROFILE, *NEW)
DIGITS = tl.DIGITS
# The design. Chosen by the author of D214 after every result was known.
PSI = (0.5, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.5, 2.0)  # each is in D193's grid
SMALLER_COUNTS = (30, 100)  # beside study 5's own count
PHIS = (1.0, 1.25, 1.5, 1.75, 2.0, 3.0, 4.0)
SMALL_N = 30
SMALL_PHIS = (1.5, 2.0)
SMALL_RATES = (("study 5's rates", None), ("low capture", (0.5, 0.4)))
DRAW_PSI = (0.7, 1.3, 2.0)
DRAW_REPS = 500
DRAW_SEED = 20261210
DRAW_SLACK = 3  # covered draws that --check lets another machine move (D169)
FULL_TOL = 2e-6  # the listing against the intervals in full, part 3


# --- the listing with any four cell probabilities --------------------------------


def exact_cells(n_true: int, c: list[float], look: ai.Look | None = None, bayes=True) -> dict:
    """D208's `exact` with cells [neither, first only, second only, both] of any kind.

    The verdict on a table is D208's (`conditional_verdicts`, `bayes_verdicts`): it
    depends on the table and the true count alone. Only the table's probability
    changes: the multinomial of the four cells in place of two binomials and a
    hypergeometric.
    """
    if min(c) <= 0 or abs(sum(c) - 1) > 1e-12:
        raise ValueError(f"not four positive cell probabilities: {c}")
    look = look or ai.Look(loglinear.CAP_RATIO * n_true + 2)
    lc = [math.log(v) for v in c]
    names = NEW if bayes else ai.CONDITIONAL
    acc = {e: {s: [] for s in SIDES} for e in names}
    unlisted, mass, to_cap, listed = [], [], dict.fromkeys(BAYES, 0), 0
    n2 = np.arange(n_true + 1)[:, None]
    for n1 in range(n_true + 1):
        pmf, ok = ai.hyper_pmf(n_true, n1, look)
        m = np.arange(n1 + 1)[None, :]
        a = n1 - m
        b = np.where(ok, n2 - m, 0)
        z = np.where(ok, n_true - n1 - b, 0)
        logp = (
            look.lg[n_true] - look.lg[z] - look.lg[a] - look.lg[b] - look.lg[m]
            + z * lc[0] + a * lc[1] + b * lc[2] + m * lc[3]
        )  # fmt: skip
        p = np.exp(np.where(ok, logp, -np.inf))
        mass.append(float(p.sum()))
        for e, (cov, below, above) in ai.conditional_verdicts(pmf).items():
            for s, mask in zip(SIDES, (cov, below, above), strict=True):
                acc[e][s].append(float(p[mask & ok].sum()))
        if not bayes:
            continue
        keep = ok & (p >= ai.MASS_FLOOR)
        unlisted.append(float(p[ok & ~keep].sum()))
        i2, im = np.nonzero(keep)
        if not len(i2):
            continue
        listed += len(i2)
        pk = p[i2, im]
        for e, beta in BAYES.items():
            cov, below, above, full = ai.bayes_verdicts(
                n_true, np.full(len(i2), n1), i2, im, beta, look
            )
            to_cap[e] += full
            for s, mask in zip(SIDES, (cov, below, above), strict=True):
                acc[e][s].append(float(pk[mask].sum()))
    res = {"total_mass_error": float(f"{abs(math.fsum(mass) - 1):.1e}")}
    for e in names:
        res[e] = {s: round(math.fsum(acc[e][s]), DIGITS) for s in SIDES}
        if e in BAYES:
            res[e]["unlisted_mass"] = float(f"{math.fsum(unlisted):.1e}")
            res[e]["tables_listed"] = listed
            res[e]["tables_summed_to_the_cap"] = to_cap[e]
    return res


def world(n: int, c: list[float], look: ai.Look, lib: tl.Lookup) -> dict:
    """One world: every interval, the grid of `phi`, the floor, and the reading against it."""
    new = exact_cells(n, c, look)
    out = {
        "n": n,
        "cells": [round(v, 8) for v in c],
        "odds_ratio": round(td.odds_ratio(c), 4),
        # n1 n2 / m over N in the limit: what an estimate under independence estimates.
        "target_over_truth": round((c[1] + c[3]) * (c[2] + c[3]) / c[3], 4),
        "mean_hidden_from_both": round(n * c[0], 2),
        "total_mass_error": new["total_mass_error"],
    }
    grid = []
    for phi in PHIS:
        got = td.exact_cells(n, c, phi, lib)
        if phi == 1.0:
            out[PROFILE] = {s: got["anchor_g1"][s] for s in SIDES}
        grid.append({"phi": phi} | {s: got["ll_sa_hom"][s] for s in SIDES})
    out |= {e: new[e] for e in NEW}
    out["dispersion"] = grid
    reach = [g["phi"] for g in grid if g["coverage"] >= NOMINAL]
    out["smallest_phi_of_the_grid_at_nominal"] = reach[0] if reach else None
    out |= td._floor_rows(n, c)
    out["against_union_bound"] = {
        e: floor.against_union_bound(out[e], out["union_bound"], NOMINAL) for e in NAMES
    }
    return out


def _stands(rows: list[dict]) -> dict:
    """Per interval: the `psi` of the grid at which it is at nominal, and its worst."""
    out = {}
    for e in NAMES:
        low = min(rows, key=lambda r: r[e]["coverage"])
        out[e] = {
            "psi_at_nominal": [r["psi"] for r in rows if r[e]["coverage"] >= NOMINAL],
            "below_nominal": sum(r[e]["coverage"] < NOMINAL for r in rows),
            "below_the_bar": sum(r[e]["coverage"] < BAR for r in rows),
            "lowest": low[e]["coverage"],
            "lowest_at_psi": low["psi"],
            "loses_to_union_bound": sum(r["against_union_bound"][e] == floor.LOSES for r in rows),
        }
    out["profile_scaled"] = {
        "psi_with_a_phi_of_the_grid_at_nominal": [
            r["psi"] for r in rows if r["smallest_phi_of_the_grid_at_nominal"] is not None
        ],
        "smallest_phi_by_psi": {
            str(r["psi"]): r["smallest_phi_of_the_grid_at_nominal"] for r in rows
        },
    }
    return out


# --- part 3: every interval in full on every table of a small count ---------------


def full_intervals(a: int, b: int, m: int, look: ai.Look, phis) -> dict[str, tuple[float, float]]:
    """Both ends of every interval on one table: the library's and D208's own functions."""
    t = np.zeros(8, dtype=np.int64)
    t[3], t[4], t[7] = a, b, m
    e = bounds.anchor_bounds(t, 1.0)
    out = {PROFILE: (e.lo, e.hi)}
    for phi in phis:
        s = tl.library_interval(a, b, m, phi)
        out[f"profile_scaled_{phi}"] = (s.lo, s.hi)
    out["hyper_exact"] = ai.hyper_interval(a, b, m, False, look)
    out["hyper_midp"] = ai.hyper_interval(a, b, m, True, look)
    for name, beta in BAYES.items():
        out[name] = ai.bayes_interval(a, b, m, beta, look)
    return out


def small_ends(n_true: int, phis=SMALL_PHIS) -> dict:
    """The ends of every interval on every table of `n_true` actions, as arrays."""
    look = ai.Look(loglinear.CAP_RATIO * n_true + 2)
    tabs = [
        (a, b, m)
        for m in range(n_true + 1)
        for a in range(n_true - m + 1)
        for b in range(n_true - m - a + 1)
    ]
    ends: dict[str, list] = {}
    for a, b, m in tabs:
        for name, (lo, hi) in full_intervals(a, b, m, look, phis).items():
            ends.setdefault(name, []).append((lo, hi))
    t = np.array(tabs, dtype=np.int64)
    return {
        "n": n_true,
        "a": t[:, 0],
        "b": t[:, 1],
        "m": t[:, 2],
        "ends": {k: np.array(v, dtype=float) for k, v in ends.items()},
    }


def small_world(s: dict, c: list[float]) -> dict:
    """Exact coverage, sides, widths and lower ends of every interval in one small world."""
    n_true, a, b, m = s["n"], s["a"], s["b"], s["m"]
    z = n_true - a - b - m
    lg = np.array([math.lgamma(k + 1) for k in range(n_true + 1)])
    p = np.exp(
        lg[n_true] - lg[z] - lg[a] - lg[b] - lg[m]
        + z * math.log(c[0]) + a * math.log(c[1]) + b * math.log(c[2]) + m * math.log(c[3])
    )  # fmt: skip
    union = (a + b + m).astype(float)
    out = {"total_mass_error": float(f"{abs(math.fsum(p) - 1):.1e}")}
    for name, e in s["ends"].items():
        lo, hi = e[:, 0], e[:, 1]
        has = np.isfinite(hi)
        mass = float(p[has].sum())
        width = np.where(has, hi - lo, 0.0)
        out[name] = {
            "coverage": round(float(p[(lo <= n_true) & (n_true <= hi)].sum()), DIGITS),
            "ends_below_the_true_count": round(float(p[hi < n_true].sum()), DIGITS),
            "starts_above_the_true_count": round(float(p[lo > n_true].sum()), DIGITS),
            "no_upper_end": round(float(p[~has].sum()), DIGITS),
            "mean_width_where_there_is_an_upper_end": round(float((p * width).sum()) / mass, 3),
            "mean_upper_end_where_there_is_one": round(
                float((p * np.where(has, hi, 0.0)).sum()) / mass, 3
            ),
            "mean_lower_end": round(float((p * lo).sum()), 3),
            "mean_lower_end_above_the_union_count": round(float((p * (lo - union)).sum()), 3),
            "lower_end_is_the_union_count": round(float(p[lo <= union].sum()), DIGITS),
        }
    return out


def _table_p(n_true: int, a: int, b: int, m: int, c: list[float]) -> float:
    z = n_true - a - b - m
    return math.exp(
        math.lgamma(n_true + 1)
        - sum(math.lgamma(k + 1) for k in (z, a, b, m))
        + sum(k * math.log(q) for k, q in zip((z, a, b, m), c, strict=True))
    )


def listing_differs(s: dict, lib: tl.Lookup) -> list[dict]:
    """The tables on which D183's vectorised verdict for the profile is not the library's.

    D183's listing takes the top of the profile from the five whole counts around
    `n + a b / m`; the top over whole counts can be further off than that when few actions
    are in both lists. `profile_peak` is the top over every whole count to the cap.
    """
    n_true = s["n"]
    ends = {
        (int(a), int(b), int(m)): e
        for a, b, m, e in zip(s["a"], s["b"], s["m"], s["ends"][PROFILE], strict=True)
    }
    out = []
    for m in range(1, n_true + 1):
        a0, b0, valid, v = tl.verdicts(n_true, m, 1.0, lib)
        covers, _, undecided = v["anchor_g1"]
        for a, b, ok, cov, und in zip(
            *(x.ravel() for x in np.broadcast_arrays(a0, b0, valid, covers, undecided)),
            strict=True,
        ):
            if not ok or und:
                continue
            a, b = int(a), int(b)
            lo, hi = ends[a, b, m]
            if bool(cov) == bool(lo <= n_true <= hi):
                continue
            n, na, nb = a + b + m, a + m, b + m
            x = np.arange(n, loglinear.CAP_RATIO * n + 1)
            ll = lib.lg[x] - lib.lg[x - n] + lib.xlx[x - na] + lib.xlx[x - nb] - 2 * lib.xlx[x]
            out.append(
                {
                    "a": a,
                    "b": b,
                    "m": m,
                    "library_lower_end": float(lo),
                    "library_upper_end": float(hi) if math.isfinite(hi) else None,
                    "listing_covers": bool(cov),
                    "estimate": round(n + a * b / m, 3),
                    "profile_peak": int(x[int(np.argmax(ll))]),
                }
            )
    return out


def small(d183: dict, say) -> dict:
    s = small_ends(SMALL_N)
    say(f"  the ends of every interval on {len(s['a'])} tables")
    look = ai.Look(loglinear.CAP_RATIO * SMALL_N + 2)
    lib = tl.Lookup(loglinear.CAP_RATIO * SMALL_N + 3)
    wd = d183["study5"]["world"]
    differs = listing_differs(s, lib)
    blocks, worst, worst_profile = [], 0.0, 0.0
    for label, rates in SMALL_RATES:
        p1, p2 = rates or (wd["p_logs"], wd["p_state"])
        rows = []
        for psi in PSI:
            c = td.cells(p1, p2, psi)
            row = {"psi": psi} | small_world(s, c)
            listed = exact_cells(SMALL_N, c, look)
            listed[PROFILE] = td.exact_cells(SMALL_N, c, 1.0, lib)["anchor_g1"]
            for phi in SMALL_PHIS:
                listed[f"profile_scaled_{phi}"] = td.exact_cells(SMALL_N, c, phi, lib)["ll_sa_hom"]
            gaps = {e: max(abs(row[e][k] - listed[e][k]) for k in SIDES) for e in s["ends"]}
            gap = max(v for e, v in gaps.items() if e != PROFILE)
            row["furthest_from_the_listing"] = float(f"{gap:.1e}")
            row["profile_from_the_listing"] = round(gaps[PROFILE], DIGITS)
            row["mass_of_the_tables_the_listing_misplaces"] = round(
                sum(_table_p(SMALL_N, t["a"], t["b"], t["m"], c) for t in differs), DIGITS
            )
            worst = max(worst, gap)
            worst_profile = max(worst_profile, gaps[PROFILE])
            row |= td._floor_rows(SMALL_N, c)
            row["against_union_bound"] = {
                e: floor.against_union_bound(
                    row[e] | {"unbounded_rate": row[e]["no_upper_end"]},
                    row["union_bound"],
                    NOMINAL,
                )
                for e in s["ends"]
            }
            rows.append(row)
        blocks.append({"rates": label, "p_logs": p1, "p_state": p2, "rows": rows})
        say(f"  {label}")
    return {
        "n": SMALL_N,
        "tables": len(s["a"]),
        "phis": list(SMALL_PHIS),
        "intervals": list(s["ends"]),
        "furthest_from_the_listing": float(f"{worst:.1e}"),
        "profile_furthest_from_the_listing": round(worst_profile, DIGITS),
        "profile_tables_the_listing_misplaces": differs,
        "worlds": blocks,
    }


# --- part 4: seeded draws ---------------------------------------------------------


def _mean(xs) -> float | None:
    return round(float(np.mean(xs)), 3) if len(xs) else None


def _exact_of(w: dict, name: str) -> float | None:
    if name in w:
        return w[name]["coverage"]
    phi = float(name.rsplit("_", 1)[1])
    hit = [x for x in w["dispersion"] if x["phi"] == phi]
    return hit[0]["coverage"] if hit else None


def draw_block(label: str, w: dict, tables, reps: int) -> dict:
    """`reps` tables (a, b, m) of one world; every interval in full on each."""
    n_true = w["n"]
    look = ai.Look(loglinear.CAP_RATIO * n_true + 2)
    got: dict[str, dict[str, list]] = {}
    unions = []
    for _ in range(reps):
        a, b, m = next(tables)
        unions.append(a + b + m)
        for name, (lo, hi) in full_intervals(a, b, m, look, SMALL_PHIS).items():
            g = got.setdefault(name, {"cov": [], "lo": [], "hi": []})
            g["cov"].append(lo <= n_true <= hi)
            g["lo"].append(lo)
            g["hi"].append(hi)
    block = {"world": label, "n": n_true, "mean_union_count": _mean(unions)}
    for name, g in got.items():
        covered = int(sum(g["cov"]))
        share = covered / reps
        mcse = math.sqrt(max(share * (1 - share), 1e-12) / reps)
        finite = [(lo, hi) for lo, hi in zip(g["lo"], g["hi"], strict=True) if hi < math.inf]
        ex = _exact_of(w, name)
        # The exact figure's own standard error: the drawn share's is 0 when no draw, or
        # every draw, is covered.
        se = math.sqrt(ex * (1 - ex) / reps)
        block[name] = {
            "covered": covered,
            "coverage": round(share, 4),
            "mcse": round(mcse, 4),
            "exact": ex,
            "drawn_minus_exact_in_se_of_the_exact": round((share - ex) / se, 2),
            "no_upper_end": reps - len(finite),
            "starts_above_the_true_count": int(sum(lo > n_true for lo in g["lo"])),
            "mean_lower_end_above_the_union_count": _mean(
                [lo - u for lo, u in zip(g["lo"], unions, strict=True)]
            ),
            "lower_end_is_the_union_count": int(
                sum(lo <= u for lo, u in zip(g["lo"], unions, strict=True))
            ),
            "mean_width_where_there_is_an_upper_end": _mean([hi - lo for lo, hi in finite]),
        }
    return block


def _multinomial(rng, n: int, c: list[float]):
    while True:
        _, a, b, m = (int(v) for v in rng.multinomial(n, c))
        yield a, b, m


def _scenario(rng, s: sim.Scenario):
    while True:
        t = tl._collapse(s.sample(rng), s.k)
        yield int(t[3] + t[1] + t[2]), int(t[4]), int(t[5] + t[6] + t[7])


def draws(top: dict, sims: list[dict], p1: float, p2: float, say, reps: int = DRAW_REPS) -> dict:
    rows = []
    by_psi = {r["psi"]: r for r in top["rows"]}
    for i, psi in enumerate(DRAW_PSI):
        rng = np.random.default_rng([DRAW_SEED, 0, i])
        w = by_psi[psi]
        tables = _multinomial(rng, w["n"], td.cells(p1, p2, psi))
        rows.append(draw_block(f"psi = {psi}", w, tables, reps))
        say(f"  psi = {psi}")
    for i, w in enumerate(sims):
        rng = np.random.default_rng([DRAW_SEED, 1, i])
        rows.append(
            draw_block(w["scenario"], w, _scenario(rng, sim.SCENARIOS[w["scenario"]]), reps)
        )
        say(f"  {w['scenario']}")
    return {"reps": reps, "seed": DRAW_SEED, "slack": DRAW_SLACK, "phis": list(SMALL_PHIS),
            "rows": rows}  # fmt: skip


# --- the record --------------------------------------------------------------------


def dependent_scenarios() -> list[str]:
    d193 = json.loads(D193.read_text())
    return [r["scenario"] for r in d193["sim"]["rows"] if not r["independent"]]


def build(progress=None) -> dict:
    say = progress or (lambda *_: None)
    d183 = json.loads(D183.read_text())
    wd = d183["study5"]["world"]
    p1, p2 = wd["p_logs"], wd["p_state"]
    ladder = []
    for n in (*SMALLER_COUNTS, wd["n"]):
        say(f"the grid of odds ratios at N = {n}")
        look = ai.Look(loglinear.CAP_RATIO * n + 2)
        lib = tl.Lookup(loglinear.CAP_RATIO * n + 3)
        rows = []
        for psi in PSI:
            rows.append({"psi": psi} | world(n, td.cells(p1, p2, psi), look, lib))
            say(f"  psi = {psi}")
        ladder.append({"n": n, "summary": _stands(rows), "rows": rows})
    say("the simulator's dependent scenarios")
    sims = []
    for name in dependent_scenarios():
        s = sim.SCENARIOS[name]
        n = s.n_actions
        w = world(
            n,
            td.sim_cells(s),
            ai.Look(loglinear.CAP_RATIO * n + 2),
            tl.Lookup(loglinear.CAP_RATIO * n + 3),
        )
        sims.append({"scenario": name} | w)
        say(f"  {name}")
    say(f"every interval in full on every table of N = {SMALL_N}")
    sm = small(d183, say)
    say("the draws")
    dr = draws(ladder[-1], sims, p1, p2, say)
    every = [r for blk in ladder for r in blk["rows"] if r["psi"] != 1.0] + sims
    return {
        "note": (
            "Post hoc (D214): not registered, no criterion, no verdict depends on it, no "
            "estimator added or changed. Exact coverage of D208's other two-list intervals "
            "and of a wider cutoff when the two lists are not independent, by listing every "
            "table; at one small count their exact widths; then seeded draws. Says nothing "
            "about any run, episode or log. None of the intervals is adopted."
        ),
        "nominal": NOMINAL,
        "bar": BAR,
        "pinned": {p: tl.sha256(ROOT / p) for p in PINNED},
        "margins": {"p_logs": p1, "p_state": p2, "from": "D183's part 1 (study 5's rates)"},
        "psi": list(PSI),
        "phis": list(PHIS),
        "ladder": ladder,
        "sim": sims,
        "summary": {
            "dependent_worlds": len(every),
            "below_nominal": {e: sum(r[e]["coverage"] < NOMINAL for r in every) for e in NAMES},
            "below_the_bar": {e: sum(r[e]["coverage"] < BAR for r in every) for e in NAMES},
            "loses_to_union_bound": {
                e: sum(r["against_union_bound"][e] == floor.LOSES for r in every) for e in NAMES
            },
            "no_phi_of_the_grid_at_nominal": sum(
                r["smallest_phi_of_the_grid_at_nominal"] is None for r in every
            ),
            "union_bound_lowest_coverage": min(r["union_bound"]["coverage"] for r in every),
            "widest_gap_between_two_intervals": round(
                max(
                    max(r[e]["coverage"] for e in NAMES) - min(r[e]["coverage"] for e in NAMES)
                    for r in every
                ),
                DIGITS,
            ),
        },
        "small": sm,
        "draws": dr,
    }


# --- the page ----------------------------------------------------------------------

LABEL = {PROFILE: "`profile` (`anchor_g1`)"} | {e: f"`{e}`" for e in NEW}


def _f(x: float | None, d: int = 4) -> str:
    return "none" if x is None else f"{x:.{d}f}"


def _three(v: dict) -> str:
    return (
        f"{_f(v['coverage'])} ({_f(v['ends_below_the_true_count'])} / "
        f"{_f(v['starts_above_the_true_count'])})"
    )


def _psis(xs: list[float]) -> str:
    return ", ".join(f"{x:g}" for x in xs) if xs else "none"


def _world_table(rows: list[dict], first: str, key: str) -> list[str]:
    out = [
        f"| {first} | odds ratio | estimate's target / N | "
        + " | ".join(LABEL[e] for e in NAMES)
        + " | `trust_trace` | `union_count` | `union_bound` |",
        "|---" * (len(NAMES) + 6) + "|",
    ]
    for r in rows:
        out.append(
            f"| {r[key]} | {r['odds_ratio']:.2f} | {r['target_over_truth']:.4f} | "
            + " | ".join(_three(r[e]) for e in NAMES)
            + f" | {_f(r['trust_trace']['coverage'])} | {_f(r['union_count']['coverage'])}"
            f" | {_f(r['union_bound']['coverage'])} |"
        )
    return out


def _phi_table(rows: list[tuple[str, dict]], phis: list[float]) -> list[str]:
    out = [
        "| world | " + " | ".join(f"{p:g}" for p in phis) + " | smallest at nominal |",
        "|---" * (len(phis) + 2) + "|",
    ]
    for label, r in rows:
        least = r["smallest_phi_of_the_grid_at_nominal"]
        out.append(
            f"| {label} | "
            + " | ".join(_f(g["coverage"]) for g in r["dispersion"])
            + f" | {'none of the grid' if least is None else f'{least:g}'} |"
        )
    return out


def _order_holds(d: dict) -> bool:
    """Is the inverted test at least the mid-p form, in every dependent world listed?"""
    rows = [r for blk in d["ladder"] for r in blk["rows"]] + d["sim"]
    return all(r["hyper_exact"]["coverage"] >= r["hyper_midp"]["coverage"] for r in rows)


def _misplaced(sm: dict) -> str:
    """What the comparison found of D183's listing of the profile, in the page's words."""
    ts = sm["profile_tables_the_listing_misplaces"]
    if not ts:
        return "For the profile at its own cutoff it is the same: no table is placed otherwise."
    by_world = "; ".join(
        f"{w['rates']} {max(r['profile_from_the_listing'] for r in w['rows']):.6f}"
        for w in sm["worlds"]
    )
    return (
        f"For the profile at its own cutoff the listing (D183's, which D193 and parts 1 to 3 "
        f"use) places {len(ts)} of the {sm['tables']} tables otherwise than the library "
        "does: "
        + "; ".join(
            f"(a, b, m) = ({t['a']}, {t['b']}, {t['m']}), library's lower end "
            f"{t['library_lower_end']:g}, listing "
            f"{'covers' if t['listing_covers'] else 'does not cover'}, estimate "
            f"{t['estimate']:g}, top of the profile over whole counts at {t['profile_peak']}"
            for t in ts
        )
        + ". The listing looks for the top of the profile among the five whole counts "
        "around the estimate, and on these tables the top is further off, so its cutoff "
        "is too low. The furthest the profile's coverage sits from the listing's, by "
        f"world, largest over `psi`: {by_world}. The profile's rows of this part are the "
        "library's; D183's and D193's records are not edited, and what this means for "
        'them is under "What this does not show".'
    )


def _dependent(d: dict) -> list[dict]:
    return [r for blk in d["ladder"] for r in blk["rows"] if r["psi"] != 1.0] + d["sim"]


def _wider_at_smaller_counts(d: dict) -> bool:
    """Down the ladder, is every interval's set of `psi` at nominal a superset of the set
    at the next count, and one at least a strict one?"""
    strict = False
    for small, big in zip(d["ladder"], d["ladder"][1:], strict=False):
        for e in NAMES:
            a = set(small["summary"][e]["psi_at_nominal"])
            b = set(big["summary"][e]["psi_at_nominal"])
            if not a >= b:
                return False
            strict = strict or a > b
    return strict


def _together(d: dict) -> str:
    """Of the dependent worlds where the profile is under the bar: are the others under nominal?"""
    bad = [r for r in _dependent(d) if r[PROFILE]["coverage"] < d["bar"]]
    all_under = sum(all(r[e]["coverage"] < d["nominal"] for e in NEW) for r in bad)
    none_under = sum(all(r[e]["coverage"] >= d["nominal"] for e in NEW) for r in bad)
    return (
        f"Of the {len(bad)} dependent worlds in which the profile is under {d['bar']:g}, the "
        f"four others are all under nominal in {all_under} and all at or above it in "
        f'{none_under}. The column "estimate\'s target / N" says why an interval made under '
        "independence fails: what it is an interval for is not the true count, and a wider "
        "interval around the wrong target covers the true count only while it is wide "
        "enough to reach it."
    )


def answer(d: dict) -> list[str]:
    s = d["summary"]
    k = s["dependent_worlds"]
    top = d["ladder"][-1]
    out = [
        f"- Of the {k} dependent worlds listed (the ladder's rows away from `psi` = 1, and "
        "the simulator's dependent scenarios), the count in which each interval is under "
        "nominal: "
        + "; ".join(f"{LABEL[e]} {s['below_nominal'][e]}" for e in NAMES)
        + ". Under the bar of "
        + f"{d['bar']:g}: "
        + "; ".join(f"{LABEL[e]} {s['below_the_bar'][e]}" for e in NAMES)
        + ".",
        f"- At study 5's count ({top['n']}) the `psi` of the grid at which each is at "
        "nominal: "
        + "; ".join(f"{LABEL[e]} {_psis(top['summary'][e]['psi_at_nominal'])}" for e in NAMES)
        + ".",
    ]
    if _wider_at_smaller_counts(d):
        out.append(
            "- At each smaller count every interval is at nominal at every `psi` at which it "
            "is at the larger one, and one of them at least at more (part 1). Fewer actions "
            "hide the same dependence behind a wider interval; they do not remove it: the "
            "estimate's target is as far from the true count at every count."
        )
    else:
        out.append(
            "- The `psi` at which an interval is at nominal do not simply grow in number as "
            "the count falls (part 1)."
        )
    if s["below_nominal"]["hyper_exact"]:
        out.append(
            "- `hyper_exact` is a test inverted and cannot be under nominal when the lists "
            f"are independent (D208). It is under nominal in {s['below_nominal']['hyper_exact']}"
            f" of these {k} worlds: its guarantee is conditional on the model, and exactness "
            "under the model is not robustness to its failure."
        )
    out.append(
        "- The largest difference in coverage between any two of the five intervals in one "
        f"dependent world is {_f(s['widest_gap_between_two_intervals'])}. " + _together(d)
    )
    none = s["no_phi_of_the_grid_at_nominal"]
    out.append(
        f"- Scaling the profile's cutoff: in {none} of the {k} dependent worlds no `phi` of "
        f"the grid (to {max(d['phis']):g}) reaches nominal (part 2). Where one does, the "
        "smallest is one of ["
        + ", ".join(
            f"{p:g}"
            for p in sorted(
                {
                    r["smallest_phi_of_the_grid_at_nominal"]
                    for r in _dependent(d)
                    if r["smallest_phi_of_the_grid_at_nominal"] is not None
                }
            )
        )
        + "], by world: no one factor is right for all, as D208 found under the model."
    )
    out.append(
        "- `union_bound` covers in every one of them (lowest "
        f"{_f(s['union_bound_lowest_coverage'])}): the union of two lists never exceeds the "
        "true count, dependent or not. By `lacuna.floor`'s rule the count of dependent worlds "
        "in which each interval loses to "
        "it: " + "; ".join(f"{LABEL[e]} {s['loses_to_union_bound'][e]}" for e in NAMES) + "."
    )
    lost = [e for e in NEW if s["below_nominal"][e]]
    out.append(
        "- None of the intervals is adopted, here or in D208."
        + (
            " This page adds a reason against reading D208 as a fix: each of "
            + ", ".join(LABEL[e] for e in lost)
            + " is at or above nominal in every world D208 lists and under nominal in some "
            "world here, as `anchor_g1` is."
            if lost
            else " In the worlds listed here the other intervals stay at nominal; nothing "
            "guarantees it outside them."
        )
    )
    return out


def _small_row(label: str, r: dict, name: str) -> str:
    v = r[name]
    return (
        f"| {label} | `{name}` | {_three(v)} | {_f(v['no_upper_end'])} | "
        f"{v['mean_width_where_there_is_an_upper_end']:.2f} | "
        f"{v['mean_lower_end_above_the_union_count']:.2f} | "
        f"{_f(v['lower_end_is_the_union_count'])} | {r['against_union_bound'][name]} |"
    )


def _draw_row(b: dict, name: str) -> str:
    v = b[name]
    return (
        f"| {b['world']} | `{name}` | {v['coverage']:.3f} ± {v['mcse']:.3f} | "
        f"{_f(v['exact'])} | {v['drawn_minus_exact_in_se_of_the_exact']:+.2f} | "
        f"{v['starts_above_the_true_count']} | "
        f"{v['mean_lower_end_above_the_union_count']:.2f} | {v['lower_end_is_the_union_count']} | "
        f"{_f(v['mean_width_where_there_is_an_upper_end'], 1)} | {v['no_upper_end']} |"
    )


def page(d: dict) -> str:
    m = d["margins"]
    sm, dr = d["small"], d["draws"]
    lines = [
        "# D208's other two-list intervals when the lists depend on each other (D214, post hoc)",
        "",
        "Generated by `scripts/two_list_alt_dependence.py` from "
        "`artifacts/robustness/two-list-alt-dependence.json`; do not edit. "
        "`make two-list-alt-dependence-check` makes the record again and compares.",
        "",
        "Post hoc: not registered, no criterion, written knowing every result. No verdict, "
        "table or estimator is changed, and none of these intervals is in the library.",
        "",
        "## The question",
        "",
        "`docs/TWO-LIST-ALT-INTERVALS.md` (D208) tried four other two-list intervals and a "
        "wider cutoff where `anchor_g1` is short with its model true, and adopted none. Its "
        "page says it shows nothing where the two lists depend on each other. "
        "`docs/TWO-LIST-DEPENDENCE.md` (D193) lists the profile interval there and no other. "
        "This page lists D208's intervals in D193's kind of world: the two margins held at "
        f"study 5's rates ({m['p_logs']}, {m['p_state']}), an odds ratio `psi` between the "
        "lists (above 1: an action one list missed is likelier missed by the other), every "
        "table listed, nothing simulated in parts 1 to 3.",
        "",
        "The intervals are D208's and are defined on its page: `profile` (the library's "
        "`anchor_g1`), `hyper_exact`, `hyper_midp`, `bayes_uniform`, `bayes_jeffreys`, and "
        "the profile with its cutoff multiplied by a fixed `phi`.",
        "",
        "## The answer",
        "",
        *answer(d),
        "",
        "## 1. The odds ratio moved, at three true counts",
        "",
        "Coverage, then in brackets the probability that the interval ends below the true "
        f"count and that it starts above it. Nominal is {d['nominal']:g}. \"Estimate's target "
        '/ N" is what an estimate made under independence tends to, over the true count. '
        "The last three columns are the floor's coverage.",
    ]
    for blk in d["ladder"]:
        lines += ["", f"### N = {blk['n']}", "", *_world_table(blk["rows"], "`psi`", "psi"), ""]
        for e in NAMES:
            s = blk["summary"][e]
            lines.append(
                f"- {LABEL[e]}: at nominal at `psi` in [{_psis(s['psi_at_nominal'])}]; under "
                f"nominal at {s['below_nominal']} of {len(blk['rows'])}, under {d['bar']:g} at "
                f"{s['below_the_bar']}; lowest {_f(s['lowest'])} at `psi` = "
                f"{s['lowest_at_psi']:g}; loses to `union_bound` at {s['loses_to_union_bound']}."
            )
    lines += [
        "",
        "## 2. A wider cutoff (dispersion scaling) under dependence",
        "",
        "The profile's cutoff multiplied by `phi`. The tables have no overdispersion: they "
        "are one multinomial draw each. A `phi` above 1 here is a patch for dependence, "
        "which is a bias and not a variance.",
    ]
    for blk in d["ladder"]:
        lines += [
            "",
            f"### N = {blk['n']}",
            "",
            *_phi_table([(f"`psi` = {r['psi']:g}", r) for r in blk["rows"]], d["phis"]),
        ]
    lines += [
        "",
        "## 3. The simulator's dependent scenarios",
        "",
        'The three scenarios in which the env diff is not independent of "trace or proxy" '
        "(D183 and D208 left them out; D193 lists the profile in them). Columns as in part 1.",
        "",
        *_world_table(d["sim"], "scenario", "scenario"),
        "",
        *_phi_table([(r["scenario"], r) for r in d["sim"]], d["phis"]),
        "",
        "Against `union_bound`, by `lacuna.floor`'s rule:",
        "",
        "| scenario | " + " | ".join(LABEL[e] for e in NAMES) + " |",
        "|---" * (len(NAMES) + 1) + "|",
        *(
            f"| {r['scenario']} | " + " | ".join(r["against_union_bound"][e] for e in NAMES) + " |"
            for r in d["sim"]
        ),
        "",
        f"## 4. A small count, every interval in full on every table (N = {sm['n']})",
        "",
        f"Both ends of every interval on each of the {sm['tables']} tables of {sm['n']} "
        "actions: the library's own functions for the profile, D208's bisection and "
        "posterior sum for the rest. The ends do not depend on the world, so the same ends "
        "weighted by a world's table probabilities give its coverage and widths with no "
        "Monte Carlo error. For D208's four intervals and the scaled profile, the furthest "
        "any coverage or side found this way sits from the listing of parts 1 to 3 run at "
        f"this count is {sm['furthest_from_the_listing']:.1e}. " + _misplaced(sm) + " "
        '"No upper end" is the probability of a table on which the interval has none; the '
        "width is the mean over the rest. The last column reads the interval against "
        "`union_bound`, which covers with probability 1 and never has an upper end.",
    ]
    for w in sm["worlds"]:
        lines += [
            "",
            f"### {w['rates']} ({w['p_logs']}, {w['p_state']})",
            "",
            "| `psi` | interval | coverage (ends below / starts above) | no upper end | "
            "mean width | lower end above the union count, mean | lower end is the union "
            "count | against `union_bound` |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for r in w["rows"]:
            lines += [_small_row(f"{r['psi']:g}", r, name) for name in sm["intervals"]]
    worst = max(
        abs(b[name]["drawn_minus_exact_in_se_of_the_exact"])
        for b in dr["rows"]
        for name in b
        if isinstance(b[name], dict)
    )
    lines += [
        "",
        "## 5. Seeded draws at the larger counts",
        "",
        f"{dr['reps']} tables of each world (seed {dr['seed']}): study 5's count and rates at "
        "three `psi` as multinomial draws, and the three scenarios of part 3 from "
        "`sim.Scenario.sample`. Every interval in full on each table. These figures have "
        "Monte Carlo error; every interval of a world is computed on the same tables, so "
        "the rows of a world move together and are not separate checks.",
        "",
        "| world | interval | drawn ± MCSE | exact | drawn minus exact, in SE | draws "
        "whose lower end is above the true count | lower end above the union count, mean | "
        "draws whose lower end is the union count | mean width | no upper end |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for b in dr["rows"]:
        lines += [_draw_row(b, name) for name in b if isinstance(b[name], dict)]
    lines += [
        "",
        f"The furthest a drawn share sits from its exact figure is {worst:.2f} SE, the standard "
        f"error being the exact figure's own at {dr['reps']} draws. "
        "`union_bound`'s lower end is the union count on every draw and is never above the true "
        "count. "
        "Widths are means over the draws that have an upper end.",
        "",
        "## What this does not show",
        "",
        "- That any of these intervals should replace `anchor_g1`, or that `anchor_g1` "
        "should be kept. None is added to the library; no table, verdict or sentence of "
        "the paper is changed. The choice is the owner's (D208).",
        "- How dependent the lists of any run are. D193's part 1 describes the sealed "
        "record; nothing here reads a run, an episode or a log.",
        "- Blocks, bursts, or a class of action both lists lose (D209): dependence here is "
        "one odds ratio, or the simulator's mixture of classes, one action at a time.",
        "- A dispersion estimated from sessions, other priors, or an interval built for "
        "dependence (a sensitivity interval over a stated range of `psi`). None is tried.",
        *(
            [
                "- How far D183's listing of the profile is from the library outside part "
                "4. Part 4 finds tables with few actions in both lists that the listing "
                "places otherwise than the library; at study 5's rates and the small count "
                "they carry no probability the sixth decimal shows, and at the lower rates "
                "they do. The profile's rows of parts 1 to 3 are that listing's, as D193's "
                "and D183's are, and D183 held it to the library on every table of a "
                "smaller count and on a sample at study 5's. No row of D183 or D193 is "
                "recomputed here, and their scripts are not edited: the item is the owner's."
            ]
            if sm["profile_tables_the_listing_misplaces"]
            else []
        ),
        "- More than these counts, rates and `psi`. "
        + (
            "In every world listed the inverted test covers at least as often as its mid-p "
            "form; nothing guarantees an order between the others."
            if _order_holds(d)
            else "No order between the intervals holds in every world listed."
        ),
        "- The Bayesian rows leave out tables less likely than "
        f"{ai.MASS_FLOOR:g} each, as in D208.",
    ]
    return "\n".join(lines) + "\n"


def sim_findings_note(d: dict) -> str:
    s = d["summary"]
    k = s["dependent_worlds"]
    top = d["ladder"][-1]
    return "\n".join(
        [
            START,
            "   - **The same intervals where the lists depend on each other, post hoc (D214); "
            "generated by `scripts/two_list_alt_dependence.py`, not typed.** D208's lines "
            f"above are of independent lists. In {k} dependent worlds, every table listed "
            "(`docs/TWO-LIST-ALT-DEPENDENCE.md`), the count in which each is under nominal: "
            + "; ".join(f"{LABEL[e]} {s['below_nominal'][e]}" for e in NAMES)
            + f". At study 5's count ({top['n']}) and rates the odds ratios of the grid at "
            "which each is at nominal: "
            + "; ".join(f"{LABEL[e]} {_psis(top['summary'][e]['psi_at_nominal'])}" for e in NAMES)
            + ".",
            "   - No `phi` of the grid tried reaches nominal in "
            f"{s['no_phi_of_the_grid_at_nominal']} of the {k}. `union_bound` covers in all {k}. "
            "None of the intervals is adopted, "
            "and an interval that is exact under the model is not thereby robust to its "
            "failure.",
            END,
        ]
    )


# --- checks ------------------------------------------------------------------------


def _noted(text: str) -> str | None:
    if START not in text or END not in text:
        return None
    return START + text.split(START, 1)[1].split(END, 1)[0] + END


def _draws_close(a: dict, b: dict) -> bool:
    if {k: a[k] for k in ("reps", "seed", "phis")} != {k: b[k] for k in ("reps", "seed", "phis")}:
        return False
    if len(a["rows"]) != len(b["rows"]):
        return False
    for x, y in zip(a["rows"], b["rows"], strict=True):
        if x.keys() != y.keys() or x["world"] != y["world"]:
            return False
        for name, v in x.items():
            if isinstance(v, dict) and abs(v["covered"] - y[name]["covered"]) > DRAW_SLACK:
                return False
    return True


def cheap_check(d: dict) -> list[str]:
    """What can be held in seconds: pins, page, the quoted lines, D193's and D208's rows,
    the small count against the listing, and one small world listed again."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if tl.sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    if _noted(SIM_FINDINGS.read_text()) != sim_findings_note(d):
        problems.append(f"{SIM_FINDINGS.relative_to(ROOT)}: the generated lines are not current")
    d193 = json.loads(D193.read_text())
    d208 = json.loads(D208.read_text())
    top = d["ladder"][-1]
    theirs = {r["psi"]: r for r in d193["dependence"]["rows"]}
    if top["n"] != d193["world"]["n"] or top["n"] != d208["study5"]["n"]:
        problems.append("the largest count is not study 5's")
    for r in top["rows"]:
        if r["psi"] not in theirs:
            problems.append(f"psi = {r['psi']} is not in D193's grid")
            continue
        for s in SIDES:
            if abs(r[PROFILE][s] - theirs[r["psi"]]["anchor_g1"][s]) > tl.CHECK_TOL:
                problems.append(f"psi = {r['psi']}: the profile's {s} is not D193's")
    one = next(r for r in top["rows"] if r["psi"] == 1.0)
    for e in NEW:
        for s in SIDES:
            if abs(one[e][s] - d208["study5"][e][s]) > tl.CHECK_TOL:
                problems.append(f"psi = 1: {e}'s {s} is not D208's")
    for g in one["dispersion"]:
        for h in d208["study5"]["dispersion"]:
            if h["phi"] == g["phi"] and abs(h["coverage"] - g["coverage"]) > tl.CHECK_TOL:
                problems.append(f"psi = 1: the coverage at phi = {g['phi']} is not D208's")
    by_name = {r["scenario"]: r for r in d193["sim"]["rows"]}
    if [r["scenario"] for r in d["sim"]] != dependent_scenarios():
        problems.append("the scenarios are not D193's dependent ones")
    for r in d["sim"]:
        for s in SIDES:
            if abs(r[PROFILE][s] - by_name[r["scenario"]]["anchor_g1"][s]) > tl.CHECK_TOL:
                problems.append(f"{r['scenario']}: the profile's {s} is not D193's")
    for w in d["small"]["worlds"]:
        for r in w["rows"]:
            # The profile may differ from D183's listing only by tables this record names.
            if r["profile_from_the_listing"] > r["mass_of_the_tables_the_listing_misplaces"] + (
                FULL_TOL
            ):
                problems.append(
                    "small: the profile is further from the listing than the tables named: "
                    f"{w['rates']}, psi {r['psi']}"
                )
    if d["small"]["furthest_from_the_listing"] > FULL_TOL:
        problems.append("small: the intervals in full are not the listing")
    for blk in d["ladder"] + [{"rows": d["sim"]}]:
        for r in blk["rows"]:
            if r["union_bound"]["coverage"] != 1.0:
                problems.append("union_bound does not cover with probability 1 somewhere")
    first = d["ladder"][0]
    row = first["rows"][-1]
    again = exact_cells(first["n"], td.cells(d["margins"]["p_logs"], d["margins"]["p_state"],
                                             row["psi"]))  # fmt: skip
    for e in NEW:
        if not tl._close(again[e], row[e]):
            problems.append(f"N = {first['n']}, psi = {row['psi']}: {e}, listed again, differs")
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
        print("two-list other intervals under dependence (quick):", "STALE" if problems else "ok")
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
        print("two-list other intervals under dependence:", "STALE" if problems else "matches")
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
