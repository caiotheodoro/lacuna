#!/usr/bin/env python3
"""Re-derive the registered headline from the recorded episodes and diff it.

Runs `thin_episodes.py --run confirm --pool heldout --bootstrap-episodes` and
`test_hypotheses.py` against its output, both into a temporary directory, then
compares the result with the committed `artifacts/thinning/confirm.json` and
`artifacts/hypotheses.json`. It calls no model and writes nothing under artifacts/.

Two tiers, and the second is not a pass on trust:

EXACT. Every hypothesis verdict and detail string, every cell of `fin_mid`, and at
`fin_mid_rho100` every cell of every estimator that fits no W1:W2 interaction must be
identical (numbers to 1e-9). One difference fails.

SOLVER-SENSITIVE. At `fin_mid_rho100` the gateway and the trace drop the same actions,
so four of the seven observed cells are zero by construction. A log-linear fit with the
W1:W2 term then has its optimum at infinity: IRLS moves two main effects down and the
interaction up by about one per step while the deviance converges geometrically, and
the stopping rule (relative 1e-10 on the deviance) is met after some thirty steps, at
which point X'WX has a condition number of 1e14 to 1e16. Whether the rule is met one
step before the matrix is singular in double precision or one step after is decided by
the last bits of the matrix products, which are the BLAS kernel's. A replicate whose
fit fails is refused ([n, inf)) or hands the BIC choice to another model. This was
measured, not inferred (tests/fixtures/repro/kernel_sensitivity.json): with one
interpreter, one numpy and one machine, changing only `OPENBLAS_CORETYPE` changed which
replicates fail (0 to 3 of 100 for `ll_bic`), and no kernel gave the artifact's cells
under both numpy builds tried. The replayed tables themselves are identical everywhere;
only the fits move. So the cells of SENSITIVE below cannot be
required to match to the digit on a machine that is not the one that made the artifact.
They are held to an envelope instead (ENVELOPE below), every one that differs is
printed on every run, and the verdict line says "within the envelope", not "reproduce".

Exit status: 0 when the exact tier matches and the sensitive tier is inside its
envelope; 1 otherwise. `--strict` also exits 1 when any sensitive cell differs at all,
which is the test an exact reproduction has to pass.

Usage: uv run python scripts/repro_headline.py [--keep DIR] [--strict] [--report FILE]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
THIN = ROOT / "artifacts" / "thinning" / "confirm.json"
HYPOTHESES = ROOT / "artifacts" / "hypotheses.json"
# Settings the committed artifact was produced with (it records them itself).
POOL = "heldout"
# The coupled configuration, the only place the envelope applies.
CFG = "fin_mid_rho100"
# The estimators that fit a log-linear model with a W1:W2 interaction to the pooled or
# per-op table: `ll_bic` and `ll_average` directly, `lc_gated` through its support gate
# (`diagnostics.supported_points`), `strat_lc_gated` through `lc_gated` per stratum.
# `ll_independence`, the anchors and the three counting baselines fit no such term and
# stay in the exact tier, here as everywhere. Under both linkages, all fields.
SENSITIVE_ESTIMATORS = frozenset({"ll_bic", "ll_average", "lc_gated", "strat_lc_gated"})
# Fields that are a count of replicates over reps. One replicate whose fit goes the
# other way moves each by at most 1/reps, so the bound is a share of replicates.
RATE_FIELDS = frozenset({"coverage", "unbounded_rate", "detects_gap"})
# The envelope. Every bound is declared, not derived, and each is set above the largest
# move in the eight reruns recorded in tests/fixtures/repro/kernel_sensitivity.json (two
# numpy builds by four OpenBLAS kernels on one machine); tests/test_repro_headline.py
# holds the bounds to that record in both directions. Largest share of replicates moved
# there: 0.03 for `ll_bic`, 0.01 for each gated estimator, 0.14 for `ll_average`, whose
# mixture loses a whole model's weight to the atom at infinity when one grid point fails.
MAX_MOVED_SHARE = {"ll_bic": 0.05, "lc_gated": 0.05, "strat_lc_gated": 0.05, "ll_average": 0.25}
# `mean_width` within this share of the committed mean width (largest recorded: 0.029).
WIDTH_REL = 0.05
# `bias` and `rmse` within this many committed RMSEs of the committed value. Loose on
# purpose and said so: in one recorded rerun a single replicate whose W1:W2 fit failed
# was handed by BIC to a two-interaction model, and `ll_bic`'s RMSE came out 32.26
# against 18.11 (0.78 RMSE). The bound still fails an estimator that has stopped
# working: `ll_independence` sits five of `ll_bic`'s RMSEs away in bias.
ERROR_RMSE = 1.0
_PATH = re.compile(r"^/configs/(.+)/(oracle|signature)/estimators/([^/]+)/([^/]+)$")
REFERENCE_KEYS = (
    "outcome",
    "failures",
    "hypotheses_mismatches",
    "drift_within_envelope",
    "nonconverged_replicates",
)
STACK_KEYS = ("python", "numpy", "blas_kernel")


def against_reference(report: dict, ref: dict) -> list[str]:
    """Every difference from the container reference; empty only on the same stack."""
    out = [
        f"{key}: differs from the container reference"
        for key in REFERENCE_KEYS
        if report.get(key) != ref.get(key)
    ]
    numerics = report.get("numerics", {})
    ref_numerics = ref.get("numerics", {})
    out += [
        f"numerics/{key}: {numerics.get(key)!r} != {ref_numerics.get(key)!r}"
        for key in STACK_KEYS
        if numerics.get(key) != ref_numerics.get(key)
    ]
    return out


def diff_numbers(new, old, path: str = "") -> list[str]:
    """Mismatches between two JSON values, recursing through what `old` contains.

    Keys only `new` has are ignored: the estimator set may grow after a freeze.
    Keys `old` has and `new` lacks are mismatches.
    """
    if isinstance(old, dict):
        if not isinstance(new, dict):
            return [f"{path}: expected an object"]
        out = []
        for k, v in old.items():
            if k not in new:
                out.append(f"{path}/{k}: missing from the rerun")
            else:
                out += diff_numbers(new[k], v, f"{path}/{k}")
        return out
    if isinstance(old, list):
        if not isinstance(new, list) or len(new) != len(old):
            return [f"{path}: list differs"]
        return [
            m
            for i, (a, b) in enumerate(zip(new, old, strict=True))
            for m in diff_numbers(a, b, f"{path}[{i}]")
        ]
    if isinstance(old, bool) or old is None or isinstance(old, str):
        return [] if new == old else [f"{path}: {new!r} != {old!r}"]
    if isinstance(new, bool) or not isinstance(new, (int, float)):
        return [f"{path}: {new!r} != {old!r}"]
    return [] if math.isclose(new, old, rel_tol=0, abs_tol=1e-9) else [f"{path}: {new} != {old}"]


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT)


def estimator_of(mismatch: str) -> str:
    return mismatch.split("/estimators/")[-1].split("/")[0] if "/estimators/" in mismatch else ""


def cell_of(mismatch: str) -> tuple[str, str, str, str] | None:
    """(config, linkage, estimator, field) of a thinning mismatch; None for anything else."""
    m = _PATH.match(mismatch.split(":")[0])
    return m.groups() if m else None  # type: ignore[return-value]


def is_sensitive(cell: tuple[str, str, str, str] | None) -> bool:
    return cell is not None and cell[0] == CFG and cell[2] in SENSITIVE_ESTIMATORS


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def allowed_drift(cell: tuple[str, str, str, str], old_est: dict) -> float | None:
    """Largest |rerun - committed| the envelope allows at `cell`; None when it allows none.

    `old_est` is the committed block of the cell's estimator: the width and error bounds
    are in units of its own committed mean width and RMSE. `coverage_mcse` has no bound
    of its own; `classify` holds it to the rerun's coverage.
    """
    _, _, est, field = cell
    if field in RATE_FIELDS:
        return MAX_MOVED_SHARE[est]
    if field == "mean_width" and _number(old_est.get("mean_width")):
        return WIDTH_REL * abs(old_est["mean_width"])
    if field in ("bias", "rmse") and _number(old_est.get("rmse")):
        return ERROR_RMSE * abs(old_est["rmse"])
    return None


def mcse_of(coverage: float, reps: int) -> float:
    """`coverage_mcse` as `thin_episodes.summarise` writes it."""
    return round(math.sqrt(max(coverage * (1 - coverage), 1e-12) / reps), 4)


def classify(new: dict, old: dict) -> tuple[list[str], list[str]]:
    """(failures, drift) between a rerun and the committed thinning artifact.

    `drift` holds the mismatches at solver-sensitive cells that are inside the envelope.
    Everything else is a failure: any other cell, a sensitive cell outside its bound, and
    a sensitive cell whose value is missing or changed kind (a number where the artifact
    has null), for which no bound is defined.
    """
    failures, drift = [], []
    for m in diff_numbers(new, old):
        cell = cell_of(m)
        if not is_sensitive(cell):
            failures.append(m)
            continue
        cfg, linkage, est, field = cell
        old_est = old["configs"][f"{cfg}/{linkage}"]["estimators"][est]
        new_est = new["configs"][f"{cfg}/{linkage}"]["estimators"].get(est, {})
        a, b, tol = new_est.get(field), old_est.get(field), allowed_drift(cell, old_est)
        if field == "coverage_mcse":
            # Derived from the coverage, so it is not bounded twice: it must be the
            # rerun's own coverage's error, and the coverage cell carries the bound.
            cov = new_est.get("coverage")
            if _number(a) and _number(cov) and abs(a - mcse_of(cov, old["reps"])) <= 1e-9:
                drift.append(f"{m}  (follows the rerun's coverage {cov})")
            else:
                failures.append(f"{m}  (not the error of the rerun's coverage {cov!r})")
            continue
        # The reported values are rounded to 4 (rates) or 2 places; 1e-9 is slack for the
        # float subtraction only.
        if tol is not None and _number(a) and _number(b) and abs(a - b) <= tol + 1e-9:
            drift.append(f"{m}  (|diff| {abs(a - b):.4g} <= {tol:.4g})")
        else:
            bound = "no bound defined" if tol is None else f"bound {tol:.4g}"
            failures.append(f"{m}  (solver-sensitive cell outside its envelope: {bound})")
    return failures, drift


def verdict(
    failures: list[str], drift: list[str], hyp_bad: list[str], strict: bool
) -> tuple[int, str]:
    """(exit status, one-word outcome): exact, envelope, or failed."""
    if failures or hyp_bad:
        return 1, "failed"
    if drift:
        return (1, "failed") if strict else (0, "envelope")
    return 0, "exact"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--keep", type=Path, help="write the rerun here instead of a temp dir")
    ap.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 on any difference at all, the solver-sensitive cells included",
    )
    ap.add_argument(
        "--report",
        type=Path,
        help="also write the comparison as JSON here (outcome, numerics, every differing cell)",
    )
    ap.add_argument(
        "--reference",
        type=Path,
        help="a container reference report; equality is stricter than the envelope",
    )
    args = ap.parse_args(argv)

    old = json.loads(THIN.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        work = args.keep or Path(tmp)
        work.mkdir(parents=True, exist_ok=True)
        thin = work / "confirm.json"
        run(
            [
                sys.executable,
                str(SCRIPTS / "thin_episodes.py"),
                "--run",
                "confirm",
                "--pool",
                POOL,
                "--bootstrap-episodes",
                "--reps",
                str(old["reps"]),
                "--seed",
                str(old["seed"]),
                "--out",
                str(thin),
            ]
        )
        # test_hypotheses reads artifacts/thinning/<run>.json; an absolute <run>
        # (without the suffix) points it at the rerun instead.
        hyp = work / "hypotheses.json"
        run(
            [
                sys.executable,
                str(SCRIPTS / "test_hypotheses.py"),
                "--run",
                str(thin.with_suffix("")),
                "--out",
                str(hyp),
            ]
        )
        new = json.loads(thin.read_text())
        new_h = json.loads(hyp.read_text())
    old_h = json.loads(HYPOTHESES.read_text())
    # `run` names a path here and a run name there; the rest must be identical.
    old_h.pop("run")
    failures, drift = classify(new, old)
    hyp_bad = [f"hypotheses{m}" for m in diff_numbers(new_h, old_h)]
    status, outcome = verdict(failures, drift, hyp_bad, args.strict)

    numerics = new.get("numerics", {})
    refused = {
        key: cfg.get("nonconverged_replicates", {})
        for key, cfg in new["configs"].items()
        if cfg.get("nonconverged_replicates")
    }
    print(f"repro-headline: numerics of this rerun: {json.dumps(numerics, sort_keys=True)}")
    for key, counts in refused.items():
        print(f"repro-headline: {key}: replicates refused on a fit that did not converge: {counts}")
    if drift:
        print(
            f"repro-headline: {len(drift)} solver-sensitive cells at {CFG} differ from the "
            "artifact, each inside its envelope (rerun != committed):"
        )
        for m in sorted(drift):
            print("  ", m)
    if failures or hyp_bad:
        bad = hyp_bad + failures
        print(f"repro-headline: {len(bad)} mismatches", file=sys.stderr)
        for m in bad[:60]:
            print("  ", m, file=sys.stderr)
    report = {
        "outcome": outcome,
        "exit_status": status,
        "strict": args.strict,
        "numerics": numerics,
        "nonconverged_replicates": refused,
        "hypotheses_mismatches": hyp_bad,
        "failures": failures,
        "drift_within_envelope": sorted(drift),
        "envelope": {
            "config": CFG,
            "estimators": sorted(SENSITIVE_ESTIMATORS),
            "max_moved_share": MAX_MOVED_SHARE,
            "width_rel": WIDTH_REL,
            "error_rmse": ERROR_RMSE,
        },
    }
    if args.reference:
        problems = against_reference(report, json.loads(args.reference.read_text()))
        report["reference_problems"] = problems
        if problems:
            print("repro-headline: differences from the container reference:", file=sys.stderr)
            for problem in problems:
                print("  " + problem, file=sys.stderr)
            status = 1
            outcome = "failed"
            report["outcome"] = outcome
            report["exit_status"] = status
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n")

    rel = f"{THIN.relative_to(ROOT)} and {HYPOTHESES.relative_to(ROOT)}"
    if outcome == "exact":
        print(
            f"repro-headline: {rel} reproduce exactly "
            f"({len(old['configs'])} configs, all_passed={old_h['all_passed']})"
        )
    elif outcome == "envelope":
        print(
            f"repro-headline: NOT AN EXACT REPRODUCTION. H1-H4 (all_passed="
            f"{old_h['all_passed']}), fin_mid and the estimators without a W1:W2 term at "
            f"{CFG} match {rel} exactly; the {len(drift)} cells listed above differ and are "
            "within the declared envelope. --strict fails on them."
        )
    elif not (failures or hyp_bad):
        print(
            f"repro-headline: --strict: {len(drift)} solver-sensitive cells differ from the "
            "artifact; not an exact reproduction on this machine.",
            file=sys.stderr,
        )
    return status


if __name__ == "__main__":
    raise SystemExit(main())
