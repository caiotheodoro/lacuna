#!/usr/bin/env python3
"""The canary arm's floor draw under other OpenBLAS kernels (D169).

`scripts/floor_rows_canary.py` drew `trust_trace`, `union_count` and `union_bound` on the
canary arm's own draws of the cheaper-checks battery on one machine, whose numpy dispatched
to one OpenBLAS kernel, and D167 left a second machine untried. A second machine is not to
hand; the kernel is the part of one that numpy lets a process choose (`OPENBLAS_CORETYPE`),
and it is the part that moved a fit before (D121, D140).

This runs `floor_rows_canary.run_cell`, unedited, in a child process per kernel, and
compares what it gives with the stored files and the battery's artifact:

- `floor`, without the refit, on every canary cell of both sets: the three floor rows of
  every variant against `artifacts/floor/canary/<set>.json`, and the blocks that identify
  the draw (the plain world's unfitted blocks, each variant's two canary blocks, the mean
  true count and union) against the battery's artifact. Nothing is fitted;
- `refit`, on the cells named with `--refit-cells`: the same, and `ll_bic@canary_world`
  fitted on each variant's draw against the block the stored file keeps (the stored
  kernel's refit) and against the battery's block where it has one, field by field, and
  whether `floor_rows_canary.match` would refuse the cell under that kernel.

Each cell of each kernel is one file under `--raw`, so a run that stops is taken up where
it stopped. The raw files are not committed; the record names what was run and what was
not. Nothing stored is rewritten. Post hoc.

Usage:
  uv run python scripts/floor_rows_canary_kernels.py run --raw DIR --kernels Nehalem,Zen
  uv run python scripts/floor_rows_canary_kernels.py run --raw DIR --kernels Nehalem \\
      --no-floor --refit-cells main:per_record_k1,main:coupled_rho100
  uv run python scripts/floor_rows_canary_kernels.py build --raw DIR   # write the record
  uv run python scripts/floor_rows_canary_kernels.py --check           # run nothing
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import floor_rows_canary as frc  # noqa: E402

from lacuna.floor import FLOOR  # noqa: E402

OUT = frc.OUT / "kernels.json"
DECISION = "D169"
LL = frc.LL
MODES = ("floor", "refit")  # without the fit, with it


def stored(which: str) -> tuple[dict, dict]:
    """The stored canary floor of a set and the battery's artifact it shadows."""
    rel = frc.SOURCES[which]
    return (
        json.loads((frc.OUT / Path(rel).name).read_text()),
        json.loads((frc.ART / rel).read_text()),
    )


def seeds_of(src: dict) -> int:
    return src["seeds"][1] - src["seeds"][0] + 1


def raw_path(raw: Path, kernel: str, mode: str, which: str, name: str) -> Path:
    return raw / kernel / mode / which / f"{name.replace('/', '__')}.json"


def _one(args: tuple) -> str:
    which, name, seeds, refit, dst = args
    from thin_episodes import numerics

    r = frc.run_cell((which, name, seeds, refit))
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(f"{dst}.tmp")
    tmp.write_text(json.dumps({"numerics": numerics(), "refit": refit, **r}, indent=1) + "\n")
    tmp.replace(dst)
    return name


def worker(raw: Path, kernel: str, mode: str, cells: list[tuple[str, str]], processes: int) -> None:
    """In the child, whose environment already names the kernel: the cells not yet there."""
    from thin_episodes import blas_kernel

    print(f"{kernel}/{mode}: numpy reports the kernel {blas_kernel()}", flush=True)
    todo = []
    for which, name in cells:
        dst = raw_path(raw, kernel, mode, which, name)
        if not dst.exists():
            src = json.loads((frc.ART / frc.SOURCES[which]).read_text())
            todo.append((which, name, seeds_of(src), mode == "refit", str(dst)))
    with Pool(processes) as pool:
        for name in pool.imap_unordered(_one, todo, chunksize=1):
            print(f"{kernel}/{mode}: {name}", flush=True)


def parse_cells(text: str) -> list[tuple[str, str]]:
    out = []
    for item in filter(None, text.split(",")):
        which, name = item.split(":")
        assert name in {c.name for c in frc.canary_cells(which)}, item
        out.append((which, name))
    return out


def all_cells() -> list[tuple[str, str]]:
    return [(w, c.name) for w in sorted(frc.SOURCES) for c in frc.canary_cells(w)]


def run(
    raw: Path, kernels: list[str], refit_cells: list[tuple[str, str]], processes: int, floor: bool
) -> None:
    for kernel in kernels:
        for mode, cells in (("floor", all_cells() if floor else []), ("refit", refit_cells)):
            if not cells:
                continue
            env = {**os.environ, "OPENBLAS_CORETYPE": kernel}
            cmd = [sys.executable, __file__, "worker", "--raw", str(raw), "--kernel", kernel]
            cmd += ["--mode", mode, "--cells", ",".join(f"{w}:{n}" for w, n in cells)]
            subprocess.run([*cmd, "--processes", str(processes)], env=env, check=True)


def diff(a: dict, b: dict) -> dict:
    """Fields of two summary blocks that differ: {field: [a, b]}."""
    return {k: [a.get(k), b.get(k)] for k in sorted({*a, *b}) if a.get(k) != b.get(k)}


def compare(which: str, name: str, got: dict, doc: dict, src: dict) -> dict:
    """One cell under one kernel against the stored floor and the battery's artifact."""
    cell = next(c for c in frc.canary_cells(which) if c.name == name)
    refit = got["refit"]
    out: dict = {
        "variant_draws": 0,
        "floor_rows": 0,
        "floor_rows_differ": [],
        "draw_blocks": 0,
        "draw_blocks_differ": [],
    }
    if refit:
        out |= {
            "refits": 0,
            "refit_differs_from_the_stored_refit": {},
            "refit_differs_from_the_battery": {},
            "refused_by_floor_rows_canary": [],
        }
    for lk in frc.bb.LINKAGES:
        g = got["linkage"][lk]
        s = src["cells"][name]["linkage"][lk]
        est = s["estimators"]
        rows = doc["rows"][name]["linkage"][lk]
        for f in ("mean_n_true", "mean_union"):
            out["draw_blocks"] += 1
            if g[f] != s[f]:
                out["draw_blocks_differ"].append(f"{lk}/plain/{f}")
        for k, block in g["plain"].items():
            out["draw_blocks"] += 1
            if est.get(k) != block:
                out["draw_blocks_differ"].append(f"{lk}/plain/{k}")
        assert list(g["variants"]) == list(rows) == list(cell.canary_variants)
        for v, d in g["variants"].items():
            at = f"{lk}/{v}"
            out["variant_draws"] += 1
            for f in FLOOR:
                out["floor_rows"] += 1
                if d["floor"][f] != rows[v][f]:
                    out["floor_rows_differ"].append(f"{at}/{f}")
            out["draw_blocks"] += 1
            if d["mean_union"] != rows[v]["draw"]["mean_union"]:
                out["draw_blocks_differ"].append(f"{at}/mean_union")
            for k, block in d["canary"].items():
                out["draw_blocks"] += 1
                if est.get(k) != block:
                    out["draw_blocks_differ"].append(f"{at}/{k}")
            if refit:
                out["refits"] += 1
                d1 = diff(rows[v][LL]["block"], d[LL])
                if d1:
                    out["refit_differs_from_the_stored_refit"][at] = d1
                if v == list(cell.canary_variants)[-1]:
                    d2 = diff(est[LL], d[LL])
                    if d2:
                        out["refit_differs_from_the_battery"][at] = d2
        if refit:
            _, bad = frc.match(cell, g, s, True)
            out["refused_by_floor_rows_canary"] += [f"{lk}: {b}" for b in bad]
    return out


def build(raw: Path) -> dict:
    stored_docs = {w: stored(w) for w in sorted(frc.SOURCES)}
    kernels: dict = {}
    for kdir in sorted(p for p in raw.iterdir() if p.is_dir()):
        k: dict = {}
        for mode in MODES:
            cells: dict = {}
            numerics = []
            for which, name in all_cells():
                p = raw_path(raw, kdir.name, mode, which, name)
                if not p.exists():
                    continue
                got = json.loads(p.read_text())
                assert got["refit"] == (mode == "refit") and got["name"] == name
                if got["numerics"] not in numerics:
                    numerics.append(got["numerics"])
                cells[f"{which}:{name}"] = compare(which, name, got, *stored_docs[which])
            if not cells:
                continue
            assert len(numerics) == 1, f"{kdir.name}/{mode}: cells of more than one runtime"
            sums = (
                "variant_draws",
                "floor_rows",
                "draw_blocks",
                *(("refits",) * (mode == "refit")),
            )
            k[mode] = {
                "numerics": numerics[0],
                "cells_run": len(cells),
                "cells_not_run": sorted(
                    f"{w}:{n}" for w, n in all_cells() if f"{w}:{n}" not in cells
                ),
                **{f: sum(c[f] for c in cells.values()) for f in sums},
                "floor_rows_differ": sum(len(c["floor_rows_differ"]) for c in cells.values()),
                "draw_blocks_differ": sum(len(c["draw_blocks_differ"]) for c in cells.values()),
            }
            if mode == "refit":
                k[mode]["cells_whose_refit_differs_from_the_stored_refit"] = sorted(
                    n for n, c in cells.items() if c["refit_differs_from_the_stored_refit"]
                )
                k[mode]["cells_floor_rows_canary_would_refuse"] = sorted(
                    n for n, c in cells.items() if c["refused_by_floor_rows_canary"]
                )
            k[mode]["cells"] = cells
        if k:
            kernels[kdir.name] = k
    return {
        "_": "scripts/floor_rows_canary.py's run_cell under other OpenBLAS kernels "
        "(OPENBLAS_CORETYPE in a child process), against the stored canary floor and the "
        "battery's artifact (scripts/floor_rows_canary_kernels.py). `floor`: nothing fitted, "
        "the three floor rows of every variant and the blocks that identify the draw. "
        "`refit`: the same with ll_bic@canary_world fitted on each variant's draw, for the "
        "cells run; a differing field is [stored, this kernel]. One machine; a kernel is not "
        "a second machine. Cells not run are listed. Post hoc.",
        "decision": DECISION,
        "post_hoc": True,
        "stored": {
            w: {
                "file": f"artifacts/floor/canary/{Path(frc.SOURCES[w]).name}",
                "sha256": frc.sha256(frc.OUT / Path(frc.SOURCES[w]).name),
                "source": f"artifacts/{frc.SOURCES[w]}",
                "source_sha256": frc.sha256(frc.ART / frc.SOURCES[w]),
                "numerics": stored_docs[w][0]["numerics"],
            }
            for w in sorted(frc.SOURCES)
        },
        "solver_sensitive_cells_of_the_draw": sorted(frc.SOLVER_SENSITIVE),
        "kernels": kernels,
    }


def check() -> list[str]:
    """The record against the files it compared with, without running anything."""
    if not OUT.exists():
        return [f"{OUT.relative_to(ROOT)} is missing"]
    doc = json.loads(OUT.read_text())
    bad = []
    for s in doc["stored"].values():
        if s["sha256"] != frc.sha256(ROOT / s["file"]):
            bad.append(f"{s['file']} changed since the kernels were compared with it")
        if s["source_sha256"] != frc.sha256(ROOT / s["source"]):
            bad.append(f"{s['source']} changed since the kernels were compared with it")
    known = {f"{w}:{n}" for w, n in all_cells()}
    for name, k in doc["kernels"].items():
        for mode, m in k.items():
            if set(m["cells"]) | set(m["cells_not_run"]) != known:
                bad.append(f"{name}/{mode}: the cells run and not run are not the canary cells")
            if set(m["cells"]) & set(m["cells_not_run"]) or m["cells_run"] != len(m["cells"]):
                bad.append(f"{name}/{mode}: cells_run")
            if m["numerics"]["blas_kernel"] != name:
                bad.append(f"{name}/{mode}: numpy reported {m['numerics']['blas_kernel']}")
            for f in ("variant_draws", "floor_rows", "draw_blocks"):
                if m[f] != sum(c[f] for c in m["cells"].values()):
                    bad.append(f"{name}/{mode}: {f} is not the sum of its cells")
            for f in ("floor_rows_differ", "draw_blocks_differ"):
                if m[f] != sum(len(c[f]) for c in m["cells"].values()):
                    bad.append(f"{name}/{mode}: {f} is not the count of its cells")
    return bad


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("what", nargs="?", choices=["run", "build", "worker"])
    ap.add_argument("--check", action="store_true", help="run nothing; check the record")
    ap.add_argument("--raw", default=None, help="directory of the per-cell files; not committed")
    ap.add_argument("--kernels", default="", help="comma-separated OPENBLAS_CORETYPE names")
    ap.add_argument("--refit-cells", default="", help="set:cell, comma-separated; `all` for all")
    ap.add_argument("--no-floor", action="store_true", help="run: the refit cells only")
    ap.add_argument("--out", default=None, help="the record; default artifacts/floor/canary")
    ap.add_argument("--processes", type=int, default=4)
    ap.add_argument("--kernel", help=argparse.SUPPRESS)
    ap.add_argument("--mode", choices=MODES, help=argparse.SUPPRESS)
    ap.add_argument("--cells", default="", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.check:
        bad = check()
        if bad:
            sys.exit("\n".join(bad))
        doc = json.loads(OUT.read_text())
        print(f"canary floor under other kernels: {len(doc['kernels'])} kernels, record agrees")
        return
    if not args.what or not args.raw:
        ap.error("give run or build, and --raw")
    raw = Path(args.raw)
    if args.what == "worker":
        worker(raw, args.kernel, args.mode, parse_cells(args.cells), args.processes)
    elif args.what == "run":
        cells = all_cells() if args.refit_cells == "all" else parse_cells(args.refit_cells)
        kernels = [k for k in args.kernels.split(",") if k]
        run(raw, kernels, cells, args.processes, not args.no_floor)
    else:
        doc = build(raw)
        dst = Path(args.out) if args.out else OUT
        dst.write_text(json.dumps(doc, indent=1) + "\n")
        print(f"wrote {dst}: {len(doc['kernels'])} kernels")


if __name__ == "__main__":
    main()
