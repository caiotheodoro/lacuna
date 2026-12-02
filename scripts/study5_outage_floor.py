"""Study 5: two floors that use no witness overlap, beside the registered estimate. Post hoc; D141.

Rule 5 of AGENTS.md: the floor is always reported. Study 5's tables carry `trust_trace`,
`union_count` and `union_bound`. None of them can guess how many actions no witness saw.
In study 5 the loss is one outage of the telemetry relays, and how long it lasted is in
every run's record. A reader who knows the rig can therefore guess the hidden count from
the outage length alone, with no capture-recapture at all. If that guess is as good as
the registered estimate, the estimate has shown little on this rig. This script makes
the guess and prints it beside `ll_sa_hom`.

Two comparators, both for the count no witness holds (`actions - union_count`):

`pool_constant`  the median hidden count of the runs of the other two pools. It reads
                 nothing about the run it predicts but its union.
`outage_fit`     a least-squares line of the hidden count on `span_relay_outage_s`,
                 fitted on the runs of the other two pools.

Each is turned into a count of actions by adding the run's own `union_count`, and is
given an interval: the point plus and minus the 0.95 quantile of the absolute residuals
of the runs it was fitted on. Pools are left out whole because runs of a pool replay
shared sessions (`artifacts/study5/posthoc3.json`); a fit that saw the pool would have
seen some of the sessions it predicts.

What the comparators know that the estimator does not. Both are fitted to the true
hidden counts of other runs of the same rig, same task mix and same condition. An
auditor has no such counts: they are what is being estimated. `outage_fit` also reads
the length of the outage from the stress schedule. So neither is a method an auditor
could run. They are floors for reading study 5, and they answer one question: how much
of `ll_sa_hom`'s accuracy on this rig could have been had from knowing the rig.

Nothing is drawn at random, so there is no seed. The paired tests are exact and treat
runs as independent, which they are not; they are printed as descriptions.

The script reads `artifacts/study5/confirm.json` and nothing else. The frozen analysis
(`scripts/study5_lib.py`) is imported for its constants and its Wilson interval and is
not changed; no sealed artifact is written.

    PYTHONPATH=src uv run python scripts/study5_outage_floor.py           # write
    PYTHONPATH=src uv run python scripts/study5_outage_floor.py --check   # fail if stale

It writes `artifacts/robustness/study5-outage-floor.json` and
`docs/STUDY5-OUTAGE-FLOOR.md`, which is generated and not edited by hand.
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

import study5_lib as lib  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
OUT = ROOT / "artifacts" / "robustness" / "study5-outage-floor.json"
DOC = ROOT / "docs" / "STUDY5-OUTAGE-FLOOR.md"
PRIMARY = "ll_sa_hom"
CONDITION = "s1"
STRESSED = ("s1", "s2")
COMPARATORS = ("pool_constant", "outage_fit")
OUTAGE = "span_relay_outage_s"
LEVEL = 0.95
NOTE = (
    "Post hoc (docs/DECISIONS.md D141): computed after the verdicts of study 5 were read, "
    "knowing the results, with no registered criterion, from artifacts/study5/confirm.json "
    "alone. No verdict depends on it."
)
KNOWS = (
    "Both comparators are fitted to the true hidden counts of the runs of the other two "
    "pools, which no auditor has, and outage_fit reads the outage length from the stress "
    "schedule. Neither is a method an auditor could run; they are floors for reading "
    "study 5."
)
WHICH_OUTAGE = (
    "span_relay_outage_s is the outage of the gateway relay (study5_lib.outage_s). In s1 "
    "both relays go down and come back together, so it is the outage. In s2 each relay has "
    "its own outage and an agent is killed too, so it is one of several lengths and the "
    "line has less to read."
)
INDEPENDENCE = (
    "The Wilson intervals and the exact paired tests treat runs as independent. Runs of a "
    "pool replay shared sessions (artifacts/study5/posthoc3.json), so they are "
    "descriptions and not tests."
)


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None or not math.isfinite(x) else round(float(x), nd)


def rows(analysis: dict, condition: str) -> list[dict]:
    """The runs of one condition that the registered analysis kept, in its order."""
    return [r for r in analysis["runs"] if r["condition"] == condition]


def columns(runs: list[dict]) -> dict[str, np.ndarray]:
    return {
        "pool": np.array([r["pool"] for r in runs]),
        "actions": np.array([r["actions"] for r in runs], dtype=float),
        "union": np.array([r["union_count"] for r in runs], dtype=float),
        "hidden": np.array([r["actions"] - r["union_count"] for r in runs], dtype=float),
        "outage": np.array([r[OUTAGE] for r in runs], dtype=float),
    }


def line(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Least-squares slope and intercept of y on x."""
    a = np.vstack([x, np.ones(len(x))]).T
    slope, intercept = np.linalg.lstsq(a, y, rcond=None)[0]
    return float(slope), float(intercept)


def leave_one_pool_out(c: dict[str, np.ndarray], comparator: str) -> dict:
    """Predict each pool's hidden counts from the other pools only.

    Returns the predicted hidden count and the half-width of the interval for every run,
    and what was fitted for each pool left out.
    """
    if comparator not in COMPARATORS:
        raise ValueError(f"unknown comparator {comparator!r}")
    pred = np.full(len(c["hidden"]), np.nan)
    half = np.full(len(c["hidden"]), np.nan)
    fits = {}
    for pool in sorted(set(c["pool"].tolist())):
        test = c["pool"] == pool
        train = ~test
        if not train.any():
            raise ValueError("leaving a pool out needs a second pool")
        if comparator == "pool_constant":
            slope, intercept = 0.0, float(np.median(c["hidden"][train]))
        else:
            slope, intercept = line(c["outage"][train], c["hidden"][train])
        fitted = slope * c["outage"][train] + intercept
        q = float(np.quantile(np.abs(fitted - c["hidden"][train]), LEVEL))
        pred[test] = slope * c["outage"][test] + intercept
        half[test] = q
        fits[pool] = {
            "fitted_on_runs": int(train.sum()),
            "predicted_runs": int(test.sum()),
            "slope_actions_per_s": _r(slope),
            "intercept_actions": _r(intercept),
            "interval_half_width": _r(q),
        }
    return {"pred": pred, "half": half, "fits": fits}


def comparator_estimates(c: dict[str, np.ndarray], comparator: str) -> tuple[list[dict], dict]:
    """One record per run in the form of `study5_lib.score`, and the fits behind them."""
    fit = leave_one_pool_out(c, comparator)
    out = []
    for i in range(len(c["actions"])):
        point = c["union"][i] + fit["pred"][i]
        lo, hi = point - fit["half"][i], point + fit["half"][i]
        n = c["actions"][i]
        out.append(
            {
                "point": float(point),
                "lo": float(lo),
                "hi": float(hi),
                "covers": bool(lo <= n <= hi),
                "bounded": True,
                "error": float(point - n),
            }
        )
    return out, fit["fits"]


def _finite(e: dict) -> bool:
    return e["error"] is not None and e["point"] not in (None, "inf")


def summary(ests: list[dict]) -> dict:
    """Accuracy of the point and coverage of the interval over runs."""
    n = len(ests)
    err = np.array([abs(e["error"]) for e in ests if _finite(e)], dtype=float)
    signed = np.array([e["error"] for e in ests if _finite(e)], dtype=float)
    covered = sum(bool(e["covers"]) for e in ests)
    widths = np.array([float(e["hi"]) - float(e["lo"]) for e in ests if e["bounded"]], dtype=float)
    lo, hi = lib.wilson(covered, n)
    return {
        "runs": n,
        "runs_with_a_finite_point": len(err),
        "median_abs_error": _r(float(np.median(err))) if len(err) else None,
        "mean_abs_error": _r(float(err.mean())) if len(err) else None,
        "rmse": _r(float(np.sqrt((signed**2).mean()))) if len(err) else None,
        "mean_error": _r(float(signed.mean())) if len(err) else None,
        "covered": covered,
        "coverage": _r(covered / n),
        "wilson": [_r(lo), _r(hi)],
        "bounded": len(widths),
        "median_width_bounded": _r(float(np.median(widths))) if len(widths) else None,
        "min_width_bounded": _r(float(widths.min())) if len(widths) else None,
        "max_width_bounded": _r(float(widths.max())) if len(widths) else None,
    }


def binom_cdf(k: int, n: int, p: float = 0.5) -> float:
    return float(sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1)))


def two_sided_half(low: int, n: int) -> float:
    """Exact two-sided p for min(count, n - count) = `low` of n fair coin flips."""
    return 1.0 if n == 0 else min(1.0, 2 * binom_cdf(low, n))


def paired(primary: list[dict], other: list[dict]) -> dict:
    """The primary against one comparator on the same runs: whose point is closer, who covers."""
    both = [(p, o) for p, o in zip(primary, other, strict=True) if _finite(p) and _finite(o)]
    closer = sum(abs(p["error"]) < abs(o["error"]) for p, o in both)
    other_closer = sum(abs(o["error"]) < abs(p["error"]) for p, o in both)
    ties = len(both) - closer - other_closer
    only_p = sum(bool(p["covers"]) and not o["covers"] for p, o in zip(primary, other, strict=True))
    only_o = sum(bool(o["covers"]) and not p["covers"] for p, o in zip(primary, other, strict=True))
    both_c = sum(
        bool(p["covers"]) and bool(o["covers"]) for p, o in zip(primary, other, strict=True)
    )
    diff = np.array([abs(p["error"]) - abs(o["error"]) for p, o in both], dtype=float)
    return {
        "abs_error": {
            "runs_both_have_a_finite_point": len(both),
            "primary_closer": closer,
            "other_closer": other_closer,
            "ties": ties,
            "sign_test_p": _r(two_sided_half(min(closer, other_closer), closer + other_closer), 6),
            "median_difference": _r(float(np.median(diff))) if len(diff) else None,
            "mean_difference": _r(float(diff.mean())) if len(diff) else None,
        },
        "coverage": {
            "both_cover": both_c,
            "only_primary_covers": only_p,
            "only_other_covers": only_o,
            "neither_covers": len(primary) - both_c - only_p - only_o,
            "mcnemar_p": _r(two_sided_half(min(only_p, only_o), only_p + only_o), 6),
        },
    }


def condition_block(runs: list[dict]) -> dict:
    c = columns(runs)
    primary = [r["estimates"][PRIMARY] for r in runs]
    pools = sorted(set(c["pool"].tolist()))
    rho = float(np.corrcoef(c["outage"], c["hidden"])[0, 1])
    block: dict = {
        "runs": len(runs),
        "runs_by_pool": {p: int((c["pool"] == p).sum()) for p in pools},
        "hidden_count": {
            "median": _r(float(np.median(c["hidden"]))),
            "min": _r(float(c["hidden"].min())),
            "max": _r(float(c["hidden"].max())),
        },
        "outage_s": {"min": _r(float(c["outage"].min())), "max": _r(float(c["outage"].max()))},
        "pearson_outage_hidden": _r(rho),
        "methods": {},
        "fits": {},
        "paired_against_primary": {},
        "by_pool": {},
    }
    made = {}
    for name in COMPARATORS:
        made[name], block["fits"][name] = comparator_estimates(c, name)
    table = {PRIMARY: primary} | made | {f: [r["estimates"][f] for r in runs] for f in lib.FLOORS}
    for name, ests in table.items():
        block["methods"][name] = summary(ests)
    for name in (*COMPARATORS, *lib.FLOORS):
        block["paired_against_primary"][name] = paired(primary, table[name])
    for pool in pools:
        keep = [i for i, p in enumerate(c["pool"].tolist()) if p == pool]
        block["by_pool"][pool] = {
            name: {
                k: v
                for k, v in summary([table[name][i] for i in keep]).items()
                if k in ("runs", "median_abs_error", "covered", "median_width_bounded")
            }
            for name in (PRIMARY, *COMPARATORS)
        }
    return block


def summarise(analysis: dict) -> dict:
    return {
        "note": NOTE,
        "status": "post hoc",
        "decision": "D141",
        "reads": "artifacts/study5/confirm.json",
        "primary": PRIMARY,
        "comparators": list(COMPARATORS),
        "floors": list(lib.FLOORS),
        "interval_level": LEVEL,
        "random_draws": 0,
        "what_the_comparators_know": KNOWS,
        "independence": INDEPENDENCE,
        "which_outage": WHICH_OUTAGE,
        "by_condition": {cond: condition_block(rows(analysis, cond)) for cond in STRESSED},
    }


# --- the generated document -----------------------------------------------------------


def _f(x: float | None, nd: int = 2) -> str:
    return "none" if x is None else f"{x:.{nd}f}"


def _p(x: float) -> str:
    return "under 0.0001" if x < 0.0001 else f"{x:.4f}"


LABEL = {
    PRIMARY: f"`{PRIMARY}` (registered)",
    "pool_constant": "`pool_constant` (comparator)",
    "outage_fit": "`outage_fit` (comparator)",
    "union_count": "`union_count` (floor)",
    "union_bound": "`union_bound` (floor)",
    "trust_trace": "`trust_trace` (floor)",
}


def _methods_table(block: dict) -> list[str]:
    out = [
        "| method | median abs. error | RMSE | mean error | covered | Wilson | "
        "median width of bounded intervals |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, m in block["methods"].items():
        out.append(
            f"| {LABEL[name]} | {_f(m['median_abs_error'])} | {_f(m['rmse'])} | "
            f"{_f(m['mean_error'])} | {m['covered']}/{m['runs']} | "
            f"{_f(m['wilson'][0], 3)} to {_f(m['wilson'][1], 3)} | "
            f"{_f(m['median_width_bounded'], 1)} |"
        )
    return out


def _paired_table(block: dict) -> list[str]:
    out = [
        f"| against | `{PRIMARY}` closer | other closer | ties | sign test p | "
        f"only `{PRIMARY}` covers | only other covers | both | neither | McNemar p |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, d in block["paired_against_primary"].items():
        a, cv = d["abs_error"], d["coverage"]
        out.append(
            f"| {LABEL[name]} | {a['primary_closer']} | {a['other_closer']} | {a['ties']} | "
            f"{_p(a['sign_test_p'])} | {cv['only_primary_covers']} | {cv['only_other_covers']} | "
            f"{cv['both_cover']} | {cv['neither_covers']} | {_p(cv['mcnemar_p'])} |"
        )
    return out


def _fits_table(block: dict) -> list[str]:
    out = [
        "| comparator | pool left out | fitted on | slope (actions per s) | intercept | "
        "interval half-width |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, fits in block["fits"].items():
        for pool, f in fits.items():
            out.append(
                f"| `{name}` | `{pool}` | {f['fitted_on_runs']} | "
                f"{_f(f['slope_actions_per_s'], 3)} | {_f(f['intercept_actions'])} | "
                f"{_f(f['interval_half_width'])} |"
            )
    return out


def _pool_table(block: dict) -> list[str]:
    out = [
        "| pool | method | runs | median abs. error | covered | median width |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for pool, methods in block["by_pool"].items():
        for name, m in methods.items():
            out.append(
                f"| `{pool}` | `{name}` | {m['runs']} | {_f(m['median_abs_error'])} | "
                f"{m['covered']}/{m['runs']} | {_f(m['median_width_bounded'], 1)} |"
            )
    return out


def render(out: dict) -> str:
    art = "artifacts/robustness/study5-outage-floor.json"
    lines = [
        "# Study 5: what knowing the rig is worth, beside the registered estimate (post hoc)",
        "",
        "Generated by `scripts/study5_outage_floor.py` from `" + art + "`. Do not edit by hand; "
        "`tests/test_study5_outage_floor.py` fails if this file is not what the script writes.",
        "",
        "**Every table here is post hoc** (`docs/DECISIONS.md` D141). None was registered, none "
        "has a criterion, each was chosen knowing the results, and no verdict of study 5 "
        "depends on any. The registered analysis is `artifacts/study5/confirm.json`; this file "
        "reads it and changes nothing in it.",
        "",
        "## The question",
        "",
        "Study 5's loss is one outage of the telemetry relays. Its length is in every run's "
        "record. Could the count no witness saw have been guessed from that length, or from "
        "nothing at all, as well as the registered estimate guesses it from the overlap of "
        "the witnesses?",
        "",
        "- `pool_constant`: the run's `union_count` plus the median hidden count of the runs "
        "of the other two pools.",
        "- `outage_fit`: the run's `union_count` plus a least-squares line of the hidden count "
        "on the outage length, fitted on the runs of the other two pools.",
        "",
        "Each has an interval: the point plus and minus the "
        f"{out['interval_level']} quantile of the absolute residuals of the runs it was "
        "fitted on. Nothing is drawn at random.",
        "",
        "**What the comparators know.** " + out["what_the_comparators_know"],
        "",
        "**Which outage.** "
        + out["which_outage"].replace("span_relay_outage_s", "`span_relay_outage_s`"),
        "",
        "**Independence.** " + out["independence"],
        "",
    ]
    for cond, block in out["by_condition"].items():
        h = block["hidden_count"]
        lines += [
            f"## `{cond}`: {block['runs']} runs",
            "",
            f"Hidden count: median {_f(h['median'], 1)}, from {_f(h['min'], 0)} to "
            f"{_f(h['max'], 0)}. Outage: {_f(block['outage_s']['min'], 1)} to "
            f"{_f(block['outage_s']['max'], 1)} s. Pearson correlation of the two: "
            f"{_f(block['pearson_outage_hidden'], 3)}.",
            "",
            *_methods_table(block),
            "",
            f"Paired with `{PRIMARY}` on the same runs:",
            "",
            *_paired_table(block),
            "",
            "By pool left out:",
            "",
            *_pool_table(block),
            "",
            "What was fitted:",
            "",
            *_fits_table(block),
            "",
        ]
    lines += [
        "## What this does and does not show",
        "",
        "- The comparators are not rivals an auditor could use. They read true counts of "
        "other runs.",
        "- Where a comparator's point is about as close as the registered one, the accuracy "
        "of the registered point on this rig is not evidence that the overlap of witnesses "
        "carries information a description of the rig lacks. Where the registered interval "
        "covers more often at a similar width, that part is.",
        "- One rig, one task mix, outages of one kind. A rig whose loss is not a function of "
        "one recorded length gives the comparators nothing to read, and this file says "
        "nothing about such a rig.",
        "- No criterion was set for any figure here, and none is a verdict.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--analysis", type=Path, default=CONFIRM)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--doc", type=Path, default=DOC)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if stale")
    a = ap.parse_args(argv)
    out = summarise(json.loads(a.analysis.read_text()))
    text, doc = json.dumps(out, indent=1) + "\n", render(out)
    if a.check:
        stale = [str(p) for p, want in ((a.out, text), (a.doc, doc))
                 if not p.is_file() or p.read_text() != want]  # fmt: skip
        for p in stale:
            print(f"stale: {p}", file=sys.stderr)
        return 1 if stale else 0
    a.out.write_text(text)
    a.doc.write_text(doc)
    b = out["by_condition"][CONDITION]
    m, o = b["methods"][PRIMARY], b["methods"]["outage_fit"]
    print(
        f"{CONDITION}: {PRIMARY} median abs. error {m['median_abs_error']}, covered "
        f"{m['covered']}/{m['runs']}; outage_fit {o['median_abs_error']}, covered "
        f"{o['covered']}/{o['runs']} -> {a.out}, {a.doc}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
