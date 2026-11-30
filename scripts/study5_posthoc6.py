"""Study 5 without the end state, where each relay has its own outage. Post hoc; D133.

Not registered, no criterion, chosen knowing the results, and no verdict depends on it.
It reads `artifacts/study5/confirm.json` and nothing else; the frozen analysis
(`scripts/study5_lib.py`) is imported for its Wilson bound and is not changed.

It writes `artifacts/robustness/study5-posthoc6.json`, outside `artifacts/study5/`: that
directory holds what the frozen manifest records and nothing else (D131).

The objection it answers. Q3 asks whether the two telemetry logs alone count what both
missed, and `chapman_sa` covered 10 of the 277 runs of `s1`. In `s1` both relays are
killed together by design, so a reader can put that failure down to the design and
expect telemetry logs on separate outages to do without the end state. `s2` is a
registered condition in which each relay has its own outage, and the paper printed its
count for `chapman_sa` in one cell of a table and said nothing of it. So, per condition:

1. On which side the interval without the end state misses, and its error: a mean error
   near zero can be large errors of both signs.

2. How long the two relays were down together in each run, read from the run's schedule
   of stress events as it happened (`schedule` in the run's record).

3. The rank correlation, over all runs of the condition, between that overlap and the
   error of the point, with a permutation p-value. It is stated over the whole
   condition: no subset of runs is formed by overlap, by outage length or by anything
   else, and none is given a figure (docs/PREREG-STUDY5.md bars a claim about a subset
   defined by a band, a pool or a length of outage). The same is computed for the
   registered estimator, which reads the end state, to set beside it.

The p-value permutes runs as if they were independent. They replay shared sessions
(D112, D118), so it is likely too small, and the artifact says so.

    PYTHONPATH=src uv run python scripts/study5_posthoc6.py
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
OUT = ROOT / "artifacts" / "robustness" / "study5-posthoc6.json"
NO_END_STATE = "chapman_sa"
PRIMARY = "ll_sa_hom"
CONDITIONS = ("s1", "s2")
SPAN_RELAY = "otelcol-gw"
ACCESS_RELAY = "otelcol-node"
PERMUTATIONS = 10_000
SEED = 20261130
NOTE = (
    "Post hoc (docs/DECISIONS.md D133): computed after the verdicts of study 5 were read, "
    "knowing the results, with no registered criterion. No verdict depends on it. The "
    "overlap of the two relays' outages was chosen as a variable after the results; every "
    "figure is over all runs of a registered condition and none is over a subset of them. "
    "The permutation p-values take runs as independent, and runs replay shared sessions."
)


def outage(schedule: list[dict], service: str) -> tuple[float, float] | None:
    """The one window in which `service` was down, from the events as they happened."""
    kills = [e["at_s"] for e in schedule if e["service"] == service and e["action"] == "kill"]
    starts = [e["at_s"] for e in schedule if e["service"] == service and e["action"] == "start"]
    if not kills and not starts:
        return None
    if len(kills) != 1 or len(starts) != 1 or starts[0] < kills[0]:
        raise SystemExit(f"{service}: not one kill followed by one start")
    return kills[0], starts[0]


def overlap_s(schedule: list[dict]) -> float:
    """Seconds in which the span relay and the access relay were both down."""
    a, b = outage(schedule, SPAN_RELAY), outage(schedule, ACCESS_RELAY)
    if a is None or b is None:
        raise SystemExit("a stressed run with a relay that was never down")
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def _ranks(xs: list[float]) -> list[float]:
    """Ranks from 1, ties given the mean of the ranks they span."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def _pearson(x: list[float], y: list[float]) -> float:
    mx, my = math.fsum(x) / len(x), math.fsum(y) / len(y)
    sxy = math.fsum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    sxx = math.fsum((a - mx) ** 2 for a in x)
    syy = math.fsum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return float("nan")
    return sxy / math.sqrt(sxx * syy)


def spearman(x: list[float], y: list[float]) -> float:
    return _pearson(_ranks(x), _ranks(y))


def rank_correlation(x: list[float], y: list[float], seed: int = SEED) -> dict:
    """Spearman's rho and a two-sided permutation p-value, runs taken as independent."""
    rho = spearman(x, y)
    if math.isnan(rho):
        return {"defined": False, "why": "one of the two is the same in every run"}
    rx, ry = _ranks(x), _ranks(y)
    rng = random.Random(seed)
    extreme = 0
    for _ in range(PERMUTATIONS):
        rng.shuffle(ry)
        extreme += abs(_pearson(rx, ry)) >= abs(rho) - 1e-12
    return {
        "defined": True,
        "spearman_rho": round(rho, 3),
        "permutations": PERMUTATIONS,
        "seed": seed,
        "p_two_sided": round((extreme + 1) / (PERMUTATIONS + 1), 4),
        "p_takes_runs_as_independent": True,
    }


def _quartiles(xs: list[float]) -> dict:
    q1, q2, q3 = statistics.quantiles(xs, n=4, method="inclusive")
    return {"q1": round(q1, 3), "median": round(q2, 3), "q3": round(q3, 3)}


def describe(runs: list[dict], estimator: str, overlaps: list[float]) -> dict:
    est = [r["estimates"][estimator] for r in runs]
    if not all(e["bounded"] and e["point"] is not None for e in est):
        raise SystemExit(f"{estimator}: a run with no point or no upper end; not described")
    truths = [r["actions"] for r in runs]
    errors = [e["error"] for e in est]
    covered = sum(e["covers"] for e in est)
    below = sum(e["hi"] < t for e, t in zip(est, truths, strict=True))
    above = sum(e["lo"] > t for e, t in zip(est, truths, strict=True))
    if covered + below + above != len(runs):
        raise SystemExit(f"{estimator}: the sides of the misses do not add up")
    w_lo, w_hi = lib.wilson(covered, len(runs))
    return {
        "estimator": estimator,
        "runs": len(runs),
        "covered": covered,
        "wilson_lo": round(w_lo, 4),
        "wilson_hi": round(w_hi, 4),
        "interval_ends_below_the_true_count": below,
        "interval_starts_above_the_true_count": above,
        "point_below_the_true_count": sum(x < 0 for x in errors),
        "point_above_the_true_count": sum(x > 0 for x in errors),
        "error": {
            "mean": round(math.fsum(errors) / len(errors), 3),
            "median_abs": round(statistics.median(abs(x) for x in errors), 3),
            "least": round(min(errors), 3),
            "most": round(max(errors), 3),
        },
        "overlap_against_error": rank_correlation(overlaps, errors),
    }


def condition(runs: list[dict]) -> dict:
    overlaps = [overlap_s(r["schedule"]) for r in runs]
    shorter = [
        min(
            b - a
            for a, b in (outage(r["schedule"], SPAN_RELAY), outage(r["schedule"], ACCESS_RELAY))
        )
        for r in runs
    ]
    return {
        "runs": len(runs),
        "both_relays_down_together_s": {
            **_quartiles(overlaps),
            "runs_with_none": sum(o == 0 for o in overlaps),
            "runs_in_which_it_is_the_whole_of_the_shorter_outage": sum(
                abs(o - s) < 1e-9 for o, s in zip(overlaps, shorter, strict=True)
            ),
        },
        "without_the_end_state": describe(runs, NO_END_STATE, overlaps),
        "registered": describe(runs, PRIMARY, overlaps),
    }


def summarise(confirm: dict) -> dict:
    return {
        "note": NOTE,
        "post_hoc": True,
        "relays": {"spans": SPAN_RELAY, "access": ACCESS_RELAY},
        "by_condition": {
            c: condition([r for r in confirm["runs"] if r["condition"] == c]) for c in CONDITIONS
        },
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--analysis", type=Path, default=CONFIRM)
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args(argv)
    out = summarise(json.loads(a.analysis.read_text()))
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    s = out["by_condition"]["s2"]["without_the_end_state"]
    print(
        f"s2, {NO_END_STATE}: {s['covered']} of {s['runs']} covered, "
        f"{s['interval_ends_below_the_true_count']} below, "
        f"{s['interval_starts_above_the_true_count']} above -> {a.out}"
    )


if __name__ == "__main__":
    main()
