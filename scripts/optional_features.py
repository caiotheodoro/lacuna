#!/usr/bin/env python3
"""The optional-feature matrix of validation, and the state of this environment.

The matrix is `tests/optional_feature_matrix.json`: why each test that a validation
run may skip is skipped, and which dependency group installs the two package-caused
cases. `--probe` prints the matrix's hash and whether each feature's packages are
importable here. It never imports those packages: `importlib.util.find_spec` is the
whole reading.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "tests" / "optional_feature_matrix.json"
SCHEMA = "lacuna-optional-feature-matrix/1"


class MatrixError(Exception):
    pass


def load_matrix(path: Path = MATRIX) -> dict:
    try:
        body = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise MatrixError(f"{path}: no readable optional-feature matrix") from exc
    if body.get("schema") != SCHEMA:
        raise MatrixError(f"{path}: schema {body.get('schema')!r}, not {SCHEMA!r}")
    return body


def rows(matrix: dict) -> list[dict]:
    """The matrix's compact test rows as dictionaries."""
    fields = matrix["test_fields"]
    return [dict(zip(fields, row, strict=True)) for row in matrix["tests"]]


def probe(path: Path = MATRIX) -> dict:
    """The matrix and which of its optional features are importable here."""
    try:
        raw = path.read_bytes()
        matrix = load_matrix(path)
    except (OSError, MatrixError):
        return {"matrix": "absent", "features": {}}
    tests = rows(matrix)
    features = {}
    for name, feature in sorted((matrix.get("optional_features") or {}).items()):
        packages = {p: importlib.util.find_spec(p) is not None for p in feature["packages"]}
        missing = sorted(p for p, found in packages.items() if not found)
        features[name] = {
            "dependency_group": feature["group"],
            "packages": packages,
            "installed": not missing,
            "missing": missing,
            "tests": sorted(r["id"] for r in tests if r.get("group") == name),
        }
    return {
        "matrix_schema": matrix["schema"],
        "matrix_sha256": hashlib.sha256(raw).hexdigest(),
        "decision": matrix["decision"],
        "features": features,
    }


def feature_word(state: dict | None, absent: str = "not recorded") -> str:
    """A short human-readable form of a probe, never a guess when none was kept."""
    features = ((state or {}).get("features") or {}) if isinstance(state, dict) else {}
    if not features:
        return absent
    return ", ".join(
        f"{name} {'present' if row.get('installed') else 'missing'}"
        for name, row in sorted(features.items())
    )


def skip_causes(test_ids: list[str], path: Path = MATRIX) -> dict[str, list[str]]:
    """The skipped tests named, split by the matrix's cause."""
    matrix = load_matrix(path)
    known = {r["id"]: r["cause"] for r in rows(matrix)}
    out: dict[str, list[str]] = {}
    for test_id in sorted(test_ids):
        plain = test_id.rsplit("[", 1)[0] if "[" in test_id else test_id
        out.setdefault(known.get(plain, "unknown"), []).append(test_id)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--probe", action="store_true", help="print the state as JSON")
    args = ap.parse_args(argv)
    if args.probe:
        print(json.dumps(probe(), sort_keys=True))
        return 0
    matrix = load_matrix()
    print(
        "optional-features: "
        f"{len(matrix['tests'])} tests, {len(matrix['optional_features'])} optional features"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
