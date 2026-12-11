"""Small shared helpers, moved verbatim out of the flat scripts/validate_dataset.py."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from lacuna_dataset.check.constants import LOCAL_ONLY_DIRS, ROOT


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


# ---------------------------------------------------------------------------
# results, docs, environment
# ---------------------------------------------------------------------------


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def last_commit(path: str) -> str:
    """The full hash of the commit that last touched a path; empty if git cannot say."""
    return _git("log", "-1", "--format=%H", "--", path).strip()


def tracked_local_only() -> list[str]:
    """Tracked files under artifacts/ that the local-only rule would skip: there must be none."""
    names = [n.removeprefix("artifacts/") for n in _git("ls-files", "artifacts").splitlines()]
    return [
        n
        for n in names
        if n.endswith(".log") or any(n.startswith(d + "/") for d in LOCAL_ONLY_DIRS)
    ]


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return ""


def head_commit() -> str:
    """This file's own reading of the build tree: short HEAD, -dirty if anything is uncommitted."""
    sha = _git("rev-parse", "--short", "HEAD").strip() or "unknown"
    return sha + ("-dirty" if _git("status", "--porcelain").strip() else "")
