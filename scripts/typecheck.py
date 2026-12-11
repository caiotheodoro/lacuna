#!/usr/bin/env python3
"""mypy on src/lacuna from its own locked project. Findings in modules a registration
hashes are held to a committed baseline, because those files cannot be edited; any other
finding fails.

  uv run python scripts/typecheck.py            # check
  uv run python scripts/typecheck.py --write-baseline   # record the sealed findings

The sealed list comes from the registrations (artifacts/study6s/registered.json,
artifacts/study7s/registered.json), never hand-typed. The tool project is
tools/typecheck, locked apart from the root uv.lock, which the registrations hash.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SEALED = sorted(
    {
        f
        for s in ("study6s", "study7s")
        for f in json.loads((ROOT / "artifacts" / s / "registered.json").read_text())[
            "files_sha256"
        ]  # a dict: path -> sha256
        if f.startswith("src/")
    }
)
BASELINE = ROOT / "tests" / "fixtures" / "typecheck-sealed-baseline.json"
LINE = re.compile(
    r"^(?P<path>[^:]+):(?P<line>\d+): error: (?P<msg>.*?)(?:  \[(?P<code>[\w-]+)\])?$"
)


class TypecheckFailure(RuntimeError):
    """The checker itself failed; findings and invocation failure are different."""


def run_mypy() -> list[dict]:
    out = subprocess.run(
        [
            "uv",
            "run",
            "--project",
            "tools/typecheck",
            "mypy",
            "--python-executable",
            sys.executable,
            "--no-error-summary",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"},
    )
    findings = [m.groupdict() for m in map(LINE.match, out.stdout.splitlines()) if m]
    unparsed = [line for line in out.stdout.splitlines() if line.strip() and not LINE.match(line)]
    errors: list[str] = []
    if out.stderr.strip():
        errors.append("mypy wrote stderr:\n" + out.stderr.rstrip())
    if unparsed:
        errors.append("mypy wrote unparsed stdout:\n" + "\n".join(unparsed))
    if out.returncode not in (0, 1):
        errors.append(f"mypy exited {out.returncode}")
    elif out.returncode == 1 and not findings:
        errors.append("mypy exited 1 without a parseable finding")
    if errors:
        raise TypecheckFailure("\n".join(errors))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="rewrite the sealed-module baseline from the current findings",
    )
    args = parser.parse_args(argv)
    try:
        found = run_mypy()
    except TypecheckFailure as exc:
        print(f"typecheck failed to run cleanly: {exc}", file=sys.stderr)
        return 1
    sealed = [f for f in found if f["path"] in SEALED]
    other = [f for f in found if f["path"] not in SEALED]
    if args.write_baseline:
        BASELINE.write_text(json.dumps(sealed, indent=2, sort_keys=True) + "\n")
        print(f"wrote {BASELINE} with {len(sealed)} findings in {len(SEALED)} sealed modules")
    base = json.loads(BASELINE.read_text()) if BASELINE.exists() else []
    new_sealed = [f for f in sealed if f not in base]
    for f in other + new_sealed:
        print(f"{f['path']}:{f['line']}: {f['msg']} [{f['code']}]")
    return 1 if other or new_sealed else 0


if __name__ == "__main__":
    sys.exit(main())
