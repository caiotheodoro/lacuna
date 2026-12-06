#!/usr/bin/env python3
"""Validate/read the quiet-start and second-environment evidence plan (D296).

`--check` validates the compressed curated artifact. `--interpret ROWS.json` reads normalized
strongest-class rows. Nothing is started; unknown quietness is not quiet, copies are not
attempts, and differing recorded environment fields are not a claim of two machines.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import evidence_growth_policy as egp

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/fixtures/repro/quiet_second_environment_plan.json"
SCHEMA = "lacuna-quiet-second-environment-plan/1"
DECISION = "D296"
KINDS = ("repro-fresh", "rig-smoke", "dataset-profile")
ENV_KEYS = ("machine", "environment", "python", "python_requested", "tools", "docker_server")


def load() -> dict:
    return json.loads(egp.decode_compressed(OUT.read_text(), str(OUT.relative_to(ROOT))))


def canon(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n"


def row(measured: str, env: str, passed: bool = True) -> dict:
    return {"passed": passed, "measured_sha256": measured, "environment_sha256": env}


def environment(body: dict) -> dict:
    """The recorded environment surface `evidence_out_of_tree.py` compares."""
    return {k: body[k] for k in ENV_KEYS if body.get(k) is not None}


def quiet_reading(reports: list[dict]) -> dict:
    """Read strongest-class repro-fresh reports; unknown is never quiet evidence."""
    if not reports:
        return {"claim": False, "code": "no-strongest-repro-report", "bad": []}
    bad = []
    for i, report in enumerate(reports):
        load = report.get("load") if isinstance(report.get("load"), dict) else {}
        if load.get("quiet_at_start") is not True:
            bad.append({"index": i, "quiet_at_start": load.get("quiet_at_start")})
    return {
        "claim": not bad,
        "code": "all-strongest-starts-quiet" if not bad else "start-not-shown-quiet",
        "bad": bad,
    }


def kind_reading(kind: str, rows: list[dict]) -> dict:
    """Read normalized strongest-class rows of one kind by the out-of-tree rule."""
    attempts, copies, failed, seen = [], [], [], set()
    for row in rows:
        if not row.get("passed"):
            failed.append(row)
            continue
        key = row.get("measured_sha256") or "no measurement"
        if key in seen:
            copies.append(row)
        else:
            seen.add(key)
            attempts.append(row)
    envs = {r.get("environment_sha256") for r in attempts}
    repeated = len(attempts) >= 2 and not failed
    second = repeated and len(envs) >= 2
    code = (
        "failed-attempt-in-strongest-class"
        if failed
        else "fewer-than-two-distinct-passing-attempts"
        if len(attempts) < 2
        else "environment-digests-do-not-differ"
        if len(envs) < 2
        else "second-environment-shown-not-a-machine-claim"
    )
    return {
        "kind": kind,
        "attempts": len(attempts),
        "copies_not_attempts": len(copies),
        "failed": len(failed),
        "environment_digests": len(envs),
        "repeated": repeated,
        "second_environment": second,
        "code": code,
    }


def interpret(rows: dict[str, list[dict]]) -> dict:
    """Machine-readable reading of normalized strongest-class rows."""
    kinds = {k: kind_reading(k, rows.get(k, [])) for k in KINDS}
    return {
        "schema": "lacuna-quiet-second-environment-reading/1",
        "quiet_start": quiet_reading(rows.get("repro-fresh", [])),
        "kinds": kinds,
        "second_environment": all(v["second_environment"] for v in kinds.values()),
        "meaning": "recorded environment fields differ; not a claim of two machines",
    }


def problems(plan: dict) -> list[str]:
    """Why the curated artifact is not the plan this script understands."""
    bad = []
    if plan.get("schema") != SCHEMA or plan.get("decision") != DECISION:
        bad.append("wrong schema or decision")
    if "no evidence claim is created" not in str(plan.get("status")):
        bad.append("status makes or hides an evidence claim")
    stages = plan.get("stages") if isinstance(plan.get("stages"), list) else []
    ids = [s.get("id") for s in stages if isinstance(s, dict)]
    want = [
        "position",
        "repro-primary",
        "rig-primary",
        "dataset-primary",
        "repro-alt-python",
        "dataset-alt-python",
        "rig-alt-docker",
        "collect",
        "read",
    ]
    if ids != want:
        bad.append("wrong stage order")
    for stage in stages:
        cmd = " ".join(map(str, stage.get("command_template") or []))
        if "--disclose-none" in cmd or "--beside" in cmd:
            bad.append(f"{stage.get('id')}: false exclusivity or beside override")
        if (
            stage.get("id", "").endswith(("primary", "python", "docker"))
            and "--require-quiet" not in cmd
        ):
            bad.append(f"{stage.get('id')}: no quiet gate")
    if (plan.get("resource_isolation") or {}).get("required_env") != {
        "UV_CACHE_DIR": "$QSE_OUT/uv-cache",
        "TMPDIR": "$QSE_OUT/tmp",
    }:
        bad.append("cache/temp isolation moved")
    refs = plan.get("refusal_taxonomy") if isinstance(plan.get("refusal_taxonomy"), list) else []
    codes = [r.get("code") for r in refs if isinstance(r, dict)]
    need = {
        "quiet-gate-refused",
        "busy-start-recorded",
        "quietness-unrecorded",
        "same-record-copy",
        "same-environment-digest",
        "failed-attempt-in-strongest-class",
        "alternate-docker-environment-unavailable",
        "scope-narrowed-profile",
    }
    if len(codes) != len(set(codes)) or not need <= set(codes):
        bad.append("refusal taxonomy incomplete or repeated")
    quiet = next((r for r in refs if r.get("code") == "quiet-gate-refused"), {})
    if quiet.get("starts") is not False or quiet.get("exit") != 4:
        bad.append("quiet refusal is not non-starting exit 4")
    for case in plan.get("rehearsals", []):
        got = interpret(case.get("rows", {}))
        if "quiet" in case:
            want_q, code = case["quiet"]
            if got["quiet_start"]["claim"] is not want_q or got["quiet_start"]["code"] != code:
                bad.append(f"{case.get('name')}: quiet reading differs")
        if "kind" in case:
            n, second = case["kind"]
            gotk = got["kinds"]["repro-fresh"]
            if gotk["attempts"] != n or gotk["second_environment"] is not second:
                bad.append(f"{case.get('name')}: kind reading differs")
        if "kind_code" in case and got["kinds"]["repro-fresh"]["code"] != case["kind_code"]:
            bad.append(f"{case.get('name')}: kind code differs")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--interpret", type=Path, metavar="ROWS.json")
    args = ap.parse_args(argv)
    if args.interpret:
        print(canon(interpret(json.loads(args.interpret.read_text()))), end="")
        return 0
    try:
        plan = load()
    except (OSError, ValueError) as e:
        print(f"{OUT.relative_to(ROOT)}: {e}", file=sys.stderr)
        return 2
    bad = problems(plan)
    if args.check:
        for line in bad:
            print(f"quiet-second-environment-plan: {line}", file=sys.stderr)
        if not bad:
            print("quiet-second-environment-plan: rehearsed design checks; no evidence claim")
        return bool(bad)
    print(canon({"problems": bad, "plan": plan}), end="")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
