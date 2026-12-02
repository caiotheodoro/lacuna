"""D169's envelope tried in other environments, and a bound for the ones not tried. Post hoc; D178.

Not registered, no criterion, written knowing the results, and no verdict depends on it.

D169 held two figures of D159's artifact to an envelope: the count with no tie and the
count with every tie, of the permutations `study5_posthoc3.dependence` (D112; sealed,
imported here and not edited) compares with `>=`. Its record is of the kernels of one
OpenBLAS in one numpy on one machine, and it says so. This script does two things.

1. It makes D159's and D145's artifacts again in whatever interpreter runs it
   (`--observe`), and counts each cell of the sealed function in whole numbers as
   `scripts/study5_dependence2_kernels.py` does. `--add` runs that in another
   environment (another interpreter, numpy, BLAS library, kernel, thread count, or
   another architecture under an emulator), once per setting, and puts what came back in
   the record. The record says of each environment what it was; an emulated processor is
   named as emulated.

2. For each cell it bounds what rounding can do, in fractions, so that the condition
   D169 states with its envelope ("no permutation that is not tied is counted on the wrong
   side") does not rest on the kernels tried. With c the centred outcome and x the centred
   regressor as exact numbers, and cf, xf the doubles the sealed function holds, the form
   a BLAS returns for a permutation differs from the exact c'xc by at most

       ( g (1+a)^2 (1+b) + 2a + a^2 + b (1+a)^2 ) * |c|^2 ||x||,

   where a = |cf - c| / |c| and b = ||xf - x|| / ||x|| are measured here in fractions,
   g = 2n u / (1 - 2n u) is the bound on a matrix-vector product followed by a dot
   product of n terms in any order of summation, fused or not (Higham, Accuracy and
   Stability of Numerical Algorithms, 2nd ed., sections 3.1 and 3.5), and u is taken as
   2^-52, twice the unit of round-to-nearest, to leave room for a kernel that keeps
   intermediates wider and rounds twice. a and b do not change when the outcome is
   permuted within pools. Both sides of the comparison carry that error, and the two
   divisions after the form can close a gap of a few u, so a permutation that is not
   tied is on its exact side whenever its exact distance from the observed form, over
   |c|^2 ||x||, is more than twice the bound plus 8u. `margin` is the nearest such
   distance over that. It assumes binary64 arithmetic with no overflow or underflow and a
   BLAS that computes the products it is asked for; it is a bound, not a measurement.

3. D169 says of every cell that is not one of the two "no cell but those two differed",
   and that too is of the kernels tried. Every figure of the two artifacts is a float
   rounded to a few places, and a float one unit in the last place from another rounds
   to another figure only if a rounding boundary lies between them. While an artifact
   is made here every float handed to `round` in this tree's code is read (the name
   `round` is set in each module's namespace for the length of the call and taken out
   again; no file is edited and the sealed code runs as written), and what is recorded
   is how many there were, a hash of their bits in order, and the five nearest a
   boundary. The distance is in units of the last place kept, so 0.5 is as far as a
   value can be and 0 is on the boundary. This is a measurement of the values each
   environment made, set beside how far the same value moved between environments. It
   is not a bound: nothing here bounds the rounding error of every value handed to
   `round`.

    PYTHONPATH=src uv run python scripts/study5_dependence2_envs.py --observe
    PYTHONPATH=src uv run python scripts/study5_dependence2_envs.py --add LABEL \
        --what "..." --python /path/to/python --setting OPENBLAS_CORETYPE=Nehalem ...
    PYTHONPATH=src uv run python scripts/study5_dependence2_envs.py --take FILE ...
    PYTHONPATH=src uv run python scripts/study5_dependence2_envs.py --check

`--add --out FILE` on another machine writes a record of that machine alone, and
`--take FILE` here puts its environments in this one; `--suffix @run-N` keeps an earlier
run of the same job beside a later one, under its own label. `.github/workflows/kernel-envelope.yml`
does the first on GitHub's hosted runners, which are other machines and, for two of
them, other processors; it is started by hand or by a push that changes it or this
script, and it decides nothing: no job of it is a gate.

It reads the artifacts and writes `tests/fixtures/repro/study5_dependence2_envs.json`
and nothing else. The record is a fixture, not an artifact: no table or sentence of the
paper reads it, and no figure of D159's or D145's artifact is changed.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import platform
import re
import shlex
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import study5_dependence2_kernels as kern  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402  (sealed; imported, not edited)
import study5_runs  # noqa: E402

dep2 = kern.dep2
dep = dep2.dep
OUT = ROOT / "tests" / "fixtures" / "repro" / "study5_dependence2_envs.json"
KERNELS = kern.OUT
D145 = "artifacts/robustness/study5-dependence-sensitivity.json"
SETASIDE = "artifacts/robustness/study5-dependence-setaside.json"
LOCAL = "local"
# This tree's code: where `round` is read. An environment kept under the tree is not it.
OURS = (str(ROOT / "scripts") + os.sep, str(ROOT / "src") + os.sep)
NEAREST = 5
U = 2.0**-52
THREADS = ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS")
# What a setting may name: the variables by which a BLAS is told which arithmetic to use.
KNOBS = ("OPENBLAS_CORETYPE", "MKL_CBWR", "MKL_ENABLE_INSTRUCTIONS", "BLIS_ARCH_TYPE", "THREADS")
NOTE = (
    "Post hoc (docs/DECISIONS.md D178): written after the verdicts of study 5 were read and "
    "after D169's envelope was written. No verdict depends on it, and it changes no figure: "
    "D159's and D145's artifacts are as committed. It is a record of the environments named "
    "in it, made on the dates it gives, and a bound computed from the committed data."
)
LIMITS = (
    "An environment whose host is 'local' ran on one x86-64 Linux machine, shared with other "
    "work; one of another architecture there is under an emulator and says so. The record "
    "may hold none: the local runs of the day it was made did not finish and are not in it.",
    "An environment with another host ran on a machine of GitHub's, in the run of "
    ".github/workflows/kernel-envelope.yml it names. What is known of that machine is "
    "what the process read there: the system, the architecture and the processor's name. "
    "The run's log is on the host and not in the tree.",
    "A kernel a processor cannot run is recorded as not run. A setting the library "
    "ignores or maps to another kernel is recorded with what the library said it used, "
    "where it says; MKL, BLIS and Accelerate do not say, so for them the setting is all "
    "that is known. A setting is a request, not a kernel.",
    "The bound is for binary64 arithmetic without overflow or underflow, a matrix-vector "
    "product and a dot product in any order, and a unit roundoff taken as 2^-52. A library "
    "that computes in single precision, or returns something other than the product, is "
    "outside it.",
    "The exact counts are of the permutations numpy's generator draws. Every environment "
    "counted them again; that an environment not run draws the same ones is not shown.",
    "The distances from a rounding boundary are measured, not bounded: they are of the "
    "values the environments here made. The five nearest are kept from each run, so the "
    "movement of a value between environments is known for those and for no other; the "
    "hash says whether two runs made the same floats throughout.",
    "Nothing here says which figure is right. Each figure inside an envelope is what some "
    "rounding made of the ties; D169's reading of the cells does not use the difference.",
)


# --- the bound, in fractions --------------------------------------------------------------


def perturbation(y: np.ndarray, pool: np.ndarray, k: np.ndarray, per_run: int) -> dict:
    """a, b and the bound for the doubles the sealed function makes of (y, pool, k) here."""
    y = np.asarray(y, dtype=float)
    cf = post3._centred(y, pool)
    xf, _ = post3._design(k, pool, per_run)
    c2 = dc2 = x2 = dx2 = Fraction(0)
    inside = np.zeros(xf.shape, dtype=bool)
    for p in np.unique(pool):
        i = np.flatnonzero(pool == p)
        n = len(i)
        inside[np.ix_(i, i)] = True
        ys = [Fraction(float(v)) for v in y[i]]
        mean = sum(ys) / n
        ks = [[Fraction(round(float(k[r, s])), per_run) for s in i] for r in i]
        off = sum(ks[a][b] for a in range(n) for b in range(n) if a != b) / (n * (n - 1))
        for a in range(n):
            c = ys[a] - mean
            c2 += c * c
            dc2 += (Fraction(float(cf[i[a]])) - c) ** 2
            for b in range(n):
                x = ks[a][b] - off if a != b else Fraction(0)
                x2 += x * x
                dx2 += (Fraction(float(xf[i[a], i[b]])) - x) ** 2
    if xf[~inside].any():
        raise SystemExit("the regressor is not zero between pools")
    a = math.sqrt(dc2 / c2)
    b = math.sqrt(dx2 / x2)
    return {"a": a, "b": b, **bound(len(y), a, b)}


def bound(n: int, a: float, b: float) -> dict:
    """The relative error of a computed form, and the distance beyond which a permutation
    that is not tied cannot be counted on the wrong side. See the module's text."""
    g = 2 * n * U / (1 - 2 * n * U)
    e = g * (1 + a) ** 2 * (1 + b) + 2 * a + a * a + b * (1 + a) ** 2
    return {"form": e, "needed": 2 * e + 8 * U}


def _sig(x: float) -> float:
    return float(f"{x:.0e}")


# --- what this process is -----------------------------------------------------------------


def _loaded() -> list[str]:
    """The shared libraries this process has, by path; off Linux, the ones numpy ships."""
    try:
        maps = Path("/proc/self/maps").read_text()
    except OSError:
        here = Path(np.__file__).resolve().parent
        found = [*here.glob(".dylibs/*"), *here.parent.glob("numpy.libs/*")]
        return sorted(str(f) for f in found)
    return list(dict.fromkeys(re.findall(r"(/\S+\.so\S*)", maps)))


def _libraries() -> list[str]:
    names = {Path(p).name for p in _loaded()}
    return sorted(n for n in names if re.search(r"blas|mkl|blis|lapack|flame|accelerate", n, re.I))


def _built_with() -> str | None:
    """The BLAS numpy says it was built against. Off Linux it is all that names Accelerate."""
    try:
        blas = np.show_config(mode="dicts")["Build Dependencies"]["blas"]
    except (TypeError, KeyError):
        return None
    return f"{blas.get('name')} {blas.get('version')}"


def _processor() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.partition(":")[2].strip()
    except OSError:
        pass
    if platform.system() == "Darwin":
        got = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True,
            check=False,
        )
        if got.stdout.strip():
            return got.stdout.strip()
    return platform.processor()


def _openblas() -> dict | None:
    for path in (p for p in _loaded() if "openblas" in Path(p).name):
        try:
            lib = ctypes.CDLL(path)
        except OSError:
            continue
        got = {}
        for key in ("corename", "config"):
            for sym in (
                f"scipy_openblas_get_{key}64_",
                f"scipy_openblas_get_{key}",
                f"openblas_get_{key}64_",
                f"openblas_get_{key}",
            ):
                fn = getattr(lib, sym, None)
                if fn is not None:
                    fn.restype = ctypes.c_char_p
                    got[key] = fn().decode().strip()
                    break
        if got:
            return got
    return None


def _conda() -> list[str]:
    """The BLAS packages of a conda environment, as its own metadata names them."""
    out = []
    for f in sorted(Path(sys.prefix, "conda-meta").glob("*.json")):
        m = json.loads(f.read_text())
        if re.fullmatch(r"numpy|mkl|blis|libblas|libcblas|liblapack|libopenblas", m["name"]):
            out.append(f"{m['name']} {m['version']} {m['build']}")
    return out


def identity() -> dict:
    np.linalg.solve(np.eye(2), np.ones(2))  # the library is loaded
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "processor": _processor(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "numpy_built_with": _built_with(),
        "blas_libraries_loaded": _libraries(),
        "openblas": _openblas(),
        "conda_packages": _conda(),
        "threads": {v: os.environ.get(v) for v in THREADS},
    }


# --- one process --------------------------------------------------------------------------


def _name(call: dict) -> str:
    cell = "/".join(call["cell"])
    return f"{call['file']}:{cell}" if "file" in call else f"{SETASIDE}:{cell}"


def cells(confirm: dict, pools: dict[str, list]) -> dict:
    out = {}
    for call in kern.calls(confirm, pools) + kern.elsewhere(confirm, pools):
        e = kern.exact(call["y"], call["pool"], call["k"], seed=call["seed"])
        here = e["here"]
        p = perturbation(call["y"], call["pool"], call["k"], study5_runs.SESSIONS)
        gap = e["nearest_not_tied_relative_gap"]
        out[_name(call)] = {
            "above_the_observed": e["above_the_observed"],
            "tied_with_the_observed": e["tied_with_the_observed"],
            "ties_counted": here["ties_counted_by_the_floating_point_comparison"],
            "not_tied_and_counted_on_the_wrong_side": here[
                "not_tied_and_counted_on_the_wrong_side"
            ],
            "p_one_sided": here["p_one_sided"],
            "nearest_not_tied_relative_gap": gap,
            "rounding": {
                "outcome_relative_error_a": _sig(p["a"]),
                "regressor_relative_error_b": _sig(p["b"]),
                "bound_on_a_form": _sig(p["form"]),
                "gap_needed": _sig(p["needed"]),
                "margin": None if gap is None else _sig(gap / p["needed"]),
            },
        }
    return out


def _from_boundary(x: float, digits: int) -> Fraction:
    """How far x is from the nearest value that `round(x, digits)` could go either way
    on, in units of the last place kept: 0 on the boundary, 1/2 at most. Exact."""
    t = Fraction(x) * Fraction(10) ** digits
    return abs(t - math.floor(t) - Fraction(1, 2))


def _rounded(make) -> tuple[dict, dict]:
    """`make()`, and what it handed to `round`: every float, by the function that did."""
    seen: list[tuple[str, int, float]] = []

    def reading(x, digits=None):
        if digits is None:
            return round(x)
        if isinstance(x, float) and math.isfinite(x):
            seen.append((sys._getframe(1).f_code.co_name, digits, float(x)))
        return round(x, digits)

    mine = [
        m
        for m in list(sys.modules.values())
        if m is not sys.modules[__name__]
        and str(getattr(m, "__file__", None) or "").startswith(OURS)
        and "round" not in vars(m)
    ]
    for m in mine:
        m.round = reading
    try:
        out = make()
    finally:
        for m in mine:
            vars(m).pop("round", None)
    bits = hashlib.sha256()
    for _, digits, x in seen:
        bits.update(struct.pack("<id", digits, x))

    # In floats first, which is exact enough to order them; the few nearest in fractions.
    def roughly(v: tuple[str, int, float]) -> float:
        t = v[2] * 10.0 ** v[1]
        return abs(t - math.floor(t) - 0.5)

    near = sorted(
        set(sorted(seen, key=roughly)[: 50 * NEAREST]),
        key=lambda v: (_from_boundary(v[2], v[1]), v),
    )
    kept, figures = [], set()
    for name, digits, x in near:
        figure = (name, digits, round(x, digits))
        if figure in figures:
            continue
        figures.add(figure)
        kept.append(
            {
                "in": name,
                "places": digits,
                "value": x,
                "rounds_to": round(x, digits),
                "from_a_boundary_in_units_of_the_last_place": _sig(
                    float(_from_boundary(x, digits))
                ),
            }
        )
        if len(kept) == NEAREST:
            break
    return out, {
        "floats_rounded": len(seen),
        "sha256_of_their_bits": bits.hexdigest(),
        "nearest_a_boundary": kept,
    }


def _made_again(script, make) -> dict:
    committed = json.loads(script.OUT.read_text())
    out, rounding = _rounded(make)
    return {
        "rounding_of_every_figure": rounding,
        "cells_that_differ_from_the_committed_artifact": {
            "/".join(p): {"committed": kern._at(committed, p), "here": kern._at(out, p)}
            for p in kern._differing(committed, out)
        },
        "document_is_the_committed_one": script.render(out) == script.DOC.read_text(),
    }


def observe() -> dict:
    confirm = json.loads(dep2.CONFIRM.read_text())
    pools = study5_runs.load_pools(study5_runs.POOLS_DIR)
    posthoc3 = json.loads(dep.POSTHOC3.read_text())
    return {
        "identity": identity(),
        SETASIDE: _made_again(dep2, lambda: dep2.summarise(confirm, pools)),
        D145: _made_again(dep, lambda: dep.summarise(confirm, pools, posthoc3)),
        "cells": cells(confirm, pools),
    }


# --- another environment ------------------------------------------------------------------


def _setting(text: str) -> dict:
    out = {}
    for part in filter(None, text.split(",")):
        key, _, value = part.partition("=")
        if key not in KNOBS:
            raise SystemExit(f"{key}: a setting names one of {', '.join(KNOBS)}")
        out[key] = value
    out.setdefault("THREADS", "1")
    return out


def _run(prefix: list[str], python: list[str], root: str, path: str, setting: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in KNOBS and k not in THREADS}
    env.update({v: setting["THREADS"] for v in THREADS})
    env.update({k: v for k, v in setting.items() if k != "THREADS"})
    env["PYTHONPATH"] = path
    cmd = [*prefix, *python, f"{root}/scripts/study5_dependence2_envs.py", "--observe"]
    got = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    lines = got.stdout.strip().splitlines()
    if got.returncode != 0 or not lines:
        return {"setting": setting, "ran": False, "exit": got.returncode}
    return {"setting": setting, "ran": True, **json.loads(lines[-1])}


def add(a: argparse.Namespace) -> dict:
    settings = [_setting(s) for s in (a.setting or [""])]
    path = os.pathsep.join([f"{a.root}/src", *a.site])
    # A path to an interpreter is taken whole (on Windows it holds backslashes); anything
    # else is a command and is split as a shell would.
    python = [a.python] if Path(a.python).is_file() else shlex.split(a.python)
    with ThreadPoolExecutor(a.jobs) as pool:
        runs = list(
            pool.map(
                lambda s: _run(shlex.split(a.prefix), python, a.root, path, s),
                settings,
            )
        )
    return {
        "label": a.add,
        "what": a.what,
        "host": a.host,
        "emulated": a.emulated,
        "date": datetime.now(UTC).date().isoformat(),
        "commit": kern._head(),
        "runs": runs,
    }


# --- the record ---------------------------------------------------------------------------


def _reference() -> dict:
    """D169's record: per cell, the exact counts and the envelope."""
    rec = json.loads(KERNELS.read_text())
    out = {f"{SETASIDE}:{c['cell']}": c for c in rec["cells"]}
    out.update({f"{c['file']}:{c['cell']}": c for c in rec["same_function_elsewhere"]})
    return out


def _figures(ran: list, file: str) -> dict:
    """What the runs handed to `round` while making one artifact, read together."""
    got = [r[file]["rounding_of_every_figure"] for _, r in ran]
    seen: dict[tuple, list[float]] = {}
    least: dict[tuple, float] = {}
    for g in got:
        for v in g["nearest_a_boundary"]:
            key = (v["in"], v["places"], v["rounds_to"])
            seen.setdefault(key, []).append(v["value"])
            d = v["from_a_boundary_in_units_of_the_last_place"]
            least[key] = min(d, least.get(key, d))
    rows = []
    for key in sorted(least, key=lambda k: (least[k], k))[:NEAREST]:
        values = seen[key]
        moved = (max(values) - min(values)) * 10.0 ** key[1]
        rows.append(
            {
                "in": key[0],
                "places": key[1],
                "rounds_to": key[2],
                "runs_that_kept_it": len(values),
                "least_from_a_boundary_in_units_of_the_last_place": least[key],
                "moved_between_those_runs_in_units_of_the_last_place": _sig(moved),
                "boundary_distance_over_the_movement": (
                    None if moved == 0 else _sig(least[key] / moved)
                ),
            }
        )
    return {
        "floats_rounded": sorted({g["floats_rounded"] for g in got}),
        "runs_by_the_hash_of_their_floats": sorted(
            sum(g["sha256_of_their_bits"] == h for g in got)
            for h in {g["sha256_of_their_bits"] for g in got}
        ),
        "nearest_a_boundary_in_any_run": rows,
    }


def summary(environments: list[dict]) -> dict:
    ref = _reference()
    ran = [(e, r) for e in environments for r in e["runs"] if r["ran"]]
    per_cell = {}
    for name, c in ref.items():
        got = [r["cells"][name] for _, r in ran]
        e = c["envelope"]
        per_cell[name] = {
            "tied_with_the_observed": c["tied_with_the_observed"],
            "lowest": e["lowest"],
            "highest": e["highest"],
            "committed": e["committed"],
            "figures_seen": {
                str(p): sum(g["p_one_sided"] == p for g in got)
                for p in sorted({g["p_one_sided"] for g in got})
            },
            "fewest_ties_counted": min((g["ties_counted"] for g in got), default=None),
            "most_ties_counted": max((g["ties_counted"] for g in got), default=None),
            "runs_outside_the_envelope": sum(
                not e["lowest"] <= g["p_one_sided"] <= e["highest"] for g in got
            ),
            "runs_whose_exact_count_is_not_the_record_s": sum(
                (g["above_the_observed"], g["tied_with_the_observed"])
                != (c["above_the_observed"], c["tied_with_the_observed"])
                for g in got
            ),
            "runs_with_one_counted_on_the_wrong_side": sum(
                g["not_tied_and_counted_on_the_wrong_side"] > 0 for g in got
            ),
            "least_margin": min(
                (g["rounding"]["margin"] for g in got if g["rounding"]["margin"] is not None),
                default=None,
            ),
            "largest_bound_on_a_form": max(
                (g["rounding"]["bound_on_a_form"] for g in got), default=None
            ),
        }
    movable = {n for n, c in ref.items() if c["kernel_can_move_the_figure"]}
    elsewhere = sorted(
        {
            f"{file}:{cell}"
            for _, r in ran
            for file in (SETASIDE, D145)
            for cell in r[file]["cells_that_differ_from_the_committed_artifact"]
        }
        - movable
    )
    kernels = sorted(
        {
            f"{r['identity']['machine']} {r['identity']['openblas']['corename']}"
            for _, r in ran
            if r["identity"]["openblas"]
        }
    )
    return {
        "environments": len(environments),
        "runs": sum(len(e["runs"]) for e in environments),
        "runs_that_ran": len(ran),
        "runs_emulated": sum(bool(e["emulated"]) for e, _ in ran),
        "runs_on_another_machine": sum(e["host"] != LOCAL for e, _ in ran),
        "machines": sorted({r["identity"]["machine"] for _, r in ran}),
        "architectures_on_their_own_processor": sorted(
            {r["identity"]["machine"] for e, r in ran if not e["emulated"]}
        ),
        "systems": sorted({r["identity"]["system"] for _, r in ran}),
        "processors": sorted(
            {
                r["identity"]["processor"] + (" (the host of an emulator)" if e["emulated"] else "")
                for e, r in ran
            }
        ),
        "numpy_built_with": sorted({str(r["identity"]["numpy_built_with"]) for _, r in ran}),
        "numpy_versions": sorted({r["identity"]["numpy"] for _, r in ran}),
        "python_versions": sorted({r["identity"]["python"] for _, r in ran}),
        "blas_libraries": sorted(
            {n for _, r in ran for n in r["identity"]["blas_libraries_loaded"]}
        ),
        "openblas_kernels_dispatched": kernels,
        "runs_that_gave_both_committed_artifacts": sum(
            not r[SETASIDE]["cells_that_differ_from_the_committed_artifact"]
            and not r[D145]["cells_that_differ_from_the_committed_artifact"]
            for _, r in ran
        ),
        "cells_that_differed_and_are_not_ones_ties_can_move": elsewhere,
        # One process makes each artifact and then counts again. Where the two differ the
        # library did not give the same last bit twice in one process: a finding, kept.
        "runs_whose_two_counts_in_one_process_differ": sorted(
            f"{e['label']} {json.dumps(r['setting'], sort_keys=True)}"
            for e, r in ran
            if any(
                not name.startswith("artifacts/study5/")
                and {
                    f"{file}:{cell}": v["here"]
                    for file in (SETASIDE, D145)
                    for cell, v in r[file]["cells_that_differ_from_the_committed_artifact"].items()
                }.get(name, ref[name]["envelope"]["committed"])
                != g["p_one_sided"]
                for name, g in r["cells"].items()
            )
        ),
        "cells": per_cell,
        "rounding_of_every_figure": {file: _figures(ran, file) for file in (SETASIDE, D145)},
        "envelope_held_in_every_run": not elsewhere
        and all(
            c["runs_outside_the_envelope"] == 0
            and c["runs_whose_exact_count_is_not_the_record_s"] == 0
            and c["runs_with_one_counted_on_the_wrong_side"] == 0
            for c in per_cell.values()
        ),
    }


def build(environments: list[dict]) -> dict:
    return {
        "note": NOTE,
        "post_hoc": True,
        "what_is_examined": (
            "the p_one_sided cells that come from study5_posthoc3.dependence, in D159's "
            "artifact, D145's artifact and the sealed artifacts/study5/posthoc3.json, and "
            "every other cell of D159's and D145's artifacts as each environment makes them"
        ),
        "envelopes_from": str(KERNELS.relative_to(ROOT)),
        "limits": list(LIMITS),
        "summary": summary(environments),
        "environments": environments,
    }


def problems(rec: dict) -> list[str]:
    """What is wrong with a record as a record. A run outside an envelope is not a problem
    of the record: it is a finding, and `summary` must say it."""
    out = []
    ref = _reference()
    if rec != build(rec["environments"]):
        out.append("the summary or the text is not what the script makes of the runs")
    labels = [e["label"] for e in rec["environments"]]
    if len(labels) != len(set(labels)):
        out.append("a label is used twice")
    for e in rec["environments"]:
        if not e["what"] or len(e["commit"]) != 40:
            out.append(f"{e['label']}: no description or no commit")
        machines = {r["identity"]["machine"] for r in e["runs"] if r["ran"]}
        if e["host"] == LOCAL and machines - {"x86_64"} and not e["emulated"]:
            out.append(
                f"{e['label']}: another architecture on this host and not said to be emulated"
            )
        if e["host"] != LOCAL and not re.search(r"run \d+", e["host"]):
            out.append(f"{e['label']}: another machine, and no run of the workflow named")
        for r in e["runs"]:
            if not r["ran"]:
                continue
            where = f"{e['label']} {r['setting']}"
            if set(r["cells"]) != set(ref):
                out.append(f"{where}: the cells are not the record's")
                continue
            if re.search(r"/home|/Users|\\\\", str(r["identity"])) or "/" in "".join(
                r["identity"]["blas_libraries_loaded"]
            ):
                out.append(f"{where}: a path in the identity")
            for name, g in r["cells"].items():
                n = ref[name]["permutations"]
                if g["p_one_sided"] != kern._p(g["above_the_observed"] + g["ties_counted"], n):
                    out.append(f"{where}: {name}: the figure is not the count")
                if not 0 <= g["ties_counted"] <= g["tied_with_the_observed"]:
                    out.append(f"{where}: {name}: more ties counted than there are")
                if name.startswith("artifacts/study5/"):
                    continue  # the sealed artifact is not made again
            for file in (SETASIDE, D145):
                for v in r[file]["rounding_of_every_figure"]["nearest_a_boundary"]:
                    d = float(_from_boundary(v["value"], v["places"]))
                    if (
                        _sig(d) != v["from_a_boundary_in_units_of_the_last_place"]
                        or round(v["value"], v["places"]) != v["rounds_to"]
                    ):
                        out.append(f"{where}: {file}: a distance is not the value's")
                same = not r[file]["cells_that_differ_from_the_committed_artifact"]
                if r[file]["document_is_the_committed_one"] != same:
                    out.append(f"{where}: {file}: the document and the cells disagree")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--observe", action="store_true", help="print what this process gives")
    p.add_argument("--check", action="store_true", help="read the record, write nothing")
    p.add_argument("--add", metavar="LABEL", help="run an environment and record it")
    p.add_argument("--remove", metavar="LABEL", help="take an environment out of the record")
    p.add_argument("--what", default="", help="what the environment is, in words")
    p.add_argument("--emulated", default="", help="the emulator, if the processor is one")
    p.add_argument("--host", default=LOCAL, help="the machine, if it is not this one")
    p.add_argument("--take", type=Path, action="append", default=[], help="a record made there")
    p.add_argument("--suffix", default="", help="put after the labels taken (a second run)")
    p.add_argument("--python", default=sys.executable, help="the interpreter, as a command")
    p.add_argument("--prefix", default="", help="a command put before it (an emulator)")
    p.add_argument("--root", default=str(ROOT), help="this tree as that interpreter sees it")
    p.add_argument("--site", action="append", default=[], help="a directory added to its path")
    p.add_argument("--setting", action="append", help="NAME=value,... ; one run per option")
    p.add_argument("--jobs", type=int, default=1)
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
            f"envelope held in every run: {s['envelope_held_in_every_run']}"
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
    print(f"{a.out}: envelope held in every run: {out['summary']['envelope_held_in_every_run']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
