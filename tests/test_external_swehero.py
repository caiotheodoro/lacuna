"""The external SWE-Hero evidence package is byte-identical and carries no row payload.

`artifacts/external/swehero-r78/` holds the independently audited fixed-frame
controlled-loss measurement of pinned `ll_sa_hom` (post hoc; see the dated
entry in docs/DECISIONS.md). The artifact bytes are frozen evidence: this test
recomputes every SHA-256 in the package manifest and fails if any byte moves.
It also guards the closed payload boundary — the artifacts must never contain
prompts, instance ids, repository names, trajectory or message text, tool
arguments or outputs, patch bodies, benchmark outcomes, or model outputs —
and holds the card/doc surfaces to the verdict the artifacts encode.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "artifacts" / "external" / "swehero-r78"
MANIFEST = json.loads((PKG / "MANIFEST.json").read_text())

FROZEN_FILES = sorted(MANIFEST["copied_byte_for_byte"])
JSON_ARTIFACTS = [
    "ACQUISITION.json",
    "FRAME.json",
    "REPLICATES.jsonl",
    "SUMMARY.json",
    "VALIDATION.json",
]

# Keys or text whose presence would mean row payload entered the repository:
# row identifiers, trajectory/message text, tool arguments or outputs, patch
# bodies, benchmark outcome fields, or model outputs. Exclusion-category
# labels such as "message shape" are design vocabulary, not payload, and are
# not matched by these patterns.
PAYLOAD_KEY_PATTERNS = [
    r'"instance_id"',
    r'"trajectory_id"',
    r'"model_patch"',
    r'"trajectory"',
    r'"prompt"',
    r'"messages"',
    r'"tool_calls"',
    r'"arguments"',
    r'"content"',
    r'"repo"',
    r'"test_patch"',
    r'"model_output"',
    r'"resolved"',
    r'"fail_to_pass"',
    r'"pass_to_pass"',
]
PAYLOAD_TEXT_PATTERNS = [
    r"diff --git ",
    r"^@@ -\d+",
    r"str_replace_editor",
    r"/workspace/",
    r"django__django|sympy__sympy|astropy__astropy",  # SWE-bench-style instance ids
]


def _artifact_bytes(name: str) -> bytes:
    return (PKG / name).read_bytes()


def test_every_frozen_file_matches_its_manifest_sha256():
    for name in FROZEN_FILES:
        rec = MANIFEST["copied_byte_for_byte"][name]
        blob = _artifact_bytes(name)
        assert len(blob) == rec["bytes"], f"{name} byte count moved"
        assert hashlib.sha256(blob).hexdigest() == rec["sha256"], f"{name} hash moved"


def test_the_package_holds_exactly_the_frozen_files_and_the_manifest():
    on_disk = sorted(p.name for p in PKG.iterdir() if p.is_file())
    assert on_disk == sorted(FROZEN_FILES + ["MANIFEST.json"])
    assert not (PKG / "asset.parquet").exists()


def test_no_row_payload_keys_in_any_artifact():
    for name in FROZEN_FILES:
        text = _artifact_bytes(name).decode("utf-8")
        for pat in PAYLOAD_KEY_PATTERNS:
            assert not re.search(pat, text), f"{name} carries payload key {pat}"


def test_no_row_payload_text_in_any_artifact():
    for name in FROZEN_FILES:
        text = _artifact_bytes(name).decode("utf-8")
        for pat in PAYLOAD_TEXT_PATTERNS:
            assert not re.search(pat, text, re.M), f"{name} carries payload text {pat}"


def test_report_files_carry_no_payload_text_either():
    for name in ("validation-report.md", "validation-audit.md"):
        text = (PKG / name).read_text()
        for pat in PAYLOAD_TEXT_PATTERNS:
            assert not re.search(pat, text, re.M), f"{name} carries payload text {pat}"


def test_the_controlled_verdict_is_negative_or_inconclusive_everywhere():
    summary = json.loads(_artifact_bytes("SUMMARY.json"))
    validation = json.loads(_artifact_bytes("VALIDATION.json"))
    # The producer's terminal classification.
    assert summary["terminal_status"] == "OK"
    assert summary["primary_result"] == "negative_or_inconclusive"
    assert summary["positive_evidence"] is False
    # The independent validator's exact agreement.
    assert validation["independent_recomputation_verdict"] == "EXACT_AGREEMENT"
    assert validation["mismatch_count"] == 0
    assert validation["terminal_status"] == "OK"
    ep = validation["independent_recomputation"]["endpoint"]
    assert ep["primary_verdict"] == "NEGATIVE_OR_INCONCLUSIVE"
    assert ep["positive_controlled_evidence"] is False


def test_the_endpoint_numbers_are_the_artifact_numbers():
    summary = json.loads(_artifact_bytes("SUMMARY.json"))
    validation = json.loads(_artifact_bytes("VALIDATION.json"))
    ep = validation["independent_recomputation"]["endpoint"]
    # Producer and validator agree on every endpoint integer.
    assert summary["N"] == ep["N"] == 1049
    assert summary["w3_capture_count"] == 0
    assert validation["independent_recomputation"]["frame"]["w3_capture_count"] == 0
    assert summary["estimator_coverage_count"] == ep["estimator_coverage_count"] == 512
    assert summary["comparator_coverage_count"] == ep["comparator_coverage_count"] == 512
    assert summary["discordant_count"] == ep["d"] == 0
    assert ep["w"] == ep["l"] == 0
    assert summary["p_numerator"] == ep["p_numerator"] == 1
    assert summary["p_denominator"] == ep["p_denominator"] == 1
    assert summary["p_value"] == ep["p_value"] == 1.0
    # The floor descriptors the design requires reported.
    assert summary["union_count_coverage_count"] == ep["union_count_coverage_count"] == 0
    assert summary["trust_trace_coverage_count"] == ep["trust_trace_coverage_count"] == 512
    assert summary["union_bound_coverage_count"] == ep["union_bound_coverage_count"] == 512


def test_replicates_recompute_the_endpoint_counts():
    rows = [json.loads(x) for x in _artifact_bytes("REPLICATES.jsonl").splitlines() if x.strip()]
    assert len(rows) == 512
    assert sum(r["estimator_covers"] for r in rows) == 512
    assert sum(r["comparator_covers"] for r in rows) == 512
    discordant = [r for r in rows if r["estimator_covers"] != r["comparator_covers"]]
    assert discordant == []
    assert all(r["N"] == 1049 for r in rows)
    # Cell zero of every pooled table is zero: no witness sees the unobserved cell.
    assert all(r["pooled_table"][0] == 0 for r in rows)


def test_the_validator_agreement_requirements_all_hold():
    validation = json.loads(_artifact_bytes("VALIDATION.json"))
    reqs = validation["controlled_evidence_agreement_requirements"]
    assert all(reqs.values()), reqs


def test_doc_and_card_carry_the_verdict_not_a_positive_claim():
    doc = (ROOT / "docs" / "EXTERNAL-SWEHERO.md").read_text()
    assert "NEGATIVE_OR_INCONCLUSIVE" in doc
    assert "EXACT_AGREEMENT" in doc
    for forbidden in (
        "positive evidence for",
        "estimator superiority",
        "validates the estimator",
    ):
        # These phrases may appear only negated; check no bare positive claim.
        for line in doc.splitlines():
            if forbidden in line.lower():
                assert "not " in line.lower(), line
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    block = card["external_swehero_r78"]
    assert block["primary_result"] == "negative_or_inconclusive"
    assert block["positive_evidence"] is False
    assert block["independent_recomputation_verdict"] == "EXACT_AGREEMENT"
    assert block["source"] == (
        "artifacts/external/swehero-r78/SUMMARY.json, "
        "artifacts/external/swehero-r78/VALIDATION.json"
    )
