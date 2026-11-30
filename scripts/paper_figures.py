#!/usr/bin/env python3
"""Render the paper's figures from the artifacts. Vector PDF, no hand-typed data.

Usage: uv run --group paper python scripts/paper_figures.py

  fig_mnar_dose.pdf  coverage of ll_bic against the dose of action-dependent loss
                     (artifacts/robustness/mnar-dose.json), exact and signature matching
  fig_bursts.pdf     coverage and mean width of ll_bic against the burst size w
                     (artifacts/robustness/burst-loss.json)
  fig_combined.pdf   the coverage panels of both side by side, for the workshop paper
  fig_failure_map.pdf  coverage of every cell of the v1 paper's first table and of study
                     5's two figures, against the 0.90 bar. The values are
                     `paper_tables.failure_map_rows()`, which tests/test_paper.py holds
                     to the artifact cells; grey scale only, with its own legend
  fig_study5_results.pdf  study 5, the primary condition, in two panels: (a) coverage
                     with the artifact's Wilson 95% interval for the primary estimator,
                     the estimator with no end state, the baseline and the three floors,
                     against the 0.90 bar; (b) the error of each method's point, run by
                     run. The values are `paper_tables.study5_results_rows()`, read from
                     artifacts/robustness/study5-verdicts.json, artifacts/study5/
                     confirm.json and, for the two post hoc rows, artifacts/study5/
                     posthoc3.json and artifacts/robustness/study5-posthoc5.json (the
                     placebo of the registered width, which is not an estimate); grey scale only

The burst sweep holds ll_bic and ll_independence only. ll_bic_hom is evaluated at
w = 12 in interval-comparison.json and is not plotted: it is a different seed set.
Colours are the Okabe-Ito set; every series also has its own marker and line style,
so the figures read in grayscale.
"""

from __future__ import annotations

import argparse
import json
import textwrap
from pathlib import Path

if __name__ == "__main__":
    # Before the matplotlib import, so --help works without the paper group and runs nothing.
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import paper_tables  # noqa: E402  (beside this file: the cells the v1 tables read)
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts" / "robustness"
OUT = ROOT / "paper" / "figures"

BLUE, VERMILLION, ORANGE, SKY, BLACK = "#0072B2", "#D55E00", "#E69F00", "#56B4E9", "#000000"
BAR, NOMINAL = 0.90, 0.95

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 8,
        "legend.fontsize": 7,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "axes.linewidth": 0.6,
        "lines.linewidth": 1.2,
        "lines.markersize": 4,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "figure.dpi": 150,
    }
)


def _load(name: str) -> dict:
    return json.loads((ART / name).read_text())


def _guides(ax) -> None:
    """The 0.90 bar the registrations set and the nominal 0.95, in their own legend."""
    bar = ax.axhline(BAR, color="0.35", lw=0.8, ls=(0, (5, 2)), zorder=1, label="_bar")
    nom = ax.axhline(NOMINAL, color="0.6", lw=0.8, ls=(0, (1, 1.5)), zorder=1, label="_nominal")
    series = ax.legend(loc="lower left", frameon=False, borderaxespad=0.2)
    ax.add_artist(series)
    ax.legend(
        handles=[bar, nom],
        labels=["0.90 bar", "0.95 nominal"],
        loc="lower right",
        frameon=False,
        borderaxespad=0.2,
    )


def dose_panel(ax) -> None:
    d = _load("mnar-dose.json")["op_keyed"]
    doses = sorted({float(k.split("/")[0]) for k in d})

    def series(linkage: str, key: str) -> list[float]:
        return [d[f"{x:g}/{linkage}"]["ll_bic"][key] for x in doses]

    for linkage, label, colour, marker, ls in (
        ("oracle", "exact matching", BLUE, "o", "-"),
        ("signature", "signature matching", VERMILLION, "s", "--"),
    ):
        ax.errorbar(
            doses,
            series(linkage, "coverage"),
            yerr=[1.96 * e for e in series(linkage, "coverage_mcse")],
            label=label,
            color=colour,
            marker=marker,
            ls=ls,
            capsize=1.5,
            elinewidth=0.6,
            zorder=3,
        )
    _guides(ax)
    ax.set_xlabel("drop rate on the actions the env diff cannot see ($\\times$ base)")
    ax.set_ylabel("coverage of ll_bic")
    ax.set_ylim(0.0, 1.02)
    ax.set_xlim(doses[0] - 0.03, doses[-1] + 0.03)
    ax.set_xticks(doses)
    ax.set_xticklabels([f"{x:g}" for x in doses])


BURST_SERIES = (
    ("confirm/financial/indep", "back-office, financial view", BLACK, "o", "-"),
    ("confirm/full/indep", "back-office, full view", SKY, "^", "-."),
    ("long-30/financial/indep", "back-office, long episodes", ORANGE, "D", ":"),
    ("transfer/full/indep", "infra", VERMILLION, "s", "--"),
)
WIDTHS = (1, 2, 3, 6, 12)


def burst_panel(ax, what: str) -> None:
    cells = _load("burst-loss.json")["cells"]
    for key, label, colour, marker, ls in BURST_SERIES:
        ys = [cells[f"{key}/w{w}"]["ll_bic"][what] for w in WIDTHS]
        ax.plot(WIDTHS, ys, label=label, color=colour, marker=marker, ls=ls, zorder=3)
    ax.set_xscale("log", base=2)
    ax.set_xticks(WIDTHS)
    ax.set_xticklabels([str(w) for w in WIDTHS])
    ax.minorticks_off()
    ax.set_xlabel("block size $w$ (consecutive actions dropped together)")
    if what == "coverage":
        _guides(ax)
        ax.set_ylabel("coverage of ll_bic")
        ax.set_ylim(0.4, 1.0)
    else:
        ax.set_ylabel("mean interval width (actions)")
        ax.set_ylim(0, None)


def failure_map(ax) -> None:
    """One row per cell, coverage against the bar. Shape and fill carry the grouping:
    filled circle, a study's registered cell; open circle, post hoc; filled square, study 5
    as registered; open square, study 5 post hoc.
    """
    cells = paper_tables.failure_map_rows()
    if cells is None:
        raise SystemExit("fig_failure_map: an artifact of the v1 tables is missing")
    ax.axvline(BAR, color="0.35", lw=0.8, ls=(0, (5, 2)), zorder=1)
    for i, c in enumerate(cells):
        x, lo, hi = c["value"], c["lo"], c["hi"]
        ax.errorbar(
            x,
            i,
            xerr=[[x - lo], [hi - x]],
            color=BLACK,
            marker="s" if c["style"].startswith("study5") else "o",
            mfc="white" if c["style"].endswith("post_hoc") else BLACK,
            mec=BLACK,
            capsize=2,
            elinewidth=0.8,
            ls="none",
            zorder=3,
        )
        ax.annotate(
            f"{x:.3f}",
            (1.0, i),
            xycoords=("axes fraction", "data"),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize=7,
        )
    first5 = next(i for i, c in enumerate(cells) if c["style"] == "study5")
    first_post = next(i for i, c in enumerate(cells) if c["style"] == "post_hoc")
    for y in (first_post - 0.5, first5 - 0.5):
        ax.axhline(y, color="0.8", lw=0.5, zorder=0)
    ax.set_yticks(range(len(cells)))
    ax.set_yticklabels([c["label"] for c in cells])
    ax.set_ylim(len(cells) - 0.5, -0.5)
    ax.set_xlim(0.0, 1.0)
    ax.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, BAR, 1.0])
    ax.set_xticklabels(["0", "0.2", "0.4", "0.6", "0.8", "0.90", "1"])
    ax.set_xlabel("coverage of the 95% interval")
    ax.tick_params(axis="y", length=0)
    # The legend is drawn from proxies, so the axes hold the rows' own marks and no others.
    ax.figure.legend(
        handles=[
            _mark("o", BLACK, "studies 1 to 4, registered"),
            _mark("o", "white", "studies 1 to 4, post hoc"),
            _mark("s", BLACK, "study 5, registered"),
            _mark("s", "white", "study 5, post hoc"),
            Line2D([], [], color=BLACK, lw=0.8, marker="|", ms=4, label="95% band"),
            Line2D([], [], color="0.35", lw=0.8, ls=(0, (5, 2)), label="0.90 bar"),
        ],
        loc="outside upper center",
        ncols=6,
        frameon=False,
        handletextpad=0.4,
        columnspacing=1.2,
    )


def _mark(marker: str, face: str, label: str, edge: str = BLACK) -> Line2D:
    """A legend entry for a marker, not on any axes."""
    return Line2D([], [], ls="none", marker=marker, mfc=face, mec=edge, label=label)


# Study 5's figure: how each class of row is drawn (marker, face). Squares as in the
# failure map; the methods beside the primary are circles and the floors triangles.
S5_MARKS = {
    "study5": ("s", BLACK),
    "study5_post_hoc": ("s", "white"),
    "placebo": ("D", "white"),
    "comparator": ("o", BLACK),
    "floor": ("v", "0.6"),
}
S5_LEGEND = (
    ("study5", "primary, registered"),
    ("study5_post_hoc", "primary, post hoc"),
    ("placebo", "placebo, post hoc"),
    ("comparator", "no end state, and baseline"),
    ("floor", "floor"),
)


def _wrap(label: str, width: int = 44) -> str:
    return "\n".join(textwrap.wrap(label, width, break_long_words=False))


def study5_coverage(ax, rows: list[dict]) -> None:
    """Panel (a): one row a method, its coverage with the artifact's Wilson interval."""
    ax.axvline(BAR, color="0.35", lw=0.8, ls=(0, (5, 2)), zorder=1)
    for i, r in enumerate(rows):
        marker, face = S5_MARKS[r["style"]]
        ax.errorbar(
            r["value"],
            i,
            xerr=[[r["value"] - r["lo"]], [r["hi"] - r["value"]]],
            color=BLACK,
            marker=marker,
            mfc=face,
            mec=BLACK,
            capsize=2,
            elinewidth=0.8,
            ls="none",
            zorder=3,
        )
        ax.annotate(
            f"{r['covered']} of {r['runs']}",
            (1.0, i),
            xycoords=("axes fraction", "data"),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize=7,
        )
    first_other = next(i for i, r in enumerate(rows) if not r["style"].startswith("study5"))
    first_floor = next(i for i, r in enumerate(rows) if r["style"] == "floor")
    for y in (first_other - 0.5, first_floor - 0.5):
        ax.axhline(y, color="0.8", lw=0.5, zorder=0)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([_wrap(r["label"]) for r in rows])
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(-0.02, 1.02)  # room for the marks of the floors at 0 and at 1
    ax.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, BAR, 1.0])
    ax.set_xticklabels(["0", "0.2", "0.4", "0.6", "0.8", "0.90", "1"])
    ax.set_xlabel("runs whose 95% interval holds the true count (share, Wilson 95% interval)")
    ax.tick_params(axis="y", length=0)


def study5_errors(ax, rows: list[dict], runs: int) -> None:
    """Panel (b): the error of each method's point over the runs left. Box: quartiles and
    median; whiskers: the 5th and 95th percentiles; dots: the runs beyond them; diamond:
    the mean the registered analysis computed."""
    ax.axvline(0.0, color="0.35", lw=0.8, zorder=1)
    ax.boxplot(
        [r["errors"] for r in rows],
        positions=range(len(rows)),
        orientation="horizontal",
        whis=(5, 95),
        widths=0.55,
        patch_artist=True,
        boxprops={"facecolor": "0.88", "edgecolor": BLACK, "linewidth": 0.7},
        medianprops={"color": BLACK, "linewidth": 1.2},
        whiskerprops={"color": BLACK, "linewidth": 0.7},
        capprops={"color": BLACK, "linewidth": 0.7},
        flierprops={"marker": ".", "markersize": 2.5, "mfc": "0.4", "mec": "0.4"},
        zorder=2,
    )
    for i, r in enumerate(rows):
        ax.plot(r["mean_error"], i, marker="D", ms=3.5, mfc="white", mec=BLACK, ls="none", zorder=4)
        ax.annotate(
            f"{r['mean_error']:+.1f}; {r['median_abs_error']:.1f}".replace("-", "\u2212"),
            (1.0, i),
            xycoords=("axes fraction", "data"),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize=7,
        )
    ax.annotate(
        "mean; median\nabsolute",
        (1.0, 1.0),
        xycoords="axes fraction",
        xytext=(4, 2),
        textcoords="offset points",
        va="bottom",
        fontsize=6.5,
        linespacing=0.95,
    )
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r["estimator"] for r in rows])
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlabel(f"estimate minus true count, in actions, over the {runs} runs left")
    ax.tick_params(axis="y", length=0)


def study5_results(fig) -> None:
    d = paper_tables.study5_results_rows()
    if d is None:
        raise SystemExit("fig_study5_results: a study 5 artifact is missing")
    a, b = fig.subplots(2, 1, height_ratios=[len(d["coverage"]) + 1.5, len(d["errors"]) + 1.0])
    study5_coverage(a, d["coverage"])
    study5_errors(b, d["errors"], d["runs"])
    a.set_title(f"(a) coverage, condition {d['condition']}", loc="left")
    b.set_title("(b) error of the point", loc="left")
    # Both legends outside the axes: panel (a)'s above it, panel (b)'s under it.
    fig.legend(
        handles=[_mark(*S5_MARKS[k], label) for k, label in S5_LEGEND]
        + [
            Line2D([], [], color=BLACK, lw=0.8, marker="|", ms=4, label="Wilson 95%"),
            Line2D([], [], color="0.35", lw=0.8, ls=(0, (5, 2)), label="0.90 bar"),
        ],
        loc="outside upper center",
        ncols=6,
        frameon=False,
        handletextpad=0.4,
        columnspacing=1.2,
    )
    fig.legend(
        handles=[
            Line2D([], [], color=BLACK, lw=1.2, label="median, in a box of the quartiles"),
            Line2D([], [], color=BLACK, lw=0.7, marker="|", ms=4, label="5th to 95th percentile"),
            _mark(".", "0.4", "a run beyond them", edge="0.4"),
            _mark("D", "white", "mean"),
        ],
        loc="outside lower center",
        ncols=4,
        frameon=False,
        handletextpad=0.4,
        columnspacing=1.2,
    )


def _save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, bbox_inches="tight", metadata={"CreationDate": None, "Creator": None})
    plt.close(fig)


def main() -> None:
    fig, ax = plt.subplots(figsize=(4.2, 2.7), layout="constrained")
    dose_panel(ax)
    _save(fig, "fig_mnar_dose.pdf")

    fig, (a, b) = plt.subplots(1, 2, figsize=(6.5, 2.6), layout="constrained")
    burst_panel(a, "coverage")
    burst_panel(b, "mean_width")
    a.set_title("(a) coverage", loc="left")
    b.set_title("(b) mean width", loc="left")
    _save(fig, "fig_bursts.pdf")

    fig, (a, b) = plt.subplots(1, 2, figsize=(6.5, 2.5), layout="constrained")
    dose_panel(a)
    burst_panel(b, "coverage")
    a.set_title("(a) action-dependent loss", loc="left")
    b.set_title("(b) loss in blocks", loc="left")
    a.set_xlabel("drop rate on diff-blind actions ($\\times$ base)")
    _save(fig, "fig_combined.pdf")

    fig, ax = plt.subplots(figsize=(6.5, 2.6), layout="constrained")
    failure_map(ax)
    _save(fig, "fig_failure_map.pdf")

    fig = plt.figure(figsize=(6.5, 4.9), layout="constrained")
    study5_results(fig)
    _save(fig, "fig_study5_results.pdf")
    print(f"wrote 5 figures to {OUT}")


if __name__ == "__main__":
    main()
