#!/usr/bin/env python3
"""Study 6's open decisions as an instrument: what each option brings, and what a freeze needs.

    PYTHONPATH=src uv run python scripts/study6_decisions.py
    PYTHONPATH=src uv run python scripts/study6_decisions.py --check
    PYTHONPATH=src uv run python scripts/study6_decisions.py --order

**Not a registration and not an answer.** `docs/DRAFT-PREREG-STUDY6.md` (D136) lists
fourteen decisions that are the owner's, each open. This script answers none of them and
adds no suggestion to the drafter's. It works out, from committed files and the tree,
what follows from each option the draft words, and writes

- `artifacts/study6/decision-matrix.json`, and
- `docs/STUDY6-DECISION-MATRIX.md`, all of it generated from that file.

What is in them:

- `order`: which decisions an answer to another rests on, the layers that gives, and
  what an answer changed later reopens. An order the dependencies give, not a ruling.
- `consequences`: for every option of every decision, what it leaves `r1` as against
  study 5's `s1`, which of the design's five limits it leaves standing, which files it
  would change and whether study 5 holds them, what it adds to the work owed before a
  freeze, and which options of other decisions it cannot stand beside.
- `scenarios`: the size of a run crossed with the conditions kept: runs, sessions, spend
  at multiples of study 5's assumed price, the count a coverage criterion needs in each
  condition, and how many predictions the text would have to carry.
- `tradeoffs`: runs against the coverage a criterion can show (`frontier`), what a cap
  buys (`cap`), runs set aside (`set_aside`), the clause on unbounded intervals
  (`unbounded`), how a condition expected to fail reads (`failure`), how often separate
  relay outages overlap under `r2`'s seeds (`r2_overlap`), where one outage is best
  aimed for `r3` (`r3_aim`), and how long the rig is busy (`rig_time`).
- `freeze_checklist`: every step between this tree and a first run, each with what it
  waits for and its state read from the tree now.
- `pilot_only`: checks that need no paid call and no run of study 6. Those that are
  code alone are run here and their outcome is in the file; those that need the rig, a
  paid pilot pool or a second reader are listed as not run.

Every probability assumes independent runs and a true rate nobody knows; none is a
prediction. What is read from study 5 is read after its results were known.

`--check` recomputes both files and fails if a committed one differs. `--order` prints
the layers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_growth_policy as egp  # noqa: E402
import hygiene  # noqa: E402
import rig_run  # noqa: E402
import study5_lib as lib  # noqa: E402
import study5_runs as s5  # noqa: E402
import study6_design as sd  # noqa: E402
import study6_registration as sr  # noqa: E402
import study6_runs as s6  # noqa: E402

from lacuna.rig.manifest import sha256_file, tree_hash  # noqa: E402
from lacuna.rig.sessions import load, planned_end  # noqa: E402
from lacuna.rig.stress import plan as stress_plan  # noqa: E402

OUT = ROOT / "artifacts" / "study6" / "decision-matrix.json"
DOC = ROOT / "docs" / "STUDY6-DECISION-MATRIX.md"
DRAFT = ROOT / "artifacts" / "study6" / "registration-draft.json"
STUDY5_REGISTERED = ROOT / "artifacts" / "study5" / "registered.json"
NOTE = (
    "What each option of study 6's open owner decisions brings, for a study that is not "
    "registered and has no run (docs/DRAFT-PREREG-STUDY6.md, docs/DECISIONS.md D136, D146). "
    "No decision is answered here and no option is recommended. Every figure is a function "
    "of committed files; none is a measurement of study 6 and none is a prediction. Every "
    "chance assumes independent runs and a true rate that is not known."
)
OD = {name.split("-")[0]: name for name in s6.OWNER_DECISIONS}

# The design's five limits of study 5 (docs/DESIGN-STUDY6.md, "Why"), split where one
# decision bears on a part of the fifth.
LIMITS = {
    "L1": "runs share sessions",
    "L2": "runs set aside, bunched in time, explained only after the fact",
    "L3": "the relays fail together",
    "L4": "the assumption is not tested within a run",
    "L5a": "one layout",
    "L5b": "no adversary told the witnesses",
    "L5c": "studies 1 to 4 scored under simulated loss only",
}

# Sizes and rates the tables are drawn at. None is a proposal.
RUNS = (60, 100, 150, 200, 300, 400, 500)
POWER = (0.5, 0.8, 0.9)
MULTIPLES = (1, 2, 3, 5)
CAPS_USD = (50, 100, 150, 200, 300, 500)
SET_ASIDE_PLANNED = (150, 200, 300)
SET_ASIDE_RATES = (0.02, 0.05, 0.10, 0.15)
SET_ASIDE_COVERAGE = (0.95, 0.97)
UNBOUNDED_RUNS = (60, 150, 300)
UNBOUNDED_RATES = (0.01, 0.02, 0.03, 0.04)
FAILURE_RUNS = (60, 150, 300)
FAILURE_COVERAGE = (0.50, 0.60, 0.70, 0.80, 0.85, 0.90)
R2_RUNS = (60, 150, 300)
FIT_RUNS = 300  # r1's count in every option of OD3 as drafted
# OD3's options as the draft words them; (c) names two counts.
OD3_PLANS = {
    "a": "r0=60,r1=300,r2=0,r3=0",
    "b": "r0=60,r1=300,r2=60,r3=60",
    "c at 150": "r0=60,r1=300,r2=150,r3=150",
    "c at 300": "r0=60,r1=300,r2=300,r3=300",
}
OD1_SIZES = {"a": 24, "b": 12, "c": 8}


# Order ------------------------------------------------------------------------------
# `NEEDS[x]`: an answer to x rests on the answers to these, each for the reason beside
# it. `TOGETHER`: decisions whose answers are one choice seen from several sides.

NEEDS: dict[str, dict[str, str]] = {
    "OD1": {
        "OD7": "an adversary arm has its own sessions and spend, and the cap either covers "
        "them or says it does not",
        "OD11": "the price of a session is the price of these models at this provider",
    },
    "OD3": {
        "OD6": "a second layout comes with its own condition",
        "OD8": "the earlier episodes replayed under `r1` are runs the plan must count",
    },
    "OD9": {"OD3": "the number of `r1` runs fixes what the head-to-head can show"},
    "OD10": {
        "OD2": "the machine fixes whether a battery or a sleep can set a run aside, and the slack",
        "OD3": "the gates are applied per condition kept",
        "OD4": "`r2`'s outages need not overlap, so 'not exercised' reads differently on it",
    },
    "OD12": {
        k: "a prediction is written for each condition and criterion kept"
        for k in ("OD3", "OD4", "OD5", "OD6", "OD7", "OD8", "OD9", "OD10")
    },
    "OD13": {"OD11": "the deposit comes before the first paid call, and OD11 fixes when that is"},
    "OD14": {k: "the final text holds every answer" for k in OD if k != "OD14"},
}
TOGETHER = {
    ("OD1", "OD3", "OD4", "OD5"): "the cap of OD1 is on the sessions OD3's counts need at "
    "OD1's size of run; OD3 keeps `r2` and `r3` only as OD4 and OD5 define them, and OD4 "
    "and OD5 define a condition only if OD3 keeps it",
}


def order() -> dict:
    group = {k: g for g in TOGETHER for k in g}
    node = {k: group.get(k, (k,)) for k in OD}
    needs = {
        n: {node[d] for k in n for d in NEEDS.get(k, {}) if node[d] != n}
        for n in set(node.values())
    }
    layers, placed = [], set()
    while len(placed) < len(needs):
        ready = sorted(
            (n for n in needs if n not in placed and needs[n] <= placed),
            key=lambda n: int(n[0][2:]),
        )
        if not ready:
            raise ValueError("the decisions' dependencies are circular")
        layers.append(ready)
        placed |= set(ready)
    after: dict[str, set[str]] = {k: set() for k in OD}
    for k in OD:
        for d in NEEDS.get(k, {}):
            after[d].add(k)
        for other in group.get(k, ()):
            if other != k:
                after[k].add(other)
    reopens = {}
    for k in OD:
        seen, todo = set(), [k]
        while todo:
            for nxt in after[todo.pop()]:
                if nxt not in seen and nxt != k:
                    seen.add(nxt)
                    todo.append(nxt)
        reopens[k] = sorted(seen, key=lambda x: int(x[2:]))
    return {
        "what": "Which answers an answer rests on. The layers are an order in which no "
        "answer waits for a later one; the owner may answer in any order, and an answer "
        "changed later reopens the decisions listed for it.",
        "needs": {k: dict(v) for k, v in NEEDS.items()},
        "together": [{"decisions": list(g), "why": why} for g, why in TOGETHER.items()],
        "layers": [[list(n) for n in layer] for layer in layers],
        "a_change_reopens": reopens,
    }


# Consequences -----------------------------------------------------------------------
# For each option the draft words: `r1`, what `r1` is no longer study 5's `s1` in;
# `leaves`, the limits it leaves standing; `touches`, files it would change; `owes`,
# work it adds before a freeze beyond what every plan owes; `excludes`, options of other
# decisions it cannot stand beside; `follows`, the rest. Nothing here ranks an option.

CONSEQUENCES: dict[str, dict[str, dict]] = {
    "OD1": {
        "a": {
            "follows": "The dearest size in sessions (`scenarios`). `r1` differs from "
            "study 5's `s1` in the sharing alone, if OD2 and OD11 change nothing else. "
            "The cap and the rule for a price over it are still to write.",
        },
        "b": {
            "r1": ["the size of a run"],
            "owes": [
                "a scripted pilot at this size of run: what the gates and the "
                "interval do on a table of half the actions is not known"
            ],
            "follows": "Half the sessions for the same runs. A run's last call falls "
            "earlier, so `s1`'s restart can be drawn for after it and the run is then "
            "refused (`pilot_only`, V3). 'Not exercised' and 'underpowered' were set for "
            "runs of 24 sessions.",
        },
        "c": {
            "r1": ["the size of a run"],
            "owes": [
                "a scripted pilot at this size of run: what the gates and the "
                "interval do on a table of a third of the actions is not known"
            ],
            "follows": "A third of the sessions for the same runs. As (b), more so: more "
            "runs whose restart falls after their last call (V3), and fewer actions for "
            "both logs to lose in a run (`run_size` in the draft).",
        },
    },
    "OD2": {
        "a": {
            "follows": "The hardware of study 5, where runs were set aside for late "
            "calls (`set_aside`). A run on battery or across a sleep is set aside and "
            "never made again, so the machine's state can cost runs the plan does not "
            "get back. The slack and any rule on load are still to write.",
        },
        "b": {
            "r1": ["the machine"],
            "leaves": [],
            "touches": ["scripts/study6_runs.py"],
            "owes": [
                "the machine's rule rewritten for a machine with no power source to "
                "read, with its tests, and a scripted pilot on that machine"
            ],
            "follows": "`start_problems` refuses a machine whose power source cannot be "
            "read (V5), so `--go` starts nothing there until the rule is rewritten. "
            "Whether late calls bunch on such a machine is not known: study 5's were "
            "read against a laptop's power log.",
        },
    },
    "OD3": {
        "a": {
            "leaves": ["L3", "L4"],
            "excludes": {"OD4": ["a", "b"], "OD5": ["a", "b"]},
            "follows": "Q4 and Q5 are not asked. Nothing is owed for `r2` or `r3`. The "
            "fewest sessions of any option (`scenarios`).",
        },
        "b": {
            "excludes": {"OD4": ["c"], "OD5": ["c", "d"]},
            "owes": ["a schedule, tests and a scripted pilot for each of `r2` and `r3`"],
            "follows": "At 60 runs a coverage criterion passes at 59 covered or more "
            "(`scenarios`), and study 5's rule calls a condition underpowered under nine "
            "tenths of its runs. Each condition carries a criterion or the words 'no "
            "criterion'.",
        },
        "c": {
            "excludes": {"OD4": ["c"], "OD5": ["c", "d"]},
            "owes": ["a schedule, tests and a scripted pilot for each of `r2` and `r3`"],
            "follows": "The most sessions (`scenarios`). What a criterion can show at 150 "
            "and at 300 runs is in `frontier`; how a condition expected to fail reads is "
            "in `failure`.",
        },
    },
    "OD4": {
        "a": {
            "touches": ["scripts/study6_runs.py"],
            "owes": ["`DRIVER['r2']` set, and a gate for runs whose outages do not overlap"],
            "follows": "The schedule exists in the driver, so no file under `src/` "
            "changes. The outages start 8 to 40 s in; how often they miss each other "
            "under `r2`'s seeds is in `r2_overlap`.",
        },
        "b": {
            "touches": ["src/lacuna/rig/stress.py", "scripts/study6_runs.py"],
            "owes": [
                "a new schedule in the driver with tests, `DRIVER['r2']` set, and a "
                "gate for runs whose outages do not overlap"
            ],
            "follows": "A new schedule changes the source every run's manifest hashes "
            "(`files`). The outages start 8 to 70 s in and miss each other more often "
            "(`r2_overlap`).",
        },
        "c": {
            "leaves": ["L3"],
            "excludes": {"OD3": ["b", "c"]},
            "follows": "Q4 is not asked and the limit stays in the paper.",
        },
    },
    "OD5": {
        "a": {
            "touches": ["src/lacuna/rig/stress.py", "scripts/study6_runs.py"],
            "owes": [
                "a schedule for an outage from the run's start, a stagger per "
                "condition in the sequence, tests, and what a pass would mean"
            ],
            "follows": "`r3`'s runs are not `r1`'s with another outage: the stagger is "
            "gone, so sessions overlap fully and a run is over in a third of the time "
            "(`r3_aim`). A difference from `r1` then has two causes.",
        },
        "b": {
            "touches": ["src/lacuna/rig/stress.py", "scripts/study6_runs.py"],
            "owes": [
                "a schedule for an outage from the run's start, tests, and what a pass would mean"
            ],
            "follows": "The run is `r1`'s. The aim is weaker: under the stagger only a "
            "run's first seconds hold mostly early actions (`r3_aim`).",
        },
        "c": {
            "leaves": ["L4"],
            "excludes": {"OD3": ["b", "c"]},
            "follows": "Q5 is not asked and the limit stays in the paper.",
        },
        "d": {
            "leaves": ["L4"],
            "touches": ["rig/compose.yaml"],
            "excludes": {"OD3": ["b", "c"]},
            "follows": "Not in this study: `rig/` is frozen (`files`), so a loss aimed "
            "at a session is a new rig under a new registration.",
        },
    },
    "OD6": {
        "a": {"leaves": ["L5a"], "follows": "One layout; the planes are summed as in study 5."},
        "b": {
            "touches": ["rig/compose-second.yaml"],
            "owes": [
                "a second compose file, its pilot, a condition, a criterion and a "
                "prediction; a place for the file that the frozen check accepts"
            ],
            "follows": "A file added under `rig/` is a finding of the frozen check as it "
            "stands (`files`): the second layout needs another directory or a decision "
            "entry that records the addition.",
        },
    },
    "OD7": {
        "a": {"leaves": ["L5b"], "follows": "No adversary; the limit stays in the paper."},
        "b": {
            "owes": ["an arm with live agents: its sessions, cap, criterion, prediction and pilot"],
            "follows": "Live agents are paid by the run and not by the recorded session, "
            "so nothing in `scenarios` prices it and no figure in this tree does. The "
            "ledger and the disjoint sessions are for replay and do not carry over.",
        },
    },
    "OD8": {
        "a": {"leaves": ["L5c"], "follows": "Studies 1 to 4 keep simulated loss only."},
        "b": {
            "owes": ["a rehearsal showing that one earlier episode replays through the rig"],
            "follows": "Whether those episodes replay at all is not checked: another "
            "format, another environment. Reported with no criterion.",
        },
        "c": {
            "owes": [
                "a rehearsal showing that one earlier episode replays through the "
                "rig; a criterion and a prediction"
            ],
            "follows": "As (b), with a criterion written before anything is known about "
            "whether the episodes replay.",
        },
    },
    "OD9": {
        "a": {
            "owes": ["the head-to-head in the analysis script, with tests"],
            "follows": "One test on the runs only one interval covers. What it can show "
            "at 150 and 300 runs is `head_to_head` in the draft. A wider interval can "
            "win it by being wider.",
        },
        "b": {
            "owes": [
                "the head-to-head in the analysis script, with tests; a definition "
                "of width that holds for an unbounded interval"
            ],
            "follows": "Two clauses, so two ways to read 'not shown'. An unbounded "
            "interval has no finite width, and the clause must say what it counts as.",
        },
        "c": {
            "follows": "Q3 stays a description, as in study 5; nothing is owed.",
        },
    },
    "OD10": {
        "a": {
            "follows": "The thresholds are the constants of `scripts/study5_lib.py` "
            "(`gates`). How often 'underpowered' is reached if runs are set aside at a "
            "given rate is in `set_aside`.",
        },
        "b": {
            "owes": [
                "each threshold as a number in the text, and the analysis script "
                "reading those and not study 5's defaults"
            ],
            "follows": "A threshold that is not study 5's is one more difference between "
            "`r1` and `s1` in how the result is read.",
        },
    },
    "OD11": {
        "a": {
            "follows": "Two steps: the tag before any paid call, then the pools, their "
            "hashes and the sample run in `registered.json`. The second step adds hashes "
            "and no text. What the provider serves under the same model strings cannot "
            "be checked.",
        },
        "b": {
            "follows": "One tag for text and hashes. Paid calls precede the freeze, which "
            "D74 asks not to happen; the text would say so as a departure.",
        },
        "c": {
            "r1": ["the models or the provider"],
            "owes": [
                "a paid pilot pool at the new price; a scripted pilot does not show "
                "what other models record"
            ],
            "follows": "Study 5's assumed price says nothing about the spend, and "
            "`scenarios` does not apply as priced.",
        },
    },
    "OD12": {
        "a": {
            "follows": "The text needs one prediction for each slot the other answers "
            "open (`scenarios`, 'predictions'). The owner has seen study 5's verdict, "
            "and the text says so.",
        },
    },
    "OD13": {
        "a": {"follows": "A timestamp outside GitHub, from the owner's account."},
        "b": {"follows": "A timestamp and a DOI outside GitHub, from the owner's account."},
        "c": {"follows": "A departure from D74, said in the text, as in study 5 (D90)."},
    },
    "OD14": {
        "a": {"follows": "The signature is the owner's act."},
        "b": {
            "follows": "The gate reads that a tag is signed, not by whom (D136): the "
            "decision entry is then the only record that the owner read the text.",
        },
    },
}


def held(path: str) -> dict:
    """What holds a path today: the frozen check, or a hash study 5 registered."""
    frozen = hygiene._matches(path, hygiene.FROZEN_CLOSED)
    return {
        "exists": (ROOT / path).exists(),
        "frozen_path": frozen,
        "in_a_hash_study5_registered": path.startswith("src/")
        or path in ("scripts/rig_run.py", "uv.lock"),
    }


def files() -> dict:
    reg = json.loads(STUDY5_REGISTERED.read_text())
    now = {
        "source_sha256": tree_hash(ROOT, rig_run.source_files()),
        "driver_sha256": sha256_file(ROOT / "scripts" / "rig_run.py"),
        "lock_sha256": sha256_file(ROOT / "uv.lock"),
    }
    touched = sorted(
        {p for od in CONSEQUENCES.values() for o in od.values() for p in o.get("touches", [])}
    )
    return {
        "what": "The files some option would change. 'Frozen path': the frozen check "
        "(`scripts/hygiene.py`) fails on a change to it, or on a file added beside it. "
        "'In a hash study 5 registered': every run's manifest hashes it; study 6 "
        "registers its own hashes, so a change is not a breach, and study 5's runs are "
        "held to the commit they were made at. A path that does not exist is a name made "
        "up here for a file the option would add.",
        "by_path": {p: held(p) for p in touched},
        "study5_registered_hashes_in_this_tree": {
            k: "the same" if now[k] == reg[k] else "not the same" for k in now
        },
    }


def consequences(draft: dict) -> list[dict]:
    out = []
    for d in draft["decisions"]:
        short = d["id"].split("-")[0]
        mine = CONSEQUENCES[short]
        if set(mine) != set(d["options"]):
            raise ValueError(f"{d['id']}: the matrix and the draft do not list the same options")
        out.append(
            {
                "id": d["id"],
                "question": d["question"],
                "answer": None,
                "options": {
                    k: {
                        "as_drafted": d["options"][k],
                        "r1_differs_from_s1_in": o.get("r1", []),
                        "limits_left_standing": o.get("leaves", []),
                        "files_it_would_change": o.get("touches", []),
                        "adds_to_the_work_owed": o.get("owes", []),
                        "cannot_stand_beside": {
                            OD[other]: opts for other, opts in o.get("excludes", {}).items()
                        },
                        "what_follows": o["follows"],
                    }
                    for k, o in mine.items()
                },
            }
        )
    return out


def _mutual() -> None:
    """An exclusion holds both ways: written on one side, it is read on the other."""
    for od, options in CONSEQUENCES.items():
        for letter, o in options.items():
            for other, letters in o.get("excludes", {}).items():
                for x in letters:
                    back = CONSEQUENCES[other][x].setdefault("excludes", {}).setdefault(od, [])
                    if letter not in back:
                        back.append(letter)
    for options in CONSEQUENCES.values():
        for o in options.values():
            if "excludes" in o:
                o["excludes"] = {k: sorted(v) for k, v in sorted(o["excludes"].items())}


_mutual()


def conflicts(answers: dict[str, str]) -> list[str]:
    """Why a set of answers (decision -> option letter) cannot stand together. For the
    tests and for whoever checks a set of answers; nothing here holds one."""
    out = []
    for od, letter in answers.items():
        for other, letters in CONSEQUENCES[od][letter].get("excludes", {}).items():
            if answers.get(other) in letters:
                out.append(
                    f"{OD[od]} ({letter}) cannot stand beside {OD[other]} ({answers[other]})"
                )
    return sorted(out)


# Arithmetic -------------------------------------------------------------------------


def chance_at_least(k: int | None, n: int, p: float) -> float:
    return 0.0 if k is None else sd.tail(k, n, p)


def coverage_for(n: int, k: int, power: float) -> float:
    """The least true coverage, to four places, at which `k` of `n` or more is reached
    with chance `power`."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if sd.tail(k, n, mid) >= power else (mid, hi)
    return math.ceil(hi * 1e4 - 1e-9) / 1e4


def price() -> float:
    cost = sd.sessions_and_cost()["study5_pools"]
    return cost["spent_usd"] / cost["sessions_recorded"]


def gates() -> dict:
    return {
        "source": "scripts/study5_lib.py, and LEFT_SHARE of scripts/study6_registration.py",
        "coverage_floor": lib.COVERAGE_FLOOR,
        "unbounded_max": lib.UNBOUNDED_MAX,
        "win_rate_floor": lib.WIN_RATE_FLOOR,
        "exercised_min": lib.EXERCISED_MIN,
        "telemetry_loss_min": lib.TELEMETRY_LOSS_MIN,
        "left_share": sr.LEFT_SHARE,
        "sleep_slack_s_placeholder": s6.SLEEP_SLACK_S,
    }


def prediction_slots(kept: dict[str, int], head_to_head: bool) -> list[str]:
    """The slots OD12 lists, for the conditions kept: one prediction each."""
    out = ["r1: the gates", "r1: P1, coverage", "r1: P1, unbounded intervals"]
    out += [f"r1: P2 against {b}" for b in lib.BASELINES]
    if head_to_head:
        out.append("r1: the head-to-head")
    out += [f"{c}: its criterion, or what is expected with none" for c in ("r2", "r3") if c in kept]
    if "r0" in kept:
        out.append("r0: the control")
    return out


def scenarios() -> dict:
    usd = price()
    rows = []
    for od3, counts in OD3_PLANS.items():
        chosen = s6.parse_counts(counts)
        kept = {c: n for c, (n, _) in chosen.items()}
        plan_runs = s6.runs(chosen)
        for od1, per_run in OD1_SIZES.items():
            sessions = sum(s6.needs(plan_runs, per_run).values())
            rows.append(
                {
                    "OD1": od1,
                    "OD3": od3,
                    "sessions_a_run": per_run,
                    "runs_by_condition": kept,
                    "runs": len(plan_runs),
                    "sessions": sessions,
                    "sessions_a_pool": max(s6.needs(plan_runs, per_run).values()),
                    "usd_at_multiples_of_the_assumed_price": {
                        str(m): round(sessions * usd * m, 2) for m in MULTIPLES
                    },
                    "coverage_passes_at_or_above": {
                        c: sr.reading_bounds(n, lib.COVERAGE_FLOOR)[0]
                        for c, n in kept.items()
                        if c != "r0"
                    },
                    "underpowered_below": {
                        c: math.ceil(sr.LEFT_SHARE * n) for c, n in kept.items()
                    },
                    "r1_differs_from_s1_in": CONSEQUENCES["OD1"][od1].get("r1", []),
                    "predictions_with_a_head_to_head": len(prediction_slots(kept, True)),
                    "predictions_without": len(prediction_slots(kept, False)),
                }
            )
    return {
        "what": "OD1's size of run crossed with OD3's conditions as the draft words them. "
        "The price is study 5's assumed one (D89: not one the provider charged), so the "
        "spend is given at multiples of it. Every option of OD3 as drafted has 300 runs "
        "of `r1` and 60 of `r0`; other counts are in `frontier`.",
        "usd_a_session_assumed": round(usd, 4),
        "prediction_slots": {
            "with every condition and a head-to-head": prediction_slots(
                {"r0": 1, "r1": 1, "r2": 1, "r3": 1}, True
            ),
            "source": "OD12 as drafted: the gates, P1 and its unbounded clause on r1, P2 "
            "against each baseline, the head-to-head, r2, r3, and the control",
        },
        "rows": rows,
    }


def frontier() -> dict:
    usd = price()
    rows = []
    for n in RUNS:
        k, missed = sr.reading_bounds(n, lib.COVERAGE_FLOOR)
        rows.append(
            {
                "runs": n,
                "pass_at_or_above": k,
                "may_miss": n - k,
                "true_coverage_for_a_chance_of_pass_of": {
                    f"{w:g}": coverage_for(n, k, w) for w in POWER
                },
                "chance_of_pass_at_the_bar": round(sd.tail(k, n, lib.COVERAGE_FLOOR), 4),
                "sessions_by_size_of_run": {str(s): n * s for s in OD1_SIZES.values()},
                "usd_by_size_of_run_assumed_price": {
                    str(s): round(n * s * usd, 2) for s in OD1_SIZES.values()
                },
            }
        )
    return {
        "what": "For one condition of n runs: the count P1's coverage clause needs, the "
        "true coverage at which that count is reached with a given chance if runs are "
        "independent, and what the runs cost in sessions. The chance at a true coverage "
        "equal to the bar is the clause's false-pass rate. The size of a run is not in "
        "the chance: whether an interval covers as often on a smaller run is not known.",
        "bar": lib.COVERAGE_FLOOR,
        "rows": rows,
    }


def cap() -> dict:
    usd = price()
    rows = []
    for c in CAPS_USD:
        for m in MULTIPLES[:3]:
            sessions = math.floor(c / (usd * m) + 1e-9)
            rows.append(
                {
                    "cap_usd": c,
                    "multiple_of_the_assumed_price": m,
                    "sessions": sessions,
                    "runs_by_size_of_run": {str(s): sessions // s for s in OD1_SIZES.values()},
                }
            )
    return {
        "what": "What a cap buys: sessions, and runs of each size over every condition "
        "together. The caps are a grid, not proposals; the pilot pool that measures the "
        "price is paid from the same cap and is not taken off here.",
        "rows": rows,
    }


def set_aside() -> dict:
    confirm = json.loads(sr.CONFIRM.read_text())
    seen = {
        c: {
            "planned": confirm["planned_by_condition"][c],
            "passing_integrity": g["gates"]["runs_passing_integrity"],
            "set_aside": confirm["planned_by_condition"][c] - g["gates"]["runs_passing_integrity"],
        }
        for c, g in confirm["by_condition"].items()
    }
    s1_rate = seen["s1"]["set_aside"] / seen["s1"]["planned"]
    rates = sorted({*SET_ASIDE_RATES, s1_rate})
    rows = []
    for n in SET_ASIDE_PLANNED:
        least = math.ceil(sr.LEFT_SHARE * n)
        bounds = {m: sr.reading_bounds(m, lib.COVERAGE_FLOOR)[0] for m in range(least, n + 1)}
        for q in rates:
            lost = sr.pmf(n, q)
            under = math.fsum(lost[n - least + 1 :])
            passes = {
                f"{p:.2f}": round(
                    math.fsum(
                        lost[s] * chance_at_least(bounds[n - s], n - s, p)
                        for s in range(n - least + 1)
                    ),
                    4,
                )
                for p in SET_ASIDE_COVERAGE
            }
            rows.append(
                {
                    "planned": n,
                    "rate_set_aside": round(q, 4),
                    "is_study5_s1_rate": q == s1_rate,
                    "expected_set_aside": round(n * q, 1),
                    "may_be_set_aside": n - least,
                    "chance_underpowered": round(under, 4),
                    "chance_of_pass_by_true_coverage": passes,
                }
            )
    return {
        "what": "Each planned run set aside with the same chance, independently, and "
        "never replaced. 'Underpowered' is study 5's gate at nine tenths of the planned "
        "runs; a pass needs the gate not reached and the coverage clause met on the "
        "runs left. Study 5's set-aside runs were bunched in time, which independence "
        "does not describe: bunched losses reach the gate more often than this says.",
        "study5_seen": seen,
        "study5_source": "artifacts/study5/confirm.json: planned_by_condition and "
        "by_condition.*.gates.runs_passing_integrity",
        "rows": rows,
    }


def unbounded() -> dict:
    confirm = json.loads(sr.CONFIRM.read_text())
    rows = []
    for n in UNBOUNDED_RUNS:
        most = max(u for u in range(n + 1) if u / n < lib.UNBOUNDED_MAX)
        rows.append(
            {
                "runs": n,
                "most_unbounded_for_a_pass": most,
                "chance_the_clause_passes_by_true_rate": {
                    f"{u:.2f}": round(1 - sd.tail(most + 1, n, u), 4) for u in UNBOUNDED_RATES
                },
            }
        )
    return {
        "what": "P1's second clause: under 0.05 of a condition's intervals unbounded. "
        "The chance it passes at a true rate of unbounded intervals, if runs are "
        "independent.",
        "max": lib.UNBOUNDED_MAX,
        "study5_seen": {
            c: {k: g["estimators"]["ll_sa_hom"][k] for k in ("runs", "unbounded")}
            for c, g in confirm["by_condition"].items()
        },
        "study5_source": "artifacts/study5/confirm.json: by_condition.*.estimators.ll_sa_hom",
        "rows": rows,
    }


def failure() -> dict:
    rows = []
    for n in FAILURE_RUNS:
        k_pass, k_missed = sr.reading_bounds(n, lib.COVERAGE_FLOOR)
        chance = {}
        for p in FAILURE_COVERAGE:
            mass = sr.pmf(n, p)
            ok = math.fsum(mass[k_pass:])
            miss = math.fsum(mass[: k_missed + 1])
            chance[f"{p:.2f}"] = {
                "missed": round(miss, 4),
                "not_shown": round(max(0.0, 1 - ok - miss), 4),
                "pass": round(ok, 4),
            }
        rows.append(
            {
                "runs": n,
                "missed_at_or_below": k_missed,
                "pass_at_or_above": k_pass,
                "chance_by_true_coverage": chance,
            }
        )
    return {
        "what": "A condition expected to fail (`r3` in the design) read by P1's coverage "
        "clause: the chance of each reading at a true coverage under the bar, if runs are "
        "independent. 'Missed' is the reading that says the interval failed; 'not shown' "
        "says neither.",
        "bar": lib.COVERAGE_FLOOR,
        "rows": rows,
    }


def r2_overlap() -> dict:
    seed0 = s6.COUNTS["r2"][1]
    shortest_s1 = min(item["down_s"][0] for item in sd.CONDITIONS["s1"] if "one_of" not in item)
    out = {}
    for option, schedule in (("a", "relays"), ("b", "s2")):
        rows = []
        for n in R2_RUNS:
            overlaps = []
            for seed in range(seed0, seed0 + n):
                events = stress_plan(schedule, seed)
                g, node = sd._outage(events, "otelcol-gw"), sd._outage(events, "otelcol-node")
                overlaps.append(max(0.0, min(g[1], node[1]) - max(g[0], node[0])))
            rows.append(
                {
                    "runs": n,
                    "no_overlap": sum(o == 0 for o in overlaps),
                    "overlap_under_s1s_shortest_outage": sum(o < shortest_s1 for o in overlaps),
                    "median_overlap_s": round(statistics.median(overlaps), 1),
                }
            )
        out[option] = {"schedule_read": schedule, "by_runs": rows}
    return {
        "what": "OD4's two schedules under the seeds `r2`'s runs would have (from "
        f"{seed0}): in how many runs the two relays are never down together, and in how "
        "many for less than `s1`'s shortest outage. An action is in no telemetry log "
        "only while both are down. For (b) the two relay items of study 5's `s2` are "
        "read; the schedule without the originator killed does not exist, and its draws "
        "need not be these.",
        "s1_shortest_outage_s": shortest_s1,
        "by_option_of_OD4": out,
    }


def _stagger_first(label: str) -> tuple[float, ...]:
    # A compressed draft canonicalizes object keys; presentation keeps the writer's order.
    return tuple(-float(x) for x in re.findall(r"(\d+(?:\.\d+)?) s", label)[:2])


def r3_aim(draft: dict) -> dict:
    out = {}
    blocks = draft["r3_timing"]["by_stagger"].items()
    for label, block in sorted(blocks, key=lambda item: _stagger_first(item[0])):
        rows = [r for r in block["by_start"] if r["share_from_the_first_fifth"] is not None]
        best = max(rows, key=lambda r: r["share_from_the_first_fifth"])
        out[label] = {
            k: best[k]
            for k in (
                "outage_starts_s",
                "share_from_the_first_fifth",
                "share_of_all_actions",
                "actions_due_in_it",
            )
        }
    position = {
        c: {
            "first_fifth_shown": v["by_fifth_of_the_session"][0]["share"],
            "last_fifth_shown": v["by_fifth_of_the_session"][-1]["share"],
            "lost_by_both_logs_shown": v["lost_by_both_logs"]["share"],
            "the_rest_shown": v["the_rest"]["share"],
        }
        for c, v in draft["position"]["by_condition"].items()
    }
    return {
        "what": "From the draft's `r3_timing` and `position`: for each stagger and length "
        "of outage, the start at which the largest share of the actions due in the "
        "outage are from the first fifth of their session, and how much of a run that "
        "outage holds. A sharper aim holds fewer actions. Stagger 0 is OD5 (a); study "
        "5's stagger is OD5 (b). Beside it, what study 5's end state showed by place in "
        "the session, post hoc.",
        "source": "artifacts/study6/registration-draft.json: r3_timing, position",
        "with_no_aim": 0.2,
        "best_start_by_stagger_and_outage": out,
        "study5_end_state_post_hoc": position,
        "caveat": draft["r3_timing"]["caveat"],
    }


def rig_time() -> dict:
    confirm = json.loads(sr.CONFIRM.read_text())
    seconds = [r["duration_s"] for r in confirm["runs"] if "duration_s" in r]
    median = statistics.median(seconds)
    return {
        "what": "Hours the rig is busy making a plan's runs, at the median length of "
        "study 5's runs. The time between runs, the recording of sessions and every "
        "stop are not in it. It is the least time the machine of OD2 must stay on "
        "mains, awake and idle.",
        "source": "artifacts/study5/confirm.json: runs[].duration_s",
        "study5_runs_read": len(seconds),
        "median_run_s": round(median, 1),
        "hours_by_option_of_OD3": {
            od3: round(len(s6.runs(s6.parse_counts(counts))) * median / 3600, 1)
            for od3, counts in OD3_PLANS.items()
        },
        "caveat": "Study 5's runs had 24 sessions under a stagger of 100 s. A run with no "
        "stagger (OD5 a) is shorter.",
    }


# Pilot-only checks ------------------------------------------------------------------


def v1_allocation() -> dict:
    cases = []
    for od3, counts in OD3_PLANS.items():
        plan_runs = s6.runs(s6.parse_counts(counts))
        for per_run in OD1_SIZES.values():
            need = s6.needs(plan_runs, per_run)
            pools = {p: [f"{p}-{i:05d}" for i in range(n)] for p, n in need.items()}
            wrong = s6.allocation_problems(
                plan_runs, s6.allocate(plan_runs, pools, per_run), per_run
            )
            short = dict(pools, ds=pools["ds"][:-1])
            try:
                s6.allocate(plan_runs, short, per_run)
                refused = False
            except ValueError:
                refused = True
            cases.append(
                {
                    "OD3": od3,
                    "sessions_a_run": per_run,
                    "runs": len(plan_runs),
                    "problems": len(wrong),
                    "one_session_short_is_refused": refused,
                }
            )
    return {
        "id": "V1",
        "what": "Every plan of `scenarios` dealt from pools of exactly the size it needs: "
        "no session in two runs, and a pool one session short refused.",
        "informs": ["OD1", "OD3"],
        "reads": "names made up here; no session",
        "cases": cases,
        "holds": all(c["problems"] == 0 and c["one_session_short_is_refused"] for c in cases),
    }


def v2_seeds() -> dict:
    five = {r["seed"] for r in s5.runs()}
    firsts = sorted(seed0 for _, seed0 in s6.COUNTS.values())
    room = min(b - a for a, b in zip(firsts, firsts[1:], strict=False))
    cases = []
    for od3, counts in OD3_PLANS.items():
        plan_runs = s6.runs(s6.parse_counts(counts))
        seeds = [r["seed"] for r in plan_runs]
        cases.append(
            {
                "OD3": od3,
                "runs": len(seeds),
                "seeds_used_twice": len(seeds) - len(set(seeds)),
                "seeds_of_study5": len(five & set(seeds)),
                "same_plan_twice": plan_runs == s6.runs(s6.parse_counts(counts)),
            }
        )
    return {
        "id": "V2",
        "what": "The plan is a function of the counts; no stress seed is used by two runs "
        "or by a run of study 5. The first seeds of two conditions are a fixed distance "
        "apart, so a condition with more runs than that would take another's seeds.",
        "informs": ["OD3"],
        "reads": "the plan",
        "most_runs_a_condition_before_seeds_collide": room,
        "cases": cases,
        "holds": all(
            c["seeds_used_twice"] == 0 and c["seeds_of_study5"] == 0 and c["same_plan_twice"]
            for c in cases
        ),
    }


def v3_fit() -> dict:
    """Runs of `r1` the sequence would refuse because `s1`'s restart is drawn for after
    the run's last call, by size of run."""
    latest_kill = max(item["at"][1] for item in sd.CONDITIONS[s6.DRIVER["r1"]])
    chosen = {"r1": (FIT_RUNS, s6.COUNTS["r1"][1])}
    plan_runs = s6.runs(chosen)
    scripted = []
    for per_run in OD1_SIZES.values():
        pools = s6.rehearsal_pools(plan_runs, per_run, 4, 0.5)
        bad = s6.check(plan_runs, pools, per_run)
        ends = []
        names = {p: sorted({s.session for s in pool}) for p, pool in pools.items()}
        allocation = s6.allocate(plan_runs, names, per_run)
        for r in plan_runs:
            ends.append(
                planned_end(s6.run_sessions(pools[r["pool"]], allocation[r["run"]]), s6.STAGGER)
            )
        scripted.append(
            {
                "sessions_a_run": per_run,
                "runs": len(plan_runs),
                "refused": sum(k.startswith("s6-") for k in bad),
                "other_problems": sorted(k for k in bad if not k.startswith("s6-")),
                "last_call_due_before_the_latest_restart": sum(e < latest_kill for e in ends),
                "last_call_due_s": {
                    "least": round(min(ends), 1),
                    "median": round(statistics.median(ends), 1),
                },
            }
        )
    recorded = []
    five = {p: load(s5.pool_file(s5.POOLS_DIR, p).read_text()) for p in s5.POOLS}
    five_names = {p: sorted({s.session for s in pool}) for p, pool in five.items()}
    for per_run in OD1_SIZES.values():
        n = min(len(v) for v in five_names.values()) // per_run * len(s6.POOLS)
        some = s6.runs({"r1": (n, s6.COUNTS["r1"][1])})
        allocation = s6.allocate(some, five_names, per_run)
        ends, refused = [], 0
        for r in some:
            sessions = s6.run_sessions(five[r["pool"]], allocation[r["run"]])
            refused += bool(s6.refusals(r, sessions, per_run))
            ends.append(planned_end(sessions, s6.STAGGER))
        recorded.append(
            {
                "sessions_a_run": per_run,
                "runs": n,
                "refused": refused,
                "last_call_due_before_the_latest_restart": sum(e < latest_kill for e in ends),
                "last_call_due_s": {
                    "least": round(min(ends), 1),
                    "median": round(statistics.median(ends), 1),
                },
            }
        )
    return {
        "id": "V3",
        "what": "`--check` refuses a run whose restart is drawn for when its last call is "
        "already due, and `--go` stops at a refused run. With fewer sessions under the "
        f"same stagger of {s6.STAGGER:g} s a run's last call falls earlier, while `s1`'s "
        f"restart is drawn up to {latest_kill:g} s in. Counted two ways: {FIT_RUNS} runs "
        "of `r1` on scripted sessions (4 tickets, 0.5 s apart: shorter than recorded "
        "ones), and as many disjoint runs as study 5's pools give on recorded ones.",
        "informs": ["OD1", "OD5"],
        "reads": "scripted sessions, and study 5's recorded sessions and schedule; no run",
        "latest_restart_s": latest_kill,
        "scripted_sessions": scripted,
        "study5_recorded_sessions": recorded,
        "holds": None,
        "reading": "A count, not a pass or a fail. A refused run is a stop of the "
        "sequence and not a run set aside: a size of run under which some are refused "
        "needs the stagger, the schedule or the rule written for it before the freeze. "
        "Recorded sessions of study 6 are not these, and only `--check` on its own "
        "pools says which of its runs fit.",
    }


def v4_gate(draft: dict) -> dict:
    plan_runs = s6.runs()
    found = s6.registration_problems(draft, plan_runs)
    absent = s6.registration_problems(None, plan_runs)
    return {
        "id": "V4",
        "what": "The gate of `--go` refuses the draft packet, an empty file and no file.",
        "informs": ["OD14"],
        "reads": "artifacts/study6/registration-draft.json",
        "problems_with_the_draft_as_a_registration": len(found),
        "problems_with_no_file": len(absent),
        "problems_with_an_empty_file": len(s6.registration_problems({}, plan_runs)),
        "registered_file_exists": s6.REGISTERED.exists(),
        "holds": bool(found) and bool(absent) and not s6.REGISTERED.exists(),
    }


def v5_machine() -> dict:
    clocks = {"wall": 0.0, "monotonic": 0.0}
    later = {"wall": 130.0, "monotonic": 130.0}
    slept = {"wall": 130.0 + s6.SLEEP_SLACK_S + 1.0, "monotonic": 130.0}
    cases = {
        "starts on mains": s6.start_problems({"power": "ac"}) == [],
        "does not start on battery": bool(s6.start_problems({"power": "battery"})),
        "does not start where the power source cannot be read": bool(
            s6.start_problems({"power": "unknown"})
        ),
        "a run on mains with clocks in step is kept": s6.host_problems(
            {**clocks, "power": "ac"}, {**later, "power": "ac"}
        )
        == [],
        "a run that ends on battery is set aside": bool(
            s6.host_problems({**clocks, "power": "ac"}, {**later, "power": "battery"})
        ),
        "a run across a sleep longer than the slack is set aside": bool(
            s6.host_problems({**clocks, "power": "ac"}, {**slept, "power": "ac"})
        ),
    }
    return {
        "id": "V5",
        "what": "The machine's rule on made-up states. The third case is what OD2 (b) "
        "meets on a machine with no power source to read.",
        "informs": ["OD2", "OD10"],
        "reads": "states made up here; this machine is not read",
        "cases": cases,
        "holds": all(cases.values()),
    }


NOT_RUN = (
    {
        "id": "N1",
        "what": "A rehearsal of the sequence and its ledger on scripted sessions, for "
        "every condition kept and at the size of run chosen "
        "(`scripts/study6_runs.py --rehearse`).",
        "needs": "docker; no key, no paid call",
        "informs": ["OD1", "OD3", "OD4", "OD5", "OD10"],
        "never_read_as": "a run of study 6: its runs are named `reh-*`, no estimate is "
        "read from them, and no threshold is set by what they show",
        "why_not_here": "The rig was not started where this was written: the machine was "
        "shared, and a rehearsal on a loaded machine says nothing about late calls.",
    },
    {
        "id": "N2",
        "what": "The same rehearsal on the machine of OD2, on mains and then with the "
        "supply pulled or the lid closed once, to see the rule set a run aside.",
        "needs": "the owner's machine",
        "informs": ["OD2", "OD10"],
        "never_read_as": "a rate of runs set aside",
        "why_not_here": "It needs the machine the owner names.",
    },
    {
        "id": "N3",
        "what": "For `r2` and `r3` if kept: scripted runs under each schedule, read only "
        "for whether the schedule fires as drawn and the 'not exercised' gate can be "
        "computed.",
        "needs": "OD4, OD5, a schedule in the driver, docker",
        "informs": ["OD4", "OD5"],
        "never_read_as": "evidence of what `r3` does to the interval: whether the end "
        "state hides what the outage lost is `r3`'s own check, read after the estimates",
        "why_not_here": "Neither schedule exists.",
    },
    {
        "id": "N4",
        "what": "One earlier episode replayed through the rig.",
        "needs": "a converter from the episodes' format; docker",
        "informs": ["OD8"],
        "never_read_as": "a cell of studies 1 to 4 scored under real loss",
        "why_not_here": "No converter exists, and writing one is the work OD8 decides on.",
    },
    {
        "id": "N5",
        "what": "A paid pilot pool that is never replayed in a run of study 6, to "
        "measure the price of a session against the cap of OD1.",
        "needs": "OD1's cap, OD11, the owner's key; paid",
        "informs": ["OD1", "OD11"],
        "never_read_as": "sessions of study 6; whether it comes before or after the freeze is OD11",
        "why_not_here": "A paid call, and the owner's to make.",
    },
    {
        "id": "N6",
        "what": "The analysis and verdict scripts run on synthetic records, with the "
        "reading of every clause checked against records built to pass, to miss and to "
        "show neither.",
        "needs": "the scripts, which do not exist",
        "informs": ["OD9", "OD10", "OD12"],
        "never_read_as": "an analysis: the registered one runs once, after the seal",
        "why_not_here": "The scripts are owed and depend on OD3, OD9 and OD10.",
    },
    {
        "id": "N7",
        "what": "Two reviews of the code and a refutation of the text by a reader who did "
        "not write them.",
        "needs": "a second reader",
        "informs": ["OD14"],
        "never_read_as": "the owner's reading of the final text",
        "why_not_here": "Whoever wrote this cannot be that reader.",
    },
)


def pilot_only(draft: dict) -> dict:
    return {
        "what": "Checks that need no paid call and make no run of study 6. Those under "
        "`run_here` are code alone and were run to write this file; `--check` runs them "
        "again. Those under `not_run` are listed with what they need and what they must "
        "never be read as. None sets a threshold and none is evidence about a verdict.",
        "run_here": [v1_allocation(), v2_seeds(), v3_fit(), v4_gate(draft), v5_machine()],
        "not_run": [dict(n, state="not run") for n in NOT_RUN],
    }


# The freeze -------------------------------------------------------------------------


def _source_has(path: str, text: str) -> bool:
    return text in (ROOT / path).read_text()


def freeze_checklist(draft: dict, checks: dict) -> dict:
    """Every step from this tree to a first run. `state` is read from the tree now:
    "done", "open", or "not readable from the tree" where only a record can say."""
    held_checks = {c["id"]: c["holds"] for c in checks["run_here"]}
    items: list[dict] = []

    def add(step: str, what: str, state: str, waits_for: list[str], how: str) -> None:
        items.append(
            {
                "id": f"F{len(items) + 1:02d}",
                "step": step,
                "what": what,
                "waits_for": waits_for,
                "how_it_is_seen": how,
                "state": state,
            }
        )

    def seen(done: bool) -> str:
        return "done" if done else "open"

    for d in draft["decisions"]:
        short = d["id"].split("-")[0]
        add(
            "1 answers",
            f"{d['id']} answered by the owner in a dated decision entry",
            seen(d["answer"] is not None and d["decided_by"] is not None),
            sorted(NEEDS.get(short, {}), key=lambda x: int(x[2:])),
            "`answer`, `decided_by` and `decision_entry` of the decision in "
            "artifacts/study6/registration-draft.json",
        )
    add(
        "1 answers",
        "no two answers exclude each other (`conflicts`)",
        "open",
        ["OD3", "OD4", "OD5"],
        "scripts/study6_decisions.py, `conflicts`, on the answers",
    )
    for c in ("r2", "r3"):
        add(
            "2 tooling",
            f"`{c}`, if kept, has a schedule in the driver with tests",
            seen(s6.DRIVER[c] is not None),
            ["OD3", "OD4" if c == "r2" else "OD5"],
            f"`DRIVER['{c}']` in scripts/study6_runs.py; `--check` lists no run of it "
            "as not runnable",
        )
    add(
        "2 tooling",
        "a `--register` step writes artifacts/study6/registered.json from a sample run",
        seen(_source_has("scripts/study6_runs.py", '"--register"')),
        ["OD1", "OD3"],
        "the flag in scripts/study6_runs.py",
    )
    for name in ("analysis", "verdicts"):
        add(
            "2 tooling",
            f"scripts/study6_{name}.py exists, with tests on synthetic records",
            seen(
                (ROOT / "scripts" / f"study6_{name}.py").exists()
                and (ROOT / "tests" / f"test_study6_{name}.py").exists()
            ),
            ["OD3", "OD9", "OD10"],
            "the script and its test file",
        )
    add(
        "2 tooling",
        "the size of run chosen leaves no `r1` run refused, or the text says "
        "what is done with one (`pilot_only`, V3)",
        "open",
        ["OD1"],
        "`scripts/study6_runs.py --check --pools` on the recorded pools",
    )
    add(
        "2 tooling",
        "the code-only checks of `pilot_only` hold",
        seen(all(v for v in held_checks.values() if v is not None)),
        [],
        "`scripts/study6_decisions.py --check`",
    )
    add(
        "2 tooling",
        "a pilot on scripted sessions of every condition kept (N1, N3)",
        "not readable from the tree",
        ["OD1", "OD3", "OD4", "OD5"],
        "a decision entry that names the rehearsal's ledger",
    )
    add(
        "2 tooling",
        "two reviews of the code and a refutation of the text by a reader "
        "who did not write them (N7)",
        "not readable from the tree",
        [],
        "a decision entry, as study 5's reviews were recorded",
    )
    add(
        "3 text",
        "the draft packet is what the committed inputs give",
        seen(DRAFT.read_text() == egp.dumps_compressed(sr.build())),
        [],
        "`scripts/study6_registration.py --check`",
    )
    add(
        "3 text",
        "the owner's predictions are in the text, one for each slot kept",
        seen(all(v is not None for v in draft["predictions"].values())),
        ["OD12"],
        "`predictions` of the registration",
    )
    add(
        "3 text",
        "docs/PREREG-STUDY6.md exists, read by the owner, and the draft is "
        "deleted or marked superseded",
        seen(s6.PREREG.exists()),
        ["OD14"],
        "the file; the owner's reading is a decision entry",
    )
    add(
        "3 text",
        "docs/PREREG-STUDY6.md is in the frozen manifest",
        seen("docs/PREREG-STUDY6.md" in json.loads(hygiene.FROZEN_MANIFEST.read_text())["sha256"]),
        ["OD14"],
        "tests/fixtures/frozen-sha256.json (`scripts/hygiene.py --write-frozen`)",
    )
    add(
        "4 tag",
        "a signed tag on that commit, pushed, with a release",
        "not readable from the tree",
        ["OD14"],
        "`git tag -v`, and the remote; the gate reads only that a signature is there",
    )
    add(
        "4 tag",
        "the deposit of OD13, or the departure said in the text",
        "not readable from the tree",
        ["OD13"],
        "the deposit's own record",
    )
    add(
        "5 sessions and runs",
        "the pools recorded, each at most twice, under the cap",
        seen(all((s6.POOLS_DIR / p / "sessions.json").exists() for p in s6.POOLS)),
        ["OD1", "OD11"],
        "artifacts/study6/pools/*/sessions.json and pool.json",
    )
    add(
        "5 sessions and runs",
        "`--check --pools` finds every run runnable",
        "open",
        ["OD1", "OD3"],
        "`scripts/study6_runs.py --check --pools artifacts/study6/pools`",
    )
    add(
        "5 sessions and runs",
        "artifacts/study6/registered.json committed and passing `registration_problems`",
        seen(s6.REGISTERED.exists()),
        [],
        "the gate of `--go`",
    )
    add("5 sessions and runs", "`--go`", "open", [], "the ledger")
    by_state: dict[str, int] = {}
    for i in items:
        by_state[i["state"]] = by_state.get(i["state"], 0) + 1
    frozen = json.loads(hygiene.FROZEN_MANIFEST.read_text())["sha256"]
    changed = sorted(
        p
        for p, digest in frozen.items()
        if not (ROOT / p).is_file() or hygiene.sha256(ROOT / p) != digest
    )
    return {
        "what": "The draft's five steps of a freeze as items, each with what it waits "
        "for, how it is seen, and its state read from this tree. 'Not readable from the "
        "tree' means only a record says so; it is not 'done'.",
        "items": items,
        "by_state": dict(sorted(by_state.items())),
        "may_freeze": all(i["state"] == "done" for i in items),
        "must_stay_as_they_are": {
            "what": "The frozen files (tests/fixtures/frozen-sha256.json). A freeze of "
            "study 6 adds one file to them and changes none.",
            "files": len(frozen),
            "changed_in_this_tree": changed,
        },
    }


# The file and the page --------------------------------------------------------------

INPUTS = (
    DRAFT,
    sr.CONFIRM,
    sr.DESIGN,
    STUDY5_REGISTERED,
    hygiene.FROZEN_MANIFEST,
    *(s5.pool_file(s5.POOLS_DIR, p) for p in s5.POOLS),
    *(s5.POOLS_DIR / p / "pool.json" for p in s5.POOLS),
    *(
        ROOT / f
        for f in (
            "scripts/study6_decisions.py",
            "scripts/study6_registration.py",
            "scripts/study6_runs.py",
            "scripts/study6_design.py",
            "scripts/study5_runs.py",
            "scripts/study5_lib.py",
            "scripts/hygiene.py",
            "scripts/evidence_growth_policy.py",
            "scripts/rig_run.py",
            "src/lacuna/rig/sessions.py",
            "src/lacuna/rig/stress.py",
        )
    ),
)


def build() -> dict:
    draft = sr.load_record()
    if [d["id"] for d in draft["decisions"]] != list(s6.OWNER_DECISIONS):
        raise ValueError("the draft does not list the owner decisions of scripts/study6_runs.py")
    checks = pilot_only(draft)
    return {
        "note": NOTE,
        "status": "draft",
        "registered": False,
        "answers": {d["id"]: d["answer"] for d in draft["decisions"]},
        "inputs_sha256": {
            f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(INPUTS)
        },
        "limits": LIMITS,
        "order": order(),
        "consequences": consequences(draft),
        "files": files(),
        "gates": gates(),
        "scenarios": scenarios(),
        "tradeoffs": {
            "frontier": frontier(),
            "cap": cap(),
            "set_aside": set_aside(),
            "unbounded": unbounded(),
            "failure": failure(),
            "r2_overlap": r2_overlap(),
            "r3_aim": r3_aim(draft),
            "rig_time": rig_time(),
        },
        "freeze_checklist": freeze_checklist(draft, checks),
        "pilot_only": checks,
    }


def _ods(names: list[str]) -> str:
    return ", ".join(names) if names else "none"


def render(doc: dict) -> str:
    t = sr.table
    out = [
        "# Study 6: what each open decision brings",
        "",
        "<!-- generated by scripts/study6_decisions.py from "
        "artifacts/study6/decision-matrix.json; not edited by hand -->",
        "",
        "Status: **draft. Not a registration, no decision answered, no option "
        "recommended, nothing run.**",
        "The decisions are those of `docs/DRAFT-PREREG-STUDY6.md` (D136) and each is the "
        "owner's. This page",
        "works out what follows from each option the draft words (D146). Where the draft "
        "has a 'Suggested',",
        "it is the drafter's and is not repeated here. " + doc["note"].split(". ", 2)[2],
        "",
        "Open answers: "
        + str(sum(v is None for v in doc["answers"].values()))
        + f" of {len(doc['answers'])}.",
        "",
        "## 1. Order",
        "",
        doc["order"]["what"],
        "",
    ]
    for g in doc["order"]["together"]:
        out += [
            "Decided together: "
            + ", ".join(g["decisions"])
            + ". "
            + g["why"][0].upper()
            + g["why"][1:]
            + ".",
            "",
        ]
    out += t(
        ["layer", "decisions", "rest on"],
        [
            [
                i + 1,
                "; ".join(" + ".join(n) for n in layer),
                _ods(
                    sorted(
                        {
                            d
                            for n in layer
                            for k in n
                            for d in doc["order"]["needs"].get(k, {})
                            if d not in n
                        },
                        key=lambda x: int(x[2:]),
                    )
                ),
            ]
            for i, layer in enumerate(doc["order"]["layers"])
        ],
    )
    out += t(
        ["decision", "rests on", "why", "a change reopens"],
        [
            [
                k,
                _ods(list(doc["order"]["needs"].get(k, {}))),
                "; ".join(dict.fromkeys(doc["order"]["needs"].get(k, {}).values())),
                _ods(doc["order"]["a_change_reopens"][k]),
            ]
            for k in OD
        ],
    )

    out += [
        "## 2. What each option brings",
        "",
        "The limits an option can leave standing (`docs/DESIGN-STUDY6.md`, 'Why'): "
        + "; ".join(f"{k}, {v}" for k, v in doc["limits"].items())
        + ". L1 is removed "
        "by the design whatever is answered, and L2 is addressed by the machine's "
        "rule under either option of OD2.",
        "",
    ]
    for d in doc["consequences"]:
        out += [f"### {d['id']}", "", f"**{d['question']}** Answer: none.", ""]
        out += t(
            [
                "option",
                "`r1` differs from `s1` in",
                "limits left",
                "files changed",
                "cannot stand beside",
                "adds to the work owed",
            ],
            [
                [
                    f"({k})",
                    "; ".join(o["r1_differs_from_s1_in"]) or "nothing by this answer",
                    ", ".join(o["limits_left_standing"]) or "none",
                    ", ".join(f"`{p}`" for p in o["files_it_would_change"]) or "none",
                    "; ".join(
                        f"{od.split('-')[0]} ({', '.join(v)})"
                        for od, v in o["cannot_stand_beside"].items()
                    )
                    or "none",
                    "; ".join(o["adds_to_the_work_owed"]) or "nothing",
                ]
                for k, o in d["options"].items()
            ],
        )
        out += [f"- ({k}) {o['what_follows']}" for k, o in d["options"].items()] + [""]

    f = doc["files"]
    out += ["### `files`", "", f["what"], ""]
    out += t(
        ["path", "exists", "frozen path", "in a hash study 5 registered"],
        [
            [
                f"`{p}`",
                *(
                    "yes" if v[k] else "no"
                    for k in ("exists", "frozen_path", "in_a_hash_study5_registered")
                ),
            ]
            for p, v in f["by_path"].items()
        ],
    )
    out += [
        "Study 5's registered hashes against this tree: "
        + "; ".join(f"`{k}` {v}" for k, v in f["study5_registered_hashes_in_this_tree"].items())
        + ".",
        "",
    ]
    g = doc["gates"]
    out += [
        "### `gates`",
        "",
        f"From {g['source']}: coverage floor {g['coverage_floor']}, unbounded under "
        f"{g['unbounded_max']}, win rate over {g['win_rate_floor']}, 'not exercised' "
        f"under {g['exercised_min']} of actions in no log or under "
        f"{g['telemetry_loss_min']} lost by every telemetry log, 'underpowered' under "
        f"{g['left_share']} of the planned runs. The slack for a sleep is a "
        f"placeholder of {g['sleep_slack_s_placeholder']} s.",
        "",
    ]

    s = doc["scenarios"]
    out += [
        "## 3. Scenarios",
        "",
        s["what"],
        f"Assumed price: {s['usd_a_session_assumed']} dollars a session.",
        "",
    ]
    out += t(
        [
            "OD3",
            "OD1",
            "sessions a run",
            "runs",
            "sessions",
            "sessions a pool",
            *(f"usd at {m}x" for m in MULTIPLES),
            "coverage passes at",
            "underpowered below",
            "predictions",
        ],
        [
            [
                r["OD3"],
                r["OD1"],
                r["sessions_a_run"],
                r["runs"],
                r["sessions"],
                r["sessions_a_pool"],
                *(r["usd_at_multiples_of_the_assumed_price"][str(m)] for m in MULTIPLES),
                ", ".join(
                    f"{c} {k}/{r['runs_by_condition'][c]}"
                    for c, k in r["coverage_passes_at_or_above"].items()
                ),
                ", ".join(f"{c} {k}" for c, k in r["underpowered_below"].items()),
                f"{r['predictions_without']} or {r['predictions_with_a_head_to_head']}",
            ]
            for r in s["rows"]
        ],
    )
    out += [
        "'Predictions' is without and with a head-to-head (OD9). The slots, with "
        "every condition kept: "
        + "; ".join(s["prediction_slots"]["with every condition and a head-to-head"])
        + f". ({s['prediction_slots']['source']}.)",
        "",
    ]

    tr = doc["tradeoffs"]
    out += ["## 4. Trade-offs", ""]
    fr = tr["frontier"]
    out += ["### `frontier`: runs against what a criterion can show", "", fr["what"], ""]
    out += t(
        [
            "runs",
            "pass at or above",
            "may miss",
            *(f"coverage for a {w:g} chance" for w in POWER),
            "chance at the bar",
            *(f"usd at {s_} a run" for s_ in OD1_SIZES.values()),
        ],
        [
            [
                r["runs"],
                r["pass_at_or_above"],
                r["may_miss"],
                *(r["true_coverage_for_a_chance_of_pass_of"][f"{w:g}"] for w in POWER),
                r["chance_of_pass_at_the_bar"],
                *(r["usd_by_size_of_run_assumed_price"][str(s_)] for s_ in OD1_SIZES.values()),
            ]
            for r in fr["rows"]
        ],
    )
    c = tr["cap"]
    out += ["### `cap`: what a cap buys", "", c["what"], ""]
    out += t(
        ["cap, usd", "price multiple", "sessions", *(f"runs of {s_}" for s_ in OD1_SIZES.values())],
        [
            [
                r["cap_usd"],
                r["multiple_of_the_assumed_price"],
                r["sessions"],
                *(r["runs_by_size_of_run"][str(s_)] for s_ in OD1_SIZES.values()),
            ]
            for r in c["rows"]
        ],
    )
    a = tr["set_aside"]
    out += [
        "### `set_aside`: runs lost and the gate",
        "",
        a["what"],
        "",
        "Study 5 ("
        + a["study5_source"]
        + "): "
        + "; ".join(
            f"`{k}` {v['set_aside']} of {v['planned']} set aside"
            for k, v in a["study5_seen"].items()
        )
        + ".",
        "",
    ]
    out += t(
        [
            "planned",
            "rate set aside",
            "expected",
            "may be set aside",
            "chance underpowered",
            *(f"chance of pass at {p:.2f}" for p in SET_ASIDE_COVERAGE),
        ],
        [
            [
                r["planned"],
                f"{r['rate_set_aside']}" + (" (study 5's `s1`)" if r["is_study5_s1_rate"] else ""),
                r["expected_set_aside"],
                r["may_be_set_aside"],
                r["chance_underpowered"],
                *(r["chance_of_pass_by_true_coverage"][f"{p:.2f}"] for p in SET_ASIDE_COVERAGE),
            ]
            for r in a["rows"]
        ],
    )
    u = tr["unbounded"]
    out += [
        "### `unbounded`: P1's second clause",
        "",
        u["what"],
        "",
        "Study 5 ("
        + u["study5_source"]
        + "): "
        + "; ".join(f"`{k}` {v['unbounded']} of {v['runs']}" for k, v in u["study5_seen"].items())
        + ".",
        "",
    ]
    out += t(
        ["runs", "most unbounded for a pass", *(f"{x:.2f}" for x in UNBOUNDED_RATES)],
        [
            [
                r["runs"],
                r["most_unbounded_for_a_pass"],
                *(r["chance_the_clause_passes_by_true_rate"][f"{x:.2f}"] for x in UNBOUNDED_RATES),
            ]
            for r in u["rows"]
        ],
    )
    fl = tr["failure"]
    out += ["### `failure`: how a condition expected to fail reads", "", fl["what"], ""]
    for label in ("missed", "not_shown", "pass"):
        out += [f'Chance of "{label.replace("_", " ")}" by true coverage:', ""]
        out += t(
            [
                "runs",
                "missed at or below",
                "pass at or above",
                *(f"{p:.2f}" for p in FAILURE_COVERAGE),
            ],
            [
                [
                    r["runs"],
                    r["missed_at_or_below"],
                    r["pass_at_or_above"],
                    *(r["chance_by_true_coverage"][f"{p:.2f}"][label] for p in FAILURE_COVERAGE),
                ]
                for r in fl["rows"]
            ],
        )
    r2 = tr["r2_overlap"]
    out += ["### `r2_overlap`: separate outages that miss each other", "", r2["what"], ""]
    out += t(
        [
            "OD4",
            "schedule read",
            "runs",
            "never down together",
            f"together under {r2['s1_shortest_outage_s']:g} s",
            "median overlap, s",
        ],
        [
            [
                f"({o})",
                f"`{v['schedule_read']}`",
                r["runs"],
                r["no_overlap"],
                r["overlap_under_s1s_shortest_outage"],
                r["median_overlap_s"],
            ]
            for o, v in r2["by_option_of_OD4"].items()
            for r in v["by_runs"]
        ],
    )
    r3 = tr["r3_aim"]
    out += [
        "### `r3_aim`: the sharpest aim one outage has",
        "",
        r3["what"],
        f"Source: {r3['source']}. With no aim the share is {r3['with_no_aim']}.",
        "",
    ]
    out += t(
        [
            "stagger and outage",
            "best start, s",
            "share from the first fifth",
            "share of all actions",
            "actions due in it",
        ],
        [
            [
                k,
                v["outage_starts_s"],
                v["share_from_the_first_fifth"],
                v["share_of_all_actions"],
                v["actions_due_in_it"],
            ]
            for k, v in r3["best_start_by_stagger_and_outage"].items()
        ],
    )
    out += t(
        [
            "study 5, post hoc",
            "first fifth shown",
            "last fifth shown",
            "lost by both logs, shown",
            "the rest, shown",
        ],
        [[f"`{k}`", *v.values()] for k, v in r3["study5_end_state_post_hoc"].items()],
    )
    out += [r3["caveat"], ""]
    rt = tr["rig_time"]
    out += [
        "### `rig_time`: how long the rig is busy",
        "",
        rt["what"],
        f"Median run of study 5: {rt['median_run_s']} s over {rt['study5_runs_read']} "
        f"runs ({rt['source']}). {rt['caveat']}",
        "",
    ]
    out += t(["OD3", "hours"], [[k, v] for k, v in rt["hours_by_option_of_OD3"].items()])

    fc = doc["freeze_checklist"]
    out += [
        "## 5. Freeze checklist",
        "",
        fc["what"],
        "",
        "By state: "
        + "; ".join(f"{k} {v}" for k, v in fc["by_state"].items())
        + f". May freeze: {'yes' if fc['may_freeze'] else 'no'}.",
        "",
    ]
    out += t(
        ["id", "step", "what", "waits for", "how it is seen", "state"],
        [
            [i["id"], i["step"], i["what"], _ods(i["waits_for"]), i["how_it_is_seen"], i["state"]]
            for i in fc["items"]
        ],
    )
    must = fc["must_stay_as_they_are"]
    out += [
        f"{must['what']} Files recorded: {must['files']}; changed in this tree: "
        f"{len(must['changed_in_this_tree'])}.",
        "",
    ]

    po = doc["pilot_only"]
    out += ["## 6. Pilot-only checks", "", po["what"], "", "### Run here", ""]
    out += t(
        ["id", "what", "informs", "reads", "holds"],
        [
            [
                v["id"],
                v["what"],
                _ods(v["informs"]),
                v["reads"],
                "a count, see below" if v["holds"] is None else "yes" if v["holds"] else "no",
            ]
            for v in po["run_here"]
        ],
    )
    v2 = po["run_here"][1]
    out += [
        f"V2: most runs a condition can have before its seeds reach the next "
        f"condition's: {v2['most_runs_a_condition_before_seeds_collide']}.",
        "",
    ]
    v3 = po["run_here"][2]
    out += ["V3, by size of run:", ""]
    out += t(
        [
            "sessions",
            "sessions a run",
            "runs",
            "refused",
            f"last call due before {v3['latest_restart_s']:g} s",
            "last call due, least s",
            "median s",
        ],
        [
            [
                label,
                r["sessions_a_run"],
                r["runs"],
                r["refused"],
                r["last_call_due_before_the_latest_restart"],
                r["last_call_due_s"]["least"],
                r["last_call_due_s"]["median"],
            ]
            for label, key in (
                ("scripted", "scripted_sessions"),
                ("study 5's, recorded", "study5_recorded_sessions"),
            )
            for r in v3[key]
        ],
    )
    out += [v3["reading"], "", "### Not run", ""]
    out += t(
        ["id", "what", "needs", "informs", "never read as", "why not here"],
        [
            [
                n["id"],
                n["what"],
                n["needs"],
                _ods(n["informs"]),
                n["never_read_as"],
                n["why_not_here"],
            ]
            for n in po["not_run"]
        ],
    )
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = p.add_mutually_exclusive_group()
    what.add_argument(
        "--check",
        action="store_true",
        help="recompute; fail if a committed file differs; write nothing",
    )
    what.add_argument("--order", action="store_true", help="print the layers and exit")
    a = p.parse_args()
    if a.order:
        for i, layer in enumerate(order()["layers"], 1):
            print(i, "; ".join(" + ".join(n) for n in layer))
        return
    doc = build()
    text = json.dumps(doc, separators=(",", ":")) + "\n"
    page = render(doc)
    if a.check:
        stale = [
            str(f.relative_to(ROOT))
            for f, want in ((OUT, text), (DOC, page))
            if not f.exists() or f.read_text() != want
        ]
        if stale:
            sys.exit("not what the committed inputs give: " + ", ".join(stale))
        print("the decision matrix is what the committed inputs give")
        return
    sd.write_whole(OUT, text)
    sd.write_whole(DOC, page)
    print(f"wrote {OUT.relative_to(ROOT)} and {DOC.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
