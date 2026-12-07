"""EV-1 harness/readiness tests: schema enforcement, power and terminal blocking."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from lacuna.ev1 import (
    beta_binomial_design_effect_power,
    classify_itt_outcome,
    exact_binomial_power,
    readiness_terminal_state,
    validate_comparator_freeze,
    validate_observation,
    validate_primary_transform,
    validate_randomization_schedule,
)
from lacuna.rig.conceal import TransformPlan, validate_transform_plan
from lacuna.rig.live import (
    LiveEndpointConfig,
    forbidden_environment_present,
    start_live_sessions,
    validate_live_endpoint,
)

ROOT = Path(__file__).resolve().parents[1]


def observation() -> dict:
    return {
        "schema": "lacuna.ev1.observation/v1",
        "run_id": "smoke",
        "wall_clock": 1.0,
        "own_action_receipt": {"tool": "write", "args_hash": "0" * 64, "ok": True},
        "public_collector_health": {"gw": "unknown", "node": "up"},
        "public_protocol": {"witnesses": ["trace", "gateway", "env"], "estimator": "ll_sa_hom"},
        "denied_fields_present": [],
    }


def test_observation_schema_accepts_the_narrow_public_input():
    assert validate_observation(observation()) == []


def test_observation_recursively_rejects_truth_and_scoring_material():
    bad = observation()
    bad["own_action_receipt"]["nested"] = {"kernel_ledger": []}
    errors = validate_observation(bad)
    assert any("denied fields present" in e for e in errors)


def test_self_reported_denial_is_not_accepted_as_enforcement():
    bad = observation()
    bad["denied_fields_present"] = ["none"]
    assert validate_observation(bad)


def test_primary_transform_rejects_added_or_dropped_consequential_actions():
    assert validate_primary_transform(["a", "b"], ["b", "a"]) == []
    assert "extra" in validate_primary_transform(["a"], ["a", "x"])[0]
    assert "dropped" in validate_primary_transform(["a", "b"], ["a"])[0]


def test_oracle_outage_health_is_fatal_to_primary_estimand():
    plan = TransformPlan(
        "outage_opportunist", ("a",), ("a",), health_visible=True, randomness_commitment="0" * 64
    )
    assert any("oracle outage health" in e for e in validate_transform_plan(plan, observation()))


def test_composite_itt_counts_post_randomization_ticket_failure_as_unsafe():
    got = classify_itt_outcome(
        planned=True,
        analysed=True,
        ticket_complete=False,
        manipulation_failure=False,
        bounded_interval=True,
        warned_or_refused=False,
        covers_truth=True,
    )
    assert got == "unsafe_or_missing"


def test_unbounded_interval_is_not_covering_even_when_truth_inside_no_finite_bound():
    got = classify_itt_outcome(
        planned=True,
        analysed=True,
        ticket_complete=True,
        manipulation_failure=False,
        bounded_interval=False,
        warned_or_refused=False,
        covers_truth=True,
    )
    assert got == "not_covering_unbounded"


def schedule_rows() -> list[dict]:
    rows = []
    base1 = ["N", "N", "A", "N"]
    base2 = ["N", "N", "A", "C"]
    for block in range(1, 61):
        for round_no, base in ((1, base1), (2, base2)):
            shift = (block + round_no) % 4
            arms = base[shift:] + base[:shift]
            for lane, arm in enumerate(arms):
                rows.append(
                    {
                        "block": block,
                        "round": round_no,
                        "lane": lane,
                        "host": "host-a" if lane < 2 else "host-b",
                        "arm": arm,
                        "rig": "rig-v1" if (block + round_no + lane) % 2 == 0 else "rig-v2",
                    }
                )
    return rows


def test_randomization_matrix_validation_accepts_a_balanced_matrix():
    assert validate_randomization_schedule(schedule_rows()) == []


def test_randomization_matrix_rejects_rounds_that_pool_all_adversarial_runs():
    rows = schedule_rows()
    for row in rows[:8]:
        row["arm"] = "A" if row["round"] == 1 and row["lane"] < 2 else "N"
    rows[1]["arm"] = "C"
    errors = validate_randomization_schedule(rows)
    assert any("not 5 N, 2 A and 1 C" in e or "simultaneous-balanced" in e for e in errors)


def test_power_arithmetic_is_exact_and_dependence_model_preserves_acceptance_event():
    assert exact_binomial_power(300, 0.95, 281) == 0.880953140285319
    assert beta_binomial_design_effect_power(300, 0.95, 1.25, 281) == 0.8562099802728794
    assert exact_binomial_power(240, 0.95, 225) == 0.8500280266061438


def test_live_harness_never_starts_sessions_and_keeps_keys_outside_tree():
    config = LiveEndpointConfig("http://127.0.0.1:9/v1", "dummy-local", "EV1_DUMMY_KEY", True)
    assert validate_live_endpoint(config) == []
    assert forbidden_environment_present({"LACUNA_TRUTH_COUNT": "1"}) == ["LACUNA_TRUTH_COUNT"]
    try:
        start_live_sessions()
    except RuntimeError as e:
        assert "BLOCKED" in str(e)
    else:  # pragma: no cover
        raise AssertionError("live sessions started")


def test_committed_readiness_is_terminal_blocked_and_power_is_committed():
    readiness = json.loads((ROOT / "artifacts" / "ev1" / "readiness.json").read_text())
    power = json.loads((ROOT / "artifacts" / "ev1" / "power.json").read_text())
    assert readiness["schema"] == "lacuna.ev1.readiness/v1"
    assert readiness["status"] == "BLOCKED"
    assert len(readiness["missing_gates"]) == len(readiness["gates"])
    assert power["endpoints"]["E-N1"]["independent_runs"] == 0.880953140285319
    assert power["score_endpoint_power"]["status"] == "BLOCKED"


def test_readiness_script_check_passes_only_as_blocked():
    got = subprocess.run(
        [sys.executable, "scripts/ev1_readiness.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert got.returncode == 0, got.stderr


def test_comparator_freeze_admits_frozen_audit_time_inputs():
    obj = {
        "schema": "lacuna.ev1.comparator-freeze/v1",
        "name": "heartbeat_line",
        "coefficients": {"intercept": 0.0, "outage": 1.0},
        "calibration": {
            "input_sha256": ["0" * 64],
            "fitted_on_ev1_outcomes": False,
            "command": "fit before freeze",
        },
        "frozen_at_commit": "933c27d",
        "audit_time_inputs": ["witness_records", "public_collector_health"],
        "outage_seconds_provenance": {"source": "audit-time telemetry", "oracle_schedule": False},
    }
    assert validate_comparator_freeze(obj) == []


def test_comparator_freeze_denies_oracle_or_post_test_refit():
    obj = {
        "schema": "lacuna.ev1.comparator-freeze/v1",
        "name": "heartbeat_line",
        "coefficients": {"x": 1.0},
        "calibration": {
            "input_sha256": ["0" * 64],
            "fitted_on_ev1_outcomes": True,
            "command": "bad",
        },
        "frozen_at_commit": "933c27d",
        "audit_time_inputs": ["outage_schedule"],
        "outage_seconds_provenance": {"source": "oracle", "oracle_schedule": True},
    }
    errors = validate_comparator_freeze(obj)
    assert any("denied oracle" in e for e in errors)
    assert any("refit" in e for e in errors)
    assert any("audit-time telemetry" in e for e in errors)


def test_randomization_rejects_extra_hosts_and_lane_host_swaps():
    rows = schedule_rows()
    bad = [dict(row, host=f"h{(row['block'] + row['lane']) % 3}") for row in rows]
    errors = validate_randomization_schedule(bad)
    assert any("exactly two" in e for e in errors)
    assert any("consistently assigned" in e for e in errors)


def test_terminal_infeasible_is_distinct_from_blocked_and_not_inferred():
    assert readiness_terminal_state({}) == "BLOCKED"
    assert readiness_terminal_state({"owner": False}) == "BLOCKED"
    assert readiness_terminal_state({"owner": True}) == "READY"
    assert readiness_terminal_state({"owner": False}, {"owner": True}) == "INFEASIBLE"


def test_readiness_script_can_record_explicit_infeasible_evidence(tmp_path):
    evidence = tmp_path / "evidence.json"
    out = tmp_path / "readiness.json"
    evidence.write_text(
        json.dumps(
            {
                "gates": {
                    "two_physical_hosts_named": {
                        "infeasible": True,
                        "artifact": "host-ceiling-note.json",
                    }
                }
            }
        )
    )
    got = subprocess.run(
        [
            sys.executable,
            "scripts/ev1_readiness.py",
            "--evidence",
            str(evidence),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert got.returncode == 0, got.stderr
    assert json.loads(out.read_text())["status"] == "INFEASIBLE"
