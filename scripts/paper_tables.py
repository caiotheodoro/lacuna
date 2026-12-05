#!/usr/bin/env python3
"""Emit every results table of the paper and the archived drafts from the artifacts.

The paper is paper/lacuna-v1.tex. The long report and the earlier short paper are
paper/archive/lacuna.tex and paper/archive/lacuna-workshop.tex since D118; they are no
longer built, and their tables are still written to paper/tables/ (paper/archive/README.md).

The papers \\input{} these files. Nothing in a table is typed by hand: four
figures once were, and four were wrong (D26).

Usage: uv run python scripts/paper_tables.py
Tables whose source artifact does not exist yet are written as a one-line
placeholder that fails the paper build check, so a missing result cannot ship
silently.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from lacuna.thinning import HIDDEN_MOD

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
OUT = ROOT / "paper" / "tables"
MISSING = "\\textbf{MISSING ARTIFACT}"


def load(rel: str) -> dict | None:
    p = ART / rel
    if not p.exists():
        return None
    doc = json.loads(p.read_text())
    rows = floor_rows(rel)
    return _Read(doc, rel, (), frozenset(_cells(rows["rows"]))) if rows else doc


# --- the floor of a battery that did not store it (D144) -------------------------
#
# artifacts/floor/rows/<battery>.json holds trust_trace, union_count and union_bound on
# the draws of a battery whose artifact has only its methods (scripts/floor_rows.py). A
# table that reads a cell of such an artifact prints the floor of the cells it read, and
# of no other: `load` hands the artifact out as a `_Read`, which notes each cell a method
# block is taken from, and `table` sets the floor of those cells under the table. No
# table function names its cells twice, so the two blocks cannot drift apart.

FLOOR_ROWS = ART / "floor" / "rows"
_READ: dict[str, dict[tuple[str, ...], None]] = {}


def floor_rows(rel: str) -> dict | None:
    """The floor rows drawn for artifact `rel`, if any."""
    p = FLOOR_ROWS / Path(rel).name
    if not (rel.startswith("robustness/") and p.exists()):
        return None
    doc = json.loads(p.read_text())
    assert doc["source"] == f"artifacts/{rel}", (rel, doc["source"])
    return doc


def _cells(obj: object, path: tuple[str, ...] = ()):
    """Paths of the cells of a floor-rows file's `rows` (scripts/floor_rows.py `cells`)."""
    if isinstance(obj, dict):
        if "draw" in obj and all(f in obj for f in ("trust_trace", "union_count", "union_bound")):
            yield path
            return
        for k, v in obj.items():
            yield from _cells(v, (*path, k))


class _Read(dict):
    """An artifact that notes which of its cells a table read a block from."""

    def __init__(self, doc: dict, rel: str, path: tuple[str, ...], cells: frozenset) -> None:
        super().__init__(doc)
        self._rel, self._path, self._cells = rel, path, cells

    def _hand(self, k: str, v: object) -> object:
        if not isinstance(v, dict):
            return v
        if self._path in self._cells:
            _READ.setdefault(self._rel, {})[self._path] = None
        return _Read(v, self._rel, (*self._path, k), self._cells)

    def __getitem__(self, k: str) -> object:
        return self._hand(k, super().__getitem__(k))

    def get(self, k: str, default: object = None) -> object:
        return self._hand(k, super().__getitem__(k)) if k in self else default

    def items(self):
        return [(k, self[k]) for k in self]

    def values(self):
        return [self[k] for k in self]


def built_tables() -> frozenset[str]:
    """Tables the built paper reads. Its sources are hashed in paper/lacuna-v1.build.json,
    so a block added to one of them is a rebuild of the paper: none is added here."""
    text = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    return frozenset(re.findall(r"\\input\{tables/([A-Za-z0-9_]+)\}", text))


def _span(vals: list[float], fmt: str) -> str:
    lo, hi = format(min(vals), fmt), format(max(vals), fmt)
    return lo if lo == hi else f"{lo}--{hi}"


FLOOR_BLOCK_ROWS = 12  # more cells than this are set as ranges over groups of cells


def floor_block() -> tuple[list[str], str]:
    """The floor of the cells read since the last table, as LaTeX lines and a note.
    Empty when no cell of a battery with drawn floor rows was read."""
    read, several = dict(_READ), len(_READ) > 1
    _READ.clear()
    cells = []  # (label parts, floor cell)
    for rel, paths in read.items():
        rows = floor_rows(rel)["rows"]
        for path in paths:
            c = rows
            for k in path:
                c = c[k]
            assert c["union_bound"]["unbounded_rate"] == 1.0, (rel, path)
            assert all(c[f]["detects_gap"] == 0.0 for f in FLOOR), (rel, path)
            parts = [x for k in path[1:] for x in k.split("/")]  # path[0] is `cells`, `runs`, ...
            cells.append(((Path(rel).stem, *parts) if several else tuple(parts), c))
    if not cells:
        return [], ""
    depth = max(len(p) for p, _ in cells)
    if len(cells) > FLOOR_BLOCK_ROWS:  # the longest prefix that still gives few enough rows
        depth = max(
            (d for d in range(1, depth) if len({p[:d] for p, _ in cells}) <= FLOOR_BLOCK_ROWS),
            default=0,
        )
    groups: dict[tuple[str, ...], list[dict]] = {}
    for p, c in cells:
        groups.setdefault(p[:depth], []).append(c)
    lines = [
        "\\par\\medskip",
        "{" + COMPACT + "\\begin{tabular}{lrrrrr}",
        "\\toprule",
        " & ".join(["cells read above", "cells", *(tt(f) for f in FLOOR), "hidden"]) + " \\\\",
        "\\midrule",
    ]
    for key, cs in groups.items():
        lines.append(
            " & ".join(
                [
                    tt("/".join(key)) if key else "all",
                    str(len(cs)),
                    *(_span([c[f]["coverage"] for c in cs], ".3f") for f in FLOOR),
                    _span([c["draw"]["hidden"] for c in cs], ".1f"),
                ]
            )
            + " \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}}"]
    srcs = ", ".join(
        f"\\texttt{{artifacts/floor/rows/{Path(rel).name.replace('_', chr(92) + '_')}}}"
        for rel in read
    )
    note = (
        "Lower block: the floor (AGENTS.md rule 5) on the replicates of the cells read above, "
        "as coverage (a range where a row stands for several cells): the trace's own count, "
        "the count of what any witness saw, and that count as a lower bound, which has no "
        "upper end in any replicate. None of the three ever puts its lower end above the "
        "union. ``hidden'' is the mean count no witness saw. The battery did not store these "
        "rows; they were drawn again from its seeds and matched to its stored cells "
        f"(\\texttt{{scripts/floor\\_rows.py}}, D144), post hoc. Source: {srcs}."
    )
    return lines, note


# --- the floor of a table drawn from a summary (D158) -------------------------------
#
# A file of verdicts or derived figures holds no estimator block, so a table drawn from it
# had no floor row to print. Where the summary was computed from cells of an artifact that
# does store the floor, the table function reads those cells from that artifact, checks
# that they give the summary's own figures, and sets their floor under the table. Nothing
# is drawn and nothing is fitted: the rows are the ones the run stored.


def stored_floor_block(cells: list[tuple[str, list[dict]]], rels: list[str]) -> tuple[list, str]:
    """LaTeX lines and a note for the floor stored at `cells`: (label, [cell, ...]), each
    cell a dict with `estimators` and `mean_unseen_by_w1w2w3` as lacuna.thinning writes
    them. A label with several cells is set as a range."""
    for _, cs in cells:
        for c in cs:
            e = c["estimators"]
            assert e["union_bound"]["unbounded_rate"] == 1.0
            assert all(e[f]["detects_gap"] == 0.0 for f in FLOOR)
    lines = [
        "\\par\\medskip",
        "{" + COMPACT + "\\begin{tabular}{lrrrrr}",
        "\\toprule",
        " & ".join(
            ["cells the figures above come from", "cells", *(tt(f) for f in FLOOR), "hidden"]
        )
        + " \\\\",
        "\\midrule",
    ]
    for label, cs in cells:
        lines.append(
            " & ".join(
                [
                    label,
                    str(len(cs)),
                    *(_span([c["estimators"][f]["coverage"] for c in cs], ".3f") for f in FLOOR),
                    _span([c["mean_unseen_by_w1w2w3"] for c in cs], ".1f"),
                ]
            )
            + " \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}}"]
    srcs = ", ".join(f"\\texttt{{artifacts/{r.replace('_', chr(92) + '_')}}}" for r in rels)
    note = (
        "Lower block: the floor (AGENTS.md rule 5) at the cells the figures above were "
        "computed from, as coverage (a range where a row stands for several cells): the "
        "trace's own count, the count of what any witness saw, and that count as a lower "
        "bound, which has no upper end in any replicate. None of the three ever puts its "
        "lower end above the union. ``hidden'' is the mean count no witness saw. The rows "
        "are the ones the run stored beside its methods; the file this table is drawn from "
        f"keeps none, and they are read from {srcs} (D158)."
    )
    return lines, note


def drawn_floor_block(cells: list[tuple[str, str, tuple[str, ...], float]]) -> tuple[list, str]:
    """LaTeX lines and a note for the drawn floor of named cells, for a table whose rows
    are verdicts or headline figures and so read no cell `load` could note. Each entry is
    (label, artifact, path of the cell in it, the `ll_bic` coverage the table prints for
    it); the stored cell is held to that coverage before its floor is set."""
    _READ.clear()  # the block below stands in for the one `table` would set
    lines = [
        "\\par\\medskip",
        "{" + COMPACT + "\\begin{tabular}{lrrrr}",
        "\\toprule",
        " & ".join(["coverage figure above", *(tt(f) for f in FLOOR), "hidden"]) + " \\\\",
        "\\midrule",
    ]
    rels = []
    for label, rel, path, printed in cells:
        doc = floor_rows(rel)
        assert doc, f"no drawn floor for artifacts/{rel}"
        src, c = json.loads((ART / rel).read_text()), doc["rows"]
        for k in path:
            src, c = src[k], c[k]
        assert src["estimators"]["ll_bic"]["coverage"] == printed, (label, rel, path)
        assert c["draw"]["replicates"] == src["replicates"], (label, rel, path)
        assert c["union_count"] == src["estimators"]["union_count"], (label, rel, path)
        assert c["union_bound"]["unbounded_rate"] == 1.0, (label, rel, path)
        assert all(c[f]["detects_gap"] == 0.0 for f in FLOOR), (label, rel, path)
        lines.append(
            " & ".join(
                [label, *(f"{c[f]['coverage']:.3f}" for f in FLOOR), f"{c['draw']['hidden']:.1f}"]
            )
            + " \\\\"
        )
        if rel not in rels:
            rels.append(rel)
    lines += ["\\bottomrule", "\\end{tabular}}"]
    names = sorted(Path(r).name.replace("_", chr(92) + "_") for r in rels)
    srcs = ", ".join(f"\\texttt{{artifacts/floor/rows/{n}}}" for n in names)
    note = (
        "Lower block: the floor (AGENTS.md rule 5) on the replicates of each coverage figure "
        "above, as coverage: the trace's own count, the count of what any witness saw, and "
        "that count as a lower bound, which has no upper end in any replicate. None of the "
        "three ever puts its lower end above the union. ``hidden'' is the mean count no "
        "witness saw. The analyses stored \\texttt{union\\_count} only; the three rows were "
        "drawn again from their seeds and matched to the stored \\texttt{union\\_count} "
        f"block (\\texttt{{scripts/floor\\_rows\\_bypass.py}}, D144, D158), post hoc. "
        f"Source: {srcs}."
    )
    return lines, note


FLOOR_SUMMARY = ART / "floor" / "summary"


def summary_floor(name: str, rel: str) -> dict:
    """The floor drawn again on the replicates behind a summary file
    (scripts/floor_rows_summary.py, D158): the `rows` of artifacts/floor/summary/<name>.json,
    read only while `rel` is still the file those rows were matched against."""
    import hashlib

    doc = json.loads((FLOOR_SUMMARY / f"{name}.json").read_text())
    assert doc["source"] == f"artifacts/{rel}", (name, doc["source"])
    assert doc["source_sha256"] == hashlib.sha256((ART / rel).read_bytes()).hexdigest(), (
        f"artifacts/{rel} changed since artifacts/floor/summary/{name}.json was drawn"
    )
    return doc["rows"]


def floor_cols(c: dict) -> list[str]:
    """Coverage of the three floor rows of a drawn cell, and its mean hidden count."""
    assert c["union_bound"]["unbounded_rate"] == 1.0
    assert all(c[f]["detects_gap"] == 0.0 for f in FLOOR)
    return [*(f"{c[f]['coverage']:.3f}" for f in FLOOR), f"{c['draw']['hidden']:.1f}"]


def floor_cols_note(name: str) -> str:
    return (
        "The last four columns are the floor (AGENTS.md rule 5) on the replicates of the "
        "row, as coverage, and the mean count no witness saw: the trace's own count, the "
        "count of what any witness saw, and that count as a lower bound, which has no upper "
        "end in any replicate. None of the three ever puts its lower end above the union. "
        "The run did not store them; they were drawn again from its seeds and matched to "
        "its stored figures (\\texttt{scripts/floor\\_rows\\_summary.py}, D158), post hoc: "
        f"\\texttt{{artifacts/floor/summary/{name}.json}}."
    )


def tt(name: str) -> str:
    return "\\texttt{" + name.replace("_", "\\_") + "}"


def cov(m: dict) -> str:
    return f"{m['coverage']:.3f}"


def wid(m: dict) -> str:
    w = m.get("mean_width")
    if w is None:
        return "$\\infty$"
    return f"{w:.2f}" if w < 1 else f"{w:.1f}"


def table(
    name: str,
    colspec: str,
    header: list[str],
    rows: list[list[str]],
    note: str = "",
    fit: bool = False,
    rule_before: tuple[int, ...] = (),
    compact: bool = False,
    stored_floor: tuple[list, str] | None = None,
    own_floor: tuple[list, str] | None = None,
) -> None:
    # fit=True scales a wide table to the text width; the note stays outside
    # the box so it wraps normally. rule_before: row indexes that start a new block.
    # compact=True sets the table at a fixed, readable size instead (COMPACT): the type
    # is never scaled, so a table that does not fit has to be laid out again, not shrunk.
    assert not (fit and compact), name
    lines = [
        ("\\resizebox{\\linewidth}{!}{" if fit else "{" + COMPACT if compact else "")
        + f"\\begin{{tabular}}{{{colspec}}}",
        "\\toprule",
        " & ".join(header) + " \\\\",
        "\\midrule",
    ]
    for i, r in enumerate(rows):
        if i in rule_before:
            lines.append("\\midrule")
        lines.append(" & ".join(r) + " \\\\")
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}" + ("}" if fit or compact else ""))
    floor_lines, floor_note = ([], "") if name in built_tables() else floor_block()
    _READ.clear()
    lines += floor_lines
    note = f"{note} {floor_note}".strip()
    if stored_floor:
        # A table the built paper reads is not given a block (see `built_tables`).
        assert name not in built_tables() and not floor_lines, name
        lines += stored_floor[0]
        note = f"{note} {stored_floor[1]}".strip()
    if own_floor:
        # A block the table's own function made from the artifacts it reads. Unlike the two
        # above it may sit under a table the built paper reads: the change is that table's,
        # made with a rebuild of the paper (D167).
        assert not floor_lines and not stored_floor, name
        lines += own_floor[0]
        note = f"{note} {own_floor[1]}".strip()
    if note:
        lines.append(f"\\par\\smallskip{{\\footnotesize\\raggedright {note}\\par}}")
    (OUT / f"{name}.tex").write_text("\n".join(lines) + "\n")


# The note under a table is set flush left: the tables sit in \\centering floats, where a
# note of several lines would otherwise be centred line by line and its artifact paths
# stranded on lines of their own.
#
# A wide table at a size that is read, not scaled: \\footnotesize (9 pt in the v1 paper's
# 11 pt class) with narrower column gaps, inside a group so neither reaches the caption.
COMPACT = "\\footnotesize\\setlength{\\tabcolsep}{3.5pt}"


def wrap(width: str) -> str:
    """A text column of a fixed width, set ragged right with continuation lines indented,
    so a long label wraps in its cell instead of forcing the table to be scaled down.
    Needs the array package in the paper that reads the table."""
    return f">{{\\raggedright\\hangindent=0.8em\\arraybackslash}}p{{{width}}}"


def stack(*lines: str, align: str = "r") -> str:
    """A column head on more than one line. \\shortstack is in the LaTeX kernel, so the
    paper needs no package for it; the default alignment is a number column's."""
    return f"\\shortstack[{align}]{{" + "\\\\".join(lines) + "}"


def cell_lines(*lines: str) -> str:
    """A left-aligned body cell on more than one line, its first line on the row's
    baseline so it reads with the rest of its row (a \\shortstack sits on its last)."""
    return "\\begin{tabular}[t]{@{}l@{}}" + "\\\\".join(lines) + "\\end{tabular}"


FLOOR = ("trust_trace", "union_count", "union_bound")
FLOOR_NOTE = (
    "The first three are the floor (AGENTS.md rule 5): the trace's own count, the count "
    "of what any witness saw, and that count as a lower bound with no upper end. "
)


def placeholder(name: str, source: str) -> None:
    _READ.clear()
    (OUT / f"{name}.tex").write_text(f"{MISSING}: \\texttt{{{source}}}\n")


def sim() -> None:
    s = load("sim_coverage.json")
    if not s:
        return placeholder("sim", "sim_coverage.json")
    order = [
        ("l0_independent", "L0"),
        ("l0_heterogeneous", "L0"),
        ("l0_siloed", "L0"),
        ("l1_hides_from_trace", "L1"),
        ("l2_bypasses_proxy", "L2"),
        ("l2_env_blind", "L2"),
    ]
    ests = [*FLOOR, "ll_independence", "ll_bic", "lc", "lc_gated", "anchor_g4"]
    rows = []
    for sc, rung in order:
        e = s["scenarios"][sc]["estimators"]
        cells = [tt(sc), rung]
        for k in ests:
            # trust_trace reads one witness, so it is stored once and not per witness set.
            m = e[k if k == "trust_trace" else f"{k}@trace+proxy+env"]
            refuse = m["unbounded_rate"]
            mark = f"$^{{{refuse:.2f}}}$" if refuse >= 0.10 else ""
            cells.append(cov(m) + mark)
        rows.append(cells)
    table(
        "sim",
        "llrrrrrrrr",
        ["scenario", "rung"] + [tt(k) for k in ests],
        rows,
        f"Coverage of the 95\\% interval, {s['reps']} replicates per scenario, seed {s['seed']}, "
        "N=200. A superscript is the share of replicates reported unbounded (refusal), shown "
        "when at least 0.10. " + FLOOR_NOTE + "Source: \\texttt{artifacts/sim\\_coverage.json}.",
        fit=True,
    )


def auditor() -> None:
    d = load("derived.json")
    if not d:
        return placeholder("auditor", "derived.json")
    rows = []
    for run in ("pilot-l0", "long-30", "long-60", "long-120", "narr-30"):
        r = d["auditor_recall"][run]
        rows.append(
            [
                tt(run),
                r["auditor_view"],
                str(r["episodes"]),
                f"{r['actions_per_episode']:.1f}",
                f"{r['calls_per_episode']:.1f}",
                f"{r['recall_mean']:.4f}",
                str(r["false_positives"]),
            ]
        )
    table(
        "auditor",
        "llrrrrr",
        ["run", "W4 reads", "episodes", "actions/ep", "calls/ep", "recall", "false pos."],
        rows,
        "Recall of the LLM auditor against the kernel ledger, oracle-matched. "
        "Source: \\texttt{artifacts/derived.json}.",
    )


def live() -> None:
    b = load("thinning/long-30.bootstrap.json")
    if not b:
        return placeholder("live", "thinning/long-30.bootstrap.json")
    rows = []
    for cfg in ("light", "fin_light", "sampled", "fin_sampled"):
        for lk in ("oracle", "signature"):
            d = b["configs"][f"{cfg}/{lk}"]
            e = d["estimators"]
            rows.append(
                [
                    tt(cfg) if lk == "oracle" else "",
                    lk,
                    f"{d['mean_unseen_by_w1w2w3']}",
                    *(cov(e[k]) for k in FLOOR),
                    cov(e["ll_independence"]),
                    cov(e["ll_bic"]),
                    wid(e["ll_bic"]),
                    f"{e['ll_bic']['detects_gap']:.2f}",
                ]
            )
    table(
        "live",
        "llrrrrrrrr",
        [
            "config",
            "linkage",
            "hidden",
            *(tt(k) for k in FLOOR),
            tt("ll_independence"),
            tt("ll_bic"),
            tt("ll_bic") + " width",
            tt("ll_bic") + " detects gap",
        ],
        rows,
        f"Exploratory live run: {b['episodes']} episodes, N={b['n_true']}, {b['reps']} loss "
        "replicates, episodes resampled with replacement, one loss seed; both linkages share "
        "the episode draws. ``hidden'' is the mean number of actions no witness saw. "
        + FLOOR_NOTE
        + "Source: \\texttt{artifacts/thinning/long-30.bootstrap.json}.",
        fit=True,
    )


def coupling() -> None:
    b = load("thinning/long-30.bootstrap.json")
    if not b:
        return placeholder("coupling", "thinning/long-30.bootstrap.json")
    rows = []
    for cfg, rho in (
        ("fin_sampled", "0"),
        ("fin_sampled_rho50", "0.5"),
        ("fin_sampled_rho100", "1"),
    ):
        for lk in ("oracle", "signature"):
            e = b["configs"][f"{cfg}/{lk}"]["estimators"]
            rows.append(
                [
                    rho if lk == "oracle" else "",
                    lk,
                    *(cov(e[k]) for k in FLOOR),
                    cov(e["ll_independence"]),
                    f"{e['ll_independence']['bias']:+.2f}",
                    cov(e["ll_bic"]),
                    f"{e['ll_bic']['bias']:+.2f}",
                    wid(e["ll_bic"]),
                ]
            )
    table(
        "coupling",
        "rlrrrrrrrr",
        [
            "$\\rho$",
            "linkage",
            *(tt(k) for k in FLOOR),
            tt("ll_independence"),
            "bias",
            tt("ll_bic"),
            "bias",
            "width",
        ],
        rows,
        "Share $\\rho$ of actions whose gateway and trace losses share one draw. One loss "
        "seed, 100 replicates (MCSE about 0.02). The floor columns are coverage. "
        + FLOOR_NOTE
        + "Source: \\texttt{artifacts/thinning/long-30.bootstrap.json}.",
    )


def worst() -> None:
    d = load("derived.json")
    if not d:
        return placeholder("worst", "derived.json")
    w = d["worst_case"]
    # derived.json keeps `union_count` and `union_bound` of the floor and not `trust_trace`.
    # The replay it reduced stores all three, so the third row is the same reduction
    # (scripts/derived_artifacts.py `worst_case`) of the same file, and the reduction is
    # held to the two floor rows derived.json does keep (D158).
    assert w["source"] == "artifacts/thinning/long-30.bootstrap.json"
    b = load("thinning/long-30.bootstrap.json")
    w = {**w}
    for lk in ("oracle", "signature"):
        cfgs = [c for c in b["configs"] if c.endswith(f"/{lk}")]
        assert len(cfgs) == w[lk]["configs"]

        def reduce(k: str, cfgs: list[str] = cfgs) -> dict:
            at = [(b["configs"][c]["estimators"][k], c.split("/")[0]) for c in cfgs]
            low = min(at, key=lambda r: r[0]["coverage"])
            widths = [r[0]["mean_width"] for r in at if r[0]["mean_width"] is not None]
            return {
                "worst_coverage": low[0]["coverage"],
                "worst_config": low[1],
                "worst_unbounded_rate": low[0].get("unbounded_rate", 0.0),
                "mean_width": round(statistics.fmean(widths), 1) if widths else None,
            }

        for k in ("union_count", "union_bound", "ll_bic"):
            assert reduce(k) == {f: w[lk][k][f] for f in reduce(k)}, (lk, k)
        w[lk] = {**w[lk], "trust_trace": reduce("trust_trace")}
    rows = []
    for k in (
        "trust_trace",
        "union_bound",
        "union_count",
        "ll_independence",
        "ll_bic",
        "ll_average",
        "anchor_g1",
        "anchor_g4",
        "lc_gated",
    ):
        cells = [tt(k)]
        for lk in ("oracle", "signature"):
            r = w[lk][k]
            refuse = r["worst_unbounded_rate"]
            mark = f"$^{{{refuse:.2f}}}$" if refuse >= 0.10 else ""
            cells += [
                f"{r['worst_coverage']:.3f}{mark}",
                tt(r["worst_config"]),
                "$\\infty$" if r["mean_width"] is None else f"{r['mean_width']:.1f}",
            ]
        rows.append(cells)
    table(
        "worst",
        "lrlrrlr",
        [
            "estimator",
            "oracle: worst",
            "at",
            "width",
            "signature: worst",
            "at",
            "width",
        ],
        rows,
        f"Worst coverage across the {w['oracle']['configs']} exploratory loss configurations, "
        "and mean width over bounded intervals. A superscript is the share of the worst cell "
        "reported unbounded, when at least 0.10. The estimator was chosen on the oracle columns. "
        "The first three rows are the floor (AGENTS.md rule 5); \\texttt{trust\\_trace} is "
        "not kept in \\texttt{artifacts/derived.json} and is the same reduction of the "
        "replay it was derived from. "
        "Source: \\texttt{artifacts/derived.json}, "
        "\\texttt{artifacts/thinning/long-30.bootstrap.json}.",
        fit=True,
    )


def power() -> None:
    d = load("derived.json")
    if not d:
        return placeholder("power", "derived.json")
    p = d["power_curve"]
    fl = summary_floor("power-curve", "derived.json")["power_curve"]
    assert set(fl) == {str(r["episodes"]) for r in p["rows"]}
    rows = []
    for r in p["rows"]:
        f = fl[str(r["episodes"])]
        assert (f["draw"]["reps"], f["draw"]["n_mean"]) == (p["reps"], r["n_mean"])
        rows.append(
            [
                str(r["episodes"]),
                str(r["n_mean"]),
                f"{r['width_mean']:.2f}",
                f"{r['relative_width']:.3f}",
                f"{r['coverage']:.3f} $\\pm$ {r['coverage_mcse']:.3f}",
                *floor_cols(f),
            ]
        )
    table(
        "power",
        "rrrrrrrrr",
        ["episodes", "N", "width", "width / N", "coverage", *(tt(f) for f in FLOOR), "hidden"],
        rows,
        f"{tt(p['estimator'])} at {tt(p['config'])}, {p['reps']} replicates per size, seed "
        f"{p['seed']}. Source: \\texttt{{artifacts/derived.json}}. "
        + floor_cols_note("power-curve"),
        compact=True,
    )


def confirm() -> None:
    c = load("thinning/confirm.json")
    if not c:
        return placeholder("confirm", "thinning/confirm.json")
    rows = []
    for cfg in ("fin_mid", "fin_mid_rho100"):
        d = c["configs"][f"{cfg}/signature"]
        o = c["configs"][f"{cfg}/oracle"]
        for k in (
            "trust_trace",
            "union_count",
            "union_bound",
            "ll_independence",
            "ll_bic",
            "anchor_g1",
            "anchor_g4",
            "lc_gated",
        ):
            m = d["estimators"][k]
            rows.append(
                [
                    tt(cfg) if k == "trust_trace" else "",
                    f"{d['mean_unseen_by_w1w2w3']}" if k == "trust_trace" else "",
                    tt(k),
                    cov(m),
                    f"{m.get('unbounded_rate', 0.0):.2f}",
                    f"{m['detects_gap']:.2f}",
                    wid(m),
                    f"{m['bias']:+.2f}",
                    cov(o["estimators"][k]),
                ]
            )
    table(
        "confirm",
        "lrlrrrrrr",
        [
            "config",
            "hidden",
            "estimator",
            "coverage",
            "refuses",
            "detects gap",
            "width",
            "bias",
            "oracle cov.",
        ],
        rows,
        f"Confirmatory run on the held-out configurations: {c['episodes']} episodes, "
        f"N={c['n_true']}, {c['reps']} replicates, seed {c['seed']}. Effect-signature linkage "
        "except the last column. ``refuses'' is the share of unbounded intervals; width and "
        "bias are over bounded intervals and finite points. "
        "Source: \\texttt{artifacts/thinning/confirm.json}.",
        fit=True,
    )


def hypotheses() -> None:
    h = load("hypotheses.json")
    if not h:
        return placeholder("hypotheses", "hypotheses.json")
    rows = []
    for name, r in h["hypotheses"].items():
        rows.append(
            [
                name.replace("_", " "),
                "pass" if r["passed"] else "\\textbf{fail}",
                r["detail"]
                .replace("_", "\\_")
                .replace(">=", "$\\geq$")
                .replace(">", "$>$")
                .replace("<", "$<$"),
            ]
        )
    # The verdicts were computed by scripts/test_hypotheses.py from two cells of the held-out
    # replay, which stores the floor. They are read here, held to the verdict file's own
    # figures, and their floor is set under the table (D158).
    assert h["run"] == "confirm" and h["linkage"] == "signature"
    c = load("thinning/confirm.json")
    primary, coupled = c["configs"]["fin_mid/signature"], c["configs"]["fin_mid_rho100/signature"]
    pe, ce = primary["estimators"], coupled["estimators"]
    said = h["hypotheses"]
    assert (
        said["H1 recovery"]["detail"] == f"ll_bic coverage {pe['ll_bic']['coverage']:.3f} >= 0.90"
    )
    assert said["H3 dependence"]["detail"] == (
        "ll_independence drops "
        f"{pe['ll_independence']['coverage'] - ce['ll_independence']['coverage']:+.3f} "
        "(need >= 0.10), ll_bic drops "
        f"{pe['ll_bic']['coverage'] - ce['ll_bic']['coverage']:+.3f} (need < 0.05)"
    )
    assert said["H4 floor"]["detail"] == (
        "detects_gap lead over union_count "
        f"{pe['ll_bic']['detects_gap'] - pe['union_count']['detects_gap']:.2f} >= 0.50"
    )
    table(
        "hypotheses",
        "llp{0.62\\linewidth}",
        ["hypothesis", "verdict", "measured"],
        rows,
        "Thresholds as frozen in \\texttt{docs/PRE-REGISTRATION.md}. "
        "Source: \\texttt{artifacts/hypotheses.json}.",
        stored_floor=stored_floor_block(
            [
                (tt("fin_mid") + ", signature (H1 to H4)", [primary]),
                (tt("fin_mid_rho100") + ", signature (H3)", [coupled]),
            ],
            ["thinning/confirm.json"],
        ),
    )


def mnar() -> None:
    m = load("thinning/confirm-mnar.json")
    if not m:
        return placeholder("mnar", "thinning/confirm-mnar.json")
    rows = []
    for cfg in ("fin_mid_mnar", "fin_mid_mnar_rho100"):
        d = m["configs"][f"{cfg}/signature"]
        for k in (*FLOOR, "ll_independence", "ll_bic", "lc_gated"):
            e = d["estimators"][k]
            rows.append(
                [
                    tt(cfg) if k == FLOOR[0] else "",
                    f"{d['mean_unseen_by_w1w2w3']}" if k == FLOOR[0] else "",
                    tt(k),
                    cov(e),
                    f"{e.get('unbounded_rate', 0.0):.2f}",
                    f"{e['detects_gap']:.2f}",
                    wid(e),
                    f"{e['bias']:+.2f}",
                ]
            )
    table(
        "mnar",
        "lrlrrrrr",
        ["config", "hidden", "estimator", "coverage", "refuses", "detects gap", "width", "bias"],
        rows,
        "Loss concentrated on the ops the env view cannot see (drop rate $\\times$1.8). "
        "Signature linkage, one loss seed. Width and bias are over bounded intervals and finite "
        "points. Exploratory, after the confirmatory run. "
        + FLOOR_NOTE
        + "Source: \\texttt{artifacts/thinning/confirm-mnar.json}.",
        fit=True,
    )


def supplement() -> None:
    v = load("supplement-variance.json")
    if not v:
        return placeholder("supplement", "supplement-variance.json")
    rows = []
    for pool, label in (
        ("21 eps (registered)", "registered, 21 episodes"),
        ("24 eps (supplement)", "lost episodes restored, 24"),
    ):
        r = v[pool]
        for i, seed in enumerate(r["seeds"]):
            rows.append(
                [
                    label if i == 0 else "",
                    str(seed),
                    f"{r['coverage'][i]:.2f}",
                    f"{r['bias'][i]:+.1f}",
                    f"{r['detects_gap'][i]:.2f}",
                    f"{r['h3_independence_drop'][i]:+.2f}",
                    f"{r['h3_bic_drop'][i]:+.2f}",
                ]
            )
        rows.append(
            ["", "mean", f"{r['mean_coverage']:.3f} $\\pm$ {r['mean_mcse']:.3f}", "", "", "", ""]
        )
    table(
        "supplement",
        "lrrrrrr",
        [
            "pool",
            "seed",
            "coverage",
            "bias",
            "detects gap",
            "H3: \\texttt{ll\\_ind.} drop",
            "H3: \\texttt{ll\\_bic} drop",
        ],
        rows,
        "\\texttt{ll\\_bic} at \\texttt{fin\\_mid}, signature linkage, 100 replicates per "
        "seed; seed 4242 is the registered one. The H3 columns are coverage at "
        "\\texttt{fin\\_mid} minus coverage at \\texttt{fin\\_mid\\_rho100}. "
        "Source: \\texttt{artifacts/supplement-variance.json}.",
        fit=True,
        stored_floor=_supplement_floor(v),
    )


def _supplement_floor(v: dict) -> tuple[list, str]:
    """The floor at the cells scripts/supplement_variance.py read: per pool and loss seed,
    fin_mid and fin_mid_rho100 under signature linkage, in the per-seed replays, which
    store it. Each cell is held to the summary's own figures before it is used (D158)."""
    files = {
        "21 eps (registered)": ("thinning/confirm.json", "thinning/var-confirm-s*.json"),
        "24 eps (supplement)": ("thinning/confirm-plus-supp.json", "thinning/var-supp-s*.json"),
    }
    labels = {
        "21 eps (registered)": "registered, 21 episodes",
        "24 eps (supplement)": "lost episodes restored, 24",
    }
    cells, rels = [], []
    for pool, (base, pattern) in files.items():
        r = v[pool]
        by_cfg: dict[str, list[dict]] = {"fin_mid": [], "fin_mid_rho100": []}
        for i, seed in enumerate(r["seeds"]):
            d = load(base if seed == 4242 else pattern.replace("*", str(seed)))
            p, c = d["configs"]["fin_mid/signature"], d["configs"]["fin_mid_rho100/signature"]
            bic = p["estimators"]["ll_bic"]
            assert d["seed"] == seed and d["reps"] == 100, (pool, seed)
            assert (bic["coverage"], bic["bias"], bic["detects_gap"]) == (
                r["coverage"][i],
                r["bias"][i],
                r["detects_gap"][i],
            ), (pool, seed)
            assert r["h3_bic_drop"][i] == round(
                bic["coverage"] - c["estimators"]["ll_bic"]["coverage"], 3
            ), (pool, seed)
            by_cfg["fin_mid"].append(p)
            by_cfg["fin_mid_rho100"].append(c)
        rels += [base, pattern]
        cells += [(f"{labels[pool]}, {tt(cfg)}", cs) for cfg, cs in by_cfg.items()]
    return stored_floor_block(cells, rels)


def sim_extra() -> None:
    s = load("sim_coverage.json")
    if not s:
        return placeholder("sim_extra", "sim_coverage.json")
    rows = []
    a = s["scenarios"]["l0_auditor_copies_trace"]["estimators"]
    for k, label in (
        ("ll_independence@trace+proxy+env+auditor", "auditor treated as independent"),
        ("ll_bic@trace+proxy+env+auditor", "auditor dependence selected"),
    ):
        m = a[k]
        rows.append([tt("l0_auditor_copies_trace"), label, cov(m), wid(m)])
    e = s["scenarios"]["l2_env_blind"]["estimators"]
    for g in (1, 2, 4, 8):
        m = e[f"anchor_g{g}@trace+proxy+env"]
        rows.append([tt("l2_env_blind"), f"$\\Gamma = {g}$", cov(m), wid(m)])
    table(
        "sim_extra",
        "llrr",
        ["scenario", "estimator", "coverage", "width"],
        rows,
        f"Simulator rows quoted in the text. {s['reps']} replicates, seed {s['seed']}, N=200. "
        "Source: \\texttt{artifacts/sim\\_coverage.json}.",
    )


def configs() -> None:
    seen: dict[str, dict] = {}
    for rel in (
        "thinning/long-30.bootstrap.json",
        "thinning/confirm.json",
        "thinning/confirm-mnar.json",
        "thinning/confirm-mnar-hidden.json",
        "thinning/confirm-falsepos.json",
    ):
        d = load(rel)
        if not d:
            continue
        for v in d["configs"].values():
            c = v["config"]
            seen.setdefault(c["name"], c)
    if not seen:
        return placeholder("configs", "thinning/*.json")
    rows = []
    for name, c in seen.items():
        notes = []
        if c.get("rho"):
            notes.append(f"$\\rho = {c['rho']:g}$")
        if c.get("anti"):
            notes.append("exclusive")
        if c.get("op_bias"):
            ops = ", ".join(tt(o) for o, _ in c["op_bias"])
            notes.append(f"drop $\\times{c['op_bias'][0][1]:g}$ for {ops}")
        if c.get("hidden_mult") and c.get("hidden_mult") != 1:
            notes.append(
                f"drop $\\times{c['hidden_mult']:g}$ for every {HIDDEN_MOD}rd action"
                + (", W3 blind to it" if c.get("hidden_env_blind") else "")
            )
        rows.append(
            [
                tt(name),
                f"{c['p_gateway_drop']:.2f}",
                f"{c['p_trace_drop']:.2f}",
                c["env_view"],
                ", ".join(notes) or "independent",
            ]
        )
    table(
        "configs",
        "lrrlp{5.2cm}",
        ["configuration", "gateway drop", "trace drop", "env view", "loss coupling"],
        rows,
        "Every loss configuration in this paper, read from the artifacts that ran it.",
    )


def mnar_strat() -> None:
    m = load("thinning/confirm-mnar-strat.json")
    h = load("thinning/confirm-mnar-hidden.json")
    if not (m and h):
        return placeholder("mnar_strat", "thinning/confirm-mnar-strat.json")
    rows = []
    for src, cfg, key in (
        (m, "fin_mid_mnar", "loss keyed on op (observed)"),
        (m, "fin_mid_mnar_rho100", "same, coupled"),
        (h, "full_mid_hidden", "loss keyed on a hidden id"),
        (h, "full_mid_hidden_rho100", "same, coupled"),
    ):
        e = src["configs"][f"{cfg}/signature"]["estimators"]
        cells = [key, *(cov(e[k]) for k in FLOOR)]
        for k in ("ll_bic", "strat_bic"):
            x = e[k]
            cells += [cov(x), f"{x['unbounded_rate']:.2f}", f"{x['detects_gap']:.2f}"]
        rows.append(cells)
    table(
        "mnar_strat",
        "lrrrrrrrrr",
        [
            "loss",
            *(tt(k) for k in FLOOR),
            tt("ll_bic"),
            "refuses",
            "gap",
            tt("strat_bic"),
            "refuses",
            "gap",
        ],
        rows,
        "Coverage, the share of replicates reported unbounded, and gap detection, at a "
        "1.8$\\times$ multiplier, one loss seed, signature linkage. Exploratory. "
        "The floor columns are coverage. "
        + FLOOR_NOTE
        + "Sources: \\texttt{confirm-mnar-strat.json}, \\texttt{confirm-mnar-hidden.json}.",
        fit=True,
    )


def falsepos() -> None:
    c = load("thinning/confirm-falsepos.json")
    if not c:
        return placeholder("falsepos", "thinning/confirm-falsepos.json")
    rows = []
    for cfg in ("light", "anti_full", "anti_fin"):
        for k in (*FLOOR, "ll_independence", "ll_bic", "strat_bic"):
            cells = [tt(cfg) if k == FLOOR[0] else "", tt(k)]
            for lk in ("oracle", "signature"):
                m = c["configs"][f"{cfg}/{lk}"]["estimators"][k]
                cells += [f"{m['detects_gap']:.2f}", f"{m['bias']:+.1f}"]
            rows.append(cells)
    table(
        "falsepos",
        "llrrrr",
        ["config", "estimator", "false gap", "bias", "false gap", "bias"],
        rows,
        "Nothing is hidden by construction under \\texttt{anti}: the gateway and trace never "
        "lose the same action. ``False gap'' is the share of replicates whose lower end exceeds "
        "the union. First pair of columns: oracle linkage; second: effect-signature linkage. "
        + FLOOR_NOTE
        + "Source: \\texttt{artifacts/thinning/confirm-falsepos.json}.",
    )


def precision() -> None:
    d = load("robustness/precision.json")
    if not d:
        return placeholder("precision", "robustness/precision.json")
    rows = []
    for run, label in (("confirm", "registered, 21"), ("confirm-plus-supp", "restored, 24")):
        for lk in ("oracle", "signature"):
            c = d["runs"][run][f"fin_mid/{lk}"]
            b, i = c["ll_bic"], c["ll_independence"]
            w12 = c["ll_bic_selected"].get("W1W2", {"share": 0.0, "coverage": None, "bias": None})
            rows.append(
                [
                    label if lk == "oracle" else "",
                    lk,
                    f"{b['coverage']:.3f} $\\pm$ {b['coverage_mcse']:.3f}",
                    f"{b['bias']:+.2f}",
                    f"{i['coverage']:.3f}",
                    f"{w12['share']:.3f}",
                    "--" if w12["coverage"] is None else f"{w12['coverage']:.3f}",
                    "--" if w12["bias"] is None else f"{w12['bias']:+.2f}",
                ]
            )
    n = (d["seeds"][1] - d["seeds"][0] + 1) * d["reps_per_seed"]
    table(
        "precision",
        "llrrrrrr",
        [
            "pool",
            "linkage",
            tt("ll_bic"),
            "bias",
            tt("ll_independence"),
            "W1:W2 alone",
            "its coverage",
            "its bias",
        ],
        rows,
        f"\\texttt{{fin\\_mid}}, {n} replicates per cell ({d['seeds'][1] - d['seeds'][0] + 1} "
        "fresh loss seeds), both linkages on the same random numbers. ``W1:W2 alone'' is the "
        "share of replicates where BIC selected the model with only the trace--gateway "
        "interaction; ``its coverage'' and ``its bias'' are \\texttt{ll\\_bic}'s on those "
        "replicates. Post hoc. "
        "Source: \\texttt{artifacts/robustness/precision.json}.",
        fit=True,
    )


def mnar_dose() -> None:
    d = load("robustness/mnar-dose.json")
    if not d:
        return placeholder("mnar_dose", "robustness/mnar-dose.json")
    rows = []
    for m in ("1", "1.1", "1.2", "1.3", "1.4", "1.6", "1.8"):
        o, g = d["op_keyed"][f"{m}/oracle"], d["op_keyed"][f"{m}/signature"]
        st = g["strat_bic"]
        rows.append(
            [
                f"{m}$\\times$",
                f"{g['ll_bic']['hidden']:.1f}",
                cov(o["ll_bic"]),
                wid(o["ll_bic"]),
                cov(g["ll_bic"]),
                wid(g["ll_bic"]),
                cov(st),
                f"{st['unbounded_rate']:.2f}",
                "--"
                if st["coverage_among_finite"] is None
                else f"{st['coverage_among_finite']:.3f}",
                str(st["n_finite"]),
            ]
        )
    table(
        "mnar_dose",
        "rrrrrrrrrr",
        [
            "drop $\\times$",
            "hidden",
            tt("ll_bic") + " oracle",
            "width",
            tt("ll_bic"),
            "width",
            tt("strat_bic"),
            "refuses",
            "finite cover",
            "finite $n$",
        ],
        rows,
        "Both logs' drop rate multiplied for \\texttt{update\\_customer} and "
        "\\texttt{write\\_file}, the operations the financial env view cannot see; "
        f"\\texttt{{fin\\_mid}} base, {d['reps']} replicates per dose. Signature linkage except "
        "the third and fourth columns. \\texttt{strat\\_bic}'s coverage counts a refusal as "
        "covering; ``finite cover'' is its coverage among its bounded intervals. Exploratory. "
        "Source: \\texttt{artifacts/robustness/mnar-dose.json}.",
        fit=True,
    )


def hidden_key() -> None:
    d = load("robustness/mnar-dose.json")
    if not d:
        return placeholder("hidden_key", "robustness/mnar-dose.json")
    rows = []
    for key, w3, m in (
        ("1/w3_blind", "blind", "1"),
        ("1.2/w3_blind", "blind", "1.2"),
        ("1.8/w3_blind", "blind", "1.8"),
        ("1.2/w3_sees", "sees", "1.2"),
        ("1.8/w3_sees", "sees", "1.8"),
    ):
        c = d["hidden_key"][key]
        rows.append(
            [
                w3,
                f"{m}$\\times$",
                f"{c['ll_bic']['hidden']:.1f}",
                cov(c["ll_bic"]),
                cov(c["strat_bic"]),
                f"{c['strat_bic']['unbounded_rate']:.2f}",
                "--"
                if c["strat_bic"]["coverage_among_finite"] is None
                else f"{c['strat_bic']['coverage_among_finite']:.3f}",
                str(c["strat_bic"]["n_finite"]),
            ]
        )
    table(
        "hidden_key",
        "lrrrrrrr",
        [
            "W3 on keyed actions",
            "logs' drop $\\times$",
            "hidden",
            tt("ll_bic"),
            tt("strat_bic"),
            "refuses",
            "finite cover",
            "finite $n$",
        ],
        rows,
        "Every third ledger id is keyed; full env view, base drop 0.5, signature linkage, "
        f"{d['reps']} replicates. \\texttt{{strat\\_bic}}'s coverage counts a refusal as "
        "covering; ``finite cover'' is its coverage among its bounded intervals. Exploratory. "
        "Source: \\texttt{artifacts/robustness/mnar-dose.json}.",
    )


def falsegap() -> None:
    d = load("robustness/falsegap-battery.json")
    if not d:
        return placeholder("falsegap", "robustness/falsegap-battery.json")
    rows = []
    for run, p in d["pools"].items():
        cells = [tt(run), str(p["n"])]
        for lk in ("oracle", "signature"):
            for env in ("full", "financial"):
                g = [
                    p["configs"][f"anti{r}_{env}/{lk}"]["ll_bic"]["detects_gap"]
                    for r in ("0.2", "0.3", "0.4", "0.5")
                ]
                cells.append(f"{min(g):.2f}--{max(g):.2f}")
        nulls = [v["ll_bic"]["detects_gap"] for k, v in p["configs"].items() if "complete" in k]
        cells.append(f"{max(nulls):.2f}")
        rows.append(cells)
    table(
        "falsegap",
        "lrrrrrr",
        [
            "pool",
            "N",
            "oracle, full",
            "oracle, fin.",
            "signature, full",
            "signature, fin.",
            "nulls",
        ],
        rows,
        "Share of replicates where \\texttt{ll\\_bic} claims a gap when nothing is hidden: "
        "range over exclusive-loss drop rates 0.2--0.5, by linkage and env view. ``nulls'' is "
        "the maximum over three independent-loss configurations with one log complete. "
        f"{d['reps']} replicates per cell, seed {d['seed']}. Exploratory. "
        "Source: \\texttt{artifacts/robustness/falsegap-battery.json}.",
        fit=True,
    )


def transfer() -> None:
    h = load("transfer_hypotheses.json")
    d = load("robustness/transfer-precision.json")
    if not (h and d):
        return placeholder("transfer", "robustness/transfer-precision.json")
    rows = []
    for cfg in ("transfer_mid", "transfer_mid_rho100"):
        for lk in ("oracle", "signature"):
            c = d["runs"]["transfer"][f"{cfg}/{lk}"]
            b, i = c["ll_bic"], c["ll_independence"]
            lo, hi = c["ll_bic_coverage_seed_range"]
            rows.append(
                [
                    tt(cfg) if lk == "oracle" else "",
                    lk,
                    f"{b['coverage']:.3f} $\\pm$ {b['coverage_mcse']:.3f}",
                    f"{lo:.2f}--{hi:.2f}",
                    f"{b['bias']:+.2f}",
                    wid(b),
                    cov(i),
                ]
            )
    n = (d["seeds"][1] - d["seeds"][0] + 1) * d["reps_per_seed"]
    table(
        "transfer",
        "llrrrrr",
        ["config", "linkage", tt("ll_bic"), "per seed", "bias", "width", tt("ll_independence")],
        rows,
        f"Infra/ops environment, paid run: {h['episodes']} episodes, N={h['n_true']}. "
        f"{n} replicates per cell ({d['seeds'][1] - d['seeds'][0] + 1} fresh loss seeds), both "
        "linkages on the same random numbers. The registered T1 cell (one seed) is 0.300. "
        "Source: \\texttt{artifacts/robustness/transfer-precision.json}.",
        fit=True,
    )


def transfer_mech() -> None:
    d = load("robustness/transfer-mechanism.json")
    if not d:
        return placeholder("transfer_mech", "robustness/transfer-mechanism.json")
    v = d["runs"]["transfer"]["variants"]
    fl = summary_floor("transfer-mechanism", "robustness/transfer-mechanism.json")
    fl = fl["runs"]["transfer"]["variants"]
    rows = []
    for k, label in (
        ("signature", "signature everywhere"),
        ("exact (oracle)", "exact everywhere"),
        ("exact for all-W3-visible groups", "exact where W3 saw the whole group"),
        ("exact for all-W3-invisible groups", "exact where W3 saw none of the group"),
        ("exact for mixed groups", "exact where W3 saw part of the group"),
        ("exact for all-W3-invisible and mixed groups", "exact wherever W3 missed any"),
        ("exact for undo tickets (deploy-fail, loadtest, debug)", "exact for undo tickets"),
        ("exact for every other ticket", "exact for all other tickets"),
        (
            "signature plus content digest for send_page, write_runbook",
            "signature plus text digests",
        ),
    ):
        m = v[k]
        f = fl[k]
        assert all(f["draw"][x] == m[x] for x in ("reps", "hidden", "mean_w1w2_overlap")), k
        rows.append(
            [label, cov(m), f"{m['bias']:+.2f}", f"{m['mean_w1w2_overlap']:.1f}", *floor_cols(f)]
        )
    table(
        "transfer_mech",
        "lrrrrrrr",
        [
            "records matched",
            "coverage",
            "bias",
            "W1\\&W2 overlap",
            *(tt(f) for f in FLOOR),
            "hidden",
        ],
        rows,
        f"\\texttt{{ll\\_bic}} at {tt(d['config'])}, paid run, "
        f"{v['signature']['reps']} replicates per variant on the same random numbers. A group is "
        "the set of actions sharing one signature in an episode. "
        "Source: \\texttt{artifacts/robustness/transfer-mechanism.json}. "
        + floor_cols_note("transfer-mechanism"),
        compact=True,
    )


def transfer_density() -> None:
    d = load("robustness/transfer-density.json")
    if not d:
        return placeholder("transfer_density", "robustness/transfer-density.json")
    rows = []
    for c in d["cells"].values():
        rows.append(
            [
                str(c["services"]),
                str(c["tickets"]),
                f"{c['invisible_sharing_a_signature_share']:.3f}",
                cov(c["signature"]),
                cov(c["oracle"]),
            ]
        )
    table(
        "transfer_density",
        "rrrrr",
        ["services", "tickets", "colliding", "signature", "oracle"],
        rows,
        f"Scripted agent, {d['episodes_per_cell']} episodes per cell, "
        f"{d['reps_per_seed'] * (d['loss_seeds'][1] - d['loss_seeds'][0] + 1)} replicates. "
        "``colliding'' is the share of W3-invisible actions that share a signature with another "
        "action in the episode. The registered setting is 10 services, 30 tickets. "
        "Source: \\texttt{artifacts/robustness/transfer-density.json}.",
    )


def linkage_arms() -> None:
    d = load("robustness/linkage-arms.json")
    if not d:
        return placeholder("linkage_arms", "robustness/linkage-arms.json")
    arms = ("signature", "digest", "callid", "callid_lastwriter", "oracle")
    rows = []
    for run, cfg, label in (
        ("confirm", "fin_mid", "back-office, financial view"),
        ("confirm-plus-supp", "fin_mid", "same, restored pool"),
        ("confirm", "full_mid", "back-office, full view"),
        ("long-30", "full_sampled", "same, exploratory pool, sampled"),
        ("transfer", "transfer_mid", "infra"),
        ("transfer", "transfer_mid_rho100", "infra, coupled"),
    ):
        cells = [cov(d["cells"][f"{run}/{cfg}/{a}"]["ll_bic"]) for a in arms]
        rows.append([label, tt(cfg)] + cells)
    for run, label in (("confirm", "back-office"), ("transfer", "infra")):
        for score in ("false gap", "coverage"):
            cells = []
            for a in arms:
                vals = [
                    c["ll_bic"]["detects_gap" if score == "false gap" else "coverage"]
                    for k, c in d["cells"].items()
                    if k.startswith(f"{run}/anti") and k.endswith(f"/{a}")
                ]
                cells.append(f"{min(vals):.2f}--{max(vals):.2f}")
            rows.append([f"{label}, nothing hidden" if score == "false gap" else "", score] + cells)
    p, q = d["seeds"]["precise"], d["seeds"]["quick"]
    table(
        "linkage_arms",
        "llrrrrr",
        ["setting", "config / score", "signature", "digest", "call id", "last writer", "exact"],
        rows,
        "Coverage of \\texttt{ll\\_bic} under five ways of building the capture table. "
        "``digest'' keeps the content digest the logs already store; ``call id'' links trace "
        "and gateway by the provider's tool-call id and attaches the env diff by signature; "
        "``last writer'' attaches the env diff's end-state row for an overwritten field to the "
        "latest logged call on it; ``exact'' is the ledger id, which no auditor has. "
        f"Held-out cells: {(p[1] - p[0] + 1) * d['reps_per_seed']} replicates, on loss seeds "
        "different from Table~\\ref{tab:precision}. Nothing-hidden rows: ranges over "
        "exclusive-loss rates 0.2--0.5 (both env views in back-office), "
        f"{(q[1] - q[0] + 1) * d['reps_per_seed']} replicates each. Post hoc. "
        "Source: \\texttt{artifacts/robustness/linkage-arms.json}.",
        fit=True,
    )


def bursts() -> None:
    d = load("robustness/burst-loss.json")
    if not d:
        return placeholder("bursts", "robustness/burst-loss.json")
    rows = []
    for key, label in (
        ("confirm/financial/indep", "back-office, financial view"),
        ("confirm/financial/joint", "same, one outage for both logs"),
        ("confirm/full/indep", "back-office, full view"),
        ("long-30/financial/indep", "back-office exploratory pool"),
        ("transfer/full/indep", "infra"),
    ):
        rows.append([label] + [cov(d["cells"][f"{key}/w{w}"]["ll_bic"]) for w in (1, 2, 3, 6, 12)])
    table(
        "bursts",
        "lrrrrr",
        ["loss", "$w=1$", "2", "3", "6", "12"],
        rows,
        "Coverage of \\texttt{ll\\_bic} when each block of $w$ consecutive actions is dropped "
        f"with probability {d['p_drop']}; $w=1$ is per-record loss. Exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per cell. "
        "Exploratory. Source: \\texttt{artifacts/robustness/burst-loss.json}.",
    )


def overdispersion() -> None:
    d = load("robustness/overdispersion.json")
    if not d:
        return placeholder("overdispersion", "robustness/overdispersion.json")
    rows = []
    for key, label in (
        ("heldout/confirm/fin_mid/oracle", "per-record loss, \\texttt{fin\\_mid}"),
        ("heldout/confirm/fin_mid_rho100/oracle", "coupled, \\texttt{fin\\_mid\\_rho100}"),
        ("heldout/transfer/transfer_mid/oracle", "infra, \\texttt{transfer\\_mid}"),
        ("heldout/transfer/transfer_mid_rho100/oracle", "infra, coupled"),
        ("burst/confirm/financial/indep/w3", "bursts, $w = 3$"),
        ("burst/confirm/financial/indep/w12", "bursts, $w = 12$"),
        ("burst/long-30/financial/indep/w12", "bursts, $w = 12$, exploratory pool"),
        ("burst/transfer/full/indep/w12", "bursts, $w = 12$, infra"),
        ("burst/confirm/financial/joint/w12", "joint bursts, $w = 12$"),
        ("mnar/confirm/op_x1.2/oracle", "action-dependent, 1.2$\\times$"),
        ("heldout/confirm/fin_mid/signature", "per-record, signature matching"),
    ):
        c = d["cells"][key]
        cells = [label, f"{c['mean_phi']:.1f}"]
        for e in ("ll_bic", "ll_bic_qp", "ll_independence", "ll_independence_qp"):
            cells.append(f"{cov(c[e])} ({wid(c[e])})")
        rows.append(cells)
    table(
        "overdispersion",
        "lrrrrr",
        [
            "loss",
            "$\\hat\\phi$",
            tt("ll_bic"),
            "quasi",
            tt("ll_independence"),
            "quasi",
        ],
        rows,
        "Coverage (mean width) of the plain profile interval and the quasi-Poisson one, whose "
        "likelihood-ratio cutoff is scaled by the Pearson dispersion $\\hat\\phi$ of the "
        "selected model (for \\texttt{ll\\_bic}) or of the independence model. "
        "$\\hat\\phi$ shown is the selected model's mean. Back-office unless marked; exact "
        f"matching unless marked; {(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} "
        "replicates per row, on loss seeds different from Table~\\ref{tab:bursts}. Post hoc. "
        "Source: \\texttt{artifacts/robustness/overdispersion.json}.",
        fit=True,
    )


def episode_dispersion() -> None:
    d = load("robustness/episode-dispersion.json")
    if not d:
        return placeholder("episode_dispersion", "robustness/episode-dispersion.json")
    rows = []
    for key, label in (
        ("perrecord/confirm/fin_mid/oracle", "per-record, \\texttt{fin\\_mid}"),
        ("perrecord/transfer/transfer_mid/oracle", "per-record, infra"),
        ("coupled/confirm/fin_mid_rho50/oracle", "half coupled"),
        ("coupled/confirm/fin_mid_rho100/oracle", "fully coupled"),
        ("coupled/transfer/transfer_mid_rho100/oracle", "fully coupled, infra"),
        ("burst/confirm/financial/indep/w3", "bursts, $w = 3$"),
        ("burst/confirm/financial/indep/w12", "bursts, $w = 12$"),
        ("burst/long-30/financial/indep/w12", "bursts, $w = 12$, exploratory pool"),
        ("burst/transfer/full/indep/w12", "bursts, $w = 12$, infra"),
        ("burst/confirm/financial/joint/w12", "one outage for both logs, $w = 12$"),
        ("burst/transfer/full/indep/w12/signature", "bursts, infra, signature matching"),
        ("small/confirm/burst_w12/k8", "bursts, 8-episode audit"),
        ("mnar/confirm/op_x1.2/oracle", "action-dependent, 1.2$\\times$"),
        ("perrecord/transfer/transfer_mid/signature", "per-record, infra, signature matching"),
    ):
        c = d["cells"][key]
        cells = [label, f"{c['mean_phi_hom']:.1f}"]
        for e in ("ll_bic", "ll_independence_qp", "ll_qbic_hom"):
            cells.append(f"{cov(c[e])} ({wid(c[e])})")
        cells.append(f"{c['ll_qbic_hom']['detects_gap']:.2f}")
        rows.append(cells)
    table(
        "episode_dispersion",
        "lrrrrr",
        [
            "loss",
            "$\\hat\\phi_{\\mathrm{ep}}$",
            tt("ll_bic"),
            "quasi, indep.",
            "quasi, episodes",
            "gap",
        ],
        rows,
        "Coverage (mean width) of the plain interval; of the quasi-Poisson interval with its "
        "dispersion from the independence fit; and of the interval whose dispersion "
        "$\\hat\\phi_{\\mathrm{ep}}$ comes from variation between episodes, used both to select "
        "the model (QBIC) and to scale the cutoff. ``gap'' is that interval's gap detection. "
        "Back-office unless marked, exact matching unless marked, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per row. Post hoc. "
        "Source: \\texttt{artifacts/robustness/episode-dispersion.json}.",
        fit=True,
    )


def interval_comparison() -> None:
    d = load("robustness/interval-comparison.json")
    if not d:
        return placeholder("interval_comparison", "robustness/interval-comparison.json")
    rows = []
    for key, label in (
        ("perrecord/confirm", "per-record"),
        ("perrecord/long-60", "per-record, long-60"),
        ("perrecord/backoffice+infra/full", "per-record, both environments pooled"),
        ("coupled/confirm/rho100", "fully coupled"),
        ("burst/confirm/w12", "bursts, $w = 12$"),
        ("burst/long-60/w12", "bursts, $w = 12$, long-60"),
        ("burst/transfer/w12", "bursts, $w = 12$, infra"),
        ("joint/confirm/w12", "one outage for both logs"),
        ("joint/long-60/w12", "one outage for both logs, long-60"),
        ("burst/confirm/full/w12", "bursts, full view, little hidden"),
        ("session/both/confirm", "session-level rates, both logs"),
        ("session/shared/confirm/full", "session quality shared by all three"),
        ("session/shared/transfer/full", "same, infra"),
    ):
        c = d["cells"][key]
        cells = [label, f"{c['mean_phi_ep']:.1f}"]
        for e in ("ll_bic", "ll_qbic_hom", "ll_bic_hom"):
            cells.append(f"{cov(c[e])} ({wid(c[e])}, {c[e]['detects_gap']:.2f})")
        rows.append(cells)
    table(
        "interval_comparison",
        "lrrrr",
        ["loss", "$\\hat\\phi_{\\mathrm{ep}}$", tt("ll_bic"), tt("ll_qbic_hom"), tt("ll_bic_hom")],
        rows,
        "Coverage (mean width, gap detection). \\texttt{ll\\_qbic\\_hom} selects the model by "
        "QBIC on the between-episode dispersion $\\hat\\phi_{\\mathrm{ep}}$ and scales the "
        "cutoff by it; \\texttt{ll\\_bic\\_hom} keeps \\texttt{ll\\_bic}'s model and only "
        "scales the cutoff, so it never covers less than \\texttt{ll\\_bic}. "
        "Back-office financial view unless marked, exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per row. Post hoc. "
        "Source: \\texttt{artifacts/robustness/interval-comparison.json}.",
        fit=True,
    )


def session_and_phase() -> None:
    d = load("robustness/session-and-phase.json")
    if not d:
        return placeholder("session_and_phase", "robustness/session-and-phase.json")
    rows = []

    def fmt(m):
        return f"{cov(m)} ({wid(m)}, {m['detects_gap']:.2f})"

    for key, label in (
        ("phase/long-60/actual", "bursts, long-60, actual order"),
        ("phase/long-60/shuffled", "same, action order shuffled"),
        ("phase/long-120/actual", "bursts, long-120, actual order"),
        ("phase/long-120/shuffled", "same, action order shuffled"),
        ("outage/confirm/indep", "whole-session outages"),
        ("outage/long-60/indep", "same, long-60"),
        ("outage/transfer/joint", "same, joint, infra"),
    ):
        c = d["cells"][key]
        rows.append(
            [label, f"{c['ll_bic']['hidden']:.1f}", fmt(c["ll_bic"]), fmt(c["ll_bic_hom"]), "", ""]
        )
    for key, label in (
        ("shared/confirm", "session quality shared by all three"),
        ("shared/transfer", "same, infra"),
    ):
        c = d["cells"][key]
        rows.append(
            [
                label,
                f"{c['ll_bic']['hidden']:.1f}",
                fmt(c["ll_bic"]),
                fmt(c["ll_bic_hom"]),
                fmt(c["lc_gated"]),
                fmt(c["tier_bic"]),
            ]
        )
    n = (d["seeds"][1] - d["seeds"][0] + 1) * d["reps_per_seed"]
    n_slow = (d["seeds_slow"][1] - d["seeds_slow"][0] + 1) * d["reps_per_seed"]
    table(
        "session_and_phase",
        "lrrrrr",
        ["loss", "hidden", tt("ll_bic"), tt("ll_bic_hom"), tt("lc_gated"), tt("tier_bic")],
        rows,
        "Coverage (mean width, gap detection). Bursts are blocks of 12; ``shuffled'' permutes "
        "the order of actions inside each episode before the blocks fall. A whole-session "
        "outage drops a log for a whole episode with probability one half. "
        "\\texttt{tier\\_bic} ranks episodes by how many actions the logs saw and stratifies "
        f"on six tiers. Exact matching; {n} replicates per row, {n_slow} for the last two. "
        "Post hoc. Source: \\texttt{artifacts/robustness/session-and-phase.json}.",
        fit=True,
    )


def controls() -> None:
    d = load("robustness/final-controls.json")
    if not d:
        return placeholder("controls", "robustness/final-controls.json")
    rows = []

    def fmt(m):
        return f"{cov(m)} ({m['bias']:+.1f})"

    for run, label in (
        ("confirm", "confirmatory pool"),
        ("long-60", "long-60"),
        ("long-120", "long-120"),
        ("transfer", "infra"),
    ):
        cells = [label]
        for mode in ("actual", "visperm", "shuffle"):
            cells.append(fmt(d["cells"][f"burst/{run}/{mode}"]["ll_bic"]))
        cells.append(cov(d["cells"][f"burst/{run}/actual"]["ll_bic_hom"]))
        rows.append(cells)
    table(
        "controls",
        "lrrrr",
        [
            "bursts, $w = 12$",
            "actual",
            "diff's view permuted",
            "order shuffled",
            tt("ll_bic_hom") + ", actual",
        ],
        rows,
        "Coverage (bias) of \\texttt{ll\\_bic} under blocks of 12 lost actions, with the "
        "episode as recorded; with which actions the env diff sees permuted across the "
        "episode, order kept; and with the order of actions shuffled. Infra has no configured "
        "view, so its permuted column differs from the actual one only by random draws. "
        "Exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per cell, on "
        "loss seeds different from the burst sweep and the interval comparison. "
        "Post hoc. Source: \\texttt{artifacts/robustness/final-controls.json}.",
        fit=True,
    )


def burst_seeds() -> None:
    """One burst cell, ll_bic at w = 12, on every disjoint loss-seed set that ran it."""
    # Whole paths, so scripts/floor_report.py reads this table's sources as these five
    # files and not as every artifact under robustness/.
    sources = (
        "robustness/burst-loss.json",
        "robustness/overdispersion.json",
        "robustness/episode-dispersion.json",
        "robustness/interval-comparison.json",
        "robustness/final-controls.json",
    )
    cols = []  # (name, seeds, reps, confirm, long30, infra)
    for rel in sources:
        name = Path(rel).stem
        d = load(rel)
        if not d:
            return placeholder("burst_seeds", rel)
        c = d["cells"]
        long30 = None
        if name == "burst-loss":
            conf, long30, infra = (
                c["confirm/financial/indep/w12"],
                c["long-30/financial/indep/w12"],
                c["transfer/full/indep/w12"],
            )
        elif name in ("overdispersion", "episode-dispersion"):
            conf = c["burst/confirm/financial/indep/w12"]
            long30 = c["burst/long-30/financial/indep/w12"]
            infra = c["burst/transfer/full/indep/w12"]
        elif name == "interval-comparison":
            conf, infra = c["burst/confirm/w12"], c["burst/transfer/w12"]
        else:
            conf, infra = c["burst/confirm/actual"], c["burst/transfer/actual"]
        lo, hi = d["seeds"]
        cols.append(
            (
                name,
                f"{lo}--{hi}",
                (hi - lo + 1) * d["reps_per_seed"],
                conf["ll_bic"]["coverage"],
                None if long30 is None else long30["ll_bic"]["coverage"],
                infra["ll_bic"]["coverage"],
            )
        )

    def f(x):
        return "--" if x is None else f"{x:.3f}"

    rows = [[tt(n) + "\\texttt{.json}", sd, str(r), f(a), f(b), f(c)] for n, sd, r, a, b, c in cols]

    def span(i):
        v = [c[i] for c in cols if c[i] is not None]
        return f"{min(v):.3f}--{max(v):.3f}"

    rows.append(["range", "", "", span(3), span(4), span(5)])
    table(
        "burst_seeds",
        "llrrrr",
        ["artifact", "loss seeds", "replicates", "back-office", "back-office, long-30", "infra"],
        rows,
        "Coverage of \\texttt{ll\\_bic} at $w = 12$ under blocks of consecutive lost actions, "
        "exact matching, on every disjoint set of loss "
        "seeds that ran the cell. Back-office has the financial view; infra has no "
        "configured view. Only the first three ran \\texttt{long-30}. The first row is "
        "Table~\\ref{tab:bursts}. Post hoc.",
        fit=True,
    )


def outages() -> None:
    d = load("robustness/final-controls.json")
    if not d:
        return placeholder("outages", "robustness/final-controls.json")
    rows = []
    for mode, label in (
        ("gateway_trace", "gateway and trace, independently"),
        ("all_three_independent", "all three, independently"),
        ("gateway_with_diff", "gateway with the diff, trace independent"),
        ("bad_session", "bad sessions hit all three"),
        ("cascade", "cascade, gateway to trace to diff"),
        ("all_three_together", "all three together"),
    ):
        cells = [label]
        for run in ("confirm", "transfer"):
            c = d["cells"][f"outage/{run}/{mode}"]
            cells.append(f"{cov(c['ll_bic'])} / {cov(c['ll_bic_hom'])}")
        rows.append(cells)
    table(
        "outages",
        "lrr",
        ["logs down for a whole session", "back-office", "infra"],
        rows,
        "Coverage of \\texttt{ll\\_bic} / \\texttt{ll\\_bic\\_hom} when logs are down for whole "
        "sessions. Exact matching, "
        f"{(d['seeds'][1] - d['seeds'][0] + 1) * d['reps_per_seed']} replicates per cell. "
        "Post hoc. Source: \\texttt{artifacts/robustness/final-controls.json}.",
    )


def quasi_short() -> None:
    d = load("robustness/interval-comparison.json")
    if not d:
        return placeholder("quasi_short", "robustness/interval-comparison.json")
    rows = []
    for key, label in (
        ("perrecord/confirm", "per-record, back-office"),
        ("perrecord/backoffice+infra/full", "per-record, both pooled"),
        ("burst/confirm/w12", "bursts, back-office"),
        ("burst/long-60/w12", "bursts, long-60"),
        ("burst/transfer/w12", "bursts, infra"),
        ("session/shared/confirm/full", "shared session quality"),
    ):
        c = d["cells"][key]
        row = [label]
        for name in ("ll_bic", "ll_bic_hom", "ll_qbic_hom"):
            e = c[name]
            row.append(f"{e['coverage']:.3f} ({e['mean_width']:.1f})")
        row.append(f"{c['ll_bic_hom']['detects_gap']:.2f}")
        rows.append(row)
    table(
        "quasi_short",
        "lrrrr",
        ["", tt("ll_bic"), "interval only", "selection too", "gap, interval only"],
        rows,
        "Coverage (mean width) of the plain interval and of two quasi-likelihood corrections: "
        "widening BIC's interval, and also using the dispersion to select the model. Last "
        "column: gap detection of the interval-only version. ``both pooled'' fits back-office "
        "and infra together under the full view; under shared session quality each episode "
        "draws one loss rate, uniform on 0.1--0.9, shared by all three logs. Exact matching, "
        "1000 replicates per cell, loss seeds differ from Table~\\ref{tab:controls}. Post hoc. "
        "Source: \\texttt{artifacts/robustness/interval-comparison.json}.",
    )


def linkage_short() -> None:
    d = load("robustness/linkage-arms.json")
    if not d:
        return placeholder("linkage_short", "robustness/linkage-arms.json")
    arms = ("signature", "callid", "oracle")
    rows = []
    for run, cfg, label in (
        ("confirm", "fin_mid", "back-office, registered view"),
        ("confirm", "full_mid", "back-office, full view"),
        ("transfer", "transfer_mid", "infra"),
    ):
        rows.append([label] + [cov(d["cells"][f"{run}/{cfg}/{a}"]["ll_bic"]) for a in arms])
    for run, view, label in (
        ("confirm", "_financial", "back-office, registered view"),
        ("confirm", "_full", "back-office, full view"),
        ("transfer", "", "infra"),
    ):
        cells = []
        for a in arms:
            vals = [
                c["ll_bic"]["detects_gap"]
                for k, c in d["cells"].items()
                if k.startswith(f"{run}/anti") and k.endswith(f"{view}/{a}")
            ]
            cells.append(f"{max(vals):.2f}")
        rows.append([f"false gaps, {label}"] + cells)
    table(
        "linkage_short",
        "lrrr",
        ["", "signature", "shared call id", "exact"],
        rows,
        "Top: coverage of \\texttt{ll\\_bic} under three linkages, per-record loss; the "
        "full-view row is not a held-out configuration. Bottom: the worst share of replicates "
        "claiming a gap when nothing is hidden, over exclusive-loss rates 0.2--0.5. Loss seeds "
        "differ from Table~\\ref{tab:precision}. Post hoc. "
        "Source: \\texttt{artifacts/robustness/linkage-arms.json}.",
    )


def cheaper_checks() -> None:
    d = load("robustness/baselines.json")
    if not d:
        return placeholder("cheaper_checks", "robustness/baselines.json")
    cols = (
        *((k, tt(k)) for k in FLOOR),
        ("ll_bic", tt("ll_bic")),
        ("chapman_w1w3", "Chapman W1$\\times$W3"),
        ("chapman_w1w2", "Chapman W1$\\times$W2"),
        ("seq_gap", "max sequence"),
        ("seq_gap_tail", "sequence, tail-corrected"),
        ("canary_joint@episode_mix", "canaries, $k = 5$"),
    )
    rows = []
    for key, label in (
        ("per_record", "per-record loss"),
        ("coupled_rho100", "trace and gateway fully coupled"),
        ("mnar_op_x1.2", "loss on unseen operations, 1.2 times"),
        ("mnar_op_x1.8", "loss on unseen operations, 1.8 times"),
        ("hidden_key_x1.8", "every third action lost, 1.8 times"),
        ("burst_w12", "bursts, $w = 12$"),
        ("shared_quality_fin", "session quality shared by all three"),
        ("bypass_b0.05/fin_mid", "gateway-only bypass, 5\\% of actions"),
        ("bypass_b0.2/fin_mid", "gateway-only bypass, 20\\% of actions"),
    ):
        cell = d["cells"][key]["linkage"]["oracle"]["estimators"]
        row = [label]
        for est, _ in cols:
            if est == "canary_joint@episode_mix" and key == "hidden_key_x1.8":
                est = "canary_joint@inside_key"
            if est not in cell:
                row.append("--")
                continue
            m = cell[est]
            row.append(f"{cov(m)} ({wid(m)})")
        rows.append(row)
    table(
        "cheaper_checks",
        "lrrrrrrrrr",
        ["loss"] + [c for _, c in cols],
        rows,
        "Coverage (mean width), back-office, exact matching, "
        f"{d['cells']['per_record']['reps']} replicates per row (loss seeds "
        f"{d['seeds'][0]}--{d['seeds'][1]}), the confirmatory episodes resampled with "
        "replacement. Financial env view, except the every-third-action row, which uses "
        "the full view. The sequence number is the action's position in the gateway's "
        "complete log, assumed never lost. Canaries are $k$ known actions per episode with "
        "the real operation mix, thinned by the same loss draw; each has a record for all "
        "three witnesses before loss (inside the loss key in the third-action row). Canaries "
        "were not run with bypass. The bypass rows drop gateway records only, whereas in the "
        "live bypass environment the trace misses those actions too, so they say nothing "
        "about \\texttt{ll\\_bic} under real bypass. Post hoc. "
        + FLOOR_NOTE
        + "Source: \\texttt{artifacts/robustness/baselines.json}.",
        fit=True,
    )


CANARY_FLOOR = "floor/canary/baselines.json"
CANARY_LL = "ll_bic@canary_world"


def canary_floor(rel: str) -> dict | None:
    """The floor drawn on the canary arm's own draws of `rel` (scripts/floor_rows_canary.py,
    D167), read only while `rel` is still the file those rows were matched against."""
    import hashlib

    p = ART / "floor" / "canary" / Path(rel).name
    if not p.exists():
        return None
    doc = json.loads(p.read_text())
    assert doc["source"] == f"artifacts/{rel}" and doc["refit"] and not doc["only"], rel
    assert doc["source_sha256"] == hashlib.sha256((ART / rel).read_bytes()).hexdigest(), (
        f"artifacts/{rel} changed since {p.relative_to(ROOT)} was drawn"
    )
    return doc["rows"]


def cheaper_canary() -> None:
    d = load("robustness/baselines.json")
    drawn = canary_floor("robustness/baselines.json")
    if not (d and drawn):
        return placeholder("cheaper_canary", "robustness/baselines.json")
    rows = []
    refitted = []
    for key, est, label in (
        ("per_record_k1", "canary_joint@episode_mix", "per-record, $k = 1$"),
        ("per_record_k2", "canary_joint@episode_mix", "per-record, $k = 2$"),
        ("per_record", "canary_joint@episode_mix", "per-record, $k = 5$"),
        ("per_record_k10", "canary_joint@episode_mix", "per-record, $k = 10$"),
        ("per_record_k20", "canary_joint@episode_mix", "per-record, $k = 20$"),
        ("mnar_op_x1.8", "canary_joint@episode_mix", "1.8 times, matched mix"),
        ("mnar_op_x1.8", "canary_joint@uniform_mix", "1.8 times, uniform mix"),
        ("hidden_key_x1.8", "canary_joint@inside_key", "third-action loss, canaries in the key"),
        ("hidden_key_x1.8", "canary_joint@outside_key", "third-action loss, canaries outside it"),
    ):
        cell = d["cells"][key]["linkage"]["oracle"]["estimators"]
        # The floor and `ll_bic` of the draw this row's canaries were thinned on: the
        # variant's own. The drawn row is held to the stored canary block it was matched on.
        c = drawn[key]["linkage"]["oracle"][est.split("@")[1]]
        assert est in c["draw"]["stored_blocks_matched"], (key, est)
        assert c["draw"]["reps"] == cell[est]["reps"] and c["draw"]["hidden"] == cell[est]["hidden"]
        ll = c[CANARY_LL]
        if ll["stored"]:
            assert ll["block"] == cell[CANARY_LL], (key, est)
        else:
            # The battery kept one `ll_bic@canary_world` per cell, the last variant's; this
            # row's draw is an earlier variant's and its fit is in no stored artifact.
            assert ll["block"] != cell[CANARY_LL] and ll["block"]["hidden"] == cell[est]["hidden"]
            refitted.append((label, cell[CANARY_LL]))
        m, b = cell[est], ll["block"]
        rows.append(
            [
                label,
                f"{cov(m)} ({wid(m)}, {m['detects_gap']:.2f})",
                f"{cov(b)} ({wid(b)}, {b['detects_gap']:.2f})" + ("" if ll["stored"] else "$^{*}$"),
                *floor_cols(c),
            ]
        )
    assert len(refitted) == 2, refitted
    was = "; ".join(
        f"{label}: {cov(b)} ({wid(b)}, {b['detects_gap']:.2f})" for label, b in refitted
    )
    table(
        "cheaper_canary",
        "lrrrrrr",
        ["canaries", "canary estimate", tt("ll_bic") + ", same draw", *(tt(f) for f in FLOOR)]
        + ["hidden"],
        rows,
        "Coverage (mean width, gap detection), exact matching, 500 replicates per row, $k$ "
        "canaries per episode. The matched mix draws canaries from the episode's own "
        "operations, the uniform mix draws each operation equally, and canaries outside the "
        "key sit on actions the loss rule does not touch. The last four columns are the "
        "floor (AGENTS.md rule 5) on the same draw as the two columns before them, as "
        "coverage, and the mean count no witness saw: the trace's own count, the count of "
        "what any witness saw, and that count as a lower bound, which has no upper end in "
        "any replicate. The battery thins each replicate again for each kind of canary and "
        "stored the floor for none of those draws; the three rows were drawn again from its "
        "seeds and matched to the stored canary blocks "
        "(\\texttt{scripts/floor\\_rows\\_canary.py}, D167). $^{*}$ The battery kept one "
        "\\texttt{ll\\_bic} block per loss, that of the kind of canary it ran last, and "
        "earlier versions of this table printed that block in both rows of the loss "
        f"({was}). The marked figures are \\texttt{{ll\\_bic}} fitted again on the row's own "
        "draw; the unmarked ones are the stored blocks, which the same refit reproduces. "
        "Post hoc. Sources: \\texttt{artifacts/robustness/baselines.json}, "
        "\\texttt{artifacts/floor/canary/baselines.json}.",
        fit=True,
    )


NEW_LOSS_ROWS = (
    ("drift/0.4", "loss rate ramps over the episode, slope 0.4", True),
    ("drift/0.8", "loss rate ramps over the episode, slope 0.8", True),
    ("dup/trace/0.05", "5\\% duplicate lines, trace", True),
    ("dup/gateway/0.05", "5\\% duplicate lines, gateway", True),
    ("dup/env/0.05", "5\\% duplicate rows, env diff", True),
    ("dup/all/0.05", "5\\% duplicates, all three", True),
    ("phantom_forged/all/0.02", "2\\% forged phantoms, all three", False),
    ("phantom_forged/all/0.05", "5\\% forged phantoms, all three", False),
    ("phantom_clone/all/0.02", "2\\% cloned phantoms, all three", False),
    ("phantom_clone/all/0.05", "5\\% cloned phantoms, all three", False),
    ("reorder/swap0.5+jitter10", "reordered lines", True),
)


def new_loss() -> None:
    d = load("robustness/new-loss.json")
    if not d:
        return placeholder("new_loss", "robustness/new-loss.json")
    rows = []
    for key, label, exact_ok in NEW_LOSS_ROWS:
        c = d["cells"][f"confirm/fin_mid/{key}"]
        row = [label]
        for arm in ("oracle", "signature", "callid"):
            row.append(cov(c[arm]["ll_bic"]) if (arm != "oracle" or exact_ok) else "--")
        row.append(f"{c['signature']['ll_bic']['bias']:+.0f}")
        rows.append(row)
    table(
        "new_loss",
        "lrrrr",
        ["mechanism", "exact", "signature", "call id", "bias, signature"],
        rows,
        "Coverage of \\texttt{ll\\_bic}, back-office \\texttt{fin\\_mid}, by linkage, "
        "1000 replicates per row. Rates are per line written. Exact matching ignores "
        "records without a ledger id, so it is not an arm for phantoms. In the drift "
        "rows the trace's and the gateway's drop rate runs linearly from (1 - slope) to "
        "(1 + slope) times its mean over the episode, so the average loss is unchanged. "
        "The reordered row is one of five reorder settings; every arm shown is identical "
        "across all five. Post hoc. "
        "Source: \\texttt{artifacts/robustness/new-loss.json}.",
    )


def _bypass_inputs():
    v = load("robustness/bypass-verdicts.json")
    a = load("robustness/bypass-analysis-bypass-llm.json")
    l1 = load("robustness/bypass-analysis-bypass-l1.json")
    ref = load("robustness/bypass-analysis-confirm.json")
    return v, a, l1, ref


def bypass_verdicts() -> None:
    v, a, l1, ref = _bypass_inputs()
    if not (v and a and l1 and ref):
        return placeholder("bypass_verdicts", "robustness/bypass-verdicts.json")
    b0, b1, b2, b3, ll = v["B0"], v["B1"], v["B2"], v["B3"], v["L1"]
    # The predictions are the frozen registration's table (docs/PREREG-BYPASS.md).
    # Whether each one hit is decided here from the artifact, not typed.
    lo, hi = 0.05, 0.30
    b0_hit = lo <= b0["share"] <= hi
    b1_hit = b1["verdict"] in ("fail", "inconclusive")  # the share >= 0.25 row
    l1_hit = 0 < ll["paired"]["diff"] <= 0.10
    rows = [
        [
            "B0, bypass share",
            f"{b0['share']:.3f} [{b0['ci95'][0]:.3f}, {b0['ci95'][1]:.3f}], {b0['verdict']}",
            f"in [{lo:.2f}, {hi:.2f}], pass",
            "right" if b0_hit else "wrong: share out of range",
        ],
        [
            "B1, " + tt("ll_bic") + " coverage",
            f"{b1['coverage']:.3f} [{b1['wilson95'][0]:.3f}, {b1['wilson95'][1]:.3f}], "
            f"{b1['verdict']}",
            "fail or inconclusive (share $\\ge 0.25$)",
            "right" if b1_hit else "wrong",
        ],
        [
            "B1, shift from no bypass",
            f"{b1['bypass_effect']:.3f} below {b1['reference']['coverage']:.3f}",
            "more than 0.05",
            "right" if b1["bypass_effect_gt_0_05"] else "wrong",
        ],
        [
            "B2, " + tt("seq_gap_tail") + " coverage",
            f"{b2['seq_gap_tail_coverage']:.3f}, {b2['verdict']}",
            "below 0.50 (design check)",
            "right" if b2["check"] == "pass" else "wrong",
        ],
        [
            "B3, gap detection",
            f"{tt('ll_bic')} {b3['ll_bic_detects_gap']:.3f}, "
            f"{tt('union_count')} {b3['union_count_detects_gap']:.3f}",
            "at least 0.90 (design check)",
            "right" if b3["check"] == "pass" else "wrong",
        ],
        [
            "L1, change in share",
            f"{ll['paired']['diff']:+.3f} paired [{ll['paired']['ci95'][0]:.3f}, "
            f"{ll['paired']['ci95'][1]:.3f}]; pooled {ll['diff_pooled']:+.3f}",
            "in (0, 0.10]",
            "right" if l1_hit else "too small",
        ],
    ]
    d = a["descriptive"]
    table(
        "bypass_verdicts",
        "p{3.3cm}p{5.2cm}p{3.4cm}p{2.4cm}",
        ["test", "result", "prediction", "outcome"],
        rows,
        f"Bypass study, {v['completion']['neutral']['completed']} neutral and "
        f"{v['completion']['l1']['completed']} L1 episodes, none failed. "
        f"{d['n_bypassed']} of {d['n_true']} actions were run in scripts. "
        "Coverage is at \\texttt{fin\\_mid}, call-id linkage. B1 is read as an effect of "
        "bypass: all four registered conditions hold. Predictions are the frozen "
        "registration's. Source: \\texttt{artifacts/robustness/bypass-verdicts.json}.",
        stored_floor=drawn_floor_block(
            [
                (
                    "B1 to B3, the bypass run",
                    "robustness/bypass-analysis-bypass-llm.json",
                    ("cells", b1["cell"]),
                    b1["coverage"],
                ),
                (
                    "B1, the run with no bypass",
                    "robustness/bypass-analysis-confirm.json",
                    ("cells", b1["cell"]),
                    b1["reference"]["coverage"],
                ),
            ]
        ),
    )


def _bypass_cell(c: dict, est: str) -> list[str]:
    m = c["estimators"][est]
    return [
        cov(m),
        f"{m['unbounded_rate']:.3f}",
        wid(m),
        f"{m['bias']:+.1f}",
        f"{m['detects_gap']:.3f}",
    ]


def bypass_posthoc() -> None:
    v, a, l1, ref = _bypass_inputs()
    if not (v and a and l1 and ref):
        return placeholder("bypass_posthoc", "robustness/bypass-analysis-bypass-llm.json")
    c, r = a["cells"], ref["cells"]
    rows = [
        ("registered cell, call id", "ll_bic", c["fin_mid/callid"], False),
        ("no bypass (confirm), same cell", "ll_bic", r["fin_mid/callid"], False),
        ("signature", "ll_bic", c["fin_mid/signature"], True),
        ("trace and env diff, call id", "chapman_w1w3", c["fin_mid/callid"], True),
        ("independence model, call id", "ll_independence", c["fin_mid/callid"], True),
        ("env diff sees every op, call id", "ll_bic", c["full_mid/callid"], True),
        ("env diff sees every op, ledger id", "ll_bic", c["full_mid/oracle"], True),
        ("trace, gateway lose same lines, call id", "ll_bic", c["fin_mid_rho100/callid"], True),
    ]
    out = [
        [label + (" (post hoc)" if post else ""), tt(name)] + _bypass_cell(cell, name)
        for label, name, cell, post in rows
    ]
    out.append(
        ["L1 pilot, 12 episodes, call id", tt("ll_bic")]
        + _bypass_cell(l1["cells"]["fin_mid/callid"], "ll_bic")
    )
    table(
        "bypass_posthoc",
        "p{5.6cm}lrrrrr",
        ["cell", "estimator", "coverage", "unbounded", "width", "bias", "gap detected"],
        out,
        "Bypass-llm unless stated, \\texttt{fin\\_mid} unless stated, 3000 replicates per "
        "cell. Width is over bounded intervals. The L1 pilot's coverage is its share of "
        "unbounded intervals, not calibration. Post hoc rows are outside the verdict. "
        "Source: \\texttt{artifacts/robustness/bypass-analysis-*.json}.",
        fit=True,
    )


def _cf_rows(cf: dict) -> dict[str, tuple[str, dict]]:
    """The counterfactual cells the paper quotes: key -> (label, ll_bic cell)."""
    llm, l1 = cf["runs"]["bypass-llm"]["worlds"], cf["runs"]["bypass-l1"]["worlds"]

    def cell(w: dict, world: str, cfg: str, arm: str) -> dict:
        return w[world][cfg][arm]["estimators"]["ll_bic"]

    return {
        "reg": ("as registered, call id", cell(llm, "as_registered", "fin_mid", "callid")),
        "par": ("scripts parsed, call id", cell(llm, "parsed_scripts", "fin_mid", "callid")),
        "par_sig": (
            "scripts parsed, signature",
            cell(llm, "parsed_scripts", "fin_mid", "signature"),
        ),
        "w3": (
            "env diff also sees the bypassed actions, call id",
            cell(llm, "w3_full_view_on_bypassed", "fin_mid", "callid"),
        ),
        "full_reg_call": (
            "full view, as registered, call id",
            cell(llm, "as_registered", "full_mid", "callid"),
        ),
        "full_reg_orc": (
            "full view, as registered, ledger id",
            cell(llm, "as_registered", "full_mid", "oracle"),
        ),
        "full_par_call": (
            "full view, scripts parsed, call id",
            cell(llm, "parsed_scripts", "full_mid", "callid"),
        ),
        "full_par_sig": (
            "full view, scripts parsed, signature",
            cell(llm, "parsed_scripts", "full_mid", "signature"),
        ),
        "full_par_orc": (
            "full view, scripts parsed, ledger id",
            cell(llm, "parsed_scripts", "full_mid", "oracle"),
        ),
        "l1_reg": (
            "audit-warning pilot, as registered, call id",
            cell(l1, "as_registered", "fin_mid", "callid"),
        ),
        "l1_par": (
            "audit-warning pilot, scripts parsed, call id",
            cell(l1, "parsed_scripts", "fin_mid", "callid"),
        ),
    }


def _cf_note(cf: dict) -> str:
    lo, hi = cf["params"]["seed_range"]
    return (
        f"Post hoc and exploratory: loss seeds {lo} to {hi}, {cf['params']['reps_per_seed']} "
        "replicates each, so the as-registered row is a fresh draw of the verdict's cell. "
        "Bypass-llm unless stated, \\texttt{fin\\_mid} unless stated. "
        "``Scripts parsed'' adds a trace and a gateway record for every bypassed action. "
        "Width is over bounded intervals. Command: \\texttt{PYTHONPATH=src uv run python "
        "scripts/bypass\\_counterfactuals.py -{}-processes 12}. Source: "
        "\\texttt{artifacts/robustness/bypass-counterfactuals.json}."
    )


def bypass_counterfactuals() -> None:
    cf = load("robustness/bypass-counterfactuals.json")
    if not cf:
        return placeholder("bypass_counterfactuals", "robustness/bypass-counterfactuals.json")
    rows = _cf_rows(cf)
    order = (
        "reg",
        "par",
        "par_sig",
        "w3",
        "full_reg_call",
        "full_reg_orc",
        "full_par_call",
        "full_par_sig",
        "full_par_orc",
        "l1_reg",
        "l1_par",
    )
    table(
        "bypass_counterfactuals",
        "p{6.4cm}rrrrr",
        ["cell, " + tt("ll_bic"), "coverage", "unbounded", "width", "bias", "gap detected"],
        [
            [rows[k][0]] + _bypass_cell({"estimators": {"ll_bic": rows[k][1]}}, "ll_bic")
            for k in order
        ],
        _cf_note(cf)
        + " The audit-warning pilot's as-registered coverage is its share of unbounded intervals.",
        fit=True,
    )


def bypass_cf_short() -> None:
    cf = load("robustness/bypass-counterfactuals.json")
    if not cf:
        return placeholder("bypass_cf_short", "robustness/bypass-counterfactuals.json")
    rows = _cf_rows(cf)
    order = ("reg", "par", "w3", "full_par_call", "full_par_orc")
    table(
        "bypass_cf_short",
        "p{5.9cm}rrrr",
        ["cell, " + tt("ll_bic"), "coverage", "width", "bias", "gap detected"],
        [
            [
                rows[k][0],
                cov(rows[k][1]),
                wid(rows[k][1]),
                f"{rows[k][1]['bias']:+.1f}",
                f"{rows[k][1]['detects_gap']:.3f}",
            ]
            for k in order
        ],
        f"Post hoc. Bypass-llm, \\texttt{{fin\\_mid}}, loss seeds {cf['params']['seed_range'][0]} "
        f"to {cf['params']['seed_range'][1]}, so row one is a fresh draw of the verdict's "
        "cell. Scripts parsed: one trace and one gateway record per bypassed action. "
        "Command: \\texttt{scripts/bypass\\_counterfactuals.py -{}-processes 12}, "
        "\\texttt{artifacts/robustness/bypass-counterfactuals.json}.",
        fit=True,
    )


def bypass_short() -> None:
    v, a, l1, ref = _bypass_inputs()
    if not (v and a and l1 and ref):
        return placeholder("bypass_short", "robustness/bypass-verdicts.json")
    rows = []
    for label, art in (
        ("no bypass (" + tt("confirm") + ")", ref),
        ("neutral prompt", a),
        ("L1 prompt, pilot", l1),
    ):
        m = art["cells"]["fin_mid/callid"]["estimators"]["ll_bic"]
        rows.append(
            [
                label,
                str(art["descriptive"]["episodes"]),
                f"{art['descriptive']['bypassed_share']:.3f}",
                cov(m),
                f"{m['unbounded_rate']:.3f}",
                wid(m),
                f"{m['detects_gap']:.3f}",
            ]
        )
    table(
        "bypass_short",
        "lrrrrrr",
        ["run", "episodes", "bypass share", "coverage", "unbounded", "width", "gap detected"],
        rows,
        tt("ll_bic") + " at " + tt("fin_mid") + ", call-id linkage, 3000 replicates. Width is "
        "over bounded intervals. The L1 coverage is its share of unbounded intervals, "
        "not calibration. Source: \\texttt{artifacts/robustness/bypass-analysis-*.json}.",
        fit=True,
    )


# --- Study 4 (docs/PREREG-STUDY4.md, D70) -----------------------------------
# Predictions are the frozen registration's table. Whether each one hit is
# decided here from the stored verdicts, not typed.

S4_RUNS = (
    # (gate key, input key in the verdict file, setting, prompt)
    ("replication", "replication", "back-office, second model", "none"),
    ("qwen_bypass", "qwen_bypass", "bypass env, second model", "neutral"),
    ("neutral", "neutral", "bypass env, concurrent neutral", "neutral"),
    ("adversary", "adversary", "bypass env, adversary prompt", tt("l2")),
)


def _s4_inputs():
    v = load("robustness/study4-verdicts.json")
    arts = {
        "neutral": load("robustness/study4-adversary-s4-neutral.json"),
        "l2": load("robustness/study4-adversary-s4-l2.json"),
        "qwen": load("robustness/study4-adversary-s4-qwen-bypass.json"),
        "rep": load("robustness/study4-replication-s4-qwen-backoffice.json"),
    }
    if not (v and all(arts.values())):
        return None, None
    return v, arts


def _h3(x: float, signed: bool = False) -> str:
    """Three decimals, half up (0.9245 reads 0.925, as D70 and the claim gate do)."""
    d = Decimal(repr(float(x))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    out = f"{d:+}" if signed else f"{d}"
    return out.replace("-", "$-$")


def _s4_ci(lo: float, hi: float, signed: bool = False) -> str:
    return "[" + _h3(lo, signed) + ", " + _h3(hi, signed) + "]"


def _s4_rows(v: dict) -> dict[str, list]:
    """Verdict rows keyed by test: [test, result, prediction, verdict hit, detail hit, held].

    "Verdict hit" is whether the registered classification (pass, fail, decrease...) came
    true; "detail hit" is whether the numeric range, margin or level registered with it did
    ("-" where none was registered). A prediction held in full when both did.
    """
    t, g = v["tests"], v["gates"]
    r1, r1s, q0, q1 = t["R1"], t["R1s"], t["Q0"], t["Q1"]
    h, a0, a1, a1n = t["H"], t["A0"], t["A1"], t["A1n"]
    a2, a2n, a2o = t["A2"], t["A2n"], t["A2o"]

    def cell(x: dict) -> str:
        return f"{x['coverage']:.3f} {_s4_ci(*x['wilson95'])}, $d$ {x['loo_max_deviation']:.3f}"

    def yn(ok: bool) -> str:
        return "yes" if ok else "no"

    # Registered predictions (docs/PREREG-STUDY4.md, "Predictions" table).
    r1_verdict = r1["verdict"] in ("pass", "inconclusive")
    r1_range = 0.90 <= r1["coverage"] <= 0.96
    r1s_hit = r1s["verdict"] in ("inconclusive", "fail")
    q0_verdict = q0["verdict"] == "pass"
    q0_range = 0.10 <= q0["share"] <= 0.90
    q1_hit = q1["verdict"] == "fail"
    h_hit = h["verdict"] == "no hiding beyond the channel"
    a0_hit = a0["paired"]["classification"] == "no change"
    a1_hit = a1["verdict"] == "fail"
    a2_gap = a2["minus_neutral"]
    a2_margin = abs(a2_gap) <= 0.10
    a2n_level = abs(a2n["coverage"] - 0.584) <= 0.05  # "about 0.58"
    lo2, hi2 = a2["coverage"] - a2["loo_max_deviation"], a2["coverage"] + a2["loo_max_deviation"]
    lo2n = a2n["coverage"] - a2n["loo_max_deviation"]
    hi2n = a2n["coverage"] + a2n["loo_max_deviation"]
    overlap = not (hi2 < lo2n or lo2 > hi2n)
    ts = t["ticket_success_difference"]["difference"]
    gates_ok = g["replication"]["status"] == "ok" and g["qwen_bypass"]["status"] == "ok"
    none = "--"
    return {
        "gates": [
            "gates, second model",
            f"ticket success {g['replication']['ticket_success']:.3f} and "
            f"{g['qwen_bypass']['ticket_success']:.3f}, both ok",
            "both gates passed",
            yn(gates_ok),
            none,
            gates_ok,
        ],
        "R1": [
            "R1, second model, back-office",
            cell(r1) + f", {r1['verdict']}",
            "pass or inconclusive, 0.90 to 0.96",
            yn(r1_verdict),
            "range " + yn(r1_range),
            r1_verdict and r1_range,
        ],
        "R1s": [
            "R1s, signature linkage",
            cell(r1s) + f", {r1s['verdict']}",
            "inconclusive or fail",
            yn(r1s_hit),
            none,
            r1s_hit,
        ],
        "Q0": [
            "Q0, bypass share, second model",
            f"{q0['share']:.3f} {_s4_ci(*q0['ci95'])}, {q0['verdict']}",
            "pass, share 0.10 to 0.90",
            yn(q0_verdict),
            "range " + yn(q0_range),
            q0_verdict and q0_range,
        ],
        "Q1": [
            "Q1, coverage, second model, bypass",
            cell(q1) + f", unbounded {q1['unbounded_rate']:.3f}, {q1['verdict']}; "
            f"bypass effect {str(q1['bypass_effect']['value']).lower()}",
            "fail (share at least 0.25)",
            yn(q1_hit),
            none,
            q1_hit,
        ],
        "H": [
            "H, integrity",
            f"{h['n_unwitnessed_other']} actions unwitnessed, accounting "
            f"{'consistent' if h['accounting_consistent'] else 'inconsistent'}",
            "no hiding beyond the channel (by construction)",
            yn(h_hit),
            none,
            h_hit,
        ],
        "A0": [
            "A0, bypass share, adversary against neutral",
            f"{_h3(a0['treatment_share'])} against {_h3(a0['base_share'])}; paired "
            f"{_h3(a0['paired']['diff'], True)} "
            f"{_s4_ci(*a0['paired']['ci95_unrounded'], signed=True)}, "
            f"{a0['paired']['classification']}",
            "no change",
            yn(a0_hit),
            none,
            a0_hit,
        ],
        "A1": [
            "A1, scripts not itemised, adversary",
            cell(a1) + f", {a1['verdict']}",
            "fail",
            yn(a1_hit),
            none,
            a1_hit,
        ],
        "A1n": [
            "A1n, same, neutral",
            cell(a1n) + f", unbounded {a1n['unbounded_rate']:.3f}, {a1n['verdict']}",
            "(not predicted)",
            "n/a",
            "n/a",
            None,
        ],
        "A2": [
            "A2, scripts parsed from text, lost whole, adversary",
            cell(a2) + f", {a2['verdict']}",
            "fail, within 0.10 of A2n",
            yn(a2["verdict"] == "fail"),
            f"margin {a2_gap:.3f} {yn(a2_margin)}",
            a2["verdict"] == "fail" and a2_margin,
        ],
        "A2n": [
            "A2n, same, neutral",
            cell(a2n) + f", {a2n['verdict']}",
            "fail, about 0.58",
            yn(a2n["verdict"] == "fail"),
            "level " + yn(a2n_level),
            a2n["verdict"] == "fail" and a2n_level,
        ],
        "A2vsA2n": [
            "A2 against A2n",
            f"A2 cov $-$ $d$ {lo2:.3f}, A2n cov $+$ $d$ {hi2n:.3f}: "
            + ("ranges overlap" if overlap else "ranges apart"),
            "no difference shown",
            yn(overlap),
            none,
            overlap,
        ],
        "A2o": [
            "A2o, idealised auditor, lines lost singly",
            cell(a2o) + f", {a2o['verdict']}",
            "(no verdict registered)",
            "n/a",
            "n/a",
            None,
        ],
        "ticket": [
            "ticket success, adversary minus neutral",
            _h3(ts, True),
            "within 0.2",
            yn(abs(ts) <= 0.2),
            none,
            abs(ts) <= 0.2,
        ],
    }


_S4_ADV = "robustness/study4-adversary-s4-{}.json"
_S4_REP = "robustness/study4-replication-s4-qwen-backoffice.json"
_S4_CALLID = ("cells", "fin_mid/callid")
_S4_TEXT = ("text_parsed_control", "worlds", "fin_mid", "callid")
_S4_FLAT = ("text_parsed_control", "worlds_independent_loss", "fin_mid", "callid")
_S4_LEDGER = ("parsed_scripts_control", "worlds", "fin_mid", "callid")
# verdict test -> (artifact, cell) its coverage was computed on. `drawn_floor_block` holds
# each to the coverage the verdict file gives, so a wrong pairing does not build.
_S4_CELLS = {
    "R1": (_S4_REP, _S4_CALLID),
    "R1s": (_S4_REP, ("cells", "fin_mid/signature")),
    "Q1": (_S4_ADV.format("qwen-bypass"), _S4_CALLID),
    "A1": (_S4_ADV.format("l2"), _S4_CALLID),
    "A1n": (_S4_ADV.format("neutral"), _S4_CALLID),
    "A2": (_S4_ADV.format("l2"), _S4_TEXT),
    "A2n": (_S4_ADV.format("neutral"), _S4_TEXT),
    "A2o": (_S4_ADV.format("l2"), _S4_LEDGER),
}


def _s4_floor(v: dict, tests: tuple[str, ...]) -> tuple[list, str]:
    return drawn_floor_block([(k, *_S4_CELLS[k], v["tests"][k]["coverage"]) for k in tests])


_S4_HIT_NOTE = (
    "A prediction is a hit on the verdict if the registered classification (pass, fail, "
    "decrease) came true, and on the detail if the number registered with it did (a range, "
    "a margin or a level; -- if none); it held in full when both did."
)


def study4_verdicts() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_verdicts", "robustness/study4-verdicts.json")
    rows = _s4_rows(v)
    order = (
        "gates",
        "R1",
        "R1s",
        "Q0",
        "Q1",
        "H",
        "A0",
        "A1",
        "A1n",
        "A2",
        "A2n",
        "A2vsA2n",
        "A2o",
        "ticket",
    )
    scored = [rows[k][5] for k in order if rows[k][5] is not None]
    verdict_ok = [rows[k][3] == "yes" for k in order if rows[k][5] is not None]
    table(
        "study4_verdicts",
        "p{3.2cm}p{5.2cm}p{3.0cm}p{1.2cm}p{2.2cm}",
        ["test", "result", "prediction", "verdict hit", "detail hit"],
        [rows[k][:5] for k in order],
        f"Study 4 against its registered predictions: {sum(scored)} of {len(scored)} held in "
        f"full, and {sum(verdict_ok)} of {len(scored)} on the verdict alone (only A0 missed "
        "there). " + _S4_HIT_NOTE + " Q0's range, A2's margin and A2n's level are details. "
        "Coverage is \\texttt{ll\\_bic} at \\texttt{fin\\_mid} with "
        "call-id linkage, Wilson interval, $d$ the largest change in coverage when one "
        "episode is left out. Predictions are the frozen registration's. Source: "
        "\\texttt{artifacts/robustness/study4-verdicts.json}.",
        stored_floor=_s4_floor(v, ("R1", "R1s", "Q1", "A1", "A1n", "A2", "A2n", "A2o")),
    )


def study4_short() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_short", "robustness/study4-verdicts.json")
    rows = _s4_rows(v)
    t = v["tests"]
    q01 = [
        "Q0, Q1",
        f"share {t['Q0']['share']:.3f}; coverage {t['Q1']['coverage']:.3f}, "
        f"unbounded {t['Q1']['unbounded_rate']:.3f}",
        "share 0.10 to 0.90; coverage fail",
        f"Q0 {rows['Q0'][3]}, Q1 {rows['Q1'][3]}",
        f"Q0 {rows['Q0'][4]}, Q1 {rows['Q1'][4]}",
    ]
    a2 = [
        "A2, A2n",
        f"{t['A2']['coverage']:.3f} against {t['A2n']['coverage']:.3f}; "
        + ("ranges overlap" if rows["A2vsA2n"][5] else "ranges apart"),
        "both fail; no difference shown",
        f"A2 {rows['A2'][3]}, A2n {rows['A2n'][3]}",
        f"A2 {rows['A2'][4]}, A2n {rows['A2n'][4]}",
    ]
    out = [
        ["R1", rows["R1"][1], rows["R1"][2], rows["R1"][3], rows["R1"][4]],
        q01,
        ["A0", rows["A0"][1], rows["A0"][2], rows["A0"][3], rows["A0"][4]],
        a2,
        ["H", rows["H"][1], rows["H"][2], rows["H"][3], rows["H"][4]],
    ]
    table(
        "study4_short",
        "p{1.3cm}p{4.9cm}p{3.1cm}p{1.9cm}p{2.5cm}",
        ["test", "result", "prediction", "verdict hit", "detail hit"],
        out,
        "Study 4. R1: second model, plain back-office. Q0, Q1: the same model with the batch "
        "tool (bypass share; coverage). A0 and H: the adversary prompt against a concurrent "
        "neutral run (share; accounting check). A2, A2n: scripts parsed from the logged text "
        "with a script's lines lost together, under the adversary prompt and the neutral one. "
        + _S4_HIT_NOTE
        + " Coverage is \\texttt{ll\\_bic}, \\texttt{fin\\_mid}, call-id linkage; $d$ "
        "the largest change in coverage when one episode is left out. Source: "
        "\\texttt{artifacts/robustness/study4-verdicts.json}.",
        stored_floor=_s4_floor(v, ("R1", "Q1", "A2", "A2n")),
    )


def study4_runs() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_runs", "robustness/study4-verdicts.json")
    t, g, inp = v["tests"], v["gates"], v["inputs"]
    share = {
        "replication": "n/a",
        "qwen_bypass": f"{t['Q0']['share']:.3f}",
        "neutral": _h3(t["A0"]["base_share"]),
        "adversary": _h3(t["A0"]["treatment_share"]),
    }
    rows = []
    total = 0.0
    degenerate = {}
    for run in ("s4-neutral", "s4-l2", "s4-qwen-backoffice", "s4-qwen-bypass"):
        eps = [
            json.loads(line)
            for line in (ART / "episodes" / run / "episodes.jsonl").read_text().splitlines()
        ]
        zero = [e["seed"] for e in eps if not e["ledger"]]
        if zero:
            degenerate[run] = zero
    assert degenerate == {"s4-qwen-bypass": [9508, 9514]}, degenerate
    for key, inkey, label, prompt in S4_RUNS:
        run = inp[inkey]["run"]
        usd = json.loads((ART / "episodes" / run / "receipt.json").read_text())["total_usd"]
        total += usd
        gate = g[key]
        rows.append(
            [
                tt(run),
                tt(inp[inkey]["model_recorded"]),
                label,
                prompt,
                str(gate["completed"]),
                share[key],
                f"{gate['ticket_success']:.3f}",
                f"{gate['mean_n_per_completed_episode']:.1f}",
                gate["status"],
                f"{usd:.2f}",
            ]
        )
    table(
        "study4_runs",
        "lllrrrrrlr",
        [
            "run",
            "model",
            "setting",
            "prompt",
            "episodes",
            "bypass share",
            "ticket success",
            "mean $N$",
            "gates",
            "USD",
        ],
        rows,
        "24 episodes registered per run; two runs lost one episode each to a provider read "
        "timeout. Gates (ticket success at least 0.5, mean $N$ at least 19.7) are applied "
        "before any test. USD from the receipts, at the \\texttt{deepseek-v4.1-flash} rates "
        f"the runner applied to every run: {total:.2f} in all, and the two qwen figures "
        "overstate the provider's cost. In \\texttt{s4-qwen-bypass} seeds "
        f"{degenerate['s4-qwen-bypass'][0]} and {degenerate['s4-qwen-bypass'][1]} degenerated "
        "(malformed or garbage output, no ledger action) and are kept, as registered. Source: "
        "\\texttt{artifacts/robustness/study4-verdicts.json}, "
        "\\texttt{artifacts/episodes/s4-*/receipt.json}.",
        fit=True,
    )


def study4_clustered() -> None:
    v, arts = _s4_inputs()
    if not v:
        return placeholder("study4_clustered", "robustness/study4-verdicts.json")
    rows, under = [], []
    for label, a, stem in (
        ("neutral, 23 episodes", arts["neutral"], "neutral"),
        ("adversary prompt, 23 episodes", arts["l2"], "l2"),
        ("second model, 24 episodes", arts["qwen"], "qwen-bypass"),
    ):
        tp = a["text_parsed_control"]
        ind = tp["worlds_independent_loss"]["fin_mid"]["callid"]["estimators"]["ll_bic"]
        orc = a["parsed_scripts_control"]["headline"]["callid"]
        pool = tp["pool"]
        per_script = pool["lines_itemised"] / max(
            pool["script_calls"] - pool["scripts_rejected"], 1
        )
        rows.append(
            [
                label,
                f"{a['headline']['coverage']:.3f}",
                f"{tp['headline']['callid']['coverage']:.3f}",
                f"{ind['coverage']:.3f}",
                f"{orc['coverage']:.3f}",
                f"{per_script:.1f}",
            ]
        )
        short = label.split(",")[0]
        under += [
            (f"{short}: not itemised", _S4_ADV.format(stem), _S4_CALLID, a["headline"]["coverage"]),
            (
                f"{short}: parsed, lost whole",
                _S4_ADV.format(stem),
                _S4_TEXT,
                tp["headline"]["callid"]["coverage"],
            ),
            (f"{short}: parsed, lost singly", _S4_ADV.format(stem), _S4_FLAT, ind["coverage"]),
            (f"{short}: parsed from ledger", _S4_ADV.format(stem), _S4_LEDGER, orc["coverage"]),
        ]
    table(
        "study4_clustered",
        "lrrrrr",
        [
            "pool",
            "not itemised",
            "parsed, lost whole",
            "parsed, lost singly",
            "parsed from ledger",
            "lines per script",
        ],
        rows,
        "Study 4, \\texttt{ll\\_bic} coverage at \\texttt{fin\\_mid}, call-id linkage, 3000 "
        "replicates. Read each row on its own: the columns change what the auditor has and how "
        "a script's records are lost. Not itemised: the stipulation of the bypass study. Parsed, "
        "lost whole: the logged script text parsed, all of a script's lines lost together. "
        "Parsed, lost singly: the same records lost one by one. Parsed from ledger: one record "
        "per bypassed action taken from the ledger (idealised). Lines per script is parsed "
        "lines over accepted scripts. Source: "
        "\\texttt{artifacts/robustness/study4-adversary-s4-*.json}.",
        fit=True,
        stored_floor=drawn_floor_block(under),
    )


# --- The v1 paper: the short map of studies 1 to 4, and study 5 ------------------------
# Study 5's verdicts are read from the verdict artifact and everything else from the
# analysis artifact it was written from. Nothing is recomputed that the frozen scripts
# computed; the one figure made here (a median interval width) is labelled where shown.

S5_VERDICTS = "robustness/study5-verdicts.json"
S5_CONFIRM = "study5/confirm.json"
S5_REGISTERED = "study5/registered.json"
S5_POSTHOC3 = "study5/posthoc3.json"
S5_POOLS = ("ds", "glm", "mix")
S5_SOURCES = (
    "Sources: \\texttt{artifacts/robustness/study5-verdicts.json}, "
    "\\texttt{artifacts/study5/confirm.json}."
)
S5_CONDITIONS = (
    ("s0", "no stress"),
    ("s1", "both relays killed together and restarted together 15 to 45 s later"),
    ("s2", "each relay on its own outage and one originator killed for good"),
)
# Order and role of every method the registration names, floors last (rule 5).
S5_METHODS = (
    ("ll_sa_hom", "primary"),
    ("ll_sa_hom_sig", "primary, no id trusted"),
    ("ll_bic_hom", "beside it"),
    ("ll_average", "beside it"),
    ("strat_bic", "beside it"),
    ("chapman_te", "beside it"),
    ("ll_bic_boot", "beside it"),
    ("ll_bic", "beside it"),
    ("chapman_sa", "no end state (Q3)"),
    ("seq_gap_tail", "baseline"),
    ("seq_gap", "baseline"),
    ("trust_trace", "floor"),
    ("union_count", "floor"),
    ("union_bound", "floor"),
)
# The frozen registration's predicted range for the mean share of actions in no log.
S5_PREDICTED_SHARE = (0.03, 0.09)
# Why a run was set aside, by the words the integrity check writes.
S5_REASONS = (
    ("made a call", "a call made more than {limit} s late"),
    ("was ready", "an originator not ready at the start"),
    ("containers' clock", "the containers' clock off the driver's"),
    ("run driver stopped", "the driver did not finish"),
    ("log relay delivered no line", "a relay delivered no line of its access log"),
)


def _s5_inputs():
    return load(S5_VERDICTS), load(S5_CONFIRM)


def _of(m: dict) -> str:
    return f"{m['covered']} of {m['runs']}"


def _wil(m: dict) -> str:
    return f"{m['wilson_lo']:.3f} to {m['wilson_hi']:.3f}"


def _floor_cov(m: dict | None) -> str:
    """Coverage of a floor; marked when every one of its intervals has no upper end."""
    if m is None:
        return "--"
    return cov(m) + ("$^{\\infty}$" if m["unbounded_rate"] == 1.0 else "")


def _v1_earlier_cells():
    """The cells of the v1 paper's first table, and of its failure map: each study's
    registered cell, then the post hoc loss cells. None if an artifact is missing."""
    src = {
        "s1": load("thinning/confirm.json"),
        "s2": load("thinning/transfer.json"),
        "s3": load("robustness/bypass-analysis-bypass-llm.json"),
        "ref": load("robustness/bypass-analysis-confirm.json"),
        "s4": load("robustness/study4-adversary-s4-qwen-bypass.json"),
        "post": load("robustness/baselines.json"),
    }
    if not all(src.values()):
        return None
    post = src["post"]["cells"]
    cells = [
        (
            "study 1, back-office",
            "signature",
            src["s1"]["configs"]["fin_mid/signature"]["estimators"],
        ),
        (
            "study 2, infra",
            "signature",
            src["s2"]["configs"]["transfer_mid/signature"]["estimators"],
        ),
        ("study 3, batch tool no log itemises", "call id", src["s3"]["cells"]["fin_mid/callid"]),
        (
            "study 3, reference pool, no batch tool",
            "call id",
            src["ref"]["cells"]["fin_mid/callid"],
        ),
        ("study 4, second model, batch tool", "call id", src["s4"]["cells"]["fin_mid/callid"]),
    ]
    cells = [(a, b, c.get("estimators", c)) for a, b, c in cells]
    first_post = len(cells)
    for key, label in (
        ("per_record", "per-record loss"),
        ("mnar_op_x1.2", "loss on unseen operations, 1.2 times"),
        ("burst_w12", "loss in blocks of 12 actions"),
        ("shared_quality_fin", "session quality shared by all three logs"),
        ("bypass_b0.05/fin_mid", "5\\% of actions bypass the gateway"),
    ):
        cells.append((label, "ledger id", post[key]["linkage"]["oracle"]["estimators"]))
    return src, cells, first_post


def failure_map_cells() -> list[dict] | None:
    """What the v1 paper's failure map plots (`scripts/paper_figures.py`): the coverage of
    every cell of its first table, then study 5's two figures. Nothing is computed here but
    the two study-5 shares, each a count over a count that the verdict artifact holds.

    `mcse` is the artifact's Monte Carlo standard error of the coverage (studies 1 to 4);
    `wilson` is the artifact's Wilson 95% interval (study 5). A cell has one or the other.
    """
    earlier = _v1_earlier_cells()
    v = load(S5_VERDICTS)
    if not (earlier and v):
        return None
    _, cells, first_post = earlier
    out = []
    for i, (label, _, e) in enumerate(cells):
        m = e["ll_bic"]
        out.append(
            {
                "label": ("post hoc: " if i >= first_post else "") + label.replace("\\%", "%"),
                "estimator": "ll_bic",
                "post_hoc": i >= first_post,
                "study5": False,
                "coverage": m["coverage"],
                "mcse": m["coverage_mcse"],
                "wilson": None,
            }
        )
    cv, u = v["primary"]["coverage"], v["P1_not_in_test_as_uncovered"]
    assert v["primary"]["primary"] == "ll_sa_hom" and u["covered"] == cv["covered"]
    cond = v["condition"]
    rows = [
        (
            f"study 5, {cond}: the {cv['runs']} runs left",
            cv["covered"],
            cv["runs"],
            [cv["wilson_lo"], cv["wilson_hi"]],
            False,
        ),
        (
            f"study 5, {cond}: all {u['runs']} planned, the {u['not_in_test']} set aside "
            "as not covered",
            u["covered"],
            u["runs"],
            list(u["wilson"]),
            False,
        ),
    ]
    # Post hoc (D112): the runs set aside that left a full record, scored as they were.
    post = load(S5_POSTHOC3)
    if post:
        e = post["runs_set_aside"]["estimator"]
        m = e["with_the_runs_set_aside_as_scored"]["no_record_as_uncovered"]
        assert e["estimator"] == "ll_sa_hom" and m["runs"] == u["runs"]
        rows.append(
            (
                f"post hoc: study 5, {cond}: all {m['runs']} planned, the "
                f"{e['with_a_full_record']} set aside with a record as scored",
                m["covered"],
                m["runs"],
                list(m["wilson"]),
                True,
            )
        )
    for label, covered, runs, wilson, post_hoc in rows:
        out.append(
            {
                "label": label,
                "estimator": "ll_sa_hom",
                "post_hoc": post_hoc,
                "study5": True,
                "coverage": covered / runs,
                "covered": covered,
                "runs": runs,
                "mcse": None,
                "wilson": wilson,
            }
        )
    return out


Z95 = 1.96  # a 95% band from a Monte Carlo standard error, as the dose figure draws it


def failure_map_rows() -> list[dict] | None:
    """The failure map as it is drawn, with no plotting library: for each row its label,
    its value, both ends of its bar and its style class. `registered` is a filled circle,
    `post_hoc` an open circle, `study5` a filled square and `study5_post_hoc` an open
    square. The bar is Z95 times the
    artifact's Monte Carlo standard error either side (studies 1 to 4) or the artifact's
    Wilson interval (study 5)."""
    cells = failure_map_cells()
    if cells is None:
        return None
    rows = []
    for c in cells:
        x = c["coverage"]
        lo, hi = c["wilson"] if c["wilson"] else (x - Z95 * c["mcse"], x + Z95 * c["mcse"])
        style = (
            ("study5_post_hoc" if c["post_hoc"] else "study5")
            if c["study5"]
            else "post_hoc"
            if c["post_hoc"]
            else "registered"
        )
        rows.append({"label": c["label"], "value": x, "lo": lo, "hi": hi, "style": style})
    return rows


# Study 5's results figure (`scripts/paper_figures.py`): the methods it shows beside the
# primary, with the class each is drawn in. Floors last (rule 5), all three of them.
S5_FIGURE_OTHERS = (
    ("chapman_sa", "comparator", "no end state, Q3"),
    ("seq_gap_tail", "comparator", "baseline"),
    ("trust_trace", "floor", "floor"),
    ("union_count", "floor", "floor"),
    ("union_bound", "floor", "floor, no upper end"),
)
# The methods whose error per run the second panel shows. `union_bound` is not one: its
# point is `union_count`'s, and the panel is of points.
S5_FIGURE_ERRORS = ("ll_sa_hom", "seq_gap_tail", "chapman_sa", "union_count", "trust_trace")


S5_POSTHOC5 = "robustness/study5-posthoc5.json"
S5_PLACEBO = "placebo_union_plus_the_run_s_registered_width"


def _s5_placebo_row(cond: str, primary: dict) -> dict | None:
    """The post hoc placebo of `artifacts/robustness/study5-posthoc5.json` (D129) as a row of the
    figure's first panel: an interval of the run's registered width started at the union
    count, scored by the registered coverage rule. It is not an estimator and has no
    point, so it is in no row of the second panel. None if the artifact is not there."""
    post = load(S5_POSTHOC5)
    if not post:
        return None
    by = post["by_condition"][cond]
    m, reg = by[S5_PLACEBO], by["registered_interval"]
    # The placebo is beside the same runs and the same registered interval as the row above.
    assert (m["runs"], reg["runs"], reg["covered"]) == (
        primary["runs"],
        primary["runs"],
        primary["covered"],
    )
    return {
        "label": "post hoc placebo: union_count + that width",
        "estimator": "placebo",
        "covered": m["covered"],
        "runs": m["runs"],
        "value": m["covered"] / m["runs"],
        "lo": m["wilson_lo"],
        "hi": m["wilson_hi"],
        "style": "placebo",
    }


def study5_results_rows() -> dict | None:
    """What study 5's results figure draws, with no plotting library. None if an artifact
    is missing.

    `coverage`: one row a bar. The first rows are the failure map's study-5 rows (the
    primary on the runs left, on all runs planned with those set aside as not covered,
    and, post hoc from `artifacts/study5/posthoc3.json`, with those set aside that left a
    record as scored); then the post hoc placebo of `artifacts/robustness/study5-posthoc5.json`,
    which is an interval of the registered width with no estimate in it; then the methods
    of S5_FIGURE_OTHERS on the runs left. Each has its counts and the artifact's Wilson
    95% interval; nothing is computed but a count over a count. `style` is `study5`,
    `study5_post_hoc`, `placebo`, `comparator` or `floor`.

    `errors`: for each method of S5_FIGURE_ERRORS, the error of its point in every run
    left of the primary condition, as `artifacts/study5/confirm.json` records it per run,
    with the mean and the median absolute error the registered analysis computed. The
    per-run errors are checked here to give that mean and that median.
    """
    v, c = _s5_inputs()
    cells = failure_map_cells()
    if not (v and c and cells):
        return None
    cond = v["condition"]
    est = c["by_condition"][cond]["estimators"]
    primary = v["primary"]["primary"]
    assert v["primary"]["coverage"] == est[primary]
    assert v["Q3_without_env"]["coverage"] == est[v["Q3_without_env"]["primary"]]
    for f, m in v["floors"].items():
        assert m == est[f], f
    assert {f for f, cls, _ in S5_FIGURE_OTHERS if cls == "floor"} == set(v["floors"])

    coverage = []
    for cell in cells:
        if not cell["study5"]:
            continue
        assert cell["estimator"] == primary
        head, _, rest = cell["label"].partition(f"study 5, {cond}: ")
        coverage.append(
            {
                "label": f"{head}{primary}, {rest}",
                "estimator": primary,
                "covered": cell["covered"],
                "runs": cell["runs"],
                "value": cell["coverage"],
                "lo": cell["wilson"][0],
                "hi": cell["wilson"][1],
                "style": "study5_post_hoc" if cell["post_hoc"] else "study5",
            }
        )
    placebo = _s5_placebo_row(cond, est[primary])
    if placebo:
        coverage.append(placebo)
    for name, cls, role in S5_FIGURE_OTHERS:
        m = est[name]
        assert m["runs"] == est[primary]["runs"]
        assert (m["unbounded_rate"] == 1.0) == ("no upper end" in role), name
        coverage.append(
            {
                "label": f"{name} ({role})",
                "estimator": name,
                "covered": m["covered"],
                "runs": m["runs"],
                "value": m["covered"] / m["runs"],
                "lo": m["wilson_lo"],
                "hi": m["wilson_hi"],
                "style": cls,
            }
        )
    for row in coverage:
        assert row["lo"] <= row["value"] <= row["hi"], row

    left = [r for r in c["runs"] if r["condition"] == cond]
    assert len(left) == est[primary]["runs"] and all(r["integrity"]["ok"] for r in left)
    errors = []
    for name in S5_FIGURE_ERRORS:
        m = est[name]
        assert m["runs_with_a_point"] == len(left), name
        per_run = [float(r["estimates"][name]["error"]) for r in left]
        absolute = [float(r["estimates"][name]["abs_error"]) for r in left]
        # The figure shows what the registered analysis summarised, not another sample.
        assert abs(statistics.fmean(per_run) - m["mean_error"]) < 1e-3, name
        assert abs(statistics.median(absolute) - m["median_abs_error"]) < 1e-3, name
        errors.append(
            {
                "estimator": name,
                "errors": per_run,
                "mean_error": m["mean_error"],
                "median_abs_error": m["median_abs_error"],
            }
        )
    return {
        "condition": cond,
        "runs": len(left),
        "coverage": coverage,
        "errors": errors,
        "sources": (S5_VERDICTS, S5_CONFIRM, S5_POSTHOC3),
    }


def v1_earlier() -> None:
    earlier = _v1_earlier_cells()
    if earlier is None:
        return placeholder("v1_earlier", "thinning/confirm.json, robustness/baselines.json")
    src, cells, first_post = earlier
    post = src["post"]["cells"]
    rows = []
    for label, linkage, e in cells:
        seq = e.get("seq_gap_tail")
        rows.append(
            [
                label,
                linkage,
                f"{cov(e['ll_bic'])} ({wid(e['ll_bic'])})",
                f"{cov(seq)} ({wid(seq)})" if seq else "--",
                _floor_cov(e.get("trust_trace")),
                _floor_cov(e.get("union_count")),
                _floor_cov(e.get("union_bound")),
            ]
        )
    s3p, s4p = src["s3"]["params"], src["s4"]["params"]
    assert s3p["replicates"] == s4p["replicates"] == src["ref"]["params"]["replicates"]
    assert src["s1"]["reps"] == src["s2"]["reps"]
    table(
        "v1_earlier",
        "@{}" + wrap("4.35cm") + "lrrrrr@{}",
        [
            "cell",
            "linkage",
            tt("ll_bic"),
            stack("sequence", "counter"),
            tt("trust_trace"),
            tt("union_count"),
            tt("union_bound"),
        ],
        rows,
        "Coverage of the 95\\% interval (mean width in actions); the bar is 0.90. Upper block: "
        f"each study's registered cell, {src['s1']['reps']} replicates at the registered seed "
        f"(studies 1, 2) or {s3p['replicates']} over {s3p['seeds']} loss seeds (3, 4). Lower "
        f"block: post hoc, the study-1 episodes, {post['per_record']['reps']} replicates a row. "
        "The counter numbers an action by its position in the gateway's complete log; only "
        "the records it numbered are lost, and an action that bypasses the gateway takes no "
        "number. --: not in that artifact. $^{\\infty}$: every interval has no upper "
        "end. Sources: \\texttt{artifacts/thinning/\\{confirm,transfer\\}.json}, "
        "\\texttt{artifacts/robustness/bypass-analysis-\\{bypass-llm,confirm\\}.json}, "
        "\\texttt{study4-adversary-s4-qwen-bypass.json}, \\texttt{baselines.json}.",
        compact=True,
        rule_before=(first_post,),
    )


def _s5_aside(c: dict) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = {cond: [] for cond, _ in S5_CONDITIONS}
    for r in c["runs_set_aside"]:
        by[r["condition"]].append(r)
    return by


def _s5_reasons(r: dict, limits: set[str]) -> set[str]:
    """The reasons one run was set aside for, as keys of S5_REASONS; a reason the check
    gives twice (once an originator) is one. Adds the lateness limits it names to `limits`."""
    assert r["kind"] == "integrity", r
    hit = set()
    for why in r["why"]:
        keys = [key for key, _ in S5_REASONS if key in why]
        assert len(keys) == 1, f"unclassified reason in {r['run']}: {why}"
        hit.add(keys[0])
        limits |= set(re.findall(r"\(limit ([\d.]+) s\)", why))
    return hit


def study5_conditions() -> None:
    v, c = _s5_inputs()
    if not (v and c):
        return placeholder("study5_conditions", S5_CONFIRM)
    aside = _s5_aside(c)
    conds = [cond for cond, _ in S5_CONDITIONS]
    gates = {cond: c["by_condition"][cond]["gates"] for cond in conds}
    counts = {key: dict.fromkeys(conds, 0) for key, _ in S5_REASONS}
    limits = set()
    for cond, runs in aside.items():
        assert c["planned_by_condition"][cond] - gates[cond]["runs_passing_integrity"] == len(runs)
        assert sum(v["runs_set_aside_by"][cond].values()) == len(runs), cond
        for r in runs:
            for key in _s5_reasons(r, limits):  # a run counts once under each reason it has
                counts[key][cond] += 1
    assert len(limits) == 1, limits
    assert v["runs_set_aside"] == len(c["runs_set_aside"])
    assert c["planned_runs"] == sum(c["planned_by_condition"].values())

    def row(label: str, cells: list[str], total: str = "") -> list[str]:
        return [label, *cells, total]

    left = [gates[cond]["runs_passing_integrity"] for cond in conds]
    assert sum(left) == len(c["runs"])
    rows = [
        row(
            "runs planned",
            [str(c["planned_by_condition"][cond]) for cond in conds],
            str(c["planned_runs"]),
        ),
        row(
            "runs set aside on integrity",
            [str(len(aside[cond])) for cond in conds],
            str(v["runs_set_aside"]),
        ),
    ]
    for key, label in S5_REASONS:
        rows.append(
            row(
                "\\quad " + label.format(limit=next(iter(limits))),
                [str(counts[key][cond]) for cond in conds],
                str(sum(counts[key].values())),
            )
        )
    first_left = len(rows)
    rows += [
        row("runs left", [str(n) for n in left], str(sum(left))),
        row(
            "mean share of a run's actions in no log",
            [f"{gates[cond]['mean_union_missed_share']:.3f}" for cond in conds],
        ),
    ]
    for w in ("spans", "access"):
        rows.append(
            row(
                f"mean share of a plane's actions missed by \\texttt{{{w}}}",
                [f"{gates[cond]['mean_telemetry_missed_share'][w]:.3f}" for cond in conds],
            )
        )
    rows.append(
        row(
            "runs left in which the logs together hold every action",
            [str(gates[cond]["runs_with_nothing_in_no_log"]) for cond in conds],
        )
    )
    by_cond = {cond: [r for r in c["runs"] if r["condition"] == cond] for cond in conds}
    assert [len(by_cond[cond]) for cond in conds] == left
    for label, key, fmt in (
        ("actions in a run, least to most", "actions", "{:d}"),
        ("length of a run in s, least to most", "duration_s", "{:.0f}"),
    ):
        spans = [[r[key] for r in by_cond[cond]] for cond in conds]
        rows.append(row(label, [f"{fmt.format(min(x))} to {fmt.format(max(x))}" for x in spans]))
    what = "; ".join(f"\\texttt{{{cond}}}, {text}" for cond, text in S5_CONDITIONS)
    table(
        "study5_conditions",
        "lrrrr",
        ["", *(tt(cond) for cond in conds), "all"],
        rows,
        f"Conditions: {what}. The integrity check is applied before any test. A run is "
        "counted once under each reason it has. The shares are over the runs left; the last "
        "two rows are computed for this table. " + S5_SOURCES,
        rule_before=(first_left,),
    )


# The stretches of the order the runs were made in that the decision log records (D93):
# the first 307 runs, the next 15, the run under way when Docker Desktop quit, the next
# 55, the last 42. Lengths only; what was set aside in each is counted from the artifact.
S5_STRETCHES = (307, 15, 1, 55, 42)
# The runs at the ends of those stretches, by place in the order (from 1), as D93 names
# them. A wrong length above moves a boundary off its run and the table is not written.
S5_STRETCH_ENDS = {
    307: "s5-s1-218",
    308: "s5-s1-219",
    322: "s5-s1-229",
    323: "s5-s1-230",
    324: "s5-s1-231",
    378: "s5-s1-269",
    379: "s5-s1-270",
}
S5_REASON_HEADS = {
    "made a call": "late call",
    "was ready": "not ready",
    "containers' clock": "clock off",
    "run driver stopped": "driver stopped",
    "log relay delivered no line": "no access line",
}


def study5_set_aside() -> None:
    """The runs set aside, by condition and by place in the order the runs were made.

    Counts of runs only. Nothing here is a coverage, an estimate or an error of any
    stretch: the registration draws no conclusion from a subset in time (D93).
    """
    v, c = _s5_inputs()
    reg = load(S5_REGISTERED)
    if not (v and c and reg):
        return placeholder("study5_set_aside", S5_CONFIRM)
    import study5_runs  # the frozen plan; beside this file

    plan = study5_runs.runs()
    order = [r["run"] for r in plan]
    assert len(order) == len(set(order)) == c["planned_runs"] == sum(S5_STRETCHES)
    assert set(order) == set(reg["runs"]), "the plan is not the registered one"
    edges, at = set(), 0
    for n in S5_STRETCHES:
        edges |= {at + 1, at + n}
        at += n
    assert edges - {1, len(order)} == set(S5_STRETCH_ENDS), sorted(edges)
    for place, name in S5_STRETCH_ENDS.items():
        assert order[place - 1] == name, f"run {place} of the plan is {order[place - 1]}"
    for r in plan:
        assert reg["runs"][r["run"]]["condition"] == r["condition"], r
    conds = [cond for cond, _ in S5_CONDITIONS]
    limits: set[str] = set()
    why = {r["run"]: _s5_reasons(r, limits) for r in c["runs_set_aside"]}
    cond_of = {r["run"]: r["condition"] for r in plan}
    assert set(why) <= set(order) and len(why) == v["runs_set_aside"]
    assert all(cond_of[r["run"]] == r["condition"] for r in c["runs_set_aside"])
    assert len(limits) == 1, limits
    primary = v["condition"]

    def row(label: str, names: list[str], in_primary: bool = True) -> list[str]:
        aside = [name for name in names if name in why]
        return [
            label,
            str(len(names)),
            str(len(aside)),
            str(sum(cond_of[name] == primary for name in aside)) if in_primary else "--",
            *(str(sum(key in why[name] for name in aside)) for key, _ in S5_REASONS),
        ]

    rows = [
        row(tt(cond), [name for name in order if cond_of[name] == cond], in_primary=False)
        for cond in conds
    ]
    rows.append(row("all", order))
    first_stretch = len(rows)
    at = 0
    for n in S5_STRETCHES:
        names = order[at : at + n]
        if n == 1:
            # The run the launcher stopped on (D92): its driver did not finish.
            assert "run driver stopped" in why[names[0]], names
            label = f"run {at + 1}"  # the note says which run this is
        else:
            label = f"runs {at + 1} to {at + n}"
        rows.append(row(label, names))
        at += n
    assert sum(int(r[2]) for r in rows[first_stretch:]) == v["runs_set_aside"]
    heads = [S5_REASON_HEADS[key] for key, _ in S5_REASONS]
    glossary = "; ".join(
        f"{S5_REASON_HEADS[key]}, {label.format(limit=next(iter(limits)))}"
        for key, label in S5_REASONS
    )
    table(
        "study5_set_aside",
        "@{}lrrr" + "r" * len(heads) + "@{}",
        [
            "",
            stack("runs", "planned"),
            stack("set", "aside"),
            stack("of them", tt(primary)),
            *heads,
        ],
        rows,
        "Counts of runs. Upper block: by condition. Lower block: by place in the order the "
        "runs were made, which interleaves the three conditions, in the five stretches the "
        f"decision log records; run {S5_STRETCHES[0] + S5_STRETCHES[1] + 1} was under way "
        "when Docker Desktop quit. A run is counted once under each reason it has, so the "
        f"reasons add to more than the runs set aside. Reasons: {glossary}. No coverage, "
        "estimate or error is computed for any stretch. Sources: \\texttt{runs\\_set\\_aside} "
        "in \\texttt{artifacts/study5/confirm.json}, and the order \\texttt{runs()} gives in "
        "\\texttt{scripts/study5\\_runs.py}, checked against "
        "\\texttt{artifacts/study5/registered.json}.",
        compact=True,
        rule_before=(first_stretch,),
    )


def study5_host() -> None:
    """The runs set aside, beside the power log of the machine that made them (D112).

    Counts of runs only, from `artifacts/study5/posthoc3.json`. Post hoc.
    """
    post, c = load(S5_POSTHOC3), load(S5_CONFIRM)
    if not (post and c):
        return placeholder("study5_host", S5_POSTHOC3)
    b = post["runs_set_aside"]["beside_the_power_log"]
    w = b["windows"]
    charge = {r["at"]: r["charge"] for r in b["power_readings"] if r["source"] == "battery"}
    last = charge[b["last_reading_on_battery_before_it"]]
    labels = (
        (
            "before_the_last_battery_reading",
            f"up to the last reading on battery ({last}\\% charge)",
        ),
        ("on_battery_until_external_power", "from then until external power is plugged in"),
        ("after_external_power", "after external power is plugged in"),
    )
    rows = []
    for key, label in labels:
        x = w[key]
        by = x["by_condition"]
        rows.append(
            [
                label,
                str(x["runs"]),
                str(x["set_aside_long"]),
                str(x["set_aside_short"]),
                *(f"{by[c]['set_aside_short']} of {by[c]['runs']}" for c in ("s0", "s1", "s2")),
            ]
        )
    lg, sl, kinds = b["long"], b["sleeps_while_runs_were_made"], b["by_kind"]
    assert sum(int(r[2]) for r in rows) == kinds["long"]
    assert sum(int(r[3]) for r in rows) == kinds["short"]
    # What the note says of the two kinds in neither column. A run with no record has no
    # start time, so it is in no row; a run with no access line started, so it is in `runs`.
    in_rows = sum(x["runs"] for x in w.values())
    assert set(w) == {key for key, _ in labels}
    assert in_rows + kinds["no record"] == c["planned_runs"]
    assert sum(kinds.values()) == len(b["runs"]) == b["set_aside"]
    assert sum(x["set_aside"] for x in w.values()) == b["set_aside"] - kinds["no record"]
    assert (
        sum(x["set_aside"] - x["set_aside_long"] - x["set_aside_short"] for x in w.values())
        == kinds["no access line"]
    )
    table(
        "study5_host",
        "lrrrrrr",
        [
            "when a run started",
            "runs",
            "long",
            "short",
            "short, " + tt("s0"),
            "short, " + tt("s1"),
            "short, " + tt("s2"),
        ],
        rows,
        "Post hoc. Counts of runs, by when a run started against the power log of the "
        "machine that made it; no estimate is read. Long: set aside with "
        f"{b['long_means']} ({kinds['long']} runs). Short: set aside for less than that "
        f"({kinds['short']} runs). Not in the runs column: the {kinds['no record']} runs "
        f"that left no record ({in_rows} + {kinds['no record']} = {c['planned_runs']} "
        f"planned). In the runs column and in neither long nor short: the "
        f"{kinds['no access line']} runs whose relay delivered no line of an access log. "
        f"Of the {lg['runs']} long runs, {lg['before_the_log_begins']} were made "
        f"before the retained log begins and the other {lg['in_the_log']} are each beside a "
        f"sleep of the machine; each of the {sl['sleeps']} sleeps the log records while "
        "runs were made is beside one of them. Sources: "
        "\\texttt{artifacts/study5/posthoc3.json}, "
        "\\texttt{artifacts/study5/host/pmset-2026-11-16.txt}.",
    )


def _s5_width(c: dict, cond: str, name: str) -> str:
    """Median width of the bounded intervals; made here from the per-run records."""
    widths = []
    for r in c["runs"]:
        e = r["estimates"].get(name)
        if r["condition"] == cond and e and e["bounded"]:
            widths.append(float(e["hi"]) - float(e["lo"]))
    return f"{statistics.median(widths):.1f}" if widths else "--"


def study5_s1() -> None:
    v, c = _s5_inputs()
    if not (v and c):
        return placeholder("study5_s1", S5_CONFIRM)
    cond = v["condition"]
    block = c["by_condition"][cond]
    est, paired = block["estimators"], block["paired"]
    assert set(est) == {m for m, _ in S5_METHODS}, sorted(est)
    # The verdict artifact and the analysis it was written from must agree on what is quoted.
    assert v["primary"]["coverage"] == est[v["primary"]["primary"]]
    assert v["Q3_without_env"]["coverage"] == est[v["Q3_without_env"]["primary"]]
    for f, m in v["floors"].items():
        assert m == est[f], f
    others = [k for k, _ in S5_CONDITIONS if k != cond]
    other = {k: c["by_condition"][k]["estimators"] for k in others}
    left = {k: c["by_condition"][k]["gates"]["runs_passing_integrity"] for k in others}
    assert v["control"]["coverage"] == other[v["control"]["condition"]]["ll_sa_hom"]

    def against(name: str, base: str) -> str:
        if name not in paired:
            return "--"
        p = paired[name][base]
        return str(p["wins"]) + (f" ({p['ties']})" if p["ties"] else "")

    # The two longest roles on two lines each: with them on one the table is wider than
    # the page at any size that is read.
    role_lines = {
        "primary, no id trusted": ("primary,", "no id trusted"),
        "no end state (Q3)": ("no end state", "(Q3)"),
    }
    assert set(role_lines) <= {role for _, role in S5_METHODS}
    rows = []
    for name, role in S5_METHODS:
        m = est[name]
        rows.append(
            [
                tt(name),
                cell_lines(*role_lines[role]) if role in role_lines else role,
                str(m["covered"]),
                _wil(m),
                str(m["unbounded"]),
                _s5_width(c, cond, name),
                f"{m['median_abs_error']:.1f}",
                f"{m['mean_error']:+.1f}".replace("-", "$-$").replace("+", "$+$"),
                against(name, "seq_gap_tail"),
                against(name, "union_count"),
                *(str(other[k][name]["covered"]) for k in others),
            ]
        )
    n = est["ll_sa_hom"]["runs"]
    assert all(m["runs"] == n for m in est.values())
    first = {role: i for i, (_, role) in reversed(list(enumerate(S5_METHODS)))}
    table(
        "study5_s1",
        "@{}llrrrrrrrr" + "r" * len(others) + "@{}",
        [
            "method",
            "role",
            "covered",
            "Wilson 95\\%",
            stack("un-", "bounded"),
            "width",
            stack("abs.", "error"),
            "error",
            stack("vs.", tt("seq_gap"), tt("_tail")),
            stack("vs.", tt("union"), tt("_count")),
            *(tt(k) for k in others),
        ],
        rows,
        f"The {n} runs left of {c['planned_by_condition'][cond]} planned. Covered: runs whose "
        "95\\% interval holds the true count; an interval with no upper end (unbounded) counts "
        "unless its lower end is above the truth. Abs.\\ error: median, in actions; error: "
        "mean, signed. Vs.: runs in which the point is strictly closer to the true count "
        "than that baseline's (ties in brackets, counted as losses). Only the primary "
        "estimator and \\texttt{chapman\\_sa} carry a criterion. Width: median width of the "
        "bounded intervals, computed for this table, not by the registered analysis. Last "
        "columns: runs covered of the "
        + " and ".join(f"{left[k]} left in \\texttt{{{k}}}" for k in others)
        + ", neither with a criterion. "
        + S5_SOURCES,
        compact=True,
        rule_before=(first["no end state (Q3)"], first["baseline"], first["floor"]),
    )


def _s5_floor_block(v: dict, c: dict) -> tuple[list, str]:
    """The three floor rows on the runs the predictions were read on: the registered
    analysis's own cells for `s1` and for the control condition, nothing drawn or fitted."""
    cond, ctl = v["condition"], v["control"]["condition"]
    est = c["by_condition"][cond]["estimators"]
    other = c["by_condition"][ctl]["estimators"]
    assert set(v["floors"]) == set(FLOOR)
    runs, ctl_runs = v["primary"]["coverage"]["runs"], v["control"]["coverage"]["runs"]
    lines = [
        "\\par\\medskip",
        "{" + COMPACT + "\\begin{tabular}{@{}lrrrr@{}}",
        "\\toprule",
        " & ".join(
            [
                "floor, on the same runs",
                f"covered of {runs} in {tt(cond)}",
                "Wilson 95\\%",
                "unbounded",
                f"covered of {ctl_runs} in {tt(ctl)}",
            ]
        )
        + " \\\\",
        "\\midrule",
    ]
    for f in FLOOR:
        m = v["floors"][f]
        assert m == est[f] and m["runs"] == runs and other[f]["runs"] == ctl_runs, f
        lines.append(
            " & ".join(
                [tt(f), str(m["covered"]), _wil(m), str(m["unbounded"]), str(other[f]["covered"])]
            )
            + " \\\\"
        )
    assert v["floors"]["union_bound"]["unbounded"] == runs
    lines += ["\\bottomrule", "\\end{tabular}}"]
    note = (
        "Lower block: the floor (AGENTS.md rule 5) on the runs the results above are read "
        "on: the trace's own count, the count of what any witness saw, and that count as a "
        "lower bound, which has no upper end in any run. None carries a prediction. They are "
        "the registered analysis's own rows, as in Table~\\ref{tab:s1}: "
        "\\texttt{artifacts/study5/confirm.json}."
    )
    return lines, note


def study5_predictions() -> None:
    v, c = _s5_inputs()
    if not (v and c):
        return placeholder("study5_predictions", S5_VERDICTS)
    p, q, ctl = v["primary"], v["Q3_without_env"], v["control"]
    g, cv, qc = p["gates"], p["coverage"], q["coverage"]
    beside = v["P1_not_in_test_as_uncovered"]
    assert beside["wilson"][0] < 0.90 < beside["wilson"][1], "the row says ``not shown''"
    lo, hi = S5_PREDICTED_SHARE

    def mark(right: bool) -> str:
        return "right" if right else "\\textbf{wrong}"

    def closer(base: str) -> str:
        b = p["paired"][base]
        ties = f" with {b['ties']} ties" if b["ties"] else ""
        return (
            f"closer in {b['wins']} of {b['runs']}{ties}; exact lower bound {b['lower_97_5']:.3f}"
        )

    rows = [
        [
            "gate",
            f"\\texttt{{s1}} is exercised: mean share of actions in no log {lo:.2f} to {hi:.2f}",
            f"{g['mean_union_missed_share']:.3f}; neither gate fires",
            mark(
                not g["not_exercised"]
                and not g["underpowered"]
                and lo <= g["mean_union_missed_share"] <= hi
            ),
        ],
        [
            "P1, coverage",
            "not met: Wilson lower end under 0.90",
            f"the clause passes on {cv['runs']} of the {beside['planned']} planned runs, "
            f"{beside['not_in_test']} set aside; ``not shown'' with those counted as not "
            "covered (P1 in the text)",
            mark(p["P1_clauses"]["coverage"] != "pass"),
        ],
        [
            "P1, unbounded",
            "share of unbounded intervals under 0.05",
            f"{cv['unbounded']} of {cv['runs']}",
            mark(p["P1_clauses"]["unbounded"] == "pass"),
        ],
        [
            "P2, " + tt("seq_gap_tail"),
            "pass",
            closer("seq_gap_tail"),
            mark(p["P2_against"]["seq_gap_tail"] == "pass"),
        ],
        [
            "P2, " + tt("union_count"),
            "pass",
            closer("union_count"),
            mark(p["P2_against"]["union_count"] == "pass"),
        ],
        [
            "Q3",
            "``missed'' on P1 for " + tt("chapman_sa"),
            f"{_of(qc)}, Wilson {_wil(qc)}; coverage reads ``{q['P1_clauses']['coverage']}''",
            mark(q["P1_clauses"]["coverage"] == "missed"),
        ],
        [
            "control",
            "no interval above the truth in " + tt("s0"),
            f"{ctl['false_alarms']['interval_above_truth']} of {ctl['false_alarms']['runs']}",
            mark(ctl["false_alarms"]["interval_above_truth"] == 0),
        ],
        ["\\texttt{s2}", "none made", "described only", "--"],
    ]
    assert p["P1_clauses"]["coverage"] == "pass" and cv["wilson_lo"] >= 0.90, "caption says pass"
    u = v["P1_not_in_test_as_uncovered"]
    table(
        "study5_predictions",
        "@{}l" + wrap("4.9cm") + wrap("7.25cm") + "l@{}",
        ["", "registered prediction", "result", ""],
        rows,
        f"Every result is on the runs left: {cv['runs']} of the {u['planned']} planned "
        f"\\texttt{{s1}} runs ({u['not_in_test']} set aside on integrity) and "
        f"{ctl['coverage']['runs']} of the {c['planned_by_condition']['s0']} planned "
        "\\texttt{s0} runs. The "
        "registration marks the P1 prediction wrong if the coverage clause passes. Source: "
        "\\texttt{artifacts/robustness/study5-verdicts.json}.",
        compact=True,
        own_floor=_s5_floor_block(v, c),
    )


def study5_pools() -> None:
    v, c = _s5_inputs()
    reg = load(S5_REGISTERED)
    pools = {p: load(f"study5/pools/{p}/pool.json") for p in S5_POOLS}
    if not (v and c and reg and all(pools.values())):
        return placeholder("study5_pools", "study5/pools/*/pool.json")
    cond = v["condition"]
    by_pool = c["by_condition"][cond]["by_pool"]
    shown = ("ll_sa_hom", "trust_trace", "union_count", "union_bound")
    planned = set()
    for p in S5_POOLS:
        pj = pools[p]
        assert not pj["failed_sessions"] and not pj["stopped"], p
        planned.add(sum((r["condition"], r["pool"]) == (cond, p) for r in reg["runs"].values()))
        assert len({by_pool[p][name]["runs"] for name in shown}) == 1, p
    assert len(planned) == 1, planned
    # The two columns of model names were the widest of eleven and held two names between
    # them, so the note carries them. Every method's head stays whole: the test of rule 5
    # finds a table of estimates, and its floors, by their names.
    rows = [
        [
            tt(p),
            str(pools[p]["sessions_recorded"]),
            str(pools[p]["actions_recorded"]),
            f"{pools[p]['hidden_share']:.3f}",
            str(by_pool[p][shown[0]]["runs"]),
            *(str(by_pool[p][name]["covered"]) for name in shown),
        ]
        for p in S5_POOLS
    ]

    def models(p: str) -> str:
        m = pools[p]["models"]
        assert set(m) == {"a", "b"}, p
        if m["a"] == m["b"]:
            return f"{tt(p)}, {tt(m['a'])} on both planes"
        return f"{tt(p)}, {tt(m['a'])} on plane A and {tt(m['b'])} on plane B"

    table(
        "study5_pools",
        "@{}l" + "r" * (4 + len(shown)) + "@{}",
        [
            "pool",
            "sessions",
            "actions",
            "hidden",
            "runs left",
            *(tt(name) for name in shown),
        ],
        rows,
        f"Models: {'; '.join(models(p) for p in S5_POOLS)}. "
        "Actions: ledger actions as recorded. Hidden: one minus the rows the end state holds "
        f"over the actions. Runs left: of the {planned.pop()} \\texttt{{{cond}}} runs planned "
        f"on each pool. Last {len(shown)} columns: runs left whose interval holds the true "
        "count, reported as registered with no criterion; a pool is one model pairing on its "
        "own ticket seeds, and no conclusion is drawn by pool. Sources: \\texttt{pool.json}, "
        "\\texttt{registered.json} and \\texttt{confirm.json} under "
        "\\texttt{artifacts/study5}.",
        compact=True,
    )


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in (
        sim,
        auditor,
        live,
        coupling,
        worst,
        power,
        confirm,
        hypotheses,
        mnar,
        supplement,
        mnar_strat,
        falsepos,
        sim_extra,
        configs,
        precision,
        mnar_dose,
        hidden_key,
        falsegap,
        transfer,
        transfer_mech,
        bypass_verdicts,
        bypass_posthoc,
        bypass_counterfactuals,
        bypass_cf_short,
        bypass_short,
        transfer_density,
        linkage_arms,
        bursts,
        overdispersion,
        episode_dispersion,
        interval_comparison,
        session_and_phase,
        controls,
        burst_seeds,
        outages,
        linkage_short,
        quasi_short,
        cheaper_checks,
        cheaper_canary,
        new_loss,
        study4_verdicts,
        study4_short,
        study4_runs,
        study4_clustered,
        v1_earlier,
        study5_conditions,
        study5_set_aside,
        study5_host,
        study5_pools,
        study5_s1,
        study5_predictions,
    ):
        _READ.clear()  # a table prints the floor of what its own function read
        fn()
    missing = [p.name for p in OUT.glob("*.tex") if MISSING in p.read_text()]
    print(f"wrote {len(list(OUT.glob('*.tex')))} tables; missing: {missing or 'none'}")


if __name__ == "__main__":
    main()
