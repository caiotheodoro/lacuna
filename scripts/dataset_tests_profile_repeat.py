#!/usr/bin/env python3
"""Two records of the dataset tests, timed, read against each other.

    uv run python scripts/dataset_tests_profile_repeat.py            # rewrite the comparison
    uv run python scripts/dataset_tests_profile_repeat.py --check    # run nothing: fail if the
                                                                     # committed one is not what
                                                                     # the two records give

Runs no test and measures nothing. D220.

`artifacts/dataset_tests/profile_eight_shares.json` is the record `make
dataset-tests-profile` wrote at `a729ad9`, byte for byte as it was on file as
`artifacts/dataset_tests/profile.json` when the second record was made (D225: the
integration of the wave moved two hashed inputs, so the profile was run again and that
name now holds a record of other files, which this comparison would refuse). It is
the publisher's phase in the publisher's own count of shares. Its document said of itself
"one run of each kind, no repeat", and deals its rows again to other counts of shares by
arithmetic (`other_share_counts` of `scripts/dataset_tests_profile_doc.py`), with the
words "not run". `artifacts/dataset_tests/profile_one_share.json` is a second record by
the same profiler of the same hashed inputs, made with LACUNA_DATASET_TESTS_SHARDS=1:
one pytest process, every test in it. It is a repeat of the two runs in another count of
shares, and the one run the arithmetic had named and not made.

What is written to `artifacts/dataset_tests/repeat.json`, all of it arithmetic on the two
records:

- whether the two are records of the same thing: each agrees with itself
  (`record_problems` of the profiler), the hashed inputs are the same files, the tests
  are the same in the same order, and every test has one outcome in all four runs;
- for each kind of run, the processor seconds, wall seconds and verdicts of both records
  and the ratio of the processor seconds; and, over the tests that took at least
  FLOOR_CPU_S processor seconds in the first record, how far a test's processor seconds
  differ between the records (the difference over the first record's figure);
- `dealt_again`: what the first record's rows give when dealt to one share, beside what
  one share took. The first record's docstring says the rows without the memo do not
  depend on the process that ran them, and that the rows with the memo, dealt to more
  processes, give too small a figure; read the other way, a single process fills the
  memo once, so the rows of several processes summed should not be under what one
  process takes. `one_share_over_dealt` is the measured figure over the dealt one. No
  threshold is set on it and no verdict is drawn here: it is one repeat on one machine
  that was doing other work.

The comparison is refused (exit 1, nothing written) if either record contradicts itself,
if their hashed inputs differ (they are then records of different tests), or if the
second was not made in one share. It is not refused when a test's outcome or processor
time differs: that is what it is for, and it says so.

Whether either record is a record of the tree in front of you is not asked here:
`scripts/dataset_tests_profile_staleness.py [--record PATH]` computes it (D203).
`--check` does fail if a record's bytes are not the ones the comparison was written from.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dataset_tests_profile as profile  # noqa: E402
import dataset_tests_profile_doc as doc  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIRST = ROOT / "artifacts" / "dataset_tests" / "profile_eight_shares.json"
SECOND = ROOT / "artifacts" / "dataset_tests" / "profile_one_share.json"
OUT = ROOT / "artifacts" / "dataset_tests" / "repeat.json"
KINDS = ("memo", "no_memo")
# A test under this many processor seconds in the first record is left out of the
# per-test differences: its figure is mostly the clock's grain.
FLOOR_CPU_S = 0.5


def _named(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return path.name


def _about(path: Path, body: dict) -> dict:
    memo = body["runs"]["memo"]
    return {
        "path": _named(path),
        "sha256": hashlib.sha256(egp.read_json_payload(path)[0]).hexdigest(),
        "commit": body.get("commit"),
        "written_utc": body.get("written_utc"),
        "shards": memo.get("shards"),
        "environment": body.get("environment"),
        "python": body.get("python"),
        "machine": body.get("machine"),
        "waited_for_quiet": memo.get("waited_for_quiet"),
    }


def refusals(first: dict, second: dict) -> list[str]:
    """Why the two are not read against each other; empty if they are."""
    found = [f"the first record: {p}" for p in profile.record_problems(first)]
    found += [f"the second record: {p}" for p in profile.record_problems(second)]
    if found:
        return found
    a, b = first["inputs"], second["inputs"]
    moved = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    if moved:
        found.append("the two records hash different files: " + ", ".join(moved))
    for name in KINDS:
        if not (first["runs"].get(name) and second["runs"].get(name)):
            found.append(f"a record has no run `{name}`")
        elif second["runs"][name].get("shards") != 1:
            found.append(f"the second record's run `{name}` was not made in one share")
    return found


def _ratio(a: float, b: float, places: int = 3) -> float | None:
    return round(a / b, places) if b else None


def _per_test(first: dict, second: dict) -> dict:
    """How far a test's processor seconds differ, over the tests both runs hold that took
    at least FLOOR_CPU_S in the first: (second - first) / first, and its size."""
    a, b = first["per_test"], second["per_test"]
    rel = [
        (b[k].get("cpu_s", 0.0) - row["cpu_s"]) / row["cpu_s"]
        for k, row in a.items()
        if k in b and row.get("cpu_s", 0.0) >= FLOOR_CPU_S
    ]
    if not rel:
        return {"floor_cpu_s": FLOOR_CPU_S, "tests": 0}
    size = sorted(abs(x) for x in rel)
    return {
        "floor_cpu_s": FLOOR_CPU_S,
        "tests": len(rel),
        "second_lower": sum(x < 0 for x in rel),
        "second_higher": sum(x > 0 for x in rel),
        "relative_difference": {
            "median": round(statistics.median(rel), 3),
            "least": round(min(rel), 3),
            "greatest": round(max(rel), 3),
        },
        "size_of_relative_difference": {
            "median": round(statistics.median(size), 3),
            "nine_in_ten_under": round(size[min(len(size) - 1, (9 * len(size)) // 10)], 3),
            "greatest": round(size[-1], 3),
        },
    }


def _kind(name: str, first: dict, second: dict) -> dict:
    a, b = first["runs"][name], second["runs"][name]

    def both(key: str, inside: str | None = None):
        def get(run):
            got = run.get(inside) or {} if inside else run
            return got.get(key)

        return {"first": get(a), "second": get(b)}

    return {
        "shards": both("shards"),
        "collected": both("collected"),
        "passed": both("passed"),
        "skipped": both("skipped"),
        "ok": both("ok"),
        "cpu_s": both("cpu_s"),
        "cpu_s_second_over_first": _ratio(b["cpu_s"], a["cpu_s"]),
        "children_cpu_s": both("children_cpu_s"),
        "wall_s": both("wall_s"),
        "wall_over_cpu": both("wall_over_cpu", "quiet"),
        "quiet_enough": both("quiet_enough", "quiet"),
        "finished_inside_default_timeout": both("finished_inside_default_timeout"),
        "cpu_s_by_file": {"first": profile.by_file(a), "second": profile.by_file(b)},
        "per_test_cpu": _per_test(a, b),
    }


def _dealt_again(first: dict, second: dict) -> dict:
    """The first record's rows dealt to one share, beside what one share took."""
    out = {
        "what": "the first record's rows dealt to one share by "
        "scripts/dataset_tests_profile_doc.py (arithmetic), beside the second record's "
        "run in one share (measured); no threshold is set on the ratio",
    }
    for name in KINDS:
        dealt = doc._greatest_share_cpu(first["runs"][name], 1)
        took = second["runs"][name]["cpu_s"]
        out[name] = {
            "first_rows_dealt_to_one_share_cpu_s": dealt,
            "one_share_cpu_s": took,
            "one_share_over_dealt": _ratio(took, dealt),
            "one_share_is_not_over_dealt": took <= dealt,
        }
    return out


def comparison(first: dict, second: dict, first_path: Path = FIRST, second_path: Path = SECOND):
    """The comparison; raises ValueError with the reasons if it is refused."""
    found = refusals(first, second)
    if found:
        raise ValueError("; ".join(found))
    runs = {
        "first.memo": first["runs"]["memo"],
        "first.no_memo": first["runs"]["no_memo"],
        "second.memo": second["runs"]["memo"],
        "second.no_memo": second["runs"]["no_memo"],
    }
    order = [list(r["per_test"]) for r in runs.values()]
    ids = sorted({k for o in order for k in o})
    outcomes = {k: [r["per_test"].get(k, {}).get("outcome") for r in runs.values()] for k in ids}
    differing = sorted(k for k, got in outcomes.items() if len(set(got)) != 1)
    default = first["default_timeout_s"]
    return {
        "written_by": "scripts/dataset_tests_profile_repeat.py",
        "what": "arithmetic on two records of scripts/dataset_tests_profile.py; nothing is "
        "measured here. One repeat, on one machine that was doing other work: wall seconds "
        "are that machine's at the recorded load, and no verdict is drawn from a ratio",
        "first": _about(first_path, first),
        "second": _about(second_path, second),
        "same_hashed_inputs": True,
        "same_python": first.get("python") == second.get("python"),
        "same_default_timeout_s": default == second["default_timeout_s"],
        "tests": len(ids),
        "same_tests_in_the_same_order_in_all_four_runs": all(o == order[0] for o in order),
        "same_outcomes_in_all_four_runs": not differing,
        "differing": {k: dict(zip(runs, outcomes[k], strict=True)) for k in differing},
        "validator_validate_cpu_s": {
            "first": (first.get("validator") or {}).get("validate_cpu_s"),
            "second": (second.get("validator") or {}).get("validate_cpu_s"),
        },
        "runs": {name: _kind(name, first, second) for name in KINDS},
        "cpu_ratio_no_memo_over_memo": {
            "first": first["comparison"]["cpu_ratio_no_memo_over_memo"],
            "second": second["comparison"]["cpu_ratio_no_memo_over_memo"],
        },
        "dealt_again": _dealt_again(first, second),
    }


def text(body: dict) -> str:
    """The comparison's exact compressed representation; its payload is canonical JSON."""
    raw = (json.dumps(body, indent=1) + "\n").encode()
    return egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, "dataset-test repeat")


def said(body: dict) -> list[str]:
    a, b = body["first"], body["second"]
    out = [
        f"repeat: {a['path']} (commit {a['commit']}, {a['shards']} shares) and "
        f"{b['path']} (commit {b['commit']}, {b['shards']} share): the same hashed inputs",
        f"repeat: {body['tests']} tests; the same in the same order in all four runs: "
        f"{body['same_tests_in_the_same_order_in_all_four_runs']}; one outcome each in all "
        f"four: {body['same_outcomes_in_all_four_runs']}",
    ]
    for name in KINDS:
        run, dealt = body["runs"][name], body["dealt_again"][name]
        out.append(
            f"repeat: `{name}`: processor s {run['cpu_s']['first']} and {run['cpu_s']['second']} "
            f"(second over first {run['cpu_s_second_over_first']}); one share over the first's "
            f"rows dealt to one share {dealt['one_share_over_dealt']}; quiet enough "
            f"{run['quiet_enough']['first']} and {run['quiet_enough']['second']}; inside the "
            f"default limit {run['finished_inside_default_timeout']['first']} and "
            f"{run['finished_inside_default_timeout']['second']}"
        )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--first", type=Path, default=FIRST)
    ap.add_argument("--second", type=Path, default=SECOND)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument(
        "--check",
        action="store_true",
        help="run nothing and write nothing: fail if the file at --out is not what the two "
        "records give",
    )
    args = ap.parse_args(argv)
    for path in (args.first, args.second):
        if not path.is_file():
            print(f"repeat: {path} is not on file: nothing to read against the other")
            return 1
    try:
        body = comparison(
            egp.read_json_representation(args.first),
            egp.read_json_representation(args.second),
            args.first,
            args.second,
        )
    except ValueError as err:
        print(f"repeat: refused: {err}")
        return 1
    if args.check:
        if not args.out.is_file():
            print(f"repeat: {args.out} is not on file")
            return 1
        if args.out.read_text() != text(body):
            print(f"repeat: {_named(args.out)} is not what the two records give: write it again")
            return 1
        print(f"repeat: {_named(args.out)} is what the two records give")
        print("\n".join(said(body)))
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text(body))
    print("\n".join(said(body)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
