#!/usr/bin/env python3
"""Two or more reports of a clone of one commit, set beside one another: what a second
run established again, what it did not, and what differed between the machines.

  uv run python scripts/repro_repeat.py FILE FILE [FILE ..] [--json]

Reads the files named and nothing else: no git, no clone, no test, no network; writes
nothing. FILE is a report `scripts/fresh_clone_repro.py --report` wrote, in the tree or
outside it. D253.

`scripts/evidence_completeness.py` (D216) and `scripts/evidence_out_of_tree.py` (D230)
count attempts: `repeated` is true when a kind has two records in its strongest class.
A count does not say that the two say the same thing. This script reads what each
report holds in three parts, and they are not the same kind of fact:

  RESULTS      what the commit did in the clone: the verdict, and for each step its
               status, exit status, command and the files it left changed; the counts
               pytest printed in `test` and the count of the dataset mutation tests
               inside it, without their seconds; the word `repro-headline` ended on,
               the cells it lists inside the envelope and its failures; and, for a
               report that holds it, the whole reading of the `dataset` step (what the
               publisher's dry run printed, the files built and their hashes). Two runs
               of one commit AGREE when every one of these is the same in both.
  CONDITIONS   where and how each ran: one clone or lanes, the interpreter asked for
               and got, numpy, the tools, the declared variables, the system and
               architecture, how many times the run was taken up, the load at the
               start by the report's own rule, and what was said of the machine.
               Listed as the same or as differing. A difference here is not a
               disagreement: two runs under different conditions that agree show more
               than two under the same.
  SECONDS      each step's wall-clock seconds, as a ratio of the second report's to the
               first's. Never judged: seconds are of a machine and what else ran on it.

The verdict is one of
  agree           every result is the same in every report
  differ          a result differs; each difference is printed with both values
  one-attempt     two of the files hold the same seconds for every step: a copy, or a
                  run that measured nothing. A copy is not a second run, and nothing
                  is compared
  not-comparable  the reports are of different commits, were asked for different
                  steps, are fewer than two, or one is not a report of a clone
A step that neither report was asked for is said (`not asked for in any`): two reports
without the `dataset` step agree on nothing about it. A result that only some reports
hold (a report made before D253 has no reading of the dataset step or of the load) is
said to be absent there, and is not a difference and not an agreement.

  LOAD         (D267) what each report says of the machine as it began: whether it was
               quiet at the start by its own rule, the reading and the processors, the
               greatest reading at a step, what was waited for a quiet start and how
               often one was refused first, and the times it began and ended. Read out
               for every report in every comparison, whatever the verdict, and never
               left out of the last line: `agree` under load reads as agreeing under
               load. The load is not a reason: a result that differs differs, and no
               difference is put down to a busy machine here. Two things follow that
               the count of results does not show:
                 at once      two reports whose times overlap ran together: each was
                              part of the other's load, and they are two attempts of
                              one stretch of the machine, not one after the other. A
                              report that holds no times is `not told`, never taken as
                              having run apart.
                 chosen       a quiet start that came after a wait or after refusals
                              is the quiet of a moment that was waited for; a report
                              that kept no file of refusals is `not kept`, never taken
                              as having been started at the first asking.
               A quiet start says nothing of the run after it: the readings at the
               steps hold the run's own work, and are shown and not judged.

Criteria. What a reader wants of the load is asked for before the files are read, with
a flag, and is never read off afterwards:
  --quiet-attempts N   at least N of the reports were quiet at the start by their rule
  --successive         every pair of reports holds times and no two overlap
  --load-told          every report holds a reading of the load the rule can be asked of
  --refusals-told      every report kept a file of refusals (whatever it held)
A criterion that is not met does not change the verdict or a result. It changes the
exit status of `agree` alone, to 3, and the last line says which was not met. With no
flag nothing is asked and `agree` exits 0 as before, with the load in its last line.

What it does not show: that the reports are of two machines (none holds a name of
one), that either is true (a report is not signed), or anything of a step that was
not run. Two runs that agree on one shared machine show that the result came out
twice there.

Exit 0 on `agree`, 1 on `differ`, 2 on `one-attempt` and `not-comparable`, and 3 on
`agree` where a criterion that was asked for is not met.

What a tree may hold of one commit (`tree_problems`, D261). `collect --repeats`
(scripts/release_evidence.py) puts an earlier attempt that passed beside the last one
as `fresh_clone_lanes_<short>_attempt<n>.json`. A file under that name is held to
being what the name says: the report it came before is beside it, both name one commit
and the name's, it passed, and set beside the others of its commit the verdict is
`agree`. A copy under that name, an attempt without its last report, one of another
commit, one that did not pass and one that differs are each a problem: a part of a
repeat is not a repeat. Reports of one commit under any other name are, as before
D261, copies or not comparable; a second run does not enter under another name.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from calendar import timegm
from pathlib import Path

import optional_features

SCHEMA = "lacuna-repro-repeat/1"
DECISION = "D253"
TREE_DECISION = "D261"
LOAD_DECISION = "D267"
NOT_AS_ASKED = 3  # `agree`, and a criterion asked for with a flag is not met
NOT_TOLD = "not told"
NOT_KEPT = "not kept"
MUTATIONS = "dataset mutation tests, run in shares: "
COUNTED = ("failed", "errors", "error", "passed", "skipped")
EXIT = {"agree": 0, "differ": 1, "one-attempt": 2, "not-comparable": 2}
ABSENT = "absent"  # what a report that does not hold a field is shown as
# The name `collect --repeats` gives an earlier attempt of the clone that passed.
ATTEMPT = re.compile(r"(fresh_clone_lanes_([0-9a-f]{7,40}))_attempt([1-9][0-9]*)\.json")


class RepeatError(Exception):
    pass


def _step(body: dict, name: str) -> dict | None:
    return next((s for s in body.get("steps") or [] if s.get("step") == name), None)


def asked(body: dict) -> list[str]:
    """The steps the run was asked for, whether or not each ended."""
    return sorted([*(body.get("scope") or []), *(body.get("pending") or [])])


def counted(step: dict) -> str | None:
    """What pytest counted at the end of the `test` step, without the seconds."""
    for line in reversed(step.get("output_tail") or []):
        found = dict((word, n) for n, word in re.findall(r"(\d+) ([a-z]+)", line))
        if "passed" in found or "failed" in found:
            return ", ".join(f"{found[w]} {w}" for w in COUNTED if w in found)
    return None


def count_values(text: str | None) -> dict[str, int]:
    """A counted string as numbers; empty where the report kept none."""
    return {word: int(n) for n, word in re.findall(r"(\d+) ([a-z]+)", text or "")}


def feature_count(state: dict | None, installed: bool) -> int | None:
    """How many matrix tests a report's probe says this state runs or skips."""
    if not isinstance(state, dict) or not isinstance(state.get("features"), dict):
        return None
    return sum(
        len(row.get("tests") or [])
        for row in state["features"].values()
        if row.get("installed") is installed
    )


def pass_count_context(found: list[tuple[str, dict]]) -> dict:
    """Raw test counts beside the optional-feature readings, with pair assessments.

    `consistent-in-size` is not an explanation and not proof: it says only that the
    difference in passed counts is exactly the number of package-caused tests the two
    probes say did not run in one environment and did run in the other.
    """
    rows = {}
    for name, body in found:
        test = _step(body, "test") or {}
        text = counted(test)
        counts = count_values(text)
        state = (body.get("environment") or {}).get("optional_features")
        rows[name] = {
            "counted": text,
            "counts": counts,
            "total": sum(counts.values()) if counts else None,
            "optional_features": optional_features.feature_word(state),
            "feature_reading": isinstance(state, dict),
            "package_tests_present": feature_count(state, True),
            "package_tests_missing": feature_count(state, False),
        }
    pairs = []
    names = list(rows)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            one, other = rows[a], rows[b]
            delta = one["counts"].get("passed", 0) - other["counts"].get("passed", 0)
            pair = {"reports": [a, b], "passed_delta": delta}
            if one["counted"] == other["counted"]:
                pair["assessment"] = "same raw count"
            elif not (
                one["feature_reading"]
                and other["feature_reading"]
                and one["package_tests_present"] is not None
                and other["package_tests_present"] is not None
            ):
                pair["assessment"] = "not told: an optional-feature reading is absent"
            elif one["optional_features"] == other["optional_features"]:
                pair["assessment"] = "not a difference the feature states predict"
            else:
                shift = one["package_tests_present"] - other["package_tests_present"]
                pair["package_test_shift"] = shift
                pair["assessment"] = (
                    "consistent-in-size with the matrix, not proof"
                    if delta == shift and one["total"] == other["total"]
                    else "not the difference the matrix gives"
                )
            pairs.append(pair)
    return {
        "about": "Counts pytest printed are raw counts of each environment. Compare them "
        "with the optional-feature readings beside them, never bare.",
        "reports": rows,
        "pairs": pairs,
    }


def mutations(step: dict) -> str | None:
    for line in step.get("output_tail") or []:
        if line.startswith(MUTATIONS):
            return re.sub(r", \d+ s$", "", line[len(MUTATIONS) :])
    return None


def results(body: dict) -> dict[str, object]:
    """What the commit did in the clone, by a name for each fact. No seconds, no place."""
    out: dict[str, object] = {"verdict": body.get("verdict")}
    for s in body.get("steps") or []:
        at = f"{s.get('step')}"
        for key in ("status", "exit_status", "command"):
            out[f"{at}: {key}"] = s.get(key)
        if "changed" in s:
            out[f"{at}: changed"] = list(s["changed"])
    test = _step(body, "test")
    if test:
        out["test: counted"] = counted(test)
        out["test: dataset mutation tests"] = mutations(test)
        marks = test.get("pytest") or {}
        for key in ("marks", "failure_marks", "error_marks"):
            out[f"test: {key}"] = marks.get(key)
    head = (_step(body, "repro-headline") or {}).get("headline")
    if head:
        out["repro-headline: outcome"] = head.get("outcome")
        out["repro-headline: cells inside the envelope"] = list(
            head.get("drift_within_envelope") or []
        )
        out["repro-headline: failures"] = list(head.get("failures") or [])
    reading = (_step(body, "dataset") or {}).get("dataset")
    if isinstance(reading, dict):
        for key in sorted(reading):
            out[f"dataset: {key}"] = reading[key]
    return out


def conditions(body: dict) -> dict[str, object]:
    """Where and how the run was made. A difference here is not a disagreement."""
    machine = body.get("machine") or {}
    load = body.get("load") or {}
    environment = dict(body.get("environment") or {})
    features = environment.pop("optional_features", ABSENT)
    return {
        "clones": "a clone for each lane" if body.get("lanes") else "one clone",
        "python asked for": body.get("python_requested"),
        "environment": environment,
        "optional features": optional_features.feature_word(features)
        if features != ABSENT
        else ABSENT,
        "tools": body.get("tools"),
        "declared environment": body.get("declared_environment"),
        "system": machine.get("system"),
        "architecture": machine.get("machine"),
        "platform": machine.get("platform"),
        "processors": load.get("cpus", ABSENT),
        "taken up": (body.get("resumed") or {}).get("times", 0),
        "quiet at the start": load.get("quiet_at_start", ABSENT),
        "said of the machine": list(body["disclosed"]) if "disclosed" in body else ABSENT,
    }


def seconds(body: dict) -> dict[str, float]:
    """Each step's seconds, and each lane's own install's, by a name for each."""
    out = {}
    for r in body.get("steps") or []:
        if isinstance(r.get("seconds"), (int, float)):
            out[str(r.get("step"))] = r["seconds"]
    for r in body.get("lane_installs") or []:
        if isinstance(r.get("seconds"), (int, float)):
            out[f"install of lane {r.get('lane')}"] = r["seconds"]
    return out


def _when(text: object) -> int | None:
    """Seconds of a UTC time as the reports write it, or None for anything else."""
    try:
        return timegm(time.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def span(body: dict) -> tuple[int, int] | None:
    """From the first start of the run to its end, or None where the report does not say."""
    clock = body.get("clock") or {}
    starts = clock.get("each_start_utc") or []
    first, last = _when(starts[0] if starts else None), _when(clock.get("ended_utc"))
    return None if first is None or last is None or last < first else (first, last)


def load_of(body: dict) -> dict:
    """What one report says of the load, with `absent` for what it does not hold."""
    load = body.get("load")
    if not isinstance(load, dict):
        return {"held": False, "quiet_at_start": None}
    n, before = load.get("cpus"), load.get("before")
    each = load.get("before_each_start") or [before]
    waits = [w for w in load.get("waits") or [] if w]
    refused = load.get("refused_before") or {}
    clock = body.get("clock") or {}
    took = [s for s in seconds(body).values()]
    greatest = load.get("greatest_step_reading_1m")
    return {
        "held": True,
        "quiet_at_start": load.get("quiet_at_start"),
        "cpus": n,
        "rule_per_cpu_at_most": (load.get("rule") or {}).get("quiet_start_load_1m_per_cpu_at_most"),
        "before_1m_each_start": [r[0] if r else None for r in each],
        "before_1m_per_cpu": round(before[0] / n, 2) if before and n else None,
        "greatest_step_reading_1m": greatest,
        "greatest_step_reading_1m_per_cpu": round(greatest / n, 2)
        if isinstance(greatest, (int, float)) and n
        else None,
        "waited": [
            {k: w.get(k) for k in ("asked_s", "waited_s", "load_1m_first", "found")} for w in waits
        ]
        if "waits" in load
        else ABSENT,
        "refused_before": (refused.get("times") if refused.get("kept") else NOT_KEPT)
        if "refused_before" in load
        else ABSENT,
        "said_of_the_machine": len(body["disclosed"]) if "disclosed" in body else ABSENT,
        "began_utc": (clock.get("each_start_utc") or [None])[0] if clock else ABSENT,
        "ended_utc": clock.get("ended_utc") if clock else ABSENT,
        "seconds_of_all_steps": round(sum(took), 1) if took else None,
    }


def load_section(found: list[tuple[str, dict]]) -> dict:
    """The LOAD part of a comparison. Never a verdict; see the module's text."""
    views = {n: load_of(b) for n, b in found}
    by = {True: [], False: [], None: []}
    for n, v in views.items():
        by[v["quiet_at_start"] if v["quiet_at_start"] in (True, False) else None].append(n)
    quiet, busy, untold = by[True], by[False], by[None]
    if untold:
        word = (
            f"{len(untold)} of {len(views)} report(s) do not say whether the start was "
            f"quiet; {len(quiet)} quiet at the start, {len(busy)} not"
        )
    elif not busy:
        word = f"every one of the {len(views)} attempts was quiet at the start by its rule"
    elif not quiet:
        word = f"no attempt of the {len(views)} was quiet at the start by its rule"
    else:
        word = f"{len(quiet)} of the {len(views)} attempts quiet at the start by the rule"
    spans = {n: span(b) for n, b in found}
    names = [n for n, _ in found]
    at_once, apart = [], []
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            if spans[a] and spans[b]:
                both = spans[a][0] <= spans[b][1] and spans[b][0] <= spans[a][1]
                (at_once if both else apart).append([a, b])
    timeless = [n for n in names if not spans[n]]
    chosen = [
        n
        for n, v in views.items()
        if v["quiet_at_start"] is True
        and (
            (isinstance(v["refused_before"], int) and v["refused_before"] > 0)
            or (isinstance(v["waited"], list) and any(w["waited_s"] for w in v["waited"]))
        )
    ]
    unknown = [
        n
        for n, v in views.items()
        if v["quiet_at_start"] is True and v["refused_before"] in (NOT_KEPT, ABSENT)
    ]
    return {
        "decision": LOAD_DECISION,
        "about": "What each report says of the machine. Not a verdict and not a reason: "
        "no difference is put down to the load, and no agreement is made more by a "
        "quiet start.",
        "attempts": views,
        "quiet_at_start": {"yes": quiet, "no": busy, "not_told": untold},
        "word": word,
        "at_once": at_once,
        "one_after_the_other": apart,
        "times_not_told": timeless,
        "quiet_start_chosen": chosen,
        "quiet_start_refusals_not_known": unknown,
    }


def criteria(load: dict, n: int, asked: dict | None) -> list[dict]:
    """What was asked of the load with a flag, and whether the reports meet it."""
    asked = asked or {}
    out = []
    want = asked.get("quiet_attempts")
    if want is not None:
        got = len(load["quiet_at_start"]["yes"])
        out.append(
            {
                "criterion": f"at least {want} attempt(s) quiet at the start",
                "met": got >= want,
                "why": f"{got} of {n} quiet at the start",
            }
        )
    if asked.get("successive"):
        bad = load["at_once"]
        untold = load["times_not_told"]
        out.append(
            {
                "criterion": "every pair one after the other",
                "met": not bad and not untold,
                "why": "ran at once: " + "; ".join(" and ".join(pair) for pair in bad)
                if bad
                else f"holds no times: {', '.join(untold)}"
                if untold
                else "no two overlap",
            }
        )
    if asked.get("load_told"):
        untold = load["quiet_at_start"]["not_told"]
        out.append(
            {
                "criterion": "every report holds a reading of the load",
                "met": not untold,
                "why": f"not told in: {', '.join(untold)}" if untold else "held by every report",
            }
        )
    if asked.get("refusals_told"):
        none = [
            name
            for name, v in load["attempts"].items()
            if not isinstance(v.get("refused_before"), int)
        ]
        out.append(
            {
                "criterion": "every report kept a file of refusals",
                "met": not none,
                "why": f"not kept in: {', '.join(none)}" if none else "kept by every report",
            }
        )
    return out


def exit_status(r: dict) -> int:
    """The exit of a comparison: the verdict's, or 3 for `agree` not as asked."""
    if r["verdict"] == "agree" and not all(c["met"] for c in r.get("criteria") or []):
        return NOT_AS_ASKED
    return EXIT[r["verdict"]]


def is_report(body: object) -> bool:
    return isinstance(body, dict) and isinstance(body.get("steps"), list) and "verdict" in body


def _show(value: object) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return text if len(text) <= 120 else text[:117] + "..."


def compare(found: list[tuple[str, dict]], wanted: dict | None = None) -> dict:
    """The comparison of the reports named, in the order given. See the module's text.

    `wanted` holds the criteria of the load asked for with a flag; they are answered in
    `criteria` and change no result and no verdict."""
    names = [n for n, _ in found]
    out: dict = {"schema": SCHEMA, "decision": DECISION, "reports": names}

    def cannot(why: str) -> dict:
        return out | {"verdict": "not-comparable", "why": why}

    if len(found) < 2:
        return cannot("fewer than two reports")
    if len(set(names)) != len(names):
        return cannot("a file is named twice")
    for name, body in found:
        if not is_report(body):
            return cannot(f"{name} is not a report of a clone")
    commits = {str(b.get("commit")) for _, b in found}
    if len(commits) != 1 or not re.fullmatch(r"[0-9a-f]{40}", next(iter(commits))):
        return cannot(
            "the reports do not name one commit by its whole id: "
            + ", ".join(f"{n} {str(b.get('commit'))[:12]}" for n, b in found)
        )
    out["commit"] = next(iter(commits))
    steps = [asked(b) for _, b in found]
    if any(s != steps[0] for s in steps):
        return cannot(
            "the reports were not asked for the same steps: "
            + "; ".join(f"{n}: {', '.join(s)}" for (n, _), s in zip(found, steps, strict=True))
        )
    out["steps_asked_for"] = steps[0]
    out["not_asked_for_in_any"] = sorted(
        set.intersection(*(set(b.get("not_requested") or []) for _, b in found))
    )
    times = [seconds(b) for _, b in found]
    for i in range(len(found)):
        for j in range(i + 1, len(found)):
            if times[i] == times[j]:
                return out | {
                    "verdict": "one-attempt",
                    "why": f"{names[i]} and {names[j]} hold the same seconds for every step"
                    if times[i]
                    else f"{names[i]} and {names[j]} hold no seconds: not told from a copy",
                }
    res = [results(b) for _, b in found]
    same, differ, absent = [], [], []
    for key in sorted(set().union(*res)):
        holders = [r for r in res if key in r]
        if len(holders) < len(res):
            absent.append(
                {
                    "result": key,
                    "absent_in": [n for n, r in zip(names, res, strict=True) if key not in r],
                }
            )
        elif all(r[key] == res[0][key] for r in res):
            same.append(key)
        else:
            differ.append(
                {"result": key, "values": {n: r[key] for n, r in zip(names, res, strict=True)}}
            )
    con = [conditions(b) for _, b in found]
    out |= {
        "verdict": "differ" if differ else "agree",
        "pass_counts": pass_count_context(found),
        "results_same": same,
        "results_differ": differ,
        "results_absent_in_some": absent,
        "conditions_same": sorted(k for k in con[0] if all(c[k] == con[0][k] for c in con)),
        "conditions_differ": [
            {"condition": k, "values": {n: c[k] for n, c in zip(names, con, strict=True)}}
            for k in sorted(con[0])
            if not all(c[k] == con[0][k] for c in con)
        ],
        "seconds": {
            step: {n: t.get(step) for n, t in zip(names, times, strict=True)}
            for step in sorted(set().union(*times))
        },
        "dataset_step": "passed in every report"
        if all((_step(b, "dataset") or {}).get("status") == "passed" for _, b in found)
        else "not passed in every report",
        "dataset_reading_in": [
            n for n, b in found if isinstance((_step(b, "dataset") or {}).get("dataset"), dict)
        ],
    }
    out["why"] = (
        f"{len(differ)} result(s) differ"
        if differ
        else f"all {len(same)} results held by every report are the same"
    )
    out["load"] = load_section(found)
    out["criteria"] = criteria(out["load"], len(found), wanted)
    return out


def load_lines(load: dict) -> list[str]:
    out = []
    for name, v in load["attempts"].items():
        if not v["held"]:
            out.append(f"repeat: load: {name}: holds no reading of the load (made before D253)")
            continue
        word = {True: "quiet", False: "NOT QUIET", None: NOT_TOLD}[v["quiet_at_start"]]
        out.append(
            f"repeat: load: {name}: {word} at the start by its rule (at most "
            f"{v['rule_per_cpu_at_most']} for each processor): 1-minute load "
            f"{v['before_1m_each_start']} on {v['cpus']} processor(s), "
            f"{v['before_1m_per_cpu']} for each; greatest reading at a step "
            f"{v['greatest_step_reading_1m']} (the run's own work is in it); "
            f"seconds of all steps {v['seconds_of_all_steps']}, not judged"
        )
        if v["waited"] == ABSENT:
            waited = "no wait on record (made before D267)"
        elif not v["waited"]:
            waited = "no wait asked for"
        else:
            waited = "; ".join(
                f"waited {w['waited_s']} s of {w['asked_s']} from a load of "
                f"{w['load_1m_first']}, quiet {'found' if w['found'] else 'not found'}"
                for w in v["waited"]
            )
        refused = v["refused_before"]
        refusals = (
            "refusals not on record (made before D267)"
            if refused == ABSENT
            else "refusals not kept: not known, which is not none"
            if refused == NOT_KEPT
            else f"refused {refused} time(s) before it began"
        )
        times = (
            "times not on record (made before D267)"
            if v["began_utc"] == ABSENT
            else f"began {v['began_utc']}, ended {v['ended_utc']}"
        )
        out.append(f"repeat: load: {name}: {waited}; {refusals}; {times}")
    for pair in load["at_once"]:
        out.append(
            f"repeat: load: AT ONCE: {pair[0]} and {pair[1]} overlap in time: each was "
            "part of the other's load, and they are not one after the other"
        )
    if load["times_not_told"]:
        out.append(
            "repeat: load: whether these ran apart from the others is not told (no times): "
            + ", ".join(load["times_not_told"])
        )
    for name in load["quiet_start_chosen"]:
        out.append(
            f"repeat: load: {name}: its quiet start came after a wait or a refusal: the "
            "quiet of a moment that was waited for"
        )
    return out


def last_line(r: dict) -> str:
    """The verdict, the load beside it always, and any criterion asked for and not met."""
    unmet = [c for c in r.get("criteria") or [] if not c["met"]]
    word = r["verdict"].upper()
    if r["verdict"] == "agree" and unmet:
        word += ", NOT AS ASKED"
    out = f"repeat: {word}: {r['why']}; load: {r['load']['word']}"
    if r["load"]["at_once"]:
        out += f"; {len(r['load']['at_once'])} pair(s) ran at once"
    for c in unmet:
        out += f"; not met: {c['criterion']} ({c['why']})"
    return out


def tree_problems(found: list[tuple[str, dict]]) -> list[str]:
    """Why the reports of a clone in one folder are not what a tree may hold. Empty if
    every file named as an attempt is a whole repeat that agrees, and every other two
    reports of one commit are copies or not comparable. See the module's text."""
    out: list[str] = []
    bodies = dict(found)
    groups: dict[str, list[str]] = {}
    for name in sorted(bodies):
        m = ATTEMPT.fullmatch(name)
        if not m:
            continue
        last, short, body = m.group(1) + ".json", m.group(2), bodies[name]
        if not is_report(body):
            out.append(f"{name} is not a report of a clone")
            continue
        if last not in bodies:
            out.append(
                f"{name} is an attempt without the report it came before ({last}): "
                "a part of a repeat"
            )
            continue
        commit = str(body.get("commit"))
        if not commit.startswith(short) or commit != str(bodies[last].get("commit")):
            out.append(f"{name} is not of the commit {last} names, or not of the one in its name")
            continue
        if body.get("verdict") != "reproduced" or body.get("exit_status") != 0:
            out.append(f"{name} did not pass ({body.get('verdict')}): not placed as an attempt")
            continue
        groups.setdefault(last, []).append(name)
    grouped = set()
    for last, names in sorted(groups.items()):
        names = sorted(names, key=lambda n: int(ATTEMPT.fullmatch(n).group(3)))
        grouped |= {last, *names}
        r = compare([(n, bodies[n]) for n in (*names, last)])
        if r["verdict"] != "agree":
            out.append(
                f"{', '.join(names)} beside {last}: {r['verdict']}: {r['why']}"
                + "".join(f"; {d['result']} differs" for d in r.get("results_differ", []))
            )
    by_commit: dict[str, list[str]] = {}
    for name, body in sorted(bodies.items()):
        if isinstance(body, dict) and not ATTEMPT.fullmatch(name):
            by_commit.setdefault(str(body.get("commit")), []).append(name)
    for names in by_commit.values():
        for i, a in enumerate(names):
            for b in names[i + 1 :]:
                r = compare([(a, bodies[a]), (b, bodies[b])])
                if r["verdict"] not in ("one-attempt", "not-comparable"):
                    out.append(
                        f"{a} and {b} are two runs of one commit ({r['verdict']}), and neither "
                        "is named as `collect --repeats` names an attempt"
                    )
    return out


def lines(r: dict) -> list[str]:
    out = [f"repeat: {', '.join(r['reports']) or 'no report'}"]
    if "commit" in r:
        out.append(f"repeat: of {r['commit'][:12]}")
    if r["verdict"] in ("not-comparable", "one-attempt"):
        return [*out, f"repeat: {r['verdict'].upper()}: {r['why']}"]
    out.append(f"repeat: steps asked for in each: {', '.join(r['steps_asked_for'])}")
    if r["not_asked_for_in_any"]:
        out.append(
            f"repeat: not asked for in any, so nothing is said of it twice or once: "
            f"{', '.join(r['not_asked_for_in_any'])}"
        )
    out.append(f"repeat: results the same in every report: {len(r['results_same'])}")
    for name, row in r["pass_counts"]["reports"].items():
        out.append(
            f"repeat: pass count (raw, never bare): {name}: {row['counted']}; "
            f"optional features: {row['optional_features']}"
        )
    for pair in r["pass_counts"]["pairs"]:
        out.append(
            f"repeat: pass-count reading: {pair['reports'][0]} beside {pair['reports'][1]}: "
            f"{pair['assessment']}"
        )
    for d in r["results_differ"]:
        out.append(f"repeat: DIFFERS: {d['result']}")
        out += [f"repeat:   {n}: {_show(v)}" for n, v in d["values"].items()]
    for a in r["results_absent_in_some"]:
        out.append(
            f"repeat: held by some reports alone, and not compared: {a['result']} "
            f"(absent in {', '.join(a['absent_in'])})"
        )
    out.append(
        f"repeat: the `dataset` step: {r['dataset_step']}; its reading is held by "
        f"{', '.join(r['dataset_reading_in']) or 'no report'}"
    )
    out.append(f"repeat: conditions the same: {', '.join(r['conditions_same']) or 'none'}")
    for d in r["conditions_differ"]:
        out.append(f"repeat: condition differs (not a disagreement): {d['condition']}")
        out += [f"repeat:   {n}: {_show(v)}" for n, v in d["values"].items()]
    first, rest = r["reports"][0], r["reports"][1:]
    for step, by in r["seconds"].items():
        base = by.get(first)
        cells = [f"{first} {base if base is not None else ABSENT}"]
        for n in rest:
            v = by.get(n)
            ratio = f" ({v / base:.2f} of the first)" if v is not None and base else ""
            cells.append(f"{n} {v if v is not None else ABSENT}{ratio}")
        out.append(f"repeat: seconds, not judged: {step}: {'; '.join(cells)}")
    out += load_lines(r["load"])
    if r["verdict"] == "differ" and (
        r["load"]["quiet_at_start"]["no"] or r["load"]["quiet_at_start"]["not_told"]
    ):
        out.append(
            "repeat: load: a result that differs differs: the load is not read as its reason"
        )
    for c in r["criteria"]:
        out.append(
            f"repeat: asked: {c['criterion']}: {'met' if c['met'] else 'NOT MET'} ({c['why']})"
        )
    out.append(last_line(r))
    return out


def read(paths: list[Path]) -> list[tuple[str, dict]]:
    found = []
    for p in paths:
        try:
            body = json.loads(p.read_text())
        except OSError as e:
            raise RepeatError(f"{p.name} is not read: {e.strerror or type(e).__name__}") from e
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise RepeatError(f"{p.name} is not JSON") from e
        found.append((p.name, body))
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("files", nargs="*", type=Path, metavar="FILE")
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--quiet-attempts",
        type=int,
        metavar="N",
        help="ask that at least N reports were quiet at the start by their rule",
    )
    ap.add_argument(
        "--successive",
        action="store_true",
        help="ask that every pair of reports holds times and no two overlap",
    )
    ap.add_argument(
        "--load-told",
        action="store_true",
        help="ask that every report holds a reading of the load the rule can be asked of",
    )
    ap.add_argument(
        "--refusals-told",
        action="store_true",
        help="ask that every report kept a file of refusals",
    )
    args = ap.parse_args(argv)
    asked = {
        "quiet_attempts": args.quiet_attempts,
        "successive": args.successive,
        "load_told": args.load_told,
        "refusals_told": args.refusals_told,
    }
    try:
        r = compare(read(args.files), asked)
    except RepeatError as e:
        print(f"repeat: {e}", file=sys.stderr)
        return 2
    print(json.dumps(r, indent=1) if args.json else "\n".join(lines(r)))
    if "load" not in r and any(v for v in asked.values()):
        print(
            "repeat: nothing was compared, so nothing asked of the load is answered",
            file=sys.stderr,
        )
    return exit_status(r)


if __name__ == "__main__":
    sys.exit(main())
