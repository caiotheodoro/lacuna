#!/usr/bin/env python3
"""The owner's decision on the indeterminate gate, laid out from the finished record.

D165 found that the gate of `lc_gated@trace+proxy+env` compares a fitted missing cell that
is 0/0 on a few replicates. D175 computed what each of six ways of settling it would
change (`tests/fixtures/repro/sim_gate_decision.json`, finished and committed by D177).
That record is a hundred tables and says nothing about which option to take. This script
reads it and nothing else, and writes what an owner needs to choose:

  1. Six criteria, each a rule a program applies to the record, applied to every option.
  2. The options two of the criteria leave: the ones whose decision, on every table
     tried, depends neither on the last digits of a fit nor on the BLAS kernel.
  3. What separates the options that are left, and what the record cannot separate.
  4. That the artifact's three values of `l0_auditor_copies_trace` are given by no
     option, so they stay unreproduced whatever is chosen.
  5. The choices, each with the cells that would move and the steps it needs.

It adopts nothing (`adopted` is null), runs no sweep, fits no model, and changes no
estimator, artifact, table or frozen file. Its output is a function of the source record
alone: no commit, date or machine is written, so `--check` compares bytes.

Usage: uv run python scripts/sim_gate_owner_decision.py           (record and page)
       uv run python scripts/sim_gate_owner_decision.py --check   (both, made again)
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_decision.json"
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_decision.json"
PAGE = ROOT / "docs" / "SIM-GATE-OWNER-DECISION.md"
UNREPRODUCED = "l0_auditor_copies_trace"  # D165: the scenario whose values no rerun gives

# The criteria. `gate` marks the two that say whether an option's answer is a property of
# the table or of the arithmetic; an option that fails one of them is not left standing.
CRITERIA = {
    "moved_digit": {
        "gate": True,
        "rule": "no replicate of any scenario at the artifact's seed is decided otherwise "
        "when the fit's last digits are moved (`replicates_a_moved_digit_decides_otherwise` "
        "empty everywhere)",
    },
    "kernels": {
        "gate": True,
        "rule": "no listed table is decided differently between the OpenBLAS kernels run "
        "(`kernels.count` is 0)",
    },
    "cells_moved": {
        "gate": False,
        "rule": "cells of the summary that differ from artifacts/sim_coverage.json, over all "
        "scenarios at the artifact's seed (`cells_differing_from_committed`)",
    },
    "tables_moved": {
        "gate": False,
        "rule": "tables of the paper and rows of docs/SIM-FINDINGS.md that would print "
        "another number (`downstream`)",
    },
    "reports_refused": {
        "gate": False,
        "rule": "replicates with a well-supported 0/0 model that the option refuses: at the "
        "artifact's seed, and over the other seeds (`replication.reported_under`), with how "
        "many of the refused had the truth inside the latent-class interval",
    },
    "coverage": {
        "gate": False,
        "rule": "scenarios whose coverage differs from the artifact's, and by which replicates",
    },
}

# What each choice needs. The numbers in brackets are the lines of `requirements` in the
# source record, which this script copies and does not restate.
CHOICES = {
    "leave": {
        "options": ["as_is"],
        "what": "Change nothing. `lc_gated` stays the registered estimator with no rule for "
        "a 0/0; the artifact stays; D165 and this page are the disclosure.",
        "steps": [
            "No edit to `src/`, the artifact or a table.",
            "An entry of docs/DECISIONS.md that says the gate is left, so that the question "
            "is closed and not open; `adopted` stays null in both records.",
            "The paper's limitation on this estimator (if the owner wants one) cites the "
            "kernel count of this page; no number of the paper moves.",
        ],
        "requirements": [],
    },
    "new_name": {
        "options": [],  # filled with the options the criteria leave
        "what": "Add the rule as a second estimator under a new name beside `lc_gated`, "
        "which stays as registered. Every registered row keeps its number; the new rows are "
        "post hoc.",
        "steps": [
            "A new function in `src/lacuna/estimators/diagnostics.py` and a new key in the "
            "sweep; `lc_gated` is not edited.",
            "`make sim` on a named machine adds the new rows to the artifact; the old rows "
            "are compared with the committed ones and must not move.",
            "The new rows are marked post hoc wherever printed.",
        ],
        "requirements": [1, 2, 4, 5, 7, 8],
    },
    "change_in_place": {
        "options": [],
        "what": "Change `lc_gated` itself. Every table that prints it is marked post hoc, "
        "and the registered rule is no longer the one that runs.",
        "steps": [
            "The gate in `src/lacuna/estimators/diagnostics.py` is changed.",
            "Every artifact with an `lc_gated` row that is not sealed is recomputed or "
            "named as kept under the old gate; the sealed ones are not touched.",
            "Every table that prints `lc_gated` is marked post hoc.",
        ],
        "requirements": [1, 2, 3, 4, 5, 6, 7, 8],
    },
}

LIMITS = [
    "One machine. The kernels are OpenBLAS's on one x86-64 processor; the artifact's "
    "machine was not available, and no other libm or architecture was tried (D165, D175).",
    "Three witnesses only. `lc_gated` also runs on four witnesses and inside "
    "`estimators/stratified.py` and `thinning.py`; no closed form for 0/0 is written "
    "there and no table of theirs is classified. A rule adopted for all of `lc_gated` "
    "goes beyond this evidence.",
    "A decision that no moved digit and no kernel changed is not proved fixed: the trials "
    "move the fit by one unit in the last place, and the kernels are the ones one "
    "processor runs.",
    "Under the other kernels only the listed tables were decided again, not the sweep.",
    "The options are computed outside `src/`. None has been run as an estimator inside "
    "`make sim`, so the cells an adoption would move are a prediction of the record.",
    "Coverage does not separate refusing from dropping in this record: section 3 counts, "
    "among the replicates one refuses and the other reports, how many have the truth inside "
    "the interval, and the scenario's coverage is the same under both. Which is right is a "
    "judgement on what the gate is for, which no table of this record makes.",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _option(rec: dict, opt: str) -> dict:
    seed, rep, down = rec["committed_seed"], rec["replication"]["scenarios"], rec["downstream"]
    moved_digit = {
        name: sc["options"][opt]["replicates_a_moved_digit_decides_otherwise"]
        for name, sc in seed.items()
        if sc["options"][opt]["replicates_a_moved_digit_decides_otherwise"]
    }
    cells = {
        name: sc["options"][opt]["cells_differing_from_committed"]
        for name, sc in seed.items()
        if sc["options"][opt]["cells_differing_from_committed"]
    }
    refused_seed, refused_seed_covering = {}, 0
    for name, sc in seed.items():
        rows = [
            r
            for r in sc["listed"]
            if r["supported_indeterminate"] and not r["decisions"][opt]
        ]  # fmt: skip
        if rows:
            refused_seed[name] = [r["rep"] for r in rows]
            refused_seed_covering += sum(r["covers_if_reported"] for r in rows)
    with_model = sum(sc["with_a_supported_indeterminate_model"] for sc in rep.values())
    reported = sum(sc["reported_under"][opt] for sc in rep.values())
    refused_rows = [
        r
        for sc in rep.values()
        for r in sc["listed"]
        if r["supported_indeterminate"] and not r["decisions"][opt]
    ]
    coverage = {}
    for name, sc in seed.items():
        was, now = sc["summary_committed"]["coverage"], sc["options"][opt]["summary"]["coverage"]
        if was != now:
            coverage[name] = {"artifact": was, "option": now}
    d = down["options"][opt]
    kernels = rec["kernels"]["count"][opt]
    return {
        "moved_digit": {"pass": not moved_digit, "replicates": moved_digit},
        "kernels": {"pass": kernels == 0, "tables_decided_differently": kernels},
        "cells_moved": {
            "count": sum(len(v) for v in cells.values()),
            "by_scenario": cells,
            "equals_the_artifact_everywhere": not cells,
        },
        "tables_moved": {
            "paper_tables": d["paper_tables_changed"],
            "of_those_in_the_built_paper": d["of_those_in_the_built_paper"],
            "sim_findings_rows": len(d["sim_findings_rows_changed"]),
        },
        "reports_refused": {
            "at_the_artifacts_seed": refused_seed,
            "at_the_artifacts_seed_count": sum(len(v) for v in refused_seed.values()),
            "of_those_truth_inside_the_interval": refused_seed_covering,
            "other_seeds_with_a_supported_indeterminate_model": with_model,
            "other_seeds_reported": reported,
            "other_seeds_refused": len(refused_rows),
            "of_those_truth_inside_the_interval_other_seeds": sum(
                r["covers_if_reported"] for r in refused_rows
            ),
        },
        "coverage": {"scenarios_differing_from_the_artifact": coverage},
        "decided_by_the_table_on_everything_tried": not moved_digit and kernels == 0,
    }


def _differences(a: dict, b: dict, path: str = "") -> list[str]:
    """The leaves at which two options' criteria differ, as dotted paths."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += _differences(a.get(k), b.get(k), f"{path}.{k}" if path else k)
        return out
    return [] if a == b else [path]


def build(rec: dict, source_sha: str) -> dict:
    opts = list(rec["options"])
    table = {o: _option(rec, o) for o in opts}
    left = [o for o in opts if table[o]["decided_by_the_table_on_everything_tried"]]
    not_left = {
        o: [c for c in ("moved_digit", "kernels") if not table[o][c]["pass"]]
        for o in opts
        if o not in left
    }
    sc = rec["committed_seed"][UNREPRODUCED]
    unreproduced = {
        "scenario": UNREPRODUCED,
        "artifact": sc["summary_committed"],
        "this_machine": sc["summary_here"],
        "cells_no_rerun_gives": sc["options"]["as_is"]["cells_differing_from_committed"],
        "options_that_give_the_artifacts_summary": [
            o for o in opts if sc["options"][o]["equals_committed"]
        ],
        "by_option": {o: sc["options"][o]["cells_differing_from_committed"] for o in opts},
    }
    everywhere = [o for o in opts if table[o]["cells_moved"]["equals_the_artifact_everywhere"]]
    pairs = {
        f"{a} / {b}": _differences(table[a], table[b])
        for i, a in enumerate(left)
        for b in left[i + 1 :]
    }
    fewest = min((table[o]["cells_moved"]["count"] for o in left), default=None)
    choices = json.loads(json.dumps(CHOICES))
    for name in ("new_name", "change_in_place"):
        choices[name]["options"] = left
    for c in choices.values():
        c["requirements"] = [
            {"line": i, "text": rec["requirements"][i - 1]} for i in c["requirements"]
        ]
    return {
        "about": "Written by scripts/sim_gate_owner_decision.py from the record of "
        "scripts/sim_gate_decision.py and from nothing else. The owner's decision on the "
        f"indeterminate gate of {rec['estimator']} (D165, D175), laid out: criteria, the "
        "options they leave, what separates those, and the choices with their steps. No "
        "option is adopted. Not an artifact.",
        "source": {
            "path": SOURCE.relative_to(ROOT).as_posix(),
            "sha256": source_sha,
            "commit": rec["commit"],
            "machine": rec["machine"],
            "reps": rec["reps"],
            "seed": rec["seed"],
            "other_seeds": rec["replication"]["seeds"],
            "kernels_run": rec["kernels"]["kernels_run"],
            "tables_under_kernels": rec["kernels"]["tables"],
            "moved_digit_trials": rec["jitter"]["trials"],
        },
        "estimator": rec["estimator"],
        "adopted": None,
        "decided_by": None,
        "criteria": CRITERIA,
        "options": {o: {**rec["options"][o], **table[o]} for o in opts},
        "left_by_the_two_gates": left,
        "not_left": not_left,
        "between_the_options_left": pairs,
        "fewest_cells_moved_among_those_left": [
            o for o in left if table[o]["cells_moved"]["count"] == fewest
        ],
        "unreproduced": unreproduced,
        "options_equal_to_the_artifact_in_every_scenario": everywhere,
        "choices": choices,
        "limits": LIMITS,
    }


def dump(v: dict) -> str:
    return json.dumps(v, indent=1, allow_nan=False) + "\n"


# --- the page -------------------------------------------------------------------------------


def _row(cells: list) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _code(names: list) -> str:
    return ", ".join(f"`{n}`" for n in names) if names else "none"


def _cells(by_scenario: dict) -> str:
    parts = [
        f"{name} `{field}` {was} to {now}"
        for name, cells in by_scenario.items()
        for field, (was, now) in cells.items()
    ]
    return "; ".join(parts) if parts else "none"


def page(doc: dict) -> str:
    src, opts, left = doc["source"], doc["options"], doc["left_by_the_two_gates"]
    un = doc["unreproduced"]
    kernels = ", ".join("default" if k is None else k for k in src["kernels_run"])
    out = [
        "# The indeterminate gate: the owner's decision",
        "",
        "Written by `scripts/sim_gate_owner_decision.py` from "
        f"`{src['path']}` (sha256 `{src['sha256'][:12]}`) and from nothing else; not edited "
        "by hand (`tests/test_sim_gate_owner_decision.py` builds it again). Post hoc. "
        "**No option is adopted**: `adopted` is `null` here and in the source record, and "
        "no estimator, artifact, table or frozen file is changed. The numbers of the source "
        "record are in `docs/SIM-GATE-DECISION.md`; this page orders them for a choice. The "
        "entry is in `docs/DECISIONS.md` under the title of this page.",
        "",
        f"Estimator `{doc['estimator']}`. Source run: {src['reps']} replicates per scenario, "
        f"seed {src['seed']}, other seeds {src['other_seeds'][0]} to {src['other_seeds'][-1]}, "
        f"{src['moved_digit_trials']} moved-digit trials, {src['tables_under_kernels']} tables "
        f"under the kernels {kernels}; commit `{src['commit'][:7]}`, "
        f"{src['machine']['system']} {src['machine']['machine']}.",
        "",
        "## The question",
        "",
        "On a few tables a well-supported log-linear model has a fitted missing cell that "
        "is 0/0 in exact arithmetic, and the gate compares that number with the "
        "latent-class interval (D165). The estimator has no rule for it, so the answer is "
        "whatever the fit's last digits leave. Separately, on one replicate of "
        "`l2_env_blind` a defined point equals the interval's end to within rounding "
        "(D155). The owner is asked whether to leave the gate, and if not, which rule to "
        "write and under which name.",
        "",
        "## 1. The criteria, applied",
        "",
    ]
    for name, c in doc["criteria"].items():
        out.append(f"- `{name}`{' (gate)' if c['gate'] else ''}: {c['rule']}.")
    out += [
        "",
        _row(
            [
                "option",
                "moved digit",
                "kernels",
                "cells moved",
                "paper tables",
                "SIM-FINDINGS rows",
                "refused, artifact's seed",
                "refused, other seeds",
                "left",
            ]
        ),
        _row(["---"] * 9),
    ]
    for o, t in opts.items():
        md, ke, rr = t["moved_digit"], t["kernels"], t["reports_refused"]
        n_md = sum(len(v) for v in md["replicates"].values())
        out.append(
            _row(
                [
                    f"`{o}`",
                    "pass" if md["pass"] else f"fail ({n_md})",
                    "pass" if ke["pass"] else f"fail ({ke['tables_decided_differently']})",
                    t["cells_moved"]["count"],
                    _code(t["tables_moved"]["paper_tables"]),
                    t["tables_moved"]["sim_findings_rows"],
                    rr["at_the_artifacts_seed_count"],
                    f"{rr['other_seeds_refused']} of "
                    f"{rr['other_seeds_with_a_supported_indeterminate_model']}",
                    "yes" if o in left else "no",
                ]
            )
        )
    out += [
        "",
        "`refused` counts replicates with a well-supported 0/0 model that the option "
        "refuses. `paper tables` are generated tables that would print another number; the "
        "source record finds none of them in the built paper for any option.",
        "",
        "## 2. What the two gates leave",
        "",
        f"Left: {_code(left)}. On every table tried, these decide the same under every "
        "moved digit and every kernel run.",
        "",
    ]
    for o, why in doc["not_left"].items():
        out.append(f"- `{o}` is not left: fails {_code(why)}.")
    out += [
        "",
        "Neither cause is settled by one rule alone. The rules without a tolerance still "
        "fail on the `l2_env_blind` tie, and the tolerance without a rule for 0/0 still "
        "leaves the kernel-dependent tables.",
        "",
        "## 3. Between the options that are left",
        "",
    ]
    for pair, diffs in doc["between_the_options_left"].items():
        out.append(f"`{pair}` differ in: {_code(diffs)}.")
        out.append("")
    out += [
        _row(
            [
                "option",
                "cells moved from the artifact",
                "refused at the artifact's seed",
                "of those, truth inside the interval",
                "refused over the other seeds",
                "of those, truth inside the interval",
                "coverage differing from the artifact",
            ]
        ),
        _row(["---"] * 7),
    ]
    for o in left:
        t = opts[o]
        rr = t["reports_refused"]
        cov = t["coverage"]["scenarios_differing_from_the_artifact"]
        out.append(
            _row(
                [
                    f"`{o}`",
                    _cells(t["cells_moved"]["by_scenario"]),
                    rr["at_the_artifacts_seed_count"],
                    rr["of_those_truth_inside_the_interval"],
                    rr["other_seeds_refused"],
                    rr["of_those_truth_inside_the_interval_other_seeds"],
                    _code(list(cov)),
                ]
            )
        )
    out += [
        "",
        f"Fewest cells moved among them: {_code(doc['fewest_cells_moved_among_those_left'])}. "
        "That is a count, not a reason to prefer it.",
        "",
        "## 4. The unreproduced values stay unreproduced",
        "",
        f"The artifact's summary of `{un['scenario']}` is given by "
        f"{_code(un['options_that_give_the_artifacts_summary'])} of the six options on this "
        "machine. The cells no rerun gives (artifact, then this machine): "
        + "; ".join(f"`{k}` {a} and {b}" for k, (a, b) in un["cells_no_rerun_gives"].items())
        + ". No choice below makes the committed values reproducible; a regenerated "
        "artifact would replace them, and the entry that does so says that they were not "
        "reproduced (D150, D155, D165). Options equal to the artifact in every scenario: "
        f"{_code(doc['options_equal_to_the_artifact_in_every_scenario'])}.",
        "",
        _row(["option", f"cells of `{un['scenario']}` differing from the artifact"]),
        _row(["---"] * 2),
    ]
    for o, cells in un["by_option"].items():
        out.append(_row([f"`{o}`", _cells({un["scenario"]: cells})]))
    out += ["", "## 5. The choices", ""]
    for i, (name, c) in enumerate(doc["choices"].items(), 1):
        out += [f"### {i}. `{name}`: {_code(c['options'])}", "", c["what"], ""]
        out += [f"- {s}" for s in c["steps"]]
        if c["requirements"]:
            lines = ", ".join(str(r["line"]) for r in c["requirements"])
            out.append(f"- Lines {lines} of section 6 of `docs/SIM-GATE-DECISION.md` apply.")
        out.append("")
    out += [
        "Until the owner writes one of these into `docs/DECISIONS.md`, the first holds by "
        "default: nothing is changed.",
        "",
        "## Limits of this evidence",
        "",
    ]
    out += [f"- {line}" for line in doc["limits"]]
    return "\n".join(out) + "\n"


def check() -> list[str]:
    problems = []
    rec = json.loads(SOURCE.read_text())
    doc = build(rec, sha256(SOURCE))
    if rec["adopted"] is not None:
        problems.append("the source record says an option was adopted; this page assumes none")
    if not OUT.is_file() or OUT.read_text() != dump(doc):
        problems.append(f"{OUT.name} is not what the source record gives: run the script")
    if not PAGE.is_file() or PAGE.read_text() != page(doc):
        problems.append(f"{PAGE.name} is not the record's page: run the script")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="make both again and compare")
    args = ap.parse_args(argv)
    if args.check:
        problems = check()
        for p in problems:
            print(p)
        print("check: " + ("FAIL" if problems else "pass"))
        return 1 if problems else 0
    doc = build(json.loads(SOURCE.read_text()), sha256(SOURCE))
    OUT.write_text(dump(doc))
    PAGE.write_text(page(doc))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
