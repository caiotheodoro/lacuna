#!/usr/bin/env python3
"""Study 6's open decisions taken together: what a set of answers would bring.

    PYTHONPATH=src uv run python scripts/study6_whatif.py
    PYTHONPATH=src uv run python scripts/study6_whatif.py --check
    PYTHONPATH=src uv run python scripts/study6_whatif.py --set OD1=b --set OD3=c@150 --set OD4=a

**Not a registration and not an answer.** `scripts/study6_decisions.py` (D146) works out
what each option of each open decision brings, one decision at a time. This script reads
that script's tables and works out what options bring together. It answers no decision,
ranks no set of answers and holds none: `--set` prints to the terminal what a set of
answers the caller makes up would bring, and writes nothing. An answer is the owner's,
in `DECISIONS` of `scripts/study6_registration.py` under a dated entry.

It writes

- `artifacts/study6/what-if.json`, and
- `docs/STUDY6-WHAT-IF.md`, all of it generated from that file.

What is in them:

- `combinations`: every set of one option per decision, how many of them the exclusions
  of the matrix leave standing, which answers to OD3, OD4 and OD5 can stand together,
  and, for each set of the design's limits a set of answers can leave in the paper, how
  many sets of answers leave exactly those, with the least and the most work owed and
  sessions among them. The groups are in the order of their names. None is first.
- `family`: with more than one condition under a coverage criterion, the chance that at
  least one passes at a true coverage equal to the bar. Conditions share no session and
  no run in study 6's design, so the product is the design's and not an assumption
  about runs within a condition.
- `bunching`: `set_aside` of the matrix assumes each run is set aside independently and
  says bunched losses reach the 'underpowered' gate more often. This says how much more
  often, for a chain in which a run set aside makes the next more likely to be, at the
  same rate overall; and where study 5's `s1` sat on that scale, read post hoc.
- `shown`: one set of answers made up by a rule (the first option of every decision),
  to show what `--set` prints. It is not a proposal, and its options cannot stand together.

Every chance is arithmetic on a rate nobody knows. What is read from study 5 is read
after its results were known: post hoc, exploratory, no criterion.

`--check` recomputes both files and fails if a committed one differs.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import itertools
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_growth_policy as egp  # noqa: E402
import study5_lib as lib  # noqa: E402
import study6_decisions as dm  # noqa: E402
import study6_design as sd  # noqa: E402
import study6_registration as sr  # noqa: E402
import study6_runs as s6  # noqa: E402

OUT = ROOT / "artifacts" / "study6" / "what-if.json"
DOC = ROOT / "docs" / "STUDY6-WHAT-IF.md"
NOTE = (
    "What sets of answers to study 6's open owner decisions would bring, for a study that "
    "is not registered and has no run (docs/DRAFT-PREREG-STUDY6.md, docs/DECISIONS.md D136, "
    "D146, D160). No decision is answered here, no set of answers is ranked and none is "
    "held. Every figure is a function of committed files; none is a measurement of study 6 "
    "and none is a prediction. What is read from study 5 is read post hoc."
)

# OD3 (c) names two counts in the draft; `--set OD3=c@150` picks one for the sessions.
OD3_PLAN = {"a": "a", "b": "b", "c@150": "c at 150", "c@300": "c at 300"}
# Options whose sessions and spend `scenarios` of the matrix does not price. Which they
# are is read from the matrix's own sentences; the sentence is quoted, not rewritten.
UNPRICED = (("OD6", "b"), ("OD7", "b"), ("OD8", "b"), ("OD8", "c"), ("OD11", "c"))
# The persistence grid of `bunching`: the chance a run is set aside given the one before
# it was. None is a proposal or an expectation.
PERSISTENCE = (0.25, 0.5, 0.75)
BUNCH_RATES = (0.02, 0.05)


def _num(od: str) -> int:
    return int(od[2:])


def _letter(od: str, option: str) -> str:
    return option.split("@")[0] if od == "OD3" else option


def parse(pairs: list[str]) -> dict[str, str]:
    """`OD1=b` and the like, to decision -> option. Fails on a name or an option the
    draft does not have."""
    out: dict[str, str] = {}
    for pair in pairs:
        m = re.fullmatch(r"(OD\d+)=([a-z](?:@\d+)?)", pair.strip())
        if not m:
            raise ValueError(f"{pair!r}: write a decision and an option, as OD1=b")
        od, option = m.groups()
        if od not in dm.OD:
            raise ValueError(f"{od}: the draft has no such decision")
        if od in out:
            raise ValueError(f"{od}: given twice")
        if "@" in option and (od != "OD3" or option not in OD3_PLAN):
            raise ValueError(f"{pair!r}: a count is written only as OD3=c@150 or OD3=c@300")
        if _letter(od, option) not in dm.CONSEQUENCES[od]:
            raise ValueError(f"{od} has no option ({option})")
        out[od] = option
    return dict(sorted(out.items(), key=lambda kv: _num(kv[0])))


@functools.cache
def _rows() -> list[dict]:
    return dm.scenarios()["rows"]


@functools.cache
def _layers() -> list:
    return dm.order()["layers"]


@functools.cache
def _items() -> list[dict]:
    """The freeze checklist's items. Only what each waits for is read, so the checks of
    `pilot_only` are not run again for it."""
    draft = sr.load_record()
    return dm.freeze_checklist(draft, {"run_here": []})["items"]


def what_if(answers: dict[str, str]) -> dict:
    """What a made-up set of answers (decision -> option) would bring, from the matrix's
    tables. The set may be partial. Nothing is stored."""
    letters = {od: _letter(od, o) for od, o in answers.items()}
    chosen = {od: dm.CONSEQUENCES[od][x] for od, x in letters.items()}
    still_open = [od for od in sorted(dm.OD, key=_num) if od not in answers]

    limits = {}
    for limit in dm.LIMITS:
        by = [f"{od} ({letters[od]})" for od, o in chosen.items() if limit in o.get("leaves", [])]
        could = [
            od
            for od in still_open
            if any(limit in o.get("leaves", []) for o in dm.CONSEQUENCES[od].values())
        ]
        limits[limit] = {
            "reading": "left standing"
            if by
            else ("rests on a decision not in the set" if could else "not left by any answer"),
            "left_by": by,
            "could_be_left_by": could,
        }

    touched = sorted({p for o in chosen.values() for p in o.get("touches", [])})
    rows = []
    if "OD1" in answers and "OD3" in answers:
        plans = (
            [OD3_PLAN[answers["OD3"]]]
            if answers["OD3"] in OD3_PLAN
            else [v for k, v in OD3_PLAN.items() if k.startswith("c@")]
        )
        rows = [r for r in _rows() if r["OD1"] == letters["OD1"] and r["OD3"] in plans]

    kept = None
    if "OD3" in answers:
        counts = s6.parse_counts(dm.OD3_PLANS["a" if letters["OD3"] == "a" else "b"])
        kept = {c: n for c, (n, _) in counts.items()}
    h2h = None if "OD9" not in answers else letters["OD9"] in ("a", "b")
    slots = None
    if kept is not None:
        slots = {
            "without_a_head_to_head": dm.prediction_slots(kept, False),
            "with_a_head_to_head": dm.prediction_slots(kept, True),
            "head_to_head_in_the_set": h2h,
        }

    nxt: list[str] = []
    for layer in _layers():
        nxt = sorted({od for group in layer for od in group if od in still_open}, key=_num)
        if nxt:
            break

    # An item waits if it is the answer to a decision not in the set, or rests on one.
    waiting = [
        i["id"]
        for i in _items()
        if any(od in still_open for od in i["waits_for"])
        or (i["step"] == "1 answers" and i["what"].split("-")[0] in still_open)
    ]

    return {
        "note": "A set of answers made up by whoever asked. Not an answer, not stored.",
        "set": {dm.OD[od]: o for od, o in answers.items()},
        "not_in_the_set": [dm.OD[od] for od in still_open],
        "cannot_stand_together": dm.conflicts(letters),
        "limits": limits,
        "r1_differs_from_s1_in": sorted({x for o in chosen.values() for x in o.get("r1", [])}),
        "files_it_would_change": {p: dm.held(p) for p in touched},
        "adds_to_the_work_owed": [
            {"by": f"{od} ({letters[od]})", "what": w}
            for od, o in chosen.items()
            for w in o.get("owes", [])
        ],
        "sessions_and_spend": rows,
        "not_priced_by_scenarios": [
            {"by": f"{od} ({x})", "the_matrix_says": dm.CONSEQUENCES[od][x]["follows"]}
            for od, x in UNPRICED
            if letters.get(od) == x
        ],
        "prediction_slots": slots,
        "answers_that_add_a_prediction_of_their_own": [
            f"{od} ({letters[od]})"
            for od, o in chosen.items()
            if any("prediction" in w for w in o.get("owes", []))
        ],
        "the_order_gives_next": [dm.OD[od] for od in nxt],
        "freeze_items_waiting_for_a_decision_not_in_the_set": waiting,
    }


# Every set of answers ---------------------------------------------------------------


def combinations() -> dict:
    ods = sorted(dm.OD, key=_num)
    total = math.prod(len(dm.CONSEQUENCES[od]) for od in ods)
    # Only decisions with an exclusion or a limit bear on which sets stand and what
    # they leave; the others multiply the count and add to the work owed.
    bearing = [
        od
        for od in ods
        if any("excludes" in o or o.get("leaves") for o in dm.CONSEQUENCES[od].values())
    ]
    rest = [od for od in ods if od not in bearing]
    rest_sets = math.prod(len(dm.CONSEQUENCES[od]) for od in rest)

    def owed(od: str, x: str) -> int:
        return len(dm.CONSEQUENCES[od][x].get("owes", []))

    rest_owed = (
        sum(min(owed(od, x) for x in dm.CONSEQUENCES[od]) for od in rest),
        sum(max(owed(od, x) for x in dm.CONSEQUENCES[od]) for od in rest),
    )
    by_plan: dict[str, list[int]] = {}
    for r in _rows():
        by_plan.setdefault(r["OD3"][0], []).append(r["sessions"])
    unpriced = set(UNPRICED)
    rest_priced = all(any((od, x) not in unpriced for x in dm.CONSEQUENCES[od]) for od in rest)

    standing = 0
    groups: dict[tuple[str, ...], dict] = {}
    for letters in itertools.product(*(sorted(dm.CONSEQUENCES[od]) for od in bearing)):
        answers = dict(zip(bearing, letters, strict=True))
        if dm.conflicts(answers):
            continue
        standing += rest_sets
        left = tuple(
            sorted(
                {x for od, o in answers.items() for x in dm.CONSEQUENCES[od][o].get("leaves", [])}
            )
        )
        n = sum(owed(od, o) for od, o in answers.items())
        g = groups.setdefault(
            left, {"sets": 0, "owed": [], "sessions": [], "all_priced": 0, "od3": set()}
        )
        g["sets"] += rest_sets
        g["owed"] += [n + rest_owed[0], n + rest_owed[1]]
        g["sessions"] += by_plan[answers["OD3"]]
        g["od3"].add(answers["OD3"])
        if not any((od, o) in unpriced for od, o in answers.items()):
            g["all_priced"] += 1

    triples = [
        {"OD3": a, "OD4": b, "OD5": c, "stand_together": not dm.conflicts(t)}
        for a in sorted(dm.CONSEQUENCES["OD3"])
        for b in sorted(dm.CONSEQUENCES["OD4"])
        for c in sorted(dm.CONSEQUENCES["OD5"])
        for t in ({"OD3": a, "OD4": b, "OD5": c},)
    ]
    return {
        "what": "Every set of one option per decision, counted by option letter (OD3 (c) "
        "once, whatever its count). 'Stand' means no option in the set excludes another "
        "(`conflicts` of scripts/study6_decisions.py). The groups are the sets of limits a "
        "set of answers can leave standing, in the order of their names; the work owed is "
        "counted in items of the matrix's 'adds to the work owed', which are not of one "
        "size, and the sessions are those of the draft's plans at the three sizes of run. "
        "A group whose every set holds an option `scenarios` does not price has more "
        "sessions than are counted here. Nothing here says which set is better.",
        "decisions": len(ods),
        "sets": total,
        "sets_that_stand": standing,
        "sets_excluded": total - standing,
        "decisions_that_bear_on_it": bearing,
        "od3_od4_od5": triples,
        "by_limits_left": [
            {
                "limits_left_standing": list(left),
                "sets": g["sets"],
                "od3_options_in_it": sorted(g["od3"]),
                "work_owed_items_least": min(g["owed"]),
                "work_owed_items_most": max(g["owed"]),
                "sessions_least": min(g["sessions"]),
                "sessions_most": max(g["sessions"]),
                "some_set_in_it_is_priced_whole_by_scenarios": g["all_priced"] > 0 and rest_priced,
            }
            for left, g in sorted(groups.items())
        ],
    }


# More than one criterion ------------------------------------------------------------


def family() -> dict:
    rows = []
    for od3, counts in dm.OD3_PLANS.items():
        kept = {c: n for c, (n, _) in s6.parse_counts(counts).items() if c != "r0"}
        alone = {
            c: sd.tail(sr.reading_bounds(n, lib.COVERAGE_FLOOR)[0], n, lib.COVERAGE_FLOOR)
            for c, n in kept.items()
        }
        rows.append(
            {
                "OD3": od3,
                "conditions_under_a_coverage_criterion": sorted(kept),
                "chance_of_pass_at_the_bar_each": {c: round(v, 4) for c, v in alone.items()},
                "chance_at_least_one_passes_at_the_bar": round(
                    1 - math.prod(1 - v for v in alone.values()), 4
                ),
            }
        )
    return {
        "what": "If every condition kept besides the control carries P1's coverage clause "
        "(OD3 lets a condition carry 'no criterion' instead): the chance that at least one "
        "passes when every true coverage equals the bar. Conditions share no session and "
        "no run by design, so their counts multiply; within a condition runs are taken as "
        "independent, as everywhere in the matrix. The draft registers no correction for "
        "several criteria, and none is proposed here.",
        "bar": lib.COVERAGE_FLOOR,
        "rows": rows,
    }


# Runs set aside in bunches ----------------------------------------------------------


def chain_underpowered(n: int, q: float, stay: float) -> float:
    """The chance that more than a tenth of `n` planned runs are set aside, when a run is
    set aside with chance `stay` if the one before it was and the rate overall is `q`
    (a two-state chain started at its long-run rate). `stay == q` is independence."""
    least = math.ceil(sr.LEFT_SHARE * n)
    enter = q * (1 - stay) / (1 - q)
    if not 0 <= enter <= 1:
        raise ValueError("no chain has this rate and this persistence")
    # state[j][s]: chance of j set aside so far, the last run being kept (0) or aside (1)
    state = [[0.0, 0.0] for _ in range(n + 1)]
    state[0][0], state[1][1] = 1 - q, q
    for i in range(1, n):
        new = [[0.0, 0.0] for _ in range(n + 1)]
        for j in range(i + 1):
            kept, aside = state[j]
            if kept:
                new[j][0] += kept * (1 - enter)
                new[j + 1][1] += kept * enter
            if aside:
                new[j][0] += aside * (1 - stay)
                new[j + 1][1] += aside * stay
        state = new
    return math.fsum(sum(state[j]) for j in range(n - least + 1, n + 1))


def bunching() -> dict:
    confirm = json.loads(sr.CONFIRM.read_text())
    seen = {}
    for c, planned in confirm["planned_by_condition"].items():
        aside = sorted(
            int(r["run"].rsplit("-", 1)[1])
            for r in confirm["runs_set_aside"]
            if r["condition"] == c
        )
        if any(i >= planned for i in aside):
            raise ValueError(f"{c}: a run set aside is numbered past the plan")
        after = [i for i in aside if i + 1 < planned]
        both = [i for i in after if i + 1 in aside]
        longest = run = 0
        for i in range(planned):
            run = run + 1 if i in aside else 0
            longest = max(longest, run)
        seen[c] = {
            "planned": planned,
            "set_aside": len(aside),
            "rate": round(len(aside) / planned, 4),
            "set_aside_with_a_next_run": len(after),
            "of_them_next_also_set_aside": len(both),
            "share_next_also_set_aside": round(len(both) / len(after), 4) if after else None,
            "longest_unbroken": longest,
            "first_and_last_number": [aside[0], aside[-1]] if aside else None,
        }
    s1 = seen["s1"]
    s1_rate = s1["set_aside"] / s1["planned"]
    s1_stay = s1["of_them_next_also_set_aside"] / s1["set_aside_with_a_next_run"]
    rows = []
    for n in dm.SET_ASIDE_PLANNED:
        for q in sorted({*BUNCH_RATES, s1_rate}):
            stays = sorted({q, s1_stay, *PERSISTENCE})
            rows.append(
                {
                    "planned": n,
                    "rate_set_aside": round(q, 4),
                    "is_study5_s1_rate": q == s1_rate,
                    "may_be_set_aside": n - math.ceil(sr.LEFT_SHARE * n),
                    "chance_underpowered_by_persistence": [
                        {
                            "persistence": round(stay, 4),
                            "is": "independence"
                            if stay == q
                            else ("study 5's `s1`" if stay == s1_stay else "grid"),
                            "chance": round(chain_underpowered(n, q, stay), 4),
                        }
                        for stay in stays
                    ],
                }
            )
    return {
        "what": "`set_aside` of the matrix sets each run aside independently. Here a run "
        "is set aside with a chance that depends on the run before it (persistence), the "
        "rate overall held the same; persistence equal to the rate is independence and "
        "gives `set_aside`'s figure. A chain of one step is the simplest bunching there "
        "is and not a model of a machine: study 5's late calls came in two kinds and one "
        "stretch (D92), which no chain fitted to one sequence describes. Read it as how "
        "far the independent figure can be from a bunched one, not as a forecast. Study "
        "6's rule on the machine (OD2, OD10) is meant to change the rate and the bunching "
        "both, and what it does to either is not known.",
        "study5_seen": seen,
        "study5_source": "artifacts/study5/confirm.json: planned_by_condition and "
        "runs_set_aside, by the number in each run's name. The sequence interleaved the "
        "conditions in proportion (scripts/study5_runs.py), so a condition's numbers are "
        "in the order its runs were made, with other conditions' runs between them. Post "
        "hoc, exploratory, no criterion; nothing about study 5's verdicts.",
        "rows": rows,
    }


# The file and the page --------------------------------------------------------------

INPUTS = (
    dm.DRAFT,
    sr.CONFIRM,
    *(
        ROOT / f
        for f in (
            "scripts/study6_whatif.py",
            "scripts/study6_decisions.py",
            "scripts/study6_registration.py",
            "scripts/study6_runs.py",
            "scripts/study6_design.py",
            "scripts/study5_lib.py",
        )
    ),
)


def build() -> dict:
    draft = sr.load_record()
    first = {od: sorted(dm.CONSEQUENCES[od])[0] for od in sorted(dm.OD, key=_num)}
    return {
        "note": NOTE,
        "status": "draft",
        "registered": False,
        "answers": {d["id"]: d["answer"] for d in draft["decisions"]},
        "inputs_sha256": {
            f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(INPUTS)
        },
        "combinations": combinations(),
        "family": family(),
        "bunching": bunching(),
        "shown": {
            "what": "What `--set` prints, for one set made up by a rule: the first option "
            "of every decision as the draft letters them. A rule, not a proposal: the set "
            "cannot stand, and the output says why.",
            "command": "scripts/study6_whatif.py "
            + " ".join(f"--set {od}={x}" for od, x in first.items()),
            "output": what_if(first),
        },
    }


def _yes(v: bool) -> str:
    return "yes" if v else "no"


def render_what_if(w: dict) -> list[str]:
    t = sr.table
    out = [
        f"_{w['note']}_",
        "",
        "Set: " + (", ".join(f"{k} ({v})" for k, v in w["set"].items()) or "empty") + ".",
        "",
        "Not in the set: " + (", ".join(w["not_in_the_set"]) or "none") + ".",
        "",
        "Cannot stand together: "
        + ("; ".join(w["cannot_stand_together"]) or "nothing in the set excludes anything in it")
        + ".",
        "",
        *t(
            ["limit", "what", "reading", "left by", "could be left by"],
            [
                [
                    k,
                    dm.LIMITS[k],
                    v["reading"],
                    ", ".join(v["left_by"]) or "none",
                    ", ".join(v["could_be_left_by"]) or "none",
                ]
                for k, v in w["limits"].items()
            ],
        ),
        "`r1` differs from study 5's `s1` in: "
        + ("; ".join(w["r1_differs_from_s1_in"]) or "nothing by these answers")
        + ".",
        "",
    ]
    if w["files_it_would_change"]:
        out += t(
            ["file it would change", "exists", "frozen path", "in a hash study 5 registered"],
            [
                [
                    f"`{p}`",
                    _yes(h["exists"]),
                    _yes(h["frozen_path"]),
                    _yes(h["in_a_hash_study5_registered"]),
                ]
                for p, h in w["files_it_would_change"].items()
            ],
        )
    else:
        out += ["Files it would change: none.", ""]
    if w["adds_to_the_work_owed"]:
        out += t(
            ["by", "adds to the work owed"],
            [[x["by"], x["what"]] for x in w["adds_to_the_work_owed"]],
        )
    else:
        out += ["Adds to the work owed: nothing.", ""]
    if w["sessions_and_spend"]:
        out += t(
            ["OD3", "sessions a run", "runs", "sessions", "usd at 1x", "usd at 2x", "usd at 3x"],
            [
                [
                    r["OD3"],
                    r["sessions_a_run"],
                    r["runs"],
                    r["sessions"],
                    *(r["usd_at_multiples_of_the_assumed_price"][m] for m in ("1", "2", "3")),
                ]
                for r in w["sessions_and_spend"]
            ],
        )
    else:
        out += ["Sessions and spend: need OD1 and OD3 in the set.", ""]
    for x in w["not_priced_by_scenarios"]:
        out += [f"Not priced by `scenarios`, {x['by']}: {x['the_matrix_says']}", ""]
    s = w["prediction_slots"]
    if s:
        h = s["head_to_head_in_the_set"]
        n = (
            f"{len(s['without_a_head_to_head'])} or {len(s['with_a_head_to_head'])} "
            "(OD9 not in the set)"
            if h is None
            else str(len(s["with_a_head_to_head" if h else "without_a_head_to_head"]))
        )
        out += [f"Predictions the text would carry (OD12): {n}.", ""]
    else:
        out += ["Predictions the text would carry (OD12): need OD3 in the set.", ""]
    if w["answers_that_add_a_prediction_of_their_own"]:
        out += [
            "Each of these adds a prediction of its own, beyond those: "
            + ", ".join(w["answers_that_add_a_prediction_of_their_own"])
            + ".",
            "",
        ]
    out += [
        "The order gives next: " + (", ".join(w["the_order_gives_next"]) or "nothing") + ".",
        "",
        "Freeze items waiting for a decision not in the set: "
        + (", ".join(w["freeze_items_waiting_for_a_decision_not_in_the_set"]) or "none")
        + ".",
        "",
    ]
    return out


def render(doc: dict) -> str:
    t = sr.table
    c, f, b = doc["combinations"], doc["family"], doc["bunching"]
    n_open = sum(v is None for v in doc["answers"].values())
    out = [
        "# Study 6: what sets of answers would bring",
        "",
        "<!-- generated by scripts/study6_whatif.py from artifacts/study6/what-if.json; "
        "not edited by hand -->",
        "",
        "Status: **draft. Not a registration, no decision answered, no set of answers "
        "ranked or held, nothing run.**",
        "`docs/STUDY6-DECISION-MATRIX.md` (D146) takes the decisions of "
        "`docs/DRAFT-PREREG-STUDY6.md` one at a time. This page takes them together (D160). "
        "Every figure is a function of committed files; none is a measurement of study 6 and "
        "none is a prediction. What is read from study 5 is read post hoc.",
        "",
        f"Open answers: {n_open} of {len(doc['answers'])}.",
        "",
        "## 1. Asking",
        "",
        "    PYTHONPATH=src uv run python scripts/study6_whatif.py --set OD1=b --set OD3=c@150",
        "",
        "prints what a set of answers would bring: what in it cannot stand together, the "
        "limits it leaves, the files it would change, the work it adds, the sessions and "
        "spend, the predictions the text would carry, what the order gives next, and the "
        "freeze items still waiting. The set may be partial. It is made up by whoever asks "
        "and is written nowhere; `--json` prints the same as JSON. OD3 (c) takes a count: "
        "`c@150` or `c@300`.",
        "",
        "## 2. Every set of answers",
        "",
        c["what"],
        "",
        f"Decisions: {c['decisions']}. Sets: {c['sets']}. Stand: {c['sets_that_stand']}. "
        f"Excluded: {c['sets_excluded']}. Decisions that bear on which stand and what they "
        f"leave: {', '.join(c['decisions_that_bear_on_it'])}.",
        "",
        "OD3, OD4 and OD5 together:",
        "",
    ]
    od4 = sorted({x["OD4"] for x in c["od3_od4_od5"]})
    od5 = sorted({x["OD5"] for x in c["od3_od4_od5"]})
    stand = {(x["OD3"], x["OD4"], x["OD5"]): x["stand_together"] for x in c["od3_od4_od5"]}
    out += t(
        ["OD3", "OD4", *(f"OD5 ({x})" for x in od5)],
        [
            [f"({a})", f"({b4})", *(("stand" if stand[a, b4, x] else "excluded") for x in od5)]
            for a in sorted({x["OD3"] for x in c["od3_od4_od5"]})
            for b4 in od4
        ],
    )
    out += t(
        [
            "limits left standing",
            "sets",
            "OD3",
            "work owed, items, least",
            "most",
            "sessions, least",
            "most",
            "some set priced whole",
        ],
        [
            [
                ", ".join(g["limits_left_standing"]) or "none",
                g["sets"],
                ", ".join(g["od3_options_in_it"]),
                g["work_owed_items_least"],
                g["work_owed_items_most"],
                g["sessions_least"],
                g["sessions_most"],
                _yes(g["some_set_in_it_is_priced_whole_by_scenarios"]),
            ]
            for g in c["by_limits_left"]
        ],
    )
    out += [
        "## 3. More than one criterion",
        "",
        f["what"],
        "",
        *t(
            ["OD3", "conditions", "chance of pass at the bar, each", "at least one"],
            [
                [
                    r["OD3"],
                    ", ".join(r["conditions_under_a_coverage_criterion"]),
                    ", ".join(f"{k} {v}" for k, v in r["chance_of_pass_at_the_bar_each"].items()),
                    r["chance_at_least_one_passes_at_the_bar"],
                ]
                for r in f["rows"]
            ],
        ),
        "## 4. Runs set aside in bunches",
        "",
        b["what"],
        "",
        "Study 5. " + b["study5_source"],
        "",
        *t(
            [
                "condition",
                "planned",
                "set aside",
                "rate",
                "with a next run",
                "next also set aside",
                "share",
                "longest unbroken",
                "first and last number",
            ],
            [
                [
                    f"`{k}`",
                    v["planned"],
                    v["set_aside"],
                    v["rate"],
                    v["set_aside_with_a_next_run"],
                    v["of_them_next_also_set_aside"],
                    v["share_next_also_set_aside"],
                    v["longest_unbroken"],
                    " to ".join(str(x) for x in v["first_and_last_number"])
                    if v["first_and_last_number"]
                    else None,
                ]
                for k, v in b["study5_seen"].items()
            ],
        ),
        "Chance 'underpowered' (more than a tenth of the planned runs set aside):",
        "",
        *t(
            ["planned", "rate set aside", "may be set aside", "persistence", "which", "chance"],
            [
                [
                    r["planned"],
                    str(r["rate_set_aside"])
                    + (" (study 5's `s1`)" if r["is_study5_s1_rate"] else ""),
                    r["may_be_set_aside"],
                    x["persistence"],
                    x["is"],
                    x["chance"],
                ]
                for r in b["rows"]
                for x in r["chance_underpowered_by_persistence"]
            ],
        ),
        "## 5. What `--set` prints",
        "",
        doc["shown"]["what"],
        "",
        "    " + doc["shown"]["command"],
        "",
        *render_what_if(doc["shown"]["output"]),
    ]
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--check",
        action="store_true",
        help="recompute; fail if a committed file differs; write nothing",
    )
    p.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="ODn=x",
        help="an option of a decision, made up by the caller; prints, writes nothing",
    )
    p.add_argument("--json", action="store_true", help="with --set, print JSON")
    a = p.parse_args()
    if a.set:
        if a.check:
            p.error("--set prints and --check compares; give one")
        try:
            w = what_if(parse(a.set))
        except ValueError as e:
            sys.exit(str(e))
        print(json.dumps(w, indent=1) if a.json else "\n".join(render_what_if(w)).rstrip("\n"))
        return
    doc = build()
    text = egp.dumps_compressed_ordered(doc)
    page = render(doc)
    if a.check:
        stale = [
            str(f.relative_to(ROOT))
            for f, want in ((OUT, text), (DOC, page))
            if not f.exists() or f.read_text() != want
        ]
        if stale:
            sys.exit("not what the committed inputs give: " + ", ".join(stale))
        print("the what-if file is what the committed inputs give")
        return
    sd.write_whole(OUT, text)
    sd.write_whole(DOC, page)
    print(f"wrote {OUT.relative_to(ROOT)} and {DOC.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
