"""Tests for the machine-classified uv.lock release diff."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write_lock(path: Path, project_version: str, dep_version: str = "1.0") -> None:
    path.write_text(
        f'''version = 1
requires-python = ">=3.11"

[[package]]
name = "lacuna-mse"
version = "{project_version}"
source = {{ editable = "." }}
dependencies = [
    {{ name = "numpy" }},
]

[[package]]
name = "numpy"
version = "{dep_version}"
source = {{ registry = "https://example.invalid" }}
sdist = {{ url = "https://example.invalid/numpy.tar.gz", hash = "sha256:abc" }}
wheels = []
'''
    )


def run_diff(old: Path, new: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "scripts/lock_diff.py", str(old), str(new), *extra],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_root_version_change_is_not_a_semantic_dependency_change(tmp_path):
    old = tmp_path / "old.lock"
    new = tmp_path / "new.lock"
    write_lock(old, "1.0.0")
    write_lock(new, "1.0.1")
    got = run_diff(old, new, "--require-no-semantic-change")
    assert got.returncode == 0, got.stdout + got.stderr
    report = json.loads(got.stdout)
    assert report["schema"] == "lacuna.lock-diff/v1"
    assert report["semantic_change"] is False
    assert report["root_package_versions"]["new"]["lacuna-mse"] == "1.0.1"


def test_dependency_version_or_hash_change_is_semantic(tmp_path):
    old = tmp_path / "old.lock"
    new = tmp_path / "new.lock"
    write_lock(old, "1.0.0")
    write_lock(new, "1.0.1", "1.1")
    got = run_diff(old, new, "--require-no-semantic-change")
    assert got.returncode == 1
    report = json.loads(got.stdout)
    assert report["semantic_change"] is True
    assert report["semantic"]["packages_added"] == [{"name": "numpy", "version": "1.1"}]
    assert report["semantic"]["packages_removed"] == [{"name": "numpy", "version": "1.0"}]
