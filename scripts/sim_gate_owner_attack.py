#!/usr/bin/env python3
"""The two options left for the indeterminate gate, attacked on worlds built for it (D221).

`docs/SIM-GATE-OWNER-PACKAGE.md` counted what `refuse_tolerant` gives up against
`drop_tolerant` on the tables on record: every interval given up had the truth inside. All
of those tables are one scenario's. This script asks what the count is elsewhere, on small
worlds written down here for the purpose, and it is an attack on both options: one world
is built so that dropping reports a wrong interval, one so that refusing gives up a right
one, and the two hand the gate the same tables.

A world is a mixture of kinds of action; within a kind the three witnesses are
independent, each with its own rate. Rates are fractions, so a world's cell probabilities
are exact. Three parts:

- the family: three worlds whose observed cells have the same law and whose unseen share
  differs (0, 1/12, 9/20). Given the count seen, a table has the same probability in each,
  so no rule that reads the table can tell them apart; this is checked in fractions.
- seeded: REPS tables of each world drawn from `numpy.random.default_rng([SEED, i])`,
  each run through the registered gate, the two options and the floor.
- exact: every table of the family with at most EXACT_N actions is decided once, and each
  family world's rates are sums of exact multinomial probabilities over them. No draw.

Nothing here is an estimator; the worlds are not in `lacuna.sim.SCENARIOS`, not in the
sweep and in no artifact. Post hoc. Adopts none: no estimator, artifact, table or frozen
file is changed, and `adopted` is null in the record.

For the owner, beside the record and its page:
  --table 0,10,10,40,0,10,0,40   what each gate does with one table (cell 0 is not read)
  --world NAME --reps R --seed S a trial run of one world; writes nothing
  --criterion NAME               the choice a criterion leads to, with what the record
                                 holds for it and against it, and the package's command
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import platform
import statistics
import subprocess
import sys
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import product
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_gate_exact_cell as exact_cell  # noqa: E402
import sim_gate_exact_gate as exact_gate  # noqa: E402

from lacuna import coverage  # noqa: E402
from lacuna.estimators import Estimate, baselines, diagnostics  # noqa: E402
from lacuna.estimators.diagnostics import DELTA_BIC  # noqa: E402
from lacuna.estimators.loglinear import fit_conditional, model_space  # noqa: E402
from lacuna.histories import n_witnesses, observed_total  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_attack.json"
PAGE = ROOT / "docs" / "SIM-GATE-OWNER-ATTACK.md"
PACKAGE = "scripts/sim_gate_owner_package.py"
PINNED = (
    "src/lacuna/estimators/diagnostics.py",
    "src/lacuna/estimators/loglinear.py",
    "src/lacuna/estimators/latent_class.py",
    "src/lacuna/estimators/baselines.py",
    "scripts/sim_gate_exact_cell.py",
    "scripts/sim_gate_exact_gate.py",
)
SEED = 2026
REPS = 200
EXACT_N = 8
LEVEL = 0.95
LISTED = 4  # tables of each world that --check decides again

REPORTS = "reports"
REASONS = {
    "a well-supported model is unbounded": "unbounded",
    "well-supported models fall outside the lc interval": "outside",
    "a well-supported model's missing cell is 0/0": "0/0",
    "no model is left": "no model",
}
GATES = ("registered", "tolerance_alone", "refuse_tolerant", "drop_tolerant")
# Every table carries the floor (AGENTS.md rule 5) and `lc`, the estimate the gate is for.
ROWS = ("trust_trace", "union_count", "union_bound", "lc", *GATES)
ROW_NAMES = {"registered": "lc_gated (registered)"}


# --- the worlds ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Kind:
    weight: F
    rates: tuple[F, F, F]  # the rate at which each witness sees an action of this kind


@dataclass(frozen=True)
class World:
    name: str
    n_actions: int
    kinds: tuple[Kind, ...]
    built_against: str  # the option this world is an attack on, or "neither"
    note: str

    def probs(self) -> list[F]:
        """The eight cell probabilities, cell 0 the unseen one, in fractions."""
        total = sum(k.weight for k in self.kinds)
        p = [F(0)] * 8
        for k in self.kinds:
            for h in range(8):
                q = k.weight / total
                for j in range(3):
                    q *= k.rates[j] if (h >> j) & 1 else 1 - k.rates[j]
                p[h] += q
        return p

    def observed_law(self) -> list[F]:
        """The law of a seen action over the seven observed cells."""
        p = self.probs()
        return [c / (1 - p[0]) for c in p[1:]]


# What witness 0 can reach it always sees; witness 1 sees four in five of it and witness 2
# half, and witness 2 sees nothing else. So cells 4 and 6 are empty by construction and
# the model that conditions on witness 0 has a 0/0 for its missing cell on every table.
_IN = (F(1), F(4, 5), F(1, 2))


def _reach(name, n, w_in, w_out, out_1, out_2, against, note) -> World:
    return World(name, n, (Kind(w_in, _IN), Kind(w_out, (F(0), out_1, out_2))), against, note)


WORLDS: dict[str, World] = {
    w.name: w
    for w in (
        _reach(
            "reach_unseen",
            200,
            F(1, 2),
            F(1, 2),
            F(1, 10),
            F(0),
            "drop_tolerant",
            "Half the actions are out of witness 0's reach, and witness 1 sees one in ten "
            "of those: 9/20 of all actions are seen by nobody.",
        ),
        _reach(
            "reach_half_seen",
            120,
            F(10, 12),
            F(2, 12),
            F(1, 2),
            F(0),
            "neither",
            "A sixth of the actions are out of witness 0's reach, and witness 1 sees half "
            "of those: 1/12 of all actions are seen by nobody.",
        ),
        _reach(
            "reach_all_seen",
            110,
            F(10, 11),
            F(1, 11),
            F(1),
            F(0),
            "refuse_tolerant",
            "An eleventh of the actions are out of witness 0's reach, and witness 1 sees "
            "every one of those: nothing is unseen and the count seen is the truth.",
        ),
        _reach(
            "reach_unseen_leak",
            200,
            F(1, 2),
            F(1, 2),
            F(1, 10),
            F(1, 100),
            "neither",
            "`reach_unseen` with witness 2 seeing one in a hundred of what is out of "
            "witness 0's reach: cell 4 is no longer empty by construction.",
        ),
        _reach(
            "reach_all_seen_leak",
            110,
            F(10, 11),
            F(1, 11),
            F(1),
            F(1, 10),
            "neither",
            "`reach_all_seen` with witness 2 seeing one in ten of what is out of witness "
            "0's reach: cell 6 is no longer empty by construction.",
        ),
        World(
            "near_complete_trace",
            60,
            (Kind(F(1), (F(97, 100), F(9, 10), F(9, 10))),),
            "refuse_tolerant",
            "Three independent witnesses, the first near complete, sixty actions: no cell "
            "is empty by construction, and zeros come from the draw.",
        ),
    )
}
FAMILY = ("reach_unseen", "reach_half_seen", "reach_all_seen")
# The exact part: a family world's unseen share with a number of actions of at most EXACT_N.
EXACT_WORLDS = {"reach_unseen": 8, "reach_half_seen": 8, "reach_all_seen": 8}

CRITERIA = {
    "never_report_on_a_0/0": {
        "says": "the gate never reports a count while a well-supported model says nothing "
        "about the missing cell",
        "choice": "new_name:refuse_tolerant",
        "for": "reach_unseen",
        "against": ("reach_all_seen", "near_complete_trace"),
    },
    "no_report_given_up_unless_shown_wrong": {
        "says": "no report is given up without evidence that it would have been wrong",
        "choice": "new_name:drop_tolerant",
        "for": "reach_all_seen",
        "against": ("reach_unseen",),
    },
    "nothing_changes_without_a_signature": {
        "says": "the registered gate stays as it is until the owner signs a change",
        "choice": "leave",
        "for": None,
        "against": (),
    },
}


def family_has_one_observed_law() -> bool:
    laws = [WORLDS[n].observed_law() for n in FAMILY]
    return all(law == laws[0] for law in laws)


# --- one table ------------------------------------------------------------------------------


def _word(e: Estimate) -> str:
    return REASONS[e.detail["refused"]] if "refused" in e.detail else REPORTS


def decide(table) -> dict:
    """The latent-class interval of a table and what each gate does with it. The
    latent-class fit is a function of the table and is run once: the registered function
    is handed that answer in the place of a second run of the same fit."""
    t = np.array(table, dtype=np.int64)
    t[0] = 0
    out: dict = {}
    fns = {
        "tolerance_alone": lambda c: exact_gate.gate(
            c, "none", "x", DELTA_BIC, exact_gate.TOLERANCE, {}
        ),
        **exact_gate.CANDIDATES,
    }
    for name, fn in fns.items():
        out[name] = fn(t)
    lc = exact_gate._lc(t, {})
    kept = diagnostics.latent_class
    diagnostics.latent_class = lambda counts, **kw: lc
    try:
        out["registered"] = diagnostics.lc_gated(t)
    finally:
        diagnostics.latent_class = kept
    for name, e in out.items():
        if _word(e) == REPORTS and (e.point, e.lo, e.hi) != (lc.point, lc.lo, lc.hi):
            raise AssertionError(f"{name} reports an interval that is not lc's")
    fits = [f for f in (fit_conditional(t, m) for m in model_space(n_witnesses(t))) if f.converged]
    best = min((f.bic for f in fits), default=math.inf)
    sup = [f for f in fits if f.bic - best <= DELTA_BIC]
    words = [exact_cell.classify(t, f.pairs) for f in sup]
    return {
        "lc": [float(lc.point), float(lc.lo), float(lc.hi)],
        **{g: _word(out[g]) for g in GATES},
        "supported": len(sup),
        "supported_0/0": words.count(exact_cell.UNDEFINED),
    }


def _decide_many(tables: list[list[int]]) -> list[dict]:
    return [decide(t) for t in tables]


def decide_all(tables: list[list[int]], jobs: int) -> list[dict]:
    if jobs <= 1 or len(tables) < 8:
        return _decide_many(tables)
    size = max(1, min(25, len(tables) // (jobs * 4)))
    chunks = [tables[i : i + size] for i in range(0, len(tables), size)]
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        return [row for part in pool.map(_decide_many, chunks) for row in part]


def estimates(table: list[int], d: dict) -> dict[str, Estimate]:
    """An `Estimate` for every row of a table of this page, from a decision."""
    t = np.array(table, dtype=np.int64)
    t[0] = 0
    n = observed_total(t)
    point, lo, hi = d["lc"]
    out = {
        "trust_trace": baselines.trust_trace(t),
        "union_count": baselines.union_count(t),
        "union_bound": baselines.union_bound(t),
        "lc": Estimate("lc", n, point, lo, hi),
    }
    for g in GATES:
        if d[g] == REPORTS:
            out[g] = Estimate(g, n, point, lo, hi)
        else:
            out[g] = Estimate(g, n, math.inf, float(n), math.inf)
    return out


# --- seeded ---------------------------------------------------------------------------------


def draws(name: str, reps: int, seed: int) -> list[list[int]]:
    """`reps` full tables of a world, cell 0 the truth's unseen count."""
    w = WORLDS[name]
    rng = np.random.default_rng([seed, list(WORLDS).index(name)])
    p = np.array([float(c) for c in w.probs()])
    return [[int(c) for c in rng.multinomial(w.n_actions, p)] for _ in range(reps)]


def clopper_pearson(k: int, n: int, level: float = LEVEL) -> list[float] | None:
    """The one-sided exact limits for a rate with `k` of `n`: [lower, upper], each at
    `level` on its own."""
    if n == 0:
        return None

    def upper(failures: int) -> float:
        if failures >= n:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            tail = sum(math.comb(n, i) * mid**i * (1 - mid) ** (n - i) for i in range(failures + 1))
            lo, hi = (mid, hi) if tail > 1 - level else (lo, mid)
        return hi

    return [round(1 - upper(n - k), 6), round(upper(k), 6)]


def consequences(rows: list[dict]) -> dict:
    """What separates the two options on these tables. `rows`: {n_true, table, decision}."""
    refused = [r for r in rows if r["decision"]["refuse_tolerant"] == "0/0"]
    reported = [r for r in refused if r["decision"]["drop_tolerant"] == REPORTS]
    inside = [
        r for r in reported if r["decision"]["lc"][1] <= r["n_true"] <= r["decision"]["lc"][2]
    ]
    widths = sorted(r["decision"]["lc"][2] - r["decision"]["lc"][1] for r in reported)
    # how far the truth is beyond the interval: above the upper end, or (negative) below
    # the lower end
    above = sorted(
        r["n_true"] - r["decision"]["lc"][2]
        for r in reported
        if r["n_true"] > r["decision"]["lc"][2]
    )
    below = sorted(
        r["n_true"] - r["decision"]["lc"][1]
        for r in reported
        if r["n_true"] < r["decision"]["lc"][1]
    )
    short = sorted(below + above)
    return {
        "tables": len(rows),
        "refuse_tolerant_refuses_for_a_0/0": len(refused),
        "of_those_drop_tolerant_reports": len(reported),
        "of_those_the_truth_is_inside": len(inside),
        "of_those_the_truth_is_outside": len(reported) - len(inside),
        "rate_outside_one_sided_limits": clopper_pearson(
            len(reported) - len(inside), len(reported)
        ),
        "level": LEVEL,
        "widths_min_median_max": [widths[0], statistics.median(widths), widths[-1]]
        if widths
        else None,
        "of_the_outside_truth_above_the_upper_end": len(above),
        "of_the_outside_truth_below_the_lower_end": len(below),
        "truth_beyond_the_interval_by_min_median_max": [
            short[0],
            statistics.median(short),
            short[-1],
        ]
        if short
        else None,
        "a_report_of_refuse_tolerant_that_drop_tolerant_does_not_give": sum(
            r["decision"]["refuse_tolerant"] == REPORTS
            and r["decision"]["drop_tolerant"] != REPORTS
            for r in rows
        ),
        "registered_reports_where_refuse_tolerant_refuses_for_a_0/0": sum(
            r["decision"]["registered"] == REPORTS for r in refused
        ),
        "decisions": {
            g: {
                word: sum(r["decision"][g] == word for r in rows)
                for word in (REPORTS, *REASONS.values())
            }
            for g in GATES
        },
    }


def seeded_world(name: str, reps: int, seed: int, jobs: int) -> dict:
    w = WORLDS[name]
    full = draws(name, reps, seed)
    decisions = decide_all(full, jobs)
    rows = [
        {"rep": i, "n_true": sum(t), "table": [0, *t[1:]], "decision": d}
        for i, (t, d) in enumerate(zip(full, decisions, strict=True))
    ]
    per: dict[str, list] = {r: [] for r in ROWS}
    for r in rows:
        for key, e in estimates(r["table"], r["decision"]).items():
            per[key].append((r["n_true"], e))
    p = w.probs()
    return {
        "n_actions": w.n_actions,
        "built_against": w.built_against,
        "note": w.note,
        "cell_probabilities": [str(c) for c in p],
        "unseen_share": str(p[0]),
        "reps": reps,
        "seed": [seed, list(WORLDS).index(name)],
        "estimators": {k: coverage.summarise(v) for k, v in per.items()},
        "consequences": consequences(rows),
        "rows": rows,
    }


# --- exact ----------------------------------------------------------------------------------


def family_cells() -> list[int]:
    """The observed cells a family world can fill."""
    p = WORLDS[FAMILY[0]].probs()
    return [h for h in range(1, 8) if p[h] > 0]


def exact_tables(n_max: int) -> list[list[int]]:
    """Every table of the family's cells with at most `n_max` actions seen, cell 0 zero."""
    cells = family_cells()
    out = []
    for counts in product(range(n_max + 1), repeat=len(cells)):
        if sum(counts) <= n_max:
            t = [0] * 8
            for h, c in zip(cells, counts, strict=True):
                t[h] = c
            out.append(t)
    return out


def probability(table: list[int], n_actions: int, p: list[F]) -> F:
    """The multinomial probability of an observed table when `n_actions` happened."""
    unseen = n_actions - sum(table[1:])
    if unseen < 0:
        return F(0)
    q = F(math.factorial(n_actions), math.factorial(unseen)) * p[0] ** unseen
    for h in range(1, 8):
        if table[h]:
            q = q * p[h] ** table[h] / math.factorial(table[h])
        # a cell of probability zero with a count of zero contributes 1
    return q


def exact_world(name: str, n_actions: int, tables: list[list[int]], decisions: list[dict]) -> dict:
    """A family world's rates with `n_actions` actions: sums of exact probabilities."""
    p = WORLDS[name].probs()
    acc = {r: {"cover": F(0), "bounded": F(0), "width": F(0)} for r in ROWS}
    sep = {"refused": F(0), "reported": F(0), "inside": F(0), "outside": F(0)}
    total = F(0)
    for t, d in zip(tables, decisions, strict=True):
        q = probability(t, n_actions, p)
        if q == 0:
            continue
        total += q
        for key, e in estimates(t, d).items():
            a = acc[key]
            if e.covers(n_actions):
                a["cover"] += q
            if e.bounded:
                a["bounded"] += q
                a["width"] += q * F(e.width)
        if d["refuse_tolerant"] == "0/0":
            sep["refused"] += q
            if d["drop_tolerant"] == REPORTS:
                sep["reported"] += q
                inside = d["lc"][1] <= n_actions <= d["lc"][2]
                sep["inside" if inside else "outside"] += q
    if total != 1:
        raise AssertionError(f"{name}: the tables' probabilities sum to {total}")
    return {
        "n_actions": n_actions,
        "unseen_share": str(p[0]),
        "tables_with_a_probability": sum(probability(t, n_actions, p) > 0 for t in tables),
        "estimators": {
            key: {
                "coverage": round(float(a["cover"]), 6),
                "unbounded_rate": round(float(1 - a["bounded"]), 6),
                "mean_width": round(float(a["width"] / a["bounded"]), 4) if a["bounded"] else None,
            }
            for key, a in acc.items()
        },
        "probability_refuse_tolerant_refuses_for_a_0/0": round(float(sep["refused"]), 6),
        "probability_drop_tolerant_reports_there": round(float(sep["reported"]), 6),
        "of_it_the_truth_is_inside": round(float(sep["inside"]), 6),
        "of_it_the_truth_is_outside": round(float(sep["outside"]), 6),
    }


def exact_part(n_max: int, jobs: int) -> dict:
    tables = exact_tables(n_max)
    decisions = decide_all(tables, jobs)
    cells = family_cells()
    return {
        "n_max": n_max,
        "cells": cells,
        "tables": len(tables),
        "worlds": {
            name: exact_world(name, n, tables, decisions)
            for name, n in EXACT_WORLDS.items()
            if n <= n_max
        },
        # One line a table: the counts of `cells`, lc's point, lower and upper end, then
        # the word of each gate in the order of `gates`, then well-supported models and
        # how many of them are 0/0.
        "gates": list(GATES),
        "rows": [
            [
                *[t[h] for h in cells],
                *d["lc"],
                *[d[g] for g in GATES],
                d["supported"],
                d["supported_0/0"],
            ]
            for t, d in zip(tables, decisions, strict=True)
        ],
    }


def exact_rows(part: dict) -> tuple[list[list[int]], list[dict]]:
    """The tables and decisions of the record's exact part."""
    cells, k = part["cells"], len(part["cells"])
    tables, decisions = [], []
    for row in part["rows"]:
        t = [0] * 8
        for h, c in zip(cells, row[:k], strict=True):
            t[h] = c
        lc = [math.inf if v == "inf" else float(v) for v in row[k : k + 3]]
        words = row[k + 3 : k + 3 + len(GATES)]
        tables.append(t)
        decisions.append(
            {
                "lc": lc,
                **dict(zip(GATES, words, strict=True)),
                "supported": row[-2],
                "supported_0/0": row[-1],
            }
        )
    return tables, decisions


# --- the record -----------------------------------------------------------------------------


def sha256(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _commit() -> str:
    got = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return got.stdout.strip()


def _clean(v):
    """JSON has no infinity: a non-finite number is written as its name."""
    if isinstance(v, float) and not math.isfinite(v):
        return "nan" if math.isnan(v) else ("inf" if v > 0 else "-inf")
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def dump(v: dict) -> str:
    """One line for a list of plain values, so that a table of the record is a line."""

    def enc(x, depth: int) -> str:
        pad = " " * depth
        if isinstance(x, dict):
            if not x:
                return "{}"
            body = ",\n".join(f"{pad} {json.dumps(k)}: {enc(y, depth + 1)}" for k, y in x.items())
            return "{\n" + body + "\n" + pad + "}"
        if isinstance(x, list) and any(isinstance(y, (dict, list)) for y in x):
            body = ",\n".join(f"{pad} {enc(y, depth + 1)}" for y in x)
            return "[\n" + body + "\n" + pad + "]"
        return json.dumps(x, allow_nan=False)

    return enc(_clean(v), 0) + "\n"


def criteria(seeded: dict, exact: dict) -> dict:
    """Each criterion with the choice it leads to and what the record holds on each side."""
    out = {}
    for name, c in CRITERIA.items():

        def cell(world: str) -> dict:
            s = seeded[world]["consequences"]
            return {
                "world": world,
                "refuse_tolerant_refuses_for_a_0/0": s["refuse_tolerant_refuses_for_a_0/0"],
                "of_those_drop_tolerant_reports": s["of_those_drop_tolerant_reports"],
                "of_those_the_truth_is_inside": s["of_those_the_truth_is_inside"],
                "of_those_the_truth_is_outside": s["of_those_the_truth_is_outside"],
            }

        out[name] = {
            "says": c["says"],
            "choice": c["choice"],
            "for": cell(c["for"]) if c["for"] and c["for"] in seeded else None,
            "against": [cell(w) for w in c["against"] if w in seeded],
        }
    return out


LIMITS = [
    "The worlds were written to attack the two options, after the options and their counts "
    "on the sweep were known. They are not the registered scenarios and nothing says an "
    "agent run looks like any of them; what they show is what each option does when such "
    "a world is the case, not how often it is.",
    "The family's worlds have two cells empty by construction. A 0/0 that comes from the "
    "draw is in `near_complete_trace` and in the sweep's `l0_auditor_copies_trace` only.",
    "Three witnesses. No world here has a fourth, and `estimators/stratified.py` and "
    "`thinning.py`, which call the gate on tables made from episodes, are not run.",
    "One machine, one kernel, one run. Which models are well supported, and the "
    "latent-class interval, are this machine's fits; D165 found the registered gate's "
    "decision on a 0/0 to depend on the fit's last digits, so the row `lc_gated "
    "(registered)` is this machine's on such tables. The exact test fits nothing.",
    "The exact part's probabilities are exact for the decisions on record; the decisions "
    "themselves come from the fits. Its worlds have eight actions, where the "
    "latent-class interval and the BIC line behave as they do on very small tables and "
    "not as on the sweep's two hundred.",
    "The registered function is run with the latent-class answer of the same table handed "
    "to it, not with a second run of the fit; `tests/test_sim_gate_owner_attack.py` "
    "compares the two on listed tables.",
    "Which criterion a gate is for is not a number. This page gives each criterion the "
    "world that speaks for it and the world that speaks against it, and does not choose.",
]


def build(seeded: dict, exact: dict) -> dict:
    return {
        "about": "Written by scripts/sim_gate_owner_attack.py (D221). The two options left "
        "for the indeterminate gate, run on small worlds built to attack each: seeded "
        "draws, and an exact enumeration of a family of worlds that hand the gate the same "
        "tables. Post hoc. Adopts none: no estimator, artifact, table or frozen file is "
        "changed.",
        "commit": _commit(),
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "adopted": None,
        "decided_by": None,
        "pins": {rel: sha256(rel) for rel in PINNED},
        "seed": SEED,
        "reps": REPS,
        "family": {
            "worlds": list(FAMILY),
            "observed_law": [str(c) for c in WORLDS[FAMILY[0]].observed_law()],
            "the_same_observed_law_in_every_world": family_has_one_observed_law(),
            "unseen_share": {n: str(WORLDS[n].probs()[0]) for n in FAMILY},
        },
        "seeded": seeded,
        "exact": exact,
        "criteria": criteria(seeded, exact),
        "default": "leave",
        "limits": LIMITS,
    }


def run(jobs: int, names: list[str] | None, reps: int, seed: int, n_max: int) -> dict:
    seeded = {}
    for name in names or list(WORLDS):
        seeded[name] = seeded_world(name, reps, seed, jobs)
        print(name, seeded[name]["consequences"]["decisions"]["drop_tolerant"], flush=True)
    exact = exact_part(n_max, jobs) if n_max else {}
    return json.loads(dump(build(seeded, exact)))


# --- the page -------------------------------------------------------------------------------


def _n(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{100 * v:.2f}%"


def _triple(v) -> str:
    return "-" if v is None else " / ".join(_n(x) for x in v)


def _limits(v) -> str:
    return "-" if v is None else f"{_pct(v[0])} to {_pct(v[1])}"


def _beside(seeded: dict, name: str, cell: int) -> str:
    """A sentence: what the gates did on a leak world's tables whose `cell` is filled."""
    rows = [r for r in seeded[name]["rows"] if r["table"][cell] > 0]
    same = sum(len({r["decision"][g] for g in GATES}) == 1 for r in rows)
    words = {
        word: sum(r["decision"]["registered"] == word for r in rows)
        for word in (REPORTS, *REASONS.values())
    }
    return (
        f"In `{name}` cell {cell} is filled on {len(rows)} of {len(seeded[name]['rows'])} "
        f"tables; the four gates decide alike on {same} of them, and the registered gate "
        f"reports on {words[REPORTS]}, refuses for an unbounded model on "
        f"{words['unbounded']} and for a point outside the interval on {words['outside']}."
    )


def _summary_table(est: dict, exact: bool) -> list[str]:
    if exact:
        head = "| estimator | coverage | unbounded | mean width where bounded |"
        rule = "| --- | --- | --- | --- |"
    else:
        head = (
            "| estimator | coverage | its Monte Carlo error | unbounded "
            "| mean width where bounded | finite points |"
        )
        rule = "| --- | --- | --- | --- | --- | --- |"
    out = [head, rule]
    for key in ROWS:
        e = est[key]
        name = f"`{ROW_NAMES.get(key, key)}`"
        if exact:
            out.append(
                f"| {name} | {_n(e['coverage'])} | {_n(e['unbounded_rate'])} "
                f"| {_n(e['mean_width'])} |"
            )
        else:
            out.append(
                f"| {name} | {_n(e['coverage'])} | {_n(e['coverage_mcse'])} | "
                f"{_n(e['unbounded_rate'])} | {_n(e['mean_width'])} | {e['finite_points']} |"
            )
    return out


def _criterion_cell(c: dict | None) -> str:
    if c is None:
        return "-"
    return (
        f"`{c['world']}`: {c['refuse_tolerant_refuses_for_a_0/0']} refused for a 0/0, "
        f"`drop_tolerant` reports {c['of_those_drop_tolerant_reports']} of them, truth "
        f"inside {c['of_those_the_truth_is_inside']}, outside "
        f"{c['of_those_the_truth_is_outside']}"
    )


def page(doc: dict) -> str:
    m = doc["machine"]
    fam = doc["family"]
    seeded = doc["seeded"]
    exact = doc["exact"]
    L = [
        "# The indeterminate gate: the two options attacked on worlds built for it",
        "",
        "Written by `scripts/sim_gate_owner_attack.py` from "
        "`tests/fixtures/repro/sim_gate_owner_attack.json`; not edited by hand "
        "(`tests/test_sim_gate_owner_attack.py` builds it again). Post hoc. **No option is "
        "adopted**: `adopted` is `null` here and in the records this one follows, and no "
        "estimator, artifact, table or frozen file is changed. It follows "
        "`docs/SIM-GATE-OWNER-PACKAGE.md`, whose count of what `refuse_tolerant` gives up "
        "(no interval given up was wrong) is over one scenario's tables. The entry is D221 "
        "of `docs/DECISIONS.md`.",
        "",
        f"{doc['reps']} tables per world, seed {doc['seed']}; commit `{doc['commit'][:7]}`, "
        f"{m['system']} {m['machine']}, Python {m['python']}, numpy {m['numpy']}, one kernel. "
        "The worlds are written in the script, in fractions; they are not the registered "
        "scenarios, they are in no sweep and no artifact, and they were built after the "
        "options were known, to attack them.",
        "",
        "## 1. The worlds",
        "",
        "A world is a mixture of kinds of action; within a kind the three witnesses are "
        "independent. In the `reach_*` worlds witness 0 sees everything in its reach, "
        "witness 1 sees four in five of that and witness 2 half, and witness 2 sees nothing "
        "out of witness 0's reach. So cells 4 and 6 are empty by construction, and the model "
        "that conditions on witness 0, `(0,1) (0,2)`, has a 0/0 for its missing cell on "
        "every table. The worlds differ in how much of what is out of reach witness 1 sees.",
        "",
        "| world | actions | unseen share | built against | what it is |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, w in seeded.items():
        against = f"`{w['built_against']}`" if w["built_against"] != "neither" else "neither"
        L.append(f"| `{name}` | {w['n_actions']} | {w['unseen_share']} | {against} | {w['note']} |")
    L += [
        "",
        "## 2. Three worlds the table cannot tell apart",
        "",
        f"`{'`, `'.join(fam['worlds'])}` have unseen shares "
        f"{', '.join(fam['unseen_share'][n] for n in fam['worlds'])}. The law of a seen "
        f"action over the seven observed cells is {', '.join(fam['observed_law'])} in each: "
        f"the same in every world, compared in fractions: "
        f"{'yes' if fam['the_same_observed_law_in_every_world'] else 'NO'}. So given the "
        "count seen, a table has the same probability in each world, and the numbers of "
        "actions are chosen so that the expected count seen is the same. A rule that reads "
        "the table decides the same in all three. What differs is whether the decision is "
        "right.",
        "",
    ]
    L += [
        "## 3. Seeded draws",
        "",
        "Every row is `coverage.summarise` over the world's tables. A refusal reports the "
        "floor, `union_bound`: it covers and says nothing, so a gate that refuses on every "
        "table has coverage 1 and no bounded interval.",
        "",
    ]
    for name, w in seeded.items():
        L += [f"### `{name}`", "", w["note"], ""]
        L += _summary_table(w["estimators"], exact=False)
        L.append("")
    L += [
        "## 4. What separates the two options",
        "",
        "The tables `refuse_tolerant` refuses for a 0/0, and what `drop_tolerant` does with "
        "them. The limits are the exact one-sided 95% lower and upper limits for the rate at "
        "which a report of `drop_tolerant` on such a table of that world has the truth "
        "outside. The distance beyond the interval is positive where the truth is above the "
        "upper end and negative where it is below the lower end (the latent-class interval "
        "can start above the count seen, and then misses a world in which nothing is "
        "unseen).",
        "",
        "| world | tables | refused by `refuse_tolerant` for a 0/0 | `drop_tolerant` reports | "
        "truth inside | truth outside | limits of the rate outside | width min / median / max "
        "| outside: above the upper end | outside: below the lower end "
        "| truth beyond the interval by min / median / max | the registered gate reports "
        "on the refused |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, w in seeded.items():
        c = w["consequences"]
        L.append(
            f"| `{name}` | {c['tables']} | {c['refuse_tolerant_refuses_for_a_0/0']} | "
            f"{c['of_those_drop_tolerant_reports']} | {c['of_those_the_truth_is_inside']} | "
            f"{c['of_those_the_truth_is_outside']} | "
            f"{_limits(c['rate_outside_one_sided_limits'])} | "
            f"{_triple(c['widths_min_median_max'])} | "
            f"{c['of_the_outside_truth_above_the_upper_end']} | "
            f"{c['of_the_outside_truth_below_the_lower_end']} | "
            f"{_triple(c['truth_beyond_the_interval_by_min_median_max'])} | "
            f"{c['registered_reports_where_refuse_tolerant_refuses_for_a_0/0']} |"
        )
    never = sum(
        w["consequences"]["a_report_of_refuse_tolerant_that_drop_tolerant_does_not_give"]
        for w in seeded.values()
    )
    L += [
        "",
        f"Reports of `refuse_tolerant` that `drop_tolerant` does not give, over every world: "
        f"{never}. What each gate did, by world (`reports`, or the reason it refused):",
        "",
        "| world | gate | reports | unbounded model | outside the interval | 0/0 | no model left |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, w in seeded.items():
        for g in GATES:
            d = w["consequences"]["decisions"][g]
            L.append(
                f"| `{name}` | `{ROW_NAMES.get(g, g)}` | {d['reports']} | {d['unbounded']} | "
                f"{d['outside']} | {d['0/0']} | {d['no model']} |"
            )
    L.append("")
    if exact:
        L += [
            "## 5. The family, exactly",
            "",
            f"Every table of the family's cells ({', '.join(str(c) for c in exact['cells'])}) "
            f"with at most {exact['n_max']} actions seen: {exact['tables']} tables, each "
            "decided once and listed in the record. A world's rates are sums of the exact "
            "multinomial probabilities of those tables; nothing is drawn. These are very "
            "small worlds, and the figures are for them and not for the worlds of section 3.",
            "",
        ]
        for name, w in exact["worlds"].items():
            L += [
                f"### `{name}` with {w['n_actions']} actions (unseen share {w['unseen_share']}; "
                f"{w['tables_with_a_probability']} tables have a probability)",
                "",
            ]
            L += _summary_table(w["estimators"], exact=True)
            L += [
                "",
                f"Probability that `refuse_tolerant` refuses for a 0/0: "
                f"{_n(w['probability_refuse_tolerant_refuses_for_a_0/0'])}. That "
                f"`drop_tolerant` reports on such a table: "
                f"{_n(w['probability_drop_tolerant_reports_there'])}, of which the truth is "
                f"inside with probability {_n(w['of_it_the_truth_is_inside'])} and outside "
                f"with probability {_n(w['of_it_the_truth_is_outside'])}.",
                "",
            ]
    L += [
        "## 6. The criterion each option serves",
        "",
        "`docs/SIM-GATE-OWNER-PACKAGE.md` section 5 gave two criteria. Each now has a world "
        "on record that speaks for it and one that speaks against it (seeded counts, "
        "section 4):",
        "",
        "| criterion | what it says | the choice it leads to | a world where that choice is "
        "right | worlds where it costs |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, c in doc["criteria"].items():
        against = "; ".join(_criterion_cell(a) for a in c["against"]) or "-"
        L.append(
            f"| `{name}` | {c['says']} | `{c['choice']}` | {_criterion_cell(c['for'])} "
            f"| {against} |"
        )
    L += [
        "",
        "Read with section 2: the world that speaks for one criterion and the world that "
        "speaks against it hand the gate tables of the same law. No count on tables can say "
        "which of the two the gate will meet. `refuse_tolerant` is the rule for an owner who "
        "holds that an empty pair of cells may be a blind spot (what one witness cannot "
        "reach, another may not see either), and who accepts the floor on tables where the "
        "first witness was in fact complete. `drop_tolerant` is the rule for an owner who "
        "holds that the empty cells mean the first witness is complete, and who accepts a "
        "bounded interval that is wrong when they do not. The package's count, in which no "
        "interval given up was wrong, is over the sweep's `l0_auditor_copies_trace`; this "
        "record does not run that scenario and says nothing of why.",
        "",
        "The leak worlds say what happens beside the 0/0, on the tables where the cell "
        "the leak fills is not empty and the model's missing cell is no longer 0/0. "
        + _beside(seeded, "reach_unseen_leak", 4)
        + " "
        + _beside(seeded, "reach_all_seen_leak", 6)
        + " The counts of section 4 for the two leak worlds are what each option does on "
        "the tables that stay 0/0.",
        "",
        "## 7. For the owner, as commands",
        "",
        "Nothing here adopts an option, and until the owner signs one `leave` holds.",
        "",
        "- `uv run python scripts/sim_gate_owner_attack.py --table 0,10,10,40,0,10,0,40` "
        "prints what the registered gate and each option do with one table of three or four "
        "witnesses (cell 0 is not read), with the well-supported models and the exact word "
        "for each one's missing cell.",
        "- `uv run python scripts/sim_gate_owner_attack.py --world NAME --reps R --seed S` "
        "runs one world of section 1 again with another seed and prints its tables of "
        "sections 3 and 4; it writes nothing.",
        "- `uv run python scripts/sim_gate_owner_attack.py --criterion NAME` prints the "
        "choice a criterion of section 6 leads to, the counts for and against it, and the "
        f"command of `{PACKAGE}` that plans that choice.",
        f"- The choice itself is made with `{PACKAGE} --plan CHOICE` and `--apply CHOICE "
        "--owner NAME --dest DIR`, as `docs/SIM-GATE-OWNER-PACKAGE.md` section 6 says; this "
        "script writes no file of a choice.",
        "",
        "## Limits of this evidence",
        "",
    ]
    L += [f"- {s}" for s in doc["limits"]]
    return "\n".join(L) + "\n"


# --- check, and the command line -------------------------------------------------------------


def check_pins(doc: dict) -> list[str]:
    return [
        f"{rel} is not the file this record was made from"
        for rel, was in doc["pins"].items()
        if sha256(rel) != was
    ]


def resummarise(doc: dict) -> dict:
    """The record with section 4's counts and the criteria made again from the decisions
    on record. No fit is run and no decision changes."""
    for w in doc["seeded"].values():
        clean = [
            {**r, "decision": {**r["decision"], "lc": [_inf(v) for v in r["decision"]["lc"]]}}
            for r in w["rows"]
        ]
        w["consequences"] = consequences(clean)
    doc["criteria"] = criteria(doc["seeded"], doc["exact"])
    return json.loads(dump(doc))


def check(listed: int = LISTED) -> list[str]:
    """The parts that take a minute, made again: the pins, the page, the family's law, each
    world's draws and summaries from the decisions on record, the exact part's sums, and
    the gates on the first `listed` tables of each world and of the exact part's tables
    with a 0/0. No world is run whole."""
    if not OUT.is_file():
        return [f"{OUT.name} is not there: run the script"]
    doc = json.loads(OUT.read_text())
    problems = check_pins(doc)
    if doc["adopted"] is not None or doc["decided_by"] is not None:
        problems.append("the record says an option was adopted; the page assumes none")
    if not PAGE.is_file() or PAGE.read_text() != page(doc):
        problems.append(f"{PAGE.name} is not the record's page: run the script with --report")
    if (
        not family_has_one_observed_law()
        or not doc["family"]["the_same_observed_law_in_every_world"]
    ):
        problems.append("the family's worlds do not have one observed law")
    for name, w in doc["seeded"].items():
        full = draws(name, w["reps"], doc["seed"])
        rows = w["rows"]
        if [[0, *t[1:]] for t in full] != [r["table"] for r in rows] or [sum(t) for t in full] != [
            r["n_true"] for r in rows
        ]:
            problems.append(f"{name}: the seed does not draw the tables on record")
            continue
        clean = [
            {**r, "decision": {**r["decision"], "lc": [_inf(v) for v in r["decision"]["lc"]]}}
            for r in rows
        ]
        per: dict[str, list] = {r: [] for r in ROWS}
        for r in clean:
            for key, e in estimates(r["table"], r["decision"]).items():
                per[key].append((r["n_true"], e))
        if json.loads(dump({k: coverage.summarise(v) for k, v in per.items()})) != w["estimators"]:
            problems.append(f"{name}: the summaries are not those of the decisions on record")
        if json.loads(dump(consequences(clean))) != w["consequences"]:
            problems.append(f"{name}: the counts of section 4 are not the record's")
        for r in rows[:listed]:
            if json.loads(dump(decide(r["table"]))) != r["decision"]:
                problems.append(f"{name} rep {r['rep']}: a gate decides otherwise here")
    exact = doc["exact"]
    if exact:
        tables, decisions = exact_rows(exact)
        if tables != exact_tables(exact["n_max"]):
            problems.append("the exact part's tables are not every table of the family")
        for name, w in exact["worlds"].items():
            again = exact_world(name, w["n_actions"], tables, decisions)
            if json.loads(dump(again)) != w:
                problems.append(f"exact {name}: the sums are not the record's")
        with_00 = [
            (t, d) for t, d in zip(tables, decisions, strict=True) if d["refuse_tolerant"] == "0/0"
        ]
        step = max(1, len(with_00) // max(1, listed))
        for t, d in with_00[::step][:listed]:
            if json.loads(dump(decide(t))) != json.loads(dump(d)):
                problems.append(f"exact table {t}: a gate decides otherwise here")
    if json.loads(dump(criteria(doc["seeded"], exact))) != doc["criteria"]:
        problems.append("the criteria's counts are not the record's")
    return problems


def _inf(v):
    return math.inf if v == "inf" else v


def show_table(text: str) -> str:
    table = [int(c) for c in text.replace(" ", "").split(",")]
    t = np.array(table, dtype=np.int64)
    k = n_witnesses(t)
    t[0] = 0
    d = decide(t)
    n = observed_total(t)
    fits = [f for f in (fit_conditional(t, m) for m in model_space(k)) if f.converged]
    best = min((f.bic for f in fits), default=math.inf)
    lines = [
        f"table {[int(c) for c in t]}: {k} witnesses, {n} seen",
        f"lc: point {_n(d['lc'][0])}, interval {_n(d['lc'][1])} to {_n(d['lc'][2])}",
        "well-supported models (BIC above the best, point, missing cell):",
    ]
    for f in fits:
        if f.bic - best <= DELTA_BIC:
            pairs = " ".join(f"({a},{b})" for a, b in f.pairs) or "independence"
            lines.append(
                f"  {pairs}: {f.bic - best:.3g}, {_n(float(n + f.z0))}, "
                f"{exact_cell.classify(t, f.pairs)}"
            )
    for g in GATES:
        word = d[g]
        lines.append(
            f"{ROW_NAMES.get(g, g)}: "
            + (
                f"reports {_n(d['lc'][1])} to {_n(d['lc'][2])}"
                if word == REPORTS
                else f"refuses ({word}); the floor, at least {n}"
            )
        )
    lines.append("nothing is adopted; this prints and writes nothing")
    return "\n".join(lines)


def show_criterion(name: str, doc: dict) -> str:
    if name not in doc["criteria"]:
        raise SystemExit(f"a criterion of: {', '.join(doc['criteria'])}")
    c = doc["criteria"][name]
    lines = [
        f"criterion: {c['says']}",
        f"the choice it leads to: {c['choice']}",
        f"on record for it: {_criterion_cell(c['for'])}",
    ]
    lines += [f"on record against it: {_criterion_cell(a)}" for a in c["against"]] or [
        "on record against it: -"
    ]
    lines += [
        f"to see the steps: uv run python {PACKAGE} --plan {c['choice']}",
        "nothing is adopted: `adopted` is null in the record, and a choice is the owner's "
        "signed entry in docs/DECISIONS.md",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--report", action="store_true", help="write the page from the record")
    ap.add_argument("--check", action="store_true", help="the parts that take a minute")
    ap.add_argument(
        "--resummarise",
        action="store_true",
        help="section 4's counts and the page again from the decisions on record; no fit",
    )
    ap.add_argument("--table", metavar="CELLS", help="what each gate does with one table")
    ap.add_argument("--criterion", metavar="NAME", help=f"one of: {', '.join(CRITERIA)}")
    ap.add_argument("--world", action="append", help="a trial run of a world; writes nothing")
    ap.add_argument("--reps", type=int, help="for a trial run; writes nothing")
    ap.add_argument("--seed", type=int, help="for a trial run; writes nothing")
    ap.add_argument("--exact-n", type=int, help="for a trial run; writes nothing")
    args = ap.parse_args(argv)
    if args.check:
        problems = check()
        for p in problems:
            print(p)
        print("check: " + ("FAIL" if problems else "pass"))
        return 1 if problems else 0
    if args.resummarise:
        doc = resummarise(json.loads(OUT.read_text()))
        OUT.write_text(dump(doc))
        PAGE.write_text(page(doc))
        print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
        return 0
    if args.report:
        PAGE.write_text(page(json.loads(OUT.read_text())))
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    if args.table:
        print(show_table(args.table))
        return 0
    if args.criterion:
        print(show_criterion(args.criterion, json.loads(OUT.read_text())))
        return 0
    trial = bool(args.world or args.reps or args.seed is not None or args.exact_n is not None)
    if trial:
        doc = run(
            args.jobs,
            args.world,
            args.reps or REPS,
            SEED if args.seed is None else args.seed,
            args.exact_n or 0,
        )
        for w in doc["seeded"].values():
            w.pop("rows")
        doc["exact"].pop("rows", None)
        print(dump(doc))
        return 0
    doc = run(args.jobs, None, REPS, SEED, EXACT_N)
    OUT.write_text(dump(doc))
    PAGE.write_text(page(doc))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
