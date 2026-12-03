#!/usr/bin/env python3
"""D183's listing looks for the top of the profile in five whole counts: what that costs.

Post hoc; D227. Not registered, no criterion, written knowing every result, and no verdict
depends on it. Nothing registered, sealed or frozen is edited, and neither is any record
this script is about: `scripts/two_list_exact_coverage.py` (D183) and the four scripts that
use its listing (D193, D208, D210, D222) are imported and run in memory, never written.
The outputs are `artifacts/robustness/two-list-profile-peak-audit.json` and
`docs/TWO-LIST-PROFILE-PEAK-AUDIT.md`. Nothing is adopted; the choice is the owner's.

What was found before this (D222). D183 gives the exact coverage of the two-list profile
interval by listing every table and deciding each from the closed-form profile
log-likelihood. To place the cutoff it needs the top of the profile, and
`two_list_exact_coverage.verdicts` takes the top from the five whole counts around the
estimate `n + a b / m`. D222 computed the interval with the library on every table of 30
actions and found four of the 5456 tables placed otherwise than the library places them,
and said that what this means for D183's own figures "is not established here".

What this script does.
1. `cause`: by its own arithmetic (it does not call the listing here), how often the top
   of the profile over whole counts is outside those five counts, how far and on which
   side; and, at small counts, every whole count to the cap, to hold that the profile has
   one peak and that the search used below finds it.
2. `tables`: a corrected listing, which walks from the best of the five counts to the top
   (`climb`), and the tables on which the two listings give another verdict. Each such
   table at the counts named is given to the library (`bounds.anchor_bounds`,
   `sa_hom.sa_hom`), which decides between them. At 30 actions the tables must be D222's.
3. `validation_that_missed_it`: what D183's own comparison with the library could see.
4. `what_if`: each of the five records built again in memory with the corrected listing
   in place of D183's, and compared leaf by leaf with the record on file. D208 and D222
   read D183's record, so they are given the corrected one. The seeded draws of D183,
   D208 and D222 use the library and not the listing; they are carried from the files,
   with the exact figure beside each put in again. The other intervals of D208 and D222
   (the inverted test, mid-p, the two posteriors) do not use the listing and are read
   from the files where the file holds them.
5. `surfaces`: which generated pages, blocks of the README and of `docs/SIM-FINDINGS.md`,
   cells of `MEASUREMENT_CARD.json` and figures of the paper's item would be written
   otherwise, and which records pin the script by its hash.
6. `options`: what each choice open to the owner would touch.

What it does not do. It does not edit D183's script, record or page, or any record that
pins them. It does not say the library is right about the interval: the library's search
is taken as what `anchor_g1` and `ll_sa_hom` are. It does not rebuild the paper, the card
or the dataset. Every figure is of the model's worlds those records list, and none is of
a run, episode or log.

    PYTHONPATH=src uv run python scripts/two_list_profile_peak_audit.py --scratch DIR  # writes both
    PYTHONPATH=src uv run python scripts/two_list_profile_peak_audit.py --check --quick # seconds
    PYTHONPATH=src uv run python scripts/two_list_profile_peak_audit.py --check         # everything
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_alt_dependence as ad  # noqa: E402
import two_list_alt_intervals as ai  # noqa: E402
import two_list_blocks_mnar as bm  # noqa: E402
import two_list_dependence as td  # noqa: E402
import two_list_exact_coverage as tl  # noqa: E402
import two_list_exact_surface as surface  # noqa: E402

from lacuna.estimators import bounds, loglinear  # noqa: E402

OUT = ROOT / "artifacts" / "robustness" / "two-list-profile-peak-audit.json"
PAGE = ROOT / "docs" / "TWO-LIST-PROFILE-PEAK-AUDIT.md"
CARD = ROOT / "MEASUREMENT_CARD.json"
DECISION = "D227"
RECORDS = {
    "D183": ("scripts/two_list_exact_coverage.py", tl),
    "D193": ("scripts/two_list_dependence.py", td),
    "D208": ("scripts/two_list_alt_intervals.py", ai),
    "D210": ("scripts/two_list_blocks_mnar.py", bm),
    "D222": ("scripts/two_list_alt_dependence.py", ad),
}
PINNED = (
    *(script for script, _ in RECORDS.values()),
    *(str(mod.OUT.relative_to(ROOT)) for _, mod in RECORDS.values()),
    "scripts/two_list_exact_surface.py",
    "src/lacuna/estimators/sa_hom.py",
    "src/lacuna/estimators/bounds.py",
    "src/lacuna/estimators/loglinear.py",
    "MEASUREMENT_CARD.json",
)
_LISTING = tl.verdicts  # D183's, kept by name before anything is put in its place
_LISTING_TABLES = bm.verdict_tables
WINDOW = (-2, -1, 0, 1, 2)  # the five whole counts D183's listing looks at
# Chosen by the author of this entry, after every result was known.
CAUSE_COUNTS = (12, 30, 100, 333)
BRUTE_COUNTS = (12, 30)  # every whole count to the cap, on every table
LIBRARY_COUNTS = (12, 30, 100, 333)  # every table the listings disagree on goes to the library
SPAN_COUNTS = (10, 12, 20, 25, 30, 50, 100, 150, 200, 333, 400)
SMALL_N = 30
DIGITS = tl.DIGITS
TOL = tl.CHECK_TOL
SHOWN = 12  # moved leaves a record's block lists, largest first


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- the profile, the five counts, and the walk to the top -------------------------


def profile(look, x, n, na, nb):
    """The closed-form profile log-likelihood at whole counts `x` (D153's form)."""
    return look.lg[x] - look.lg[x - n] + look.xlx[x - na] + look.xlx[x - nb] - 2 * look.xlx[x]


def tops(a, b, m, look):
    """On arrays of tables with `m` >= 1: the top among the five counts, and the top.

    Returns (n, cap, window_x, window_ll, top_x, top_ll). `climb` starts from the best of
    the five and moves one whole count at a time, each way, while the profile rises; it
    stops at the union count and at the cap, where the library's search stops.
    """
    a, b, m = (np.asarray(v, dtype=np.int64) for v in (a, b, m))
    n, na, nb = a + b + m, a + m, b + m
    cap = loglinear.CAP_RATIO * n
    start = np.clip(np.rint(n + a * b / m).astype(np.int64), n, cap)
    w_ll = np.full(n.shape, -np.inf)
    w_x = np.zeros(n.shape, dtype=np.int64)
    for d in WINDOW:
        x = np.clip(start + d, n, cap)
        v = profile(look, x, n, na, nb)
        better = v > w_ll
        w_ll = np.where(better, v, w_ll)
        w_x = np.where(better, x, w_x)
    t_x, t_ll = climb(w_x, w_ll, n, na, nb, cap, look)
    return n, cap, w_x, w_ll, t_x, t_ll


def climb(x0, ll0, n, na, nb, cap, look):
    """From `x0`, one whole count at a time while the profile rises; a bounded search."""
    shape = x0.shape
    x, ll = x0.ravel().copy(), ll0.ravel().copy()
    n, na, nb, cap = (np.broadcast_to(v, shape).ravel() for v in (n, na, nb, cap))
    for d in (-1, 1):
        live = np.arange(x.size)
        while live.size:
            nxt = x[live] + d
            ok = (nxt >= n[live]) & (nxt <= cap[live])
            live, nxt = live[ok], nxt[ok]
            v = profile(look, nxt, n[live], na[live], nb[live])
            up = v > ll[live]
            live, nxt, v = live[up], nxt[up], v[up]
            x[live], ll[live] = nxt, v
    return x.reshape(shape), ll.reshape(shape)


def _profile_verdicts(n_true, a, b, m, phi, look, corrected: bool):
    """(inside, below, knife or past the cap, capped) on arrays of tables with m >= 1."""
    n, cap, w_x, w_ll, t_x, t_ll = tops(a, b, m, look)
    best_x, best_ll = (t_x, t_ll) if corrected else (w_x, w_ll)
    na, nb = a + m, b + m
    past_cap = n_true > cap
    at = np.where(past_cap, cap, n_true)
    margin = profile(look, at, n, na, nb) - (best_ll - loglinear.CHI2_1_95 * phi / 2)
    inside = margin >= 0
    below = ~inside & (best_x < n_true)
    undecided = past_cap | (np.abs(margin) < tl.KNIFE)
    capped = n + a * b / m > cap
    return inside, below, undecided, capped


def corrected_verdicts(n_true: int, m: int, phi: float, look):
    """`two_list_exact_coverage.verdicts` with the top of the profile found, not windowed.

    Chapman's verdicts and the tables with nothing in both lists are D183's own, from
    D183's function; the two profile intervals are decided again with `climb`.
    """
    a0, b0, valid, out = _LISTING(n_true, m, phi, look)
    if m == 0:
        return a0, b0, valid, out
    a, b = np.where(valid, a0, 0), np.where(valid, b0, 0)
    inside, below, und, capped = _profile_verdicts(n_true, a, b, m, phi, look, True)
    undecided = valid & und
    out = dict(out)
    out["ll_sa_hom"] = (capped | inside, ~capped & below, undecided & ~capped)
    out["anchor_g1"] = (np.where(capped, inside | below, inside), ~capped & below, undecided)
    return a0, b0, valid, out


def corrected_verdict_tables(n_true: int, a, b, m, phi: float, look) -> dict:
    """`two_list_blocks_mnar.verdict_tables` (D210's copy of the listing), corrected alike."""
    out = dict(_LISTING_TABLES(n_true, a, b, m, phi, look))
    a, b, m = (np.asarray(v, dtype=np.int64) for v in (a, b, m))
    none = m == 0
    # a table with nothing in both lists is the library's by D210's own lines; it is
    # given a stand-in here (one action, in both lists) and masked below
    a1, b1, ms = np.where(none, 0, a), np.where(none, 0, b), np.where(none, 1, m)
    inside, below, und, capped = _profile_verdicts(n_true, a1, b1, ms, phi, look, True)
    out["ll_sa_hom"] = (none | capped | inside, ~none & ~capped & below, ~none & und & ~capped)
    out["anchor_g1"] = (
        none | np.where(capped, inside | below, inside),
        ~none & ~capped & below,
        ~none & und,
    )
    return out


def _grid(n_true: int, m: int):
    r = n_true - m
    a0 = np.arange(r + 1)[:, None]
    b0 = np.arange(r + 1)[None, :]
    valid = (a0 + b0) <= r
    return np.where(valid, a0, 0), np.where(valid, b0, 0), valid


# --- part 1: the cause ---------------------------------------------------------------


def cause(n_true: int, look, brute: bool) -> dict:
    """How the five counts sit against the top, over every table of `n_true` actions."""
    tables = outside = under = over = 0
    furthest, furthest_at, largest_drop = 0, None, 0.0
    peaks_checked = more_than_one_peak = climb_is_not_the_top = 0
    for m in range(1, n_true + 1):
        a, b, valid = _grid(n_true, m)
        n, cap, w_x, w_ll, t_x, t_ll = tops(a, b, m, look)
        off = valid & (t_x != w_x)
        tables += int(valid.sum())
        outside += int(off.sum())
        under += int((off & (t_x < w_x)).sum())
        over += int((off & (t_x > w_x)).sum())
        dist = np.where(off, np.abs(t_x - w_x), 0)
        if dist.max() > furthest:
            i, j = np.unravel_index(int(dist.argmax()), dist.shape)
            furthest = int(dist[i, j])
            furthest_at = {
                "a": int(a[i, j]),
                "b": int(b[i, j]),
                "m": m,
                "estimate": round(float(n[i, j] + a[i, j] * b[i, j] / m), 3),
                "best_of_the_five_counts": int(w_x[i, j]),
                "top_of_the_profile": int(t_x[i, j]),
            }
        largest_drop = max(largest_drop, float(np.where(off, t_ll - w_ll, 0.0).max()))
        if brute:
            for i, j in zip(*np.nonzero(valid), strict=True):
                ni, na, nb = int(n[i, j]), int(a[i, j]) + m, int(b[i, j]) + m
                x = np.arange(ni, loglinear.CAP_RATIO * ni + 1)
                ll = profile(look, x, ni, na, nb)
                step = np.sign(np.diff(ll))
                step = step[step != 0]
                peaks_checked += 1
                # one peak: the profile never rises again once it has fallen
                more_than_one_peak += bool(np.any(np.diff(step) > 0))
                climb_is_not_the_top += ll[int(t_x[i, j]) - ni] != ll.max()
    out = {
        "n": n_true,
        "tables_with_an_action_in_both_lists": tables,
        "top_outside_the_five_counts": outside,
        "share": round(outside / tables, 4),
        "top_below_the_five_counts": under,
        "top_above_the_five_counts": over,
        "furthest_in_whole_counts": furthest,
        "furthest_at": furthest_at,
        "largest_shortfall_of_the_cutoff_in_log_likelihood": round(largest_drop, 4),
    }
    if brute:
        out["every_whole_count_to_the_cap"] = {
            "tables": peaks_checked,
            "profiles_with_more_than_one_peak": more_than_one_peak,
            "tables_where_the_walk_is_not_the_top": int(climb_is_not_the_top),
        }
    return out


# --- part 2: the tables the two listings place otherwise ---------------------------


def differing(n_true: int, phi: float, look) -> list[dict]:
    """Tables D183's listing settles by its closed form otherwise than the corrected one.

    A table D183's listing hands to the library (its `undecided`) is not one of these:
    there the record already holds the library's verdict.
    """
    out = []
    for m in range(1, n_true + 1):
        a, b, valid = _grid(n_true, m)
        old = _profile_verdicts(n_true, a, b, m, phi, look, False)
        new = _profile_verdicts(n_true, a, b, m, phi, look, True)
        n, cap, w_x, _, t_x, _ = tops(a, b, m, look)
        capped = old[3]
        # the same reading of (inside, below) that D183 makes for each estimator
        sa = [(capped | v[0], ~capped & v[1]) for v in (old, new)]
        an = [(np.where(capped, v[0] | v[1], v[0]), ~capped & v[1]) for v in (old, new)]
        d_sa = valid & ~(old[2] & ~capped) & ((sa[0][0] != sa[1][0]) | (sa[0][1] != sa[1][1]))
        d_an = valid & ~old[2] & ((an[0][0] != an[1][0]) | (an[0][1] != an[1][1]))
        for i, j in zip(*np.nonzero(d_sa | d_an), strict=True):
            out.append(
                {
                    "a": int(a[i, j]),
                    "b": int(b[i, j]),
                    "m": m,
                    "estimate": round(float(n[i, j] + a[i, j] * b[i, j] / m), 3),
                    "best_of_the_five_counts": int(w_x[i, j]),
                    "top_of_the_profile": int(t_x[i, j]),
                    "ll_sa_hom": bool(d_sa[i, j]),
                    "anchor_g1": bool(d_an[i, j]),
                    "listing_covers": bool(an[0][0][i, j]),
                    "corrected_covers": bool(an[1][0][i, j]),
                    "corrected_ends_below": bool(an[1][1][i, j]),
                    "corrected_is_within_the_knife": bool(new[2][i, j]),
                }
            )
    return out


def library_says(n_true: int, phi: float, tables: list[dict]) -> dict:
    """The library on each table: with which of the two listings its verdict agrees."""
    with_corrected = with_listing = 0
    ends = []
    for t in tables:
        for e in ("anchor_g1", "ll_sa_hom"):
            if not t[e] or (e == "anchor_g1" and phi != 1.0):
                continue  # `anchor_g1` takes no dispersion
            covers, below, _ = tl._library(e, t["a"], t["b"], t["m"], n_true, phi)
            if (covers, below) == (t["corrected_covers"], t["corrected_ends_below"]):
                with_corrected += 1
            elif covers == t["listing_covers"]:
                with_listing += 1
        if phi == 1.0:
            arr = np.zeros(8, dtype=np.int64)
            arr[3], arr[4], arr[7] = t["a"], t["b"], t["m"]
            e = bounds.anchor_bounds(arr, 1.0)
            ends.append([float(e.lo), float(e.hi) if math.isfinite(e.hi) else None])
    return {
        "verdicts_agreeing_with_the_corrected_listing": with_corrected,
        "verdicts_agreeing_with_d183s_listing": with_listing,
        "library_ends": ends,
    }


def _mass(n_true: int, tables: list[dict], c: list[float]) -> float:
    return math.fsum(ad._table_p(n_true, t["a"], t["b"], t["m"], c) for t in tables)


def tables_part(world: dict, d222: dict, say) -> dict:
    n5, phi5 = world["n"], world["phi_median"]
    c5 = td.cells(world["p_logs"], world["p_state"], 1.0)
    rows = []
    for n_true in SPAN_COUNTS:
        look = tl.Lookup(loglinear.CAP_RATIO * n_true + 3)
        for phi in (1.0, phi5):
            ts = differing(n_true, phi, look)
            row = {
                "n": n_true,
                "phi": phi,
                "tables": sum((n_true - m + 1) * (n_true - m + 2) // 2 for m in range(n_true + 1)),
                "tables_placed_otherwise": len(ts),
                "listing_covers_and_corrected_does_not": sum(
                    t["listing_covers"] and not t["corrected_covers"] for t in ts
                ),
                "largest_overlap_among_them": max((t["m"] for t in ts), default=None),
                "probability_at_study5s_rates": float(f"{_mass(n_true, ts, c5):.3e}"),
            }
            if n_true in LIBRARY_COUNTS:
                lib = library_says(n_true, phi, ts)
                row["library"] = {k: v for k, v in lib.items() if k != "library_ends"}
                if n_true == SMALL_N and phi == 1.0:
                    row["the_tables"] = [
                        t | {"library_lower_end": lo, "library_upper_end": hi}
                        for t, (lo, hi) in zip(ts, lib["library_ends"], strict=True)
                    ]
            rows.append(row)
        say(f"  N = {n_true}")
    theirs = d222["small"]["profile_tables_the_listing_misplaces"]
    mine = next(r for r in rows if r["n"] == SMALL_N and r["phi"] == 1.0)["the_tables"]
    same = sorted((t["a"], t["b"], t["m"], t["library_lower_end"], t["profile_peak"])
                  for t in theirs) == sorted(
        (t["a"], t["b"], t["m"], t["library_lower_end"], t["top_of_the_profile"]) for t in mine
    )  # fmt: skip
    return {
        "phi_median": phi5,
        "study5_count": n5,
        "rows": rows,
        "at_30_actions_the_tables_are_d222s": same,
        "d222_names": len(theirs),
    }


def missed(world: dict, d183: dict, rows: list[dict]) -> dict:
    """What D183's `validate` could have seen: every table of 12, a sample at study 5's."""
    v = d183["validation"]
    small = [r for r in rows if r["n"] == v["every_table_of_n"]]
    at5 = next(r for r in rows if r["n"] == world["n"] and r["phi"] == 1.0)
    at5s = next(r for r in rows if r["n"] == world["n"] and r["phi"] != 1.0)
    return {
        "every_table_of_n": v["every_table_of_n"],
        "tables_placed_otherwise_there": sum(r["tables_placed_otherwise"] for r in small),
        "sampled_at_n": v["sampled_at_n"],
        "sample": v["sample"],
        "verdicts_that_differ_in_the_record": len(v["verdicts_that_differ"]),
        "share_of_all_tables_placed_otherwise_at_that_count": float(
            f"{at5['tables_placed_otherwise'] / at5['tables']:.3e}"
        ),
        "probability_of_drawing_one_from_the_model": at5["probability_at_study5s_rates"],
        "the_same_at_the_median_dispersion": at5s["probability_at_study5s_rates"],
    }


# --- part 4: every record built again with the corrected listing -------------------


@contextlib.contextmanager
def swapped(pairs):
    """Module attributes replaced in memory for the length of the block. No file is written."""
    old = [(obj, name, getattr(obj, name)) for obj, name, _ in pairs]
    for obj, name, new in pairs:
        setattr(obj, name, new)
    try:
        yield
    finally:
        for obj, name, was in old:
            setattr(obj, name, was)


def _on_file(key: str) -> dict:
    return json.loads(RECORDS[key][1].OUT.read_text())


def _d208_exact_from_file(on_file: dict):
    """D208's other intervals do not use the listing: read them from D208's record."""
    rows = {}
    for r in (*on_file["scenarios"], on_file["study5"], *on_file["curve"]["rows"],
              *on_file["grid"]["rows"]):  # fmt: skip
        rows.setdefault((r["n"], r["p_logs"], r["p_state"]), {}).update(r)

    def exact(n_true, p1, p2, look=None, bayes=True):
        r = rows[n_true, p1, p2]
        names = ai.NEW if bayes else ai.CONDITIONAL
        return {"total_mass_error": r.get("total_mass_error")} | {e: r[e] for e in names}

    return exact


def _d208_draws_from_file(on_file: dict):
    """D208's draws are the library's; carried, with the exact figure put beside again."""

    def draws(rows, say=lambda *_: None, reps=ai.DRAW_REPS):
        out = copy.deepcopy(on_file["draws"])
        for blk, r in zip(out["rows"], rows, strict=True):
            assert blk["scenario"] == r["scenario"]
            for name, row in blk.items():
                if isinstance(row, dict) and "exact" in row:
                    share = row["covered"] / reps
                    mcse = math.sqrt(max(share * (1 - share), 1e-12) / reps)
                    row["exact"] = ai._exact_of(r, name)
                    row["drawn_minus_exact_in_mcse"] = round((share - row["exact"]) / mcse, 2)
        return out

    return draws


def _d222_exact_from_file(on_file: dict):
    rows = {}
    for r in (*(r for blk in on_file["ladder"] for r in blk["rows"]), *on_file["sim"]):
        rows[r["n"], tuple(r["cells"])] = r
    real = ad.exact_cells

    def exact_cells(n_true, c, look=None, bayes=True):
        r = rows.get((n_true, tuple(round(v, 8) for v in c)))
        if r is None or not bayes:
            return real(n_true, c, look, bayes)  # part 3's worlds at 30 actions: seconds
        return {"total_mass_error": r["total_mass_error"]} | {e: r[e] for e in ad.NEW}

    return exact_cells


def _d222_draws_from_file(on_file: dict):
    def draws(top, sims, p1, p2, say, reps=ad.DRAW_REPS):
        out = copy.deepcopy(on_file["draws"])
        by_psi = {r["psi"]: r for r in top["rows"]}
        worlds = [by_psi[psi] for psi in ad.DRAW_PSI] + list(sims)
        for blk, w in zip(out["rows"], worlds, strict=True):
            for name, row in blk.items():
                if isinstance(row, dict) and "exact" in row:
                    ex = ad._exact_of(w, name)
                    share = row["covered"] / reps
                    row["exact"] = ex
                    row["drawn_minus_exact_in_se_of_the_exact"] = round(
                        (share - ex) / math.sqrt(ex * (1 - ex) / reps), 2
                    )
        return out

    return draws


def rebuild(key: str, scratch: Path, say) -> dict:
    """One record as its own script builds it, the corrected listing in place of D183's."""
    on_file = _on_file(key)
    d183_new = scratch / "D183.json"
    pairs = [(tl, "verdicts", corrected_verdicts), (bm, "verdict_tables", corrected_verdict_tables)]
    if key == "D183":
        pairs.append((tl, "fresh_draws", lambda anchor, say=None: on_file["fresh_draws"]))
    if key == "D208":
        pairs += [
            (ai, "D183", d183_new),
            (ai, "exact", _d208_exact_from_file(on_file)),
            (ai, "draws", _d208_draws_from_file(on_file)),
        ]
    if key == "D222":
        pairs += [
            (ad, "D183", d183_new),
            (ad, "exact_cells", _d222_exact_from_file(on_file)),
            (ad, "draws", _d222_draws_from_file(on_file)),
        ]
    with swapped(pairs):
        return RECORDS[key][1].build(progress=say)


def _leaves(d, path=()):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _leaves(v, (*path, str(k)))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            yield from _leaves(v, (*path, str(i)))
    else:
        yield path, d


def _is_number(v) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


COVERAGE_WORDS = ("coverage", "min", "max", "mean", "exact")


def compare(on_file: dict, new: dict) -> dict:
    """The record on file against the record built with the corrected listing, by leaf."""
    a = dict(_leaves({k: v for k, v in on_file.items() if k != "pinned"}))
    b = dict(_leaves({k: v for k, v in new.items() if k != "pinned"}))
    moved, words, small = [], [], 0
    for path in sorted(set(a) | set(b)):
        x, y = a.get(path, "(absent)"), b.get(path, "(absent)")
        if x == y:
            continue
        if _is_number(x) and _is_number(y):
            if abs(x - y) <= TOL:
                small += 1
                continue
            moved.append({"leaf": "/".join(path), "on_file": x, "corrected": y,
                          "change": round(y - x, DIGITS)})  # fmt: skip
        else:
            words.append({"leaf": "/".join(path), "on_file": x, "corrected": y})
    moved.sort(key=lambda r: -abs(r["change"]))
    parts: dict[str, int] = {}
    for r in (*moved, *words):
        part = r["leaf"].split("/", 1)[0]
        parts[part] = parts.get(part, 0) + 1
    cov = [r for r in moved if r["leaf"].rsplit("/", 1)[-1] in COVERAGE_WORDS]
    counts = [r for r in moved if isinstance(r["on_file"], int) and isinstance(r["corrected"], int)]
    return {
        "leaves": len(a),
        "leaves_the_same": len(a) - len(moved) - len(words) - small,
        "leaves_moved_within_the_check_tolerance": small,
        "leaves_moved_past_the_check_tolerance": len(moved),
        "of_which_whole_numbers": len(counts),
        "of_which_move_in_the_fourth_decimal": sum(
            round(r["on_file"], 4) != round(r["corrected"], 4) for r in moved
        ),
        "of_which_move_in_the_third_decimal": sum(
            round(r["on_file"], 3) != round(r["corrected"], 3) for r in moved
        ),
        "leaves_that_differ_by_part_of_the_record": parts,
        "largest_change": next((r for r in moved if r not in counts), None),
        "coverage_leaves_moved": len(cov),
        "coverage_leaves_that_rise": sum(r["change"] > 0 for r in cov),
        "leaves_that_are_not_numbers_and_differ": words,
        "whole_numbers_moved": counts,
        "largest_moves": [r for r in moved if r not in counts][:SHOWN],
        "would_pass_its_own_check": not moved and not words,
    }


def _changed_lines(old: str, new: str) -> int:
    a, b = old.splitlines(), new.splitlines()
    return sum(x != y for x, y in zip(a, b, strict=False)) + abs(len(a) - len(b))


# The cells MEASUREMENT_CARD.json's `two_list_exact` reads (scripts/make_card.py), at the
# card's four decimals. `tests/test_two_list_profile_peak_audit.py` holds this to the card.
def card_cells(x: dict) -> dict:
    ex = x["study5"]["exact"]

    def summary(part: str) -> dict:
        s = x[part]["summary"]["ll_sa_hom"]
        return {
            "cells": s["cells"],
            "below_nominal": s["below_nominal"],
            "below_the_bar": s["below_the_bar"],
            "lowest": round(s["min"], 4),
            "lowest_at": s["min_at"],
            "more_often_ends_below_than_starts_above": s["more_mass_below_than_above"],
        }

    return {
        "ll_sa_hom_at_dispersion_1": round(ex["phi_1"]["ll_sa_hom"]["coverage"], 4),
        "ll_sa_hom_at_the_median_dispersion": round(ex["phi_median"]["ll_sa_hom"]["coverage"], 4),
        "same_rates_other_counts": summary("curve"),
        "grid_chosen_after_the_results": summary("grid"),
        "below_nominal": x["sim_anchor_summary"]["exact_below_nominal"],
        "below_the_bar": x["sim_anchor_summary"]["exact_below_the_bar"],
        "by_scenario": {
            r["scenario"]: round(r["exact"]["coverage"], 4)
            for r in x["sim_anchor"]
            if r["independent"]
        },
    }


# The figures of the paper's item that `tests/test_paper.py` binds to D183's and D193's
# records (its BODY_CLAIMS), with the decimals the paper prints.
def paper_cells(d183: dict, d193: dict) -> dict:
    (name,) = d183["sim_anchor_summary"]["exact_below_the_bar"] or [None]
    row = next((r for r in d183["sim_anchor"] if r["scenario"] == name), None)
    twice = next(r for r in d193["dependence"]["rows"] if r["psi"] == 2.0)
    s = d193["dependence"]["summary"]
    return {
        "plain profile at study 5's rates": round(
            d183["study5"]["exact"]["phi_1"]["ll_sa_hom"]["coverage"], 3
        ),
        "at the median dispersion": round(
            d183["study5"]["exact"]["phi_median"]["ll_sa_hom"]["coverage"], 3
        ),
        "scenarios under nominal": d183["sim_anchor_summary"]["exact_below_nominal"],
        "the scenario under the bar": name,
        "its exact coverage": round(row["exact"]["coverage"], 3) if row else None,
        "plain, at or above the bar from": s["ll_sa_hom"]["at_or_above_the_bar_from"],
        "plain, at or above the bar to": s["ll_sa_hom"]["at_or_above_the_bar_to"],
        "scaled, at or above the bar from": s["ll_sa_hom_scaled"]["at_or_above_the_bar_from"],
        "scaled, at or above the bar to": s["ll_sa_hom_scaled"]["at_or_above_the_bar_to"],
        "plain at an odds ratio of 2": round(twice["ll_sa_hom"]["coverage"], 3),
        "scaled at an odds ratio of 2": round(twice["ll_sa_hom_scaled"]["coverage"], 3),
        "worlds where union_bound covers": d193["floor"]["blocks_where_union_bound_covers_1"],
        "readings that lose to union_bound": d193["floor"]["readings"]["loses"],
        "readings": d193["floor"]["interval_readings"],
    }


def _differs(a: dict, b: dict) -> dict:
    fa, fb = dict(_leaves(a)), dict(_leaves(b))
    return {
        "/".join(k): {"on_file": fa.get(k), "corrected": fb.get(k)}
        for k in sorted(set(fa) | set(fb))
        if fa.get(k) != fb.get(k)
    }


def surfaces(new: dict[str, dict]) -> dict:
    """What each generated surface would say with the corrected records behind it."""
    pages = {}
    scratch_d183 = new["_d183_path"]
    for key, (_, mod) in RECORDS.items():
        with swapped([(td, "D183", scratch_d183)]):
            text = mod.page(new[key])
        pages[str(mod.PAGE.relative_to(ROOT))] = _changed_lines(mod.PAGE.read_text(), text)
    notes = {}
    for key in ("D193", "D208", "D222"):
        mod = RECORDS[key][1]
        was = mod._noted(mod.SIM_FINDINGS.read_text())
        notes[key] = mod.sim_findings_note(new[key]) != was
    old183, old193 = _on_file("D183"), _on_file("D193")
    pins = {
        key: sorted(p for p in mod.PINNED if p.startswith("scripts/two_list"))
        for key, (_, mod) in RECORDS.items()
    }
    return {
        "generated_pages_lines_that_change": pages,
        "blocks_of_d192_that_change": surface.stale(new["D183"]),
        "generated_lines_of_sim_findings_that_change": notes,
        "measurement_card_cells_that_change": _differs(card_cells(old183), card_cells(new["D183"])),
        "paper_figures_that_change": _differs(
            paper_cells(old183, old193), paper_cells(new["D183"], new["D193"])
        ),
        "scripts_each_record_pins_by_hash": pins,
    }


def options(d: dict) -> list[dict]:
    """The choices, and what the audit's own figures say each would touch."""
    wi = d["what_if"]
    moved = [k for k in RECORDS if not wi[k]["would_pass_its_own_check"]]
    s = d["surfaces"]
    return [
        {
            "option": "A",
            "what": "Leave every record as it is and keep this page beside them.",
            "touches": "Nothing. D183's page keeps figures that are not the library's in the "
            "leaves this record lists; D222's page and this one say so.",
            "records_with_figures_that_differ_from_the_library": moved,
        },
        {
            "option": "B",
            "what": "Put the walk to the top (`climb`) into `two_list_exact_coverage.verdicts` "
            "and D210's copy of it, and make the records again.",
            "touches": "Both scripts' hashes move, and every record that pins either must be "
            "made again whether or not a figure of its own moves; then the pages, the "
            "generated blocks, the card and the floor report from them.",
            "records_to_make_again": sorted(RECORDS),
            "records_whose_figures_move": moved,
            "pages_with_changed_lines": sorted(
                k for k, v in s["generated_pages_lines_that_change"].items() if v
            ),
            "paper_figures_that_change": sorted(s["paper_figures_that_change"]),
            "card_cells_that_change": sorted(s["measurement_card_cells_that_change"]),
        },
        {
            "option": "C",
            "what": "Leave D183's listing and send to the library every table whose top is "
            "outside the five counts, as it already sends the tables at the cutoff.",
            "touches": "The same files as B: it is an edit of the same function, and gives "
            "the same verdicts wherever the library agrees with the corrected listing. It "
            "is slower by the share of tables part 1 gives.",
            "records_to_make_again": sorted(RECORDS),
        },
    ]


# --- the record --------------------------------------------------------------------


def cheap(d183: dict, d222: dict, say=lambda *_: None) -> dict:
    """Parts 1 to 3: no record is built again. Minutes."""
    world = d183["study5"]["world"]
    say("the cause")
    cs = []
    for n in CAUSE_COUNTS:
        cs.append(cause(n, tl.Lookup(loglinear.CAP_RATIO * n + 3), n in BRUTE_COUNTS))
        say(f"  N = {n}")
    say("the tables the two listings place otherwise")
    tp = tables_part(world, d222, say)
    return {"cause": cs, "tables": tp, "validation_that_missed_it": missed(world, d183, tp["rows"])}


def build(scratch: Path, reuse: bool, say=lambda *_: None) -> dict:
    d183, d222 = _on_file("D183"), _on_file("D222")
    out = {
        "note": (
            f"Post hoc ({DECISION}): not registered, no criterion, no verdict depends on it. "
            "D183's listing of the two-list profile interval takes the top of the profile "
            "from five whole counts; this is what that does to D183's figures and to the "
            "four records that use the listing. No record, script or page it is about is "
            "edited; the corrected listing lives in this script. Nothing is adopted."
        ),
        "nominal": tl.NOMINAL,
        "bar": tl.BAR,
        "check_tolerance": TOL,
        "pinned": {p: sha256(ROOT / p) for p in PINNED},
        "window": list(WINDOW),
    }
    out |= cheap(d183, d222, say)
    scratch.mkdir(parents=True, exist_ok=True)
    new, seconds = {}, {}
    for key in RECORDS:  # D183 first: D208 and D222 read the corrected record
        path = scratch / f"{key}.json"
        if reuse and path.is_file():
            new[key] = json.loads(path.read_text())
            say(f"{key}: read from {path}")
            continue
        say(f"{key}: built again with the corrected listing")
        t0 = time.monotonic()
        # through JSON, as the record on file went
        new[key] = json.loads(json.dumps(rebuild(key, scratch, say)))
        seconds[key] = time.monotonic() - t0
        path.write_text(json.dumps(new[key], indent=1) + "\n")
    out["what_if"] = {key: compare(_on_file(key), new[key]) for key in RECORDS}
    out["what_if"]["D222"]["tables_d222_would_then_name"] = len(
        new["D222"]["small"]["profile_tables_the_listing_misplaces"]
    )
    out["surfaces"] = surfaces(new | {"_d183_path": scratch / "D183.json"})
    out["options"] = options(out)
    return out


# --- the page ----------------------------------------------------------------------


def _g(x) -> str:
    return "none" if x is None else f"{x:g}" if isinstance(x, float) else str(x)


def page(d: dict) -> str:
    cs, tp, ms, wi, sf = (
        d["cause"], d["tables"], d["validation_that_missed_it"], d["what_if"], d["surfaces"],
    )  # fmt: skip
    L = [
        "# The top of the profile in D183's listing: an audit, and a choice for the owner",
        "",
        f"Generated by `scripts/two_list_profile_peak_audit.py` from "
        f"`{OUT.relative_to(ROOT)}`; not typed. Post hoc ({DECISION}): not registered, no "
        "criterion, written knowing every result, and no verdict depends on it. Written by "
        "an AI assistant; the owner has not read it. No record, script or page this is "
        "about was edited. Nothing is adopted.",
        "",
        "## What was asked",
        "",
        "D183 (`docs/TWO-LIST-EXACT-COVERAGE.md`) gives the exact coverage of the two-list "
        "profile interval by listing every table. D222 computed the interval with the "
        f"library on every table of {SMALL_N} actions and found D183's listing placing "
        f"{tp['d222_names']} tables otherwise, because the listing takes the top of the "
        "profile from the five whole counts around the estimate. D222 left open what that "
        "means for D183's own figures and for the records that use the listing. This page "
        "answers that, and lays out what each choice would touch.",
        "",
        "## 1. The cause",
        "",
        "The profile log-likelihood of the true count, over whole counts, does not peak at "
        "the estimate `n + a b / m`: with few actions in both lists the top is lower, and "
        "can be many counts lower. The listing's cutoff is the top less a constant, so a "
        "top read too low gives a cutoff too low and an interval too wide. The error can "
        "only make a table look covered. Computed here by this script's own arithmetic, "
        "over every table with an action in both lists:",
        "",
        "| true count | tables | top outside the five counts | share | top below | top above "
        "| furthest, in whole counts | largest shortfall of the cutoff |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in cs:
        L.append(
            f"| {c['n']} | {c['tables_with_an_action_in_both_lists']} | "
            f"{c['top_outside_the_five_counts']} | {c['share']:.4f} | "
            f"{c['top_below_the_five_counts']} | {c['top_above_the_five_counts']} | "
            f"{c['furthest_in_whole_counts']} | "
            f"{c['largest_shortfall_of_the_cutoff_in_log_likelihood']:.4f} |"
        )
    f = cs[-1]["furthest_at"]
    L += [
        "",
        f"At {cs[-1]['n']} actions the furthest is the table (a, b, m) = ({f['a']}, {f['b']}, "
        f"{f['m']}): estimate {_g(f['estimate'])}, best of the five counts "
        f"{f['best_of_the_five_counts']}, top of the profile {f['top_of_the_profile']}. The "
        "shortfall is in log-likelihood; the cutoff itself is "
        f"{loglinear.CHI2_1_95 / 2:.4f} under the top. The top is outside the five counts on "
        "a large share of tables and the verdict moves on few, because the profile is flat "
        "near its top and the true count is seldom that close to an end of the interval.",
        "",
    ]
    for c in cs:
        b = c.get("every_whole_count_to_the_cap")
        if b:
            L.append(
                f"- At {c['n']} actions every whole count from the union count to the cap was "
                f"evaluated on each of {b['tables']} tables: "
                f"{b['profiles_with_more_than_one_peak']} profiles have more than one peak, "
                f"and on {b['tables_where_the_walk_is_not_the_top']} the walk used below "
                "stops short of the top."
            )
    L += [
        "",
        "## 2. A corrected listing, and the tables it places otherwise",
        "",
        "The correction (`climb` in the script) starts from the best of the five counts and "
        "moves one whole count at a time while the profile rises, to the union count or the "
        "cap. It is bounded and exact for a profile with one peak, which is what the library's "
        "own search assumes. Tables D183's listing already hands to the library are not "
        "counted. `phi` is the dispersion the cutoff is multiplied by; "
        f"{_g(tp['phi_median'])} is the median of study 5's scored runs.",
        "",
        "| true count | `phi` | tables | placed otherwise | of which: listing covers, corrected "
        "does not | largest overlap among them | their probability at study 5's rates | library "
        "agrees with corrected | library agrees with D183's listing |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in tp["rows"]:
        lib = r.get("library")
        L.append(
            f"| {r['n']} | {_g(r['phi'])} | {r['tables']} | {r['tables_placed_otherwise']} | "
            f"{r['listing_covers_and_corrected_does_not']} | "
            f"{_g(r['largest_overlap_among_them'])} | {r['probability_at_study5s_rates']:.1e} | "
            + (
                f"{lib['verdicts_agreeing_with_the_corrected_listing']} | "
                f"{lib['verdicts_agreeing_with_d183s_listing']} |"
                if lib
                else "not asked | not asked |"
            )
        )
    small = next(r for r in tp["rows"] if r["n"] == SMALL_N and r["phi"] == 1.0)
    L += [
        "",
        "The library's columns count verdicts, one per estimator a table differs on "
        "(`anchor_g1` and `ll_sa_hom` at `phi` = 1, `ll_sa_hom` alone otherwise).",
        "",
        f"At {SMALL_N} actions and `phi` = 1 the tables are: "
        + "; ".join(
            f"(a, b, m) = ({t['a']}, {t['b']}, {t['m']}), estimate {_g(t['estimate'])}, best "
            f"of the five counts {t['best_of_the_five_counts']}, top "
            f"{t['top_of_the_profile']}, library's interval {_g(t['library_lower_end'])} to "
            f"{_g(t['library_upper_end'])}"
            for t in small["the_tables"]
        )
        + ". "
        + (
            "They are the tables D222 names, with the same lower ends and tops."
            if tp["at_30_actions_the_tables_are_d222s"]
            else "They are NOT the tables D222 names."
        ),
        "",
        "## 3. Why D183's own comparison with the library did not see it",
        "",
        f"D183 compared its listing with the library on every table of "
        f"{ms['every_table_of_n']} actions, where {ms['tables_placed_otherwise_there']} "
        f"tables are placed otherwise, and on {ms['sample']} sampled tables at "
        f"{ms['sampled_at_n']}. Half of that sample is drawn from the model at study 5's "
        "rates, where the probability that a draw is one of these tables is "
        f"{ms['probability_of_drawing_one_from_the_model']:.1e} "
        f"({ms['the_same_at_the_median_dispersion']:.1e} at the median dispersion); the "
        "other half is drawn from all tables, of which these are a share of "
        f"{ms['share_of_all_tables_placed_otherwise_at_that_count']:.1e}. The record's "
        f"count of differing verdicts is {ms['verdicts_that_differ_in_the_record']}. The "
        "comparison was honest and too small to meet a table of this kind.",
        "",
        "## 4. What the records would say with the corrected listing",
        "",
        "Each record was built again in memory by its own script with the corrected listing "
        "in place of D183's, and compared leaf by leaf with the file. The tolerance is each "
        f"record's own for `--check`, {d['check_tolerance']:g}. No file of theirs was written.",
        "",
        "| record | leaves | moved past the tolerance | in the fourth decimal | in the third "
        "| whole numbers | words | coverage leaves moved | of which rise | largest change "
        "| would pass its own `--check` |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key in RECORDS:
        w = wi[key]
        big = w["largest_change"]
        L.append(
            f"| {key} | {w['leaves']} | {w['leaves_moved_past_the_check_tolerance']} | "
            f"{w['of_which_move_in_the_fourth_decimal']} | "
            f"{w['of_which_move_in_the_third_decimal']} | {w['of_which_whole_numbers']} | "
            f"{len(w['leaves_that_are_not_numbers_and_differ'])} | {w['coverage_leaves_moved']} "
            f"| {w['coverage_leaves_that_rise']} | "
            f"{_g(big['change']) if big else 'none'} | "
            f"{'yes' if w['would_pass_its_own_check'] else 'no'} |"
        )
    L += [""]
    for key in RECORDS:
        w = wi[key]
        if not w["largest_moves"] and not w["leaves_that_are_not_numbers_and_differ"]:
            L += [f"**{key}.** No leaf moves past the tolerance.", ""]
            continue
        L += [
            f"**{key}.** The largest moves (at most {SHOWN} shown; the counts above are of "
            "all), then every whole number that moves:",
            "",
            "| leaf | on file | corrected | change |",
            "|---|---|---|---|",
        ]
        for r in w["largest_moves"]:
            L.append(
                f"| `{r['leaf']}` | {_g(r['on_file'])} | {_g(r['corrected'])} | {_g(r['change'])} |"
            )
        for r in w["whole_numbers_moved"]:
            if r not in w["largest_moves"]:
                L.append(
                    f"| `{r['leaf']}` | {_g(r['on_file'])} | {_g(r['corrected'])} | "
                    f"{_g(r['change'])} |"
                )
        L += [
            "",
            "Leaves that differ, by part of the record: "
            + ", ".join(
                f"`{k}` {v}" for k, v in w["leaves_that_differ_by_part_of_the_record"].items()
            )
            + ".",
            "",
        ]
    L += [
        "The leaves of D222 that are not numbers are the tables its part 4 names: with "
        "the corrected listing there are none to name, so each of their fields is absent. "
        f"With the corrected listing D222's part 4 would name "
        f"{wi['D222']['tables_d222_would_then_name']} tables placed otherwise than the "
        "library.",
        "",
        "## 5. The surfaces",
        "",
        "Lines of each generated page that would be written otherwise: "
        + "; ".join(f"`{k}` {v}" for k, v in sf["generated_pages_lines_that_change"].items())
        + ".",
        "",
        "- D192's blocks (the README's limitations and point 5 of `docs/SIM-FINDINGS.md`) "
        "that would change: "
        + (", ".join(f"`{p}`" for p in sf["blocks_of_d192_that_change"]) or "none")
        + ".",
        "- Generated lines of `docs/SIM-FINDINGS.md` that would change: "
        + (
            ", ".join(k for k, v in sf["generated_lines_of_sim_findings_that_change"].items() if v)
            or "none"
        )
        + " (of D193, D208, D222).",
        "- Cells of `MEASUREMENT_CARD.json`'s `two_list_exact` that would change, at the "
        "card's decimals: "
        + (
            "; ".join(
                f"`{k}` {json.dumps(v['on_file'])} to {json.dumps(v['corrected'])}"
                for k, v in sf["measurement_card_cells_that_change"].items()
            )
            or "none"
        )
        + ".",
        "- Figures of the paper's item on these records that would change, at the decimals "
        "the paper prints: "
        + (
            "; ".join(
                f"{k}: {json.dumps(v['on_file'])} to {json.dumps(v['corrected'])}"
                for k, v in sf["paper_figures_that_change"].items()
            )
            or "none"
        )
        + ".",
        "- Scripts each record pins by hash, so that an edit of the script makes the "
        "record's quick check fail until the record is made again: "
        + "; ".join(
            f"{k}: {', '.join(f'`{p}`' for p in v) or 'none'}"
            for k, v in sf["scripts_each_record_pins_by_hash"].items()
        )
        + ".",
        "",
        "## 6. The choice",
        "",
    ]
    for o in d["options"]:
        L.append(f"**{o['option']}. {o['what']}** {o['touches']}")
        for k, v in o.items():
            if k in ("option", "what", "touches"):
                continue
            L.append(f"- {k.replace('_', ' ')}: {', '.join(v) if v else 'none'}")
        L.append("")
    L += [
        "The audit recommends nothing that changes a file by itself. What it establishes "
        "bears on the choice in one way: the direction. Every table placed otherwise is "
        "one the listing counts as covered and the library does not, so every coverage "
        "figure of the profile that moves, moves down. D183's finding that the interval is "
        "under nominal with its own model true is not softened by the correction.",
        "",
        "## What this does not show",
        "",
        "- That the library's interval is the right one. The library's search is taken as "
        "what `anchor_g1` and `ll_sa_hom` are; this is about a listing agreeing with it.",
        "- Anything about a run, episode or log. The worlds are the model's, those the five "
        "records list.",
        "- That the corrected listing is the library on every table. It was held to the "
        "library on every table the two listings disagree on at the counts of part 2 that "
        "say so, to every whole count on every table at the counts of part 1 that say so, "
        "and by D222's part 4 as built again here; elsewhere it rests on the profile having "
        "one peak.",
        "- The seeded draws of D183, D208 and D222 were not drawn again: they use the "
        "library and not the listing. The exact figure beside each was put in again. The "
        "other intervals of D208 and D222 were read from the files where the file holds "
        "them.",
        "- The paper, the card and the dataset were not built. The lines above say which "
        "of their figures would be written otherwise, from a copy in this script of the "
        "cells each reads; a test holds the card's copy to the card, and the paper's copy "
        "was made by reading `tests/test_paper.py` and is held by nothing.",
        "- One machine, one run of each rebuild.",
        "",
    ]
    return "\n".join(L)


# --- checks ------------------------------------------------------------------------


def cheap_check(d: dict) -> list[str]:
    """Pins, the page, and part 2 at the small count again. Seconds."""
    problems = [
        f"{p} changed since the artifact was written"
        for p, h in d["pinned"].items()
        if sha256(ROOT / p) != h
    ]
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact's page")
    look = tl.Lookup(loglinear.CAP_RATIO * SMALL_N + 3)
    ts = differing(SMALL_N, 1.0, look)
    row = next(r for r in d["tables"]["rows"] if r["n"] == SMALL_N and r["phi"] == 1.0)
    keys = ("a", "b", "m", "best_of_the_five_counts", "top_of_the_profile")
    if [[t[k] for k in keys] for t in ts] != [[t[k] for k in keys] for t in row["the_tables"]]:
        problems.append(f"the tables at {SMALL_N} actions, found again, are not the artifact's")
    if cause(12, tl.Lookup(loglinear.CAP_RATIO * 12 + 3), True) != d["cause"][0]:
        problems.append("part 1 at 12 actions, computed again, differs from the artifact")
    if d["options"] != options(d):
        problems.append("the options are not what the artifact's own figures give")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="recompute and compare")
    ap.add_argument("--quick", action="store_true", help="with --check: seconds")
    ap.add_argument("--page", action="store_true", help="write the page from the artifact")
    ap.add_argument("--scratch", type=Path, help="where the rebuilt records go (never the tree's)")
    ap.add_argument("--reuse", action="store_true", help="read a rebuilt record found in --scratch")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.page:
        PAGE.write_text(page(json.loads(a.out.read_text())))
        print(f"wrote {PAGE.relative_to(ROOT)} from {a.out}")
        return 0
    if a.check and a.quick:
        problems = cheap_check(json.loads(a.out.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        print("two-list profile peak audit (pins, page, the small count):",
              "STALE" if problems else "ok")  # fmt: skip
        return 1 if problems else 0
    if a.scratch is None:
        ap.error("--scratch DIR is needed: the rebuilt records are written there")
    if ROOT / "artifacts" in a.scratch.resolve().parents or a.scratch.resolve() == ROOT:
        ap.error("--scratch must not be under artifacts/ or the root")
    d = build(a.scratch, a.reuse, lambda s: print(s, file=sys.stderr, flush=True))
    if a.check:
        on_file = json.loads(a.out.read_text())
        if not tl._close(d, on_file):
            raise SystemExit(f"{a.out} is stale: run scripts/two_list_profile_peak_audit.py")
        if PAGE.read_text() != page(on_file):
            raise SystemExit(f"{PAGE} is stale")
        print("two-list profile peak audit: the artifact and the page are what the script gives")
        return 0
    a.out.write_text(json.dumps(d, indent=1) + "\n")
    if a.out == OUT:
        PAGE.write_text(page(d))
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
