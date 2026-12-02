"""Whether a figure of D169's envelope is a function of the process that makes it. Post hoc; D189.

Not registered, no criterion, written knowing the results, and no verdict depends on it.

D179 found one environment (numpy built against Accelerate, on GitHub's hosted Intel
macOS runner) where the artifact made in a process and the count made again in the same
process gave two values of one figure. D169's first decision calls the committed record
"kernel-pinned": that is a statement about a figure only where the figure is a function
of the library and its kernel. This script asks, in whatever interpreter runs it, three
things of each cell whose permutations tie with the observed statistic.

1. `sealed_repeats`. `study5_posthoc3.dependence` (D112; sealed, imported here and not
   edited) is called several times in one process with the same arguments. While it runs,
   the name `slope` in its module is set to a function that calls the sealed `slope` and
   keeps, for each call, where the vector and the matrix it was handed begin in memory,
   modulo 64 bytes, and the value that came back; the name is put back after. No file is
   edited and the sealed code runs as written. The sealed loop copies the outcome anew
   for every permutation, so the vectors it hands to the BLAS do not all begin at one
   address.

2. `alignment`. The observed vector and each permutation that ties with it exactly (found
   with the count in fractions, and held to the count of D169's record) are copied to
   buffers that begin at each multiple of 8 bytes modulo 64, the matrix likewise, and the
   sealed `slope` is called on each pairing, several times, each time on fresh copies.
   Two questions: does the value depend on where the buffers begin, and at one pair of
   beginnings is it the same every time?

3. `prediction`. For each sealed repeat, the ties it should have counted are read from
   the table of part 2 at the beginnings part 1 saw, and set beside what it did count.
   Where the two agree in every repeat, where the buffers begin accounts for the figure
   and nothing else is needed. Where they do not, it does not, and the record says so.

    PYTHONPATH=src uv run python scripts/study5_dependence2_repeat.py --observe
    PYTHONPATH=src uv run python scripts/study5_dependence2_repeat.py --add LABEL \
        --what "..." --setting THREADS=1 ...
    PYTHONPATH=src uv run python scripts/study5_dependence2_repeat.py --take FILE ...
    PYTHONPATH=src uv run python scripts/study5_dependence2_repeat.py --check

`--add --out FILE` on another machine writes a record of that machine alone and `--take`
puts it in this one; `--suffix @run-N` keeps a second run of a job beside the first.
`.github/workflows/kernel-repeat.yml` does the first on GitHub's hosted runners; it is
started by hand and is no gate.

It reads the artifacts and the two earlier records and writes
`tests/fixtures/repro/study5_dependence2_repeat.json` and nothing else. The record is a
fixture, not an artifact: no table or sentence of the paper reads it, and no figure of
D159's or D145's artifact is changed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import struct
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import study5_dependence2_envs as envs  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402  (sealed; imported, not edited)
import study5_runs  # noqa: E402

kern = envs.kern
OUT = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_repeat.json"
ENVS = envs.OUT
LOCAL = envs.LOCAL
REPEATS = 5  # calls of the sealed function per cell, in one process
AGAIN = 3  # calls of the sealed slope per pair of beginnings, on fresh copies
LINE = 64  # bytes; the beginnings are read modulo this
STARTS = tuple(range(0, LINE, 8))
# Accelerate reads its own variable for threads; D179's settings did not set it.
THREADS = (*envs.THREADS, "VECLIB_MAXIMUM_THREADS")
NOTE = (
    "Post hoc (docs/DECISIONS.md D189): written after the verdicts of study 5 were read and "
    "after D169 and D179. No verdict depends on it, and it changes no figure: D159's and "
    "D145's artifacts are as committed. It is a record of the processes named in it, made "
    "on the dates it gives."
)
LIMITS = (
    "A run is one process on one machine. That a figure was the same in every call of a "
    "process says nothing of a process not run, and nothing of the same library on "
    "another processor.",
    "Where a buffer begins is read modulo 64 bytes, and the copies are placed at multiples "
    "of 8 bytes. A library whose arithmetic depends on something else of the address (the "
    "page, the distance between two buffers) is not described by the table; the "
    "prediction says whether the table accounted for what the sealed function did here, "
    "and where it did not, nothing here says what does.",
    "The library does not say why its result moves with the address. The usual reason is "
    "a vector loop that handles the elements before an aligned boundary one by one, so "
    "the sums are taken in another order; that is an account of it, not a thing measured.",
    "An environment with another host ran on a machine of GitHub's, in the run of "
    ".github/workflows/kernel-repeat.yml it names. The run's log is on the host and not "
    "in the tree. A setting is a request to the library, not a kernel.",
    "Only the cells with a permutation tied with the observed statistic are examined: a "
    "cell with none cannot be moved by rounding within D179's bound.",
    "Nothing here says which figure is right. Each figure inside an envelope is what some "
    "rounding made of the ties; D169's reading of the cells does not use the difference.",
)


# --- the ties, in fractions ---------------------------------------------------------------


def _exact(y: np.ndarray, pool: np.ndarray, k: np.ndarray, per_run: int):
    """The centred outcome and the centred regressor as exact numbers."""
    n = len(y)
    c = np.empty(n, dtype=object)
    x = np.zeros((n, n), dtype=object)
    for p in np.unique(pool):
        i = np.flatnonzero(pool == p)
        ys = [Fraction(float(v)) for v in y[i]]
        mean = sum(ys) / len(i)
        ks = [[Fraction(round(float(k[r, s])), per_run) for s in i] for r in i]
        m = len(i)
        off = sum(ks[a][b] for a in range(m) for b in range(m) if a != b) / (m * (m - 1))
        for a in range(m):
            c[i[a]] = ys[a] - mean
            for b in range(m):
                x[i[a], i[b]] = ks[a][b] - off if a != b else Fraction(0)
    return c, x


def ties(call: dict, per_run: int = study5_runs.SESSIONS, permutations: int | None = None) -> dict:
    """The permutations the sealed function draws for a call, and which of them give the
    observed form exactly. Drawn as the sealed loop draws them; a permutation whose
    floating-point form is further from the observed one than kern.BAND is on its
    floating-point side (D169), the rest are compared in fractions."""
    n_perm = post3.PERMUTATIONS if permutations is None else permutations
    y = np.asarray(call["y"], dtype=float)
    pool, k = call["pool"], call["k"]
    cf = post3._centred(y, pool)
    xf, _ = post3._design(k, pool, per_run)
    ce, xe = _exact(y, pool, k, per_run)
    observed = ce @ xe @ ce
    observed_f = float(cf @ xf @ cf)
    scale = float(cf @ cf) * float(np.linalg.norm(xf))
    idx = [np.flatnonzero(pool == p) for p in np.unique(pool)]
    rng = np.random.default_rng(call["seed"])
    above, tied = 0, []
    for b in range(n_perm):
        to = np.arange(len(y))
        for i in idx:
            to[i] = rng.permutation(i)
        d = cf[to]
        diff = float(d @ xf @ d) - observed_f
        if abs(diff) > kern.BAND * scale:
            above += diff > 0
            continue
        q = ce[to] @ xe @ ce[to]
        if q == observed:
            tied.append((b, to))
        else:
            above += q > observed
    return {"above": int(above), "tied": tied, "permutations": n_perm}


# --- the sealed function, watched ---------------------------------------------------------


def _start(a: np.ndarray) -> int:
    return int(a.ctypes.data % LINE)


def watched(call: dict, permutations: int | None = None) -> tuple[dict, list]:
    """One call of the sealed function, and what each call of `slope` inside it was
    handed and gave: (the vector's beginning, the matrix's, the value)."""
    seen: list[tuple[int, int, float]] = []
    sealed = post3.slope

    def reading(c, x, ss):
        out = sealed(c, x, ss)
        seen.append((_start(c), _start(x), out))
        return out

    kw = {} if permutations is None else {"permutations": permutations}
    post3.slope = reading
    try:
        out = post3.dependence(call["y"], call["pool"], call["k"], seed=call["seed"], **kw)
    finally:
        post3.slope = sealed
    return out, seen


def _variance(call: dict) -> float:
    """The divisor the sealed function uses, by its own expression."""
    pool = call["pool"]
    c = post3._centred(np.asarray(call["y"], dtype=float), pool)
    return float((c**2).sum() / sum((pool == p).sum() - 1 for p in np.unique(pool)))


def _counted(value: float, observed: float, variance: float) -> bool:
    """The sealed comparison: `permuted >= rho`, each a slope over the variance."""
    return bool(value / variance >= observed / variance)


def _bits(x: float) -> str:
    return struct.pack(">d", x).hex()


# --- the table of beginnings --------------------------------------------------------------


def placed(a: np.ndarray, start: int) -> np.ndarray:
    """A fresh copy of a whose data begins at `start` modulo LINE."""
    raw = np.empty(a.nbytes + LINE, dtype=np.uint8)
    skip = (start - raw.ctypes.data) % LINE
    out = raw[skip : skip + a.nbytes].view(a.dtype).reshape(a.shape)
    out[...] = a
    return out


def table(vectors: list[np.ndarray], x: np.ndarray, ss: float) -> tuple[dict, bool]:
    """value[matrix's beginning][vector's beginning][which vector], and whether each was
    the same on every one of AGAIN calls on fresh copies."""
    value: dict[int, dict[int, list[float]]] = {}
    steady = True
    for m in STARTS:
        value[m] = {}
        for v in STARTS:
            row = []
            for vec in vectors:
                got = {_bits(post3.slope(placed(vec, v), placed(x, m), ss)) for _ in range(AGAIN)}
                steady = steady and len(got) == 1
                row.append(post3.slope(placed(vec, v), placed(x, m), ss))
            value[m][v] = row
    return value, steady


def _reach(value: dict, variance: float) -> dict:
    """The fewest and the most ties that placing the buffers can count, over every
    beginning of the matrix and of the observed vector, each tied vector placed apart."""
    least, most = None, 0
    for m in STARTS:
        for vo in STARTS:
            obs = value[m][vo][0]
            per = [
                [_counted(value[m][v][t], obs, variance) for v in STARTS]
                for t in range(1, len(value[m][vo]))
            ]
            lo, hi = sum(min(p) for p in per), sum(max(p) for p in per)
            least = lo if least is None else min(least, lo)
            most = max(most, hi)
    return {"fewest_ties_counted": int(least or 0), "most_ties_counted": int(most)}


def cell(call: dict, reference: dict) -> dict:
    y = np.asarray(call["y"], dtype=float)
    t = ties(call)
    if (t["above"], len(t["tied"])) != (
        reference["above_the_observed"],
        reference["tied_with_the_observed"],
    ):
        raise SystemExit(f"{envs._name(call)}: the exact count is not the record's")
    n = t["permutations"]
    variance = _variance(call)
    cf = post3._centred(y, call["pool"])
    xf, ss = post3._design(call["k"], call["pool"], study5_runs.SESSIONS)
    vectors = [cf] + [cf[to] for _, to in t["tied"]]
    value, steady = table(vectors, xf, ss)
    moved = [
        len({_bits(value[m][v][j]) for m in STARTS for v in STARTS}) > 1
        for j in range(len(vectors))
    ]
    repeats = []
    for _ in range(REPEATS):
        out, seen = watched(call)
        (vo, m, obs), rest = seen[0], seen[1:]
        mine = [rest[b] for b, _ in t["tied"]]
        counted = sum(_counted(val, obs, variance) for _, _, val in mine)
        if kern._p(t["above"] + counted, n) != out["p_one_sided"]:
            raise SystemExit(f"{envs._name(call)}: the watched count is not the figure")
        known = m in value and vo in value[m] and all(v in value[m] for v, _, _ in mine)
        predicted = same = None
        if known:
            predicted = sum(
                _counted(value[m][v][j + 1], value[m][vo][0], variance)
                for j, (v, _, _) in enumerate(mine)
            )
            same = sum(
                _bits(value[m][v][j + 1]) == _bits(val) for j, (v, _, val) in enumerate(mine)
            ) + (_bits(value[m][vo][0]) == _bits(obs))
        repeats.append(
            {
                "p_one_sided": out["p_one_sided"],
                "ties_counted": int(counted),
                "observed_vector_begins_at": vo,
                "matrix_begins_at": m,
                "tied_vectors_begin_at": {
                    str(a): c for a, c in sorted(Counter(v for v, _, _ in mine).items())
                },
                "every_permuted_vector_begins_at": {
                    str(a): c for a, c in sorted(Counter(v for v, _, _ in rest).items())
                },
                "ties_the_table_predicts": predicted,
                "values_the_table_gives_bit_for_bit": same,
                "values_compared": len(mine) + 1,
            }
        )
    again = kern.exact(call["y"], call["pool"], call["k"], seed=call["seed"])["here"]
    return {
        "permutations": n,
        "above_the_observed": t["above"],
        "tied_with_the_observed": len(t["tied"]),
        "sealed_repeats": repeats,
        "counted_again_on_one_buffer": {
            "p_one_sided": again["p_one_sided"],
            "ties_counted": again["ties_counted_by_the_floating_point_comparison"],
        },
        "alignment": {
            "beginnings_tried": list(STARTS),
            "calls_per_pair": AGAIN + 1,
            "same_bits_every_time_at_one_pair": steady,
            "vectors": len(vectors),
            "vectors_whose_value_moves_with_a_beginning": int(sum(moved)),
            "values_of_the_observed_form": len(
                {_bits(value[m][v][0]) for m in STARTS for v in STARTS}
            ),
            **_reach(value, variance),
        },
    }


def _threads() -> dict:
    return {v: os.environ.get(v) for v in THREADS}


def observe() -> dict:
    confirm = json.loads(envs.dep2.CONFIRM.read_text())
    pools = study5_runs.load_pools(study5_runs.POOLS_DIR)
    ref = envs._reference()
    cells = {}
    for call in kern.calls(confirm, pools) + kern.elsewhere(confirm, pools):
        name = envs._name(call)
        if ref[name]["tied_with_the_observed"]:
            cells[name] = cell(call, ref[name])
    identity = envs.identity()
    identity["threads"] = _threads()
    return {"identity": identity, "cells": cells}


# --- another environment ------------------------------------------------------------------


def _run(python: list[str], setting: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in envs.KNOBS and k not in THREADS}
    env.update({v: setting["THREADS"] for v in THREADS})
    env.update({k: v for k, v in setting.items() if k != "THREADS"})
    env["PYTHONPATH"] = str(ROOT / "src")
    cmd = [*python, str(ROOT / "scripts" / "study5_dependence2_repeat.py"), "--observe"]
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


def _figures(c: dict) -> list[float]:
    return sorted({s["p_one_sided"] for s in c["sealed_repeats"]})


def _explained(c: dict) -> bool | None:
    """Whether the table predicted the ties of every sealed repeat; None where a buffer
    began somewhere the table has no row for."""
    got = [(s["ties_the_table_predicts"], s["ties_counted"]) for s in c["sealed_repeats"]]
    if any(p is None for p, _ in got):
        return None
    return all(p == n for p, n in got)


def earlier() -> dict:
    """What D179's record shows of the same question, read from it: the runs grouped by
    what is known of the environment, and the groups that gave more than one figure."""
    rec = json.loads(ENVS.read_text())
    ref = envs._reference()
    movable = sorted(n for n, c in ref.items() if c["kernel_can_move_the_figure"])
    groups: dict[str, dict] = {}
    pinned = {"runs": 0, "gave_both_committed_artifacts": 0, "systems": set(), "processors": set()}
    for e in rec["environments"]:
        for r in e["runs"]:
            if not r["ran"]:
                continue
            i = r["identity"]
            core = (i["openblas"] or {}).get("corename")
            key = json.dumps(
                {
                    "system": i["system"],
                    "machine": i["machine"],
                    "numpy": i["numpy"],
                    "numpy_built_with": i["numpy_built_with"],
                    "conda_packages": i["conda_packages"],
                    "processor": i["processor"],
                    "openblas_kernel": core,
                    "asked": {k: v for k, v in r["setting"].items() if k != "THREADS"},
                },
                sort_keys=True,
            )
            made = {
                f"{file}:{cell}": v["here"]
                for file in (envs.SETASIDE, envs.D145)
                for cell, v in r[file]["cells_that_differ_from_the_committed_artifact"].items()
            }
            art = tuple(made.get(n, ref[n]["envelope"]["committed"]) for n in movable)
            again = tuple(r["cells"][n]["p_one_sided"] for n in movable)
            g = groups.setdefault(key, {"runs": 0, "artifact": set(), "two_in_one_process": 0})
            g["runs"] += 1
            g["artifact"].add(art)
            g["two_in_one_process"] += art != again
            # D169's pin: the Haswell kernel of OpenBLAS in numpy 2.5.4.
            if core == "Haswell" and i["numpy"] == "2.5.4":
                pinned["runs"] += 1
                pinned["gave_both_committed_artifacts"] += not made
                pinned["systems"].add(i["system"])
                pinned["processors"].add(i["processor"])
    several = {k: g for k, g in groups.items() if len(g["artifact"]) > 1}
    return {
        "record": str(ENVS.relative_to(ROOT)),
        "cells": movable,
        "runs": sum(g["runs"] for g in groups.values()),
        "environments_as_far_as_the_record_knows_them": len(groups),
        "of_them_run_more_than_once": sum(g["runs"] > 1 for g in groups.values()),
        "of_them_with_more_than_one_figure_between_runs": [
            {
                **json.loads(k),
                "runs": g["runs"],
                "figures_of_the_artifact": sorted(g["artifact"]),
                "runs_with_two_figures_in_one_process": g["two_in_one_process"],
            }
            for k, g in sorted(several.items())
        ],
        "runs_with_two_figures_in_one_process": sum(
            g["two_in_one_process"] for g in groups.values()
        ),
        "haswell_kernel_of_openblas_in_numpy_2_5_4": {
            "runs": pinned["runs"],
            "gave_both_committed_artifacts": pinned["gave_both_committed_artifacts"],
            "systems": sorted(pinned["systems"]),
            "processors": sorted(pinned["processors"]),
        },
        "haswell_kernel_of_openblas_by_numpy": {
            numpy: sorted(
                {
                    art
                    for k, g in groups.items()
                    if json.loads(k)["openblas_kernel"] == "Haswell"
                    and json.loads(k)["numpy"] == numpy
                    for art in g["artifact"]
                }
            )
            for numpy in sorted(
                {
                    json.loads(k)["numpy"]
                    for k in groups
                    if json.loads(k)["openblas_kernel"] == "Haswell"
                }
            )
        },
    }


def summary(environments: list[dict]) -> dict:
    ref = envs._reference()
    ran = [(e, r) for e in environments for r in e["runs"] if r["ran"]]

    def runs_where(test) -> list[str]:
        return sorted(_where(e, r) for e, r in ran if any(test(c) for c in r["cells"].values()))

    outside = [
        _where(e, r)
        for e, r in ran
        for n, c in r["cells"].items()
        for p in (*_figures(c), c["counted_again_on_one_buffer"]["p_one_sided"])
        if not ref[n]["envelope"]["lowest"] <= p <= ref[n]["envelope"]["highest"]
    ]
    moves = runs_where(lambda c: c["alignment"]["vectors_whose_value_moves_with_a_beginning"] > 0)
    two = runs_where(lambda c: len(_figures(c)) > 1)
    differs = runs_where(lambda c: _figures(c) != [c["counted_again_on_one_buffer"]["p_one_sided"]])
    return {
        "environments": len(environments),
        "runs": sum(len(e["runs"]) for e in environments),
        "runs_that_ran": len(ran),
        "runs_on_another_machine": sum(e["host"] != LOCAL for e, _ in ran),
        "systems": sorted({r["identity"]["system"] for _, r in ran}),
        "machines": sorted({r["identity"]["machine"] for _, r in ran}),
        "numpy_built_with": sorted({str(r["identity"]["numpy_built_with"]) for _, r in ran}),
        "calls_of_the_sealed_function_per_cell": REPEATS,
        "runs_with_more_than_one_figure_among_the_sealed_calls": two,
        "runs_whose_sealed_calls_and_the_count_on_one_buffer_differ": differs,
        "runs_where_a_value_moves_with_where_a_buffer_begins": moves,
        "runs_where_one_pair_of_beginnings_gave_two_values": runs_where(
            lambda c: not c["alignment"]["same_bits_every_time_at_one_pair"]
        ),
        "runs_where_the_table_predicted_every_sealed_call": runs_where_all(ran, True),
        "runs_where_the_table_missed_a_sealed_call": runs_where_all(ran, False),
        "runs_with_a_beginning_the_table_has_no_row_for": runs_where(
            lambda c: _explained(c) is None
        ),
        "runs_with_two_figures_where_no_value_moves_with_a_beginning": sorted(
            set(two) - set(moves)
        ),
        "figures_outside_an_envelope": sorted(outside),
        "every_figure_inside_its_envelope": not outside,
        "by_run": {
            _where(e, r): {
                "numpy_built_with": r["identity"]["numpy_built_with"],
                "openblas_kernel": (r["identity"]["openblas"] or {}).get("corename"),
                "system": r["identity"]["system"],
                "machine": r["identity"]["machine"],
                "cells": {
                    n: {
                        "figures_of_the_sealed_calls": _figures(c),
                        "counted_again_on_one_buffer": c["counted_again_on_one_buffer"][
                            "p_one_sided"
                        ],
                        "vectors_whose_value_moves_with_a_beginning": c["alignment"][
                            "vectors_whose_value_moves_with_a_beginning"
                        ],
                        "fewest_ties_placing_can_count": c["alignment"]["fewest_ties_counted"],
                        "most_ties_placing_can_count": c["alignment"]["most_ties_counted"],
                        "table_predicted_every_sealed_call": _explained(c),
                    }
                    for n, c in r["cells"].items()
                },
            }
            for e, r in ran
        },
    }


def runs_where_all(ran: list, want: bool) -> list[str]:
    """Runs in which every cell's sealed calls were predicted (want) or some cell's were
    not (not want). A run with a beginning the table has no row for is in neither."""
    out = []
    for e, r in ran:
        got = [_explained(c) for c in r["cells"].values()]
        if None in got:
            continue
        if all(got) == want:
            out.append(_where(e, r))
    return sorted(out)


def build(environments: list[dict]) -> dict:
    return {
        "note": NOTE,
        "post_hoc": True,
        "what_is_examined": (
            "the p_one_sided cells of D159's and D145's artifacts that come from "
            "study5_posthoc3.dependence and have a permutation tied with the observed "
            "statistic, as one process makes them several times"
        ),
        "envelopes_from": str(envs.KERNELS.relative_to(ROOT)),
        "limits": list(LIMITS),
        "earlier_record": earlier(),
        "summary": summary(environments),
        "environments": environments,
    }


def problems(rec: dict) -> list[str]:
    """What is wrong with a record as a record. A figure outside an envelope or a run
    with two figures is a finding, and `summary` must say it."""
    out = []
    ref = envs._reference()
    want = {n for n, c in ref.items() if c["tied_with_the_observed"]}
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
            if set(r["cells"]) != want:
                out.append(f"{where}: the cells are not the ones with ties")
                continue
            for name, c in r["cells"].items():
                n, above = ref[name]["permutations"], ref[name]["above_the_observed"]
                if (c["above_the_observed"], c["tied_with_the_observed"]) != (
                    above,
                    ref[name]["tied_with_the_observed"],
                ):
                    out.append(f"{where}: {name}: the exact count is not the record's")
                if len(c["sealed_repeats"]) != REPEATS:
                    out.append(f"{where}: {name}: not {REPEATS} calls of the sealed function")
                for s in (*c["sealed_repeats"], c["counted_again_on_one_buffer"]):
                    if s["p_one_sided"] != kern._p(above + s["ties_counted"], n):
                        out.append(f"{where}: {name}: a figure is not its count")
                    if not 0 <= s["ties_counted"] <= c["tied_with_the_observed"]:
                        out.append(f"{where}: {name}: more ties counted than there are")
                for s in c["sealed_repeats"]:
                    if sum(s["tied_vectors_begin_at"].values()) != c["tied_with_the_observed"]:
                        out.append(f"{where}: {name}: the tied vectors are not all placed")
                    if sum(s["every_permuted_vector_begins_at"].values()) != n:
                        out.append(f"{where}: {name}: the permuted vectors are not all placed")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--observe", action="store_true", help="print what this process gives")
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
            f"{a.out}: {s['runs_that_ran']} runs in {s['environments']} environments; "
            f"{len(s['runs_with_more_than_one_figure_among_the_sealed_calls'])} with more than "
            f"one figure in one process; every figure inside its envelope: "
            f"{s['every_figure_inside_its_envelope']}"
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
    print(f"{a.out}: every figure inside its envelope: {s['every_figure_inside_its_envelope']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
