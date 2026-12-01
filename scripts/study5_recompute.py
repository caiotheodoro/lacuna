#!/usr/bin/env python3
"""Study 5's sealed analysis, made again from the deposited raw runs. Post hoc; D140.

Not registered, no criterion, and no verdict depends on it. Nothing registered, sealed or
frozen is edited: the registered scripts are imported and run as they are, and the sealed
artifacts are read. It writes `artifacts/robustness/study5-recompute.json`, outside
`artifacts/study5/` (D131).

The objection it answers. Every figure of study 5 is read from
`artifacts/study5/confirm.json`, which one machine wrote once (D92). The raw runs it
summarises are an asset of release `v1.0.0rc1`, not part of a clone, and no record in
this tree says that anyone took that asset, checked it against the seal and ran the
registered analysis on it anywhere else. Three statements rested on that machine alone:

1. that the archive a reader downloads holds the runs that were sealed (D100 compared
   the folders on the owner's disk with the seal, before the upload, not the upload);
2. that the registered analysis gives the sealed figures when it is run again. It fits
   models by iteration, D121 found four estimators of the earlier studies that depend on
   the linear-algebra kernel numpy loads, and D94 says of the one run where the
   registered fit gave no answer that "rounding decides";
3. that the estimator the tool ships (`lacuna.estimators.sa_hom`, changed after the
   verdicts, D94) gives the registered estimate on the study's runs. D94 says 385 of
   386 and calls it "a check with no artifact".

What this does, in order:

A. Hashes the archive, and each run folder in it as `scripts/study5_runs.py --seal`
   does: once over every file as extracted, and once without AppleDouble `._*` files
   (`scripts/clean_sidecars.py` decides what one is). Each is held to
   `artifacts/study5/runs-sha256.json`.
B. Runs `scripts/study5_analysis.collect` and `by_condition` (the registered analysis,
   unedited) over the folders, then `scripts/study5_verdicts.build` with the registered
   arguments, and compares each with the sealed artifact field by field. `--jobs` only
   splits the sorted list of folders between processes; each run is scored alone.
   `--analysis FILE` takes instead the file a run of `scripts/study5_analysis.py` itself
   wrote from the same folders, and the artifact says which was compared.
C. Runs the library's `sa_hom` on each scored run's tables and compares it with the
   sealed `ll_sa_hom` of that run.

The hashes of the registered scripts and of `uv.lock` in this tree are set beside the
ones `docs/PREREG-STUDY5.md` lists, so the artifact says what was and was not the
registered code. `src/` has changed since the registration (D94 on); this is the
analysis as a clone of this commit runs it, on the interpreter and numpy it records.

    curl -LO https://github.com/caiotheodoro/lacuna/releases/download/v1.0.0rc1/lacuna-study5-raw-runs.tar.gz
    PYTHONPATH=src uv run python scripts/study5_recompute.py \\
        --archive lacuna-study5-raw-runs.tar.gz --work /tmp/s5-recompute --jobs 4

Needs the archive (61 MB) and about 700 MB under `--work`. Calls no model, starts no
container. It does not make the runs again: one rig made them, once.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import re
import subprocess
import sys
import tarfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import clean_sidecars  # noqa: E402
import study5_analysis as analysis  # noqa: E402
import study5_lib as lib  # noqa: E402
import study5_verdicts as verdicts  # noqa: E402
from thin_episodes import blas_kernel  # noqa: E402

from lacuna.envs.registry import ENVS  # noqa: E402
from lacuna.estimators import sa_hom as library  # noqa: E402
from lacuna.rig import witnesses as rw  # noqa: E402
from lacuna.rig.manifest import sha256_file, tree_hash  # noqa: E402

CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
VERDICTS = ROOT / "artifacts" / "robustness" / "study5-verdicts.json"
REGISTERED = ROOT / "artifacts" / "study5" / "registered.json"
SEAL = ROOT / "artifacts" / "study5" / "runs-sha256.json"
PREREG = ROOT / "docs" / "PREREG-STUDY5.md"
OUT = ROOT / "artifacts" / "robustness" / "study5-recompute.json"

RELEASE = "v1.0.0rc1"
ASSET = "lacuna-study5-raw-runs.tar.gz"
URL = f"https://github.com/caiotheodoro/lacuna/releases/download/{RELEASE}/{ASSET}"
# The archive's sha256 as docs/DECISIONS.md D100 gives it.
ASSET_SHA256 = "eadea62e8607a3491ff3be1f0a39ff9995a2671957fe1167d5de38384c2bb05a"
# The registered command line of scripts/study5_verdicts.py (docs/PREREG-STUDY5.md).
PRIMARY, CONDITION, CONTROL, NO_ENV, MIN_RUNS = "ll_sa_hom", "s1", "s0", "chapman_sa", 270
# Written by the analysis about the tree that ran it, not about a run.
NOT_A_RESULT = "summarised_at"
# What the library's estimate is computed by; the artifact is stale when one changes.
LIBRARY_SOURCES = (
    "src/lacuna/estimators/sa_hom.py",
    "src/lacuna/estimators/loglinear.py",
)
ENDS = ("point", "lo", "hi")
FLAGS = ("covers", "bounded")
NOTE = (
    "Post hoc (docs/DECISIONS.md D140): made after the verdicts of study 5 were read, with "
    "no registered criterion. No verdict depends on it and no sealed file was written. It "
    "is a recomputation of the sealed analysis from the deposited runs on one other "
    "machine, and of nothing else: the runs were not made again, and agreement here says "
    "nothing about another rig, another interpreter or another numpy than the ones named."
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- A. the deposit against the seal ------------------------------------------------


def extract(archive: Path, into: Path) -> None:
    """Unpack the archive as a reader would, refusing a member that leaves `into`."""
    into.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(into, filter="data")


def seal_check(runs_dir: Path, seal: dict[str, str]) -> dict:
    """Each sealed run's folder under `runs_dir` against its hash, two ways.

    `as_extracted` is the seal's own rule: one hash over every file of the folder.
    `without_sidecars` leaves out the files `clean_sidecars.is_sidecar` accepts (regular,
    named `._x`, AppleDouble magic number, `x` beside it) and nothing else.
    """
    strict, clean, sidecars = [], [], 0
    missing, other = [], []
    for run, want in sorted(seal.items()):
        folder = runs_dir / run
        if not folder.is_dir():
            missing.append(run)
            continue
        files = sorted(f for f in folder.rglob("*") if f.is_file())
        side = {f for f in files if clean_sidecars.is_sidecar(f) is None}
        other += [
            str(f.relative_to(runs_dir))
            for f in files
            if f.name.startswith(clean_sidecars.PREFIX) and f not in side
        ]
        sidecars += len(side)
        if tree_hash(folder, files) == want:
            strict.append(run)
        if tree_hash(folder, [f for f in files if f not in side]) == want:
            clean.append(run)
    return {
        "sealed_runs": len(seal),
        "folders_missing": missing,
        "folders_not_in_the_seal": sorted(
            d.name for d in runs_dir.iterdir() if d.is_dir() and d.name not in seal
        ),
        "matching_as_extracted": len(strict),
        "sidecars_in_sealed_folders": sidecars,
        "other_dot_underscore_files": sorted(other),
        "matching_without_sidecars": len(clean),
        "not_matching_without_sidecars": sorted(set(seal) - set(clean) - set(missing)),
    }


def remove_sidecars(runs_dir: Path) -> int:
    """Take the sidecars out of an extracted copy; the analysis reads every file it finds."""
    found = [f for f in sorted(runs_dir.rglob("._*")) if clean_sidecars.is_sidecar(f) is None]
    for f in found:
        f.unlink()
    return len(found)


# --- B. the registered analysis again ------------------------------------------------


def _chunk(dirs: list[str], reg: dict | None) -> tuple[list[dict], list[dict], dict[str, dict]]:
    """One process's share of the folders: the registered records, and the library's
    estimate of each scored run beside them."""
    paths = [Path(d) for d in dirs]
    runs, aside = analysis.collect(paths, reg)
    by_name = {p.name: p for p in paths}
    return runs, aside, {r["run"]: library_estimate(by_name[r["run"]], r["actions"]) for r in runs}


def library_estimate(run_dir: Path, n_true: int) -> dict:
    """`lacuna.estimators.sa_hom` on one run, read and scored as the registered one is."""
    manifest = json.loads((run_dir / "manifest.json").read_text())
    env = ENVS[manifest["params"].get("env", "backoffice")]
    loaded = rw.load(run_dir, env)
    pooled = np.sum(list(lib.plane_tables(loaded["obs"]).values()), axis=0).astype(np.int64)
    pooled[0] = 0
    return lib.score(library.sa_hom(pooled, lib.session_tables(loaded["obs"])), n_true)


def rerun(runs_dir: Path, reg: dict, jobs: int) -> tuple[dict, dict[str, dict]]:
    """What `scripts/study5_analysis.py --prefix s5- --registered ...` writes, and the
    library's estimates. The body is that script's `main`, with the folders split
    between processes in sorted order."""
    prefix = analysis.STUDY_PREFIX
    dirs = sorted(d for d in runs_dir.iterdir() if d.is_dir() and d.name.startswith(prefix))
    if not dirs:
        sys.exit(f"no run under {runs_dir} starts with {prefix}")
    step = max(1, math.ceil(len(dirs) / max(1, jobs * 8)))
    chunks = [[str(d) for d in dirs[i : i + step]] for i in range(0, len(dirs), step)]
    runs, aside, lib_est = [], [], {}
    if jobs <= 1:
        parts = [_chunk(c, reg) for c in chunks]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            parts = list(pool.map(_chunk, chunks, [reg] * len(chunks)))
    for r, a, e in parts:
        runs += r
        aside += a
        lib_est |= e
    made: dict[str, int] = {}
    for d in dirs:
        try:
            c = json.loads((d / "manifest.json").read_text())["params"]["condition"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            continue
        made[c] = made.get(c, 0) + 1
    artifact = {
        "note": "",
        NOT_A_RESULT: None,
        "prefixes": [prefix],
        "registered": REGISTERED.name,
        "runs_read": len(dirs),
        "planned_runs": len(reg["runs"]),
        "planned_not_read": sorted(set(reg["runs"]) - {d.name for d in dirs}),
        "planned_by_condition": analysis.planned_by_condition(reg),
        "runs_set_aside": aside,
        "by_condition": analysis.by_condition(runs, made, MIN_RUNS),
        "runs": runs,
    }
    # Through JSON, as the sealed file went: tuples become lists, keys become strings.
    return json.loads(json.dumps(artifact)), lib_est


def _number(v) -> float | None:
    if v == "inf":
        return math.inf
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _gap(a, b) -> float:
    """|a - b| for two scored ends; 0 where both are the same infinity."""
    x, y = _number(a), _number(b)
    if x is None or y is None:
        return 0.0 if a == b else math.inf
    if math.isinf(x) or math.isinf(y):
        return 0.0 if x == y else math.inf
    return abs(x - y)


def compare_estimates(sealed: list[dict], again: dict[str, dict], names: list[str]) -> dict:
    """Per estimator, over the runs of `sealed`: how many scored estimates are the same.

    `again` maps a run's name to its estimates by name. "Identical" is every scored
    field, `detail` included. `same_ends_and_flags` leaves `detail` and the unrounded
    `error` out: the point and both ends as the analysis rounds them (three places), and
    whether the interval covers and is bounded.
    """
    out = {}
    for name in names:
        row = {
            "runs": 0,
            "identical": 0,
            "same_ends_and_flags": 0,
            "covers_changed": [],
            "bounded_changed": [],
            "largest_difference": dict.fromkeys(ENDS, 0.0),
            "differing_runs": [],
        }
        for rec in sealed:
            old, new = rec["estimates"].get(name), again.get(rec["run"], {}).get(name)
            if old is None or new is None:
                continue
            row["runs"] += 1
            row["identical"] += old == new
            same = all(old[k] == new[k] for k in ENDS + FLAGS)
            row["same_ends_and_flags"] += same
            for flag in FLAGS:
                if old[flag] != new[flag]:
                    row[f"{flag}_changed"].append(rec["run"])
            for end in ENDS:
                gap = _gap(old[end], new[end])
                row["largest_difference"][end] = max(row["largest_difference"][end], gap)
            if not same:
                row["differing_runs"].append(
                    {
                        "run": rec["run"],
                        "condition": rec["condition"],
                        "actions": rec["actions"],
                        "sealed": {k: old[k] for k in ENDS + FLAGS},
                        "again": {k: new[k] for k in ENDS + FLAGS},
                        "sealed_detail": old["detail"],
                        "again_detail": new["detail"],
                    }
                )
        row["largest_difference"] = {k: lib._num(v) for k, v in row["largest_difference"].items()}
        out[name] = row
    return out


def compare_analysis(sealed: dict, again: dict) -> dict:
    """The sealed analysis artifact against one made again, field by field."""
    top = sorted((set(sealed) | set(again)) - {NOT_A_RESULT, "runs", "by_condition", "note"})
    old_runs = {r["run"]: r for r in sealed["runs"]}
    new_runs = {r["run"]: r for r in again["runs"]}
    fields = sorted({k for r in sealed["runs"] for k in r} - {"estimates"})
    differing_fields: dict[str, int] = {}
    for run, old in old_runs.items():
        new = new_runs.get(run, {})
        for k in fields:
            if old.get(k) != new.get(k):
                differing_fields[k] = differing_fields.get(k, 0) + 1
    names = sorted({n for r in sealed["runs"] for n in r["estimates"]})
    conditions = sorted(set(sealed["by_condition"]) | set(again["by_condition"]))
    stripped = [
        {k: v for k, v in d.items() if k not in (NOT_A_RESULT, "note")} for d in (sealed, again)
    ]
    return {
        "identical_but_for": [NOT_A_RESULT, "note"],
        "identical": stripped[0] == stripped[1],
        "top_level_fields_differing": [k for k in top if sealed.get(k) != again.get(k)],
        "scored_runs": {
            "sealed": len(old_runs),
            "again": len(new_runs),
            "same_names_in_the_same_order": [r["run"] for r in sealed["runs"]]
            == [r["run"] for r in again["runs"]],
        },
        "runs_set_aside": {
            "sealed": len(sealed["runs_set_aside"]),
            "again": len(again["runs_set_aside"]),
            "identical": sealed["runs_set_aside"] == again["runs_set_aside"],
        },
        "run_fields_other_than_estimates": {
            "fields": len(fields),
            "runs_differing_by_field": dict(sorted(differing_fields.items())),
        },
        "estimates": compare_estimates(
            sealed["runs"], {k: v["estimates"] for k, v in new_runs.items()}, names
        ),
        "by_condition": {
            c: {
                "identical": sealed["by_condition"].get(c) == again["by_condition"].get(c),
                "blocks_differing": sorted(
                    k
                    for k in set(sealed["by_condition"].get(c, {}))
                    | set(again["by_condition"].get(c, {}))
                    if sealed["by_condition"].get(c, {}).get(k)
                    != again["by_condition"].get(c, {}).get(k)
                ),
                "coverage_counts_differing": sorted(
                    n for n in names if _covered(sealed, c, n) != _covered(again, c, n)
                ),
            }
            for c in conditions
        },
    }


def _covered(artifact: dict, condition: str, name: str):
    block = artifact["by_condition"].get(condition, {}).get("estimators", {}).get(name, {})
    return (block.get("covered"), block.get("runs"), block.get("unbounded"))


def compare_verdicts(sealed: dict, again: dict) -> dict:
    """The sealed verdict artifact against one built from the analysis made again."""
    keys = sorted((set(sealed) | set(again)) - {"analysis"})
    differing = [k for k in keys if sealed.get(k) != again.get(k)]

    def said(v: dict) -> dict:
        return {
            "P1": v["primary"]["P1"],
            "P2": v["primary"]["P2"],
            "Q3_P1": v["Q3_without_env"]["P1"],
            "Q3_P2": v["Q3_without_env"]["P2"],
            "P1_coverage": {
                k: v["primary"]["coverage"][k]
                for k in ("covered", "runs", "wilson_lo", "wilson_hi", "unbounded")
            },
            "P1_not_in_test_as_uncovered": v["P1_not_in_test_as_uncovered"],
            "control": {
                k: v["control"]["coverage"][k]
                for k in ("covered", "runs", "unbounded", "runs_with_a_point")
            }
            | {"interval_above_truth": v["control"]["false_alarms"]["interval_above_truth"]},
        }

    return {
        "identical_but_for": ["analysis"],
        "identical": not differing,
        "fields_differing": differing,
        "sealed": said(sealed),
        "again": said(again),
    }


# --- C. the library's estimator against the registered one ---------------------------


def compare_library(sealed: dict, lib_est: dict[str, dict]) -> dict:
    """`lacuna.estimators.sa_hom` against the sealed `ll_sa_hom`, run by run, and its
    coverage by condition scored as the registered one's is."""
    again = {run: {PRIMARY: e} for run, e in lib_est.items()}
    row = compare_estimates(sealed["runs"], again, [PRIMARY])[PRIMARY]
    by_condition = {}
    for c in sorted({r["condition"] for r in sealed["runs"]}):
        mine = [r for r in sealed["runs"] if r["condition"] == c and r["run"] in lib_est]
        swapped = [r | {"estimates": {PRIMARY: lib_est[r["run"]]}} for r in mine]
        by_condition[c] = {
            "registered": _counts(lib.coverage(mine, PRIMARY)),
            "library": _counts(lib.coverage(swapped, PRIMARY)),
        }
    closed = sorted(r for r, e in lib_est.items() if e["detail"].get("closed_form"))
    return row | {"closed_form_runs": closed, "coverage_by_condition": by_condition}


def _counts(c: dict) -> dict:
    return {k: c[k] for k in ("runs", "covered", "wilson_lo", "wilson_hi", "unbounded")}


# --- the record ----------------------------------------------------------------------


def registered_hashes() -> dict:
    """The hashes docs/PREREG-STUDY5.md lists, beside the same files in this tree."""
    listed = dict(
        (path, digest)
        for digest, path in re.findall(
            r"^\s+([0-9a-f]{64})\s+(scripts/\S+|uv\.lock)$", PREREG.read_text(), re.M
        )
    )
    out = {}
    for path, digest in sorted(listed.items()):
        here = sha256_file(ROOT / path)
        out[path] = {"registered": digest, "this_tree": here, "same": here == digest}
    return out


def blas() -> list[dict]:
    """The linear-algebra libraries numpy says it was built against."""
    try:
        cfg = np.show_config(mode="dicts")
    except TypeError:  # an older numpy
        return []
    deps = cfg.get("Build Dependencies", {})
    return [
        {"role": role, "name": d.get("name"), "version": d.get("version")}
        for role, d in sorted(deps.items())
        if isinstance(d, dict)
    ]


def _git(*args: str) -> str:
    out = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    return out.stdout.strip()


def machine() -> dict:
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "blas": blas(),
        # The kernel OpenBLAS dispatched to here, and the one asked for, if any (D121).
        "blas_kernel": blas_kernel(),
        "openblas_coretype_requested": os.environ.get("OPENBLAS_CORETYPE"),
        "openblas_num_threads": os.environ.get("OPENBLAS_NUM_THREADS"),
    }


def build(a: argparse.Namespace) -> dict:
    seal = json.loads(SEAL.read_text())["runs"]
    reg = json.loads(REGISTERED.read_text())
    sealed_raw = CONFIRM.read_bytes()
    sealed = json.loads(sealed_raw)
    sealed_verdicts = json.loads(VERDICTS.read_text())

    archive = None
    if a.archive is not None:
        digest = sha256_file(a.archive)
        archive = {
            "release": RELEASE,
            "asset": ASSET,
            "url": URL,
            "bytes": a.archive.stat().st_size,
            "sha256": digest,
            "sha256_in_D100": ASSET_SHA256,
            "same": digest == ASSET_SHA256,
        }
        runs_dir = a.work / "runs"
        if runs_dir.exists():
            sys.exit(f"{runs_dir} exists: give --work an empty folder, or --runs to reuse one")
        extract(a.archive, runs_dir)
    else:
        runs_dir = a.runs
    deposit = seal_check(runs_dir, seal)
    removed = remove_sidecars(runs_dir) if a.archive is not None else 0
    after = seal_check(runs_dir, seal)
    if after["matching_as_extracted"] != len(seal):
        sys.exit(
            f"{len(seal) - after['matching_as_extracted']} run folders under {runs_dir} are "
            "not the sealed ones: nothing is compared"
        )

    again, lib_est = rerun(runs_dir, reg, a.jobs)
    if a.analysis is not None:
        # The file scripts/study5_analysis.py wrote from the same folders: it is compared
        # instead of the in-process one, and the two are held to each other.
        from_script = json.loads(a.analysis.read_text())
        in_process_same = compare_analysis(from_script, again)["identical"]
        again = from_script
    else:
        in_process_same = None
    again_verdicts = verdicts.build(again, PRIMARY, CONDITION, CONTROL, NO_ENV, MIN_RUNS, None)
    again_verdicts["registered"] = again.get("registered")
    again_verdicts = json.loads(json.dumps(again_verdicts))

    return {
        "note": NOTE,
        "made_at": {
            "commit": _git("rev-parse", "HEAD"),
            "dirty": bool(_git("status", "--porcelain", "--", "src", "rig", "scripts", "uv.lock")),
        },
        "machine": machine(),
        "sealed": {
            "analysis": {
                "path": str(CONFIRM.relative_to(ROOT)),
                "sha256": sha256_bytes(sealed_raw),
                "summarised_at": sealed[NOT_A_RESULT],
            },
            "verdicts": {
                "path": str(VERDICTS.relative_to(ROOT)),
                "sha256": sha256_file(VERDICTS),
                "names_the_analysis": sealed_verdicts["analysis"]["sha256"]
                == sha256_bytes(sealed_raw),
            },
            "seal": {"path": str(SEAL.relative_to(ROOT)), "sha256": sha256_file(SEAL)},
            "registered": {
                "path": str(REGISTERED.relative_to(ROOT)),
                "sha256": sha256_file(REGISTERED),
            },
        },
        "registered_code": registered_hashes(),
        "deposit": {
            "archive": archive,
            "against_the_seal": deposit,
            "sidecars_removed_before_the_analysis": removed,
            "after_removal_matching_as_extracted": after["matching_as_extracted"],
        },
        "analysis_again": {
            "how": "scripts/study5_analysis.py, its own file"
            if a.analysis is not None
            else "study5_analysis.collect and by_condition, in process",
            "jobs": a.jobs,
            "in_process_same_as_the_scripts_file": in_process_same,
        }
        | compare_analysis(sealed, again),
        "verdicts_again": compare_verdicts(sealed_verdicts, again_verdicts),
        "library_estimator": {
            "module": "lacuna.estimators.sa_hom",
            "sources": {p: sha256_file(ROOT / p) for p in LIBRARY_SOURCES},
            "against": f"the sealed {PRIMARY}",
        }
        | compare_library(sealed, lib_est),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--archive", type=Path, help=f"{ASSET}, as downloaded from release {RELEASE}")
    src.add_argument(
        "--runs", type=Path, help="run folders already extracted; nothing in them is removed"
    )
    p.add_argument("--work", type=Path, help="with --archive: an empty folder to extract into")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument(
        "--analysis", type=Path, default=None,
        help="the file scripts/study5_analysis.py wrote from the same folders",
    )  # fmt: skip
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args()
    if a.archive is not None and a.work is None:
        p.error("--archive needs --work")
    out = build(a)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    an, lb = out["analysis_again"], out["library_estimator"]
    print(
        f"deposit: {out['deposit']['against_the_seal']['matching_as_extracted']} of "
        f"{out['deposit']['against_the_seal']['sealed_runs']} folders match the seal as "
        f"extracted, {out['deposit']['against_the_seal']['matching_without_sidecars']} without "
        "sidecars"
    )
    print(
        f"analysis identical: {an['identical']}; "
        f"verdicts identical: {out['verdicts_again']['identical']}"
    )
    for name, row in an["estimates"].items():
        if row["identical"] != row["runs"]:
            print(
                f"  {name:14s} identical {row['identical']}/{row['runs']}  same ends "
                f"{row['same_ends_and_flags']}  covers changed {len(row['covers_changed'])}"
            )
    print(
        f"library {PRIMARY}: same ends and flags on {lb['same_ends_and_flags']} of {lb['runs']}"
        f" -> {a.out}"
    )


if __name__ == "__main__":
    main()
