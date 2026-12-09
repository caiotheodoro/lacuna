#!/usr/bin/env python3
"""Prepare the τ² retail design measurement.

Wave 1 contains no upstream τ²-bench assets, so this command deliberately
refuses to produce a measurement artifact. Once byte-pinned MIT-licensed
assets are authorized and vendored, this script is the place to implement the
registered gold-action design check. It must never synthesize placeholder
shares or hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "src" / "lacuna" / "envs" / "tau2_retail" / "data"
FIXTURE = ROOT / "tests" / "fixtures" / "tau2" / "gold_replay.json"
OUT = ROOT / "artifacts" / "tau2" / "design.json"


def canonical_bytes(value: Any) -> bytes:
    """Canonical JSON bytes used by the planned end-state comparison."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def missing_inputs() -> list[Path]:
    required = [
        DATA_DIR / name
        for name in ("db.json", "tasks.json", "policy.md", "LICENSE", "PROVENANCE.md")
    ]
    required.append(FIXTURE)
    return [path for path in required if not path.exists()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify a committed design artifact once it legitimately exists",
    )
    parser.parse_args(argv)
    missing = missing_inputs()
    if missing:
        print(
            "input missing: " + ", ".join(str(path.relative_to(ROOT)) for path in missing),
            file=sys.stderr,
        )
        print(
            "no τ² measurement artifact was written; authorize and byte-pin upstream assets first",
            file=sys.stderr,
        )
        return 2
    print(
        "τ² inputs are present, but the port/design implementation is not yet implemented",
        file=sys.stderr,
    )
    print(f"refusing to write {OUT.relative_to(ROOT)}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
