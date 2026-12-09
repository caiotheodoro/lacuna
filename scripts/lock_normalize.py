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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_VERSION = re.compile(r'(\[\[package\]\]\nname = "lacuna-mse"\nversion = )"[^"]+"')
OUT = ROOT / "tests" / "fixtures" / "registered-lock.json"


def normalise_lock(text: str) -> str:
    replaced, count = ROOT_VERSION.subn(r'\1"*"', text)
    if count != 1:
        raise ValueError(f"expected exactly one lacuna-mse root package version, found {count}")
    return replaced


def normalised_lock_digest(text: str) -> str:
    return hashlib.sha256(normalise_lock(text).encode()).hexdigest()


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
    args = parser.parse_args()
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
