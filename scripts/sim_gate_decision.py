#!/usr/bin/env python3
"""What each way of settling the indeterminate gate would change, and what none of them may.

D165 found that the gate of `lc_gated@trace+proxy+env` compares, on a few replicates, a
fitted missing cell that is 0/0 in exact arithmetic, and left the owner four choices:
leave the gate, refuse on such a model, drop such a model, add a tolerance at the ends of
the latent-class interval. It computed their summaries on two scenarios at one seed. This
script is the rest of what the choice needs, and it takes none of them.

  1. Committed seed, every scenario. The summary of all seven scenarios under each
     option, the replicates whose decision changes, and the cells that would differ from
     artifacts/sim_coverage.json. D165 had two scenarios; a tolerance acts on all of them.
  2. Tolerance. For every refusal by the interval rule, how far outside the interval the
     worst well-supported point is. A tolerance turns a refusal into a report and never the
     reverse, so the list says what any size of tolerance does.
  3. Moved digits. Each option's decision on every replicate with the last digits of the
     fit moved (D165's jitter, which knows no closed form), to see which options are
     decided by arithmetic and which by the table.
  4. Other seeds. The sweep's tables drawn again under seeds the artifact was not made
     with: how often a well-supported model is indeterminate, and what each option does
     there. The latent class is fitted only on those tables.
  5. Kernels. Each option's decision on every table listed by (1), (3) and (4), in a fresh
     process per OpenBLAS kernel.
  6. What reads the cells. The paper's tables and the table of docs/SIM-FINDINGS.md built
     from a copy of the artifact holding each option's summaries, compared with the ones
     built from the artifact. Nothing is written into the tree.

The options are computed outside `src/`. No estimator, artifact, table or frozen file is
changed, and the record pins the hashes of the artifact and of the two estimator files so
that a change to any of them fails tests/test_sim_gate_decision.py until this record and
a decision entry say what was adopted.

The tables are drawn by `coverage.run_once`, which is where the truth is hidden; nothing
here zeroes a cell. It writes a record, not an artifact.

Usage: uv run python scripts/sim_gate_decision.py [--out FILE] [--jobs N]
       uv run python scripts/sim_gate_decision.py --tables FILE   (one process of part 5)
       uv run python scripts/sim_gate_decision.py --check [FILE]  (the parts that take seconds)
       uv run python scripts/sim_gate_decision.py --report        (docs/SIM-GATE-DECISION.md)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_gate_indeterminate as gi  # noqa: E402
import sim_knife_edge as ke  # noqa: E402

from lacuna import coverage  # noqa: E402
from lacuna.estimators import loglinear  # noqa: E402
from lacuna.estimators.latent_class import latent_class  # noqa: E402
from lacuna.histories import observed_total  # noqa: E402
from lacuna.sim import SCENARIOS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "artifacts" / "sim_coverage.json"
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_decision.json"
D165 = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_indeterminate.json"
KEY = gi.KEY
PINNED = (
    "artifacts/sim_coverage.json",
    "src/lacuna/estimators/diagnostics.py",
    "src/lacuna/estimators/loglinear.py",
    "tests/fixtures/repro/sim_gate_indeterminate.json",
)

# The options, as (rule, tolerance). `as_is` with no tolerance is the estimator.
TOLERANCE = gi.TOLERANCE
OPTIONS: dict[str, tuple[str, float]] = {
    "as_is": ("as_is", 0.0),
    "as_is_tolerant": ("as_is", TOLERANCE),
    "refuse": ("refuse", 0.0),
    "refuse_tolerant": ("refuse", TOLERANCE),
    "drop": ("drop", 0.0),
    "drop_tolerant": ("drop", TOLERANCE),
}
MEANING = {
    "as_is": "the estimator's two rules on the fits as this process's arithmetic leaves them",
    "refuse": "a well-supported model whose missing cell is 0/0 is a refusal, as an "
    "unbounded one is under the first rule",
    "drop": "a model whose missing cell is 0/0 is left out of the family before the best "
    "BIC is taken; the two rules then run on the rest",
    "tolerant": f"the interval rule admits a point within {TOLERANCE} of an end",
}
# Sizes of tolerance at which the refusals of the interval rule are counted.
TOLERANCES = (1e-12, 1e-9, 1e-6, 1e-3, 1e-1, 1.0)
# Seeds of part 4, written here before any of them was drawn. 2026 is the artifact's.
SEEDS = tuple(range(2027, 2037))
# Half of D165's trials: here every replicate of seven scenarios is run, there of two.
JITTER_TRIALS = 20
JITTER_ULPS = gi.JITTER_ULPS
JITTER_SEED = gi.JITTER_SEED
BUILT_PAPER = ROOT / "paper" / "lacuna-v1.tex"
# A summary no sweep gives, to find the tables that print any cell of the estimator.
SENTINEL = {
    "coverage": 0.1234,
    "coverage_mcse": 0.0567,
    "unbounded_rate": 0.4321,
    "mean_width": 98.76,
    "bias": 54.32,
    "rmse": 65.43,
    "finite_points": 123,
}

# What adopting an option after the freeze needs. Each line is checked against the tree
# by tests/test_sim_gate_decision.py where a program can check it.
REQUIREMENTS = [
    "A dated docs/DECISIONS.md entry naming the option, the tolerance if any, and a "
    "reversal; AGENTS.md rule 1 and the last line of 'What not to do'.",
    "`lc_gated` is a registered estimator (docs/PRE-REGISTRATION.md and "
    "docs/PREREG-TRANSFER.md name it). Those files are not edited. A changed gate is either "
    "a new estimator under a new name beside `lc_gated`, or `lc_gated` itself changed with "
    "every table that prints it marked post hoc.",
    "Every artifact that holds an `lc_gated` row was computed by the gate as it is. Sealed "
    "ones (artifacts/study5, artifacts/rig) are not recomputed; for the others the entry "
    "says which were recomputed and which keep the old gate.",
    "The rule is written here for three witnesses, where the missing cell has a closed "
    "form. `lc_gated` also runs on four (`trace+proxy+env+auditor`) and in "
    "`estimators/stratified.py` and `thinning.py`. An adopted rule has to say what "
    "indeterminate means there; this record does not assess those tables.",
    "artifacts/sim_coverage.json is regenerated by `make sim` under the adopted gate, on a "
    "machine that is named, and the cells that move are the ones `committed_seed` lists "
    "for the option, or the entry says why not.",
    "`ll_average` weights every model's point by its BIC, an indeterminate one included, "
    "and `ll_bic` reports the best model's point. No replicate here has an indeterminate "
    "best model; the weight an average gives to one is in `replication`. An entry that "
    "changes the gate says whether those two are left as they are.",
    "The pins in this record (`pins`) are updated with the change, in the same commit as "
    "the entry; until then tests/test_sim_gate_decision.py fails on the changed file.",
    "`make release-manifest`-style records that carry hashes of `src/` (the release manifest, the "
    "recompute records) are remade after the change, alone (D148).",
]


def sha256(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def pins() -> dict:
    return {rel: sha256(rel) for rel in PINNED}


# --- the options ------------------------------------------------------------------------


def decide(ms: list[dict], n: int, lo: float, hi: float, rule: str, tol: float) -> bool:
    """Whether the gate reports the latent-class interval under an option. `ms` are the
    models of `gi.models`; `lo`, `hi` the latent-class interval."""
    if rule == "refuse" and any(m["indeterminate"] for m in gi._supported(ms)):
        return False
    if rule == "drop":
        kept = [dict(m) for m in ms if m["converged"] and not m["indeterminate"]]
        best = min((m["bic_gap"] for m in kept), default=0.0)
        for m in kept:
            m["bic_gap"] -= best
        ms = kept
    return gi.gate(ms, n, lo, hi, tol)[0]


def decisions(ms: list[dict], n: int, lo: float, hi: float) -> dict[str, bool]:
    return {name: decide(ms, n, lo, hi, rule, tol) for name, (rule, tol) in OPTIONS.items()}


def outside_by(ms: list[dict], n: int, lo: float, hi: float) -> float | None:
    """For a table the interval rule refuses: how far outside the latent-class interval
    the furthest well-supported point is. None if the first rule refuses, or nothing is
    outside."""
    sup = gi._supported(ms)
    if not sup or any(not gi._point_ok(m["point"], n) for m in sup):
        return None
    worst = max(max(lo - m["point"], m["point"] - hi) for m in sup)
    return worst if worst > 0 else None


def average_weight(ms: list[dict]) -> float:
    """The share of the BIC weights (exp(-gap/2)) that falls on indeterminate models."""
    conv = [m for m in ms if m["converged"]]
    w = [math.exp(-m["bic_gap"] / 2) for m in conv]
    return sum(x for x, m in zip(w, conv, strict=True) if m["indeterminate"]) / sum(w)


# --- 1 to 3: the committed seed -----------------------------------------------------------


def jitter_options(task: tuple[int, dict, int, int, int]) -> dict:
    """Every option's decision on one replicate's table, `trials` times, each with the
    fit's last digits moved; the latent-class interval is the row's. For each option, the
    number of trials that decide differently from the row."""
    index, row, trials, ulps, seed = task
    table, n = np.array(row["table"]), row["n_observed"]
    _, lo, hi = row["lc"]
    here = row["decisions"]
    rng = np.random.default_rng([seed, index, row["rep"]])
    jitter = gi._Jitter(rng, ulps)
    real = loglinear.np, loglinear.math
    loglinear.np, loglinear.math = gi._NoisyNumpy(jitter), gi._NoisyMath(jitter)
    flips = dict.fromkeys(OPTIONS, 0)
    try:
        with np.errstate(all="ignore"):
            for _ in range(trials):
                got = decisions(gi.models(table), n, lo, hi)
                for name in OPTIONS:
                    flips[name] += got[name] != here[name]
    finally:
        loglinear.np, loglinear.math = real
    return flips


_EXECUTOR: dict[int, concurrent.futures.ProcessPoolExecutor] = {}


def _pool(fn, tasks: list, jobs: int) -> list:
    """`fn` over `tasks`, in order. One set of worker processes for the whole run."""
    if jobs == 1:
        return [fn(t) for t in tasks]
    if jobs not in _EXECUTOR:
        _EXECUTOR[jobs] = concurrent.futures.ProcessPoolExecutor(jobs)
    return list(_EXECUTOR[jobs].map(fn, tasks, chunksize=5))


def _summary(rows: list[dict], name: str) -> dict:
    return coverage.summarise(
        [(r["n_true"], gi._interval(r) if r["decisions"][name] else gi._refusal(r)) for r in rows]
    )


def _listed(row: dict, **more) -> dict:
    return {
        "rep": row["rep"],
        "n_true": row["n_true"],
        "table": row["table"],
        "lc_point_lo_hi": row["lc"],
        "covers_if_reported": row["lc"][1] <= row["n_true"] <= row["lc"][2],
        "supported_indeterminate": row["supported_indeterminate"],
        "decided_by_an_indeterminate_model": row["decided_by_an_indeterminate_model"],
        "bic_gap_of_indeterminate_models": [
            m["bic_gap"] for m in row["models"] if m["indeterminate"] and m["converged"]
        ],
        "decisions": row["decisions"],
        **more,
    }


def scenario_record(name: str, rows: list[dict], committed: dict, jobs: int) -> dict:
    index = list(SCENARIOS).index(name)
    target = committed["scenarios"][name]["estimators"][KEY]
    for r in rows:
        r["decisions"] = decisions(r["models"], r["n_observed"], r["lc"][1], r["lc"][2])
        assert r["decisions"]["as_is"] == r["estimate"].bounded  # the estimator's own
    here = coverage.summarise([(r["n_true"], r["estimate"]) for r in rows])
    flips = _pool(
        jitter_options, [(index, r, JITTER_TRIALS, JITTER_ULPS, JITTER_SEED) for r in rows], jobs
    )
    options = {}
    for opt in OPTIONS:
        s = _summary(rows, opt)
        options[opt] = {
            "summary": s,
            "equals_committed": s == target,
            "cells_differing_from_committed": {
                k: [target[k], s[k]] for k in s if s[k] != target[k]
            },
            "replicates_decided_otherwise_than_as_is": [
                r["rep"] for r in rows if r["decisions"][opt] != r["decisions"]["as_is"]
            ],
            "of_those_reported_under_the_option": [
                r["rep"]
                for r in rows
                if r["decisions"][opt] and r["decisions"][opt] != r["decisions"]["as_is"]
            ],
            "replicates_a_moved_digit_decides_otherwise": [
                r["rep"] for r, f in zip(rows, flips, strict=True) if f[opt]
            ],
        }
    assert options["as_is"]["summary"] == here
    gaps = sorted(
        (g, r["rep"])
        for r in rows
        if not r["decisions"]["as_is"]
        and (g := outside_by(r["models"], r["n_observed"], r["lc"][1], r["lc"][2])) is not None
    )
    at_risk = [
        i
        for i, (r, f) in enumerate(zip(rows, flips, strict=True))
        if r["supported_indeterminate"] or any(f.values()) or len(set(r["decisions"].values())) > 1
    ]
    return {
        "replicates": len(rows),
        "summary_committed": target,
        "summary_here": here,
        "here_equals_committed": here == target,
        "with_a_supported_indeterminate_model": [
            r["rep"] for r in rows if r["supported_indeterminate"]
        ],
        "options": options,
        "interval_rule": {
            "refusals": len(gaps),
            "smallest_distances_outside": [{"rep": rep, "by": g} for g, rep in gaps[:3]],
            "refusals_a_tolerance_would_report": {
                repr(t): sum(1 for g, _ in gaps if g <= t) for t in TOLERANCES
            },
        },
        "listed": [
            _listed(rows[i], moved_digit_trials_deciding_otherwise=flips[i]) for i in at_risk
        ],
    }


# --- 4: other seeds -----------------------------------------------------------------------


def replication_replicate(task: tuple[str, int, int, dict]) -> dict | None:
    """One replicate under another seed. Where a well-supported model is indeterminate
    the latent class is fitted and every option decided; elsewhere nothing is fitted."""
    name, seed, rep, state = task
    row = gi.one_replicate((name, rep, state, False))
    if not row["supported_indeterminate"]:
        return {"zero_cell": 0 in row["table"][1:]}
    table = np.array(row["table"])
    lc = latent_class(table)
    row["lc"] = [float(lc.point), float(lc.lo), float(lc.hi)]
    row.update(gi.classify(row["models"], row["n_observed"], row["lc"][1], row["lc"][2]))
    row["decisions"] = decisions(row["models"], row["n_observed"], row["lc"][1], row["lc"][2])
    return {
        "zero_cell": True,
        "listed": _listed(
            row, seed=seed, bic_weight_on_indeterminate_models=average_weight(row["models"])
        ),
    }


def wilson(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, mid - half), min(1.0, mid + half)]


def replication(reps: int, jobs: int) -> dict:
    out = {}
    for index, name in enumerate(SCENARIOS):
        per_seed, listed, zero = {}, [], 0
        for seed in SEEDS:
            states = coverage.stream_states(SCENARIOS[name], index, reps, seed)
            got = _pool(
                replication_replicate,
                [(name, seed, rep, st) for rep, st in enumerate(states)],
                jobs,
            )
            mine = [g["listed"] for g in got if "listed" in g]
            zero += sum(1 for g in got if g["zero_cell"])
            per_seed[str(seed)] = len(mine)
            listed += mine
        total = reps * len(SEEDS)
        k = len(listed)

        def count(pred, listed=listed) -> int:
            return sum(1 for r in listed if pred(r))

        out[name] = {
            "replicates": total,
            "with_a_zero_cell": zero,
            "with_a_supported_indeterminate_model": k,
            "rate": k / total,
            "rate_wilson_95": wilson(k, total),
            "per_seed": per_seed,
            "decided_by_an_indeterminate_model": count(
                lambda r: r["decided_by_an_indeterminate_model"]
            ),
            "reported_under": {o: count(lambda r, o=o: r["decisions"][o]) for o in OPTIONS},
            "reported_as_is_and_not_covering": count(
                lambda r: r["decisions"]["as_is"] and not r["covers_if_reported"]
            ),
            "largest_bic_weight_on_indeterminate_models": max(
                (r["bic_weight_on_indeterminate_models"] for r in listed), default=None
            ),
            "listed": listed,
        }
    return {"seeds": list(SEEDS), "reps_per_seed": reps, "scenarios": out}


# --- 5: kernels -----------------------------------------------------------------------------


def on_tables(tables: list[list[int]]) -> list[dict]:
    """Every option's decision on each table, in this process."""
    out = []
    for t in tables:
        table = np.array(t)
        ms = gi.models(table)
        lc = latent_class(table)
        n = observed_total(table)
        out.append(
            {
                "table": t,
                "lc_lo_hi": [float(lc.lo), float(lc.hi)],
                "decisions": decisions(ms, n, float(lc.lo), float(lc.hi)),
            }
        )
    return out


def kernels(tables: list[list[int]]) -> dict:
    """`on_tables` in a fresh process per OpenBLAS kernel, same interpreter and numpy."""
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "tables.json"
        path.write_text(json.dumps(tables))
        for core in gi.CORETYPES:
            env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_CORETYPE"}
            if core:
                env["OPENBLAS_CORETYPE"] = core
            got = subprocess.run(
                [sys.executable, __file__, "--tables", str(path)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if got.returncode != 0:
                runs.append({"OPENBLAS_CORETYPE": core, "ran": False})
                continue
            runs.append({"OPENBLAS_CORETYPE": core, "ran": True, "rows": json.loads(got.stdout)})
    ran = [r for r in runs if r["ran"]]
    differing = {}
    for opt in OPTIONS:
        rows = []
        for i, t in enumerate(tables):
            by = {str(r["OPENBLAS_CORETYPE"]): r["rows"][i]["decisions"][opt] for r in ran}
            if len(set(by.values())) > 1:
                rows.append({"table": t, "reported_by_kernel": by})
        differing[opt] = rows
    lc_same = all(
        len({tuple(r["rows"][i]["lc_lo_hi"]) for r in ran}) == 1 for i in range(len(tables))
    )
    return {
        "tables": len(tables),
        "kernels_tried": [r["OPENBLAS_CORETYPE"] for r in runs],
        "kernels_run": [r["OPENBLAS_CORETYPE"] for r in ran],
        "latent_class_interval_same_under_every_kernel": lc_same,
        "tables_decided_differently_between_kernels": differing,
        "count": {opt: len(v) for opt, v in differing.items()},
    }


# --- 6: what reads the cells ----------------------------------------------------------------


def _paper_tables(doc: dict) -> dict[str, str]:
    """The paper's tables as scripts/paper_tables.py writes them when artifacts/
    sim_coverage.json is `doc`. Written to a scratch folder and read back."""
    import paper_tables as pt

    real_load, real_out = pt.load, pt.OUT
    with tempfile.TemporaryDirectory() as tmp:
        pt.OUT = Path(tmp)
        pt.load = lambda rel: (
            json.loads(json.dumps(doc)) if rel == "sim_coverage.json" else (real_load(rel))
        )
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                pt.main([])
        finally:
            pt.load, pt.OUT = real_load, real_out
        return {p.name: p.read_text() for p in sorted(Path(tmp).glob("*.tex"))}


def _sim_table(doc: dict) -> list[str]:
    import sim_table

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sim_coverage.json"
        path.write_text(json.dumps(doc))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            sim_table.main([str(path)])
    return buf.getvalue().splitlines()


def _with(committed: dict, summaries: dict[str, dict]) -> dict:
    doc = json.loads(json.dumps(committed))
    for name, s in summaries.items():
        doc["scenarios"][name]["estimators"][KEY] = s
    return doc


def downstream(committed: dict, by_option: dict[str, dict[str, dict]]) -> dict:
    """For each option: which built tables differ from the ones built from the artifact."""
    base_tex, base_md = _paper_tables(committed), _sim_table(committed)
    tree = {p.name: p.read_text() for p in sorted((ROOT / "paper" / "tables").glob("*.tex"))}
    built = BUILT_PAPER.read_text()
    findings = (ROOT / "docs" / "SIM-FINDINGS.md").read_text()
    out = {
        "paper_tables_from_the_artifact_equal_the_tree": base_tex == tree,
        "sim_findings_holds_every_row_built_from_the_artifact": all(
            line in findings for line in base_md if line.startswith("| ")
        ),
        "tables_printing_a_cell_of_the_estimator": sorted(
            name
            for name, text in _paper_tables(
                _with(committed, dict.fromkeys(committed["scenarios"], SENTINEL))
            ).items()
            if text != base_tex[name]
        ),
        "options": {},
    }
    for opt, summaries in by_option.items():
        doc = _with(committed, summaries)
        tex, md = _paper_tables(doc), _sim_table(doc)
        changed = sorted(name for name in tex if tex[name] != base_tex[name])
        out["options"][opt] = {
            "paper_tables_changed": changed,
            "of_those_in_the_built_paper": [
                name for name in changed if f"tables/{name[:-4]}}}" in built
            ],
            "sim_findings_rows_changed": [
                {"from": a, "to": b} for a, b in zip(base_md, md, strict=True) if a != b
            ],
        }
    return out


# --- the record -----------------------------------------------------------------------------


def summaries_by_option(seed_part: dict) -> dict[str, dict[str, dict]]:
    return {
        opt: {name: sc["options"][opt]["summary"] for name, sc in seed_part.items()}
        for opt in OPTIONS
    }


def all_tables(record: dict) -> list[list[int]]:
    seen, out = set(), []
    parts = [sc["listed"] for sc in record["committed_seed"].values()]
    parts += [sc["listed"] for sc in record["replication"]["scenarios"].values()]
    for rows in parts:
        for r in rows:
            if tuple(r["table"]) not in seen:
                seen.add(tuple(r["table"]))
                out.append(r["table"])
    return out


def check(record: dict) -> list[str]:
    """The parts of a record that take seconds, made again here. Problems, as text."""
    problems = []
    now = pins()
    for rel, digest in record["pins"].items():
        if now.get(rel) != digest:
            problems.append(
                f"{rel} is not the file this record was made on: adopting an option, or "
                "regenerating the artifact, needs the record made again and a decision entry"
            )
    if record["adopted"] is not None:
        problems.append("the record says an option was adopted; this script adopts none")
    committed = json.loads(SIM.read_text())
    for name, sc in record["committed_seed"].items():
        if sc["summary_committed"] != committed["scenarios"][name]["estimators"][KEY]:
            problems.append(f"{name}: summary_committed is not the artifact's")
    again = downstream(committed, summaries_by_option(record["committed_seed"]))
    if _clean(again) != record["downstream"]:
        problems.append("downstream: built again, it differs from the record")
    return problems


# --- the record, as a page ------------------------------------------------------------------

REPORT = ROOT / "docs" / "SIM-GATE-DECISION.md"
NOT_SHOWN = [
    "Which option is right. The record says what each does; the choice is the owner's.",
    "The machine that wrote the artifact, and which replicate it refused (D165).",
    "Any machine but this one. The kernels are OpenBLAS's on one processor; another "
    "libm or another architecture is not tried.",
    "Four witnesses, the stratified gate and the thinning tables: no closed form is "
    "written for them here, and no table of theirs is classified.",
    "The other kernels on the replicates that are not listed. Under them only the listed "
    "tables are decided again; a difference elsewhere would not be seen here. D155 and "
    "D150 are the reruns of the whole sweep.",
    "More than the moved digits tried. A decision no trial changed is not proved fixed.",
]


def _row(cells: list) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _reps(v: list) -> str:
    return ", ".join(str(x) for x in v) if v else "none"


def report(record: dict) -> str:
    """docs/SIM-GATE-DECISION.md, every number from the record."""
    opts = list(record["options"])
    seed_part, rep, ker, down = (
        record["committed_seed"],
        record["replication"],
        record["kernels"],
        record["downstream"],
    )
    out = [
        "# The indeterminate gate: what each choice would change",
        "",
        "Written by `scripts/sim_gate_decision.py --report` from "
        "`tests/fixtures/repro/sim_gate_decision.json`; not edited by hand "
        "(`tests/test_sim_gate_decision.py` builds it again). Post hoc. No option is adopted: "
        f"`adopted` is `{json.dumps(record['adopted'])}`. The entry is in `docs/DECISIONS.md` "
        "under the title of this page; D165 is what it follows.",
        "",
        f"Estimator `{record['estimator']}`, {record['reps']} replicates per scenario, seed "
        f"{record['seed']} (the artifact's), commit `{record['commit'][:7]}`, "
        f"{record['machine']['system']} {record['machine']['machine']}, Python "
        f"{record['machine']['python']}, numpy {record['machine']['numpy']}.",
        "",
        "## The options",
        "",
        _row(["option", "rule", "tolerance at the interval's ends"]),
        _row(["---"] * 3),
    ]
    for name, o in record["options"].items():
        out.append(_row([f"`{name}`", record["meaning"][o["rule"]], o["tolerance"] or "none"]))
    out += [
        "",
        "## 1. The artifact's seed, every scenario",
        "",
        "`differs` is the number of cells of the summary that differ from "
        "`artifacts/sim_coverage.json`. `otherwise` are the replicates the option decides "
        "otherwise than `as_is` on this machine. `moved digit` are the replicates on which "
        f"at least one of {record['jitter']['trials']} trials with the fit's last digits "
        "moved decides otherwise than the option does unmoved.",
        "",
        _row(
            [
                "scenario",
                "option",
                "coverage",
                "unbounded",
                "mean width",
                "finite points",
                "differs",
                "otherwise",
                "moved digit",
            ]
        ),  # fmt: skip
        _row(["---"] * 9),
    ]
    for name, sc in seed_part.items():
        t = sc["summary_committed"]
        out.append(
            _row(
                [
                    name,
                    "*artifact*",
                    t["coverage"],
                    t["unbounded_rate"],
                    t["mean_width"],
                    t["finite_points"],
                    "",
                    "",
                    "",
                ]
            )  # fmt: skip
        )
        for o in opts:
            v = sc["options"][o]
            m = v["summary"]
            out.append(
                _row(
                    [
                        name,
                        f"`{o}`",
                        m["coverage"],
                        m["unbounded_rate"],
                        m["mean_width"],
                        m["finite_points"],
                        len(v["cells_differing_from_committed"]),
                        _reps(v["replicates_decided_otherwise_than_as_is"]),
                        _reps(v["replicates_a_moved_digit_decides_otherwise"]),
                    ]
                )  # fmt: skip
            )
    out += [
        "",
        "## 2. The tolerance",
        "",
        "A tolerance can only turn a refusal of the interval rule into a report. For each "
        "scenario: the refusals of that rule, how far outside the latent-class interval "
        "the furthest well-supported point is on the closest of them, and how many a "
        "tolerance of each size would report.",
        "",
        _row(["scenario", "refusals", "closest, outside by", *[repr(t) for t in TOLERANCES]]),
        _row(["---"] * (3 + len(TOLERANCES))),
    ]
    for name, sc in seed_part.items():
        r = sc["interval_rule"]
        near = ", ".join(f"{d['by']:.3g}" for d in r["smallest_distances_outside"]) or "none"
        out.append(
            _row(
                [
                    name,
                    r["refusals"],
                    near,
                    *[r["refusals_a_tolerance_would_report"][repr(t)] for t in TOLERANCES],
                ]
            )  # fmt: skip
        )
    out += [
        "",
        "## 3. Other seeds",
        "",
        f"Seeds {rep['seeds'][0]} to {rep['seeds'][-1]}, {rep['reps_per_seed']} replicates "
        "each, the sweep's own streams. `0/0 supported` is the number of replicates with a "
        "well-supported model whose missing cell is 0/0; the latent class is fitted on "
        "those only, so the columns after it count among them.",
        "",
        _row(
            [
                "scenario",
                "replicates",
                "0/0 supported",
                "rate (Wilson 95%)",
                "per seed",
                *[f"reported `{o}`" for o in opts],
                "reported as is, truth outside",
                "largest BIC weight on 0/0 models",
            ]
        ),  # fmt: skip
        _row(["---"] * (7 + len(opts))),
    ]
    for name, sc in rep["scenarios"].items():
        lo, hi = sc["rate_wilson_95"]
        w = sc["largest_bic_weight_on_indeterminate_models"]
        out.append(
            _row(
                [
                    name,
                    sc["replicates"],
                    sc["with_a_supported_indeterminate_model"],
                    f"{sc['rate']:.4f} ({lo:.4f} to {hi:.4f})",
                    " ".join(str(v) for v in sc["per_seed"].values()),
                    *[sc["reported_under"][o] for o in opts],
                    sc["reported_as_is_and_not_covering"],
                    "" if w is None else f"{w:.3f}",
                ]
            )  # fmt: skip
        )
    out += [
        "",
        "## 4. Kernels",
        "",
        f"{ker['tables']} tables: every one listed by sections 1 and 3. Each option decided "
        "on each, in a fresh process per kernel. Run: "
        + ", ".join("default" if k is None else k for k in ker["kernels_run"])
        + ". Tried and not run on this processor: "
        + (", ".join(k for k in ker["kernels_tried"] if k not in ker["kernels_run"]) or "none")
        + ". The latent-class interval is "
        + ("the same" if ker["latent_class_interval_same_under_every_kernel"] else "not the same")
        + " under every kernel run.",
        "",
        _row(["option", "tables decided differently between kernels"]),
        _row(["---"] * 2),
    ]
    out += [_row([f"`{o}`", ker["count"][o]]) for o in opts]
    out += [
        "",
        "## 5. What reads the cells",
        "",
        "The paper's tables and the table of `docs/SIM-FINDINGS.md`, built from a copy of "
        "the artifact holding each option's summaries. Built from the artifact itself the "
        "paper's tables "
        + ("equal" if down["paper_tables_from_the_artifact_equal_the_tree"] else "DO NOT equal")
        + " the tree's, and `docs/SIM-FINDINGS.md` "
        + ("holds" if down["sim_findings_holds_every_row_built_from_the_artifact"] else "LACKS")
        + " every row. Tables of the paper that print any cell of the estimator: "
        + (", ".join(f"`{t}`" for t in down["tables_printing_a_cell_of_the_estimator"]) or "none")
        + ".",
        "",
        _row(
            [
                "option",
                "paper tables changed",
                "of those, in the built paper",
                "rows of docs/SIM-FINDINGS.md changed",
            ]
        ),  # fmt: skip
        _row(["---"] * 4),
    ]
    for o in opts:
        d = down["options"][o]
        out.append(
            _row(
                [
                    f"`{o}`",
                    ", ".join(f"`{t}`" for t in d["paper_tables_changed"]) or "none",
                    ", ".join(f"`{t}`" for t in d["of_those_in_the_built_paper"]) or "none",
                    len(d["sim_findings_rows_changed"]),
                ]
            )  # fmt: skip
        )
    out += ["", "## 6. What adopting an option after the freeze needs", ""]
    out += [f"{i}. {line}" for i, line in enumerate(record["requirements"], 1)]
    out += ["", "## Not shown", ""]
    out += [f"- {line}" for line in NOT_SHOWN]
    return "\n".join(out) + "\n"


_clean = gi._clean


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--jobs", type=int, default=1, help="worker processes")
    ap.add_argument("--scratch", type=Path, help="keep finished parts here; a rerun reads them")
    ap.add_argument("--reps", type=int, help="fewer replicates, for a trial run with --out")
    ap.add_argument("--tables", type=Path, help="a JSON list of tables; decisions to stdout")
    ap.add_argument("--report", action="store_true", help=f"write {REPORT.name} from the record")
    ap.add_argument("--check", nargs="?", const=OUT, type=Path, help="a record; quick parts")
    args = ap.parse_args(argv)
    if args.tables:
        print(json.dumps(on_tables(json.loads(args.tables.read_text()))))
        return 0
    if args.report:
        REPORT.write_text(report(json.loads(OUT.read_text())))
        print(f"wrote {REPORT}")
        return 0
    if args.check:
        problems = check(json.loads(args.check.read_text()))
        if args.check == OUT and REPORT.read_text() != report(json.loads(OUT.read_text())):
            problems.append(f"{REPORT.name} is not the record's page: --report writes it")
        for p in problems:
            print(p)
        print("check: " + ("FAIL" if problems else "pass"))
        return 1 if problems else 0
    committed = json.loads(SIM.read_text())
    reps, seed = args.reps or committed["reps"], committed["seed"]
    if args.reps and not args.out:
        ap.error("--reps is for a trial run: give --out")
    key = hashlib.sha256(json.dumps([pins(), reps, seed, list(SEEDS)]).encode()).hexdigest()[:12]

    def part(name: str, make):
        """A finished part, kept under --scratch and read back by a rerun on the same
        files (the key is the pins, the replicates and the seeds)."""
        path = args.scratch / f"{key}-{name}.json" if args.scratch else None
        if path and path.exists():
            return json.loads(path.read_text())
        got = json.loads(gi._dump(make()))
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(got))
        print(f"{name}: done", flush=True)
        return got

    def seed_scenario(name: str) -> dict:
        states = coverage.stream_states(SCENARIOS[name], list(SCENARIOS).index(name), reps, seed)
        rows = _pool(
            gi.one_replicate,
            [(name, rep, state, True) for rep, state in enumerate(states)],
            args.jobs,
        )
        return scenario_record(name, rows, committed, args.jobs)

    seed_part = {name: part(name, lambda name=name: seed_scenario(name)) for name in SCENARIOS}
    rep_part = part("replication", lambda: replication(reps, args.jobs))
    record = {
        "about": "Written by scripts/sim_gate_decision.py. What each way of settling the "
        f"indeterminate gate of {KEY} (D165) would change: every scenario at the artifact's "
        "seed, the tolerance, moved digits, other seeds, kernels, and the tables that read "
        "the cells. No option is adopted. Not an artifact.",
        "commit": ke.head(),
        "machine": ke.machine(),
        "reps": reps,
        "seed": seed,
        "estimator": KEY,
        "adopted": None,
        "pins": pins(),
        "options": {
            name: {"rule": rule, "tolerance": tol} for name, (rule, tol) in OPTIONS.items()
        },
        "meaning": MEANING,
        "jitter": {"trials": JITTER_TRIALS, "ulps": JITTER_ULPS, "seed": JITTER_SEED},
        "committed_seed": seed_part,
        "replication": rep_part,
    }
    record["kernels"] = kernels(all_tables(record))
    record["downstream"] = downstream(committed, summaries_by_option(seed_part))
    record["requirements"] = REQUIREMENTS
    out = args.out or OUT
    out.write_text(gi._dump(record))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
