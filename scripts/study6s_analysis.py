#!/usr/bin/env python3
"""Study 6S: from the run folders to the readings `docs/PREREG-STUDY6S.md` registers.

    PYTHONPATH=src uv run python scripts/study6s_analysis.py --runs DIR --seal
    PYTHONPATH=src uv run python scripts/study6s_analysis.py --runs DIR --out artifacts/study6s

`--seal` hashes every run's files and both lanes' ledgers into
`artifacts/study6s/runs-sha256.json`; the analysis refuses folders that do not match it.
The analysis scores each run once (`scripts/study5_lib.py`, cached per run beside the
folders, so a stopped analysis resumes) and writes `records.json` and `confirm.json`.

Which runs are analysed. A planned run is analysed when its lane's ledger has it finished,
not set aside by the machine check, made as planned, and the driver's integrity check
passed. Every other planned run is in the intention-to-treat denominator as not covered,
with its reason listed.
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
import study6s_lib as s  # noqa: E402
import study6s_runs as plan_mod  # noqa: E402

from lacuna.envs.registry import ENVS  # noqa: E402

RUN_FILES_SEALED = ("manifest.json", "events.json", "sessions.json")
EVENT_SLACK_S = 5.0  # the pilots' clean runs: at most 2.6 s
FLOORS = ("trust_trace", "union_count", "union_bound")
DESCRIBED = ("seq_gap_tail", "chapman_sa", "ll_bic_hom", "ll_average", "strat_bic")


def folder_hash(folder: Path) -> str:
    """One hash over every file of a run folder, by relative name and content."""
    h = hashlib.sha256()
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        h.update(str(f.relative_to(folder)).encode())
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def lane_dir(runs_dir: Path, run: dict) -> Path:
    return runs_dir / f"lane{run['lane']}"


def dispositions(plan: list[dict], runs_dir: Path, reg: dict | None = None) -> dict[str, dict]:
    """Run -> {"analysed": bool, "why": [...]} from the ledgers and the folders."""
    ledgers = {
        lane: s6.read_ledger(runs_dir / f"lane{lane}" / s6.LEDGER) for lane in range(plan_mod.LANES)
    }
    out = {}
    for r in plan:
        entries = [e for e in ledgers[r["lane"]] if e.get("run") == r["run"]]
        state = s6.states(entries).get(r["run"], "not_made")
        why = []
        if state != "finished":
            why.append(f"ledger: {state}")
        end = next((e for e in entries if e["event"] == "finished"), None)
        if end and end.get("set_aside"):
            why += [f"machine: {x}" for x in end["set_aside"]]
        if end and end.get("not_the_planned_run"):
            why += [f"plan: {x}" for x in end["not_the_planned_run"]]
        folder = lane_dir(runs_dir, r) / r["run"]
        if state == "finished" and not why:
            try:
                events = json.loads((folder / "events.json").read_text())
            except (FileNotFoundError, json.JSONDecodeError):
                events = {}
            integrity = events.get("integrity")
            why += [f"schedule: {x}" for x in late_events(events)]
            if not integrity or not integrity.get("ok"):
                why += [f"integrity: {x}" for x in (integrity or {}).get("problems", ["none"])]
            why += [f"plan: {x}" for x in plan_mod.made_as_planned(r, folder, reg)]
        out[r["run"]] = {"analysed": not why, "why": why}
    return out


def late_events(events: dict, slack_s: float = EVENT_SLACK_S) -> list[str]:
    """Stress events docker finished more than `slack_s` after they were due, or not at
    all. The driver's integrity check does not look at this; pilots 3 and 4 found kills
    that took 30 to 45 s to take effect when four lanes worked at once."""
    out = []
    for e in events.get("events") or []:
        if not e.get("ok") or "done_at_s" not in e:
            out.append(f"{e['action']} of {e['service']} did not happen")
        elif e["done_at_s"] - e["at_s"] > slack_s:
            out.append(
                f"{e['action']} of {e['service']} took effect "
                f"{e['done_at_s'] - e['at_s']:.1f} s late"
            )
    return out


def session_names(folder: Path) -> list[str]:
    """A scripted session has one part per plane; the name is the session's."""
    return sorted({x["session"] for x in json.loads((folder / "sessions.json").read_text())})


def shared_sessions(plan: list[dict], runs_dir: Path) -> list[str]:
    """Sessions that two run folders replayed, from the folders' own files."""
    seen: dict[str, str] = {}
    out = []
    for r in plan:
        folder = lane_dir(runs_dir, r) / r["run"]
        if not (folder / "sessions.json").exists():
            continue
        for name in session_names(folder):
            if name in seen:
                out.append(f"{name}: {seen[name]} and {r['run']}")
            seen[name] = r["run"]
    return out


def _record(args: tuple[str, int]) -> dict:
    folder, seed = Path(args[0]), args[1]
    cache = folder.parent / "_records" / f"{folder.name}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    rec = s.add_table_estimators(lib.run_record(folder, ENVS[plan_mod.ENV], boot_seed=seed))
    cache.parent.mkdir(exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec))
    tmp.replace(cache)
    return rec


def condition_summary(cond: str, planned: list[dict], records: list[dict]) -> dict:
    """Every registered reading of one condition. `records` are the analysed runs."""
    index = {r["run"]: r["index"] for r in planned}
    names = [n for n in (s.PRIMARY, *s.COMPARATORS, *FLOORS, *DESCRIBED)
             if all(n in r["estimates"] for r in records)]  # fmt: skip
    covered = {index[r["run"]]: bool(r["estimates"][s.PRIMARY]["covers"]) for r in records}
    out = {
        "planned": len(planned),
        "analysed": len(records),
        "itt": s.itt(records, len(planned)),
        "itt_block_bootstrap": s.block_bootstrap(covered, len(planned)),
        "per_protocol": {n: lib.coverage(records, n) for n in names} if records else {},
        "itt_by_estimator": {n: s.itt(records, len(planned), n) for n in names},
        "head_to_head": s.head_to_head(records) if records else {},
        "manipulation": s.manipulation(records),
        "interval_above_truth": lib.false_alarms(records, s.PRIMARY),
        "mean_actions": round(sum(r["actions"] for r in records) / len(records), 2)
        if records else None,
        "mean_union_missed_share": round(
            sum(r["union_missed_share"] or 0 for r in records) / len(records), 4
        ) if records else None,
        "by_lane": s.by_group(records, lambda r: r["lane"]),
        "by_block": s.by_group(records, lambda r: f"{index[r['run']] // s.BLOCK:02d}"),
    }  # fmt: skip
    return out


def summarise(plan: list[dict], disp: dict[str, dict], records: list[dict]) -> dict:
    by_run = {r["run"]: r for r in records}
    conditions = {}
    for cond in plan_mod.CONDITIONS:
        planned = [r for r in plan if r["condition"] == cond]
        recs = [by_run[r["run"]] for r in planned if r["run"] in by_run]
        recs = s.add_outage_line(recs)
        conditions[cond] = condition_summary(cond, planned, recs)
    q0, q1, q3 = conditions["q0"], conditions["q1"], conditions["q3"]
    readings = {
        "H1_q1_itt": q1["itt"]["reading"],
        "H1_q1_block_bootstrap": q1["itt_block_bootstrap"]["reading"],
        "H2_q2_itt": conditions["q2"]["itt"]["reading"],
        "H3_q3_manipulation": q3["manipulation"]["reading"],
        "H3_q3_itt": q3["itt"]["reading"],
        "H4_q0_no_interval_above_truth": "held"
        if q0["analysed"] == q0["planned"] > 0
        and q0["interval_above_truth"]["interval_above_truth"] == 0
        else "not held",
        "H5_q1_comparators": {
            n: {
                "interval_score": v["interval_score"]["reading"],
                "coverage": v["coverage_paired"]["reading"],
            }
            for n, v in q1["head_to_head"].items()
        },  # fmt: skip
    }
    return {
        "primary": s.PRIMARY,
        "not_analysed": {k: v["why"] for k, v in disp.items() if not v["analysed"]},
        "conditions": conditions,
        "readings": readings,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--out", type=Path, default=ROOT / "artifacts" / "study6s")
    p.add_argument("--seal", action="store_true")
    p.add_argument("--pilot", action="store_true", help="p6s-* folders; --runs-spec as made")
    p.add_argument("--runs-spec", help="--pilot only: CONDITION=COUNT,...")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()

    counts = None
    if a.runs_spec:
        counts = {k: int(v) for k, v in (x.split("=") for x in a.runs_spec.split(","))}
    plan = plan_mod.plan(pilot=a.pilot, counts=counts)
    seal_path = a.out / "runs-sha256.json"
    present = [r for r in plan if (lane_dir(a.runs, r) / r["run"]).is_dir()]
    if a.seal:
        seal = {
            "ledgers": {
                f"lane{lane}": hashlib.sha256(
                    (a.runs / f"lane{lane}" / s6.LEDGER).read_bytes()
                ).hexdigest()
                for lane in range(plan_mod.LANES)
            },
            "runs": {r["run"]: folder_hash(lane_dir(a.runs, r) / r["run"]) for r in present},
        }
        a.out.mkdir(parents=True, exist_ok=True)
        seal_path.write_text(json.dumps(seal, indent=1, sort_keys=True) + "\n")
        print(f"sealed {len(seal['runs'])} run folders and {plan_mod.LANES} ledgers")
        return
    if not a.pilot:
        seal = json.loads(seal_path.read_text())
        for lane in range(plan_mod.LANES):
            got = hashlib.sha256((a.runs / f"lane{lane}" / s6.LEDGER).read_bytes()).hexdigest()
            if got != seal["ledgers"][f"lane{lane}"]:
                sys.exit(f"lane {lane}'s ledger is not the sealed one")
        for r in present:
            if folder_hash(lane_dir(a.runs, r) / r["run"]) != seal["runs"].get(r["run"]):
                sys.exit(f"{r['run']} is not the sealed folder")
    shared = shared_sessions(plan, a.runs)
    if shared:
        sys.exit("runs share sessions: " + "; ".join(shared[:5]))
    reg = None if a.pilot else json.loads(plan_mod.REGISTERED.read_text())
    disp = dispositions(plan, a.runs, reg)
    todo = [(str(lane_dir(a.runs, r) / r["run"]), r["seed"]) for r in plan
            if disp[r["run"]]["analysed"]]  # fmt: skip
    with ProcessPoolExecutor(a.workers) as pool:
        records = list(pool.map(_record, todo))
    meta = {r["run"]: r for r in plan}
    records = [{**rec, "lane": meta[rec["run"]]["lane"], "index": meta[rec["run"]]["index"],
                "plan_condition": meta[rec["run"]]["condition"]} for rec in records]  # fmt: skip
    result = {
        "study": "6S pilot" if a.pilot else "6S",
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
