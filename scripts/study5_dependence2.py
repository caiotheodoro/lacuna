"""Three things D145 left open about posthoc6's permutation p-values. Post hoc; D159.

Not registered, no criterion, chosen knowing the results, and no verdict depends on it.

`scripts/study5_dependence.py` (D145) found that the shared sessions barely move the
permutation p-values of `artifacts/robustness/study5-posthoc6.json` (D133), and named what
it did not reach. This script takes three of those limits. It reads
`artifacts/study5/confirm.json`, the pools and the registered plan; it edits none of them,
it regenerates neither D133's artifact nor D145's, and it writes
`artifacts/robustness/study5-dependence-setaside.json` and the generated
`docs/STUDY5-DEPENDENCE-2.md`.

D. The runs set aside. The permutation is exact if the overlaps of the runs kept are
   exchangeable, and the runs set aside on integrity were not set aside at random. Their
   errors are not in the record, but their overlaps are: the plan gives every run's
   schedule from its seed. So (1) whether being set aside went with the planned overlap
   or with the sessions drawn is tested on all planned runs, and (2) the runs set aside
   are put back with their planned overlaps and with errors nobody measured, placed
   wherever among the kept runs' errors moves Spearman's rho furthest, each way. That is
   an identification interval for rho over every completion (an exact maximum by dynamic
   programming, not a search), and the permutation p-value at its end nearer zero is the
   largest any completion gives. It assumes nothing about why a run was set aside. A
   milder case beside it: the errors of the runs set aside placed at random among the
   kept ones, with no relation to the overlap.

E. A drift of the machine. Runs were made one at a time in the plan's order. If the
   machine drifted over those hours, errors drift with it; the overlap, drawn by seed,
   should not. The overlap and the error are each set against the order made, and the
   permutation is made again within blocks of consecutive runs, where a slow drift is
   nearly constant.

F. rho_s for these outcomes. D145 ran the share of variance carried by session terms
   from 0 to 1 because it was not estimated. D112's estimator
   (`study5_posthoc3.dependence`, imported and not edited) is applied to each error.

    PYTHONPATH=src uv run python scripts/study5_dependence2.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence as dep  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402  (sealed; imported, not edited)
import study5_posthoc6 as post6  # noqa: E402
import study5_runs  # noqa: E402

CONFIRM = dep.CONFIRM
OUT = ROOT / "artifacts" / "robustness" / "study5-dependence-setaside.json"
DOC = ROOT / "docs" / "STUDY5-DEPENDENCE-2.md"

CONDITIONS = dep.CONDITIONS
ESTIMATORS = dep.ESTIMATORS
PER_RUN = dep.PER_RUN
PERMUTATIONS = dep.PERMUTATIONS
PLACEMENTS = 2_000
BLOCKS = (2, 4, 8)
SEED = 20261202
ALPHA = 0.05
NOTE = (
    "Post hoc (docs/DECISIONS.md D159): computed after the verdicts of study 5 were read, "
    "knowing the results, with no registered criterion. No verdict depends on it. It "
    "follows D145's sensitivity analysis of the permutation p-values of "
    "study5-posthoc6.json (D133), which were themselves post hoc, into three limits D145 "
    "named. Part D's interval is over errors nobody measured, for runs the registered "
    "integrity rule set aside: it is a bound on what those runs could have done to the "
    "rank correlation, not an estimate with them in, and it does not put them back into "
    "any registered figure. Nothing here is a test of a mechanism."
)
LIMITS = (
    "Part D places the errors of the runs set aside at values distinct from each other and "
    "from every kept run's error; a completion with new ties is not in the interval. It "
    "uses the overlap the plan gives a run set aside, and for some of those runs the "
    "containers' clock was far from the driver's, so the overlap as it happened is not "
    "known.",
    "Part D bounds Spearman's rho and its permutation p-value. It bounds no interval's "
    "coverage and no mean error; scripts/study5_sensitivity.py (D126) has the tipping "
    "point for coverage.",
    "Part D's two tests of whether being set aside went with the overlap or with the "
    "sessions have few runs set aside to work with; a p-value that is not small does not "
    "show that the set-aside was at random.",
    "Part E takes the order of the plan (scripts/study5_runs.py makes runs one at a time "
    "in that order) as the order made; no clock time of a run is read. Blocks of "
    "consecutive runs take out a drift that is slow against a block and nothing faster.",
    "Part F's estimate is D112's, under the additive session model, of the error as it "
    "is; where the error goes with the overlap that share of its variance is in the "
    "denominator too.",
    "A session whose weight depends on the outage, and a term for a pair of sessions, are "
    "still not examined. The overlap was chosen as a variable after the results were "
    "seen, which no p-value repairs. One rig.",
)


def _r(x: float, places: int = 4) -> float:
    return round(float(x), places)


# --- the planned runs of a condition, kept and set aside --------------------------------


def planned_rows(confirm: dict, condition: str) -> list[dict]:
    """Every planned run of the condition in the order made, with its place in the whole
    sequence, its overlap, and its record where it was kept."""
    kept = {r["run"]: r for r in confirm["runs"] if r["condition"] == condition}
    aside = {r["run"] for r in confirm["runs_set_aside"] if r["condition"] == condition}
    out = []
    for place, p in enumerate(study5_runs.runs()):
        if p["condition"] != condition:
            continue
        rec = kept.get(p["run"])
        if (rec is None) != (p["run"] in aside):
            raise SystemExit(f"{p['run']}: neither kept nor set aside, or both")
        if rec is not None and (rec["pool"] != p["pool"] or rec["stress_seed"] != p["seed"]):
            raise SystemExit(f"{p['run']}: the record is not the planned run")
        out.append(
            {
                "run": p["run"],
                "seed": p["seed"],
                "pool": p["pool"],
                "place": place,
                "kept": rec is not None,
                "record": rec,
                # As it happened where there is a record, so that the kept runs alone give
                # D133's figure; as planned where there is none.
                "overlap": post6.overlap_s(rec["schedule"])
                if rec is not None
                else dep.planned_overlap_s(condition, p["seed"]),
            }
        )
    return out


# --- D. the identification interval of a rank correlation -------------------------------


def best_merge(a: list[float], sizes: list[int], b: list[float]) -> tuple[float, list[int]]:
    """The largest sum of weight times rank over ways to place new items among kept ones.

    Kept items come in tie groups in ascending order of outcome: group g has `sizes[g]`
    items whose weights sum to `a[g]`, and each gets the group's mean rank. New items have
    weights `b`, sorted ascending; each takes a rank of its own, outside every group. In a
    best placement the new items are in ascending order of weight among themselves (swap
    two that are not and the sum does not fall), so a placement is a merge of two
    sequences, and the best merge is a dynamic programme over how many of each are placed.

    Returns the sum and the merge: for each unit in rank order, -1 for a kept group or
    the index into `b` of a new item.
    """
    if any(b[i] > b[i + 1] for i in range(len(b) - 1)):
        raise ValueError("new weights are not ascending")
    g, m = len(a), len(b)
    before = np.concatenate([[0], np.cumsum(sizes)])  # kept items before group i
    f = np.full((g + 1, m + 1), -np.inf)
    took_new = np.zeros((g + 1, m + 1), dtype=bool)
    f[0, 0] = 0.0
    for i in range(g + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            best, new = -np.inf, False
            if i > 0:  # group i-1 is the last unit: ranks before + j + 1 .. + sizes
                rank = before[i - 1] + j + (sizes[i - 1] + 1) / 2
                best = f[i - 1, j] + a[i - 1] * rank
            if j > 0:  # new item j-1 is the last unit
                v = f[i, j - 1] + b[j - 1] * (before[i] + j)
                if v > best:
                    best, new = v, True
            f[i, j], took_new[i, j] = best, new
    order: list[int] = []
    i, j = g, m
    while i or j:
        if took_new[i, j]:
            j -= 1
            order.append(j)
        else:
            i -= 1
            order.append(-1)
    return float(f[g, m]), order[::-1]


def complete(x_kept: list[float], y_kept: list[float], x_new: list[float], up: bool) -> list:
    """Outcomes for the new items, as numbers on the scale of the kept outcomes' dense
    ranks, that move the sum of rank(x) * rank(y) as far up (or down) as any can.
    Returns (y for kept, y for new): the kept ones are their dense ranks, so their order
    and their ties are what they were."""
    rx = post6._ranks(list(x_kept) + list(x_new))
    sign = 1.0 if up else -1.0
    values = sorted(set(y_kept))
    dense = {v: i + 1 for i, v in enumerate(values)}
    a = [0.0] * len(values)
    sizes = [0] * len(values)
    for w, y in zip(rx[: len(x_kept)], y_kept, strict=True):
        a[dense[y] - 1] += sign * w
        sizes[dense[y] - 1] += 1
    new = sorted(range(len(x_new)), key=lambda i: sign * rx[len(x_kept) + i])
    b = [sign * rx[len(x_kept) + i] for i in new]
    _, order = best_merge(a, sizes, b)
    y_new = [0.0] * len(x_new)
    groups = 0
    run_of_new = 0
    for unit in order:
        if unit < 0:
            groups += 1
            run_of_new = 0
        else:
            run_of_new += 1
            # strictly between dense ranks `groups` and `groups + 1`, ascending in the run
            y_new[new[unit]] = groups + run_of_new / (len(x_new) + 1)
    return [float(dense[y]) for y in y_kept], y_new


def completed(rows: list[dict], errors: list[float], up: bool, within: bool):
    """(x, y, pool) over all planned runs, the set-aside ones given the outcomes that move
    the rank correlation furthest: of ranks over all runs, or of ranks within pools."""
    kept = [i for i, r in enumerate(rows) if r["kept"]]
    aside = [i for i, r in enumerate(rows) if not r["kept"]]
    x = np.array([r["overlap"] for r in rows])
    pool = np.array([r["pool"] for r in rows])
    y = np.zeros(len(rows))
    err = dict(zip(kept, errors, strict=True))
    strata = [sorted(set(pool))] if not within else [[p] for p in sorted(set(pool))]
    for members in strata:
        k = [i for i in kept if pool[i] in members]
        s = [i for i in aside if pool[i] in members]
        yk, ys = complete([x[i] for i in k], [err[i] for i in k], [x[i] for i in s], up)
        y[k], y[s] = yk, ys
    return x, y, pool


def _pooled(x: np.ndarray, y: np.ndarray, seed: int) -> dict:
    c = post6.rank_correlation([float(v) for v in x], [float(v) for v in y], seed)
    return {"rho": c["spearman_rho"] + 0.0, "p_two_sided": c["p_two_sided"], "seed": seed}


def _within(x: np.ndarray, y: np.ndarray, pool: np.ndarray, seed: int) -> dict:
    c = dep.stratified_permutation(x, y, pool, seed)
    return {
        "rho": c["rho_of_ranks_within_pools"] + 0.0,
        "p_two_sided": c["p_two_sided"],
        "seed": seed,
    }


def interval(rows: list[dict], errors: list[float], within: bool, seed: int) -> dict:
    ends = {}
    for label, up in (("lowest", False), ("highest", True)):
        x, y, pool = completed(rows, errors, up, within)
        ends[label] = _within(x, y, pool, seed) if within else _pooled(x, y, seed)
    lo, hi = ends["lowest"], ends["highest"]
    if lo["rho"] > hi["rho"]:
        raise SystemExit("the interval's ends are the wrong way round")
    if lo["rho"] <= 0 <= hi["rho"]:
        reading = "the sign of rho is not fixed by the runs kept; no completion is ruled out"
        largest = None
    else:
        near = lo if lo["rho"] > 0 else hi
        largest = near["p_two_sided"]
        reading = (
            "below 0.05 whatever the runs set aside would have shown"
            if largest < ALPHA
            else "the sign of rho is fixed; the p-value is not below 0.05 at every completion"
        )
    return {
        "rho_lowest": lo["rho"],
        "rho_highest": hi["rho"],
        "p_two_sided_at_the_lowest": lo["p_two_sided"],
        "p_two_sided_at_the_highest": hi["p_two_sided"],
        "seed": seed,
        "sign_fixed": largest is not None,
        "largest_p_over_completions": largest,
        "reading": reading,
    }


def placed_at_random(rows: list[dict], errors: list[float], seed: int) -> dict:
    """Spearman's rho over all planned runs with the set-aside runs' errors placed at
    random among the kept ones: no relation to the overlap, the milder case."""
    kept = [r["kept"] for r in rows]
    x = [float(r["overlap"]) for r in rows]
    values = sorted(set(errors))
    dense = {v: i + 1.0 for i, v in enumerate(values)}
    rng = np.random.default_rng(seed)
    n_aside = len(rows) - len(errors)
    rhos = np.empty(PLACEMENTS)
    for d in range(PLACEMENTS):
        new = iter(rng.uniform(0.5, len(values) + 0.5, n_aside))
        old = iter(errors)
        y = [dense[next(old)] if k else float(next(new)) for k in kept]
        rhos[d] = post6.spearman(x, y)
    return {
        "placements": PLACEMENTS,
        "seed": seed,
        "rho_median": _r(np.median(rhos), 3),
        "rho_2.5_percent": _r(np.quantile(rhos, 0.025), 3),
        "rho_97.5_percent": _r(np.quantile(rhos, 0.975), 3),
    }


def went_with(rows: list[dict], pools: dict[str, list], seed: int) -> dict:
    """Was being set aside related to the planned overlap, or to the sessions drawn?"""
    x = np.array([r["overlap"] for r in rows])
    aside = np.array([0.0 if r["kept"] else 1.0 for r in rows])
    pool = np.array([r["pool"] for r in rows])
    k = dep.shared_weight(dep.membership(rows, pools)) * PER_RUN
    o = dep.stratified_permutation(x, aside, pool, seed)
    s = post3.dependence(aside, pool, k, seed=seed + 1)
    q = [float(v) for v in np.quantile(x, [0.25, 0.5, 0.75])]
    return {
        "overlap_s_median_of_runs_kept": _r(np.median(x[aside == 0]), 3),
        "overlap_s_median_of_runs_set_aside": _r(np.median(x[aside == 1]), 3),
        "set_aside_by_quarter_of_overlap": [
            int(aside[(x > a) & (x <= b)].sum())
            for a, b in zip([-np.inf, *q], [*q, np.inf], strict=True)
        ],
        "set_aside_against_overlap": {
            "what": (
                "rank correlation within pools of the overlap with being set aside, over "
                "all planned runs; being set aside permuted among the runs of a pool"
            ),
            "rho_of_ranks_within_pools": o["rho_of_ranks_within_pools"],
            "p_two_sided": o["p_two_sided"],
            "permutations": o["permutations"],
            "seed": o["seed"],
        },
        "set_aside_against_sessions": {
            "what": (
                "D112's estimator (study5_posthoc3.dependence) with being set aside in "
                "place of an outcome, over all planned runs: the share of its variance "
                "that goes with which sessions a run drew"
            ),
            "rho": s["rho"],
            "p_one_sided": s["p_one_sided"],
            "permutations": s["permutations"],
            "seed": s["seed"],
        },
    }


def on_the_grid(rho_s: float, upper: float) -> str:
    """Where D112's estimate sits against D145's grid of rho_s, which runs from 0 to 1."""
    if rho_s > 1:
        return (
            "the estimate is above 1, a share the model cannot hold: the estimator is not "
            "held to the model's range, and D145's grid ends at 1"
        )
    if upper > 1:
        return "the estimate is on D145's grid and its upper limit is past the grid's end"
    return "the estimate and its upper limit are on D145's grid, or below it"


# --- E. the order the runs were made in -------------------------------------------------


def blocks_of(place: np.ndarray, count: int) -> np.ndarray:
    """A label per run: which of `count` blocks of consecutive runs, near equal in size."""
    label = np.empty(len(place), dtype=int)
    for b, idx in enumerate(np.array_split(np.argsort(place, kind="stable"), count)):
        label[idx] = b
    return label


def drift(rows: list[dict], x: np.ndarray, errors: dict[str, list[float]], seed: int) -> dict:
    kept = [r for r in rows if r["kept"]]
    place = np.array([r["place"] for r in kept])
    pool = np.array([r["pool"] for r in kept])
    order = [float(v) for v in place]
    out = {
        "overlap_against_order_made": _pooled(x, place, seed),
        "by_estimator": {},
    }
    for j, (label, name) in enumerate(ESTIMATORS):
        y = np.array(errors[label])
        s = seed + 100 * (j + 1)
        by = {}
        for b in BLOCKS:
            c = _within(x, y, blocks_of(place, b), s + b)
            c["smallest_block"] = int(np.bincount(blocks_of(place, b)).min())
            by[str(b)] = c
        cells = np.array([f"{p}/{q}" for p, q in zip(pool, blocks_of(place, 4), strict=True)])
        both = _within(x, y, cells, s + 50)
        both["smallest_cell"] = int(min((cells == c).sum() for c in np.unique(cells)))
        ps = [c["p_two_sided"] for c in by.values()] + [both["p_two_sided"]]
        out["by_estimator"][label] = {
            "estimator": name,
            "error_against_order_made": _pooled(np.array(order), y, s),
            "permuted_within_blocks_of_consecutive_runs": by,
            "permuted_within_pool_and_quarter_of_the_sequence": both,
            "largest_p_over_the_blockings": max(ps),
        }
    return out


# --- the whole ---------------------------------------------------------------------------


def condition(confirm: dict, pools: dict[str, list], name: str, seed: int) -> dict:
    rows = planned_rows(confirm, name)
    kept = [r for r in rows if r["kept"]]
    x = np.array([r["overlap"] for r in kept])
    pool = np.array([r["pool"] for r in kept])
    k = dep.shared_weight(dep.membership(kept, pools)) * PER_RUN
    errors = {
        label: [float(r["record"]["estimates"][est]["error"]) for r in kept]
        for label, est in ESTIMATORS
    }
    by = {}
    for j, (label, est) in enumerate(ESTIMATORS):
        s = seed + 1000 * (j + 1)
        e = errors[label]
        f = post3.dependence(np.array(e), pool, k, seed=s + 7)
        by[label] = {
            "estimator": est,
            "runs_kept_only": {
                "spearman_rho": _r(post6.spearman([float(v) for v in x], e), 3),
                "rho_of_ranks_within_pools": _r(dep.within_pool_rho(x, np.array(e), pool), 3),
                "tied_errors": len(e) - len(set(e)),
            },
            "set_aside_runs_put_back": {
                "ranks_over_all_runs": interval(rows, e, False, s + 1),
                "ranks_within_pools": interval(rows, e, True, s + 2),
                "errors_placed_at_random": placed_at_random(rows, e, s + 3),
            },
            "session_share_of_the_error": {
                "rho_s": f["rho"],
                "rho_s_upper_95": f["rho_upper_95"],
                "p_one_sided": f["p_one_sided"],
                "permutations": f["permutations"],
                "seed": f["seed"],
                "against_d145_s_grid": on_the_grid(f["rho"], f["rho_upper_95"]),
            },
        }
    return {
        "runs_planned": len(rows),
        "runs_kept": len(kept),
        "runs_set_aside": len(rows) - len(kept),
        "runs_set_aside_by_pool": {
            p: sum(1 for r in rows if not r["kept"] and r["pool"] == p)
            for p in sorted({r["pool"] for r in rows})
        },
        "did_being_set_aside_go_with_the_overlap_or_the_sessions": went_with(rows, pools, seed),
        "order_made": drift(rows, x, errors, seed + 500),
        "by_estimator": by,
    }


def summarise(confirm: dict, pools: dict[str, list]) -> dict:
    return {
        "note": NOTE,
        "post_hoc": True,
        "what_is_examined": (
            "by_condition.*.*.overlap_against_error.p_two_sided of "
            "artifacts/robustness/study5-posthoc6.json"
        ),
        "limits": list(LIMITS),
        "permutations": PERMUTATIONS,
        "smallest_p_the_permutations_can_give": _r(1 / (PERMUTATIONS + 1)),
        "blocks": list(BLOCKS),
        "by_condition": {
            c: condition(confirm, pools, c, SEED + 10_000 * i) for i, c in enumerate(CONDITIONS)
        },
    }


# --- the document ------------------------------------------------------------------------


def _p(x: float | None) -> str:
    return "none" if x is None else f"{x:.4f}"


def render(out: dict) -> str:
    """docs/STUDY5-DEPENDENCE-2.md: every number is a cell of the artifact."""
    L: list[str] = [
        "# Study 5: the runs set aside, the order made, and the session share, for the "
        "post hoc permutation p-values",
        "",
        "Generated by `scripts/study5_dependence2.py` from "
        "`artifacts/robustness/study5-dependence-setaside.json`. Do not edit by hand; "
        "`tests/test_study5_dependence2.py` fails if this file is not what the script "
        "writes. It follows `docs/STUDY5-DEPENDENCE.md` (D145) and changes nothing there.",
        "",
        "**Status.** " + out["note"],
        "",
        "## D. The runs set aside",
        "",
        "The registered integrity rule set runs aside, and not at random. Their errors "
        "were never part of the record. Their overlaps are known all the same, because "
        "the plan gives each run's schedule from its seed.",
        "",
        "| condition | planned | kept | set aside | overlap, median, kept / set aside (s) "
        "| set aside, by quarter of overlap "
        "| set aside against overlap: rho within pools (p) "
        "| set aside against sessions: rho (one-sided p) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        w = b["did_being_set_aside_go_with_the_overlap_or_the_sessions"]
        o, s = w["set_aside_against_overlap"], w["set_aside_against_sessions"]
        L.append(
            f"| `{c}` | {b['runs_planned']} | {b['runs_kept']} | {b['runs_set_aside']} "
            f"| {w['overlap_s_median_of_runs_kept']} / {w['overlap_s_median_of_runs_set_aside']} "
            f"| {' / '.join(str(v) for v in w['set_aside_by_quarter_of_overlap'])} "
            f"| {o['rho_of_ranks_within_pools']} ({_p(o['p_two_sided'])}) "
            f"| {s['rho']} ({_p(s['p_one_sided'])}) |"
        )
    L += [
        "",
        "Those two tests have few runs set aside to work with, and a p-value that is not "
        "small does not show a set-aside at random. The bound below does not need one. "
        "Each run set aside is put back with its planned overlap and an error placed "
        "wherever among the kept runs' errors moves Spearman's rho furthest down, then "
        "furthest up. Every completion of the record has its rho between the two, and "
        "where both ends have one sign the permutation p-value at the end nearer zero is "
        "the largest any completion gives. *At random* is the middle 95% of rho when the "
        f"errors are placed at random among the kept ones instead, {PLACEMENTS} times.",
        "",
        "| condition | estimate | rho, runs kept | rho over every completion "
        "| largest p over completions | within pools: rho, runs kept "
        "| rho over every completion | largest p | rho, errors placed at random | reading |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        for e in b["by_estimator"].values():
            k, s = e["runs_kept_only"], e["set_aside_runs_put_back"]
            a, w, r = (
                s["ranks_over_all_runs"],
                s["ranks_within_pools"],
                s["errors_placed_at_random"],
            )
            L.append(
                f"| `{c}` | `{e['estimator']}` | {k['spearman_rho']} "
                f"| {a['rho_lowest']} to {a['rho_highest']} "
                f"| {_p(a['largest_p_over_completions'])} | {k['rho_of_ranks_within_pools']} "
                f"| {w['rho_lowest']} to {w['rho_highest']} "
                f"| {_p(w['largest_p_over_completions'])} "
                f"| {r['rho_2.5_percent']} to {r['rho_97.5_percent']} | {a['reading']} |"
            )
    L += [
        "",
        "*none* in a column of p-values means the interval holds zero, so some completion "
        "has no rank correlation at all and no p-value is bounded away from 1. With "
        f"{out['permutations']} permutations the smallest p-value that can come out is "
        f"{_p(out['smallest_p_the_permutations_can_give'])}.",
        "",
        "## E. The order the runs were made in",
        "",
        "A drift of the machine over the hours of the runs would move the errors with the "
        "order made. It breaks the permutation only if the overlap moved with the order "
        "too. The first table sets each against the order; the second makes the "
        "permutation again with ranks taken, and errors permuted, inside blocks of "
        "consecutive runs, and inside a pool's runs of each quarter of the sequence.",
        "",
        "| condition | overlap against order made: rho (p) | estimate "
        "| error against order made: rho (p) |",
        "|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        d = b["order_made"]
        o = d["overlap_against_order_made"]
        for e in d["by_estimator"].values():
            y = e["error_against_order_made"]
            L.append(
                f"| `{c}` | {o['rho']} ({_p(o['p_two_sided'])}) | `{e['estimator']}` "
                f"| {y['rho']} ({_p(y['p_two_sided'])}) |"
            )
    L += [
        "",
        "| condition | estimate | "
        + " | ".join(f"{n} blocks: rho (p)" for n in out["blocks"])
        + " | pool and quarter: rho (p), smallest cell | largest p |",
        "|---|---|" + "---|" * (len(out["blocks"]) + 2),
    ]
    for c, b in out["by_condition"].items():
        for e in b["order_made"]["by_estimator"].values():
            by = e["permuted_within_blocks_of_consecutive_runs"]
            q = e["permuted_within_pool_and_quarter_of_the_sequence"]
            L.append(
                f"| `{c}` | `{e['estimator']}` | "
                + " | ".join(
                    f"{by[str(n)]['rho']} ({_p(by[str(n)]['p_two_sided'])})" for n in out["blocks"]
                )
                + f" | {q['rho']} ({_p(q['p_two_sided'])}), {q['smallest_cell']} runs "
                f"| {_p(e['largest_p_over_the_blockings'])} |"
            )
    L += [
        "",
        "## F. The session share of these errors",
        "",
        "D145 ran `rho_s`, the share of the variance within a pool that session terms "
        "carry, from 0 to 1 because it had no estimate for these outcomes. This is D112's "
        "estimator on each error, with its approximate upper limit; D145's tables say what "
        "the p-values are at any `rho_s` on the grid.",
        "",
        "| condition | estimate | `rho_s` | upper limit, 95% one-sided | one-sided p for "
        "any session term | against D145's grid |",
        "|---|---|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        for e in b["by_estimator"].values():
            f = e["session_share_of_the_error"]
            L.append(
                f"| `{c}` | `{e['estimator']}` | {f['rho_s']} | {f['rho_s_upper_95']} "
                f"| {_p(f['p_one_sided'])} | {f['against_d145_s_grid']} |"
            )
    L += [
        "",
        "Four estimates and four p-values, with no adjustment for there being four. The "
        "estimator is a slope and is not held between 0 and 1. Where it is past the "
        "grid's end, D145's column at `rho_s` = 1 is as far as the model goes, and what "
        "D145 says of the p-values there is under a model the estimate does not sit "
        "inside.",
    ]
    L += ["", "## What this does not reach", ""]
    L += [f"- {x}" for x in out["limits"]]
    L.append("")
    return "\n".join(L)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--analysis", type=Path, default=CONFIRM)
    p.add_argument("--pools", type=Path, default=study5_runs.POOLS_DIR)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--doc", type=Path, default=DOC)
    a = p.parse_args(argv)
    out = summarise(json.loads(a.analysis.read_text()), study5_runs.load_pools(a.pools))
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    a.doc.write_text(render(out))
    for c, b in out["by_condition"].items():
        s = b["by_estimator"]["without_the_end_state"]["set_aside_runs_put_back"]
        i = s["ranks_over_all_runs"]
        print(
            f"{c}: rho over every completion {i['rho_lowest']} to {i['rho_highest']}, "
            f"largest p {i['largest_p_over_completions']} -> {a.out}"
        )


if __name__ == "__main__":
    main()
