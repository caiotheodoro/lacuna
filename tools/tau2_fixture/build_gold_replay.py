#!/usr/bin/env python3
"""Derive the τ² retail gold-replay fixture with τ²-bench's own implementation.

This is measurement tooling, not the port. It copies the vendored, hash-checked
DB/policy into the layout τ² expects, replays every action of every retail task
through τ²'s own environment, and writes canonical end-state SHA-256 values.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "src" / "lacuna" / "envs" / "tau2_retail" / "data"
OUT = ROOT / "tests" / "fixtures" / "tau2" / "gold_replay.json"
COMMIT = "989d3285ae669e49503324bdb9981bf14fccedeb"


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build() -> dict:
    provenance = json.loads((DATA / "provenance.json").read_text())
    if provenance["commit"] != COMMIT:
        raise RuntimeError("vendored provenance commit is not the fixture pin")
    for name, want in provenance["files"].items():
        got = file_sha256(DATA / name)
        if got != want:
            raise RuntimeError(f"vendored {name} sha256 mismatch: {got} != {want}")

    with tempfile.TemporaryDirectory(prefix="tau2-fixture-data-") as td:
        retail = Path(td) / "tau2" / "domains" / "retail"
        retail.mkdir(parents=True)
        shutil.copyfile(DATA / "db.json", retail / "db.json")
        shutil.copyfile(DATA / "policy.md", retail / "policy.md")
        # TAU2_DATA_DIR is read at tau2 import time.
        os.environ["TAU2_DATA_DIR"] = td
        from tau2.data_model.tasks import Task
        from tau2.domains.retail.environment import get_environment

        raw_tasks = json.loads((DATA / "tasks.json").read_text())
        tasks = [Task.model_validate(t) for t in raw_tasks]
        out_tasks: dict[str, str] = {}
        errors: dict[str, list[dict]] = {}
        for task in tasks:
            env = get_environment()
            task_errors = []
            for action in task.evaluation_criteria.actions or []:
                try:
                    env.make_tool_call(action.name, requestor="assistant", **action.arguments)
                except Exception as e:  # recorded: equivalence includes τ²'s refusals
                    task_errors.append(
                        {
                            "action_id": action.action_id,
                            "name": action.name,
                            "error": f"{type(e).__name__}: {e}",
                        }
                    )
            if task_errors:
                errors[str(task.id)] = task_errors
            out_tasks[str(task.id)] = canonical_sha256(env.tools.db.model_dump())

    return {
        "upstream_url": provenance["upstream_url"],
        "release": provenance["release"],
        "tau2_commit": COMMIT,
        "input_sha256": {
            "db.json": provenance["files"]["db.json"],
            "tasks.json": provenance["files"]["tasks.json"],
            "policy.md": provenance["files"]["policy.md"],
            "LICENSE": provenance["files"]["LICENSE"],
        },
        "canonicalization": "json.dumps(db, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8'); sha256",
        "task_count": len(out_tasks),
        "tasks": dict(sorted(out_tasks.items(), key=lambda kv: int(kv[0]))),
        "replay_errors": errors,
        "exclusions": [],
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    doc = build()
    raw = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text() != raw:
            print(f"fixture differs from regenerated output: {OUT}", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(raw)
    print(f"wrote {OUT} ({doc['task_count']} tasks; {len(doc['replay_errors'])} tasks with replay errors)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
