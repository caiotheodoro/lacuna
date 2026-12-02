"""`ll_bic` on one boundary table, under each OpenBLAS kernel this machine can run.

    uv run python scripts/boundary_kernel_probe.py            # print
    uv run python scripts/boundary_kernel_probe.py --write    # and write the fixture,
                                                 # tests/fixtures/repro/boundary_kernels.json

The table `[0, 0, 0, 130, 279, 0, 0, 289]` has empty cells, so some log-linear fits have
their maximum at infinity and `_irls` stops near its step cap or not at all. Which fits
converge, and so which model `best_bic` chooses and whether there is an estimate, depends
on the last bits of the linear solves, which are the BLAS kernel's (docs/DECISIONS.md
D121, D142, D143). This script measures that: one fresh interpreter per kernel
(`OPENBLAS_CORETYPE`), the IRLS step cap varied, nothing else. It changes no estimator
and writes no artifact; the fixture is a record of one machine, and
tests/test_loglinear.py checks the invariants on it, not its numbers on the machine the
test runs on.

A kernel the CPU cannot run is skipped (the child dies on an illegal instruction) and is
listed under `not_run`. The kernel recorded is the one OpenBLAS reports, which for a
baseline request such as `Prescott` is an alias (`Katmai`).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "repro" / "boundary_kernels.json"
TABLE = [0, 0, 0, 130, 279, 0, 0, 289]
# None is the estimator as shipped (its own cap); the others replace the cap only.
CAPS = (None, 20, 60, 85, 100, 400, 2000)
# None is the kernel OpenBLAS picks for this CPU.
KERNELS = (None, "Haswell", "Zen", "SkylakeX", "Sandybridge", "Nehalem", "Core2", "Prescott")

CHILD = r"""
import json, math, platform, sys
sys.path.insert(0, sys.argv[1])
import numpy as np
from thin_episodes import blas_kernel
from lacuna.estimators import loglinear as ll

table = np.array(json.loads(sys.argv[2]))
irls = ll._irls
rows = []
for cap in json.loads(sys.argv[3]):
    if cap is None:
        ll._irls = irls
    else:
        ll._irls = lambda x, y, off, beta, max_iter, cap=cap: irls(x, y, off, beta, cap)
    est = ll.best_bic(table)
    fin = lambda v: round(float(v), 2) if math.isfinite(v) else None
    rows.append({
        "irls_step_cap": cap,
        "nonconverged_models": est.detail["nonconverged_models"],
        "selected": [list(p) for p in est.detail["pairs"]],
        "point": fin(est.point), "lo": fin(est.lo), "hi": fin(est.hi),
    })
print(json.dumps({
    "python": platform.python_version(), "numpy": np.__version__,
    "machine": platform.machine(), "system": platform.system(),
    "blas_kernel": blas_kernel(), "caps": rows,
}))
"""


def probe(kernel: str | None) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_CORETYPE"}
    if kernel is not None:
        env["OPENBLAS_CORETYPE"] = kernel
    r = subprocess.run(
        [sys.executable, "-c", CHILD, str(ROOT / "scripts"), json.dumps(TABLE), json.dumps(CAPS)],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    if r.returncode != 0:
        return {"openblas_coretype_requested": kernel, "returncode": r.returncode}
    return {"openblas_coretype_requested": kernel, **json.loads(r.stdout.splitlines()[-1])}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--write", action="store_true", help=f"write {FIXTURE.relative_to(ROOT)}")
    args = ap.parse_args(argv)
    runs = [probe(k) for k in KERNELS]
    out = {
        "what": (
            "best_bic on one boundary table under each OpenBLAS kernel one x86-64 Linux "
            "machine could run, one fresh interpreter per kernel, the IRLS step cap varied "
            "(null is the estimator's own cap). Written by scripts/boundary_kernel_probe.py. "
            "A record of that machine, not a prediction for another: a hosted SkylakeX "
            "runner gave a pattern that is none of these (docs/DECISIONS.md D143)."
        ),
        "table": TABLE,
        "runs": [r for r in runs if "caps" in r],
        "not_run": [r for r in runs if "caps" not in r],
    }
    text = json.dumps(out, indent=1) + "\n"
    if args.write:
        FIXTURE.write_text(text)
    for r in out["runs"]:
        print(r["openblas_coretype_requested"], "->", r["blas_kernel"])
        for c in r["caps"]:
            print(
                f"   cap {c['irls_step_cap']!s:>5}: {len(c['nonconverged_models'])} not converged,"
                f" selected {c['selected']}, point {c['point']}"
            )
    for r in out["not_run"]:
        print(r["openblas_coretype_requested"], "-> not run, exit", r["returncode"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
