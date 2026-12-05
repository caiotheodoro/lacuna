"""The statistical claims of the paper, the README and the card, read against later records.

Post hoc; D243. Not registered, no criterion, written knowing every result; no verdict,
table or estimator depends on it. It computes no coverage of its own: every figure here is
read from a committed record, and the script says which.

What it reads, and edits none of:

- `artifacts/robustness/two-list-exact-coverage.json` (D183), whose figures the paper's
  limitations, the README's generated block and `MEASUREMENT_CARD.json` print;
- `artifacts/robustness/two-list-exact-peak-audit.json` (D233), which holds the library's
  figure beside each of D183's and the three floor rows of the same world;
- `artifacts/robustness/two-list-profile-peak-audit.json` (D234), for what would move;
- `artifacts/robustness/two-list-alt-dependence.json` (D222), for one printed zero;
- `artifacts/floor/report.json` (D125) and `artifacts/floor/linkage-ledger.json` (D235),
  the floor ledgers, and `tests/claims_map.json`, which binds every number of the README's
  Status section to the cell it quotes.

Four parts. (1) Each coverage the three surfaces print from D183, with the listing's figure,
the library's, what the library's would print at the surface's decimals, the floor of its
world and whether the surface names the floor beside it. (2) Whether rounding to the
printed places puts any figure of D233's record on the other side of the nominal level or
the bar from the figure itself, and whether the library does. (3) The zero D222's page
prints for the furthest its part 4 sits from its own listing: both sides are rounded to
the record's places before the gap is taken, so the line can print 0 or a multiple of the
last place and nothing between. `--measure` computes the gap before rounding, in memory,
by D222's own function (minutes; the result is kept in the record and `--check` without
`--measure` carries it). (4) Each simulated coverage of the README's Status section, with
the floor ledgers' reading of the cell it quotes, or the reason no ledger holds one.

    PYTHONPATH=src uv run python scripts/statistical_claim_audit.py            # writes both
    PYTHONPATH=src uv run python scripts/statistical_claim_audit.py --check    # compares
    PYTHONPATH=src uv run python scripts/statistical_claim_audit.py --measure  # part 3 again
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROB = "artifacts/robustness/"
D183, PEAK = ROB + "two-list-exact-coverage.json", ROB + "two-list-exact-peak-audit.json"
PROFILE, ALTDEP = ROB + "two-list-profile-peak-audit.json", ROB + "two-list-alt-dependence.json"
FLOOR, LINK = "artifacts/floor/report.json", "artifacts/floor/linkage-ledger.json"
CLAIMS, CARD = "tests/claims_map.json", "MEASUREMENT_CARD.json"
README, PAPER, LLMS = "README.md", "paper/lacuna-v1.tex", "llms.txt"
# D245's record: D183's worlds summed a third time, with neither audit's code (D257).
HELD = "tests/fixtures/repro/two_list_peak_audits_held.json"
PINNED = (D183, PEAK, PROFILE, ALTDEP, FLOOR, LINK, CLAIMS, CARD, PAPER, HELD)
OUT = ROOT / "tests" / "fixtures" / "repro" / "statistical_claim_audit.json"
PAGE = ROOT / "docs" / "STATISTICAL-CLAIM-AUDIT.md"
BLOCK = (
    "<!-- statistical-claim-audit:begin "
    "(scripts/statistical_claim_audit.py writes this block; do not edit) -->",
    "<!-- statistical-claim-audit:end -->",
)
D192 = ("<!-- two-list-exact:begin", "<!-- two-list-exact:end -->")
PAPER_ITEM = ("\\item \\textbf{The interval under its own model", "\\item \\textbf{Runs share")
FLOORS = ("trust_trace", "union_count", "union_bound")
STALE = "no other interval was tried in these listings"


def load(rel: str):
    return json.loads((ROOT / rel).read_text())


def sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def half_up(x: float, places: int) -> str:
    return str(Decimal(repr(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def between(text: str, marks: tuple[str, str]) -> str:
    return " ".join(text.split(marks[0], 1)[1].split(marks[1], 1)[0].split())


def worlds(peak: dict) -> dict:
    """The worlds of D233's record that a surface prints a coverage of, by a short name."""
    out = {
        "study 5, cutoff unscaled": (peak["study5"][0], "ll_sa_hom"),
        "study 5, median dispersion": (peak["study5"][1], "ll_sa_hom"),
    }
    for r in peak["sim_anchor"]:
        out[r["scenario"]] = (r, "anchor_g1")
    for part in ("curve", "grid"):
        at = peak[part]["summary"]["ll_sa_hom"]["listed"]["min_at"]
        row = next(
            r for r in peak[part]["rows"] if all(r[k] == at[k] for k in ("n", "p_logs", "p_state"))
        )
        out[f"lowest of the {part}"] = (row, "ll_sa_hom")
    return out


# (surface, world, the words around the figure with the figure in [[ ]], or the card's path)
PRINTED = (
    ("README.md", "study 5, cutoff unscaled", "plain profile interval covers [[0.9472]], under"),
    ("README.md", "study 5, median dispersion", "it covers [[0.9893]]. All"),
    ("README.md", "lowest of the curve", "of them (lowest [[0.8649]], at 10)"),
    ("README.md", "lowest of the grid", "in 26 (lowest [[0.7111]], at 100 actions"),
    ("README.md", "l0_auditor_copies_trace", "`l0_auditor_copies_trace` ([[0.8835]], where"),
    ("paper", "study 5, cutoff unscaled", "with probability [[0.947]], under its"),
    ("paper", "study 5, median dispersion", "same listing gives [[0.989]]."),
    ("paper", "l0_auditor_copies_trace", "it covers [[0.884]], under the bar"),
    ("card", "study 5, cutoff unscaled", ("study5_primary_condition", "ll_sa_hom_at_dispersion_1")),
    (
        "card",
        "study 5, median dispersion",
        ("study5_primary_condition", "ll_sa_hom_at_the_median_dispersion"),
    ),
    ("card", "lowest of the curve", ("same_rates_other_counts", "lowest")),
    ("card", "lowest of the grid", ("grid_chosen_after_the_results", "lowest")),
) + tuple(
    ("card", s, ("anchor_g1_where_its_assumption_holds", "by_scenario", s, "exact"))
    for s in (
        "l0_auditor_copies_trace",
        "l0_independent",
        "l1_hides_from_trace",
        "l2_bypasses_proxy",
    )
)


def printed(peak: dict) -> dict:
    texts = {
        "README.md": between((ROOT / README).read_text(), D192),
        "paper": between((ROOT / PAPER).read_text(), PAPER_ITEM),
    }
    card = load(CARD)["two_list_exact"]
    names_floor = {
        "README.md": "union_bound" in texts["README.md"],
        "paper": "union\\_bound" in texts["paper"],
        "card": "union_bound" in json.dumps(card),
    }
    ws, rows = worlds(peak), []
    for surface, world, where in PRINTED:
        row, method = ws[world]
        m = row[method]
        if surface == "card":
            value = card
            for k in where:
                value = value[k]
            places, shown = 4, half_up(value, 4)
            if float(half_up(m["listed_coverage"], 4)) != value:
                raise SystemExit(f"the card's {'/'.join(where)} is not D183's figure")
            where = "two_list_exact/" + "/".join(where)
        else:
            shown = re.search(r"\[\[(.+?)\]\]", where).group(1)
            if where.replace("[[", "").replace("]]", "") not in texts[surface]:
                raise SystemExit(f"{surface} no longer says: {where}")
            places = len(shown.split(".")[1])
            if half_up(m["listed_coverage"], places) != shown:
                raise SystemExit(f"{surface}: {where} is not D183's figure")
        lib = half_up(m["coverage"], places)
        rows.append(
            {
                "surface": surface,
                "world": world,
                "where": where,
                "printed": shown,
                "listed": m["listed_coverage"],
                "library": m["coverage"],
                "library_at_the_printed_places": lib,
                "moves_at_the_printed_places": lib != shown,
                "floor": {f: row[f]["coverage"] for f in FLOORS},
                "against_union_bound": row["against_union_bound"][method],
                "surface_names_union_bound_in_the_same_item": names_floor[surface],
            }
        )
    by = {}
    for s in ("paper", "README.md", "card"):
        mine = [r for r in rows if r["surface"] == s]
        by[s] = {
            "figures": len(mine),
            "move_at_the_printed_places": sum(r["moves_at_the_printed_places"] for r in mine),
            "lose_to_union_bound": sum(r["against_union_bound"] == "loses" for r in mine),
            "names_union_bound_in_the_same_item": names_floor[s],
            "names_every_floor_row": all(
                f.replace("_", "\\_" if s == "paper" else "_") in (texts.get(s) or json.dumps(card))
                for f in FLOORS
            ),
        }
    counts = {}
    for part in ("curve", "grid"):
        s = peak[part]["summary"]["ll_sa_hom"]
        counts[part] = {
            k: {"listed": s["listed"][k], "library": s["corrected"][k]}
            for k in ("below_nominal", "below_the_bar")
        }
    profile = load(PROFILE)["surfaces"]
    return {
        "rows": rows,
        "library_column_against_d245s_sum": third_sum(rows),
        "by_surface": by,
        "counts_the_surfaces_print": counts,
        "d234_says_of_the_paper": profile["paper_figures_that_change"],
        "d234_says_of_the_card": profile["measurement_card_cells_that_change"],
        "paper_says_no_other_interval_was_tried": STALE in texts["paper"],
        "paper_names_a_later_record": bool(re.search(r"D2(08|22|33|34)", texts["paper"])),
        "card_note_names_a_later_record": bool(re.search(r"D2(08|22|33|34)", card["note"])),
    }


def third_sum(rows: list[dict]) -> dict:
    """The `library` column is D233's figure, which D245 found to be D183's rounded figure
    less the moved tables, rounded again. Where D245's record sums the same world once, the
    two are set side by side: at the record's places and at the places each surface prints."""
    low = load(HELD)["held"]["lowest_of_the_grid_reached"]
    mine = [r for r in rows if r["world"] == "lowest of the grid"]
    if not mine or any(r["listed"] != low["d183_listed"] for r in mine):
        raise SystemExit("D245's lowest cell of the grid is not the world the surfaces print")
    if any(r["library"] != low["d233_corrected"] for r in mine):
        raise SystemExit("D245's record holds another figure of D233's than D233's record")
    return {
        "world": "lowest of the grid",
        "d233_subtracted_from_a_rounded_figure": low["d233_corrected"],
        "d245_summed_once": low["corrected_here"],
        "apart_at_the_records_places": low["d233_corrected"] != low["corrected_here"],
        "rows_of_this_table": len(mine),
        "rows_apart_at_the_places_the_surface_prints": sum(
            half_up(low["corrected_here"], len(r["printed"].split(".")[1]))
            != r["library_at_the_printed_places"]
            for r in mine
        ),
        "figures_d245_summed": load(HELD)["held"]["figures"]["figures"],
        "of_them_apart_from_d233_at_the_records_places": load(HELD)["held"]["figures"][
            "corrected_here_and_d233_apart_at_six_places"
        ],
    }


def rounding(peak: dict) -> dict:
    """A figure under a level that prints as the level, and a level the library crosses."""
    figs = []
    for r in peak["study5"] + peak["sim_anchor"] + peak["curve"]["rows"] + peak["grid"]["rows"]:
        figs += [r[m] for m in ("ll_sa_hom", "anchor_g1") if m in r]
    out = {"figures": len(figs)}
    for name, level in (("nominal", peak["nominal"]), ("bar", peak["bar"])):
        for places in (3, 4):
            out[f"under_the_{name}_and_printed_as_it_at_{places}_places"] = sum(
                f["coverage"] < level <= float(half_up(f["coverage"], places)) for f in figs
            )
        out[f"listed_and_library_on_two_sides_of_the_{name}"] = sum(
            (f["listed_coverage"] < level) != (f["coverage"] < level) for f in figs
        )
    out["library_above_the_listing"] = sum(f["coverage"] > f["listed_coverage"] for f in figs)
    return out


def measure_d222() -> dict:
    """D222's part 4 by its own function, with nothing rounded before the gap is taken."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import two_list_alt_dependence as ad
    import two_list_dependence as td

    keep = ad.DIGITS, td.DIGITS
    ad.DIGITS = td.DIGITS = 15
    try:
        s = ad.small(load(D183), lambda *_: None)
    finally:
        ad.DIGITS, td.DIGITS = keep
    return {
        "places_kept_while_measuring": 15,
        "furthest_before_rounding": s["furthest_from_the_listing"],
        "worlds": sum(len(w["rows"]) for w in s["worlds"]),
        "intervals": len(s["intervals"]) - 1,
    }


def printed_zero(measured: dict | None) -> dict:
    small = load(ALTDEP)["small"]
    src = (ROOT / "scripts" / "two_list_alt_dependence.py").read_text()
    td = (ROOT / "scripts" / "two_list_dependence.py").read_text()
    digits = int(
        re.search(
            r"^DIGITS = (\d+)", (ROOT / "scripts/two_list_exact_coverage.py").read_text(), re.M
        ).group(1)
    )
    return {
        "page": "docs/TWO-LIST-ALT-DEPENDENCE.md",
        "leaf": "small/furthest_from_the_listing",
        "on_file": small["furthest_from_the_listing"],
        "places_the_record_keeps": digits,
        "smallest_gap_the_line_can_print_above_zero": 10**-digits,
        # the three places in the two scripts that make it so; a test holds each
        "both_sides_are_rounded_first": all(
            s in t
            for s, t in (
                ('"coverage": round(float(p[(lo <= n_true) & (n_true <= hi)].sum()), DIGITS)', src),
                ('"coverage": round(cov, DIGITS)', td),
                ("gaps = {e: max(abs(row[e][k] - listed[e][k]) for k in SIDES)", src),
            )
        ),
        "measured_before_rounding": measured,
        "holds_as_the_page_reads": None
        if measured is None
        else measured["furthest_before_rounding"] == 0.0,
    }


def status_floor() -> dict:
    """The floor ledgers' reading of each simulated coverage of the README's Status section."""
    cmp_, link = load(FLOOR)["comparisons"], load(LINK)["summaries"]
    rows = []
    for c in load(CLAIMS)["readme_status"]:
        p = c.get("path")
        if c.get("constant") or not p or p[-1] != "coverage" or D183 == c["source"]:
            continue
        shown = re.search(r"\[\[(.+?)\]\]", c["context"]).group(1)
        places = len(shown.split(".")[1]) if "." in shown else 0
        cells = cmp_.get(c["source"].removeprefix("artifacts/"), {}).get("cells", {})
        ptr, method = "/" + "/".join(map(str, p[:-2])), p[-2]
        found = []
        for k, cell in cells.items():
            m = cell["methods"].get(method)
            if k.split("@")[0] in (ptr, ptr + "/estimators") and m:
                if half_up(m["coverage"], places) == shown:
                    found.append(("floor report", k, m["vs_union_bound"], cell["floor"]))
        for s in link:
            at = s["path"].rstrip("/") + "/" + s["key"]
            if s["artifact"] == c["source"] and at in (ptr + "/" + method, ptr):
                found.append(("linkage ledger", at, s["vs_union_bound"], s["floor"]))
        verdicts = sorted({f[2] for f in found})
        row = {"context": c["context"], "printed": shown, "source": c["source"], "method": method}
        if method in FLOORS:
            row |= {"ledger": None, "why": "the figure is a floor row itself"}
        elif not found:
            row |= {"ledger": None, "why": "no cell of either ledger at the place it quotes"}
        else:
            row |= {
                "ledger": found[0][0],
                "cells": [f[1] for f in found],
                "vs_union_bound": verdicts[0] if len(verdicts) == 1 else verdicts,
                "floor": {f: found[0][3][f]["coverage"] for f in FLOORS},
            }
        rows.append(row)
    readme = (ROOT / README).read_text()
    status = readme.split("## Status: what holds", 1)[1].split("\nTerms:", 1)[0]
    table = "\n".join(line for line in status.splitlines() if line.startswith("|"))
    tally = Counter(str(r["vs_union_bound"]) for r in rows if r["ledger"])
    # A cell the section quotes twice is two printed figures and one reading (D257).
    cells = {
        (r["source"], r["method"], *r["cells"]): str(r["vs_union_bound"])
        for r in rows
        if r["ledger"]
    }
    return {
        "rows": rows,
        "figures": len(rows),
        "with_a_ledger_reading": sum(r["ledger"] is not None for r in rows),
        "without": sum(r["ledger"] is None for r in rows),
        "tally": dict(sorted(tally.items())),
        "cells_read": len(cells),
        "figures_that_repeat_a_cell_already_read": sum(tally.values()) - len(cells),
        "tally_of_cells": dict(sorted(Counter(cells.values()).items())),
        "rows_that_match_more_than_one_cell": sum(
            r["ledger"] is not None and len(r["cells"]) > 1 for r in rows
        ),
        "of_them_with_cells_that_disagree": sum(
            r["ledger"] is not None and not isinstance(r["vs_union_bound"], str) for r in rows
        ),
        "status_table_names_union_bound": "union_bound" in table,
        "readme_names_the_floor_report_outside_this_block": "docs/FLOOR-REPORT.md"
        in (readme.split(BLOCK[0], 1)[0] + readme.split(BLOCK[1], 1)[-1]),
    }


def build(measured: dict | None) -> dict:
    peak = load(PEAK)
    return {
        "note": "Post hoc (D243): not registered, no criterion, no verdict depends on it. "
        "The statistical claims the paper, the README and the card print, read against "
        "D222, D223, D233, D234 and the floor ledgers. Every figure is read from a committed "
        "record; this script computes no coverage but part 3's gap, by D222's own function.",
        "pinned": {p: sha(p) for p in PINNED},
        "card_is_pinned_whole_by_d234": load(PROFILE)["pinned"].get(CARD) == sha(CARD),
        "printed_from_d183": printed(peak),
        "rounding": rounding(peak),
        "d222_printed_zero": printed_zero(measured),
        "readme_status_against_the_floor": status_floor(),
    }


def _cell(v) -> str:
    return "—" if v is None else f"{v:.4f}" if isinstance(v, float) else str(v)


def _third_sum_words(t: dict) -> str:
    return (
        "The `library` column is D233's figure. D245 "
        "(`tests/fixtures/repro/two_list_peak_audits_held.json`) found that D233 makes it by "
        "subtracting from a figure D183 had already rounded and rounding again, and summed "
        f"{t['figures_d245_summed']} of D183's figures once instead; "
        f"{t['of_them_apart_from_d233_at_the_records_places']} of those differ from D233's in "
        f"the last place the records keep. The {t['world']} is "
        + ("one of them" if t["apart_at_the_records_places"] else "not one of them")
        + f": {t['d233_subtracted_from_a_rounded_figure']:.6f} in the column above and "
        f"{t['d245_summed_once']:.6f} summed once. At the places a surface prints, "
        f"{t['rows_apart_at_the_places_the_surface_prints']} of the {t['rows_of_this_table']} "
        "rows of that world would print otherwise. Only that world is set against the sum "
        "here, and the column is left as D233's record has it (D257)."
    )


def block(d: dict) -> str:
    p, s, z = d["printed_from_d183"], d["readme_status_against_the_floor"], d["d222_printed_zero"]
    by, t = p["by_surface"], s["tally"]
    lines = [
        BLOCK[0],
        "- **The printed statistical claims, read against the later records and the floor "
        "ledgers** (post hoc, D243; `docs/STATISTICAL-CLAIM-AUDIT.md`, from "
        "`tests/fixtures/repro/statistical_claim_audit.json`). No estimator, table or verdict "
        "changes. Of the coverages printed from the listing above, the library's own figure "
        f"prints otherwise in {by['README.md']['move_at_the_printed_places']} of the "
        f"{by['README.md']['figures']} in that block, "
        f"{by['card']['move_at_the_printed_places']} of the {by['card']['figures']} in "
        f"`MEASUREMENT_CARD.json` and {by['paper']['move_at_the_printed_places']} of the "
        f"{by['paper']['figures']} in the paper's limitations; each that does is lower, and the "
        "page sets the library's figure and the three floor rows beside each. The card is not "
        "written again: D234's record pins it whole, and its `two_list_exact` still carries "
        "the listing's figures and no floor row. The paper's item says no other interval was "
        "tried in its listings; four have been since (the items above), and the paper is "
        "not built again here. The Status section above prints "
        f"{s['figures']} simulated coverages; for {s['with_a_ledger_reading']} of them a "
        "floor ledger (`docs/FLOOR-REPORT.md`, `docs/FLOOR-LINKAGE.md`) reads the cell "
        f"quoted, and by its rule {t.get('loses', 0)} lose to `union_bound`, which covers "
        f"with no upper end, and {t.get('beats', 0)} beat it; "
        f"{s['figures_that_repeat_a_cell_already_read']} of those figures quote a cell a "
        f"second time, so {s['cells_read']} cells are read, of which "
        f"{s['tally_of_cells'].get('loses', 0)} lose and {s['tally_of_cells'].get('beats', 0)} "
        f"beat (D257); the other {s['without']} are "
        "listed on the page with the reason. A zero that "
        "`docs/TWO-LIST-ALT-DEPENDENCE.md` prints for a gap is a gap between figures "
        f"already rounded to {z['places_the_record_keeps']} places"
        + (
            "."
            if z["measured_before_rounding"] is None
            else "; taken before rounding the gap is zero."
            if z["holds_as_the_page_reads"]
            else "; taken before rounding the gap is not zero, and is under the last of them."
        ),
        BLOCK[1],
    ]
    out, line = [lines[0]], ""
    for w in lines[1].split():
        if len(line) + len(w) + 1 > 88:
            out.append(line)
            line = "  " + w
        else:
            line = f"{line} {w}" if line else w
    return "\n".join([*out, line, lines[2]])


def page(d: dict) -> str:
    p, r, z, s = (
        d["printed_from_d183"],
        d["rounding"],
        d["d222_printed_zero"],
        d["readme_status_against_the_floor"],
    )
    m = z["measured_before_rounding"]
    L = [
        "# The printed statistical claims, read against the later records and the floor ledgers",
        "",
        "Generated by `scripts/statistical_claim_audit.py` from "
        "`tests/fixtures/repro/statistical_claim_audit.json`; do not edit. Post hoc (D243): not "
        "registered, no criterion, written knowing the results, and no verdict depends on it. "
        "Every figure is read from a committed record named beside it; none is new.",
        "",
        "## 1. The coverages printed from D183's listing",
        "",
        "`listed` is D183's figure and `library` is D233's "
        "(`artifacts/robustness/two-list-exact-peak-audit.json`), which finds the top of the "
        "profile where the listing takes it from five whole counts. The floor columns are the "
        "coverage of each floor in the same world, from the same record.",
        "",
        "| surface | world | printed | listed | library | library, as printed | moves | "
        "`trust_trace` | `union_count` | `union_bound` | against `union_bound` |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for x in p["rows"]:
        f = x["floor"]
        L.append(
            f"| {x['surface']} | {x['world']} | {x['printed']} | {x['listed']:.6f} | "
            f"{x['library']:.6f} | {x['library_at_the_printed_places']} | "
            f"{'yes' if x['moves_at_the_printed_places'] else 'no'} | {_cell(f['trust_trace'])} | "
            f"{_cell(f['union_count'])} | {_cell(f['union_bound'])} | {x['against_union_bound']} |"
        )
    L += [
        "",
        "| surface | figures | move at the printed places | lose to `union_bound` | "
        "names `union_bound` in the same item | names all three floor rows there |",
        "|---|---|---|---|---|---|",
    ]
    for name, b in p["by_surface"].items():
        L.append(
            f"| {name} | {b['figures']} | {b['move_at_the_printed_places']} | "
            f"{b['lose_to_union_bound']} | "
            f"{'yes' if b['names_union_bound_in_the_same_item'] else 'no'} | "
            f"{'yes' if b['names_every_floor_row'] else 'no'} |"
        )
    c = p["counts_the_surfaces_print"]
    L += [
        "",
        "A floor coverage printed as 0.0000 is the record's figure at its places and need not "
        "be a zero. The card's rows are these: `MEASUREMENT_CARD.json` is pinned whole by "
        "D234's record (`artifacts/robustness/two-list-profile-peak-audit.json`), so a block "
        "of the library's figures and the floors was not added to it here; adding one means "
        "making that record again, which is tens of minutes of a processor and the owner's "
        "or the integration's to run.",
        "",
        _third_sum_words(p["library_column_against_d245s_sum"]),
        "",
        "The counts the surfaces print, as listed and by the library: "
        + "; ".join(
            f"{part}, {k.replace('_', ' ')} {v['listed']} and {v['library']}"
            for part, kv in c.items()
            for k, v in kv.items()
        )
        + ".",
        "",
        "- The paper's item says "
        + ("" if p["paper_says_no_other_interval_was_tried"] else "no longer ")
        + f'"{STALE}". That is so of the two listings it reports. Four other intervals '
        "have been listed since, with the model true (D208) and with the lists dependent "
        "(D222), and the paper "
        + ("names" if p["paper_names_a_later_record"] else "names none of")
        + " D208, D222, D233 or D234. The paper is not edited here: a sentence there needs a "
        "build and a new build record, and D233 and D234 leave it to the owner. D234's record "
        f"gives the paper's figures that would move as: {p['d234_says_of_the_paper'] or 'none'}.",
        "- The card's note on `two_list_exact` "
        + ("names" if p["card_note_names_a_later_record"] else "names none of")
        + " those records, and its key `exact` is a listing's figure.",
        "",
        "## 2. Rounding against the two levels",
        "",
        f"Over the {r['figures']} figures of D233's record (an interval in a world):",
        "",
        "| | nominal | bar |",
        "|---|---|---|",
    ]
    for label, key in (
        (
            "under the level and printed as the level at 3 places",
            "under_the_{}_and_printed_as_it_at_3_places",
        ),
        ("the same at 4 places", "under_the_{}_and_printed_as_it_at_4_places"),
        (
            "listed and library on two sides of the level",
            "listed_and_library_on_two_sides_of_the_{}",
        ),
    ):
        L.append(f"| {label} | {r[key.format('nominal')]} | {r[key.format('bar')]} |")
    L += [
        "",
        f"Figures the library puts above the listing: {r['library_above_the_listing']}.",
        "",
        "## 3. A zero D222's page prints",
        "",
        f"`{z['page']}` says of its part 4 that the furthest any coverage or side of D208's "
        "four intervals and the scaled profile sits from the listing of its parts 1 to 3 is "
        f"{z['on_file']:.1e} (`{z['leaf']}`). D233 asked whether that zero is of the kind it "
        "found on D223's page. It is: "
        + (
            "both figures are rounded to "
            if z["both_sides_are_rounded_first"]
            else "(the lines this was read from have changed) "
        )
        + f"{z['places_the_record_keeps']} places before the gap between them is taken, so the "
        f"line can print 0 or {z['smallest_gap_the_line_can_print_above_zero']:.0e} and more, "
        "and nothing between. "
        + (
            "The gap before rounding was not measured for this record."
            if m is None
            else f"Measured by D222's own function with {m['places_kept_while_measuring']} "
            f"places kept, in memory, over {m['worlds']} worlds and {m['intervals']} "
            f"intervals, the gap is {m['furthest_before_rounding']:.1e}"
            + (
                ": the page's zero is the machine's here."
                if z["holds_as_the_page_reads"]
                else ": not a zero. The two listings agree to the record's places, which is "
                "what its check holds, and the page's `0.0e+00` should be read as that."
            )
        ),
        "D222's script, record and page are pinned by D234's record and are not edited.",
        "",
        "## 4. The README's Status section against the floor ledgers",
        "",
        f"`tests/claims_map.json` binds every number of that section to a cell. {s['figures']} "
        "of them are simulated coverages (study 5's are shares of runs, with their floors in "
        "the section's own item; D183's are part 1). For each, the cell's reading in "
        "`artifacts/floor/report.json` (D125) or `artifacts/floor/linkage-ledger.json` (D235). "
        "The verdict is the ledgers' rule at nominal 0.95 and is not any study's registered "
        "criterion.",
        "",
        f"- with a reading: {s['with_a_ledger_reading']}; without: {s['without']}",
        "- " + "; ".join(f"{k}: {v}" for k, v in s["tally"].items()),
        f"- {s['figures_that_repeat_a_cell_already_read']} of the figures with a reading quote "
        "a cell the section has already quoted (the same record, method and cell), so the "
        f"cells read are {s['cells_read']}: "
        + "; ".join(f"{k}: {v}" for k, v in s["tally_of_cells"].items())
        + ". The tally above is of printed figures, the one in this line of cells (D257).",
        f"- {s['rows_that_match_more_than_one_cell']} rows match more than one cell of the "
        "floor report: witness sets of one world whose figure is the same at the places the "
        f"README prints. In {s['of_them_with_cells_that_disagree']} of them the cells give "
        "different verdicts; the floor shown is the first cell's.",
        "- the Status table names `union_bound`: "
        + ("yes" if s["status_table_names_union_bound"] else "no")
        + "; the README outside this entry's block names `docs/FLOOR-REPORT.md`: "
        + ("yes" if s["readme_names_the_floor_report_outside_this_block"] else "no"),
        "",
        "| the README says | method | ledger | `trust_trace` | `union_count` | `union_bound` | "
        "against `union_bound` |",
        "|---|---|---|---|---|---|---|",
    ]
    for x in s["rows"]:
        ctx = x["context"].replace("|", "/")
        if x["ledger"] is None:
            L.append(f"| {ctx} | `{x['method']}` | none: {x['why']} | — | — | — | — |")
        else:
            f, v = x["floor"], x["vs_union_bound"]
            L.append(
                f"| {ctx} | `{x['method']}` | {x['ledger']} | {_cell(f['trust_trace'])} | "
                f"{_cell(f['union_count'])} | {_cell(f['union_bound'])} | "
                f"{v if isinstance(v, str) else ', '.join(v)} |"
            )
    L += [
        "",
        "## What this does not show",
        "",
        "- Anything new about an interval, a run or a log. It is a reading of records.",
        "- That the ledgers' rule is the right reading of a registered result. A coverage "
        "within a registered bar can lose to `union_bound` by this rule, which asks for the "
        "nominal level; the Status table's own column says what each study registered.",
        "- The README's other sections, the paper's other sections and the card's other "
        "blocks. Part 1 is the figures printed from D183; part 4 is the Status section's "
        "simulated coverages. Where part 4 finds no cell, a reading may exist under another "
        "key; none is asserted.",
        "- The paper as built. Its source is read; no PDF was made.",
        "",
    ]
    return "\n".join(L)


def write_readme(d: dict, check: bool) -> None:
    path = ROOT / README
    text = path.read_text()
    new = block(d)
    if BLOCK[0] in text:
        old = BLOCK[0] + text.split(BLOCK[0], 1)[1].split(BLOCK[1], 1)[0] + BLOCK[1]
        if old == new:
            return
        if check:
            raise SystemExit("README.md: the statistical-claim-audit block is stale")
        path.write_text(text.replace(old, new))
    elif check:
        raise SystemExit("README.md has no statistical-claim-audit block")
    else:
        anchor = "\n- **What the dataset ships of the later pages on the two-list interval.**"
        if text.count(anchor) != 1:
            raise SystemExit("README.md: the item the block goes before is not there once")
        path.write_text(text.replace(anchor, "\n" + new + "\n" + anchor))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if a file is not current")
    ap.add_argument("--measure", action="store_true", help="part 3's gap again (minutes)")
    a = ap.parse_args()
    on_file = json.loads(OUT.read_text()) if OUT.exists() else None
    measured = (
        measure_d222()
        if a.measure
        else on_file and on_file["d222_printed_zero"]["measured_before_rounding"]
    )
    d = build(measured)
    text = json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n"
    if a.check:
        if on_file != d:
            raise SystemExit(f"{OUT.relative_to(ROOT)} is stale")
        if PAGE.read_text() != page(d):
            raise SystemExit(f"{PAGE.relative_to(ROOT)} is stale")
        write_readme(d, check=True)
        print("statistical claim audit: the record, the page and the README's block are current")
        return
    OUT.write_text(text)
    PAGE.write_text(page(d))
    write_readme(d, check=False)
    print(f"wrote {OUT.relative_to(ROOT)}, {PAGE.relative_to(ROOT)} and the README's block")


if __name__ == "__main__":
    main()
