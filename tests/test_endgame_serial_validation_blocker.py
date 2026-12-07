"""The wave-22 serial-validation blocker is exact wiring evidence, never execution evidence."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import integration_endgame as ie  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "release" / "endgame_serial_validation_blocker.json"
COMMIT = "2781158953045ae7b1bcdc19a73d009042a75c64"
BRANCH = "hillclimb/w22/lacuna-holder-endgame-real-execution-serial-validation"


def body() -> dict:
    text = FIXTURE.read_text()
    assert not egp.compressed_findings(text, str(FIXTURE))
    assert text == egp.dumps_compressed(json.loads(egp.decode_compressed(text, str(FIXTURE))))
    return json.loads(egp.decode_compressed(text, str(FIXTURE)))


def test_the_blocker_is_compressed_exact_and_bound_to_the_worker_lane_base():
    body0 = body()
    assert body0["schema"] == "lacuna-endgame-serial-validation-blocker/1"
    assert body0["decision"] == "D329"
    measured = body0["measured"]
    assert measured["commit"] == measured["base_commit"] == COMMIT
    assert measured["branch"] == BRANCH
    assert measured["base_branch"] == "hillclimb/w21-integrated-lacuna"
    assert measured["working_copy_clean_before_lane_files"] is True
    assert measured["remote_refs_queried"] == [
        "refs/heads/hillclimb/w22-integrated-lacuna",
        "refs/heads/hillclimb/w22/lacuna-holder-endgame-real-execution-serial-validation",
    ]
    assert measured["remote_wave22_integration_branch_output_empty"] is True
    assert measured["remote_worker_branch_output_empty"] is True
    assert measured["ls_remote_exit"] == 0


def test_the_exact_blocker_is_worker_scope_not_a_test_result():
    body0 = body()
    scope = body0["integration_scope"]
    assert scope["holds"] is False
    assert scope["worker_lane"] is True
    assert scope["final_wave22_integration_commit_available"] is False
    assert scope["observed_head_is_worker_lane_base_not_final_integration_head"] is True
    boundary = body0["worker_heavy_boundary"]
    assert boundary["lane_begins_heavy_allowed"] is False
    assert boundary["broad_serial_pytest_permitted_in_worker_phase"] is False
    assert boundary["command_not_started"] == "uv run pytest -q"
    blocker = body0["exact_blocker"]
    assert blocker["kind"] == "integration_scope_absent_and_worker_heavy_boundary"
    assert "not that scope" in blocker["detail"]
    assert "forbids broad pytest" in blocker["detail"]
    assert body0["interpretation"].startswith("an exact non-execution blocker")


def test_static_wiring_checks_are_bounded_and_no_endgame_phase_started():
    body0 = body()
    wiring = body0["static_wiring_checks_at_measured_commit"]
    assert wiring["package_schema"] == ie.SCHEMA == "lacuna-integration-endgame/3"
    assert wiring["package_write_exit"] == wiring["package_check_exit"] == 0
    assert wiring["commands_sh_syntax_exit"] == 0
    assert wiring["phases"] == len(ie.PHASES) == 19
    assert wiring["ordinary_broad_validation_command"] == "uv run pytest -q"
    assert wiring["ordinary_broad_validation_before_pre_holder_prediction"] is True
    assert wiring["phase_execution_started"] is False
    assert wiring["wiring_evidence_only"] is True
    ids = [p["id"] for p in ie.PHASES]
    assert ids.index("ordinary-broad-validation") < ids.index("pre-holder-prediction")
    by_id = {p["id"]: p for p in ie.PHASES}
    assert by_id["ordinary-broad-validation"]["commands"] == ("uv run pytest -q",)


def test_no_fake_holder_prediction_validation_or_evidence_is_present():
    body0 = body()
    assert set(body0["not_executed"]) == {
        "uv_run_pytest_q",
        "repair_gates_phase",
        "pre_holder_prediction",
        "holder_creation",
        "holder_validation",
        "evidence_run",
        "evidence_commit",
        "push_phase",
        "hosted_observation",
    }
    assert not any(body0["not_executed"].values())
    assert set(body0["evidence_claims"]) == {
        "ordinary_head_serial_pytest_passed",
        "ordinary_head_serial_pytest_failed",
        "holder_prediction_passed",
        "holder_created",
        "holder_validated",
        "evidence_renewed",
        "release_ready",
    }
    assert not any(body0["evidence_claims"].values())
    rows = body0["durable_worker_logs"]
    assert rows and all(x["path"].startswith(".git/w22-endgame-serial-validation/") for x in rows)
    assert all(len(x["sha256"]) == 64 and x["sha256"].islower() for x in rows)
    assert {x["path"] for x in rows} >= {
        ".git/w22-endgame-serial-validation/endgame-write.log",
        ".git/w22-endgame-serial-validation/endgame-check.log",
        ".git/w22-endgame-serial-validation/package.json",
        ".git/w22-endgame-serial-validation/commands.sh",
    }


def test_the_decision_discloses_the_blocker_and_bounds_the_wiring_checks():
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    start = text.index("**D329.")
    end = text.find("\n**D", start + 1)
    entry = text[start:] if end == -1 else text[start:end]
    assert "tests/fixtures/release/endgame_serial_validation_blocker.json" in entry
    assert "No serial broad pytest run was started" in entry
    assert "not ordinary-head validation" in entry
    assert "holder validation" in entry
    assert "Release publication remains blocked" in entry
