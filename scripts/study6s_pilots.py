#!/usr/bin/env python3
"""Study 6S: what the pilots found, one row per pilot run, into `artifacts/study6s/pilots.json`.

    PYTHONPATH=src uv run python scripts/study6s_pilots.py --pilots DIR

`DIR` holds `pilot1`, `pilot2`, ... as `scripts/study6s_runs.py --pilot` left them. The
pilots were made while the conditions were still being chosen, so each row carries the
parameters its own manifest records and not the registered ones. No pilot run is a run of
the study, and no session or stress seed of a pilot is used by a registered run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study6s_lib as s  # noqa: E402

from lacuna.envs.registry import ENVS  # noqa: E402

SHOWN = ("ll_sa_hom", "chapman_te", "ll_independence", "ll_bic", "ll_bic_extended",
         "placebo_width", "trust_trace", "union_count", "union_bound")  # fmt: skip


def row(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_text())
    params = {
        k: manifest["params"].get(k)
        for k in ("seed0", "tickets", "pace", "stagger", "lead", "condition", "stress_seed")
    }
    out = {"pilot": folder.parents[1].name, "lane": folder.parent.name, "run": folder.name,
           "params": params, "dirty": manifest.get("dirty")}  # fmt: skip
    try:
        events = json.loads((folder / "events.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        events = {}
    out["integrity"] = events.get("integrity")
    out["events_late_s"] = [
        round(e["done_at_s"] - e["at_s"], 1) for e in events.get("events") or [] if "done_at_s" in e
    ]
    out["max_call_lag_s"] = max(
        (v.get("max_lag_s", 0.0) for v in (events.get("timing") or {}).values()), default=None
    )
    if not (out["integrity"] or {}).get("ok"):
        return out
    cache = folder.parent / "_records" / f"{folder.name}.json"
    if cache.exists():
        rec = json.loads(cache.read_text())
    else:
        rec = s.add_table_estimators(
            lib.run_record(folder, ENVS["backoffice_churn"], boot_seed=params["stress_seed"])
        )
    out |= {
        "actions": rec["actions"],
        "union_count": rec["union_count"],
        "duration_s": rec["duration_s"],
        "span_relay_outage_s": rec["span_relay_outage_s"],
        "lost_by_both": rec["lost_by_both"],
        "shown_by_position": rec["shown_by_position"],
        "estimates": {k: {f: rec["estimates"][k][f] for f in ("point", "lo", "hi", "covers")}
                      for k in SHOWN},
    }  # fmt: skip
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pilots", type=Path, required=True)
    p.add_argument("--out", type=Path, default=ROOT / "artifacts" / "study6s" / "pilots.json")
    a = p.parse_args()
    rows = [row(f) for f in sorted(a.pilots.glob("pilot*/lane*/p6s-*")) if f.is_dir()]
    by: dict[str, dict] = {}
    for r in rows:
        key = f"{r['pilot']}/{r['run'].split('-')[1]}"
        g = by.setdefault(key, {"runs": 0, "scored": 0, "ll_sa_hom_covered": 0,
                                "with_an_event_over_5_s_late": 0, "lost": 0, "lost_shown": 0,
                                "rest": 0, "rest_shown": 0})  # fmt: skip
        g["runs"] += 1
        g["with_an_event_over_5_s_late"] += any(x > 5 for x in r["events_late_s"])
        if "estimates" in r:
            g["scored"] += 1
            g["ll_sa_hom_covered"] += r["estimates"]["ll_sa_hom"]["covers"]
            lost = r["lost_by_both"] or {}
            g["lost"] += lost.get("actions", 0)
            g["lost_shown"] += lost.get("shown_by_end_state", 0)
            g["rest"] += lost.get("rest", 0)
            g["rest_shown"] += lost.get("rest_shown", 0)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"by_pilot_and_condition": by, "runs": rows}, indent=1,
                                sort_keys=True) + "\n")  # fmt: skip
    print(json.dumps(by, indent=1))


if __name__ == "__main__":
    main()
