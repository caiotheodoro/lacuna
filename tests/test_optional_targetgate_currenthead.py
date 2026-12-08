"""Current-head renewal of narrow optional target-gated evidence (D347)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import optional_targetgate_currenthead as otg  # noqa: E402

RECORD = ROOT / "tests" / "fixtures" / "repro" / "optional_targetgate_currenthead_eea302e.json"


def load() -> dict:
    return otg.load_record()


def runs() -> dict[str, dict]:
    return {run["name"]: run for surface in load()["surfaces"] for run in surface["runs"]}


def test_the_committed_current_head_record_passes_its_own_check():
    assert otg.main(["--check"]) == 0
    assert otg.problems(load()) == []
    assert RECORD.is_file()


def test_the_target_is_exact_and_the_record_is_not_self_referential():
    record = load()
    assert record["target_commit"] == "eea302eff5d5e03198cf3dbce2fc64dd1811bedf"
    assert record["boundary"]["artifact_commit_is_target_commit"] is False
    assert "not and cannot be self-referential" in record["target_commit_relation"]
    assert record["collector"]["raw_logs_in_tracked_tree"] is False
    assert record["boundary"]["target_tree_clean_before_commands"] is True
    assert record["boundary"]["target_tree_clean_after_all_commands"] is True


def test_worker_lawful_renewed_surfaces_have_exact_endpoint_outcomes():
    have = runs()
    assert have["historical-record-check"]["exit"] == 0
    assert have["dist-focused"]["exit"] == 0
    assert have["dist-focused"]["pytest_counts_printed"] == {"passed": 7}
    assert have["paper-versions-check"]["exit"] == 0
    assert have["release-rehearsal-check"]["exit"] == 0
    for name in (
        "rig-inputs-status",
        "rig-inputs-preflight",
        "rig-envelope-status",
        "rig-envelope-gate",
        "rig-envelope-steps",
        "rig-current-age",
        "rig-current-plan",
        "rig-current-controls",
    ):
        assert have[name]["exit"] == 0
    assert "no container was started" in have["rig-inputs-status"]["log"]["text"]
    assert "20 of 20 held" in have["rig-current-controls"]["log"]["text"]


def test_negative_current_head_outcomes_are_visible_not_hidden():
    have = runs()
    paper = have["paper-focused-check"]
    assert paper["log"]["text_scope"].startswith("selected exact lines")
    assert paper["exit"] == 1
    assert paper["pytest_counts_printed"] == {"failed": 3, "passed": 68}
    assert "paper/lacuna-v1.pdf is not built" in paper["log"]["text"]
    assert have["release-holder-status"]["exit"] == 1
    assert "HEAD is a release commit with no holder" in have["release-holder-status"]["log"]["text"]
    assert have["release-evidence-status"]["exit"] == 1
    evidence = have["release-evidence-status"]["log"]["text"]
    assert "no record of repro-fresh that holds at this commit and passed" in evidence
    assert "no record of dataset-profile that holds at this commit and passed" in evidence


def test_commands_are_exact_after_only_path_normalization():
    for run in runs().values():
        first = run["log"]["text"].splitlines()[0]
        command = run["command_exact_after_path_normalization"]
        assert first == "command: " + command
        assert "<shared-venv-python>" in command or command.startswith("git ")
        assert str(ROOT) not in run["log"]["text"] and "/home/" not in run["log"]["text"]
    collector = load()["collector"]
    assert (
        "no shell expansion or complete inherited environment is claimed"
        in collector["invocation_exactness"]
    )
    assert "initial partial collection was not used" in collector["superseded_collection_boundary"]


def test_the_boundary_says_what_was_not_renewed_or_claimed():
    record = load()
    boundary = record["boundary"]
    for key in (
        "release_upload",
        "holder_created",
        "evidence_commit_created",
        "tag_created",
        "pull_request_opened",
        "arxiv_action",
        "live_network_lookup",
        "broad_validation_run",
        "full_optional_surface_set_renewed",
        "paper_build_renewed",
        "rig_smoke_renewed",
    ):
        assert boundary[key] is False
    assert len(record["not_renewed"]) == record["summary"]["not_renewed_entries"]
    for row in record["not_renewed"]:
        assert row["attempted"] is False
        assert row["exact_reason"].startswith("not ")
    text = json.dumps(record, sort_keys=True)
    assert "not holder evidence" in record["about"]
    assert "ghp_" not in text and "hf_" not in text


def test_summary_arithmetic_is_recomputed_and_accounts_for_every_embedded_run():
    record = load()
    embedded = [run for surface in record["surfaces"] for run in surface["runs"]]
    assert record["summary"]["surfaces"] == len(record["surfaces"])
    assert record["summary"]["runs"] == len(embedded)
    assert record["summary"]["exit_zero_runs"] + record["summary"]["exit_nonzero_runs"] == len(
        embedded
    )
    assert len(embedded) == record["summary"]["collector_rows_accounted_in_surfaces"]
