"""The two audits of D183's listing (D233, D234) held to each other and to a third reading.

Post hoc (D239): not registered, no criterion, written knowing every result; no verdict
depends on it. Written by an AI assistant; the owner has not read it. It edits no record,
script or page it is about.

D233 (`scripts/two_list_exact_peak_audit.py`) and D234 (`scripts/two_list_profile_peak_audit.py`)
were written apart in one wave and both say what D183's listing loses by taking the top of the
profile from five whole counts. D237 kept both and said they "agree on the cause and on the
direction"; no program held one to the other. Both find the top by walking one whole count at a
time while the profile rises, which is the top only if the profile has one peak, and D234 held
that on every table of 12 and of 30 actions and no further. Both use D183's lookups.

This script does three things and imports neither audit, nor D183's script:

1. `cross`: every figure the two records both hold, read from the two files and compared.
2. `whole`: every table of at most `--largest` actions with an action in both lists, the
   profile at every whole count from the union count to the cap, by `scipy.special` and not by
   D183's lookups. No walk: the top is the largest value. Counted: profiles that rise again
   after they have fallen; tops outside the five counts, on which side, how far; tables whose
   verdict the top changes at each true count and dispersion either audit lists. Each count is
   set beside the audits'.
3. `worlds`: the coverage of each world D183 lists at a true count of at most `--largest`,
   summed over those tables once with the best of the five counts and once with the top, and
   rounded once. Set beside D183's listed figure, D233's corrected one and the leaves D234 shows.

What it cannot see: the library. The verdicts here are the closed form's; a table within
D183's knife of the cutoff, or whose true count is past the cap, is not decided here and its
probability is reported as a bound. Counts above `--largest` are not reached; the default
is 100 and the audits list counts to 400, which the page says.

    uv run python scripts/two_list_peak_audits_held.py                   # seconds at the default
    uv run python scripts/two_list_peak_audits_held.py --check           # the same, compared
    uv run python scripts/two_list_peak_audits_held.py --check --quick   # seconds; in `make test`
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.special import gammaln, xlogy

from lacuna.estimators import loglinear

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repro" / "two_list_peak_audits_held.json"
PAGE = ROOT / "docs" / "TWO-LIST-PEAK-AUDITS-HELD.md"
D183 = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
D233 = ROOT / "artifacts" / "robustness" / "two-list-exact-peak-audit.json"
D234 = ROOT / "artifacts" / "robustness" / "two-list-profile-peak-audit.json"
DECISION = "D239"
PINNED = (D183, D233, D234, ROOT / "src" / "lacuna" / "estimators" / "loglinear.py")

LARGEST = 100  # the record on file; the audits list counts to 400 (`--largest 400`, not run)
QUICK = 40  # what `--check --quick` makes again
WINDOW = (-2, -1, 0, 1, 2)  # the five whole counts D183's listing looks at
KNIFE = 1e-7  # D183's: a margin smaller than this is the library's to decide
ESTIMATORS = ("ll_sa_hom", "anchor_g1")
DIGITS = 6
TOL = 2e-6  # of `--check`, as D183's
BLOCK = 1500  # tables evaluated at once; bounds the memory


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path) -> dict:
    return json.loads(path.read_text())


# --- 1. the two records, one against the other --------------------------------------


def cross(a: dict, b: dict) -> dict:
    """Every figure D233's record (`a`) and D234's (`b`) both hold."""
    counts = {(c["n"], c["phi"]): c for c in a["counts"]}
    moved, unequal = [], []
    for r in b["tables"]["rows"]:
        c = counts.get((r["n"], r["phi"]))
        if c is None:
            continue
        row = {
            "n": r["n"],
            "phi": r["phi"],
            "d233_tables_the_true_top_moves": c["tables_the_true_top_moves"],
            "d234_tables_placed_otherwise": r["tables_placed_otherwise"],
        }
        moved.append(row)
        if c["tables_the_true_top_moves"] != r["tables_placed_otherwise"]:
            unequal.append(row)
    furthest = []
    for r in b["cause"]:
        c = counts.get((r["n"], 1.0))
        if c is not None:
            furthest.append(
                {
                    "n": r["n"],
                    "d233": c["furthest_top_from_the_best_of_five"],
                    "d234": r["furthest_in_whole_counts"],
                    "d233_tables_with_an_overlap": c["tables_with_an_overlap"],
                    "d234_tables_with_an_action_in_both_lists": r[
                        "tables_with_an_action_in_both_lists"
                    ],
                }
            )
    s5 = {r["phi"]: r["ll_sa_hom"]["moved_mass"] for r in a["study5"]}
    missed = b["validation_that_missed_it"]
    mass = [
        {"phi": 1.0, "d233": s5[1.0], "d234": missed["probability_of_drawing_one_from_the_model"]},
        {
            "phi": b["tables"]["phi_median"],
            "d233": s5[b["tables"]["phi_median"]],
            "d234": missed["the_same_at_the_median_dispersion"],
        },
    ]
    # the leaves of D183 that D234 shows, against the same cell of D233's record
    leaves = []
    was = {"coverage": "listed_coverage"}
    for r in b["what_if"]["D183"]["largest_moves"]:
        part, _, i, e, field = r["leaf"].split("/")
        cell = a[part]["rows"][int(i)][e]
        if field not in cell:
            continue
        leaves.append(
            {
                "leaf": r["leaf"],
                "d234_on_file": r["on_file"],
                "d233_listed": cell.get(was.get(field, "")),
                "d234_corrected": r["corrected"],
                "d233_corrected": cell[field],
                "apart_at_six_places": round(abs(r["corrected"] - cell[field]), DIGITS),
            }
        )
    w = b["what_if"]["D183"]
    return {
        "tables_moved": moved,
        "tables_moved_rows_unequal": unequal,
        "furthest_top": furthest,
        "probability_of_the_moved_tables_at_study5": mass,
        "coverage_figures_moved": {
            "d233_figures_the_library_puts_lower_at_six_places": a["totals"][
                "figures_the_library_puts_lower_at_six_places"
            ],
            "d234_coverage_leaves_of_d183_moved": w["coverage_leaves_moved"],
            "d233_figures_the_library_puts_higher": a["totals"]["figures_the_library_puts_higher"],
            "d234_coverage_leaves_that_rise": w["coverage_leaves_that_rise"],
        },
        "largest_move": {
            "d233": a["totals"]["largest_move"],
            "d234": abs(w["largest_change"]["change"]),
        },
        "leaves_d234_shows": leaves,
        "leaves_apart_at_six_places": [v for v in leaves if v["apart_at_six_places"]],
    }


# --- 2 and 3. every whole count, with no walk and no lookup of D183's ---------------


def _worlds(listed: dict, largest: int) -> list[dict]:
    """The worlds D183 lists at a true count of at most `largest`, with its figure."""
    s5 = listed["study5"]["exact"]
    out = [("study5", i, r) for i, r in enumerate((s5["phi_1"], s5["phi_median"]))]
    out += [("curve", i, r) for i, r in enumerate(listed["curve"]["rows"])]
    out += [("grid", i, r) for i, r in enumerate(listed["grid"]["rows"])]
    for i, r in enumerate(listed["sim_anchor"]):
        if r["independent"]:
            row = {"n": r["n"], "p_logs": r["p_rest"], "p_state": r["p_env"], "phi": 1.0}
            out.append(("sim_anchor", i, row | {"anchor_g1": r["exact"]}))
    worlds = []
    for part, i, r in out:
        if r["n"] > largest:
            continue
        worlds.append(
            {
                "part": part,
                "row": i,
                "n": r["n"],
                "p_logs": r["p_logs"],
                "p_state": r["p_state"],
                "phi": r["phi"],
                "d183": {e: r[e]["coverage"] for e in ESTIMATORS if e in r},
            }
        )
    return worlds


def whole(largest: int, keys: list[tuple[int, float]], worlds: list[dict], say) -> dict:
    """Every table of at most `largest` actions, every whole count to the cap.

    `keys` are the (true count, dispersion) pairs at which moved tables are counted;
    `worlds` gain `listed` and `corrected` coverage per estimator, summed here.
    """
    cap_ratio = loglinear.CAP_RATIO
    half = loglinear.CHI2_1_95 / 2
    top_arg = cap_ratio * largest + 2
    k = np.arange(top_arg, dtype=np.float64)
    lg = gammaln(k + 1)
    xlx = xlogy(k, k)
    pairs = sorted(set(keys) | {(w["n"], w["phi"]) for w in worlds})
    by_pair: dict[tuple[int, float], list[dict]] = {p: [] for p in pairs}
    for w in worlds:
        by_pair[(w["n"], w["phi"])].append(w)
        w["_lp"] = [
            math.log((1 - w["p_logs"]) * (1 - w["p_state"])),
            math.log(w["p_logs"] * (1 - w["p_state"])),
            math.log((1 - w["p_logs"]) * w["p_state"]),
            math.log(w["p_logs"] * w["p_state"]),
        ]
        w["_acc"] = {e: {"listed": [], "corrected": []} for e in ESTIMATORS}
        w["_mass"], w["_knife"], w["_past"] = [], [], []
    moved = {p: {"tables": 0, "listing_covers": 0, "within_the_knife": 0} for p in pairs}
    # cumulative over the count of actions seen, read off at each true count wanted
    marks = sorted({p[0] for p in pairs})
    run = {"tables": 0, "peaks": 0, "outside": 0, "below": 0, "above": 0, "furthest": 0}
    at_mark = {}
    for n in range(1, largest + 1):
        x = np.arange(n, cap_ratio * n + 1)
        base = lg[x] - lg[x - n] - 2 * xlx[x]
        aa, bb = [], []
        for a in range((n - 1) // 2 + 1):
            b = np.arange(a, n - a)
            aa.append(np.full(b.size, a))
            bb.append(b)
        a_all, b_all = np.concatenate(aa), np.concatenate(bb)
        for s in range(0, a_all.size, BLOCK):
            a, b = a_all[s : s + BLOCK], b_all[s : s + BLOCK]
            m = n - a - b
            twice = np.where(a == b, 1, 2)  # (a, b) and (b, a) have one profile
            ll = base[None, :] + xlx[x[None, :] - (a + m)[:, None]]
            ll += xlx[x[None, :] - (b + m)[:, None]]
            step = np.sign(np.diff(ll, axis=1))
            fell = np.maximum.accumulate(step < 0, axis=1)
            rises_again = np.any((step > 0) & fell, axis=1)
            top_i = ll.argmax(axis=1)
            top_ll = ll[np.arange(a.size), top_i]
            start = np.clip(np.rint(n + a * b / m).astype(np.int64), n, cap_ratio * n)
            w_i = np.clip(start[:, None] + np.array(WINDOW)[None, :], n, cap_ratio * n) - n
            w_ll = np.take_along_axis(ll, w_i, axis=1)
            j = w_ll.argmax(axis=1)
            best_ll = w_ll[np.arange(a.size), j]
            best_i = w_i[np.arange(a.size), j]
            off = top_ll > best_ll
            run["tables"] += int(twice.sum())
            run["peaks"] += int(twice[rises_again].sum())
            run["outside"] += int(twice[off].sum())
            run["below"] += int(twice[off & (top_i < best_i)].sum())
            run["above"] += int(twice[off & (top_i > best_i)].sum())
            if off.any():
                run["furthest"] = max(run["furthest"], int(np.abs(top_i - best_i)[off].max()))
            capped = n + a * b / m > cap_ratio * n
            for n_true, phi in pairs:
                if n_true < n:
                    continue
                here = by_pair[(n_true, phi)]
                if n_true > cap_ratio * n:
                    for w in here:
                        w["_past"].append(_mass(w, n_true, n, a, b, m, twice, lg))
                    continue
                at = ll[:, n_true - n]
                cov = {}
                knife = np.zeros(a.size, dtype=bool)
                for name, b_ll, b_i in (("listed", best_ll, best_i), ("corrected", top_ll, top_i)):
                    margin = at - (b_ll - half * phi)
                    inside = margin >= 0
                    below = ~inside & (b_i + n < n_true)
                    knife |= np.abs(margin) < KNIFE
                    cov[name] = {
                        "ll_sa_hom": capped | inside,
                        "anchor_g1": np.where(capped, inside | below, inside),
                    }
                dif = np.zeros(a.size, dtype=bool)
                for e in ESTIMATORS:
                    dif |= cov["listed"][e] != cov["corrected"][e]
                mv = moved[(n_true, phi)]
                mv["tables"] += int(twice[dif].sum())
                mv["listing_covers"] += int(twice[dif & cov["listed"]["anchor_g1"]].sum())
                mv["within_the_knife"] += int(twice[dif & knife].sum())
                for w in here:
                    p = _mass(w, n_true, n, a, b, m, twice, lg, split=True)
                    w["_mass"].append(float(p.sum()))
                    w["_knife"].append(float(p[knife].sum()))
                    for e in ESTIMATORS:
                        for name in ("listed", "corrected"):
                            w["_acc"][e][name].append(float(p[cov[name][e]].sum()))
        if n in marks:
            at_mark[n] = dict(run)
        if n % 20 == 0:
            say(f"{n} of {largest} actions")
    for w in worlds:
        # no action in both lists: both library functions return [n, no upper end]
        none = (1 - w["p_logs"] * w["p_state"]) ** w["n"]
        for e in ESTIMATORS:
            for name in ("listed", "corrected"):
                w[name] = w.get(name, {})
                w[name][e] = round(math.fsum(w["_acc"][e][name]) + none, DIGITS)
        total = math.fsum(w["_mass"]) + math.fsum(w["_past"]) + none
        w["total_mass_error"] = float(f"{abs(total - 1):.1e}")
        w["mass_within_the_knife"] = float(f"{math.fsum(w['_knife']):.1e}")
        w["mass_past_the_cap"] = float(f"{math.fsum(w['_past']):.1e}")
        for key in ("_lp", "_acc", "_mass", "_knife", "_past"):
            del w[key]
    return {
        "counts": [
            {
                "n": n,
                "tables_with_an_action_in_both_lists": v["tables"],
                "profiles_that_rise_again_after_falling": v["peaks"],
                "top_outside_the_five_counts": v["outside"],
                "top_below_the_five_counts": v["below"],
                "top_above_the_five_counts": v["above"],
                "furthest_in_whole_counts": v["furthest"],
            }
            for n, v in sorted(at_mark.items())
        ],
        "moved": [
            {"n": n, "phi": phi, **moved[(n, phi)]} for n, phi in pairs if (n, phi) in set(keys)
        ],
    }


def _mass(w, n_true, n, a, b, m, twice, lg, split: bool = False):
    """The probability, in world `w`, of each table (a, b, m) and of its mirror (b, a, m)."""
    lp = w["_lp"]
    common = lg[n_true] - lg[a] - lg[b] - lg[m] - lg[n_true - n] + m * lp[3] + (n_true - n) * lp[0]
    p = np.exp(common + a * lp[1] + b * lp[2])
    p = p + np.where(twice == 2, np.exp(common + b * lp[1] + a * lp[2]), 0.0)
    return p if split else float(p.sum())


def held(a: dict, b: dict, w: dict, worlds: list[dict]) -> dict:
    """The third reading beside the two audits' and D183's figures."""
    c233 = {(c["n"], c["phi"]): c for c in a["counts"]}
    c234 = {(r["n"], r["phi"]): r for r in b["tables"]["rows"]}
    cause = {r["n"]: r for r in b["cause"]}
    moved_rows, moved_unequal = [], []
    for r in w["moved"]:
        key = (r["n"], r["phi"])
        row = {
            "n": r["n"],
            "phi": r["phi"],
            "here": r["tables"],
            "d233": c233[key]["tables_the_true_top_moves"] if key in c233 else None,
            "d234": c234[key]["tables_placed_otherwise"] if key in c234 else None,
        }
        moved_rows.append(row)
        if any(row[k] is not None and row[k] != row["here"] for k in ("d233", "d234")):
            moved_unequal.append(row)
    count_rows, count_unequal = [], []
    for r in w["counts"]:
        n = r["n"]
        row = {"n": n, "here": r}
        if (n, 1.0) in c233:
            row["d233"] = {
                "tables_with_an_action_in_both_lists": c233[(n, 1.0)]["tables_with_an_overlap"],
                "furthest_in_whole_counts": c233[(n, 1.0)]["furthest_top_from_the_best_of_five"],
            }
        if n in cause:
            row["d234"] = {k: cause[n][k] for k in r if k in cause[n] and k != "n"}
        ok = all(row[k][f] == r[f] for k in ("d233", "d234") if k in row for f in row[k])
        count_rows.append(row)
        if not ok:
            count_unequal.append(n)
    rows233 = {
        "study5": a["study5"],
        "curve": a["curve"]["rows"],
        "grid": a["grid"]["rows"],
        "sim_anchor": a["sim_anchor"],
    }
    figures = listed_apart = corrected_apart = 0
    largest_listed = largest_corrected = 0.0
    apart = []
    for x in worlds:
        world = (x["n"], x["phi"], x["p_logs"], x["p_state"])
        if x["part"] == "sim_anchor":  # D233 lists only the scenarios with independent lists
            (theirs,) = [
                r
                for r in rows233["sim_anchor"]
                if (r["n"], r["phi"], r["p_logs"], r["p_state"]) == world
            ]
        else:
            theirs = rows233[x["part"]][x["row"]]
        assert (theirs["n"], theirs["phi"], theirs["p_logs"], theirs["p_state"]) == world
        x["d233"] = {e: theirs[e]["coverage"] for e in ESTIMATORS if e in theirs}
        for e in x["d183"]:
            figures += 1
            dl = round(abs(x["listed"][e] - x["d183"][e]), DIGITS)
            dc = round(abs(x["corrected"][e] - x["d233"][e]), DIGITS)
            largest_listed, largest_corrected = max(largest_listed, dl), max(largest_corrected, dc)
            listed_apart += dl > 0
            corrected_apart += dc > 0
            if dl or dc:
                apart.append(
                    {
                        "part": x["part"],
                        "row": x["row"],
                        "n": x["n"],
                        "p_logs": x["p_logs"],
                        "p_state": x["p_state"],
                        "phi": x["phi"],
                        "interval": e,
                        "d183_listed": x["d183"][e],
                        "listed_here": x["listed"][e],
                        "d233_corrected": x["d233"][e],
                        "corrected_here": x["corrected"][e],
                    }
                )
    grid = [x for x in worlds if x["part"] == "grid"]
    low = min(grid, key=lambda x: x["corrected"]["ll_sa_hom"]) if grid else None
    return {
        "tables_moved": moved_rows,
        "tables_moved_rows_unequal": moved_unequal,
        "counts": count_rows,
        "counts_unequal_at": count_unequal,
        "figures": {
            "worlds": len(worlds),
            "figures": figures,
            "listed_here_and_d183_apart_at_six_places": int(listed_apart),
            "largest_such_gap": largest_listed,
            "corrected_here_and_d233_apart_at_six_places": int(corrected_apart),
            "largest_such_gap_corrected": largest_corrected,
            "corrected_above_listed_here": sum(
                x["corrected"][e] > x["listed"][e] for x in worlds for e in ESTIMATORS
            ),
            "largest_mass_within_the_knife": max(x["mass_within_the_knife"] for x in worlds),
            "largest_mass_past_the_cap": max(x["mass_past_the_cap"] for x in worlds),
            "largest_total_mass_error": max(x["total_mass_error"] for x in worlds),
        },
        "figures_apart": apart,
        "lowest_of_the_grid_reached": None
        if low is None
        else {
            "n": low["n"],
            "p_logs": low["p_logs"],
            "p_state": low["p_state"],
            "d183_listed": low["d183"]["ll_sa_hom"],
            "listed_here": low["listed"]["ll_sa_hom"],
            "d233_corrected": low["d233"]["ll_sa_hom"],
            "corrected_here": low["corrected"]["ll_sa_hom"],
        },
    }


def _not_reached(largest: int, listed: dict, a: dict, b: dict) -> str:
    worlds = len(_worlds(listed, 10**9)) - len(_worlds(listed, largest))
    rows = sum(c["n"] > largest for c in a["counts"])
    rows += sum(r["n"] > largest for r in b["tables"]["rows"])
    if not worlds and not rows:
        return (
            f"Every true count either audit lists is reached (the largest is {largest}). The "
            "span of true counts study 5's runs had, which D183 gives as a range and D233 "
            "does not list, is not read."
        )
    return (
        f"True counts above {largest} are not reached: {worlds} of D183's worlds and {rows} "
        "rows of the two audits are read only in part 1."
    )


def build(largest: int = LARGEST, say=lambda *_: None) -> dict:
    listed, a, b = _read(D183), _read(D233), _read(D234)
    keys = sorted(
        {(c["n"], c["phi"]) for c in a["counts"] if c["n"] <= largest}
        | {(r["n"], r["phi"]) for r in b["tables"]["rows"] if r["n"] <= largest}
        | {(r["n"], 1.0) for r in b["cause"] if r["n"] <= largest}
    )
    worlds = _worlds(listed, largest)
    w = whole(largest, keys, worlds, say)
    return {
        "note": (
            f"Post hoc ({DECISION}): not registered, no criterion, no verdict depends on it. "
            "D233's and D234's audits of D183's listing held to each other, and both to every "
            "whole count of every table by other arithmetic and with no walk. Nothing "
            "simulated, no seed. No record, script or page it is about is edited. Says nothing "
            "about any run."
        ),
        "largest_count_reached": largest,
        "not_reached": _not_reached(largest, listed, a, b),
        "knife": KNIFE,
        "check_tolerance": TOL,
        "pinned": {str(p.relative_to(ROOT)): sha256(p) for p in PINNED},
        "cross": cross(a, b),
        "whole": w,
        "held": held(a, b, w, worlds),
        "worlds": worlds,
    }


# --- the page ---------------------------------------------------------------------


def _g(v) -> str:
    return "none" if v is None else f"{v:g}" if isinstance(v, float) else str(v)


def page(d: dict) -> str:
    c, h, f = d["cross"], d["held"], d["held"]["figures"]
    n_max = d["largest_count_reached"]
    last = d["whole"]["counts"][-1]
    out = [
        "# The two audits of D183's listing, held to each other and to a third reading",
        "",
        "Generated by `scripts/two_list_peak_audits_held.py` from "
        "`tests/fixtures/repro/two_list_peak_audits_held.json`; do not edit. Post hoc "
        f"({DECISION}): not registered, no criterion, written knowing every result, and no "
        "verdict depends on it. Written by an AI assistant; the owner has not read it. No "
        "record, script or page this is about was edited. Nothing is adopted.",
        "",
        "## What was asked",
        "",
        "`docs/TWO-LIST-EXACT-PEAK-AUDIT.md` (D233) and `docs/TWO-LIST-PROFILE-PEAK-AUDIT.md` "
        "(D234) were written apart in one wave and both say what D183's listing loses by taking "
        "the top of the profile from five whole counts. D237 kept both and said they agree on "
        "the cause and the direction; no program held one to the other. Both find the top by a "
        "walk that is the top only if the profile has one peak; D234 held that on every table "
        "of 12 and of 30 actions. Both use D183's lookups. This page reads the two records "
        "against each other, then counts again with neither audit's code: every table of at "
        f"most {n_max} actions, the profile at every whole count to the cap by "
        "`scipy.special`, the top taken as the largest value.",
        "",
        "## 1. One record against the other",
        "",
        "| true count | dispersion | D233: tables the true top moves | D234: tables placed "
        "otherwise |",
        "|---|---|---|---|",
    ]
    for r in c["tables_moved"]:
        out.append(
            f"| {r['n']} | {_g(r['phi'])} | {r['d233_tables_the_true_top_moves']} | "
            f"{r['d234_tables_placed_otherwise']} |"
        )
    cm = c["coverage_figures_moved"]
    out += [
        "",
        f"{len(c['tables_moved'])} pairs of a true count and a dispersion are in both records; "
        f"the two counts differ in {len(c['tables_moved_rows_unequal'])}. The furthest the top "
        "is from the best of the five counts: "
        + "; ".join(f"at {r['n']}, {r['d233']} and {r['d234']}" for r in c["furthest_top"])
        + ". The probability of the moved tables at study 5's rates: "
        + "; ".join(
            f"at dispersion {_g(r['phi'])}, {r['d233']:.3e} and {r['d234']:.3e}"
            for r in c["probability_of_the_moved_tables_at_study5"]
        )
        + f". Coverage figures of D183 that move at six places: "
        f"{cm['d233_figures_the_library_puts_lower_at_six_places']} by D233 and "
        f"{cm['d234_coverage_leaves_of_d183_moved']} by D234; that rise: "
        f"{cm['d233_figures_the_library_puts_higher']} and {cm['d234_coverage_leaves_that_rise']}. "
        f"The largest move: {c['largest_move']['d233']:.6f} and {c['largest_move']['d234']:.6f}.",
        "",
        f"Of the {len(c['leaves_d234_shows'])} leaves of D183 that D234's record shows and "
        f"D233's holds, the corrected figures are apart at six places in "
        f"{len(c['leaves_apart_at_six_places'])}:",
        "",
    ]
    if c["leaves_apart_at_six_places"]:
        out += ["| leaf of D183 | D233 corrected | D234 corrected |", "|---|---|---|"]
        out += [
            f"| `{r['leaf']}` | {r['d233_corrected']:.6f} | {r['d234_corrected']:.6f} |"
            for r in c["leaves_apart_at_six_places"]
        ]
        out += [
            "",
            "The cause is in how each is rounded. D233 takes D183's figure, already rounded to "
            "six places, subtracts the probability of the tables that move and rounds again; "
            "D234 sums the tables again and rounds once. Part 3 sums them a third time.",
        ]
    out += [
        "",
        "## 2. Every whole count, no walk",
        "",
        "Cumulative over the tables with an action in both lists. `rise again`: profiles that "
        "rise after they have fallen, at any whole count from the union count to the cap; a "
        "walk is the top only where this is 0.",
        "",
        "| true count | tables | rise again | top outside the five | below | above | furthest "
        "| D233 (tables, furthest) | D234 (the same five) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    shown = {r["n"] for r in c["furthest_top"]} | {r["n"] for r in c["tables_moved"]}
    for r in h["counts"]:
        if r["n"] not in shown and r["n"] != n_max:
            continue
        v = r["here"]
        t233 = (
            f"{r['d233']['tables_with_an_action_in_both_lists']}, "
            f"{r['d233']['furthest_in_whole_counts']}"
            if "d233" in r
            else "not listed"
        )
        t234 = (
            ", ".join(
                str(r["d234"][k])
                for k in (
                    "tables_with_an_action_in_both_lists",
                    "top_outside_the_five_counts",
                    "top_below_the_five_counts",
                    "top_above_the_five_counts",
                    "furthest_in_whole_counts",
                )
            )
            if "d234" in r
            else "not listed"
        )
        out.append(
            f"| {r['n']} | {v['tables_with_an_action_in_both_lists']} | "
            f"{v['profiles_that_rise_again_after_falling']} | {v['top_outside_the_five_counts']} "
            f"| {v['top_below_the_five_counts']} | {v['top_above_the_five_counts']} | "
            f"{v['furthest_in_whole_counts']} | {t233} | {t234} |"
        )
    out += [
        "",
        f"Over all {last['tables_with_an_action_in_both_lists']} tables of at most {n_max} "
        f"actions, {last['profiles_that_rise_again_after_falling']} profiles rise again after "
        f"falling. {len(h['counts'])} true counts were read off; the counts here differ from "
        f"an audit's at {len(h['counts_unequal_at'])} of them"
        + (f" ({', '.join(map(str, h['counts_unequal_at']))})" if h["counts_unequal_at"] else "")
        + ".",
        "",
        "Tables whose verdict the top changes, for either interval, by the closed form:",
        "",
        "| true count | dispersion | here | D233 | D234 |",
        "|---|---|---|---|---|",
    ]
    for r in h["tables_moved"]:
        if r["d234"] is not None:
            out.append(
                f"| {r['n']} | {_g(r['phi'])} | {r['here']} | {_g(r['d233'])} | {_g(r['d234'])} |"
            )
    in_knife = sum(r["within_the_knife"] for r in d["whole"]["moved"])
    covers = sum(r["listing_covers"] for r in d["whole"]["moved"])
    total = sum(r["tables"] for r in d["whole"]["moved"])
    out += [
        "",
        f"The rows are the pairs D234 lists. {len(h['tables_moved'])} pairs were counted, "
        f"every one either audit lists at a true count reached, and "
        f"{sum(r['d233'] is not None for r in h['tables_moved'])} of them are D233's; the "
        f"count here differs from an audit's in {len(h['tables_moved_rows_unequal'])}; the "
        f"record holds each. Of the {total} moved tables summed over the "
        f"pairs, the listing covers and the top does not in {covers}; {in_knife} are within "
        "D183's knife of a cutoff.",
        "",
        "## 3. The coverage, summed a third time",
        "",
        f"{f['worlds']} worlds of D183 at a true count of at most {n_max} ({f['figures']} "
        "figures: an interval in a world). The listed coverage summed here and D183's are "
        f"apart at six places in {f['listed_here_and_d183_apart_at_six_places']} (largest gap "
        f"{f['largest_such_gap']:.6f}). The corrected coverage summed here and D233's are apart "
        f"in {f['corrected_here_and_d233_apart_at_six_places']} (largest gap "
        f"{f['largest_such_gap_corrected']:.6f}). The corrected figure is above the listed one "
        f"in {f['corrected_above_listed_here']}. Not decided here and so a bound on each "
        f"figure: at most {f['largest_mass_within_the_knife']:.1e} of probability within the "
        f"knife and {f['largest_mass_past_the_cap']:.1e} past the cap; the largest error in a "
        f"world's total probability is {f['largest_total_mass_error']:.1e}.",
        "",
    ]
    if h["figures_apart"]:
        out += [
            "| world | dispersion | interval | D183 listed | listed here | D233 corrected | "
            "corrected here |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in h["figures_apart"]:
            out.append(
                f"| {r['n']} actions, rates {_g(r['p_logs'])} and {_g(r['p_state'])} | "
                f"{_g(r['phi'])} | `{r['interval']}` | {r['d183_listed']:.6f} | "
                f"{r['listed_here']:.6f} | {r['d233_corrected']:.6f} | {r['corrected_here']:.6f} |"
            )
        out.append("")
    low = h["lowest_of_the_grid_reached"]
    if low:
        out += [
            f"The lowest figure of the grid's cells reached is at {low['n']} actions, rates "
            f"{_g(low['p_logs'])} and {_g(low['p_state'])}: {low['d183_listed']:.6f} listed by "
            f"D183 and {low['listed_here']:.6f} here; corrected, {low['d233_corrected']:.6f} by "
            f"D233 and {low['corrected_here']:.6f} here.",
            "",
        ]
    out += [
        "## What this does and does not show",
        "",
        "- It holds the two audits' counts to each other and to a count made with neither's "
        "code, and the premise of both walks (one peak) on every table reached. It is not a "
        "fourth audit: it adds no world and no table to either.",
        "- It does not ask the library. The verdicts are the closed form's with the top put "
        "in; D233 and D234 each asked the library for the tables that move and report its "
        "answers. The probability left undecided here is the bound above.",
        "- " + d["not_reached"],
        "- Chapman's interval, D193, D208, D210 and D222 are not read.",
        "- No interval is scored against a run, and the floor is not a row here: "
        "`union_bound` is beside every figure on D233's page, whose worlds these are.",
        "- Nothing is changed in D183's listing, in either audit or on any surface that "
        "prints their figures. Where D233's corrected figure and the sum differ in the sixth "
        "place, D233's record and page keep what they print; the README prints four places.",
        "",
    ]
    return "\n".join(out)


# --- check ------------------------------------------------------------------------


def _leaves(d, path=()):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _leaves(v, (*path, str(k)))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            yield from _leaves(v, (*path, str(i)))
    else:
        yield "/".join(path), d


def differences(on_file, new) -> list[str]:
    a, b = dict(_leaves(on_file)), dict(_leaves(new))
    out = [f"{k}: only in one" for k in sorted(set(a) ^ set(b))]
    for k in sorted(set(a) & set(b)):
        x, y = a[k], b[k]
        if isinstance(x, float) or isinstance(y, float):
            if x is None or y is None or abs(x - y) > TOL:
                out.append(f"{k}: {x} on file, {y} made again")
        elif x != y:
            out.append(f"{k}: {x} on file, {y} made again")
    return out


def quick_check(d: dict) -> list[str]:
    """Seconds: the pins, the page, part 1 again, and parts 2 and 3 to `QUICK` actions."""
    out = [
        f"{rel} is not the file this record read"
        for rel, h in d["pinned"].items()
        if sha256(ROOT / rel) != h
    ]
    if PAGE.read_text() != page(d):
        out.append(f"{PAGE.relative_to(ROOT)} is not the record's page")
    new = build(QUICK)
    out += differences(d["cross"], new["cross"])
    for part, key in (("whole", "counts"), ("whole", "moved"), ("held", "tables_moved")):
        was = [r for r in d[part][key] if r["n"] <= QUICK]
        out += [f"{part}/{key}/{v}" for v in differences(was, new[part][key])]
    was = [w for w in d["worlds"] if w["n"] <= QUICK]
    out += [f"worlds/{v}" for v in differences(was, new["worlds"])]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="make again and compare; write nothing")
    ap.add_argument("--quick", action="store_true", help=f"with --check: to {QUICK} actions")
    ap.add_argument("--largest", type=int, default=LARGEST)
    args = ap.parse_args()
    say = lambda s: print(s, file=sys.stderr, flush=True)  # noqa: E731
    if args.check:
        d = _read(OUT)
        if args.quick:
            bad = quick_check(d)
        else:
            bad = differences(d, build(d["largest_count_reached"], say))
        if not args.quick and PAGE.read_text() != page(d):
            bad.append(f"{PAGE.relative_to(ROOT)} is not the record's page")
        for line in bad:
            print(line)
        print("stale" if bad else "ok")
        return 1 if bad else 0
    d = build(args.largest, say)
    OUT.write_text(json.dumps(d, indent=1) + "\n")
    PAGE.write_text(page(d))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
