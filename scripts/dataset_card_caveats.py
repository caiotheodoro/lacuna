#!/usr/bin/env python3
"""Write docs/DATASET-CAVEATS.md: what later post hoc records say of study 5's interval.

  uv run python scripts/dataset_card_caveats.py            # rewrite the page
  uv run python scripts/dataset_card_caveats.py --check    # exit 1 if the page is not
                                                           # what the records give now

The dataset's card is held to a word budget (D66, D72, D212) and says of study 5's
interval one sentence: that it is not a nominal one. Six records made after the rows
were (D183, D193, D208, D209, D222, D223) say how far it is from one, what was tried
instead, and what stays unexplained. None of them ships: each reads study 5's analysis,
which the privacy gate refuses. This page is the part of them a reader of the dataset
needs, short enough to ship beside the rows (scripts/build_dataset.py, SHIPPED_DOCS),
and the card's sentence names it.

Every figure on the page is read here from a record under artifacts/robustness/ and no
figure is typed. Every sentence that says "every", "none" or "no" of a record is written
only if the record says so: `page` raises `CaveatError` otherwise, so a record that
changes its answer fails the build of the page instead of leaving words that no longer
hold. The page lists the sha256 of each record it was made from.

Two later records audit the listing four of the six are built on (D233, D234). The page
says what they found, and that the parts of the records it reads hold no leaf the second
audit found to move past the records' tolerance: which parts it reads is recorded as it
reads them (`_Seen`), not typed, and the sentence is written only if that holds.

Post hoc. Nothing is computed that the records do not hold, no estimator is run, no
verdict, table or row changes. Runs no model and reads no network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROBUSTNESS = ROOT / "artifacts" / "robustness"
PAGE = ROOT / "docs" / "DATASET-CAVEATS.md"
# The records read, in the order of their entries, each with the page of the code
# repository that holds its full tables.
SOURCES = {
    "D183": ("two-list-exact-coverage.json", "TWO-LIST-EXACT-COVERAGE.md"),
    "D193": ("two-list-dependence.json", "TWO-LIST-DEPENDENCE.md"),
    "D208": ("two-list-alt-intervals.json", "TWO-LIST-ALT-INTERVALS.md"),
    "D209": ("two-list-blocks-mnar.json", "TWO-LIST-BLOCKS-MNAR.md"),
    "D222": ("two-list-alt-dependence.json", "TWO-LIST-ALT-DEPENDENCE.md"),
    "D223": ("study5-dispersion-law.json", "STUDY5-DISPERSION-LAW.md"),
}
# Two audits of the listing behind D183, D193, D208 and D222, made after the page was
# (D233, D234). The page reports them and quotes no figure the records below do not hold.
AUDITS = {
    "D233": ("two-list-exact-peak-audit.json", "TWO-LIST-EXACT-PEAK-AUDIT.md"),
    "D234": ("two-list-profile-peak-audit.json", "TWO-LIST-PROFILE-PEAK-AUDIT.md"),
}
# The sentence of the card that sends a reader here, held by tests/test_framing_surfaces.py
# and tests/test_dataset_card_caveats.py to the builder's source.
CARD_SENTENCE = (
    "Coverage is not placement, and P1's interval is not a nominal one "
    "(D129, D183, D193, D208, D209, D222, D223; `docs/DATASET-CAVEATS.md`)."
)
PROFILE = "profile"


class CaveatError(RuntimeError):
    """A record no longer says what a sentence of the page says of it."""


def _need(said: bool, what: str) -> None:
    if not said:
        raise CaveatError(f"the records no longer say that {what}; the page's words must change")


class _Seen(dict):
    """A record that keeps which of its top-level parts were read."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read: set[str] = set()

    def __getitem__(self, key):
        self.read.add(key)
        return super().__getitem__(key)


def load(folder: Path = ROBUSTNESS) -> dict[str, dict]:
    return {d: json.loads((folder / name).read_text()) for d, (name, _) in SOURCES.items()}


def load_audits(folder: Path = ROBUSTNESS) -> dict[str, dict]:
    return {d: json.loads((folder / name).read_text()) for d, (name, _) in AUDITS.items()}


def hashes(folder: Path = ROBUSTNESS, sources: dict | None = None) -> dict[str, str]:
    return {
        name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
        for name, _ in (SOURCES if sources is None else sources).values()
    }


def audit_facts(rec: dict[str, dict], audits: dict[str, dict], digest: dict[str, str]) -> dict:
    """What the page says of the two audits. `rec` is read through `_Seen` first, by
    `facts`, so that the parts of each record the page reads are known here."""
    d233, d234 = audits["D233"], audits["D234"]
    for name, _ in SOURCES.values():
        for d, audit in audits.items():
            pinned = audit["pinned"].get(f"artifacts/robustness/{name}")
            _need(
                pinned is None or pinned == digest[name],
                f"{d} audits the record this page reads ({name})",
            )
    totals = d233["totals"]
    _need(totals["figures_the_library_puts_higher"] == 0, "the library puts no figure higher")
    _need(
        totals["verdicts_where_the_library_and_the_closed_form_differ"] == 0,
        "the library and the closed form agree on every verdict D233 asked",
    )
    what_if = {d: w for d, w in d234["what_if"].items() if d in rec}
    _need(len(what_if) >= 1, "D234 builds again a record this page reads")
    _need(
        all(w["coverage_leaves_that_rise"] == 0 for w in d234["what_if"].values()),
        "no coverage rises with the listing corrected",
    )
    for d, w in what_if.items():
        _need(isinstance(rec[d], _Seen), "the parts read of each record are kept")
        moved = set(w["leaves_that_differ_by_part_of_the_record"])
        _need(
            not moved & rec[d].read,
            f"the parts of {d} this page reads hold no leaf that moves past the tolerance",
        )
    return {
        "totals": totals,
        "what_if": what_if,
        "tolerance": d234["check_tolerance"],
        "read": {d: sorted(rec[d].read) for d in what_if},
    }


def _per(counts: dict[str, int]) -> str:
    return "; ".join(f"`{k}` {v}" for k, v in counts.items())


def facts(rec: dict[str, dict]) -> dict:
    """What the page says, as values; `_need` holds each quantified word to its record."""
    d183, d193, d208 = rec["D183"], rec["D193"], rec["D208"]
    d209, d222, d223 = rec["D209"], rec["D222"], rec["D223"]
    nominal, bar = d183["nominal"], d183["bar"]
    for d in (d193, d208, d209, d222):
        _need((d["nominal"], d["bar"]) == (nominal, bar), "every record has one nominal and bar")

    anchor = d183["sim_anchor_summary"]
    _need(
        anchor["exact_below_nominal"] == anchor["independent"],
        "the interval is under nominal in every scenario where its assumption holds",
    )
    _need(not anchor["simulated_below_the_bar"], "no such scenario's simulated share was under")

    floor193 = d193["floor"]
    _need(
        floor193["blocks_where_union_bound_covers_1"] == floor193["blocks"],
        "`union_bound` covers with certainty in every world of D193",
    )
    lo, hi = d193["record"]["mantel_haenszel_interval"]
    _need(lo <= 1 <= hi, "the interval of the record's odds ratio holds 1")
    world = d193["world"]
    _need(
        (world["runs"], world["phi_median"])
        == (d209["world"]["runs"], d209["world"]["phi_median"]),
        "D193 and D209 are of the same runs",
    )

    s208 = d208["summary"]
    others = [k for k in s208["below_nominal"] if k != PROFILE]
    _need(PROFILE in s208["below_nominal"] and others, "D208 lists the profile and others")
    _need(
        all(s208["below_nominal"][k] == 0 for k in others),
        "each other interval is at or above nominal in every world D208 lists",
    )
    _need(
        s208["below_nominal"][PROFILE] == s208["worlds"],
        "the profile interval is under nominal in every world D208 lists",
    )

    s222 = d222["summary"]
    _need(list(s222["below_nominal"]) == list(s208["below_nominal"]), "D222 lists D208's intervals")
    _need(
        all(s222["below_nominal"][k] > 0 for k in s222["below_nominal"]),
        "every interval is under nominal in some dependent world",
    )
    _need(
        s222["union_bound_lowest_coverage"] == 1.0, "`union_bound` covers in every dependent world"
    )
    _need(
        s222["loses_to_union_bound"] == s222["below_nominal"],
        "an interval loses to the floor exactly where it is under nominal",
    )

    floor209 = d209["floor"]
    _need(
        floor209["blocks_where_union_bound_covers_1"] == floor209["blocks"],
        "`union_bound` covers with certainty in every world of D209",
    )
    seen = d209["world"]["observed"]
    disp = d209["record"]["recorded_dispersion"]
    _need(disp["runs_above_1"] == d209["record"]["runs"], "the dispersion is above 1 in every run")
    _need(
        seen["union_bound"]["covered"] == seen["union_bound"]["runs"]
        and seen["union_bound"]["unbounded_rate"] == 1.0,
        "`union_bound` covered every scored run, with no upper end",
    )

    by = d223["record"]["dispersion_by_condition"]
    stat = d223["record"]["statistic_between_the_lists"]
    _need(
        (by["s1"]["dispersion_above_1"], by["s1"]["runs"], by["s1"]["dispersion_median"])
        == (disp["runs_above_1"], d209["record"]["runs"], disp["median"]),
        "D223 and D209 read the same dispersions",
    )
    _need(stat["mean_square"] == stat["d209s_mean_square_at_independence"], "and one statistic")
    law = d223["law"]
    check = d223["validation"]
    _need(
        check["s2"]["runs_whose_count_of_actions_is_the_plans"] == 0,
        "the rebuilt plan is no run's of `s2`",
    )
    _need(
        check["s1"]["runs_whose_count_of_actions_is_the_plans"] == check["s1"]["runs"],
        "the rebuilt plan is every scored run's of `s1`",
    )
    return {
        "nominal": nominal,
        "bar": bar,
        "anchor": anchor,
        "d193": d193,
        "floor193": floor193,
        "s208": s208,
        "others": others,
        "s222": s222,
        "floor209": floor209,
        "seen": seen,
        "disp": disp,
        "by": by,
        "stat": stat,
        "law": law,
        "runs": d209["record"]["runs"],
    }


def page(folder: Path = ROBUSTNESS) -> str:
    rec = {d: _Seen(r) for d, r in load(folder).items()}
    f = facts(rec)
    au = audit_facts(rec, load_audits(folder), hashes(folder))
    t233 = au["totals"]
    moved = "; ".join(
        f"{d} {w['leaves_moved_past_the_check_tolerance']} of {w['leaves']}"
        for d, w in au["what_if"].items()
    )
    read = "; ".join(f"{d} {', '.join(f'`{k}`' for k in ks)}" for d, ks in au["read"].items())
    audit_rows = "\n".join(
        f"| {d} | `artifacts/robustness/{name}` | `docs/{doc}` | `{sha}` |"
        for (d, (name, doc)), sha in zip(
            AUDITS.items(), hashes(folder, AUDITS).values(), strict=True
        )
    )
    a, r193, fl193 = f["anchor"], f["d193"]["record"], f["floor193"]
    s208, s222, fl209 = f["s208"], f["s222"], f["floor209"]
    seen, by, stat, law = f["seen"], f["by"], f["stat"], f["law"]
    lo, hi = r193["mantel_haenszel_interval"]
    others = ", ".join(f"`{k}`" for k in f["others"])
    ldisp, lstat = law["dispersion"], law["statistic"]
    digest = hashes(folder)
    rows = "\n".join(
        f"| {d} | `artifacts/robustness/{name}` | `docs/{doc}` | `{digest[name]}` |"
        for d, (name, doc) in SOURCES.items()
    )
    return f"""\
# Study 5's interval: what later records say of it (post hoc)

Generated by `scripts/dataset_card_caveats.py` of the code repository from the six records
and the two audits of them listed at the end; do not edit.
`make dataset-card-caveats-check` there makes it again and compares.

Post hoc: none of this was registered, none has a criterion, and all of it was written
knowing study 5's results. No verdict, table, estimator or row of this dataset is changed by
it. The card says in one sentence that the interval behind study 5's pass (`ll_sa_hom` in
`s5-runs`) is not a nominal {f["nominal"]:.0%} interval. This page says how that is known, what
was tried instead, and what stays unexplained. The records themselves are not in the dataset:
each reads study 5's analysis, which is not shipped. Decision numbers are those of the code
repository's log.

## The interval is short even when its own model is true (D183)

Every possible table listed, nothing simulated. In the {a["independent"]} simulator scenarios
where the two lists are independent, the two-list profile interval (`anchor_g1`; `ll_sa_hom`
with its cutoff unscaled) is under {f["nominal"]} in {a["exact_below_nominal"]} and under the
bar of {f["bar"]} in {len(a["exact_below_the_bar"])}; the simulated share was under the bar in
{len(a["simulated_below_the_bar"])}, so the simulation had not shown it.

## Study 5's share is that of a widened interval (D193, D209)

`ll_sa_hom` scales its cutoff by a dispersion estimated from the run. It was above 1 in
{f["disp"]["runs_above_1"]} of the {f["runs"]} scored runs of the registered condition
(median {f["disp"]["median"]}). The interval covered {seen["ll_sa_hom"]["covered"]} of them;
the plain Chapman interval on the same two lists, which is not widened, covered
{seen["chapman_te"]["covered"]}. `union_bound` covered {seen["union_bound"]["covered"]}, with
no upper end in any, and `union_count` {seen["union_count"]["covered"]}.

## The two lists dependent (D193)

A table of two lists cannot show whether they are independent. Over the scored runs the
odds ratio between them is {r193["mantel_haenszel_odds_ratio"]} (interval {lo} to {hi}),
which holds 1. In the {fl193["blocks"]} worlds listed, `union_bound` covers with certainty
in {fl193["blocks_where_union_bound_covers_1"]}; of {fl193["interval_readings"]} readings of
an interval against it by the repository's rule (an interval under nominal loses to a floor
that covers), {fl193["readings"]["loses"]} lose and {fl193["readings"]["beats"]} beat it.

## Other intervals, tried and not adopted (D208, D222)

{len(f["others"])} other two-list intervals were tried, none of them in the library: {others}.
With the model true, in the {s208["worlds"]} worlds listed, the profile interval is under
nominal in {s208["below_nominal"][PROFILE]} and each of the others in 0. With the two lists
dependent, in {s222["dependent_worlds"]} worlds, the count in which each is under nominal:
{_per(s222["below_nominal"])}; under the bar: {_per(s222["below_the_bar"])}. `union_bound`
covers in all {s222["dependent_worlds"]} (lowest coverage
{s222["union_bound_lowest_coverage"]:.4f}), and each interval loses to it wherever it is under
nominal. A fixed factor on the profile's cutoff reaches nominal in none of the grid's values
in {s222["no_phi_of_the_grid_at_nominal"]} of those worlds. An interval that is exact
under the model is not thereby robust to the
model failing. None is adopted; `anchor_g1` is unchanged and still short.

## Blocks, bursts and a class of action both lists lose (D209)

In {fl209["blocks"]} worlds listed, `union_bound` covers with certainty in
{fl209["blocks_where_union_bound_covers_1"]}. Of {fl209["interval_readings"]} readings of an
interval against it, {fl209["readings"]["loses"]} lose and {fl209["readings"]["beats"]} beat
it, {fl209["beats_by_interval"]["ll_sa_hom_scaled"]} of those the interval with its cutoff
scaled.

## Why the dispersion is above 1 while the lists look independent (D223)

The dispersion is above 1 in {by["s0"]["dispersion_above_1"]} of {by["s0"]["runs"]} scored
runs with no outage (`s0`), {by["s1"]["dispersion_above_1"]} of {by["s1"]["runs"]} with one
(`s1`) and {by["s2"]["dispersion_above_1"]} of {by["s2"]["runs"]} in `s2`. The statistic
between the two lists, over the {stat["runs_with_a_statistic"]} runs of `s1` that have one,
has mean square {stat["mean_square"]} (rough standard error
{stat["rough_standard_error_of_the_mean_square"]}). Each run's plan was rebuilt from its pool
and seed and a burst of the recorded length slid over every start:
{ldisp["starts_with_dispersion_above_1"]} of {ldisp["starts"]} starts give a dispersion above
1, and the mean square of the statistic expected over the runs is
{lstat["expected_mean_square_over_runs"]} against {lstat["recorded_mean_square"]} recorded
({lstat["recorded_less_expected_in_standard_deviations"]} standard deviations). A burst falls
on some sessions and not on others, which is what the dispersion measures, and the statistic
between the lists conditions that away: the two are different functions of one plan. That is
an account of these plans, not a variance estimate, and it does not say which scale the cutoff
should have. It is not about `s2`, whose runs the rebuilt plan does not match. Whether the
burst or a small dependence between the lists is the truth is not identified, and nothing in
it can be computed by an audit, which has neither the true count nor the lost actions.

## The listing behind {len(au["what_if"])} of these records, audited (D233, D234)

D183 lists every table by a closed form that takes the top of the profile from a few whole
counts around the estimate, and {len(au["what_if"]) - 1} of the other records here use that
listing. Two later audits hold it to the library's own interval. Over the {t233["worlds"]}
worlds D183 lists ({t233["figures"]} coverage figures), the library puts
{t233["figures_the_library_puts_lower_at_six_places"]} lower at six places and
{t233["figures_the_library_puts_higher"]} higher; {t233["figures_moved_at_four_places"]} differ
at four places and the largest difference is {t233["largest_move"]}. With the listing
corrected and each record built again in memory, the leaves that move past the records'
tolerance of {au["tolerance"]:.6f}:
{moved}.
Every coverage that moves, moves down. The parts of those records this page reads
({read})
hold no leaf that moves past that tolerance. The
records are not written again: that choice is the owner's and is open, and until it is made
D183's own page in the code repository prints, in the cells the audit lists, a coverage
slightly above the library's.

## What a reader of the rows should take from it

- `union_bound` is the floor: it covered every scored run and every world listed above, and
  it has no upper end.
- The registered interval's share of covered runs is that of an interval widened by an
  estimated dispersion on one rig, not evidence that a nominal interval is conservative.
- None of the intervals tried is at nominal in every dependent world listed. The choice
  of interval is open and is the owner's.

## The records

| entry | record (code repository) | its page there | sha256 of the record |
|---|---|---|---|
{rows}

The audits, which are not in the dataset either:

| entry | record (code repository) | its page there | sha256 of the record |
|---|---|---|---|
{audit_rows}
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 on a difference")
    args = ap.parse_args(argv)
    try:
        text = page()
    except CaveatError as exc:
        print(f"FAIL: {exc}")
        return 1
    if args.check:
        if not PAGE.is_file() or PAGE.read_text() != text:
            print(f"FAIL: {PAGE.relative_to(ROOT)} is not what the records give; rewrite it")
            return 1
        print(f"PASS: {PAGE.relative_to(ROOT)} is what the records give")
        return 0
    PAGE.write_text(text)
    print(f"wrote {PAGE.relative_to(ROOT)} ({len(text.split())} words)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
