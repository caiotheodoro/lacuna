"""Write the EV-1 readiness ledger.

This script performs no session and no measurement.  It reads explicit gate evidence
when a maintainer supplies it; absent or malformed evidence is false, never a pass.
The committed report is therefore expected to be BLOCKED.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lacuna.ev1 import READINESS_SCHEMA, readiness_terminal_state  # noqa: E402

EVIDENCE = ROOT / "artifacts" / "ev1" / "gate-evidence.json"
OUT = ROOT / "artifacts" / "ev1" / "readiness.json"

REQUIRED_GATES = {
    "owner_signed_registration_tag": (
        "an owner-signed tag verifies under the pinned key fingerprint"
    ),
    "owner_read_and_approved_diff": "the owner checklist names the exact diff hash",
    "cost_cap_and_stop_rules_approved": (
        "a dollar, token, CPU and wall cap is approved before freeze"
    ),
    "two_physical_hosts_named": "two non-shared physical hosts are named with hardware facts",
    "two_operators_named": "two independent operators are named; an AI assistant is not one",
    "independent_collector_rigs_ready": "rig-v1 and rig-v2 pass witness-writer tests on both hosts",
    "shadow_truth_limitation_recorded": (
        "kernel/shadow consistency is not misdescribed as independent truth"
    ),
    "live_provider_or_local_capability": (
        "provider/price artifact or passing local capability probe exists"
    ),
    "transcript_licensing_resolution": (
        "licensed release, redaction plan, escrow or withholding is chosen"
    ),
    "baseline_coefficients_frozen": "within-family heuristic inputs and coefficients are frozen",
    "power_artifact_accepted": (
        "artifacts/ev1/power.json plus score-power assumptions are owner-accepted"
    ),
    "smoke_tests_pass_both_hosts": (
        "schema, leak and operational smokes pass on both physical hosts"
    ),
    "network_and_mount_enforcement_ready": (
        "egress, mount, environment and audit-log controls are attested"
    ),
}

MACHINE_RESOURCE_CEILINGS = {
    "scripted_smoke_wall_minutes": 30,
    "local_capability_episodes": 20,
    "local_capability_machine_minutes_per_episode": 10,
    "archive_verify_study5_cpu_minutes": 60,
    "archive_verify_study6s_cpu_minutes": 15,
    "archive_verify_study7s_cpu_minutes": 5,
    "live_study_total_idealized_wall_hours_before_failures": 20,
    "live_study_wall_clock_cap_hours": 72,
    "live_study_concurrent_sessions_per_run": 24,
    "live_study_concurrent_runs": 4,
    "live_study_sessions": 11520,
    "live_study_runs": 480,
}


def _load_evidence(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        obj = json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}
    return obj if isinstance(obj, dict) else {}


def gate_rows(evidence: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = {}
    gates = evidence.get("gates", {}) if isinstance(evidence.get("gates"), dict) else {}
    for name, requirement in REQUIRED_GATES.items():
        row = gates.get(name, {})
        if not isinstance(row, dict):
            row = {}
        artifact = row.get("artifact")
        has_artifact = isinstance(artifact, str) and bool(artifact)
        passed = row.get("pass") is True and has_artifact
        impossible = row.get("infeasible") is True and has_artifact
        rows[name] = {
            "pass": passed,
            "infeasible": impossible,
            "requirement": requirement,
            "evidence_artifact": artifact if passed or impossible else None,
            "missing_or_invalid_evidence_is_false": True,
        }
    return rows


def build(evidence_path: Path = EVIDENCE) -> dict[str, Any]:
    evidence = _load_evidence(evidence_path)
    rows = gate_rows(evidence)
    passes = {name: row["pass"] for name, row in rows.items()}
    impossible = {name: row["infeasible"] for name, row in rows.items()}
    state = readiness_terminal_state(passes, impossible)
    missing = sorted(name for name, ok in passes.items() if not ok)
    return {
        "schema": READINESS_SCHEMA,
        "status": state,
        "terminal_state_meaning": {
            "BLOCKED": "EV-1 must not start; stopping here is the correct outcome",
            "READY": "all gates have explicit evidence; this still is not a scientific result",
            "INFEASIBLE": (
                "a registered ceiling cannot be met; requires a new registration, "
                "never silent scope reduction"
            ),
        },
        "gates": rows,
        "missing_gates": missing,
        "machine_resource_ceilings": MACHINE_RESOURCE_CEILINGS,
        "non_claims": [
            "no live-model external validity",
            "no independent-host evidence",
            "no production-log validity",
            "no owner approval",
            "no independent operator verification",
        ],
        "toolchain": {"python": platform.python_version()},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", default=str(EVIDENCE))
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    doc = build(Path(args.evidence))
    doc["elapsed_machine_seconds"] = time.perf_counter() - started
    out = Path(args.out)
    if args.check:
        old = json.loads(out.read_text())
        old.pop("elapsed_machine_seconds", None)
        new = dict(doc)
        new.pop("elapsed_machine_seconds", None)
        if old != new:
            print("EV-1 readiness artifact is stale", file=sys.stderr)
            return 1
        return 0 if doc["status"] == "BLOCKED" else 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    print(f"EV-1 readiness: {doc['status']} ({len(doc['missing_gates'])} gates missing)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
