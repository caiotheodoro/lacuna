"""Five sensitivity checks on study 5's estimators, from the per-run records. Post hoc; D126.

None was registered, none has a criterion, and no verdict depends on any. Each was chosen
knowing the results. The script reads `artifacts/study5/confirm.json` and nothing else:
no run folder, no pool, no new run. The frozen analysis (`scripts/study5_lib.py`) is
imported for its two constants and is not changed; the sealed artifacts are not written.

A. The interval on the share of runs covered, by four methods. The registration names
   Wilson. Clopper-Pearson, Agresti-Coull and Wald are computed beside it for every
   estimator in each stressed condition, to show whether a reading against the bar turns
   on the choice of method.

B. The runs set aside, as a tipping point. The registered test is on the runs that passed
   integrity. Here the planned count is the denominator and m of the runs set aside are
   counted as not covered, for every m, to give the largest m at which each method's
   lower end still meets the bar. The paper's worst case (every one a miss) is the last
   row. Nothing is assumed about which runs would have been covered.

C. Resampling the runs. Runs are drawn with replacement within each pool and the share
   covered, the mean error, the root mean square error, the median absolute error and the
   mean width of the bounded intervals are recomputed; percentile limits are read off.
   Each pool is left out in turn, and each run in turn. The resampling treats the runs of
   a pool as exchangeable and independent, which `posthoc3.json` and `posthoc4.json`
   question: these limits are no wider than they should be and may be narrower.

D. The primary estimator against each other one on the same runs. For coverage, the runs
   where exactly one of the two covers, with an exact two-sided McNemar p and Holm's
   adjustment over the comparisons made. For the point, the runs where the primary is
   strictly closer, an exact sign test, and the resampled mean difference in absolute
   error. The floors are in the table, as rule 5 of AGENTS.md requires.

E. How much slack the intervals have. For each run, the factor by which the distance from
   the point to the interval's end on the side of the true count would have to be scaled
   for the interval to just hold it: at most 1 where it covers. The share of runs covered
   at a grid of factors follows. A factor above 1 on the lower side would put the lower
   end below a count of actions already seen, so the grid describes the intervals'
   margin and is not a proposal for another interval.

    PYTHONPATH=src uv run python scripts/study5_sensitivity.py

It writes `artifacts/robustness/study5-estimator-sensitivity.json` and the tables of
`docs/STUDY5-SENSITIVITY.md`, which is generated and not edited by hand.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
OUT = ROOT / "artifacts" / "robustness" / "study5-estimator-sensitivity.json"
DOC = ROOT / "docs" / "STUDY5-SENSITIVITY.md"
PRIMARY = "ll_sa_hom"
CONDITION = "s1"
STRESSED = ("s1", "s2")
METHODS = ("wilson", "clopper_pearson", "agresti_coull", "wald")
SEED = 20261130
DRAWS = 10_000
ROUNDING = 0.0005  # half a unit of the 3 places study5_lib.score rounds to
JUST_OVER_ONE = math.nextafter(1.0, 2.0)
SCALES = (0.25, 0.5, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 2.0, 3.0)
NOTE = (
    "Post hoc (docs/DECISIONS.md D126): computed after the verdicts of study 5 were read, "
    "with no registered criterion, from artifacts/study5/confirm.json alone. No verdict "
    "depends on it."
)
RESAMPLING_CAVEAT = (
    "Runs are resampled within a pool as if independent. Runs of a pool replay shared "
    "sessions (artifacts/study5/posthoc3.json), so these limits may be too narrow."
)
PAIRED_TESTS = (
    "The exact tests treat runs as independent. A tie is dropped by the sign test; the "
    "registered pairing rule counts a tie against the estimate and is not this test."
)
SLACK_CAVEAT = (
    "A factor above 1 on the lower side would put the lower end below a count of actions "
    "already seen. The grid describes the margin of the intervals as registered; it is "
    "not another interval."
)


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None or not math.isfinite(x) else round(float(x), nd)


# --- A. intervals on a share ---------------------------------------------------------


def wilson(k: int, n: int, z: float = lib.Z) -> tuple[float, float]:
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def agresti_coull(k: int, n: int, z: float = lib.Z) -> tuple[float, float]:
    nn = n + z * z
    p = (k + z * z / 2) / nn
    half = z * math.sqrt(p * (1 - p) / nn)
    return max(0.0, p - half), min(1.0, p + half)


def wald(k: int, n: int, z: float = lib.Z) -> tuple[float, float]:
    p = k / n
    half = z * math.sqrt(p * (1 - p) / n)
    return max(0.0, p - half), min(1.0, p + half)


def _log_pmf(i: int, n: int, p: float) -> float:
    return (
        math.lgamma(n + 1)
        - math.lgamma(i + 1)
        - math.lgamma(n - i + 1)
        + i * math.log(p)
        + (n - i) * math.log1p(-p)
    )


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    return min(1.0, math.fsum(math.exp(_log_pmf(i, n, p)) for i in range(k + 1)))


def _bisect(f, lo: float, hi: float) -> float:
    """The root of a function that is positive at `lo` and not at `hi`."""
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """The exact two-sided interval: each tail holds alpha / 2."""
    lo = 0.0 if k == 0 else _bisect(lambda p: alpha / 2 - (1 - binom_cdf(k - 1, n, p)), 0.0, 1.0)
    hi = 1.0 if k == n else _bisect(lambda p: binom_cdf(k, n, p) - alpha / 2, 0.0, 1.0)
    return lo, hi


INTERVALS = {
    "wilson": wilson,
    "clopper_pearson": clopper_pearson,
    "agresti_coull": agresti_coull,
    "wald": wald,
}


def share_intervals(k: int, n: int, bar: float = lib.COVERAGE_FLOOR) -> dict:
    out: dict = {"covered": k, "runs": n, "coverage": _r(k / n)}
    for name in METHODS:
        lo, hi = INTERVALS[name](k, n)
        out[name] = {"lo": _r(lo), "hi": _r(hi), "lo_at_or_above_bar": bool(lo >= bar)}
    los = [out[m]["lo"] for m in METHODS]
    out["lowest_lower_end"] = min(los)
    out["methods_agree_on_the_bar"] = len({out[m]["lo_at_or_above_bar"] for m in METHODS}) == 1
    return out


def interval_methods(confirm: dict) -> dict:
    out = {}
    for cond in STRESSED:
        runs = condition_runs(confirm, cond)
        names = sorted(runs[0]["estimates"])
        out[cond] = {
            name: share_intervals(
                sum(bool(r["estimates"][name]["covers"]) for r in runs), len(runs)
            )
            for name in names
        }
    return out


# --- B. the runs set aside ------------------------------------------------------------


def tipping_point(covered: int, tested: int, planned: int, bar: float = lib.COVERAGE_FLOOR) -> dict:
    """Count m of the runs set aside as misses and the rest as covered, for every m."""
    aside = planned - tested
    rows = []
    for m in range(aside + 1):
        k = covered + aside - m
        row = {"set_aside_counted_as_missed": m, "covered": k, "runs": planned}
        for name in METHODS:
            row[name + "_lo"] = _r(INTERVALS[name](k, planned)[0])
        rows.append(row)
    largest = {}
    for name in METHODS:
        ok = [r["set_aside_counted_as_missed"] for r in rows if r[name + "_lo"] >= bar]
        # The lower end falls as m rises, so the rows that keep the bar are a prefix.
        largest[name] = max(ok) if ok else None
    return {
        "bar": bar,
        "planned": planned,
        "tested": tested,
        "set_aside": aside,
        "covered_in_test": covered,
        "largest_m_at_or_above_bar": largest,
        "every_one_missed_keeps_the_bar": {
            name: bool(rows[-1][name + "_lo"] >= bar) for name in METHODS
        },
        "rows": rows,
        "what_it_is_not": (
            "No run set aside is given an outcome here. artifacts/study5/posthoc3.json "
            "holds what the estimator returned on those with a full record."
        ),
    }


# --- C. resampling --------------------------------------------------------------------


def condition_runs(confirm: dict, condition: str = CONDITION) -> list[dict]:
    return [r for r in confirm["runs"] if r["condition"] == condition]


def has_finite_point(est: dict) -> bool:
    """False where the estimator gave no point or an unbounded one (written "inf")."""
    return est["point"] is not None and math.isfinite(float(est["point"]))


def error_of(est: dict, actions: float) -> float:
    """The recorded error, which is not rounded; the point less the count where absent."""
    if est.get("error") is not None:
        return float(est["error"])
    return float(est["point"]) - actions


def columns(runs: list[dict], name: str) -> dict[str, np.ndarray]:
    """Per-run arrays for one estimator; nan where a run has no finite point (error) or no
    upper end (width)."""
    err, width, covers = [], [], []
    for r in runs:
        e = r["estimates"][name]
        err.append(error_of(e, r["actions"]) if has_finite_point(e) else math.nan)
        bounded = e["bounded"] and e["hi"] not in (None, "inf")
        width.append(float(e["hi"]) - float(e["lo"]) if bounded else math.nan)
        covers.append(1.0 if e["covers"] else 0.0)
    return {"error": np.array(err), "width": np.array(width), "covers": np.array(covers)}


def statistics_of(cols: dict[str, np.ndarray], idx: np.ndarray) -> dict[str, np.ndarray]:
    """The five statistics over the last axis of an index array (one row a resample)."""
    err, width, cov = cols["error"][idx], cols["width"][idx], cols["covers"][idx]
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a column that is all nan
        return {
            "coverage": cov.mean(axis=-1),
            "mean_error": np.nanmean(err, axis=-1),
            "rmse": np.sqrt(np.nanmean(err * err, axis=-1)),
            "median_abs_error": np.nanmedian(np.abs(err), axis=-1),
            "mean_width_bounded": np.nanmean(width, axis=-1),
        }


def pool_index(runs: list[dict]) -> dict[str, np.ndarray]:
    pools: dict[str, list[int]] = {}
    for i, r in enumerate(runs):
        pools.setdefault(r["pool"], []).append(i)
    return {p: np.array(ix) for p, ix in sorted(pools.items())}


def stratified_draws(pools: dict[str, np.ndarray], draws: int, seed: int) -> np.ndarray:
    """`draws` resamples of the runs, each pool resampled to its own size."""
    rng = np.random.default_rng(seed)
    return np.concatenate(
        [ix[rng.integers(0, len(ix), size=(draws, len(ix)))] for ix in pools.values()], axis=1
    )


def resampling(runs: list[dict], names: list[str], draws: int = DRAWS, seed: int = SEED) -> dict:
    pools = pool_index(runs)
    idx = stratified_draws(pools, draws, seed)
    everything = np.arange(len(runs))
    out: dict = {
        "caveat": RESAMPLING_CAVEAT,
        "draws": draws,
        "seed": seed,
        "runs": len(runs),
        "runs_by_pool": {p: len(ix) for p, ix in pools.items()},
        "estimators": {},
    }
    for name in names:
        cols = columns(runs, name)
        point = statistics_of(cols, everything)
        boot = statistics_of(cols, idx)
        est: dict = {
            "runs_with_a_finite_point": int(np.isfinite(cols["error"]).sum()),
            "bounded": int(np.isfinite(cols["width"]).sum()),
        }
        for stat, v in point.items():
            b = boot[stat][np.isfinite(boot[stat])]
            lo, hi = np.percentile(b, [2.5, 97.5]) if len(b) else (math.nan, math.nan)
            est[stat] = {"value": _r(v), "lo_2_5": _r(lo), "hi_97_5": _r(hi)}
        est["leave_one_pool_out"] = {
            p: {
                s: _r(v)
                for s, v in statistics_of(cols, np.setdiff1d(everything, ix)).items()
                if s in ("coverage", "mean_error", "rmse")
            }
            for p, ix in pools.items()
        }
        # Leave one run out: the range each statistic takes.
        loo = np.array([np.delete(everything, i) for i in everything])
        jack = statistics_of(cols, loo)
        est["leave_one_run_out"] = {
            s: {"min": _r(np.nanmin(jack[s])), "max": _r(np.nanmax(jack[s]))}
            for s in ("coverage", "mean_error", "rmse")
        }
        out["estimators"][name] = est
    return out


# --- D. paired comparisons ------------------------------------------------------------


def two_sided_binomial_half(low: int, n: int) -> float:
    """Exact two-sided p for min(count, n - count) = `low` of n fair coin flips."""
    if n == 0:
        return 1.0
    return min(1.0, 2 * binom_cdf(low, n, 0.5))


def holm(ps: dict[str, float]) -> dict[str, float]:
    order = sorted(ps, key=lambda k: ps[k])
    out, running = {}, 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (len(order) - i) * ps[k]))
        out[k] = running
    return out


def paired(runs: list[dict], primary: str, others: list[str], draws: int, seed: int) -> dict:
    idx = stratified_draws(pool_index(runs), draws, seed)
    a = columns(runs, primary)
    rows, p_cov, p_err = {}, {}, {}
    for name in others:
        b = columns(runs, name)
        only_primary = int(((a["covers"] == 1) & (b["covers"] == 0)).sum())
        only_other = int(((a["covers"] == 0) & (b["covers"] == 1)).sum())
        both = np.isfinite(a["error"]) & np.isfinite(b["error"])
        diff = np.where(both, np.abs(a["error"]) - np.abs(b["error"]), math.nan)
        closer = int((diff[both] < 0).sum())
        farther = int((diff[both] > 0).sum())
        boot = np.nanmean(diff[idx], axis=1) if both.any() else np.array([])
        boot = boot[np.isfinite(boot)]
        lo, hi = np.percentile(boot, [2.5, 97.5]) if len(boot) else (math.nan, math.nan)
        p_cov[name] = two_sided_binomial_half(
            min(only_primary, only_other), only_primary + only_other
        )
        p_err[name] = two_sided_binomial_half(min(closer, farther), closer + farther)
        rows[name] = {
            "coverage": {
                "only_primary_covers": only_primary,
                "only_other_covers": only_other,
                "both_cover": int(((a["covers"] == 1) & (b["covers"] == 1)).sum()),
                "neither_covers": int(((a["covers"] == 0) & (b["covers"] == 0)).sum()),
                "mcnemar_exact_p": _r(p_cov[name], 6),
            },
            "abs_error": {
                "runs_both_have_a_finite_point": int(both.sum()),
                "primary_closer": closer,
                "other_closer": farther,
                "ties": int(both.sum()) - closer - farther,
                "sign_test_p": _r(p_err[name], 6),
                "mean_difference": _r(np.nanmean(diff)) if both.any() else None,
                "lo_2_5": _r(lo),
                "hi_97_5": _r(hi),
            },
        }
    for name, p in holm(p_cov).items():
        rows[name]["coverage"]["holm_p"] = _r(p, 6)
    for name, p in holm(p_err).items():
        rows[name]["abs_error"]["holm_p"] = _r(p, 6)
    return {
        "primary": primary,
        "caveat": RESAMPLING_CAVEAT,
        "reading": (
            "mean_difference is the primary's absolute error less the other's: negative "
            "where the primary is closer. " + PAIRED_TESTS
        ),
        "comparisons": len(others),
        "against": rows,
    }


# --- E. the intervals' slack ----------------------------------------------------------


def required_scale(est: dict, actions: float) -> float:
    """The factor on the distance from point to the end on the true count's side at which
    the interval just holds the true count: 0 where the point is the count, at most 1
    where the interval covers. Where there is no finite point, or the point lies outside
    its own interval, there is nothing to scale about: the factor is 0 if the interval
    as recorded covers and infinite if not. At factor 1 the result is the record's
    `covers` by construction."""
    lo = float(est["lo"])
    hi = math.inf if est["hi"] in (None, "inf") else float(est["hi"])
    if not has_finite_point(est) or not lo <= float(est["point"]) <= hi:
        return 0.0 if est["covers"] else math.inf
    # The record rounds the point and the ends to 3 places and keeps the error whole, so
    # the point is taken as the count plus the error. A factor that lands on the wrong
    # side of 1 by that rounding is put on the side the record's `covers` gives.
    miss = -error_of(est, actions)
    point = actions - miss
    reach = hi - point if miss > 0 else point - lo
    if abs(miss) < ROUNDING or math.isinf(reach):
        factor = 0.0  # the point is the count to the record's rounding
    else:
        factor = math.inf if reach <= 0 else abs(miss) / reach
    if est["covers"]:
        return min(factor, 1.0)
    return max(factor, JUST_OVER_ONE)


def nothing_to_scale(est: dict) -> bool:
    lo = float(est["lo"])
    hi = math.inf if est["hi"] in (None, "inf") else float(est["hi"])
    return not has_finite_point(est) or not lo <= float(est["point"]) <= hi


def slack(runs: list[dict], names: list[str]) -> dict:
    out: dict = {"caveat": SLACK_CAVEAT, "scales": list(SCALES), "estimators": {}}
    for name in names:
        s = np.array([required_scale(r["estimates"][name], r["actions"]) for r in runs])
        finite = s[np.isfinite(s)]
        covered = int((s <= 1.0).sum())
        out["estimators"][name] = {
            "runs": len(runs),
            "covered_at_1": covered,
            "agrees_with_the_record": covered
            == sum(bool(r["estimates"][name]["covers"]) for r in runs),
            "no_factor_covers": int((~np.isfinite(s)).sum()),
            "nothing_to_scale": sum(nothing_to_scale(r["estimates"][name]) for r in runs),
            "quartiles_of_factor": [_r(q) for q in np.percentile(finite, [25, 50, 75])]
            if len(finite)
            else None,
            "largest_finite_factor": _r(finite.max()) if len(finite) else None,
            "coverage_at_scale": {str(c): _r(float((s <= c).mean())) for c in SCALES},
            "smallest_grid_scale_at_or_above_bar": next(
                (c for c in SCALES if (s <= c).mean() >= lib.COVERAGE_FLOOR), None
            ),
            # The record's ends are rounded to 3 places; `covers` was computed before.
            "misses_the_rounded_ends_hold": sum(
                1
                for r in runs
                if not r["estimates"][name]["covers"]
                and r["estimates"][name]["hi"] not in (None, "inf")
                and float(r["estimates"][name]["lo"])
                <= r["actions"]
                <= float(r["estimates"][name]["hi"])
            ),
            "misses_above_interval": int(
                sum(
                    1
                    for r in runs
                    if not r["estimates"][name]["covers"]
                    and r["estimates"][name]["hi"] not in (None, "inf")
                    and r["actions"] > float(r["estimates"][name]["hi"])
                )
            ),
            "misses_below_interval": int(
                sum(
                    1
                    for r in runs
                    if not r["estimates"][name]["covers"]
                    and r["actions"] < float(r["estimates"][name]["lo"])
                )
            ),
        }
    return out


# --- the artifact and its tables ------------------------------------------------------


def summarise(confirm: dict, draws: int = DRAWS, seed: int = SEED) -> dict:
    runs = condition_runs(confirm)
    names = sorted(runs[0]["estimates"])
    others = [n for n in names if n != PRIMARY]
    k = sum(bool(r["estimates"][PRIMARY]["covers"]) for r in runs)
    return {
        "note": NOTE,
        "post_hoc": True,
        "source": "artifacts/study5/confirm.json",
        "source_commit": confirm["summarised_at"]["commit"],
        "condition": CONDITION,
        "primary": PRIMARY,
        "bar": lib.COVERAGE_FLOOR,
        "interval_methods": interval_methods(confirm),
        "runs_set_aside": tipping_point(k, len(runs), confirm["planned_by_condition"][CONDITION]),
        "resampling": resampling(runs, names, draws, seed),
        "paired": paired(runs, PRIMARY, others, draws, seed + 1),
        "interval_slack": {c: slack(condition_runs(confirm, c), names) for c in STRESSED},
    }


def _f(x, nd: int = 3) -> str:
    if x is None:
        return "n/a"
    return f"{x:.{nd}f}"


def _table(head: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(" --- " for _ in head) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def render(out: dict) -> str:
    """docs/STUDY5-SENSITIVITY.md: every number is a cell of the artifact."""
    art = "artifacts/robustness/study5-estimator-sensitivity.json"
    p = out["primary"]
    parts = [
        "# Study 5: estimator sensitivity and uncertainty (post hoc)",
        "",
        "Generated by `scripts/study5_sensitivity.py` from `" + art + "`. Do not edit by hand; "
        "`tests/test_study5_sensitivity.py` fails if this file is not what the script writes.",
        "",
        "**Every table here is post hoc** (`docs/DECISIONS.md` D126). None was registered, "
        "none has a criterion, each was chosen knowing the results, and no verdict of "
        "study 5 depends on any. The registered analysis is `artifacts/study5/confirm.json` "
        "and its verdicts are `artifacts/robustness/study5-verdicts.json`; this file reads "
        "the first and changes neither. The primary estimator is `" + p + "`, the bar on "
        f"coverage is {out['bar']}, and the floors (`trust_trace`, `union_count`, "
        "`union_bound`) are in every table of estimators.",
        "",
    ]
    for cond in STRESSED:
        rows = [
            [f"`{n}`", f"{e['covered']}/{e['runs']}", _f(e["coverage"])]
            + [f"{_f(e[m]['lo'])} to {_f(e[m]['hi'])}" for m in METHODS]
            + ["yes" if e["methods_agree_on_the_bar"] else "**no**"]
            for n, e in out["interval_methods"][cond].items()
        ]
        parts += [
            f"## A. Interval on the share of runs covered, four methods: `{cond}`",
            "",
            "Wilson is the registered method. The last column says whether all four put "
            "the lower end on the same side of the bar.",
            "",
            _table(
                [
                    "estimator",
                    "covered",
                    "share",
                    "Wilson",
                    "Clopper-Pearson",
                    "Agresti-Coull",
                    "Wald",
                    "same side of bar",
                ],
                rows,
            ),
            "",
        ]
    t = out["runs_set_aside"]
    step = max(1, t["set_aside"] // 8)
    keep = sorted(
        {0, t["set_aside"], *range(0, t["set_aside"] + 1, step)}
        | {m for m in t["largest_m_at_or_above_bar"].values() if m is not None}
    )
    rows = [
        [str(r["set_aside_counted_as_missed"]), f"{r['covered']}/{r['runs']}"]
        + [_f(r[m + "_lo"], 4) for m in METHODS]
        for r in t["rows"]
        if r["set_aside_counted_as_missed"] in keep
    ]
    largest = ", ".join(
        f"{m.replace('_', ' ')} {'none' if v is None else v}"
        for m, v in t["largest_m_at_or_above_bar"].items()
    )
    parts += [
        "## B. The runs set aside, as a tipping point",
        "",
        f"{t['tested']} of {t['planned']} planned `{out['condition']}` runs passed integrity "
        f"and {t['set_aside']} were set aside. Here the denominator is the planned count, "
        "m of the runs set aside are counted as not covered and the rest as covered. The "
        "columns are the lower end of each interval. The largest m of "
        f"{t['set_aside']} at which the lower end is at or above the bar: {largest}. "
        "No run set aside is given an outcome; the last row is the worst case.",
        "",
        _table(["m counted as missed", "covered", *[m.replace("_", " ") for m in METHODS]], rows),
        "",
    ]
    r = out["resampling"]
    stats = ("coverage", "mean_error", "rmse", "median_abs_error", "mean_width_bounded")

    def cell(e: dict, s: str) -> str:
        nd = 3 if s == "coverage" else 2
        return f"{_f(e[s]['value'], nd)} ({_f(e[s]['lo_2_5'], nd)} to {_f(e[s]['hi_97_5'], nd)})"

    rows = [[f"`{n}`", *[cell(e, s) for s in stats]] for n, e in r["estimators"].items()]
    parts += [
        f"## C. Resampling the runs within pools: `{out['condition']}`",
        "",
        f"{r['draws']} resamples, seed {r['seed']}, each pool resampled to its own size "
        f"({', '.join(f'{k} {v}' for k, v in r['runs_by_pool'].items())}). Value, then the "
        "2.5 and 97.5 percentiles. Errors are in actions; the mean width is over bounded "
        "intervals only. " + r["caveat"],
        "",
        _table(
            [
                "estimator",
                "coverage",
                "mean error",
                "RMSE",
                "median abs error",
                "mean width (bounded)",
            ],
            rows,
        ),
        "",
        f"Leaving a pool or a run out, `{p}`:",
        "",
    ]
    e = r["estimators"][p]
    rows = [
        [f"without pool `{k}`", _f(v["coverage"], 4), _f(v["mean_error"], 2), _f(v["rmse"], 2)]
        for k, v in e["leave_one_pool_out"].items()
    ]
    j = e["leave_one_run_out"]
    rows += [
        [
            "without one run, lowest",
            _f(j["coverage"]["min"], 4),
            _f(j["mean_error"]["min"], 2),
            _f(j["rmse"]["min"], 2),
        ],
        [
            "without one run, highest",
            _f(j["coverage"]["max"], 4),
            _f(j["mean_error"]["max"], 2),
            _f(j["rmse"]["max"], 2),
        ],
    ]
    parts += [_table(["left out", "coverage", "mean error", "RMSE"], rows), ""]
    d = out["paired"]
    rows = []
    for n, v in d["against"].items():
        c, a = v["coverage"], v["abs_error"]
        rows.append(
            [
                f"`{n}`",
                f"{c['only_primary_covers']} / {c['only_other_covers']}",
                _f(c["holm_p"], 4),
                f"{a['primary_closer']} / {a['other_closer']} / {a['ties']}",
                _f(a["holm_p"], 4),
                f"{_f(a['mean_difference'], 2)} ({_f(a['lo_2_5'], 2)} to {_f(a['hi_97_5'], 2)})",
            ]
        )
    parts += [
        f"## D. `{p}` against each other estimator on the same runs: `{out['condition']}`",
        "",
        "Coverage: runs where only the primary covers / only the other covers, and the "
        f"exact McNemar p after Holm's adjustment over the {d['comparisons']} comparisons. "
        "Point: runs where the primary is closer / the other is closer / tied, the exact "
        "sign-test p after Holm, and the mean of the primary's absolute error less the "
        "other's with its resampled 2.5 and 97.5 percentiles (negative: the primary is "
        "closer). " + PAIRED_TESTS + " " + d["caveat"],
        "",
        _table(
            [
                "against",
                "only primary / only other covers",
                "Holm p",
                "closer / farther / tied",
                "Holm p",
                "mean abs-error difference",
            ],
            rows,
        ),
        "",
    ]
    for cond in STRESSED:
        s = out["interval_slack"][cond]
        rows = [
            [f"`{n}`"]
            + [_f(v["coverage_at_scale"][str(c)]) for c in s["scales"]]
            + [
                str(v["misses_below_interval"]),
                str(v["misses_above_interval"]),
                str(v["misses_the_rounded_ends_hold"]),
                str(v["nothing_to_scale"]),
            ]
            for n, v in s["estimators"].items()
        ]
        parts += [
            f"## E. Share of runs covered when the interval is scaled about its point: `{cond}`",
            "",
            "The distance from the point to the interval's end on the side of the true "
            "count is multiplied by the factor in the column head; 1.0 is the interval as "
            "registered. The next two columns count the registered interval's misses with "
            "the true count below it and above it, by the record's ends. *at the end* "
            "counts misses where the true count equals an end as the record rounds it "
            "(to 3 places): the miss is by less than the rounding, it is in neither "
            "of the two columns before, and any factor above 1 covers it. "
            "*no scale* counts runs with no finite point or a "
            "point outside its own interval, where there is nothing to scale about and "
            "the run is counted as the record has it at every factor. " + s["caveat"],
            "",
            _table(
                [
                    "estimator",
                    *[str(c) for c in s["scales"]],
                    "true count below",
                    "above",
                    "at the end",
                    "no scale",
                ],
                rows,
            ),
            "",
        ]
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--analysis", type=Path, default=CONFIRM)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--doc", type=Path, default=DOC)
    ap.add_argument("--draws", type=int, default=DRAWS)
    a = ap.parse_args(argv)
    out = summarise(json.loads(a.analysis.read_text()), draws=a.draws)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    a.doc.write_text(render(out))
    e = out["interval_methods"][CONDITION][PRIMARY]
    print(
        f"{PRIMARY}: {e['covered']}/{e['runs']}, lowest lower end {e['lowest_lower_end']}; "
        f"largest m keeping the bar {out['runs_set_aside']['largest_m_at_or_above_bar']} "
        f"-> {a.out}, {a.doc}"
    )


if __name__ == "__main__":
    main()
