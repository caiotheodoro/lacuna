#!/usr/bin/env python3
"""sha256 of every file written by the paper tables, the dataset build and the dataset
check, run from a clean checkout into a temp dir. Used before and after a refactor.

  uv run python scripts/output_digest.py --out /path/digest.json

Each target runs in a fresh `git worktree` of HEAD. The dataset check needs the
build first, so its worktree runs the build as a setup step before the snapshot.
A written file is found two ways, and either one is enough: git status shows it
as new or changed, or its mtime is newer than the run's start (a rewrite of the
same bytes leaves no git trace). The list is taken from the filesystem, not by
hand. Writes {target: {path: sha256}} with paths relative to the worktree root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TARGETS = {
    "paper_tables": ["uv", "run", "python", "scripts/paper_tables.py"],
    "build_dataset": ["uv", "run", "--group", "dataset", "python", "scripts/build_dataset.py"],
    "validate_dataset": [
        "uv",
        "run",
        "--group",
        "dataset",
        "python",
        "scripts/validate_dataset.py",
    ],
}
# validate_dataset checks what build_dataset writes, so its worktree builds first.
SETUP = {
    "validate_dataset": [["uv", "run", "--group", "dataset", "python", "scripts/build_dataset.py"]],
}

SKIP_DIRS = {".git", ".venv", "__pycache__"}


def snapshot_mtimes(root: Path) -> dict[str, float]:
    times: dict[str, float] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            p = Path(dirpath) / name
            try:
                times[str(p.relative_to(root))] = p.stat().st_mtime
            except OSError:
                pass
    return times


def git_changed(root: Path) -> set[str]:
    out = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    changed: set[str] = set()
    for line in out.stdout.splitlines():
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        path = path.strip().strip('"')
        if not any(part in SKIP_DIRS for part in Path(path).parts):
            changed.add(path)
    return changed


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def overlay_tree(overlay: Path, worktree: Path) -> set[str]:
    """Copy a source tree over a checkout while hiding only that provenance difference.

    The dataset card truthfully embeds `git rev-parse HEAD`. Equivalence of the split
    therefore has to be measured in one commit context: the overlay supplies the refactored
    source, while skip-worktree bits and untracked-file suppression keep the checkout at
    the base commit clean. Output files are still found by their write times below.
    """
    before = {str(p.relative_to(worktree)) for p in worktree.rglob("*") if p.is_file()}
    shutil.copytree(
        overlay,
        worktree,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", "dataset"),
    )
    after = {str(p.relative_to(worktree)) for p in worktree.rglob("*") if p.is_file()}
    subprocess.run(["git", "config", "status.showUntrackedFiles", "no"], cwd=worktree, check=True)
    modified = (
        subprocess.run(
            ["git", "ls-files", "-m", "-z"], cwd=worktree, capture_output=True, check=True
        )
        .stdout.decode()
        .split("\0")
    )
    for rel in [p for p in modified if p]:
        subprocess.run(
            ["git", "update-index", "--skip-worktree", "--", rel], cwd=worktree, check=True
        )
    return (after - before) | set(modified)


def run_target(
    name: str, command: list[str], scratch: Path, ref: str, overlay: Path | None
) -> dict[str, str]:
    worktree = scratch / f"wt-{name}"
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(worktree), ref],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    try:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(worktree / "src")
        overlaid = overlay_tree(overlay, worktree) if overlay is not None else set()
        for setup in SETUP.get(name, []):
            done = subprocess.run(setup, cwd=worktree, capture_output=True, text=True, env=env)
            if done.returncode != 0:
                raise RuntimeError(f"{name} setup failed:\n{done.stdout}\n{done.stderr}")
        before = snapshot_mtimes(worktree)
        start = time.time()
        done = subprocess.run(command, cwd=worktree, capture_output=True, text=True, env=env)
        if done.returncode != 0:
            raise RuntimeError(f"{name} failed:\n{done.stdout}\n{done.stderr}")
        after = snapshot_mtimes(worktree)
        written = {
            path for path, mtime in after.items() if mtime >= start or before.get(path) != mtime
        }
        written |= git_changed(worktree) - overlaid
        written = {p for p in written if (worktree / p).is_file()}
        return {path: sha256(worktree / path) for path in sorted(written)}
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(worktree)],
            cwd=ROOT,
            capture_output=True,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="where to write the digest JSON")
    parser.add_argument("--targets", nargs="*", default=sorted(TARGETS))
    parser.add_argument("--ref", default="HEAD", help="checkout ref (default: HEAD)")
    parser.add_argument(
        "--overlay-ref",
        help="copy this ref's source over --ref while keeping the base commit context",
    )
    args = parser.parse_args(argv)
    out: dict[str, dict[str, str]] = {}
    with tempfile.TemporaryDirectory() as scratch:
        overlay = None
        if args.overlay_ref:
            overlay = Path(scratch) / "overlay"
            overlay.mkdir()
            archive = Path(scratch) / "overlay.tar"
            subprocess.run(
                ["git", "archive", "--format=tar", "-o", str(archive), args.overlay_ref],
                cwd=ROOT,
                check=True,
            )
            with tarfile.open(archive) as tar:
                tar.extractall(overlay)
        for name in args.targets:
            print(f"running {name} in a clean worktree of {args.ref} …", flush=True)
            out[name] = run_target(name, TARGETS[name], Path(scratch), args.ref, overlay)
            print(f"  {len(out[name])} files", flush=True)
    dest = Path(args.out)
    dest.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    print(f"wrote {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
