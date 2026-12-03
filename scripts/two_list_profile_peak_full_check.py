#!/usr/bin/env python3
"""D234's whole check run as one command, recorded; and D233 held to what it rebuilt.

Post hoc; D252. Not registered, no criterion, written knowing every result, and no verdict
depends on it. Nothing registered, sealed or frozen is edited, and neither is any record,
script or page this is about. Nothing is adopted; the choice stays the owner's.

Why. D234's record (`artifacts/robustness/two-list-profile-peak-audit.json`) was assembled
from parts with `--reuse`, and its entry and D237 both say that the whole check,
`make two-list-profile-peak-audit-check`, had not been run as one command. The wave-11
verifier listed it as not run. A first run, in the twelfth wave, had not ended when its
branch was written and its folder was gone before it could be recorded (D247); what it
left is one file, `two_list_profile_peak_d233_vs_rebuilt_d183.json`. This script records
one run that ended, at the thirteenth wave's base, and what it left behind.

What `--record` does. It is given the folder the run wrote its five rebuilt records to and
the two files the run's output went to, and writes
`tests/fixtures/repro/two_list_profile_peak_full_check.json` and
`docs/TWO-LIST-PROFILE-PEAK-FULL-CHECK.md`:
1. `run`: the commit, the command, its exit status and last line, the processor time
   `/usr/bin/time -v` printed, the interpreter and numpy.
2. `pinned`: the hash of every file the run read (the audit's script, record and page,
   every file the audit pins, D233's record).
3. `rebuilt`: each of the five records the run built with the corrected listing: its hash,
   and whether comparing it with the file again, leaf by leaf, gives the block D234's
   record holds for it.
4. `d233_against_d234`: D233 (`artifacts/robustness/two-list-exact-peak-audit.json`) and
   D234 were written apart. Every figure D233 gives for a world D183 lists is held to the
   D183 this run rebuilt, and D233's count of tables that move at each true count to
   D234's where both give one.
5. `consequences` and `options`: copied from D234's record, which the run held; no figure
   here is typed.
6. `earlier_run`: the part the twelfth wave's run left, held to this run: whether the D183
   it rebuilt is the same bytes, and whether its figures are this run's.

It also writes `two_list_profile_peak_full_check_rebuilt_leaves.json`: for each rebuilt
record, every leaf that is not the leaf of the record on file, with both values. The
rebuilt records are not in the tree (they would be read as records); the file on record
and these leaves give each of them back, byte for byte, and its hash says so.

What `--check` does. It runs nothing of the audit again. It holds the page to the record,
says which pinned files have moved since the run (`current` or `of an earlier tree`), and,
where no pinned file has moved, makes each rebuilt record again from the file on record
and the leaves, holds its hash, and does 3, 4 and 6 whole from them. With `--scratch DIR`
it reads the rebuilt records from that folder instead.
A record of an earlier tree is not a failure unless `--require-current` is given: the run
is a fact about its commit, and the page says which.

    PYTHONPATH=src uv run python scripts/two_list_profile_peak_full_check.py --check
    PYTHONPATH=src uv run python scripts/two_list_profile_peak_full_check.py --check --scratch DIR
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

OUT = ROOT / "tests" / "fixtures" / "repro" / "two_list_profile_peak_full_check.json"
PAGE = ROOT / "docs" / "TWO-LIST-PROFILE-PEAK-FULL-CHECK.md"
PARTIAL = OUT.with_name("two_list_profile_peak_d233_vs_rebuilt_d183.json")
LEAVES_REL = "tests/fixtures/repro/two_list_profile_peak_full_check_rebuilt_leaves.json"
LEAVES = ROOT / LEAVES_REL
AUDIT = "artifacts/robustness/two-list-profile-peak-audit.json"  # D234
AUDIT_SCRIPT = "scripts/two_list_profile_peak_audit.py"
AUDIT_PAGE = "docs/TWO-LIST-PROFILE-PEAK-AUDIT.md"
D233 = "artifacts/robustness/two-list-exact-peak-audit.json"
D183 = "artifacts/robustness/two-list-exact-coverage.json"
DECISION = "D252"
TARGET = "two-list-profile-peak-audit-check"
PARTIAL_DECISION = "D247"  # where the integration says why that run could not be recorded
KEYS = ("D183", "D193", "D208", "D210", "D222")
INTERVALS = ("ll_sa_hom", "anchor_g1")
PARTS = ("coverage", "ends_below_the_true_count", "starts_above_the_true_count")
TOL = 2e-06  # the records' own tolerance for `--check` (D234's `check_tolerance`)
LAST_LINE = "two-list profile peak audit: the artifact and the page are what the script gives"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(rel: str | Path) -> dict:
    return json.loads((ROOT / rel).read_text())


def pinned(audit: dict) -> dict:
    files = sorted({AUDIT, AUDIT_SCRIPT, AUDIT_PAGE, D233, *audit["pinned"]})
    return {p: sha256(ROOT / p) for p in files}


def moved_since(record: dict) -> list[str]:
    """The pinned files that are not, now, what the run read."""
    return sorted(
        p for p, h in record["pinned"].items() if not (ROOT / p).is_file() or sha256(ROOT / p) != h
    )


# --- the run -----------------------------------------------------------------------


def parse_time(text: str) -> dict:
    """What `/usr/bin/time -v` printed after the command's own lines."""

    def grab(label: str) -> str:
        m = re.search(rf"^\s*{re.escape(label)}: (.+)$", text, re.M)
        if m is None:
            raise SystemExit(f"no line `{label}` in the run's error output")
        return m.group(1).strip()

    return {
        "user_seconds": float(grab("User time (seconds)")),
        "system_seconds": float(grab("System time (seconds)")),
        "share_of_one_processor": grab("Percent of CPU this job got"),
        "largest_resident_set_kb": int(grab("Maximum resident set size (kbytes)")),
        "exit_status_time_saw": int(grab("Exit status")),
    }


def run_part(a) -> dict:
    out, err = a.stdout.read_text(), a.stderr.read_text()
    m = re.search(r"^rc=(\d+)$", out, re.M)
    if m is None:
        raise SystemExit("the run's output has no `rc=` line: it did not end")
    lines = [ln for ln in out.splitlines() if ln and not ln.startswith("rc=")]
    ended = lines.pop() if lines and re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:]+Z", lines[-1]) else None
    ended = a.ended or ended
    progress = err.split("\tCommand being timed", 1)[0].splitlines()
    import numpy

    lock = (ROOT / "uv.lock").read_text()
    return {
        "commit": a.commit,
        "tree_was_clean_at_the_start": a.clean,
        "make_target": TARGET,
        "command": (
            f"PYTHONPATH=src python {AUDIT_SCRIPT} --check --scratch DIR, with "
            "OMP_NUM_THREADS, OPENBLAS_NUM_THREADS and MKL_NUM_THREADS at 1"
        ),
        "why_not_through_make": (
            "the target is `PYTHONPATH=src uv run python` of the same script with the same "
            "arguments; `uv run` would have made an environment in a folder shared with "
            "other jobs, so an interpreter already on the machine ran the script. No "
            "`--reuse`: every part was computed in the one process."
        ),
        "processes": 1,
        "exit_status": int(m.group(1)),
        "last_line": lines[-1] if lines else None,
        "passed": int(m.group(1)) == 0 and bool(lines) and lines[-1] == LAST_LINE,
        "started_utc": a.started,
        "ended_utc": ended,
        "output_sha256": sha256(a.stdout),
        "error_output_sha256": sha256(a.stderr),
        "processor": parse_time(err),
        "lines_of_progress": len(progress),
        "records_the_run_said_it_built": [
            ln.split(":", 1)[0]
            for ln in progress
            if ln.endswith("built again with the corrected listing")
        ],
        "python": sys.version.split()[0],
        "numpy": numpy.__version__,
        "numpy_is_a_version_uv_lock_names": f'name = "numpy"\nversion = "{numpy.__version__}"'
        in lock,
        "machine": (
            "one machine shared with the jobs of many other branches of the same wave; one run"
        ),
    }


# --- the rebuilt records -----------------------------------------------------------


def rebuilt_part(scratch: Path, audit: dict) -> dict:
    import two_list_profile_peak_audit as pa

    out = {}
    for key in KEYS:
        path = scratch / f"{key}.json"
        new = json.loads(path.read_text())
        block = pa.compare(pa._on_file(key), new)
        held = {k: v for k, v in audit["what_if"][key].items() if k in block}
        out[key] = {
            "sha256": sha256(path),
            "bytes": path.stat().st_size,
            "compared_again_it_gives_the_audits_block": json.loads(json.dumps(block)) == held,
        }
    return out


def _flat(d, path=()):
    """(path, value) for every leaf; an empty dict or list is a leaf."""
    if isinstance(d, dict) and d:
        for k, v in d.items():
            yield from _flat(v, (*path, k))
    elif isinstance(d, list) and d:
        for i, v in enumerate(d):
            yield from _flat(v, (*path, i))
    else:
        yield path, d


def _same(a, b) -> bool:
    return type(a) is type(b) and a == b


def leaves_part(scratch: Path) -> dict:
    """Every leaf of a rebuilt record that is not the leaf of the record on file."""
    import two_list_profile_peak_audit as pa

    out = {}
    for key in KEYS:
        path = scratch / f"{key}.json"
        on, new = dict(_flat(pa._on_file(key))), dict(_flat(json.loads(path.read_text())))
        out[key] = {
            "record_on_file": str(pa.RECORDS[key][1].OUT.relative_to(ROOT)),
            "record_on_file_sha256": sha256(pa.RECORDS[key][1].OUT),
            "rebuilt_sha256": sha256(path),
            "leaves_on_file": len(on),
            "leaves_only_on_file": [list(p) for p in on if p not in new],
            "leaves_only_rebuilt": [[list(p), v] for p, v in new.items() if p not in on],
            "leaves_that_differ": [
                [list(p), v, new[p]] for p, v in on.items() if p in new and not _same(v, new[p])
            ],
        }
    return {
        "note": (
            f"Post hoc ({DECISION}). Not records: the leaves by which each record that one run "
            "of D234's whole check rebuilt with the corrected listing differs from the "
            "record on file, as [path, on file, rebuilt]; and, where the rebuilt record has "
            "a list empty that the file has filled, the list as [path, []] and the paths of "
            "the file's leaves under it. The record on file with these "
            "put in, written as the run wrote it, has the hash given. Nothing is "
            "adopted; no record is replaced."
        ),
        "records": out,
    }


def from_leaves(leaves: dict, to: Path) -> list[str]:
    """Write each rebuilt record to `to` from the file on record and the leaves.

    Returns the records it could not give back byte for byte.
    """
    import two_list_profile_peak_audit as pa

    bad = []
    for key in KEYS:
        r = leaves["records"][key]
        d = json.loads(json.dumps(pa._on_file(key)))
        # A list or table the rebuilt record has empty is one leaf there and several on
        # file: put in whole, it takes the file's leaves under it away. Any other change
        # of shape is not a matter of leaves, and the hash below says so.
        emptied = [path for path, v in r["leaves_only_rebuilt"] if v in ([], {})]
        if len(emptied) != len(r["leaves_only_rebuilt"]) or any(
            not any(gone[: len(path)] == path for path in emptied)
            for gone in r["leaves_only_on_file"]
        ):
            bad.append(key)
            continue
        puts = [(path, v) for path, v in r["leaves_only_rebuilt"]]
        puts += [(path, new) for path, _, new in r["leaves_that_differ"]]
        for path, new in puts:
            at = d
            for k in path[:-1]:
                at = at[k]
            at[path[-1]] = new
        out = to / f"{key}.json"
        out.write_text(json.dumps(d, indent=1) + "\n")
        if sha256(out) != r["rebuilt_sha256"]:
            bad.append(key)
    return bad


def earlier_part(d233: dict, scratch: Path) -> dict | None:
    """The part an earlier run that did not end left on file, held to this run."""
    if not PARTIAL.is_file():
        return None
    part = json.loads(PARTIAL.read_text())
    new = scratch / "D183.json"
    return {
        "file": str(PARTIAL.relative_to(ROOT)),
        "why_it_was_not_recorded": PARTIAL_DECISION,
        "its_rebuilt_d183_sha256": part["rebuilt_d183_sha256"],
        "the_same_bytes_as_this_runs": part["rebuilt_d183_sha256"] == sha256(new),
        "files_it_pinned_that_are_not_this_trees": sorted(
            p for p, h in part["pinned"].items() if sha256(ROOT / p) != h
        ),
        "its_figures_are_this_runs": part["figures"]
        == figures_part(d233, _json(D183), json.loads(new.read_text())),
    }


# --- D233 against D234 -------------------------------------------------------------


def _worlds(d233: dict, d183: dict):
    """(name, D233's row, D183's row) for every world both records hold."""
    s5 = d183["study5"]["exact"]
    by_phi = {s5[k]["phi"]: s5[k] for k in ("phi_1", "phi_median")}
    for r in d233["study5"]:
        yield f"study5/phi={r['phi']}", r, by_phi[r["phi"]]
    anchor = {r["scenario"]: {"anchor_g1": r["exact"]} for r in d183["sim_anchor"] if "exact" in r}
    for r in d233["sim_anchor"]:
        yield f"sim_anchor/{r['scenario']}", r, anchor[r["scenario"]]
    curve = {r["n"]: r for r in d183["curve"]["rows"]}
    for r in d233["curve"]["rows"]:
        yield f"curve/{r['n']}", r, curve[r["n"]]
    grid = {(r["n"], r["p_logs"], r["p_state"]): r for r in d183["grid"]["rows"]}
    for r in d233["grid"]["rows"]:
        yield (
            f"grid/{r['n']}/{r['p_logs']}/{r['p_state']}",
            r,
            grid[r["n"], r["p_logs"], r["p_state"]],
        )


def figures_part(d233: dict, on_file: dict, new: dict) -> dict:
    """Every figure of D233 against D183's record on file (listed) and rebuilt (corrected)."""
    worlds = figures = listed_off = 0
    off = dict.fromkeys(PARTS, 0)
    furthest = dict.fromkeys(PARTS, 0.0)
    same_six = 0
    says_233, says_234, rises = set(), set(), 0
    for (name, r, f), (_, _, n) in zip(_worlds(d233, on_file), _worlds(d233, new), strict=True):
        worlds += 1
        for e in INTERVALS:
            if e not in r:
                continue
            figures += 1
            listed_off += r[e]["listed_coverage"] != f[e]["coverage"]
            for part in PARTS:
                gap = abs(r[e][part] - n[e][part])
                furthest[part] = max(furthest[part], gap)
                off[part] += gap > TOL
            same_six += r[e]["coverage"] == n[e]["coverage"]
            if r[e]["coverage"] != r[e]["listed_coverage"]:
                says_233.add((name, e))
            if n[e]["coverage"] != f[e]["coverage"]:
                says_234.add((name, e))
            rises += n[e]["coverage"] > f[e]["coverage"]
    return {
        "worlds": worlds,
        "figures": figures,
        "d233s_listed_coverage_is_not_the_file": listed_off,
        "corrected_coverage_the_same_at_six_places": same_six,
        "past_the_tolerance": off,
        "furthest_apart": {k: round(v, 7) for k, v in furthest.items()},
        "figures_d233_moves": len(says_233),
        "figures_the_rebuilt_d183_moves": len(says_234),
        "figures_only_one_of_them_moves": len(says_233 ^ says_234),
        "figures_the_rebuilt_d183_puts_higher": rises,
    }


def counts_part(d233: dict, audit: dict) -> dict:
    """Tables that move at a true count and a dispersion, where both audits give a count.

    D233 counts tables with an action in both lists whose verdict moves; D234 counts tables
    the two listings place otherwise. Needs no rebuilt record.
    """
    theirs = {(c["n"], c["phi"]): c for c in d233["counts"]}
    rows = []
    for r in audit["tables"]["rows"]:
        c = theirs.get((r["n"], r["phi"]))
        if c is not None:
            rows.append({"n": r["n"], "phi": r["phi"], "d233": c["tables_the_true_top_moves"],
                         "d234": r["tables_placed_otherwise"]})  # fmt: skip
    far = {
        c["n"]: c["furthest_top_from_the_best_of_five"] for c in d233["counts"] if c["phi"] == 1.0
    }
    reach = [
        {"n": c["n"], "d233": far[c["n"]], "d234": c["furthest_in_whole_counts"]}
        for c in audit["cause"]
        if c["n"] in far
    ]
    return {
        "counts_both_give": rows,
        "counts_that_differ": sum(r["d233"] != r["d234"] for r in rows),
        "furthest_top_both_give": reach,
        "furthest_tops_that_differ": sum(r["d233"] != r["d234"] for r in reach),
        "library_verdicts_against_the_corrected_listing": {
            "d233": d233["totals"]["verdicts_where_the_library_and_the_closed_form_differ"],
            "d233_asked": d233["totals"]["verdicts_asked_of_the_library"],
            "d234": sum(
                r["library"]["verdicts_agreeing_with_d183s_listing"]
                for r in audit["tables"]["rows"]
                if "library" in r
            ),
            "d234_asked": sum(
                sum(r["library"].values()) for r in audit["tables"]["rows"] if "library" in r
            ),
        },
    }


def consequences(audit: dict) -> dict:
    """D234's own figures, copied from the record the run held; none computed here."""
    keep = (
        "leaves",
        "leaves_moved_past_the_check_tolerance",
        "of_which_move_in_the_fourth_decimal",
        "coverage_leaves_moved",
        "coverage_leaves_that_rise",
        "would_pass_its_own_check",
    )
    return {
        "records": {
            k: {f: audit["what_if"][k][f] for f in keep}
            | {"largest_change": (audit["what_if"][k]["largest_change"] or {}).get("change")}
            for k in KEYS
        },
        "surfaces": audit["surfaces"],
    }


def build(a) -> tuple[dict, dict]:
    audit = _json(AUDIT)
    d233 = _json(D233)
    # what is pinned now must be what the run read: the files as the run's commit has them
    diff = subprocess.run(
        ["git", "diff", "--quiet", a.commit, "--", *pinned(audit)], cwd=ROOT, check=False
    )
    if diff.returncode:
        raise SystemExit(f"a pinned file is not what commit {a.commit} holds")
    leaves = leaves_part(a.scratch)
    with tempfile.TemporaryDirectory() as tmp:
        not_given_back = from_leaves(leaves, Path(tmp))
    rebuilt = rebuilt_part(a.scratch, audit)
    for key in KEYS:
        rebuilt[key]["leaves_that_are_not_the_files"] = len(
            leaves["records"][key]["leaves_that_differ"]
        )
        rebuilt[key]["leaves_of_the_file_under_a_list_the_rebuilt_record_has_empty"] = len(
            leaves["records"][key]["leaves_only_on_file"]
        )
        rebuilt[key]["given_back_by_the_file_and_the_leaves"] = key not in not_given_back
    d = {
        "note": (
            f"Post hoc ({DECISION}): not registered, no criterion, no verdict depends on it. "
            f"One run of D234's whole check (`make {TARGET}`, as the script it calls) as "
            "one command in one process, and what it left: the rebuilt records' hashes, "
            "and D233's figures held to the D183 it rebuilt. Written by an AI assistant; "
            "the owner has not read it. No record, script or page it is about is edited. "
            "Nothing is adopted."
        ),
        "tolerance": TOL,
        "run": run_part(a),
        "pinned": pinned(audit),
        "rebuilt": rebuilt,
        "d233_against_d234": {
            "figures": figures_part(
                d233, _json(D183), json.loads((a.scratch / "D183.json").read_text())
            ),
            "tables": counts_part(d233, audit),
        },
        "consequences": consequences(audit),
        "options": audit["options"],
        "earlier_run": earlier_part(d233, a.scratch),
    }
    return d, leaves


# --- the page ----------------------------------------------------------------------


def page(d: dict) -> str:
    run, reb = d["run"], d["rebuilt"]
    fig, tab = d["d233_against_d234"]["figures"], d["d233_against_d234"]["tables"]
    con, proc = d["consequences"], d["run"]["processor"]
    lib = tab["library_verdicts_against_the_corrected_listing"]
    listed_off = fig["d233s_listed_coverage_is_not_the_file"]
    same_six = fig["corrected_coverage_the_same_at_six_places"]
    past, far = fig["past_the_tolerance"], fig["furthest_apart"]
    L = [
        "# D234's whole check, run as one command; and D233 held to what it rebuilt",
        "",
        "Generated by `scripts/two_list_profile_peak_full_check.py` from "
        "`tests/fixtures/repro/two_list_profile_peak_full_check.json`; not typed. Post hoc "
        f"({DECISION}): not registered, no criterion, written knowing every result, and no "
        "verdict depends on it. Written by an AI assistant; the owner has not read it. No "
        "record, script or page this is about was edited. Nothing is adopted.",
        "",
        "## What was asked",
        "",
        "`docs/TWO-LIST-PROFILE-PEAK-AUDIT.md` (D234) says what D183's listing loses by "
        "taking the top of the profile from five whole counts. Its record was assembled "
        f"from parts, and `make {TARGET}`, which computes every part again and compares, "
        "had not been run as one command by the branch that wrote it, by the integration "
        "(D237) or by the verifier of that wave. A run begun in the wave after had not "
        f"ended when its branch was written and could not be recorded ({PARTIAL_DECISION}). "
        "This page records one run that ended. It was run once; nothing of an earlier "
        "run was read by it.",
        "",
        "## 1. The run",
        "",
        f"- Commit `{run['commit']}`"
        + (
            ", the tree clean when it started."
            if run["tree_was_clean_at_the_start"]
            else ", the tree not clean when it started."
        ),
        f"- Command: `{run['command']}`. {run['why_not_through_make']}",
        f"- Exit status {run['exit_status']}; last line: "
        + (f'"{run["last_line"]}".' if run["last_line"] else "none."),
        "- **The check "
        + ("passed" if run["passed"] else "did not pass")
        + ".** "
        + (
            "Every part of D234's record, computed again in one process, is the record on "
            "file within its tolerance, and the page is the record's."
            if run["passed"]
            else "What follows is of a run that did not end in a pass."
        ),
        f"- Processor time: {proc['user_seconds']:.0f} s user and {proc['system_seconds']:.0f} s "
        f"system, in {run['processes']} process ({proc['share_of_one_processor']} of one "
        f"processor); largest resident set {proc['largest_resident_set_kb'] / 1024:.0f} MiB. "
        f"Started {run['started_utc']}"
        + (f", ended {run['ended_utc']}" if run["ended_utc"] else "")
        + f"; {run['machine']}.",
        f"- Python {run['python']}, numpy {run['numpy']} ("
        + (
            "a version `uv.lock` names"
            if run["numpy_is_a_version_uv_lock_names"]
            else "not a version `uv.lock` names"
        )
        + "). The records the run said it built again: "
        + ", ".join(run["records_the_run_said_it_built"])
        + ".",
        "",
        "## 2. The records the run rebuilt",
        "",
        "The run writes each record, built with the corrected listing, to its scratch "
        "folder; none is in the tree, where it would be read as a record. Each was then "
        "compared with the file again, leaf by leaf, by D234's own `compare`, apart from "
        f"the run. `{LEAVES_REL}` holds every leaf of each that is not the "
        "leaf of the record on file, both values; the last column says whether the file "
        "on record with those leaves put in is the rebuilt record byte for byte. A leaf "
        "counted here differs at all; D234's table in section 4 counts those past the "
        "records' tolerance. The column before the last counts the file's leaves that "
        "sit under a list the rebuilt record has empty: the tables D222 names as placed "
        "otherwise by the listing, which the corrected listing does not misplace.",
        "",
        "| record | sha256 of the rebuilt record | bytes | compared again, it gives D234's block "
        "| leaves that are not the file's | leaves of the file under a list rebuilt empty "
        "| given back by the file and the leaves |",
        "|---|---|---|---|---|---|---|",
    ]
    for k in KEYS:
        L.append(
            f"| {k} | `{reb[k]['sha256']}` | {reb[k]['bytes']} | "
            f"{'yes' if reb[k]['compared_again_it_gives_the_audits_block'] else 'no'} | "
            f"{reb[k]['leaves_that_are_not_the_files']} | "
            f"{reb[k]['leaves_of_the_file_under_a_list_the_rebuilt_record_has_empty']} | "
            f"{'yes' if reb[k]['given_back_by_the_file_and_the_leaves'] else 'no'} |"
        )
    early = d["earlier_run"]
    if early is not None:
        stale = early["files_it_pinned_that_are_not_this_trees"]
        L += [
            "",
            f"An earlier run, which did not end ({early['why_it_was_not_recorded']}), left "
            f"`{early['file']}`: the hash of the D183 it had rebuilt and its figures "
            "against D233. The D183 this run rebuilt is "
            + ("the same bytes" if early["the_same_bytes_as_this_runs"] else "not the same bytes")
            + ", and its figures are "
            + ("this run's" if early["its_figures_are_this_runs"] else "not this run's")
            + " (section 3). Of the files it pinned, "
            + (", ".join(f"`{p}`" for p in stale) + " moved since" if stale else "none moved since")
            + ". That is two builds of one record, not two runs of the check.",
        ]
    L += [
        "",
        "## 3. D233 against D234",
        "",
        "D233 (`docs/TWO-LIST-EXACT-PEAK-AUDIT.md`) and D234 were written apart on two "
        "branches and audit one cause. D233 finds the top by climbing and gives its own "
        "corrected coverage for every world D183 lists but the span of the runs' counts; "
        "D234 rebuilds D183 by D183's own script with a corrected listing. The two were "
        "not compared figure by figure before. Here every figure of D233 is held to the "
        "D183 this run rebuilt.",
        "",
        f"- {fig['worlds']} worlds, {fig['figures']} figures (an interval in a world). "
        f"D233's listed coverage is not D183's file in {listed_off}.",
        f"- Corrected coverage: the same at six places in {same_six} "
        f"of {fig['figures']}; apart by more than the records' tolerance ({d['tolerance']:g}) in "
        f"{past['coverage']}; furthest apart {far['coverage']:g}.",
        f"- Probability the interval ends below the true count: past the tolerance in "
        f"{fig['past_the_tolerance']['ends_below_the_true_count']}, furthest "
        f"{fig['furthest_apart']['ends_below_the_true_count']:g}. Starts above it: "
        f"{fig['past_the_tolerance']['starts_above_the_true_count']}, furthest "
        f"{fig['furthest_apart']['starts_above_the_true_count']:g}.",
        f"- Figures D233 moves at six places: {fig['figures_d233_moves']}; figures the "
        f"rebuilt D183 moves: {fig['figures_the_rebuilt_d183_moves']}; moved by one and not "
        f"the other: {fig['figures_only_one_of_them_moves']}. Figures the rebuilt D183 puts "
        f"higher than the file: {fig['figures_the_rebuilt_d183_puts_higher']}.",
        f"- The library: D233 asked it {lib['d233_asked']} verdicts and it differed from "
        f"the corrected verdict on {lib['d233']}; D234 asked {lib['d234_asked']} and it "
        f"sided with D183's listing on {lib['d234']}.",
        "",
        "Tables that move at a true count, where both audits give a count (D233 counts "
        "tables whose verdict moves, D234 tables the two listings place otherwise): "
        f"{len(tab['counts_both_give'])} pairs, {tab['counts_that_differ']} differ. The "
        "furthest the top is from the best of the five counts, where both give it: "
        f"{len(tab['furthest_top_both_give'])} counts, {tab['furthest_tops_that_differ']} differ.",
        "",
        "| true count | `phi` | D233 | D234 |",
        "|---|---|---|---|",
    ]
    L += [
        f"| {r['n']} | {r['phi']:g} | {r['d233']} | {r['d234']} |" for r in tab["counts_both_give"]
    ]
    L += [
        "",
        "## 4. What stands, for the owner's choice",
        "",
        "These are D234's figures, copied from the record the run held; "
        "`docs/TWO-LIST-PROFILE-PEAK-AUDIT.md` has them whole.",
        "",
        "| record | leaves | moved past the tolerance | in the fourth decimal "
        "| coverage leaves moved | of which rise | largest change "
        "| would pass its own `--check` |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for k in KEYS:
        r = con["records"][k]
        big = "none" if r["largest_change"] is None else f"{r['largest_change']:g}"
        L.append(
            f"| {k} | {r['leaves']} | {r['leaves_moved_past_the_check_tolerance']} | "
            f"{r['of_which_move_in_the_fourth_decimal']} | {r['coverage_leaves_moved']} | "
            f"{r['coverage_leaves_that_rise']} | {big} | "
            f"{'yes' if r['would_pass_its_own_check'] else 'no'} |"
        )
    s = con["surfaces"]
    card = "; ".join(
        f"`{k}` {v['on_file']} to {v['corrected']}"
        for k, v in s["measurement_card_cells_that_change"].items()
    )
    L += [
        "",
        "- Lines of generated pages that would be written otherwise: "
        + "; ".join(f"`{p}` {n}" for p, n in s["generated_pages_lines_that_change"].items())
        + ".",
        f"- Cells of `MEASUREMENT_CARD.json` that would change: {card or 'none'}. Figures "
        "of the paper's item that would change: "
        + (", ".join(s["paper_figures_that_change"]) or "none")
        + ".",
        "",
        "The three options are D234's, unchanged:",
        "",
    ]
    for o in d["options"]:
        L.append(f"- **{o['option']}. {o['what']}** {o['touches']}")
        for k, v in o.items():
            if isinstance(v, list):
                L.append(f"  - {k.replace('_', ' ')}: {', '.join(v) or 'none'}")
    L += [
        "",
        "What this run adds to the choice: the figures each option rests on were produced "
        "by one command at one commit and are the record's; and a second audit, written "
        "apart, gives the corrected coverage section 3 compares. It recommends none of "
        "the three.",
        "",
        "## What this does not show",
        "",
        "- That the library's interval is the right one, or anything about a run, episode "
        "or log: as D234's page says.",
        "- More than one run on one machine. The interpreter was one already on the "
        "machine and not the one `uv run` would make from `uv.lock`.",
        "- The seeded draws of D183, D208 and D222 were not drawn again: the audit carries "
        "them from the files, as its page says.",
        "- The rebuilt records are not in the tree. Their hashes and the leaves by which "
        "they differ from the files are; `--check` makes them again from those and holds "
        "sections 2 and 3, which is a check of this record and not a second run. "
        "`--check --scratch DIR`, given the folder of another run, holds the same to it.",
        "- The run's two files of output are not in the tree (the second names a folder "
        "of the machine); the record holds their hashes and what was read from them.",
        "- That this record is of the tree it sits in. It names its commit and pins what "
        "the run read; `--check` says `current` or `of an earlier tree`.",
        "- `make validate`, the whole suite, the paper, the card and the dataset were not "
        "run or built here.",
        "",
    ]
    return "\n".join(L)


# --- checks ------------------------------------------------------------------------


def check(d: dict, scratch: Path | None = None) -> tuple[list[str], list[str]]:
    """(what is wrong, the pinned files that moved since the run)."""
    problems = []
    if not PAGE.is_file() or PAGE.read_text() != page(d):
        problems.append(f"{PAGE.relative_to(ROOT)} is not the record's page")
    if d["run"]["passed"] != (d["run"]["exit_status"] == 0 and d["run"]["last_line"] == LAST_LINE):
        problems.append("`passed` is not what the exit status and the last line give")
    moved = moved_since(d)
    if moved:
        return problems, moved
    audit, d233 = _json(AUDIT), _json(D233)
    if counts_part(d233, audit) != d["d233_against_d234"]["tables"]:
        problems.append("the two audits' counts, compared again, are not the record's")
    if consequences(audit) != d["consequences"] or audit["options"] != d["options"]:
        problems.append("the consequences or the options are not D234's record's")
    with tempfile.TemporaryDirectory() as tmp:
        if scratch is None:
            if not LEAVES.is_file():
                return [*problems, f"{LEAVES_REL} is not on file"], moved
            scratch, where = Path(tmp), "made from the file and the leaves"
            bad = from_leaves(json.loads(LEAVES.read_text()), scratch)
            said = [k for k in KEYS if not d["rebuilt"][k]["given_back_by_the_file_and_the_leaves"]]
            if bad != said:
                return [*problems, f"the leaves do not give back: {', '.join(bad)}"], moved
            if bad:  # said so by the record: nothing more can be held without the folder
                return problems, moved
        else:
            where = f"in {scratch}"
        extra = (
            "leaves_that_are_not_the_files",
            "leaves_of_the_file_under_a_list_the_rebuilt_record_has_empty",
            "given_back_by_the_file_and_the_leaves",
        )
        held = {k: {f: v for f, v in r.items() if f not in extra} for k, r in d["rebuilt"].items()}
        if rebuilt_part(scratch, audit) != held:
            problems.append(f"the records {where} are not the ones the run rebuilt")
        new = json.loads((scratch / "D183.json").read_text())
        if figures_part(d233, _json(D183), new) != d["d233_against_d234"]["figures"]:
            problems.append("D233 against the rebuilt D183, compared again, is not the record's")
        if earlier_part(d233, scratch) != d["earlier_run"]:
            problems.append("the earlier run's part, held again, is not what the record says")
    return problems, moved


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="hold the record and the page")
    ap.add_argument("--require-current", action="store_true",
                    help="with --check: fail if a pinned file moved since the run")  # fmt: skip
    ap.add_argument("--record", action="store_true", help="write the record of a run")
    ap.add_argument("--figures", action="store_true",
                    help="write only D233 against the rebuilt D183 found in --scratch")  # fmt: skip
    ap.add_argument("--page", action="store_true", help="write the page from the record")
    ap.add_argument("--scratch", type=Path, help="the folder a run wrote its rebuilt records to")
    ap.add_argument("--stdout", type=Path, help="--record: the run's output, ending `rc=N`")
    ap.add_argument("--stderr", type=Path, help="--record: the run's error output, with time -v's")
    ap.add_argument("--commit", help="--record: the commit the run was of")
    ap.add_argument("--started", help="--record: when the run started, UTC")
    ap.add_argument(
        "--ended", help="--record: when the run ended, UTC, if its output has no such line"
    )
    ap.add_argument("--clean", action="store_true", help="--record: the tree was clean")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.page:
        PAGE.write_text(page(json.loads(a.out.read_text())))
        print(f"wrote {PAGE.relative_to(ROOT)} from {a.out}")
        return 0
    if a.record:
        if not all((a.scratch, a.stdout, a.stderr, a.commit, a.started)):
            ap.error("--record needs --scratch, --stdout, --stderr, --commit and --started")
        d, leaves = build(a)
        a.out.write_text(json.dumps(d, indent=1) + "\n")
        if a.out == OUT:
            LEAVES.write_text(json.dumps(leaves, separators=(",", ":")) + "\n")
            PAGE.write_text(page(d))
        print(f"wrote {a.out}")
        return 0
    if a.figures:
        if not a.scratch:
            ap.error("--figures needs --scratch")
        path = a.scratch / "D183.json"
        d = {
            "note": (
                f"Post hoc ({DECISION}). A part only: every figure of D233's record held to "
                "the D183 that a run of D234's whole check rebuilt with the corrected "
                "listing. The run had not ended when this was written, so this says "
                "nothing of whether the check passes. Nothing is adopted."
            ),
            "tolerance": TOL,
            "rebuilt_d183_sha256": sha256(path),
            "pinned": {p: sha256(ROOT / p) for p in (D233, D183, AUDIT_SCRIPT)},
            "figures": figures_part(_json(D233), _json(D183), json.loads(path.read_text())),
            "tables": counts_part(_json(D233), _json(AUDIT)),
        }
        PARTIAL.write_text(json.dumps(d, indent=1) + "\n")
        print(f"wrote {PARTIAL.relative_to(ROOT)}")
        return 0
    if not a.check:
        ap.error("one of --check, --record, --figures or --page")
    if not a.out.is_file():
        print(f"no record of a run at {a.out}: nothing is held, which is never a pass")
        return 1
    problems, moved = check(json.loads(a.out.read_text()), a.scratch)
    for p in problems:
        print(p, file=sys.stderr)
    state = (
        "of an earlier tree (moved since the run: " + ", ".join(moved) + ")" if moved else "current"
    )
    print(f"two-list profile peak full check: {'STALE' if problems else 'ok'}; the run is {state}")
    return 1 if problems or (moved and a.require_current) else 0


if __name__ == "__main__":
    sys.exit(main())
