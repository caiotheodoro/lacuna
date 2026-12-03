#!/usr/bin/env python3
"""The floor on the draws of two transfer batteries whose blocks are keyed by linkage (D235).

`artifacts/robustness/transfer-density.json` and `artifacts/robustness/transfer-falsegap.json`
store the coverage of `ll_bic` under a way of matching records (`signature`, `oracle`,
`exact (oracle)`, `signature for <op> only`), and no floor row. The floor census knows a
method by the name of its key, so it listed these summaries and read none of them against
the floor (D224, "Not closed by this"). Their draws are seeded, so the floor of the same
replicates can be drawn again:

- **transfer-density.** `scripts/transfer_robustness.py` `density` is run as it is, with
  `ll_bic` replaced by the stand-in of `scripts/floor_rows.py`, which fits nothing. Its
  episodes are run again from their seeds. A cell is written only if every field of the
  cell that is not a method's (its size, its shares) equals the stored one and each
  linkage's `reps` and `hidden` equal the stored summary's.
- **transfer-falsegap.** `falsegap` is run as it is, with `best_bic` replaced by a stand-in
  that fits nothing. A variant is written only if its `reps`, `hidden`, `mean_union` and
  `mean_w1w2_overlap` equal the stored summary's: four properties of the draw and of the
  matching, not of the method.

One mismatch and no file is written. No stored artifact is rewritten: the battery's `write`
is replaced by one that keeps the result in memory. The rows are post hoc. They are read by
`scripts/floor_linkage.py`.

Usage:
  uv run python scripts/floor_rows_linkage.py                    # both
  uv run python scripts/floor_rows_linkage.py transfer-density
  uv run python scripts/floor_rows_linkage.py --check            # stored files, no run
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

from lacuna.floor import FLOOR  # noqa: E402
from lacuna.histories import observed_total  # noqa: E402

ART = fr.ART
OUT = ART / "floor" / "linkage"
DECISION = "D235"
SOURCES = {
    "transfer-density": "robustness/transfer-density.json",
    "transfer-falsegap": "robustness/transfer-falsegap.json",
}
DENSITY_LINKAGES = ("signature", "oracle")
DENSITY_FIELDS = fr.DRAW_FIELDS  # reps, hidden
FALSEGAP_FIELDS = ("reps", "hidden", "mean_union", "mean_w1w2_overlap")
_FLOOR, _DRAW = fr._FLOOR, fr._DRAW


def _run(command: str, patch) -> dict:
    """What `transfer_robustness.<command>` would have written, with `patch(tr)` applied
    for the length of the run and nothing written to artifacts/."""
    import transfer_robustness as tr

    kept: dict[str, dict] = {}
    real_write = tr.write
    tr.write = lambda name, out: kept.__setitem__(name, out)
    undo = patch(tr)
    try:
        getattr(tr, command)()
    finally:
        tr.write = real_write
        undo()
    return kept[command]


# --- density ------------------------------------------------------------------------


def _patch_density(tr):
    real_est, real_sum = replay.ESTIMATORS["ll_bic"], tr.summarise
    replay.ESTIMATORS["ll_bic"] = fr.stand_in
    tr.summarise = fr.shadow_summarise

    def undo():
        replay.ESTIMATORS["ll_bic"] = real_est
        tr.summarise = real_sum

    return undo


def build_density() -> dict:
    src = json.loads((ART / SOURCES["transfer-density"]).read_text())
    got = _run("density", _patch_density)
    bad = []
    outside = {k: v for k, v in src.items() if k != "cells"}
    if {k: v for k, v in got.items() if k != "cells"} != outside:
        bad.append({"what": "the fields outside `cells` differ"})
    if list(got["cells"]) != list(src["cells"]):
        bad.append({"what": "the cells differ", "here": list(got["cells"])})
    rows, n = {}, 0
    for name, cell in got["cells"].items():
        kept = src["cells"].get(name, {})
        fixed = {k: v for k, v in cell.items() if k not in DENSITY_LINKAGES}
        if fixed != {k: v for k, v in kept.items() if k not in DENSITY_LINKAGES}:
            bad.append({"cell": name, "what": "the cell's own fields differ", "here": fixed})
            continue
        rows[name] = {}
        for linkage in DENSITY_LINKAGES:
            draw = cell[linkage][_DRAW]
            diff = {
                f: [draw[f], kept[linkage][f]]
                for f in DENSITY_FIELDS
                if draw[f] != kept[linkage][f]
            }
            if diff:
                bad.append({"cell": f"{name}/{linkage}", "differs": diff})
            rows[name][linkage] = {**cell[linkage][_FLOOR], "draw": draw}
            n += 1
    if bad:
        sys.exit(
            f"transfer-density: {len(bad)} cells are not the stored draw; nothing written.\n"
            f"{json.dumps(bad[:5], indent=1)}"
        )
    return {
        "_": "trust_trace, union_count and union_bound on the replicates of "
        "artifacts/robustness/transfer-density.json: scripts/transfer_robustness.py `density` "
        "run as it is, its episodes run again from their seeds, `ll_bic` replaced by a "
        "stand-in that fits nothing (scripts/floor_rows_linkage.py). Every field of a cell "
        "that is not a method's equals the stored one, and each linkage matched its stored "
        "summary on reps and hidden. Post hoc.",
        "estimator_in_source": "ll_bic",
        "draw_check": {
            "fields": list(DENSITY_FIELDS),
            "cell_fields_equal": sorted(
                k for k in next(iter(src["cells"].values())) if k not in DENSITY_LINKAGES
            ),
            "cells": n,
            "cells_in_source": len(src["cells"]) * len(DENSITY_LINKAGES),
            "mismatched": 0,
        },
        "rows": {"cells": rows},
    }


# --- falsegap -----------------------------------------------------------------------


def floor_keyed_summary(rows: list, v: str) -> dict:
    """In the place of `transfer_robustness.keyed_summary`: the floor over the tables of
    variant `v`, and the four fields that identify its draw, computed as that function
    computes them."""
    flat = [
        {
            "n": r["n"],
            "union": observed_total(r[v][0]),
            **{f: fn(r[v][0]) for f, fn in fr.FLOOR_FN.items()},
        }
        for r in rows
    ]
    cell = {f: replay.summarise(flat, f) for f in FLOOR}
    draw = {
        "reps": len(flat),
        "hidden": cell["union_count"]["hidden"],
        "mean_union": round(float(np.mean([f["union"] for f in flat])), 2),
        "mean_w1w2_overlap": round(
            float(np.mean([r[v][0][0b011] + r[v][0][0b111] for r in rows])), 2
        ),
    }
    # `falsegap` prints two fields of what it is handed; they are the union count's here.
    return {**cell["union_count"], _FLOOR: cell, _DRAW: draw}


def _patch_falsegap(tr):
    real_bic, real_sum = tr.loglinear.best_bic, tr.keyed_summary
    tr.loglinear.best_bic = lambda _t: None  # nothing is fitted
    tr.keyed_summary = floor_keyed_summary

    def undo():
        tr.loglinear.best_bic = real_bic
        tr.keyed_summary = real_sum

    return undo


def build_falsegap() -> dict:
    src = json.loads((ART / SOURCES["transfer-falsegap"]).read_text())
    got = _run("falsegap", _patch_falsegap)
    bad = []
    if {k: v for k, v in got.items() if k != "runs"} != {
        k: v for k, v in src.items() if k != "runs"
    }:
        bad.append({"what": "the fields outside `runs` differ"})
    if list(got["runs"]) != list(src["runs"]):
        bad.append({"what": "the runs differ", "here": list(got["runs"])})
    rows, n = {}, 0
    for run, block in got["runs"].items():
        kept = src["runs"].get(run, {"variants": {}})
        if block["config"] != kept.get("config") or set(block["variants"]) != set(kept["variants"]):
            bad.append({"run": run, "what": "the configuration or the variants differ"})
            continue
        rows[run] = {"config": block["config"], "variants": {}}
        for v, s in block["variants"].items():
            diff = {
                f: [s[_DRAW][f], kept["variants"][v][f]]
                for f in FALSEGAP_FIELDS
                if s[_DRAW][f] != kept["variants"][v][f]
            }
            if diff:
                bad.append({"run": run, "variant": v, "differs": diff})
            rows[run]["variants"][v] = {**s[_FLOOR], "draw": s[_DRAW]}
            n += 1
    if bad:
        sys.exit(
            f"transfer-falsegap: {len(bad)} cells are not the stored draw; nothing written.\n"
            f"{json.dumps(bad[:5], indent=1)}"
        )
    return {
        "_": "trust_trace, union_count and union_bound on the replicates of "
        "artifacts/robustness/transfer-falsegap.json: scripts/transfer_robustness.py "
        "`falsegap` run as it is, `best_bic` replaced by a stand-in that fits nothing "
        "(scripts/floor_rows_linkage.py). Each variant matched its stored summary on reps, "
        "hidden, mean_union and mean_w1w2_overlap. Post hoc.",
        "estimator_in_source": "ll_bic",
        "draw_check": {
            "fields": list(FALSEGAP_FIELDS),
            "cells": n,
            "cells_in_source": sum(len(b["variants"]) for b in src["runs"].values()),
            "mismatched": 0,
        },
        "rows": {"runs": rows},
    }


BUILD = {"transfer-density": build_density, "transfer-falsegap": build_falsegap}


def build(name: str) -> dict:
    from thin_episodes import numerics

    doc = BUILD[name]()
    return {
        "_": doc["_"],
        "decision": DECISION,
        "post_hoc": True,
        "battery": "scripts/transfer_robustness.py",
        "source": f"artifacts/{SOURCES[name]}",
        "source_sha256": fr.sha256(ART / SOURCES[name]),
        "estimator_in_source": doc["estimator_in_source"],
        "draw_check": doc["draw_check"],
        "numerics": numerics(),
        "rows": doc["rows"],
    }


def stored_summaries(name: str, src: dict) -> dict[tuple[str, ...], dict]:
    """path of a cell in the rows file -> the stored summary it is the floor of."""
    if name == "transfer-density":
        return {
            ("cells", c, linkage): cell[linkage]
            for c, cell in src["cells"].items()
            for linkage in DENSITY_LINKAGES
        }
    return {
        ("runs", run, "variants", v): s
        for run, b in src["runs"].items()
        for v, s in b["variants"].items()
    }


def check() -> list[str]:
    """Stored files against their sources, without a run: both files exist, the source is
    the file that was hashed, the cells are the source's, and every cell's draw fields
    still equal the stored summary's."""
    bad = []
    for name, artifact in SOURCES.items():
        p = OUT / f"{name}.json"
        if not p.exists():
            bad.append(f"{name}: {p.relative_to(ROOT)} is missing")
            continue
        doc = json.loads(p.read_text())
        if doc["source"] != f"artifacts/{artifact}" or doc.get("post_hoc") is not True:
            bad.append(f"{name}: does not say it is a post hoc draw on {artifact}")
        if doc["source_sha256"] != fr.sha256(ART / artifact):
            bad.append(f"{name}: {artifact} changed since the floor rows were drawn")
            continue
        want = stored_summaries(name, json.loads((ART / artifact).read_text()))
        cells = dict(fr.cells(doc["rows"]))
        check_ = doc["draw_check"]
        if not (len(cells) == check_["cells"] == check_["cells_in_source"]) or check_["mismatched"]:
            bad.append(f"{name}: {len(cells)} cells, {check_}")
        if set(want) != set(cells):
            bad.append(f"{name}: cells differ from the source's")
        for path, c in cells.items():
            if path in want and any(c["draw"][f] != want[path][f] for f in check_["fields"]):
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
        print(f"floor rows of linkage-keyed blocks: {len(SOURCES)} files agree with their sources")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name in args.name or sorted(SOURCES):
        doc = build(name)
        dst = OUT / f"{name}.json"
        dst.write_text(json.dumps(doc, indent=1) + "\n")
        print(f"wrote {dst.relative_to(ROOT)}: {doc['draw_check']['cells']} cells", flush=True)


if __name__ == "__main__":
    main()
