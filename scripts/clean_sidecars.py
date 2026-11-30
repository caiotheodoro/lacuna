#!/usr/bin/env python3
"""Remove the `._*` sidecars a macOS copy leaves beside the files of a run folder.

    uv run python scripts/clean_sidecars.py                 # says what it would remove
    uv run python scripts/clean_sidecars.py --delete        # removes it
    uv run python scripts/clean_sidecars.py --check         # exit 1 if any is there

When macOS copies a folder to a volume or an archive that cannot hold extended
attributes, it writes them to an AppleDouble file `._name` beside each `name`. They are
no part of a run: the rig never writes one, and `artifacts/study5/runs-sha256.json`
was taken on folders that had none. But the seal is one hash over every file of a run
folder, so a copy that carries them is "not the one that was sealed"
(`scripts/study5_posthoc3.py`), and the answer is to take them out of the copy, not to
teach the hash to look away.

A file is removed only if all of these hold, and is otherwise reported and left:

- its name starts with `._` and it is a regular file, not a link;
- it starts with the AppleDouble magic number, 00 05 16 07;
- the file it would describe, the same name without `._`, is beside it;
- git does not track it.

Nothing else is read, moved or written. The default root is `artifacts/rig/runs`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT / "artifacts" / "rig" / "runs"
APPLEDOUBLE = bytes.fromhex("00051607")
PREFIX = "._"


def is_sidecar(path: Path) -> str | None:
    """None if `path` is an AppleDouble sidecar of a file beside it, else why it is not."""
    if not path.name.startswith(PREFIX) or len(path.name) == len(PREFIX):
        return "its name is not ._<name>"
    if path.is_symlink() or not path.is_file():
        return "it is not a regular file"
    with path.open("rb") as f:
        if f.read(len(APPLEDOUBLE)) != APPLEDOUBLE:
            return "it does not start with the AppleDouble magic number"
    if not (path.parent / path.name[len(PREFIX) :]).exists():
        return "the file it would describe is not beside it"
    return None


def tracked(root: Path) -> set[Path] | None:
    """The files under `root` that git tracks, or None where git cannot say."""
    try:
        r = subprocess.run(
            ["git", "ls-files", "-z", "--", "."],
            cwd=root,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return {(root / p.decode()).resolve() for p in r.stdout.split(b"\0") if p}


def scan(root: Path, in_git: set[Path] | None = None) -> tuple[list[Path], dict[Path, str]]:
    """Every `._*` under `root`: the sidecars to remove, and the rest with the reason."""
    junk, kept = [], {}
    for path in sorted(p for p in root.rglob(PREFIX + "*") if not p.is_dir() or p.is_symlink()):
        why = is_sidecar(path)
        if why is None and in_git and path.resolve() in in_git:
            why = "git tracks it"
        if why is None:
            junk.append(path)
        else:
            kept[path] = why
    return junk, kept


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, default=RUNS_DIR)
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--delete", action="store_true", help="remove the sidecars found")
    how.add_argument("--check", action="store_true", help="exit 1 if any ._* file is found")
    a = ap.parse_args(argv)
    if not a.root.is_dir():
        print(f"{a.root}: no such folder, nothing to do")
        return 0
    in_git = tracked(a.root)
    if in_git is None and a.delete:
        print(f"{a.root}: git cannot say what is tracked here; nothing removed", file=sys.stderr)
        return 2
    junk, kept = scan(a.root, in_git)
    for path, why in kept.items():
        print(f"left: {path}: {why}", file=sys.stderr)
    if a.delete:
        for path in junk:
            path.unlink()
        print(
            f"{a.root}: removed {len(junk)} AppleDouble sidecars, left {len(kept)} other ._* files"
        )
        return 1 if kept else 0
    print(f"{a.root}: {len(junk)} AppleDouble sidecars, {len(kept)} other ._* files")
    if a.check:
        return 1 if junk or kept else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
