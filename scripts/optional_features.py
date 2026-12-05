#!/usr/bin/env python3
"""The optional-feature matrix, this environment's probe, and skip-cause labels."""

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
    return [dict(zip(matrix["test_fields"], row, strict=True)) for row in matrix["tests"]]


def probe(path: Path = MATRIX) -> dict:
    """Which optional features are detectable here, read by find_spec alone."""
    try:
        raw = path.read_bytes()
        matrix = load_matrix(path)
    except (OSError, MatrixError):
        return {"matrix": "absent", "features": {}}
    features = {}
    for name, feature in sorted(matrix["optional_features"].items()):
        missing = sorted(p for p in feature["packages"] if importlib.util.find_spec(p) is None)
        features[name] = {"installed": not missing, "missing": missing}
    return {
        "matrix_schema": matrix["schema"],
        "matrix_sha256": hashlib.sha256(raw).hexdigest(),
        "decision": matrix["decision"],
        "features": features,
    }


def skip_causes(test_ids: list[str], path: Path = MATRIX) -> dict[str, list[str]]:
    known = {r["id"]: r["cause"] for r in rows(load_matrix(path))}
    out: dict[str, list[str]] = {}
    for test_id in sorted(test_ids):
        plain = test_id.rsplit("[", 1)[0] if "[" in test_id else test_id
        out.setdefault(known.get(plain, "unknown"), []).append(test_id)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--probe", action="store_true", help="print the state as JSON")
    args = ap.parse_args(argv)
    if args.probe:
        print(json.dumps(probe(), sort_keys=True))
    else:
        matrix = load_matrix()
        print(f"optional-features: {len(matrix['tests'])} tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
