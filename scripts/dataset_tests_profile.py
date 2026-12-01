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
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_dataset  # noqa: E402
import publish_dataset as publish  # noqa: E402
import validate_dataset as gate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "dataset_tests" / "profile.json"
TIMED = ("privacy_findings", "infer_tickets")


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


def one_run(no_memo: bool) -> dict:
    if no_memo:
        os.environ["LACUNA_DATASET_TESTS_NO_MEMO"] = "1"
    else:
        os.environ.pop("LACUNA_DATASET_TESTS_NO_MEMO", None)
    try:
        ok, tail = publish.run_tests()
    finally:
        os.environ.pop("LACUNA_DATASET_TESTS_NO_MEMO", None)
    run = dict(publish.LAST_TESTS)
    run["ok"], run["tail"] = ok, tail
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
    args = ap.parse_args(argv)

    validator = validator_profile()
    print(f"validator: {validator['validate_cpu_s']} processor s for one validation", flush=True)
    memo = one_run(no_memo=False)
    print(f"memo:    {memo['tail']}", flush=True)
    if args.memo_only:
        no_memo, comparison = None, None
        print(f"no memo: {NOT_RUN}", flush=True)
    else:
        no_memo = one_run(no_memo=True)
        print(f"no memo: {no_memo['tail']}", flush=True)
        comparison = compare(memo, no_memo)
    body = {
        "written_by": "scripts/dataset_tests_profile.py",
        "written_utc": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": build_dataset.git_commit(),
        "python": platform.python_version(),
        "machine": {
            "system": platform.system(),
            "arch": platform.machine(),
            "cpus": publish._cpus(),
        },
        "note": (
            "Wall seconds are of this machine at the recorded load and are not a property of "
            "the tests. cpu_s sums the processor seconds of the tests, without each pytest's "
            "start and collection."
        ),
        "default_timeout_s": publish.TESTS_TIMEOUT_S,
        "validator": validator,
        "runs": {"memo": memo, "no_memo": no_memo},
        "no_memo_not_run": NOT_RUN if args.memo_only else None,
        "comparison": comparison,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(body, indent=1) + "\n")
    print(f"wrote {args.out}")
    if args.memo_only:
        return 0 if memo["ok"] else 1
    good = memo["ok"] and no_memo["ok"] and comparison["same_outcomes"]
    return 0 if good and comparison["same_tests_in_the_same_order"] else 1


if __name__ == "__main__":
    sys.exit(main())
