#!/usr/bin/env python3
"""The two ways of settling the indeterminate gate that D182 left, as functions that run.

D182 read the record of D175 and found that two of the six options decide the same under
every moved digit and every kernel tried: refuse on a well-supported model whose missing
cell is 0/0, or leave such a model out, each with a tolerance at the ends of the
latent-class interval. It said what the record could not: neither had been run as an
estimator, nothing said what a 0/0 is on four witnesses, and nothing separated the two.
This script does the part of that which a program can, and adopts nothing.

  1. Candidates. Each of the two is written as a function with the signature of
     `diagnostics.lc_gated`, for three witnesses, and handed to `coverage.run_once` in the
     place of the sweep's estimators, on every replicate of every scenario at the
     artifact's seed. Its summary is `coverage.summarise`'s and is compared with the one
     D175's record predicted for the option, and with the artifact.
  2. Two readings of what the registered gate says about a 0/0, each a computation.
     (a) `diagnostics.lc_gated`, not edited, given the undefined cell as what IEEE
     arithmetic gives for 0/0, a NaN. (b) The same model read by `loglinear.Profile`, the
     likelihood of N on the full table that the registered intervals are cut from: where
     its maximum is, whether its interval is bounded, and what the gate decides when that
     maximum stands for the model's point.
  3. Four witnesses. A model whose point is undefined is found without a closed form, by
     whether a well-supported point moves when the fit's last digits are moved. The test
     is held to the closed form on every three-witness table, then applied to the
     four-witness tables of the sweep.
  4. What holds an `lc_gated` row: the calls in `src/` and the artifacts, with which of
     them are frozen.

The candidates live here and not in `src/`: `lc_gated` is registered and its file is pinned
by D175's record. Nothing is zeroed here; the tables are `coverage.run_once`'s. It writes a
record, not an artifact, and replaces nothing.

Usage: uv run python scripts/sim_gate_owner_choice.py [--jobs N]   (the sweep; record and page)
       uv run python scripts/sim_gate_owner_choice.py --listed     (no sweep: the listed tables)
       uv run python scripts/sim_gate_owner_choice.py --report     (the page from the record)
       uv run python scripts/sim_gate_owner_choice.py --check      (the parts that take a minute)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import platform
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hygiene  # noqa: E402
import sim_gate_indeterminate as gi  # noqa: E402

from lacuna import coverage  # noqa: E402
from lacuna.estimators import Estimate, diagnostics, loglinear  # noqa: E402
from lacuna.estimators.diagnostics import DELTA_BIC  # noqa: E402
from lacuna.estimators.latent_class import latent_class  # noqa: E402
from lacuna.estimators.loglinear import CAP_RATIO, fit_conditional, model_space  # noqa: E402
from lacuna.histories import n_witnesses, observed_total  # noqa: E402
from lacuna.sim import SCENARIOS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "artifacts" / "sim_coverage.json"
SOURCE = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_decision.json"
OWNER = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_decision.json"
OUT = ROOT / "tests" / "fixtures" / "repro" / "sim_gate_owner_choice.json"
PAGE = ROOT / "docs" / "SIM-GATE-OWNER-CHOICE.md"
KEY = gi.KEY
TOLERANCE = gi.TOLERANCE
UNREPRODUCED = "l0_auditor_copies_trace"
PINNED = (
    "artifacts/sim_coverage.json",
    "src/lacuna/estimators/diagnostics.py",
    "src/lacuna/estimators/loglinear.py",
    "src/lacuna/estimators/latent_class.py",
    "src/lacuna/coverage.py",
    "tests/fixtures/repro/sim_gate_decision.json",
    "tests/fixtures/repro/sim_gate_owner_decision.json",
)
# Part 3. A well-supported point that moves by more than this share of itself when the
# fit's last digits are moved by one unit is called moving. The record gives the largest
# spread under the line and the smallest over it, which are many orders apart.
SPREAD_LINE = 1e-9
SPREAD_TRIALS = 6
DECISION_TRIALS = 20
JITTER_ULPS = 1
JITTER_SEED = 2026


# --- 1: the candidates --------------------------------------------------------------------

_LC: dict = {}


def _lc(counts: np.ndarray, **lc_kw) -> Estimate:
    """`latent_class`, kept for the last table so that two candidates on one table fit it
    once. It is a function of the table (it keys its own generator on it)."""
    key = (np.asarray(counts).tobytes(), tuple(sorted(lc_kw.items())))
    if _LC.get("key") != key:
        _LC["key"], _LC["est"] = key, latent_class(counts, **lc_kw)
    return _LC["est"]


def _profile_point(counts: np.ndarray, pairs) -> tuple[float, float, float]:
    """(maximum, lower end, upper end) of `loglinear.Profile` for one model: the N at
    which the likelihood of the full table is largest, and the registered 95% interval."""
    n = observed_total(counts)
    prof = loglinear.Profile(counts, pairs)
    mle, ll = prof.maximise(n)
    lo, hi = prof.interval(mle, ll)
    return float(mle), lo, hi


def _gate(
    counts: np.ndarray, rule: str, name: str, delta_bic: float, tol: float, lc_kw: dict
) -> Estimate:
    n = observed_total(counts)
    if n_witnesses(counts) != 3:
        raise ValueError("a 0/0 missing cell has a closed form for three witnesses only")
    fits = [f for f in (fit_conditional(counts, m) for m in model_space(3)) if f.converged]
    undefined = {f.pairs for f in fits if gi.closed_form(counts, f.pairs) == "0/0"}
    detail = {"rule": rule, "tolerance": tol, "models_with_a_0/0_cell": len(undefined)}

    def refuse(why: str) -> Estimate:
        return Estimate(name, n, math.inf, float(n), math.inf, {**detail, "refused": why})

    if rule == "drop":
        fits = [f for f in fits if f.pairs not in undefined]
    if not fits:
        return refuse("no model is left")
    best = min(f.bic for f in fits)
    supported = [f for f in fits if f.bic - best <= delta_bic]
    if rule == "refuse" and any(f.pairs in undefined for f in supported):
        return refuse("a well-supported model's missing cell is 0/0")
    points = []
    for f in supported:
        if rule == "profile" and f.pairs in undefined:
            try:
                points.append(_profile_point(counts, f.pairs)[0])
            except (loglinear.ConvergenceError, FloatingPointError):
                points.append(math.inf)
        else:
            points.append(n + f.z0)
    if any(not (math.isfinite(p) and p <= CAP_RATIO * n) for p in points):
        return refuse("a well-supported model is unbounded")
    est = _lc(counts, **lc_kw)
    if not all(est.lo - tol <= p <= est.hi + tol for p in points):
        return refuse("well-supported models fall outside the lc interval")
    return Estimate(name, n, est.point, est.lo, est.hi, {**detail, **est.detail})


def lc_gated_refuse_tol(
    counts: np.ndarray, delta_bic: float = DELTA_BIC, tol: float = TOLERANCE, **lc_kw
) -> Estimate:
    """Option `refuse_tolerant`: `lc_gated`'s two rules, before them a refusal when a
    well-supported model's missing cell is 0/0 in exact arithmetic, and a point within
    `tol` of an end of the latent-class interval counted as inside."""
    return _gate(counts, "refuse", "lc_gated_refuse_tol", delta_bic, tol, lc_kw)


def lc_gated_drop_tol(
    counts: np.ndarray, delta_bic: float = DELTA_BIC, tol: float = TOLERANCE, **lc_kw
) -> Estimate:
    """Option `drop_tolerant`: `lc_gated`'s two rules on the family without the models
    whose missing cell is 0/0 in exact arithmetic (the best BIC is taken among the rest),
    and a point within `tol` of an end of the latent-class interval counted as inside."""
    return _gate(counts, "drop", "lc_gated_drop_tol", delta_bic, tol, lc_kw)


def _profile_gate(counts: np.ndarray, tol: float = TOLERANCE) -> Estimate:
    """Reading (b), not a candidate: the gate with the full-table maximum standing for the
    point of a model whose fitted missing cell is 0/0."""
    return _gate(counts, "profile", "lc_gated_profile", DELTA_BIC, tol, {})


CANDIDATES = {"refuse_tolerant": lc_gated_refuse_tol, "drop_tolerant": lc_gated_drop_tol}


# --- 2a: the registered function with the undefined cell as a NaN ---------------------------


def _fit_with_nan(counts: np.ndarray, pairs) -> loglinear.ConditionalFit:
    f = fit_conditional(counts, pairs)
    if f.converged and len(counts) == 8 and gi.closed_form(counts, pairs) == "0/0":
        return loglinear.ConditionalFit(f.pairs, f.n, math.nan, f.bic, True)
    return f


class _exact_cell:
    """Inside: `diagnostics` fits through `_fit_with_nan`. Its own lines are not changed."""

    def __enter__(self):
        self.real = diagnostics.fit_conditional
        diagnostics.fit_conditional = _fit_with_nan

    def __exit__(self, *exc):
        diagnostics.fit_conditional = self.real


def _points(table: np.ndarray) -> list:
    return gi._clean(diagnostics.supported_points(table))


# --- 3: a moving point, with no closed form -------------------------------------------------


class _jittered:
    def __init__(self, rng: np.random.Generator):
        self.jitter = gi._Jitter(rng, JITTER_ULPS)

    def __enter__(self):
        self.real = loglinear.np, loglinear.math
        loglinear.np, loglinear.math = gi._NoisyNumpy(self.jitter), gi._NoisyMath(self.jitter)
        self.err = np.errstate(all="ignore")
        self.err.__enter__()

    def __exit__(self, *exc):
        self.err.__exit__(*exc)
        loglinear.np, loglinear.math = self.real


def spread(table: np.ndarray, rng: np.random.Generator, trials: int = SPREAD_TRIALS) -> float:
    """The largest relative move of a well-supported point of `diagnostics.supported_points`
    over `trials` fits with the last digits moved. Infinite if the list changes length or a
    point changes between bounded and not."""
    base = diagnostics.supported_points(table)
    worst = 0.0
    with _jittered(rng):
        for _ in range(trials):
            got = diagnostics.supported_points(table)
            if len(got) != len(base):
                return math.inf
            for a, b in zip(base, got, strict=True):
                if math.isinf(a) and math.isinf(b):
                    continue
                if math.isinf(a) or math.isinf(b):
                    return math.inf
                worst = max(worst, abs(a - b) / max(abs(a), 1.0))
    return worst


def _reports(points: list[float], lo: float, hi: float) -> bool:
    """`lc_gated`'s two rules on a list of supported points and a latent-class interval."""
    return all(math.isfinite(p) for p in points) and all(lo <= p <= hi for p in points)


def four_witnesses(table: np.ndarray, n_true: int, rng: np.random.Generator) -> dict:
    """A four-witness table with a moving point: `lc_gated`'s decision on it here, and in
    how many of `DECISION_TRIALS` fits with moved digits the decision is the other one."""
    est = diagnostics.lc_gated(table)
    lc = est if est.bounded else latent_class(table)
    flips = 0
    with _jittered(rng):
        for _ in range(DECISION_TRIALS):
            flips += _reports(diagnostics.supported_points(table), lc.lo, lc.hi) != est.bounded
    return {
        "table": [int(c) for c in table],
        "n_true": n_true,
        "lc_point_lo_hi": [float(lc.point), float(lc.lo), float(lc.hi)],
        "covers_if_reported": lc.lo <= n_true <= lc.hi,
        "reported_here": est.bounded,
        "moved_digit_trials_deciding_otherwise": flips,
    }


# --- the sweep's tables -----------------------------------------------------------------------


def one_replicate(task: tuple[str, int, dict]) -> dict:
    name, rep, state = task
    index = list(SCENARIOS).index(name)
    tables: dict[int, np.ndarray] = {}

    def through(fn):
        def run(table: np.ndarray) -> Estimate:
            if len(table) != 8:  # the candidates are written for three witnesses
                tables[4] = np.array(table)
                n = observed_total(table)
                return Estimate("not_run", n, math.inf, float(n), math.inf, {})
            tables[3] = np.array(table)
            return fn(table)

        return run

    per_set, gammas = coverage.PER_SET, coverage.ANCHOR_GAMMAS
    coverage.PER_SET = {c: through(fn) for c, fn in CANDIDATES.items()}
    coverage.ANCHOR_GAMMAS = ()
    try:
        rng = np.random.default_rng()
        rng.bit_generator.state = state
        n_true, ests = coverage.run_once(SCENARIOS[name], rng)
    finally:
        coverage.PER_SET, coverage.ANCHOR_GAMMAS = per_set, gammas
    t3 = tables[3]
    row = {"rep": rep, "n_true": n_true, "n_observed": observed_total(t3)}
    for c in CANDIDATES:
        e = ests[f"{c}@trace+proxy+env"]
        row[c] = [float(e.point), float(e.lo), float(e.hi)]
    row["supported_zero_over_zero"] = sum(m["indeterminate"] for m in gi._supported(gi.models(t3)))
    registered = _points(t3)
    with _exact_cell():
        row["nan_changes_the_supported_points"] = _points(t3) != registered
    row["spread3"] = spread(t3, np.random.default_rng([JITTER_SEED, index, rep, 3]))
    if 4 in tables:
        row["spread4"] = spread(tables[4], np.random.default_rng([JITTER_SEED, index, rep, 4]))
        if row["spread4"] > SPREAD_LINE:
            row["four"] = four_witnesses(
                tables[4], n_true, np.random.default_rng([JITTER_SEED, index, rep, 5])
            )
    return row


def replicates(name: str, reps: int, seed: int, jobs: int) -> list[dict]:
    index = list(SCENARIOS).index(name)
    states = coverage.stream_states(SCENARIOS[name], index, reps, seed)
    tasks = [(name, rep, state) for rep, state in enumerate(states)]
    if jobs == 1:
        return [one_replicate(t) for t in tasks]
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(one_replicate, tasks, chunksize=5))


def _estimate(row: dict, c: str) -> Estimate:
    point, lo, hi = row[c]
    return Estimate(c, row["n_observed"], point, lo, hi, {})


def _differing(a: dict, b: dict) -> dict:
    return {k: [a[k], b[k]] for k in a if a[k] != b[k]}


def scenario_record(name: str, rows: list[dict], source: dict, committed: dict) -> dict:
    src = source["committed_seed"][name]
    artifact = committed["scenarios"][name]["estimators"][KEY]
    out: dict = {"replicates": len(rows), "candidates": {}}
    for c in CANDIDATES:
        summary = coverage.summarise([(r["n_true"], _estimate(r, c)) for r in rows])
        predicted = src["options"][c]["summary"]
        out["candidates"][c] = {
            "summary": summary,
            "equals_the_source_records_prediction": summary == predicted,
            "cells_differing_from_the_prediction": _differing(predicted, summary),
            "cells_differing_from_the_artifact": _differing(artifact, summary),
        }
    a, b = CANDIDATES
    out["replicates_the_candidates_decide_differently"] = [
        r["rep"] for r in rows if math.isfinite(r[a][2]) != math.isfinite(r[b][2])
    ]
    closed = [r["rep"] for r in rows if r["supported_zero_over_zero"]]
    out["with_a_supported_0/0_model"] = closed
    out["equals_the_source_records_list"] = closed == src["with_a_supported_indeterminate_model"]
    out["nan_changes_the_supported_points"] = [
        r["rep"] for r in rows if r["nan_changes_the_supported_points"]
    ]
    for k in (3, 4):
        got = [(r["rep"], r[f"spread{k}"]) for r in rows if f"spread{k}" in r]
        if not got:
            continue
        over = [(rep, s) for rep, s in got if s > SPREAD_LINE]
        under = [s for _, s in got if s <= SPREAD_LINE]
        out[f"moving_point_{k}_witnesses"] = {
            "tables": len(got),
            "replicates": [rep for rep, _ in over],
            "smallest_spread_over_the_line": min((s for _, s in over), default=None),
            "largest_spread_under_the_line": max(under, default=None),
        }
    out["moving_point_3_witnesses"]["equals_the_closed_forms_list"] = (
        out["moving_point_3_witnesses"]["replicates"] == closed
    )
    if "moving_point_4_witnesses" in out:
        out["moving_point_4_witnesses"]["listed"] = [
            {"rep": r["rep"], "spread": r["spread4"], **r["four"]} for r in rows if "four" in r
        ]
    return out


# --- 2: the listed tables ---------------------------------------------------------------------


def listed_tables(source: dict) -> list[dict]:
    """Every table D175's record lists: the replicates an option decides otherwise at the
    artifact's seed, and the ones with a well-supported 0/0 model under the other seeds."""
    out = []
    for name, sc in source["committed_seed"].items():
        out += [{"scenario": name, "seed": source["seed"], **row} for row in sc["listed"]]
    for name, sc in source["replication"]["scenarios"].items():
        out += [{"scenario": name, **row} for row in sc["listed"]]
    return out


def listed_row(row: dict) -> dict:
    table = np.array(row["table"])
    n = observed_total(table)
    out = {k: row[k] for k in ("scenario", "seed", "rep", "table", "n_true", "lc_point_lo_hi")}
    out["source_decisions"] = {k: row["decisions"][k] for k in ("refuse", *CANDIDATES)}
    out["candidates_report"] = {c: fn(table).bounded for c, fn in CANDIDATES.items()}
    with _exact_cell():
        out["registered_function_with_nan_reports"] = diagnostics.lc_gated(table).bounded
    models = []
    for m in gi._supported(gi.models(table)):
        if not m["indeterminate"]:
            continue
        pairs = tuple(tuple(p) for p in m["pairs"])
        try:
            mle, lo, hi = _profile_point(table, pairs)
            prof = loglinear.Profile(table, pairs)
            drop = prof(float(n)) - prof(float(CAP_RATIO * n))
        except (loglinear.ConvergenceError, FloatingPointError) as e:
            models.append({"pairs": m["pairs"], "profile": type(e).__name__})
            continue
        models.append(
            {
                "pairs": m["pairs"],
                "fitted_point_here": m["point"],
                "bic_gap": m["bic_gap"],
                "profile_maximum": mle,
                "profile_interval": [lo, hi],
                "maximum_is_the_observed_count": mle == n,
                "log_likelihood_lost_from_n_to_the_cap": drop,
            }
        )
    out["supported_0/0_models"] = models
    out["gate_on_the_profile_maximum_reports"] = _profile_gate(table).bounded
    return out


def listed_part(source: dict, limit: int | None = None) -> dict:
    rows = [listed_row(r) for r in listed_tables(source)[:limit]]
    with_model = [r for r in rows if r["supported_0/0_models"]]
    models = [m for r in with_model for m in r["supported_0/0_models"]]
    fitted = [m for m in models if "profile_maximum" in m]
    ends = [m["profile_interval"][1] - m["profile_maximum"] for m in fitted]

    def agree(got: str, want: str, among: list[dict]) -> int:
        return sum(
            (r["candidates_report"][got[10:]] if got.startswith("candidate:") else r[got])
            == r["source_decisions"][want]
            for r in among
        )

    return {
        "tables": len(rows),
        "with_a_supported_0/0_model": len(with_model),
        "candidates": {
            c: {"decides_as_the_source_record_on": agree(f"candidate:{c}", c, rows)}
            for c in CANDIDATES
        },
        "registered_function_with_nan": {
            "what": "`diagnostics.lc_gated`, its lines unchanged, with the fitted missing cell "
            "of a model whose closed form is 0/0 handed to it as a NaN",
            "decides_as_option_refuse_on": agree(
                "registered_function_with_nan_reports", "refuse", rows
            ),
            "refuses_of_those_with_a_supported_0/0_model": sum(
                not r["registered_function_with_nan_reports"] for r in with_model
            ),
            "decides_as_option_drop_tolerant_among_those": agree(
                "registered_function_with_nan_reports", "drop_tolerant", with_model
            ),
        },
        "profile": {
            "what": "`loglinear.Profile` of each well-supported 0/0 model: the likelihood of N "
            "on the full table, from which the registered intervals are cut",
            "models": len(models),
            "models_the_profile_fitted": len(fitted),
            "maximum_is_the_observed_count": sum(
                m["maximum_is_the_observed_count"] for m in fitted
            ),
            "interval_bounded": sum(math.isfinite(m["profile_interval"][1]) for m in fitted),
            "upper_end_above_the_maximum_min_max": [min(ends), max(ends)] if ends else None,
            "log_likelihood_lost_from_n_to_the_cap_min_max": (
                [
                    min(m["log_likelihood_lost_from_n_to_the_cap"] for m in fitted),
                    max(m["log_likelihood_lost_from_n_to_the_cap"] for m in fitted),
                ]
                if fitted
                else None
            ),
            "gate_on_the_maximum_reports_among_those": sum(
                r["gate_on_the_profile_maximum_reports"] for r in with_model
            ),
            "gate_on_the_maximum_decides_as_drop_tolerant_among_those": agree(
                "gate_on_the_profile_maximum_reports", "drop_tolerant", with_model
            ),
            "gate_on_the_maximum_decides_as_refuse_tolerant_among_those": agree(
                "gate_on_the_profile_maximum_reports", "refuse_tolerant", with_model
            ),
            "gate_on_the_maximum_decides_as_drop_tolerant_on_all_tables": agree(
                "gate_on_the_profile_maximum_reports", "drop_tolerant", rows
            ),
        },
        "rows": rows,
    }


# --- 4: what holds an `lc_gated` row ------------------------------------------------------------


def _tracked(*paths: str) -> list[str]:
    got = subprocess.run(
        ["git", "ls-files", "--", *paths], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return sorted(got.stdout.split())


def consumers() -> dict:
    calls = []
    for rel in _tracked("src"):
        if not rel.endswith(".py"):
            continue
        for i, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
            if re.search(r"diagnostics\.lc_gated\b", line) and "import" not in line:
                calls.append(f"{rel}:{i}")
    holders = [
        rel
        for rel in _tracked("artifacts")
        if rel.endswith(".json") and '"lc_gated' in (ROOT / rel).read_text(errors="replace")
    ]
    patterns = hygiene.FROZEN_CLOSED + hygiene.FROZEN_OPEN + ("artifacts/rig/*",)
    frozen = [rel for rel in holders if hygiene._matches(rel, patterns)]
    by_dir: dict[str, int] = {}
    for rel in holders:
        d = rel.rsplit("/", 1)[0] if rel.count("/") > 1 else rel
        d = "/".join(d.split("/")[:2])
        by_dir[d] = by_dir.get(d, 0) + 1
    return {
        "calls_in_src": calls,
        "artifacts_holding_a_row": holders,
        "artifacts_by_directory": by_dir,
        "of_those_frozen_or_sealed": frozen,
        "frozen_patterns": list(patterns),
    }


# --- the record -----------------------------------------------------------------------------


def sha256(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def pins() -> dict:
    return {rel: sha256(rel) for rel in PINNED}


def _commit() -> str:
    got = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return got.stdout.strip()


LIMITS = [
    "One machine, one kernel. The source record's kernels and moved digits were not run "
    "again for the candidates; that the two decide the same under each is the source "
    "record's finding on the listed tables (D175, D182).",
    "The candidates are functions of this script, handed to `coverage.run_once` in the place "
    "of the sweep's estimators. They are not in `src/`, not in `coverage.PER_SET`, and "
    "`make sim` was not run with them; no artifact holds a row of theirs.",
    "The candidates are written for three witnesses, where a 0/0 is a closed form. The test "
    "by a moving point finds the same tables as the closed form on every three-witness "
    "table tried, and that is all that supports reading it as the same thing on four. No "
    "rule for four witnesses is written or run as an estimator here.",
    "The four-witness tables are those of the one scenario of the sweep that has a fourth "
    "witness, at the artifact's seed. `estimators/stratified.py` and `thinning.py` call the "
    "gate on tables made from episodes; none of those tables was classified.",
    "The two readings are computations, not arguments. That the registered lines refuse on "
    "a NaN shows what they do with a value they were never handed; that the full-table "
    "likelihood puts the model at the observed count shows what another likelihood says. "
    "Which of them the gate is for is not decided by either.",
    "The other seeds enter through the tables the source record lists (those with a "
    "well-supported 0/0 model); the candidates were not run on every table of those seeds.",
]


# LIMITS[2] was written before the sweep had run and says the test by a moving point finds
# the closed form's tables. The sweep decides whether it does (D196): where it does not,
# the record carries this sentence in its place.
MOVING_POINT_DIFFERS = (
    "The candidates are written for three witnesses, where a 0/0 is a closed form. The test "
    "by a moving point does not find the same tables as the closed form on the three-witness "
    "tables tried (section 3 and `sweep.*.moving_point_3_witnesses` give the replicates), so "
    "nothing here supports reading it as the same thing on four, and the counts for four "
    "witnesses are counts of that test and not of a 0/0. No rule for four witnesses is "
    "written or run as an estimator here."
)


def limits(same_tables: bool) -> list[str]:
    """The limits of a record that holds the sweep, by what the sweep found."""
    return LIMITS if same_tables else [*LIMITS[:2], MOVING_POINT_DIFFERS, *LIMITS[3:]]


NOT_RUN = (
    "The sweep's part of this script (`make sim-gate-owner-choice`: each candidate handed to "
    "`coverage.run_once` on every replicate of every scenario at the artifact's seed, and the "
    "test for a moving point on the three- and four-witness tables) was started once and "
    "stopped before it finished, because the machine was shared. It wrote nothing, and this "
    "record holds no number of it. What is here is computed on the tables the source record "
    "lists."
)


def build_listed(source: dict, owner: dict, listed: dict) -> dict:
    """The record without the sweep's part: the listed tables, the readings, what holds a
    row. `sweep` is null and says why."""
    return {
        "about": "Written by scripts/sim_gate_owner_choice.py --listed. The two options D182 "
        "left for the gate that compares a 0/0 (D165), run as functions on the tables the "
        "source record lists; two readings of the registered gate, computed; what holds an "
        "lc_gated row. Post hoc. Nothing is adopted and no estimator, artifact or table is "
        "changed. The sweep's part was not finished.",
        "commit": _commit(),
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "reps": source["reps"],
        "seed": source["seed"],
        "estimator": KEY,
        "adopted": None,
        "decided_by": None,
        "pins": pins(),
        "left_by_the_owner_decision_record": owner["left_by_the_two_gates"],
        "candidates": {
            c: {
                "function": fn.__name__,
                "tolerance": TOLERANCE,
                "rule": " ".join(fn.__doc__.split()),
            }
            for c, fn in CANDIDATES.items()
        },
        "sweep": None,
        "sweep_not_run": NOT_RUN,
        "listed": listed,
        "readings": {
            "registered_function_with_nan_is_option_refuse": (
                listed["registered_function_with_nan"]["decides_as_option_refuse_on"]
                == listed["tables"]
            ),
            "gate_on_the_profile_maximum_is_option_drop_tolerant": (
                listed["profile"]["gate_on_the_maximum_decides_as_drop_tolerant_on_all_tables"]
                == listed["tables"]
            ),
        },
        "consumers": consumers(),
        "unreproduced": {
            "scenario": UNREPRODUCED,
            "cells_no_rerun_gives": owner["unreproduced"]["cells_no_rerun_gives"],
            "options_the_source_record_finds_giving_the_artifacts_summary": owner["unreproduced"][
                "options_that_give_the_artifacts_summary"
            ],
        },
        "limits": [NOT_RUN, *LIMITS[:2], LIMITS[4], LIMITS[5]]
        + [
            "The candidates are written for three witnesses, where a 0/0 is a closed form. "
            "`lc_gated` also runs on four and inside `estimators/stratified.py` and "
            "`thinning.py`. The script holds a test that needs no closed form (`spread`: "
            "whether a well-supported point moves when the fit's last digits are moved); it "
            "was not run over the sweep, so no count for four witnesses is given.",
        ],
    }


def build(source: dict, owner: dict, sweep: dict, listed: dict) -> dict:
    un = sweep[UNREPRODUCED]["candidates"]
    k3 = {n: s["moving_point_3_witnesses"] for n, s in sweep.items()}
    k4 = {
        n: s["moving_point_4_witnesses"]
        for n, s in sweep.items()
        if "moving_point_4_witnesses" in s
    }
    return {
        "about": "Written by scripts/sim_gate_owner_choice.py. The two options D182 left for "
        "the gate that compares a 0/0 (D165), run as functions on the sweep's tables; two "
        "readings of the registered gate, computed; a test for four witnesses; what holds an "
        "lc_gated row. Post hoc. Nothing is adopted and no estimator, artifact or table is "
        "changed.",
        "commit": _commit(),
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "reps": source["reps"],
        "seed": source["seed"],
        "estimator": KEY,
        "adopted": None,
        "decided_by": None,
        "pins": pins(),
        "left_by_the_owner_decision_record": owner["left_by_the_two_gates"],
        "candidates": {
            c: {
                "function": fn.__name__,
                "tolerance": TOLERANCE,
                "rule": " ".join(fn.__doc__.split()),
            }
            for c, fn in CANDIDATES.items()
        },
        "sweep": sweep,
        "sweep_summary": {
            "replicates": sum(s["replicates"] for s in sweep.values()),
            "every_summary_equals_the_source_records_prediction": all(
                c["equals_the_source_records_prediction"]
                for s in sweep.values()
                for c in s["candidates"].values()
            ),
            "the_0/0_lists_equal_the_source_records": all(
                s["equals_the_source_records_list"] for s in sweep.values()
            ),
            "replicates_the_candidates_decide_differently": {
                n: s["replicates_the_candidates_decide_differently"]
                for n, s in sweep.items()
                if s["replicates_the_candidates_decide_differently"]
            },
            "scenarios_where_a_candidate_differs_from_the_artifact": {
                c: sorted(
                    n
                    for n, s in sweep.items()
                    if s["candidates"][c]["cells_differing_from_the_artifact"]
                )
                for c in CANDIDATES
            },
            "nan_changes_the_supported_points_exactly_where_a_0/0_model_is_supported": all(
                s["nan_changes_the_supported_points"] == s["with_a_supported_0/0_model"]
                for s in sweep.values()
            ),
        },
        "listed": listed,
        "readings": {
            "registered_function_with_nan_is_option_refuse": (
                listed["registered_function_with_nan"]["decides_as_option_refuse_on"]
                == listed["tables"]
            ),
            "gate_on_the_profile_maximum_is_option_drop_tolerant": (
                listed["profile"]["gate_on_the_maximum_decides_as_drop_tolerant_on_all_tables"]
                == listed["tables"]
            ),
        },
        "four_witnesses": {
            "line": SPREAD_LINE,
            "trials": SPREAD_TRIALS,
            "decision_trials": DECISION_TRIALS,
            "ulps": JITTER_ULPS,
            "seed": JITTER_SEED,
            "three_witness_tables": sum(v["tables"] for v in k3.values()),
            "the_test_finds_the_closed_forms_tables_in_every_scenario": all(
                v["equals_the_closed_forms_list"] for v in k3.values()
            ),
            "three_witness_tables_with_a_moving_point": sum(
                len(v["replicates"]) for v in k3.values()
            ),
            "smallest_spread_over_the_line": min(
                (v["smallest_spread_over_the_line"] for v in k3.values() if v["replicates"]),
                default=None,
            ),
            "largest_spread_under_the_line": max(
                v["largest_spread_under_the_line"] for v in k3.values()
            ),
            "four_witness_scenarios": {
                n: {
                    "tables": v["tables"],
                    "with_a_moving_point": len(v["replicates"]),
                    "of_those_also_moving_on_three_witnesses": len(
                        set(v["replicates"]) & set(k3[n]["replicates"])
                    ),
                    "of_those_reported_here": sum(r["reported_here"] for r in v["listed"]),
                    "of_those_a_moved_digit_decides_otherwise": sum(
                        r["moved_digit_trials_deciding_otherwise"] > 0 for r in v["listed"]
                    ),
                    "of_those_reported_and_not_covering": sum(
                        r["reported_here"] and not r["covers_if_reported"] for r in v["listed"]
                    ),
                    "smallest_spread_over_the_line": v["smallest_spread_over_the_line"],
                    "largest_spread_under_the_line": v["largest_spread_under_the_line"],
                }
                for n, v in k4.items()
            },
        },
        "consumers": consumers(),
        "unreproduced": {
            "scenario": UNREPRODUCED,
            "cells_no_rerun_gives": owner["unreproduced"]["cells_no_rerun_gives"],
            "candidates_measured_against_the_artifact": {
                c: un[c]["cells_differing_from_the_artifact"] for c in CANDIDATES
            },
            "a_candidate_gives_the_artifacts_summary": any(
                not un[c]["cells_differing_from_the_artifact"] for c in CANDIDATES
            ),
        },
        "limits": limits(all(v["equals_the_closed_forms_list"] for v in k3.values())),
    }


def dump(v: dict) -> str:
    return json.dumps(gi._clean(v), indent=1, allow_nan=False) + "\n"


# --- the page -------------------------------------------------------------------------------


def _row(cells: list) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _yn(v: bool) -> str:
    return "yes" if v else "no"


def _cells(cells: dict) -> str:
    return "; ".join(f"`{k}` {a} to {b}" for k, (a, b) in cells.items()) or "none"


def _g(v) -> str:
    return "none" if v is None else f"{v:.3g}"


def _readings(doc: dict) -> list[str]:
    """Section 2 of the page, from the listed tables alone."""
    li, rd = doc["listed"], doc["readings"]
    nan, prof = li["registered_function_with_nan"], li["profile"]
    ends, lost = (
        prof["upper_end_above_the_maximum_min_max"],
        prof["log_likelihood_lost_from_n_to_the_cap_min_max"],
    )
    return [
        "## 2. What the registered gate says about a 0/0: two readings, computed",
        "",
        "Neither is an argument for an option. Each is what a piece of the registered source "
        "does when asked.",
        "",
        f"**(a) The registered lines, given a NaN.** {nan['what']}. On the {li['tables']} "
        f"listed tables it decides as option `refuse` on {nan['decides_as_option_refuse_on']}. "
        f"Of the {li['with_a_supported_0/0_model']} with a well-supported 0/0 model it refuses "
        f"{nan['refuses_of_those_with_a_supported_0/0_model']} and decides as `drop_tolerant` "
        f"on {nan['decides_as_option_drop_tolerant_among_those']}. `supported_points` already "
        "turns a point that is not finite into an unbounded one, and the first rule refuses "
        "on it; the registered fit never returns a NaN there, it returns the last iterate.",
        "",
        f"**(b) The same model on the full table.** {prof['what']}. Of {prof['models']} "
        "well-supported 0/0 models on those tables it fitted "
        f"{prof['models_the_profile_fitted']}. Its maximum is the observed count (a missing "
        f"cell of zero) for {prof['maximum_is_the_observed_count']}; the interval is bounded "
        f"for {prof['interval_bounded']}, its upper end between "
        + (" and ".join(f"{v:g}" for v in ends) if ends else "none")
        + " above the maximum; the log-likelihood lost between the observed count and "
        f"{CAP_RATIO} times it is between "
        + (" and ".join(f"{v:.3f}" for v in lost) if lost else "none")
        + ". The likelihood the fit maximises (the observed cells alone) is flat in that "
        "cell; this one is not. With that maximum standing for the model's point, the gate "
        f"reports {prof['gate_on_the_maximum_reports_among_those']} of the "
        f"{li['with_a_supported_0/0_model']}, decides as `drop_tolerant` on "
        f"{prof['gate_on_the_maximum_decides_as_drop_tolerant_among_those']} of them and as "
        "`refuse_tolerant` on "
        f"{prof['gate_on_the_maximum_decides_as_refuse_tolerant_among_those']}, and as "
        "`drop_tolerant` on "
        f"{prof['gate_on_the_maximum_decides_as_drop_tolerant_on_all_tables']} of all "
        f"{li['tables']}.",
        "",
        "Reading (a) gives option `refuse` on every listed table: "
        f"{_yn(rd['registered_function_with_nan_is_option_refuse'])}. Reading (b) gives "
        "option `drop_tolerant` on every listed table: "
        f"{_yn(rd['gate_on_the_profile_maximum_is_option_drop_tolerant'])}. "
        + (
            "The two readings of the registered source give the two options. The choice "
            "between them is not made by the source, and it is not made here."
            if all(rd.values())
            else "The readings do not each give one option on every table; see the rows of "
            "the record."
        ),
        "",
    ]


def _holders(doc: dict, number: int) -> list[str]:
    co = doc["consumers"]
    return [
        f"## {number}. What holds an `lc_gated` row",
        "",
        "Calls of `diagnostics.lc_gated` in `src/`: "
        + ", ".join(f"`{c}`" for c in co["calls_in_src"])
        + f". Tracked artifacts holding a row: {len(co['artifacts_holding_a_row'])} ("
        + ", ".join(f"`{d}` {k}" for d, k in co["artifacts_by_directory"].items())
        + "). Of those under a frozen or sealed path ("
        + ", ".join(f"`{p}`" for p in co["frozen_patterns"])
        + f"): {len(co['of_those_frozen_or_sealed'])}. A gate changed in place would leave "
        "every one of these files computed by the gate as it is until it is made again; a "
        "gate under a new name leaves them as they are.",
        "",
    ]


def page_listed(doc: dict) -> str:
    """The page of a record whose sweep part was not run."""
    li, un, m = doc["listed"], doc["unreproduced"], doc["machine"]
    out = [
        "# The indeterminate gate: the two options that are left, as functions",
        "",
        "Written by `scripts/sim_gate_owner_choice.py` from "
        "`tests/fixtures/repro/sim_gate_owner_choice.json`; not edited by hand "
        "(`tests/test_sim_gate_owner_choice.py` builds it again). Post hoc. **No option is "
        "adopted**: `adopted` is `null` here and in both records this one reads, and no "
        "estimator, artifact, table or frozen file is changed. It follows "
        "`docs/SIM-GATE-OWNER-DECISION.md`, which left "
        + " and ".join(f"`{o}`" for o in doc["left_by_the_owner_decision_record"])
        + ". The entry is in `docs/DECISIONS.md` under the title of this page.",
        "",
        f"Estimator `{doc['estimator']}`. Commit `{doc['commit'][:7]}`, {m['system']} "
        f"{m['machine']}, Python {m['python']}, numpy {m['numpy']}, one kernel.",
        "",
        f"**Not run.** {doc['sweep_not_run']}",
        "",
        "## 1. The two options as functions",
        "",
    ]
    for c, v in doc["candidates"].items():
        out.append(f"- `{c}` is `{v['function']}`. {v['rule']}")
    out += [
        "",
        "Each has the signature of `diagnostics.lc_gated`. On the "
        f"{li['tables']} tables the source record lists (the replicates an option decides "
        "otherwise at the artifact's seed, and those with a well-supported 0/0 model under "
        "the other seeds), "
        + ", ".join(
            f"`{c}` decides as the source record on {v['decides_as_the_source_record_on']}"
            for c, v in li["candidates"].items()
        )
        + ". Whether each gives, over the whole sweep, the summary the source record "
        "predicted for it is the part that was not run.",
        "",
    ]
    out += _readings(doc) + _holders(doc, 3)
    out += [
        "## 4. The unreproduced values stay unreproduced",
        "",
        f"The artifact's cells of `{un['scenario']}` that no rerun gives (artifact, then the "
        "source record's machine): "
        + "; ".join(f"`{k}` {x} and {y}" for k, (x, y) in un["cells_no_rerun_gives"].items())
        + ". Options the source record finds giving the artifact's summary: "
        + (
            ", ".join(
                f"`{o}`" for o in un["options_the_source_record_finds_giving_the_artifacts_summary"]
            )
            or "none"
        )
        + ". Nothing on this page makes the committed values reproducible, and adopting "
        "either option would replace them with other numbers, not explain them (D150, D155, "
        "D165).",
        "",
        "## 5. What is settled and what is not",
        "",
        "- Settled by this record: each option that is left is a function that runs, and on "
        "the listed tables it decides as the source record said the option would.",
        "- Not settled: which of the two. Section 2 gives each a reading in the registered "
        "source, and section 3 of `docs/SIM-GATE-OWNER-DECISION.md` says coverage does not "
        "separate them.",
        "- Not settled: the summaries over the whole sweep, and anything on four witnesses.",
        "- The three choices of `docs/SIM-GATE-OWNER-DECISION.md` (leave, a new name, change "
        "in place) stand as written there. Until the owner writes one into "
        "`docs/DECISIONS.md`, nothing is changed.",
        "",
        "## Limits of this evidence",
        "",
    ]
    out += [f"- {line}" for line in doc["limits"]]
    return "\n".join(out) + "\n"


def _moving_and_closed(doc: dict) -> list[str]:
    """Where the test by a moving point and the closed form name different replicates, the
    two lists, scenario by scenario; nothing where they name the same ones (D196)."""
    out = []
    for name, sc in doc["sweep"].items():
        moving = sc["moving_point_3_witnesses"]["replicates"]
        closed = sc["with_a_supported_0/0_model"]
        if moving == closed:
            continue
        only_moving = sorted(set(moving) - set(closed))
        only_closed = sorted(set(closed) - set(moving))
        out.append(
            f"In `{name}` the test names replicates {moving} and the closed form {closed}: "
            f"moving and no well-supported 0/0 model {only_moving}, a well-supported 0/0 "
            f"model and not moving {only_closed}. Why a point moves on a table whose "
            "well-supported models have no 0/0 was not looked into."
        )
    return ["", *out] if out else []


def page(doc: dict) -> str:
    if doc["sweep"] is None:
        return page_listed(doc)
    s, li, fw, co, un = (
        doc["sweep_summary"],
        doc["listed"],
        doc["four_witnesses"],
        doc["consumers"],
        doc["unreproduced"],
    )
    nan, prof, rd = li["registered_function_with_nan"], li["profile"], doc["readings"]
    a, b = doc["candidates"]
    m = doc["machine"]
    out = [
        "# The indeterminate gate: the two options that are left, run",
        "",
        "Written by `scripts/sim_gate_owner_choice.py` from "
        "`tests/fixtures/repro/sim_gate_owner_choice.json`; not edited by hand "
        "(`tests/test_sim_gate_owner_choice.py` builds it again). Post hoc. **No option is "
        "adopted**: `adopted` is `null` here and in both records this one reads, and no "
        "estimator, artifact, table or frozen file is changed. It follows "
        "`docs/SIM-GATE-OWNER-DECISION.md`, which left "
        + " and ".join(f"`{o}`" for o in doc["left_by_the_owner_decision_record"])
        + ". The entry is in `docs/DECISIONS.md` under the title of this page.",
        "",
        f"Estimator `{doc['estimator']}`. {doc['reps']} replicates per scenario, seed "
        f"{doc['seed']}; commit `{doc['commit'][:7]}`, {m['system']} {m['machine']}, Python "
        f"{m['python']}, numpy {m['numpy']}, one kernel.",
        "",
        "## 1. The two options as functions",
        "",
    ]
    for c, v in doc["candidates"].items():
        out.append(f"- `{c}` is `{v['function']}`. {v['rule']}")
    out += [
        "",
        "Each has the signature of `diagnostics.lc_gated` and was handed to "
        "`coverage.run_once` in the place of the sweep's estimators, on "
        f"{s['replicates']} replicates. The summary is `coverage.summarise`'s. `predicted` "
        "asks whether it equals, cell for cell, the summary the source record computed for "
        "the option without running a function.",
        "",
        _row(["scenario", f"`{a}` as predicted", "cells differing from the artifact",
              f"`{b}` as predicted", "cells differing from the artifact"]),
        _row(["---"] * 5),
    ]  # fmt: skip
    for name, sc in doc["sweep"].items():
        ca, cb = sc["candidates"][a], sc["candidates"][b]
        out.append(
            _row(
                [
                    name,
                    _yn(ca["equals_the_source_records_prediction"]),
                    _cells(ca["cells_differing_from_the_artifact"]),
                    _yn(cb["equals_the_source_records_prediction"]),
                    _cells(cb["cells_differing_from_the_artifact"]),
                ]
            )
        )
    diff = s["replicates_the_candidates_decide_differently"]
    out += [
        "",
        "Every summary equals the prediction: "
        f"{_yn(s['every_summary_equals_the_source_records_prediction'])}. The replicates with "
        "a well-supported 0/0 model are the source record's: "
        f"{_yn(s['the_0/0_lists_equal_the_source_records'])}. Replicates the two functions "
        "decide differently: "
        + ("; ".join(f"{n} {reps}" for n, reps in diff.items()) or "none")
        + f". On the {li['tables']} tables the source record lists (other seeds included), "
        + ", ".join(
            f"`{c}` decides as the source record on {v['decides_as_the_source_record_on']}"
            for c, v in li["candidates"].items()
        )
        + ".",
        "",
        "## 2. What the registered gate says about a 0/0: two readings, computed",
        "",
        "Neither is an argument for an option. Each is what a piece of the registered source "
        "does when asked.",
        "",
        f"**(a) The registered lines, given a NaN.** {nan['what']}. On the {li['tables']} "
        f"listed tables it decides as option `refuse` on {nan['decides_as_option_refuse_on']}. "
        f"Of the {li['with_a_supported_0/0_model']} with a well-supported 0/0 model it refuses "
        f"{nan['refuses_of_those_with_a_supported_0/0_model']} and decides as `drop_tolerant` "
        f"on {nan['decides_as_option_drop_tolerant_among_those']}. Over the sweep's tables, "
        "the NaN changes the list of supported points exactly on the replicates with a "
        "well-supported 0/0 model: "
        f"{_yn(s['nan_changes_the_supported_points_exactly_where_a_0/0_model_is_supported'])}. "
        "`supported_points` already turns a point that is not finite into an unbounded one, "
        "and the first rule refuses on it; the registered fit never returns a NaN there, it "
        "returns the last iterate.",
        "",
        f"**(b) The same model on the full table.** {prof['what']}. Of {prof['models']} "
        f"well-supported 0/0 models on those tables it fitted {prof['models_the_profile_fitted']}. "
        f"Its maximum is the observed count (a missing cell of zero) for "
        f"{prof['maximum_is_the_observed_count']}; the interval is bounded for "
        f"{prof['interval_bounded']}, its upper end between "
        + (
            " and ".join(f"{v:g}" for v in prof["upper_end_above_the_maximum_min_max"])
            if prof["upper_end_above_the_maximum_min_max"]
            else "none"
        )
        + " above the maximum; the log-likelihood lost between the observed count and "
        f"{CAP_RATIO} times it is between "
        + (
            " and ".join(f"{v:.3f}" for v in prof["log_likelihood_lost_from_n_to_the_cap_min_max"])
            if prof["log_likelihood_lost_from_n_to_the_cap_min_max"]
            else "none"
        )
        + ". The likelihood the fit maximises (the observed cells alone) is flat in that "
        "cell; this one is not. With that maximum standing for the model's point, the gate "
        f"reports {prof['gate_on_the_maximum_reports_among_those']} of the "
        f"{li['with_a_supported_0/0_model']}, decides as `drop_tolerant` on "
        f"{prof['gate_on_the_maximum_decides_as_drop_tolerant_among_those']} of them and as "
        "`refuse_tolerant` on "
        f"{prof['gate_on_the_maximum_decides_as_refuse_tolerant_among_those']}, "
        f"and as `drop_tolerant` on "
        f"{prof['gate_on_the_maximum_decides_as_drop_tolerant_on_all_tables']} of all "
        f"{li['tables']}.",
        "",
        "Reading (a) gives option `refuse` on every listed table: "
        f"{_yn(rd['registered_function_with_nan_is_option_refuse'])}. Reading (b) gives "
        "option `drop_tolerant` on every listed table: "
        f"{_yn(rd['gate_on_the_profile_maximum_is_option_drop_tolerant'])}. "
        + (
            "The two readings of the registered source give the two options. The choice "
            "between them is not made by the source, and it is not made here."
            if all(rd.values())
            else "The readings do not each give one option on every table; see the rows of "
            "the record."
        ),
        "",
        "## 3. Four witnesses",
        "",
        "A closed form for the missing cell is written for three witnesses only. The test "
        "used here needs none: a table has a moving point if a well-supported point moves by "
        f"more than {fw['line']:g} of itself in any of {fw['trials']} fits with the last "
        f"digits moved by {fw['ulps']} unit. On the {fw['three_witness_tables']} "
        "three-witness tables it finds, in every scenario, exactly the replicates with a "
        "well-supported 0/0 model: "
        f"{_yn(fw['the_test_finds_the_closed_forms_tables_in_every_scenario'])} "
        f"({fw['three_witness_tables_with_a_moving_point']} tables; smallest spread over the "
        f"line {_g(fw['smallest_spread_over_the_line'])}, largest under it "
        f"{_g(fw['largest_spread_under_the_line'])}).",
        *_moving_and_closed(doc),
        "",
        _row(["scenario with a fourth witness", "tables", "with a moving point",
              "also moving on three", "reported by `lc_gated` here",
              "a moved digit decides otherwise", "reported and not covering",
              "smallest spread over the line", "largest under"]),
        _row(["---"] * 9),
    ]  # fmt: skip
    for n, v in fw["four_witness_scenarios"].items():
        out.append(
            _row(
                [
                    n,
                    v["tables"],
                    v["with_a_moving_point"],
                    v["of_those_also_moving_on_three_witnesses"],
                    v["of_those_reported_here"],
                    v["of_those_a_moved_digit_decides_otherwise"],
                    v["of_those_reported_and_not_covering"],
                    _g(v["smallest_spread_over_the_line"]),
                    _g(v["largest_spread_under_the_line"]),
                ]
            )
        )
    out += [
        "",
        "The tables are in the record (`sweep.*.moving_point_4_witnesses.listed`). The "
        "fourth column counts decisions of `lc_gated` on four witnesses, as it is, that "
        f"change in at least one of {fw['decision_trials']} fits with moved digits.",
        "",
        "## 4. What holds an `lc_gated` row",
        "",
        "Calls of `diagnostics.lc_gated` in `src/`: "
        + ", ".join(f"`{c}`" for c in co["calls_in_src"])
        + f". Tracked artifacts holding a row: {len(co['artifacts_holding_a_row'])} ("
        + ", ".join(f"`{d}` {k}" for d, k in co["artifacts_by_directory"].items())
        + "). Of those under a frozen or sealed path ("
        + ", ".join(f"`{p}`" for p in co["frozen_patterns"])
        + f"): {len(co['of_those_frozen_or_sealed'])}. A gate changed in place would leave "
        "every one of these files computed by the gate as it is until it is made again; a "
        "gate under a new name leaves them as they are.",
        "",
        "## 5. The unreproduced values stay unreproduced",
        "",
        f"The artifact's cells of `{un['scenario']}` that no rerun gives (artifact, then this "
        "machine): "
        + "; ".join(f"`{k}` {x} and {y}" for k, (x, y) in un["cells_no_rerun_gives"].items())
        + ". Run as functions, the candidates differ from the artifact there by: "
        + "; ".join(
            f"`{c}`: {_cells(v)}" for c, v in un["candidates_measured_against_the_artifact"].items()
        )
        + ". A candidate gives the artifact's summary: "
        f"{_yn(un['a_candidate_gives_the_artifacts_summary'])}. Nothing on this page makes "
        "the committed values reproducible, and adopting either option would replace them "
        "with other numbers, not explain them (D150, D155, D165).",
        "",
        "## 6. What is settled and what is not",
        "",
        "- Settled by this record: each option that is left is a function that runs on the "
        "sweep's tables and gives the summary predicted for it; the consequences of each on "
        "three witnesses are the measured ones of section 1.",
        "- Not settled: which of the two. Section 2 gives each a reading in the registered "
        "source, and section 3 of `docs/SIM-GATE-OWNER-DECISION.md` says coverage does not "
        "separate them.",
        "- Not settled: a rule for four witnesses. Section 3 gives a test and a count, not a rule.",
        "- The three choices of `docs/SIM-GATE-OWNER-DECISION.md` (leave, a new name, change "
        "in place) stand as written there. Until the owner writes one into "
        "`docs/DECISIONS.md`, nothing is changed.",
        "",
        "## Limits of this evidence",
        "",
    ]
    out += [f"- {line}" for line in doc["limits"]]
    return "\n".join(out) + "\n"


# --- check ------------------------------------------------------------------------------------


def check(limit: int | None = None) -> list[str]:
    """The parts that take a minute, made again: the pins, the page, the listed tables
    (the first `limit` of them, or all), and the list of what holds a row."""
    if not OUT.is_file():
        return [f"{OUT.name} is not there: run the script"]
    doc = json.loads(OUT.read_text())
    problems = []
    if doc["adopted"] is not None or doc["decided_by"] is not None:
        problems.append("the record says an option was adopted; the page assumes none")
    for rel, was in doc["pins"].items():
        if sha256(rel) != was:
            problems.append(f"{rel} is not the file this record was made from")
    if not PAGE.is_file() or PAGE.read_text() != page(doc):
        problems.append(f"{PAGE.name} is not the record's page: run the script with --report")
    source = json.loads(SOURCE.read_text())
    again = listed_part(source, limit)
    was = doc["listed"]["rows"][:limit]
    for old, new in zip(was, again["rows"], strict=True):
        for k in (
            "candidates_report",
            "registered_function_with_nan_reports",
            "gate_on_the_profile_maximum_reports",
        ):
            if old[k] != new[k]:
                problems.append(f"{old['scenario']} seed {old['seed']} rep {old['rep']}: {k}")
        old_max = [m.get("profile_maximum") for m in old["supported_0/0_models"]]
        new_max = [m.get("profile_maximum") for m in new["supported_0/0_models"]]
        if old_max != new_max:
            problems.append(f"{old['scenario']} seed {old['seed']} rep {old['rep']}: profile")
    if consumers() != doc["consumers"]:
        problems.append("what holds an lc_gated row is not what the record lists")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--report", action="store_true", help="write the page from the record")
    ap.add_argument("--check", action="store_true", help="the parts that take a minute")
    ap.add_argument("--listed", action="store_true", help="no sweep: the listed tables alone")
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
    source, owner = json.loads(SOURCE.read_text()), json.loads(OWNER.read_text())
    committed = json.loads(SIM.read_text())
    if args.listed:
        doc = json.loads(dump(build_listed(source, owner, listed_part(source))))
        OUT.write_text(dump(doc))
        PAGE.write_text(page(doc))
        print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}, without the sweep")
        return 0
    trial = bool(args.scenario or args.reps)
    sweep = {}
    for name in args.scenario or list(SCENARIOS):
        rows = replicates(name, args.reps or source["reps"], source["seed"], args.jobs)
        sweep[name] = scenario_record(name, rows, source, committed)
        print(name, json.dumps(gi._clean(sweep[name]["candidates"]))[:300], flush=True)
    if trial:
        print(json.dumps(gi._clean(sweep), indent=1))
        return 0
    doc = json.loads(dump(build(source, owner, sweep, listed_part(source))))
    OUT.write_text(dump(doc))
    PAGE.write_text(page(doc))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
