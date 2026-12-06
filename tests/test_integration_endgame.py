"""The wave-19 integration endgame package is exact, outside the tree and cap-aware."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import integration_endgame as ie  # noqa: E402


def fake_package() -> dict:
    return {
        "source": {
            "branch": "hillclimb/w19-integrated-lacuna",
            "base": "0" * 40,
            "commit": "1" * 40,
        },
        "report_required_facts": (ie.RED_RUN, ie.RED_COMMIT),
    }


def test_the_phase_order_covers_repair_holders_push_observation_and_post_holder_evidence():
    ids = [p["id"] for p in ie.PHASES]
    assert ids == [
        "repair-gates",
        "pre-holder-prediction",
        "holder-1",
        "validate-holder-1",
        "evidence-runs",
        "collect",
        "manual-register",
        "evidence-commit",
        "holder-2",
        "validate-holder-2",
        "push-holder-2",
        "observe-holder-2",
        "push-observation",
        "hosted-last-link",
        "note-last-link",
        "final-evidence-audit",
        "integration-counts-block",
        "integration-report-check",
    ]
    at = {name: ids.index(name) for name in ids}
    assert at["repair-gates"] < at["holder-1"] < at["validate-holder-1"]
    assert at["evidence-runs"] < at["collect"] < at["manual-register"] < at["evidence-commit"]
    assert at["holder-2"] < at["validate-holder-2"] < at["push-holder-2"]
    assert at["push-holder-2"] < at["observe-holder-2"] < at["push-observation"]
    assert at["push-observation"] < at["hosted-last-link"] < at["note-last-link"]
    assert at["note-last-link"] < at["final-evidence-audit"] < at["integration-counts-block"]
    assert at["integration-counts-block"] < at["integration-report-check"]
    assert ids.index("manual-register") < ids.index("evidence-commit")


def test_holder_phases_gate_the_exact_reconciliation_state_before_and_after():
    by_id = {p["id"]: p for p in ie.PHASES}
    assert by_id["pre-holder-prediction"]["commands"][0] == ie.REQUIRE_MISSING_HOLDER
    assert by_id["holder-1"]["commands"] == (ie.REQUIRE_MISSING_HOLDER, "make release-holder")
    assert by_id["validate-holder-1"]["commands"][0] == ie.REQUIRE_HOLDER_CURRENT
    assert by_id["holder-2"]["commands"] == (ie.REQUIRE_MISSING_HOLDER, "make release-holder")
    assert by_id["validate-holder-2"]["commands"][0] == ie.REQUIRE_HOLDER_CURRENT
    assert ie.REQUIRE_HOLDER_CURRENT in by_id["observe-holder-2"]["commands"]


def test_repair_gates_name_every_wave18_content_fixed_point():
    repair = ie.PHASES[0]["commands"]
    for target in (
        "make owner-decision-packets-check",
        "make dataset-tests-one-share-decision-check",
        "uv run python scripts/study6_whatif.py --check",
        "make decision-reference-audit",
    ):
        assert target in repair
    pytest_line = next(x for x in repair if x.startswith("uv run pytest "))
    for path in ie.REPAIR_TESTS:
        assert path in pytest_line
    assert set(ie.REPAIR_TESTS) == {
        "tests/test_decisions_cited.py",
        "tests/test_owner_decision_packets.py",
        "tests/test_evidence_placement.py",
        "tests/test_profile_one_share_decision.py",
        "tests/test_study6_whatif.py",
    }


def test_the_package_accounts_for_the_public_red_run_without_making_it_holder_evidence():
    pkg = ie.package(ROOT, "0" * 40, "hillclimb/w19-integrated-lacuna")
    account = pkg["wave18_account"]
    assert account["red_hosted_run"] == ie.RED_RUN
    assert account["red_hosted_run_commit"] == ie.RED_COMMIT
    assert account["must_be_in_integration_report"] is True
    assert account["in_tree_record_required"] is False
    src = pkg["source"]
    assert src["headroom_bytes"] == src["tree_cap_bytes"] - src["visible_tree_bytes"]
    assert src["headroom_bytes"] >= 0
    assert "No post-holder carry is executed" in pkg["byte_cap"]["carry_policy"]
    assert any("no owner decision" in x for x in pkg["non_goals"])
    assert any("no force push" in x for x in pkg["non_goals"])


def test_commands_shell_parses_and_has_no_force_tag_release_or_notes_send(tmp_path):
    text = ie.commands_sh(fake_package())
    script = tmp_path / "commands.sh"
    script.write_text(text)
    subprocess.run(["sh", "-n", str(script)], check=True)
    assert 'git push origin HEAD:refs/heads/"$BRANCH"' in text
    assert "git push --force" not in text and "--force-with-lease" not in text
    assert "git tag" not in text and "gh release" not in text
    assert "refs/notes/lacuna-post-holder" not in text
    assert "arxiv" not in text.lower()
    for needle in (
        ie.REQUIRE_MISSING_HOLDER,
        ie.REQUIRE_HOLDER_CURRENT,
        "make validate",
        "make release-manifest-check",
        'make post-holder-record RUN="$RUN"',
        'make post-holder-note RUN="$RUN"',
        'make post-holder-notes-export RUN="$RUN" OUT="$out"',
        'make integration-counts-check BASE="$BASE" REPORT="$REPORT"',
    ):
        assert needle in text
    assert ie.RED_RUN in text and ie.RED_COMMIT in text


def test_write_package_writes_outside_the_tree_and_check_round_trips(tmp_path, monkeypatch):
    monkeypatch.setattr(ie, "clean", lambda root: True)
    out = tmp_path / "package"
    pkg = ie.write_package(
        ROOT,
        out,
        "0" * 40,
        "hillclimb/w19-integrated-lacuna",
    )
    assert (out / "commands.sh").stat().st_mode & 0o111
    stored = json.loads((out / "package.json").read_text())
    data = (out / "commands.sh").read_bytes()
    assert stored["files"]["commands.sh"] == {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }
    assert stored["source"]["commit"] == pkg["source"]["commit"]
    again, problems = ie.read_package(out)
    assert problems == [] and again["schema"] == ie.SCHEMA


def test_write_refuses_a_path_inside_the_tracked_tree_and_bad_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(ie, "clean", lambda root: True)
    with pytest.raises(SystemExit, match="outside the tracked working copy"):
        ie.write_package(ROOT, ROOT / "not-allowed", "0" * 40, "valid/branch")
    with pytest.raises(SystemExit, match="full 40-character"):
        ie.write_package(ROOT, tmp_path / "x", "abc", "valid/branch")
    with pytest.raises(SystemExit, match="unsafe branch"):
        ie.write_package(ROOT, tmp_path / "x", "0" * 40, "bad branch")


def test_write_refuses_an_over_cap_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(ie, "clean", lambda root: True)
    monkeypatch.setattr(ie, "check_cap", lambda root: (101, 100, -1))
    with pytest.raises(SystemExit, match="headroom -1"):
        ie.write_package(ROOT, tmp_path / "x", "0" * 40, "valid/branch")


def test_manual_registration_is_the_runbooks_written_half():
    text = "\n".join(ie.MANUAL_REGISTER)
    assert "make release-evidence-register" in text
    assert "tests/test_repro_record.py" in text
    assert "tests/test_repro_runs.py" in text
    assert "docs/DECISIONS.md" in text
    assert "not copied" in text
    assert text.index("By hand") < text.index("evidence-commit")
