#!/usr/bin/env python3
"""Verify study 5 from its sealed raw-run release asset.

Fetch is blocked in wave 1 unless network/release access is authorized. The
offline machinery here is exact: pin parsing, safe `.tar.gz` unpack, all 420
seal checks, comparison rules, and worktree cleanup. The full rerun executes
the registered analysis at the analysis commit, never HEAD's mutated source.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from study6s_verify import TOLERANCE, differences, sha256_file

from lacuna.rig.manifest import tree_hash

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "artifacts" / "verify" / "study5-runs-archive.json"
SEAL = ROOT / "artifacts" / "study5" / "runs-sha256.json"
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
VERDICTS = ROOT / "artifacts" / "robustness" / "study5-verdicts.json"
IGNORED = {"summarised_at", "note"}


def load_pin(path: Path = PIN) -> dict[str, str]:
    pin = json.loads(path.read_text())
    required = {"release", "asset", "sha256", "analysis_commit", "registered_lock_sha256"}
    missing = required - set(pin)
    if missing:
        raise ValueError(f"pin misses {sorted(missing)}")
    return pin


def owner_repo(remote: str) -> str:
    """Parse a GitHub owner/repo slug from ssh or https remote text."""
    text = remote.strip().removesuffix(".git")
    if text.startswith("git@github.com:"):
        return text.removeprefix("git@github.com:")
    for prefix in ("https://github.com/", "http://github.com/"):
        if text.startswith(prefix):
            return text.removeprefix(prefix)
    raise ValueError(f"cannot parse GitHub owner/repo from remote {remote!r}")


def git(*args: str, cwd: Path = ROOT) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-2000:])
    return proc.stdout.strip()


def release_url(pin: dict[str, str], remote: str | None = None) -> str:
    remote = remote if remote is not None else git("remote", "get-url", "origin")
    slug = owner_repo(remote)
    return f"https://github.com/{slug}/releases/download/{pin['release']}/{pin['asset']}"


def fetch(pin: dict[str, str], to: Path, url: str | None = None) -> None:
    url = url or release_url(pin)
    try:
        with urllib.request.urlopen(url) as response, to.open("wb") as out:  # noqa: S310 - pinned release URL
            shutil.copyfileobj(response, out)
    except OSError as e:
        raise SystemExit(2) from e


def unpack(archive: Path, to: Path) -> Path:
    """Unpack a `.tar.gz` with tarfile's data filter and find the s5 root."""
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(to, filter="data")
    roots = {p.parent for p in to.rglob("s5-s0-000") if p.is_dir()}
    if len(roots) != 1:
        raise SystemExit(f"expected one folder holding s5-*, found {len(roots)}")
    return roots.pop()


def seal_problems(runs: Path, seal: dict[str, Any]) -> list[str]:
    out = []
    for name, want in sorted(seal["runs"].items()):
        folder = runs / name
        if not folder.is_dir():
            out.append(f"{name}: missing")
            continue
        got = tree_hash(folder, [f for f in folder.rglob("*") if f.is_file()])
        if got != want:
            out.append(f"{name}: {got} is not the sealed {want}")
    extras = sorted({p.name for p in runs.glob("s5-*") if p.is_dir()} - set(seal["runs"]))
    out += [f"{name}: in the archive and not sealed" for name in extras]
    if seal.get("planned_and_not_made"):
        out.append("seal lists planned-and-not-made runs")
    return out


def strip(value: dict[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key not in IGNORED}


def compare(work: Path) -> dict[str, Any]:
    report: dict[str, Any] = {"files": {}}
    pairs = (
        ("confirm.json", CONFIRM, work / "confirm.json"),
        ("study5-verdicts.json", VERDICTS, work / "study5-verdicts.json"),
    )
    for name, committed_path, derived_path in pairs:
        committed_raw = committed_path.read_bytes()
        derived_raw = derived_path.read_bytes()
        committed = strip(json.loads(committed_raw))
        derived = strip(json.loads(derived_raw))
        diffs = differences(committed, derived, tolerance=TOLERANCE)
        report["files"][name] = {
            "same_bytes": committed_raw == derived_raw,
            "sha256_committed": sha256_file(committed_path),
            "sha256_rederived": sha256_file(derived_path),
            "differences_beyond_tolerance": len(diffs),
            "first_differences": diffs[:20],
        }
    return report


def run_command(command: list[str], cwd: Path, env: dict[str, str]) -> None:
    proc = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True)
    if proc.returncode != 0:
        command_name = command[2] if len(command) > 2 else command[0]
        raise RuntimeError(command_name + "\n" + proc.stderr[-2000:])


def rederive(runs: Path, work: Path, pin: dict[str, str]) -> dict[str, Any]:
    """Rerun analysis and verdicts at the pinned analysis commit.

    The temporary git worktree is removed in ``finally`` even when setup or the
    analysis fails.
    """
    at = work / "at-analysis-commit"
    git("fetch", "--quiet", "--no-tags", "origin", pin["analysis_commit"])
    git("worktree", "add", "--detach", str(at), pin["analysis_commit"])
    try:
        if sha256_file(at / "uv.lock") != pin["registered_lock_sha256"]:
            raise RuntimeError("analysis commit's uv.lock is not the registered lock")
        env = {**os.environ, "PYTHONPATH": str(at / "src")}
        uv = ["uv", "run", "--frozen", "--project", str(at), "python"]
        run_command(
            uv
            + [
                "scripts/study5_analysis.py",
                "--runs",
                str(runs),
                "--prefix",
                "s5-",
                "--registered",
                "artifacts/study5/registered.json",
                "--out",
                str(work / "confirm.json"),
            ],
            cwd=at,
            env=env,
        )
        run_command(
            uv
            + [
                "scripts/study5_verdicts.py",
                "--analysis",
                str(work / "confirm.json"),
                "--primary",
                "ll_sa_hom",
                "--condition",
                "s1",
                "--control",
                "s0",
                "--no-env",
                "chapman_sa",
                "--min-runs",
                "270",
                "--out",
                str(work / "study5-verdicts.json"),
            ],
            cwd=at,
            env=env,
        )
        return compare(work)
    finally:
        git("worktree", "remove", "--force", str(at))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, help="already downloaded release asset")
    parser.add_argument("--hashes-only", action="store_true")
    parser.add_argument("--work", type=Path, help="keep temporary work here")
    parser.add_argument("--json", type=Path, help="write report JSON here")
    args = parser.parse_args(argv)

    pin = load_pin()
    seal = json.loads(SEAL.read_text())
    work = args.work or Path(tempfile.mkdtemp(prefix="lacuna-study5-verify-"))
    work.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"pin": pin, "tolerance": TOLERANCE}
    try:
        archive = args.archive or work / pin["asset"]
        if args.archive is None:
            fetch(pin, archive)
        digest = sha256_file(archive)
        report["archive"] = {
            "sha256": digest,
            "bytes": archive.stat().st_size,
            "fetched": args.archive is None,
            "is_the_pinned_one": digest == pin["sha256"],
        }
        ok = digest == pin["sha256"]
        if ok:
            runs = unpack(archive, work / "unpacked")
            problems = seal_problems(runs, seal)
            report["seal"] = {"run_folders": len(seal["runs"]), "problems": problems}
            ok = not problems
        if ok and not args.hashes_only:
            try:
                report["rederived"] = rederive(runs, work / "out", pin)
            except (RuntimeError, OSError) as e:
                report["setup_error"] = str(e)[-2000:]
                print(report["setup_error"], file=sys.stderr)
                return 2
            ok = all(
                f["differences_beyond_tolerance"] == 0
                for f in report["rederived"]["files"].values()
            )
        report["ok"] = ok
    finally:
        if args.work is None:
            shutil.rmtree(work, ignore_errors=True)
    text = json.dumps(report, indent=1, sort_keys=True)
    print(text)
    if "rederived" in report:
        same = report["rederived"]["files"]["confirm.json"]["same_bytes"]
        print(f"confirm.json byte-identical: {same}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(text + "\n")
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
