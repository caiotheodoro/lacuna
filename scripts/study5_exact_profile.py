#!/usr/bin/env python3
"""Study 5's registered intervals against the model's exact profile. Post hoc; D153.

Not registered, no criterion, and no verdict depends on it. Nothing registered, sealed or
frozen is edited: `artifacts/study5/confirm.json` is read, `scripts/study5_lib.py` is
imported for its Wilson bound, and the output is
`artifacts/robustness/study5-exact-profile.json`, outside `artifacts/study5/` (D131).

The objection it answers. The registered estimator `ll_sa_hom` fits its model by
iteration at every count its search visits. D94 says of the one run where that fit gave
no answer that "rounding decides", D121 found fits of the earlier studies that depend on
the linear-algebra kernel numpy loads, and D140 ran the registered code on one other
machine and got another answer on that run. So a reader can ask of every other interval
of study 5 whether it is the model's interval or what one machine's iteration happened
to return, and two machines do not answer that for a third. The paper states the one
run's failure as the estimator's defect and does not say it followed the machine.

The model does not need the iteration. It has one interaction, between the two telemetry
logs, so the two logs together and the end state are independent factors and the fitted
table at a count N is the product of their margins over N. With y the eight cells (bit 0
spans, bit 1 access, bit 2 end state), n the actions seen and y_0 = N - n:

    L_j = y_j + y_{j+4}  (j = 0..3: what the two logs hold)
    E_0 = y_0 + y_1 + y_2 + y_3,  E_1 = y_4 + ... + y_7
    l(N) = log N! - log (N-n)! + sum_j L_j log L_j + sum_k E_k log E_k - 2 N log N

which is `loglinear.Profile`'s log-likelihood with the fit written out (terms that do not
move with N dropped). Nothing in it is solved: no matrix, no stopping rule, no start.

What this does. For each scored run it takes the run's tables from the sealed record,
sums them over planes as the registered code does, takes the dispersion `phi` from the
sealed record (a Pearson statistic over sessions; no model is fitted for it, and the
per-session tables are not in the record), and evaluates l at every whole N from n to the
registered cap of 20n and one past it. The point is the registered closed form. The
interval is every N whose l is within `phi` x 3.84 / 2 of the largest, with no search:
the lowest and the highest such N around the maximum, and no upper end if the highest is
past the cap. It is then set beside the sealed interval of that run, end for end, and
beside the interval the library's `ClosedFormProfile` gives through the registered
search. It also records how far each end is from moving: the least distance, in
log-likelihood, between the cutoff and l at the end and at the whole count next outside
it. An end can only differ on another machine if rounding in `lgamma` and `log` is of
that size.

What it does not do. It does not check `phi`, the tables or the truth: those are the
sealed record's. It does not check `ll_sa_hom_sig`, whose tables the record does not
hold, or any other estimator: the ones that choose a model (`ll_bic`, `ll_bic_hom`,
`ll_bic_boot`, `ll_average`) have no closed form here, and D140 found that they move.
It makes no run again.

    PYTHONPATH=src uv run python scripts/study5_exact_profile.py [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402

from lacuna.estimators import loglinear  # noqa: E402
from lacuna.estimators import sa_hom as library  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
RECOMPUTE = ROOT / "artifacts" / "robustness" / "study5-recompute.json"
OUT = ROOT / "artifacts" / "robustness" / "study5-exact-profile.json"
PRIMARY = "ll_sa_hom"
CONDITIONS = ("s0", "s1", "s2")
ENDS = ("point", "lo", "hi")
# Not results: where and when the file was made.
NOT_A_RESULT = ("made_at", "machine")
# What the comparison beside the search is computed by; the artifact is stale when one changes.
LIBRARY_SOURCES = (
    "src/lacuna/estimators/sa_hom.py",
    "src/lacuna/estimators/loglinear.py",
)
NOTE = (
    "Post hoc (docs/DECISIONS.md D153): made after the verdicts of study 5 were read, with "
    "no registered criterion. No verdict depends on it and no sealed file was written. The "
    "tables, the dispersion and the true counts are the sealed record's and are not "
    "checked here; what is checked is that the sealed interval of the registered "
    "estimator is the interval its model has on that table, computed with no iteration. "
    "It says nothing of the estimators that choose a model, of ll_sa_hom_sig, or of "
    "another rig."
)


def _xlogx(v: np.ndarray) -> np.ndarray:
    out = np.zeros_like(v, dtype=float)
    pos = v > 0
    out[pos] = v[pos] * np.log(v[pos])
    return out


def loglik(pooled: np.ndarray, big_n: np.ndarray) -> np.ndarray:
    """l(N) of the registered model on one table, for each N given; see the module's text."""
    y = np.asarray(pooled, dtype=float)
    n = y[1:].sum()
    big_n = np.asarray(big_n, dtype=float)
    y0 = big_n - n
    ll = np.array([math.lgamma(v + 1) - math.lgamma(v - n + 1) for v in big_n])
    # The two logs' margin: only "in neither log" (j = 0) holds the unseen cell.
    ll = (
        ll
        + _xlogx(y0 + y[4])
        + sum(float(_xlogx(np.array([y[j] + y[j + 4]]))[0]) for j in (1, 2, 3))
    )
    # The end state's margin: "not in the end state" holds the unseen cell.
    ll = ll + _xlogx(y0 + y[1] + y[2] + y[3]) + float(_xlogx(np.array([y[4:].sum()]))[0])
    return ll - 2.0 * big_n * np.log(big_n)


def pooled_table(run: dict) -> np.ndarray:
    """The run's table over planes, as `study5_lib.estimates` pools it."""
    pooled = np.sum([np.asarray(t) for t in run["tables"].values()], axis=0).astype(np.int64)
    pooled[0] = 0
    return pooled


def exact(pooled: np.ndarray, phi: float) -> dict:
    """The registered estimate with its interval read off l at every whole N."""
    n = int(pooled[1:].sum())
    env_only = int(pooled[4])
    tele_only = int(pooled[1] + pooled[2] + pooled[3])
    both = int(pooled[5] + pooled[6] + pooled[7])
    no_idea = {"point": math.inf, "lo": float(n), "hi": math.inf, "margin": None}
    if both == 0:
        return no_idea | {"why": "no action in both lists"}
    z0 = env_only * tele_only / both
    if n + z0 > loglinear.CAP_RATIO * n:
        return no_idea | {"why": "point past the cap"}
    cap = loglinear.CAP_RATIO * max(n, 1)
    grid = np.arange(n, cap + 3)
    ll = loglik(pooled, grid)
    top = int(np.argmax(ll))
    cut = float(ll[top]) - loglinear.CHI2_1_95 * phi / 2
    inside = ll >= cut
    a = top
    while a > 0 and inside[a - 1]:
        a -= 1
    b = top
    while b + 1 < len(grid) and inside[b + 1]:
        b += 1
    margins = [float(ll[a] - cut), float(ll[b] - cut)]
    if a > 0:
        margins.append(float(cut - ll[a - 1]))
    unbounded = int(grid[b]) > cap
    if not unbounded:
        margins.append(float(cut - ll[b + 1]))
    return {
        "point": n + z0,
        "lo": float(grid[a]),
        "hi": math.inf if unbounded else float(grid[b]),
        "mle": int(grid[top]),
        "margin": min(margins),
        "spacing": float(np.spacing(abs(float(ll[top])))),
    }


def by_search(pooled: np.ndarray, phi: float) -> dict:
    """The same likelihood through the registered search (`lacuna.estimators.sa_hom`'s
    closed form), to hold the scan above to a second implementation."""
    n = int(pooled[1:].sum())
    both = int(pooled[5] + pooled[6] + pooled[7])
    if both == 0:
        return {"lo": float(n), "hi": math.inf}
    z0 = int(pooled[4]) * int(pooled[1] + pooled[2] + pooled[3]) / both
    if n + z0 > loglinear.CAP_RATIO * n:
        return {"lo": float(n), "hi": math.inf}
    lo, hi = library._interval(
        library.ClosedFormProfile(pooled, library.TELEMETRY_PAIR), n + z0, phi
    )
    return {"lo": lo, "hi": hi}


def _num(v: float):
    if v is None:
        return None
    return round(v, 3) if math.isfinite(v) else "inf"


def _same(a, b) -> bool:
    return a == b or (a != "inf" and b != "inf" and abs(float(a) - float(b)) < 5e-4)


def run_row(run: dict) -> dict:
    sealed = run["estimates"][PRIMARY]
    phi = sealed["detail"]["phi"]
    pooled = pooled_table(run)
    ex = exact(pooled, phi)
    truth = run["actions"]
    covers = ex["lo"] <= truth <= ex["hi"]
    bounded = math.isfinite(ex["hi"]) and math.isfinite(ex["point"])
    srch = by_search(pooled, phi)
    return {
        "run": run["run"],
        "condition": run["condition"],
        "actions": truth,
        "seen": int(pooled[1:].sum()),
        "empty_cells": int((pooled[1:] == 0).sum()),
        "phi": phi,
        "sealed": {k: sealed[k] for k in (*ENDS, "covers", "bounded")}
        | {"nonconverged": bool(sealed["detail"].get("nonconverged"))},
        "exact": {k: _num(ex[k]) for k in ENDS} | {"covers": covers, "bounded": bounded},
        "same": all(_same(sealed[k], _num(ex[k])) for k in ENDS)
        and sealed["covers"] == covers
        and sealed["bounded"] == bounded,
        "search_same_as_scan": _same(_num(srch["lo"]), _num(ex["lo"]))
        and _same(_num(srch["hi"]), _num(ex["hi"])),
        "margin": ex["margin"],
        "spacing": ex.get("spacing"),
    }


def _coverage(rows: list[dict], which: str) -> dict:
    k = sum(r[which]["covers"] for r in rows)
    lo, hi = lib.wilson(k, len(rows))
    return {
        "runs": len(rows),
        "covered": k,
        "wilson_lo": round(lo, 4),
        "wilson_hi": round(hi, 4),
        "unbounded": sum(not r[which]["bounded"] for r in rows),
        "runs_with_a_point": sum(r[which]["point"] != "inf" for r in rows),
    }


def _git(*args: str) -> str:
    out = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    return out.stdout.strip()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _second_machine(differing: list[dict]) -> dict | None:
    """What D140's rerun of the registered code on another machine gave on the runs whose
    sealed interval is not the exact one. None if that artifact is not in the tree."""
    if not RECOMPUTE.exists():
        return None
    rec = json.loads(RECOMPUTE.read_text())
    again = {
        d["run"]: d["again"] for d in rec["analysis_again"]["estimates"][PRIMARY]["differing_runs"]
    }
    rows = []
    for d in differing:
        got = again.get(d["run"])
        rows.append(
            {
                "run": d["run"],
                "registered_code_on_the_second_machine": got,
                "same_as_exact": got is not None
                and all(_same(got[k], d["exact"][k]) for k in ENDS)
                and got["covers"] == d["exact"]["covers"]
                and got["bounded"] == d["exact"]["bounded"],
            }
        )
    return {
        "path": str(RECOMPUTE.relative_to(ROOT)),
        "sha256": _sha(RECOMPUTE),
        "runs_it_found_differing": sorted(again),
        "runs": rows,
    }


def build() -> dict:
    confirm = json.loads(CONFIRM.read_text())
    rows = [run_row(r) for r in confirm["runs"]]
    differing = [r for r in rows if not r["same"]]
    with_margin = [r for r in rows if r["margin"] is not None]
    nearest = min(with_margin, key=lambda r: r["margin"])
    by_condition = {}
    for c in CONDITIONS:
        rs = [r for r in rows if r["condition"] == c]
        by_condition[c] = {
            "runs": len(rs),
            "sealed_interval_is_the_exact_one": sum(r["same"] for r in rs),
            "differing": [r["run"] for r in rs if not r["same"]],
            "runs_with_an_empty_cell": sum(r["empty_cells"] > 0 for r in rs),
            "sealed": _coverage(rs, "sealed"),
            "exact": _coverage(rs, "exact"),
            "smallest_margin": round(min(r["margin"] for r in rs if r["margin"] is not None), 6),
        }
    return {
        "note": NOTE,
        "made_at": {
            "commit": _git("rev-parse", "HEAD"),
            "dirty": bool(_git("status", "--porcelain")),
        },
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "sealed": {
            "analysis": {"path": str(CONFIRM.relative_to(ROOT)), "sha256": _sha(CONFIRM)},
            "estimator": PRIMARY,
        },
        "library_sources": {p: _sha(ROOT / p) for p in LIBRARY_SOURCES},
        "method": {
            "likelihood": "l(N) = log N! - log (N-n)! + sum_j L_j log L_j + sum_k E_k log E_k "
            "- 2 N log N, the registered model's profile with the fit in closed form",
            "interval": "every whole N from n to the cap and one past it whose l is within "
            "phi * chi2 / 2 of the largest; no search, no iteration, no matrix",
            "chi2": loglinear.CHI2_1_95,
            "cap_ratio": loglinear.CAP_RATIO,
            "phi": "the sealed record's, per run",
            "margin": "least distance in log-likelihood between the cutoff and l at an end "
            "or at the whole count next outside it; an end moves only if rounding is that large",
        },
        "runs": len(rows),
        "sealed_interval_is_the_exact_one": sum(r["same"] for r in rows),
        "search_same_as_scan": sum(r["search_same_as_scan"] for r in rows),
        "by_condition": by_condition,
        "smallest_margin": {
            "run": nearest["run"],
            "condition": nearest["condition"],
            "log_likelihood": round(nearest["margin"], 6),
            # The margin over the spacing of floating-point numbers at the size of l there.
            "over_float_spacing_at_l": float(f"{nearest['margin'] / nearest['spacing']:.3g}"),
        },
        "s0_runs_by_empty_cells": {
            str(k): {
                "runs": sum(r["empty_cells"] == k for r in rows if r["condition"] == "s0"),
                "sealed_with_a_point": sum(
                    r["empty_cells"] == k and r["sealed"]["point"] != "inf"
                    for r in rows
                    if r["condition"] == "s0"
                ),
            }
            for k in sorted({r["empty_cells"] for r in rows if r["condition"] == "s0"})
        },
        "differing_runs": [
            {
                k: r[k]
                for k in (
                    "run",
                    "condition",
                    "actions",
                    "seen",
                    "empty_cells",
                    "phi",
                    "sealed",
                    "exact",
                )
            }
            | {"margin": round(r["margin"], 6)}
            for r in differing
        ],
        "against_the_second_machine": _second_machine(differing),
    }


def results(artifact: dict) -> dict:
    return {k: v for k, v in artifact.items() if k not in NOT_A_RESULT}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument(
        "--check", action="store_true", help="write nothing; fail if the stored file is stale"
    )
    a = p.parse_args(argv)
    out = build()
    if a.check:
        stored = json.loads(a.out.read_text())
        if results(stored) != results(json.loads(json.dumps(out))):
            raise SystemExit(f"{a.out} is stale: run scripts/study5_exact_profile.py")
        print(f"{a.out.name}: agrees with the sealed record")
        return
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    print(
        f"{out['sealed_interval_is_the_exact_one']} of {out['runs']} sealed {PRIMARY} "
        f"intervals are the exact one; differing: "
        f"{[d['run'] for d in out['differing_runs']]}; smallest margin "
        f"{out['smallest_margin']['log_likelihood']} ({out['smallest_margin']['run']}) -> {a.out}"
    )


if __name__ == "__main__":
    main()
