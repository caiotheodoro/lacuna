#!/usr/bin/env python3
"""Each plan of scripts/availability_owner_execution.py run in a clone of HEAD: applied,
the records made again, committed, the paper built where a source moved, and taken back
with `git revert`; after each stage the tests that hold the citation files are run and
the ones that fail are written down (D227).

A rehearsal, not the owner's decision: the clone is a scratch folder, the name it gives
as having decided is "a rehearsal", nothing is pushed, uploaded or asked of any service,
and the tree it is run from is not written to except for the record. One machine, once.
The record names the commit it ran at and the SHA-256 of each plan's patch; it is of
the plans in the tree while those are the patches' hashes.

Needs git, a clean working copy and, for the plans that edit the paper, tectonic.

Usage: uv run python scripts/availability_owner_rehearsal.py [--scratch DIR]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import availability_owner_execution as aoe  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TESTS = (
    "tests/test_availability.py",
    "tests/test_zenodo_and_bib.py",
    "tests/test_paper_versions.py",
    "tests/test_availability_owner_decision.py",
    "tests/test_availability_owner_execution.py",
)
TESTS_WITH_A_PAPER_SOURCE = ("tests/test_paper.py",)
WHO = "a rehearsal"
NOT_RUN = (
    "Not run: `make validate`, the release holder, the dataset build, a second machine, "
    "a second attempt.",
    "Not done: a push, a tag, a release, an upload, a deposit, any request to a service. "
    "The clone has the tree it was cloned from as its only remote.",
    "The day of the plan `day_of_source_on_the_day_of_the_commit` is the UTC day the "
    "rehearsal ran, which is the day its commits were made; it is in no patch.",
)


def run(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)


def git(clone: Path, *args: str) -> str:
    done = run(["git", *args], clone)
    if done.returncode:
        raise SystemExit(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout.strip()


def env_of(clone: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "SOURCE_DATE_EPOCH"}
    return env | {"PYTHONPATH": str(clone / "src"), "PYTHONDONTWRITEBYTECODE": "1"}


def failed(clone: Path, paper: bool) -> list[str]:
    """The ids of the tests that fail, of the files that hold the citation surfaces."""
    files = [*TESTS, *(TESTS_WITH_A_PAPER_SOURCE if paper else ())]
    done = run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", *files],
        clone,
        env_of(clone),
    )
    ids = sorted(set(re.findall(r"(?m)^(?:FAILED|ERROR) (\S+)", done.stdout)))
    if done.returncode not in (0, 1) or (done.returncode == 1 and not ids):
        raise SystemExit(f"pytest gave {done.returncode}:\n{done.stdout[-2000:]}")
    return ids


def script(clone: Path, name: str, *args: str) -> subprocess.CompletedProcess:
    return run([sys.executable, f"scripts/{name}.py", *args], clone, env_of(clone))


def records_again(clone: Path) -> bool:
    a = script(clone, "availability_owner_decision")
    b = script(clone, "availability_owner_execution")
    return a.returncode == 0 and b.returncode == 0


def build_paper(clone: Path) -> bool:
    """`make paper`, step by step, with this interpreter and no `uv run`."""
    env = env_of(clone)
    for step in ("paper_tables", "paper_figures"):
        if script(clone, step).returncode:
            return False
    paper = clone / "paper"
    epoch = run([sys.executable, "build_manifest.py", "--epoch"], paper, env).stdout.strip()
    env = env | {"SOURCE_DATE_EPOCH": epoch}
    if run(["tectonic", "-X", "compile", "--keep-logs", "lacuna-v1.tex"], paper, env).returncode:
        return False
    return run([sys.executable, "build_manifest.py"], paper, env).returncode == 0


def finding(clone: Path, name: str) -> bool:
    rec = json.loads((clone / aoe.aod.RECORD).read_text())
    return {x["id"]: x["holds"] for x in rec["findings"]}[name]


def rehearse(clone: Path, start: str, name: str, plan: str, day: str | None) -> dict:
    git(clone, "reset", "--hard", start)
    git(clone, "clean", "-fdx")
    recorded = json.loads((clone / aoe.RECORD).read_text())["plans"][plan]
    paper = aoe.TEX in recorded["files"]
    stages, held = [], {}

    def stage(said: str) -> None:
        stages.append({"stage": said, "failed": failed(clone, paper)})

    args = ["--plan", plan, "--apply", "--decided-by", WHO, "--decision", aoe.DECISION]
    done = script(clone, "availability_owner_execution", *args, *(["--day", day] if day else []))
    held["apply_exits_0"] = done.returncode == 0
    if day is None:
        held["the_files_have_the_hashes_the_plan_gives"] = all(
            aoe.hashlib.sha256((clone / f).read_bytes()).hexdigest() == h["after_sha256"]
            for f, h in recorded["files"].items()
        )
    held["status_says_applied"] = (
        script(clone, "availability_owner_execution", "--status").returncode == 3
    )
    stage("applied; no record made again")
    held["the_two_records_are_made_again"] = records_again(clone)
    stage("the two records made again")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", f"rehearsal: {name}")
    if paper:
        held["the_paper_builds_after_the_commit"] = build_paper(clone)
        records_again(clone)
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", f"rehearsal: {name}, the build")
        held["the_build_s_epoch_is_the_plan_s_commit_s"] = json.loads(
            (clone / aoe.BUILD).read_text()
        )["source_date_epoch"] == int(
            git(clone, "log", "-1", "--format=%ct", "--", "paper/lacuna-v1.tex")
        )
        held["after_the_build_the_stated_day_is_the_day_of_the_last_source_change"] = finding(
            clone, "stated_day_is_the_day_of_the_last_source_change"
        )
        stage("committed, the paper built, the records made again, committed")
    else:
        stage("committed")
    held["the_tree_is_clean_after_the_commits"] = git(clone, "status", "--porcelain") == ""
    git(clone, "revert", "--no-commit", f"{start}..HEAD")
    git(clone, "commit", "-q", "-m", f"rehearsal: {name} taken back")
    held["git_revert_gives_the_tree_of_the_start"] = git(clone, "rev-parse", "HEAD^{tree}") == git(
        clone, "rev-parse", f"{start}^{{tree}}"
    )
    if paper:
        held["after_the_revert_git_s_last_source_change_is_the_build_record_s_epoch"] = json.loads(
            (clone / aoe.BUILD).read_text()
        )["source_date_epoch"] == int(
            git(clone, "log", "-1", "--format=%ct", "--", "paper/lacuna-v1.tex")
        )
        # The PDF on disk is the plan's until it is built again; it is not committed.
        held["the_paper_builds_again_after_the_revert"] = build_paper(clone)
        held["that_build_leaves_the_tree_clean"] = git(clone, "status", "--porcelain") == ""
        stage("taken back with `git revert`, the paper built again")
    else:
        stage("taken back with `git revert`")
    return {
        "plan": plan,
        "day_is_the_day_of_the_rehearsal": day is not None,
        "patch_sha256": recorded["patch_sha256"] if day is None else None,
        "stages": stages,
        "held": held,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scratch", help="where the clone is made; removed at the end")
    args = ap.parse_args(argv)
    if git(ROOT, "status", "--porcelain"):
        raise SystemExit("the working copy is not clean: the clone would be of other files")
    start = git(ROOT, "rev-parse", "HEAD")
    if args.scratch:
        Path(args.scratch).mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="availability-rehearsal-", dir=args.scratch))
    clone = scratch / "clone"
    try:
        git(ROOT, "clone", "-q", "--shared", "--no-tags", str(ROOT), str(clone))
        git(clone, "config", "user.name", WHO)
        git(clone, "config", "user.email", "rehearsal@example.invalid")
        git(clone, "checkout", "-q", "--detach", start)
        baseline = failed(clone, paper=True)
        today = datetime.now(UTC).date().isoformat()
        plans = {name: rehearse(clone, start, name, name, None) for name in aoe.PLANS}
        name = "day_of_source_on_the_day_of_the_commit"
        plans[name] = rehearse(clone, start, name, "day_of_source", today)
        remotes = git(clone, "remote", "-v").split()
        left = sorted({r for r in remotes if "://" in r or "@" in r})
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    record = {
        "about": (
            "Written by scripts/availability_owner_rehearsal.py: each plan of "
            "tests/fixtures/repro/availability_owner_execution.json run in a clone of the "
            "commit below, and the tests that failed after each stage. A rehearsal on one "
            "machine, once; not the owner's decision. Nothing left the clone."
        ),
        "decision": aoe.DECISION,
        "ran_at": {"commit": start},
        "decided_by_in_the_clone": WHO,
        "tests": list(TESTS),
        "tests_with_a_paper_source": list(TESTS_WITH_A_PAPER_SOURCE),
        "failed_before_any_plan": baseline,
        "plans": plans,
        "left_the_clone": left,
        "not_run": list(NOT_RUN),
    }
    (ROOT / aoe.REHEARSAL).write_text(aoe.egp.dumps_compressed(record))
    aoe.write(ROOT)
    print(f"wrote {aoe.REHEARSAL} and {aoe.PAGE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
