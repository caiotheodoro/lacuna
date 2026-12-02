#!/usr/bin/env python3
"""What the two-list intervals cover when the two lists are not independent, with no simulation.

Post hoc; D193. Not registered, no criterion, written knowing every result, and no verdict
depends on it. Nothing registered, sealed or frozen is edited: `artifacts/study5/confirm.json`
and `artifacts/sim_coverage.json` are read, and the output is
`artifacts/robustness/two-list-dependence.json`, outside `artifacts/study5/` (D131).

The objection it answers. D183 (`scripts/two_list_exact_coverage.py`) listed every table of
the two-list model and gave the coverage of `ll_sa_hom`, `anchor_g1` and `chapman` when the
model is true. Its page says what it left out: the model false. Capture-recapture with two
lists cannot see dependence between them: the table has three observed cells and the model
three parameters, so no table speaks against independence, and an estimate made under it is
an estimate of N times (p1 p2 / p11), which is N only if the lists are independent. The
repository's coverage figures away from the model are shares of draws on particular
worlds. None says how much dependence the interval stands, nor what loss that depends on
the action does to a two-list table.

Both need no simulator either. With the true count N and four cell probabilities (seen by
neither, first only, second only, both), the table is still one multinomial draw, whatever
the reason the cells are not the product of the margins. So D183's listing is run again
with cell probabilities that are not a product:

1. `record`: what the sealed record of study 5 shows about the dependence of the two lists
   in the scored `s1` runs, where the rig knows every action: the pooled and the
   Mantel-Haenszel odds ratio between "some telemetry log holds it" and "the end state
   shows it", and run by run. A description of the runs, not a test.
2. `dependence`: the margins of D183's part 1 (study 5's median count and average rates)
   held, the odds ratio `psi` between the lists moved over a grid. Above 1 an action one
   list missed is likelier missed by the other (an agent hiding, a shared outage); below 1
   the lists are complementary.
3. `classes`: loss that depends on the action, as two classes of action with their own
   rates (and a class neither list can hold). Actions are independent draws, so the mixed
   table is one multinomial and the listing is exact. A class difference in one list alone
   leaves the lists independent; in both, it is dependence.
4. `sim`: every three-witness scenario of `artifacts/sim_coverage.json`, the env diff
   against "trace or proxy", including the three D183 left out because the env diff is not
   independent of the rest there. Exact coverage of `anchor_g1` beside the simulated one.

The floor is in every block: `union_bound` ([n, no upper end)), `union_count` and the first
list's count alone (`trust_trace`: in the simulator's scenarios the first list is "trace or
proxy", in study 5's world "some telemetry log"), each with its exact coverage, and the
reading `lacuna.floor.against_union_bound` gives of each interval beside it (AGENTS.md
rule 5). The figures are exact, so that reading allows no Monte Carlo error.

The table verdicts are `two_list_exact_coverage.verdicts`, which D183 compared with the
library table by table; a table at the cutoff goes to the library function itself, as
there. At `psi` = 1 the listing must give D183's own figures, and `cheap_check` holds that.

What it does not do. It tries no other interval and changes no estimator. The dispersion
is fixed, not estimated. Losses are still one action at a time: blocks and shared sessions
(what the rig does) are not a multinomial table and are not listed here. The grids were
chosen by the author of D193 after every result was known.

    PYTHONPATH=src uv run python scripts/two_list_dependence.py            # writes both
    PYTHONPATH=src uv run python scripts/two_list_dependence.py --check    # compares
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_exact_coverage as tl  # noqa: E402

from lacuna import floor, sim  # noqa: E402
from lacuna.estimators import bounds, loglinear  # noqa: E402

D183 = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
OUT = ROOT / "artifacts" / "robustness" / "two-list-dependence.json"
PAGE = ROOT / "docs" / "TWO-LIST-DEPENDENCE.md"
SIM_FINDINGS = ROOT / "docs" / "SIM-FINDINGS.md"
PINNED = (*tl.PINNED, "src/lacuna/floor.py", "scripts/two_list_exact_coverage.py")
NOMINAL, BAR, DIGITS = tl.NOMINAL, tl.BAR, tl.DIGITS
INTERVALS = ("ll_sa_hom", "ll_sa_hom_scaled", "anchor_g1", "chapman")
# The design of parts 2 and 3. Chosen by the author of D193 after the results of every
# study were known; no registration names them.
PSI_GRID = (0.25, 0.33, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.75, 2.0,
            2.5, 3.0, 4.0)  # fmt: skip
# (name, share of the first class, (first list, second list) rates' shift in the first
# class; the second class is shifted the other way so that the margins stay study 5's).
CLASS_SHIFTS = (
    ("first_list_only", 0.15, 0.0),
    ("second_list_only", 0.0, 0.3),
    ("both_the_same_way_weak", 0.05, 0.1),
    ("both_the_same_way_moderate", 0.10, 0.2),
    ("both_the_same_way_strong", 0.15, 0.3),
    ("opposite_ways_moderate", 0.10, -0.2),
    ("opposite_ways_strong", 0.15, -0.3),
)
INVISIBLE_SHARES = (0.01, 0.02, 0.05)
START, END = "<!-- two-list-dependence:start -->", "<!-- two-list-dependence:end -->"


# --- cells -----------------------------------------------------------------------


def cells(p1: float, p2: float, psi: float) -> list[float]:
    """[neither, first only, second only, both] with margins `p1`, `p2` and odds ratio `psi`."""
    if psi == 1.0:
        both = p1 * p2
    else:
        s = 1 + (p1 + p2) * (psi - 1)
        both = (s - math.sqrt(s * s - 4 * psi * (psi - 1) * p1 * p2)) / (2 * (psi - 1))
    return [1 - p1 - p2 + both, p1 - both, p2 - both, both]


def odds_ratio(c: list[float]) -> float:
    return c[3] * c[0] / (c[1] * c[2])


def mixed(classes: list[tuple[float, float, float]]) -> list[float]:
    """Cells of a population of classes (share, first rate, second rate), each class's two
    lists independent."""
    out = [0.0] * 4
    for w, a, b in classes:
        for i, v in enumerate(((1 - a) * (1 - b), a * (1 - b), (1 - a) * b, a * b)):
            out[i] += w * v
    return out


def _floor_rows(n: int, c: list[float]) -> dict:
    """The floor's exact coverage, bias and RMSE: closed forms, the missed counts binomial."""

    def row(miss: float, unbounded: float, covers: float | None = None) -> dict:
        return {
            "coverage": round((1 - miss) ** n if covers is None else covers, DIGITS),
            "unbounded_rate": unbounded,
            "bias": round(-n * miss, 4),
            "rmse": round(math.sqrt(n * miss * (1 - miss) + (n * miss) ** 2), 4),
        }

    first = c[1] + c[3]
    return {
        "trust_trace": row(1 - first, 0.0),
        "union_count": row(c[0], 0.0),
        "union_bound": row(c[0], 1.0, covers=1.0),
    }


def exact_cells(n: int, c: list[float], phi: float, look: tl.Lookup) -> dict:
    """D183's `exact` with any four cell probabilities; one dispersion."""
    if min(c) <= 0 or abs(sum(c) - 1) > 1e-12:
        raise ValueError(f"not four positive cell probabilities: {c}")
    lp = [math.log(v) for v in c]
    acc = {e: {"covered": [], "below": [], "undecided": []} for e in tl.ESTIMATORS}
    mass = []
    for m in range(n + 1):
        a, b, valid, out = tl.verdicts(n, m, phi, look)
        zc = np.where(valid, n - a - b - m, 0)
        logp = (
            look.lg[n] - look.lg[a] - look.lg[b] - look.lg[m] - look.lg[zc]
            + zc * lp[0] + a * lp[1] + b * lp[2] + m * lp[3]
        )  # fmt: skip
        p = np.where(valid, np.exp(logp), 0.0)
        mass.append(float(p.sum()))
        for e in tl.ESTIMATORS:
            cov, below, undecided = out[e]
            cov, below = cov & ~undecided, below & ~undecided
            cv, bl = float(p[cov].sum()), float(p[below].sum())
            for i, j in zip(*np.nonzero(undecided), strict=True):
                pij = float(p[i, j])
                if pij < tl.SLOW_FLOOR:
                    acc[e]["undecided"].append(pij)
                    continue
                covers, ends_below = tl._slow(e, int(a[i, 0]), int(b[0, j]), m, n, phi)
                cv += pij * covers
                bl += pij * ends_below
            acc[e]["covered"].append(cv)
            acc[e]["below"].append(bl)
    total = math.fsum(mass)
    res = {"total_mass_error": float(f"{abs(total - 1):.1e}")}
    for e in tl.ESTIMATORS:
        cov, below = math.fsum(acc[e]["covered"]), math.fsum(acc[e]["below"])
        und = math.fsum(acc[e]["undecided"])
        res[e] = {
            "coverage": round(cov, DIGITS),
            "ends_below_the_true_count": round(below, DIGITS),
            "starts_above_the_true_count": round(max(0.0, total - cov - below - und), DIGITS),
            "undecided_mass": float(f"{und:.1e}"),
        }
    return res


def block(n: int, c: list[float], phi_scaled: float | None, look: tl.Lookup) -> dict:
    """One world: its cells, what the estimate tends to, the intervals, the floor, the reading."""
    plain = exact_cells(n, c, 1.0, look)
    out = {
        "n": n,
        "cells": [round(v, 8) for v in c],
        "odds_ratio": round(odds_ratio(c), 4),
        # n1 n2 / m over N in the limit: what an estimate under independence is an estimate of.
        "target_over_truth": round((c[1] + c[3]) * (c[2] + c[3]) / c[3], 4),
        "mean_hidden_from_both": round(n * c[0], 2),
        "total_mass_error": plain["total_mass_error"],
        "ll_sa_hom": plain["ll_sa_hom"],
        "anchor_g1": plain["anchor_g1"],
        "chapman": plain["chapman"],
    }
    if phi_scaled is not None:
        out["phi_scaled"] = phi_scaled
        out["ll_sa_hom_scaled"] = exact_cells(n, c, phi_scaled, look)["ll_sa_hom"]
    out |= _floor_rows(n, c)
    out["against_union_bound"] = {
        e: floor.against_union_bound(out[e], out["union_bound"], NOMINAL)
        for e in INTERVALS
        if e in out
    }
    return out


# --- part 1: the sealed record ---------------------------------------------------


def record(confirm: dict) -> dict:
    """The dependence of study 5's two lists, from the rig's knowledge of every action.

    Per scored `s1` run: a = both hold it, b = telemetry only, c = end state only,
    d = neither. The Mantel-Haenszel odds ratio takes each run as a stratum; its interval
    (Robins, Breslow and Greenland 1986) treats actions as independent within a run and
    runs as independent, and the rig loses records in blocks and runs share sessions, so
    the interval is too narrow by an amount not computed here.
    """
    runs = [r for r in confirm["runs"] if r["condition"] == tl.CONDITION]
    tabs = []
    for r in runs:
        lb = r["lost_by_both"]
        tabs.append(
            (
                lb["rest_shown"],
                lb["rest"] - lb["rest_shown"],
                lb["shown_by_end_state"],
                lb["actions"] - lb["shown_by_end_state"],
            )
        )
        if sum(tabs[-1]) != r["actions"] or min(tabs[-1]) < 0:
            raise SystemExit(f"{r['run']}: the record's cells do not add up to its actions")
    sa, sb, sc, sd = (sum(t[i] for t in tabs) for i in range(4))
    num = den = v1 = v2 = v3 = 0.0
    for a, b, c, d in tabs:
        t = a + b + c + d
        r_, s_ = a * d / t, b * c / t
        p_, q_ = (a + d) / t, (b + c) / t
        num, den = num + r_, den + s_
        v1, v2, v3 = v1 + p_ * r_, v2 + p_ * s_ + q_ * r_, v3 + q_ * s_
    mh = num / den
    se = math.sqrt(v1 / (2 * num * num) + v2 / (2 * num * den) + v3 / (2 * den * den))
    logs = [math.log((a + 0.5) * (d + 0.5) / ((b + 0.5) * (c + 0.5))) for a, b, c, d in tabs]
    woolf = [sum(1 / (x + 0.5) for x in t) for t in tabs]
    lp = [(a + b) * (a + c) / (a * (a + b + c + d)) for a, b, c, d in tabs]
    q = statistics.quantiles(logs, n=4)
    return {
        "condition": tl.CONDITION,
        "runs": len(runs),
        "pooled_cells": {"both": sa, "telemetry_only": sb, "end_state_only": sc, "neither": sd},
        "pooled_odds_ratio": round(sa * sd / (sb * sc), 4),
        "mantel_haenszel_odds_ratio": round(mh, 4),
        "mantel_haenszel_interval": [
            round(mh * math.exp(-1.96 * se), 4),
            round(mh * math.exp(1.96 * se), 4),
        ],
        "runs_with_an_empty_cell": sum(min(t) == 0 for t in tabs),
        "run_odds_ratio_quartiles": [round(math.exp(v), 4) for v in q],
        "runs_with_odds_ratio_above_1": sum(v > 0 for v in logs),
        # Spread of the runs' log odds ratios over what sampling alone would give them
        # (mean Woolf variance, half an action added to every cell).
        "log_odds_ratio_variance_over_sampling_variance": round(
            statistics.variance(logs) / statistics.fmean(woolf), 4
        ),
        # (n1 n2 / m) / N per run: the estimate a full table would make, over the truth.
        "run_two_list_point_over_truth_quartiles": [
            round(v, 4) for v in statistics.quantiles(lp, n=4)
        ],
        "runs_where_that_point_is_under_the_truth": sum(v < 1 for v in lp),
    }


# --- parts 2 to 4 ----------------------------------------------------------------


def _where(cov: float, lo: float, hi: float) -> str:
    return "below" if cov < lo else "above" if cov > hi else "inside"


def _range_summary(rows: list[dict], name: str) -> dict:
    ok = [r["psi"] for r in rows if r[name]["coverage"] >= BAR]
    nominal = [r["psi"] for r in rows if r[name]["coverage"] >= NOMINAL]
    best = max(rows, key=lambda r: r[name]["coverage"])
    tally: dict[str, int] = {}
    for r in rows:
        v = r["against_union_bound"][name]
        tally[v] = tally.get(v, 0) + 1
    # Contiguity is checked, so that "from .. to .." on the page is the whole set.
    psis = [r["psi"] for r in rows]
    contiguous = not ok or psis[psis.index(ok[0]) : psis.index(ok[-1]) + 1] == ok
    return {
        "grid_points": len(rows),
        "at_or_above_the_bar": len(ok),
        "at_or_above_the_bar_from": ok[0] if ok else None,
        "at_or_above_the_bar_to": ok[-1] if ok else None,
        "those_are_one_run_of_the_grid": contiguous,
        "at_or_above_nominal": nominal,
        "highest": best[name]["coverage"],
        "highest_at_psi": best["psi"],
        "more_often_ends_below_than_starts_above": sum(
            r[name]["ends_below_the_true_count"] > r[name]["starts_above_the_true_count"]
            for r in rows
        ),
        "against_union_bound": dict(sorted(tally.items())),
    }


def sim_cells(s: sim.Scenario) -> list[float] | None:
    """[neither, rest only, env only, both] of a three-witness scenario: env diff against
    "trace or proxy", as `two_list_exact_coverage.collapsed` reads it."""
    if s.k < 3:
        return None
    types = s._types()
    w = np.array([t.weight for t in types], dtype=float)
    w = w / w.sum()
    cell = [0.0] * 4
    for wt, t in zip(w, types, strict=True):
        for h, ph in enumerate(s.history_probs(t)):
            env = (h >> bounds.ENV) & 1
            rest = int((h & 0b011) != 0)
            cell[rest | (env << 1)] += float(wt * ph)
    return cell


def build(progress=None) -> dict:
    say = progress or (lambda *_: None)
    confirm = json.loads(tl.CONFIRM.read_text())
    simulated = json.loads(tl.SIM.read_text())
    world = tl.study5_world(confirm)
    n, p1, p2, phi = world["n"], world["p_logs"], world["p_state"], world["phi_median"]
    look = tl.Lookup(loglinear.CAP_RATIO * n + 3)
    rec = record(confirm)
    say("the grid of odds ratios")
    dep = []
    for psi in PSI_GRID:
        dep.append({"psi": psi} | block(n, cells(p1, p2, psi), phi, look))
        say(f"  psi = {psi}")
    say("the record's odds ratio")
    psi_rec = rec["mantel_haenszel_odds_ratio"]
    at_rec = {"psi": psi_rec} | block(n, cells(p1, p2, psi_rec), phi, look)
    obs = world["observed"]
    against = {
        label: {
            "exact": at_rec[e]["coverage"],
            "runs_share": obs[r]["coverage"],
            "wilson": [obs[r]["wilson_lo"], obs[r]["wilson_hi"]],
            "where": _where(at_rec[e]["coverage"], obs[r]["wilson_lo"], obs[r]["wilson_hi"]),
        }
        for label, e, r in (
            ("ll_sa_hom_at_dispersion_1", "ll_sa_hom", "ll_sa_hom"),
            ("ll_sa_hom_at_the_median_dispersion", "ll_sa_hom_scaled", "ll_sa_hom"),
            ("chapman", "chapman", "chapman_te"),
        )
    }
    say("classes of action")
    classes = []
    for name, d1, d2 in CLASS_SHIFTS:
        spec = [
            (0.5, round(p1 + d1, 4), round(p2 + d2, 4)),
            (0.5, round(p1 - d1, 4), round(p2 - d2, 4)),
        ]
        classes.append(
            {"name": name, "classes": [list(s) for s in spec]} | block(n, mixed(spec), phi, look)
        )
        say(f"  {name}")
    for h in INVISIBLE_SHARES:
        # The class no list can hold is all in the first cell; the other class fills all
        # four, so no cell probability is zero.
        spec = [(h, 0.0, 0.0), (round(1 - h, 4), p1, p2)]
        classes.append(
            {"name": f"held_by_neither_list_{h}", "classes": [list(s) for s in spec]}
            | block(n, mixed(spec), phi, look)
        )
        say(f"  share {h} no list can hold")
    say("the simulator's scenarios")
    key = "anchor_g1@trace+proxy+env"
    sims = []
    for name, blk in simulated["scenarios"].items():
        s = sim.SCENARIOS[name]
        c = sim_cells(s)
        if c is None or key not in blk["estimators"]:
            continue
        est = blk["estimators"][key]
        row = {"scenario": name} | block(
            s.n_actions, c, None, tl.Lookup(loglinear.CAP_RATIO * s.n_actions + 3)
        )
        row["independent"] = abs(c[3] - (c[1] + c[3]) * (c[2] + c[3])) < 1e-12
        row["simulated_coverage"] = est["coverage"]
        row["simulated_mcse"] = est["coverage_mcse"]
        row["simulated_minus_exact_in_mcse"] = (
            round((est["coverage"] - row["anchor_g1"]["coverage"]) / est["coverage_mcse"], 2)
            if est["coverage_mcse"]
            else None
        )
        sims.append(row)
        say(f"  {name}")
    every = dep + [at_rec] + classes + sims
    return {
        "note": (
            "Post hoc (D193): not registered, no criterion, no verdict depends on it. Exact "
            "coverage of the two-list intervals when the two lists are not independent, by "
            "listing every table; nothing is simulated. Part 1 describes the scored runs of "
            "study 5's primary condition from the sealed record; the other parts are worlds "
            "of a multinomial table and say nothing about any run, episode or log."
        ),
        "nominal": NOMINAL,
        "bar": BAR,
        "pinned": {p: tl.sha256(ROOT / p) for p in PINNED},
        "world": {
            k: world[k] for k in ("condition", "runs", "n", "p_logs", "p_state", "phi_median")
        },
        "record": rec,
        "dependence": {
            "psi": list(PSI_GRID),
            "summary": {e: _range_summary(dep, e) for e in INTERVALS},
            "rows": dep,
            "at_the_records_odds_ratio": at_rec,
            "against_the_runs": against,
        },
        "classes": {"rows": classes},
        "sim": {"reps": simulated["reps"], "seed": simulated["seed"], "rows": sims},
        "floor": {
            "blocks": len(every),
            "blocks_where_union_bound_covers_1": sum(
                r["union_bound"]["coverage"] == 1.0 for r in every
            ),
            "interval_readings": sum(len(r["against_union_bound"]) for r in every),
            "readings": {
                v: sum(x == v for r in every for x in r["against_union_bound"].values())
                for v in (floor.BEATS, floor.NO_MORE, floor.NOT_WORSE, floor.LOSES)
            },
            "intervals_at_or_above_nominal_at_independence": [
                e for e in INTERVALS if dep[PSI_GRID.index(1.0)][e]["coverage"] >= NOMINAL
            ],
        },
    }


# --- the page --------------------------------------------------------------------


def _f(x: float, d: int = 4) -> str:
    return f"{x:.{d}f}"


def _three(v: dict) -> str:
    return (
        f"{_f(v['coverage'])} | {_f(v['ends_below_the_true_count'])} | "
        f"{_f(v['starts_above_the_true_count'])}"
    )


def _world_row(label: str, r: dict) -> str:
    scaled = _f(r["ll_sa_hom_scaled"]["coverage"]) if "ll_sa_hom_scaled" in r else "—"
    return (
        f"| {label} | {_f(r['odds_ratio'], 3)} | {_f(r['target_over_truth'], 3)} | "
        f"{r['mean_hidden_from_both']:.1f} | {_three(r['ll_sa_hom'])} | {scaled} | "
        f"{_three(r['chapman'])} | {_f(r['union_count']['coverage'])} |"
    )


WORLD_HEAD = [
    "| world | odds ratio | estimate's target / N | mean hidden from both | `ll_sa_hom` covers "
    "| ends below | starts above | `ll_sa_hom`, cutoff scaled, covers | `chapman` covers "
    "| ends below | starts above | `union_count` covers |",
    "|---|---|---|---|---|---|---|---|---|---|---|---|",
]


def _summary_line(name: str, s: dict) -> str:
    if not s["at_or_above_the_bar"]:
        span = "at no odds ratio of the grid"
    else:
        span = (
            f"from {s['at_or_above_the_bar_from']} to {s['at_or_above_the_bar_to']} "
            f"({s['at_or_above_the_bar']} of {s['grid_points']} grid points)"
        )
    nom = ", ".join(str(v) for v in s["at_or_above_nominal"]) or "none"
    return (
        f"- {name}: at or above the bar {span}; at or above nominal at: {nom}; highest "
        f"{_f(s['highest'])} at {s['highest_at_psi']}."
    )


def sim_findings_note(d: dict) -> str:
    """The lines of `docs/SIM-FINDINGS.md` point 5 that quote D183 and this record."""
    ex = json.loads(D183.read_text())
    ss = ex["sim_anchor_summary"]
    rows = [r for r in ex["sim_anchor"] if r["independent"]]
    lo, hi = min(r["exact"]["coverage"] for r in rows), max(r["exact"]["coverage"] for r in rows)
    slo = min(r["simulated_coverage"] for r in rows)
    shi = max(r["simulated_coverage"] for r in rows)
    below = sum(
        r["exact"]["ends_below_the_true_count"] > r["exact"]["starts_above_the_true_count"]
        for r in rows
    )
    dep = [r for r in d["sim"]["rows"] if not r["independent"]]
    parts = "; ".join(
        f"{r['scenario']} {_f(r['anchor_g1']['coverage'])} at an odds ratio of "
        f"{_f(r['odds_ratio'], 2)} (simulated {r['simulated_coverage']:.3f})"
        for r in dep
    )
    return "\n".join(
        [
            START,
            "   - **Answered in part, post hoc (D183, D193); generated by "
            "`scripts/two_list_dependence.py`, not typed.** The range above is of simulated "
            f"shares ({slo} to {shi}, {rows[0]['reps']}"
            " replicates each). Listing every table instead "
            f"(`docs/TWO-LIST-EXACT-COVERAGE.md`), the coverage of `anchor_g1` in those "
            f"{ss['independent']} scenarios is {_f(lo)} to {_f(hi)}: under nominal in "
            f"{ss['exact_below_nominal']}, and under the bar of {ex['bar']} in "
            f"{len(ss['exact_below_the_bar'])} (`{'`, `'.join(ss['exact_below_the_bar'])}`), "
            f"where the sweep's own share was not ({len(ss['simulated_below_the_bar'])} under "
            "the bar). So the interval, not the scenario, is short of nominal where its "
            f"assumption holds; in {below} of the {ss['independent']} it more often ends below "
            "the true count than starts above it.",
            "   - Where the assumption fails the same listing gives "
            f"(`docs/TWO-LIST-DEPENDENCE.md`): {parts}.",
            "   - The open item stays open: no other interval is tried.",
            END,
        ]
    )


def page(d: dict) -> str:
    w, rec, dep = d["world"], d["record"], d["dependence"]
    pc = rec["pooled_cells"]
    q, lq = rec["run_odds_ratio_quartiles"], rec["run_two_list_point_over_truth_quartiles"]
    mh = rec["mantel_haenszel_interval"]
    fl = d["floor"]
    ag = dep["against_the_runs"]
    out = [
        "# The two-list interval when the lists are not independent: exact coverage",
        "",
        "Generated by `scripts/two_list_dependence.py` from "
        "`artifacts/robustness/two-list-dependence.json`; do not edit. Post hoc (D193): not "
        "registered, no criterion, written knowing the results, and no verdict depends on it.",
        "",
        "`docs/TWO-LIST-EXACT-COVERAGE.md` (D183) holds the two-list model true. This page "
        "holds it false in ways a table of two lists cannot show: such a table has three "
        "observed cells and the model three parameters, so it fits every table exactly and "
        "nothing in the data speaks against independence. What the estimate tends to is the "
        "true count times (first rate × second rate / rate of both), which is the true count "
        "only if the lists are independent. Every coverage figure in parts 2 to 4 is a "
        "probability computed by listing every table; nothing is simulated and no figure has "
        "a Monte Carlo error. Losses are one action at a time: blocks and shared sessions, "
        "which the rig has, are not on this page.",
        "",
        f"Columns as on that page. Nominal is {d['nominal']}; the bar is {d['bar']}. *Odds "
        "ratio*: above 1, an action one list missed is likelier missed by the other. "
        "*Cutoff scaled*: the profile cutoff times the median dispersion of study 5's runs, "
        f"{w['phi_median']}, fixed and not estimated. `union_bound` covers with certainty in "
        "every row, with no upper end.",
        "",
        "## 1. What the sealed record shows of the two lists' dependence",
        "",
        f"From `artifacts/study5/confirm.json`, the {rec['runs']} scored runs of "
        f"`{rec['condition']}`, where the rig knows every action. Over all of them: "
        f"{pc['both']} actions held by some telemetry log and shown by the end state, "
        f"{pc['telemetry_only']} by telemetry only, {pc['end_state_only']} by the end state "
        f"only, {pc['neither']} by neither. The pooled odds ratio is "
        f"{_f(rec['pooled_odds_ratio'])}; with each run a stratum (Mantel-Haenszel) it is "
        f"{_f(rec['mantel_haenszel_odds_ratio'])} ({_f(mh[0])} to {_f(mh[1])}, an interval "
        "that takes actions and runs as independent, which they are not, so it is too "
        "narrow).",
        "",
        f"Run by run (half an action added to each cell; {rec['runs_with_an_empty_cell']} "
        f"runs have an empty cell): quartiles of the odds ratio {_f(q[0], 3)}, {_f(q[1], 3)}, "
        f"{_f(q[2], 3)}; above 1 in {rec['runs_with_odds_ratio_above_1']} of {rec['runs']}. "
        "The runs' log odds ratios vary "
        f"{_f(rec['log_odds_ratio_variance_over_sampling_variance'], 2)} times as much as "
        "sampling one action at a time would make them. The two-list point a run's whole "
        f"table gives, over the run's true count: quartiles {_f(lq[0])}, {_f(lq[1])}, "
        f"{_f(lq[2])}; under the truth in {rec['runs_where_that_point_is_under_the_truth']} "
        f"of {rec['runs']}.",
        "",
        "This is a description of runs whose truth the rig knows. An audit has no such "
        "column: the odds ratio is not estimable from the two lists.",
        "",
        "## 2. Study 5's count and rates, the odds ratio moved",
        "",
        f"True count {w['n']}, first list (some telemetry log) {w['p_logs']}, second (the "
        f"end state) {w['p_state']}, as in part 1 of the other page; {len(dep['psi'])} odds "
        "ratios chosen by the author of D193 after every result was known. The row at 1 is "
        "that page's.",
        "",
        *WORLD_HEAD,
        *[_world_row(str(r["psi"]), r) for r in dep["rows"]],
        "",
        _summary_line("`ll_sa_hom`", dep["summary"]["ll_sa_hom"]),
        _summary_line("`ll_sa_hom`, cutoff scaled", dep["summary"]["ll_sa_hom_scaled"]),
        _summary_line("`chapman`", dep["summary"]["chapman"]),
        "",
        "At the record's Mantel-Haenszel odds ratio:",
        "",
        *WORLD_HEAD,
        _world_row(str(dep["at_the_records_odds_ratio"]["psi"]), dep["at_the_records_odds_ratio"]),
        "",
        "Set against the Wilson intervals of the runs' shares (as on the other page, one "
        "world beside the runs of a rig, not a test): "
        + "; ".join(
            f"{label} {_f(v['exact'])}, {v['where']} {v['wilson'][0]} to {v['wilson'][1]}"
            for label, v in (
                ("`ll_sa_hom` at dispersion 1", ag["ll_sa_hom_at_dispersion_1"]),
                ("`ll_sa_hom` at the median dispersion", ag["ll_sa_hom_at_the_median_dispersion"]),
                ("`chapman`", ag["chapman"]),
            )
        )
        + f". {sum(v['where'] == 'inside' for v in ag.values())} of the {len(ag)} figures are "
        "inside the interval of the runs' share they are set against: where that is none, "
        "dependence of the size the record shows, with losses one at a time, does not by "
        "itself put the model's figures where the runs' shares are.",
        "",
        "## 3. Loss that depends on the action",
        "",
        "Two classes of action, half each, the two lists independent within a class; the "
        "rates differ by class and average to study 5's. Then a class no list can hold, the "
        "rest at study 5's rates. Each action's class is drawn independently. The shifts "
        "were chosen by the author of D193.",
        "",
        "| world | first class (first, second) | second class (first, second) |",
        "|---|---|---|",
        *[
            f"| {r['name']} | {r['classes'][0][1]}, {r['classes'][0][2]} | "
            f"{r['classes'][1][1]}, {r['classes'][1][2]} |"
            for r in d["classes"]["rows"]
            if not r["name"].startswith("held_by_neither")
        ],
        "",
        *WORLD_HEAD,
        *[_world_row(r["name"], r) for r in d["classes"]["rows"]],
        "",
        "A class difference in one list alone leaves the odds ratio at 1 and the rows equal "
        "to the model's: loss that depends on the action does not by itself break the "
        "two-list estimate. It breaks it when both lists lose the same actions.",
        "",
        "## 4. The simulator's scenarios, the env diff against the rest",
        "",
        "Every three-witness scenario of `artifacts/sim_coverage.json`, including the ones "
        'the other page leaves out because the env diff is not independent of "trace or '
        f'proxy" there. `anchor_g1`; simulated over {d["sim"]["reps"]} replicates.',
        "",
        "| scenario | N | odds ratio | estimate's target / N | exact | ends below | starts above "
        "| simulated ± MCSE | simulated minus exact, in MCSE | `union_count` covers |",
        "|---|---|---|---|---|---|---|---|---|---|",
        *[
            f"| {r['scenario']} | {r['n']} | {_f(r['odds_ratio'], 3)} | "
            f"{_f(r['target_over_truth'], 3)} | {_three(r['anchor_g1'])} | "
            f"{r['simulated_coverage']:.3f} ± {r['simulated_mcse']:.3f} | "
            + (
                f"{r['simulated_minus_exact_in_mcse']:+.2f}"
                if r["simulated_minus_exact_in_mcse"] is not None
                else "—"
            )
            + f" | {_f(r['union_count']['coverage'])} |"
            for r in d["sim"]["rows"]
        ],
        "",
        "## 5. The floor beside every row",
        "",
        f"In all {fl['blocks_where_union_bound_covers_1']} of the {fl['blocks']} worlds above "
        "`union_bound` covers with probability 1: the union of two lists never exceeds the "
        "true count when links are exact, whatever the dependence. `lacuna.floor`'s reading "
        f"of the {fl['interval_readings']} interval figures against it, with no Monte Carlo "
        "error to allow for: "
        + ", ".join(f"{v} *{k}*" for k, v in fl["readings"].items())
        + ". At independence the intervals at or above nominal are: "
        + (
            ", ".join(f"`{e}`" for e in fl["intervals_at_or_above_nominal_at_independence"])
            or "none"
        )
        + " (`ll_sa_hom_scaled` is `ll_sa_hom` with the cutoff scaled).",
        "",
        "How to read that. *Loses* is the repository's rule applied to an exact figure: "
        "under nominal by any amount and under the floor's certainty. It does not say the "
        "floor is the better answer: `union_bound` has no upper end, and the last column of "
        "the tables is how often the union count itself is the true count. It says that an "
        "upper end is bought with a chance of being wrong that the nominal level understates, "
        "and that the chance grows with a dependence the lists cannot show.",
        "",
        "## Not shown",
        "",
        "- Blocks, bursts and shared sessions. They are not a multinomial table; the rig's "
        "runs have them, and part 2's last paragraph is as far as this page goes.",
        "- An estimated dispersion, another interval, a bound that widens with an assumed "
        "odds ratio (`anchor_g2` and above, which `docs/SIM-FINDINGS.md` point 8 treats).",
        "- More than two lists. With three, some dependence is estimable; that is "
        "`ll_bic`'s ground and not this page's.",
        "- Grids chosen before the results. These were chosen after.",
        "",
    ]
    return "\n".join(out)


# --- check -----------------------------------------------------------------------


def _close(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a == b
    if isinstance(a, int | float) and isinstance(b, int | float):
        return abs(a - b) <= tl.CHECK_TOL
    return a == b


def _noted(text: str) -> str | None:
    if START not in text or END not in text:
        return None
    return START + text.split(START, 1)[1].split(END, 1)[0] + END


def cheap_check(d: dict) -> list[str]:
    """What can be held without listing every world again: pins, page, the quoted lines,
    part 1, and that the row at independence is D183's."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if tl.sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    if _noted(SIM_FINDINGS.read_text()) != sim_findings_note(d):
        problems.append(f"{SIM_FINDINGS.relative_to(ROOT)}: the generated lines are not current")
    if record(json.loads(tl.CONFIRM.read_text())) != d["record"]:
        problems.append("part 1 is not the sealed record's")
    ex = json.loads(D183.read_text())["study5"]["exact"]
    one = next(r for r in d["dependence"]["rows"] if r["psi"] == 1.0)
    for name, theirs in (
        ("ll_sa_hom", ex["phi_1"]["ll_sa_hom"]),
        ("anchor_g1", ex["phi_1"]["anchor_g1"]),
        ("chapman", ex["phi_1"]["chapman"]),
        ("ll_sa_hom_scaled", ex["phi_median"]["ll_sa_hom"]),
    ):
        for k in ("coverage", "ends_below_the_true_count", "starts_above_the_true_count"):
            if abs(one[name][k] - theirs[k]) > tl.CHECK_TOL:
                problems.append(f"at independence {name}'s {k} is not D183's")
    return problems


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
        print(
            "two-list dependence (pins, page, quoted lines, part 1):", "STALE" if problems else "ok"
        )
        return 1 if problems else 0
    if a.page:
        d = json.loads(a.out.read_text())
    else:
        d = build(progress=lambda s: print(s, file=sys.stderr, flush=True))
    if a.check:
        if not _close(d, json.loads(a.out.read_text())):
            raise SystemExit(f"{a.out} is not what the listing gives")
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list dependence:", "STALE" if problems else "matches")
        return 1 if problems else 0
    if not a.page:
        a.out.write_text(json.dumps(d, indent=1) + "\n")
    PAGE.write_text(page(d))
    text = SIM_FINDINGS.read_text()
    if _noted(text) is None:
        raise SystemExit(f"{SIM_FINDINGS.relative_to(ROOT)} has no {START} .. {END} lines")
    SIM_FINDINGS.write_text(text.replace(_noted(text), sim_findings_note(d)))
    print(
        f"wrote {a.out.relative_to(ROOT) if a.out.is_absolute() else a.out}, "
        f"{PAGE.relative_to(ROOT)} and the lines of {SIM_FINDINGS.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
