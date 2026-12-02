#!/usr/bin/env python3
"""Print artifacts/sim_coverage.json as the markdown table in docs/SIM-FINDINGS.md.

Docs quote this output, never hand-typed numbers (AGENTS.md rule 2).

Usage:
  python3 scripts/sim_table.py > /tmp/table.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from lacuna.floor import FLOOR, require_floor, split_sets

SRC = Path(__file__).resolve().parents[1] / "artifacts" / "sim_coverage.json"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("source", nargs="?", type=Path, default=SRC, help="sim_coverage.json to render")
    args = ap.parse_args(argv)
    r = json.loads(args.source.read_text())
    print(f"Source: `artifacts/sim_coverage.json`, reps={r['reps']}, seed={r['seed']}.\n")
    print("| scenario | estimator | coverage ± MCSE | unbounded | mean width | bias | RMSE |")
    print("|---|---|---|---|---|---|---|")
    for s, sc in r["scenarios"].items():
        # The floor rows lead each scenario and are never skipped (AGENTS.md rule 5).
        for ws, rows in split_sets(sc["estimators"]).items():
            require_floor(rows, f"{s}@{ws}", auditor="auditor" in ws)
        ests = sc["estimators"]
        for e, m in sorted(ests.items(), key=lambda kv: (kv[0].split("@")[0] not in FLOOR, kv[0])):
            w = "—" if m["mean_width"] is None else m["mean_width"]
            print(
                f"| {s} | `{e}` | {m['coverage']:.3f} ± {m['coverage_mcse']:.3f} "
                f"| {m['unbounded_rate']:.2f} | {w} | {m['bias']} | {m['rmse']} |"
            )


if __name__ == "__main__":
    main()
