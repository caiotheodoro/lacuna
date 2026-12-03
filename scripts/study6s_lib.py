"""Study 6S: the analysis, as functions of per-run records. Frozen with `docs/PREREG-STUDY6S.md`.

`scripts/study5_lib.py` scores a run and is used unchanged. This file adds what study 5 did
not register and its post hoc readings asked for:

- an intention-to-treat reading as the primary one: every planned run is in the
  denominator, and a run set aside, interrupted or never made is counted as not covered;
- comparators with a criterion: `chapman_te`, `ll_independence`, `ll_bic`,
  `ll_bic_extended`, a placebo of the registered interval's width hung on the union count,
  and a line fitted on the outage length (leave one run out);
- a block-clustered interval over the order the runs were made in;
- a manipulation check for the condition that makes the estimator's assumption false.

Nothing here draws at random except `block_bootstrap`, whose seed is an argument.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import study5_lib as lib

from lacuna.estimators import existence, loglinear

PRIMARY = "ll_sa_hom"
ALPHA = 0.05
COVERAGE_FLOOR = lib.COVERAGE_FLOOR
UNBOUNDED_MAX = lib.UNBOUNDED_MAX
# Estimators with an interval, compared with the primary on interval score and coverage.
COMPARATORS = ("chapman_te", "ll_independence", "ll_bic", "ll_bic_extended",
               "placebo_width", "outage_line")  # fmt: skip
TABLE_ESTIMATORS = {
    "ll_independence": loglinear.independence,
    "ll_bic_extended": existence.best_bic_extended,
}
BLOCK = 10  # runs of a condition, in plan order, per block
BOOT_DRAWS = 10_000
BOOT_SEED = 20261203
MANIPULATION_GAP = 0.05
OUTAGE = "span_relay_outage_s"
LEVEL = 0.95


def pooled(record: dict) -> np.ndarray:
    t = np.sum([np.asarray(v) for v in record["tables"].values()], axis=0).astype(np.int64)
    t[0] = 0
    return t


def add_table_estimators(record: dict) -> dict:
    """`ll_independence`, `ll_bic_extended` and the placebo, from the run's own tables."""
    table, n_true = pooled(record), record["actions"]
    n = int(table.sum())
    est = dict(record["estimates"])
    for name, fn in TABLE_ESTIMATORS.items():
        est[name] = lib.score(lib._safe(name, n, lambda fn=fn: fn(table)), n_true)
    p = est[PRIMARY]
    union = record["union_count"]
    if p["bounded"] and p["hi"] != "inf":
        width = float(p["hi"]) - float(p["lo"])
        est["placebo_width"] = interval_row(union + width / 2, union, union + width, n_true)
    else:
        est["placebo_width"] = interval_row(math.inf, union, math.inf, n_true)
    return {**record, "estimates": est}


def interval_row(point: float, lo: float, hi: float, n_true: int) -> dict:
    """A row in the form of `lib.score`, for something that is not an `Estimate`."""
    fin = math.isfinite(point) and math.isfinite(hi)
    return {
        "point": round(point, 3) if math.isfinite(point) else "inf",
        "lo": round(lo, 3),
        "hi": round(hi, 3) if math.isfinite(hi) else "inf",
        "covers": bool(lo <= n_true <= hi),
        "bounded": bool(fin),
        "abs_error": round(abs(point - n_true), 3) if math.isfinite(point) else "inf",
        "error": float(point - n_true) if math.isfinite(point) else None,
        "detail": {},
    }


def add_outage_line(records: Sequence[dict]) -> list[dict]:
    """A least-squares line of the hidden count on the span relay's outage length, fitted on
    every other run of the list; interval: the point plus and minus the 0.95 quantile of
    the absolute residuals of the runs it was fitted on. It reads other runs' true counts
    and the stress schedule: no auditor has either. A floor, not a method."""
    x = np.array([np.nan if r.get(OUTAGE) is None else float(r[OUTAGE]) for r in records])
    y = np.array([float(r["actions"] - r["union_count"]) for r in records])
    out = []
    for i, r in enumerate(records):
        keep = np.arange(len(records)) != i
        keep &= ~np.isnan(x)
        est = dict(r["estimates"])
        if keep.sum() < 3 or np.isnan(x[i]):
            est["outage_line"] = interval_row(math.inf, r["union_count"], math.inf, r["actions"])
        else:
            xs, ys = x[keep], y[keep]
            if np.ptp(xs) == 0:
                slope, icpt = 0.0, float(np.mean(ys))
            else:
                slope, icpt = (float(v) for v in np.polyfit(xs, ys, 1))
            half = float(np.quantile(np.abs(ys - (icpt + slope * xs)), LEVEL))
            point = r["union_count"] + max(0.0, icpt + slope * float(x[i]))
            est["outage_line"] = interval_row(point, point - half, point + half, r["actions"])
        out.append({**r, "estimates": est})
    return out


def interval_score(e: dict, n_true: int, alpha: float = ALPHA) -> float:
    """Gneiting and Raftery (2007): width plus 2/alpha times the miss. Lower is better."""
    if not e["bounded"] or e["hi"] == "inf":
        return math.inf
    lo, hi = float(e["lo"]), float(e["hi"])
    return (hi - lo) + (2 / alpha) * max(0.0, lo - n_true) + (2 / alpha) * max(0.0, n_true - hi)


def binom_two_sided(k: int, n: int) -> float:
    """Exact two-sided sign test p for k of n at one half."""
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2**n
    return min(1.0, 2 * tail)


def holm(ps: dict[str, float]) -> dict[str, float]:
    order = sorted(ps, key=lambda k: ps[k])
    out, worst = {}, 0.0
    for i, k in enumerate(order):
        worst = max(worst, min(1.0, (len(order) - i) * ps[k]))
        out[k] = worst
    return out


def itt(records: Sequence[dict], planned: int, name: str = PRIMARY) -> dict:
    """Coverage with every planned run in the denominator. A run not in `records` (set
    aside, interrupted, not made) is not covered and is not unbounded."""
    k = sum(r["estimates"][name]["covers"] for r in records)
    unbounded = sum(not r["estimates"][name]["bounded"] for r in records)
    lo, hi = lib.wilson(k, planned) if planned else (0.0, 1.0)
    cov = "pass" if lo >= COVERAGE_FLOOR else "missed" if hi < COVERAGE_FLOOR else "not shown"
    unb = (
        "pass" if planned and unbounded / planned < UNBOUNDED_MAX
        else "missed" if planned and lib.exact_lower(unbounded, planned) >= UNBOUNDED_MAX
        else "not shown"
    )  # fmt: skip
    reading = "pass" if (cov, unb) == ("pass", "pass") else (
        "missed" if "missed" in (cov, unb) else "not shown")  # fmt: skip
    return {
        "planned": planned, "analysed": len(records), "covered": k,
        "coverage": round(k / planned, 4) if planned else None,
        "wilson_lo": round(lo, 4), "wilson_hi": round(hi, 4), "unbounded": unbounded,
        "clauses": {"coverage": cov, "unbounded": unb}, "reading": reading,
    }  # fmt: skip


def block_bootstrap(
    covered_by_index: dict[int, bool], planned: int, block: int = BLOCK,
    draws: int = BOOT_DRAWS, seed: int = BOOT_SEED,
) -> dict:  # fmt: skip
    """Coverage (intention to treat) resampling whole blocks of consecutive runs.

    `covered_by_index` is plan index -> covered, for the runs analysed; any other planned
    index is not covered. Blocks are indices `0..block-1`, `block..2*block-1`, ...
    """
    if planned == 0:
        return {"blocks": 0, "block": block, "draws": draws, "seed": seed, "coverage": None,
                "lower_2_5": None, "upper_97_5": None, "design_effect": None,
                "reading": "not shown"}  # fmt: skip
    hits = np.array([bool(covered_by_index.get(i, False)) for i in range(planned)], float)
    blocks = [hits[i : i + block] for i in range(0, planned, block)]
    sums = np.array([b.sum() for b in blocks])
    sizes = np.array([len(b) for b in blocks])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(blocks), size=(draws, len(blocks)))
    stat = sums[pick].sum(axis=1) / sizes[pick].sum(axis=1)
    p = float(hits.mean()) if planned else 0.0
    # Design effect: variance of block means against the binomial one.
    means = sums / sizes
    binom_var = p * (1 - p) / float(np.mean(sizes)) if 0 < p < 1 else 0.0
    deff = float(np.var(means, ddof=1) / binom_var) if binom_var and len(blocks) > 1 else None
    lo = float(np.quantile(stat, 0.025))
    return {
        "blocks": len(blocks), "block": block, "draws": draws, "seed": seed,
        "coverage": round(p, 4), "lower_2_5": round(lo, 4),
        "upper_97_5": round(float(np.quantile(stat, 0.975)), 4),
        "design_effect": None if deff is None else round(deff, 3),
        "reading": "pass" if lo >= COVERAGE_FLOOR else "not shown",
    }  # fmt: skip


def head_to_head(records: Sequence[dict], names: Sequence[str] = COMPARATORS) -> dict:
    """The primary against each comparator on the same runs: interval score (exact sign
    test, Holm over the comparators) and coverage (discordant runs, exact, Holm)."""
    rows, p_score, p_cover = {}, {}, {}
    for name in names:
        better = worse = tie = only_p = only_c = both = neither = 0
        s_p, s_c = [], []
        for r in records:
            a, b = r["estimates"][PRIMARY], r["estimates"][name]
            sa, sb = interval_score(a, r["actions"]), interval_score(b, r["actions"])
            s_p.append(sa)
            s_c.append(sb)
            better += sa < sb
            worse += sa > sb
            tie += sa == sb
            both += a["covers"] and b["covers"]
            neither += not a["covers"] and not b["covers"]
            only_p += a["covers"] and not b["covers"]
            only_c += b["covers"] and not a["covers"]
        p_score[name] = binom_two_sided(better, better + worse)
        p_cover[name] = binom_two_sided(only_p, only_p + only_c)
        fin_p = [v for v in s_p if math.isfinite(v)]
        fin_c = [v for v in s_c if math.isfinite(v)]
        cov = lib.coverage(list(records), name) if records else None
        rows[name] = {
            "runs": len(records),
            "coverage": cov,
            "interval_score": {
                "primary_better": better, "comparator_better": worse, "ties": tie,
                "primary_mean_over_finite": round(float(np.mean(fin_p)), 3) if fin_p else None,
                "comparator_mean_over_finite": round(float(np.mean(fin_c)), 3) if fin_c else None,
                "comparator_unscored": len(s_c) - len(fin_c),
                "p": p_score[name],
            },
            "coverage_paired": {"both": both, "only_primary": only_p, "only_comparator": only_c,
                                "neither": neither, "p": p_cover[name]},
        }  # fmt: skip
    h_score, h_cover = holm(p_score), holm(p_cover)
    for name in names:
        s, c = rows[name]["interval_score"], rows[name]["coverage_paired"]
        s["p_holm"], c["p_holm"] = h_score[name], h_cover[name]
        s["reading"] = (
            "not separated" if s["p_holm"] >= ALPHA
            else "primary better" if s["primary_better"] > s["comparator_better"]
            else "comparator better"
        )  # fmt: skip
        c["reading"] = (
            "not separated" if c["p_holm"] >= ALPHA
            else "primary covers more" if c["only_primary"] > c["only_comparator"]
            else "comparator covers more"
        )  # fmt: skip
    return rows


def manipulation(records: Sequence[dict], gap: float = MANIPULATION_GAP) -> dict:
    """Does the end state show what both telemetry logs lost as often as it shows the rest?

    The estimator takes the two shares to be equal. Summed over the runs:
    `lost_by_both.shown_by_end_state / actions` against `rest_shown / rest`. "achieved"
    when they differ by at least `gap` either way; `direction` says which way.
    """
    tot = dict.fromkeys(lib.LOST_KEYS, 0)
    for r in records:
        for k in lib.LOST_KEYS:
            tot[k] += int((r.get("lost_by_both") or {}).get(k, 0))
    lost = tot["shown_by_end_state"] / tot["actions"] if tot["actions"] else None
    rest = tot["rest_shown"] / tot["rest"] if tot["rest"] else None
    diff = None if lost is None or rest is None else rest - lost
    return {
        **tot,
        "share_shown_of_lost_by_both": None if lost is None else round(lost, 4),
        "share_shown_of_the_rest": None if rest is None else round(rest, 4),
        "rest_minus_lost": None if diff is None else round(diff, 4),
        "threshold": gap,
        "direction": None if diff is None
        else "the lost are shown less" if diff > 0 else "the lost are shown more",
        "reading": "no action lost by both" if diff is None
        else "achieved" if abs(diff) >= gap else "not achieved",
    }  # fmt: skip


def by_group(records: Sequence[dict], key, name: str = PRIMARY) -> dict:
    out: dict[str, list[int]] = {}
    for r in records:
        g = out.setdefault(str(key(r)), [0, 0])
        g[0] += bool(r["estimates"][name]["covers"])
        g[1] += 1
    return {k: {"covered": v[0], "runs": v[1]} for k, v in sorted(out.items())}
