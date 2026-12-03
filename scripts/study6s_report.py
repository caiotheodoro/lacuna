#!/usr/bin/env python3
"""Study 6S: write `docs/STUDY6S.md` from `artifacts/study6s/confirm.json`.

    uv run python scripts/study6s_report.py            # rewrite the document
    uv run python scripts/study6s_report.py --check    # exit 1 if it is stale

Every number in the document is read from the artifact here; none is typed. Written after
the registered runs (D148); the registration's own scripts are not edited.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIRM = ROOT / "artifacts" / "study6s" / "confirm.json"
DOC = ROOT / "docs" / "STUDY6S.md"

WHAT = {
    "q1": "both relays killed together (primary)",
    "q2": "each relay its own outage",
    "q3": "every session at once, outage late (the assumption made false)",
    "q0": "nothing killed (control)",
}
PREDICTED = {
    "H1_q1_itt": "pass",
    "H1_q1_block_bootstrap": "pass",
    "H2_q2_itt": "not shown",
    "H3_q3_manipulation": "achieved",
    "H3_q3_itt": "missed",
    "H4_q0_no_interval_above_truth": "held",
}
PREDICTED_H5 = {
    "chapman_te": ("not separated", "none"),
    "ll_bic": ("not separated", "none"),
    "ll_bic_extended": ("not separated", "none"),
    "ll_independence": ("primary better", "primary better"),
    "placebo_width": ("primary better", "primary better"),
    "outage_line": ("none", "none"),
}
ORDER = ("ll_sa_hom", "chapman_te", "ll_independence", "ll_bic", "ll_bic_extended",
         "placebo_width", "outage_line", "trust_trace", "union_count", "union_bound",
         "seq_gap_tail", "chapman_sa", "ll_bic_hom", "ll_average", "strat_bic")  # fmt: skip
ROLE = {
    "ll_sa_hom": "primary",
    "trust_trace": "floor",
    "union_count": "floor",
    "union_bound": "floor",
    "seq_gap_tail": "described only",
    "chapman_sa": "described only",
    "ll_bic_hom": "described only",
    "ll_average": "described only",
    "strat_bic": "described only",
}


def itt_row(cond: str, c: dict) -> str:
    i = c["itt"]
    return (
        f"| {cond} | {WHAT[cond]} | {i['planned']} | {i['analysed']} | {i['covered']} | "
        f"{i['wilson_lo']:.3f} to {i['wilson_hi']:.3f} | {i['unbounded']} | {i['reading']} |"
    )


def estimator_rows(c: dict) -> list[str]:
    out = []
    for name in ORDER:
        i = c["itt_by_estimator"].get(name)
        p = c["per_protocol"].get(name)
        if not i or not p:
            continue
        err = "" if p.get("median_abs_error") is None else f"{p['median_abs_error']:.2f}"
        out.append(
            f"| `{name}` | {ROLE.get(name, 'comparator')} | {i['covered']} of {i['planned']} | "
            f"{i['wilson_lo']:.3f} to {i['wilson_hi']:.3f} | {p['covered']} of {p['runs']} | "
            f"{i['unbounded']} | {err} |"
        )
    return out


def render(d: dict) -> str:
    r = d["readings"]
    cs = d["conditions"]
    q1 = cs["q1"]
    lines = [
        "# Study 6S: what was found",
        "",
        "Written by `scripts/study6s_report.py` from `artifacts/study6s/confirm.json`; every",
        "number below is read from that file. The registration is `docs/PREREG-STUDY6S.md`",
        "(D146); the result is recorded in D148.",
        "",
        "**Read this first.** Study 6S was registered and run by an AI assistant; the owner has",
        "not read it. Its sessions are **scripted** (one seeded generator), not a model's. It is",
        "**not** the owner's study 6 and it does not replicate study 5 on model sessions. One",
        "rig, one cloud VM. The kernel's ledger is the truth, stipulated.",
        "",
        f"Planned runs: {d['plan_runs']}. Sessions found in more than one run: "
        f"{d['sessions_shared_between_runs']}. Planned runs not analysed: "
        f"{len(d['not_analysed'])} (each counts as not covered below; reasons at the end).",
        "",
        "## The registered readings",
        "",
        "| reading | predicted | found | |",
        "|---|---|---|---|",
    ]
    for key, pred in PREDICTED.items():
        lines.append(
            f"| `{key}` | {pred} | **{r[key]}** | "
            f"{'as predicted' if r[key] == pred else 'prediction wrong'} |"
        )
    lines += [
        "",
        "## `ll_sa_hom`, every planned run in the denominator",
        "",
        "| condition | what | planned | analysed | covered | Wilson 95% | unbounded | reading |",
        "|---|---|---|---|---|---|---|---|",
        *[itt_row(k, cs[k]) for k in ("q1", "q2", "q3", "q0") if k in cs],
        "",
        "A pass needs the lower end at or above 0.90 and unbounded intervals under 5% of the",
        "planned runs. Eighteen control runs cannot pass and no coverage reading is made on q0.",
        "",
    ]
    b = q1["itt_block_bootstrap"]
    lines += [
        f"**H1b.** Resampling blocks of {b['block']} consecutive q1 runs ({b['blocks']} blocks, "
        f"{b['draws']} draws, seed {b['seed']}): coverage {b['coverage']:.4f}, 95% interval "
        f"{b['lower_2_5']:.4f} to {b['upper_97_5']:.4f}, design effect of the blocks "
        f"{b['design_effect']}; reading **{b['reading']}**.",
        "",
    ]
    m = cs["q3"]["manipulation"]
    a3 = cs["q3"]["interval_above_truth"]
    lines += [
        "## q3: was the assumption broken, and what happened",
        "",
        f"Of the actions both telemetry logs lost, the end state showed "
        f"{m['share_shown_of_lost_by_both']} ({m['shown_by_end_state']} of {m['actions']}); of the "
        f"rest, {m['share_shown_of_the_rest']} ({m['rest_shown']} of {m['rest']}). Difference "
        f"{m['rest_minus_lost']}, threshold {m['threshold']}: **{m['reading']}**"
        f"{' (' + m['direction'] + ')' if m.get('direction') else ''}. The `ll_sa_hom` interval "
        f"was wholly above the true count in {a3['interval_above_truth']} of {a3['runs']} "
        "analysed q3 runs.",
        "",
    ]
    a0 = cs["q0"]["interval_above_truth"]
    lines += [
        "## q0: the control",
        "",
        f"{cs['q0']['itt']['analysed']} of {cs['q0']['itt']['planned']} runs analysed; the "
        f"interval was wholly above the true count in {a0['interval_above_truth']}: "
        f"**{r['H4_q0_no_interval_above_truth']}**.",
        "",
        "## q1: the comparators (H5)",
        "",
        "Interval score at 95% is width plus 40 times the miss; lower is better. The sign test",
        "counts runs where one scores lower; p values are Holm-adjusted over the six.",
        "",
        "| comparator | covered (it / primary only / comparator only) | coverage p | coverage "
        "reading | score: primary lower / comparator lower | score p | score reading | predicted "
        "(coverage, score) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, (pc, ps) in PREDICTED_H5.items():
        h = q1["head_to_head"][name]
        cp, sc = h["coverage_paired"], h["interval_score"]
        lines.append(
            f"| `{name}` | {h['coverage']['covered']} of {h['runs']} / {cp['only_primary']} / "
            f"{cp['only_comparator']} | {cp['p_holm']:.4g} | **{cp['reading']}** | "
            f"{sc['primary_better']} / {sc['comparator_better']} | {sc['p_holm']:.4g} | "
            f"**{sc['reading']}** | {pc}, {ps} |"
        )
    lines += [
        "",
        "`outage_line` reads the stress schedule and the other runs' true counts, which no",
        "auditor has. `placebo_width` has no estimate in it: the union count plus the primary's",
        "own width. A comparator that reads better here is better here.",
        "",
    ]
    for cond in ("q1", "q2", "q3", "q0"):
        if cond not in cs:
            continue
        c = cs[cond]
        lines += [
            f"## Every estimator, {cond}",
            "",
            f"{WHAT[cond]}. Mean actions a run {c['mean_actions']}; mean share the union "
            f"missed {c['mean_union_missed_share']}. Only `ll_sa_hom` and, in q1, the six "
            "comparators have a registered reading; the rest is description.",
            "",
            "| estimator | role | covered of planned | Wilson 95% | covered of analysed | "
            "unbounded | median abs. error |",
            "|---|---|---|---|---|---|---|",
            *estimator_rows(c),
            "",
        ]
    lines += ["## Runs not analysed", ""]
    if d["not_analysed"]:
        lines += [f"- `{run}`: {'; '.join(why)}" for run, why in sorted(d["not_analysed"].items())]
    else:
        lines.append("None.")
    lines += [
        "",
        "## What this does not show",
        "",
        "- Nothing about model sessions: one generator wrote every session.",
        "- One rig and one machine; four lanes shared one docker daemon.",
        "- The split by lane and by block in the artifact is description, not a test.",
        "- The run folders are not in the tree; `artifacts/study6s/runs-sha256.json` has",
        "  their hashes and `artifacts/study6s/records.json` one record a run.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--confirm", type=Path, default=CONFIRM)
    p.add_argument("--out", type=Path, default=DOC)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    text = render(json.loads(a.confirm.read_text()))
    if a.check:
        if not a.out.exists() or a.out.read_text() != text:
            print(f"{a.out} is stale: run scripts/study6s_report.py", file=sys.stderr)
            raise SystemExit(1)
        return
    a.out.write_text(text)
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
