#!/usr/bin/env python3
"""The indeterminate gate: what the finished sweep and the four-witness tables say, and
the owner's decision as something that can be run (D206).

D195 and D196 left three things. Nothing was established about a 0/0 on four witnesses:
the test tried there (a point that moves when the fit's last digits are moved) named one
three-witness table the closed form does not. Nothing separated refusing from dropping.
And the choice was a page of steps, not a command. This script does what a program can
about each, and adopts nothing.

  1. An exact test. `sim_gate_exact_cell` decides, in fractions and for any number of
     witnesses, whether a model's missing cell is defined. It is compared with the closed
     form on every pattern of zeros of a three-witness table.
  2. Three witnesses. The exact test on every table of the sweep at the artifact's seed,
     beside the lists of the record of `sim_gate_owner_choice.py`; the replicate the
     moving-point test named alone, model by model.
  3. Four witnesses. The exact test on every four-witness table of the sweep; the
     registered gate and the two options (`sim_gate_exact_gate`) handed to
     `coverage.run_once` on those tables, each summarised by `coverage.summarise`.
  4. Refusing against dropping. That every table one option reports the other reports, with
     the same interval, is argued and then counted; what refusing gives up is counted from
     the tables on record.
  5. The choices, as commands: `--plan` prints the steps of one, `--apply` writes the files
     of the one that adds a name, into a directory, and an entry for the owner to sign.
     Neither is run by any target, and neither edits a registered file.

`lc_gated` is registered; `src/` is not changed, and no artifact, table or frozen file is
written. The tables are `coverage.run_once`'s; nothing here zeroes a cell.

Usage: uv run python scripts/sim_gate_owner_package.py [--jobs N]   (record and page)
       uv run python scripts/sim_gate_owner_package.py --report     (the page from the record)
       uv run python scripts/sim_gate_owner_package.py --check      (the parts that take a minute)
       uv run python scripts/sim_gate_owner_package.py --plan CHOICE
       uv run python scripts/sim_gate_owner_package.py --apply CHOICE --owner NAME --dest DIR
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import platform
import statistics
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_gate_exact_cell as exact_cell  # noqa: E402
import sim_gate_exact_gate as exact_gate  # noqa: E402
import sim_gate_indeterminate as gi  # noqa: E402
import sim_gate_owner_choice as oc  # noqa: E402

from lacuna import coverage  # noqa: E402
from lacuna.estimators import Estimate, diagnostics  # noqa: E402
from lacuna.estimators.diagnostics import DELTA_BIC  # noqa: E402
from lacuna.estimators.loglinear import fit_conditional, model_space  # noqa: E402
from lacuna.histories import n_witnesses, observed_total  # noqa: E402
from lacuna.sim import SCENARIOS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "artifacts" / "sim_coverage.json"
CHOICE = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_choice.json"
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_package.json"
PAGE = ROOT / "docs" / "SIM-GATE-OWNER-PACKAGE.md"
# The record of scripts/sim_gate_owner_attack.py (D221): the two options on worlds built
# against each. Read for the draft entry and for `--criterion`; nothing of this record or
# of its page's numbers is computed from it.
ATTACK = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_attack.json"
# The record of scripts/sim_gate_owner_consequences.py (D232): further worlds, every gate
# against the floor, and the prior at which the two options cost the same. Read for the
# draft entry with `--cost` and `--prior`; nothing of this record is computed from it.
CONSEQUENCES = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_consequences.json"
LATER = ((ATTACK, "D221"), (CONSEQUENCES, "D232"))  # records written after this one
KEY3 = "lc_gated@trace+proxy+env"
KEY4 = "lc_gated@trace+proxy+env+auditor"
PINNED = (
    "artifacts/sim_coverage.json",
    "src/lacuna/estimators/diagnostics.py",
    "src/lacuna/estimators/loglinear.py",
    "src/lacuna/estimators/latent_class.py",
    "src/lacuna/coverage.py",
    "scripts/sim_gate_exact_cell.py",
    "scripts/sim_gate_exact_gate.py",
    "tests/fixtures/repro/sim_gate_owner_choice.json",
)
SPREAD_TRIALS = oc.SPREAD_TRIALS
LEVEL = 0.95
RULES = {"registered": None, "refuse_tolerant": "refuse", "drop_tolerant": "drop"}
CHOICES = (
    "leave",
    "new_name:refuse_tolerant",
    "new_name:drop_tolerant",
    "change_in_place:refuse_tolerant",
    "change_in_place:drop_tolerant",
)
# Where --apply writes, under its --dest: the two modules as they are in scripts/.
APPLIED = {
    "scripts/sim_gate_exact_cell.py": "src/lacuna/estimators/exact_cell.py",
    "scripts/sim_gate_exact_gate.py": "src/lacuna/estimators/gate_exact.py",
}
EVERY3 = "the_exact_lists_equal_the_closed_forms_in_every_scenario"
SUBSET = "a_report_of_refuse_tolerant_is_a_report_of_drop_tolerant_on"
ENTRY = "SIM-GATE-OWNER-ENTRY.md"  # the draft --apply writes under its --dest
IMPORT_IN_SCRIPTS = "import sim_gate_exact_cell as exact_cell\n"
IMPORT_IN_SRC = "from lacuna.estimators import exact_cell\n"


# --- the tables, and what is asked of each ------------------------------------------------


def supported(table: np.ndarray) -> list[dict]:
    """The well-supported models of the gate's family on this table as this process fits
    them, each with the exact word for its missing cell."""
    k = n_witnesses(table)
    n = observed_total(table)
    fits = [f for f in (fit_conditional(table, m) for m in model_space(k)) if f.converged]
    best = min((f.bic for f in fits), default=math.inf)
    return [
        {
            "pairs": [list(p) for p in f.pairs],
            "bic_gap": f.bic - best,
            "point": n + f.z0,
            "cell": exact_cell.classify(table, f.pairs),
        }
        for f in fits
        if f.bic - best <= DELTA_BIC
    ]


def _triple(e: Estimate) -> list[float]:
    return [float(e.point), float(e.lo), float(e.hi)]


def four(table: np.ndarray) -> dict:
    """The registered gate and each option on a four-witness table."""
    out = {"registered": _triple(diagnostics.lc_gated(table))}
    for c, fn in exact_gate.CANDIDATES.items():
        out[c] = _triple(fn(table))
    alone = exact_gate.gate(table, "none", "x", DELTA_BIC, exact_gate.TOLERANCE, {})
    out["tolerance_alone"] = _triple(alone)
    return out


def one_replicate(task: tuple[str, int, dict]) -> dict:
    name, rep, state = task
    tables: dict[int, np.ndarray] = {}

    def capture(table: np.ndarray) -> Estimate:
        tables[n_witnesses(table)] = np.array(table)
        n = observed_total(table)
        return Estimate("not_run", n, math.inf, float(n), math.inf, {})

    per_set, gammas = coverage.PER_SET, coverage.ANCHOR_GAMMAS
    coverage.PER_SET, coverage.ANCHOR_GAMMAS = {"lc_gated": capture}, ()
    try:
        rng = np.random.default_rng()
        rng.bit_generator.state = state
        n_true, _ = coverage.run_once(SCENARIOS[name], rng)
    finally:
        coverage.PER_SET, coverage.ANCHOR_GAMMAS = per_set, gammas
    row = {"rep": rep, "n_true": n_true}
    for k, table in sorted(tables.items()):
        row[f"table{k}"] = [int(c) for c in table]
        row[f"supported{k}"] = supported(table)
    if 4 in tables:
        row["four"] = four(tables[4])
    return row


def replicates(name: str, reps: int, seed: int, jobs: int) -> list[dict]:
    index = list(SCENARIOS).index(name)
    states = coverage.stream_states(SCENARIOS[name], index, reps, seed)
    tasks = [(name, rep, state) for rep, state in enumerate(states)]
    if jobs == 1:
        return [one_replicate(t) for t in tasks]
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(one_replicate, tasks, chunksize=5))


def model_spreads(table: np.ndarray, rng: np.random.Generator) -> list[dict]:
    """Each well-supported model of a table with the largest relative move of its point
    over `SPREAD_TRIALS` fits with the last digits moved (the test of D195, by model)."""
    sup = supported(table)
    n = observed_total(table)
    worst = [0.0] * len(sup)
    with oc._jittered(rng):
        for _ in range(SPREAD_TRIALS):
            for i, m in enumerate(sup):
                f = fit_conditional(table, tuple(tuple(p) for p in m["pairs"]))
                if not f.converged or not math.isfinite(f.z0):
                    worst[i] = math.inf
                else:
                    move = abs(n + f.z0 - m["point"]) / max(abs(m["point"]), 1.0)
                    worst[i] = max(worst[i], move)
    return [{**m, "spread": w} for m, w in zip(sup, worst, strict=True)]


def _undefined(sup: list[dict]) -> int:
    return sum(m["cell"] == exact_cell.UNDEFINED for m in sup)


def _words(rows: list[dict], key: str) -> dict:
    """Tables with at least one well-supported model of each word."""
    return {
        w: sum(any(m["cell"] == w for m in r[key]) for r in rows)
        for w in (exact_cell.DEFINED, exact_cell.ZERO, exact_cell.INF, exact_cell.UNDEFINED)
    }


def three_record(name: str, rows: list[dict], choice: dict) -> dict:
    was = choice["sweep"][name]
    here = [r["rep"] for r in rows if _undefined(r["supported3"])]
    moving = was["moving_point_3_witnesses"]["replicates"]
    index = list(SCENARIOS).index(name)
    alone = []
    for r in rows:
        if r["rep"] in moving and r["rep"] not in here:
            rng = np.random.default_rng([oc.JITTER_SEED, index, r["rep"], 7])
            alone.append(
                {
                    "rep": r["rep"],
                    "table": r["table3"],
                    "models": model_spreads(np.array(r["table3"]), rng),
                }
            )
    return {
        "tables": len(rows),
        "with_a_supported_0/0_model": here,
        "equals_the_closed_forms_list": here == was["with_a_supported_0/0_model"],
        "moving_point_replicates": moving,
        "moving_and_no_supported_0/0_model": alone,
        "a_supported_0/0_model_and_not_moving": sorted(set(here) - set(moving)),
        "independence_supported_and_0/0": [
            r["rep"]
            for r in rows
            if any(not m["pairs"] and m["cell"] == exact_cell.UNDEFINED for m in r["supported3"])
        ],
        "tables_with_a_supported_model_of_each_word": _words(rows, "supported3"),
    }


def _est(name: str, row: dict, triple: list[float]) -> Estimate:
    return Estimate(name, observed_total(np.array(row["table4"])), *triple, {})


def _differing(a: dict, b: dict) -> dict:
    return {k: [a[k], b[k]] for k in sorted(a) if a[k] != b.get(k)}


def four_record(name: str, rows: list[dict], choice: dict, committed: dict) -> dict:
    was = choice["sweep"][name]["moving_point_4_witnesses"]
    here = [r["rep"] for r in rows if _undefined(r["supported4"])]
    artifact = committed["scenarios"][name]["estimators"][KEY4]
    out = {
        "tables": len(rows),
        "with_a_supported_0/0_model": here,
        "moving_point_replicates": was["replicates"],
        "equals_the_moving_point_list": here == was["replicates"],
        "a_supported_0/0_model_and_not_moving": sorted(set(here) - set(was["replicates"])),
        "moving_and_no_supported_0/0_model": sorted(set(was["replicates"]) - set(here)),
        "tables_with_a_supported_model_of_each_word": _words(rows, "supported4"),
        "artifact": artifact,
        "summaries": {},
    }
    for c in (*RULES, "tolerance_alone"):
        summary = coverage.summarise([(r["n_true"], _est(c, r, r["four"][c])) for r in rows])
        out["summaries"][c] = {
            "summary": summary,
            "cells_differing_from_the_artifact": _differing(artifact, summary),
        }
    reg = out["summaries"]["registered"]["summary"]
    for c in ("refuse_tolerant", "drop_tolerant", "tolerance_alone"):
        out["summaries"][c]["cells_differing_from_the_registered_gate_here"] = _differing(
            reg, out["summaries"][c]["summary"]
        )

    def bounded(r, c):
        return math.isfinite(r["four"][c][2])

    out["replicates_an_option_decides_otherwise_than_the_registered_gate"] = {
        c: [r["rep"] for r in rows if bounded(r, c) != bounded(r, "registered")]
        for c in ("refuse_tolerant", "drop_tolerant", "tolerance_alone")
    }
    out["replicates_the_options_decide_differently"] = [
        r["rep"] for r in rows if bounded(r, "refuse_tolerant") != bounded(r, "drop_tolerant")
    ]
    out["a_report_of_refuse_tolerant_that_drop_tolerant_does_not_give"] = [
        r["rep"]
        for r in rows
        if bounded(r, "refuse_tolerant")
        and r["four"]["refuse_tolerant"] != r["four"]["drop_tolerant"]
    ]
    out["listed"] = [
        {
            "rep": r["rep"],
            "table": r["table4"],
            "n_true": r["n_true"],
            "supported": r["supported4"],
            **r["four"],
            "drop_tolerant_reports": bounded(r, "drop_tolerant"),
            "drop_tolerant_covers": r["four"]["drop_tolerant"][1]
            <= r["n_true"]
            <= r["four"]["drop_tolerant"][2],
        }
        for r in rows
        if r["rep"] in here
    ]
    return out


# --- three witnesses: the functions against those of the choice record ------------------------


def listed_three(choice: dict, limit: int | None = None) -> dict:
    """On the tables the choice record lists, the functions of `sim_gate_exact_gate` against
    what that record's functions decided."""
    rows = choice["listed"]["rows"][:limit]
    same = {c: 0 for c in exact_gate.CANDIDATES}
    subset = 0
    for row in rows:
        table = np.array(row["table"])
        got = {c: fn(table) for c, fn in exact_gate.CANDIDATES.items()}
        for c, e in got.items():
            same[c] += e.bounded == row["candidates_report"][c]
        r, d = got["refuse_tolerant"], got["drop_tolerant"]
        subset += (not r.bounded) or (d.bounded and _triple(r) == _triple(d))
    return {
        "tables": len(rows),
        "decides_as_the_choice_records_function_on": same,
        "a_report_of_refuse_tolerant_is_a_report_of_drop_tolerant_on": subset,
    }


# --- refusing against dropping, from the tables on record ---------------------------------------


def upper_bound(failures: int, n: int, level: float = LEVEL) -> float | None:
    """The one-sided exact (Clopper-Pearson) upper limit for a rate with `failures` of `n`:
    the p at which seeing so few has probability 1 - level."""
    if n == 0:
        return None
    if failures >= n:
        return 1.0

    def cdf(p: float) -> float:
        return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(failures + 1))

    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) > 1 - level else (lo, mid)
    return hi


def _forfeited(tables: list[dict]) -> dict:
    """`tables`: {reports, covers, width} of `drop_tolerant` on tables `refuse_tolerant`
    refuses for a 0/0."""
    reported = [t for t in tables if t["reports"]]
    missed = sum(not t["covers"] for t in reported)
    widths = sorted(t["width"] for t in reported)
    return {
        "tables_refuse_tolerant_refuses_for_a_0/0": len(tables),
        "of_those_drop_tolerant_reports": len(reported),
        "of_those_the_truth_is_inside": len(reported) - missed,
        "of_those_the_truth_is_outside": missed,
        "widths_min_median_max": [widths[0], statistics.median(widths), widths[-1]]
        if widths
        else None,
        "upper_limit_of_the_rate_outside": upper_bound(missed, len(reported)),
        "level": LEVEL,
    }


def consequences(choice: dict, four_listed: dict) -> dict:
    three = []
    for row in choice["listed"]["rows"]:
        if not row["supported_0/0_models"]:
            continue
        _, lo, hi = row["lc_point_lo_hi"]
        three.append(
            {
                "reports": row["candidates_report"]["drop_tolerant"],
                "covers": lo <= row["n_true"] <= hi,
                "width": hi - lo,
                "refused": not row["candidates_report"]["refuse_tolerant"],
            }
        )
    fours = [
        {
            "reports": t["drop_tolerant_reports"],
            "covers": t["drop_tolerant_covers"],
            "width": t["drop_tolerant"][2] - t["drop_tolerant"][1],
        }
        for sc in four_listed.values()
        for t in sc["listed"]
    ]
    return {
        "three_witnesses": {
            "what": "the tables of the choice record with a well-supported 0/0 model: the "
            "artifact's seed and ten others",
            "refuse_tolerant_refuses_every_one": all(t["refused"] for t in three),
            **_forfeited(three),
        },
        "four_witnesses": {
            "what": "the four-witness tables of the sweep at the artifact's seed with a "
            "well-supported 0/0 model",
            **_forfeited(fours),
        },
    }


# --- the choices ------------------------------------------------------------------------------


def pin_holders() -> dict:
    """The records that pin a file of `src/` by its hash: their `--check` fails once the
    file is edited, which is what choosing to edit it costs."""
    out: dict[str, list[str]] = {}
    for path in sorted((ROOT / "tests" / "fixtures" / "repro").glob("*.json")):
        if path in (OUT, ATTACK, CONSEQUENCES):  # the later records: `_also_pinned`
            continue
        try:
            pins = json.loads(path.read_text()).get("pins")
        except (json.JSONDecodeError, AttributeError):
            continue
        if not isinstance(pins, dict):
            continue
        for rel in pins:
            if rel.startswith("src/"):
                out.setdefault(rel, []).append(path.relative_to(ROOT).as_posix())
    return dict(sorted(out.items()))


def _also_pinned(rel: str) -> str:
    """A sentence for a step, for each later record (D221, D232) that pins `rel`. Those
    records were written after this one and are not in this record's list of holders."""
    out = ""
    for path, entry_no in LATER:
        if path.is_file() and rel in json.loads(path.read_text()).get("pins", {}):
            out += (
                f" `{path.relative_to(ROOT).as_posix()}` ({entry_no}), written after this "
                "record, pins it too and is not in that count."
            )
    return out


def steps(choice: str, doc: dict) -> list[str]:
    """What the owner runs for one choice, in order. Read from the record; nothing is run."""
    if choice not in CHOICES:
        raise ValueError(f"one of {', '.join(CHOICES)}")
    kind, _, rule = choice.partition(":")
    holders = doc["records_that_pin_a_file_of_src"]
    rows = doc["what_holds_an_lc_gated_row"]
    if kind == "leave":
        return [
            "Edit nothing under `src/`, `artifacts/` or `paper/`.",
            f"`uv run python scripts/sim_gate_owner_package.py --apply leave --owner NAME "
            f"--dest DIR` writes `DIR/{ENTRY}`: an entry that closes the question with the "
            "gate left as registered. Read it, change what is wrong, and put it in "
            "`docs/DECISIONS.md` under the next number.",
            "`adopted` stays `null` in every record; `make sim-gate-owner-package-check` "
            "still passes.",
        ]
    fn = exact_gate.CANDIDATES[rule].__name__
    if kind == "new_name":
        return [
            f"`uv run python scripts/sim_gate_owner_package.py --apply {choice} --owner NAME "
            f"--dest .` writes `{'`, `'.join(APPLIED.values())}` (the two modules of "
            f"`scripts/`, one import line changed) and `{ENTRY}`. It refuses if either file "
            "is there, and it edits no file that exists.",
            "Both are new files under `src/lacuna/estimators/`, so "
            "`coverage.source_fingerprint()` changes: a checkpoint of `make sim` written "
            "before is not resumed after.",
            f'Add one line to `coverage.PER_SET`: `"{fn}": gate_exact.{fn},` with the '
            "import beside the others. `src/lacuna/coverage.py` is pinned by "
            f"{len(holders.get('src/lacuna/coverage.py', []))} record(s) "
            f"({', '.join('`' + h + '`' for h in holders.get('src/lacuna/coverage.py', []))}); "
            "each is a record of the tree before the edit and its `--check` says so after."
            + _also_pinned("src/lacuna/coverage.py")
            + " `lc_gated` and `diagnostics.py` are not edited.",
            "`make sim` on a named machine adds the rows `"
            f"{fn}@...` to `artifacts/sim_coverage.json`. Every other row is compared with "
            "the committed one. The three cells of `l0_auditor_copies_trace` under "
            f"`{KEY3}` no rerun gives (D150, D155, D165) are expected to differ and the entry "
            "says so; nothing else may.",
            "The new rows are marked post hoc wherever printed; no registered row, table or "
            "sentence of the paper changes.",
            f"Put `{ENTRY}` in `docs/DECISIONS.md` under the next number, with the machine "
            "and the commit of the run.",
        ]
    return [
        "Not written by this script: it does not edit a registered function. The owner "
        f"replaces the body of `diagnostics.lc_gated` with the rule of `{fn}` "
        "(`scripts/sim_gate_exact_gate.py`), keeping the name `lc_gated` in the estimate.",
        "`src/lacuna/estimators/diagnostics.py` is pinned by "
        f"{len(holders.get('src/lacuna/estimators/diagnostics.py', []))} record(s); each is "
        "made again or kept as a record of the registered gate."
        + _also_pinned("src/lacuna/estimators/diagnostics.py"),
        f"{rows['artifacts']} tracked artifacts hold an `lc_gated` row "
        f"({rows['frozen_or_sealed']} of them under a frozen or sealed path). Each is made "
        "again or named as kept under the registered gate; the sealed ones are not touched.",
        "Every table that prints `lc_gated` is marked post hoc, and the paper says the "
        "registered rule is not the one that ran.",
        "An entry of `docs/DECISIONS.md` with the reversal; `--apply` does not draft it.",
    ]


def attack_criteria() -> dict:
    """The criteria of the attack record (D221), each with the choice it leads to and the
    worlds on record for it and against it; empty if that record is not in the tree."""
    return json.loads(ATTACK.read_text())["criteria"] if ATTACK.is_file() else {}


def _world_counts(c: dict) -> str:
    return (
        f"`{c['world']}`: `refuse_tolerant` refuses "
        f"{c['refuse_tolerant_refuses_for_a_0/0']} tables for a 0/0, `drop_tolerant` reports "
        f"{c['of_those_drop_tolerant_reports']} of them, with the truth inside "
        f"{c['of_those_the_truth_is_inside']} and outside {c['of_those_the_truth_is_outside']}"
    )


def criterion_lines(choice: str, criterion: str | None) -> list[str]:
    """The lines of a draft entry that say what the gate is for, and what the attack record
    holds for and against the criterion that leads to `choice`."""
    crit = attack_criteria()
    if criterion is not None:
        if criterion not in crit:
            raise SystemExit(f"--criterion takes one of: {', '.join(crit) or 'none on record'}")
        if crit[criterion]["choice"] != choice:
            raise SystemExit(
                f"the criterion `{criterion}` leads to `{crit[criterion]['choice']}`, not to "
                f"`{choice}`: nothing written"
            )
    names = [criterion] if criterion else [k for k, c in crit.items() if c["choice"] == choice]
    if not names:
        return [
            "- **Criterion.** What the owner holds the gate to be for: ___. "
            "(`scripts/sim_gate_owner_attack.py --criterion NAME` prints, for a criterion, "
            "the worlds on record for it and against it.)"
        ]
    c = crit[names[0]]
    said = (
        f"{c['says']} (`{names[0]}`)"
        if criterion
        else f"___ (the one that leads here: {c['says']})"
    )
    lines = [f"- **Criterion.** What the owner holds the gate to be for: {said}."]
    worlds = ([("for", c["for"])] if c["for"] else []) + [("against", a) for a in c["against"]]
    if worlds:
        lines.append(
            "- **On worlds built to attack the options** (D221, "
            "`docs/SIM-GATE-OWNER-ATTACK.md`; the worlds are not the registered scenarios). "
            + " ".join(f"On record {side} this choice, {_world_counts(w)}." for side, w in worlds)
            + " The worlds for and against hand the gate tables of the same law; the owner's "
            "reason for holding that the gate meets the one and not the other: ___."
        )
    return lines


def trade_lines(choice: str, cost: str | None, prior: str | None) -> list[str]:
    """The lines of a draft entry on the trade of D232: the owner's weight of a wrong
    bounded report and prior on a world with an unseen share, and what each option costs
    at them on the pairs of worlds on record. Blanks where the owner gave neither; no
    line if that record is not in the tree. States which option is the cheaper on each
    pair and refuses nothing: the values are the owner's and so is the choice."""
    if not CONSEQUENCES.is_file():
        return []
    where = "D232, `docs/SIM-GATE-OWNER-CONSEQUENCES.md`"
    if cost is None and prior is None:
        return [
            f"- **The trade** ({where}). How many right bounded reports the owner would "
            "give up to be spared one wrong one: ___. How likely the owner holds a world "
            "with an unseen share to be, against one with none that hands the gate the "
            "same tables: ___. (`scripts/sim_gate_owner_consequences.py --tradeoff --cost C "
            "--prior P` prints what each option costs at those values.)"
        ]
    if cost is None or prior is None:
        raise SystemExit("--cost and --prior are given together or not at all: nothing written")
    import sim_gate_owner_consequences as cons

    rows = cons.tradeoff_rows(
        json.loads(CONSEQUENCES.read_text()), cons.fraction(cost), cons.fraction(prior)
    )
    said = "; ".join(
        f"`{r['pair']}` ({r['kind']}): `refuse_tolerant` {float(r['refuse_tolerant']):.4g}, "
        f"`drop_tolerant` {float(r['drop_tolerant']):.4g}, the cheaper `{r['cheaper']}`"
        for r in rows
    )
    rule = choice.partition(":")[2]
    count = (
        f" `{rule}` is the cheaper on {sum(r['cheaper'] == rule for r in rows)} of "
        f"{len(rows)} pairs."
        if rule
        else ""
    )
    return [
        f"- **The trade** ({where}). The owner's weight of one wrong bounded report, in "
        f"right ones given up: {cost}. The owner's prior on a world with an unseen share, "
        f"against one with none that hands the gate the same tables: {prior}. What each "
        f"option costs a table at those values, on the pairs of worlds on record: {said}."
        f"{count} The pairs are worlds written to attack the options, not the registered "
        "scenarios; the owner's reason for the two values: ___."
    ]


def entry(
    choice: str,
    owner: str,
    doc: dict,
    criterion: str | None = None,
    cost: str | None = None,
    prior: str | None = None,
) -> str:
    """The entry for the owner to read, correct and sign. A draft: it is not in the log."""
    kind, _, rule = choice.partition(":")
    about = [*criterion_lines(choice, criterion), *trade_lines(choice, cost, prior)]
    c3 = doc["consequences"]["three_witnesses"]
    head = (
        f"**D___. The indeterminate gate: decided by {owner} (DATE UTC).** Drafted by "
        "`scripts/sim_gate_owner_package.py --apply` from "
        "`tests/fixtures/repro/sim_gate_owner_package.json`; it is the owner's when the "
        "owner has read it, filled the number and the date, and committed it. Post hoc.\n\n"
    )
    n3 = sum(len(v["with_a_supported_0/0_model"]) for v in doc["three_witnesses"].values())
    n4 = sum(len(v["with_a_supported_0/0_model"]) for v in doc["four_witnesses"].values())
    if kind == "leave":
        body = [
            "- **Decided.** `lc_gated` stays as registered, with no rule for a 0/0 and no "
            "tolerance. D165, D175, D182, D195, D196 and D206 are the disclosure.",
            "- **What that leaves.** On a table with a well-supported model whose missing "
            "cell is 0/0 the decision is the fit's last digits. "
            f"{n3} three-witness and {n4} four-witness tables of the sweep at the artifact's "
            "seed are such tables.",
            *about,
            "- **Reversal.** A later entry that chooses a rule; the package still runs.",
        ]
    else:
        fn = exact_gate.CANDIDATES[rule].__name__
        body = [
            f"- **Decided.** `{rule}` is added as `{fn}`, a second estimator beside "
            "`lc_gated`, which is not edited. Its rows are post hoc wherever printed.",
            f"- **On what.** Of the {c3['tables_refuse_tolerant_refuses_for_a_0/0']} "
            "three-witness tables on record with a well-supported 0/0 model, "
            f"`drop_tolerant` reports {c3['of_those_drop_tolerant_reports']} and the truth is "
            f"inside {c3['of_those_the_truth_is_inside']}; `refuse_tolerant` reports none. "
            "That count is one scenario's.",
            *about,
            "- **Run.** `make sim` on MACHINE at COMMIT; the registered rows compared with "
            "the committed ones: ___.",
            "- **Reversal.** Remove the two files, the line of `coverage.PER_SET` and the "
            "new rows; `lc_gated` and its rows were never changed.",
        ]
    return head + "\n".join(body) + "\n"


def apply(
    choice: str,
    owner: str,
    dest: Path,
    doc: dict,
    criterion: str | None = None,
    cost: str | None = None,
    prior: str | None = None,
) -> list[str]:
    """Write what `choice` needs under `dest`. Returns the files written. With a
    `criterion` of the attack record the draft states it; one that leads to another choice
    is refused before anything is written. With `cost` and `prior` the draft states the
    owner's two values of D232's trade and what each option costs at them."""
    if choice not in CHOICES:
        raise SystemExit(f"--apply takes one of: {', '.join(CHOICES)}")
    if not owner or not owner.strip():
        raise SystemExit("--apply needs --owner: the choice is the owner's and is signed")
    kind = choice.partition(":")[0]
    if kind == "change_in_place":
        raise SystemExit(
            "change_in_place is not applied by a script: it edits a registered function. "
            "--plan prints its steps."
        )
    problems = check_pins(doc)
    if problems:
        raise SystemExit("the tree is not the record's: " + "; ".join(problems))
    # refuses before any write
    text_of_entry = entry(choice, owner.strip(), doc, criterion, cost, prior)
    written = []
    if kind == "new_name":
        targets = {src: dest / rel for src, rel in APPLIED.items()}
        there = [t for t in targets.values() if t.exists()]
        if there:
            raise SystemExit(f"already there, nothing written: {', '.join(map(str, there))}")
        for src, target in targets.items():
            text = (ROOT / src).read_text()
            if src.endswith("exact_gate.py"):
                if text.count(IMPORT_IN_SCRIPTS) != 1:
                    raise SystemExit(f"{src}: the import line to change was not found once")
                text = text.replace(IMPORT_IN_SCRIPTS, IMPORT_IN_SRC)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
            written.append(str(target))
    dest.mkdir(parents=True, exist_ok=True)
    (dest / ENTRY).write_text(text_of_entry)
    written.append(str(dest / ENTRY))
    return written


# --- the record -------------------------------------------------------------------------------

LIMITS = [
    "One machine, one kernel, one run. The fits that say which models are well supported "
    "are this machine's; the exact test itself fits nothing and is the same everywhere.",
    "The exact test is compared with the closed form on three witnesses, on every pattern "
    "of zeros. On four there is no closed form to compare it with; that it is the same "
    "notion there rests on the argument in `scripts/sim_gate_exact_cell.py`, which nobody "
    "but its author has read.",
    "The four-witness tables are those of the one scenario of the sweep that has a fourth "
    "witness, at the artifact's seed. No other seed and no kernel was run on four, and the "
    "moved digits on four are the choice record's, on its own three tables.",
    "`estimators/stratified.py` and `thinning.py` call the gate on tables made from "
    "episodes; none of those tables is classified here.",
    "The count of what refusing gives up is over tables selected for having a well-supported "
    "0/0 model, in one scenario; the limit on the rate outside is for tables like those and "
    "is not a statement about any other.",
    "The functions are in `scripts/`, not in `src/`, not in `coverage.PER_SET`; `make sim` "
    "was not run with them and no artifact holds a row of theirs. `--apply` was run into a "
    "temporary directory by the tests and nowhere else.",
    "Which of the two rules a gate should follow is not decided by any number here. The "
    "page says which is the conservative one and in what sense, and what it costs.",
]


def check_pins(doc: dict) -> list[str]:
    return [
        f"{rel} is not the file this record was made from"
        for rel, was in doc["pins"].items()
        if oc.sha256(rel) != was
    ]


def build(choice: dict, three: dict, fours: dict, listed: dict) -> dict:
    holders = oc.consumers()
    every3 = all(v["equals_the_closed_forms_list"] for v in three.values())
    every4 = all(v["equals_the_moving_point_list"] for v in fours.values())
    cons = consequences(choice, fours)
    subset_four = not any(
        v["a_report_of_refuse_tolerant_that_drop_tolerant_does_not_give"] for v in fours.values()
    )
    return {
        "about": "Written by scripts/sim_gate_owner_package.py (D206). An exact test for a "
        "missing cell that is 0/0, for any number of witnesses; the sweep's three- and "
        "four-witness tables under it; what refusing gives up against dropping; the "
        "owner's choices as commands. Post hoc. Adopts none: no estimator, artifact, table "
        "or frozen file is changed.",
        "commit": oc._commit(),
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "reps": choice["reps"],
        "seed": choice["seed"],
        "adopted": None,
        "decided_by": None,
        "pins": {rel: oc.sha256(rel) for rel in PINNED},
        "exact_test": exact_cell.exhaustive_three(gi.closed_form),
        "three_witnesses": three,
        "three_witness_summary": {
            "tables": sum(v["tables"] for v in three.values()),
            EVERY3: every3,
            "moving_and_no_supported_0/0_model": {
                k: [r["rep"] for r in v["moving_and_no_supported_0/0_model"]]
                for k, v in three.items()
                if v["moving_and_no_supported_0/0_model"]
            },
            "independence_supported_and_0/0": sum(
                len(v["independence_supported_and_0/0"]) for v in three.values()
            ),
        },
        "four_witnesses": fours,
        "four_witness_summary": {
            "tables": sum(v["tables"] for v in fours.values()),
            "the_exact_lists_equal_the_moving_point_lists": every4,
        },
        "listed_three_witness_tables": listed,
        "consequences": cons,
        "conservative": {
            "sense": "every table `refuse_tolerant` reports, `drop_tolerant` reports with the "
            "same interval; so it never reports where the other refuses, and no table can "
            "be missed by it and covered by the other",
            "holds_on_the_listed_three_witness_tables": listed[
                "a_report_of_refuse_tolerant_is_a_report_of_drop_tolerant_on"
            ]
            == listed["tables"],
            "holds_on_the_four_witness_tables": subset_four,
            "rule": "refuse_tolerant",
            "name": "new_name",
            "is_a_choice": False,
        },
        "what_holds_an_lc_gated_row": {
            "artifacts": len(holders["artifacts_holding_a_row"]),
            "frozen_or_sealed": len(holders["of_those_frozen_or_sealed"]),
            "calls_in_src": holders["calls_in_src"],
        },
        "records_that_pin_a_file_of_src": pin_holders(),
        "choices": list(CHOICES),
        "default": "leave",
        "limits": LIMITS,
    }


def dump(v: dict) -> str:
    return json.dumps(gi._clean(v), indent=1, allow_nan=False) + "\n"


def run(jobs: int, names: list[str] | None = None, reps: int | None = None) -> dict:
    choice = json.loads(CHOICE.read_text())
    committed = json.loads(SIM.read_text())
    three, fours = {}, {}
    for name in names or list(SCENARIOS):
        rows = replicates(name, reps or choice["reps"], choice["seed"], jobs)
        three[name] = three_record(name, rows, choice)
        if SCENARIOS[name].k == 4:
            fours[name] = four_record(name, rows, choice, committed)
        print(name, three[name]["with_a_supported_0/0_model"], flush=True)
    return json.loads(dump(build(choice, three, fours, listed_three(choice))))


# --- the page ---------------------------------------------------------------------------------


def _pairs(pairs: list) -> str:
    return "independence" if not pairs else " ".join(f"({a},{b})" for a, b in pairs)


def _cells(cells: dict) -> str:
    return "; ".join(f"`{k}` {a} to {b}" for k, (a, b) in cells.items()) or "none"


def _pct(v: float | None) -> str:
    return "none" if v is None else f"{100 * v:.2f}%"


def _forfeit_line(c: dict) -> str:
    return oc._row(
        [
            c["tables_refuse_tolerant_refuses_for_a_0/0"],
            c["of_those_drop_tolerant_reports"],
            c["of_those_the_truth_is_inside"],
            c["of_those_the_truth_is_outside"],
            "none"
            if not c["widths_min_median_max"]
            else "{:g} / {:g} / {:g}".format(*c["widths_min_median_max"]),
            _pct(c["upper_limit_of_the_rate_outside"]),
        ]
    )


def page(doc: dict) -> str:
    ex, m = doc["exact_test"], doc["machine"]
    s3 = doc["three_witness_summary"]
    cons, safe = doc["consequences"], doc["conservative"]
    out = [
        "# The indeterminate gate: the sweep read exactly, and the owner's choice as commands",
        "",
        "Written by `scripts/sim_gate_owner_package.py` from "
        "`tests/fixtures/repro/sim_gate_owner_package.json`; not edited by hand "
        "(`tests/test_sim_gate_owner_package.py` builds it again). Post hoc. **No option is "
        "adopted**: `adopted` is `null` here and in the records this one follows, and no "
        "estimator, artifact, table or frozen file is changed. It follows "
        "`docs/SIM-GATE-OWNER-CHOICE.md`, which left two options and nothing on four "
        "witnesses. The entry is D206 of `docs/DECISIONS.md`.",
        "",
        f"{doc['reps']} replicates per scenario, seed {doc['seed']}; commit "
        f"`{doc['commit'][:7]}`, {m['system']} {m['machine']}, Python {m['python']}, numpy "
        f"{m['numpy']}, one kernel.",
        "",
        "## 1. A test for a 0/0 that needs no closed form and no fit",
        "",
        "`scripts/sim_gate_exact_cell.py` decides in fractions whether a model's fitted "
        "missing cell is defined, from which observed cells are zero and nothing else: "
        "`defined`, `zero` (it goes to zero), `inf` (it grows without limit) or `0/0` (the "
        "data do not say). It is written for any number of witnesses. On three, the closed "
        "form of `scripts/sim_gate_indeterminate.py` gives the same four cases, and the two "
        f"were compared on every pattern of zeros: {ex['patterns']} patterns, "
        f"{ex['models_with_a_closed_form']} models with a closed form, {ex['agree']} of "
        f"{ex['comparisons']} the same"
        + (
            "."
            if not ex["disagreements"]
            else f"; {len(ex['disagreements'])} differ and are in the record."
        ),
        "",
        "Independence has no closed form, so the earlier records could not ask it. The exact "
        "test can: over the same patterns its missing cell is "
        + ", ".join(f"`{w}` on {n}" for w, n in ex["independence"].items())
        + f". In the sweep, tables where independence is well supported and 0/0: "
        f"{s3['independence_supported_and_0/0']}.",
        "",
        "## 2. Three witnesses: the whole sweep",
        "",
        oc._row(
            [
                "scenario",
                "tables",
                "a well-supported 0/0 model (exact)",
                "the closed form's list",
                "the moving-point test's list",
                "tables with a well-supported model that is `zero` / `inf`",
            ]
        ),
        oc._row(["---"] * 6),
    ]
    for name, v in doc["three_witnesses"].items():
        w = v["tables_with_a_supported_model_of_each_word"]
        out.append(
            oc._row(
                [
                    name,
                    v["tables"],
                    v["with_a_supported_0/0_model"] or "none",
                    "the same" if v["equals_the_closed_forms_list"] else "differs",
                    v["moving_point_replicates"] or "none",
                    f"{w['zero']} / {w['inf']}",
                ]
            )
        )
    out += [
        "",
        f"Over {s3['tables']} tables the exact test names the closed form's replicates in "
        f"every scenario: {oc._yn(s3[EVERY3])}.",
        "",
    ]
    for name, v in doc["three_witnesses"].items():
        for r in v["moving_and_no_supported_0/0_model"]:
            moved = [
                x
                for x in r["models"]
                if isinstance(x["spread"], str) or x["spread"] > oc.SPREAD_LINE
            ]
            words = sorted({x["cell"] for x in moved})
            out += [
                f"**Replicate {r['rep']} of `{name}`**, which the moving-point test named and "
                f"the closed form did not (D196 did not look into why). Table {r['table']}. "
                "Its well-supported models, each with the largest relative move of its point "
                f"over {SPREAD_TRIALS} fits with the last digits moved (the line is "
                f"{oc.SPREAD_LINE:g}; drawn again here, so the figures are not D196's):",
                "",
                oc._row(["model", "BIC above the best", "point here", "missing cell", "move"]),
                oc._row(["---"] * 5),
                *(
                    oc._row(
                        [
                            _pairs(x["pairs"]),
                            f"{x['bic_gap']:.3g}",
                            f"{x['point']:.6g}",
                            f"`{x['cell']}`",
                            x["spread"] if isinstance(x["spread"], str) else f"{x['spread']:.3g}",
                        ]
                    )
                    for x in r["models"]
                ),
                "",
                f"No well-supported model there is `0/0`. Models over the line: {len(moved)}"
                + (
                    f", with missing cell {', '.join('`' + w + '`' for w in words)}."
                    if moved
                    else " in this draw of the moved digits."
                ),
                "",
            ]
    out += [
        "So a moving point is not a 0/0, and the moving-point test should not be read as one. "
        "It is not needed any more: the exact test asks the question itself.",
        "",
        "## 3. Four witnesses",
        "",
    ]
    for name, v in doc["four_witnesses"].items():
        w = v["tables_with_a_supported_model_of_each_word"]
        diff = v["replicates_an_option_decides_otherwise_than_the_registered_gate"]
        out += [
            f"`{name}`, {v['tables']} tables of `{KEY4}`. A well-supported 0/0 model, by the "
            f"exact test: replicates {v['with_a_supported_0/0_model'] or 'none'}. The "
            f"moving-point test of the choice record: {v['moving_point_replicates'] or 'none'}; "
            f"the same list: {oc._yn(v['equals_the_moving_point_list'])} (a well-supported "
            f"0/0 model and not moving: {v['a_supported_0/0_model_and_not_moving'] or 'none'}; "
            f"moving and no well-supported 0/0 model: "
            f"{v['moving_and_no_supported_0/0_model'] or 'none'}). Tables with a "
            f"well-supported model that is `zero`: {w['zero']}; `inf`: {w['inf']}.",
            "",
            "The registered gate and the two options, each handed to `coverage.run_once`'s "
            "four-witness tables and summarised by `coverage.summarise`:",
            "",
            oc._row(
                [
                    "gate",
                    "coverage",
                    "unbounded",
                    "mean width",
                    "finite points",
                    "differs from the artifact",
                    "differs from the registered gate here",
                    "replicates decided otherwise than the registered gate",
                ]
            ),
            oc._row(["---"] * 8),
        ]
        for c, s in v["summaries"].items():
            sm = s["summary"]
            out.append(
                oc._row(
                    [
                        f"`{c}`",
                        sm["coverage"],
                        sm["unbounded_rate"],
                        sm["mean_width"],
                        sm["finite_points"],
                        _cells(s["cells_differing_from_the_artifact"]),
                        "-"
                        if c == "registered"
                        else _cells(s["cells_differing_from_the_registered_gate_here"]),
                        "-" if c == "registered" else (diff[c] or "none"),
                    ]
                )
            )
        out += [
            "",
            "`tolerance_alone` is the registered gate with the tolerance at the ends of the "
            "interval and no rule for a 0/0. The tables with a well-supported 0/0 model:",
            "",
            oc._row(
                [
                    "replicate",
                    "truth",
                    "well-supported models",
                    "of them 0/0",
                    "registered",
                    "`refuse_tolerant`",
                    "`drop_tolerant`",
                    "truth inside `drop_tolerant`'s",
                ]
            ),
            oc._row(["---"] * 8),
        ]
        for t in v["listed"]:

            def show(tr):
                return "refuses" if isinstance(tr[2], str) else f"{tr[1]:g} to {tr[2]:g}"

            out.append(
                oc._row(
                    [
                        t["rep"],
                        t["n_true"],
                        len(t["supported"]),
                        _undefined(t["supported"]),
                        show(t["registered"]),
                        show(t["refuse_tolerant"]),
                        show(t["drop_tolerant"]),
                        oc._yn(t["drop_tolerant_covers"]) if t["drop_tolerant_reports"] else "-",
                    ]
                )
            )
        out.append("")
    c3, c4 = cons["three_witnesses"], cons["four_witnesses"]
    out += [
        "## 4. Refusing against dropping",
        "",
        "**What can be said without a table.** If no well-supported model is 0/0, the two "
        "rules read the same models and decide the same. If one is, `refuse_tolerant` "
        "refuses. So every table `refuse_tolerant` reports, `drop_tolerant` reports, with the "
        "same latent-class interval; `refuse_tolerant` can never report where the other "
        "refuses, and can never miss the truth where the other covers it. Counted: on the "
        f"{doc['listed_three_witness_tables']['tables']} listed three-witness tables this holds "
        f"on {doc['listed_three_witness_tables'][SUBSET]}; "
        f"on the four-witness tables: {oc._yn(safe['holds_on_the_four_witness_tables'])}. The "
        "functions of this page decide as the choice record's on "
        + " and ".join(
            f"{n} (`{c}`)"
            for c, n in doc["listed_three_witness_tables"][
                "decides_as_the_choice_records_function_on"
            ].items()
        )
        + " of them.",
        "",
        "**What refusing gives up.** The tables `refuse_tolerant` refuses for a 0/0, and what "
        "`drop_tolerant` does with them. The last column is the exact one-sided "
        f"{100 * c3['level']:g}% upper limit for the rate at which a report on such a table "
        "would have the truth outside, given the count before it.",
        "",
        oc._row(
            [
                "tables",
                "refused by `refuse_tolerant` for a 0/0",
                "`drop_tolerant` reports",
                "truth inside",
                "truth outside",
                "width min / median / max",
                "upper limit of the rate outside",
            ]
        ),
        oc._row(["---"] * 7),
        "| three witnesses, eleven seeds |" + _forfeit_line(c3)[1:],
        "| four witnesses, the artifact's seed |" + _forfeit_line(c4)[1:],
        "",
        "A refusal reports the floor, `union_bound`: at least the observed count and nothing "
        "more. So on these tables `refuse_tolerant` gives the floor where `drop_tolerant` "
        "gives an interval, and on the tables on record no interval given up was wrong. That "
        "is a count over tables chosen for having such a model, in one scenario. It does not "
        "show that dropping is safe elsewhere, and the scenario's coverage is the same under "
        "both (`docs/SIM-GATE-OWNER-DECISION.md`, section 3).",
        "",
        "## 5. The conservative option, and what it is not",
        "",
        f"In one exact sense `{safe['rule']}` is the conservative rule: {safe['sense']}. "
        f"Under `{safe['name']}` no registered row moves. So if the owner's criterion is "
        "that the gate never reports a count while a well-supported model says nothing about "
        f"the missing cell, the choice is `{safe['name']}:{safe['rule']}`, and it now runs "
        "on four witnesses as on three. If the criterion is that no report be given up "
        "without evidence it would have been wrong, the table of section 4 is the evidence "
        "and the choice is `new_name:drop_tolerant`. Which criterion a gate is for is not a "
        "number, and this page does not choose: `conservative.is_a_choice` is `false` in the "
        "record.",
        "",
        "The table of section 4 is one scenario's. `docs/SIM-GATE-OWNER-ATTACK.md` (D221), "
        "written after this record, runs both options on worlds built against each: on one "
        "of them most of the reports `drop_tolerant` gives where `refuse_tolerant` refuses "
        "have the truth outside, on another most have it inside, and the two worlds hand the gate "
        "tables of the same law. So the count of section 4 is evidence about "
        "`l0_auditor_copies_trace` and not about the rule, and neither criterion is settled "
        "by a count. `--apply CHOICE --criterion NAME` writes the criterion into the draft "
        "entry with what that record holds for it and against it, and refuses a criterion "
        "that leads to another choice.",
        "",
        "`docs/SIM-GATE-OWNER-CONSEQUENCES.md` (D232), written after both, adds worlds with "
        "other counts of actions and with a fourth witness, reads every gate against "
        "`union_bound`, and states the choice as a trade: `refuse_tolerant` gives up the "
        "reports of `drop_tolerant` that would have been right and is spared the ones that "
        "would have been wrong. It gives the prior on a world with an unseen share at "
        "which the two cost the same for a stated weight of a wrong report, and proposes "
        "neither a weight nor a prior. `--apply CHOICE --cost C --prior P` writes the "
        "owner's two values into the draft entry with what each option costs at them, and "
        "says on how many of the pairs on record the choice is the cheaper; it refuses "
        "nothing on that count, since the values and the choice are both the owner's.",
        "",
        "## 6. The choices, as commands",
        "",
        f"Until the owner signs one, `{doc['default']}` holds: nothing is changed.",
        "",
    ]
    for c in doc["choices"]:
        out += [f"### `{c}`", ""]
        out += [f"{i}. {s}" for i, s in enumerate(steps(c, doc), 1)]
        out += [
            "",
            f"`uv run python scripts/sim_gate_owner_package.py --plan {c}` prints these.",
            "",
        ]
    out += [
        "## 7. The unreproduced values stay unreproduced",
        "",
        "Nothing here explains the three cells of `l0_auditor_copies_trace` under "
        f"`{KEY3}` that no rerun gives (D150, D155, D165), and adopting either rule would "
        "replace them, not explain them. On four witnesses the registered gate, run here, "
        "differs from the artifact's row by: "
        + "; ".join(
            f"`{name}`: "
            + _cells(v["summaries"]["registered"]["cells_differing_from_the_artifact"])
            for name, v in doc["four_witnesses"].items()
        )
        + ".",
        "",
        "## Limits of this evidence",
        "",
        *(f"- {line}" for line in doc["limits"]),
    ]
    return "\n".join(out) + "\n"


# --- check, and the command line ---------------------------------------------------------------


def check(limit: int | None = 12) -> list[str]:
    """The parts that take a minute, made again: the pins, the page, the exact test against
    the closed form, the counts read from the choice record, the four-witness tables with
    a 0/0, and the first `limit` listed three-witness tables. No sweep is run."""
    if not OUT.is_file():
        return [f"{OUT.name} is not there: run the script"]
    doc = json.loads(OUT.read_text())
    problems = check_pins(doc)
    if doc["adopted"] is not None or doc["decided_by"] is not None:
        problems.append("the record says an option was adopted; the page assumes none")
    if not PAGE.is_file() or PAGE.read_text() != page(doc):
        problems.append(f"{PAGE.name} is not the record's page: run the script with --report")
    if exact_cell.exhaustive_three(gi.closed_form) != doc["exact_test"]:
        problems.append("the exact test against the closed form is not the record's")
    choice = json.loads(CHOICE.read_text())
    if json.loads(dump(consequences(choice, doc["four_witnesses"]))) != doc["consequences"]:
        problems.append("the counts of section 4 are not the record's")
    if pin_holders() != doc["records_that_pin_a_file_of_src"]:
        problems.append("the records that pin a file of src/ are not the record's list")
    for name, v in doc["four_witnesses"].items():
        for t in v["listed"]:
            table = np.array(t["table"])
            if not _undefined(supported(table)):
                problems.append(f"{name} rep {t['rep']}: no well-supported 0/0 model here")
            if json.loads(dump(four(table))) != {k: t[k] for k in four(table)}:
                problems.append(f"{name} rep {t['rep']}: a gate decides otherwise here")
    again = listed_three(choice, limit)
    was = doc["listed_three_witness_tables"]
    if limit is None and again != was:
        problems.append("the listed three-witness tables are not decided as recorded")
    if any(
        n != again["tables"] for n in again["decides_as_the_choice_records_function_on"].values()
    ):
        problems.append("a function decides otherwise than the choice record's on a listed table")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--report", action="store_true", help="write the page from the record")
    ap.add_argument("--check", action="store_true", help="the parts that take a minute")
    ap.add_argument("--plan", metavar="CHOICE", help="print the steps of one choice")
    ap.add_argument("--apply", metavar="CHOICE", help="write the files of one choice")
    ap.add_argument("--owner", help="who chooses; --apply refuses without it")
    ap.add_argument(
        "--criterion",
        help="with --apply: what the owner holds the gate to be for, a criterion of "
        "scripts/sim_gate_owner_attack.py; one that leads to another choice is refused",
    )
    ap.add_argument(
        "--cost",
        help="with --apply: the owner's weight of one wrong bounded report, in right ones "
        "given up (scripts/sim_gate_owner_consequences.py --tradeoff); a number or a fraction",
    )
    ap.add_argument(
        "--prior",
        help="with --apply and --cost: the owner's prior on a world with an unseen share",
    )
    ap.add_argument("--dest", type=Path, help="where --apply writes; it has no default")
    ap.add_argument("--scenario", action="append", help="for a trial run; writes nothing")
    ap.add_argument("--reps", type=int, help="for a trial run; writes nothing")
    args = ap.parse_args(argv)
    if args.check:
        problems = check()
        for p in problems:
            print(p)
        print("check: " + ("FAIL" if problems else "pass"))
        return 1 if problems else 0
    if args.report:
        PAGE.write_text(page(json.loads(OUT.read_text())))
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    if args.plan:
        doc = json.loads(OUT.read_text())
        for i, s in enumerate(steps(args.plan, doc), 1):
            print(f"{i}. {s}")
        return 0
    if args.apply:
        if args.dest is None:
            raise SystemExit("--apply needs --dest: it writes nowhere by default")
        doc = json.loads(OUT.read_text())
        for path in apply(
            args.apply, args.owner or "", args.dest, doc, args.criterion, args.cost, args.prior
        ):
            print(f"wrote {path}")
        print("nothing is adopted until the entry is in docs/DECISIONS.md, signed")
        return 0
    doc = run(args.jobs, args.scenario, args.reps)
    if args.scenario or args.reps:
        print(dump(doc))
        return 0
    OUT.write_text(dump(doc))
    PAGE.write_text(page(doc))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
