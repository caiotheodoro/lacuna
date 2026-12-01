#!/usr/bin/env python3
"""The floor on the canary arm's own draw of the cheaper-checks battery (D167).

`scripts/baselines_battery.py` thins each replicate twice or three times: once for the
methods of the plain world, and once more for each canary variant, after the canaries are
planted. It stored `trust_trace`, `union_count` and `union_bound` on the plain draw only.
The `cheaper_canary` table reads the canary draws, so the stored floor is another draw's.

This runs the battery's own `one_rep` over the battery's own seeds and keeps, for every
canary variant of every cell, the three floor rows of the table of real actions that
variant's `ll_bic@canary_world` was handed. Nothing of the plain world is fitted.

Why these are the battery's draws and not new ones:

- `one_rep` hands the generator to the episode resample, the bypass draw, the thinner and
  `plant_canaries`, and to no method. Replacing or keeping a method moves no draw
  (`tests/test_floor_canary.py` compares the tables with and without the fit).
- The blocks of the plain world that need no fit (the three floor rows, the three Chapman
  pairs, the three sequence checks) are computed here by the battery's code and must equal
  the stored blocks field for field, with the stored `mean_n_true` and `mean_union`.
- `canary_joint@<variant>` and `canary_indep@<variant>` need no fit either: they read the
  union of the variant's draw and its canaries' histories. Both must equal the stored
  blocks field for field, for every variant.
- With the refit (the default), `ll_bic` is fitted on each variant's draw as the battery
  fitted it. The battery wrote one `ll_bic@canary_world` block per cell and linkage, so in
  a cell with two variants the block of the first was overwritten by the second's. The
  refit of the last variant must equal the stored block field for field; the refit of an
  earlier variant is kept here as `ll_bic@canary_world`, marked `stored: false`, because
  no stored artifact has it.
- One cell is the exception to the last point, and it is named, not tolerated in general:
  `coupled_rho100` thins with `fin_mid_rho100`, where the gateway and the trace drop the
  same actions and the fit's answer depends on the solver's last bits (D121;
  `scripts/repro_headline.py` holds its `ll_bic` to an envelope for that reason). There
  the refit may differ from the stored block; the file keeps both, says so, and no table
  reads that cell's refit. Its draw is still matched on every block that needs no fit.

A cell that fails any of these is not written and the script exits without a file. No
stored artifact is rewritten. The rows are post hoc.

Usage:
  uv run python scripts/floor_rows_canary.py                 # both sets, with the refit
  uv run python scripts/floor_rows_canary.py main            # one set
  uv run python scripts/floor_rows_canary.py --check         # run nothing; stored files
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import baselines_battery as bb  # noqa: E402
import numpy as np  # noqa: E402
import replay  # noqa: E402

from lacuna.estimators import Estimate, baselines  # noqa: E402
from lacuna.floor import FLOOR  # noqa: E402
from lacuna.histories import observed_total  # noqa: E402

ART = ROOT / "artifacts"
OUT = ART / "floor" / "canary"
DECISION = "D167"
SOURCES = {"main": "robustness/baselines.json", "bypass": "robustness/baselines-bypass.json"}
FLOOR_FN = {
    "trust_trace": baselines.trust_trace,
    "union_count": baselines.union_count,
    "union_bound": baselines.union_bound,
}
assert tuple(FLOOR_FN) == FLOOR
_FLOOR = "__floor__"
LL = "ll_bic@canary_world"
# Blocks of the plain world the battery computes without a fit.
UNFITTED = (
    *FLOOR,
    "chapman_w1w2",
    "chapman_w1w3",
    "chapman_w2w3",
    "seq_gap",
    "seq_gap_lb",
    "seq_gap_tail",
)
# Cells thinned with the coupled configuration, where a fit is solver-sensitive (D121).
SOLVER_SENSITIVE = frozenset({"coupled_rho100"})
_REAL_LL_BIC = replay.ESTIMATORS["ll_bic"]


def _nothing(t3) -> Estimate:
    n = observed_total(t3)
    return Estimate("not_fitted", n, math.nan, n, math.inf, {})


def patched(refit: bool) -> dict:
    """The battery's two fitted methods. The plain world passes the per-episode tables as a
    third argument and is never fitted here; the canary world passes two arguments and gets
    the floor of its table, with the real `ll_bic` when `refit`."""

    def ll_bic(t3, p3, ts=None):
        if ts is not None:
            return _nothing(t3)
        e = _REAL_LL_BIC(t3, p3) if refit else _nothing(t3)
        floor = {f: fn(t3) for f, fn in FLOOR_FN.items()}
        return Estimate(e.name, e.n_observed, e.point, e.lo, e.hi, {**e.detail, _FLOOR: floor})

    return {"ll_independence": lambda t3, p3, ts=None: _nothing(t3), "ll_bic": ll_bic}


def run_cell(args: tuple[str, str, int, bool]) -> dict:
    """One cell over the battery's seeds: `bb.run_cell`'s loop, pooled per variant."""
    which, name, seeds, refit = args
    cell = next(c for c in bb.SETS[which]() if c.name == name)
    real = dict(replay.ESTIMATORS)
    replay.ESTIMATORS.update(patched(refit))
    try:
        pooled: dict[str, list[dict]] = {}
        for s in range(bb.SEED0, bb.SEED0 + seeds):
            rng = np.random.default_rng(s)
            for _ in range(bb.REPS_PER_SEED):
                for key, rs in bb.one_rep(cell, rng).items():
                    pooled.setdefault(key, []).extend(rs)
    finally:
        replay.ESTIMATORS.update(real)
    out: dict = {}
    for lk in bb.LINKAGES:
        plain = pooled[f"{lk}/plain"]
        variants = {}
        for v in cell.canary_variants:
            rows = pooled[f"{lk}/canary_{v}"]
            frows = [{"n": r["n"], "union": r["union"], **r[LL].detail[_FLOOR]} for r in rows]
            variants[v] = {
                "floor": {f: replay.summarise(frows, f) for f in FLOOR},
                "mean_union": round(float(np.mean([r["union"] for r in rows])), 1),
                "canary": {
                    k: replay.summarise(rows, k)
                    for k in rows[0]
                    if k != LL and isinstance(rows[0][k], Estimate)
                },
                LL: replay.summarise(rows, LL) if refit else None,
            }
        out[lk] = {
            "mean_n_true": round(float(np.mean([r["n"] for r in plain])), 1),
            "mean_union": round(float(np.mean([r["union"] for r in plain])), 1),
            "plain": {k: replay.summarise(plain, k) for k in UNFITTED},
            "variants": variants,
        }
    return {"name": name, "linkage": out}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def canary_cells(which: str) -> list[bb.Cell]:
    return [c for c in bb.SETS[which]() if c.k > 0 and c.canary_variants]


def match(cell: bb.Cell, got: dict, src: dict, refit: bool) -> tuple[dict, list[str]]:
    """The rows of one cell and linkage, and what in them is not the stored draw."""
    bad = []
    est = src["estimators"]
    for f in ("mean_n_true", "mean_union"):
        if got[f] != src[f]:
            bad.append(f"plain {f}: {got[f]} here, {src[f]} stored")
    for k, block in got["plain"].items():
        if est.get(k) != block:
            bad.append(f"plain {k} is not the stored block")
    last = list(cell.canary_variants)[-1]
    rows = {}
    for v, d in got["variants"].items():
        matched = []
        for k, block in d["canary"].items():
            if est.get(k) != block:
                bad.append(f"{k} is not the stored block")
            matched.append(k)
        assert sorted(matched) == sorted(f"{m}@{v}" for m in ("canary_joint", "canary_indep"))
        row = {
            **d["floor"],
            "draw": {
                "reps": d["floor"]["union_count"]["reps"],
                "hidden": d["floor"]["union_count"]["hidden"],
                "mean_union": d["mean_union"],
                "stored_blocks_matched": sorted(matched),
            },
        }
        if refit:
            same = d[LL] == est[LL]
            row[LL] = {"stored": same, "block": d[LL]}
            if same:
                row["draw"]["stored_blocks_matched"].append(LL)
            elif v == last and cell.name in SOLVER_SENSITIVE:
                # The stored fit of this draw, which this machine's solver does not give.
                row[LL]["solver_sensitive"] = True
                row[LL]["source_block"] = est[LL]
            elif v == last:
                bad.append(f"{LL} refitted on the draw of {v} is not the stored block")
        rows[v] = row
    return rows, bad


def build(which: str, processes: int, refit: bool, only: str = "") -> dict:
    from thin_episodes import numerics

    rel = SOURCES[which]
    src_path = ART / rel
    src = json.loads(src_path.read_text())
    assert src["reps_per_seed"] == bb.REPS_PER_SEED and src["seeds"][0] == bb.SEED0
    seeds = src["seeds"][1] - src["seeds"][0] + 1
    todo = [c for c in canary_cells(which) if not only or c.name in only.split(",")]
    with Pool(processes) as pool:
        results = pool.map(run_cell, [(which, c.name, seeds, refit) for c in todo], chunksize=1)
    rows: dict = {}
    mismatch: dict = {}
    n_variants = n_blocks = 0
    overwritten = []
    sensitive = []
    for c, r in zip(todo, results, strict=True):
        assert src["cells"][c.name]["reps"] == seeds * bb.REPS_PER_SEED
        for lk in bb.LINKAGES:
            got, bad = match(c, r["linkage"][lk], src["cells"][c.name]["linkage"][lk], refit)
            if bad:
                mismatch[f"{c.name}/{lk}"] = bad
                continue
            rows.setdefault(c.name, {}).setdefault("linkage", {})[lk] = got
            n_variants += len(got)
            n_blocks += len(UNFITTED) + sum(
                len(g["draw"]["stored_blocks_matched"]) for g in got.values()
            )
            for v, g in got.items():
                if refit and g[LL].get("solver_sensitive"):
                    sensitive.append(f"{c.name}/{lk}/{v}")
                elif refit and not g[LL]["stored"]:
                    overwritten.append(f"{c.name}/{lk}/{v}")
    if mismatch:
        sys.exit(
            f"{which}: {len(mismatch)} cells are not the stored draw; nothing written.\n"
            + json.dumps(mismatch, indent=1)
        )
    return {
        "_": "trust_trace, union_count and union_bound on the canary arm's own thinned draw "
        "of each replicate of scripts/baselines_battery.py, per canary variant: the battery's "
        "own one_rep over its own seeds (scripts/floor_rows_canary.py). The unfitted blocks of "
        "the plain world and both canary blocks of every variant equal the stored ones field "
        "for field. `ll_bic@canary_world` was fitted again on each variant's draw; where "
        "`stored` is false the artifact holds no such block (the battery kept one per cell, "
        "the last variant's). In the cells of `refit_differs_at_solver_sensitive_cells` the "
        "source does hold the block and the refit here differs from it (D121): both are kept "
        "and the draw is matched on the unfitted blocks alone. Post hoc.",
        "decision": DECISION,
        "post_hoc": True,
        "battery": "scripts/baselines_battery.py",
        "set": which,
        "source": f"artifacts/{rel}",
        "source_sha256": sha256(src_path),
        "refit": refit,
        "only": only or None,
        "draw_check": {
            "cells": len(rows),
            "canary_cells_in_source": len(canary_cells(which)),
            "linkages": list(bb.LINKAGES),
            "variant_draws": n_variants,
            "stored_blocks_matched": n_blocks,
            "plain_blocks_per_cell_and_linkage": list(UNFITTED),
            "mismatched": 0,
        },
        "ll_bic_canary_world_not_in_the_source": sorted(overwritten),
        "solver_sensitive_cells": sorted(SOLVER_SENSITIVE & set(rows)),
        "refit_differs_at_solver_sensitive_cells": sorted(sensitive),
        "numerics": numerics(),
        "rows": rows,
    }


def check() -> list[str]:
    """Stored files against the artifacts they shadow, without running the battery."""
    bad = []
    for which, rel in SOURCES.items():
        p = OUT / Path(rel).name
        if not p.exists():
            continue
        doc = json.loads(p.read_text())
        if doc["source_sha256"] != sha256(ART / rel):
            bad.append(f"{which}: {rel} changed since the canary floor was drawn")
            continue
        src = json.loads((ART / rel).read_text())
        want = {c.name: c for c in canary_cells(which)}
        if set(doc["rows"]) != set(want) or not doc["refit"] or doc["only"]:
            bad.append(f"{which}: the file is not of every canary cell with the refit")
            continue
        for name, cell in doc["rows"].items():
            variants = list(want[name].canary_variants)
            for lk, got in cell["linkage"].items():
                s = src["cells"][name]["linkage"][lk]["estimators"]
                if list(got) != variants:
                    bad.append(f"{which}: {name}/{lk}: variants {list(got)}")
                for v, row in got.items():
                    at = f"{which}: {name}/{lk}/{v}"
                    if row["draw"]["reps"] != src["cells"][name]["reps"]:
                        bad.append(f"{at}: replicate count")
                    for k in row["draw"]["stored_blocks_matched"]:
                        if k != LL and not k.endswith(f"@{v}"):
                            bad.append(f"{at}: {k} is another variant's")
                    if (row[LL]["block"] == s[LL]) != row[LL]["stored"]:
                        bad.append(f"{at}: `stored` is wrong for {LL}")
                    if row[LL].get("solver_sensitive"):
                        if name not in SOLVER_SENSITIVE or row[LL]["source_block"] != s[LL]:
                            bad.append(f"{at}: not a solver-sensitive cell's stored block")
                    elif v == variants[-1] and not row[LL]["stored"]:
                        bad.append(f"{at}: the last variant's {LL} is not the stored block")
                    if row["union_bound"]["unbounded_rate"] != 1.0:
                        bad.append(f"{at}: union_bound has an upper end")
    return bad


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("which", nargs="*", choices=[*sorted(SOURCES), []], default=[])
    ap.add_argument("--check", action="store_true", help="run nothing; check the stored files")
    ap.add_argument("--no-refit", action="store_true", help="fit nothing (a quick look)")
    ap.add_argument("--only", default="", help="comma-separated cell names (a quick look)")
    ap.add_argument("--out", default=None, help="directory; default artifacts/floor/canary")
    ap.add_argument("--processes", type=int, default=4)
    args = ap.parse_args(argv)
    if args.check:
        bad = check()
        if bad:
            sys.exit("\n".join(bad))
        print(f"canary floor: {len(list(OUT.glob('*.json')))} files agree with their sources")
        return
    out = Path(args.out) if args.out else OUT
    if (args.no_refit or args.only) and out == OUT:
        sys.exit("a quick look is not written beside the stored files: give --out")
    out.mkdir(parents=True, exist_ok=True)
    for which in args.which or sorted(SOURCES):
        doc = build(which, args.processes, not args.no_refit, args.only)
        dst = out / Path(SOURCES[which]).name
        dst.write_text(json.dumps(doc, indent=1) + "\n")
        d = doc["draw_check"]
        print(
            f"wrote {dst}: {d['cells']} cells, {d['variant_draws']} variant draws, "
            f"{d['stored_blocks_matched']} stored blocks matched; "
            f"{len(doc['ll_bic_canary_world_not_in_the_source'])} refits not in the source, "
            f"{len(doc['refit_differs_at_solver_sensitive_cells'])} differ at a "
            "solver-sensitive cell",
            flush=True,
        )


if __name__ == "__main__":
    main()
