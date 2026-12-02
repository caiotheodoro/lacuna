"""What a tolerance in the sealed comparison would do, measured and not applied. Post hoc; D207.

Not registered, no criterion, written knowing the results, and no verdict depends on it.

`study5_posthoc3.dependence` (D112; sealed, read here and not edited) counts the
permutations whose statistic is `>=` the observed one with no tolerance. D169 found that
a permutation whose statistic is the observed one as a number is counted or not by the
last bit of two matrix products; D179 and D189 found libraries on which that bit follows
where the buffers begin in memory, so that the figure cannot be pinned there at all. All
three entries say that a tolerance in the sealed function is the repair, and that it is
the owner's. This script measures what that repair would do, so that the owner decides
on a record and not on an expectation. It edits nothing: the sealed file's text is read,
one expression of it is replaced in memory (`permuted >= rho` by
`permuted >= rho - TOLERANCE`), and the result is run as a module that is never written
to disk. `--patch` prints that change as a diff for the owner to apply or not.

Two tolerances are named. TOLERANCE is the one the patched function is run with.
CUSTOMARY is the one the tree's other permutation p-values use; it is one of LADDER, so
every run says what it would have counted, and the summary says whether the bound
proves it. What a run measured and what the bound proves are kept apart throughout.

For each of the eleven committed p-values that come from the function it records:

1. `window`. The tolerances for which the count is proved to be the count with every
   tie, in the units of the comparison (rho). D179's bound says two computed statistics
   of equal exact value differ by at most `needed` times |c|^2 ||x||, so a tolerance of
   at least that counts every tie; and a permutation that is not tied and is below the
   observed one stays uncounted while the tolerance is under its distance less the same
   allowance. The bound is D179's, with what it assumes (binary64, no overflow, a BLAS
   that computes the products asked for).

2. `here`. What this process measured: how far the furthest tie fell from the observed
   statistic, how near the nearest permutation that is not tied came, and how many
   permutations each tolerance of LADDER counts, beside the exact count (in fractions,
   held to D169's record).

3. `functions`. The sealed function, the patched one with a tolerance of nothing and the
   patched one with TOLERANCE, called REPEATS times. With a tolerance of nothing the
   patched text is the sealed arithmetic, and gives the sealed result wherever the
   library gives one figure to a process; where it follows the address (D189) two runs
   of one text need not agree, and the record says in which runs they did not.

4. `placing`. The observed vector, every tied permutation and the nearest permutation
   below, copied to buffers that begin at each multiple of 8 bytes modulo 64 as D189's
   script does, and the sealed `slope` called on every pairing: the fewest and the most
   ties a placing counts with no tolerance and with each tolerance of LADDER, and whether
   the nearest permutation below is ever counted.

    PYTHONPATH=src uv run python scripts/study5_dependence2_tolerance.py --observe
    PYTHONPATH=src uv run python scripts/study5_dependence2_tolerance.py --add LABEL \
        --what "..." --setting THREADS=1 ...
    PYTHONPATH=src uv run python scripts/study5_dependence2_tolerance.py --take FILE ...
    PYTHONPATH=src uv run python scripts/study5_dependence2_tolerance.py --check
    PYTHONPATH=src uv run python scripts/study5_dependence2_tolerance.py --patch

`.github/workflows/kernel-tolerance.yml` runs `--add` on GitHub's hosted runners; it is
started by hand and is no gate. The record is
`tests/fixtures/repro/study5_dependence2_tolerance.json`, a fixture and not an artifact:
no table or sentence of the paper reads it, and no figure of any artifact is changed.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import re
import shlex
import subprocess
import sys
import types
from datetime import UTC, datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import study5_dependence2_repeat as rep  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402  (sealed; imported, not edited)
import study5_runs  # noqa: E402

envs, kern = rep.envs, rep.kern
OUT = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_tolerance.json"
SEALED = ROOT / "scripts" / "study5_posthoc3.py"
LOCAL = envs.LOCAL
# The expression of the sealed function that is replaced, and what replaces it.
COMPARISON = "(permuted >= rho).sum()"
REPLACEMENT = "(permuted >= rho - {tolerance!r}).sum()"
# The tolerance measured as the change: inside the window D179's bound proves for every
# one of the eleven calls, with room on both sides (the record's summary gives the window).
TOLERANCE = 1e-9
# The tolerance the tree's other permutation p-values already compare with
# (scripts/study5_dependence.py, three places). It is on LADDER and is reported beside
# the other: what it did in each run, and whether the bound proves it.
CUSTOMARY = 1e-12
LADDER = (0.0, 1e-16, 1e-15, 1e-14, 1e-13, 1e-12, 1e-11, 1e-10, 1e-9, 1e-8, 1e-7, 1e-6)
LADDER += (1e-5, 1e-4, 1e-3, 1e-2)
REPEATS = 3  # calls of the patched function with TOLERANCE per cell, in one process
NOTE = (
    "Post hoc (docs/DECISIONS.md D207): written after the verdicts of study 5 were read and "
    "after D169, D179 and D189. No verdict depends on it, and it changes no figure: the "
    "sealed function is not edited, and D159's and D145's artifacts and the sealed "
    "artifacts/study5/posthoc3.json are as committed. It records what a tolerance would "
    "do if the owner put one in; it puts none in."
)
LIMITS = (
    "A run is one process on one machine. The window is a bound and holds for a library "
    "that satisfies D179's assumptions; what a run measured holds for that run.",
    "The window is in the units of the comparison, rho, for the eleven calls on record. "
    "A tolerance that is a fixed number is inside it for these calls; another outcome, "
    "another pool or another scale of the outcome has another window, and nothing here "
    "says the number suits a call not on record.",
    "The placings are the 64 pairs of beginnings modulo 64 bytes at multiples of 8, as in "
    "D189's record, for the observed vector, the tied permutations and the one nearest "
    "permutation below. A library that follows something else of the address is not "
    "described.",
    "The patched function is the sealed text with one expression replaced, run from "
    "memory. It is not the sealed function, and a figure it gives is in no artifact.",
    "Counting every tie is what `>=` says of the exact statistics; that it is the count "
    "the registration meant is a reading, and it is the owner's to make.",
    "An environment with another host ran on a machine of GitHub's, in the run of "
    ".github/workflows/kernel-tolerance.yml it names. The run's log is on the host and "
    "not in the tree. A setting is a request to the library, not a kernel.",
)

# --- the sealed text with one expression replaced, in memory -----------------------------


def patched_source(tolerance: float = TOLERANCE) -> str:
    text = SEALED.read_text()
    if text.count(COMPARISON) != 1:
        raise SystemExit(f"{SEALED.name}: the comparison is not there exactly once")
    return text.replace(COMPARISON, REPLACEMENT.format(tolerance=float(tolerance)))


def patch(tolerance: float = TOLERANCE) -> str:
    """The change as a diff of the sealed file. Printed, never applied."""
    name = str(SEALED.relative_to(ROOT))
    return "".join(
        difflib.unified_diff(
            SEALED.read_text().splitlines(keepends=True),
            patched_source(tolerance).splitlines(keepends=True),
            f"a/{name}",
            f"b/{name}",
        )
    )


_PATCHED: dict[float, types.ModuleType] = {}


def patched(tolerance: float = TOLERANCE) -> types.ModuleType:
    """The sealed module's text with the comparison replaced, as a module of its own.
    `study5_posthoc3` itself, in `sys.modules` and on disk, is as it was."""
    tolerance = float(tolerance)
    if tolerance not in _PATCHED:
        mod = types.ModuleType(f"study5_posthoc3_with_tolerance_{tolerance!r}")
        mod.__file__ = str(SEALED)
        exec(compile(patched_source(tolerance), str(SEALED), "exec"), mod.__dict__)  # noqa: S102
        _PATCHED[tolerance] = mod
    return _PATCHED[tolerance]


def dependence(call: dict, tolerance: float, **kw) -> dict:
    return patched(tolerance).dependence(
        call["y"], call["pool"], call["k"], seed=call["seed"], **kw
    )


# --- one call, measured ------------------------------------------------------------------


def _sig(x: float, rounding: str) -> float:
    """Two significant figures, rounded the way that does not flatter."""
    if x == 0 or not math.isfinite(x):
        return x
    d = Decimal(x)
    return float(d.quantize(Decimal(1).scaleb(d.adjusted() - 1), rounding=rounding))


def _key(t: float) -> str:
    return repr(float(t))


def measured(call: dict, per_run: int = study5_runs.SESSIONS, permutations: int | None = None):
    """Each permutation the sealed function draws for a call: its statistic less the
    observed one as the sealed comparison computes them, and its exact side (D169's band,
    then fractions, as D189's `ties`). Returns the differences, the sides (1, 0, -1), the
    tied permutations and the nearest permutation below."""
    n_perm = post3.PERMUTATIONS if permutations is None else permutations
    y = np.asarray(call["y"], dtype=float)
    pool, k = call["pool"], call["k"]
    cf = post3._centred(y, pool)
    xf, ss = post3._design(k, pool, per_run)
    variance = rep._variance(call)
    rho = post3.slope(cf, xf, ss) / variance
    ce, xe = rep._exact(y, pool, k, per_run)
    observed = ce @ xe @ ce
    observed_f = float(cf @ xf @ cf)
    scale = float(cf @ cf) * float(np.linalg.norm(xf))
    idx = [np.flatnonzero(pool == p) for p in np.unique(pool)]
    rng = np.random.default_rng(call["seed"])
    delta, side = np.empty(n_perm), np.empty(n_perm, dtype=int)
    tied, below = [], None
    for b in range(n_perm):
        to = np.arange(len(y))
        for i in idx:
            to[i] = rng.permutation(i)
        d = cf[to]
        delta[b] = post3.slope(d, xf, ss) / variance - rho
        diff = float(d @ xf @ d) - observed_f
        if abs(diff) > kern.BAND * scale:
            side[b] = 1 if diff > 0 else -1
        else:
            q = ce[to] @ xe @ ce[to]
            side[b] = (q > observed) - (q < observed)
        if side[b] == 0:
            tied.append(to)
        elif side[b] < 0 and (below is None or delta[b] > below[0]):
            below = (delta[b], to)
    return {
        "delta": delta,
        "side": side,
        "tied": tied,
        "below": None if below is None else below[1],
        "cf": cf,
        "xf": xf,
        "ss": ss,
        "variance": variance,
        "rho_per_unit_of_the_bound": scale / (2 * ss * variance),
    }


def window(call: dict, m: dict, per_run: int = study5_runs.SESSIONS) -> dict:
    """The tolerances for which the count is proved to be the count with every tie."""
    needed = envs.perturbation(call["y"], call["pool"], call["k"], per_run)["needed"]
    unit = m["rho_per_unit_of_the_bound"]
    under = -m["delta"][m["side"] < 0]
    # A distance read from floats is within `needed` of the exact one, so it is taken
    # twice: once for the distance and once for the comparison.
    upper = float(under.min()) - 2 * needed * unit if len(under) else math.inf
    return {
        "counts_every_tie_from": _sig(needed * unit, ROUND_CEILING),
        "counts_nothing_else_below": _sig(upper, ROUND_FLOOR),
    }


def _reach(value: dict, variance: float, ties: int, below: bool, tolerance: float) -> dict:
    """Over every beginning of the matrix and of the observed vector, each other vector
    placed apart: the fewest and the most ties counted, and whether the nearest
    permutation below is counted at some placing."""
    least, most, wrong = None, 0, False
    for m in rep.STARTS:
        for vo in rep.STARTS:
            line = value[m][vo][0] / variance - tolerance
            per = [
                [value[m][v][t] / variance >= line for v in rep.STARTS] for t in range(1, ties + 1)
            ]
            lo, hi = sum(min(p) for p in per), sum(max(p) for p in per)
            least = lo if least is None else min(least, lo)
            most = max(most, hi)
            if below:
                wrong = wrong or any(value[m][v][ties + 1] / variance >= line for v in rep.STARTS)
    return {"fewest": int(least or 0), "most": int(most), "nearest_below_counted": bool(wrong)}


def placing(m: dict) -> dict:
    ties, below = len(m["tied"]), m["below"] is not None
    vectors = [m["cf"]] + [m["cf"][to] for to in m["tied"]]
    if below:
        vectors.append(m["cf"][m["below"]])
    value, steady = rep.table(vectors, m["xf"], m["ss"])
    var = m["variance"]
    pairs = [(mm, vo, v) for mm in rep.STARTS for vo in rep.STARTS for v in rep.STARTS]
    far = max(
        (
            abs(value[mm][v][t] / var - value[mm][vo][0] / var)
            for mm, vo, v in pairs
            for t in range(1, ties + 1)
        ),
        default=0.0,
    )
    near = min(
        (value[mm][vo][0] / var - value[mm][v][ties + 1] / var for mm, vo, v in pairs),
        default=math.inf,
    )
    return {
        "beginnings_tried": list(rep.STARTS),
        "same_bits_every_time_at_one_pair": steady,
        "values_of_the_observed_form": len(
            {rep._bits(value[mm][v][0]) for mm in rep.STARTS for v in rep.STARTS}
        ),
        "largest_distance_of_a_tie": _sig(far, ROUND_CEILING),
        "nearest_below": None if not below else _sig(near, ROUND_FLOOR),
        "by_tolerance": {_key(t): _reach(value, var, ties, below, t) for t in LADDER},
    }


def cell(call: dict, reference: dict) -> dict:
    m = measured(call)
    delta, side = m["delta"], m["side"]
    above, ties = int((side > 0).sum()), int((side == 0).sum())
    if (above, ties) != (reference["above_the_observed"], reference["tied_with_the_observed"]):
        raise SystemExit(f"{envs._name(call)}: the exact count is not the record's")
    n = len(delta)
    sealed = post3.dependence(call["y"], call["pool"], call["k"], seed=call["seed"])
    none = dependence(call, 0.0)
    with_it = [dependence(call, TOLERANCE) for _ in range(REPEATS)]
    under = -delta[side < 0]
    over = delta[side > 0]
    return {
        "permutations": n,
        "above_the_observed": above,
        "tied_with_the_observed": ties,
        "window": window(call, m),
        "here": {
            "largest_distance_of_a_tie": _sig(
                float(np.abs(delta[side == 0]).max()) if ties else 0.0, ROUND_CEILING
            ),
            "nearest_not_tied_below": _sig(float(under.min()), ROUND_FLOOR) if len(under) else None,
            "nearest_not_tied_above": _sig(float(over.min()), ROUND_FLOOR) if len(over) else None,
            "counted_by_tolerance": {_key(t): int((delta >= -t).sum()) for t in LADDER},
        },
        "functions": {
            "sealed": sealed["p_one_sided"],
            "patched_with_no_tolerance_is_the_sealed_result": none == sealed,
            "patched_with_the_tolerance": [o["p_one_sided"] for o in with_it],
            "cells_of_the_result_the_tolerance_changes": sorted(
                {k for o in with_it for k in o if o[k] != sealed[k]}
            ),
        },
        "placing": placing(m),
    }


def observe() -> dict:
    confirm = json.loads(envs.dep2.CONFIRM.read_text())
    pools = study5_runs.load_pools(study5_runs.POOLS_DIR)
    ref = envs._reference()
    cells = {}
    for call in kern.calls(confirm, pools) + kern.elsewhere(confirm, pools):
        name = envs._name(call)
        cells[name] = cell(call, ref[name])
    identity = envs.identity()
    identity["threads"] = rep._threads()
    return {"identity": identity, "tolerance": TOLERANCE, "cells": cells}


# --- another environment ------------------------------------------------------------------


def _run(python: list[str], setting: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in envs.KNOBS and k not in rep.THREADS}
    env.update({v: setting["THREADS"] for v in rep.THREADS})
    env.update({k: v for k, v in setting.items() if k != "THREADS"})
    env["PYTHONPATH"] = str(ROOT / "src")
    cmd = [*python, str(ROOT / "scripts" / "study5_dependence2_tolerance.py"), "--observe"]
    got = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    lines = got.stdout.strip().splitlines()
    if got.returncode != 0 or not lines:
        return {"setting": setting, "ran": False, "exit": got.returncode}
    return {"setting": setting, "ran": True, **json.loads(lines[-1])}


def add(a: argparse.Namespace) -> dict:
    python = [a.python] if Path(a.python).is_file() else shlex.split(a.python)
    return {
        "label": a.add,
        "what": a.what,
        "host": a.host,
        "date": datetime.now(UTC).date().isoformat(),
        "commit": kern._head(),
        "runs": [_run(python, envs._setting(s)) for s in (a.setting or [""])],
    }


# --- the record ---------------------------------------------------------------------------


def _where(e: dict, r: dict) -> str:
    return f"{e['label']} {json.dumps(r['setting'], sort_keys=True)}"


def _every_tie(name: str, ref: dict) -> float:
    return ref[name]["p_one_sided_with_every_tie_counted"]


def holds(c: dict, tolerance: float) -> bool:
    """Whether, in one cell of one run, a tolerance counted every tie and nothing else:
    over the permutations as drawn, and at every placing tried."""
    want = c["above_the_observed"] + c["tied_with_the_observed"]
    p = c["placing"]["by_tolerance"][_key(tolerance)]
    return (
        c["here"]["counted_by_tolerance"][_key(tolerance)] == want
        and p["fewest"] == p["most"] == c["tied_with_the_observed"]
        and not p["nearest_below_counted"]
    )


def summary(environments: list[dict]) -> dict:
    ref = envs._reference()
    ran = [(e, r) for e in environments for r in e["runs"] if r["ran"]]
    cells = [(e, r, n, c) for e, r in ran for n, c in r["cells"].items()]
    tied = [(e, r, n, c) for e, r, n, c in cells if c["tied_with_the_observed"]]

    def runs(test, among=None) -> list[str]:
        """The runs in which `test` is true of every cell (of `among`, if given)."""
        out = []
        for e, r in ran:
            mine = [c for n, c in r["cells"].items() if among is None or n in among]
            if all(test(c) for c in mine):
                out.append(_where(e, r))
        return sorted(out)

    def figure(c) -> bool:
        want = kern._p(c["above_the_observed"] + c["tied_with_the_observed"], c["permutations"])
        return set(c["functions"]["patched_with_the_tolerance"]) == {want}

    def unmoved(c, t: float) -> bool:
        p = c["placing"]["by_tolerance"][_key(t)]
        return p["fewest"] == p["most"]

    names = sorted({n for _, _, n, _ in cells})
    with_ties = {n for _, _, n, _ in tied}
    every = runs(figure)
    by_cell = {}
    for n in names:
        mine = [c for _, _, m, c in cells if m == n]
        committed = ref[n]["envelope"]["committed"]
        by_cell[n] = {
            "tied_with_the_observed": ref[n]["tied_with_the_observed"],
            "committed": committed,
            "with_every_tie": _every_tie(n, ref),
            "the_committed_figure_would_move": committed != _every_tie(n, ref),
            "figures_of_the_sealed_function": sorted({c["functions"]["sealed"] for c in mine}),
            "figures_with_the_tolerance": sorted(
                {p for c in mine for p in c["functions"]["patched_with_the_tolerance"]}
            ),
            "largest_distance_of_a_tie_in_any_run": max(
                (
                    max(
                        c["here"]["largest_distance_of_a_tie"],
                        c["placing"]["largest_distance_of_a_tie"],
                    )
                    for c in mine
                ),
                default=None,
            ),
            "nearest_not_tied_below_in_any_run": min(
                (
                    min(
                        x
                        for x in (
                            c["here"]["nearest_not_tied_below"],
                            c["placing"]["nearest_below"],
                        )
                        if x is not None
                    )
                    for c in mine
                ),
                default=None,
            ),
            "window_counts_every_tie_from": max(
                (c["window"]["counts_every_tie_from"] for c in mine), default=None
            ),
            "window_counts_nothing_else_below": min(
                (c["window"]["counts_nothing_else_below"] for c in mine), default=None
            ),
        }
    lows = [v["window_counts_every_tie_from"] for v in by_cell.values()]
    highs = [v["window_counts_nothing_else_below"] for v in by_cell.values()]
    return {
        "environments": len(environments),
        "runs": sum(len(e["runs"]) for e in environments),
        "runs_that_ran": len(ran),
        "runs_on_another_machine": sum(e["host"] != LOCAL for e, _ in ran),
        "systems": sorted({r["identity"]["system"] for _, r in ran}),
        "machines": sorted({r["identity"]["machine"] for _, r in ran}),
        "numpy_built_with": sorted({str(r["identity"]["numpy_built_with"]) for _, r in ran}),
        "cells": len(names),
        "cells_with_a_tie": len(with_ties),
        "tolerance": TOLERANCE,
        "the_change": {"from": COMPARISON, "to": REPLACEMENT.format(tolerance=TOLERANCE)},
        "runs_where_the_patch_with_no_tolerance_gave_the_sealed_result_in_every_cell": len(
            runs(lambda c: c["functions"]["patched_with_no_tolerance_is_the_sealed_result"])
        ),
        # With no tolerance, one text run twice in a process, or one count made on other
        # buffers, need not give one figure where the library follows the address (D189).
        "runs_where_the_patch_with_no_tolerance_did_not_give_the_sealed_result": sorted(
            {
                _where(e, r)
                for e, r, _, c in cells
                if not c["functions"]["patched_with_no_tolerance_is_the_sealed_result"]
            }
        ),
        "runs_where_the_sealed_figure_is_not_the_count_made_again_with_no_tolerance": sorted(
            {
                _where(e, r)
                for e, r, _, c in cells
                if c["functions"]["sealed"]
                != kern._p(c["here"]["counted_by_tolerance"][_key(0.0)], c["permutations"])
            }
        ),
        "runs_where_the_tolerance_gave_the_count_with_every_tie_in_every_cell_and_call": len(every),
        "runs_where_it_did_not": sorted({_where(e, r) for e, r in ran} - set(every)),
        "runs_where_the_tolerance_changed_a_cell_of_a_result_other_than_p_one_sided": sorted(
            {
                _where(e, r)
                for e, r, _, c in cells
                if set(c["functions"]["cells_of_the_result_the_tolerance_changes"])
                - {"p_one_sided"}
            }
        ),
        "runs_where_the_tolerance_moved_a_figure_of_a_cell_with_no_tie": sorted(
            {
                _where(e, r)
                for e, r, _, c in cells
                if not c["tied_with_the_observed"]
                and c["functions"]["cells_of_the_result_the_tolerance_changes"]
            }
        ),
        "runs_where_placing_moves_the_count_with_no_tolerance": sorted(
            set(map(lambda er: _where(*er), ran)) - set(runs(lambda c: unmoved(c, 0.0)))
        ),
        "runs_where_placing_moves_the_count_with_the_tolerance": sorted(
            set(map(lambda er: _where(*er), ran)) - set(runs(lambda c: unmoved(c, TOLERANCE)))
        ),
        "runs_where_one_pair_of_beginnings_gave_two_values": sorted(
            {
                _where(e, r)
                for e, r, _, c in cells
                if not c["placing"]["same_bits_every_time_at_one_pair"]
            }
        ),
        "tolerances_tried": list(LADDER),
        "tolerances_that_counted_every_tie_and_nothing_else_in_every_run": [
            t for t in LADDER if ran and all(holds(c, t) for _, _, _, c in cells)
        ],
        "runs_by_tolerance_that_counted_every_tie_and_nothing_else": {
            _key(t): len(runs(lambda c, t=t: holds(c, t))) for t in LADDER
        },
        "largest_distance_of_a_tie_in_any_run": max(
            (v["largest_distance_of_a_tie_in_any_run"] for v in by_cell.values() if ran),
            default=None,
        ),
        "nearest_not_tied_below_in_any_run": min(
            (v["nearest_not_tied_below_in_any_run"] for v in by_cell.values() if ran),
            default=None,
        ),
        "window_over_every_cell_and_run": {
            "counts_every_tie_from": max(lows) if ran else None,
            "counts_nothing_else_below": min(highs) if ran else None,
            "the_tolerance_is_inside": bool(ran) and max(lows) <= TOLERANCE < min(highs),
        },
        "the_tolerance_the_tree_uses_elsewhere": {
            "tolerance": CUSTOMARY,
            "is_inside_the_window": bool(ran) and max(lows) <= CUSTOMARY < min(highs),
            "runs_where_it_counted_every_tie_and_nothing_else": len(
                runs(lambda c: holds(c, CUSTOMARY))
            ),
        },
        "committed_figures_that_would_move": sorted(
            n for n, v in by_cell.items() if v["the_committed_figure_would_move"]
        ),
        "sealed_artifact_figures_that_would_move": sorted(
            n
            for n, v in by_cell.items()
            if n.startswith("artifacts/study5/") and v["the_committed_figure_would_move"]
        ),
        "by_cell": by_cell,
    }


def build(environments: list[dict]) -> dict:
    return {
        "note": NOTE,
        "post_hoc": True,
        "what_is_examined": (
            "the eleven committed p_one_sided cells that come from study5_posthoc3.dependence, "
            "as the sealed function makes them and as its text makes them with one "
            "expression replaced in memory"
        ),
        "envelopes_from": str(envs.KERNELS.relative_to(ROOT)),
        "limits": list(LIMITS),
        "summary": summary(environments),
        "environments": environments,
    }


def problems(rec: dict) -> list[str]:
    """What is wrong with a record as a record. A tolerance that fails in a run is a
    finding, and `summary` must say it."""
    out = []
    ref = envs._reference()
    if json.loads(json.dumps(build(rec["environments"]))) != rec:
        out.append("the summary or the text is not what the script makes of the runs")
    labels = [e["label"] for e in rec["environments"]]
    if len(labels) != len(set(labels)):
        out.append("a label is used twice")
    for e in rec["environments"]:
        if not e["what"] or len(e["commit"]) != 40:
            out.append(f"{e['label']}: no description or no commit")
        if e["host"] != LOCAL and not re.search(r"run \d+", e["host"]):
            out.append(f"{e['label']}: another machine, and no run of the workflow named")
        for r in e["runs"]:
            if not r["ran"]:
                continue
            where = _where(e, r)
            if re.search(r"/home|/Users|\\\\", str(r["identity"])) or "/" in "".join(
                r["identity"]["blas_libraries_loaded"]
            ):
                out.append(f"{where}: a path in the identity")
            if r["tolerance"] != TOLERANCE:
                out.append(f"{where}: another tolerance")
            if set(r["cells"]) != set(ref):
                out.append(f"{where}: the cells are not the eleven")
                continue
            for name, c in r["cells"].items():
                n, above = ref[name]["permutations"], ref[name]["above_the_observed"]
                ties = ref[name]["tied_with_the_observed"]
                if (c["permutations"], c["above_the_observed"], c["tied_with_the_observed"]) != (
                    n,
                    above,
                    ties,
                ):
                    out.append(f"{where}: {name}: the exact count is not the record's")
                counted = c["here"]["counted_by_tolerance"]
                if list(counted) != [_key(t) for t in LADDER] or list(
                    c["placing"]["by_tolerance"]
                ) != list(counted):
                    out.append(f"{where}: {name}: the tolerances are not the ladder")
                    continue
                if sorted(counted.values()) != list(counted.values()):
                    out.append(f"{where}: {name}: a wider tolerance counts fewer")
                f = c["functions"]
                if len(f["patched_with_the_tolerance"]) != REPEATS:
                    out.append(f"{where}: {name}: not {REPEATS} calls with the tolerance")
                if f["sealed"] not in {kern._p(above + t, n) for t in range(ties + 1)}:
                    out.append(f"{where}: {name}: the sealed figure is not a count of ties")
                if not above <= counted[_key(0.0)] <= above + ties:
                    out.append(f"{where}: {name}: the count with no tolerance is not one")
                if set(f["patched_with_the_tolerance"]) != {kern._p(counted[_key(TOLERANCE)], n)}:
                    out.append(f"{where}: {name}: a figure with the tolerance is not the count")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--observe", action="store_true", help="print what this process gives")
    p.add_argument("--patch", action="store_true", help="print the change as a diff; apply nothing")
    p.add_argument("--check", action="store_true", help="read the record, write nothing")
    p.add_argument("--add", metavar="LABEL", help="run an environment and record it")
    p.add_argument("--remove", metavar="LABEL", help="take an environment out of the record")
    p.add_argument("--what", default="", help="what the environment is, in words")
    p.add_argument("--host", default=LOCAL, help="the machine, if it is not this one")
    p.add_argument("--take", type=Path, action="append", default=[], help="a record made there")
    p.add_argument("--suffix", default="", help="put after the labels taken (a second run)")
    p.add_argument("--python", default=sys.executable, help="the interpreter, as a command")
    p.add_argument("--setting", action="append", help="NAME=value,... ; one run per option")
    a = p.parse_args(argv)
    if a.patch:
        sys.stdout.write(patch())
        return 0
    if a.observe:
        print(json.dumps(observe()))
        return 0
    had = json.loads(a.out.read_text()) if a.out.exists() else None
    if a.check:
        if had is None:
            print(f"{a.out}: no record, which is never a pass")
            return 1
        found = problems(had)
        for line in found:
            print(line)
        s = had["summary"]
        print(
            f"{a.out}: {s['runs_that_ran']} runs in {s['environments']} environments; the "
            f"tolerance {s['tolerance']} gave the count with every tie in "
            f"{s['runs_where_the_tolerance_gave_the_count_with_every_tie_in_every_cell_and_call']}"
        )
        return 1 if found else 0
    environments = list((had or {}).get("environments", []))
    if a.remove:
        environments = [e for e in environments if e["label"] != a.remove]
    if a.add:
        new = add(a)
        environments = [e for e in environments if e["label"] != a.add] + [new]
        for r in new["runs"]:
            print(a.add, r["setting"], "ran" if r["ran"] else f"did not run ({r['exit']})")
    for file in a.take:
        for new in json.loads(file.read_text())["environments"]:
            new["label"] += a.suffix
            environments = [e for e in environments if e["label"] != new["label"]] + [new]
            print(new["label"], "taken from", file.name)
    out = build(environments)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    s = out["summary"]
    print(
        f"{a.out}: the tolerance gave the count with every tie in "
        f"{s['runs_where_the_tolerance_gave_the_count_with_every_tie_in_every_cell_and_call']} "
        f"of {s['runs_that_ran']} runs"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
