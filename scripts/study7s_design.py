#!/usr/bin/env python3
"""What study 7S's check and rules do on study 6S's runs. Post hoc; the design's basis.

    PYTHONPATH=src uv run python scripts/study7s_design.py [--check]

Reads `artifacts/study6s/records.json` (the 261 analysed runs of study 6S) and writes
`artifacts/study7s/design-6s.json`: per condition, how often the check
`lacuna.estimators.fit_check.sa_hom_fit` fires, whether it tells the missed runs from the
covered ones, what the gated interval covers, and the coverage and interval score of the
two rules that use no estimator. The check and the rules were chosen while looking at
these runs, so nothing here is a test of them. `docs/PREREG-STUDY7S.md` quotes this file
for its predictions; the test is study 7S.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study6s_lib as s  # noqa: E402
import study7s_lib as s7  # noqa: E402

RECORDS = ROOT / "artifacts" / "study6s" / "records.json"
OUT = ROOT / "artifacts" / "study7s" / "design-6s.json"
NAMES = (s.PRIMARY, s7.GATED, *s7.RULES, "placebo_width", *s7.FLOORS)


def build() -> dict:
    records = [s7.add_rows(r) for r in json.loads(RECORDS.read_text())]
    out: dict = {
        "source": "artifacts/study6s/records.json",
        "status": "post hoc: the check and the rules were chosen on these runs",
        "rules": {"rule_ratio": s7.RULE_RATIO, "rule_add": s7.RULE_ADD},
        "threshold": round(s7.fit_check.THRESHOLD, 6),
        "conditions": {},
    }
    for cond in ("q0", "q1", "q2", "q3"):
        recs = [r for r in records if r["plan_condition"] == cond]
        out["conditions"][cond] = {
            "analysed": len(recs),
            "fit_check": s7.check_summary(recs),
            "gate": s7.gate_summary(recs),
            "covered_of_analysed": {
                n: sum(bool(r["estimates"][n]["covers"]) for r in recs) for n in NAMES
            },
            "scores": s7.score_summary(recs, NAMES),
            "head_to_head_rules": s.head_to_head(recs, s7.RULES),
        }
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="fail if the committed file is stale")
    a = p.parse_args()
    text = json.dumps(build(), indent=1, sort_keys=True) + "\n"
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run scripts/study7s_design.py")
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
