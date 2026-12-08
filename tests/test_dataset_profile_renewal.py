"""The dataset-profile renewal design (D298): controls, not evidence."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dataset_tests_profile as profiler  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


renewal = _load("dataset_profile_renewal")


def test_the_generated_design_is_current_and_all_controls_exist():
    model = renewal.build()
    assert (ROOT / renewal.RECORD).read_text() == renewal.dump(model)
    assert (ROOT / renewal.PAGE).read_text() == renewal.page(model)
    assert renewal.missing_controls(model) == []


def test_the_design_carries_its_negative_controls_and_no_overclaim():
    model = renewal.load((ROOT / renewal.RECORD).read_text())
    text = (ROOT / renewal.PAGE).read_text()
    control = model["claim_control"]
    assert control["no_dataset_test_was_run"] is True
    assert control["no_evidence_is_renewed_by_this_design"] is True
    assert control["external_reference_counts_as_in_tree_evidence"] is False
    assert control["future_record_size_is_known_before_the_run"] is False
    for phrase in renewal.FORBIDDEN:
        assert phrase not in text
    for phrase in renewal.REQUIRED:
        assert phrase in text
    external = next(a for a in model["alternatives"] if a["name"] == "external-report-receipt")
    assert external["can_close_the_evidence_order_regression"] is False
    assert model["controls"]["runner_requires_h1_for_dataset_profile"] is True
    assert model["controls"]["runner_requires_passed_r3_before_r4"] is True
    assert model["controls"]["order_model_puts_r4_after_r3"] is True


def test_the_writer_representation_is_exact_compressed_and_preserves_the_json_value():
    body = {"b": [1, 2], "a": {"x": "ü"}}
    text = profiler.record_json(body)
    payload = (json.dumps(body, separators=(",", ":")) + "\n").encode()
    assert text != payload.decode()
    assert egp.decode_compressed(text, "test writer") == payload
    assert json.loads(payload) == body


def test_provenance_reads_legacy_and_exact_compressed_writer_records_apart(tmp_path):
    writer = tmp_path / "scripts" / "dataset_tests_profile.py"
    writer.parent.mkdir()
    writer.write_text("exact compressed writer\n")
    digest = hashlib.sha256(writer.read_bytes()).hexdigest()
    body = {"inputs": {"scripts/dataset_tests_profile.py": digest}, "x": 1}
    data, form = egp.dataset_profile_writer_bytes(body, tmp_path)
    compact = egp.compact_json_bytes(body)
    packed = egp.dumps_compressed_exact(compact, egp.JSON_BYTES_SCHEMA, "test").encode()
    assert (data, form) == (packed, "exact_compressed_writer_from_D352")
    old = {"inputs": {"scripts/dataset_tests_profile.py": "0" * 64}, "x": 1}
    data, form = egp.dataset_profile_writer_bytes(old, tmp_path)
    assert (data, form) == (egp.writer_indent1_bytes(old), "legacy_indent1_writer")


def test_the_live_report_prices_only_the_old_value_and_states_the_debt_as_live():
    lines = renewal.live_report()
    text = "\n".join(lines)
    assert "model of the old value, never the size of a future run" in text
    assert "not stored in the design record" in text
    assert "headroom " in text and "dataset-profile" in text


def test_the_renewal_blocker_recomputes_and_preserves_the_negative_outcome():
    model = json.loads((ROOT / renewal.BLOCKER).read_text())
    assert renewal.check_blocker() == []
    assert model["heavy"]["executed"] is False
    assert model["heavy"]["serial_execution_attempted"] is False
    assert all(x is False for x in model["controls"].values())
    assert model["order"]["missing_before_r4"] == ["R1", "R2", "R3"]
    profile = model["profile"]
    assert profile["relation"] == "stale" and profile["counts"] is False
    assert profile["inputs_moved"] == [
        "scripts/build_dataset.py",
        "scripts/dataset_tests_profile.py",
        "scripts/publish_dataset.py",
        "scripts/pytest_shard.py",
        "scripts/validate_dataset.py",
        "tests/test_dataset_mutations.py",
    ]


def test_the_blocker_writer_refuses_a_holder(monkeypatch):
    monkeypatch.setattr(
        renewal.rel, "status", lambda root, ref: {"ref": "0" * 40, "is_holder": True}
    )
    with pytest.raises(ValueError, match="not certified"):
        renewal.blocker_assessment(ROOT, "0" * 40)
