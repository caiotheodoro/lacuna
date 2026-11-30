"""What the shared sessions do to posthoc6's permutation p-values. Post hoc; D140.

Not registered, no criterion, chosen knowing the results, and no verdict depends on it.

`scripts/study5_posthoc6.py` (D133) gives, for `s1` and `s2`, Spearman's rho between the
time both relays were down together and the error of an estimate, with a permutation
p-value, and says of the p-value that it "takes runs as independent, and runs replay
shared sessions". This script says what that caveat costs. It reads
`artifacts/study5/confirm.json`, `artifacts/study5/posthoc3.json` (for two reference
marks), the pools (for which sessions a run replays) and the registered plan of stress
events; it edits none of them, and it writes
`artifacts/robustness/study5-dependence-sensitivity.json` and the generated
`docs/STUDY5-DEPENDENCE.md`.

A. What the permutation needs. A permutation test of "the error does not go with the
   overlap" is exact when the overlaps are exchangeable over the runs given the errors.
   It does not need the errors to be independent of each other. In the plan a run's
   overlap comes from `random.Random(f"{condition}/{seed}")` and its sessions from
   `random.Random(f"draw/{seed}")`, and pools go round by index, so by design the overlap
   is drawn apart from the sessions. Three checks of that on the runs as made: the
   overlap as it happened against the overlap as planned; D112's estimate of session
   dependence applied to the overlap itself; and the same permutation made within pools.
   What no check here reaches: the runs set aside on integrity were not set aside at
   random, and a set-aside that went with both overlap and sessions would break the
   exchangeability.

B. The model of D112 with the overlaps as they are. A run's outcome is its pool's mean,
   plus a term for each of its 24 sessions, plus noise of its own; rho_s is the share of
   the variance within a pool that the session terms carry. For rho_s from 0 to 1 the
   outcomes are drawn under "no relation to the overlap", the overlaps and the sessions
   of each run held as they were, and the observed rho is placed in that distribution.
   Normal terms, and terms with heavy tails (Student's t, 3 degrees of freedom).

C. The worst arrangement. If the overlaps had fallen on the runs in the way that the
   shared sessions punish most, the variance of the rank correlation within pools would
   be larger by `(1 + rho_s * g_max) / (1 + rho_s * g_mean)`: `g_max` the largest
   eigenvalue of a pool's matrix of shared sessions over 24, centred, and `g_mean` the
   mean one, which is what the session terms do to the spread of the outcomes within a
   pool. The p-value at that variance, by a normal approximation, is an upper bound over
   arrangements of the overlap under the model, not over models. The formula is a ratio
   of expectations and the normal curve is an approximation, so the same arrangement is
   also drawn: scores set to that eigenvector, outcomes drawn under the model, and the
   observed rho placed among the draws.

    PYTHONPATH=src uv run python scripts/study5_dependence.py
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

import study5_posthoc3 as post3  # noqa: E402  (sealed; imported, not edited)
import study5_posthoc6 as post6  # noqa: E402
import study5_runs  # noqa: E402

from lacuna.rig.sessions import draw  # noqa: E402
from lacuna.rig.stress import plan  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
POSTHOC3 = ROOT / "artifacts" / "study5" / "posthoc3.json"
OUT = ROOT / "artifacts" / "robustness" / "study5-dependence-sensitivity.json"
DOC = ROOT / "docs" / "STUDY5-DEPENDENCE.md"

CONDITIONS = post6.CONDITIONS
ESTIMATORS = (("without_the_end_state", post6.NO_END_STATE), ("registered", post6.PRIMARY))
PER_RUN = study5_runs.SESSIONS
GRID = tuple(round(0.1 * i, 1) for i in range(11))
FAMILIES = ("normal", "t3")
DRAWS = 10_000
PERMUTATIONS = post6.PERMUTATIONS
SEED = 20261201
ALPHA = 0.05
Z_TWO_SIDED_95 = 1.959963984540054
NOTE = (
    "Post hoc (docs/DECISIONS.md D140): computed after the verdicts of study 5 were read, "
    "knowing the results, with no registered criterion. No verdict depends on it. It is a "
    "sensitivity analysis of the permutation p-values of study5-posthoc6.json (D133), "
    "which were themselves post hoc. Part A rests on the overlap having been drawn apart "
    "from the sessions; parts B and C rest on a model in which a run's outcome is its "
    "pool's mean plus a term for each session it replays plus noise of its own. Neither "
    "is a test of a mechanism, every figure is over all runs of a registered condition, "
    "and none is over a subset of them."
)
LIMITS = (
    "The runs set aside on integrity are not in confirm.json's rows and were not set "
    "aside at random; if being set aside went with both the overlap and the sessions, "
    "the overlaps of the runs kept are not exchangeable and part A does not hold.",
    "Parts B and C hold under the additive session model and say nothing of dependence "
    "of another shape: a term for a pair of sessions, a drift of the machine over the "
    "hours of the runs, or a session whose weight depends on the outage.",
    "Part C's formula is a ratio of expectations and its p-value a normal approximation "
    "applied to ranks; the draws of the same arrangement are the check on both, with "
    "normal terms only. It bounds the arrangement of the overlap, not the model.",
    "rho_s is not estimated for these outcomes. The marks from posthoc3.json are D112's "
    "estimate and upper limit for the signed error of ll_sa_hom in s1, set beside the "
    "grid for scale and used in no computation.",
    "One rig, and the pools of 72 sessions as recorded: a p-value here is about these "
    "runs and these sessions and is not a statement about sessions not recorded.",
)


def _r(x: float, places: int = 4) -> float:
    return round(float(x), places)


# --- the runs, their sessions and their overlaps -------------------------------------


def rows(confirm: dict, condition: str) -> list[dict]:
    """The condition's runs in confirm.json's order, each with its plan's seed and pool."""
    planned = {r["run"]: r for r in study5_runs.runs()}
    out = []
    for r in confirm["runs"]:
        if r["condition"] != condition:
            continue
        p = planned[r["run"]]
        if p["pool"] != r["pool"] or p["seed"] != r["stress_seed"]:
            raise SystemExit(f"{r['run']}: the record is not the planned run")
        out.append({**r, "seed": p["seed"]})
    return out


def membership(runs: list[dict], pools: dict[str, list]) -> np.ndarray:
    """m[r, s] = 1 where run r replays session s; a column for each session of each pool."""
    column: dict[tuple[str, str], int] = {}
    for pool in sorted(pools):
        for name in sorted({s.session for s in pools[pool]}):
            column[(pool, name)] = len(column)
    m = np.zeros((len(runs), len(column)))
    for i, r in enumerate(runs):
        drawn = {s.session for s in draw(pools[r["pool"]], PER_RUN, r["seed"])}
        if len(drawn) != PER_RUN:
            raise SystemExit(f"{r['run']}: {len(drawn)} sessions, not {PER_RUN}")
        for name in drawn:
            m[i, column[(r["pool"], name)]] = 1.0
    return m


def planned_overlap_s(condition: str, seed: int) -> float:
    events = [
        {"at_s": e.at_s, "action": e.action, "service": e.service} for e in plan(condition, seed)
    ]
    return post6.overlap_s(events)


# --- statistics -----------------------------------------------------------------------


def ranks_within(x: np.ndarray, pool: np.ndarray) -> np.ndarray:
    """Ranks taken inside each pool (ties at their mean rank), centred on the pool's mean."""
    out = np.zeros(len(x))
    for p in np.unique(pool):
        idx = np.flatnonzero(pool == p)
        r = np.array(post6._ranks([float(v) for v in x[idx]]))
        out[idx] = r - r.mean()
    return out


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    den = math.sqrt(float(a @ a) * float(b @ b))
    return float(a @ b) / den if den > 0 else float("nan")


def within_pool_rho(x: np.ndarray, y: np.ndarray, pool: np.ndarray) -> float:
    """The correlation of ranks taken within pools: a pool's level moves neither side."""
    return _cosine(ranks_within(x, pool), ranks_within(y, pool))


def stratified_permutation(x: np.ndarray, y: np.ndarray, pool: np.ndarray, seed: int) -> dict:
    """Two-sided p for the within-pool rho, permuting outcomes among the runs of a pool."""
    a, b = ranks_within(x, pool), ranks_within(y, pool)
    rho = _cosine(a, b)
    rng = np.random.default_rng(seed)
    idx = [np.flatnonzero(pool == p) for p in np.unique(pool)]
    extreme = 0
    d = b.copy()
    for _ in range(PERMUTATIONS):
        for i in idx:
            d[i] = b[rng.permutation(i)]
        extreme += abs(_cosine(a, d)) >= abs(rho) - 1e-12
    return {
        "rho_of_ranks_within_pools": _r(rho, 3),
        "permutations": PERMUTATIONS,
        "seed": seed,
        "p_two_sided": _r((extreme + 1) / (PERMUTATIONS + 1)),
    }


def shared_weight(m: np.ndarray) -> np.ndarray:
    """k / 24 for two runs, 0 on the diagonal: the correlation of two runs at rho_s = 1."""
    w = m @ m.T / PER_RUN
    np.fill_diagonal(w, 0.0)
    return w


def alignment(a: np.ndarray, w: np.ndarray) -> float:
    """g with var(a'y) = (1 + rho_s * g) * var under independence, for scores a."""
    return float(a @ w @ a) / float(a @ a)


def alignments(w: np.ndarray, pool: np.ndarray) -> tuple[float, float]:
    """(g_max, g_mean) over scores centred within pools: the largest eigenvalue of a
    pool's centred matrix of shared weights, and the mean one over the n - pools
    directions left, which is what the session terms do to the spread within pools."""
    best, trace, dof = 0.0, 0.0, 0
    for p in np.unique(pool):
        idx = np.flatnonzero(pool == p)
        c = np.eye(len(idx)) - 1.0 / len(idx)
        eig = np.linalg.eigvalsh(c @ w[np.ix_(idx, idx)] @ c)
        best = max(best, float(eig[-1]))
        trace += float(eig.sum())
        dof += len(idx) - 1
    return best, trace / dof


def worst_scores(w: np.ndarray, pool: np.ndarray) -> np.ndarray:
    """Scores, centred within pools, at the largest alignment: the eigenvector of it in
    the pool that has it, and zero in the other pools."""
    best, out = -math.inf, np.zeros(len(pool))
    for p in np.unique(pool):
        idx = np.flatnonzero(pool == p)
        c = np.eye(len(idx)) - 1.0 / len(idx)
        vals, vecs = np.linalg.eigh(c @ w[np.ix_(idx, idx)] @ c)
        if vals[-1] > best:
            best = float(vals[-1])
            out = np.zeros(len(pool))
            out[idx] = vecs[:, -1]
    return out


def worst_null(
    a: np.ndarray, pool: np.ndarray, m: np.ndarray, rho_s: float, seed: int, draws: int = DRAWS
) -> np.ndarray:
    """|rho| of scores `a` against the ranks within pools of outcomes drawn under the
    model with no relation to them, sorted. Ranks within pools take out the pools' means
    and the scale, so the draws need neither."""
    rng = np.random.default_rng(seed)
    y = rng.standard_normal((draws, m.shape[1])) @ m.T * math.sqrt(rho_s / PER_RUN)
    y += rng.standard_normal((draws, len(a))) * math.sqrt(1 - rho_s)
    b = np.zeros_like(y)
    for p in np.unique(pool):
        idx = np.flatnonzero(pool == p)
        r = y[:, idx].argsort(axis=1).argsort(axis=1).astype(float)
        b[:, idx] = r - r.mean(axis=1, keepdims=True)
    null = b @ a / np.sqrt((b**2).sum(axis=1) * float(a @ a))
    return np.sort(np.abs(null))


def inflation(rho_s: float, g: float, g_mean: float) -> float:
    """The variance of the rank correlation within pools against independent runs, under
    the model: the numerator's variance over the outcomes' spread within pools."""
    return (1 + rho_s * g) / (1 + rho_s * g_mean)


def normal_p_two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def worst_case(
    rho_within: float,
    n: int,
    pools: int,
    g_max: float,
    g_mean: float,
    nulls: dict[str, np.ndarray],
) -> dict:
    """The p-value of the within-pool rho at the worst arrangement: by the normal curve
    at the formula's variance, and among the draws of that arrangement (`nulls`, sorted
    |rho| by rho_s)."""
    dof = n - pools
    z0 = abs(rho_within) * math.sqrt(dof)
    by = {}
    for r in GRID:
        null = nulls[f"{r:.1f}"]
        extreme = len(null) - int(np.searchsorted(null, abs(rho_within) - 1e-12, side="left"))
        by[f"{r:.1f}"] = {
            "variance_inflation": _r(inflation(r, g_max, g_mean), 3),
            "p_two_sided_normal": _r(
                normal_p_two_sided(z0 / math.sqrt(inflation(r, g_max, g_mean))), 6
            ),
            "variance_inflation_in_the_draws": _r(float((null**2).mean()) * dof, 3),
            "abs_rho_exceeded_in_5_percent_of_the_draws": _r(np.quantile(null, 1 - ALPHA)),
            "p_two_sided_in_the_draws": _r((extreme + 1) / (len(null) + 1)),
        }
    # inflation(rho_s) = (z0 / z_alpha)^2, solved for rho_s; inflation rises with rho_s.
    need = (z0 / Z_TWO_SIDED_95) ** 2
    if need < 1:
        reading = "not below 0.05 at any rho_s, independence included"
        breaking_out = None
    elif need > inflation(1.0, g_max, g_mean):
        reading = "below 0.05 at every rho_s from 0 to 1"
        breaking_out = None
    else:
        reading = "below 0.05 up to the rho_s given, and not above it"
        breaking_out = _r((need - 1) / (g_max - need * g_mean), 3)
    return {
        "largest_alignment": _r(g_max, 3),
        "mean_alignment": _r(g_mean, 3),
        "z_under_independence": _r(z0, 3),
        "by_rho_s": by,
        "rho_s_at_which_p_reaches_0.05": breaking_out,
        "reading": reading,
        "p_at_rho_s_1": by["1.0"]["p_two_sided_normal"],
        "draws": DRAWS,
        "largest_p_in_the_draws_over_the_grid": max(
            c["p_two_sided_in_the_draws"] for c in by.values()
        ),
    }


def _terms(rng: np.random.Generator, family: str, shape: tuple[int, int]) -> np.ndarray:
    """Draws with mean 0 and variance 1."""
    if family == "normal":
        return rng.standard_normal(shape)
    if family == "t3":
        return rng.standard_t(3, shape) / math.sqrt(3.0)
    raise ValueError(family)


def simulated_null(
    x: np.ndarray,
    y: np.ndarray,
    pool: np.ndarray,
    m: np.ndarray,
    rho_s: float,
    family: str,
    seed: int,
    draws: int = DRAWS,
) -> dict:
    """Spearman's rho of the overlaps as they are against outcomes drawn under the model
    with no relation to the overlap: the pools' means and the spread within pools are the
    observed ones, and the sessions of each run are the ones it replayed."""
    rng = np.random.default_rng(seed)
    mean = np.zeros(len(y))
    resid = np.zeros(len(y))
    for p in np.unique(pool):
        idx = pool == p
        mean[idx] = y[idx].mean()
        resid[idx] = y[idx] - mean[idx]
    sd = math.sqrt(float(resid @ resid) / (len(y) - len(np.unique(pool))))
    session = _terms(rng, family, (draws, m.shape[1])) @ m.T * math.sqrt(rho_s / PER_RUN)
    own = _terms(rng, family, (draws, len(y))) * math.sqrt(1 - rho_s)
    drawn = mean + sd * (session + own)
    ry = drawn.argsort(axis=1).argsort(axis=1).astype(float)
    ry -= ry.mean(axis=1, keepdims=True)
    rx = np.array(post6._ranks([float(v) for v in x]))
    rx -= rx.mean()
    null = ry @ rx / np.sqrt((ry**2).sum(axis=1) * float(rx @ rx))
    observed = post6.spearman([float(v) for v in x], [float(v) for v in y])
    extreme = int((np.abs(null) >= abs(observed) - 1e-12).sum())
    return {
        "sd_of_rho_under_the_null": _r(null.std(ddof=1)),
        "variance_against_independent_runs": _r(null.var(ddof=1) * (len(y) - 1), 3),
        "abs_rho_exceeded_in_5_percent": _r(np.quantile(np.abs(null), 1 - ALPHA)),
        "p_two_sided": _r((extreme + 1) / (draws + 1)),
    }


# --- one condition ---------------------------------------------------------------------


def estimator_block(
    runs: list[dict],
    estimator: str,
    x: np.ndarray,
    pool: np.ndarray,
    m: np.ndarray,
    w: np.ndarray,
    g_max: float,
    g_mean: float,
    nulls: dict[str, np.ndarray],
    seed: int,
) -> dict:
    y = np.array([r["estimates"][estimator]["error"] for r in runs], dtype=float)
    as_published = post6.rank_correlation([float(v) for v in x], [float(v) for v in y])
    stratified = stratified_permutation(x, y, pool, seed)
    g = alignment(ranks_within(x, pool), w)
    simulated = {
        family: {
            f"{r:.1f}": simulated_null(x, y, pool, m, r, family, seed + 1 + i + 100 * f)
            for i, r in enumerate(GRID)
        }
        for f, family in enumerate(FAMILIES)
    }
    ps = [c["p_two_sided"] for fam in simulated.values() for c in fam.values()]
    inflations = [
        c["variance_against_independent_runs"] for fam in simulated.values() for c in fam.values()
    ]
    return {
        "estimator": estimator,
        "runs_taken_as_independent": {
            "source": "scripts/study5_posthoc6.rank_correlation, as in study5-posthoc6.json",
            "spearman_rho": as_published["spearman_rho"],
            "p_two_sided": as_published["p_two_sided"],
            "permutations": as_published["permutations"],
            "seed": as_published["seed"],
        },
        "permuted_within_pools": stratified,
        "session_model_with_the_overlaps_as_they_are": {
            "alignment_of_the_overlap_with_shared_sessions": _r(g, 4),
            "variance_inflation_at_rho_s_1_by_the_formula": _r(inflation(1.0, g, g_mean), 3),
            "draws": DRAWS,
            "simulated": simulated,
            "largest_p_over_the_grid_and_both_families": max(ps),
            "smallest_p_a_simulation_of_this_size_can_give": _r(1 / (DRAWS + 1)),
            "variance_against_independent_runs_least": min(inflations),
            "variance_against_independent_runs_most": max(inflations),
        },
        "worst_arrangement_of_the_overlap": worst_case(
            stratified["rho_of_ranks_within_pools"],
            len(runs),
            len(np.unique(pool)),
            g_max,
            g_mean,
            nulls,
        ),
    }


def condition(confirm: dict, pools: dict[str, list], name: str, seed: int) -> dict:
    runs = rows(confirm, name)
    pool = np.array([r["pool"] for r in runs])
    m = membership(runs, pools)
    w = shared_weight(m)
    x = np.array([post6.overlap_s(r["schedule"]) for r in runs])
    planned = np.array([planned_overlap_s(name, r["seed"]) for r in runs])
    k = w * PER_RUN
    same = (pool[:, None] == pool[None, :]) & ~np.eye(len(runs), dtype=bool)
    # D112's estimator of session dependence, on the overlap's ranks in place of an outcome.
    dep = post3.dependence(ranks_within(x, pool), pool, k, seed=seed)
    planned_runs = [r for r in study5_runs.runs() if r["condition"] == name]
    refused = sum(bool(study5_runs.refusals(r, pools[r["pool"]])) for r in planned_runs)
    g_max, g_mean = alignments(w, pool)
    worst = worst_scores(w, pool)
    nulls = {f"{r:.1f}": worst_null(worst, pool, m, r, seed + 500 + i) for i, r in enumerate(GRID)}
    return {
        "runs": len(runs),
        "runs_planned": len(planned_runs),
        "runs_planned_and_not_in_the_rows": len(planned_runs) - len(runs),
        "planned_runs_the_driver_would_refuse_for_sessions_or_schedule": refused,
        "runs_by_pool": {p: int((pool == p).sum()) for p in np.unique(pool)},
        "sessions_a_run": PER_RUN,
        "sessions_two_runs_of_a_pool_share": {
            "pairs": int(same.sum() // 2),
            "mean": _r(k[same].mean(), 3),
            "least": int(k[same].min()),
            "most": int(k[same].max()),
        },
        "is_the_overlap_drawn_apart_from_the_sessions": {
            "by_design": (
                "lacuna.rig.stress.plan seeds random.Random with '<condition>/<seed>', "
                "lacuna.rig.sessions.draw with 'draw/<seed>'; pools go round by run index"
            ),
            "overlap_as_it_happened_minus_as_planned_s": {
                "largest_abs": _r(np.abs(x - planned).max(), 3),
                "rank_correlation": _r(
                    post6.spearman([float(v) for v in x], [float(v) for v in planned]), 4
                ),
            },
            "session_dependence_of_the_overlap_itself": {
                "what": (
                    "D112's estimator (study5_posthoc3.dependence) with the overlap's "
                    "ranks within pools in place of an outcome: the share of the "
                    "overlap's variance that goes with which sessions a run drew"
                ),
                "rho": dep["rho"],
                "p_one_sided": dep["p_one_sided"],
                "permutations": dep["permutations"],
                "seed": dep["seed"],
            },
        },
        "largest_alignment_any_overlap_could_have": _r(g_max, 3),
        "mean_alignment": _r(g_mean, 3),
        "by_estimator": {
            label: estimator_block(
                runs, est, x, pool, m, w, g_max, g_mean, nulls, seed + 1000 * (j + 1)
            )
            for j, (label, est) in enumerate(ESTIMATORS)
        },
    }


def summarise(confirm: dict, pools: dict[str, list], posthoc3: dict) -> dict:
    err = posthoc3["dependence_between_runs"]["by_outcome"]["error"]
    return {
        "note": NOTE,
        "post_hoc": True,
        "what_is_examined": (
            "by_condition.*.*.overlap_against_error.p_two_sided of "
            "artifacts/robustness/study5-posthoc6.json"
        ),
        "limits": list(LIMITS),
        "rho_s_grid": list(GRID),
        "permutations": PERMUTATIONS,
        "draws": DRAWS,
        "smallest_p_the_permutations_can_give": _r(1 / (PERMUTATIONS + 1)),
        "p_values_simulated_for_each_estimate": len(GRID) * len(FAMILIES),
        "families": {"normal": "standard normal terms", "t3": "Student's t, 3 df, scaled"},
        "reference_marks_from_posthoc3": {
            "what": "D112, s1, signed error of ll_sa_hom; for scale, used in no computation",
            "rho": err["rho"],
            "rho_upper_95": err["rho_upper_95"],
        },
        "by_condition": {
            c: condition(confirm, pools, c, SEED + 10_000 * i) for i, c in enumerate(CONDITIONS)
        },
    }


# --- the document ----------------------------------------------------------------------


def _p(x: float) -> str:
    if x == 0:
        return "under 1e-06"
    return f"{x:.4f}" if x >= 0.0001 else f"{x:.1e}"


def render(out: dict) -> str:
    """docs/STUDY5-DEPENDENCE.md: every number is a cell of the artifact."""
    ref = out["reference_marks_from_posthoc3"]
    L: list[str] = [
        "# Study 5: what shared sessions do to the post hoc permutation p-values",
        "",
        "Generated by `scripts/study5_dependence.py` from "
        "`artifacts/robustness/study5-dependence-sensitivity.json`. Do not edit by hand; "
        "`tests/test_study5_dependence.py` fails if this file is not what the script writes.",
        "",
        "**Status.** " + out["note"],
        "",
        "## The caveat",
        "",
        "`artifacts/robustness/study5-posthoc6.json` (D133) gives Spearman's rho between the "
        "time both relays were down together and the error of an estimate, with a "
        'permutation p-value that "takes runs as independent". Runs of a pool replay 24 '
        "of its 72 sessions, so they are not independent. Three questions follow, and they "
        "have different answers.",
        "",
        "- **A. Does the permutation need independent runs?** No. It needs the overlaps to "
        "be exchangeable over the runs whatever the errors are, which holds if the overlap "
        "was drawn apart from the sessions. The table under A checks that on the runs as "
        "made.",
        "- **B. Under D112's model of session terms, with the overlaps as they fell, where "
        "does the observed rho sit?** `rho_s` is the share of the variance within a pool "
        "that the session terms carry; it is not estimated for these outcomes, so it is "
        "run from 0 to 1.",
        "- **C. Had the overlaps fallen as badly as they could on the shared sessions, "
        "would the p-value survive?** A bound over arrangements, under the same model, by "
        "a normal approximation.",
        "",
        f"For scale: D112 estimated `rho_s` at {ref['rho']} for the signed error of the "
        f"registered estimate in `s1`, with an approximate upper limit of "
        f"{ref['rho_upper_95']} (`artifacts/study5/posthoc3.json`). Those are marks beside "
        "the grid and enter no computation here.",
        "",
        "## A. Is the overlap drawn apart from the sessions?",
        "",
        "By design it is: the plan of stress events and the draw of sessions use separate "
        "generators seeded from separate strings, and pools go round by run index.",
        "",
        "| condition | runs (planned) | sessions two runs of a pool share, mean (least to most) "
        "| overlap as it happened minus as planned, largest (s) "
        "| session dependence of the overlap itself: rho (one-sided p) "
        "| planned runs the driver would refuse |",
        "|---|---|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        sh = b["sessions_two_runs_of_a_pool_share"]
        chk = b["is_the_overlap_drawn_apart_from_the_sessions"]
        dep = chk["session_dependence_of_the_overlap_itself"]
        L.append(
            f"| `{c}` | {b['runs']} ({b['runs_planned']}) | {sh['mean']} ({sh['least']} to "
            f"{sh['most']}) | {chk['overlap_as_it_happened_minus_as_planned_s']['largest_abs']} "
            f"| {dep['rho']} ({dep['p_one_sided']}) "
            f"| {b['planned_runs_the_driver_would_refuse_for_sessions_or_schedule']} |"
        )
    L += [
        "",
        "The session dependence of the overlap is D112's estimator "
        "(`study5_posthoc3.dependence`) given the overlap's ranks in place of an outcome. "
        "The estimate is imprecise where runs are few. A p-value that is not small is what "
        "a draw apart from the sessions gives; it does not prove one.",
        "",
        "The same statistic with ranks taken within pools and outcomes permuted among the "
        "runs of one pool only, so that a pool's level can make no part of it:",
        "",
        "| condition | estimate | rho, runs as independent (p, D133) "
        "| rho of ranks within pools (p, permuted within pools) |",
        "|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        for e in b["by_estimator"].values():
            a, s = e["runs_taken_as_independent"], e["permuted_within_pools"]
            L.append(
                f"| `{c}` | `{e['estimator']}` | {a['spearman_rho']} ({_p(a['p_two_sided'])}) "
                f"| {s['rho_of_ranks_within_pools']} ({_p(s['p_two_sided'])}) |"
            )
    L += [
        "",
        f"With {out['permutations']} permutations the smallest p-value that can come out is "
        f"{_p(out['smallest_p_the_permutations_can_give'])}.",
        "",
        "## B. The session model, with the overlaps as they fell",
        "",
        "Outcomes are drawn with no relation to the overlap: each pool's observed mean, "
        "plus a term for each session the run replayed, plus noise of its own, scaled to "
        "the observed spread within pools. *Alignment* is `g` for the overlap's ranks as "
        "they are, where the session terms multiply the variance of the sum of scores "
        "times outcomes by `1 + rho_s * g`; they multiply the spread of the outcomes within "
        "a pool by `1 + rho_s * g_mean`, and the correlation's variance by the ratio of the "
        "two. *Variance ratio* is the variance of Spearman's rho over the draws against "
        f"`1 / (n - 1)`, its least and most over the {len(out['rho_s_grid'])} values of "
        "`rho_s` and both families of terms; *largest p* is the largest of the "
        f"{out['p_values_simulated_for_each_estimate']} p-values, and with {out['draws']} "
        "draws none can be smaller than "
        f"{_p(round(1 / (out['draws'] + 1), 4))}.",
        "",
        "| condition | estimate | observed rho | alignment `g` (`g_mean`) "
        "| variance ratio, least to most "
        "| \\|rho\\| exceeded in 5% of draws at `rho_s` 0 / 0.5 / 1 (normal) | largest p |",
        "|---|---|---|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        for e in b["by_estimator"].values():
            gm = b["mean_alignment"]
            s = e["session_model_with_the_overlaps_as_they_are"]
            n = s["simulated"]["normal"]
            crit = " / ".join(
                str(n[k]["abs_rho_exceeded_in_5_percent"]) for k in ("0.0", "0.5", "1.0")
            )
            L.append(
                f"| `{c}` | `{e['estimator']}` | {e['runs_taken_as_independent']['spearman_rho']} "
                f"| {s['alignment_of_the_overlap_with_shared_sessions']} ({gm}) "
                f"| {s['variance_against_independent_runs_least']} to "
                f"{s['variance_against_independent_runs_most']} | {crit} "
                f"| {_p(s['largest_p_over_the_grid_and_both_families'])} |"
            )
    L += [
        "",
        "## C. The worst arrangement of the overlap",
        "",
        "The largest alignment any scores centred within pools could have, `g_max`, is the "
        "largest eigenvalue of a pool's centred matrix of shared sessions over 24. The "
        "p-value is the normal one for the rho of ranks within pools with its variance "
        "multiplied by `(1 + rho_s * g_max) / (1 + rho_s * g_mean)`. Two runs of a pool "
        "share about a third of their sessions whichever two they are, so most of what "
        "the sessions do is move a pool's runs together, which a correlation within pools "
        "does not see; the mean over runs that the registered coverage bound rests on "
        "does see it (D112), and nothing here bears on that bound.",
        "",
        "The formula is a ratio of expectations and the normal curve an approximation, so "
        "the arrangement is also drawn: scores set to the eigenvector of `g_max`, outcomes "
        f"drawn under the model {out['draws']} times at each `rho_s`, the observed rho "
        "placed among the draws. *In the draws* is that variance and that p-value, the "
        "largest over the grid.",
        "",
        "| condition | estimate | rho of ranks within pools | `g_max` "
        "| variance multiplied by, at `rho_s` 1 (in the draws) "
        "| p at `rho_s` 0 | 0.2 | 0.5 | 1 | `rho_s` at which p reaches 0.05 "
        "| largest p in the draws |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for c, b in out["by_condition"].items():
        for e in b["by_estimator"].values():
            w = e["worst_arrangement_of_the_overlap"]
            ps = " | ".join(
                _p(w["by_rho_s"][k]["p_two_sided_normal"]) for k in ("0.0", "0.2", "0.5", "1.0")
            )
            br = w["rho_s_at_which_p_reaches_0.05"]
            L.append(
                f"| `{c}` | `{e['estimator']}` "
                f"| {e['permuted_within_pools']['rho_of_ranks_within_pools']} "
                f"| {w['largest_alignment']} | {w['by_rho_s']['1.0']['variance_inflation']} "
                f"({w['by_rho_s']['1.0']['variance_inflation_in_the_draws']}) | {ps} "
                f"| {br if br is not None else w['reading']} "
                f"| {_p(w['largest_p_in_the_draws_over_the_grid'])} |"
            )
    L += ["", "## What this does not reach", ""]
    L += [f"- {x}" for x in out["limits"]]
    L += [
        "",
        "## Other permutation p-values in the tree",
        "",
        "`artifacts/study5/posthoc3.json` and `posthoc4.json` (D112, D118) permute outcomes "
        "among the runs of a pool to test for the session term itself. Their null is that "
        "there is none, under which the runs of a pool are exchangeable, so those p-values "
        "do not take for granted what they test; they are not examined here.",
        "",
    ]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--analysis", type=Path, default=CONFIRM)
    p.add_argument("--posthoc3", type=Path, default=POSTHOC3)
    p.add_argument("--pools", type=Path, default=study5_runs.POOLS_DIR)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--doc", type=Path, default=DOC)
    a = p.parse_args(argv)
    out = summarise(
        json.loads(a.analysis.read_text()),
        study5_runs.load_pools(a.pools),
        json.loads(a.posthoc3.read_text()),
    )
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    a.doc.write_text(render(out))
    for c, b in out["by_condition"].items():
        e = b["by_estimator"]["without_the_end_state"]
        print(
            f"{c}, {e['estimator']}: p within pools "
            f"{e['permuted_within_pools']['p_two_sided']}, worst arrangement at rho_s 1 "
            f"{e['worst_arrangement_of_the_overlap']['p_at_rho_s_1']} -> {a.out}"
        )


if __name__ == "__main__":
    main()
