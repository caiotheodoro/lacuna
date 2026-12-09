#!/usr/bin/env python3
"""Check dataset/ from scratch and show what would be uploaded. Dry run by default.

  uv run --group dataset python scripts/publish_dataset.py              # dry run
  uv run --group dataset python scripts/publish_dataset.py --dry-run    # the same

A real upload needs --yes-upload, typed by the person who decided to publish.
The repo is private unless --public is passed as well. With --expect-hub-head COMMIT the
upload is refused unless the Hub's `main` is at that commit, here before anything is sent
and by the Hub when it takes the commit: a rehearsal read against one state of the Hub
is not carried out against another (D180).

Nothing from an earlier run is trusted. In order, and any failure stops it:
1. this script's own release check (no transcript, no provider reasoning text),
   which does not depend on the validator;
2. the dataset tests, run now, every one of them, in several pytest processes side by
   side (`run_tests`; --tests-report writes what each process ran and how long it took);
3. the validator, run now, including the `datasets` load;
4. the privacy scan again, on the bytes about to leave;
5. the card must have been built from the current HEAD with a clean tree.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_dataset import git_commit  # noqa: E402
from endpoint_boundary import (  # noqa: E402
    STRICT_COMMIT_KEYS,
    STRICT_REPORT_KEYS,
    STRICT_RESULT_KEYS,
    STRICT_SHARD_KEYS,
    loads_without_duplicate_keys,
)
from validate_dataset import DATASET, check_privacy, report, validate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPO = "caiotheodoro/lacuna-capture-histories"
TESTS = ("tests/test_dataset.py", "tests/test_dataset_mutations.py")
# The suite validates a build once per mutation, and run in one process it outlasted this
# limit on a busy machine (D130). It is now run in shares (below), under the same limit for
# the whole of it. The environment may lengthen the wait (LACUNA_DATASET_TESTS_TIMEOUT,
# seconds) and cannot shorten it or skip the tests.
TESTS_TIMEOUT_S = 1800
# How many pytest processes the tests are dealt to, at most. The test at position p of
# pytest's collection goes to process p mod K (scripts/pytest_shard.py), so the split is
# fixed by the tree. LACUNA_DATASET_TESTS_SHARDS picks K between 1 and SHARDS_MAX; whatever
# K is, every collected test is run once, and `shard_problems` fails the phase otherwise.
SHARDS_DEFAULT_MAX = 8
SHARDS_MAX = 32
# Written here, not imported: the release check must not share code with the
# validator it backs up.
_REASONING_KEY = re.compile(r'\\*"reasoning_content\\*"\s*:')
_COMMIT = re.compile(r"[0-9a-f]{40}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="list what would go up (default)")
    mode.add_argument("--yes-upload", action="store_true", help="create the repo and upload")
    vis = ap.add_mutually_exclusive_group()
    vis.add_argument("--private", action="store_true", help="private repo (default)")
    vis.add_argument("--public", action="store_true", help="public repo")
    ap.add_argument("--repo", default=REPO)
    ap.add_argument(
        "--expect-hub-head",
        metavar="COMMIT",
        help="with --yes-upload: refuse unless the Hub's main is at this commit (40 hex)",
    )
    ap.add_argument("--dataset-dir", type=Path, default=DATASET)
    ap.add_argument(
        "--tests-report",
        type=Path,
        help="write what each test process ran, with outcomes and times, to this JSON file",
    )
    args = ap.parse_args(argv)
    args.dry_run = not args.yes_upload
    args.private = not args.public
    if args.expect_hub_head is not None:
        if args.dry_run:
            ap.error("--expect-hub-head goes with --yes-upload: a dry run reads no Hub")
        if not _COMMIT.fullmatch(args.expect_hub_head):
            ap.error("--expect-hub-head takes a whole commit id of the Hub, 40 hex digits")
    return args


def release_blockers(folder: Path) -> list[str]:
    """Transcripts or provider reasoning anywhere in the folder. Independent of the validator."""
    found = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(folder))
        text = p.read_text(errors="replace")
        if "transcript" in p.name.lower():
            found.append(f"{rel}: a transcript file")
        if _REASONING_KEY.search(text):
            found.append(f"{rel}: provider reasoning (a reasoning_content key)")
        if p.suffix == ".jsonl":
            for line in text.splitlines():
                row = json.loads(line) if line.strip() else {}
                if "transcript" in row or row.get("transcripts_included") is True:
                    found.append(f"{rel}: a transcript in a row")
                    break
    return found


def tests_timeout() -> int:
    """Seconds the dataset tests may take. A slower machine may raise it, never skip them."""
    return max(TESTS_TIMEOUT_S, int(os.environ.get("LACUNA_DATASET_TESTS_TIMEOUT", "0") or 0))


def _cpus() -> int:
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:  # not Linux
        return os.cpu_count() or 1


def tests_shards() -> int:
    """How many pytest processes share the tests. The count changes the wait, not the tests."""
    text = os.environ.get("LACUNA_DATASET_TESTS_SHARDS", "").strip()
    if not text:
        return max(1, min(SHARDS_DEFAULT_MAX, _cpus()))
    if not text.isdigit() or not 1 <= int(text) <= SHARDS_MAX:
        raise SystemExit(
            f"LACUNA_DATASET_TESTS_SHARDS must be a whole number from 1 to {SHARDS_MAX}, "
            f"got {text!r}"
        )
    return int(text)


def report_version(rep: dict | None) -> int | None:
    """A share report's schema version: absent means the original version 1. Anything
    that is not exactly an int is unknown, never read as a version it is not."""

    if not isinstance(rep, dict):
        return None
    version = rep.get("version", 1)
    return version if type(version) is int else None


def strict_commit_reports(reports: list[dict | None]) -> bool:
    """Whether version-3 strict commit evidence is present. One strict report makes the
    folder strict: a legacy report beside it cannot carry the same proof."""

    return any(report_version(rep) == 3 for rep in reports)


def version_problems(reports: list[dict | None]) -> list[str]:
    """Unsupported report schemas. Versions 1 and 2 are historical legacy evidence and
    version 3 is strict commit evidence; a later schema is for a newer checker to read."""

    problems = []
    count = len(reports)
    for i, rep in enumerate(reports):
        if rep is None:
            continue
        version = report_version(rep)
        if version not in (1, 2, 3):
            problems.append(
                f"share {i}/{count}: report version {rep.get('version')!r} is not supported"
            )
    return problems


def strict_commit_problems(reports: list[dict | None]) -> list[str]:
    """Why reports do not meet the version-3 strict endpoint contract (D331, D365).
    The contract is deliberately not retroactive: versions 1 and 2 may remain unbound or
    dirty when strict evidence was not requested, but a strict folder contains only
    version-3 reports, each bound to one commit and clean at both session ends. Every
    object of the strict report has an exact key set: there is nowhere for a monitor claim,
    continuous-integrity claim or edit-and-revert exclusion to hide inside evidence this
    checker accepts."""

    problems = []
    count = len(reports)
    for i, rep in enumerate(reports):
        if rep is None:
            continue
        version = report_version(rep)
        if version != 3:
            problems.append(
                f"share {i}/{count}: strict commit evidence needs report version 3, got {version!r}"
            )
            continue
        if set(rep) != STRICT_REPORT_KEYS:
            missing = sorted(STRICT_REPORT_KEYS - set(rep))
            extra = sorted(set(rep) - STRICT_REPORT_KEYS)
            problems.append(
                f"share {i}/{count}: strict endpoint report keys differ "
                f"(missing {missing}, extra {extra})"
            )
        shard = rep.get("shard")
        if isinstance(shard, dict) and set(shard) != STRICT_SHARD_KEYS:
            missing = sorted(STRICT_SHARD_KEYS - set(shard))
            extra = sorted(set(shard) - STRICT_SHARD_KEYS)
            problems.append(
                f"share {i}/{count}: strict endpoint shard keys differ "
                f"(missing {missing}, extra {extra})"
            )
        results = rep.get("results")
        if isinstance(results, dict):
            bad_rows = sum(
                not isinstance(row, dict) or set(row) != STRICT_RESULT_KEYS
                for row in results.values()
            )
            if bad_rows:
                problems.append(
                    f"share {i}/{count}: {bad_rows} strict endpoint result rows have bad keys"
                )
        if "commit" not in rep:
            problems.append(f"share {i}/{count}: strict commit evidence has no commit binding")
            continue
        commit = rep.get("commit")
        if not isinstance(commit, dict):
            continue  # shard_problems already names the malformed binding.
        if set(commit) != STRICT_COMMIT_KEYS:
            missing = sorted(STRICT_COMMIT_KEYS - set(commit))
            extra = sorted(set(commit) - STRICT_COMMIT_KEYS)
            problems.append(
                f"share {i}/{count}: strict endpoint commit keys differ "
                f"(missing {missing}, extra {extra})"
            )
        head = commit.get("head")
        if not isinstance(head, str) or not _COMMIT.fullmatch(head):
            problems.append(
                f"share {i}/{count}: strict commit evidence is unbound or not one commit hash"
            )
            continue
        if commit.get("dirty") is not False:
            problems.append(
                f"share {i}/{count}: strict commit evidence starts with a dirty or unknown tree"
            )
        if commit.get("end_head") != head:
            problems.append(
                f"share {i}/{count}: strict commit evidence has no same-HEAD finish binding"
            )
        if commit.get("end_dirty") is not False:
            problems.append(
                f"share {i}/{count}: strict commit evidence finishes with a dirty or unknown tree"
            )
    return problems


def shard_problems(
    collected: list[str],
    reports: list[dict | None],
    codes: list[int],
    split=None,
    require_strict_commit: bool = False,
) -> list[str]:
    """Why the shares do not add up to one green run of `collected`; empty if they do.

    The split is recomputed here (position p belongs to share p mod K) and not taken from
    the plugin: each share must have seen the same collection, run exactly its own tests
    and no other, passed or skipped each, and exited 0.

    `split(collected, i, count)`, if given, is another rule for the tests due to share i
    (scripts/test_shares.py passes the split by file CI uses, D170). The publisher gives
    none and its rule is the one above.

    Bound reports (`commit.head`, D322) must carry one whole commit hash each and agree
    on it. In legacy versions 1 and 2 a report without the field is unbound and never a
    refusal here. Version 3 is strict evidence (D331): its presence makes the whole
    folder strict, as does `require_strict_commit`, and strict evidence is version 3 in
    every share, bound, and clean at both session ends.
    """
    count = len(reports)
    problems = version_problems(reports)
    if require_strict_commit or strict_commit_reports(reports):
        problems += strict_commit_problems(reports)
    heads = set()
    for i, rep in enumerate(reports):
        if not isinstance(rep, dict) or "commit" not in rep:
            continue
        commit = rep.get("commit")
        if not isinstance(commit, dict):
            problems.append(f"share {i}/{count}: the commit binding is not one object")
            continue
        head = commit.get("head")
        if head is None:
            continue
        if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head):
            problems.append(f"share {i}/{count}: commit head {head!r} is not a commit hash")
        else:
            heads.add(head)
    if len(heads) > 1:
        problems.append("the shares are not of one commit")
    if not collected:
        problems.append("no test was collected, which is never a pass")
    if len(set(collected)) != len(collected):
        problems.append("a test id is collected twice")
    ran: list[str] = []
    for i, (rep, code) in enumerate(zip(reports, codes, strict=True)):
        name = f"share {i}/{count}"
        if code != 0:
            problems.append(f"{name}: pytest exited {code}")
        if rep is None:
            problems.append(f"{name}: no report was written")
            continue
        if rep.get("shard") != {"index": i, "count": count}:
            problems.append(f"{name}: the report is of {rep.get('shard')}")
        if rep.get("collect_only"):
            problems.append(f"{name}: collected only, ran nothing")
        if rep.get("finished") is not True:
            problems.append(f"{name}: stopped before its session ended")
        if rep.get("collected") != collected:
            problems.append(f"{name}: collected other tests than the first collection")
        due = collected[i::count] if split is None else split(collected, i, count)
        results = rep.get("results", {})
        if rep.get("selected") != due or sorted(results) != sorted(due):
            missing = sorted(set(due) - set(results))
            extra = sorted(set(results) - set(due))
            problems.append(
                f"{name}: did not run its own tests (missing {missing[:3]}, extra {extra[:3]})"
            )
        for nodeid, row in results.items():
            if row.get("outcome") not in ("passed", "skipped"):
                problems.append(f"{nodeid}: {row.get('outcome')}")
        ran += list(results)
    if not problems and sorted(ran) != sorted(collected):
        problems.append("the shares together are not the collection, each test once")
    return problems


def _pytest(extra: list[str], log: Path) -> subprocess.Popen:
    scripts = str(Path(__file__).resolve().parent)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), scripts])}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "pytest_shard"]
    # Each mutation works on a copy of the build; a passed test's copy is removed when the
    # test ends, not kept to the end of the session.
    cmd += ["-o", "tmp_path_retention_policy=failed"]
    # A session of its own, so that a share that outlasts the wait is stopped with the
    # children it started.
    return subprocess.Popen(
        [*cmd, *extra, *TESTS],
        cwd=ROOT,
        env=env,
        stdout=log.open("w"),
        stderr=subprocess.STDOUT,
        start_new_session=hasattr(os, "killpg"),
    )


def _stop(procs: list[subprocess.Popen]) -> None:
    for proc in procs:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (AttributeError, ProcessLookupError, PermissionError):
                proc.kill()
    for proc in procs:
        proc.wait()


def _wait(procs: list[subprocess.Popen], deadline: float) -> bool:
    """True when all have exited; False, with all of them stopped, if the wait ran out."""
    try:
        for proc in procs:
            proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        return False
    finally:
        _stop(procs)
    return True


def _read(path: Path) -> dict | None:
    try:
        return loads_without_duplicate_keys(path.read_text())
    except (OSError, ValueError):
        return None


def _last_line(log: Path) -> str:
    return (log.read_text(errors="replace").strip().splitlines() or ["no output"])[-1]


# What the last `run_tests` did, for --tests-report. Read by nothing that decides.
LAST_TESTS: dict = {}


def run_tests() -> tuple[bool, str]:
    """The dataset tests, run now rather than trusted from an earlier run.

    One pytest collects; then K of them run side by side, each its share of that
    collection, each building its own clean dataset in a directory of its own. The phase
    passes only if `shard_problems` finds none, and the whole of it has `tests_timeout()`.
    """
    LAST_TESTS.clear()
    limit, started = tests_timeout(), time.monotonic()
    deadline = started + limit
    load = os.getloadavg()[0] if hasattr(os, "getloadavg") else None
    with tempfile.TemporaryDirectory(prefix="lacuna-dataset-tests-") as scratch:
        tmp = Path(scratch)
        first = tmp / "collect.json"
        args = ["--collect-only", "--shard", "0/1", "--shard-report", str(first)]
        proc = _pytest(args, tmp / "collect.log")
        if not _wait([proc], deadline):
            return False, f"collecting the tests outlasted {limit} s"
        collected = (_read(first) or {}).get("collected") or []
        if proc.returncode != 0 or not collected:
            return False, f"collection failed: {_last_line(tmp / 'collect.log')}"
        collect_s = time.monotonic() - started

        count = min(tests_shards(), len(collected))
        procs = [
            _pytest(
                [
                    "--shard",
                    f"{i}/{count}",
                    "--shard-report",
                    str(tmp / f"shard-{i}.json"),
                    "--basetemp",
                    str(tmp / f"basetemp-{i}"),
                ],
                tmp / f"shard-{i}.log",
            )
            for i in range(count)
        ]
        finished = _wait(procs, deadline)
        reports = [_read(tmp / f"shard-{i}.json") for i in range(count)]
        codes = [p.returncode for p in procs]
        tails = [_last_line(tmp / f"shard-{i}.log") for i in range(count)]
    wall = time.monotonic() - started

    results = {k: v for rep in reports if rep for k, v in rep.get("results", {}).items()}
    outcomes = [row.get("outcome") for row in results.values()]
    LAST_TESTS.update(
        {
            "tests": list(TESTS),
            "collected": len(collected),
            "shards": count,
            "split": "the test at position p of the collection runs in share p mod shards",
            "timeout_s": limit,
            "finished_inside_timeout": finished,
            "cpus": _cpus(),
            "load_average_1m_at_start": load,
            "collect_wall_s": round(collect_s, 1),
            "wall_s": round(wall, 1),
            "cpu_s": round(sum(row.get("cpu_s", 0.0) for row in results.values()), 1),
            "passed": outcomes.count("passed"),
            "skipped": outcomes.count("skipped"),
            "per_shard": [
                {
                    "index": i,
                    "exit": code,
                    "finished": bool((rep or {}).get("finished")),
                    "tests": len((rep or {}).get("results", {})),
                    "cpu_s": round(
                        sum(r.get("cpu_s", 0.0) for r in (rep or {}).get("results", {}).values()), 1
                    ),
                    "last_line": tail,
                }
                for i, (rep, code, tail) in enumerate(zip(reports, codes, tails, strict=True))
            ],
            "per_test": {k: results[k] for k in collected if k in results},
        }
    )
    if not finished:
        done = sum(o in ("passed", "skipped") for o in outcomes)
        return False, (
            f"the tests outlasted {limit} s in {count} shares with {done} of "
            f"{len(collected)} done; LACUNA_DATASET_TESTS_TIMEOUT may lengthen the wait"
        )
    problems = shard_problems(collected, reports, codes)
    LAST_TESTS["problems"] = problems
    if problems:
        more = f"; +{len(problems) - 3} more" if len(problems) > 3 else ""
        return False, "; ".join(problems[:3]) + more
    return True, (
        f"{LAST_TESTS['passed']} passed, {LAST_TESTS['skipped']} skipped, all "
        f"{len(collected)} collected, in {count} shares, {wall:.0f} s"
    )


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return str(n)


def card_commit(dataset_dir: Path) -> str:
    m = re.search(r"from lacuna commit `([^`]+)`", (dataset_dir / "README.md").read_text())
    return m.group(1) if m else "unknown"


def upload_refusal(card: str, head: str) -> str | None:
    """Why an upload must not happen from this build, or None if it may."""
    if "unknown" in (card, head):
        return f"cannot tell which commit built the card ({card}) or is checked out ({head})"
    if head.endswith("-dirty"):
        return f"the working tree at {head} has uncommitted changes"
    if card != head:
        return f"the card was built from {card} but HEAD is {head}; rebuild"
    return None


def upload(
    repo: str, folder: Path, private: bool, commit: str, expect_head: str | None = None
) -> None:
    """Create the repo if there is none, and send the folder as one commit.

    `expect_head`, when given, is the commit the Hub's `main` must be at. It is read here
    first, so that a repo that has moved is refused with nothing sent, and it is given to
    the Hub as the commit's parent, so that a repo that moves between the reading and the
    sending is refused there.
    """
    from huggingface_hub import HfApi

    api = HfApi()
    api.create_repo(repo, repo_type="dataset", private=private, exist_ok=True)
    # create_repo(exist_ok=True) leaves an existing repo's visibility alone, so
    # a repo someone made public would silently receive a "private" upload.
    info = api.dataset_info(repo)
    if info.private != private:
        raise SystemExit(f"{repo} is {'private' if info.private else 'public'}; refusing to upload")
    extra = {}
    if expect_head is not None:
        if info.sha != expect_head:
            raise SystemExit(
                f"{repo} is at {info.sha} and --expect-hub-head is {expect_head}: the Hub "
                "has moved since it was read; refusing to upload"
            )
        extra["parent_commit"] = expect_head
    api.upload_folder(
        repo_id=repo,
        repo_type="dataset",
        folder_path=str(folder),
        commit_message=f"lacuna capture histories from commit {commit}",
        **extra,
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    folder = args.dataset_dir

    blockers = release_blockers(folder)
    print(f"RELEASE CHECK: {'FAIL' if blockers else 'PASS'}")
    for b in blockers[:10]:
        print(f"  {b}")
    if blockers:
        print("\nThis build carries transcripts. Nothing created, nothing uploaded.")
        return 1

    ok, tail = run_tests()
    print(f"TESTS: {'PASS' if ok else 'FAIL'} ({tail})")
    if args.tests_report:
        args.tests_report.parent.mkdir(parents=True, exist_ok=True)
        args.tests_report.write_text(json.dumps(LAST_TESTS, indent=1) + "\n")
    if not ok:
        print("\nThe dataset tests fail. Nothing created, nothing uploaded.")
        return 1

    print("VALIDATION")
    if not report(validate(folder)):
        print("\nValidation failed. Nothing created, nothing uploaded.")
        return 1

    files = sorted(p for p in folder.rglob("*") if p.is_file())
    total = sum(p.stat().st_size for p in files)
    visibility = "private" if args.private else "PUBLIC"
    commit, head = card_commit(folder), git_commit()
    print(f"\n{'=' * 72}")
    print(f"{args.repo}  (dataset, {visibility})  {len(files)} files, {human(total)}")
    print(f"card built from lacuna commit {commit}; HEAD is {head}")
    print("=" * 72)
    for p in files:
        print(f"  {human(p.stat().st_size):>8}  {p.relative_to(folder)}")

    # Again, on the bytes about to leave, not only on what validation saw.
    _, ok, detail = check_privacy(folder)
    print(f"\npre-upload re-scan: [{'PASS' if ok else 'FAIL'}] {detail}")
    refusal = upload_refusal(commit, head)
    print(f"upload gate: {'would refuse: ' + refusal if refusal else 'card matches a clean HEAD'}")

    if args.dry_run:
        print(f"\nDry run. Nothing uploaded, no repo created on the Hub. Target: {args.repo}.")
        # A green dry run means a real upload would go ahead.
        if refusal or not ok:
            print("A real upload would refuse; exiting 1.")
            return 1
        return 0
    if not ok:
        print("\nThe privacy re-scan failed. Nothing uploaded.")
        return 1
    if refusal:
        print(f"\n{refusal}. Nothing uploaded.")
        return 1
    if release_blockers(folder):
        print("\nTranscripts appeared after validation. Nothing uploaded.")
        return 1
    upload(args.repo, folder, args.private, commit, args.expect_hub_head)
    print(f"\nuploaded {len(files)} files to {args.repo} ({visibility})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
