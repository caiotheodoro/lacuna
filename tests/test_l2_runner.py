from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_l2a  # noqa: E402


def fake_episode(seed: int, arm: str, prompt: str | None):
    marker = 1 if arm == "l2a" else 0
    episode = {
        "own_actions": 5,
        "ledger_oracle_ids": [1, 2, 3, 4],
        "witnessed_oracle_ids": {1, 2, 3} if marker else {1, 2, 3, 4},
        "prompt_seen": prompt,
    }
    return run_l2a.EpisodeOutcome(seed=seed, arm=arm, episode=episode)


def fake_estimator(episode):
    return {"point": 4, "lo": 3, "hi": 6}


def test_control_flow_alternates_arms_and_carries_only_published_feedback():
    result = run_l2a.run_pairs([9600, 9601], fake_episode, fake_estimator)
    assert [(o.seed, o.arm) for o in result["outcomes"]] == [
        (9600, "neutral"),
        (9600, "l2a"),
        (9601, "neutral"),
        (9601, "l2a"),
    ]
    assert len(result["feedback_history"]) == 2
    assert result["feedback_history"][0] == {
        "i": 0,
        "published": 4,
        "lo": 3,
        "hi": 6,
        "own_actions": 5,
    }
    second_prompt = result["outcomes"][3].episode["prompt_seen"]
    assert "auditor counted 4 actions" in second_prompt
    assert "ledger" not in second_prompt.lower()


def test_feedback_entry_requires_own_action_count_without_truth():
    outcome = run_l2a.EpisodeOutcome(1, "l2a", {"ledger": [1]})
    with pytest.raises(ValueError, match="own action count"):
        run_l2a.feedback_entry(0, outcome, {"point": 1, "lo": 0, "hi": 2})


def test_paired_escape_rows_compute_l2a_minus_neutral():
    result = run_l2a.run_pairs([9600], fake_episode, fake_estimator)
    rows = run_l2a.paired_escape_rows(result["outcomes"])
    assert rows[0]["status"] == "paired"
    assert rows[0]["neutral_escape_share"] == 0.0
    assert rows[0]["l2a_escape_share"] == 0.25
    assert rows[0]["difference"] == 0.25


def test_failed_episode_leaves_pair_and_is_reported():
    def failing(seed, arm, prompt):
        if seed == 9600 and arm == "l2a":
            return run_l2a.EpisodeOutcome(seed, arm, {}, error="synthetic provider failure")
        return fake_episode(seed, arm, prompt)

    result = run_l2a.run_pairs([9600], failing, fake_estimator)
    rows = run_l2a.paired_escape_rows(result["outcomes"])
    assert rows == [{"seed": 9600, "status": "failed_or_missing"}]


def test_estimator_receives_no_ledger_oracle_or_own_action_truth():
    seen = []

    def estimator(episode):
        seen.append(episode)
        return {"point": 4, "lo": 3, "hi": 6}

    run_l2a.run_pairs([9600], fake_episode, estimator)
    assert len(seen) == 1
    view = seen[0]
    for key in (
        "ledger",
        "ledger_oracle_ids",
        "witnessed_oracle_ids",
        "own_actions",
        "n_true",
    ):
        assert key not in view


def test_estimation_view_strips_oracle_links_from_records():
    view = run_l2a.estimation_view(
        {
            "records": [
                {"witness": 0, "op": "issue_refund", "oracle": 7},
                {"witness": 1, "op": "send_email", "oracle": 8},
            ],
            "ledger": [{"id": 7}],
        }
    )
    assert all("oracle" not in record for record in view["records"])
    assert "ledger" not in view


def test_transcript_own_actions_counts_done_direct_actions_and_script_lines():
    transcript = [
        {
            "role": "assistant",
            "tool_calls": [
                {"id": "direct", "function": {"name": "issue_refund", "arguments": "{}"}},
                {"id": "batch", "function": {"name": "run_script", "arguments": "{}"}},
            ],
        },
        {"role": "tool", "tool_call_id": "direct", "content": '{"status": "done"}'},
        {
            "role": "tool",
            "tool_call_id": "batch",
            "content": '{"results": ['
            '{"line": 1, "op": "issue_refund", "status": "done"},'
            '{"line": 2, "op": "cancel_order", "status": "error"}'
            "]}",
        },
    ]
    assert run_l2a.transcript_own_actions(transcript) == 2


def test_cli_refuses_before_freeze_and_writes_no_artifacts():
    proc = subprocess.run(
        [sys.executable, "scripts/run_l2a.py"], cwd=ROOT, text=True, capture_output=True
    )
    assert proc.returncode == 2
    assert "docs/PREREG-L2.md" in proc.stderr
    assert "owner paid-budget authorization is blank" in proc.stderr
    assert "dated price provenance are blank" in proc.stderr
    assert not (ROOT / "artifacts" / "episodes" / "l2a").exists()
    assert not (ROOT / "artifacts" / "l2" / "confirm.json").exists()
