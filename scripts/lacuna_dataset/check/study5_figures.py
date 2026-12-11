"""Study-5 figure checks, moved verbatim out of the flat scripts/validate_dataset.py."""

from __future__ import annotations

import json
from pathlib import Path

from lacuna_dataset.check.constants import (
    S5_BASELINES,
    S5_CONDITION,
    S5_CONDITIONS,
    S5_CONTROL,
    S5_COVERAGE_FLOOR,
    S5_PRIMARY,
    S5_SET_ASIDE_KINDS,
    S5_WITHOUT_ENV,
    STUDY5_CONFIG,
    STUDY5_FILE,
    STUDY5_FREEZE,
    STUDY5_PLAN,
    STUDY5_POSTHOC,
    STUDY5_PREREG,
    STUDY5_PREREG_SHA256,
    STUDY5_PREREG_TAG,
    STUDY5_RELEASE,
    STUDY5_VERDICTS,
)
from lacuna_dataset.check.study5 import _s5_abs_error, largest_design_effect
from lacuna_dataset.check.util import _jsonl


def study5_figures(dataset_dir: Path) -> list[tuple[str, list[str]]]:
    """Study 5's figures on the card (D92, D93), from this file's own reading of the shipped
    verdicts, plan, post hoc file and rows. `check_study5` ties those to each other."""
    res = dataset_dir / "results"
    v = json.loads((res / STUDY5_VERDICTS).read_text())
    plan = json.loads((res / STUDY5_PLAN).read_text())
    post = json.loads((res / STUDY5_POSTHOC).read_text())
    rows = _jsonl(dataset_dir / STUDY5_FILE)
    primary, q3, control = v["primary"], v["Q3_without_env"], v["control"]
    cov, aside = primary["coverage"], v["P1_not_in_test_as_uncovered"]
    k, n, planned, gone = cov["covered"], cov["runs"], aside["planned"], aside["not_in_test"]
    a_lo, a_hi = aside["wilson"]
    floor = f"{S5_COVERAGE_FLOOR:.2f}"
    word = (
        "pass"
        if a_lo >= S5_COVERAGE_FLOOR
        else "missed"
        if a_hi < S5_COVERAGE_FLOOR
        else "not shown"
    )
    reading = {
        "not shown": f"which straddles the {floor} bar: not shown",
        "pass": f"which is above the {floor} bar: pass",
        "missed": f"which is under the {floor} bar: missed",
    }[word]
    wrong = "wrong" if primary["P1_clauses"]["coverage"] == "pass" else "right"
    by = {c: [r for r in rows if r["condition"] == c] for c in S5_CONDITIONS}
    left = {c: [r for r in by[c] if r["in_test"]] for c in S5_CONDITIONS}
    outages = [r["span_relay_outage_s"] for r in left[S5_CONDITION]]
    outage = f"{min(outages):.0f} to {max(outages):.0f} s"
    originators = {2: "two"}[len(left[S5_CONDITION][0]["tables"])]
    kinds = {
        kind: sum(kind in (r["set_aside_reasons"] or []) for r in rows)
        for kind in S5_SET_ASIDE_KINDS
    }
    gap, union = (primary["paired"][b] for b in S5_BASELINES)
    q3cov = q3["coverage"]
    no_point = [r["run"] for r in left[S5_CONTROL] if r["estimates"][S5_PRIMARY]["point"] is None]
    s2 = left["s2"]
    floors = v["floors"]
    design_effect = largest_design_effect(k, n)
    mine = left[S5_CONDITION]
    te_wins = sum(_s5_abs_error(r, "chapman_te") < _s5_abs_error(r, "seq_gap_tail") for r in mine)
    posthoc_word = (
        "not shown, its lower end under the bar with no design effect at all"
        if word == "not shown"
        else word
    )
    pilot = {}
    for stem in ("pilot-recorded-summary", "pilot-summary"):
        est = json.loads((res / "study5" / f"{stem}.json").read_text())["proposed_after_round"]
        est = est["all"]["estimators"][S5_PRIMARY]
        pilot[stem] = f"{est['covered']} of {est['runs']}"
    unbounded = "none unbounded" if cov["unbounded"] == 0 else f"{cov['unbounded']} unbounded"
    set_aside = ", ".join(f"{len(by[c]) - len(left[c])} `{c}`" for c in S5_CONDITIONS)
    planned_by = ", ".join(f"{len(by[c])} `{c}`" for c in S5_CONDITIONS)
    return [
        (
            "How many consequential actions",
            [
                f"`{STUDY5_CONFIG}` adds study 5: {len(rows)} runs of a rig where the log loss "
                "is real",
                "every other coverage figure is under simulated loss",
                "Numbers such as D93 cite entries of `docs/DECISIONS.md` in that repository.",
            ],
        ),
        (
            "| Study 5: real log loss on one rig |",
            [
                f"`{S5_PRIMARY}` covers {k} of the {n} `s1` runs left (Wilson "
                f"{cov['wilson_lo']:.3f} to {cov['wilson_hi']:.3f}), {unbounded}; {gone} of the "
                f"{planned} planned runs were set aside on integrity, and with those counted as "
                f"not covered it is {k} of {planned} ({a_lo:.3f} to {a_hi:.3f}), {reading}.",
                "The bound treats runs as independent and they replay shared sessions; one rig, "
                f"{originators} originators, `s1`'s outages of {outage} |",
                f"| P1 {primary['P1'].upper()} on the runs left, pre-registered (D92, D93); "
                f"predicted not to be met, {wrong}ly |",
            ],
        ),
        (
            "**Study 5's pass is on the runs left (D92, D93).**",
            [
                f"each goes with the {gone} of {planned} planned `s1` runs set aside on "
                f"integrity: counted as not covered, {k} of {planned}, {word}.",
                "The raw runs and the session pools are not in this dataset.",
            ],
        ),
        (
            f"`{STUDY5_CONFIG}` is a fifth confirmatory study",
            [
                f"`docs/{STUDY5_PREREG}` of the code repository (frozen at commit "
                f"`{STUDY5_FREEZE}`, signed tag `{STUDY5_PREREG_TAG}`; sha256 "
                f"`{STUDY5_PREREG_SHA256}`; D89 to D93)",
                f"{originators.capitalize()} originators that share no counter",
                f"killed together and restarted {outage} later",
                f"Of {len(rows)} planned runs ({planned_by}; {plan['params']['sessions']} sessions "
                f"each, from {len(plan['pools'])} pools), {v['runs_set_aside']} were set aside, "
                f"all on integrity ({set_aside}): a late call in {kinds['late_call']}, an "
                f"originator not ready in {kinds['originator_not_ready']}, a clock offset in "
                f"{kinds['clock_offset']}, a stopped driver in {kinds['driver_stopped']}, no "
                f"access line delivered in {kinds['no_access_line_delivered']}; a run can have "
                "several. They are bunched in time, their cause is not established, and being "
                "set aside is not shown to be independent of what the logs lost (D93).",
            ],
        ),
        (
            "Every verdict is on the",
            [
                f"on the {n} `s1` runs left of {planned} planned; {gone} are not in the test.",
                f"The control is on {len(left[S5_CONTROL])} of {len(by[S5_CONTROL])} `s0` runs.",
            ],
        ),
        (
            "| P1 coverage, `s1` |",
            [
                f"| {primary['P1'].upper()} | `{S5_PRIMARY}` covers {k} of {n} runs left "
                f"[{cov['wilson_lo']:.4f}, {cov['wilson_hi']:.4f}], {cov['unbounded']} unbounded; "
                f"with the {gone} of {planned} planned runs set aside on integrity counted as "
                f"not covered, {k} of {planned} [{a_lo:.4f}, {a_hi:.4f}], {reading} |"
            ],
        ),
        (
            "| P2 against `seq_gap_tail` |",
            [
                f"| {primary['P2_against']['seq_gap_tail'].upper()} | the point is closer to the "
                f"truth in {gap['wins']} of {gap['runs']} runs, exact lower bound "
                f"{gap['lower_97_5']:.4f} |"
            ],
        ),
        (
            "| P2 against `union_count` |",
            [
                f"| {primary['P2_against']['union_count'].upper()} | closer in {union['wins']} of "
                f"{union['runs']} with {union['ties']} ties, lower bound "
                f"{union['lower_97_5']:.4f}; weak by construction |"
            ],
        ),
        (
            "| Q3 without the end state |",
            [
                f"| {q3['P1_reading'].upper()} | `{S5_WITHOUT_ENV}` covers {q3cov['covered']} of "
                f"{q3cov['runs']} [{q3cov['wilson_lo']:.4f}, {q3cov['wilson_hi']:.4f}]; closer "
                f"than `seq_gap_tail` in {q3['paired']['seq_gap_tail']['wins']} runs and than "
                f"`union_count` in {q3['paired']['union_count']['wins']} |"
            ],
        ),
        (
            "| Control, `s0` |",
            [
                f"| no criterion | {control['false_alarms']['interval_above_truth']} of the "
                f"{len(left[S5_CONTROL])} runs left of {len(by[S5_CONTROL])} have an interval "
                f"above the truth; {len(no_point)} has no point |"
            ],
        ),
        (
            "**Reading P1.**",
            [
                "The criterion as registered is met on the runs left; with the "
                f"{gone} set aside counted as not covered it is {word}.",
                f"The registered prediction that P1 would not be met was {wrong}.",
                "The bound treats runs as independent and they replay shared sessions; this is "
                f"one rig, {originators} originators and `s1`'s outages of {outage}.",
                f"`{S5_PRIMARY}` covered {pilot['pilot-recorded-summary']} runs on recorded "
                f"sessions and {pilot['pilot-summary']} on scripted ones "
                "(`results/study5/pilot-recorded-summary.json` and `pilot-summary.json`, which "
                "ship).",
                "An interval with no upper end would have counted as covering; `s1` had none."
                if cov["unbounded"] == 0
                else "An interval with no upper end counts as covering",
            ],
        ),
        (
            "**Beside it.**",
            [
                f"On `s1` `union_count` covers {floors['union_count']['covered']} of {n}, "
                f"`trust_trace` {floors['trust_trace']['covered']} and `union_bound` all "
                f"{floors['union_bound']['covered']}, every interval unbounded.",
                f"`{S5_PRIMARY}` covers {sum(r['estimates'][S5_PRIMARY]['covers'] for r in s2)} "
                f"of the {len(s2)} runs left of {len(by['s2'])}.",
                "`chapman_te`, a plain Chapman interval on the same two lists, covers "
                f"{sum(r['estimates']['chapman_te']['covers'] for r in mine)} of the {n} `s1` "
                f"runs with a point closer than `seq_gap_tail` in {te_wins}, so what the "
                "registered estimator adds on these runs is its interval (D97; descriptive, no "
                "criterion). `seq_gap_tail` is never shown the end state.",
            ],
        ),
        (
            "**Post hoc, after the verdicts were read (D94, D98).**",
            [
                f"The `s0` run with no point is `{no_point[0] if no_point else '?'}`",
                f"stays at or above {floor} up to a design effect of {design_effect:.2f} "
                "between runs, which the runs cannot estimate and which is no bound. That is "
                f"on the runs left: with the {gone} of {planned} planned runs set aside on "
                f"integrity counted as not covered, {k} of {planned} is {posthoc_word}.",
                "the point is closer in "
                f"{post['gap_baseline_that_reads_the_end_state']['wins']} of "
                f"{post['gap_baseline_that_reads_the_end_state']['runs']} runs "
                "(`results/study5/posthoc.json`)",
            ],
        ),
        (
            "**Not in this dataset.**",
            [
                f"The raw runs are an asset of the GitHub release `{STUDY5_RELEASE}`; "
                "`results/study5/runs-sha256.json` holds each run folder's hash.",
                "stay in the code repository under its notice's exception (D101)",
            ],
        ),
        (
            f"`{STUDY5_CONFIG}` has other fields",
            [
                "`set_aside_reasons` (of "
                + ", ".join(f"`{kind}`" for kind in S5_SET_ASIDE_KINDS)
                + "; the sentences stay in the code repository)",
                "spans bit 0, the access log bit 1, the end state bit 2; cell 0 is always 0",
                "a null `point` or `hi` is an infinite one or, where `nonconverged` is true, a "
                "fit that gave no answer, and `error` is null where `point` is",
                "`set_aside_reasons` is null for a run in the test",
                "the registration draws no conclusion by pool, outage length or any other "
                "subset of runs",
            ],
        ),
    ]
