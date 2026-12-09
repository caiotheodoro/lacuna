#!/usr/bin/env python3
"""Study-8 analysis scaffold. Refuses to analyse without registered runs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    argparse.ArgumentParser(
        description="Study-8 analysis scaffold; refuses without registered runs."
    ).parse_args()
    missing = [
        rel
        for rel in ("artifacts/study8/registered.json", "artifacts/study8/runs-sha256.json")
        if not (ROOT / rel).exists()
    ]
    print("study8 analysis refused: missing " + ", ".join(missing), file=sys.stderr)
    print("no records.json or confirm.json was written", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
