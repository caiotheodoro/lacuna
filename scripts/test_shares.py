#!/usr/bin/env python3
"""Check that CI's pytest shares add up to one whole green `make test`.

Collection is rerun only to compare; no test is run. Missing, unreadable, narrowed,
repeated, failed or unfinished shares are refusals, and each `MUST_PASS` test must pass."""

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
from publish_dataset import SHARDS_MAX, shard_problems, strict_commit_reports  # noqa: E402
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
    p.add_argument(
        "--strict-commit-binding",
        action="store_true",
        help="require version-3 reports clean at both ends and a clean comparison tree",
    )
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


def repo_head(root: Path) -> str | None:
    """HEAD of the git tree at `root` as one commit hash; None when git cannot say."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    head = done.stdout.strip()
    return head if done.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", head) else None


def repo_dirty(root: Path, exclude: tuple[Path, ...] = ()) -> bool | None:
    """Whether the git tree at `root` is dirty, ignoring only the report files being
    checked. None means git cannot say. The reports are evidence outputs; everything else,
    tracked or untracked, makes a strict comparison tree dirty."""

    status_args = ["status", "--porcelain"]
    exclusions = []
    for path in exclude:
        try:
            rel = path.resolve().relative_to(root.resolve())
        except (OSError, ValueError):
            continue
        exclusions.append(f":(exclude){rel.as_posix()}")
    if exclusions:
        status_args += ["--", ".", *exclusions]
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *status_args],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return None if done.returncode != 0 else bool(done.stdout.strip())


def commit_binding_problems(
    reports: list[dict | None],
    root: Path,
    strict: bool = False,
    exclude: tuple[Path, ...] = (),
) -> tuple[list[str], dict]:
    """Why the reports' commit bindings (D322/D331) are not of the tree at `root`, and
    what they say. Legacy unbound reports are never a refusal; bound to one other commit
    is a refusal, because equal test names can hide differing test bodies across commits.
    Strict evidence must have a clean git HEAD here to be compared with; otherwise a dirty
    comparison tree, rather than the commit's tree, can be what collection reads."""
    bound = sorted(
        {
            rep["commit"]["head"]
            for rep in reports
            if isinstance(rep, dict)
            and isinstance(rep.get("commit"), dict)
            and isinstance(rep["commit"].get("head"), str)
            and re.fullmatch(r"[0-9a-f]{40}", rep["commit"]["head"])
        }
    )
    here = repo_head(root)
    dirty = repo_dirty(root, exclude) if strict else None
    problems = []
    if strict and here is None:
        problems.append("strict commit evidence cannot be checked outside a git tree")
    if strict and dirty is not False:
        problems.append("strict commit evidence cannot be checked against a dirty or unknown tree")
    if here is not None and len(bound) == 1 and bound[0] != here:
        problems.append(f"the shares are of commit {bound[0][:12]}, this tree is at {here[:12]}")
    return problems, {
        "bound": bound,
        "tree": here,
        "tree_dirty": dirty,
        "strict": strict,
        "transient_edit_revert": "not excluded",
    }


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


def skip_context(skipped: list[str]) -> dict:
    """The matrix's causes of these skips; unknown stays explicit."""
    causes = optional_features.skip_causes(skipped)
    package = len(causes.get("package", []))
    unknown = len(causes.get("unknown", []))
    other = len(skipped) - package - unknown
    word = "none" if not skipped else f"package {package}, other {other}, unknown {unknown}"
    return {
        "by_test": causes,
        "package": package,
        "other": other,
        "unknown": unknown,
        "word": word,
    }


def check(
    folder: Path,
    count: int,
    collected: list[str],
    must_pass: tuple[str, ...] | None = None,
    root: Path | None = None,
    require_strict_commit: bool = False,
) -> tuple[list[str], dict]:
    """Why the reports in `folder` are not `collected` run whole and green in `count`
    shares (empty if they are), and what they say, for the last line and --summary."""
    reports, problems = read_reports(folder, count)
    strict = require_strict_commit or strict_commit_reports(reports)
    problems += shard_problems(
        collected,
        reports,
        exit_codes(reports),
        split=share_by_file,
        require_strict_commit=strict,
    )
    problems += must_pass_problems(reports, MUST_PASS if must_pass is None else must_pass)
    here = ROOT if root is None else root
    binding_problems, binding = commit_binding_problems(
        reports,
        here,
        strict=strict,
        exclude=tuple(folder / f"share-{i}.json" for i in range(count)),
    )
    problems += binding_problems
    results = {k: v for rep in reports if rep for k, v in (rep.get("results") or {}).items()}
    outcomes = [row.get("outcome") for row in results.values()]
    skipped = sorted(k for k, row in results.items() if row.get("outcome") == "skipped")
    found = {
        "shares": count,
        "collected": len(collected),
        "commit": binding,
        "with_an_outcome": len(results),
        "passed": outcomes.count("passed"),
        "skipped": skipped,
        "skip_causes": skip_context(skipped),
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
    problems, found = check(
        args.check, args.shares, collected, require_strict_commit=args.strict_commit_binding
    )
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
    bound = found["commit"]["bound"]
    commit = f"commit {bound[0][:12]}" if len(bound) == 1 else "commit unbound"
    commit += " strict-endpoint-clean" if found["commit"]["strict"] else " legacy"
    print(
        f"TEST SHARES: PASS ({found['passed']} passed, {len(found['skipped'])} skipped, all "
        f"{found['collected']} collected, each run once, in {args.shares} shares; "
        f"{commit}; skip causes: {found['skip_causes']['word']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
