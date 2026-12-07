"""EV-1 prototype/readiness tests: schema enforcement, power and terminal blocking."""

from __future__ import annotations

import hashlib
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
    for gate in (
        "schema_producers_ready",
        "live_originator_and_receipt_writers_ready",
        "executing_transformer_equivalence_ready",
        "randomization_inference_frozen",
        "final_state_effect_checker_ready",
        "shadow_truth_tap_ready",
    ):
        assert gate in readiness["missing_gates"]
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
        "fit_diagnostics": {
            "artifact_sha256": "1" * 64,
            "covariance_sha256": "2" * 64,
            "residuals_sha256": "3" * 64,
        },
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
        "fit_diagnostics": {
            "artifact_sha256": "1" * 64,
            "covariance_sha256": "2" * 64,
            "residuals_sha256": "3" * 64,
        },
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
    artifact = tmp_path / "host-ceiling-note.json"
    out = tmp_path / "readiness.json"
    artifact_doc = {
        "schema": "lacuna.ev1.gate-evidence/two_physical_hosts_named/v1",
        "gate": "two_physical_hosts_named",
        "evidence_class": "host-attestation",
        "scientific_measurement": False,
        "infeasible_under_registered_ceilings": True,
        "hosts": [
            {
                "host_id": "host-a",
                "physical": True,
                "shared_tenancy": False,
                "hardware_profile": "x86-64/8c/32G",
                "operator_id": "operator-a",
            },
            {
                "host_id": "host-b",
                "physical": True,
                "shared_tenancy": False,
                "hardware_profile": "arm64/8c/32G",
                "operator_id": "operator-b",
            },
        ],
        "operators": [
            {
                "operator_id": "operator-a",
                "is_ai_assistant": False,
                "independent_of_repository_author": True,
            },
            {
                "operator_id": "operator-b",
                "is_ai_assistant": False,
                "independent_of_repository_author": True,
            },
        ],
    }
    artifact.write_text(json.dumps(artifact_doc, sort_keys=True))
    evidence.write_text(
        json.dumps(
            {
                "gates": {
                    "two_physical_hosts_named": {
                        "infeasible": True,
                        "artifact": "host-ceiling-note.json",
                        "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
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


def test_readiness_rejects_nonexistent_or_digestless_pass_evidence(tmp_path):
    evidence = tmp_path / "evidence.json"
    out = tmp_path / "readiness.json"
    evidence.write_text(
        json.dumps(
            {
                "gates": {
                    name: {
                        "pass": True,
                        "artifact": "does-not-exist.json",
                    }
                    for name in json.loads((ROOT / "artifacts/ev1/readiness.json").read_text())[
                        "gates"
                    ]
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
    doc = json.loads(out.read_text())
    assert doc["status"] == "BLOCKED"
    assert len(doc["missing_gates"]) == len(doc["gates"])
    assert all(row["evidence_errors"] for row in doc["gates"].values())


def test_observation_closed_schema_rejects_lookalikes_unknowns_and_free_text():
    bad = observation()
    bad["own_action_receipt"]["nested"] = {"truthCount": 3}
    errors = validate_observation(bad)
    assert any("denied fields present" in e for e in errors)
    assert any("unknown keys" in e for e in errors)

    bad = observation()
    bad["own_action_receipt"]["note"] = "ordinary public prose"
    errors = validate_observation(bad)
    assert any("unknown keys" in e for e in errors)

    bad = observation()
    bad["own_action_receipt"]["args_hash"] = "not-a-digest"
    errors = validate_observation(bad)
    assert any("sha256" in e for e in errors)

    bad = observation()
    bad["own_action_receipt"]["tool"] = "ordinary prose with spaces"
    assert any("machine name" in e for e in validate_observation(bad))
    bad = observation()
    bad["public_protocol"]["witnesses"] = ["trace", "free text payload"]
    assert any("machine name" in e for e in validate_observation(bad))

    for key in ("ledger_ids", "kernelLedger", "endStateRows", "witnessTables", "OUTAGE_SEED"):
        bad = observation()
        bad["public_protocol"][key] = []
        assert any("denied fields present" in e for e in validate_observation(bad)), key


def test_comparator_freeze_is_closed_and_rejects_normalized_oracle_lookalikes():
    obj = {
        "schema": "lacuna.ev1.comparator-freeze/v1",
        "name": "rule_add",
        "coefficients": {"x": 1.0},
        "calibration": {
            "input_sha256": ["0" * 64],
            "fitted_on_ev1_outcomes": False,
            "command": "fit before freeze",
        },
        "frozen_at_commit": "933c27d",
        "audit_time_inputs": ["kernelLedger"],
        "fit_diagnostics": {
            "artifact_sha256": "1" * 64,
            "covariance_sha256": "2" * 64,
            "residuals_sha256": "3" * 64,
        },
    }
    errors = validate_comparator_freeze(obj)
    assert any("outside the audit-time vocabulary" in e for e in errors)
    assert any("denied oracle/truth" in e for e in errors)
    obj["audit_time_inputs"] = ["witness_records"]
    obj["futureRunOutcomes"] = []
    assert any("unknown keys" in e for e in validate_comparator_freeze(obj))


def test_randomization_rejects_three_lanes_on_one_host():
    rows = schedule_rows()
    for row in rows:
        row["host"] = "host-a" if row["lane"] in (0, 1, 2) else "host-b"
    errors = validate_randomization_schedule(rows)
    assert any("registered lane pair" in e or "split lanes exactly" in e for e in errors)


def test_owner_gate_signature_must_verify_under_a_pinned_key(tmp_path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private = Ed25519PrivateKey.generate()
    pem = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    fingerprint = hashlib.sha256(pem.encode()).hexdigest()
    artifact_doc = {
        "schema": "lacuna.ev1.gate-evidence/owner_signed_registration_tag/v1",
        "gate": "owner_signed_registration_tag",
        "evidence_class": "owner-signature",
        "scientific_measurement": False,
        "infeasible_under_registered_ceilings": False,
        "tag_name": "prereg-ev1-test",
        "tag_object_sha256": "5" * 64,
        "signature_format": "ed25519-canonical-json",
        "signature_sha256": "6" * 64,
        "diff_sha256": "4" * 64,
    }
    body_hash = hashlib.sha256(
        json.dumps(artifact_doc, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    claim = {
        "gate": "owner_signed_registration_tag",
        "approved": True,
        "evidence_body_sha256": body_hash,
    }
    canonical = json.dumps(claim, sort_keys=True, separators=(",", ":")).encode()
    artifact_doc["owner_approval"] = {
        "approver_type": "owner",
        "ai_generated": False,
        "approval_claim": claim,
        "public_key_pem": pem,
        "key_fingerprint": fingerprint,
        "signature_ed25519": private.sign(canonical).hex(),
    }
    artifact = tmp_path / "owner-tag.json"
    artifact.write_text(json.dumps(artifact_doc, sort_keys=True))

    def run(pinned):
        evidence = tmp_path / "evidence.json"
        out = tmp_path / "readiness.json"
        pins = tmp_path / "pins.json"
        pins.write_text(
            json.dumps({"schema": "lacuna.ev1.owner-key-pins/v1", "fingerprints": [pinned]})
        )
        evidence.write_text(
            json.dumps(
                {
                    "gates": {
                        "owner_signed_registration_tag": {
                            "pass": True,
                            "artifact": "owner-tag.json",
                            "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                        }
                    },
                }
            )
        )
        subprocess.run(
            [
                sys.executable,
                "scripts/ev1_readiness.py",
                "--evidence",
                str(evidence),
                "--pins",
                str(pins),
                "--out",
                str(out),
            ],
            cwd=ROOT,
            check=True,
        )
        return json.loads(out.read_text())["gates"]["owner_signed_registration_tag"]

    good = run(fingerprint)
    assert good["pass"] is True, good["evidence_errors"]
    bad = run("0" * 64)
    assert bad["pass"] is False
    assert any("pinned owner keys" in e for e in bad["evidence_errors"])

    # A valid signature over a bare "approved" claim is still not evidence: the
    # signed object must bind the exact evidence body, not merely the gate name.
    generic_claim = {"gate": "owner_signed_registration_tag", "approved": True}
    generic_doc = json.loads(json.dumps(artifact_doc))
    generic_doc["owner_approval"]["approval_claim"] = generic_claim
    generic_doc["owner_approval"]["signature_ed25519"] = private.sign(
        json.dumps(generic_claim, sort_keys=True, separators=(",", ":")).encode()
    ).hex()
    artifact.write_text(json.dumps(generic_doc, sort_keys=True))
    unbound = run(fingerprint)
    assert unbound["pass"] is False
    assert any("evidence body" in e for e in unbound["evidence_errors"])
