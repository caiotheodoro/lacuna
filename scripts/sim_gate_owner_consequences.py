#!/usr/bin/env python3
"""What each option for the indeterminate gate costs, on more worlds and against the floor (D232).

`docs/SIM-GATE-OWNER-ATTACK.md` (D221) ran `refuse_tolerant` and `drop_tolerant` on six
worlds of three witnesses and found that a pair of them hands the gate tables of one law
while the right decision differs. It left three things out, which its own limits name or
its page does not carry: a fourth witness, a count of actions other than the one it drew
at, and a statement of the choice in something an owner can weigh. This script adds them.

- more worlds, seeded: the D221 pair at a fifth and at four times its count of actions;
  the same pair with four witnesses; a world in which no cell is empty by construction
  and much is unseen, written against reading `refuse_tolerant` as a guarantee; a world of
  independent witnesses in which the 0/0 comes from the draw and the latent-class model
  is true, written against `refuse_tolerant` where much is unseen.
- more worlds, exact: the family of D221 at every unseen share of a grid and three counts
  of actions, as sums of exact multinomial probabilities over the decisions D221's record
  already holds. No fit is run for them.
- the ledger against the floor: for every world of D221 and of this record, how many
  tables each gate says more than `union_bound` on and is right, says more and is wrong,
  or says what the floor says; and `lacuna.floor.against_union_bound`'s reading of it.
- the trade: for each pair of worlds with one observed law, the prior on the world with
  the unseen share at which the two options cost the same, for a stated weight of a wrong
  bounded report against a right one given up. The weight and the prior are the owner's
  and no value of either is on record; `--tradeoff --cost C --prior P` prints the two
  costs for any pair of values and writes nothing.

Nothing here is an estimator; the worlds are not in `lacuna.sim.SCENARIOS`, not in the
sweep and in no artifact. Post hoc. Adopts none: no estimator, artifact, table or frozen
file is changed, and `adopted` is null in the record.

For the owner, beside the record and its page:
  --tradeoff --cost C --prior P [--pair NAME]  the two options' costs at the owner's values
  --world NAME --reps R --seed S               a trial run of one world; writes nothing
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from dataclasses import dataclass
from fractions import Fraction as F
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_gate_owner_attack as atk  # noqa: E402

from lacuna import coverage  # noqa: E402
from lacuna.floor import against_union_bound  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_consequences.json"
PAGE = ROOT / "docs" / "SIM-GATE-OWNER-CONSEQUENCES.md"
ATTACK = "tests/fixtures/repro/sim_gate_owner_attack.json"
PINNED = (*atk.PINNED, "scripts/sim_gate_owner_attack.py", ATTACK)
SEED = 2026
STREAM = 100  # this record's worlds draw from [SEED, STREAM + i]; D221's from [SEED, i]
REPS = 200
NOMINAL = 0.95
LISTED = 3  # tables of each world that --check decides again
GATES, ROWS, ROW_NAMES, REPORTS = atk.GATES, atk.ROWS, atk.ROW_NAMES, atk.REPORTS
# The weight of one wrong bounded report, in right bounded reports given up. 19 is the
# weight at which a rule that is right 95 times in 100 breaks even; none is a proposal.
COSTS = (1, 5, 19, 100)
# The exact part: the family of D221 at these unseen shares and counts of actions.
SHARES = tuple(
    F(a, b)
    for a, b in ((0, 1), (1, 100), (1, 50), (1, 20), (1, 12), (1, 10), (1, 5), (3, 10), (9, 20))
)
EXACT_NS = (4, 6, 8)


# --- the worlds ---------------------------------------------------------------------------


@dataclass(frozen=True)
class World:
    name: str
    k: int  # witnesses
    n_actions: int
    kinds: tuple[tuple[F, tuple[F, ...]], ...]  # (weight, the rate of each witness)
    built_against: str
    note: str

    def probs(self) -> list[F]:
        """The 2**k cell probabilities, cell 0 the unseen one, in fractions."""
        total = sum(w for w, _ in self.kinds)
        p = [F(0)] * (1 << self.k)
        for w, rates in self.kinds:
            for h in range(1 << self.k):
                q = w / total
                for j in range(self.k):
                    q *= rates[j] if (h >> j) & 1 else 1 - rates[j]
                p[h] += q
        return p

    def observed_law(self) -> list[F]:
        p = self.probs()
        return [c / (1 - p[0]) for c in p[1:]]


_IN3 = tuple(atk._IN)  # D221's rates in witness 0's reach: 1, 4/5, 1/2
_IN4 = (*_IN3, F(3, 10))  # a fourth witness, an auditor seeing three in ten of that reach


def _reach(name, n, share_out, out_1, inside, against, note) -> World:
    """D221's family: witness 0 sees all of its reach, witness 1 sees `out_1` of what is
    out of it, and no other witness sees anything out of it."""
    out = (F(0), out_1, *[F(0)] * (len(inside) - 2))
    kinds = ((1 - share_out, inside), (share_out, out))
    return World(name, len(inside), n, kinds, against, note)


WORLDS: dict[str, World] = {
    w.name: w
    for w in (
        _reach(
            "reach_unseen_n40",
            40,
            F(1, 2),
            F(1, 10),
            _IN3,
            "drop_tolerant",
            "D221's `reach_unseen` with a fifth of its actions.",
        ),
        _reach(
            "reach_all_seen_n22",
            22,
            F(1, 11),
            F(1),
            _IN3,
            "refuse_tolerant",
            "D221's `reach_all_seen` with a fifth of its actions.",
        ),
        _reach(
            "reach_unseen_n800",
            800,
            F(1, 2),
            F(1, 10),
            _IN3,
            "drop_tolerant",
            "D221's `reach_unseen` with four times its actions.",
        ),
        _reach(
            "reach_all_seen_n440",
            440,
            F(1, 11),
            F(1),
            _IN3,
            "refuse_tolerant",
            "D221's `reach_all_seen` with four times its actions.",
        ),
        _reach(
            "reach4_unseen",
            200,
            F(1, 2),
            F(1, 10),
            _IN4,
            "drop_tolerant",
            "`reach_unseen` with a fourth witness that sees three in ten of witness 0's "
            "reach and nothing out of it: 9/20 of all actions are seen by nobody.",
        ),
        _reach(
            "reach4_all_seen",
            110,
            F(1, 11),
            F(1),
            _IN4,
            "refuse_tolerant",
            "`reach_all_seen` with the same fourth witness: nothing is unseen.",
        ),
        World(
            "hidden_class_filled",
            3,
            200,
            (
                (F(1, 2), (F(9, 10), F(4, 5), F(1, 2))),
                (F(1, 2), (F(1, 20), F(1, 10), F(1, 20))),
            ),
            "refuse_tolerant",
            "Two kinds of action, one seen well and one seen by each witness at one in ten "
            "or less: no cell is empty by construction and two in five actions are seen by "
            "nobody. Written against reading `refuse_tolerant` as a guarantee: where it "
            "does not refuse, is its report right?",
        ),
        World(
            "independent_sparse_third",
            3,
            200,
            ((F(1), (F(1, 2), F(2, 5), F(1, 50))),),
            "refuse_tolerant",
            "Three independent witnesses, the third seeing one action in fifty: the "
            "latent-class model is true, three in ten actions are unseen, and the cells "
            "that make the 0/0 are empty on some tables by the draw.",
        ),
    )
}
# Pairs with one observed law: (the world with an unseen share, the world with none).
# The first is D221's and is read from its record; `exact_n8` is its exact part.
PAIRS = {
    "reach_n110": ("reach_unseen", "reach_all_seen"),
    "reach_n22": ("reach_unseen_n40", "reach_all_seen_n22"),
    "reach_n440": ("reach_unseen_n800", "reach_all_seen_n440"),
    "reach4_n110": ("reach4_unseen", "reach4_all_seen"),
}
EXACT_PAIR = "exact_n8"


def world_of(name: str):
    return WORLDS[name] if name in WORLDS else atk.WORLDS[name]


def pair_has_one_observed_law(pair: tuple[str, str]) -> bool:
    a, b = (world_of(n) for n in pair)
    seen = {w.n_actions * (1 - w.probs()[0]) for w in (a, b)}
    return a.observed_law() == b.observed_law() and len(seen) == 1


# --- seeded ---------------------------------------------------------------------------------


def draws(name: str, reps: int, seed: int) -> list[list[int]]:
    """`reps` full tables of a world of this record, cell 0 the truth's unseen count."""
    w = WORLDS[name]
    rng = np.random.default_rng([seed, STREAM + list(WORLDS).index(name)])
    p = np.array([float(c) for c in w.probs()])
    return [[int(c) for c in rng.multinomial(w.n_actions, p)] for _ in range(reps)]


def _summaries(rows: list[dict]) -> dict:
    per: dict[str, list] = {r: [] for r in ROWS}
    for r in rows:
        for key, e in atk.estimates(r["table"], r["decision"]).items():
            per[key].append((r["n_true"], e))
    return {k: coverage.summarise(v) for k, v in per.items()}


def ledger(rows: list[dict]) -> dict:
    """Every row of the table against the floor: on how many tables it gives an upper end
    and has the truth inside, gives one and has it outside, or gives none (as
    `union_bound` does), and `lacuna.floor.against_union_bound`'s word for it."""
    counts = {
        key: {"bounded_right": 0, "bounded_wrong": 0, "unbounded_right": 0, "unbounded_wrong": 0}
        for key in ROWS
    }
    for r in rows:
        for key, e in atk.estimates(r["table"], r["decision"]).items():
            word = ("bounded_" if e.bounded else "unbounded_") + (
                "right" if e.covers(r["n_true"]) else "wrong"
            )
            counts[key][word] += 1
    est = _summaries(rows)
    floor = est["union_bound"]
    for key in ROWS:
        counts[key]["vs_union_bound"] = (
            "the floor" if key == "union_bound" else against_union_bound(est[key], floor, NOMINAL)
        )
    return counts


def differ_elsewhere(rows: list[dict]) -> int:
    """Tables on which the two options decide differently and `refuse_tolerant` did not
    refuse for a 0/0. The trade of section 5 reads only the 0/0 tables, so this is 0 or
    the page says the trade leaves tables out."""
    return sum(
        r["decision"]["refuse_tolerant"] != "0/0"
        and r["decision"]["refuse_tolerant"] != r["decision"]["drop_tolerant"]
        for r in rows
    )


def _line(r: dict) -> list:
    d = r["decision"]
    return [*r["table"][1:], *d["lc"], *[d[g] for g in GATES], d["supported"], d["supported_0/0"]]


def rows_of(w: dict) -> list[dict]:
    """A world's tables and decisions from its lines in the record."""
    cells = (1 << w["witnesses"]) - 1
    out = []
    for i, line in enumerate(w["rows"]):
        out.append(
            {
                "rep": i,
                "n_true": w["n_actions"],
                "table": [0, *line[:cells]],
                "decision": {
                    "lc": [atk._inf(v) for v in line[cells : cells + 3]],
                    **dict(zip(GATES, line[cells + 3 : cells + 3 + len(GATES)], strict=True)),
                    "supported": line[-2],
                    "supported_0/0": line[-1],
                },
            }
        )
    return out


def attack_rows(w: dict) -> list[dict]:
    """The same for a world of D221's record."""
    return [
        {**r, "decision": {**r["decision"], "lc": [atk._inf(v) for v in r["decision"]["lc"]]}}
        for r in w["rows"]
    ]


def summarised(rows: list[dict]) -> dict:
    return {
        "estimators": _summaries(rows),
        "consequences": atk.consequences(rows),
        "ledger": ledger(rows),
        "options_differ_on_a_table_without_a_0/0": differ_elsewhere(rows),
    }


def seeded_world(name: str, reps: int, seed: int, jobs: int) -> dict:
    w = WORLDS[name]
    full = draws(name, reps, seed)
    decisions = atk.decide_all(full, jobs)
    rows = [
        {"rep": i, "n_true": sum(t), "table": [0, *t[1:]], "decision": d}
        for i, (t, d) in enumerate(zip(full, decisions, strict=True))
    ]
    p = w.probs()
    return {
        "witnesses": w.k,
        "n_actions": w.n_actions,
        "built_against": w.built_against,
        "note": w.note,
        "cell_probabilities": [str(c) for c in p],
        "unseen_share": str(p[0]),
        "cells_empty_by_construction": [h for h in range(1, len(p)) if p[h] == 0],
        "reps": reps,
        "seed": [seed, STREAM + list(WORLDS).index(name)],
        **summarised(rows),
        # One line a table: the counts of cells 1 on, lc's point, lower and upper end, the
        # word of each gate in the order of `gates`, the well-supported models and how
        # many of them are 0/0.
        "rows": [_line(r) for r in rows],
    }


# --- the trade ------------------------------------------------------------------------------


def _rates(c: dict) -> dict[str, F]:
    """Of a world's tables: the share on which `drop_tolerant` reports where
    `refuse_tolerant` refuses for a 0/0 and is right, and the share on which it is wrong."""
    n = c["tables"]
    return {
        "right": F(c["of_those_the_truth_is_inside"], n),
        "wrong": F(c["of_those_the_truth_is_outside"], n),
    }


def costs(unseen: dict[str, F], none: dict[str, F], cost: F, prior: F) -> dict[str, F]:
    """What each option costs a table, in right bounded reports given up, when the world
    with an unseen share has probability `prior` and one wrong bounded report weighs
    `cost`. `refuse_tolerant` gives up the right reports; `drop_tolerant` gives the wrong
    ones. On every other table the two decide alike and cost the same."""
    return {
        "refuse_tolerant": prior * unseen["right"] + (1 - prior) * none["right"],
        "drop_tolerant": cost * (prior * unseen["wrong"] + (1 - prior) * none["wrong"]),
    }


def break_even(unseen: dict[str, F], none: dict[str, F], cost: F) -> dict:
    """The prior on the world with an unseen share at which the two options cost the same.
    `a` is what dropping saves over refusing in the world with nothing unseen, `b` what it
    loses in the other; dropping is the cheaper while prior * b < (1 - prior) * a."""
    a = none["right"] - cost * none["wrong"]
    b = cost * unseen["wrong"] - unseen["right"]
    if a > 0 and b > 0:
        return {
            "cheaper": "drop_tolerant below the prior, refuse_tolerant above",
            "prior": a / (a + b),
        }
    if a < 0 and b < 0:
        return {
            "cheaper": "refuse_tolerant below the prior, drop_tolerant above",
            "prior": a / (a + b),
        }
    if a == 0 and b == 0:
        return {"cheaper": "neither at any prior", "prior": None}
    if a >= 0 and b <= 0:
        return {"cheaper": "drop_tolerant at every prior", "prior": None}
    return {"cheaper": "refuse_tolerant at every prior", "prior": None}


def nominal_prior(cov_unseen: F, cov_none: F) -> F | None:
    """The largest prior on the world with an unseen share at which a gate's coverage over
    the two worlds is still nominal; None if it is not nominal with nothing unseen, 1 if
    it is nominal in both."""
    nominal = F(NOMINAL).limit_denominator(1000)
    if cov_none < nominal:
        return None
    if cov_unseen >= nominal:
        return F(1)
    return (cov_none - nominal) / (cov_none - cov_unseen)


def _frac(v: F | None):
    return None if v is None else {"fraction": str(v), "value": round(float(v), 6)}


def trade(unseen: dict[str, F], none: dict[str, F], cover: dict) -> dict:
    return {
        "of_all_tables": {
            "unseen_world": {k: str(v) for k, v in unseen.items()},
            "no_unseen_world": {k: str(v) for k, v in none.items()},
        },
        "break_even": {
            str(c): {**(b := break_even(unseen, none, F(c))), "prior": _frac(b["prior"])}
            for c in COSTS
        },
        "largest_prior_at_nominal_coverage": {
            g: _frac(nominal_prior(*cover[g])) for g in ("drop_tolerant", "refuse_tolerant")
        },
    }


def _cover(led_unseen: dict, led_none: dict, n_unseen: int, n_none: int) -> dict:
    def cov(led, g, n):
        return F(led[g]["bounded_right"] + led[g]["unbounded_right"], n)

    return {
        g: (cov(led_unseen, g, n_unseen), cov(led_none, g, n_none))
        for g in ("drop_tolerant", "refuse_tolerant")
    }


def trades(worlds: dict, exact_pair: dict) -> dict:
    """`worlds`: every seeded world of D221 and of this record, summarised."""
    out = {}
    for name, (u, a) in PAIRS.items():
        cu, ca = worlds[u]["consequences"], worlds[a]["consequences"]
        out[name] = {
            "unseen_world": u,
            "no_unseen_world": a,
            "kind": "seeded",
            "one_observed_law": pair_has_one_observed_law((u, a)),
            "tables_left_out": worlds[u]["options_differ_on_a_table_without_a_0/0"]
            + worlds[a]["options_differ_on_a_table_without_a_0/0"],
            **trade(
                _rates(cu),
                _rates(ca),
                _cover(worlds[u]["ledger"], worlds[a]["ledger"], cu["tables"], ca["tables"]),
            ),
        }
    out[EXACT_PAIR] = exact_pair
    return out


# --- exact: the family at other shares, from the decisions D221 holds ------------------------


def family_probs(share: F) -> list[F]:
    """The cell probabilities of the family's world with this unseen share."""
    law = atk.WORLDS[atk.FAMILY[0]].observed_law()
    return [share, *[(1 - share) * c for c in law]]


def exact_point(n: int, share: F, tables, decisions, ests) -> dict:
    """One world of the family, exactly: for every row the probability that it gives an
    upper end and is right, gives one and is wrong, or gives none; and for the tables
    `refuse_tolerant` refuses for a 0/0, what `drop_tolerant` does. Fractions."""
    p = family_probs(share)
    acc = {key: {"bounded_right": F(0), "bounded_wrong": F(0), "cover": F(0)} for key in ROWS}
    sep = {"right": F(0), "wrong": F(0)}
    total = F(0)
    left_out = F(0)
    for t, d, est in zip(tables, decisions, ests, strict=True):
        q = atk.probability(t, n, p)
        if q == 0:
            continue
        total += q
        for key, e in est.items():
            right = e.covers(n)
            acc[key]["cover"] += q * right
            if e.bounded:
                acc[key]["bounded_right" if right else "bounded_wrong"] += q
        if d["refuse_tolerant"] == "0/0":
            if d["drop_tolerant"] == REPORTS:
                sep["right" if d["lc"][1] <= n <= d["lc"][2] else "wrong"] += q
        elif d["refuse_tolerant"] != d["drop_tolerant"]:
            left_out += q
    if total != 1:
        raise AssertionError(f"n={n}, share={share}: the tables' probabilities sum to {total}")
    return {"rows": acc, "separates": sep, "left_out": left_out}


def exact_part(attack: dict) -> dict:
    tables, decisions = atk.exact_rows(attack["exact"])
    ests = [atk.estimates(t, d) for t, d in zip(tables, decisions, strict=True)]
    points = {(n, s): exact_point(n, s, tables, decisions, ests) for n in EXACT_NS for s in SHARES}
    grid = {
        f"{n}:{share}": {
            "n_actions": n,
            "unseen_share": str(share),
            "rows": {
                key: {k: round(float(v), 6) for k, v in a.items()} for key, a in pt["rows"].items()
            },
            "drop_tolerant_on_the_0/0_tables": {
                k: round(float(v), 6) for k, v in pt["separates"].items()
            },
        }
        for (n, share), pt in points.items()
    }
    # the first share of the grid at which a gate is under nominal, for each count
    nominal = F(NOMINAL).limit_denominator(1000)
    first_under = {}
    for n in EXACT_NS:
        first_under[str(n)] = {}
        for g in ("lc", *GATES):
            under = [s for s in SHARES if points[n, s]["rows"][g]["cover"] < nominal]
            first_under[str(n)][g] = str(under[0]) if under else None
    n = max(EXACT_NS)
    u = points[n, atk.WORLDS["reach_unseen"].probs()[0]]
    a = points[n, F(0)]
    pair = {
        "unseen_world": f"the family with {n} actions and D221's `reach_unseen` share",
        "no_unseen_world": f"the family with {n} actions and nothing unseen",
        "kind": "exact",
        "one_observed_law": True,
        "tables_left_out": str(u["left_out"] + a["left_out"]),
        **trade(
            u["separates"],
            a["separates"],
            {
                g: (u["rows"][g]["cover"], a["rows"][g]["cover"])
                for g in ("drop_tolerant", "refuse_tolerant")
            },
        ),
    }
    return {
        "from": ATTACK,
        "tables": len(tables),
        "n_actions": list(EXACT_NS),
        "unseen_shares": [str(s) for s in SHARES],
        "grid": grid,
        "first_share_of_the_grid_under_nominal": first_under,
        "pair": pair,
    }


# --- the record -----------------------------------------------------------------------------


LIMITS = [
    "The worlds were written after the options, D221's worlds and D221's counts were known, "
    "to press on what D221 left out. They are not the registered scenarios and nothing "
    "says an agent run looks like any of them. The worlds, their rates and their counts "
    "of actions were written down before any was drawn, and every one drawn is printed, "
    "whatever it showed.",
    "A prior on a world and the weight of a wrong report are not on record anywhere in "
    "this repository. Section 5 gives the prior at which the options cost the same for "
    "four weights chosen by this entry's author; it does not say what the owner's are, "
    "and the two worlds of a pair are two of many that hand the gate the same tables.",
    "The trade counts a table, not a width: a right bounded report of any width weighs 1, "
    "and a wrong one weighs the same whether the truth is one action or a hundred beyond "
    "the interval. Section 3 gives the widths and how far beyond.",
    "The seeded shares are of 200 tables at one seed; a break-even prior computed from "
    "them carries their sampling error and none is printed for it. The exact pair has "
    "eight actions, where the latent-class interval behaves as on very small tables.",
    "The exact part reads the decisions of D221's record and fits nothing; it is exact for "
    "those decisions, which are one machine's fits.",
    "One machine, one kernel, one run. D165 found the registered gate's decision on a 0/0 "
    "to depend on the fit's last digits, so the row `lc_gated (registered)` is this "
    "machine's on such tables.",
    "`estimators/stratified.py` and `thinning.py`, which call the gate on tables made from "
    "episodes, are not run. The four-witness worlds are two.",
    "`refuse_tolerant` refuses for a 0/0 only when the model with the 0/0 is well supported "
    "by BIC. With many actions it is not, in the family's worlds as drawn here, and then "
    "the two options are one rule; the record has one count of actions above D221's and "
    "does not say where between the two the 0/0 stops being well supported.",
    "Which criterion a gate is for is not a number. This page prices each choice under "
    "values the owner would have to supply, and does not choose.",
]


def build(seeded: dict, attack: dict) -> dict:
    earlier = {}
    for name, w in attack["seeded"].items():
        rows = attack_rows(w)
        earlier[name] = {
            "witnesses": 3,
            "n_actions": w["n_actions"],
            "built_against": w["built_against"],
            "unseen_share": w["unseen_share"],
            "reps": w["reps"],
            "ledger": ledger(rows),
            "consequences": w["consequences"],
            "options_differ_on_a_table_without_a_0/0": differ_elsewhere(rows),
        }
    exact = exact_part(attack)
    full = len(seeded) == len(WORLDS)
    return {
        "about": "Written by scripts/sim_gate_owner_consequences.py (D232). The two options "
        "left for the indeterminate gate on further worlds (other counts of actions, a "
        "fourth witness, no empty cell, a true model), the family of D221 at other unseen "
        "shares exactly, every gate against the floor, and the prior at which the two "
        "options cost the same. Post hoc. Adopts none: no estimator, artifact, table or "
        "frozen file is changed.",
        "commit": atk._commit(),
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "adopted": None,
        "decided_by": None,
        "default": "leave",
        "pins": {rel: atk.sha256(rel) for rel in PINNED},
        "seed": SEED,
        "reps": REPS,
        "nominal": NOMINAL,
        "pairs_with_one_observed_law": {
            name: pair_has_one_observed_law(pair) for name, pair in PAIRS.items()
        },
        "seeded": seeded,
        "worlds_of_D221": earlier,
        "exact": exact,
        "trade": trades({**earlier, **seeded}, exact["pair"]) if full else {},
        "costs": list(COSTS),
        "limits": LIMITS,
    }


def run(jobs: int, names: list[str] | None, reps: int, seed: int) -> dict:
    attack = json.loads((ROOT / ATTACK).read_text())
    seeded = {}
    for name in names or list(WORLDS):
        seeded[name] = seeded_world(name, reps, seed, jobs)
        print(name, seeded[name]["consequences"]["decisions"]["drop_tolerant"], flush=True)
    return json.loads(atk.dump(build(seeded, attack)))


# --- the page -------------------------------------------------------------------------------

_n, _pct, _triple, _limits = atk._n, atk._pct, atk._triple, atk._limits


def _prior(v: dict | None) -> str:
    return "-" if v is None else f"{v['value']:.4g}"


def _built_for(name: str, w: dict) -> str:
    """One sentence: what the world was written against and what the record shows of it."""
    c, led = w["consequences"], w["ledger"]
    refused, inside, outside = (
        c["refuse_tolerant_refuses_for_a_0/0"],
        c["of_those_the_truth_is_inside"],
        c["of_those_the_truth_is_outside"],
    )
    r = led["refuse_tolerant"]
    return (
        f"`{name}` (against `{w['built_against']}`): `refuse_tolerant` refuses {refused} of "
        f"{c['tables']} tables for a 0/0; on those `drop_tolerant` reports with the truth "
        f"inside on {inside} and outside on {outside}. Where `refuse_tolerant` itself "
        f"reports, the truth is inside on {r['bounded_right']} and outside on "
        f"{r['bounded_wrong']}."
    )


def page(doc: dict) -> str:
    m = doc["machine"]
    seeded, earlier, exact, tr = doc["seeded"], doc["worlds_of_D221"], doc["exact"], doc["trade"]
    L = [
        "# The indeterminate gate: what each option costs, on more worlds and against the floor",
        "",
        "Written by `scripts/sim_gate_owner_consequences.py` from "
        "`tests/fixtures/repro/sim_gate_owner_consequences.json`; not edited by hand "
        "(`tests/test_sim_gate_owner_consequences.py` builds it again). Post hoc. **No option "
        "is adopted**: `adopted` is `null` here and in the records this one follows, and no "
        "estimator, artifact, table or frozen file is changed. It follows "
        "`docs/SIM-GATE-OWNER-ATTACK.md` (D221), whose worlds have three witnesses and one "
        "count of actions each, and whose page gives the owner counts for and against each "
        "criterion and no way to weigh them. The entry is D232 of `docs/DECISIONS.md`.",
        "",
        f"{doc['reps']} tables per world, seed {doc['seed']}; commit `{doc['commit'][:7]}`, "
        f"{m['system']} {m['machine']}, Python {m['python']}, numpy {m['numpy']}, one kernel. "
        "The worlds are written in the script, in fractions; they are not the registered "
        "scenarios, they are in no sweep and no artifact, and they were written after "
        "D221's counts were known.",
        "",
        "## 1. The worlds added",
        "",
        "| world | witnesses | actions | unseen share | cells empty by construction "
        "| built against | what it is |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, w in seeded.items():
        empty = ", ".join(str(h) for h in w["cells_empty_by_construction"]) or "none"
        L.append(
            f"| `{name}` | {w['witnesses']} | {w['n_actions']} | {w['unseen_share']} | {empty} "
            f"| `{w['built_against']}` | {w['note']} |"
        )
    L += [
        "",
        "Pairs of worlds whose observed cells have one law and whose expected count seen is "
        "the same, compared in fractions: "
        + "; ".join(
            f"`{PAIRS[n][0]}` and `{PAIRS[n][1]}`: {'yes' if ok else 'NO'}"
            for n, ok in doc["pairs_with_one_observed_law"].items()
        )
        + ". As in D221, a rule that reads the table decides alike in the two worlds of a "
        "pair, and what differs is whether the decision is right.",
        "",
        "## 2. Seeded draws",
        "",
        "Every row is `coverage.summarise` over the world's tables. A refusal reports the "
        "floor, `union_bound`: it covers and says nothing.",
        "",
    ]
    for name, w in seeded.items():
        L += [f"### `{name}`", "", w["note"], ""]
        L += atk._summary_table(w["estimators"], exact=False)
        L.append("")
    L += [
        "## 3. What separates the two options on the worlds added",
        "",
        "The columns are those of section 4 of `docs/SIM-GATE-OWNER-ATTACK.md`: the tables "
        "`refuse_tolerant` refuses for a 0/0, and what `drop_tolerant` does with them. The "
        f"limits are exact one-sided {round(100 * NOMINAL)}% limits for the rate at which a "
        "report of `drop_tolerant` on such a table of that world has the truth outside.",
        "",
        "| world | tables | refused by `refuse_tolerant` for a 0/0 | `drop_tolerant` reports "
        "| truth inside | truth outside | limits of the rate outside | width min / median / "
        "max | outside: above the upper end | outside: below the lower end | truth beyond "
        "the interval by min / median / max | the registered gate reports on the refused |",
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
    L += [
        "",
        "What each world was written against, and what the record holds of it. A world that "
        "did not do what it was written for is printed as it came out:",
        "",
    ]
    L += [f"- {_built_for(name, w)}" for name, w in seeded.items()]
    L += [
        "",
        "What each gate did, by world (`reports`, or the reason it refused):",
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
    L += [
        "",
        "## 4. Every gate against the floor",
        "",
        "`union_bound` is the count seen and no upper end: it has the truth inside on every "
        "table and says nothing more. A row can do three things on a table: give an upper "
        "end and have the truth inside (it says more than the floor and is right), give one "
        "and have the truth outside (it says more and is wrong), or give none. The last "
        "column is `lacuna.floor.against_union_bound`, the reading the repository uses "
        "everywhere: a row beats the floor if it gives an upper end at least sometimes and "
        f"covers at {NOMINAL} within two Monte Carlo errors, says no more if it never gives "
        "one, and loses if it is under nominal and covers less than the floor. The first "
        f"{len(earlier)} worlds are D221's, counted from its record.",
        "",
        "| world | row | upper end, truth inside | upper end, truth outside | no upper end, "
        "truth inside | no upper end, truth outside | against `union_bound` |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, w in {**earlier, **seeded}.items():
        for key in ROWS:
            c = w["ledger"][key]
            L.append(
                f"| `{name}` | `{ROW_NAMES.get(key, key)}` | {c['bounded_right']} | "
                f"{c['bounded_wrong']} | {c['unbounded_right']} | {c['unbounded_wrong']} | "
                f"{c['vs_union_bound']} |"
            )
    everywhere = {
        g: sorted(
            n
            for n, w in {**earlier, **seeded}.items()
            if w["ledger"][g]["vs_union_bound"] == "loses"
        )
        for g in ("lc", *GATES)
    }
    L += [
        "",
        "Worlds in which each row loses to the floor by that reading: "
        + "; ".join(
            f"`{ROW_NAMES.get(g, g)}`: " + (", ".join(f"`{n}`" for n in v) or "none")
            for g, v in everywhere.items()
        )
        + ".",
        "",
    ]
    if tr:
        L += [
            "## 5. The trade, in the owner's units",
            "",
            "The two options decide alike on every table where `refuse_tolerant` does not "
            "refuse for a 0/0 (tables on record where they do not: "
            + ", ".join(f"`{n}` {t['tables_left_out']}" for n, t in tr.items())
            + "). On the others `refuse_tolerant` reports the floor, and `drop_tolerant` "
            "mostly reports an interval. So against `drop_tolerant`, `refuse_tolerant` gives "
            "up the reports that would have been right and is spared the ones that would "
            "have been wrong, and nothing else separates them. Two numbers the record does "
            "not have turn that into a choice: how many right reports the owner would give "
            "up to be spared one wrong one (the weight), and how likely the owner holds the "
            "world with an unseen share to be against the world with none (the prior). For "
            "a pair of worlds with one observed law the table below gives, at four "
            "weights, the prior at which the two options cost the same; below it "
            "`drop_tolerant` is the cheaper and above it `refuse_tolerant`, unless the cell "
            "says otherwise. A weight of 19 is that of a rule content to be right 95 times "
            "in 100. No weight and no prior is proposed.",
            "",
            "| pair | world with an unseen share | world with none | `drop_tolerant` right / "
            "wrong on the 0/0 tables, share of all tables, unseen world | the same, world "
            "with none | " + " | ".join(f"weight {c}" for c in doc["costs"]) + " |",
            "| --- | --- | --- | --- | --- | " + " | ".join("---" for _ in doc["costs"]) + " |",
        ]
        for name, t in tr.items():
            u, a = t["of_all_tables"]["unseen_world"], t["of_all_tables"]["no_unseen_world"]

            def share(v: str) -> str:
                return f"{float(F(v)):.4g}"

            cells = []
            for c in doc["costs"]:
                b = t["break_even"][str(c)]
                cells.append(_prior(b["prior"]) if b["prior"] else b["cheaper"])
            L.append(
                f"| `{name}` ({t['kind']}) | {t['unseen_world']} | {t['no_unseen_world']} | "
                f"{share(u['right'])} / {share(u['wrong'])} | {share(a['right'])} / "
                f"{share(a['wrong'])} | " + " | ".join(cells) + " |"
            )
        L += [
            "",
            "The same pairs read on coverage alone, with no weight: the largest prior on the "
            f"world with an unseen share at which a gate's coverage over the two worlds is "
            f"still {NOMINAL}. `refuse_tolerant` reports the floor on the 0/0 tables, so "
            "where its figure is 1 it is nominal whatever the prior.",
            "",
            "| pair | `drop_tolerant` | `refuse_tolerant` |",
            "| --- | --- | --- |",
        ]
        for name, t in tr.items():
            p = t["largest_prior_at_nominal_coverage"]
            L.append(
                f"| `{name}` | {_prior(p['drop_tolerant'])} | {_prior(p['refuse_tolerant'])} |"
            )
        both = {**earlier, **seeded}
        L += [
            "",
            "What the trade does not touch: the reports both options give, which are those "
            "of `refuse_tolerant`. A pair in which the 0/0 is rare has little to trade and "
            "may still have many wrong reports, given by both.",
            "",
            "| pair | world | tables refused for a 0/0 | reports of both options, truth inside "
            "| reports of both options, truth outside |",
            "| --- | --- | --- | --- | --- |",
        ]
        for name, (u, a) in PAIRS.items():
            for wname in (u, a):
                w = both[wname]
                led = w["ledger"]["refuse_tolerant"]
                L.append(
                    f"| `{name}` | `{wname}` | "
                    f"{w['consequences']['refuse_tolerant_refuses_for_a_0/0']} of {w['reps']} | "
                    f"{led['bounded_right']} | {led['bounded_wrong']} |"
                )
        whole = [
            n
            for n, t in tr.items()
            if (t["largest_prior_at_nominal_coverage"]["refuse_tolerant"] or {}).get("value") == 1
        ]
        short = [n for n in tr if n not in whole]
        L += [
            "",
            "Read together. In every pair `drop_tolerant` keeps nominal coverage only while "
            "the world with an unseen share is held to be rare, or not at all. "
            "`refuse_tolerant` is nominal at every prior in "
            + (", ".join(f"`{n}`" for n in whole) or "no pair")
            + ", where it says on nearly every table what the floor says; it is not in "
            + (", ".join(f"`{n}`" for n in short) or "no pair")
            + ", where it reports on tables without a well-supported 0/0 model and those "
            "reports are wrong as `drop_tolerant`'s are. So refusing on a 0/0 protects where "
            "the 0/0 is there to refuse on, and section 3 has two worlds with an unseen "
            "share where it is not: one with many actions, one with no empty cell. Neither "
            "figure says which prior is the owner's.",
            "",
        ]
    L += [
        "## 6. The family at other unseen shares, exactly",
        "",
        f"D221's record holds a decision for each of the {exact['tables']} tables of its "
        "family with at most 8 actions seen. The family's world with any unseen share "
        "gives each of those tables an exact multinomial probability, so each gate's "
        "rates at that share are sums over decisions already on record: no fit is run and "
        "nothing is drawn. `refuse_tolerant` refuses every table of the family that has a "
        "well-supported 0/0 model, so on these worlds it is close to the floor. The worlds "
        "are very small and the figures are theirs.",
        "",
    ]
    for n in exact["n_actions"]:
        L += [
            f"### {n} actions",
            "",
            "| unseen share | `union_count` covers | `union_bound` covers | `lc` covers | "
            "`lc_gated (registered)` covers | `refuse_tolerant` covers | `refuse_tolerant` "
            "upper end, right / wrong | `drop_tolerant` covers | `drop_tolerant` upper end, "
            "right / wrong |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for s in exact["unseen_shares"]:
            r = exact["grid"][f"{n}:{s}"]["rows"]
            L.append(
                f"| {s} | {_n(r['union_count']['cover'])} | {_n(r['union_bound']['cover'])} | "
                f"{_n(r['lc']['cover'])} | {_n(r['registered']['cover'])} | "
                f"{_n(r['refuse_tolerant']['cover'])} | "
                f"{_n(r['refuse_tolerant']['bounded_right'])} / "
                f"{_n(r['refuse_tolerant']['bounded_wrong'])} | "
                f"{_n(r['drop_tolerant']['cover'])} | {_n(r['drop_tolerant']['bounded_right'])} "
                f"/ {_n(r['drop_tolerant']['bounded_wrong'])} |"
            )
        first = exact["first_share_of_the_grid_under_nominal"][str(n)]
        L += [
            "",
            f"The first share of the grid at which each is under {NOMINAL}: "
            + "; ".join(
                f"`{ROW_NAMES.get(g, g)}` {v if v is not None else 'none of the grid'}"
                for g, v in first.items()
            )
            + ".",
            "",
        ]
    L += [
        "## 7. For the owner, as commands",
        "",
        "Nothing here adopts an option, and until the owner signs one `leave` holds.",
        "",
        "- `uv run python scripts/sim_gate_owner_consequences.py --tradeoff --cost C --prior "
        "P` prints, for every pair of section 5, what each option costs a table at the "
        "owner's weight `C` of a wrong bounded report and prior `P` on the world with an "
        "unseen share, which is the cheaper there, and the prior at which they cost the "
        "same at that weight. `--pair NAME` prints one pair. It writes nothing and chooses "
        "nothing; `C` and `P` may be fractions (`19`, `1/20`).",
        "- `uv run python scripts/sim_gate_owner_consequences.py --world NAME --reps R "
        "--seed S` runs one world of section 1 again with another seed and prints its "
        "summaries; it writes nothing.",
        "- `uv run python scripts/sim_gate_owner_attack.py --table CELLS` and `--criterion "
        "NAME` are as in `docs/SIM-GATE-OWNER-ATTACK.md` section 7, and take a table of "
        "four witnesses too.",
        f"- The choice itself is made with `{atk.PACKAGE} --plan CHOICE` and `--apply "
        "CHOICE --owner NAME --dest DIR`. With `--cost C --prior P` beside `--criterion`, "
        "`--apply` writes the owner's two values and what each option costs at them into "
        "the draft entry; without them the draft leaves both blank.",
        "",
        "## Limits of this evidence",
        "",
    ]
    L += [f"- {s}" for s in doc["limits"]]
    return "\n".join(L) + "\n"


# --- the owner's values -----------------------------------------------------------------------


def _rates_of(t: dict) -> tuple[dict, dict]:
    side = t["of_all_tables"]
    return (
        {k: F(v) for k, v in side["unseen_world"].items()},
        {k: F(v) for k, v in side["no_unseen_world"].items()},
    )


def tradeoff_rows(doc: dict, cost: F, prior: F, pair: str | None = None) -> list[dict]:
    """What each option costs a table at the owner's weight and prior, pair by pair."""
    if cost < 0 or not 0 <= prior <= 1:
        raise SystemExit("--cost is not negative and --prior is between 0 and 1")
    if pair is not None and pair not in doc["trade"]:
        raise SystemExit(f"--pair takes one of: {', '.join(doc['trade'])}")
    out = []
    for name, t in doc["trade"].items():
        if pair not in (None, name):
            continue
        u, a = _rates_of(t)
        c = costs(u, a, cost, prior)
        r, d = c["refuse_tolerant"], c["drop_tolerant"]
        out.append(
            {
                "pair": name,
                "kind": t["kind"],
                "unseen_world": t["unseen_world"],
                "no_unseen_world": t["no_unseen_world"],
                "refuse_tolerant": r,
                "drop_tolerant": d,
                "cheaper": "neither"
                if r == d
                else ("refuse_tolerant" if r < d else "drop_tolerant"),
                "break_even": break_even(u, a, cost),
            }
        )
    return out


def tradeoff_lines(doc: dict, cost: F, prior: F, pair: str | None = None) -> list[str]:
    lines = [
        f"weight of one wrong bounded report, in right ones given up: {cost}",
        f"prior on the world with an unseen share: {prior}",
    ]
    for row in tradeoff_rows(doc, cost, prior, pair):
        b = row["break_even"]
        at = f"{float(b['prior']):.4g}" if b["prior"] is not None else "none"
        lines += [
            f"{row['pair']} ({row['kind']}; {row['unseen_world']} against "
            f"{row['no_unseen_world']}):",
            f"  refuse_tolerant costs {float(row['refuse_tolerant']):.4g} a table "
            "(right reports given up)",
            f"  drop_tolerant costs {float(row['drop_tolerant']):.4g} a table "
            "(wrong reports, weighted)",
            f"  the cheaper at these values: {row['cheaper']}",
            f"  at this weight: {b['cheaper']}; the prior at which they cost the same: {at}",
        ]
    lines.append(
        "nothing is adopted: the weight and the prior are the owner's, the worlds are two "
        "of many, and a choice is the owner's signed entry in docs/DECISIONS.md"
    )
    return lines


def fraction(text: str) -> F:
    try:
        return F(text)
    except (ValueError, ZeroDivisionError) as e:
        raise SystemExit(f"not a number or a fraction: {text}") from e


# --- check, and the command line -------------------------------------------------------------


def check(listed: int = LISTED) -> list[str]:
    """The parts that take a minute, made again: the pins, the page, the pairs' laws in
    fractions, each world's draws, its summaries, ledger and counts from the decisions on
    record, the ledger of D221's worlds, the exact part and the trade, and the gates on
    the first `listed` tables of each world. No world is run whole."""
    if not OUT.is_file():
        return [f"{OUT.name} is not there: run the script"]
    doc = json.loads(OUT.read_text())
    problems = [
        f"{rel} is not the file this record was made from"
        for rel, was in doc["pins"].items()
        if atk.sha256(rel) != was
    ]
    if doc["adopted"] is not None or doc["decided_by"] is not None or doc["default"] != "leave":
        problems.append("the record says an option was adopted; the page assumes none")
    if not PAGE.is_file() or PAGE.read_text() != page(doc):
        problems.append(f"{PAGE.name} is not the record's page: run the script with --report")
    if not all(pair_has_one_observed_law(p) for p in PAIRS.values()):
        problems.append("a pair's worlds do not have one observed law")
    if set(doc["seeded"]) != set(WORLDS):
        problems.append("the record's worlds are not the script's")
    for name, w in doc["seeded"].items():
        full = draws(name, w["reps"], doc["seed"])
        rows = rows_of(w)
        if [[0, *t[1:]] for t in full] != [r["table"] for r in rows] or any(
            sum(t) != w["n_actions"] for t in full
        ):
            problems.append(f"{name}: the seed does not draw the tables on record")
            continue
        again = json.loads(atk.dump(summarised(rows)))
        for key, v in again.items():
            if v != w[key]:
                problems.append(f"{name}: `{key}` is not that of the decisions on record")
        for r in rows[:listed]:
            if (
                json.loads(atk.dump(_line({**r, "decision": atk.decide(r["table"])})))
                != w["rows"][r["rep"]]
            ):
                problems.append(f"{name} rep {r['rep']}: a gate decides otherwise here")
    attack = json.loads((ROOT / ATTACK).read_text())
    again = json.loads(atk.dump(build(doc["seeded"], attack)))
    for key in ("worlds_of_D221", "exact", "trade", "pairs_with_one_observed_law"):
        if again[key] != doc[key]:
            problems.append(f"`{key}` is not what the records give")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--report", action="store_true", help="write the page from the record")
    ap.add_argument("--check", action="store_true", help="the parts that take a minute")
    ap.add_argument("--tradeoff", action="store_true", help="the options' costs at --cost, --prior")
    ap.add_argument("--cost", help="the weight of a wrong bounded report, in right ones given up")
    ap.add_argument("--prior", help="the prior on the world with an unseen share")
    ap.add_argument("--pair", help=f"one of: {', '.join((*PAIRS, EXACT_PAIR))}")
    ap.add_argument("--world", action="append", help="a trial run of a world; writes nothing")
    ap.add_argument("--reps", type=int, help="for a trial run; writes nothing")
    ap.add_argument("--seed", type=int, help="for a trial run; writes nothing")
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
    if args.tradeoff:
        if args.cost is None or args.prior is None:
            raise SystemExit("--tradeoff takes --cost C and --prior P; neither has a default")
        doc = json.loads(OUT.read_text())
        print("\n".join(tradeoff_lines(doc, fraction(args.cost), fraction(args.prior), args.pair)))
        return 0
    if args.world or args.reps or args.seed is not None:
        doc = run(
            args.jobs, args.world, args.reps or REPS, SEED if args.seed is None else args.seed
        )
        for w in doc["seeded"].values():
            w.pop("rows")
        for key in ("worlds_of_D221", "exact"):
            doc.pop(key)
        print(atk.dump(doc))
        return 0
    doc = run(args.jobs, None, REPS, SEED)
    OUT.write_text(atk.dump(doc))
    PAGE.write_text(page(doc))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
