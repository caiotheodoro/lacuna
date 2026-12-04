#!/usr/bin/env python3
"""Study 7S: the analysis, run once after the last run (`docs/PREREG-STUDY7S.md`).

    PYTHONPATH=src uv run python scripts/study7s_analysis.py --runs DIR --seal
    PYTHONPATH=src uv run python scripts/study7s_analysis.py --runs DIR
    PYTHONPATH=src uv run python scripts/study7s_analysis.py --runs DIR --pilot \
        --runs-spec q1=2,q3=2 --out /tmp/x

Which runs are analysed, and each run's record, are study 6S's code, unedited
(`scripts/study6s_analysis.py`: `dispositions`, `late_events`, `shared_sessions`,
`_record`, `folder_hash`). What is added is in `scripts/study7s_lib.py`. Writes
`artifacts/study7s/records.json`, `confirm.json` and, with `--seal`, `runs-sha256.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study6_runs as s6  # noqa: E402
import study6s_analysis as a6  # noqa: E402
import study6s_lib as s  # noqa: E402
import study7s_lib as s7  # noqa: E402
import study7s_runs as plan_mod  # noqa: E402


def condition_summary(planned: list[dict], records: list[dict]) -> dict:
    index = {r["run"]: r["index"] for r in planned}
    names = [n for n in (*s7.TABLE, "outage_line", *s7.FLOORS)
             if all(n in r["estimates"] for r in records)]  # fmt: skip
    return {
        "planned": len(planned),
        "analysed": len(records),
        "itt": s.itt(records, len(planned)),
        "itt_by_estimator": {n: s.itt(records, len(planned), n) for n in names},
        "per_protocol": {n: lib.coverage(records, n) for n in names} if records else {},
        "scores": s7.score_summary(records, names),
        "head_to_head_rules": s.head_to_head(records, s7.RULES) if records else {},
        "manipulation": s.manipulation(records),
        "interval_above_truth": lib.false_alarms(records, s.PRIMARY),
        "fit_check": s7.check_summary(records),
        "gate": s7.gate_summary(records),
        "mean_actions": round(sum(r["actions"] for r in records) / len(records), 2)
        if records else None,
        "by_lane": s.by_group(records, lambda r: r["lane"]),
        "by_block": s.by_group(records, lambda r: f"{index[r['run']] // s.BLOCK:02d}"),
    }  # fmt: skip


def summarise(plan: list[dict], disp: dict[str, dict], records: list[dict]) -> dict:
    by_run = {r["run"]: r for r in records}
    conditions = {}
    for cond in plan_mod.CONDITIONS:
        planned = [r for r in plan if r["condition"] == cond]
        recs = s.add_outage_line([by_run[r["run"]] for r in planned if r["run"] in by_run])
        conditions[cond] = condition_summary(planned, recs)
    q1, q3 = conditions["q1"], conditions["q3"]
    c1, c3 = q1["fit_check"], q3["fit_check"]
    ps = {
        "D2_check_fires_more_on_q3_than_q1": s7.fisher_greater(
            c3["fired"], c3["runs"] - c3["fired"], c1["fired"], c1["runs"] - c1["fired"]
        ),
        "D3_within_q3_fired_runs_miss_more": c3["p_fired_runs_miss_more"],
    }
    for rule, row in (q1["head_to_head_rules"] or {}).items():
        ps[f"R_q1_interval_score_{rule}"] = row["interval_score"]["p"]
        ps[f"R_q1_coverage_{rule}"] = row["coverage_paired"]["p"]
    fam = s7.family(ps)

    def rule_reading(rule: str) -> str:
        row = (q1["head_to_head_rules"] or {}).get(rule)
        if row is None or not fam[f"R_q1_interval_score_{rule}"]["below_alpha"]:
            return "not separated"
        i = row["interval_score"]
        return "primary better" if i["primary_better"] > i["comparator_better"] else "rule better"

    share1 = c1["share_fired"]
    readings = {
        "H1_q1_replication": "replicated"
        if q1["itt"]["covered"] >= s7.REPLICATION_MIN * q1["planned"] else "not replicated",
        "H1_q1_itt_alone": q1["itt"]["reading"],
        "H2_q3_manipulation": q3["manipulation"]["reading"],
        "H2_q3_itt": q3["itt"]["reading"],
        "D1_check_quiet_on_q1": "quiet"
        if share1 is not None and share1 <= s7.QUIET_MAX else "not quiet",
        "D2_check_fires_more_on_q3": "separates the conditions"
        if fam["D2_check_fires_more_on_q3_than_q1"]["below_alpha"] else "not separated",
        "D3_check_tells_missed_runs_within_q3": "tells them"
        if fam["D3_within_q3_fired_runs_miss_more"]["below_alpha"] else "does not tell them",
        "D4_gate_on_q3": q3["gate"]["reading"],
        "R_q1_interval_score": {rule: rule_reading(rule) for rule in s7.RULES},
    }  # fmt: skip
    return {
        "primary": s.PRIMARY,
        "not_analysed": {k: v["why"] for k, v in disp.items() if not v["analysed"]},
        "conditions": conditions,
        "tests": fam,
        "readings": readings,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--out", type=Path, default=ROOT / "artifacts" / "study7s")
    p.add_argument("--seal", action="store_true")
    p.add_argument("--pilot", action="store_true", help="p7s-* folders; --runs-spec as made")
    p.add_argument("--runs-spec", help="--pilot only: CONDITION=COUNT,...")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()

    counts = None
    if a.runs_spec:
        counts = {k: int(v) for k, v in (x.split("=") for x in a.runs_spec.split(","))}
    plan = plan_mod.plan(pilot=a.pilot, counts=counts)
    seal_path = a.out / "runs-sha256.json"
    present = [r for r in plan if (a6.lane_dir(a.runs, r) / r["run"]).is_dir()]

    def ledger_hash(lane: int) -> str:
        return hashlib.sha256((a.runs / f"lane{lane}" / s6.LEDGER).read_bytes()).hexdigest()

    if a.seal:
        seal = {
            "ledgers": {f"lane{lane}": ledger_hash(lane) for lane in range(plan_mod.LANES)},
            "runs": {r["run"]: a6.folder_hash(a6.lane_dir(a.runs, r) / r["run"]) for r in present},
        }
        a.out.mkdir(parents=True, exist_ok=True)
        seal_path.write_text(json.dumps(seal, indent=1, sort_keys=True) + "\n")
        print(f"sealed {len(seal['runs'])} run folders and {plan_mod.LANES} ledgers")
        return
    if not a.pilot:
        seal = json.loads(seal_path.read_text())
        for lane in range(plan_mod.LANES):
            if ledger_hash(lane) != seal["ledgers"][f"lane{lane}"]:
                sys.exit(f"lane {lane}'s ledger is not the sealed one")
        for r in present:
            if a6.folder_hash(a6.lane_dir(a.runs, r) / r["run"]) != seal["runs"].get(r["run"]):
                sys.exit(f"{r['run']} is not the sealed folder")
    shared = a6.shared_sessions(plan, a.runs)
    if shared:
        sys.exit("runs share sessions: " + "; ".join(shared[:5]))
    reg = None if a.pilot else json.loads(plan_mod.REGISTERED.read_text())
    disp = a6.dispositions(plan, a.runs, reg)
    todo = [(str(a6.lane_dir(a.runs, r) / r["run"]), r["seed"]) for r in plan
            if disp[r["run"]]["analysed"]]  # fmt: skip
    with ProcessPoolExecutor(a.workers) as pool:
        records = [s7.add_rows(rec) for rec in pool.map(a6._record, todo)]
    meta = {r["run"]: r for r in plan}
    records = [{**rec, "lane": meta[rec["run"]]["lane"], "index": meta[rec["run"]]["index"],
                "plan_condition": meta[rec["run"]]["condition"]} for rec in records]  # fmt: skip
    result = {
        "study": "7S pilot" if a.pilot else "7S",
        "plan_runs": len(plan),
        "sessions_shared_between_runs": 0,
        **summarise(plan, disp, records),
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "records.json").write_text(json.dumps(records, sort_keys=True) + "\n")
    (a.out / "confirm.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(json.dumps(result["readings"], indent=1))


if __name__ == "__main__":
    main()
