#!/usr/bin/env python3
"""The floor report: capture, noncoverage, and every method read against the floor.

Writes artifacts/floor/report.json and docs/FLOOR-REPORT.md. Nothing here is a new
estimate of N. It has six parts, each from artifacts already in the tree or from the
simulator's own seeded tables:

1. `sim_capture`: the tables of artifacts/sim_coverage.json drawn again (same seed,
   same streams), with the true cell 0 kept, so what each witness and the union missed
   is a count and not an inference. The redraw is checked against the artifact: the mean
   hidden count has to equal minus `union_count`'s stored bias.
2. `episode_capture`: the same reading of every recorded episode pool before any loss
   is applied, against the kernel's ledger (oracle linkage).
3. `comparisons`: every block of estimator summaries that carries the floor, read
   against `union_bound` and `union_count` (lacuna.floor.compare_to_floor).
4. `census`: every block of estimator summaries in artifacts/, and whether the floor
   rows are in it. A block without them is listed, not skipped.
5. `paper_tables`: every table scripts/paper_tables.py writes, whether it reports a
   method, which floor rows it prints, and whether its source artifacts hold the rest.
6. `debt`: each table that leaves a floor row out, which document reads it, what its
   sources hold, and the class of reason the row is not there (docs/DECISIONS.md D135).

The verdicts are post hoc readings (docs/DECISIONS.md D125).

Usage:
  uv run python scripts/floor_report.py            # rewrite both files
  uv run python scripts/floor_report.py --check    # fail if either would change
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import sys
from pathlib import Path

import numpy as np

from lacuna import floor
from lacuna.coverage import label, witness_sets
from lacuna.envs.kernel import LedgerEntry
from lacuna.histories import keep_witnesses
from lacuna.linkage import oracle_table
from lacuna.sim import SCENARIOS
from lacuna.witnesses import Record

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
OUT_JSON = ART / "floor" / "report.json"
OUT_MD = ROOT / "docs" / "FLOOR-REPORT.md"
TABLES = ROOT / "paper" / "tables"
PAPER_TABLES = ROOT / "scripts" / "paper_tables.py"
PAPER = ROOT / "paper"
BUILT = "lacuna-v1.tex"  # the one paper `make paper` builds; the rest are archived drafts
DEBT = ROOT / "tests" / "floor_debt.json"
FLOOR_ROWS = ART / "floor" / "rows"  # written by scripts/floor_rows.py (D144)

# A summary is an estimator's only if its key reads as one of these. The last line of
# names was added by D224: `tier_bic` (a repair the README quotes) and the intervals of
# artifacts/robustness/two-list-alt-intervals.json had a coverage beside the floor and
# were counted as nothing, so their verdicts were in no tally.
ESTIMATOR = re.compile(
    r"^(trust_trace|auditor_count|union_|ll_|lc($|_|@)|anchor_|chapman|strat_|seq_gap|canary"
    r"|tier_bic|profile|hyper_|bayes_)"
)
# A key that holds a coverage and is not read as an estimator's is one of these, with the
# reason the census gives for leaving it out. A key that is neither fails
# tests/test_floor.py: a new name cannot leave the census by being unknown to it (D224).
NOT_READ = (
    (
        re.compile(r"^(signature|callid|oracle|exact)\b"),
        "linkage",
        "keyed by how the records were matched, not by estimator; the estimator is named "
        "by the artifact, and the block stores no floor row. Each is read against the floor of "
        "its own draw in docs/FLOOR-LINKAGE.md (D235)",
    ),
    (
        re.compile(r"^[A-Z]\d[a-z]?$"),
        "registered test",
        "the record of one registered test of study 4; its estimator and cell are fields "
        "of the record",
    ),
    (
        re.compile(r"^\d+(\.\d+)?$"),
        "assumed odds ratio",
        "a bound at an assumed odds ratio (study 5, D118), keyed by the ratio",
    ),
    (
        re.compile(r"^first_list_count$"),
        "count",
        "the first list's count in study 5's record, set beside the floor; a count with no "
        "interval (D209)",
    ),
)
UNCLASSIFIED = "not classified"
# The same names as LaTeX prints them (\texttt{ll\_bic}); floor names are matched apart.
# `ll\_` is not matched inside a longer word: `full\_mid` is a loss configuration's name.
TEX_METHOD = re.compile(
    r"((?<![a-z])ll\\_|lc\\_gated|\\texttt\{lc\}|anchor\\_|chapman|strat\\_|seq\\_gap)"
)
TEX_FLOOR = {n: n.replace("_", "\\_") for n in floor.FLOOR}
# Detailed in the markdown; the JSON holds every artifact.
SHOWN = ("sim_coverage.json", "thinning/confirm.json", "thinning/transfer.json")
SKIP_DIRS = ("episodes", "rig", "rig-spikes", "floor")


def _blocks(obj: object) -> list[tuple[str, dict]]:
    out = []
    for path, block in floor.floor_cells(obj):
        # A coverage cell is one share. A block that keys an estimator to a nested
        # analysis of its coverage (parts of study5-estimator-sensitivity.json, D126) is
        # not an estimator table; that file's blocks with plain shares are still read.
        rows = {
            k: v
            for k, v in block.items()
            if ESTIMATOR.match(k)
            and isinstance(v, dict)  # a number under such a name is no summary
            and "coverage" in v
            and isinstance(v["coverage"], (int, float))
            and not isinstance(v["coverage"], bool)
        }
        if rows:
            out.append((path, rows))
    return out


def _has_coverage(v: object) -> bool:
    return (
        isinstance(v, dict)
        and isinstance(v.get("coverage"), (int, float))
        and not isinstance(v.get("coverage"), bool)
    )


def not_read() -> dict:
    """Every key of a block of summaries that holds a coverage and that the census does not
    read as an estimator's, by artifact and by the reason in NOT_READ. The census counts
    by name, so this is what it cannot see; it is listed and not counted."""
    out: dict[str, dict] = {}
    for p in artifacts():
        rel = p.relative_to(ART).as_posix()
        try:
            doc = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        for _path, block in floor.floor_cells(doc):
            for key, v in block.items():
                if not _has_coverage(v) or ESTIMATOR.match(key):
                    continue
                kind = next((k for rx, k, _why in NOT_READ if rx.match(key)), UNCLASSIFIED)
                row = out.setdefault(rel, {}).setdefault(kind, {"summaries": 0, "keys": []})
                row["summaries"] += 1
                if key not in row["keys"]:
                    row["keys"].append(key)
    for kinds in out.values():
        for row in kinds.values():
            row["keys"].sort()
    return out


# --- 1. simulator capture -------------------------------------------------------


def sim_capture() -> dict:
    src = json.loads((ART / "sim_coverage.json").read_text())
    reps, seed = src["reps"], src["seed"]
    out = {}
    for i, name in enumerate(SCENARIOS):  # sweep's order: the stream is keyed on it
        if name not in src["scenarios"]:
            continue
        s = SCENARIOS[name]
        rng = np.random.default_rng([seed, i])  # coverage.sweep's stream for this scenario
        full = [s.sample(rng) for _ in range(reps)]
        sets = {}
        for keep in witness_sets(s):
            tables = []
            for t in full:
                sub = keep_witnesses(t, keep)
                sub[0] = int(t.sum()) - int(sub.sum())  # the truth, kept for this report only
                tables.append(sub)
            d = floor.mean_capture(tables)
            stored = src["scenarios"][name]["estimators"][f"union_count@{label(keep)}"]
            d["union_count_bias_in_artifact"] = stored["bias"]
            d["redraw_matches_artifact"] = bool(
                round(-d["mean_unseen_by_all"], 2) == stored["bias"]
            )
            sets[label(keep)] = d
        out[name] = {"level": s.level, "sets": sets}
    return {"source": "artifacts/sim_coverage.json", "reps": reps, "seed": seed, "scenarios": out}


# --- 2. recorded episodes -------------------------------------------------------


def episode_capture() -> dict:
    out = {}
    for path in sorted((ART / "episodes").glob("*/episodes.jsonl")):
        total = np.zeros(16, dtype=np.int64)
        episodes = with_unseen3 = 0
        for line in path.open():
            e = json.loads(line)
            ledger = [LedgerEntry(**x) for x in e["ledger"]]
            t, _ = oracle_table(ledger, [Record(**r) for r in e["records"]], 4)
            total += t
            episodes += 1
            three = keep_witnesses(t, (0, 1, 2))
            with_unseen3 += int(t.sum()) > int(three.sum())
        if not episodes:
            continue
        three = keep_witnesses(total, (0, 1, 2))
        three[0] = int(total.sum()) - int(three.sum())
        out[path.parent.name] = {
            "source": f"artifacts/episodes/{path.parent.name}/episodes.jsonl",
            "episodes": episodes,
            "episodes_with_an_action_unseen_by_w1w2w3": with_unseen3,
            "trace+proxy+env": floor.capture_diagnostics(three, truth_known=True),
            "trace+proxy+env+auditor": floor.capture_diagnostics(total, truth_known=True),
        }
    return {
        "note": "pooled over episodes, oracle linkage, no loss applied; W4 matched by "
        "signature (lacuna.linkage.oracle_table)",
        "runs": out,
    }


# --- 3 and 4. comparisons and census --------------------------------------------


def artifacts() -> list[Path]:
    return [
        p
        for p in sorted(ART.rglob("*.json"))
        if p.relative_to(ART).parts[0] not in SKIP_DIRS and "/host/" not in p.as_posix()
    ]


def census_and_comparisons() -> tuple[dict, dict]:
    census, comparisons = {}, {}
    for p in artifacts():
        rel = p.relative_to(ART).as_posix()
        try:
            doc = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        blocks = _blocks(doc)
        if not blocks:
            continue
        # A battery that stored no floor row may have had its floor drawn again on the
        # same replicates (scripts/floor_rows.py, D144). Those rows are read beside the
        # stored methods of the same cell, and the census says where they came from.
        drawn = drawn_floor(rel)
        from_rows = 0
        if drawn:
            merged = []
            for path, rows in blocks:
                # scripts/floor_rows_bypass.py keys a cell where the stored artifact keeps
                # its summaries one level down, under `estimators`.
                extra = drawn.get(path) or drawn.get(path.removesuffix("/estimators"))
                missing = floor.missing_floor(rows)
                if extra and missing:
                    # A floor row the artifact does store is the stored one.
                    rows = {**{n: extra[n] for n in missing}, **rows}
                    from_rows += 1
                merged.append((path, rows))
            blocks = merged
        nominal = doc.get("nominal", 0.95) if isinstance(doc, dict) else 0.95
        full, partial, none = 0, 0, 0
        partial_rows: set[str] = set()
        cells = {}
        for path, rows in blocks:
            for ws, sub in floor.split_sets(rows).items():
                gone = floor.missing_floor(sub)
                if not gone:
                    full += 1
                    cells[f"{path}@{ws}" if ws else path] = floor.compare_to_floor(sub, nominal)
                elif len(gone) < len(floor.FLOOR):
                    partial += 1
                    partial_rows.update(set(floor.FLOOR) - set(gone))
                else:
                    none += 1
        census[rel] = {
            "blocks": full + partial + none,
            "with_floor": full,
            "with_part_of_floor": partial,
            "part_present": sorted(partial_rows),
            "without_floor": none,
        }
        if drawn:
            census[rel]["floor_drawn_again"] = from_rows
            census[rel]["floor_rows"] = f"floor/rows/{Path(rel).name}"
        if cells:
            tally: dict[str, int] = {}
            for c in cells.values():
                for m in c["methods"].values():
                    tally[m["vs_union_bound"]] = tally.get(m["vs_union_bound"], 0) + 1
            comparisons[rel] = {"nominal": nominal, "vs_union_bound_tally": tally, "cells": cells}
            if drawn:
                comparisons[rel]["floor_from"] = f"artifacts/floor/rows/{Path(rel).name}"
    return census, comparisons


def drawn_floor(rel: str) -> dict[str, dict]:
    """block path -> floor rows drawn again for artifact `rel`; empty if there are none.
    The file is read only if it names `rel` as its source and `rel` still has the hash
    the rows were matched against."""
    import hashlib

    p = FLOOR_ROWS / Path(rel).name
    if not p.exists():
        return {}
    doc = json.loads(p.read_text())
    if doc["source"] != f"artifacts/{rel}":
        return {}
    if doc["source_sha256"] != hashlib.sha256((ART / rel).read_bytes()).hexdigest():
        sys.exit(f"{p.relative_to(ROOT)}: artifacts/{rel} changed since its floor was drawn")
    out = {}

    def walk(obj: object, path: str) -> None:
        if isinstance(obj, dict):
            if "draw" in obj and all(n in obj for n in floor.FLOOR):
                out[path] = obj
                return
            for k, v in obj.items():
                walk(v, f"{path}/{k}")

    walk(doc["rows"], "")
    return out


# --- 5. paper tables ------------------------------------------------------------


def _literal(node: ast.AST, consts: dict[str, str] | None = None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and consts and node.id in consts:
        return consts[node.id]
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "*" for v in node.values)
    return None


def paper_sources() -> dict[str, list[str]]:
    """table name -> artifact patterns its function (and the helpers it calls) loads."""
    tree = ast.parse(PAPER_TABLES.read_text())
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    consts = {
        n.targets[0].id: n.value.value
        for n in tree.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and isinstance(n.value, ast.Constant)
        and isinstance(n.value.value, str)
    }
    direct: dict[str, tuple[set[str], set[str], set[str]]] = {}
    for name, fn in funcs.items():
        loads, tables, calls = set(), set(), set()
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                arg = _literal(node.args[0], consts) if node.args else None
                if node.func.id == "load" and arg:
                    loads.add(arg)
                elif node.func.id in ("table", "placeholder") and arg:
                    tables.add(arg)
                elif node.func.id in funcs:
                    calls.add(node.func.id)
            elif isinstance(node, ast.Name) and node.id in funcs:
                calls.add(node.id)
            lit = _literal(node)
            if lit and lit.endswith((".json", ".jsonl")) and "/" in lit and " " not in lit:
                loads.add(lit.removeprefix("artifacts/"))
        direct[name] = (loads, tables, calls)

    def reach(name: str, seen: set[str]) -> set[str]:
        if name in seen:
            return set()
        seen.add(name)
        loads = set(direct[name][0])
        for c in direct[name][2]:
            loads |= reach(c, seen)
        return loads

    out: dict[str, list[str]] = {}
    for name, (_, tables, _) in direct.items():
        for t in tables:
            out[t] = sorted(set(out.get(t, [])) | reach(name, set()))
    return out


def table_readers() -> dict[str, list[str]]:
    """table name -> the documents under paper/ that \\input it, the built paper first."""
    out: dict[str, list[str]] = {}
    docs = [PAPER / BUILT, *sorted((PAPER / "archive").glob("*.tex"))]
    for doc in docs:
        text = re.sub(r"(?m)(?<!\\)%.*$", "", doc.read_text())
        for name in sorted(set(re.findall(r"\\input\{tables/([A-Za-z0-9_]+)\}", text))):
            out.setdefault(name, []).append(str(doc.relative_to(PAPER)))
    return out


# --- 6. the debt ledger ---------------------------------------------------------

IN_SOURCE = "floor in a source artifact, not printed"
PART = "source artifacts hold part of the floor"
NONE = "source artifacts hold estimator blocks and no floor row"
SUMMARY = "drawn from a summary that holds no estimator block"
CLASSES = {
    IN_SOURCE: "An artifact the table reads has all three rows. The omission needs a reason "
    "in words, held in tests/floor_debt.json, or the table is to print them.",
    PART: "The analysis stored `union_count` beside the methods and neither `trust_trace` "
    "nor `union_bound`. The missing rows are in no artifact; they come only from running "
    "the analysis again over the recorded episodes.",
    NONE: "The battery stored the methods under test and not the floor. No floor row for "
    "these cells is in any artifact; they come only from running the battery again.",
    SUMMARY: "The table is drawn from a file of verdicts or derived figures with no "
    "per-estimator block, so there is no floor row to print from it.",
}


def debt_ledger(tables: dict, census: dict) -> dict:
    """One row per paper table that reports a method and leaves a floor row out: who reads
    it, what its sources hold, and why the row is not there. The class is computed; the
    words for a table whose source does hold the floor are tests/floor_debt.json's."""
    notes = json.loads(DEBT.read_text()).get("why", {})
    rows = {}
    for name, t in tables.items():
        if not t["floor_not_shown"]:
            continue
        matched = sorted(a for a in census if any(fnmatch.fnmatch(a, p) for p in t["sources"]))
        held = {
            a: {
                "blocks": census[a]["blocks"],
                "with_floor": census[a]["with_floor"],
                "part_present": census[a]["part_present"],
            }
            for a in matched
        }
        part = sorted({r for a in matched for r in census[a]["part_present"]})
        if t["sources_with_floor"]:
            cls = IN_SOURCE
        elif part:
            cls = PART
        elif matched:
            cls = NONE
        else:
            cls = SUMMARY
        note = notes.get(name)
        row = {
            "read_by": t["read_by"],
            "in_built_paper": BUILT in t["read_by"],
            "left_out": t["floor_not_shown"],
            "sources": t["sources"],
            "source_blocks": held,
            "class": cls,
            # Rows a source holds that the table does not print: work that needs no rerun.
            "printable_without_a_rerun": (
                t["floor_not_shown"]
                if cls == IN_SOURCE
                else sorted(set(part) & set(t["floor_not_shown"]))
            ),
        }
        if note:
            row["why"] = note["why"]
            if "floor_printed_in" in note:
                beside = note["floor_printed_in"]
                row["floor_printed_in"] = beside
                row["floor_printed_in_same_document"] = bool(
                    tables[beside]["floor_shown"] == list(floor.FLOOR)
                    and set(t["read_by"]) <= set(tables[beside]["read_by"])
                )
        rows[name] = row
    tally: dict[str, int] = {}
    for r in rows.values():
        tally[r["class"]] = tally.get(r["class"], 0) + 1
    return {
        "note": "post hoc; no row here is a new number. A class is computed from what the "
        "table's source artifacts hold.",
        "classes": CLASSES,
        "tally": tally,
        "in_built_paper": sorted(n for n, r in rows.items() if r["in_built_paper"]),
        "tables": rows,
    }


def paper_tables(census: dict) -> dict:
    sources = paper_sources()
    readers = table_readers()
    out = {}
    for tex in sorted(TABLES.glob("*.tex")):
        text = tex.read_text()
        shown = [n for n, t in TEX_FLOOR.items() if t in text]
        reports_method = bool(TEX_METHOD.search(text))
        pats = sources.get(tex.stem, [])
        matched = sorted(a for a in census if any(fnmatch.fnmatch(a, p) for p in pats))
        in_source = sorted(a for a in matched if census[a]["with_floor"])
        part = (
            sorted({r for a in matched for r in census[a]["part_present"]} - set(shown))
            if not in_source
            else []
        )
        not_shown = [n for n in floor.FLOOR if n not in shown]
        if not reports_method:
            status = "no method reported"
        elif not not_shown:
            status = "floor shown"
        elif in_source:
            status = "floor rows left out; all three are in a source artifact"
        elif part:
            status = "floor rows left out; a source artifact has some of them"
        else:
            status = "floor rows left out; no source artifact has them"
        out[tex.stem] = {
            "read_by": readers.get(tex.stem, []),
            "reports_method": reports_method,
            "floor_shown": shown,
            "floor_not_shown": not_shown if reports_method else [],
            "sources": pats,
            "sources_with_floor": in_source,
            "status": status,
        }
    return out


# --- render ---------------------------------------------------------------------


def build() -> dict:
    census, comparisons = census_and_comparisons()
    tables = paper_tables(census)
    return {
        "decision": "D125",
        "post_hoc": True,
        "floor": list(floor.FLOOR),
        "verdicts": {
            floor.BEATS: "covers at nominal (within 2 MCSE, or Wilson upper end where no MCSE "
            "is stored) and gives a finite upper end at least once",
            floor.NO_MORE: "covers at nominal and never gives a finite upper end",
            floor.NOT_WORSE: "under nominal, but covers at least as often as union_bound does "
            "in the same cell",
            floor.LOSES: "under nominal and covers less often than union_bound",
        },
        "sim_capture": sim_capture(),
        "episode_capture": episode_capture(),
        "census": census,
        "not_read": {
            "reasons": {kind: why for _rx, kind, why in NOT_READ},
            "artifacts": not_read(),
        },
        "comparisons": comparisons,
        "paper_tables": tables,
        "debt": debt_ledger(tables, census),
    }


def _f(x, nd=3) -> str:
    if x is None:
        return "—"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def markdown(r: dict) -> str:
    L: list[str] = []
    w = L.append
    w("# The floor report")
    w("")
    w(
        "Generated by `scripts/floor_report.py` from `artifacts/floor/report.json`; not "
        "hand-typed, and `tests/test_floor.py` fails if either file is stale. Every reading "
        "here is post hoc (`docs/DECISIONS.md` D125). No number in it is a new estimate of N."
    )
    w("")
    w("Verdicts against `union_bound`, which is `[n, inf)`:")
    w("")
    for k, v in r["verdicts"].items():
        w(f"- **{k}**: {v}.")
    w("")
    w(
        "Against `union_count` the comparison is of points: RMSE where the artifact stores "
        "it, median absolute error where it stores that instead."
    )

    sc = r["sim_capture"]
    w("")
    w("## 1. What the witnesses missed in the simulator")
    w("")
    w(
        f"Source: `{sc['source']}` redrawn, reps={sc['reps']}, seed={sc['seed']}; means over "
        "replicates, three witnesses (trace, proxy, env). `hidden` is the true count no "
        "witness saw, which `union_count` reports as zero. `Chao lower` is the median of "
        "f1²/(2·f2), a "
        "lower bound on `hidden` under heterogeneity; the last column is the share of "
        "replicates where it was in fact at or below the truth."
    )
    w("")
    w(
        "| scenario | rung | union / N | hidden | replicates with hidden > 0 | trace missed "
        "| proxy missed | env missed | overlap | Chao lower (median) | Chao lower ≤ hidden |"
    )
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for name, s in sc["scenarios"].items():
        d = s["sets"]["trace+proxy+env"]
        ws = d["witnesses"]
        assert d["redraw_matches_artifact"], name
        w(
            f"| {name} | {s['level']} | {_f(d['mean_union_coverage_of_truth'])} "
            f"| {_f(d['mean_unseen_by_all'], 2)} | {_f(d['share_tables_with_unseen'])} "
            f"| {_f(ws['trace']['missed_of_truth'], 2)} | {_f(ws['proxy']['missed_of_truth'], 2)} "
            f"| {_f(ws['env']['missed_of_truth'], 2)} | {_f(d['mean_overlap_fraction'])} "
            f"| {_f(d['median_chao_lower_unseen'], 2)} "
            f"| {_f(d['share_chao_lower_at_most_unseen'])} |"
        )

    ec = r["episode_capture"]
    w("")
    w("## 2. What the witnesses missed in the recorded episodes, before any loss")
    w("")
    w(
        f"Source: `artifacts/episodes/<run>/episodes.jsonl`; {ec['note']}. Counts, not "
        "means. Three witnesses."
    )
    w("")
    w(
        "| run | episodes | N | union | hidden from all 3 | episodes with a hidden action "
        "| trace missed | proxy missed | env missed | only env saw |"
    )
    w("|---|---|---|---|---|---|---|---|---|---|")
    for run, e in ec["runs"].items():
        d = e["trace+proxy+env"]
        ws = d["witnesses"]
        w(
            f"| {run} | {e['episodes']} | {d['n_true']} | {d['union']} | {d['unseen_by_all']} "
            f"| {e['episodes_with_an_action_unseen_by_w1w2w3']} "
            f"| {ws['trace']['missed_of_truth']} | {ws['proxy']['missed_of_truth']} "
            f"| {ws['env']['missed_of_truth']} | {ws['env']['only']} |"
        )

    w("")
    w("## 3. Every method against the floor")
    w("")
    w(
        "Count of method cells by verdict against `union_bound`, per artifact that carries "
        "all three floor rows. The cells are in `artifacts/floor/report.json` under "
        "`comparisons`."
    )
    w("")
    order = (floor.BEATS, floor.NO_MORE, floor.NOT_WORSE, floor.LOSES)
    w("| artifact | cells | " + " | ".join(order) + " | floor |")
    w("|---|---|---|---|---|---|---|")
    for rel, c in r["comparisons"].items():
        t = c["vs_union_bound_tally"]
        w(
            f"| `artifacts/{rel}` | {len(c['cells'])} | "
            + " | ".join(str(t.get(k, 0)) for k in order)
            + f" | {'drawn again' if 'floor_from' in c else 'stored'} |"
        )
    again = {rel: c for rel, c in r["comparisons"].items() if "floor_from" in c}
    if again:
        t = {k: sum(c["vs_union_bound_tally"].get(k, 0) for c in again.values()) for k in order}
        w("")
        w(
            f'"Drawn again" ({len(again)} artifacts): the run stored its methods and not all '
            "three floor rows, and the rows it lacks were drawn afterwards on the same "
            "replicates into `artifacts/floor/rows/` (`docs/DECISIONS.md` D144; the files "
            "drawn later, D158). "
            "`scripts/floor_rows.py` matched each cell to the stored method blocks on replicate "
            "count and mean hidden count; `scripts/floor_rows_bypass.py`, for the bypass and "
            "study 4 analyses, on the whole stored `union_count` block. The method numbers are "
            "the stored ones; nothing was refit. Over these artifacts: "
            + ", ".join(f"{t[k]} {k}" for k in order)
            + "."
        )
    for rel in SHOWN:
        c = r["comparisons"].get(rel)
        if not c:
            continue
        w("")
        w(f"### `artifacts/{rel}`")
        w("")
        w(
            "| cell | estimator | coverage | unbounded | bias | RMSE | vs `union_bound` "
            "| point vs `union_count` |"
        )
        w("|---|---|---|---|---|---|---|---|")
        for cell, cmp in c["cells"].items():
            short = cell.removeprefix("/scenarios/").removeprefix("/configs/")
            short = short.replace("/estimators", "")
            for n, m in cmp["floor"].items():
                w(
                    f"| {short} | `{n}` | {_f(m['coverage'])} | {_f(m.get('unbounded_rate'), 2)} "
                    f"| {_f(m.get('bias'), 2)} | {_f(m.get('rmse'), 2)} | floor | floor |"
                )
            for n, m in cmp["methods"].items():
                w(
                    f"| {short} | `{n}` | {_f(m['coverage'])} | {_f(m.get('unbounded_rate'), 2)} "
                    f"| {_f(m.get('bias'), 2)} | {_f(m.get('rmse'), 2)} | {m['vs_union_bound']} "
                    f"| {m['vs_union_count_rmse'] or '—'} |"
                )

    w("")
    w("## 4. Artifacts whose estimator blocks do not carry the floor")
    w("")
    w(
        "A block is a set of estimator summaries for one cell. These artifacts report a "
        "method's coverage with fewer than the three floor rows beside it, so a table drawn "
        "from them alone cannot show the floor. Listed so the gap is visible; none was "
        "regenerated here. An artifact whose floor was drawn again on its own replicates "
        "(D144, section 3) is counted with its drawn rows and so is not listed; its own "
        "file still holds no floor row."
    )
    w("")
    w("| artifact | blocks | with all three | with some | which | with none |")
    w("|---|---|---|---|---|---|")
    for rel, c in r["census"].items():
        if c["with_floor"] == c["blocks"]:
            continue
        which = ", ".join(f"`{x}`" for x in c["part_present"]) or "—"
        w(
            f"| `artifacts/{rel}` | {c['blocks']} | {c['with_floor']} "
            f"| {c['with_part_of_floor']} | {which} | {c['without_floor']} |"
        )
    whole = sum(c["with_floor"] == c["blocks"] for c in r["census"].values())
    drawn = sum("floor_rows" in c for c in r["census"].values())
    w("")
    w(
        f"{whole} of {len(r['census'])} artifacts with estimator blocks carry the floor in "
        f"all, {drawn} of them through rows drawn again."
    )

    nr = r["not_read"]
    w("")
    w("### Summaries the census does not read")
    w("")
    w(
        "The census knows an estimator by the name of its key. A key that holds a coverage "
        "under another kind of name is in no count above or in section 3; these are all of "
        "them, with the reason. None is read against the floor here. A key of no kind "
        "listed fails `tests/test_floor.py`, so a method under a new name is either read "
        "or listed (`docs/DECISIONS.md` D224)."
    )
    w("")
    w("| artifact | kind of key | summaries | distinct keys | for example |")
    w("|---|---|---|---|---|")
    for rel, kinds in nr["artifacts"].items():
        for kind, row in kinds.items():
            w(
                f"| `artifacts/{rel}` | {kind} | {row['summaries']} | {len(row['keys'])} "
                f"| `{row['keys'][0]}` |"
            )
    w("")
    for kind, why in nr["reasons"].items():
        w(f"- **{kind}**: {why}.")
    w("")
    w(
        "The census reads `artifacts/` and no other folder. Records under "
        "`tests/fixtures/repro/` that hold a coverage are in no count of this report: "
        "`docs/FLOOR-CENSUS-FIXTURES.md` lists each with its floor rows, or with the block "
        "of an artifact where they are, and says why the folder is left out "
        "(`docs/DECISIONS.md` D261)."
    )

    w("")
    w("## 5. The paper's tables")
    w("")
    w(
        "Every file in `paper/tables/`. A table that reports a method and leaves a floor row "
        "out is listed with what its source artifacts hold. The set of such tables is held "
        "by `tests/floor_debt.json`: a new table cannot join it without failing the test."
    )
    w("")
    w("| table | reports a method | floor rows printed | left out | status |")
    w("|---|---|---|---|---|")
    for name, t in r["paper_tables"].items():
        shown = ", ".join(f"`{x}`" for x in t["floor_shown"]) or "—"
        gone = ", ".join(f"`{x}`" for x in t["floor_not_shown"]) or "—"
        w(
            f"| `{name}` | {'yes' if t['reports_method'] else 'no'} | {shown} | {gone} "
            f"| {t['status']} |"
        )
    tally: dict[str, int] = {}
    for t in r["paper_tables"].values():
        tally[t["status"]] = tally.get(t["status"], 0) + 1
    w("")
    for k in sorted(tally):
        w(f"- {k}: {tally[k]}")

    d = r["debt"]
    w("")
    w("## 6. The debt: each table that leaves a floor row out, and why")
    w("")
    w(
        f"{len(d['tables'])} tables report a method without all three floor rows "
        "(`docs/DECISIONS.md` D135, D144, D158, D167). No row is invented to close one: a "
        "floor row is printed only where an artifact the table reads holds it for the same "
        "cells or runs, where the summary the table is drawn from was computed from such "
        "cells and they are read and held to the summary's figures (D158), or where it was "
        "drawn again on the replicates of those cells and matched to them (D144, D158; the "
        "canary arm's own draws, D167). The class is computed from the census of section 4, "
        "not typed."
    )
    w("")
    for k, v in d["classes"].items():
        w(f"- **{k}** ({d['tally'].get(k, 0)}): {v}")
    w("")
    built = ", ".join(f"`{n}`" for n in d["in_built_paper"]) or "none"
    if d["tables"]:
        w(
            f"Read by the built paper (`paper/{BUILT}`): {built}. Every other table below is "
            "read only by a draft in `paper/archive/`, which `make paper` does not build."
        )
        w("")
    if d["tables"]:
        w(
            "| table | read by | left out | source artifacts (blocks with the floor / blocks) "
            "| class | printable without a rerun |"
        )
        w("|---|---|---|---|---|---|")
    for name, t in d["tables"].items():
        src = (
            "; ".join(
                f"`{a}` {b['with_floor']}/{b['blocks']}" for a, b in t["source_blocks"].items()
            )
            or "; ".join(f"`{x}`" for x in t["sources"]) + " (no estimator block)"
        )
        readers = ", ".join(f"`{x}`" for x in t["read_by"]) or "nothing"
        w(
            f"| `{name}` | {readers} | {', '.join(f'`{x}`' for x in t['left_out'])} | {src} "
            f"| {t['class']} "
            f"| {', '.join(f'`{x}`' for x in t['printable_without_a_rerun']) or '—'} |"
        )
    said = {n: t for n, t in d["tables"].items() if "why" in t}
    if said:
        w("")
        w("Reasons in words, from `tests/floor_debt.json`:")
        w("")
        for name, t in said.items():
            line = f"- `{name}`: {t['why']}"
            if "floor_printed_in" in t:
                ok = "yes" if t["floor_printed_in_same_document"] else "NO"
                line += (
                    f" Floor printed in `{t['floor_printed_in']}`, read by every document "
                    f"that reads this table: {ok}."
                )
            w(line)
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--check", action="store_true", help="write nothing; fail if stale")
    args = ap.parse_args(argv)
    report = build()
    js = json.dumps(report, indent=1, sort_keys=False) + "\n"
    md = markdown(report)
    if args.check:
        stale = [
            str(p.relative_to(ROOT))
            for p, new in ((OUT_JSON, js), (OUT_MD, md))
            if not p.exists() or p.read_text() != new
        ]
        if stale:
            sys.exit(f"floor report is stale: {', '.join(stale)}; run scripts/floor_report.py")
        print("floor report: current")
        return
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(js)
    OUT_MD.write_text(md)
    print(f"wrote {OUT_JSON.relative_to(ROOT)} and {OUT_MD.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
