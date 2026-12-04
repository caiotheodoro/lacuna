"""Study 7S: what is computed from a run's record, and the tests. No file is read here.

Everything study 6S computed is taken from `scripts/study6s_lib.py`, unedited. Added:

- the check `lacuna.estimators.fit_check.sa_hom_fit` on the run's pooled table;
- `ll_sa_hom_gated`: `ll_sa_hom`'s interval when the check is quiet or has nothing to
  compare, and no upper end (the floor `union_bound`'s answer) when it fires;
- two rules that use no estimator, fixed from study 6S's q1 runs before any run of this
  study (`docs/PREREG-STUDY7S.md`): `rule_ratio`, from the count seen U to 1.2 U, and
  `rule_add`, from U to U + 50;
- Fisher's exact test, one-sided, and one Holm correction over every test of the study.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import study5_lib as lib
import study6s_lib as s

from lacuna.estimators import fit_check

PRIMARY = s.PRIMARY
GATED = "ll_sa_hom_gated"
RULE_RATIO = 1.2
RULE_ADD = 50
RULES = ("rule_ratio", "rule_add")
FLOORS = ("trust_trace", "union_count", "union_bound")
# Named in the tables of every condition, beside the primary and the floors.
TABLE = (PRIMARY, GATED, *RULES, "placebo_width", "chapman_te", "ll_bic", "ll_bic_extended",
         "ll_independence")  # fmt: skip
QUIET_MAX = 0.15  # D1: the largest share of q1 runs the check may fire on
REPLICATION_MIN = 0.90  # H1: covered / planned on q1


def add_rows(record: dict) -> dict:
    """The check, the gated interval and the two rules, added to one run's record."""
    n_true, union = record["actions"], record["union_count"]
    check = fit_check.sa_hom_fit(s.pooled(record))
    est = dict(record["estimates"])
    p = est[PRIMARY]
    if check.fires:
        est[GATED] = s.interval_row(math.inf, union, math.inf, n_true)
    else:
        est[GATED] = {**p, "detail": {}}
    est["rule_ratio"] = s.interval_row(
        union * (1 + RULE_RATIO) / 2, union, RULE_RATIO * union, n_true
    )
    est["rule_add"] = s.interval_row(union + RULE_ADD / 2, union, union + RULE_ADD, n_true)
    return {**record, "estimates": est, "fit_check": check.as_dict()}


def fisher_greater(a: int, b: int, c: int, d: int) -> float:
    """One-sided exact p that the first row's share exceeds the second's, in the table
    [[a, b], [c, d]] (a and c are the "yes" counts)."""
    n1, n2, k = a + b, c + d, a + c
    if n1 == 0 or n2 == 0:
        return 1.0
    total = math.comb(n1 + n2, k)
    return min(1.0, sum(
        math.comb(n1, x) * math.comb(n2, k - x)
        for x in range(a, min(n1, k) + 1) if 0 <= k - x <= n2
    ) / total)  # fmt: skip


def fires(r: dict) -> bool:
    """An undefined check (nothing to compare) is a check that did not fire."""
    return bool(r["fit_check"]["fires"])


def check_summary(records: Sequence[dict]) -> dict:
    n = len(records)
    k = sum(fires(r) for r in records)
    undefined = sum(r["fit_check"]["fires"] is None for r in records)
    lo, hi = lib.wilson(k, n)
    fired = [r for r in records if fires(r)]
    quiet = [r for r in records if not fires(r)]

    def missed(rs: Sequence[dict]) -> int:
        return sum(not r["estimates"][PRIMARY]["covers"] for r in rs)

    return {
        "runs": n, "fired": k, "undefined": undefined,
        "share_fired": round(k / n, 4) if n else None,
        "wilson_lo": round(lo, 4), "wilson_hi": round(hi, 4),
        "primary_missed_when_fired": [missed(fired), len(fired)],
        "primary_missed_when_quiet": [missed(quiet), len(quiet)],
        "p_fired_runs_miss_more": fisher_greater(
            missed(fired), len(fired) - missed(fired), missed(quiet), len(quiet) - missed(quiet)
        ),
    }  # fmt: skip


def gate_summary(records: Sequence[dict]) -> dict:
    """The gated interval: how often it refuses, and what it covers when it answers."""
    answered = [r for r in records if not fires(r)]
    k = sum(bool(r["estimates"][PRIMARY]["covers"]) for r in answered)
    lo, hi = lib.wilson(k, len(answered))
    return {
        "runs": len(records), "refused": len(records) - len(answered),
        "answered": len(answered), "answered_covered": k,
        "coverage_when_answered": round(k / len(answered), 4) if answered else None,
        "wilson_lo": round(lo, 4), "wilson_hi": round(hi, 4),
        "reading": "repairs" if answered and lo >= s.COVERAGE_FLOOR else "does not repair",
    }  # fmt: skip


def score_summary(records: Sequence[dict], names: Sequence[str]) -> dict:
    """Mean and median interval score and width per name, beside the hidden count."""
    out = {}
    for name in names:
        if not all(name in r["estimates"] for r in records):
            continue
        scores = [s.interval_score(r["estimates"][name], r["actions"]) for r in records]
        fin = [x for x in scores if math.isfinite(x)]
        widths = [
            float(e["hi"]) - float(e["lo"])
            for e in (r["estimates"][name] for r in records)
            if e["bounded"] and e["hi"] != "inf"
        ]
        out[name] = {
            "scored": len(fin), "unscored": len(scores) - len(fin),
            "mean_interval_score": round(sum(fin) / len(fin), 3) if fin else None,
            "median_interval_score": round(_median(fin), 3) if fin else None,
            "median_width": round(_median(widths), 3) if widths else None,
        }  # fmt: skip
    hidden = [r["actions"] - r["union_count"] for r in records]
    out["_hidden"] = {"median": _median(hidden) if hidden else None,
                      "max": max(hidden) if hidden else None}  # fmt: skip
    return out


def _median(xs: Sequence[float]) -> float:
    ys = sorted(xs)
    m = len(ys) // 2
    return float(ys[m]) if len(ys) % 2 else (ys[m - 1] + ys[m]) / 2


def family(ps: dict[str, float]) -> dict[str, dict]:
    """One Holm correction over every test of the study that has a p."""
    adj = s.holm(ps)
    return {k: {"p": ps[k], "p_holm": adj[k], "below_alpha": adj[k] < s.ALPHA} for k in ps}
