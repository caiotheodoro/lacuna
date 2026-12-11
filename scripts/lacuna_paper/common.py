"""Loaders, formatting and the table writer, verbatim from the flat paper_tables.py."""

from __future__ import annotations

import json
from pathlib import Path

# One directory deeper than the flat script was: parents[2] is the repository
# root, the same path the flat script's parents[1] computed.
ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts"
OUT = ROOT / "paper" / "tables"
MISSING = "\\textbf{MISSING ARTIFACT}"


def load(rel: str) -> dict | None:
    p = ART / rel
    return json.loads(p.read_text()) if p.exists() else None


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
    (OUT / f"{name}.tex").write_text(f"{MISSING}: \\texttt{{{source}}}\n")
