#!/usr/bin/env python3
"""Time the dataset tests as the publisher runs them, and say where the time goes.

  uv run --group dataset python scripts/dataset_tests_profile.py

Writes artifacts/dataset_tests/profile.json. Three measurements, on this machine, now:

1. `validator`: processor seconds of one `validate` of a clean build (without the
   `datasets` load), split by the validator's own check functions.
2. `runs.memo`: `publish_dataset.run_tests()` as `make dataset` calls it.
3. `runs.no_memo`: the same with LACUNA_DATASET_TESTS_NO_MEMO=1, which makes the mutation
   tests call the validator's own functions every time (tests/test_dataset_mutations.py).

and `comparison`, which holds the two runs to the same tests with the same outcomes. The
script exits 1 if either run fails or the outcomes differ.

`--memo-only` makes the first two measurements and not the third: `runs.no_memo` and
`comparison` are null and `no_memo_not_run` says so. It exits 1 if the run fails. It
compares nothing, so it is no evidence about the memo.

Wall times here are of one machine under whatever else it was running; the load average
is recorded beside them. Processor seconds (`cpu_s`) are what the tests themselves used,
summed over tests, and move far less with load; they leave out each pytest's start and
collection. Give the runs room with LACUNA_DATASET_TESTS_TIMEOUT on a busy machine: this
script measures, and `finished_inside_default_timeout` says whether the publisher's own
limit would have held.

The file is a record of one commit on one machine. `inputs` holds the SHA-256 of
the files that decide which tests there are and what they cost, and each run holds the
machine's three load averages before and after it. `--check` reads the committed file,
runs nothing, and exits 1 if the record contradicts itself (`record_problems`) or if an
input has changed since it was made (`moved_inputs`): a changed input does not make the
record false, it makes it a record of another tree. `--check --allow-moved` holds the
record to itself alone, which is what `tests/test_dataset_profile.py` does in
`make validate`.

The script refuses to start in a tree that is not a clean commit, and writes nothing if
HEAD or an input moved while it ran: the clean build it validates is stamped with the
commit, and a tree that changes under it fails the validator's own check of that stamp.
So the record is made in a clone nobody is editing, and committed afterwards; the commit
it names is an ancestor of the one that holds it. While a run goes, the machine's
one-minute load average is read every LOAD_EVERY_S seconds and its least, median and
greatest value kept (`load_average_1m_during`): the load before and after says nothing
of a job that came and went in between. `--progress PATH` writes what has been measured
so far after each stage, for a run that is stopped; it is not the record.

Quiet enough (D198). A wall time read on a machine that is doing other work is that
machine's, and the load average says so only roughly: it counts this run's own processes
and whatever came and went. The record therefore says how far each run was slowed, from
its own rows: every test has its processor seconds and its wall seconds, and `quiet`
(`quietness`) holds their ratio for the whole run and for each share's tests. A run is
`quiet_enough` when no share's tests took more than QUIET_MAX_WALL_OVER_CPU wall seconds
for each of their processor seconds. The constant is in this file, which the record holds
a hash of, so it is fixed before the run it judges. The verdict is about the wall times
alone: outcomes, counts and the comparison do not depend on it, and processor seconds
depend on it little. A run that is not quiet enough and inside the publisher's limit is
still inside it; one that is not quiet enough and outside it says nothing about the tests.
`children_cpu_s` is the processor time of the pytest processes themselves, start and
collection included, read from the operating system when they ended.

`--wait-quiet SECONDS` waits, before each run, for the one-minute load average to fall to
QUIET_START_LOAD_PER_CPU of the processors, at most SECONDS; each run records what it
asked for, how long it waited and whether the load fell (`waited_for_quiet`). If it did
not, the run goes ahead and is judged by its own rows like any other; with
`--require-quiet` nothing is run and nothing written (exit 3). Waiting changes when the
run starts and nothing about what it runs.

Test ids (D199). Two tests of the validator's privacy check are parametrized by a path
under a home directory, and pytest writes the parameter into the test's id. The tree's
own check of private paths (`scripts/hygiene.py`) counts every such path in a committed
file and knows nothing of who planted it, so a record that held those ids as collected
could not be committed without an allowance there. The record therefore holds every
string of a run with the directory's name written as HOME_NAME (`without_home_paths`):
the row, its position, its outcome and its seconds are the test's, the id is no longer
the one pytest would select by, and `test_ids` in each run says how many ids were written
so. `record_problems` refuses a record that holds such a path anywhere.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_dataset  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402
import publish_dataset as publish  # noqa: E402
import validate_dataset as gate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "dataset_tests" / "profile.json"
TIMED = ("privacy_findings", "infer_tickets")
# What decides which tests there are, how they are dealt, and what one of them costs.
INPUTS = (
    *publish.TESTS,
    "scripts/build_dataset.py",
    "scripts/dataset_tests_profile.py",
    "scripts/publish_dataset.py",
    "scripts/pytest_shard.py",
    "scripts/validate_dataset.py",
)


# What of the environment changes what the publisher's run does.
ENVIRONMENT = ("LACUNA_DATASET_TESTS_TIMEOUT", "LACUNA_DATASET_TESTS_SHARDS")
LOAD_EVERY_S = 15.0
# A run is quiet enough when no share's tests took more wall seconds than this for each
# of their processor seconds. Fixed here, before the run: the record hashes this file.
QUIET_MAX_WALL_OVER_CPU = 2.0
# --wait-quiet waits for a one-minute load average of at most this many per processor.
QUIET_START_LOAD_PER_CPU = 0.25
QUIET_POLL_S = 20.0
# The shape scripts/hygiene.py counts as a path under a home directory; held to that
# file's own by tests/test_dataset_profile.py. HOME_NAME does not match it.
HOME_PATH = re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/")
HOME_NAME = "<name>"


def _renamed(text: str) -> str:
    return HOME_PATH.sub(lambda m: f"/{m.group(0).split('/')[1]}/{HOME_NAME}/", text)


def without_home_paths(value):
    """`value` with the name of every home directory in its strings written as HOME_NAME.

    Keys too. Raises if two keys of one mapping become the same, so no row is lost.
    """
    if isinstance(value, str):
        return _renamed(value)
    if isinstance(value, list):
        return [without_home_paths(v) for v in value]
    if isinstance(value, dict):
        out = {
            _renamed(k) if isinstance(k, str) else k: without_home_paths(v)
            for k, v in value.items()
        }
        if len(out) != len(value):
            raise ValueError("two keys are the same once a home directory's name is left out")
        return out
    return value


def renamed_ids(run: dict) -> int:
    """How many test ids of a run hold HOME_NAME where a directory's name was."""
    return sum(1 for nodeid in run.get("per_test") or {} if f"/{HOME_NAME}/" in nodeid)


def _load() -> list[float] | None:
    return [round(x, 2) for x in os.getloadavg()] if hasattr(os, "getloadavg") else None


def quietness(run: dict, most: float = QUIET_MAX_WALL_OVER_CPU) -> dict | None:
    """How far a run was slowed, from its own rows: wall seconds over processor seconds.

    The test at position p of the collection ran in share p mod K (`split`), so the rows
    give each share's sums. None if the rows cannot say (no rows, or a share whose tests
    used no measurable processor time). `most` is the rule the run is judged by: the
    record's own when a record is read, this file's when one is made.
    """
    count, rows = run.get("shards"), list((run.get("per_test") or {}).values())
    if not isinstance(count, int) or count < 1 or not rows:
        return None
    cpu, wall = [0.0] * count, [0.0] * count
    for p, row in enumerate(rows):
        cpu[p % count] += row.get("cpu_s", 0.0)
        wall[p % count] += row.get("wall_s", 0.0)
    if min(cpu) <= 0.0:
        return None
    ratios = [round(w / c, 2) for w, c in zip(wall, cpu, strict=True)]
    return {
        "what": "wall seconds over processor seconds of the tests, from the rows",
        "max_wall_over_cpu": most,
        "tests_wall_s": round(sum(wall), 1),
        "wall_over_cpu": round(sum(wall) / sum(cpu), 2),
        "share_wall_over_cpu": {"least": min(ratios), "greatest": max(ratios)},
        "quiet_enough": max(ratios) <= most,
    }


def wait_for_quiet(asked_s: float, sleep=time.sleep, load=None) -> dict:
    """Wait for the one-minute load average to fall, at most `asked_s`. Runs nothing."""
    load = load or _load
    wanted = round(QUIET_START_LOAD_PER_CPU * publish._cpus(), 2)
    started = time.monotonic()
    while True:
        now = load()
        waited = time.monotonic() - started
        found = now is not None and now[0] <= wanted
        if found or waited >= asked_s:
            return {
                "asked_s": asked_s,
                "waited_s": round(waited, 1),
                "load_1m_wanted": wanted,
                "load_1m_found": None if now is None else now[0],
                "found": found,
            }
        sleep(min(QUIET_POLL_S, max(0.0, asked_s - waited)))


def input_hashes() -> dict[str, str]:
    return {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in INPUTS}


def record_json(body: dict) -> str:
    """The record's byte representation: exact compressed bytes of its JSON value.

    The measurement is the object, never its whitespace or storage envelope. The writer
    emits D352's lossless exact-byte representation, so regenerating the record cannot
    restore the repaired plain bytes while the compressed payload decodes byte for byte.
    """
    raw = (json.dumps(body, separators=(",", ":")) + "\n").encode()
    return egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, "dataset-test profile")


def moved_inputs(body: dict) -> list[str]:
    """The inputs whose bytes are not the ones the record was made with."""
    now, then = input_hashes(), body.get("inputs") or {}
    return sorted(rel for rel in set(now) | set(then) if now.get(rel) != then.get(rel))


def _run_problems(name: str, run: dict, default_timeout: int, most: float) -> list[str]:
    found = []
    per_test = run.get("per_test") or {}
    outcomes = [row.get("outcome") for row in per_test.values()]
    n = run.get("collected")
    if run.get("ok") is not True:
        found.append(f"{name}: the run is not recorded as passed")
    if run.get("problems") != []:
        found.append(f"{name}: the shares' own check found problems, or was not reached")
    if not n or len(per_test) != n:
        found.append(f"{name}: {len(per_test)} tests have a row, {n} were collected")
    if run.get("passed") != outcomes.count("passed") or run.get("skipped") != outcomes.count(
        "skipped"
    ):
        found.append(f"{name}: the counts of passed and skipped are not those of the rows")
    if outcomes.count("passed") + outcomes.count("skipped") != len(outcomes):
        found.append(f"{name}: a test is neither passed nor skipped")
    shards = run.get("per_shard") or []
    if len(shards) != run.get("shards") or sum(s.get("tests", 0) for s in shards) != n:
        found.append(f"{name}: the shares do not add up to the collection")
    if any(s.get("exit") != 0 or not s.get("finished") for s in shards):
        found.append(f"{name}: a share did not finish with exit 0")
    total = sum(row.get("cpu_s", 0.0) for row in per_test.values())
    if abs(total - (run.get("cpu_s") or 0.0)) > 0.06:
        found.append(f"{name}: cpu_s is not the sum of the tests' own")
    if run.get("finished_inside_timeout") is not True:
        found.append(f"{name}: the run outlasted its wait")
    inside = bool(run.get("finished_inside_timeout")) and run.get("wall_s", 1e99) <= default_timeout
    if run.get("finished_inside_default_timeout") is not inside:
        found.append(f"{name}: finished_inside_default_timeout is not what wall_s says")
    for key in ("load_average_before", "load_average_after"):
        if not (isinstance(run.get(key), list) and len(run[key]) == 3):
            found.append(f"{name}: {key} is not three load averages")
    during = run.get("load_average_1m_during")
    if not (
        isinstance(during, dict)
        and isinstance(during.get("samples"), int)
        and during["samples"] >= 1
        and all(isinstance(during.get(k), (int, float)) for k in ("min", "median", "max"))
        and during["min"] <= during["median"] <= during["max"]
    ):
        found.append(f"{name}: the load during the run is not recorded")
    quiet = quietness(run, most)
    if quiet is None or run.get("quiet") != quiet:
        found.append(f"{name}: quiet is not what the rows' processor and wall seconds give")
    if (run.get("test_ids") or {}).get("renamed") != renamed_ids(run):
        found.append(f"{name}: test_ids does not count the ids written without a directory's name")
    whole = run.get("children_cpu_s")
    if not isinstance(whole, (int, float)) or whole + 1.0 < (run.get("cpu_s") or 0.0):
        found.append(f"{name}: the processes' own processor seconds are fewer than their tests'")
    waited = run.get("waited_for_quiet")
    if waited is not None and not (
        isinstance(waited, dict)
        and isinstance(waited.get("found"), bool)
        and isinstance(waited.get("waited_s"), (int, float))
        and isinstance(waited.get("asked_s"), (int, float))
        and (waited["found"] or waited["waited_s"] >= waited["asked_s"])
        and (not waited["found"] or waited.get("load_1m_found", 1e99) <= waited["load_1m_wanted"])
    ):
        found.append(f"{name}: the wait for a quiet machine is not what it says it found")
    return found


def record_problems(body: dict) -> list[str]:
    """Why the record contradicts itself; empty if it does not. Reads the record alone."""
    found = []
    if body.get("written_by") != "scripts/dataset_tests_profile.py":
        found.append("written_by is not this script")
    commit = str(body.get("commit", ""))
    if not commit or commit == "unknown" or commit.endswith("-dirty"):
        found.append(f"made at {commit!r}, which is not a clean commit")
    if body.get("commit_at_start") != body.get("commit"):
        found.append("HEAD at the start is not the commit the record names")
    if HOME_PATH.search(json.dumps(body)):
        found.append("the record holds a path under a home directory")
    if set(body.get("environment") or {}) != set(ENVIRONMENT):
        found.append("environment does not name the variables this script names")
    most = (body.get("quiet_rule") or {}).get("max_wall_over_cpu")
    if not isinstance(most, (int, float)) or isinstance(most, bool) or most < 1.0:
        return [*found, "quiet_rule does not say how much slowing counts as quiet"]
    if set(body.get("inputs") or {}) != set(INPUTS):
        found.append("inputs does not name the files this script names")
    if (body.get("validator") or {}).get("failed") != []:
        found.append("the validator failed a check on the clean build, or was not timed")
    runs = body.get("runs") or {}
    memo, no_memo = runs.get("memo"), runs.get("no_memo")
    default = body.get("default_timeout_s")
    if not isinstance(memo, dict) or not isinstance(default, int):
        return [*found, "no run with the memo, or no default limit, is recorded"]
    found += _run_problems("memo", memo, default, most)
    if no_memo is None:
        if not body.get("no_memo_not_run") or body.get("comparison") is not None:
            found.append("no run without the memo, and the record does not say so alone")
        return found
    if body.get("no_memo_not_run") is not None:
        found.append("a run without the memo is recorded beside a reason for not running it")
    found += _run_problems("no_memo", no_memo, default, most)
    if body.get("comparison") != compare(memo, no_memo):
        found.append("comparison is not what the two runs' rows give")
    else:
        cmp = body["comparison"]
        if not (cmp["same_outcomes"] and cmp["same_tests_in_the_same_order"]):
            found.append("the two runs differ in a test or an outcome")
    return found


def validator_profile() -> dict:
    """Processor seconds of one validation of a clean build, by check function."""
    spent: dict[str, float] = {}
    names = [n for n in dir(gate) if n.startswith("check_")] + list(TIMED)
    originals = {n: getattr(gate, n) for n in names}

    def timed(name: str):
        fn = originals[name]

        def wrapper(*args, **kwargs):
            start = time.process_time()
            try:
                return fn(*args, **kwargs)
            finally:
                spent[name] = spent.get(name, 0.0) + time.process_time() - start

        return wrapper

    with tempfile.TemporaryDirectory(prefix="lacuna-dataset-profile-") as tmp:
        out = Path(tmp) / "dataset"
        start = time.process_time()
        build_dataset.build(out)
        build_s = time.process_time() - start
        for name in names:
            setattr(gate, name, timed(name))
        try:
            start = time.process_time()
            checks = gate.validate(out, heavy=False)
            total = time.process_time() - start
        finally:
            for name, fn in originals.items():
                setattr(gate, name, fn)
    return {
        "what": "one validate(heavy=False) of a clean build, processor seconds of this process",
        "checks": len(checks),
        "failed": [c[0] for c in checks if not c[1]],
        "build_cpu_s": round(build_s, 2),
        "validate_cpu_s": round(total, 2),
        # privacy_findings runs inside check_privacy and infer_tickets inside check_runs.
        "by_function_cpu_s": {
            k: round(v, 2) for k, v in sorted(spent.items(), key=lambda kv: -kv[1]) if v >= 0.01
        },
    }


def _children_cpu() -> float:
    t = os.times()
    return t.children_user + t.children_system


def one_run(no_memo: bool, wait_quiet_s: float | None = None) -> dict:
    waited = None if wait_quiet_s is None else wait_for_quiet(wait_quiet_s)
    if no_memo:
        os.environ["LACUNA_DATASET_TESTS_NO_MEMO"] = "1"
    else:
        os.environ.pop("LACUNA_DATASET_TESTS_NO_MEMO", None)
    before = _load()
    samples: list[float] = []
    stop = threading.Event()

    def sample() -> None:
        while True:
            now = _load()
            if now is not None:
                samples.append(now[0])
            if stop.wait(LOAD_EVERY_S):
                return

    watcher = threading.Thread(target=sample, daemon=True)
    watcher.start()
    children = _children_cpu()
    try:
        ok, tail = publish.run_tests()
    finally:
        os.environ.pop("LACUNA_DATASET_TESTS_NO_MEMO", None)
        stop.set()
        watcher.join()
    run = dict(publish.LAST_TESTS)
    run["ok"], run["tail"] = ok, tail
    # Before anything is derived from the rows: the ids the record holds are these.
    run = without_home_paths(run)
    run["test_ids"] = {
        "what": "a path under a home directory in a test id is written with "
        f"{HOME_NAME} for the directory's name; the count is of ids written so",
        "renamed": renamed_ids(run),
    }
    # Processor seconds of the pytest processes, start and collection included; the
    # publisher has waited for every one of them by now.
    run["children_cpu_s"] = round(_children_cpu() - children, 1)
    run["waited_for_quiet"] = waited
    run["quiet"] = quietness(run)
    # 1, 5 and 15 minute load averages of the whole machine, other jobs included.
    run["load_average_before"], run["load_average_after"] = before, _load()
    # The 1 minute average again, read every LOAD_EVERY_S seconds while the run went. It
    # counts this run's own processes: K shares on K idle processors read about K.
    run["load_average_1m_during"] = (
        {
            "every_s": LOAD_EVERY_S,
            "samples": len(samples),
            "min": min(samples),
            "median": round(statistics.median(samples), 2),
            "max": max(samples),
        }
        if samples
        else None
    )
    run["finished_inside_default_timeout"] = bool(
        run.get("finished_inside_timeout") and run["wall_s"] <= publish.TESTS_TIMEOUT_S
    )
    return run


def by_function(run: dict) -> dict[str, dict]:
    """Processor seconds and test count per test function, parametrized cases together."""
    out: dict[str, dict] = {}
    for nodeid, row in run["per_test"].items():
        name = nodeid.split("[", 1)[0]
        cell = out.setdefault(name, {"tests": 0, "cpu_s": 0.0})
        cell["tests"] += 1
        cell["cpu_s"] += row.get("cpu_s", 0.0)
    return {
        k: {"tests": v["tests"], "cpu_s": round(v["cpu_s"], 1)}
        for k, v in sorted(out.items(), key=lambda kv: -kv[1]["cpu_s"])
    }


def by_file(run: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for nodeid, row in run["per_test"].items():
        cell = out.setdefault(nodeid.split("::", 1)[0], {"tests": 0, "cpu_s": 0.0})
        cell["tests"] += 1
        cell["cpu_s"] += row.get("cpu_s", 0.0)
    return {k: {"tests": v["tests"], "cpu_s": round(v["cpu_s"], 1)} for k, v in out.items()}


def compare(memo: dict, no_memo: dict) -> dict:
    a = {k: v.get("outcome") for k, v in memo["per_test"].items()}
    b = {k: v.get("outcome") for k, v in no_memo["per_test"].items()}
    differing = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    return {
        "same_tests_in_the_same_order": list(a) == list(b),
        "same_outcomes": not differing,
        "differing": differing,
        "tests": len(a),
        "cpu_s": {"memo": memo["cpu_s"], "no_memo": no_memo["cpu_s"]},
        "cpu_ratio_no_memo_over_memo": (
            round(no_memo["cpu_s"] / memo["cpu_s"], 2) if memo["cpu_s"] else None
        ),
        "wall_s": {"memo": memo["wall_s"], "no_memo": no_memo["wall_s"]},
        "cpu_s_by_file": {"memo": by_file(memo), "no_memo": by_file(no_memo)},
        "cpu_s_by_test_function_top20": {
            "memo": dict(list(by_function(memo).items())[:20]),
            "no_memo": dict(list(by_function(no_memo).items())[:20]),
        },
    }


NOT_RUN = (
    "not run: --memo-only. The run without the memo is the comparator, several times the "
    "processor time of the publisher's own run; that the memo changes no answer of the "
    "validator is held by tests/test_dataset_mutations.py whether or not it is timed here."
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument(
        "--memo-only",
        action="store_true",
        help="time the phase as the publisher runs it and leave the run without the memo "
        "out, said so in the file; for a machine too busy for both",
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="run nothing: fail if the file at --out contradicts itself, or was made with "
        "other inputs than the tree's",
    )
    ap.add_argument(
        "--allow-moved",
        action="store_true",
        help="with --check: name the inputs changed since the record, and do not fail on them",
    )
    ap.add_argument(
        "--progress",
        type=Path,
        help="write what has been measured so far to this file after each stage; it is "
        "not the record, and belongs outside the tree, which must stay clean",
    )
    ap.add_argument(
        "--wait-quiet",
        type=float,
        metavar="SECONDS",
        help="before each run, wait at most this long for the one-minute load average to "
        f"fall to {QUIET_START_LOAD_PER_CPU} per processor; the record says what was found",
    )
    ap.add_argument(
        "--require-quiet",
        action="store_true",
        help="with --wait-quiet: if the load did not fall in time, run nothing more and "
        "write nothing (exit 3)",
    )
    args = ap.parse_args(argv)
    if args.require_quiet and args.wait_quiet is None:
        ap.error("--require-quiet needs --wait-quiet")
    if args.check:
        body = egp.read_json_representation(args.out)
        problems, moved = record_problems(body), moved_inputs(body)
        for line in problems:
            print(f"profile: {line}")
        for rel in moved:
            print(f"profile: {rel} is not the file the record was made with")
        if problems or (moved and not args.allow_moved):
            return 1
        print(
            f"profile: the record of {body['commit']} agrees with itself"
            + ("" if moved else " and with the tree's inputs")
        )
        return 0
    inputs, commit = input_hashes(), build_dataset.git_commit()
    if commit == "unknown" or commit.endswith("-dirty"):
        print(
            f"the tree is at {commit!r}, not a clean commit: the clean build would carry "
            "that stamp and the record would be of no commit. Nothing was run."
        )
        return 2
    environment = {name: os.environ.get(name) for name in ENVIRONMENT}

    def progress(**stages: dict | None) -> None:
        if args.progress:
            args.progress.write_text(
                json.dumps({"not_the_record": True, "commit": commit, **stages}, indent=1) + "\n"
            )

    validator = validator_profile()
    print(f"validator: {validator['validate_cpu_s']} processor s for one validation", flush=True)
    progress(validator=validator)
    if validator["failed"]:
        print(f"the validator failed on the clean build: {validator['failed']}. No test was run.")
        return 1
    if args.require_quiet:
        # Asked before anything long is run, and again by each run for itself.
        first = wait_for_quiet(args.wait_quiet)
        if not first["found"]:
            print(
                f"the one-minute load average is {first['load_1m_found']}, wanted "
                f"{first['load_1m_wanted']} or less, after {first['waited_s']} s: no test "
                "was run and nothing is written"
            )
            return 3
    memo = one_run(no_memo=False, wait_quiet_s=args.wait_quiet)
    print(f"memo:    {memo['tail']}", flush=True)
    print(f"memo:    quiet enough: {(memo.get('quiet') or {}).get('quiet_enough')}", flush=True)
    progress(validator=validator, memo=memo)
    if args.memo_only:
        no_memo, comparison = None, None
        print(f"no memo: {NOT_RUN}", flush=True)
    else:
        no_memo = one_run(no_memo=True, wait_quiet_s=args.wait_quiet)
        print(f"no memo: {no_memo['tail']}", flush=True)
        print(f"no memo: quiet enough: {(no_memo.get('quiet') or {}).get('quiet_enough')}")
        comparison = compare(memo, no_memo)
    body = {
        "written_by": "scripts/dataset_tests_profile.py",
        "written_utc": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": build_dataset.git_commit(),
        "commit_at_start": commit,
        "environment": environment,
        "python": platform.python_version(),
        "machine": {
            "system": platform.system(),
            "arch": platform.machine(),
            "cpus": publish._cpus(),
        },
        "quiet_rule": {
            "max_wall_over_cpu": QUIET_MAX_WALL_OVER_CPU,
            "start_load_per_cpu": QUIET_START_LOAD_PER_CPU,
            "what": "a run is quiet enough when no share's tests took more wall seconds "
            "than max_wall_over_cpu for each of their processor seconds",
        },
        "note": (
            "Wall seconds are of this machine at the recorded load and are not a property of "
            "the tests. cpu_s sums the processor seconds of the tests, without each pytest's "
            "start and collection."
        ),
        "default_timeout_s": publish.TESTS_TIMEOUT_S,
        "inputs": inputs,
        "validator": validator,
        "runs": {"memo": memo, "no_memo": no_memo},
        "no_memo_not_run": NOT_RUN if args.memo_only else None,
        "comparison": comparison,
    }
    if input_hashes() != inputs or body["commit"] != commit:
        print(
            f"an input or the tree changed while the runs were going (started at {commit}, "
            f"ended at {body['commit']}): no record is written"
        )
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(record_json(body))
    print(f"wrote {args.out}")
    if args.memo_only:
        return 0 if memo["ok"] else 1
    good = memo["ok"] and no_memo["ok"] and comparison["same_outcomes"]
    return 0 if good and comparison["same_tests_in_the_same_order"] else 1


if __name__ == "__main__":
    sys.exit(main())
