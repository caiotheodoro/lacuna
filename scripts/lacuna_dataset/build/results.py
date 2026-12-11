"""Result-artifact accounting and copying, verbatim from the flat build_dataset.py."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from lacuna_dataset.build.constants import (
    ARTIFACTS,
    NOT_SHIPPED,
    REPO,
    ROOT,
    SHIPPED_RESULTS,
    TRACE_PATH,
    BuildError,
)

# Directories under artifacts/ that .gitignore keeps out of the repository.
LOCAL_ONLY_DIRS = ("rig/runs",)


def is_local_only(rel: str) -> bool:
    """A file under artifacts/ that .gitignore keeps out of the repository.

    Two kinds, and neither is a result: local logs (`*.log`), and the raw rig runs under
    `rig/runs/`, which are large, hold container addresses, and exist only on a machine
    that made them. The repository holds the raw runs' hashes instead
    (`study5/runs-sha256.json`), and the runs themselves are an asset of a release.
    A build must give the same answer with or without them on disk.
    """
    return rel.endswith(".log") or any(rel.startswith(d + "/") for d in LOCAL_ONLY_DIRS)


def tracked_artifacts() -> list[str]:
    """Every file git tracks under artifacts/, relative to it. Empty outside a repository."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "artifacts"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [line.removeprefix("artifacts/") for line in out.splitlines() if line]


def check_local_only_untracked() -> None:
    """Git has the last word on what is local only.

    `is_local_only` is a rule on names, and wider than .gitignore (which ignores `*.log`
    at the top of artifacts/ only). A tracked file it matched would be skipped as local,
    so neither placed nor shipped, and nobody would be told. That stops the build.
    """
    tracked = [n for n in tracked_artifacts() if is_local_only(n)]
    if tracked:
        raise BuildError(f"tracked files are skipped as local only: {tracked[:5]}; place them")


def result_artifacts(artifacts: Path) -> list[str]:
    """Every file under artifacts/, at any depth, outside the run directories.

    Runs are placed by RUNS; everything else is a result and must be placed
    here, whatever directory it lands in. Gitignored local files are skipped
    (`is_local_only` says which and why): they are not in the repository, so
    they are not results and cannot be placed.
    """
    names = (
        p.relative_to(artifacts).as_posix()
        for p in artifacts.rglob("*")
        if p.is_file() and p.relative_to(artifacts).parts[0] != "episodes"
    )
    return sorted(n for n in names if not is_local_only(n))


def check_results_accounted(artifacts: Path) -> None:
    """Every artifact is shipped or excluded with a reason; a new one fails the build."""
    found = set(result_artifacts(artifacts))
    unplaced = found - set(SHIPPED_RESULTS) - set(NOT_SHIPPED)
    if unplaced:
        raise BuildError(
            f"unplaced artifacts {sorted(unplaced)}: add to SHIPPED_RESULTS or NOT_SHIPPED"
        )
    missing = set(SHIPPED_RESULTS) - found
    if missing:
        raise BuildError(f"SHIPPED_RESULTS names missing artifacts {sorted(missing)}")
    dup, twin = "thinning/long-30.fixed-episodes.json", "thinning/long-30.json"
    if dup in found and (artifacts / dup).read_bytes() != (artifacts / twin).read_bytes():
        raise BuildError(f"{dup} is no longer identical to {twin}; ship it")


def _copy_results(out: Path) -> list[str]:
    for name in SHIPPED_RESULTS:
        dst = out / "results" / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ARTIFACTS / name, dst)
    return [f"results/{name}" for name in SHIPPED_RESULTS]


def _write_environment(out: Path, envs: list[str]) -> None:
    """Each shipped environment's agent prompt and tool schemas, from the env registry."""
    from lacuna.envs.kernel import TRACE_PATH as KERNEL_TRACE
    from lacuna.envs.registry import ENVS as REGISTRY

    if KERNEL_TRACE != TRACE_PATH:
        raise BuildError(f"trace path moved to {KERNEL_TRACE}; update TRACE_PATH")
    for name in envs:
        folder = out / "environment" / name
        folder.mkdir(parents=True)
        (folder / "system_prompt.txt").write_text(REGISTRY[name].agent_system + "\n")
        (folder / "tools.json").write_text(json.dumps(REGISTRY[name].tools, indent=2) + "\n")


def _is_previous_build(out: Path) -> bool:
    readme = out / "README.md"
    return not any(out.iterdir()) or (readme.exists() and REPO in readme.read_text())
