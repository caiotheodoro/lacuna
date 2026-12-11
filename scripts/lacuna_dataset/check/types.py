"""Strict type checks, moved verbatim out of the flat scripts/validate_dataset.py."""

from __future__ import annotations

import math
from pathlib import Path

from lacuna_dataset.check.constants import (
    EPISODE_FEATURES,
    NULLABLE,
    RUN_FEATURES,
    S5_FEATURES,
    S5_NULLABLE,
    STUDY5_FILE,
    Check,
    allowed_files,
)
from lacuna_dataset.check.privacy import reasoning_findings
from lacuna_dataset.check.util import _jsonl


def check_release_content(dataset_dir: Path) -> Check:
    """No transcript and no provider reasoning text, in any field or file."""
    problems = []
    for p in sorted(dataset_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(dataset_dir))
        if "transcript" in p.name.lower():
            problems.append(f"{rel}: a transcript file")
        bad = reasoning_findings(p.read_text(errors="replace"))
        if bad:
            problems.append(f"{rel}: {len(bad)} reasoning_content outside a key-name mention")
        if p.suffix == ".jsonl":
            for i, row in enumerate(_jsonl(p)):
                if "transcript" in row:
                    problems.append(f"{rel} row {i}: a transcript field")
                if row.get("transcripts_included") is not False and p.name == "runs.jsonl":
                    problems.append(f"{rel} row {i}: transcripts_included is not false")
    return (
        "release content",
        not problems,
        "; ".join(problems[:4]) or "no transcript, no reasoning_content, nowhere",
    )


def check_files(dataset_dir: Path, artifacts: Path) -> Check:
    want = allowed_files(artifacts)
    have = {str(p.relative_to(dataset_dir)) for p in dataset_dir.rglob("*") if p.is_file()}
    extra, missing = sorted(have - want), sorted(want - have)
    return (
        "file allowlist",
        not extra and not missing,
        f"extra {extra}; missing {missing}" if extra or missing else f"exactly {len(want)} files",
    )


def type_problems(value, spec: dict, path: str, nullable: set[str] = NULLABLE) -> list[str]:
    """Strict JSON types: an int is not 41.0, a bool is not 1, no key extra or missing."""
    if value is None:
        return [] if path in nullable else [f"{path}: null"]
    if "dtype" in spec:
        dtype = spec["dtype"]
        ok = {
            "string": isinstance(value, str),
            "int64": isinstance(value, int) and not isinstance(value, bool),
            "float64": isinstance(value, float) and math.isfinite(value),
            "bool": isinstance(value, bool),
        }[dtype]
        return [] if ok else [f"{path}: {type(value).__name__} {value!r} is not {dtype}"]
    if "sequence" in spec:
        if not isinstance(value, list):
            return [f"{path}: not a list"]
        out = []
        for v in value:
            out += type_problems(v, {"dtype": spec["sequence"]}, path + "[]", nullable)
        return out
    fields = spec.get("list") or spec.get("struct")
    items = value if "list" in spec else [value]
    if "list" in spec and not isinstance(value, list):
        return [f"{path}: not a list"]
    out = []
    for item in items:
        out += row_type_problems(item, fields, path + ("[]" if "list" in spec else ""), nullable)
    return out


def row_type_problems(
    row, fields: list[dict], prefix: str = "", nullable: set[str] = NULLABLE
) -> list[str]:
    if not isinstance(row, dict):
        return [f"{prefix or 'row'}: not an object"]
    names = [f["name"] for f in fields]
    if list(row) != names:
        return [f"{prefix or 'row'}: keys {list(row)} != {names}"]
    out = []
    for f in fields:
        path = f"{prefix}.{f['name']}" if prefix else f["name"]
        spec = {k: v for k, v in f.items() if k != "name"}
        out += type_problems(row[f["name"]], spec, path, nullable)
    return out


def check_types(dataset_dir: Path) -> Check:
    problems = []
    for p in sorted((dataset_dir / "episodes").glob("*.jsonl")):
        seen = set()
        for i, row in enumerate(_jsonl(p)):
            problems += [f"{p.name}:{i}: {e}" for e in row_type_problems(row, EPISODE_FEATURES)]
            key = (row.get("run"), row.get("seed"))
            if key in seen:
                problems.append(f"{p.name}:{i}: duplicate {key}")
            seen.add(key)
    runs = _jsonl(dataset_dir / "runs.jsonl")
    for i, row in enumerate(runs):
        problems += [f"runs.jsonl:{i}: {e}" for e in row_type_problems(row, RUN_FEATURES)]
    names = [r.get("run") for r in runs]
    if len(set(names)) != len(names):
        problems.append(
            f"runs.jsonl: duplicate run rows {sorted(n for n in names if names.count(n) > 1)}"
        )
    s5 = dataset_dir / STUDY5_FILE
    seen = set()
    for i, row in enumerate(_jsonl(s5) if s5.exists() else []):
        problems += [
            f"{STUDY5_FILE}:{i}: {e}"
            for e in row_type_problems(row, S5_FEATURES, nullable=S5_NULLABLE)
        ]
        if isinstance(row, dict) and row.get("run") in seen:
            problems.append(f"{STUDY5_FILE}:{i}: duplicate {row.get('run')}")
        seen.add(row.get("run") if isinstance(row, dict) else None)
    return (
        "strict types",
        not problems,
        "; ".join(problems[:4]) or "every row matches the pinned schema; no duplicates",
    )
