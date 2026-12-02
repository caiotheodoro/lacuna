#!/usr/bin/env python3
"""Write D183's exact-coverage findings into the documents a reader meets first.

Post hoc; D192. `scripts/two_list_exact_coverage.py` (D183) lists every table the
two-list model can give and writes `artifacts/robustness/two-list-exact-coverage.json`
and a page of its own. Until D192 that page was the only place its findings were said:
the README's limitations did not name them, and `docs/SIM-FINDINGS.md` point 5 still gave
the sweep's range as the answer and left the reason as a guess.

This script computes nothing. It reads the artifact and writes one block of prose into
each document, between two marker comments, so that no figure in either block is typed:

    README.md              a bullet under "What the results mean", after the main limitation
    docs/SIM-FINDINGS.md   point 5, the whole item

    uv run python scripts/two_list_exact_surface.py           # write the blocks
    uv run python scripts/two_list_exact_surface.py --check   # fail if a block is not current

Figures are printed as `docs/TWO-LIST-EXACT-COVERAGE.md` prints them (four decimals for
an exact coverage, three and an MCSE for the sweep's), so a figure in a block can be found
on that page. Counts that decide a word ("every", "nearly always") are read from the
artifact too: if the artifact changed so that a sentence were no longer true, the sentence
that is written changes with it, and where no honest sentence is left the script stops.

It reads the artifact as committed and never recomputes it; `make two-list-exact-check`
does that. It edits nothing outside the two marked blocks, no estimator, no table, no
registration, and no sentence of the paper.
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
ARTIFACT_REL = "artifacts/robustness/two-list-exact-coverage.json"
PAGE_REL = "docs/TWO-LIST-EXACT-COVERAGE.md"
README = ROOT / "README.md"
FINDINGS = ROOT / "docs" / "SIM-FINDINGS.md"

BEGIN = (
    "<!-- two-list-exact:begin "
    "(scripts/two_list_exact_surface.py writes this block; do not edit) -->"
)
END = "<!-- two-list-exact:end -->"
# In docs/SIM-FINDINGS.md the block is one item of a numbered list; the markers are
# indented so that they are inside the items and do not end the list.
INDENT = "   "


def _f(x: float, d: int = 4) -> str:
    return f"{x:.{d}f}"


def _signed(x: float) -> str:
    return f"{x:+.2f}"


def _of(k: int, n: int) -> str:
    """'all 4' or '3 of the 4'."""
    return f"all {n}" if k == n else f"{k} of the {n}"


def _independent(art: dict) -> list[dict]:
    rows = [r for r in art["sim_anchor"] if r["independent"]]
    assert len(rows) == art["sim_anchor_summary"]["independent"], "the summary counts other rows"
    assert rows, "no scenario in which the env diff is independent of the rest"
    return rows


def _direction(summary: dict) -> str:
    """Whether the interval more often ends below the true count than starts above it."""
    k, n = summary["more_mass_below_than_above"], summary["cells"]
    assert 2 * k > n, "the interval does not mostly end below the true count; rewrite the sentence"
    return "every one" if k == n else f"{k} of {n}"


# --- the README ------------------------------------------------------------------


def readme_block(art: dict) -> str:
    s5 = art["study5"]
    w, ex = s5["world"], s5["exact"]
    obs = w["observed"]["ll_sa_hom"]
    plain, wide = ex["phi_1"]["ll_sa_hom"], ex["phi_median"]["ll_sa_hom"]
    nominal, bar = art["nominal"], art["bar"]
    assert plain["coverage"] < nominal < wide["coverage"], "part 1 no longer straddles nominal"
    assert ex["against_the_runs"]["ll_sa_hom_at_the_median_dispersion"]["where"] == "above"
    assert w["phi_runs_at_1"] == 0, "some run had a dispersion of 1; rewrite the sentence"

    curve, grid = art["curve"], art["grid"]
    c, g = curve["summary"]["ll_sa_hom"], grid["summary"]["ll_sa_hom"]
    assert curve["summary"]["anchor_g1"] == c and grid["summary"]["anchor_g1"] == g, (
        "`anchor_g1` is no longer the same interval as `ll_sa_hom` at dispersion 1"
    )
    lo_n, hi_n, n_counts = curve["counts"]
    assert n_counts == c["cells"]
    gm = g["min_at"]

    rows = _independent(art)
    summ = art["sim_anchor_summary"]
    under_bar = summ["exact_below_the_bar"]
    assert under_bar, "no scenario is under the bar; rewrite the sentence"
    worst = min(rows, key=lambda r: r["exact"]["coverage"])
    assert worst["scenario"] in under_bar
    names = ", ".join(f"`{s}`" for s in under_bar)

    text = (
        "- **The two-list interval is under its nominal level when its own model is true** "
        f"(post hoc, D183; `{PAGE_REL}`, from `{ARTIFACT_REL}`). These are "
        "probabilities found by listing every table that two independent lists with equal "
        "capture can give, with nothing simulated; they say how the interval behaves under "
        "its assumptions and nothing about any run. "
        f"At study 5's primary count and rates ({w['n']} actions, {w['p_logs']} and "
        f"{w['p_state']}) the plain profile interval covers {_f(plain['coverage'])}, under its "
        f"nominal {nominal}, and with the cutoff scaled by the runs' median dispersion, "
        f"{w['phi_median']}, it covers {_f(wide['coverage'])}. All {obs['runs']} runs had a "
        f"dispersion above 1, so `ll_sa_hom`'s {obs['covered']} of {obs['runs']} "
        f"({_f(obs['coverage'])}) is what a widened interval kept on a rig that departs from "
        f"the model, and not an interval at {nominal} doing better than nominal. "
        f"At the same rates and dispersion 1 it is under nominal at "
        f"{_of(c['below_nominal'], c['cells'])} true counts from {lo_n} to {hi_n} and under the "
        f"{_f(bar, 2)} bar at {c['below_the_bar']} of them (lowest {_f(c['min'])}, at "
        f"{c['min_at']['n']}). On a grid of {g['cells']} counts and rates, chosen after every "
        f"result was known, it is under nominal in {g['below_nominal']} cells and under the "
        f"bar in {g['below_the_bar']} (lowest {_f(g['min'])}, at {gm['n']} actions and rates "
        f"{gm['p_logs']} and {gm['p_state']}). In {_direction(c)} of those counts and "
        f"{_direction(g)} of those cells it more often ends below the true count than starts "
        "above it: the miss is an undercount. "
        f"`anchor_g1` is the same interval. In the simulator's {len(rows)} scenarios where its "
        f"assumption holds it is under nominal in {_of(summ['exact_below_nominal'], len(rows))} "
        f"and under the bar in {len(under_bar)}, {names} ({_f(worst['exact']['coverage'])}, "
        f"where the {worst['reps']}-draw sweep printed {_f(worst['simulated_coverage'], 3)}). "
        "No other interval was tried and no estimator, table or verdict is changed; the "
        "dispersion is held fixed here, where the registered estimator estimates it."
    )
    return textwrap.fill(
        text, width=88, subsequent_indent="  ", break_long_words=False, break_on_hyphens=False
    )


# --- docs/SIM-FINDINGS.md, point 5 -----------------------------------------------


def findings_block(art: dict) -> str:
    rows = _independent(art)
    summ = art["sim_anchor_summary"]
    nominal, bar = art["nominal"], art["bar"]
    sim = [r["simulated_coverage"] for r in rows]
    exact = [r["exact"]["coverage"] for r in rows]
    reps = {r["reps"] for r in rows}
    assert len(reps) == 1, "the scenarios were not swept with one number of draws"
    under_bar = summ["exact_below_the_bar"]
    assert under_bar, "no scenario is under the bar; rewrite the item"
    left_out = [f"`{r['scenario']}`" for r in art["sim_anchor"] if not r["independent"]]
    fresh = art["fresh_draws"]
    by_name = {r["scenario"]: r for r in fresh["rows"]}
    assert set(by_name) == {r["scenario"] for r in rows}
    far = max(abs(r["drawn_minus_exact_in_mcse"]) for r in fresh["rows"])
    assert far <= fresh["slack"], "a fresh draw is outside the slack; rewrite the item"
    worst = min(rows, key=lambda r: r["exact"]["coverage"])
    below = sum(
        r["exact"]["ends_below_the_true_count"] > r["exact"]["starts_above_the_true_count"]
        for r in rows
    )
    assert 2 * below > len(rows), "the interval does not mostly end below; rewrite the item"
    off = [r["simulated_minus_exact_in_mcse"] for r in rows]
    (n_reps,) = reps

    i = INDENT
    out = [
        f"5. **When the anchor is truly independent (ψ = 1), `anchor_g1` covers low: "
        f"{_f(min(sim), 3)}–{_f(max(sim), 3)} in the sweep's {n_reps} draws across those "
        f"{len(rows)} scenarios, and {_f(min(exact))}–{_f(max(exact))} with every table listed "
        f"(D183, post hoc).**",
        f"{i}- The env-only cell is small (single digits to low double digits) and the 2-list "
        "profile interval is a little narrow.",
        f"{i}- That was a guess when it was written. D183 lists every table the interval's own "
        f"model can give at each scenario's count and rates, so its figures have no Monte Carlo "
        f"error (`{PAGE_REL}` part 4, from `{ARTIFACT_REL}`). Post hoc, no criterion, and no "
        "verdict depends on it.",
        "",
        f"{i}  | scenario | exact | sweep ± MCSE | sweep minus exact, in MCSE | exact: ends below "
        "| exact: starts above |",
        f"{i}  |---|---|---|---|---|---|",
    ]
    for r in rows:
        e = r["exact"]
        out.append(
            f"{i}  | {r['scenario']} | {_f(e['coverage'])} | "
            f"{_f(r['simulated_coverage'], 3)} ± {_f(r['simulated_mcse'], 3)} | "
            f"{_signed(r['simulated_minus_exact_in_mcse'])} | "
            f"{_f(e['ends_below_the_true_count'])} | {_f(e['starts_above_the_true_count'])} |"
        )
    names = ", ".join(f"`{s}`" for s in under_bar)
    below_sim = summ["simulated_below_the_bar"]
    out += [
        "",
        f"{i}- The exact coverage is under the nominal {nominal} in "
        f"{summ['exact_below_nominal']} of the {len(rows)} and under the bar of {_f(bar, 2)} in "
        f"{len(under_bar)} ({names}). The sweep's figure is under the bar in {len(below_sim)}, "
        "so the sweep alone did not show it.",
        f"{i}- In {_of(below, len(rows))} the interval more often ends below the true count "
        f"than starts above it, and in `{worst['scenario']}`, the lowest, "
        f"{_f(worst['exact']['ends_below_the_true_count'])} against "
        f"{_f(worst['exact']['starts_above_the_true_count'])}: it is short at the top, and the "
        "miss is an undercount.",
        f"{i}- The sweep's own figures sit from {_signed(min(off))} to {_signed(max(off))} "
        f"MCSE from the exact ones, so {n_reps} draws did not order the scenarios; the exact "
        "figures do.",
        f"{i}- {fresh['reps']} fresh tables of each scenario (seed {fresh['seed']}, "
        f"`bounds.anchor_bounds` itself on every table) agree with the listing: the furthest "
        f"is {_f(far, 2)} MCSE from its exact figure (part 5 of the page).",
        f"{i}- Not in the table, because the env diff is not independent of the rest there and "
        f"the interval's model is false: {', '.join(left_out)}.",
        f"{i}- **Open:** check whether a mid-p or Bayesian 2-list interval fixes it. Trigger: "
        "before `anchor_g1` is the reported lower end in any claim. D183 shows that the "
        "interval is under nominal with its model true, whatever the draws, and tries no "
        "other interval, so the item stays open and the trigger stands.",
    ]
    return "\n".join(out)


# --- writing and checking ---------------------------------------------------------


def _targets(art: dict) -> list[tuple[Path, str, str]]:
    """(file, indent of the markers, block)."""
    return [(README, "", readme_block(art)), (FINDINGS, INDENT, findings_block(art))]


def _split(text: str, indent: str, path: Path) -> tuple[str, str, str]:
    begin, end = f"{indent}{BEGIN}\n", f"{indent}{END}\n"
    assert text.count(begin) == 1 and text.count(end) == 1, (
        f"{path.relative_to(ROOT)}: needs exactly one pair of two-list-exact markers"
    )
    head, rest = text.split(begin, 1)
    body, tail = rest.split(end, 1)
    return head + begin, body, end + tail


def stale(art: dict | None = None) -> list[str]:
    """The documents whose block is not what the artifact gives."""
    art = art if art is not None else json.loads(ARTIFACT.read_text())
    out = []
    for path, indent, block in _targets(art):
        _, body, _ = _split(path.read_text(), indent, path)
        if body != block + "\n":
            out.append(str(path.relative_to(ROOT)))
    return out


def write(art: dict | None = None) -> list[str]:
    art = art if art is not None else json.loads(ARTIFACT.read_text())
    changed = []
    for path, indent, block in _targets(art):
        text = path.read_text()
        head, _, tail = _split(text, indent, path)
        new = head + block + "\n" + tail
        if new != text:
            path.write_text(new)
            changed.append(str(path.relative_to(ROOT)))
    return changed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="fail if a block is not current")
    a = ap.parse_args()
    if a.check:
        bad = stale()
        for rel in bad:
            print(
                f"{rel}: the two-list-exact block is not what {ARTIFACT_REL} gives", file=sys.stderr
            )
        if not bad:
            print("two-list-exact-surface: both blocks are current")
        return 1 if bad else 0
    for rel in write():
        print(f"wrote the block of {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
