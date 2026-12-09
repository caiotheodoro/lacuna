#!/usr/bin/env python3
"""Study-8 runner scaffold. Refuses unregistered execution.

The real runner cannot exist before the τ² environment, registration freeze,
signed tag/deposit and recorded pools lawfully exist. This file is deliberately
a non-executing guard, not a hidden pilot path.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    argparse.ArgumentParser(
        description="Study-8 runner scaffold; refuses unregistered execution."
    ).parse_args()
    missing = []
    for rel in (
        "docs/PREREG-STUDY8.md",
        "artifacts/study8/registered.json",
        "artifacts/tau2/design.json",
    ):
        if not (ROOT / rel).exists():
            missing.append(rel)
    print("study8 execution refused: missing " + ", ".join(missing), file=sys.stderr)
    print(
        (
            "freeze docs/PREREG-STUDY8.md, register the draw, and complete the τ² design "
            "artifact first"
        ),
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
