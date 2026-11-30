"""What the registered interval of study 5 says beyond its width. Post hoc; D129.

Not registered, no criterion, chosen knowing the results, and no verdict depends on it.
It reads `artifacts/study5/confirm.json` and nothing else; the frozen analysis
(`scripts/study5_lib.py`) is imported for its Wilson bound and bar and is not changed.

It writes `artifacts/robustness/study5-posthoc5.json`, outside `artifacts/study5/`: that
directory is the one the frozen manifest records, and this file never was in it (D131).

The objection it answers. P1 counts runs whose 95% interval holds the true count. In
`s1` the registered interval is wider than the count it is after: a run hides about 22
actions from every log and the interval is about 32 actions wide. Coverage alone does
not say whether such an interval locates the count or is merely long enough. So, per run:

1. A placebo of the same width. `[union_count, union_count + w]`, where `w` is the width
   of that run's registered interval. It starts at the floor every log already gives and
   estimates nothing; it borrows the registered interval's length, which is not free of
   the estimate. It is scored by the registered coverage rule, and the registered
   coverage clause is read on it as it is on the primary estimator.

2. Placebos of one length for every run. `[union_count, union_count + c]` for `c` the
   median registered width, and the smallest whole `c` that covers as many runs as the
   registered interval does. The second is fitted to the true counts and no auditor
   could set it.

3. What separates the registered interval from the placebos: how often its lower end is
   above the union (it says actions are missing; a placebo that starts at the union never
   does), on which side it misses, and the interval score of Gneiting and Raftery (2007),
   width plus 2/alpha times the distance by which the truth lies outside, alpha = 0.05,
   lower is better.

    PYTHONPATH=src uv run python scripts/study5_posthoc5.py
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
OUT = ROOT / "artifacts" / "robustness" / "study5-posthoc5.json"
PRIMARY = "ll_sa_hom"
BESIDE = "chapman_te"
CONDITIONS = ("s1", "s2")
ALPHA = 0.05
NOTE = (
    "Post hoc (docs/DECISIONS.md D129): computed after the verdicts of study 5 were read, "
    "knowing the results, with no registered criterion. No verdict depends on it. The "
    "placebos are not estimators: each starts at the union count and borrows a width."
)


def interval_score(lo: float, hi: float, truth: float, alpha: float = ALPHA) -> float:
    """Width plus 2/alpha times the distance by which `truth` is outside `[lo, hi]`."""
    return (hi - lo) + (2 / alpha) * (max(lo - truth, 0.0) + max(truth - hi, 0.0))


def describe(intervals: list[tuple[float, float]], truths: list[int]) -> dict:
    """Coverage of bounded intervals by the registered rule, the side of each miss, the
    registered coverage clause read on the share, and the mean interval score."""
    n = len(intervals)
    covered = sum(lo <= t <= hi for (lo, hi), t in zip(intervals, truths, strict=True))
    below = sum(hi < t for (_, hi), t in zip(intervals, truths, strict=True))
    above = sum(lo > t for (lo, _), t in zip(intervals, truths, strict=True))
    w_lo, w_hi = lib.wilson(covered, n)
    widths = [hi - lo for lo, hi in intervals]
    scores = [interval_score(lo, hi, t) for (lo, hi), t in zip(intervals, truths, strict=True)]
    return {
        "runs": n,
        "covered": covered,
        "wilson_lo": round(w_lo, 4),
        "wilson_hi": round(w_hi, 4),
        "coverage_clause_as_registered_would_read": (
            "pass" if w_lo >= lib.COVERAGE_FLOOR else "fail"
        ),
        "interval_ends_below_the_true_count": below,
        "interval_starts_above_the_true_count": above,
        "width": {"median": round(statistics.median(widths), 3), "mean": round(_mean(widths), 3)},
        "mean_interval_score": round(_mean(scores), 3),
    }


def _mean(xs: list[float]) -> float:
    return math.fsum(xs) / len(xs)


def _quartiles(xs: list[float]) -> dict:
    q1, q2, q3 = statistics.quantiles(xs, n=4, method="inclusive")
    return {"q1": round(q1, 3), "median": round(q2, 3), "q3": round(q3, 3)}


def smallest_constant(hidden: list[int], target: int) -> int:
    """The smallest whole c at which [union, union + c] holds the truth in `target` runs."""
    return sorted(hidden)[target - 1]


def condition(runs: list[dict], primary: str = PRIMARY, beside: str = BESIDE) -> dict:
    est = [r["estimates"][primary] for r in runs]
    if not all(e["bounded"] for e in est):
        raise SystemExit(f"{primary} has an unbounded interval here: a width is not defined")
    truths = [r["actions"] for r in runs]
    unions = [r["union_count"] for r in runs]
    hidden = [t - u for t, u in zip(truths, unions, strict=True)]
    reg = [(e["lo"], e["hi"]) for e in est]
    widths = [hi - lo for lo, hi in reg]
    same = [(u, u + w) for u, w in zip(unions, widths, strict=True)]
    c_med = statistics.median(widths)
    registered = describe(reg, truths)
    c_fit = smallest_constant(hidden, registered["covered"])
    reg_cov = [lo <= t <= hi for (lo, hi), t in zip(reg, truths, strict=True)]
    pla_cov = [lo <= t <= hi for (lo, hi), t in zip(same, truths, strict=True)]
    with_hidden = [i for i, h in enumerate(hidden) if h > 0]
    out = {
        "runs": len(runs),
        "actions_in_no_log": {
            "mean": round(_mean(hidden), 3),
            **_quartiles(hidden),
            "runs_with_any": len(with_hidden),
        },
        "registered_interval": {
            "estimator": primary,
            **registered,
            "lower_end_above_the_union_count": sum(
                lo > u for (lo, _), u in zip(reg, unions, strict=True)
            ),
            "lower_end_is_the_union_count": sum(
                lo == u for (lo, _), u in zip(reg, unions, strict=True)
            ),
            "width_over_actions_in_no_log": _quartiles(
                [widths[i] / hidden[i] for i in with_hidden]
            ),
        },
        "placebo_union_plus_the_run_s_registered_width": {
            "interval": "[union_count, union_count + width of the run's registered interval]",
            **describe(same, truths),
            "against_the_registered_interval": {
                "both_cover": sum(a and b for a, b in zip(reg_cov, pla_cov, strict=True)),
                "registered_only": sum(a and not b for a, b in zip(reg_cov, pla_cov, strict=True)),
                "placebo_only": sum(b and not a for a, b in zip(reg_cov, pla_cov, strict=True)),
                "neither": sum(not a and not b for a, b in zip(reg_cov, pla_cov, strict=True)),
            },
        },
        "placebo_union_plus_the_median_registered_width": {
            "interval": "[union_count, union_count + c], c the median registered width",
            "c": round(c_med, 3),
            **describe([(u, u + c_med) for u in unions], truths),
        },
        "placebo_union_plus_a_constant_fitted_to_the_true_counts": {
            "interval": "[union_count, union_count + c], c the smallest whole number that "
            "covers as many runs as the registered interval",
            "c": c_fit,
            "fitted_to_the_true_counts": True,
            **describe([(u, u + c_fit) for u in unions], truths),
        },
    }
    b = [r["estimates"][beside] for r in runs]
    if all(e["bounded"] for e in b):
        out["beside_it"] = {
            "estimator": beside,
            **describe([(e["lo"], e["hi"]) for e in b], truths),
        }
    return out


def summarise(confirm: dict) -> dict:
    out: dict = {
        "note": NOTE,
        "post_hoc": True,
        "primary": PRIMARY,
        "interval_score": {
            "alpha": ALPHA,
            "penalty_per_action_outside": round(2 / ALPHA),
            "definition": "width + (2/alpha) * distance by which the true count is outside "
            "the interval; lower is better (Gneiting and Raftery 2007)",
        },
        "bar": lib.COVERAGE_FLOOR,
        "by_condition": {},
    }
    for c in CONDITIONS:
        out["by_condition"][c] = condition([r for r in confirm["runs"] if r["condition"] == c])
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--analysis", type=Path, default=CONFIRM)
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args(argv)
    out = summarise(json.loads(a.analysis.read_text()))
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    s = out["by_condition"]["s1"]
    print(
        f"s1: registered {s['registered_interval']['covered']} of {s['runs']}, "
        f"same-width placebo {s['placebo_union_plus_the_run_s_registered_width']['covered']} "
        f"-> {a.out}"
    )


if __name__ == "__main__":
    main()
