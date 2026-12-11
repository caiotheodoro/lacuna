#!/usr/bin/env python3
"""Offline prototype for normalising the root package version in uv.lock.

This does not weaken the existing registered-lock checks and does not approve a
release. It only provides deterministic machinery that a future owner-gated
governance decision may adopt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_VERSION = re.compile(r'(\[\[package\]\]\nname = "lacuna-mse"\nversion = )"[^"]+"')
VERSION_LINE = re.compile(r'version = "[^"]+"')
OUT = ROOT / "tests" / "fixtures" / "registered-lock.json"
REHEARSAL = ROOT / "scratch" / "fixtures" / "release-prefreeze"


def normalise_lock(text: str) -> str:
    replaced, count = ROOT_VERSION.subn(r'\1"*"', text)
    if count != 1:
        raise ValueError(f"expected exactly one lacuna-mse root package version, found {count}")
    return replaced


def normalised_lock_digest(text: str) -> str:
    return hashlib.sha256(normalise_lock(text).encode()).hexdigest()


def lock_dependency_set(text: str) -> tuple[str, ...]:
    """Canonical dependency-resolution rows, excluding only the root version.

    The root package is represented by its dependency edges but not its own
    version. Every other package row keeps name, version, source and dependency
    edges. This is comparison machinery only; it does not weaken a registered
    exact-lock check by itself.
    """
    data = tomllib.loads(text)
    rows = []
    for package in data["package"]:
        dependencies = sorted(
            json.dumps(dep, sort_keys=True, separators=(",", ":"))
            for dep in package.get("dependencies", [])
        )
        source = package.get("source")
        if source == {"editable": "."}:
            row = {"name": package["name"], "root": True, "dependencies": dependencies}
        else:
            row = {
                "name": package["name"],
                "version": package["version"],
                "source": source,
                "dependencies": dependencies,
            }
        rows.append(json.dumps(row, sort_keys=True, separators=(",", ":")))
    return tuple(sorted(rows))


def root_version_line(text: str) -> int:
    """Zero-based line index of the root package's version line."""
    matches = list(ROOT_VERSION.finditer(text))
    if len(matches) != 1:
        raise ValueError(
            f"expected exactly one lacuna-mse root package version, found {len(matches)}"
        )
    return text[: matches[0].start()].count("\n") + 2


def root_version_only_diff(before: str, after: str) -> dict[str, object]:
    """Describe a diff only when it is exactly the root package version line.

    This is rehearsal machinery for the owner-gated release decision. It does
    not authorize weakening the registered exact-lock checks, changing the
    lock, tagging, uploading or publishing.
    """
    before_lines = before.splitlines()
    after_lines = after.splitlines()
    if len(before_lines) != len(after_lines):
        raise ValueError("lock diff changes the line count")
    changed = [
        i
        for i, pair in enumerate(zip(before_lines, after_lines, strict=True))
        if pair[0] != pair[1]
    ]
    if len(changed) != 1:
        raise ValueError(f"lock diff must change exactly one line, found {len(changed)}")
    index = changed[0]
    if index != root_version_line(before) or index != root_version_line(after):
        raise ValueError("the one changed line is not the lacuna-mse root version line")
    old = before_lines[index]
    new = after_lines[index]
    if not VERSION_LINE.fullmatch(old) or not VERSION_LINE.fullmatch(new):
        raise ValueError("the changed root line is not a version assignment")
    if normalise_lock(before) != normalise_lock(after):
        raise ValueError("normalised locks differ outside the root version")
    if lock_dependency_set(before) != lock_dependency_set(after):
        raise ValueError("dependency sets differ")
    return {
        "changed_lines": 1,
        "line": index + 1,
        "before": old,
        "after": new,
        "normalised_equal": True,
    }


def rehearsal_report(directory: Path = REHEARSAL) -> dict[str, object]:
    """The checked-in one-line root-version rehearsal, read from scratch fixtures."""
    before = (directory / "uv-lock-before.txt").read_text()
    after = (directory / "uv-lock-after-root-version-only.txt").read_text()
    diff = root_version_only_diff(before, after)
    return {
        "status": "offline rehearsal only; no lock, registered check, tag or release changed",
        "fixtures": {
            "before": str((directory / "uv-lock-before.txt").relative_to(ROOT)),
            "after": str((directory / "uv-lock-after-root-version-only.txt").relative_to(ROOT)),
        },
        "diff": diff,
        "dependency_set_equal": lock_dependency_set(before) == lock_dependency_set(after),
    }


def build_fixture() -> dict:
    text = (ROOT / "uv.lock").read_text()
    registrations = {}
    for study in ("study6s", "study7s"):
        data = json.loads((ROOT / "artifacts" / study / "registered.json").read_text())
        registrations[study] = {
            "prereg_commit": data["prereg_commit"],
            "uv_lock_sha256": data["files_sha256"]["uv.lock"],
        }
    return {
        "status": "offline prototype only; registered exact-lock checks are unchanged",
        "registered_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "normalised": normalised_lock_digest(text),
        "registrations": registrations,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--rehearse",
        action="store_true",
        help="print the scratch-fixture one-line root-version diff rehearsal as JSON",
    )
    args = parser.parse_args()
    if args.rehearse:
        print(json.dumps(rehearsal_report(), indent=2, sort_keys=True))
        return 0
    value = json.dumps(build_fixture(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text() != value:
            print("registered-lock prototype fixture is stale or missing")
            return 1
        print("registered-lock prototype fixture current")
        return 0
    OUT.write_text(value)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
