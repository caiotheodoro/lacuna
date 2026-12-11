"""No unsealed, unfrozen script is over 1,500 lines (issue #13).

The three 3,000-line scripts were split into packages in scripts/lacuna_dataset/
and scripts/lacuna_paper/. Sealed (registration-hashed) and frozen files are
exempt: they cannot be edited at all.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 1500

# scripts/hygiene.py lines 221-227: the frozen set the hygiene gate protects.
FROZEN_PARTS = ("scripts/study5_lib.py", "scripts/study5_posthoc3.py")


def _sealed() -> set[str]:
    sealed: set[str] = set()
    for reg in ("artifacts/study6s/registered.json", "artifacts/study7s/registered.json"):
        data = json.loads((ROOT / reg).read_text())
        sealed |= set(data["files_sha256"])
    return sealed


def test_no_unsealed_script_is_over_1500_lines():
    tracked = subprocess.run(
        ["git", "ls-files", "scripts/**/*.py", "scripts/*.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    sealed = _sealed()
    too_long = []
    for rel in tracked:
        if rel in sealed or rel in FROZEN_PARTS or rel.startswith("rig/"):
            continue
        lines = len((ROOT / rel).read_text().splitlines())
        if lines > LIMIT:
            too_long.append(f"{rel}: {lines} lines")
    assert not too_long, "unsealed scripts over the limit:\n" + "\n".join(too_long)
