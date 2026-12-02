#!/usr/bin/env python3
"""What the two-list profile interval covers when its own model is true, with no simulation.

Post hoc; D178. Not registered, no criterion, written knowing the results, and no verdict
depends on it. Nothing registered, sealed or frozen is edited: `artifacts/study5/confirm.json`
and `artifacts/sim_coverage.json` are read, and the output is
`artifacts/robustness/two-list-exact-coverage.json`, outside `artifacts/study5/` (D131).

The objection it answers. Every coverage figure in this repository is a share of draws: of
simulated tables, of loss realisations over recorded episodes, of rig runs. Each mixes two
things, how the interval behaves when its assumptions hold and how far the data are from
them, and none separates them. `docs/SIM-FINDINGS.md` point 5 saw the two-list interval
(`anchor_g1`) cover 0.91 to 0.96 where its assumption held, guessed that the profile
interval is "a little narrow", and left it open. Study 5's registered estimator,
`ll_sa_hom`, is the same two-list likelihood (some telemetry log against the end state)
with its cutoff scaled by a dispersion, and the estimate `lacuna estimate` prints on that
layout is the same again. So a reader can ask of 269 of 277: against what? Nominal is
0.95 only if the interval covers 0.95 when the model is true.

That question needs no simulator. Under the model the table has three observed cells
(first list only, second list only, both) and is one multinomial draw given the true count
N and the two capture rates. For a given N every table can be listed, the interval
computed on each, and the probabilities of the tables whose interval holds N added up.
The result is the coverage itself, not an estimate of it: no seed, no replicate, no Monte
Carlo error.

What is computed, for three intervals:
- `ll_sa_hom` at a fixed dispersion `phi` (1 is the plain profile interval);
- `anchor_g1`, the same profile with `bounds.anchor_bounds`' guards;
- `chapman`, the Wald interval of `baselines.chapman` (study 5's `chapman_te`).
A table's verdict is decided from the model's closed-form profile log-likelihood (the one
`scripts/study5_exact_profile.py` documents, D153), vectorised over tables. It is the
library's verdict: `validate` compares it with `sa_hom.sa_hom`, `bounds.anchor_bounds`
and `baselines.chapman` themselves on every table of a small N and on a seeded sample of
tables at study 5's size, and the artifact records the comparison. A table whose verdict
sits within `KNIFE` of the cutoff in log-likelihood, or whose true count is past the
library's cap, is handed to the library function itself.

Parts of the artifact:
1. `study5`: the model's world at study 5's primary condition: the median true count and
   the two average capture rates of the scored `s1` runs, read from the sealed record.
   Exact coverage at `phi` = 1 and at the median `phi` the sealed record holds, beside
   what the runs showed. The world is the model's, not the rig's: the rig loses records in
   blocks, and that difference is the point of setting the two side by side.
2. `curve`: the same rates at other true counts.
3. `grid`: a grid of counts and rates, chosen by the author of D178 and not by any
   registration.
4. `sim_anchor`: the scenarios of `artifacts/sim_coverage.json` in which the env diff is
   independent of the other two witnesses taken together, so that `anchor_g1`'s
   assumption holds exactly. Exact coverage beside the simulated one and its Monte Carlo
   error. This answers the "why" of `docs/SIM-FINDINGS.md` point 5 (the interval, and not
   the scenario, is short of nominal there) and leaves its open item, another interval,
   open.
5. `fresh_draws`: the same scenarios drawn again from `sim.Scenario.sample` at a seed of
   this script's, more often than the sweep drew them, with `bounds.anchor_bounds` itself
   on every table. It is the check of this script against draws and a fit it did not
   make: the listing and the draws must agree within the draws' error. `--check` allows
   the count of covered draws to move by `FRESH_SLACK`, since the fit is iterated and a
   table at the cutoff may fall either way on another machine (D169).

What it does not do. It says nothing about any run, episode or log: only about the
interval when independence and equal capture hold. It does not try another interval
(mid-p, a Bayesian one, a score interval): the open item named two and none is tried.
The dispersion is held fixed, not estimated from sessions as the registered estimator
does; an estimated `phi` is floored at 1, so it can only widen the `phi` = 1 interval.
Part 1 is one world: every run is given the same two rates, the average ones. The runs'
own rates differ and are not listed one by one.

    PYTHONPATH=src uv run python scripts/two_list_exact_coverage.py            # writes both
    PYTHONPATH=src uv run python scripts/two_list_exact_coverage.py --check    # compares
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

from lacuna import sim  # noqa: E402
from lacuna.estimators import baselines, bounds, loglinear  # noqa: E402
from lacuna.estimators import sa_hom as library  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
SIM = ROOT / "artifacts" / "sim_coverage.json"
OUT = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
PAGE = ROOT / "docs" / "TWO-LIST-EXACT-COVERAGE.md"
PINNED = (
    "artifacts/study5/confirm.json",
    "artifacts/sim_coverage.json",
    "src/lacuna/estimators/sa_hom.py",
    "src/lacuna/estimators/bounds.py",
    "src/lacuna/estimators/baselines.py",
    "src/lacuna/estimators/loglinear.py",
    "src/lacuna/sim.py",
)
CONDITION = "s1"
NOMINAL = 0.95
BAR = 0.90  # the repository's bar on simulated coverage (README, "Status")
ESTIMATORS = ("ll_sa_hom", "anchor_g1", "chapman")
# A verdict closer to the cutoff than this, in log-likelihood, is the library's to give:
# the fitted profile and the closed form agree to about 1e-11 (D153).
KNIFE = 1e-7
# A table the closed form does not decide and that is less likely than this is not sent
# to the library; its probability is added to `undecided_mass`, which bounds the error.
SLOW_FLOOR = 1e-15
# The design of parts 2 and 3. Chosen by the author of D178, after the results of every
# study were known; no registration names them.
CURVE_COUNTS = (*range(10, 151), *range(160, 401, 20))
GRID_COUNTS = (25, 50, 100, 200, 400)
GRID_P_LOGS = (0.5, 0.7, 0.85, 0.95, 0.99)
GRID_P_STATE = (0.2, 0.4, 0.6, 0.8, 0.95)
VALIDATE_SMALL_N = 12
VALIDATE_SAMPLE = 240
VALIDATE_SEED = 20261202
FRESH_REPS = 4000
FRESH_SEED = 20261203
FRESH_SLACK = 3  # covered draws, of FRESH_REPS, that --check lets another machine move
DIGITS = 6
CHECK_TOL = 2e-6


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Lookup:
    """log k!, k log k at whole k, so that a table's log-likelihood is five lookups."""

    def __init__(self, top: int):
        self.lg = np.array([math.lgamma(k + 1) for k in range(top + 1)])
        self.xlx = np.array([0.0] + [k * math.log(k) for k in range(1, top + 1)])


def _tables(n_true: int, m: int):
    """Every table with `m` actions in both lists: a (first only), b (second only), mask."""
    r = n_true - m
    a = np.arange(r + 1)[:, None]
    b = np.arange(r + 1)[None, :]
    return a, b, (a + b) <= r


def _slow(name: str, a: int, b: int, m: int, n_true: int, phi: float) -> tuple[bool, bool]:
    """(covered, the interval ends below the true count), from the library itself."""
    return _library(name, a, b, m, n_true, phi)[:2]


def _library(name: str, a: int, b: int, m: int, n_true: int, phi: float):
    """(covered, ends below the true count, has no upper end), from the library itself."""
    if name == "chapman":
        e = baselines.chapman(np.array([0, a, b, m]), 0, 1)
    elif name == "anchor_g1":
        t = np.zeros(8, dtype=np.int64)
        t[3], t[4], t[7] = a, b, m
        e = bounds.anchor_bounds(t, 1.0)
    else:
        e = library_interval(a, b, m, phi)
    return e.covers(n_true), e.hi < n_true, math.isinf(e.hi)


def library_interval(a: int, b: int, m: int, phi: float):
    """`sa_hom.sa_hom` on the table, at a dispersion given and not estimated.

    At `phi` = 1 this is `sa_hom.sa_hom(table, ())` itself. At another `phi` it is the
    same function's steps with `phi` put in: `sa_hom` takes its `phi` from per-session
    tables and has no argument for it.
    """
    t = np.zeros(8, dtype=np.int64)
    t[3], t[4], t[7] = a, b, m
    if phi == 1.0:
        return library.sa_hom(t, ())
    n = a + b + m
    if m == 0 or n + a * b / m > loglinear.CAP_RATIO * n:
        return library.Estimate(library.NAME, n, math.inf, float(n), math.inf)
    try:
        lo, hi = library._interval(loglinear.Profile(t, library.TELEMETRY_PAIR), n + a * b / m, phi)
    except FloatingPointError:
        lo, hi = library._interval(
            library.ClosedFormProfile(t, library.TELEMETRY_PAIR), n + a * b / m, phi
        )
    return library.Estimate(library.NAME, n, n + a * b / m, lo, hi)


def verdicts(n_true: int, m: int, phi: float, look: Lookup):
    """For every table with `m` in both lists: per estimator, covered / ends below / undecided.

    `undecided` marks the tables the closed form does not settle (see `KNIFE` and the cap);
    the caller sends them to the library.
    """
    a0, b0, valid = _tables(n_true, m)
    # Outside the mask the cells are not tables; zeros keep their lookups in range.
    a, b = np.where(valid, a0, 0), np.where(valid, b0, 0)
    n = a + b + m
    out = {}
    # Chapman: closed form, as baselines.chapman writes it.
    na, nb = a + m, b + m
    point = (na + 1) * (nb + 1) / (m + 1) - 1
    var = (na + 1) * (nb + 1) * (na - m) * (nb - m) / ((m + 1) ** 2 * (m + 2))
    half = baselines.Z * np.sqrt(var)
    lo, hi = np.maximum(n, point - half), np.maximum(n, point + half)
    edge = (np.abs(lo - n_true) < 1e-9) | (np.abs(hi - n_true) < 1e-9)
    out["chapman"] = ((lo <= n_true) & (n_true <= hi), hi < n_true, edge & valid)

    if m == 0:
        # No action in both lists: both library functions return [n, no upper end].
        yes, no = np.broadcast_to(True, valid.shape), np.broadcast_to(False, valid.shape)
        out["ll_sa_hom"] = out["anchor_g1"] = (yes, no, no)
        return a0, b0, valid, out
    cap = loglinear.CAP_RATIO * n
    z0 = a * b / m
    capped = n + z0 > cap
    start = np.clip(np.rint(n + z0).astype(np.int64), n, cap)

    def ll(x):
        return look.lg[x] - look.lg[x - n] + look.xlx[x - na] + look.xlx[x - nb] - 2 * look.xlx[x]

    best_ll = np.full(valid.shape, -np.inf)
    best_x = np.zeros(valid.shape, dtype=np.int64)
    for d in (-2, -1, 0, 1, 2):
        x = np.clip(start + d, n, cap)
        v = ll(x)
        better = v > best_ll
        best_ll = np.where(better, v, best_ll)
        best_x = np.where(better, x, best_x)
    past_cap = n_true > cap
    at = np.where(past_cap, cap, n_true)  # a placeholder index where the library decides
    cut = best_ll - loglinear.CHI2_1_95 * phi / 2
    margin = ll(at) - cut
    inside = margin >= 0
    below = ~inside & (best_x < n_true)
    # A profile still above the cutoff past the cap has no upper end in the library. That
    # needs no case of its own while the true count is at or under the cap: the profile
    # has one peak, so it is above the cutoff at the true count too, and `inside` says so.
    # `validate` counts the tables of this kind it compared with the library.
    undecided = valid & (past_cap | (np.abs(margin) < KNIFE))
    # sa_hom: past the cap ratio the estimate is "no idea", [n, no upper end].
    out["ll_sa_hom"] = (capped | inside, ~capped & below, undecided & ~capped)
    # anchor_bounds: past the cap ratio it keeps the profile's lower end and drops the upper.
    out["anchor_g1"] = (
        np.where(capped, inside | below, inside),
        ~capped & below,
        undecided,
    )
    return a0, b0, valid, out


def exact(n_true: int, p_logs: float, p_state: float, phi: float = 1.0, look=None) -> dict:
    """Exact coverage at one true count and one pair of capture rates."""
    look = look or Lookup(loglinear.CAP_RATIO * n_true + 3)
    lp = [
        math.log((1 - p_logs) * (1 - p_state)),
        math.log(p_logs * (1 - p_state)),
        math.log((1 - p_logs) * p_state),
        math.log(p_logs * p_state),
    ]
    acc = {e: {"covered": [], "below": [], "undecided": [], "slow": 0} for e in ESTIMATORS}
    mass = []
    for m in range(n_true + 1):
        a, b, valid, out = verdicts(n_true, m, phi, look)
        z = n_true - a - b - m
        zc = np.where(valid, z, 0)
        logp = (
            look.lg[n_true] - look.lg[a] - look.lg[b] - look.lg[m] - look.lg[zc]
            + zc * lp[0] + a * lp[1] + b * lp[2] + m * lp[3]
        )  # fmt: skip
        p = np.where(valid, np.exp(logp), 0.0)
        mass.append(float(p.sum()))
        for e in ESTIMATORS:
            cov, below, undecided = out[e]
            cov, below = cov & ~undecided, below & ~undecided
            c, bl = float(p[cov].sum()), float(p[below].sum())
            for i, j in zip(*np.nonzero(undecided), strict=True):
                pij = float(p[i, j])
                if pij < SLOW_FLOOR:
                    acc[e]["undecided"].append(pij)
                    continue
                acc[e]["slow"] += 1
                covers, ends_below = _slow(e, int(a[i, 0]), int(b[0, j]), m, n_true, phi)
                c += pij * covers
                bl += pij * ends_below
            acc[e]["covered"].append(c)
            acc[e]["below"].append(bl)
    total = math.fsum(mass)
    res = {"n": n_true, "p_logs": p_logs, "p_state": p_state, "phi": phi}
    res["total_mass_error"] = float(f"{abs(total - 1):.1e}")
    for e in ESTIMATORS:
        cov = math.fsum(acc[e]["covered"])
        below = math.fsum(acc[e]["below"])
        und = math.fsum(acc[e]["undecided"])
        res[e] = {
            "coverage": round(cov, DIGITS),
            "ends_below_the_true_count": round(below, DIGITS),
            "starts_above_the_true_count": round(max(0.0, total - cov - below - und), DIGITS),
            "undecided_mass": float(f"{und:.1e}"),
            "tables_sent_to_the_library": acc[e]["slow"],
        }
    return res


# --- the library, table by table -----------------------------------------------


def validate(
    small_n: int = VALIDATE_SMALL_N, sample: int = VALIDATE_SAMPLE, at: dict | None = None
):
    """The closed-form verdicts against the library functions' own.

    Every table of `small_n` actions at two dispersions, then `sample` tables at study
    5's count: half drawn from the model at its rates, half drawn evenly from all tables
    (which reaches the empty overlap and the cap).
    """
    rng = np.random.default_rng(VALIDATE_SEED)
    compared = {e: 0 for e in ESTIMATORS}
    differ: list[dict] = []
    kinds = {"empty_overlap": 0, "past_cap_ratio": 0, "open_top": 0}

    def one(n_true: int, a: int, b: int, m: int, phi: float, look: Lookup) -> None:
        _, _, _, out = verdicts(n_true, m, phi, look)
        n = a + b + m
        kinds["empty_overlap"] += m == 0
        cap_ratio = loglinear.CAP_RATIO
        kinds["past_cap_ratio"] += m > 0 and n + a * b / m > cap_ratio * n
        for e in ESTIMATORS:
            if e != "ll_sa_hom" and phi != 1.0:
                continue  # neither takes a dispersion
            cov, below, undecided = out[e]
            if undecided[a, b]:
                continue  # the library's by construction
            *want, no_upper_end = _library(e, a, b, m, n_true, phi)
            want = tuple(want)
            compared[e] += 1
            # The profile's own upper end past the cap, not one of the two guards above.
            kinds["open_top"] += (
                e == "ll_sa_hom" and no_upper_end and m > 0 and n + a * b / m <= cap_ratio * n
            )
            if (bool(cov[a, b]), bool(below[a, b])) != want:
                differ.append({"estimator": e, "n": n_true, "table": [a, b, m], "phi": phi})

    look = Lookup(loglinear.CAP_RATIO * small_n + 3)
    for phi in (1.0, 1.75):
        for m in range(small_n + 1):
            for a in range(small_n - m + 1):
                for b in range(small_n - m - a + 1):
                    if a + b + m:
                        one(small_n, a, b, m, phi, look)
    if at and sample:
        n_true, pl, ps = at["n"], at["p_logs"], at["p_state"]
        look = Lookup(loglinear.CAP_RATIO * n_true + 3)
        probs = [(1 - pl) * (1 - ps), pl * (1 - ps), (1 - pl) * ps, pl * ps]
        for i in range(sample):
            if i % 2 == 0:
                _, a, b, m = (int(v) for v in rng.multinomial(n_true, probs))
            else:
                cuts = sorted(int(v) for v in rng.integers(0, n_true + 1, size=3))
                a, b, m = cuts[0], cuts[1] - cuts[0], cuts[2] - cuts[1]
                if i % 4 == 1:
                    m = min(m, int(rng.integers(0, 3)))  # few or none in both lists
            if a + b + m:
                one(n_true, a, b, m, 1.0 if i % 3 else at["phi"], look)
    return {
        "every_table_of_n": small_n,
        "sampled_at_n": at["n"] if at and sample else None,
        "sample": sample if at else 0,
        "seed": VALIDATE_SEED,
        "verdicts_compared": compared,
        "tables_with_an_empty_overlap": kinds["empty_overlap"],
        "tables_past_the_cap_ratio": kinds["past_cap_ratio"],
        "verdicts_on_a_profile_with_no_upper_end": kinds["open_top"],
        "verdicts_that_differ": differ,
    }


# --- the parts -------------------------------------------------------------------


def study5_world(confirm: dict) -> dict:
    """The model's world at study 5's primary condition, from the sealed record."""
    runs = [r for r in confirm["runs"] if r["condition"] == CONDITION]
    block = confirm["by_condition"][CONDITION]
    scored = block["estimators"]["ll_sa_hom"]["runs"]
    if len(runs) != scored:
        raise SystemExit(f"{len(runs)} runs of {CONDITION} in the record, {scored} scored")
    lost = sum(r["lost_by_both"]["actions"] for r in runs)
    rest = sum(r["lost_by_both"]["rest"] for r in runs)
    shown = sum(
        r["lost_by_both"]["shown_by_end_state"] + r["lost_by_both"]["rest_shown"] for r in runs
    )
    actions = sum(r["actions"] for r in runs)
    if lost + rest != actions:
        raise SystemExit("the record's lost and kept actions do not add up to its actions")
    phis = [r["estimates"]["ll_sa_hom"]["detail"]["phi"] for r in runs]
    shown_lost = sum(r["lost_by_both"]["shown_by_end_state"] for r in runs)
    shown_rest = sum(r["lost_by_both"]["rest_shown"] for r in runs)
    observed = {
        name: {
            k: block["estimators"][name][k]
            for k in ("runs", "covered", "coverage", "wilson_lo", "wilson_hi")
        }
        for name in ("ll_sa_hom", "chapman_te")
    }
    return {
        "condition": CONDITION,
        "runs": len(runs),
        "n": int(statistics.median_low(r["actions"] for r in runs)),
        "n_min": min(r["actions"] for r in runs),
        "n_max": max(r["actions"] for r in runs),
        "p_logs": round(rest / actions, 4),
        "p_state": round(shown / actions, 4),
        "p_state_among_actions_no_telemetry_log_holds": round(shown_lost / lost, 4),
        "p_state_among_the_rest": round(shown_rest / rest, 4),
        "phi_median": round(statistics.median(phis), 4),
        "phi_runs_at_1": sum(p == 1.0 for p in phis),
        "observed": observed,
    }


def collapsed(s: sim.Scenario) -> tuple[float, float, float] | None:
    """(p_rest, p_env, departure from independence) of a scenario's first three witnesses.

    None if the scenario has fewer than three. The two lists are `anchor_g1`'s: the env
    diff (bit 2) and "trace or proxy". Actions are independent draws, so the table of the
    two lists is one multinomial whatever the mix of types.
    """
    if s.k < 3:
        return None
    types = s._types()
    w = np.array([t.weight for t in types], dtype=float)
    w = w / w.sum()
    cell = np.zeros(4)
    for wt, t in zip(w, types, strict=True):
        p = s.history_probs(t)
        for h, ph in enumerate(p):
            env = (h >> bounds.ENV) & 1
            rest = int((h & 0b011) != 0)
            cell[rest | (env << 1)] += wt * ph
    p_rest, p_env = cell[1] + cell[3], cell[2] + cell[3]
    return float(p_rest), float(p_env), float(abs(cell[3] - p_rest * p_env))


def sim_anchor(simulated: dict) -> list[dict]:
    rows = []
    for name, block in simulated["scenarios"].items():
        got = collapsed(sim.SCENARIOS[name])
        key = "anchor_g1@trace+proxy+env"
        if got is None or key not in block["estimators"]:
            continue
        p_rest, p_env, gap = got
        row = {"scenario": name, "p_rest": round(p_rest, 6), "p_env": round(p_env, 6)}
        row["independent"] = gap < 1e-12
        if row["independent"]:
            n_true = sim.SCENARIOS[name].n_actions
            est = block["estimators"][key]
            ex = exact(n_true, p_rest, p_env)["anchor_g1"]
            row |= {
                "n": n_true,
                "exact": ex,
                "simulated_coverage": est["coverage"],
                "simulated_mcse": est["coverage_mcse"],
                "reps": simulated["reps"],
                "seed": simulated["seed"],
                "simulated_minus_exact_in_mcse": round(
                    (est["coverage"] - ex["coverage"]) / est["coverage_mcse"], 2
                ),
            }
        rows.append(row)
    return rows


def against_the_runs(world: dict, at: dict) -> dict:
    """Where the model's exact coverage falls against the Wilson interval of the runs' share.

    A comparison of two things that are not the same kind: one world of the model against
    277 runs of a rig. It says whether the runs' share is one the model's world would
    give, and it is no test of the model: the runs differ in count, in rates and in
    dispersion, and share sessions.
    """
    out = {}
    for label, block, exact_name, runs_name in (
        ("ll_sa_hom_at_dispersion_1", "phi_1", "ll_sa_hom", "ll_sa_hom"),
        ("ll_sa_hom_at_the_median_dispersion", "phi_median", "ll_sa_hom", "ll_sa_hom"),
        ("chapman", "phi_1", "chapman", "chapman_te"),
    ):
        obs = world["observed"][runs_name]
        cov = at[block][exact_name]["coverage"]
        out[label] = {
            "exact": cov,
            "runs_share": obs["coverage"],
            "wilson": [obs["wilson_lo"], obs["wilson_hi"]],
            "where": (
                "below"
                if cov < obs["wilson_lo"]
                else "above"
                if cov > obs["wilson_hi"]
                else "inside"
            ),
        }
    return out


def _collapse(full: np.ndarray, k: int) -> np.ndarray:
    """The table of the first three witnesses, the never-seen cell emptied."""
    t = np.zeros(8, dtype=np.int64)
    for h in range(2**k):
        t[h & 0b111] += int(full[h])
    t[0] = 0
    return t


def fresh_draws(anchor: list[dict], say=lambda *_: None) -> dict:
    """The independent scenarios drawn again, `bounds.anchor_bounds` itself on each table."""
    rows = []
    for i, r in enumerate(anchor):
        if not r["independent"]:
            continue
        s = sim.SCENARIOS[r["scenario"]]
        rng = np.random.default_rng([FRESH_SEED, i])
        covered = sum(
            bounds.anchor_bounds(_collapse(s.sample(rng), s.k), 1.0).covers(s.n_actions)
            for _ in range(FRESH_REPS)
        )
        share = covered / FRESH_REPS
        mcse = math.sqrt(max(share * (1 - share), 1e-12) / FRESH_REPS)
        rows.append(
            {
                "scenario": r["scenario"],
                "covered": covered,
                "coverage": round(share, 4),
                "mcse": round(mcse, 4),
                "exact": r["exact"]["coverage"],
                "drawn_minus_exact_in_mcse": round((share - r["exact"]["coverage"]) / mcse, 2),
            }
        )
        say(f"  {r['scenario']}")
    return {"reps": FRESH_REPS, "seed": FRESH_SEED, "slack": FRESH_SLACK, "rows": rows}


def _summary(rows: list[dict], name: str) -> dict:
    cov = [r[name]["coverage"] for r in rows]
    low = min(rows, key=lambda r: r[name]["coverage"])
    return {
        "cells": len(rows),
        "min": min(cov),
        "min_at": {k: low[k] for k in ("n", "p_logs", "p_state")},
        "max": max(cov),
        "mean": round(statistics.fmean(cov), DIGITS),
        "below_nominal": sum(c < NOMINAL for c in cov),
        "below_the_bar": sum(c < BAR for c in cov),
        "more_mass_below_than_above": sum(
            r[name]["ends_below_the_true_count"] > r[name]["starts_above_the_true_count"]
            for r in rows
        ),
    }


def build(progress=None) -> dict:
    say = progress or (lambda *_: None)
    confirm = json.loads(CONFIRM.read_text())
    simulated = json.loads(SIM.read_text())
    world = study5_world(confirm)
    n, pl, ps = world["n"], world["p_logs"], world["p_state"]
    say("study 5's world")
    scaled = exact(n, pl, ps, world["phi_median"])
    at = {
        "phi_1": exact(n, pl, ps, 1.0),
        # Only `ll_sa_hom` takes a dispersion; the other two are in `phi_1`.
        "phi_median": {k: v for k, v in scaled.items() if k not in ("anchor_g1", "chapman")},
    }
    say("every true count the runs had")
    look = Lookup(loglinear.CAP_RATIO * world["n_max"] + 3)
    span = [exact(k, pl, ps, look=look) for k in range(world["n_min"], world["n_max"] + 1)]
    at["every_count_of_the_runs"] = {
        e: {
            "counts": len(span),
            "min": min(r[e]["coverage"] for r in span),
            "max": max(r[e]["coverage"] for r in span),
        }
        for e in ESTIMATORS
    }
    at["against_the_runs"] = against_the_runs(world, at)
    say("the library, table by table")
    checked = validate(at={"n": n, "p_logs": pl, "p_state": ps, "phi": world["phi_median"]})
    say("the curve")
    curve = [exact(k, pl, ps) for k in CURVE_COUNTS]
    say("the grid")
    grid = []
    for k in GRID_COUNTS:
        look = Lookup(loglinear.CAP_RATIO * k + 3)
        for a in GRID_P_LOGS:
            for b in GRID_P_STATE:
                grid.append(exact(k, a, b, look=look))
        say(f"  n = {k}")
    say("the simulator's scenarios, and drawn again")
    return {
        "note": (
            "Post hoc (D178): not registered, no criterion, no verdict depends on it. Exact "
            "coverage of the two-list intervals when their own model is true, by listing "
            "every table; no simulation, no seed but the one that samples tables for the "
            "comparison with the library. Says nothing about any run, episode or log."
        ),
        "nominal": NOMINAL,
        "bar": BAR,
        "pinned": {p: sha256(ROOT / p) for p in PINNED},
        "knife": KNIFE,
        "slow_floor": SLOW_FLOOR,
        "validation": checked,
        "study5": {"world": world, "exact": at},
        "curve": {
            "p_logs": pl,
            "p_state": ps,
            "phi": 1.0,
            "counts": [CURVE_COUNTS[0], CURVE_COUNTS[-1], len(CURVE_COUNTS)],
            "summary": {e: _summary(curve, e) for e in ESTIMATORS},
            "rows": curve,
        },
        "grid": {
            "counts": list(GRID_COUNTS),
            "p_logs": list(GRID_P_LOGS),
            "p_state": list(GRID_P_STATE),
            "phi": 1.0,
            "summary": {e: _summary(grid, e) for e in ESTIMATORS},
            "rows": grid,
        },
        "sim_anchor": (anchor := sim_anchor(simulated)),
        "sim_anchor_summary": {
            "independent": sum(r["independent"] for r in anchor),
            "exact_below_nominal": sum(
                r["independent"] and r["exact"]["coverage"] < NOMINAL for r in anchor
            ),
            "exact_below_the_bar": [
                r["scenario"] for r in anchor if r["independent"] and r["exact"]["coverage"] < BAR
            ],
            "simulated_below_the_bar": [
                r["scenario"] for r in anchor if r["independent"] and r["simulated_coverage"] < BAR
            ],
        },
        "fresh_draws": fresh_draws(anchor, say),
    }


# --- the page --------------------------------------------------------------------


def _f(x: float, d: int = 3) -> str:
    return f"{x:.{d}f}"


def _row(r: dict, e: str) -> str:
    v = r[e]
    return (
        f"{_f(v['coverage'], 4)} | {_f(v['ends_below_the_true_count'], 4)} | "
        f"{_f(v['starts_above_the_true_count'], 4)}"
    )


def page(d: dict) -> str:
    w = d["study5"]["world"]
    at = d["study5"]["exact"]
    obs = w["observed"]
    v = d["validation"]
    span = at["every_count_of_the_runs"]
    ag = at["against_the_runs"]
    ss = d["sim_anchor_summary"]
    fd = d["fresh_draws"]
    out = [
        "# The two-list interval when its own model is true: exact coverage",
        "",
        "Generated by `scripts/two_list_exact_coverage.py` from "
        "`artifacts/robustness/two-list-exact-coverage.json`; do not edit. Post hoc (D178): "
        "not registered, no criterion, written knowing the results, and no verdict depends "
        "on it.",
        "",
        "Every figure on this page is a probability computed by listing every table the "
        "model can produce at a true count and adding up the ones whose interval holds that "
        "count. Nothing is simulated, so no figure has a Monte Carlo error. The model is the "
        "interval's own: two lists that capture every action with the same chance, each "
        "independently of the other. The page says how the interval behaves when that is "
        "true, and nothing about any run, episode or log.",
        "",
        "Columns: *covers* is the probability that the interval holds the true count; *ends "
        "below* that it stops short of it (the audit undercounts); *starts above* that it "
        f"begins past it. Nominal is {d['nominal']}; the repository's bar on simulated "
        f"coverage is {d['bar']}.",
        "",
        "The verdict on a table is the library's: on every table of "
        f"{v['every_table_of_n']} actions and on {v['sample']} tables sampled at "
        f"{v['sampled_at_n']}, {sum(v['verdicts_compared'].values())} verdicts were compared "
        "with `sa_hom.sa_hom`, `bounds.anchor_bounds` and `baselines.chapman` themselves "
        f"({v['tables_with_an_empty_overlap']} tables with nothing in both lists, "
        f"{v['tables_past_the_cap_ratio']} past the library's cap, "
        f"{v['verdicts_on_a_profile_with_no_upper_end']} verdicts on a profile the library "
        "gives no upper end) and "
        f"{len(v['verdicts_that_differ'])} differ.",
        "",
        "## 1. Study 5's primary condition, as the model's world",
        "",
        f"From the sealed record (`artifacts/study5/confirm.json`), over the {w['runs']} "
        f"scored runs of `{w['condition']}`: the median run has {w['n']} actions "
        f"({w['n_min']} to {w['n_max']}); some telemetry log holds {w['p_logs']} of the "
        f"actions; the end state shows {w['p_state']} of them "
        f"({w['p_state_among_actions_no_telemetry_log_holds']} of those no telemetry log "
        f"holds, {w['p_state_among_the_rest']} of the rest). The median dispersion the "
        f"registered estimator applied is {w['phi_median']}; {w['phi_runs_at_1']} runs had "
        "it at 1. The world below has those two rates and that count and loses records one "
        "by one; the rig loses them in blocks.",
        "",
        "| interval | dispersion | covers | ends below | starts above |",
        "|---|---|---|---|---|",
        f"| `ll_sa_hom` | 1 (the plain profile) | {_row(at['phi_1'], 'll_sa_hom')} |",
        f"| `ll_sa_hom` | {w['phi_median']} (the runs' median) | "
        f"{_row(at['phi_median'], 'll_sa_hom')} |",
        f"| `chapman` | none | {_row(at['phi_1'], 'chapman')} |",
        "",
        f"The runs did not all have {w['n']} actions. At each of the "
        f"{span['ll_sa_hom']['counts']} true counts from {w['n_min']} to {w['n_max']}, "
        "same rates, dispersion 1, `ll_sa_hom` covers between "
        f"{_f(span['ll_sa_hom']['min'], 4)} and {_f(span['ll_sa_hom']['max'], 4)} and "
        f"`chapman` between {_f(span['chapman']['min'], 4)} and "
        f"{_f(span['chapman']['max'], 4)}.",
        "",
        "What the runs showed, from the same record: `ll_sa_hom` covered "
        f"{obs['ll_sa_hom']['covered']} of {obs['ll_sa_hom']['runs']} "
        f"({obs['ll_sa_hom']['coverage']}; Wilson {obs['ll_sa_hom']['wilson_lo']} to "
        f"{obs['ll_sa_hom']['wilson_hi']}) and `chapman_te` "
        f"{obs['chapman_te']['covered']} of {obs['chapman_te']['runs']} "
        f"({obs['chapman_te']['coverage']}; Wilson {obs['chapman_te']['wilson_lo']} to "
        f"{obs['chapman_te']['wilson_hi']}).",
        "",
        "Set against those Wilson intervals, the model's figure is: "
        + "; ".join(
            f"{name} {_f(v['exact'], 4)}, {v['where']}"
            for name, v in (
                ("`ll_sa_hom` at dispersion 1", ag["ll_sa_hom_at_dispersion_1"]),
                (
                    f"`ll_sa_hom` at dispersion {w['phi_median']}",
                    ag["ll_sa_hom_at_the_median_dispersion"],
                ),
                ("`chapman`", ag["chapman"]),
            )
        )
        + ". This is one world of the model beside the runs of a rig, and not a test: the "
        "runs differ in count, rates and dispersion and share sessions. What it does say: "
        f"`ll_sa_hom`'s {obs['ll_sa_hom']['coverage']} is not a 0.95 interval doing better "
        f"than nominal. In {w['runs'] - w['phi_runs_at_1']} of the {w['runs']} runs the "
        "cutoff was scaled by a dispersion above 1, and with the cutoff scaled by the "
        "median one the interval covers "
        f"{_f(ag['ll_sa_hom_at_the_median_dispersion']['exact'], 4)} when the model is "
        "true. The runs' share is what the widened interval kept on a rig that departs "
        "from the model."
        + (
            " The Wald interval, `chapman_te`, has no such widening, and its share in the "
            "runs is under its model figure."
            if ag["chapman"]["where"] == "above"
            else ""
        ),
        "",
        "## 2. The same rates at other true counts",
        "",
        f"{d['curve']['counts'][2]} true counts from {d['curve']['counts'][0]} to "
        f"{d['curve']['counts'][1]}, dispersion 1.",
        "",
        "| interval | lowest | at | highest | mean | counts below nominal | below the bar | "
        "counts where it more often ends below than starts above |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for e in ESTIMATORS:
        s = d["curve"]["summary"][e]
        out.append(
            f"| `{e}` | {_f(s['min'], 4)} | N = {s['min_at']['n']} | {_f(s['max'], 4)} | "
            f"{_f(s['mean'], 4)} | {s['below_nominal']} of {s['cells']} | "
            f"{s['below_the_bar']} | {s['more_mass_below_than_above']} |"
        )
    out += [
        "",
        "## 3. A grid of counts and rates",
        "",
        f"True counts {d['grid']['counts']}, the first list's rate {d['grid']['p_logs']}, "
        f"the second's {d['grid']['p_state']}, dispersion 1: "
        f"{d['grid']['summary']['ll_sa_hom']['cells']} cells. The grid was chosen by the "
        "author of D178 after every result was known.",
        "",
        "| interval | lowest | at (N, first, second) | highest | mean | cells below nominal | "
        "below the bar | cells where it more often ends below than starts above |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for e in ESTIMATORS:
        s = d["grid"]["summary"][e]
        m = s["min_at"]
        out.append(
            f"| `{e}` | {_f(s['min'], 4)} | {m['n']}, {m['p_logs']}, {m['p_state']} | "
            f"{_f(s['max'], 4)} | {_f(s['mean'], 4)} | {s['below_nominal']} of {s['cells']} | "
            f"{s['below_the_bar']} | {s['more_mass_below_than_above']} |"
        )
    out += [
        "",
        "`ll_sa_hom` at dispersion 1, every cell (covers):",
        "",
        "| N | first list | " + " | ".join(f"second {p}" for p in d["grid"]["p_state"]) + " |",
        "|---|---|" + "---|" * len(d["grid"]["p_state"]),
    ]
    cells = {(r["n"], r["p_logs"], r["p_state"]): r for r in d["grid"]["rows"]}
    for k in d["grid"]["counts"]:
        for a in d["grid"]["p_logs"]:
            vals = " | ".join(
                _f(cells[k, a, b]["ll_sa_hom"]["coverage"], 3) for b in d["grid"]["p_state"]
            )
            out.append(f"| {k} | {a} | {vals} |")
    out += [
        "",
        "## 4. The simulator's scenarios where the env diff is independent of the rest",
        "",
        "`docs/SIM-FINDINGS.md` point 5 left open why `anchor_g1` covered a little under "
        "nominal where its assumption holds. In these scenarios of "
        '`artifacts/sim_coverage.json` the env diff is independent of "trace or proxy" '
        "exactly (checked from the scenario's own probabilities), so the exact coverage is "
        "what the sweep was estimating.",
        "",
        "| scenario | N | trace or proxy | env | exact | simulated ± MCSE | simulated minus "
        "exact, in MCSE | exact: ends below | exact: starts above |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in d["sim_anchor"]:
        if not r["independent"]:
            continue
        ex = r["exact"]
        out.append(
            f"| {r['scenario']} | {r['n']} | {_f(r['p_rest'], 4)} | {_f(r['p_env'], 4)} | "
            f"{_f(ex['coverage'], 4)} | {_f(r['simulated_coverage'])} ± "
            f"{_f(r['simulated_mcse'])} | {r['simulated_minus_exact_in_mcse']:+.2f} | "
            f"{_f(ex['ends_below_the_true_count'], 4)} | "
            f"{_f(ex['starts_above_the_true_count'], 4)} |"
        )
    skipped = [r["scenario"] for r in d["sim_anchor"] if not r["independent"]]
    out += [
        "",
        "Not in the table, because the env diff is not independent of the rest there and "
        "the interval's model is false: " + ", ".join(f"`{s}`" for s in skipped) + ".",
        "",
        f"Of the {ss['independent']} scenarios in the table, the exact coverage is under "
        f"nominal in {ss['exact_below_nominal']} and under the bar of {d['bar']} in "
        f"{len(ss['exact_below_the_bar'])}"
        + (
            " (" + ", ".join(f"`{s}`" for s in ss["exact_below_the_bar"]) + ")"
            if ss["exact_below_the_bar"]
            else ""
        )
        + f"; the sweep's figure is under the bar in {len(ss['simulated_below_the_bar'])}"
        + (
            " (" + ", ".join(f"`{s}`" for s in ss["simulated_below_the_bar"]) + ")"
            if ss["simulated_below_the_bar"]
            else ""
        )
        + ". Where the exact figure is low the interval nearly always ends below the true "
        "count: it is short at the top, and the miss is an undercount.",
        "",
        "## 5. The same scenarios drawn again",
        "",
        f"{fd['reps']} tables of each scenario from `sim.Scenario.sample`, seed {fd['seed']}, "
        "with `bounds.anchor_bounds` itself on every table: draws and a fit the listing "
        "did not make.",
        "",
        "| scenario | exact | drawn ± MCSE | drawn minus exact, in MCSE |",
        "|---|---|---|---|",
        *(
            f"| {r['scenario']} | {_f(r['exact'], 4)} | {_f(r['coverage'], 4)} ± "
            f"{_f(r['mcse'], 4)} | {r['drawn_minus_exact_in_mcse']:+.2f} |"
            for r in fd["rows"]
        ),
        "",
        "## Not shown",
        "",
        "- Anything about data. Blocks, bursts, shared sessions, a channel no log itemises "
        "and loss that depends on the action are departures from the model; this page holds "
        "the model true.",
        "- Another interval. The open item named a mid-p and a Bayesian interval; neither "
        "is tried, and no estimator is changed.",
        "- An estimated dispersion. The registered estimator takes it from the sessions "
        "and floors it at 1, so its interval is never narrower than the first row of part "
        "1; how much wider it is on average under the model is not computed.",
        "- Unequal capture within a list. The grid's rates are the same for every action.",
        "- The runs one by one. Part 1 gives every run the two average rates; each run's "
        "own rates are not listed.",
        "",
    ]
    return "\n".join(out)


# --- command line ------------------------------------------------------------------


def _fresh_close(a: dict, b: dict) -> bool:
    """Two `fresh_draws` blocks: the same design, and counts within `FRESH_SLACK`."""
    if {k: a[k] for k in ("reps", "seed")} != {k: b[k] for k in ("reps", "seed")}:
        return False
    if [r["scenario"] for r in a["rows"]] != [r["scenario"] for r in b["rows"]]:
        return False
    return all(
        abs(x["covered"] - y["covered"]) <= FRESH_SLACK
        for x, y in zip(a["rows"], b["rows"], strict=True)
    )


def _close(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a == b
    if isinstance(a, int | float) and isinstance(b, int | float):
        return abs(a - b) <= CHECK_TOL
    return a == b


def cheap_check(d: dict) -> list[str]:
    """What can be held without listing the tables again: pins, page, and part 1."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    world = study5_world(json.loads(CONFIRM.read_text()))
    if world != d["study5"]["world"]:
        problems.append("part 1's rates are not the sealed record's")
    again = exact(world["n"], world["p_logs"], world["p_state"])
    if not _close(again, d["study5"]["exact"]["phi_1"]):
        problems.append("part 1, recomputed, differs from the artifact")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="recompute everything and compare")
    ap.add_argument("--quick", action="store_true", help="with --check: pins, page and part 1 only")
    ap.add_argument("--page", action="store_true", help="write the page from the artifact")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.page:
        PAGE.write_text(page(json.loads(a.out.read_text())))
        print(f"wrote {PAGE.relative_to(ROOT)} from {a.out}")
        return 0
    if a.check and a.quick:
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list exact coverage (pins, page, part 1):", "STALE" if problems else "ok")
        return 1 if problems else 0
    d = build(progress=lambda s: print(s, file=sys.stderr, flush=True))
    if a.check:
        on_file = json.loads(a.out.read_text())
        if not _fresh_close(d["fresh_draws"], on_file["fresh_draws"]):
            raise SystemExit(f"{a.out}: the draws of part 5 differ by more than the slack")
        rest = {k: v for k, v in d.items() if k != "fresh_draws"}
        if not _close(rest, {k: v for k, v in on_file.items() if k != "fresh_draws"}):
            raise SystemExit(f"{a.out} is stale: run scripts/two_list_exact_coverage.py")
        if PAGE.read_text() != page(on_file):
            raise SystemExit(f"{PAGE} is stale: run scripts/two_list_exact_coverage.py")
        print("two-list exact coverage: the artifact and the page are what the script gives")
        return 0
    a.out.write_text(json.dumps(d, indent=1) + "\n")
    if a.out == OUT:
        PAGE.write_text(page(d))
    w = d["study5"]["exact"]["phi_1"]
    print(
        f"wrote {a.out}: at study 5's rates the plain profile covers {w['ll_sa_hom']['coverage']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
