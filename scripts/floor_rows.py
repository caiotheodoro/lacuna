#!/usr/bin/env python3
"""The floor on the draws of a robustness battery that did not store it (D144).

A battery under `scripts/` thins recorded episodes with seeded loss, runs the methods
under test on each thinned table and stores one summary per method. Twelve of them stored
no floor row. This runs each battery's own code again over the same seeds with the
methods replaced by a stand-in that fits nothing and records `trust_trace`,
`union_count` and `union_bound` of the table it is handed, and writes the floor's
summaries, cell for cell, to `artifacts/floor/rows/<battery>.json`.

Why this is the battery's draw and not a new one:

- A battery's random stream is consumed by the episode resample and the thinner only.
  No method is handed the generator, so replacing the methods moves no draw
  (`tests/test_floor_rows.py` checks the rows' `n` and `union` against the real methods').
- Every stored summary carries `reps` and `hidden` (the mean of N minus the union over
  the cell's replicates), which are properties of the draw and not of the method. Each
  cell written here is checked against both, for every method block the stored artifact
  has at that cell. A cell that does not match is not written and the script fails.

Nothing here refits a method, and no stored artifact is rewritten: the battery writes to
a scratch directory and only the floor rows are kept. The rows are post hoc.

Usage:
  uv run python scripts/floor_rows.py                  # every battery
  uv run python scripts/floor_rows.py burst-loss       # one
  uv run python scripts/floor_rows.py --check          # stored files against their sources
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import multiprocessing
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import replay  # noqa: E402

from lacuna.estimators import Estimate, baselines  # noqa: E402
from lacuna.floor import FLOOR  # noqa: E402
from lacuna.histories import observed_total  # noqa: E402

ART = ROOT / "artifacts"
OUT = ART / "floor" / "rows"
DECISION = "D144"
FLOOR_FN = {
    "trust_trace": baselines.trust_trace,
    "union_count": baselines.union_count,
    "union_bound": baselines.union_bound,
}
assert tuple(FLOOR_FN) == FLOOR
_FLOOR, _DRAW = "__floor__", "__draw__"
DRAW_FIELDS = ("reps", "hidden")

# battery -> (module under scripts/, artifact under artifacts/, argv given the scratch dir)
BATTERIES: dict[str, tuple[str, str, object]] = {
    "burst-loss": ("burst_loss", "robustness/burst-loss.json", None),
    "episode-dispersion": ("episode_dispersion", "robustness/episode-dispersion.json", None),
    "falsegap-battery": ("falsegap_battery", "robustness/falsegap-battery.json", None),
    "final-controls": ("final_controls", "robustness/final-controls.json", None),
    "interval-comparison": ("interval_comparison", "robustness/interval-comparison.json", None),
    "linkage-arms": ("linkage_arms", "robustness/linkage-arms.json", None),
    "mnar-dose": ("mnar_dose", "robustness/mnar-dose.json", None),
    "new-loss": ("new_loss_battery", "robustness/new-loss.json", "root"),
    "overdispersion": ("overdispersion", "robustness/overdispersion.json", None),
    "precision": ("precision", "robustness/precision.json", None),
    "session-and-phase": ("session_and_phase", "robustness/session-and-phase.json", None),
    "transfer-precision": ("transfer_robustness", "robustness/transfer-precision.json", "dir"),
}


# --- the stand-in ---------------------------------------------------------------


def stand_in(t3, *_args, **_kw) -> Estimate:
    """What every method is replaced by. It reads the pooled three-witness table, as the
    floor does everywhere else (lacuna.thinning.estimate_all), and fits nothing. `pairs`
    and `phi` are the two details a battery reads off a method; they are empty here and
    whatever a battery derives from them is not kept."""
    n = observed_total(t3)
    return Estimate(
        "floor_stand_in",
        n,
        math.nan,
        n,
        math.inf,
        {"pairs": [], "phi": 1.0, _FLOOR: {f: fn(t3) for f, fn in FLOOR_FN.items()}},
    )


_summarise = replay.summarise


def shadow_summarise(rows: list[dict], name: str) -> dict:
    """The battery's summary of the stand-in, carrying the floor's summaries over the same
    rows and the two fields that identify the draw."""
    out = _summarise(rows, name)
    frows = [{"n": r["n"], "union": r["union"], **r[name].detail[_FLOOR]} for r in rows]
    return {
        **out,
        _DRAW: {k: out[k] for k in DRAW_FIELDS},
        _FLOOR: {f: _summarise(frows, f) for f in FLOOR},
    }


def shadow(battery: str, scratch: Path) -> dict:
    """Run one battery with the stand-in and return what it wrote, read back."""
    module, artifact, how = BATTERIES[battery]
    # The batteries map their cells over a Pool. Its workers have to inherit the stand-in,
    # which only a forked worker does; a worker that imported the battery afresh would fit
    # the real methods, and its blocks would carry no floor (no cell is found, the cell count
    # differs from the source's, and `build` exits without writing: never a pass).
    if multiprocessing.get_start_method(allow_none=True) != "fork":
        multiprocessing.set_start_method("fork", force=True)
    mod = importlib.import_module(module)
    real = dict(replay.ESTIMATORS)
    patched = []
    try:
        for k in replay.ESTIMATORS:
            replay.ESTIMATORS[k] = stand_in
        for m in list(sys.modules.values()):
            if getattr(m, "summarise", None) is _summarise:
                m.summarise = shadow_summarise
                patched.append(m)
        name = Path(artifact).name
        if how == "root":  # no --out: the battery writes under its own ROOT
            (scratch / "artifacts" / "robustness").mkdir(parents=True)
            keep, argv = mod.ROOT, sys.argv
            mod.ROOT, sys.argv = scratch, [module]
            try:
                mod.main()
            finally:
                mod.ROOT, sys.argv = keep, argv
            written = scratch / "artifacts" / "robustness" / name
        elif how == "dir":
            keep = mod.OUT
            try:
                mod.main(["precision", "--out-dir", str(scratch)])
            finally:
                mod.OUT = keep
            written = scratch / name
        else:
            written = scratch / name
            mod.main(["--out", str(written)])
    finally:
        replay.ESTIMATORS.update(real)
        for m in patched:
            m.summarise = _summarise
    return json.loads(written.read_text())


# --- from the battery's output to floor rows, checked against the stored artifact -----


def _is_block(v: object) -> bool:
    return isinstance(v, dict) and _FLOOR in v


def _scalar(v: object) -> bool:
    return v is None or isinstance(v, (str, int, float, bool))


def mirror(sh: object, src: object, path: str, log: dict) -> object:
    """The battery's output with each cell's method blocks replaced by the floor's.

    A cell is a dict holding method blocks. It is kept only if every method block the
    stored artifact has there agrees on `reps` and `hidden`. Outside a cell, a value is
    kept only where it equals the stored artifact's, so the file says nothing the stored
    run did not."""
    if isinstance(sh, dict):
        blocks = {k: v for k, v in sh.items() if _is_block(v)}
        if blocks:
            first = next(iter(blocks.values()))
            assert all(
                b[_FLOOR] == first[_FLOOR] and b[_DRAW] == first[_DRAW] for b in blocks.values()
            ), f"{path}: the methods of one cell were handed different tables"
            stored = {
                k: src[k]
                for k in blocks
                if isinstance(src, dict)
                and isinstance(src.get(k), dict)
                and all(f in src[k] for f in DRAW_FIELDS)
            }
            bad = [
                k for k, s in stored.items() if any(s[f] != first[_DRAW][f] for f in DRAW_FIELDS)
            ]
            if not stored or bad:
                log["mismatch"].append(
                    {
                        "cell": path,
                        "draw_here": first[_DRAW],
                        "stored": {k: {f: stored[k][f] for f in DRAW_FIELDS} for k in bad}
                        or "no method block",
                    }
                )
                return None
            log["cells"] += 1
            log["blocks_checked"] += len(stored)
            out = {
                k: v
                for k, v in sh.items()
                if _scalar(v) and isinstance(src, dict) and k in src and src[k] == v
            }
            out.update(first[_FLOOR])
            out["draw"] = {**first[_DRAW], "stored_method_blocks_matched": sorted(stored)}
            return out
        out = {}
        for k, v in sh.items():
            s = src.get(k) if isinstance(src, dict) else None
            if isinstance(v, dict):
                got = mirror(v, s, f"{path}/{k}", log)
                if got:
                    out[k] = got
            elif v == s:
                out[k] = v
            else:
                log["not_kept"].append(f"{path}/{k}")
        return out
    return sh if sh == src else None


def count_cells(obj: object) -> int:
    """Cells of a stored artifact: dicts holding a method summary with the draw's fields."""
    if not isinstance(obj, dict):
        return 0
    if any(isinstance(v, dict) and all(f in v for f in DRAW_FIELDS) for v in obj.values()):
        return 1
    return sum(count_cells(v) for v in obj.values())


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(battery: str) -> dict:
    from thin_episodes import numerics

    module, artifact, _ = BATTERIES[battery]
    src_path = ART / artifact
    src = json.loads(src_path.read_text())
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".floor-rows-") as tmp:
        sh = shadow(battery, Path(tmp))
    log = {"cells": 0, "blocks_checked": 0, "mismatch": [], "not_kept": []}
    rows = mirror(sh, src, "", log)
    if log["mismatch"]:
        sys.exit(
            f"{battery}: {len(log['mismatch'])} cells are not the stored draw; nothing "
            f"written.\n{json.dumps(log['mismatch'][:5], indent=1)}"
        )
    stored_cells = count_cells(src)
    if log["cells"] != stored_cells:
        sys.exit(f"{battery}: {log['cells']} cells here, {stored_cells} in {artifact}")
    return {
        "_": "trust_trace, union_count and union_bound on the draws of a battery that stored "
        "only its methods: the battery's own code over its own seeds, the methods replaced "
        "by a stand-in that fits nothing (scripts/floor_rows.py). Each cell matched every "
        "stored method block at that cell on `reps` and `hidden`. Post hoc.",
        "decision": DECISION,
        "post_hoc": True,
        "battery": f"scripts/{module}.py",
        "source": f"artifacts/{artifact}",
        "source_sha256": sha256(src_path),
        "draw_check": {
            "fields": list(DRAW_FIELDS),
            "cells": log["cells"],
            "cells_in_source": stored_cells,
            "stored_method_blocks_matched": log["blocks_checked"],
            "mismatched": 0,
        },
        "not_kept_because_it_depends_on_the_methods": sorted(log["not_kept"]),
        "numerics": numerics(),
        "rows": rows,
    }


def check() -> list[str]:
    """Stored floor rows against the artifacts they shadow, without running a battery:
    the source is the file that was hashed, and every cell's draw fields still equal the
    stored method blocks'."""
    bad = []
    for battery, (_, artifact, _) in BATTERIES.items():
        p = OUT / f"{battery}.json"
        if not p.exists():
            continue
        doc = json.loads(p.read_text())
        src_path = ART / artifact
        if doc["source_sha256"] != sha256(src_path):
            bad.append(f"{battery}: {artifact} changed since the floor rows were drawn")
            continue
        src = json.loads(src_path.read_text())
        n = 0
        for path, cell in cells(doc["rows"]):
            at = src
            for key in path:
                at = at[key]
            n += 1
            for k in cell["draw"]["stored_method_blocks_matched"]:
                if any(at[k][f] != cell["draw"][f] for f in DRAW_FIELDS):
                    bad.append(f"{battery}: {'/'.join(path)}: {k} is not this draw")
        if n != count_cells(src) or n != doc["draw_check"]["cells"]:
            bad.append(f"{battery}: {n} cells, {count_cells(src)} in {artifact}")
    return bad


def cells(obj: object, path: tuple[str, ...] = ()):
    """(path, cell) for every cell of a floor-rows file's `rows`."""
    if isinstance(obj, dict):
        if "draw" in obj and all(f in obj for f in FLOOR):
            yield path, obj
            return
        for k, v in obj.items():
            yield from cells(v, (*path, k))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("battery", nargs="*", choices=[*sorted(BATTERIES), []], default=[])
    ap.add_argument("--check", action="store_true", help="run nothing; check the stored files")
    args = ap.parse_args(argv)
    if args.check:
        bad = check()
        if bad:
            sys.exit("\n".join(bad))
        print(f"floor rows: {len(list(OUT.glob('*.json')))} files agree with their sources")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for battery in args.battery or sorted(BATTERIES):
        doc = build(battery)
        dst = OUT / f"{battery}.json"
        dst.write_text(json.dumps(doc, indent=1) + "\n")
        d = doc["draw_check"]
        print(
            f"wrote {dst.relative_to(ROOT)}: {d['cells']} cells, "
            f"{d['stored_method_blocks_matched']} stored method blocks matched",
            flush=True,
        )


if __name__ == "__main__":
    main()
