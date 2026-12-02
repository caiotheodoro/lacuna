#!/usr/bin/env python3
"""Record a rerun of `make sim` or `make rig-smoke` as a fixture under tests/fixtures/repro.

`make repro-fresh` does not rerun the simulator sweep or the rig. This writes what a
rerun of each gave on the machine that made it, read from the rerun's own files:

    sim        a sweep written elsewhere (`scripts/sim_coverage.py --out FILE`), compared
               with artifacts/sim_coverage.json: byte-identical or not, and if not, how
               many leaves differ and the largest absolute difference. With --timing
               (the file `scripts/sim_coverage.py --timing` wrote) or --log (the run's
               captured output, whose last line carries the seconds) the record also
               says how long the rerun took on that machine: wall-clock and CPU seconds
               of the command, not effort
    rig-smoke  a run of `make rig-smoke` (artifacts/rig/runs/smoke): the commit, the
               config hashes, the image digests, the parameters, the counts the target
               prints and the integrity check. With --log (the output of the target
               under GNU `time -v`) the record also says how long that run took:
               wall-clock on that machine, most of it waiting, not effort
    rig-failed a run of `make rig-smoke` that did not pass, read from what it left: the
               commit, the hashes and images of its manifest, the problems its
               integrity check names and GNU `time -v`'s report. Refuses a log that
               shows a pass, and a run directory whose integrity check is ok. Written
               as `rig_failed_*.json`, which `rig-status` does not read: a failed run
               is not a record that the rig ran. `make rig-smoke-record` writes none
               of these; the command is run by hand on the run directory and log the
               failed target leaves (D184)
    rig-status for each rig-smoke record under tests/fixtures/repro, whether the four
               things the run's manifest hashes are the ones this tree holds, and where
               each sits. Two go into the containers: the source the image is built
               from (`src`) and the files of rig/ (compose file, Dockerfile, hashed
               requirements, config). Two stay on the host: the driver
               (`scripts/rig_run.py`) and `uv.lock`, which the driver's interpreter
               takes its packages from and which rig/Dockerfile never copies. So a
               record that differs in `lock_sha256` alone ran the containers this tree
               would run, with a driver whose packages may differ. Also says whether a
               record's commit is HEAD: a commit that changes none of the four leaves
               a record current without being the commit it names. It compares files
               with what a record says; it does not run the rig, ask docker, or look
               at the docker version, the machine or the working copy's cleanliness.
               Exits 1 if no record has all four equal, 0 otherwise. Exit 0 says a
               record of these inputs is on file and passed when it was made, not that
               the rig runs now

The records are fixtures, not artifacts: no number in the paper, the README or the card
is sourced from them. `tests/test_repro_record.py` holds each to the tree it describes.

Usage: uv run python scripts/repro_record.py sim --rerun FILE [--timing FILE | --log FILE]
                                                   [--note TEXT] [--out FILE]
       uv run python scripts/repro_record.py rig-smoke [--run DIR] [--log FILE] [--note TEXT]
                                                         [--out FILE]
       uv run python scripts/repro_record.py rig-failed --log FILE --out FILE [--run DIR]
                                                          [--note TEXT]
       uv run python scripts/repro_record.py rig-status
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
SIM = ROOT / "artifacts" / "sim_coverage.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def leaves(node, at: str = ""):
    if isinstance(node, dict):
        for k in sorted(node):
            yield from leaves(node[k], f"{at}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from leaves(v, f"{at}/{i}")
    else:
        yield at, node


def compare(committed, rerun) -> dict:
    """How two JSON documents differ, leaf by leaf."""
    a, b = dict(leaves(committed)), dict(leaves(rerun))
    differing = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
    numeric = [
        abs(a[k] - b[k])
        for k in differing
        if all(isinstance(v, int | float) and not isinstance(v, bool) for v in (a[k], b[k]))
    ]
    return {
        "leaves": len(a),
        "only_in_committed": len(a.keys() - b.keys()),
        "only_in_rerun": len(b.keys() - a.keys()),
        "differing": len(differing),
        "max_abs_difference": max(numeric) if numeric else None,
        "first_differing": differing[:10],
    }


def machine() -> dict:
    import numpy

    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "numpy": numpy.__version__,
    }


def head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


WROTE_IN = re.compile(r"^wrote \S+ in ([0-9]+(?:\.[0-9]+)?)s$", re.M)
GNU_TIME = {
    "elapsed_wall_clock": re.compile(r"Elapsed \(wall clock\) time.*: ([0-9:.]+)$", re.M),
    "user_seconds": re.compile(r"User time \(seconds\): ([0-9.]+)$", re.M),
    "system_seconds": re.compile(r"System time \(seconds\): ([0-9.]+)$", re.M),
    "percent_of_cpu": re.compile(r"Percent of CPU this job got: ([0-9]+)%$", re.M),
}


def gnu_time(text: str) -> dict:
    """The lines of a GNU `time -v` report this module keeps. No path is kept."""
    found = {k: m.group(1) for k, rx in GNU_TIME.items() if (m := rx.search(text))}
    return {k: v if k == "elapsed_wall_clock" else float(v) for k, v in found.items()}


def timing_from_log(text: str) -> dict:
    """What the plain sweep's own output says it took: the seconds on its last line and,
    if the run was under GNU `time -v`, that report's lines. No path is kept."""
    wrote = WROTE_IN.findall(text)
    if len(wrote) != 1:
        raise SystemExit("the log does not hold exactly one 'wrote FILE in Ns' line")
    out: dict = {"mode": "serial", "jobs": 1, "wall_seconds_this_session": float(wrote[0])}
    if gnu := gnu_time(text):
        out["gnu_time"] = gnu
    return out


def sim_record(
    rerun: Path, timing: Path | None = None, log: Path | None = None, note: str | None = None
) -> dict:
    committed, again = json.loads(SIM.read_text()), json.loads(rerun.read_text())
    took = None
    if timing:
        took = json.loads(timing.read_text())
    elif log:
        took = timing_from_log(log.read_text())
    return {
        "about": "Written by scripts/repro_record.py sim. A rerun of the simulator sweep "
        "compared with artifacts/sim_coverage.json. Not an artifact.",
        "commit": head(),
        "machine": machine(),
        "reps": again["reps"],
        "seed": again["seed"],
        "committed_sha256": sha256(SIM),
        "rerun_sha256": sha256(rerun),
        "byte_identical": SIM.read_bytes() == rerun.read_bytes(),
        "difference": compare(committed, again),
        "note": note,
        "timing": took,
    }


def rig_timing_from_log(text: str) -> dict:
    """What GNU `time -v` said of one `make rig-smoke`, and that the target's own output
    in the same log ended with the integrity check ok and exit status 0."""
    if not re.search(r'^ "integrity": "ok"$', text, re.M):
        raise SystemExit("the log does not hold the target's 'integrity: ok' line")
    if not re.search(r"^\s*Exit status: 0$", text, re.M):
        raise SystemExit("the log does not hold GNU time's 'Exit status: 0' line")
    gnu = gnu_time(text)
    if "elapsed_wall_clock" not in gnu:
        raise SystemExit("the log does not hold GNU time's elapsed line")
    return {"command": "make rig-smoke", "exit_status": 0, "gnu_time": gnu}


def rig_tree() -> dict:
    """What a run of the rig made from this tree would put in its manifest, less what
    needs docker: the same hashes `scripts/rig_run.py` takes, over the same files."""
    from lacuna.rig.manifest import config_hashes, sha256_file, tree_hash

    rig, skip = ROOT / "rig", {"__pycache__", ".DS_Store"}
    source = [
        f
        for f in (ROOT / "src").rglob("*")
        if f.is_file() and f.suffix != ".pyc" and not skip & set(f.parts)
    ]
    configs = [rig / "compose.yaml", rig / "Dockerfile", rig / "requirements.txt"]
    return {
        "source_sha256": tree_hash(ROOT, source),
        "driver_sha256": sha256_file(ROOT / "scripts" / "rig_run.py"),
        "lock_sha256": sha256_file(ROOT / "uv.lock"),
        "configs": config_hashes(rig, [*configs, *rig.glob("config/*")]),
    }


# Where each thing a run's manifest hashes ends up. rig/Dockerfile copies
# rig/requirements.txt and src and nothing else; compose mounts rig/config. The driver
# and the lock file its interpreter's packages come from stay on the host. (The driver
# imports `src` too, so a change there is on both sides; it is counted once, here.)
RIG_INPUTS = {
    "source_sha256": "containers",
    "configs": "containers",
    "driver_sha256": "host",
    "lock_sha256": "host",
}
NOT_COMPARED = [
    "whether the rig runs now: nothing is started and docker is not asked",
    "the docker version and the machine of a record against this one",
    "whether the working copy has uncommitted changes (the hashes are of the files as "
    "they are on disk)",
    "the images a record ran against rig/compose.yaml (tests/test_repro_record.py does)",
    "files of rig/ the run does not hash: rig/map.toml, rig/spikes",
]


def rig_status(record: dict, tree: dict | None = None, at: str | None = None) -> dict:
    """Which of the things a rig-smoke record ran are not the ones this tree holds, and
    whether what differs is in the containers or on the host. `ran_this_tree` is about
    those four hashes, not about the commit: `commit_is_head` says that, when `at` (the
    commit of the tree) is given."""
    tree = tree or rig_tree()
    differs = sorted(k for k in tree if record.get(k) != tree[k])
    where = {RIG_INPUTS[k] for k in differs}
    out = {
        "commit": record["commit"],
        "ran_this_tree": not differs,
        "differs": differs,
        "same_in_the_containers": "containers" not in where,
        "same_on_the_host": "host" not in where,
    }
    if at is not None:
        out["commit_is_head"] = record["commit"] == at
    return out


def rig_status_report(records: dict[str, dict], tree: dict, at: str) -> dict:
    """What `rig-status` prints: the comparison, what it is of and what it is not."""
    status = {name: rig_status(rec, tree, at) for name, rec in records.items()}
    return {
        "head": at,
        "compared": RIG_INPUTS,
        "not_compared": NOT_COMPARED,
        "records": status,
        "a_record_ran_this_tree": any(s["ran_this_tree"] for s in status.values()),
        "a_record_ran_these_containers": any(s["same_in_the_containers"] for s in status.values()),
    }


def rig_records() -> dict[str, dict]:
    return {p.name: json.loads(p.read_text()) for p in sorted(FIXTURES.glob("rig_smoke*.json"))}


def rig_record(run: Path, note: str | None, log: Path | None = None) -> dict:
    took = rig_timing_from_log(log.read_text()) if log else None
    manifest = json.loads((run / "manifest.json").read_text())
    events = json.loads((run / "events.json").read_text())
    summary = json.loads((run / "summary.json").read_text())
    docker = subprocess.run(
        ["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True
    ).stdout.strip()
    return {
        "about": "Written by scripts/repro_record.py rig-smoke from one run of "
        "`make rig-smoke`: unstressed, scripted sessions, no model. A check that the rig "
        "runs on this machine, not a measurement. Not an artifact.",
        "commit": manifest["commit"],
        "source_worktree_dirty": manifest["dirty"],
        "machine": {"system": platform.system(), "machine": platform.machine()},
        "docker_server": docker or None,
        "note": note,
        "configs": manifest["configs"],
        "source_sha256": manifest["source_sha256"],
        "driver_sha256": manifest["driver_sha256"],
        "lock_sha256": manifest["lock_sha256"],
        "images": manifest["images"],
        "params": manifest["params"],
        "agent_exit_codes": events["agent_exit_codes"],
        "integrity": events["integrity"],
        "headline": summary["headline"],
        **({"timing": took} if took else {}),
    }


def rig_failure_from_log(text: str) -> dict:
    """What GNU `time -v` said of one `make rig-smoke` that did not pass. A log with the
    target's 'integrity: ok' line or exit status 0 is refused: that run has a record."""
    if re.search(r'^ "integrity": "ok"$', text, re.M):
        raise SystemExit("the log holds the target's 'integrity: ok' line: not a failed run")
    status = re.search(r"^\s*Exit status: ([0-9]+)$", text, re.M)
    if not status or int(status.group(1)) == 0:
        raise SystemExit("the log does not hold a non-zero GNU time 'Exit status' line")
    gnu = gnu_time(text)
    if "elapsed_wall_clock" not in gnu:
        raise SystemExit("the log does not hold GNU time's elapsed line")
    return {"command": "make rig-smoke", "exit_status": int(status.group(1)), "gnu_time": gnu}


def rig_failed_record(run: Path, note: str | None, log: Path) -> dict:
    """A failed run, from its own files. The log's traceback is not kept (it names paths
    of the machine); the problems are the ones the driver wrote to events.json."""
    took = rig_failure_from_log(log.read_text())
    manifest = json.loads((run / "manifest.json").read_text())
    events = json.loads((run / "events.json").read_text())
    if events["integrity"]["ok"] or not events["integrity"]["problems"]:
        raise SystemExit("the run's integrity check is ok or names no problem: not a failed run")
    return {
        "about": "Written by scripts/repro_record.py rig-failed from one run of "
        "`make rig-smoke` that did not pass. Not a record that the rig ran, not a "
        "measurement, not an artifact; `rig-status` does not read it.",
        "commit": manifest["commit"],
        "source_worktree_dirty": manifest["dirty"],
        "machine": {"system": platform.system(), "machine": platform.machine()},
        "note": note,
        "configs": manifest["configs"],
        "source_sha256": manifest["source_sha256"],
        "driver_sha256": manifest["driver_sha256"],
        "lock_sha256": manifest["lock_sha256"],
        "images": manifest["images"],
        "params": manifest["params"],
        "warmup_s": manifest["warmup_s"],
        "integrity": events["integrity"],
        "reached_the_start": "started_unix" in events,
        "summary_written": (run / "summary.json").exists(),
        "timing": took,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="what", required=True)
    s = sub.add_parser("sim")
    s.add_argument("--rerun", type=Path, required=True)
    how = s.add_mutually_exclusive_group()
    how.add_argument("--timing", type=Path, help="written by sim_coverage.py --timing")
    how.add_argument("--log", type=Path, help="the plain sweep's captured output")
    s.add_argument("--note")
    s.add_argument("--out", type=Path, default=FIXTURES / "sim_rerun.json")
    r = sub.add_parser("rig-smoke")
    r.add_argument("--run", type=Path, default=ROOT / "artifacts" / "rig" / "runs" / "smoke")
    r.add_argument("--log", type=Path, help="the target's output under GNU `time -v`")
    r.add_argument("--note")
    r.add_argument("--out", type=Path, default=FIXTURES / "rig_smoke.json")
    f = sub.add_parser("rig-failed")
    f.add_argument("--run", type=Path, default=ROOT / "artifacts" / "rig" / "runs" / "smoke")
    f.add_argument("--log", type=Path, required=True, help="the failed target's output")
    f.add_argument("--note")
    f.add_argument("--out", type=Path, required=True)
    sub.add_parser("rig-status")
    args = ap.parse_args(argv)
    if args.what == "rig-status":
        report = rig_status_report(rig_records(), rig_tree(), head())
        print(json.dumps(report, indent=1))
        return 0 if report["a_record_ran_this_tree"] else 1
    if args.what == "rig-failed":
        if not args.out.name.startswith("rig_failed_"):
            raise SystemExit("a failed run is written as rig_failed_*.json, not among the records")
        record = rig_failed_record(args.run, args.note, args.log)
    elif args.what == "sim":
        record = sim_record(args.rerun, args.timing, args.log, args.note)
    else:
        record = rig_record(args.run, args.note, args.log)
    args.out.write_text(json.dumps(record, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
