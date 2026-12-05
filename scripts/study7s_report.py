#!/usr/bin/env python3
"""Study 7S: write `docs/STUDY7S.md` from `artifacts/study7s/confirm.json`.

    uv run python scripts/study7s_report.py            # rewrite the document
    uv run python scripts/study7s_report.py --check    # exit 1 if it is stale

Every number in the document is read from the artifact here; none is typed. The
predictions are `docs/PREREG-STUDY7S.md`'s, copied once into `PREDICTED`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIRM = ROOT / "artifacts" / "study7s" / "confirm.json"
DESIGN = ROOT / "artifacts" / "study7s" / "design-6s.json"
DOC = ROOT / "docs" / "STUDY7S.md"

WHAT = {
    "q1": "both relays killed together (where study 6S passed)",
    "q3": "every session at once, outage late (the assumption made false)",
}
PREDICTED = {
    "H1_q1_replication": "replicated",
    "H1_q1_itt_alone": "not shown",
    "H2_q3_manipulation": "achieved",
    "H2_q3_itt": "missed",
    "D1_check_quiet_on_q1": "quiet",
    "D2_check_fires_more_on_q3": "separates the conditions",
    "D3_check_tells_missed_runs_within_q3": "does not tell them",
    "D4_gate_on_q3": "does not repair",
}
PREDICTED_R = {"rule_ratio": "primary better", "rule_add": "primary better"}
ROLE = {
    "ll_sa_hom": "primary",
    "ll_sa_hom_gated": "primary behind the check",
    "rule_ratio": "rule, no estimator",
    "rule_add": "rule, no estimator",
    "trust_trace": "floor",
    "union_count": "floor",
    "union_bound": "floor",
}


def num(x) -> str:
    return "none" if x is None else f"{x:g}" if isinstance(x, float) else str(x)


def estimator_rows(c: dict) -> list[str]:
    rows = []
    for name, i in c["itt_by_estimator"].items():
        sc = c["scores"].get(name, {})
        rows.append(
            f"| `{name}` | {ROLE.get(name, 'described')} | {i['covered']} of {i['planned']} | "
            f"{i['wilson_lo']:.4f} to {i['wilson_hi']:.4f} | {i['unbounded']} | "
            f"{num(sc.get('median_width'))} | {num(sc.get('mean_interval_score'))} | "
            f"{num(sc.get('median_interval_score'))} | {num(sc.get('unscored'))} |"
        )
    return rows


def render(d: dict) -> str:
    c, t, r = d["conditions"], d["tests"], d["readings"]
    design = json.loads(DESIGN.read_text())["conditions"]
    out = [
        "# Study 7S: results",
        "",
        "Written by `scripts/study7s_report.py` from `artifacts/study7s/confirm.json`; do not",
        "edit by hand. The registration is `docs/PREREG-STUDY7S.md`, written by an AI",
        "assistant and not read by the owner. Sessions are scripted: no model was called.",
        "The check and the two rules were designed on study 6S's runs; these runs were made",
        "after they were fixed, on seeds no earlier run used, and were read once.",
        "",
        "## Runs",
        "",
        "| condition | what | planned | analysed |",
        "|---|---|---|---|",
    ]
    out += [f"| {k} | {WHAT[k]} | {v['planned']} | {v['analysed']} |" for k, v in c.items()]
    out += ["", f"Runs not analysed: {len(d['not_analysed'])}."]
    out += [f"- `{k}`: {'; '.join(v)}" for k, v in sorted(d["not_analysed"].items())]
    out += [
        "",
        "## Readings against the predictions",
        "",
        "| reading | predicted | found | prediction |",
        "|---|---|---|---|",
    ]
    for k, want in PREDICTED.items():
        out.append(f"| {k} | {want} | **{r[k]}** | {'held' if r[k] == want else 'wrong'} |")
    for rule, want in PREDICTED_R.items():
        got = r["R_q1_interval_score"][rule]
        out.append(
            f"| R, q1 interval score against `{rule}` | {want} | **{got}** | "
            f"{'held' if got == want else 'wrong'} |"
        )
    out += [
        "",
        "## Tests with a p, one Holm correction over all of them",
        "",
        "| test | p | corrected p | below 0.05 |",
        "|---|---|---|---|",
    ]
    out += [
        f"| {k} | {v['p']:.3g} | {v['p_holm']:.3g} | {'yes' if v['below_alpha'] else 'no'} |"
        for k, v in t.items()
    ]
    q1 = c["q1"]
    pp = q1["per_protocol"]["ll_sa_hom"]
    out += [
        "",
        "## The replication did not hold, and why the count fell short",
        "",
        f"`ll_sa_hom` covered {q1['itt']['covered']} of the {q1['planned']} planned q1 runs; the",
        f"registered reading needed {math.ceil(0.9 * q1['planned'])}. Runs not analysed count "
        "as not covered:",
        f"{q1['planned'] - q1['analysed']} q1 runs were set aside by the registered rules (a",
        "kill or a start more than 5 s late, or the driver's own integrity check), all of",
        "them events of a shared machine and none decided after seeing an estimate. Among",
        f"the {pp['runs']} analysed, `ll_sa_hom` covered {pp['covered']} (Wilson",
        f"{pp['wilson_lo']:.4f} to {pp['wilson_hi']:.4f}). That figure is description. It is",
        "not the registered reading, it does not rescue it, and its lower end is below 0.90.",
        "The registered reading stands: not replicated.",
    ]
    for cond, v in c.items():
        f, g, m = v["fit_check"], v["gate"], v["manipulation"]
        h = v["scores"].get("_hidden", {})
        out += [
            "",
            f"## {cond}: {WHAT[cond]}",
            "",
            f"Hidden actions per analysed run: median {num(h.get('median'))}, most "
            f"{num(h.get('max'))}. The end state showed {num(m['share_shown_of_lost_by_both'])} "
            f"of the actions both logs lost and {num(m['share_shown_of_the_rest'])} of the rest "
            f"(manipulation: {m['reading']}). `ll_sa_hom`'s interval was wholly above the truth "
            f"in {v['interval_above_truth']['interval_above_truth']} of "
            f"{v['interval_above_truth']['runs']} analysed runs.",
            "",
            "Coverage is over the planned runs; a run not analysed is not covered. Scores are",
            "over analysed runs with a bounded interval (width plus 40 times the miss; lower",
            "is better).",
            "",
            "| name | role | covered | Wilson 95% | no upper end | median width | "
            "mean score | median score | unscored |",
            "|---|---|---|---|---|---|---|---|---|",
            *estimator_rows(v),
            "",
            f"**The check.** Fired on {f['fired']} of {f['runs']} analysed runs "
            f"({num(f['share_fired'])}; Wilson {f['wilson_lo']:.4f} to {f['wilson_hi']:.4f}); "
            f"had nothing to compare on {f['undefined']}. `ll_sa_hom` missed "
            f"{f['primary_missed_when_fired'][0]} of the {f['primary_missed_when_fired'][1]} "
            f"runs where it fired and {f['primary_missed_when_quiet'][0]} of the "
            f"{f['primary_missed_when_quiet'][1]} where it did not. On study 6S's {cond}, "
            f"post hoc, it fired on {design[cond]['fit_check']['fired']} of "
            f"{design[cond]['fit_check']['runs']}.",
            "",
            f"**The gate.** Refused {g['refused']} of {g['runs']}; of the {g['answered']} it "
            f"answered, {g['answered_covered']} covered (Wilson {g['wilson_lo']:.4f} to "
            f"{g['wilson_hi']:.4f}): {g['reading']}.",
            "",
            "**The primary against the rules, run by run.**",
            "",
            "| rule | primary scores lower | rule scores lower | ties | only primary covers | "
            "only rule covers |",
            "|---|---|---|---|---|---|",
        ]
        for rule, row in v["head_to_head_rules"].items():
            i, p = row["interval_score"], row["coverage_paired"]
            out.append(
                f"| `{rule}` | {i['primary_better']} | {i['comparator_better']} | {i['ties']} | "
                f"{p['only_primary']} | {p['only_comparator']} |"
            )
    out += [
        "",
        "## What this does and does not show",
        "",
        "- Scripted sessions, one generator, one rig, one machine, the stress schedules of",
        "  study 6S. Nothing here is about a model's sessions or an agent that hides work.",
        "- The check compares actions a log recorded. It cannot see whether the end state",
        "  shows the actions no log recorded as often. Read D3 and D4 before relying on it.",
        f"- **A quiet check is not reassurance.** On q3 `ll_sa_hom` missed "
        f"{c['q3']['fit_check']['primary_missed_when_quiet'][0]} of the "
        f"{c['q3']['fit_check']['primary_missed_when_quiet'][1]} runs where the check was quiet",
        f"  and {c['q3']['fit_check']['primary_missed_when_fired'][0]} of the "
        f"{c['q3']['fit_check']['primary_missed_when_fired'][1]} where it fired. The check tells",
        "  the two conditions apart; within the broken condition it does not find the misses.",
        f"- **The rules that use no estimator cover as often on q1** "
        f"({c['q1']['itt_by_estimator']['rule_add']['covered']} and "
        f"{c['q1']['itt_by_estimator']['rule_ratio']['covered']} against "
        f"{c['q1']['itt_by_estimator']['ll_sa_hom']['covered']} of {c['q1']['planned']}). What",
        "  the estimator adds there is a narrower interval, not coverage.",
        f"- **On q3 the outage line, which uses knowledge of the rig, covered "
        f"{c['q3']['itt_by_estimator']['outage_line']['covered']} of {c['q3']['planned']}** "
        f"against the primary's {c['q3']['itt_by_estimator']['ll_sa_hom']['covered']}. It is",
        "  described here, not tested.",
        "- One assistant wrote the check, the rules, the predictions and the analysis and",
        "  made the runs. The owner has not read any of it.",
        "- The by-lane and by-block splits in the artifact are description, not tests.",
        "",
    ]
    return "\n".join(out)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    text = render(json.loads(CONFIRM.read_text()))
    if a.check:
        if not DOC.exists() or DOC.read_text() != text:
            print("docs/STUDY7S.md is stale: run scripts/study7s_report.py")
            return 1
        return 0
    DOC.write_text(text)
    print(f"wrote {DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
