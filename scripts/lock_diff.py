"""Machine-classified uv.lock diff for release preparation.

The classifier does not decide policy.  It separates resolver/format-only differences
from semantic dependency changes.  A release decision entry must attach this JSON and
the owner must approve any semantic change explicitly.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path
from typing import Any

SCHEMA = "lacuna.lock-diff/v1"


def load(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ValueError(f"cannot parse {path}: {e}") from e


def package_key(pkg: dict[str, Any]) -> tuple[str, str]:
    return str(pkg.get("name")), str(pkg.get("version"))


def package_semantics(pkg: dict[str, Any]) -> dict[str, Any]:
    """Dependency-relevant content of one uv.lock package entry."""
    out = {
        "source": pkg.get("source"),
        "dependencies": pkg.get("dependencies", []),
        "sdist": pkg.get("sdist"),
        "wheels": pkg.get("wheels", []),
    }
    # Optional dependency and metadata tables can affect resolution meaningfully.
    for key in sorted(pkg):
        if key.startswith("optional-") or key in {"dependency-metadata", "requires-dist"}:
            out[key] = pkg[key]
    return out


def index_packages(doc: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    rows = doc.get("package", [])
    if not isinstance(rows, list):
        raise ValueError("uv.lock package table is not a list")
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if isinstance(row, dict):
            out[package_key(row)] = row
    return out


def is_root_package(row: dict[str, Any]) -> bool:
    return row.get("source", {}) in ({"editable": "."}, {"virtual": "."})


def root_versions(doc: dict[str, Any]) -> dict[str, str]:
    return {key[0]: key[1] for key, row in index_packages(doc).items() if is_root_package(row)}


def classify(old_path: Path, new_path: Path) -> dict[str, Any]:
    old = load(old_path)
    new = load(new_path)
    old_packages = index_packages(old)
    new_packages = index_packages(new)
    old_keys = set(old_packages)
    new_keys = set(new_packages)
    old_roots = {key[0] for key, row in old_packages.items() if is_root_package(row)}
    new_roots = {key[0] for key, row in new_packages.items() if is_root_package(row)}
    root_names = old_roots & new_roots
    dependency_old_keys = {key for key in old_keys if key[0] not in root_names}
    dependency_new_keys = {key for key in new_keys if key[0] not in root_names}
    removed = sorted(dependency_old_keys - dependency_new_keys)
    added = sorted(dependency_new_keys - dependency_old_keys)
    semantic_changed = []
    metadata_only_changed = []
    for name in sorted(root_names):
        old_rows = [row for key, row in old_packages.items() if key[0] == name]
        new_rows = [row for key, row in new_packages.items() if key[0] == name]
        if len(old_rows) == len(new_rows) == 1:
            if package_semantics(old_rows[0]) != package_semantics(new_rows[0]):
                semantic_changed.append({"name": name, "root_project": True})
    for key in sorted(dependency_old_keys & dependency_new_keys):
        if package_semantics(old_packages[key]) != package_semantics(new_packages[key]):
            semantic_changed.append({"name": key[0], "version": key[1]})
        elif old_packages[key] != new_packages[key]:
            metadata_only_changed.append({"name": key[0], "version": key[1]})
    resolver_fields = {}
    for key in sorted(set(old) | set(new)):
        if key == "package":
            continue
        if old.get(key) != new.get(key):
            resolver_fields[key] = {"old": old.get(key), "new": new.get(key)}
    semantic = {
        "packages_removed": [{"name": n, "version": v} for n, v in removed],
        "packages_added": [{"name": n, "version": v} for n, v in added],
        "package_dependency_or_hash_changes": semantic_changed,
        "resolver_field_changes": resolver_fields,
    }
    semantic_change = bool(removed or added or semantic_changed or resolver_fields)
    return {
        "schema": SCHEMA,
        "old": str(old_path),
        "new": str(new_path),
        "root_package_versions": {
            "old": root_versions(old),
            "new": root_versions(new),
        },
        "semantic_change": semantic_change,
        "semantic": semantic,
        "metadata_only_package_changes": metadata_only_changed,
        "policy": (
            "a root project version change alone may be release preparation; dependency "
            "add/remove/version/hash changes require explicit owner approval"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--require-no-semantic-change", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = classify(args.old, args.new)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    if args.require_no_semantic_change and report["semantic_change"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
