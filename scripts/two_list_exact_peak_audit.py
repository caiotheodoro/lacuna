#!/usr/bin/env python3
"""How far D183's listed coverage of the two-list profile interval sits from the library's.

Post hoc; D233. Not registered, no criterion, written knowing every result, and no verdict
depends on it. Nothing registered, sealed or frozen is edited, and neither is D183's script,
its artifact or its page: `artifacts/robustness/two-list-exact-coverage.json` is read, and
the output is `artifacts/robustness/two-list-exact-peak-audit.json`.

The item. D183 lists every table two independent lists can give and says of each whether
the profile interval (`anchor_g1`, and `ll_sa_hom` at a fixed dispersion) holds the true
count. Its verdict takes the top of the profile from the five whole counts around the
estimate (`two_list_exact_coverage.verdicts`). The library looks for the top itself
(`loglinear.Profile.maximise`). D222 found, at one small count, four tables whose top is
further off than two: the listing's cutoff is then too low and it says "covers" where the
library's interval does not. D222 left it to the owner and did not say how far the figures
D183 prints, and the README quotes, sit from the library's. This script says.

What it does. For every true count D183 lists, the top of the profile over whole counts
is found by climbing from the listing's best of five (the profile has one peak). A table
moves when the listing says it holds the true count and the cutoff under the true top
says it does not. A top can only be higher than the best of five, so a table can only
move out of the interval: the library's coverage is at most the listing's. Which tables
move depends on the count and the dispersion and not on the rates, so they are found once
for a count and weighted by each world's probabilities. Every moved table whose
probability is at least `LIBRARY_FLOOR` in a world listed is given to the library's own
function, whose verdict is the one used; a table under that is taken on the closed
form, and its probability is kept as `mass_not_sent_to_the_library`.

The corrected figure is the listing's, as D183's artifact holds it to six places, less
the moved mass. The floor (`trust_trace`, `union_count`, `union_bound`) is beside every
row, and `lacuna.floor.against_union_bound` reads the corrected interval against it.

What it does not do. It does not edit D183's listing, and D193, D208 and D222 use that
listing for the profile with the lists dependent or for other worlds: those are not
audited here. Every count of study 5's runs between its least and its most is not
listed (D183's part 1 gives their range); the middle count is. Chapman's interval has a
closed form and no top to find. The library's verdict stands for the interval; whether
the interval should be another is not asked.

    PYTHONPATH=src uv run python scripts/two_list_exact_peak_audit.py            # writes both
    PYTHONPATH=src uv run python scripts/two_list_exact_peak_audit.py --check    # compares
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_dependence as td  # noqa: E402
import two_list_exact_coverage as base  # noqa: E402

from lacuna import floor  # noqa: E402
from lacuna.estimators import loglinear  # noqa: E402

LISTED = base.OUT
OUT = ROOT / "artifacts" / "robustness" / "two-list-exact-peak-audit.json"
PAGE = ROOT / "docs" / "TWO-LIST-EXACT-PEAK-AUDIT.md"
PINNED = (
    "artifacts/robustness/two-list-exact-coverage.json",
    "scripts/two_list_exact_coverage.py",
    "src/lacuna/estimators/sa_hom.py",
    "src/lacuna/estimators/bounds.py",
    "src/lacuna/estimators/loglinear.py",
)
ESTIMATORS = ("ll_sa_hom", "anchor_g1")
NOMINAL, BAR, DIGITS = base.NOMINAL, base.BAR, base.DIGITS
# A moved table at least this likely in a world listed is the library's to judge.
LIBRARY_FLOOR = 1e-9
QUICK_MAX_N = 60  # the counts `--check --quick` and the tests find again
CHECK_TOL = 2e-6


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- the tables that move, at one count --------------------------------------------


def moved_tables(n_true: int, phi: float, look: base.Lookup) -> dict:
    """Every table of `n_true` actions the listing places inside the interval and the
    cutoff under the profile's true top places outside: arrays a, b, m, the top found,
    how far it is from the listing's best of five, and whether the table is past the cap
    ratio (where `sa_hom` gives no upper end and `anchor_bounds` keeps its lower one)."""
    cols: dict[str, list] = {k: [] for k in ("a", "b", "m", "top", "off", "capped")}
    furthest = tables = 0
    for m in range(1, n_true + 1):
        a0, b0, valid = base._tables(n_true, m)
        i, j = np.nonzero(valid)
        a, b = a0[i, 0], b0[0, j]
        n, na, nb = a + b + m, a + m, b + m
        cap = loglinear.CAP_RATIO * n
        tables += a.size

        def ll(x, n=n, na=na, nb=nb, s=slice(None)):
            return (
                look.lg[x] - look.lg[x - n[s]] + look.xlx[x - na[s]] + look.xlx[x - nb[s]]
                - 2 * look.xlx[x]
            )  # fmt: skip

        start = np.clip(np.rint(n + a * b / m).astype(np.int64), n, cap)
        five_ll = np.full(a.shape, -np.inf)
        five_x = np.zeros(a.shape, dtype=np.int64)
        for d in (-2, -1, 0, 1, 2):  # as `two_list_exact_coverage.verdicts` does
            x = np.clip(start + d, n, cap)
            v = ll(x)
            better = v > five_ll
            five_ll, five_x = np.where(better, v, five_ll), np.where(better, x, five_x)
        top_x, top_ll = five_x.copy(), five_ll.copy()
        live = np.arange(a.size)
        while live.size:  # one peak: climb while a neighbour is higher
            x = top_x[live]
            up, down = np.minimum(x + 1, cap[live]), np.maximum(x - 1, n[live])
            l_up, l_down, here = ll(up, s=live), ll(down, s=live), top_ll[live]
            nx = np.where(l_up > here, up, np.where(l_down > here, down, x))
            top_ll[live] = np.where(l_up > here, l_up, np.where(l_down > here, l_down, here))
            top_x[live] = nx
            live = live[nx != x]
        furthest = max(furthest, int(np.abs(top_x - five_x).max()))
        at = np.minimum(n_true, cap)
        half = loglinear.CHI2_1_95 * phi / 2
        listed = ll(at) - (five_ll - half)
        true = ll(at) - (top_ll - half)
        # Past the cap or on the knife the listing already asks the library.
        flip = (n_true <= cap) & (listed >= base.KNIFE) & (true < 0)
        for k, v in (
            ("a", a), ("b", b), ("m", np.full(a.shape, m)), ("top", top_x),
            ("off", np.abs(top_x - five_x)), ("capped", n + a * b / m > cap),
        ):  # fmt: skip
            cols[k].append(v[flip])
    out = {k: np.concatenate(v) if v else np.zeros(0, dtype=np.int64) for k, v in cols.items()}
    out["tables"] = tables
    out["furthest_top_from_the_best_of_five"] = furthest
    return out


def _closed_form(e: str, mv: dict, n_true: int) -> tuple[np.ndarray, np.ndarray]:
    """(still covered, ends below) of the moved tables by the closed form under the true top."""
    below = mv["top"] < n_true
    capped = mv["capped"].astype(bool)
    if e == "ll_sa_hom":  # past the cap ratio: [n, no upper end], which covers
        return capped, ~capped & below
    return capped & below, ~capped & below  # anchor_bounds keeps the profile's lower end


class Count:
    """The moved tables of one true count and dispersion, with the library's verdicts."""

    def __init__(self, n_true: int, phi: float, look: base.Lookup | None = None):
        self.n, self.phi = n_true, phi
        self.look = look or base.Lookup(loglinear.CAP_RATIO * n_true + 3)
        self.mv = moved_tables(n_true, phi, self.look)
        self.asked: dict[tuple[str, int], tuple[bool, bool]] = {}
        self.differ: list[dict] = []

    def world(self, p_logs: float, p_state: float, listed: dict) -> dict:
        """One world's row: per estimator, the listed coverage and the corrected one."""
        mv, look, n_true = self.mv, self.look, self.n
        c = [
            (1 - p_logs) * (1 - p_state), p_logs * (1 - p_state),
            (1 - p_logs) * p_state, p_logs * p_state,
        ]  # fmt: skip
        lp = [math.log(v) for v in c]
        a, b, m = mv["a"], mv["b"], mv["m"]
        z = n_true - a - b - m
        p = np.exp(
            look.lg[n_true] - look.lg[a] - look.lg[b] - look.lg[m] - look.lg[z]
            + z * lp[0] + a * lp[1] + b * lp[2] + m * lp[3]
        )  # fmt: skip
        row: dict = {"n": n_true, "p_logs": p_logs, "p_state": p_state, "phi": self.phi}
        for e in ESTIMATORS:
            if e not in listed:
                continue  # D183 gives `anchor_g1` no row at a dispersion other than 1
            covered, below = _closed_form(e, mv, n_true)
            covered, below = covered.copy(), below.copy()
            sent = np.nonzero(p >= LIBRARY_FLOOR)[0]
            for k in sent:
                key = (e, int(k))
                if key not in self.asked:
                    got = base._library(e, int(a[k]), int(b[k]), int(m[k]), n_true, self.phi)
                    self.asked[key] = (bool(got[0]), bool(got[1]))
                    if self.asked[key] != (bool(covered[k]), bool(below[k])):
                        self.differ.append({
                            "estimator": e, "n": n_true, "phi": self.phi,
                            "table": [int(a[k]), int(b[k]), int(m[k])],
                        })  # fmt: skip
                covered[k], below[k] = self.asked[key]
            out = ~covered
            mass = float(p[out].sum())
            to_below = float(p[out & below].sum())
            unsent = np.ones(p.shape, dtype=bool)
            unsent[sent] = False
            was = listed[e]
            row[e] = {
                "listed_coverage": was["coverage"],
                "coverage": round(was["coverage"] - mass, DIGITS),
                "moved_mass": float(f"{mass:.3e}"),
                "ends_below_the_true_count": round(
                    was["ends_below_the_true_count"] + to_below, DIGITS
                ),
                "starts_above_the_true_count": round(
                    was["starts_above_the_true_count"] + mass - to_below, DIGITS
                ),
                "tables_moved": int(out.sum()),
                "tables_sent_to_the_library": int(sent.size),
                "mass_not_sent_to_the_library": float(f"{float(p[out & unsent].sum()):.1e}"),
            }
        row |= td._floor_rows(n_true, c)
        row["against_union_bound"] = {
            e: floor.against_union_bound(
                {"coverage": row[e]["coverage"]}, row["union_bound"], NOMINAL
            )
            for e in ESTIMATORS
            if e in row
        }
        return row

    def record(self) -> dict:
        return {
            "n": self.n,
            "phi": self.phi,
            "tables_with_an_overlap": self.mv["tables"],
            "tables_the_true_top_moves": int(self.mv["a"].size),
            "furthest_top_from_the_best_of_five": self.mv["furthest_top_from_the_best_of_five"],
            "verdicts_asked_of_the_library": len(self.asked),
            "verdicts_where_the_library_and_the_closed_form_differ": self.differ,
        }


# --- the parts ---------------------------------------------------------------------


def _summary(rows: list[dict], e: str) -> dict:
    listed = [r[e]["listed_coverage"] for r in rows]
    cov = [r[e]["coverage"] for r in rows]
    low = min(rows, key=lambda r: r[e]["coverage"])
    was = min(rows, key=lambda r: r[e]["listed_coverage"])
    far = max(rows, key=lambda r: r[e]["listed_coverage"] - r[e]["coverage"])
    where = ("n", "p_logs", "p_state")
    return {
        "cells": len(rows),
        "cells_moved_at_six_places": sum(a != b for a, b in zip(listed, cov, strict=True)),
        "cells_moved_at_four_places": sum(
            round(a, 4) != round(b, 4) for a, b in zip(listed, cov, strict=True)
        ),
        "largest_move": round(far[e]["listed_coverage"] - far[e]["coverage"], DIGITS),
        "largest_move_at": {k: far[k] for k in where},
        "listed": {
            "min": min(listed),
            "min_at": {k: was[k] for k in where},
            "below_nominal": sum(v < NOMINAL for v in listed),
            "below_the_bar": sum(v < BAR for v in listed),
        },
        "corrected": {
            "min": min(cov),
            "min_at": {k: low[k] for k in where},
            "below_nominal": sum(v < NOMINAL for v in cov),
            "below_the_bar": sum(v < BAR for v in cov),
            "more_mass_below_than_above": sum(
                r[e]["ends_below_the_true_count"] > r[e]["starts_above_the_true_count"]
                for r in rows
            ),
        },
        "loses_to_union_bound": sum(r["against_union_bound"][e] == floor.LOSES for r in rows),
    }


def _worlds(listed: dict) -> list[tuple[str, dict]]:
    """(part, D183's row) of every world audited, in D183's order."""
    s5 = listed["study5"]["exact"]
    out = [("study5", s5["phi_1"]), ("study5", s5["phi_median"])]
    out += [("curve", r) for r in listed["curve"]["rows"]]
    out += [("grid", r) for r in listed["grid"]["rows"]]
    for r in listed["sim_anchor"]:
        if r["independent"]:
            row = {"n": r["n"], "p_logs": r["p_rest"], "p_state": r["p_env"], "phi": 1.0}
            # D183 lists `anchor_g1` alone here; at a dispersion of 1 the two are one interval
            # but past the cap ratio, and the row is kept to what D183 printed.
            out.append((f"sim_anchor/{r['scenario']}", row | {"anchor_g1": r["exact"]}))
    return out


def build(progress=None, max_n: int | None = None) -> dict:
    say = progress or (lambda *_: None)
    listed = json.loads(LISTED.read_text())
    worlds = [(p, r) for p, r in _worlds(listed) if max_n is None or r["n"] <= max_n]
    keys = sorted({(r["n"], r["phi"]) for _, r in worlds})
    parts: dict[str, list[dict]] = {}
    counts = []
    for n_true, phi in keys:
        count = Count(n_true, phi)
        for part, r in worlds:
            if (r["n"], r["phi"]) != (n_true, phi):
                continue
            have = {e: r[e] for e in ESTIMATORS if e in r}
            parts.setdefault(part, []).append(count.world(r["p_logs"], r["p_state"], have))
        counts.append(count.record())
        say(f"n = {n_true}, phi = {phi:g}: {counts[-1]['tables_the_true_top_moves']} moved")
    out = {
        "note": (
            "Post hoc (D233): not registered, no criterion, no verdict depends on it. How far "
            "the coverage D183 lists for the two-list profile interval sits from the "
            "library's, on the worlds D183 lists: the listing takes the top of the profile "
            "from five whole counts and the library finds it. Nothing simulated, no seed. "
            "D183's artifact, script and page are not edited. Says nothing about any run."
        ),
        "nominal": NOMINAL,
        "bar": BAR,
        "library_floor": LIBRARY_FLOOR,
        "pinned": {p: sha256(ROOT / p) for p in PINNED},
        "counts": counts,
        "study5": parts.get("study5", []),
        "sim_anchor": [
            {"scenario": p.split("/", 1)[1]} | rows[0]
            for p, rows in parts.items()
            if p.startswith("sim_anchor/")
        ],
    }
    for part in ("curve", "grid"):
        rows = parts.get(part, [])
        out[part] = {
            "summary": {e: _summary(rows, e) for e in ESTIMATORS} if rows else {},
            "rows": rows,
        }
    out["totals"] = _totals(out)
    return out


def _totals(d: dict) -> dict:
    every = [*d["study5"], *d["sim_anchor"], *d["curve"]["rows"], *d["grid"]["rows"]]
    cells = [(r, e) for r in every for e in ESTIMATORS if e in r]
    return {
        "worlds": len(every),
        "figures": len(cells),
        "figures_the_library_puts_lower_at_six_places": sum(
            r[e]["coverage"] < r[e]["listed_coverage"] for r, e in cells
        ),
        "figures_the_library_puts_higher": sum(
            r[e]["coverage"] > r[e]["listed_coverage"] for r, e in cells
        ),
        "figures_moved_at_four_places": sum(
            round(r[e]["coverage"], 4) != round(r[e]["listed_coverage"], 4) for r, e in cells
        ),
        "largest_move": max(
            round(r[e]["listed_coverage"] - r[e]["coverage"], DIGITS) for r, e in cells
        ),
        "largest_mass_not_sent_to_the_library": max(
            r[e]["mass_not_sent_to_the_library"] for r, e in cells
        ),
        "verdicts_asked_of_the_library": sum(
            c["verdicts_asked_of_the_library"] for c in d["counts"]
        ),
        "verdicts_where_the_library_and_the_closed_form_differ": sum(
            len(c["verdicts_where_the_library_and_the_closed_form_differ"]) for c in d["counts"]
        ),
        "union_bound_lowest_coverage": min(r["union_bound"]["coverage"] for r in every),
        "loses_to_union_bound": sum(r["against_union_bound"][e] == floor.LOSES for r, e in cells),
    }


# --- the page --------------------------------------------------------------------


def _f(x: float, d: int = 4) -> str:
    return f"{x:.{d}f}"


def _at(w: dict) -> str:
    return f"{w['n']} actions, rates {w['p_logs']:g} and {w['p_state']:g}"


def page(d: dict) -> str:
    t = d["totals"]
    g, c = d["grid"]["summary"]["anchor_g1"], d["curve"]["summary"]["anchor_g1"]
    out = [
        "# D183's listed coverage of the two-list interval, against the library's own top "
        "of the profile",
        "",
        "Generated by `scripts/two_list_exact_peak_audit.py` from "
        "`artifacts/robustness/two-list-exact-peak-audit.json`; do not edit. Post hoc (D233): "
        "not registered, no criterion, written knowing the results, and no verdict depends on "
        "it. It reads D183's artifact and edits neither it, its script nor its page.",
        "",
        "## The item",
        "",
        "`docs/TWO-LIST-EXACT-COVERAGE.md` (D183) gives the probability that the two-list "
        "profile interval holds the true count, by listing every table. The README quotes "
        "its figures as found with nothing simulated. The listing decides a table from the "
        "top of the profile over the five whole counts around the estimate; the library "
        "(`loglinear.Profile.maximise`) finds the top. `docs/TWO-LIST-ALT-DEPENDENCE.md` "
        "(D222) found four tables at one small count where the two differ and left it to "
        "the owner. This page takes every world D183 lists but the span of the runs' "
        "counts, finds the top by climbing, gives each table that moves to the library, and "
        "says how far each listed figure sits from the library's.",
        "",
        "A true top is never under the best of five, so a table can only move out of the "
        "interval: no figure of D183 is too low, and where one moves the interval covers "
        "less than D183 says.",
        "",
        "## The answer",
        "",
        f"- {t['worlds']} worlds, {t['figures']} figures (an interval in a world). The "
        f"library puts {t['figures_the_library_puts_lower_at_six_places']} of them lower at "
        f"D183's six places and {t['figures_the_library_puts_higher']} higher; "
        f"{t['figures_moved_at_four_places']} differ at the four places the README prints. "
        f"The largest move is {_f(t['largest_move'], 6)}.",
        f"- {t['verdicts_asked_of_the_library']} verdicts were asked of the library; it and "
        "the closed form under the true top differ on "
        f"{t['verdicts_where_the_library_and_the_closed_form_differ']}. The most probability "
        "in a world left to the closed form (tables under "
        f"{d['library_floor']:g}) is {t['largest_mass_not_sent_to_the_library']:.1e}.",
        f"- The grid: under nominal in {g['listed']['below_nominal']} cells of {g['cells']} "
        f"as listed and {g['corrected']['below_nominal']} corrected; under the bar in "
        f"{g['listed']['below_the_bar']} and {g['corrected']['below_the_bar']}; lowest "
        f"{_f(g['listed']['min'])} listed and {_f(g['corrected']['min'])} corrected, at "
        f"{_at(g['corrected']['min_at'])}. {g['cells_moved_at_six_places']} cells move at "
        f"six places and {g['cells_moved_at_four_places']} at four.",
        f"- The curve of true counts at study 5's rates: under nominal at "
        f"{c['listed']['below_nominal']} counts of {c['cells']} as listed and "
        f"{c['corrected']['below_nominal']} corrected; under the bar at "
        f"{c['listed']['below_the_bar']} and {c['corrected']['below_the_bar']}; lowest "
        f"{_f(c['listed']['min'])} listed and {_f(c['corrected']['min'])} corrected, at "
        f"{c['corrected']['min_at']['n']} actions. {c['cells_moved_at_six_places']} counts "
        f"move at six places and {c['cells_moved_at_four_places']} at four.",
        "- `union_bound` covers in every world (lowest "
        f"{_f(t['union_bound_lowest_coverage'])}); by `lacuna.floor`'s rule the corrected "
        f"interval loses to it in {t['loses_to_union_bound']} of {t['figures']} figures.",
        "",
        "## 1. Study 5's world and the simulator's scenarios",
        "",
        "| world | dispersion | interval | listed | library | moved mass | tables moved | "
        "`trust_trace` | `union_count` | `union_bound` | against `union_bound` |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    named = [("study 5", r) for r in d["study5"]] + [(r["scenario"], r) for r in d["sim_anchor"]]
    for name, r in named:
        for e in ESTIMATORS:
            if e in r:
                out.append(_line(f"{name}: {_at(r)}", r, e))
    for part, title in (("curve", "2. The curve of true counts"), ("grid", "3. The grid")):
        rows = [r for r in d[part]["rows"] if any(r[e]["moved_mass"] for e in ESTIMATORS)]
        shown = [
            r for r in rows
            if any(r[e]["listed_coverage"] != r[e]["coverage"] for e in ESTIMATORS)
        ]  # fmt: skip
        out += [
            "",
            f"## {title}",
            "",
            f"{len(d[part]['rows'])} worlds; a table moves with probability above zero in "
            f"{len(rows)}, and the figure moves at six places in the {len(shown)} below. The "
            "rest are in the artifact.",
            "",
            "| world | dispersion | interval | listed | library | moved mass | tables moved | "
            "`trust_trace` | `union_count` | `union_bound` | against `union_bound` |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in shown:
            for e in ESTIMATORS:
                if r[e]["listed_coverage"] != r[e]["coverage"]:
                    out.append(_line(_at(r), r, e))
    out += [
        "",
        "## 4. The counts",
        "",
        "Which tables move is a matter of the true count and the dispersion, not of the "
        "rates. Counts at which at least one table moves:",
        "",
        "| true count | dispersion | tables with an overlap | moved | furthest the top is "
        "from the best of five |",
        "|---|---|---|---|---|",
    ]
    for k in d["counts"]:
        if k["tables_the_true_top_moves"]:
            out.append(
                f"| {k['n']} | {k['phi']:g} | {k['tables_with_an_overlap']} | "
                f"{k['tables_the_true_top_moves']} | {k['furthest_top_from_the_best_of_five']} |"
            )
    none = [k["n"] for k in d["counts"] if not k["tables_the_true_top_moves"]]
    out += [
        "",
        f"No table moves at {len(none)} of the {len(d['counts'])} counts and dispersions.",
        "",
        "## What this does not show",
        "",
        "- That the interval should be another, or that D183's reading changes: it is under "
        "nominal wherever D183 says so and here a little further under. No estimator, table "
        "or verdict changes.",
        "- D193, D208 and D222 use the same listing for the profile, with the lists "
        "dependent or beside other intervals. They are not audited here; the same tables "
        "move there, weighted by other probabilities.",
        "- The span of true counts study 5's runs had, which D183's part 1 gives as a "
        "range, is not listed here; the middle count is.",
        "- D183's own comparison with the library (every table of a small count, a sample "
        "at study 5's) found no difference and still finds none: the tables that move are "
        "not among those it compares.",
        "- The README's block on D183 is written from D183's artifact and is not changed. "
        "Whether the listing should climb to the top, and the four records that use it be "
        "made again, is the owner's.",
        "",
    ]
    return "\n".join(out)


def _line(name: str, r: dict, e: str) -> str:
    v = r[e]
    return (
        f"| {name} | {r['phi']:g} | `{e}` | {_f(v['listed_coverage'], 6)} | "
        f"{_f(v['coverage'], 6)} | {v['moved_mass']:.1e} | {v['tables_moved']} | "
        f"{_f(r['trust_trace']['coverage'])} | {_f(r['union_count']['coverage'])} | "
        f"{_f(r['union_bound']['coverage'])} | {r['against_union_bound'][e]} |"
    )


# --- check -------------------------------------------------------------------------


def _close(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= CHECK_TOL * max(1.0, abs(a), abs(b))
    return a == b


def cheap_check(d: dict) -> list[str]:
    """Pins, the page, the totals from the rows, and every count up to `QUICK_MAX_N` again."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    if d["totals"] != _totals(d):
        problems.append("the totals are not the rows'")
    again = build(max_n=QUICK_MAX_N)
    small = {(k["n"], k["phi"]) for k in again["counts"]}
    for part in ("curve", "grid"):
        rows = [r for r in d[part]["rows"] if (r["n"], r["phi"]) in small]
        if not _close(rows, again[part]["rows"]):
            problems.append(f"part `{part}` up to {QUICK_MAX_N} actions is not what is found again")
    if not _close([k for k in d["counts"] if (k["n"], k["phi"]) in small], again["counts"]):
        problems.append(f"the counts up to {QUICK_MAX_N} actions are not what is found again")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="recompute everything and compare")
    ap.add_argument("--quick", action="store_true", help="with --check: the small counts alone")
    ap.add_argument("--page", action="store_true", help="write the page from the artifact")
    a = ap.parse_args()
    if a.check and a.quick:
        problems = cheap_check(json.loads(OUT.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list exact peak audit (pins, page, small counts):",
              "STALE" if problems else "ok")  # fmt: skip
        return 1 if problems else 0
    if a.page:
        d = json.loads(OUT.read_text())
    else:
        d = build(progress=lambda s: print(s, file=sys.stderr, flush=True))
    if a.check:
        held = json.loads(OUT.read_text())
        problems = cheap_check(held)
        if not _close(d, held):
            problems.append(f"{OUT.relative_to(ROOT)} is not what the listing and the library give")
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list exact peak audit:", "STALE" if problems else "matches")
        return 1 if problems else 0
    if not a.page:
        OUT.write_text(json.dumps(d, indent=1) + "\n")
    PAGE.write_text(page(d))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
