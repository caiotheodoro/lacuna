#!/usr/bin/env python3
"""The registered τ² retail gold-action design measurement.

No model, telemetry or estimator is involved. The script builds seeded lacuna
episodes from accepted vendored τ² retail tasks, replays their scripted gold
actions through the port, and measures what the field-level end-state witness
attributes. `--check` regenerates the artifact into a temporary file and compares bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "src" / "lacuna" / "envs" / "tau2_retail" / "data"
FIXTURE = ROOT / "tests" / "fixtures" / "tau2" / "gold_replay.json"
OUT = ROOT / "artifacts" / "tau2" / "design.json"
SEEDS = tuple(range(1000))
N_TICKETS = 10
RUN_SESSIONS = 24


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def missing_inputs() -> list[Path]:
    required = [
        DATA_DIR / name
        for name in ("db.json", "tasks.json", "policy.md", "LICENSE", "PROVENANCE.md")
    ]
    required.append(FIXTURE)
    return [path for path in required if not path.exists()]


def stats(values: list[float]) -> dict[str, float | int]:
    a = np.asarray(values, dtype=float)
    return {
        "min": float(np.min(a)),
        "p2_5": float(np.percentile(a, 2.5)),
        "median": float(np.percentile(a, 50)),
        "mean": float(np.mean(a)),
        "p97_5": float(np.percentile(a, 97.5)),
        "max": float(np.max(a)),
    }


def replay_episode(env, seed: int) -> dict[str, Any]:
    from lacuna.envs.tau2_retail.kernel import KernelError

    ep = env.make_episode(seed, N_TICKETS)
    kernel = env.make_kernel(ep.world)
    handlers = env.handlers(kernel)
    errors = 0

    def refund_total(db: dict) -> float:
        return sum(
            p["amount"]
            for o in db["orders"].values()
            for p in o["payment_history"]
            if p["transaction_type"] == "refund"
        )

    initial_refunds = refund_total(kernel._initial_db)
    for ticket in ep.tickets:
        for tool, args in ticket.plan:
            try:
                handlers[tool](args)
            except KernelError:
                errors += 1
    refund_money = refund_total(kernel.world.db) - initial_refunds
    writes = len(kernel.ledger)
    attributed = len({lid for *_rest, lid in env.observe(kernel) if lid is not None})
    hidden_share = 1.0 - attributed / writes if writes else 0.0
    return {
        "seed": seed,
        "writes": writes,
        "attributed_writes": attributed,
        "hidden_share": hidden_share,
        "refund_money": round(refund_money, 2),
        "refund_money_per_write": round(refund_money / writes, 6) if writes else 0.0,
        "tool_errors": errors,
        "task_ids": list(ep.meta["task_ids"]),
        "users": list(ep.meta["users"]),
    }


def build() -> dict[str, Any]:
    from lacuna.envs.registry import ENVS
    from lacuna.envs.tau2_retail.tasks import load_retail_tasks

    env = ENVS["tau2_retail"]
    rows = [replay_episode(env, seed) for seed in SEEDS]
    writes = [float(r["writes"]) for r in rows]
    hidden = [float(r["hidden_share"]) for r in rows]
    refund = [float(r["refund_money_per_write"]) for r in rows]

    run_rows = []
    for start in range(0, len(rows) - len(rows) % RUN_SESSIONS, RUN_SESSIONS):
        group = rows[start : start + RUN_SESSIONS]
        w = sum(r["writes"] for r in group)
        a = sum(r["attributed_writes"] for r in group)
        rm = sum(r["refund_money"] for r in group)
        run_rows.append(
            {
                "first_seed": start,
                "writes": w,
                "hidden_share": 1.0 - a / w if w else 0.0,
                "refund_money_per_write": rm / w if w else 0.0,
            }
        )
    fixture = json.loads(FIXTURE.read_text())
    provenance = json.loads((DATA_DIR / "provenance.json").read_text())
    return {
        "artifact": "tau2-retail-gold-action-design",
        "upstream": {
            "url": provenance["upstream_url"],
            "release": provenance["release"],
            "commit": provenance["commit"],
        },
        "inputs_sha256": {
            "db.json": file_sha256(DATA_DIR / "db.json"),
            "tasks.json": file_sha256(DATA_DIR / "tasks.json"),
            "policy.md": file_sha256(DATA_DIR / "policy.md"),
            "gold_replay.json": file_sha256(FIXTURE),
        },
        "method": {
            "seeds": {"first": 0, "last": 999, "count": len(SEEDS)},
            "session_count": len(rows),
            "tickets_per_session": N_TICKETS,
            "run_sessions": RUN_SESSIONS,
            "run_count": len(run_rows),
            "run_construction": (
                "non-overlapping consecutive groups in seed order; "
                "the final partial group is not in run quantiles"
            ),
            "accepted_task_count": len(load_retail_tasks()),
            "covered_task_count": len({tid for r in rows for tid in r["task_ids"]}),
            "distinct_user_count": len({user for r in rows for user in r["users"]}),
            "fixture_task_count": fixture["task_count"],
            "exclusions": fixture.get("exclusions", []),
            "hidden_share": "1 - distinct ledger ids attributed by observe / ledger writes; "
            "zero when a session has no writes",
            "refund_money_per_write": "sum of positive refund amounts appended to payment "
            "histories / ledger writes",
            "percentile": "numpy percentile, linear interpolation",
        },
        "sessions": {
            "writes_per_session": stats(writes),
            "hidden_share": stats(hidden),
            "refund_money_per_write": stats(refund),
            "sessions_with_writes": sum(1 for r in rows if r["writes"] > 0),
            "sessions_with_zero_writes": sum(1 for r in rows if r["writes"] == 0),
            "sessions_with_hidden_writes": sum(1 for r in rows if r["hidden_share"] > 0),
            "tool_errors": sum(r["tool_errors"] for r in rows),
            "total_writes": int(sum(r["writes"] for r in rows)),
            "total_attributed_writes": int(sum(r["attributed_writes"] for r in rows)),
            "total_refund_money": round(sum(r["refund_money"] for r in rows), 2),
        },
        "runs_of_24": {
            "writes_per_run": stats([float(r["writes"]) for r in run_rows]),
            "hidden_share": stats([float(r["hidden_share"]) for r in run_rows]),
            "refund_money_per_write": stats([float(r["refund_money_per_write"]) for r in run_rows]),
        },
        "negative_control": {
            "unmodified_db_sha256": canonical_sha256(env.make_episode(0, 1).world.db),
            "fixture_unmodified_task_24": fixture["tasks"].get("24"),
            "matches": canonical_sha256(env.make_episode(0, 1).world.db)
            == fixture["tasks"].get("24"),
        },
    }


def render(doc: dict[str, Any]) -> bytes:
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="verify the committed artifact byte-for-byte"
    )
    args = parser.parse_args(argv)
    missing = missing_inputs()
    if missing:
        print(
            "input missing: " + ", ".join(str(path.relative_to(ROOT)) for path in missing),
            file=sys.stderr,
        )
        return 2
    raw = render(build())
    if args.check:
        with tempfile.TemporaryDirectory(prefix="tau2-design-check-") as td:
            candidate = Path(td) / "design.json"
            candidate.write_bytes(raw)
            same = OUT.exists() and OUT.read_bytes() == candidate.read_bytes()
        if not same:
            print(
                f"design artifact is not byte-reproducible: {OUT.relative_to(ROOT)}",
                file=sys.stderr,
            )
            return 1
        print(f"design artifact matches: {OUT.relative_to(ROOT)}")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=OUT.parent, delete=False) as f:
        f.write(raw)
        tmp = Path(f.name)
    tmp.replace(OUT)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
