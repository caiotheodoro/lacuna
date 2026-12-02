"""Where `ll_bic` differs between BLAS kernels, and whether an exact rule removes it (D145).

    uv run python scripts/boundary_existence_probe.py            # print
    uv run python scripts/boundary_existence_probe.py --write    # and write the fixture,
                                              # tests/fixtures/repro/boundary_existence.json

Post hoc; no registration names it and no verdict depends on it. It changes no estimator
and writes no artifact. It measures two things on the machine it runs on, one fresh
interpreter per OpenBLAS kernel (`OPENBLAS_CORETYPE`) and the IRLS step cap varied:

1. On the boundary table of D121 and on seeded sparse three-witness tables: for every
   model `ll_bic` reports as not converged, whether `lacuna.estimators.existence` says
   its MLE does not exist. That module uses rational arithmetic and no BLAS.
2. For `ll_bic` and for the opt-in `ll_bic_interior` and `ll_bic_extended`: on how many
   tables the estimate (model, point, both ends, to 1e-4) is not the same under every
   kernel and cap.
3. On the 772 per-plane tables of the 386 analysed runs of study 5, read from the
   committed `artifacts/study5/confirm.json` (not regenerated), at the shipped cap only:
   the same count across kernels, how often `ll_bic_extended` is `ll_bic`, and how often
   each interval holds the plane's true count. `ll_bic` was not study 5's registered
   estimator and neither number is a registered result.

The sparse tables are synthetic: each of the seven observed cells is empty with
probability 0.45 and otherwise Poisson(60) + 1, seed 20261202, tables with fewer than two
non-empty cells redrawn. They are chosen to be hard; they are not the cells of any study.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "repro" / "boundary_existence.json"
BOUNDARY_TABLE = [0, 0, 0, 130, 279, 0, 0, 289]
SEED = 20261202
N_SPARSE = 200
CAPS = (None, 20, 60, 100, 400)
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
NAMES = ("ll_bic", "ll_bic_interior", "ll_bic_extended")
KERNELS = (None, "Haswell", "Zen", "SkylakeX", "Sandybridge", "Nehalem", "Core2", "Prescott")

CHILD = r"""
import json, math, platform, sys, warnings
sys.path.insert(0, sys.argv[1])
import numpy as np
from thin_episodes import blas_kernel
from lacuna.estimators import loglinear as ll
from lacuna.estimators import existence as ex

warnings.simplefilter("ignore")
tables = json.loads(sys.argv[2])
irls = ll._irls
fin = lambda v: round(float(v), 6) if math.isfinite(v) else None
def row(est):
    return [[list(p) for p in est.detail["pairs"]], fin(est.point), fin(est.lo), fin(est.hi)]
out = []
n_all_caps = int(sys.argv[4])
for j, cap in enumerate(json.loads(sys.argv[3])):
    if cap is None:
        ll._irls = irls
    else:
        ll._irls = lambda x, y, off, beta, max_iter, cap=cap: irls(x, y, off, beta, cap)
    rows = []
    for t in (tables if j == 0 else tables[:n_all_caps]):
        t = np.array(t)
        a, b, c = ll.best_bic(t), ex.best_bic_interior(t), ex.best_bic_extended(t)
        rows.append({"ll_bic": row(a), "nonconverged": a.detail["nonconverged_models"],
                     "ll_bic_interior": row(b), "ll_bic_extended": row(c),
                     "extended_nonconverged": len(c.detail["nonconverged_models"])
                     + int("nonconverged" in c.detail)})
    out.append({"irls_step_cap": cap, "tables": rows})
print(json.dumps({"python": platform.python_version(), "numpy": np.__version__,
                  "machine": platform.machine(), "system": platform.system(),
                  "blas_kernel": blas_kernel(), "caps": out}))
"""


def sparse_tables() -> list[list[int]]:
    rng = np.random.default_rng(SEED)
    out: list[list[int]] = []
    while len(out) < N_SPARSE:
        cells = np.where(rng.random(7) < 0.45, 0, rng.poisson(60, 7) + 1)
        if (cells > 0).sum() >= 2:
            out.append([0, *(int(v) for v in cells)])
    return out


def study5_tables() -> tuple[list[list[int]], list[int]]:
    """Each analysed run's two per-plane tables and the plane's true count, in file order."""
    tables, truth = [], []
    for run in json.loads(CONFIRM.read_text())["runs"]:
        for plane in sorted(run["tables"]):
            tables.append([int(v) for v in run["tables"][plane]])
            truth.append(int(run["actions_by_plane"][plane]))
    return tables, truth


def probe(kernel: str | None, tables: list[list[int]], n_all_caps: int) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_CORETYPE"}
    if kernel is not None:
        env["OPENBLAS_CORETYPE"] = kernel
    r = subprocess.run(
        [
            sys.executable,
            "-c",
            CHILD,
            str(ROOT / "scripts"),
            json.dumps(tables),
            json.dumps(CAPS),
            str(n_all_caps),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=3600,
    )
    if r.returncode != 0:
        return {"openblas_coretype_requested": kernel, "returncode": r.returncode}
    return {"openblas_coretype_requested": kernel, **json.loads(r.stdout.splitlines()[-1])}


def _same(a: list, b: list) -> bool:
    """Same model, same ends, and points within 1e-6 (or both none)."""
    if a[0] != b[0] or a[2:] != b[2:] or (a[1] is None) != (b[1] is None):
        return False
    return a[1] is None or abs(a[1] - b[1]) <= 1e-6


def _differing(runs: list[dict], idx: range, caps: range) -> dict[str, list[int]]:
    out = {}
    ref = runs[0]["caps"][0]["tables"]
    for name in NAMES:
        out[name] = [
            i - idx.start
            for i in idx
            if not all(
                _same(r["caps"][c]["tables"][i][name], ref[i][name]) for r in runs for c in caps
            )
        ]
    return out


def summarise(tables: list[list[int]], truth: list[int], runs: list[dict]) -> dict:
    sys.path.insert(0, str(ROOT / "src"))
    from lacuna.estimators import existence as ex

    n_hard = 1 + N_SPARSE
    hard, s5 = range(n_hard), range(n_hard, len(tables))
    boundary = [{tuple(map(tuple, m)) for m in ex.boundary_models(t)} for t in tables]
    nonconv = where_mle_exists = extended_nonconv = 0
    for r in runs:
        for c in r["caps"]:
            for i, row in enumerate(c["tables"]):
                extended_nonconv += row["extended_nonconverged"]
                for m in row["nonconverged"]:
                    nonconv += 1
                    where_mle_exists += tuple(map(tuple, m)) not in boundary[i]
    first = runs[0]["caps"][0]["tables"]

    def same(i: int) -> bool:
        a, b = first[i]["ll_bic"], first[i]["ll_bic_extended"]
        return (
            a[2:] == b[2:]
            and (a[1] is None) == (b[1] is None)
            and (a[1] is None or abs(a[1] - b[1]) <= 1e-6)
        )

    rank = [ex.best_bic_extended(np.array(tables[i]), charge="rank") for i in s5]

    def covers(name: str, i: int) -> bool:
        _, _, lo, hi = first[i][name]
        return (
            lo is not None and lo <= truth[i - n_hard] and (hi is None or truth[i - n_hard] <= hi)
        )

    def bounded(name: str, i: int) -> bool:
        return first[i][name][3] is not None

    return {
        "kernels_run": sorted({r["blas_kernel"] for r in runs}),
        "interpreters_run": len(runs),
        "caps": list(CAPS),
        "nonconverged_ll_bic_fits_recorded": nonconv,
        "of_them_where_the_mle_exists": where_mle_exists,
        "nonconverged_ll_bic_extended_fits_recorded": extended_nonconv,
        "hard_tables": {
            "tables": n_hard,
            "with_a_boundary_model": sum(bool(boundary[i]) for i in hard),
            "where_every_model_is_boundary": sum(len(boundary[i]) == 8 for i in hard),
            "estimate_differs_across_kernels_or_caps": _differing(runs, hard, range(len(CAPS))),
            "estimate_differs_across_kernels_at_the_shipped_cap": _differing(runs, hard, range(1)),
            "ll_bic_extended_equals_ll_bic_first_interpreter_shipped_cap": sum(
                same(i) for i in hard
            ),
            "no_estimate_first_interpreter_shipped_cap": {
                name: sum(first[i][name][1] is None for i in hard) for name in NAMES
            },
        },
        "study5_tables": {
            "source": "artifacts/study5/confirm.json, runs[*].tables and actions_by_plane",
            "tables": len(s5),
            "with_a_boundary_model": sum(bool(boundary[i]) for i in s5),
            "estimate_differs_across_kernels_at_the_shipped_cap": _differing(runs, s5, range(1)),
            "ll_bic_extended_equals_ll_bic_first_interpreter": sum(same(i) for i in s5),
            "interval_holds_the_true_count_first_interpreter": {
                name: sum(covers(name, i) for i in s5) for name in NAMES
            },
            "interval_bounded_first_interpreter": {
                name: sum(bounded(name, i) for i in s5) for name in NAMES
            },
            "where_ll_bic_is_unbounded_ll_bic_extended_holds_the_true_count": [
                sum(not bounded("ll_bic", i) and covers("ll_bic_extended", i) for i in s5),
                sum(not bounded("ll_bic", i) for i in s5),
            ],
            "ll_bic_extended_fits_the_never_seen_cell_as_zero": sum(
                first[i]["ll_bic_extended"][1] == sum(tables[i][1:]) for i in s5
            ),
            "charge_rank_in_this_process": {
                "what": (
                    "ll_bic_extended with charge='rank', computed by the parent process on "
                    "the kernel OpenBLAS picks here; the variant tried first and not kept"
                ),
                "interval_holds_the_true_count": sum(
                    e.covers(t) for e, t in zip(rank, truth, strict=True)
                ),
                "interval_bounded": sum(e.bounded for e in rank),
            },
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--write", action="store_true", help=f"write {FIXTURE.relative_to(ROOT)}")
    args = ap.parse_args(argv)
    s5, truth = study5_tables()
    tables = [BOUNDARY_TABLE, *sparse_tables(), *s5]
    runs = [probe(k, tables, 1 + N_SPARSE) for k in KERNELS]
    ok = [r for r in runs if "caps" in r]
    summary = summarise(tables, truth, ok)
    out = {
        "what": (
            "Post hoc (docs/DECISIONS.md D145). ll_bic and the opt-in ll_bic_interior and "
            "ll_bic_extended on the boundary table of D121 (hard table 0), on seeded "
            "synthetic sparse tables, and on the per-plane tables of study 5's analysed "
            "runs, under each OpenBLAS kernel one x86-64 Linux machine could run. The IRLS "
            "step cap is varied on the hard tables only (null is the shipped cap). Written "
            "by scripts/boundary_existence_probe.py. A record of that machine: no hosted "
            "SkylakeX runner is in it, and no registered verdict reads it."
        ),
        "post_hoc": True,
        "seed": SEED,
        "confirm_sha256": hashlib.sha256(CONFIRM.read_bytes()).hexdigest(),
        "summary": summary,
        "study5_every_8th_table": {
            "what": "ll_bic_extended on every 8th study-5 table, first interpreter",
            "ll_bic_extended_holds_the_true_count": sum(
                r[2] <= t and t <= r[3]
                for r, t in zip(
                    (x["ll_bic_extended"] for x in ok[0]["caps"][0]["tables"][1 + N_SPARSE :: 8]),
                    truth[::8],
                    strict=True,
                )
            ),
            "lo": [
                round(x["ll_bic_extended"][2])
                for x in ok[0]["caps"][0]["tables"][1 + N_SPARSE :: 8]
            ],
            "hi": [
                round(x["ll_bic_extended"][3])
                for x in ok[0]["caps"][0]["tables"][1 + N_SPARSE :: 8]
            ],
        },
        "boundary_table": {
            "table": BOUNDARY_TABLE,
            "by_kernel_and_cap": [
                {
                    "openblas_coretype_requested": r["openblas_coretype_requested"],
                    "blas_kernel": r["blas_kernel"],
                    "irls_step_cap": c["irls_step_cap"],
                    **c["tables"][0],
                }
                for r in ok
                for c in r["caps"]
            ],
        },
        "stack": [
            {k: r[k] for k in ("openblas_coretype_requested", "blas_kernel", "python", "numpy")}
            for r in ok
        ],
        "not_run": [r for r in runs if "caps" not in r],
    }
    if args.write:
        FIXTURE.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
