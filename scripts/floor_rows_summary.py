#!/usr/bin/env python3
"""The floor on the draws behind two tables that are drawn from summaries (D151).

`paper/tables/power.tex` is drawn from `artifacts/derived.json` (`power_curve`) and
`paper/tables/transfer_mech.tex` from `artifacts/robustness/transfer-mechanism.json`.
Neither file holds a floor row: the first keeps `ll_bic` alone at four study sizes, the
second keeps `ll_bic` under nine record keys. Their draws are seeded, so the floor of the
same replicates can be drawn again, and each of the two has something stronger than a
replicate count to be matched on.

- **power-curve.** `scripts/derived_artifacts.py` `power_curve` is run as it is, with its
  `estimate_all` replaced by one that fits `ll_bic` alone, as the curve reads no other
  method, and returns the three floor rows of the same table. The block it returns has to
  equal the stored `power_curve` in every field (coverage, its MCSE, both widths, mean N,
  the constant). It is therefore the stored run, refitted, and the floor is of its tables.
- **transfer-mechanism.** `scripts/transfer_robustness.py` `keyed_replicates` is run over
  the seeds of `mechanism` with `best_bic` replaced by a stand-in that fits nothing. Each
  variant's stored summary keeps four properties of its draw and not of its method:
  `reps`, `hidden`, `mean_union` and `mean_w1w2_overlap`. A variant is written only if all
  four are equal to the ones drawn here. The keyed loop is first held to
  `replay.replicates` with the real method (`check_matches_replay`, the battery's own).

One mismatch and no file is written. No stored artifact is rewritten. The rows are post hoc.

Usage:
  uv run python scripts/floor_rows_summary.py                   # both
  uv run python scripts/floor_rows_summary.py power-curve
  uv run python scripts/floor_rows_summary.py --check           # stored files, no run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import floor_rows as fr  # noqa: E402
import replay  # noqa: E402

from lacuna.estimators import loglinear  # noqa: E402
from lacuna.floor import FLOOR  # noqa: E402
from lacuna.histories import keep_witnesses, observed_total  # noqa: E402

ART = fr.ART
OUT = ART / "floor" / "summary"
DECISION = "D151"
SOURCES = {
    "power-curve": ("derived_artifacts", "derived.json"),
    "transfer-mechanism": ("transfer_robustness", "robustness/transfer-mechanism.json"),
}
MECH_FIELDS = ("reps", "hidden", "mean_union", "mean_w1w2_overlap")


def floor_of(rows: list[dict]) -> dict:
    """The three floor rows over `rows` ({n, union, <floor name>: Estimate}), summarised
    as every battery's blocks are (scripts/replay.py `summarise`)."""
    return {f: replay.summarise(rows, f) for f in FLOOR}


# --- the power curve ---------------------------------------------------------------


def power_curve() -> tuple[dict, dict]:
    """(what `power_curve` returns, floor rows by study size) from one run of it."""
    import derived_artifacts as da

    stored = json.loads((ART / "derived.json").read_text())["power_curve"]
    seen: list[dict] = []
    n_now = [0]
    real_tables, real_all = da.tables, da.estimate_all

    def tables(led, recs, linkage):
        n_now[0] += len(led)
        return real_tables(led, recs, linkage)

    def estimate_all(table4, _per_op):
        t3 = keep_witnesses(table4, (0, 1, 2))
        row = {"n": n_now[0], "union": observed_total(t3)}
        row.update({f: fn(t3) for f, fn in fr.FLOOR_FN.items()})
        seen.append(row)
        n_now[0] = 0
        return {"ll_bic": loglinear.best_bic(t3)}

    da.tables, da.estimate_all = tables, estimate_all
    try:
        got = da.power_curve(stored["reps"], stored["seed"])
    finally:
        da.tables, da.estimate_all = real_tables, real_all
    reps = stored["reps"]
    assert len(seen) == reps * len(got["rows"])
    cells = {}
    for i, r in enumerate(got["rows"]):
        rows = seen[i * reps : (i + 1) * reps]
        assert round(float(np.mean([x["n"] for x in rows]))) == r["n_mean"]
        cells[str(r["episodes"])] = {
            **floor_of(rows),
            "draw": {
                "reps": reps,
                "hidden": round(float(np.mean([x["n"] - x["union"] for x in rows])), 2),
                "n_mean": r["n_mean"],
            },
        }
    return got, cells


def build_power() -> dict:
    stored = json.loads((ART / "derived.json").read_text())["power_curve"]
    got, cells = power_curve()
    if got != stored:
        sys.exit(
            "power-curve: the run is not the stored one; nothing written.\n"
            f"here:   {json.dumps(got)}\nstored: {json.dumps(stored)}"
        )
    return {
        "_": "trust_trace, union_count and union_bound on the replicates of the power curve "
        "of artifacts/derived.json: scripts/derived_artifacts.py `power_curve` run again "
        "with ll_bic fitted and the floor of each table kept beside it "
        "(scripts/floor_rows_summary.py). The block the run returned equals the stored "
        "`power_curve` in every field. Post hoc.",
        "draw_check": {
            "what": "the whole `power_curve` block of the source, refitted here, is equal",
            "cells": len(cells),
            "cells_in_source": len(stored["rows"]),
            "mismatched": 0,
        },
        "rows": {"power_curve": cells},
    }


# --- the transfer mechanism ----------------------------------------------------------


def mechanism_rows(run: str, seeds: range, reps: int) -> dict:
    """variant -> floor rows and the four draw fields, for one run of `mechanism`."""
    import transfer_robustness as tr

    cfg = tr.TRANSFER["transfer_mid"]
    episodes = tr.episodes_with_seeds(run)
    tr.check_matches_replay(episodes, cfg)  # the real method, three replicates
    tickets = tr.tickets_of(run)
    gcls = [tr.group_class(led, recs) for led, recs, _ in episodes]
    kinds = [tr.ticket_kinds(led, s, tickets) for led, _, s in episodes]
    variants = tr.mechanism_variants(gcls, kinds)
    real = tr.loglinear.best_bic
    tr.loglinear.best_bic = lambda _t: None  # nothing is fitted
    try:
        rows = []
        for s in seeds:
            rows += tr.keyed_replicates(episodes, cfg, variants, reps, s)
    finally:
        tr.loglinear.best_bic = real
    out = {}
    for v in variants:
        flat = [
            {
                "n": r["n"],
                "union": observed_total(r[v][0]),
                **{f: fn(r[v][0]) for f, fn in fr.FLOOR_FN.items()},
            }
            for r in rows
        ]
        cell = floor_of(flat)
        cell["draw"] = {
            "reps": len(flat),
            "hidden": cell["union_count"]["hidden"],
            "mean_union": round(float(np.mean([f["union"] for f in flat])), 2),
            "mean_w1w2_overlap": round(
                float(np.mean([r[v][0][0b011] + r[v][0][0b111] for r in rows])), 2
            ),
        }
        out[v] = cell
    return out


def build_mechanism() -> dict:
    src = json.loads((ART / SOURCES["transfer-mechanism"][1]).read_text())
    seeds = range(src["seeds"][0], src["seeds"][1] + 1)
    rows, bad, n = {}, [], 0
    for run, block in src["runs"].items():
        drawn = mechanism_rows(run, seeds, src["reps_per_seed"])
        if set(drawn) != set(block["variants"]):
            bad.append({"run": run, "variants": sorted(set(drawn) ^ set(block["variants"]))})
            continue
        for v, cell in drawn.items():
            kept = block["variants"][v]
            diff = {
                k: [cell["draw"][k], kept[k]] for k in MECH_FIELDS if cell["draw"][k] != kept[k]
            }
            if diff:
                bad.append({"run": run, "variant": v, "differs": diff})
            n += 1
        rows[run] = {"variants": drawn}
    if bad:
        sys.exit(
            f"transfer-mechanism: {len(bad)} cells are not the stored draw; nothing written.\n"
            f"{json.dumps(bad[:5], indent=1)}"
        )
    return {
        "_": "trust_trace, union_count and union_bound on the replicates of "
        "artifacts/robustness/transfer-mechanism.json: scripts/transfer_robustness.py "
        "`keyed_replicates` over the seeds of `mechanism`, `best_bic` replaced by a stand-in "
        "that fits nothing (scripts/floor_rows_summary.py). Each variant matched its stored "
        "summary on reps, hidden, mean_union and mean_w1w2_overlap. Post hoc.",
        "draw_check": {
            "fields": list(MECH_FIELDS),
            "cells": n,
            "cells_in_source": sum(len(b["variants"]) for b in src["runs"].values()),
            "mismatched": 0,
        },
        "rows": {"runs": rows},
    }


BUILD = {"power-curve": build_power, "transfer-mechanism": build_mechanism}


def build(name: str) -> dict:
    from thin_episodes import numerics

    module, artifact = SOURCES[name]
    doc = BUILD[name]()
    return {
        "_": doc["_"],
        "decision": DECISION,
        "post_hoc": True,
        "battery": f"scripts/{module}.py",
        "source": f"artifacts/{artifact}",
        "source_sha256": fr.sha256(ART / artifact),
        "draw_check": doc["draw_check"],
        "numerics": numerics(),
        "rows": doc["rows"],
    }


def check() -> list[str]:
    """Stored files against their sources, without a run: the source is the file that was
    hashed, and every cell's draw fields still equal the stored summary's."""
    bad = []
    for name, (_, artifact) in SOURCES.items():
        p = OUT / f"{name}.json"
        if not p.exists():
            continue
        doc = json.loads(p.read_text())
        if doc["source_sha256"] != fr.sha256(ART / artifact):
            bad.append(f"{name}: {artifact} changed since the floor rows were drawn")
            continue
        src = json.loads((ART / artifact).read_text())
        cells = dict(fr.cells(doc["rows"]))
        if (
            len(cells) != doc["draw_check"]["cells"]
            or len(cells) != doc["draw_check"]["cells_in_source"]
        ):
            bad.append(f"{name}: {len(cells)} cells, {doc['draw_check']}")
        if name == "power-curve":
            kept = {str(r["episodes"]): r for r in src["power_curve"]["rows"]}
            for (_, k), c in cells.items():
                if (c["draw"]["reps"], c["draw"]["n_mean"]) != (
                    src["power_curve"]["reps"],
                    kept[k]["n_mean"],
                ):
                    bad.append(f"{name}: {k} episodes is not this draw")
            if set(kept) != {k for _, k in cells}:
                bad.append(f"{name}: sizes differ from the source's")
        else:
            want = {
                ("runs", run, "variants", v): s
                for run, b in src["runs"].items()
                for v, s in b["variants"].items()
            }
            if set(want) != set(cells):
                bad.append(f"{name}: variants differ from the source's")
            for path, c in cells.items():
                if path in want and any(c["draw"][f] != want[path][f] for f in MECH_FIELDS):
                    bad.append(f"{name}: {'/'.join(path)} is not this draw")
    return bad


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("name", nargs="*", choices=[*sorted(SOURCES), []], default=[])
    ap.add_argument("--check", action="store_true", help="run nothing; check the stored files")
    args = ap.parse_args(argv)
    if args.check:
        bad = check()
        if bad:
            sys.exit("\n".join(bad))
        n = len(list(OUT.glob("*.json")))
        print(f"floor rows of summaries: {n} files agree with their sources")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name in args.name or sorted(SOURCES):
        doc = build(name)
        dst = OUT / f"{name}.json"
        dst.write_text(json.dumps(doc, indent=1) + "\n")
        print(f"wrote {dst.relative_to(ROOT)}: {doc['draw_check']['cells']} cells", flush=True)


if __name__ == "__main__":
    main()
