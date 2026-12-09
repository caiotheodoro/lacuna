#!/usr/bin/env python3
"""Frontier-run cost calculator from committed token counts.

Prices must be supplied explicitly as USD per million input/output tokens. The
script does not read a live pricing page and makes no current-price claim.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "artifacts" / "episodes" / "confirm" / "receipt.json"


def committed_tokens(path: Path = RECEIPT) -> dict[str, int]:
    receipt = json.loads(path.read_text())
    calls = receipt["calls"]
    return {
        "input": sum(int(call["in"]) for call in calls),
        "output": sum(int(call["out"]) for call in calls),
        "calls": len(calls),
    }


def cost(tokens: dict[str, int], usd_per_m_in: float, usd_per_m_out: float) -> float:
    return tokens["input"] * usd_per_m_in / 1_000_000 + tokens["output"] * usd_per_m_out / 1_000_000


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--usd-per-m-in", type=float, required=True)
    parser.add_argument("--usd-per-m-out", type=float, required=True)
    args = parser.parse_args()
    tokens = committed_tokens()
    print(
        json.dumps(
            {
                "tokens": tokens,
                "cost_usd": round(cost(tokens, args.usd_per_m_in, args.usd_per_m_out), 6),
                "price_provenance": "command line; no live page read",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
