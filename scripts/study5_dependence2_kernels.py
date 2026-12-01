"""Why two cells of D159's artifact differ between OpenBLAS kernels. Post hoc; D169.

Not registered, no criterion, written knowing the results, and no verdict depends on it.

`scripts/study5_dependence2.py` (D159) takes six one-sided permutation p-values from
`study5_posthoc3.dependence` (D112; sealed, imported here and not edited). That function
counts the permutations whose statistic is `>=` the observed one, with no tolerance, and
the statistic is a quadratic form `c @ x @ c` that numpy hands to the BLAS. A permutation
whose statistic equals the observed one as a number is counted or not by the last bit of
two matrix products, and the last bit is the kernel's. Where the outcome is 0 or 1
(whether a run was set aside) many permutations are such ties.

This script does the same count in whole numbers. The outcome, the shared sessions and
the pool sizes are all integers after scaling, so the quadratic form of every permutation
is an integer and `>`, `==` and `<` against the observed one are exact, on any machine.
A permutation whose floating-point statistic is further from the observed one than
rounding can reach (BAND, with seven orders of magnitude to spare) is not recomputed.
It draws the permutations from the same generator in the same order as the sealed
function. For each cell it gives the count above, the count tied, the p-value with every
tie counted (what `>=` means) and with none (the least rounding can give), and how far
the nearest permutation that is not tied sits from the observed statistic.

    PYTHONPATH=src uv run python scripts/study5_dependence2_kernels.py            # the exact part
    PYTHONPATH=src uv run python scripts/study5_dependence2_kernels.py --kernels  # and one
        # process per OpenBLAS kernel on this machine, recorded with the machine
    PYTHONPATH=src uv run python scripts/study5_dependence2_kernels.py --check    # the exact
        # part made again and compared with the record

It reads `artifacts/study5/confirm.json`, the pools, the plan and D159's artifact; it
writes `tests/fixtures/repro/study5_dependence2_kernels.json` and nothing else. The
record is a fixture, not an artifact: no table or sentence of the paper reads it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_dependence2 as dep2  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402  (sealed; imported, not edited)
import study5_runs  # noqa: E402
from thin_episodes import blas_kernel  # noqa: E402

ARTIFACT = dep2.OUT
OUT = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_kernels.json"
DATE = "2026-12-01"
BAND = 1e-9
# The arithmetic kernels OpenBLAS can be told to use on x86_64, as in
# scripts/sim_gate_indeterminate.py. One the processor cannot run is recorded as such.
CORETYPES = (None, "Prescott", "Core2", "Nehalem", "Sandybridge", "Haswell", "Zen", "SkylakeX")
NOTE = (
    "Post hoc (docs/DECISIONS.md D169): written after the verdicts of study 5 were read and "
    "after D159's artifact was seen to differ between machines. No verdict depends on it, "
    "and it changes no figure: artifacts/robustness/study5-dependence-setaside.json is as "
    "D159 committed it. The cells it is about are one-sided permutation p-values that D159 "
    "itself reads as not small; they are diagnostics of a post hoc analysis."
)
LIMITS = (
    "The exact count is of the permutations numpy's generator draws for the cell's seed. "
    "It is exact about ties among those, not about the permutation distribution.",
    "The kernels are those of one numpy build on one x86-64 Linux machine. Another BLAS, "
    "another numpy or another processor may round a tie either way; the envelope is what "
    "bounds them, under the condition stated with it, and it was not measured there.",
    "Only the six cells that come from study5_posthoc3.dependence are examined. The other "
    "permutation p-values of D159's artifact compare with a tolerance of 1e-12 and did not "
    "differ in any kernel run here; that they cannot differ elsewhere is not shown.",
    "The sealed artifacts/study5/posthoc3.json and D145's artifact take p-values from the "
    "same function. They are counted here in the same way and are not made again.",
)


def _p(count: int, permutations: int) -> float:
    return round(float((1 + count) / (permutations + 1)), 4)


# --- the count in whole numbers -----------------------------------------------------------


def whole(values: np.ndarray, what: str) -> tuple[list[int], int]:
    """The values times the least power of two that makes them all whole, and that power.
    A float is a whole number over a power of two, so this loses nothing."""
    fr = [Fraction(float(v)) for v in values]
    scale = max(f.denominator for f in fr)
    out = [f * scale for f in fr]
    if any(f.denominator != 1 for f in out):
        raise SystemExit(f"{what}: not whole after scaling")
    return [int(f) for f in out], scale


def exact(
    y: np.ndarray,
    pool: np.ndarray,
    k: np.ndarray,
    per_run: int = study5_runs.SESSIONS,
    permutations: int = post3.PERMUTATIONS,
    seed: int = post3.SEED,
) -> dict:
    """The count `study5_posthoc3.dependence` makes, in whole numbers, beside its own.

    With c the outcome centred within pools and x the centred regressor, the sealed
    function's statistic is c'xc over two positive constants, so a permutation's statistic
    is above, equal to or below the observed one as its c'xc is. Within a pool of n runs,
    n*c and n(n-1)*per_run*x are integers, so c'xc is a sum over pools of an integer over
    n^3 (n-1) per_run; over a common denominator it is an integer.
    """
    y = np.asarray(y, dtype=float)
    kk = np.rint(k)
    if np.abs(kk - k).max() > 1e-9:
        raise SystemExit("the shared sessions are not whole numbers")
    ints, y_scale = whole(y, "the outcome")
    yi = np.array(ints, dtype=object)
    pools = np.unique(pool)
    idx = [np.flatnonzero(pool == p) for p in pools]
    ci = np.zeros(len(y), dtype=object)  # n * (y - mean of the pool), pool by pool
    xs, denominators = [], []
    for i in idx:
        n = len(i)
        ci[i] = n * yi[i] - int(yi[i].sum())
        block = np.array([[int(v) for v in row] for row in kk[np.ix_(i, i)]], dtype=object)
        off = ~np.eye(n, dtype=bool)
        total = int(block[off].sum())
        x = n * (n - 1) * block - total
        x[~off] = 0
        xs.append(x)
        denominators.append(n**3 * (n - 1))
    common = math.lcm(*denominators)
    weights = [common // d for d in denominators]
    unit = common * y_scale**2 * per_run  # c'xc is the whole-number form over this
    # A pool's form in int64 where its sums fit with room to spare, in Python integers
    # where they do not; the pools are put over the common denominator in Python integers.
    bound = max(
        len(i) ** 2 * max(abs(int(v)) for v in ci[i]) ** 2 * int(np.abs(x).max())
        for i, x in zip(idx, xs, strict=True)
    )
    kind = np.int64 if bound < 2**62 else object
    ci = ci.astype(kind)
    xs = [x.astype(kind) for x in xs]

    def form(c: np.ndarray) -> int:
        return sum(w * int(c[i] @ x @ c[i]) for w, i, x in zip(weights, idx, xs, strict=True))

    # The sealed function's own quantities, in floating point, on this machine.
    cf = post3._centred(y, pool)
    xf, ss = post3._design(k, pool, per_run)
    variance = float((cf**2).sum() / sum(len(i) - 1 for i in idx))
    if not variance > 0:
        raise SystemExit("the outcome does not vary within pools")
    rho = post3.slope(cf, xf, ss) / variance
    # A permutation is settled in whole numbers when its floating-point form is within
    # BAND of the observed one, as a share of |c|^2 * ||x||, which is at least the sum of
    # |c_r x_rs c_s|. Rounding in the form is below about 1e-13 of that sum on any kernel,
    # so beyond the band the floating-point side is the exact side.
    scale = float(cf @ cf) * float(np.linalg.norm(xf))
    observed, observed_f = form(ci), float(cf @ xf @ cf)
    rng = np.random.default_rng(seed)
    above = tied = tied_counted = wrong = settled = 0
    nearest = math.inf
    d, df = ci.copy(), cf.copy()
    for _ in range(permutations):
        for i in idx:
            to = rng.permutation(i)
            d[i], df[i] = ci[to], cf[to]
        counted = bool(post3.slope(df, xf, ss) / variance >= rho)
        diff = float(df @ xf @ df) - observed_f
        if abs(diff) > BAND * scale:
            side = 1 if diff > 0 else -1
            nearest = min(nearest, abs(diff) / scale)
        else:
            settled += 1
            q = form(d)
            side = (q > observed) - (q < observed)
            if side:
                nearest = min(nearest, float(Fraction(abs(q - observed), unit)) / scale)
        if side == 0:
            tied += 1
            tied_counted += counted
        else:
            above += side > 0
            wrong += counted != (side > 0)
    return {
        "runs": len(y),
        "distinct_values_of_the_outcome": len(set(y.tolist())),
        "permutations": permutations,
        "seed": seed,
        "whole_number_arithmetic": "int64" if kind is np.int64 else "python integers",
        "permutations_settled_in_whole_numbers": int(settled),
        "above_the_observed": int(above),
        "tied_with_the_observed": int(tied),
        "p_one_sided_with_every_tie_counted": _p(above + tied, permutations),
        "p_one_sided_with_no_tie_counted": _p(above, permutations),
        # How far the nearest permutation that is not tied is, as a share of the same
        # scale as BAND. One significant figure: beyond the band it is read from floats.
        "nearest_not_tied_relative_gap": None if math.isinf(nearest) else float(f"{nearest:.0e}"),
        "here": {
            "ties_counted_by_the_floating_point_comparison": int(tied_counted),
            "not_tied_and_counted_on_the_wrong_side": int(wrong),
            "p_one_sided": _p(above + tied_counted, permutations),
        },
    }


# --- the calls ----------------------------------------------------------------------------


def calls(confirm: dict, pools: dict[str, list]) -> list[dict]:
    """Each call scripts/study5_dependence2.py makes of the sealed function: where its
    p-value sits in the artifact, and what it is given."""
    out = []
    for n, c in enumerate(dep2.CONDITIONS):
        seed = dep2.SEED + 10_000 * n
        rows = dep2.planned_rows(confirm, c)
        out.append(
            {
                "cell": [
                    "by_condition",
                    c,
                    "did_being_set_aside_go_with_the_overlap_or_the_sessions",
                    "set_aside_against_sessions",
                    "p_one_sided",
                ],
                "outcome": "whether the run was set aside, 0 or 1, over all planned runs",
                "y": np.array([0.0 if r["kept"] else 1.0 for r in rows]),
                "pool": np.array([r["pool"] for r in rows]),
                "k": dep2.dep.shared_weight(dep2.dep.membership(rows, pools)) * dep2.PER_RUN,
                "seed": seed + 1,
            }
        )
        kept = [r for r in rows if r["kept"]]
        pool = np.array([r["pool"] for r in kept])
        k = dep2.dep.shared_weight(dep2.dep.membership(kept, pools)) * dep2.PER_RUN
        for j, (label, est) in enumerate(dep2.ESTIMATORS):
            out.append(
                {
                    "cell": [
                        "by_condition",
                        c,
                        "by_estimator",
                        label,
                        "session_share_of_the_error",
                        "p_one_sided",
                    ],
                    "outcome": f"the error of {est}, over the runs kept",
                    "y": np.array([float(r["record"]["estimates"][est]["error"]) for r in kept]),
                    "pool": pool,
                    "k": k,
                    "seed": seed + 1000 * (j + 1) + 7,
                }
            )
    return out


def elsewhere(confirm: dict, pools: dict[str, list]) -> list[dict]:
    """The other committed p-values of the same function, with what each was given: the
    sealed artifacts/study5/posthoc3.json (D112) and D145's artifact. Read, not remade."""
    out = []
    plan = {r["run"]: r for r in study5_runs.runs()}
    runs = [r for r in confirm["runs"] if r["condition"] == post3.CONDITION]
    rows = [plan[r["run"]] for r in runs]
    k = post3.shared_sessions(rows, pools)
    pool = np.array([r["pool"] for r in rows])
    for label, y in post3.outcomes(runs).items():
        keep = np.array([v is not None for v in y])
        out.append(
            {
                "file": "artifacts/study5/posthoc3.json",
                "cell": ["dependence_between_runs", "by_outcome", label, "p_one_sided"],
                "outcome": f"D112's `{label}` of {post3.PRIMARY}, condition {post3.CONDITION}",
                "y": np.array([v for v in y if v is not None]),
                "pool": pool[keep],
                "k": k[np.ix_(keep, keep)],
                "seed": post3.SEED,
            }
        )
    d = dep2.dep
    for n, c in enumerate(d.CONDITIONS):
        kept = d.rows(confirm, c)
        pool = np.array([r["pool"] for r in kept])
        x = np.array([dep2.post6.overlap_s(r["schedule"]) for r in kept])
        out.append(
            {
                "file": "artifacts/robustness/study5-dependence-sensitivity.json",
                "cell": [
                    "by_condition",
                    c,
                    "is_the_overlap_drawn_apart_from_the_sessions",
                    "session_dependence_of_the_overlap_itself",
                    "p_one_sided",
                ],
                "outcome": f"the overlap's ranks within pools, condition {c} (D145)",
                "y": d.ranks_within(x, pool),
                "pool": pool,
                "k": d.shared_weight(d.membership(kept, pools)) * d.PER_RUN,
                "seed": d.SEED + 10_000 * n,
            }
        )
    return out


def _at(tree: dict, path: list[str]):
    for key in path:
        tree = tree[key]
    return tree


def _envelope(e: dict, committed: float) -> dict:
    lo, hi = e["p_one_sided_with_no_tie_counted"], e["p_one_sided_with_every_tie_counted"]
    return {
        "lowest": lo,
        "highest": hi,
        "condition": (
            "holds on a machine where no permutation that is not tied is counted on the "
            "wrong side; the nearest one is nearest_not_tied_relative_gap away"
        ),
        "committed": committed,
        "committed_is_inside": lo <= committed <= hi,
        "committed_is_the_exact_count_with_ties": committed == hi,
    }


def exact_part(confirm: dict, pools: dict[str, list], artifact: dict) -> tuple[dict, dict]:
    """(what does not depend on the machine, what this process's arithmetic gave)."""
    cells, here = [], {}
    for call in calls(confirm, pools):
        e = exact(call["y"], call["pool"], call["k"], seed=call["seed"])
        mine = e.pop("here")
        committed = _at(artifact, call["cell"])
        lo, hi = e["p_one_sided_with_no_tie_counted"], e["p_one_sided_with_every_tie_counted"]
        cells.append(
            {
                "cell": "/".join(call["cell"]),
                "outcome": call["outcome"],
                **e,
                "envelope": _envelope(e, committed),
                "kernel_can_move_the_figure": lo != hi,
            }
        )
        here["/".join(call["cell"])] = mine
    others = []
    for call in elsewhere(confirm, pools):
        e = exact(call["y"], call["pool"], call["k"], seed=call["seed"])
        mine = e.pop("here")
        name = call["file"] + ":" + "/".join(call["cell"])
        committed = _at(json.loads((ROOT / call["file"]).read_text()), call["cell"])
        lo, hi = e["p_one_sided_with_no_tie_counted"], e["p_one_sided_with_every_tie_counted"]
        others.append(
            {
                "file": call["file"],
                "cell": "/".join(call["cell"]),
                "outcome": call["outcome"],
                **e,
                "envelope": _envelope(e, committed),
                "kernel_can_move_the_figure": lo != hi,
            }
        )
        here[name] = mine
    return {"cells": cells, "same_function_elsewhere": others}, here


# --- for the tests of the two artifacts ----------------------------------------------------


def pinned(out: dict, file: str, record: dict | None = None) -> dict:
    """A copy of what a script gave on this machine, with each figure a kernel can move
    set to the committed one, once the figure given is inside the cell's envelope.

    `file` is the artifact's path from the root. A figure outside its envelope is a
    ValueError, and no other cell is touched: a test that then compares the copy with the
    committed artifact still fails on any other difference, on any kernel.
    """
    record = json.loads(OUT.read_text()) if record is None else record
    rows = [{"file": str(ARTIFACT.relative_to(ROOT)), **c} for c in record["cells"]]
    rows += record["same_function_elsewhere"]
    out = json.loads(json.dumps(out))
    for row in rows:
        if row["file"] != file or not row["kernel_can_move_the_figure"]:
            continue
        *path, last = row["cell"].split("/")
        at = _at(out, path)
        e = row["envelope"]
        if not e["lowest"] <= at[last] <= e["highest"]:
            raise ValueError(
                f"{row['cell']}: {at[last]} is outside {e['lowest']} to {e['highest']}"
            )
        at[last] = e["committed"]
    return out


# --- one process per kernel ---------------------------------------------------------------


def _differing(a, b, path=()) -> list[list[str]]:
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return [d for key in a for d in _differing(a[key], b[key], (*path, key))]
    return [] if a == b else [list(path)]


def observe(confirm: dict, pools: dict[str, list], artifact: dict) -> dict:
    """What this process's kernel gives: the cells of the script's output that are not the
    committed ones, and for each examined cell how its ties were counted."""
    out = dep2.summarise(confirm, pools)
    _, here = exact_part(confirm, pools, artifact)
    return {
        "blas_kernel": blas_kernel(),
        "cells_that_differ_from_the_committed_artifact": {
            "/".join(p): {"committed": _at(artifact, p), "here": _at(out, p)}
            for p in _differing(artifact, out)
        },
        "document_is_the_committed_one": dep2.render(out) == dep2.DOC.read_text(),
        "ties": here,
    }


def machine() -> dict:
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "openblas_num_threads": os.environ.get("OPENBLAS_NUM_THREADS"),
    }


def _head() -> str:
    got = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    return got.stdout.strip()


def kernels() -> dict:
    """--observe in a fresh process per OpenBLAS kernel, same interpreter and numpy."""
    runs = []
    for core in CORETYPES:
        env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_CORETYPE"}
        if core:
            env["OPENBLAS_CORETYPE"] = core
        got = subprocess.run(
            [sys.executable, __file__, "--observe"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if got.returncode != 0:
            runs.append({"OPENBLAS_CORETYPE": core, "ran": False})
            continue
        runs.append({"OPENBLAS_CORETYPE": core, "ran": True, **json.loads(got.stdout)})
    return {
        "about": (
            "scripts/study5_dependence2.py made again once per OpenBLAS kernel, each in its "
            "own process on the machine described, on the date given, at the commit given. "
            "A record of that machine; the tests do not make it again."
        ),
        "date": DATE,
        "commit": _head(),
        "machine": machine(),
        "runs": runs,
    }


def build(with_kernels: dict | None) -> dict:
    confirm = json.loads(dep2.CONFIRM.read_text())
    pools = study5_runs.load_pools(study5_runs.POOLS_DIR)
    artifact = json.loads(ARTIFACT.read_text())
    part, _ = exact_part(confirm, pools, artifact)
    return {
        "note": NOTE,
        "post_hoc": True,
        "what_is_examined": (
            "the p_one_sided cells of artifacts/robustness/study5-dependence-setaside.json "
            "that scripts/study5_dependence2.py takes from study5_posthoc3.dependence"
        ),
        "cause": (
            "study5_posthoc3.dependence counts `permuted >= rho` with no tolerance, on a "
            "statistic computed by the BLAS. A permutation whose statistic equals the "
            "observed one is counted or not by the kernel's last bit."
        ),
        "limits": list(LIMITS),
        **part,
        "kernels": with_kernels,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--kernels", action="store_true", help="one process per OpenBLAS kernel")
    p.add_argument("--observe", action="store_true", help="print what this process gives")
    p.add_argument("--check", action="store_true", help="compare the exact part, write nothing")
    a = p.parse_args(argv)
    if a.observe:
        confirm = json.loads(dep2.CONFIRM.read_text())
        pools = study5_runs.load_pools(study5_runs.POOLS_DIR)
        print(json.dumps(observe(confirm, pools, json.loads(ARTIFACT.read_text()))))
        return 0
    had = json.loads(a.out.read_text()) if a.out.exists() else None
    if a.check:
        if had is None:
            print(f"{a.out}: no record, which is never a pass")
            return 1
        now = build(had["kernels"])
        if now != had:
            print(f"{a.out}: the record is not what the script gives")
            return 1
        print(f"{a.out}: the exact part is what the script gives")
        return 0
    # Without --kernels the record of the machine that made the kernel runs is kept.
    out = build(kernels() if a.kernels else (had or {}).get("kernels"))
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    for c in out["cells"]:
        e = c["envelope"]
        print(
            f"{c['cell']}: {c['tied_with_the_observed']} tied, "
            f"p {e['lowest']} to {e['highest']}, committed {e['committed']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
