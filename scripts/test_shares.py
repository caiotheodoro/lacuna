#!/usr/bin/env python3
"""Check that the shares CI ran add up to one whole green run of `make test`.

  uv run python scripts/test_shares.py --check .test-shares --shares 4

The workflow runs the folder `tests/` as K pytest processes on K machines, each started by
`make test-share SHARE=I`: the file at position f among the files of pytest's collection
runs in share f mod K, every test of it (`scripts/pytest_shard.py --shard-by file`, the
plugin the publisher uses), and each share writes `share-I.json`, what it collected and
what it ran. No share knows what the others did. This
script is the step that does: it collects the folder again, here and now, and passes only
if the reports are those of K shares of that collection, every test of it run once, by its
own share, none failed, every share finished and exited 0 (`shard_problems` of
`scripts/publish_dataset.py`, the publisher's check, given the split by file, which is
recomputed here from the collection and not taken from a report), and the tests named in
`MUST_PASS` passed and were not skipped.

Nothing absent is read as fine. A report that is missing or unreadable, one of another K,
a file in the folder that is no share's, a share with no exit status and a collection that
fails are each a refusal. It starts no test: the only pytest it runs collects.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import optional_features  # noqa: E402
from publish_dataset import SHARDS_MAX, shard_problems  # noqa: E402
from pytest_shard import share_by_file  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# A skip of one of these is a refusal: each runs other tests itself, so skipped it would
# leave them unrun with pytest's exit status 0.
MUST_PASS = (
    "tests/test_mutations_in_validate.py::"
    "test_every_dataset_mutation_test_runs_once_and_passes_in_shares",
)
_NAME = re.compile(r"share-(0|[1-9][0-9]*)\.json")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    p.add_argument(
        "--check", type=Path, required=True, metavar="DIR", help="where share-I.json are"
    )
    p.add_argument("--shares", type=int, required=True, metavar="K", help="how many shares ran")
    p.add_argument("--summary", type=Path, default=None, help="write what was found, as JSON")
    return p.parse_args(argv)


def collect(root: Path = ROOT) -> tuple[list[str], str]:
    """The collection of the folder as `make test-share` sees it, and why not if it failed."""
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    env["PYTHONPATH"] = os.pathsep.join([str(root / "src"), str(Path(__file__).resolve().parent)])
    with tempfile.TemporaryDirectory(prefix="lacuna-test-shares-") as scratch:
        report = Path(scratch) / "collect.json"
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "pytest_shard"]
        cmd += ["--collect-only", "--shard", "0/1", "--shard-by", "file"]
        cmd += ["--shard-report", str(report)]
        done = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True)
        try:
            collected = json.loads(report.read_text()).get("collected") or []
        except (OSError, ValueError):
            collected = []
    if done.returncode != 0 or not collected:
        last = (done.stdout.strip().splitlines() or ["no output"])[-1]
        return [], f"collection failed (pytest exited {done.returncode}): {last}"
    return collected, ""


def read_reports(folder: Path, count: int) -> tuple[list[dict | None], list[str]]:
    """The report of each share 0..count-1 (None if absent or unreadable), and what else
    is wrong with the folder."""
    problems = []
    reports: list[dict | None] = []
    for i in range(count):
        try:
            body = json.loads((folder / f"share-{i}.json").read_text())
        except (OSError, ValueError):
            body = None
        reports.append(body if isinstance(body, dict) else None)
    present = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
    if not folder.is_dir():
        problems.append(f"{folder} is not a folder of reports")
    for i, body in enumerate(reports):
        if body is not None and body.get("by") != "file":
            problems.append(f"share {i}/{count}: split by {body.get('by')!r}, not by file")
    for name in present:
        m = _NAME.fullmatch(name)
        if m is None or int(m.group(1)) >= count:
            problems.append(f"{name} is not the report of one of {count} shares")
    return reports, problems


def exit_codes(reports: list[dict | None]) -> list[int]:
    """Each share's pytest exit status as its report has it; anything but a whole number
    there (a share stopped before its session ended has none) counts as a failure."""
    codes = []
    for rep in reports:
        code = (rep or {}).get("exitstatus")
        codes.append(code if type(code) is int else 1)
    return codes


def must_pass_problems(reports: list[dict | None], must_pass: tuple[str, ...]) -> list[str]:
    results = {k: v for rep in reports if rep for k, v in (rep.get("results") or {}).items()}
    out = []
    for nodeid in must_pass:
        outcome = (results.get(nodeid) or {}).get("outcome")
        if outcome != "passed":
            out.append(f"{nodeid}: {outcome or 'not run'}, and it must pass")
    return out


def feature_problems(reports: list[dict | None]) -> list[str]:
    """Why a share's report does not say which optional features it had."""
    out = []
    for i, rep in enumerate(reports):
        if rep is None:
            continue
        state = rep.get("optional_features")
        if not isinstance(state, dict) or not isinstance(state.get("features"), dict):
            out.append(f"share {i}/{len(reports)}: no reading of the optional features")
    return out


def feature_summary(reports: list[dict | None]) -> dict:
    """The optional-feature reading of each share, for the summary and the last line."""
    rows = []
    for i, rep in enumerate(reports):
        state = (rep or {}).get("optional_features")
        rows.append(
            {
                "index": i,
                "state": state if isinstance(state, dict) else None,
                "word": optional_features.feature_word(state, "not recorded"),
            }
        )
    words = [r["word"] for r in rows]
    return {
        "per_share": rows,
        "word": words[0]
        if words and all(w == words[0] for w in words)
        else "; ".join(f"share {r['index']}: {r['word']}" for r in rows),
    }


def skip_context(skipped: list[str]) -> dict:
    """The matrix's causes of the skips, as counts and by test."""
    causes = optional_features.skip_causes(skipped)
    package = len(causes.get("package", []))
    unknown = len(causes.get("unknown", []))
    return {
        "by_test": causes,
        "package": package,
        "fixed": len(skipped) - package - unknown,
        "unknown": unknown,
        "word": "none"
        if not skipped
        else f"package {package}, fixed {len(skipped) - package - unknown}, unknown {unknown}",
    }


def check(
    folder: Path, count: int, collected: list[str], must_pass: tuple[str, ...] | None = None
) -> tuple[list[str], dict]:
    """Why the reports in `folder` are not `collected` run whole and green in `count`
    shares (empty if they are), and what they say, for the last line and --summary."""
    reports, problems = read_reports(folder, count)
    problems += shard_problems(collected, reports, exit_codes(reports), split=share_by_file)
    problems += must_pass_problems(reports, MUST_PASS if must_pass is None else must_pass)
    problems += feature_problems(reports)
    results = {k: v for rep in reports if rep for k, v in (rep.get("results") or {}).items()}
    outcomes = [row.get("outcome") for row in results.values()]
    skipped = sorted(k for k, row in results.items() if row.get("outcome") == "skipped")
    found = {
        "shares": count,
        "collected": len(collected),
        "with_an_outcome": len(results),
        "passed": outcomes.count("passed"),
        "skipped": skipped,
        "skip_causes": skip_context(skipped),
        "optional_features": feature_summary(reports),
        "not_passed_or_skipped": sorted(
            k for k, row in results.items() if row.get("outcome") not in ("passed", "skipped")
        ),
        "per_share": [
            {
                "index": i,
                "report": rep is not None,
                "finished": bool((rep or {}).get("finished")),
                "exit": (rep or {}).get("exitstatus"),
                "tests": len((rep or {}).get("results") or {}),
                "cpu_s": round(_total(rep, "cpu_s"), 1),
                "wall_s": round(_total(rep, "wall_s"), 1),
            }
            for i, rep in enumerate(reports)
        ],
        "problems": problems,
    }
    return problems, found


def _total(rep: dict | None, key: str) -> float:
    return sum(float(row.get(key) or 0.0) for row in ((rep or {}).get("results") or {}).values())


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not 1 <= args.shares <= SHARDS_MAX:
        print(f"test-shares: --shares must be from 1 to {SHARDS_MAX}", file=sys.stderr)
        return 2
    collected, why = collect()
    problems, found = check(args.check, args.shares, collected)
    if why:
        problems.insert(0, why)
        found["problems"] = problems
    if args.summary is not None:
        args.summary.write_text(json.dumps(found, indent=1) + "\n")
    for row in found["per_share"]:
        print(
            f"share {row['index']}/{args.shares}: {row['tests']} tests, exit {row['exit']}, "
            f"{row['wall_s']:.0f} s in tests ({row['cpu_s']:.0f} s of processor)"
        )
    cause_of = {
        test_id: cause
        for cause, test_ids in found["skip_causes"]["by_test"].items()
        for test_id in test_ids
    }
    for nodeid in found["skipped"]:
        print(f"skipped: {nodeid} ({cause_of.get(nodeid, 'unknown')})")
    if problems:
        for line in problems:
            print(f"test-shares: {line}", file=sys.stderr)
        print(f"TEST SHARES: FAIL ({len(problems)} found)", file=sys.stderr)
        return 1
    print(
        f"TEST SHARES: PASS ({found['passed']} passed, {len(found['skipped'])} skipped, all "
        f"{found['collected']} collected, each run once, in {args.shares} shares; "
        f"optional features: {found['optional_features']['word']}; "
        f"skip causes: {found['skip_causes']['word']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
