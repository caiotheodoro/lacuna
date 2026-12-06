"""The observed dataset-profile renewal blocker (D310): diagnostic, never evidence."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dataset_profile_renewal_execution as execution  # noqa: E402


def _artifact() -> dict:
    return json.loads((ROOT / execution.ARTIFACT).read_text())


def test_the_committed_blocker_is_machine_valid_and_negative_controlled():
    model = _artifact()
    assert execution.problems(model) == []
    controls = model["negative_controls"]
    assert controls == {
        "dataset_tests_were_timed": False,
        "record_was_collected": False,
        "evidence_was_renewed": False,
        "registration_was_written": False,
        "holder_was_created": False,
        "dry_run_counts_as_evidence": False,
        "external_report_counts_as_in_tree_evidence": False,
    }
    assert model["heavy_path"]["executed"] is False
    assert model["heavy_path"]["serial_execution_attempted"] is False


def test_the_historical_blocker_recomputes_exactly_at_the_commit_it_names():
    model = _artifact()
    again = execution.assess(ROOT, model["observation"]["commit"])
    assert again == model


def test_a_holder_is_never_certified_by_the_blocker_writer(monkeypatch):
    zero = "0" * 40
    monkeypatch.setattr(execution.rh, "head_of", lambda repo, ref: zero)
    monkeypatch.setattr(execution.rh, "holders_of", lambda repo, ref: [zero])
    monkeypatch.setattr(
        execution.rel,
        "status",
        lambda repo, ref: {
            "is_holder": True,
            "ok": True,
            "missing": [],
            "kinds": {"dataset-profile": {"records": {}}},
        },
    )
    monkeypatch.setattr(
        execution.rel,
        "chain",
        lambda repo, ref: {"steps": [], "content_commit": zero},
    )
    monkeypatch.setattr(execution, "_runbook_rows", lambda repo, ref: {})
    with pytest.raises(ValueError, match="does not certify R2/R3"):
        execution.assess(ROOT, zero)


def test_the_blocker_is_the_release_order_not_a_profiler_result():
    model = _artifact()
    order = model["release_order"]
    assert order["dataset_profile_where"] == "H1"
    assert order["lawful_here"] is False
    assert order["ordered_steps_missing_before_r4"] == ["R1", "R2", "R3"]
    assert "not H1" in order["exact_blocker"]
    assert "`make release-evidence-run KIND=dataset-profile`" in order["runbook_rows"]["R4"]
    evidence = model["dataset_profile_evidence"]
    assert evidence["relation_class"] == "stale"
    assert evidence["counts_at_observed_ref"] is False
    assert evidence["release_evidence_missing"] is True
    assert evidence["inputs_moved"] == [
        "scripts/build_dataset.py",
        "scripts/dataset_tests_profile.py",
        "scripts/pytest_shard.py",
        "scripts/validate_dataset.py",
    ]
