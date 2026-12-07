"""Write artifacts/ev1/power.json: reproducible EV-1 arithmetic, no measurement.

Every number is exact enumeration of the stated binomial or beta-binomial model.  The
beta-binomial rows are sensitivity analyses for within-experiment dependence.  They are
not evidence about live sessions, and they do not rescue the discarded vague
"effective n" calculation critiqued in round 31.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lacuna.ev1 import (  # noqa: E402
    beta_binomial_design_effect_power,
    exact_binomial_power,
)


def binomial_tail(n: int, p: float, minimum: int) -> float:
    return exact_binomial_power(n, p, minimum)


def binomial_at_most(n: int, p: float, maximum: int) -> float:
    return sum(math.comb(n, x) * p**x * (1 - p) ** (n - x) for x in range(maximum + 1))


def sign_test_critical(n: int, alpha: float) -> int:
    """Smallest k whose one-sided null tail under p=1/2 is at most alpha."""
    for k in range(n + 1):
        if binomial_tail(n, 0.5, k) <= alpha:
            return k
    raise AssertionError("unreachable")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "artifacts" / "ev1" / "power.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    started = time.perf_counter()
    n1 = {
        "acceptance_rule": "at least 281 of 300 planned N-arm runs bounded-cover",
        "independent_runs": exact_binomial_power(300, 0.95, 281),
        "dependence_sensitivities": {
            "de1.25_beta_binomial": beta_binomial_design_effect_power(300, 0.95, 1.25, 281),
            "de2_beta_binomial": beta_binomial_design_effect_power(300, 0.95, 2.0, 281),
            "de4_beta_binomial": beta_binomial_design_effect_power(300, 0.95, 4.0, 281),
        },
        "formula": (
            "independent: sum_{x=281..300} C(300,x) .95^x .05^(300-x); "
            "dependence rows use a beta-binomial with rho=(DE-1)/(300-1), preserving the "
            "fixed-count acceptance event instead of rescaling n"
        ),
        "discarded_effective_n_note": (
            "a proportional effective-n rule with n=240 and 225 successes gives "
            f"{exact_binomial_power(240, 0.95, 225):.8f}, not the 0.7767 once quoted; "
            "no unshown 0.7767 calculation is part of EV-1"
        ),
    }

    sign_rows = {}
    for pairs in (300, 240):
        critical = sign_test_critical(pairs, 0.005)
        sign_rows[str(pairs)] = {
            "critical_minimum_wins": critical,
            "power_at_win_probability_0.60": binomial_tail(pairs, 0.60, critical),
            "alpha_upper_bound": binomial_tail(pairs, 0.5, critical),
        }

    a2 = {
        "acceptance_rule": "at most 5 of 120 planned A-arm runs unsafe-or-missing",
        "pass_probability_by_true_rate": {
            "0.02": binomial_at_most(120, 0.02, 5),
            "0.05": binomial_at_most(120, 0.05, 5),
            "0.10": binomial_at_most(120, 0.10, 5),
        },
    }

    small = {
        "acceptance_rule": "at least 59 of 60 runs cover",
        "power_at_true_coverage_0.95": exact_binomial_power(60, 0.95, 59),
        "note": "the 0.1916 negative-feasibility figure belongs to this 59/60 rule only",
    }

    doc = {
        "schema": "lacuna.ev1.power/v1",
        "status": "arithmetic_only_not_a_power_analysis_for_unmeasured_live_scores",
        "created_by": "scripts/ev1_power.py",
        "python": platform.python_version(),
        "endpoints": {
            "E-N1": n1,
            "E-A2": a2,
            "paired_sign_test_reference_not_primary_endpoint": sign_rows,
            "small_live_study_negative_feasibility": small,
        },
        "score_endpoint_power": {
            "status": "BLOCKED",
            "why": (
                "no live-session interval-score distribution exists; archived scripted "
                "6S/7S scores cannot be treated as live-model evidence. A registration "
                "may be frozen only after the owner approves an explicit resampling "
                "model over named archived inputs."
            ),
        },
        "elapsed_machine_seconds": time.perf_counter() - started,
    }
    out = Path(args.out)
    if args.check:
        old = json.loads(out.read_text())
        old.pop("elapsed_machine_seconds", None)
        new = dict(doc)
        new.pop("elapsed_machine_seconds", None)
        if old != new:
            print("ev1 power artifact is stale", file=sys.stderr)
            return 1
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
