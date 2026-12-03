#!/usr/bin/env python3
"""The owner's three options on the top of the profile in D183's listing, each carried out
in a scratch clone and measured: bytes, leaves, figures, gates, and the way back.

Post hoc; D239. Not registered, no criterion, written knowing every result, and no verdict
depends on it. Nothing is adopted: the two patches this script holds are files under
`tests/fixtures/repro/profile_peak_option_patches/` and are applied only to clones in a
scratch folder. No script, record or page of D183, D193, D208, D210, D222, D233 or D234 is
edited in this tree; the record pins each by hash and `--check` fails if one moved.

What came before. D222 found D183's listing placing a few tables otherwise than the
library; D233 and D234 found the cause (the listing takes the top of the profile from five
whole counts) and D234 built the five records again in memory with a corrected listing and
laid out three options: A, leave; B, put the walk to the top into the listing and make the
five records again; C, send the tables whose top is outside the five counts to the
library. D234 reasoned about pages, the card and the paper from copies of the cells each
reads, did not build them, did not run option C, and carried every seeded draw from the
files.

What this script does. For each option it makes a clone of one named commit in a scratch
folder and does there what the option says, with the repository's own commands:

- stage `patch`: the option's patch applied to the two scripts (A has none);
- stage `records`: the five records made again by their own scripts, in the order they
  read each other (A too: what this machine gives with nothing changed, which is the
  yardstick the other two are read against);
- stage `surfaces`: every generated surface that a gate then calls stale, made again by
  its own generator (the README's and SIM-FINDINGS' blocks, the card, the floor report,
  the dataset's caveats page, the paper's tables, the availability record).

Each stage is a commit of the clone and is never pushed. The measures are taken between
those commits: files, lines and bytes; leaves of each record against the file and against
option A's remake on the same machine; cells of the card; the paper's sources; which
quick checks and which test files say stale at each stage; and the way back (the patch in
reverse, and a revert of the stage commits, each held to the first tree by hash).

Option C is carried out as far as it is cheap. `library_load` counts, without sending
any, the tables each listing would send to the library in D183's worlds; the record says
which of C's records were made and which were not, and why.

What it does not do. It does not choose. It does not build the PDF, upload a dataset,
make a release holder or run the whole suite. It does not make again the three audits
that pin these records (D233, D234, the dispersion law of D223): it says they go stale.
One machine, one run of each step, shared with other jobs.

    python scripts/profile_peak_options.py --prepare --scratch DIR [--options A,B,C]
    python scripts/profile_peak_options.py --scratch DIR            # measure, write both
    python scripts/profile_peak_options.py --check                  # seconds: pins, patches, page
    python scripts/profile_peak_options.py --check --scratch DIR    # the measures again
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
OUT = FIXTURES / "profile_peak_options.json"
PATCH_DIR = FIXTURES / "profile_peak_option_patches"
PAGE = ROOT / "docs" / "PROFILE-PEAK-OPTIONS.md"
DECISION = "D239"
# The commit every clone starts from: the tip of the eleventh wave's integration.
BASE = "18c2ff904d0b66a0d4ebf1019259460aa3e3732d"
PATCHED = ("scripts/two_list_exact_coverage.py", "scripts/two_list_blocks_mnar.py")
PATCHES = {"A": None, "B": "option_b.patch", "C": "option_c.patch"}
WHAT = {
    "A": "leave every script and record as it is",
    "B": "the walk to the top of the profile put into D183's listing and D210's copy",
    "C": "D183's listing kept, and every table whose profile still rises one whole count "
    "past the best of the five sent to the library",
}
# The five records, in the order they read each other.
RECORDS = {
    "D183": ("scripts/two_list_exact_coverage.py", "two-list-exact-coverage"),
    "D193": ("scripts/two_list_dependence.py", "two-list-dependence"),
    "D210": ("scripts/two_list_blocks_mnar.py", "two-list-blocks-mnar"),
    "D208": ("scripts/two_list_alt_intervals.py", "two-list-alt-intervals"),
    "D222": ("scripts/two_list_alt_dependence.py", "two-list-alt-dependence"),
}
# Generated surfaces: (name, what makes it again, what says it is stale or None).
SURFACES = (
    ("D192's blocks", ["scripts/two_list_exact_surface.py"], ["--check"]),
    ("the card", ["scripts/make_card.py"], None),
    ("the floor report", ["scripts/floor_report.py"], ["--check"]),
    ("the floor by linkage", ["scripts/floor_linkage.py"], ["--check"]),
    ("the dataset's caveats page", ["scripts/dataset_card_caveats.py"], ["--check"]),
    ("the paper's tables", ["scripts/paper_tables.py"], None),
    ("the availability record", ["scripts/availability_owner_execution.py"], ["--check"]),
)
# Quick checks asked at every stage. None of these is made again here.
PROBES = (
    *((f"{k} quick check", [s, "--check", "--quick"]) for k, (s, _) in RECORDS.items()),
    ("D192's blocks", ["scripts/two_list_exact_surface.py", "--check"]),
    ("the floor report", ["scripts/floor_report.py", "--check"]),
    ("the floor by linkage", ["scripts/floor_linkage.py", "--check"]),
    ("the dataset's caveats page", ["scripts/dataset_card_caveats.py", "--check"]),
    ("the availability record", ["scripts/availability_owner_execution.py", "--check"]),
    ("D233's audit, quick", ["scripts/two_list_exact_peak_audit.py", "--check", "--quick"]),
    ("D234's audit, quick", ["scripts/two_list_profile_peak_audit.py", "--check", "--quick"]),
    ("D223's dispersion law, quick", ["scripts/study5_dispersion_law.py", "--check", "--quick"]),
    ("the dataset's dry-run record", ["scripts/dataset_card_dry_run.py", "--check"]),
    ("the dataset tests' profile", ["scripts/dataset_tests_profile_staleness.py"]),
)
# Test files run one at a time at the last stage of each option.
TESTS = (
    "tests/test_two_list_exact_coverage.py",
    "tests/test_two_list_dependence.py",
    "tests/test_two_list_blocks_mnar.py",
    "tests/test_two_list_alt_intervals.py",
    "tests/test_two_list_alt_dependence.py",
    "tests/test_two_list_exact_surface.py",
    "tests/test_two_list_exact_peak_audit.py",
    "tests/test_two_list_profile_peak_audit.py",
    "tests/test_paper_two_list_limits.py",
    "tests/test_published_claims.py",
    "tests/test_framing_surfaces.py",
    "tests/test_dataset_card_caveats.py",
    "tests/test_floor.py",
)
STAGES = ("patch", "records", "surfaces")
PINNED = (
    *(s for s, _ in RECORDS.values()),
    *(f"artifacts/robustness/{r}.json" for _, r in RECORDS.values()),
    "scripts/two_list_exact_surface.py",
    "scripts/two_list_exact_peak_audit.py",
    "scripts/two_list_profile_peak_audit.py",
    "artifacts/robustness/two-list-exact-peak-audit.json",
    "artifacts/robustness/two-list-profile-peak-audit.json",
    "MEASUREMENT_CARD.json",
)
TOL = 2e-6  # the five records' own tolerance for `--check`
SMALL = (12, 30)  # counts at which the patched listings are held to D234's and to each other
SHOWN = 8


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(where: Path, *args: str, check: bool = True, text: bool = True):
    r = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=text)
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} in {where}: {r.stderr}")
    return r.stdout if check else r


# --- the patches ---------------------------------------------------------------------


def patch_facts(root: Path = ROOT) -> dict:
    """Each patch against the two scripts of `root`: does it apply, what it gives, and
    whether the patch in reverse gives the first bytes back. Nothing in `root` is written."""
    out = {}
    for opt, name in PATCHES.items():
        if name is None:
            continue
        text = (PATCH_DIR / name).read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            subprocess.run(["git", "init", "-q", str(t)], check=True)
            before = {}
            for p in PATCHED:
                (t / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / p, t / p)
                before[p] = sha256((t / p).read_bytes())
            applies = git(t, "apply", "--check", str(PATCH_DIR / name), check=False).returncode == 0
            after, back = {}, {}
            if applies:
                git(t, "apply", str(PATCH_DIR / name))
                after = {p: sha256((t / p).read_bytes()) for p in PATCHED}
                git(t, "apply", "-R", str(PATCH_DIR / name))
                back = {p: sha256((t / p).read_bytes()) for p in PATCHED}
        lines = text.decode().splitlines()
        out[opt] = {
            "patch": f"{PATCH_DIR.relative_to(ROOT)}/{name}",
            "patch_sha256": sha256(text),
            "patch_bytes": len(text),
            "lines_added": sum(x.startswith("+") and not x.startswith("+++") for x in lines),
            "lines_removed": sum(x.startswith("-") and not x.startswith("---") for x in lines),
            "applies_to_the_scripts_of_this_tree": applies,
            "before_sha256": before,
            "after_sha256": after,
            "in_reverse_gives_the_first_bytes_back": applies and back == before,
        }
    return out


def _patched_module(opt: str, tmp: Path):
    """`two_list_exact_coverage` as option `opt` leaves it, loaded from a copy in `tmp`."""
    src = tmp / f"tl_{opt}.py"
    work = tmp / opt
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    for p in PATCHED:
        (work / p).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / p, work / p)
    if PATCHES[opt]:
        git(work, "apply", str(PATCH_DIR / PATCHES[opt]))
    shutil.copyfile(work / PATCHED[0], src)
    spec = importlib.util.spec_from_file_location(f"tl_option_{opt}", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _imports():
    for p in (ROOT / "src", ROOT / "scripts"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import numpy as np
    import two_list_exact_coverage as tl
    import two_list_profile_peak_audit as audit

    from lacuna.estimators import loglinear

    return np, tl, audit, loglinear


def listings(counts=SMALL) -> list[dict]:
    """The three listings on every table of a few small counts: B against D234's corrected
    listing, C against B wherever C decides by itself, and the tables C adds to the library's."""
    np, tl, audit, loglinear = _imports()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        b, c = _patched_module("B", Path(tmp)), _patched_module("C", Path(tmp))
        for n in counts:
            look = tl.Lookup(loglinear.CAP_RATIO * n + 3)
            for phi in (1.0, 1.7358):
                tables = b_off = c_off = added = 0
                for m in range(n + 1):
                    _, _, valid, ref = audit.corrected_verdicts(n, m, phi, look)
                    vb = b.verdicts(n, m, phi, look)[3]
                    vc = c.verdicts(n, m, phi, look)[3]
                    v0 = tl.verdicts(n, m, phi, look)[3]
                    tables += int(valid.sum())

                    def full(x, valid=valid):
                        return np.broadcast_to(x, valid.shape)

                    for e in tl.ESTIMATORS:
                        b_off += sum(
                            int((full(ref[e][i]) != full(vb[e][i]))[valid].sum()) for i in range(3)
                        )
                    for e in ("ll_sa_hom", "anchor_g1"):
                        own = valid & ~full(vc[e][2]) & ~full(vb[e][2])
                        c_off += sum(
                            int(((full(vc[e][i]) != full(vb[e][i])) & own).sum()) for i in range(2)
                        )
                    added += int((full(vc["anchor_g1"][2]) & valid).sum()) - int(
                        (full(v0["anchor_g1"][2]) & valid).sum()
                    )
                rows.append(
                    {
                        "n": n,
                        "phi": phi,
                        "tables": tables,
                        "verdicts_where_b_is_not_d234s_corrected_listing": b_off,
                        "verdicts_c_gives_by_itself_that_are_not_bs": c_off,
                        "tables_c_adds_to_the_librarys": added,
                    }
                )
    return rows


def library_load(say=lambda *_: None) -> dict:
    """In the worlds of D183's parts 1 to 3: how many tables each listing sends to the
    library, and how many it leaves undecided under the floor. Nothing is sent."""
    np, tl, _, loglinear = _imports()
    conf = json.loads(tl.CONFIRM.read_text())
    w = tl.study5_world(conf)
    parts: dict[str, dict] = {}
    with tempfile.TemporaryDirectory() as tmp:
        mods = {"A": tl, "B": _patched_module("B", Path(tmp)), "C": _patched_module("C", Path(tmp))}

        def add(part, n, pl, ps, phi, look):
            lp = [
                math.log((1 - pl) * (1 - ps)),
                math.log(pl * (1 - ps)),
                math.log((1 - pl) * ps),
                math.log(pl * ps),
            ]
            agg = parts.setdefault(
                part,
                {"worlds": 0}
                | {
                    k: {"sent": 0, "under_the_floor": 0, "largest_mass_under_the_floor": 0.0}
                    for k in mods
                },
            )
            agg["worlds"] += 1
            under = dict.fromkeys(mods, 0.0)
            for m in range(n + 1):
                p = None
                for k, mod in mods.items():
                    a, b, valid, v = mod.verdicts(n, m, phi, look)
                    if p is None:
                        z = np.where(valid, n - a - b - m, 0)
                        logp = (
                            look.lg[n] - look.lg[a] - look.lg[b] - look.lg[m] - look.lg[z]
                            + z * lp[0] + a * lp[1] + b * lp[2] + m * lp[3]
                        )  # fmt: skip
                        p = np.where(valid, np.exp(logp), 0.0)
                    for e in ("ll_sa_hom", "anchor_g1"):
                        und = np.broadcast_to(v[e][2], valid.shape) & valid
                        big = und & (p >= tl.SLOW_FLOOR)
                        agg[k]["sent"] += int(big.sum())
                        agg[k]["under_the_floor"] += int((und & ~big).sum())
                        if e == "anchor_g1":
                            under[k] += float(p[und & ~big].sum())
            for k in mods:
                agg[k]["largest_mass_under_the_floor"] = max(
                    agg[k]["largest_mass_under_the_floor"], under[k]
                )

        n, pl, ps = w["n"], w["p_logs"], w["p_state"]
        look = tl.Lookup(loglinear.CAP_RATIO * n + 3)
        add("study 5's world, both dispersions", n, pl, ps, 1.0, look)
        add("study 5's world, both dispersions", n, pl, ps, w["phi_median"], look)
        say("  study 5's world")
        look = tl.Lookup(loglinear.CAP_RATIO * w["n_max"] + 3)
        for k in range(w["n_min"], w["n_max"] + 1):
            add("every true count the runs had", k, pl, ps, 1.0, look)
        say("  every count of the runs")
        for k in tl.CURVE_COUNTS:
            add("the curve of other counts", k, pl, ps, 1.0, tl.Lookup(loglinear.CAP_RATIO * k + 3))
        say("  the curve")
        for k in tl.GRID_COUNTS:
            look = tl.Lookup(loglinear.CAP_RATIO * k + 3)
            for a in tl.GRID_P_LOGS:
                for b in tl.GRID_P_STATE:
                    add("the grid", k, a, b, 1.0, look)
        say("  the grid")
    for agg in parts.values():
        for k in mods:
            agg[k]["largest_mass_under_the_floor"] = float(
                f"{agg[k]['largest_mass_under_the_floor']:.1e}"
            )
    total = {k: sum(p[k]["sent"] for p in parts.values()) for k in ("A", "B", "C")}
    return {"slow_floor": tl.SLOW_FLOOR, "parts": parts, "sent_in_all": total}


# --- the scratch clones --------------------------------------------------------------


def _python() -> str:
    return os.environ.get("LACUNA_PYTHON", sys.executable)


def _log(scratch: Path, opt: str, label: str) -> Path:
    return scratch / "logs" / f"{opt}-{re.sub(r'[^A-Za-z0-9]+', '-', label).strip('-')}.log"


def _rc(log: Path) -> int | None:
    if not log.is_file():
        return None
    m = re.findall(r"^rc=(\d+)$", log.read_text(), flags=re.M)
    return int(m[-1]) if m else None


def run(scratch: Path, opt: str, label: str, where: Path, argv: list[str], again=False) -> int:
    """One command in a clone, its output kept; a command with a kept exit code is not run
    again unless asked."""
    log = _log(scratch, opt, label)
    if not again and _rc(log) is not None:
        return _rc(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ | {"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"}
    with log.open("w") as fh:
        r = subprocess.run([_python(), *argv], cwd=where, env=env, stdout=fh, stderr=fh)
        fh.write(f"\nrc={r.returncode}\n")
    return r.returncode


def _commit(clone: Path, tag: str, paths: list[str] | None = None) -> str:
    """The clone's tree kept as a commit under a tag `stage-…`; never pushed."""
    have = git(clone, "rev-parse", "-q", "--verify", f"refs/tags/{tag}", check=False)
    if have.returncode == 0:
        return have.stdout.strip()
    git(clone, "add", *(paths or ["-A"]))
    git(
        clone, "-c", "user.name=scratch", "-c", "user.email=scratch@example.invalid",
        "commit", "-q", "--allow-empty", "--no-verify", "-m", f"scratch: {tag}",
    )  # fmt: skip
    git(clone, "tag", tag)
    return git(clone, "rev-parse", "HEAD").strip()


def _probe_clone(scratch: Path, opt: str, stage: str) -> Path:
    """A clean clone of one stage, where the quick checks and the tests are asked."""
    d = scratch / "probe" / f"{opt}-{stage}"
    if not d.is_dir():
        d.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "-q", "--shared", str(scratch / f"opt{opt}"), str(d)], check=True
        )
        git(d, "checkout", "-q", "--detach", f"stage-{stage}")
    return d


def _probe(scratch: Path, opt: str, stage: str, say) -> None:
    d = _probe_clone(scratch, opt, stage)
    for label, argv in PROBES:
        run(scratch, opt, f"probe {stage} {label}", d, argv)
    say(f"  {opt}: quick checks asked at stage {stage}")


def prepare(scratch: Path, options: list[str], records: dict[str, list[str]], say) -> None:
    """Carry each option out in its clone. Steps with a kept exit code are not run again."""
    scratch.mkdir(parents=True, exist_ok=True)
    for opt in options:
        clone = scratch / f"opt{opt}"
        if not clone.is_dir():
            subprocess.run(["git", "clone", "-q", "--shared", str(ROOT), str(clone)], check=True)
            git(clone, "checkout", "-q", "--detach", BASE)
        tagged = git(clone, "rev-parse", "-q", "--verify", "refs/tags/stage-patch", check=False)
        if tagged.returncode:
            dirty = git(clone, "status", "--porcelain", "--", *PATCHED).strip()
            if PATCHES[opt] and not dirty:
                git(clone, "apply", str(PATCH_DIR / PATCHES[opt]))
            _commit(clone, "stage-patch", list(PATCHED))
        _probe(scratch, opt, "patch", say)
        for key in records.get(opt, []):
            say(f"  {opt}: {key} made again")
            if run(scratch, opt, key, clone, [RECORDS[key][0]]):
                raise SystemExit(f"option {opt}: {key} failed; see {_log(scratch, opt, key)}")
        _commit(clone, "stage-records")
        _probe(scratch, opt, "records", say)
        for label, make, stale in SURFACES:
            if stale is not None:
                if run(scratch, opt, f"surface asked {label}", clone, [make[0], *stale]) == 0:
                    continue
            say(f"  {opt}: {label} made again")
            if run(scratch, opt, f"surface made {label}", clone, make):
                raise SystemExit(f"option {opt}: {label} failed")
        _commit(clone, "stage-surfaces")
        _probe(scratch, opt, "surfaces", say)
        d = _probe_clone(scratch, opt, "surfaces")
        for t in TESTS:
            run(
                scratch,
                opt,
                f"test {t}",
                d,
                ["-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", t],
            )
        say(f"  {opt}: test files run at the last stage")


# --- the measures --------------------------------------------------------------------


def _leaves(d, path=()):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _leaves(v, (*path, str(k)))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            yield from _leaves(v, (*path, str(i)))
    else:
        yield path, d


def _num(v) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def leaf_diff(old: dict, new: dict) -> dict:
    a, b = dict(_leaves(old)), dict(_leaves(new))
    differ = [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    past, moves = 0, []
    parts: dict[str, int] = {}
    for k in differ:
        x, y = a.get(k), b.get(k)
        parts[k[0]] = parts.get(k[0], 0) + 1
        if _num(x) and _num(y):
            if abs(x - y) > TOL:
                past += 1
            moves.append((abs(x - y), "/".join(k), x, y))
        else:
            past += 1
    moves.sort(key=lambda t: (-t[0], t[1]))
    cov = [m for m in moves if m[1].rsplit("/", 1)[-1] == "coverage" and m[0] > TOL]
    return {
        "leaves": len(set(a) | set(b)),
        "differ": len(differ),
        "differ_past_the_tolerance": past,
        "by_part": dict(sorted(parts.items())),
        "coverage_leaves_past_the_tolerance": len(cov),
        "of_which_rise": sum(m[3] > m[2] for m in cov),
        "largest": [
            {"leaf": m[1], "before": m[2], "after": m[3]} for m in moves[:SHOWN] if m[0] > 0
        ],
    }


def _show(clone: Path, rev: str, path: str) -> bytes | None:
    r = git(clone, "show", f"{rev}:{path}", check=False, text=False)
    return r.stdout if r.returncode == 0 else None


def file_diff(clone: Path, a: str, b: str) -> dict:
    """Files, lines and bytes between two commits of a clone."""
    files = {}
    for line in git(clone, "diff", "--numstat", a, b).splitlines():
        add, rem, path = line.split("\t")
        x, y = _show(clone, a, path), _show(clone, b, path)
        files[path] = {
            "lines_added": int(add),
            "lines_removed": int(rem),
            "bytes_before": None if x is None else len(x),
            "bytes_after": None if y is None else len(y),
            "sha256_after": None if y is None else sha256(y),
        }
    return {
        "files": len(files),
        "lines_added": sum(f["lines_added"] for f in files.values()),
        "lines_removed": sum(f["lines_removed"] for f in files.values()),
        "by_file": files,
    }


def _tests(scratch: Path, opt: str) -> dict:
    out = {}
    for t in TESTS:
        log = _log(scratch, opt, f"test {t}")
        rc = _rc(log)
        if rc is None:
            out[t] = {"run": False}
            continue
        text = log.read_text()
        failed = sorted(set(re.findall(r"^FAILED (\S+)", text, flags=re.M)))
        tail = re.findall(r"^(?:=+ )?((?:\d+ \w+(?:, )?)+) in [\d.]+s", text, flags=re.M)
        counts = dict.fromkeys(("passed", "failed", "skipped", "error"), 0)
        if tail:
            for n, word in re.findall(r"(\d+) (\w+)", tail[-1]):
                counts[word.rstrip("s") if word != "passed" else word] = int(n)
        # `-x`: the file stops at its first failure
        out[t] = {"run": True, "exit": rc, "first_failure": failed[0] if failed else None}
        out[t] |= {"passed_before_it_stopped": counts["passed"]}
    return out


def _way_back(clone: Path) -> dict:
    """The stage commits reverted, newest first, in a branch of the clone: is the tree the
    first tree again?"""
    base_tree = git(clone, "rev-parse", f"{BASE}^{{tree}}").strip()
    if git(clone, "rev-parse", "-q", "--verify", "refs/tags/way-back", check=False).returncode:
        git(clone, "checkout", "-q", "--detach", "stage-surfaces")
        for tag in reversed(STAGES):
            git(
                clone, "-c", "user.name=scratch", "-c", "user.email=scratch@example.invalid",
                "revert", "--no-edit", "--allow-empty", f"stage-{tag}",
            )  # fmt: skip
        git(clone, "tag", "way-back")
        git(clone, "checkout", "-q", "--detach", "stage-surfaces")
    tree = git(clone, "rev-parse", "way-back^{tree}").strip()
    return {
        "commits_reverted": len(STAGES),
        "tree_after_the_reverts_is_the_first_tree": tree == base_tree,
        "first_tree": base_tree,
    }


def measure_option(scratch: Path, opt: str, made: list[str]) -> dict:
    clone = scratch / f"opt{opt}"
    out: dict = {"what": WHAT[opt], "records_made_again": made}
    out["records_not_made_again"] = [k for k in RECORDS if k not in made]
    out["stages"] = {}
    prev = BASE
    for stage in STAGES:
        tag = f"stage-{stage}"
        out["stages"][stage] = {
            "since_the_stage_before": file_diff(clone, prev, tag),
            "quick_checks_that_say_stale": sorted(
                label
                for label, _ in PROBES
                if _rc(_log(scratch, opt, f"probe {stage} {label}")) not in (0, None)
            ),
            "quick_checks_not_asked": sorted(
                label
                for label, _ in PROBES
                if _rc(_log(scratch, opt, f"probe {stage} {label}")) is None
            ),
        }
        prev = tag
    out["in_all"] = file_diff(clone, BASE, "stage-surfaces")
    out["surfaces_made_again"] = [
        label
        for label, _, _ in SURFACES
        if _rc(_log(scratch, opt, f"surface made {label}")) is not None
    ]
    out["records"] = {}
    for key, (_, name) in RECORDS.items():
        path = f"artifacts/robustness/{name}.json"
        on_file = json.loads(_show(clone, BASE, path))
        new = json.loads(_show(clone, "stage-records", path))
        blk = {"against_the_file": leaf_diff(on_file, new)}
        a_clone = scratch / "optA"
        if opt != "A" and key in made and (a_clone / ".git").exists():
            a_new = _show(a_clone, "stage-records", path)
            if a_new is not None:
                blk["against_option_a_made_on_this_machine"] = leaf_diff(json.loads(a_new), new)
        out["records"][key] = blk
    card = "MEASUREMENT_CARD.json"
    out["card"] = leaf_diff(
        json.loads(_show(clone, BASE, card)), json.loads(_show(clone, "stage-surfaces", card))
    )
    out["card"]["every_leaf_that_differs"] = out["card"].pop("largest")
    changed = out["in_all"]["by_file"]
    out["paper_sources_that_differ"] = sorted(p for p in changed if p.startswith("paper/"))
    out["files_of_the_dataset_build_that_differ"] = sorted(
        p for p in changed if p in ("docs/DATASET-CAVEATS.md",)
    )
    out["tests_at_the_last_stage"] = _tests(scratch, opt)
    out["way_back"] = _way_back(clone)
    return out


def b_against_c(scratch: Path) -> dict | None:
    """Wherever both made a record: is C's the file B's is, and if not, in which leaves?"""
    b, c = scratch / "optB", scratch / "optC"
    if not ((b / ".git").exists() and (c / ".git").exists()):
        return None
    out = {}
    for key, (_, name) in RECORDS.items():
        path = f"artifacts/robustness/{name}.json"
        x, y = _show(b, "stage-records", path), _show(c, "stage-records", path)
        base = _show(c, BASE, path)
        if y == base and x != base:
            continue  # C did not make this one again
        d = leaf_diff(json.loads(x), json.loads(y))
        names = sorted({leaf["leaf"].rsplit("/", 1)[-1] for leaf in d["largest"]})
        out[key] = {
            "byte_for_byte_the_same": x == y,
            "leaves_that_differ": d["differ"],
            "leaves_that_differ_past_the_tolerance": d["differ_past_the_tolerance"],
            "names_of_the_leaves_shown": names,
            "largest": d["largest"],
        }
    return out


def build(scratch: Path, made: dict[str, list[str]], say=lambda *_: None) -> dict:
    out = {
        "note": (
            f"Post hoc ({DECISION}): not registered, no criterion, no verdict depends on it. "
            "The three options D234 laid out for the top of the profile in D183's listing, "
            "each carried out in a scratch clone and measured. The patches are files and "
            "are applied to no script of this tree; no record or page is edited; nothing "
            "is adopted."
        ),
        "base_commit": BASE,
        "tolerance": TOL,
        "pinned": {p: sha256((ROOT / p).read_bytes()) for p in PINNED},
        "patches": patch_facts(),
    }
    say("the listings at small counts")
    out["listings"] = listings()
    say("the tables each listing would send to the library")
    out["library_load"] = library_load(say)
    out["options"] = {}
    for opt in PATCHES:
        if (scratch / f"opt{opt}" / ".git").exists():
            say(f"option {opt}")
            out["options"][opt] = measure_option(scratch, opt, made.get(opt, []))
    out["b_against_c"] = b_against_c(scratch)
    return out


def made_in(scratch: Path) -> dict[str, list[str]]:
    """Which records each option's clone made again, by the kept exit codes."""
    return {
        opt: [k for k in RECORDS if _rc(_log(scratch, opt, k)) == 0]
        for opt in PATCHES
        if (scratch / f"opt{opt}").is_dir()
    }


# --- the page ------------------------------------------------------------------------


def _g(x) -> str:
    if x is None:
        return "none"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, float):
        return f"{x:.6g}"
    return str(x)


def _list(xs) -> str:
    return ", ".join(f"`{x}`" if "/" in str(x) or "." in str(x) else str(x) for x in xs) or "none"


def page(d: dict) -> str:
    o = d["options"]
    L = [
        "# The three options on the top of the profile in D183's listing, carried out in scratch",
        "",
        f"Generated by `scripts/profile_peak_options.py` from `{OUT.relative_to(ROOT)}`; not "
        f"typed. Post hoc ({DECISION}): not registered, no criterion, written knowing every "
        "result, and no verdict depends on it. Written by an AI assistant; the owner has not "
        "read it. The patches below are files; they are applied to no script of this tree. "
        "No record, script or page of D183, D193, D208, D210, D222, D233 or D234 was edited. "
        "Nothing is adopted.",
        "",
        "## What was asked",
        "",
        "D234 (`docs/TWO-LIST-PROFILE-PEAK-AUDIT.md`) found why D183's listing places a few "
        "tables otherwise than the library and laid out three options: A, leave; B, put a "
        "walk to the top of the profile into the listing and make the five records again; "
        "C, send the tables whose top is outside the five counts to the library. It built "
        "the records in memory, reasoned about the pages, the card and the paper from "
        "copies of the cells they read, and did not run C. Here each option is carried out "
        f"in a clone of `{d['base_commit'][:7]}` in a scratch folder, by the repository's own "
        "commands, and what it changes is counted from the clone's commits.",
        "",
        "## 1. The patches",
        "",
        "| option | patch | bytes | lines added | lines removed | applies to this tree's "
        "two scripts | the patch in reverse gives the first bytes back |",
        "|---|---|---|---|---|---|---|",
    ]
    for opt, p in d["patches"].items():
        L.append(
            f"| {opt} | `{p['patch']}` | {p['patch_bytes']} | {p['lines_added']} | "
            f"{p['lines_removed']} | {_g(p['applies_to_the_scripts_of_this_tree'])} | "
            f"{_g(p['in_reverse_gives_the_first_bytes_back'])} |"
        )
    L += [
        "",
        "Option A has no patch. Both patches touch the same two files, "
        + _list(PATCHED)
        + ", and nothing else. B adds a loop after the five counts; C adds one test of "
        "whether the profile still rises and one term to the line that says which tables "
        "are the library's.",
        "",
        "## 2. The three listings on every table of two small counts",
        "",
        "| true count | `phi` | tables | verdicts where B is not D234's corrected listing | "
        "verdicts C gives by itself that are not B's | tables C adds to the library's |",
        "|---|---|---|---|---|---|",
    ]
    for r in d["listings"]:
        L.append(
            f"| {r['n']} | {_g(r['phi'])} | {r['tables']} | "
            f"{r['verdicts_where_b_is_not_d234s_corrected_listing']} | "
            f"{r['verdicts_c_gives_by_itself_that_are_not_bs']} | "
            f"{r['tables_c_adds_to_the_librarys']} |"
        )
    L += [
        "",
        "B's patch is the listing D234 audited, as source. C's last column is the count "
        "D234's part 1 gives for tops outside the five counts.",
        "",
        "## 3. What option C asks of the library",
        "",
        "Counted, not sent: in the worlds of D183's parts 1 to 3, the tables each listing "
        "hands to the library (a verdict per estimator), and the tables it leaves undecided "
        "because their probability is under D183's floor of "
        f"{_g(d['library_load']['slow_floor'])}. "
        "A table under the floor is counted in neither `coverage` nor the two sides; its "
        "mass goes to `undecided_mass`.",
        "",
        "| part of D183 | worlds | sent, A | sent, B | sent, C | under the floor, A | under "
        "the floor, B | under the floor, C | largest mass under the floor in one world, C |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, p in d["library_load"]["parts"].items():
        L.append(
            f"| {name} | {p['worlds']} | {p['A']['sent']} | {p['B']['sent']} | {p['C']['sent']} | "
            f"{p['A']['under_the_floor']} | {p['B']['under_the_floor']} | "
            f"{p['C']['under_the_floor']} | {_g(p['C']['largest_mass_under_the_floor'])} |"
        )
    t = d["library_load"]["sent_in_all"]
    L += [
        "",
        f"In all: A sends {t['A']}, B sends {t['B']}, C sends {t['C']}. Each is a call of "
        "the library's own search on one table. D210's copy of the listing has no floor: "
        "under C it would send every table it adds.",
        "",
    ]
    for opt, x in o.items():
        L += [f"## Option {opt}: {x['what']}", ""]
        L.append(
            f"Records made again in the clone: {_list(x['records_made_again'])}. "
            f"Not made again: {_list(x['records_not_made_again'])}."
        )
        L += [
            "",
            "| stage | files that differ from the stage before | lines added | lines removed "
            "| quick checks that say stale at this stage |",
            "|---|---|---|---|---|",
        ]
        for stage, s in x["stages"].items():
            f = s["since_the_stage_before"]
            L.append(
                f"| {stage} | {f['files']} | {f['lines_added']} | {f['lines_removed']} | "
                f"{'; '.join(s['quick_checks_that_say_stale']) or 'none'} |"
            )
        if any(s["quick_checks_not_asked"] for s in x["stages"].values()):
            L += ["", "Not asked: " + "; ".join(
                f"at {stage}, {', '.join(s['quick_checks_not_asked'])}"
                for stage, s in x["stages"].items() if s["quick_checks_not_asked"]
            ) + "."]  # fmt: skip
        L += [
            "",
            f"Surfaces made again: {'; '.join(x['surfaces_made_again']) or 'none'}.",
            "",
            f"Every file that differs from `{d['base_commit'][:7]}` after the last stage "
            f"({x['in_all']['files']} files, {x['in_all']['lines_added']} lines added, "
            f"{x['in_all']['lines_removed']} removed):",
            "",
        ]
        if x["in_all"]["by_file"]:
            L += ["| file | lines added | lines removed | bytes before | bytes after |",
                  "|---|---|---|---|---|"]  # fmt: skip
            for path, f in x["in_all"]["by_file"].items():
                L.append(
                    f"| `{path}` | {f['lines_added']} | {f['lines_removed']} | "
                    f"{_g(f['bytes_before'])} | {_g(f['bytes_after'])} |"
                )
        else:
            L.append("None: every file is byte for byte what it was.")
        L += [
            "",
            "Leaves of each record, made again, against the file; and, for B and C, against "
            "option A's remake on the same machine, which takes out what the machine alone "
            f"moves. The tolerance is the records' own, {_g(d['tolerance'])}.",
            "",
            "| record | leaves | differ from the file | past the tolerance | coverage leaves "
            "past it | of which rise | differ from A's remake | past the tolerance |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for key, r in x["records"].items():
            f, a = r["against_the_file"], r.get("against_option_a_made_on_this_machine")
            L.append(
                f"| {key} | {f['leaves']} | {f['differ']} | {f['differ_past_the_tolerance']} | "
                f"{f['coverage_leaves_past_the_tolerance']} | {f['of_which_rise']} | "
                f"{a['differ'] if a else 'not asked'} | "
                f"{a['differ_past_the_tolerance'] if a else 'not asked'} |"
            )
        L.append("")
        for key, r in x["records"].items():
            f = r["against_the_file"]
            if f["differ"]:
                parts = ", ".join(f"`{k}` {v}" for k, v in f["by_part"].items())
                L.append(f"- {key}: leaves that differ from the file, by part: {parts}.")
        c = x["card"]
        L += ["", f"`MEASUREMENT_CARD.json`: {c['differ']} of {c['leaves']} leaves differ."]
        for leaf in c["every_leaf_that_differs"]:
            L.append(f"- `{leaf['leaf']}`: {_g(leaf['before'])} to {_g(leaf['after'])}")
        L += [
            "",
            "Sources of the paper that differ (`paper/`): "
            f"{_list(x['paper_sources_that_differ'])}. "
            f"Files of the dataset's build that differ: "
            f"{_list(x['files_of_the_dataset_build_that_differ'])}.",
            "",
            "Test files, each run alone at the last stage and stopped at its first failure:",
            "",
            "| file | exit | first failure |",
            "|---|---|---|",
        ]
        for t_, r in x["tests_at_the_last_stage"].items():
            if r["run"]:
                first = f"`{r['first_failure']}`" if r["first_failure"] else "none"
                L.append(f"| `{t_}` | {r['exit']} | {first} |")
            else:
                L.append(f"| `{t_}` | not run | not run |")
        w = x["way_back"]
        L += [
            "",
            f"The way back: the {w['commits_reverted']} stage commits reverted, newest first. "
            f"The tree after the reverts is the first tree, by hash: "
            f"{_g(w['tree_after_the_reverts_is_the_first_tree'])}.",
            "",
        ]
    bc = d.get("b_against_c")
    L += ["## B against C", ""]
    if not bc:
        L.append("Not compared: one of the two clones made no record.")
    else:
        L += [
            "Wherever both clones made a record:",
            "",
            "| record | byte for byte the same | leaves that differ | past the tolerance | "
            "names of the leaves shown |",
            "|---|---|---|---|---|",
        ]
        for key, r in bc.items():
            L.append(
                f"| {key} | {_g(r['byte_for_byte_the_same'])} | {r['leaves_that_differ']} | "
                f"{r['leaves_that_differ_past_the_tolerance']} | "
                f"{_list(r['names_of_the_leaves_shown'])} |"
            )
    L += [
        "",
        "## What this does not show",
        "",
        "- Which option is right. The owner chooses; this page counts.",
        "- That the library's interval is the right one, or that the corrected listing is "
        "the library on every table: D234's page says what holds that and what does not.",
        "- Anything about a run, episode or log. Every figure is of the model's worlds the "
        "five records list.",
        "- The PDF. The paper's sources are compared; the paper was not built. A paper "
        "whose sources do not differ is the same paper only as far as its build reads "
        "nothing else.",
        "- The published dataset, a release holder, the hosted runs or the whole suite. "
        "None was made, uploaded or run. A revert of commits takes back a tree and not an "
        "upload: the dataset's caveats page ships in the dataset, and where it differs an "
        "upload made from that tree would have to be made again after a revert.",
        "- The three audits that pin these records (D233, D234, D223's dispersion law) "
        "were not made again in any clone. Where the table says they are stale, making "
        "them again is part of the option's cost and is not counted here.",
        "- A record not made again in a clone says nothing about that option; it is "
        "listed as not made.",
        "- One machine, one run of each step, shared with other jobs. Seeded draws that "
        "use the library can differ between machines within the slack each record states; "
        "the columns against option A's remake are there for that.",
        "",
    ]
    return "\n".join(L)


PARTIAL = ROOT / "tests/fixtures/repro/profile_peak_options_partial.json"


def partial(scratch: Path) -> dict:
    """What the clones hold when the run was stopped before its end: the patches, the
    listings at the small counts, the quick checks at the first stage, and each record
    whose remake finished (a kept exit code of zero), against the file and against
    option A's remake. No surface, card, paper or test file was reached; none is given."""
    out = {
        "decision": DECISION,
        "base_commit": BASE,
        "complete": False,
        "stopped": "before any option had all five records; no surface was made again, no "
        "test file was run, option C made no record and its load on the library was not "
        "counted",
        "tolerance": TOL,
        "pinned": {q: sha256((ROOT / q).read_bytes()) for q in PINNED},
        "patches": patch_facts(),
        "listings": listings(),
        "options": {},
    }
    made = {}
    for opt in PATCHES:
        clone = scratch / f"opt{opt}"
        checks = {}
        for label, _ in PROBES:
            rc = _rc(_log(scratch, opt, f"probe patch {label}"))
            checks[label] = "not asked" if rc is None else ("ok" if rc == 0 else f"exit {rc}")
        recs = {}
        for key, (_script, stem) in RECORDS.items():
            if _rc(_log(scratch, opt, key)) != 0:
                recs[key] = {"made_again": False}
                continue
            path = f"artifacts/robustness/{stem}.json"
            new_bytes = (clone / path).read_bytes()
            old_bytes = (ROOT / path).read_bytes()
            made[opt, key] = json.loads(new_bytes)
            r = {
                "made_again": True,
                "byte_for_byte_the_file": new_bytes == old_bytes,
                "against_the_file": leaf_diff(json.loads(old_bytes), made[opt, key]),
            }
            if opt != "A" and ("A", key) in made:
                r["against_option_a_made_on_this_machine"] = leaf_diff(
                    made["A", key], made[opt, key]
                )
            recs[key] = r
        out["options"][opt] = {
            "what": WHAT[opt],
            "quick_checks_with_the_patch_and_no_record_made_again": checks,
            "records": recs,
        }
    return out


# --- checks and the command line -----------------------------------------------------


def cheap_check(d: dict) -> list[str]:
    """Seconds: nothing this is about moved, the patches still apply and come back, the
    page is the record's, and the listings at the small counts are what the record says."""
    problems = [
        f"{p} changed since the record was written"
        for p, h in d["pinned"].items()
        if sha256((ROOT / p).read_bytes()) != h
    ]
    if patch_facts() != d["patches"]:
        problems.append("the patches are not what the record says of them")
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the record's page")
    if listings() != d["listings"]:
        problems.append("the listings at the small counts are not the record's")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--scratch", type=Path, help="the folder of the clones")
    ap.add_argument("--prepare", action="store_true", help="carry the options out in clones")
    ap.add_argument("--options", default="A,B,C")
    ap.add_argument(
        "--records-c",
        default="",
        help="with --prepare: the records option C makes again (comma-separated; default none)",
    )
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 on a difference")
    ap.add_argument("--partial", action="store_true", help="write what a stopped run holds")
    ap.add_argument("--page", action="store_true", help="write the page from the record")
    a = ap.parse_args()

    def say(s):
        print(s, file=sys.stderr, flush=True)

    if a.partial:
        if not a.scratch:
            ap.error("--partial needs --scratch")
        d = json.loads(json.dumps(partial(a.scratch.resolve())))
        PARTIAL.write_text(json.dumps(d, indent=1) + "\n")
        print(f"wrote {PARTIAL.relative_to(ROOT)}")
        return 0
    if a.page:
        PAGE.write_text(page(json.loads(OUT.read_text())))
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    if a.prepare:
        if not a.scratch:
            ap.error("--prepare needs --scratch")
        records = {"A": list(RECORDS), "B": list(RECORDS)}
        records["C"] = [k for k in a.records_c.split(",") if k]
        prepare(a.scratch.resolve(), a.options.split(","), records, say)
        return 0
    if a.check and not a.scratch:
        problems = cheap_check(json.loads(OUT.read_text()))
        for p in problems:
            print(p, file=sys.stderr)
        said = "STALE" if problems else "ok"
        print("profile-peak options (pins, patches, page, small counts):", said)
        return 1 if problems else 0
    if not a.scratch:
        ap.error("give --scratch, or --check, or --page")
    scratch = a.scratch.resolve()
    d = json.loads(json.dumps(build(scratch, made_in(scratch), say)))
    if a.check:
        on_file = json.loads(OUT.read_text())
        problems = cheap_check(on_file)
        problems += [f"`{k}` is not what the clones give" for k in d if d[k] != on_file.get(k)]
        for p in problems:
            print(p, file=sys.stderr)
        print(
            "profile-peak options:", "STALE" if problems else "the record is what the clones give"
        )
        return 1 if problems else 0
    OUT.write_text(json.dumps(d, indent=1) + "\n")
    PAGE.write_text(page(d))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
