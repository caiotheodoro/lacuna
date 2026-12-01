#!/usr/bin/env python3
"""trust_trace and union_bound on the draws of the bypass and study 4 analyses (D144).

`scripts/bypass_analysis.py`, `scripts/bypass_counterfactuals.py` and
`scripts/study4_analysis.py` store `union_count` beside their methods and neither of the
other two floor rows. This draws all three again for every cell those artifacts hold under
`cells` (and, for the counterfactuals, under `worlds`), and writes them beside the rows of
`scripts/floor_rows.py`, in `artifacts/floor/rows/<artifact>.json`.

Nothing is fitted. The replicates come from the analyses' own `run_seed`, over the seeds
and replicate counts the artifact records under `params`, with `estimate_all` replaced by
one that returns the three floor rows of the table it is handed. `run_seed` says of its
own arguments that the estimators "restrict the work, not the draws": the random stream is
consumed by the episode resample and the thinner only.

**The check.** These artifacts store a `union_count` block. A cell is written only if the
`union_count` summary drawn here equals the stored block in every field (coverage, its
MCSE and Wilson interval, bias, rmse, width, gap detection) and the cell's `replicates`,
`mean_n_true`, `mean_union` and `mean_hidden` equal the stored ones. One cell that differs
and no file is written.

**Study 4's control worlds (D151).** `study4-adversary-*.json` also holds cells outside
`cells`: the `parsed_scripts_control` world (drawn by `bypass_counterfactuals.run_seed`) and
the `text_parsed_control` world, lost a script at a time (`worlds`) and record by record
(`worlds_independent_loss`), both drawn by `study4_lib.run_world_seed`. They are drawn here
the same way, from the seeds each control block records, and held to the same check.
`study4-replication-s4-qwen-backoffice.json` holds `cells` only.

**Not covered.** The leave-one-out pools of study 4 (they store `ll_bic` coverage per pool
and no estimator block) and the scripted bypass runs are not drawn. The rows are post hoc.

Usage:
  uv run python scripts/floor_rows_bypass.py                       # every artifact
  uv run python scripts/floor_rows_bypass.py bypass-counterfactuals
  uv run python scripts/floor_rows_bypass.py --check               # stored files, no run
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bypass_analysis as ba  # noqa: E402
import bypass_counterfactuals as cf  # noqa: E402
import floor_rows as fr  # noqa: E402
import study4_lib as s4  # noqa: E402

from lacuna.estimators import Estimate  # noqa: E402
from lacuna.floor import FLOOR  # noqa: E402

ART = fr.ART
OUT = fr.OUT
CELL_FIELDS = ("replicates", "mean_n_true", "mean_union", "mean_hidden")

# artifact stem -> how its cells are drawn
ANALYSES = {
    "bypass-analysis-confirm": "cells",
    "bypass-analysis-bypass-l1": "cells",
    "bypass-analysis-bypass-llm": "cells",
    "study4-adversary-s4-l2": "cells",
    "study4-adversary-s4-neutral": "cells",
    "study4-adversary-s4-qwen-bypass": "cells",
    "study4-replication-s4-qwen-backoffice": "cells",
    "bypass-counterfactuals": "worlds",
}


def floor_all(t3: np.ndarray, _obs, _union: int, _names=None) -> dict[str, Estimate]:
    """In place of `bypass_analysis.estimate_all`: the floor of the table, nothing fitted."""
    return {f: fn(t3) for f, fn in fr.FLOOR_FN.items()}


def _job(args: tuple) -> tuple:
    kind, run, world, cfg_name, seed, reps = args
    cfg = cf.CONFIG_BY_NAME[cfg_name]
    keep = ba.estimate_all
    ba.estimate_all = floor_all
    try:
        if kind == "worlds":
            rows = cf.run_seed(run, world, cfg, seed, reps)
        elif kind == "control":
            rows = s4.run_world_seed(s4.world(run, world), cfg, seed, reps, s4.CONTROL_ARMS, ())
        else:
            rows = ba.run_seed(run, cfg, seed, reps)
    finally:
        ba.estimate_all = keep
    # Only what a cell summary reads goes back to the parent.
    return (run, world, cfg_name), [
        {"n": r["n"], "union": r["union"], "est": r["est"]} for r in rows
    ]


def cell(rows: list[dict], arm: str) -> dict:
    """The floor of one cell, summarised by the analyses' own `summarise`, with the fields
    the stored cell is matched on."""
    ns = [r["n"] for r in rows]
    unions = [r["union"][arm] for r in rows]
    out = {f: ba.summarise([r["est"][arm][f] for r in rows], ns, unions) for f in FLOOR}
    out["draw"] = {
        "replicates": len(rows),
        "mean_n_true": round(float(np.mean(ns)), 2),
        "mean_union": round(float(np.mean(unions)), 2),
        "mean_hidden": round(float(np.mean([n - u for n, u in zip(ns, unions, strict=True)])), 2),
    }
    # The names scripts/floor_rows.py's cells carry, so one reader serves both.
    out["draw"]["reps"] = out["draw"]["replicates"]
    out["draw"]["hidden"] = out["draw"]["mean_hidden"]
    return out


def differs(drawn: dict, stored: dict) -> dict:
    """What of a drawn cell is not the stored cell's; empty when it is the same draw."""
    bad = {
        k: [drawn["draw"][k], stored.get(k)]
        for k in CELL_FIELDS
        if drawn["draw"][k] != stored.get(k)
    }
    if drawn["union_count"] != stored.get("estimators", {}).get("union_count"):
        bad["union_count"] = [drawn["union_count"], stored.get("estimators", {}).get("union_count")]
    return bad


def plan(name: str, src: dict) -> list[tuple[tuple[str, ...], tuple, dict]]:
    """(path of a stored cell, the draw it belongs to, the stored cell) for every cell."""
    p = src["params"]
    out = []
    if ANALYSES[name] == "cells":
        for key, stored in src["cells"].items():
            cfg_name, arm = key.split("/")
            draw = ("cells", src["run"], None, cfg_name, p["seed0"], p["seeds"], p["reps_per_seed"])
            out.append((("cells", key), (draw, arm), stored))
        # Study 4's control worlds, each from the seeds its own block records (D151).
        for at, sub, kind, world in (
            ("parsed_scripts_control", "worlds", "worlds", "parsed_scripts"),
            ("text_parsed_control", "worlds", "control", "text_parsed"),
            ("text_parsed_control", "worlds_independent_loss", "control", "text_parsed_flat"),
        ):
            block = src.get(at)
            if not block or sub not in block:
                continue
            for cfg_name, by_arm in block[sub].items():
                for arm, stored in by_arm.items():
                    draw = (
                        kind, src["run"], world, cfg_name,
                        block["seed0"], block["seeds"], block["reps_per_seed"],
                    )  # fmt: skip
                    out.append(((at, sub, cfg_name, arm), (draw, arm), stored))
        return out
    blocks = [(("runs", run), run, p["seeds"], b) for run, b in src["runs"].items()]
    sanity = src["no_bypass_sanity"]
    blocks.append((("no_bypass_sanity",), sanity["run"], sanity["seeds"], sanity))
    for at, run, seeds, block in blocks:
        for world, by_cfg in block["worlds"].items():
            for cfg_name, by_arm in by_cfg.items():
                for arm, stored in by_arm.items():
                    draw = ("worlds", run, world, cfg_name, p["seed0"], seeds, p["reps_per_seed"])
                    out.append(((*at, "worlds", world, cfg_name, arm), (draw, arm), stored))
    return out


def build(name: str, processes: int) -> dict:
    from thin_episodes import numerics

    src_path = ART / "robustness" / f"{name}.json"
    src = json.loads(src_path.read_text())
    todo = plan(name, src)
    draws = sorted({d for _, (d, _), _ in todo}, key=str)
    jobs = [
        (kind, run, world, cfg_name, seed, reps)
        for kind, run, world, cfg_name, seed0, seeds, reps in draws
        for seed in range(seed0, seed0 + seeds)
    ]
    # The stand-in is set inside the job, so it holds under any start method; fork saves
    # each worker the import.
    with multiprocessing.get_context("fork").Pool(processes) as pool:
        done = pool.map(_job, jobs, chunksize=1)
    rows: dict = {}
    mismatch = []
    for path, (draw, arm), stored in todo:
        kind, run, world, cfg_name, *_ = draw
        got = [r for key, rs in done if key == (run, world, cfg_name) for r in rs]  # seed order
        c = cell(got, arm)
        bad = differs(c, stored)
        if bad:
            mismatch.append({"cell": "/".join(path), "differs": bad})
            continue
        c["draw"]["stored_union_count_block_equal"] = True
        at = rows
        for k in path[:-1]:
            at = at.setdefault(k, {})
        at[path[-1]] = c
    if mismatch:
        sys.exit(
            f"{name}: {len(mismatch)} of {len(todo)} cells are not the stored draw; nothing "
            f"written.\n{json.dumps(mismatch[:3], indent=1)}"
        )
    return {
        "_": "trust_trace, union_count and union_bound on the draws of an analysis that "
        "stored union_count and neither of the others: the analysis's own run_seed over the "
        "seeds it records, estimate_all replaced by one that fits nothing "
        "(scripts/floor_rows_bypass.py). Each cell's union_count summary equals the stored "
        "block in every field, and its replicates, mean_n_true, mean_union and mean_hidden "
        "equal the stored cell's. Post hoc.",
        "decision": fr.DECISION,
        "post_hoc": True,
        "battery": src["script"],
        "source": f"artifacts/robustness/{name}.json",
        "source_sha256": fr.sha256(src_path),
        "draw_check": {
            "fields": [*CELL_FIELDS, "estimators.union_count (whole block)"],
            "cells": len(todo),
            "cells_in_source": len(todo),
            "stored_method_blocks_matched": len(todo),
            "mismatched": 0,
        },
        "not_drawn": "blocks of the source outside the cells named in `rows` (the "
        "leave-one-out pools of study 4, where present, which hold no estimator block)",
        "numerics": numerics(),
        "rows": rows,
    }


def check() -> list[str]:
    """Stored files against their sources, without a run."""
    bad = []
    for name in ANALYSES:
        p = OUT / f"{name}.json"
        if not p.exists():
            continue
        doc = json.loads(p.read_text())
        src_path = ART / "robustness" / f"{name}.json"
        if doc["source_sha256"] != fr.sha256(src_path):
            bad.append(f"{name}: its source changed since the floor rows were drawn")
            continue
        todo = plan(name, json.loads(src_path.read_text()))
        have = dict(fr.cells(doc["rows"]))
        if set(have) != {path for path, _, _ in todo}:
            bad.append(f"{name}: {len(have)} cells, {len(todo)} in its source")
            continue
        for path, _, stored in todo:
            if differs(have[path], stored):
                bad.append(f"{name}: {'/'.join(path)} is not the stored draw")
    return bad


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("artifact", nargs="*", choices=[*sorted(ANALYSES), []], default=[])
    ap.add_argument("--processes", type=int, default=8)
    ap.add_argument("--check", action="store_true", help="run nothing; check the stored files")
    args = ap.parse_args(argv)
    if args.check:
        bad = check()
        if bad:
            sys.exit("\n".join(bad))
        n = sum((OUT / f"{name}.json").exists() for name in ANALYSES)
        print(f"floor rows (bypass, study 4): {n} files agree with their sources")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name in args.artifact or sorted(ANALYSES):
        doc = build(name, args.processes)
        dst = OUT / f"{name}.json"
        dst.write_text(json.dumps(doc, indent=1) + "\n")
        print(f"wrote {dst.relative_to(ROOT)}: {doc['draw_check']['cells']} cells", flush=True)


if __name__ == "__main__":
    main()
