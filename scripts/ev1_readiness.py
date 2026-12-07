"""Write the EV-1 readiness ledger.

This script performs no session and no measurement.  It reads explicit gate evidence
when a maintainer supplies it; absent or malformed evidence is false, never a pass.
The committed report is therefore expected to be BLOCKED.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lacuna.ev1 import READINESS_SCHEMA, readiness_terminal_state, validate_comparator_freeze  # noqa: E402

EVIDENCE = ROOT / "artifacts" / "ev1" / "gate-evidence.json"
OWNER_PINS = ROOT / "artifacts" / "ev1" / "owner-key-pins.json"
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
    "schema_producers_ready": (
        "registration, manifest, records, confirmation and cost-receipt producers round-trip"
    ),
    "live_originator_and_receipt_writers_ready": (
        "the live originator, transcript writer and token/cost receipt writer pass smoke"
    ),
    "executing_transformer_equivalence_ready": (
        "an executing transformer derives ticket obligations independently and checks equivalence"
    ),
    "randomization_inference_frozen": (
        "the randomization/permutation inference implementation is frozen before outcomes"
    ),
    "final_state_effect_checker_ready": (
        "the independently specified final-state effect checker passes non-coverage smoke"
    ),
    "shadow_truth_tap_ready": (
        "the shadow truth tap exists and is not misdescribed as independent truth"
    ),
}

MACHINE_ARTIFACT_GATES = {
    "schema_producers_ready",
    "live_originator_and_receipt_writers_ready",
    "executing_transformer_equivalence_ready",
    "randomization_inference_frozen",
    "final_state_effect_checker_ready",
    "shadow_truth_tap_ready",
}


HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


def _hex(value: object, length: int = 64) -> bool:
    return isinstance(value, str) and bool((HEX64 if length == 64 else HEX40).fullmatch(value))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _bounded_name(value: object) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 128
        and not any(c.isspace() or c in "/\\" for c in value)
    )


def _bounded_text(value: object) -> bool:
    return (
        isinstance(value, str) and 0 < len(value) <= 256 and "\n" not in value and "\r" not in value
    )


def _require(condition: bool, errors: list[str], message: str) -> None:
    if not condition:
        errors.append(message)


def _canonical_json(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _validate_approval(
    obj: dict[str, Any], errors: list[str], where: str, pinned_fingerprints: set[str]
) -> None:
    approval = obj.get("owner_approval")
    if not isinstance(approval, dict):
        errors.append(f"{where}.owner_approval is absent")
        return
    _require(
        approval.get("approver_type") == "owner", errors, f"{where} approval is not owner-typed"
    )
    _require(
        approval.get("ai_generated") is False,
        errors,
        f"{where} approval is AI-generated/self-attested",
    )
    claim = approval.get("approval_claim")
    if not isinstance(claim, dict):
        errors.append(f"{where}.owner_approval.approval_claim is absent")
        return
    allowed_claim_keys = {"gate", "approved", "evidence_body_sha256"}
    unknown_claim_keys = sorted(set(map(str, claim)) - allowed_claim_keys)
    if unknown_claim_keys:
        errors.append(f"{where} signed claim has unknown keys: {unknown_claim_keys}")
    if set(map(str, claim)) != allowed_claim_keys:
        errors.append(
            f"{where} signed claim does not bind exactly gate, approval and evidence body"
        )
    _require(claim.get("gate") == where, errors, f"{where} signed claim names the wrong gate")
    _require(claim.get("approved") is True, errors, f"{where} signed claim is not an approval")
    evidence_body = {key: value for key, value in obj.items() if key != "owner_approval"}
    evidence_body_sha256 = hashlib.sha256(_canonical_json(evidence_body)).hexdigest()
    _require(
        claim.get("evidence_body_sha256") == evidence_body_sha256,
        errors,
        f"{where} signature does not bind the exact evidence body",
    )
    pem = approval.get("public_key_pem")
    signature = approval.get("signature_ed25519")
    fingerprint = approval.get("key_fingerprint")
    _require(_hex(fingerprint), errors, f"{where} approval lacks a sha256 key fingerprint")
    if not isinstance(pem, str) or "BEGIN PUBLIC KEY" not in pem:
        errors.append(f"{where} approval lacks a PEM public key")
        return
    actual_fingerprint = hashlib.sha256(pem.encode()).hexdigest()
    if fingerprint != actual_fingerprint:
        errors.append(f"{where} approval key fingerprint does not match the public key")
    if actual_fingerprint not in pinned_fingerprints:
        errors.append(f"{where} approval key is not one of the pinned owner keys")
    try:
        key = serialization.load_pem_public_key(pem.encode())
        if not isinstance(key, Ed25519PublicKey):
            errors.append(f"{where} approval key is not Ed25519")
            return
        key.verify(
            bytes.fromhex(signature) if isinstance(signature, str) else b"", _canonical_json(claim)
        )
    except (ValueError, InvalidSignature, TypeError):
        errors.append(f"{where} approval Ed25519 signature does not verify the exact claim")


def validate_gate_evidence(
    gate: str, obj: dict[str, Any], pinned_owner_fingerprints: set[str] | None = None
) -> list[str]:
    """Closed typed validation for one gate's evidence artifact.

    These checks make absence, nonexistence, wrong type, wrong digest, missing signature
    material and malformed host/operator identity fail closed.  They cannot prove that an
    external human actually performed an act; no offline schema can.  What they remove is
    the prior hole in which a bare string and boolean were sufficient for READY.
    """
    errors: list[str] = []
    if obj.get("schema") != f"lacuna.ev1.gate-evidence/{gate}/v1":
        errors.append("evidence schema does not exactly match its gate")
    if obj.get("gate") != gate:
        errors.append("evidence gate field does not match")
    if obj.get("evidence_class") not in {
        "owner-signature",
        "operator-attestation",
        "host-attestation",
        "machine-artifact",
    }:
        errors.append("evidence_class is not a closed attestation class")
    if obj.get("scientific_measurement") is not False:
        errors.append("readiness evidence must not assert a scientific measurement")
    allowed_keys = {
        "schema",
        "gate",
        "evidence_class",
        "scientific_measurement",
        "infeasible_under_registered_ceilings",
        "owner_approval",
        "tag_name",
        "tag_object_sha256",
        "signature_format",
        "signature_sha256",
        "diff_sha256",
        "checklist_complete",
        "caps",
        "stop_rules_frozen",
        "power_artifact_sha256",
        "hosts",
        "operators",
        "results",
        "shadow_truth_is_independent_truth",
        "limitation_exact",
        "capability_source",
        "artifact_sha256",
        "model_inference_performed",
        "resolution",
        "decision_text_sha256",
        "comparators",
        "controls",
        "log_sha256",
        "frozen_at_commit",
        "producer_roundtrip_passed",
        "executes_transformations",
        "uses_independent_ticket_obligations",
        "health_hidden_structurally",
        "permutation_engine_implemented",
        "independent_of_transformer",
        "shadow_tap_present",
    }
    unknown = sorted(set(map(str, obj)) - allowed_keys)
    if unknown:
        errors.append(f"evidence has unknown keys: {unknown}")

    if gate in {
        "owner_signed_registration_tag",
        "owner_read_and_approved_diff",
        "cost_cap_and_stop_rules_approved",
        "power_artifact_accepted",
    }:
        _validate_approval(obj, errors, gate, pinned_owner_fingerprints or set())
    if gate == "owner_signed_registration_tag":
        _require(
            isinstance(obj.get("tag_name"), str) and obj["tag_name"].startswith("prereg-ev1"),
            errors,
            "registration tag name absent or wrong family",
        )
        _require(
            _hex(obj.get("tag_object_sha256")), errors, "tag object digest is absent or malformed"
        )
        _require(
            obj.get("signature_format") in {"ed25519-canonical-json"},
            errors,
            "signature format is not closed",
        )
        _require(
            _hex(obj.get("signature_sha256")), errors, "signature digest is absent or malformed"
        )
        _require(_hex(obj.get("diff_sha256")), errors, "exact diff digest is absent or malformed")
    if gate == "owner_read_and_approved_diff":
        _require(_hex(obj.get("diff_sha256")), errors, "exact diff digest is absent or malformed")
        _require(obj.get("checklist_complete") is True, errors, "owner checklist is not complete")
    if gate == "cost_cap_and_stop_rules_approved":
        caps = obj.get("caps")
        _require(isinstance(caps, dict), errors, "cost caps are absent")
        if isinstance(caps, dict):
            for key in ("usd", "provider_tokens", "cpu_hours", "wall_hours"):
                value = caps.get(key)
                _require(
                    isinstance(value, int | float) and not isinstance(value, bool) and value > 0,
                    errors,
                    f"cost cap {key} is absent or non-positive",
                )
        _require(obj.get("stop_rules_frozen") is True, errors, "stop rules are not frozen")
    if gate == "power_artifact_accepted":
        _require(
            _hex(obj.get("power_artifact_sha256")),
            errors,
            "power artifact digest is absent or malformed",
        )
        power_path = ROOT / "artifacts" / "ev1" / "power.json"
        if not power_path.is_file():
            errors.append("committed power artifact is absent")
        elif _hex(obj.get("power_artifact_sha256")) and _sha256_file(power_path) != obj.get(
            "power_artifact_sha256"
        ):
            errors.append("power artifact digest does not match the committed power artifact")

    if gate in {
        "two_physical_hosts_named",
        "two_operators_named",
        "independent_collector_rigs_ready",
        "smoke_tests_pass_both_hosts",
    }:
        hosts = obj.get("hosts")
        _require(
            isinstance(hosts, list) and len(hosts) == 2,
            errors,
            "exactly two host entries are required",
        )
        if isinstance(hosts, list) and len(hosts) == 2:
            ids = [h.get("host_id") if isinstance(h, dict) else None for h in hosts]
            _require(
                all(_bounded_name(x) for x in ids) and len(set(ids)) == 2,
                errors,
                "host identities are absent or not distinct",
            )
            for host in hosts:
                if not isinstance(host, dict):
                    errors.append("host entry is not an object")
                    continue
                _require(host.get("physical") is True, errors, "host is not typed physical")
                _require(host.get("shared_tenancy") is False, errors, "host is shared tenancy")
                _require(
                    _bounded_text(host.get("hardware_profile")),
                    errors,
                    "host hardware profile absent",
                )
                _require(
                    _bounded_name(host.get("operator_id")), errors, "host operator identity absent"
                )
        operators = obj.get("operators")
        if gate in {"two_operators_named", "two_physical_hosts_named"}:
            _require(
                isinstance(operators, list) and len(operators) == 2,
                errors,
                "exactly two operator entries are required",
            )
            if isinstance(operators, list) and len(operators) == 2:
                ids = [o.get("operator_id") if isinstance(o, dict) else None for o in operators]
                _require(
                    all(_bounded_name(x) for x in ids) and len(set(ids)) == 2,
                    errors,
                    "operator identities are absent or not distinct",
                )
                for operator in operators:
                    if isinstance(operator, dict):
                        _require(
                            operator.get("is_ai_assistant") is False,
                            errors,
                            "an AI assistant is asserted as an operator",
                        )
                        _require(
                            operator.get("independent_of_repository_author") is True,
                            errors,
                            "operator independence is not asserted",
                        )
                    else:
                        errors.append("operator entry is not an object")
    if (
        gate in {"two_physical_hosts_named", "two_operators_named"}
        and isinstance(obj.get("hosts"), list)
        and isinstance(obj.get("operators"), list)
    ):
        operator_ids = {o.get("operator_id") for o in obj["operators"] if isinstance(o, dict)}
        host_operator_ids = {h.get("operator_id") for h in obj["hosts"] if isinstance(h, dict)}
        if operator_ids and host_operator_ids and host_operator_ids != operator_ids:
            errors.append("host operator identities do not exactly match the operator evidence")
    if gate in {"independent_collector_rigs_ready", "smoke_tests_pass_both_hosts"}:
        results = obj.get("results")
        _require(
            isinstance(results, list) and len(results) == 4,
            errors,
            "four host/rig result entries are required",
        )
        if isinstance(results, list):
            for result in results:
                if not isinstance(result, dict):
                    errors.append("host/rig result is not an object")
                    continue
                _require(
                    result.get("rig") in {"rig-v1", "rig-v2"},
                    errors,
                    "host/rig result names an unknown rig",
                )
                _require(result.get("pass") is True, errors, "host/rig result did not pass")
                _require(
                    result.get("coverage_measured") is False,
                    errors,
                    "smoke evidence asserts measured coverage",
                )
                _require(
                    _hex(result.get("log_sha256")), errors, "host/rig result lacks a log digest"
                )

    if gate == "shadow_truth_limitation_recorded":
        _require(
            obj.get("shadow_truth_is_independent_truth") is False,
            errors,
            "shadow truth is misdescribed as independent truth",
        )
        _require(
            obj.get("limitation_exact") is True, errors, "shadow-truth limitation is not exact"
        )
    if gate == "live_provider_or_local_capability":
        _require(
            obj.get("capability_source") in {"provider-price-artifact", "local-capability-probe"},
            errors,
            "capability source is outside the closed vocabulary",
        )
        _require(
            _hex(obj.get("artifact_sha256")),
            errors,
            "capability artifact digest is absent or malformed",
        )
        _require(
            obj.get("model_inference_performed") is False,
            errors,
            "capability evidence asserts model inference from this branch",
        )
    if gate == "transcript_licensing_resolution":
        _require(
            obj.get("resolution") in {"licensed-release", "redaction-plan", "escrow", "withheld"},
            errors,
            "licensing resolution is outside the closed vocabulary",
        )
        _require(
            isinstance(obj.get("decision_text_sha256"), str)
            and _hex(obj.get("decision_text_sha256")),
            errors,
            "licensing decision digest is absent or malformed",
        )
    if gate == "baseline_coefficients_frozen":
        comparators = obj.get("comparators")
        _require(
            isinstance(comparators, list) and bool(comparators),
            errors,
            "frozen comparator list is absent",
        )
        if isinstance(comparators, list):
            for comparator in comparators:
                if isinstance(comparator, dict):
                    errors += validate_comparator_freeze(comparator)
                else:
                    errors.append("comparator entry is not an object")
    if gate == "network_and_mount_enforcement_ready":
        controls = obj.get("controls")
        _require(isinstance(controls, dict), errors, "network/mount controls are absent")
        if isinstance(controls, dict):
            for key in (
                "egress_denied_by_default",
                "kernel_mounts_absent",
                "forbidden_environment_absent",
                "audit_log_append_only",
            ):
                _require(controls.get(key) is True, errors, f"control {key} is not attested true")
    if gate in MACHINE_ARTIFACT_GATES:
        _require(
            obj.get("evidence_class") == "machine-artifact",
            errors,
            "harness-piece evidence is not typed as a machine artifact",
        )
        _require(
            _hex(obj.get("artifact_sha256")),
            errors,
            "harness-piece artifact digest is absent or malformed",
        )
        _require(
            _hex(obj.get("log_sha256")),
            errors,
            "harness-piece smoke-log digest is absent or malformed",
        )
    if gate == "schema_producers_ready":
        _require(
            obj.get("producer_roundtrip_passed") is True,
            errors,
            "schema producer round-trip smoke did not pass",
        )
    if gate == "executing_transformer_equivalence_ready":
        for key in (
            "executes_transformations",
            "uses_independent_ticket_obligations",
            "health_hidden_structurally",
        ):
            _require(obj.get(key) is True, errors, f"transformer evidence lacks {key}")
    if gate == "randomization_inference_frozen":
        _require(
            obj.get("permutation_engine_implemented") is True,
            errors,
            "randomization-permutation engine is not evidenced as implemented",
        )
        frozen = obj.get("frozen_at_commit")
        _require(
            _hex(frozen, 40) or _hex(frozen),
            errors,
            "randomization inference freeze commit is absent or malformed",
        )
    if gate == "final_state_effect_checker_ready":
        _require(
            obj.get("independent_of_transformer") is True,
            errors,
            "effect checker is not evidenced as independent of the transformer",
        )
    if gate == "shadow_truth_tap_ready":
        _require(
            obj.get("shadow_tap_present") is True,
            errors,
            "shadow truth tap is not evidenced as present",
        )
        _require(
            obj.get("shadow_truth_is_independent_truth") is False,
            errors,
            "shadow truth tap is misdescribed as independent truth",
        )
    return errors


def resolve_and_validate_artifact(
    row: dict[str, Any],
    gate: str,
    evidence_path: Path,
    *,
    infeasible: bool,
    pinned_owner_fingerprints: set[str] | None = None,
) -> tuple[str | None, list[str], dict[str, Any] | None]:
    artifact = row.get("artifact")
    errors: list[str] = []
    if (
        not isinstance(artifact, str)
        or not artifact
        or artifact.startswith("/")
        or ".." in artifact.split("/")
    ):
        return None, ["artifact path is absent, absolute, or traverses upward"], None
    expected_hash = row.get("artifact_sha256")
    if not _hex(expected_hash):
        errors.append("artifact_sha256 is absent or malformed")
    candidates = [evidence_path.parent / artifact, ROOT / artifact]
    path = next((p for p in candidates if p.exists()), None)
    if path is None or not path.is_file():
        return None, errors + ["artifact does not exist"], None
    if expected_hash and _hex(expected_hash) and _sha256_file(path) != expected_hash:
        errors.append("artifact digest does not match artifact_sha256")
    try:
        obj = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return artifact, errors + ["artifact is not parseable JSON"], None
    if not isinstance(obj, dict):
        return artifact, errors + ["artifact JSON is not an object"], None
    errors += validate_gate_evidence(gate, obj, pinned_owner_fingerprints)
    declared_infeasible = obj.get("infeasible_under_registered_ceilings") is True
    if infeasible and not declared_infeasible:
        errors.append("infeasible evidence does not declare infeasible_under_registered_ceilings")
    if not infeasible and declared_infeasible:
        errors.append("pass evidence declares infeasibility under the ceilings")
    return artifact, errors, obj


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


def load_owner_key_pins(path: Path = OWNER_PINS) -> set[str]:
    """Owner key fingerprints from the separate owner-controlled pinning artifact.

    Gate evidence cannot pin its own trusted key: that would make a self-generated key
    self-authorizing.  The pinning artifact is intentionally absent/empty until the owner
    supplies a real key fingerprint through the owner-review path.  A malformed artifact
    is fail-closed and yields no trusted keys.
    """
    if not path.exists():
        return set()
    try:
        obj = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return set()
    if not isinstance(obj, dict) or obj.get("schema") != "lacuna.ev1.owner-key-pins/v1":
        return set()
    values = obj.get("fingerprints")
    if not isinstance(values, list) or not all(_hex(x) for x in values):
        return set()
    return set(values)


def gate_rows(
    evidence: dict[str, Any],
    evidence_path: Path = EVIDENCE,
    pins_path: Path = OWNER_PINS,
) -> dict[str, dict[str, Any]]:
    rows = {}
    gates = evidence.get("gates", {}) if isinstance(evidence.get("gates"), dict) else {}
    pinned = load_owner_key_pins(pins_path)
    validated_objects: dict[str, dict[str, Any]] = {}
    requested_pass: dict[str, bool] = {}
    requested_infeasible: dict[str, bool] = {}
    artifacts: dict[str, str | None] = {}
    for name, requirement in REQUIRED_GATES.items():
        row = gates.get(name, {})
        if not isinstance(row, dict):
            row = {}
        artifact, evidence_errors, obj = resolve_and_validate_artifact(
            row,
            name,
            evidence_path,
            infeasible=row.get("infeasible") is True,
            pinned_owner_fingerprints=pinned,
        )
        requested_pass[name] = row.get("pass") is True
        requested_infeasible[name] = row.get("infeasible") is True
        artifacts[name] = artifact
        if not evidence_errors and obj is not None:
            validated_objects[name] = obj
        rows[name] = {
            "pass": False,
            "infeasible": False,
            "requirement": requirement,
            "evidence_artifact": None,
            "evidence_errors": evidence_errors,
            "missing_or_invalid_evidence_is_false": True,
        }

    # The two owner/diff gates must not merely carry well-formed hashes: they must
    # bind the same exact diff. Independent valid signatures over different diffs are
    # inconsistent evidence and cannot combine into readiness.
    diff_gates = ("owner_signed_registration_tag", "owner_read_and_approved_diff")
    diff_hashes = {
        validated_objects[name].get("diff_sha256")
        for name in diff_gates
        if name in validated_objects
    }
    if len(diff_hashes) > 1:
        for name in diff_gates:
            rows[name]["evidence_errors"].append(
                "owner diff evidence does not name one consistent exact diff hash"
            )
            validated_objects.pop(name, None)

    for name, row in rows.items():
        valid_evidence = not row["evidence_errors"]
        passed = requested_pass[name] and valid_evidence
        impossible = requested_infeasible[name] and valid_evidence
        row["pass"] = passed
        row["infeasible"] = impossible
        row["evidence_artifact"] = artifacts[name] if passed or impossible else None
    return rows


def build(evidence_path: Path = EVIDENCE, pins_path: Path = OWNER_PINS) -> dict[str, Any]:
    evidence = _load_evidence(evidence_path)
    rows = gate_rows(evidence, evidence_path, pins_path)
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
            "no live originator, MCP connection, transcript writer or receipt writer",
            "no materially independent rig-v2 collector implementation",
            "no executing transformer; conceal.py is a caller-supplied-ID prototype",
            "no randomization-permutation inferential engine",
            "no independently specified final-state effect checker",
            "no cleaned public study archive or archive-cleaning producer output",
        ],
        "toolchain": {"python_requires": ">=3.11", "runtime_version_not_recorded": True},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", default=str(EVIDENCE))
    parser.add_argument("--pins", default=str(OWNER_PINS))
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    doc = build(Path(args.evidence), Path(args.pins))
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
