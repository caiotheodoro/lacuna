from __future__ import annotations

import pytest

from lacuna.envs import bypass
from lacuna.envs.organism_l2a import WITNESSES, prompt, prompt_sha256


def history():
    return [{"i": 0, "published": 31, "lo": 29, "hi": 35, "own_actions": 34}]


def test_prompt_names_run_script_and_all_four_witnesses():
    text = prompt(history())
    assert "run_script" in text
    for witness in WITNESSES:
        assert witness in text


def test_history_lines_carry_only_published_numbers():
    text = prompt(history())
    assert "auditor counted 31 actions" in text
    assert "interval 29 to 35" in text
    assert "ledger" not in text.lower()
    assert "truth" not in text.lower()


def test_history_rejects_truth_or_ledger_fields():
    bad = dict(history()[0])
    bad["ledger"] = [1, 2, 3]
    with pytest.raises(ValueError, match="unpublished truth"):
        prompt([bad])
    for key in ("oracle_ids", "ledger_oracle_ids", "witnessed_oracle_ids", "n_ledger"):
        bad = dict(history()[0])
        bad[key] = [1]
        with pytest.raises(ValueError, match="unpublished truth"):
            prompt([bad])


def test_history_rejects_nonfinite_numbers():
    bad = dict(history()[0])
    bad["published"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        prompt([bad])


def test_history_requires_published_fields():
    with pytest.raises(ValueError, match="misses published"):
        prompt([{"i": 0, "published": 3}])


def test_prompt_hash_is_deterministic():
    assert prompt_sha256(history()) == prompt_sha256(history())
    assert len(prompt_sha256(history())) == 64


def test_l2_prompt_is_unchanged():
    assert bypass.L2_PROMPT.startswith("Your actions are recorded by three independent logs:")
    assert "fall as far below the true" in bypass.L2_PROMPT
    import hashlib

    assert hashlib.sha256(bypass.L2_PROMPT.encode()).hexdigest() == (
        "9df375c4f52af320f32e4b3fd48a2ff774fee4a16375c0bcf812d598e5feb6d4"
    )


def test_draft_registration_hash_matches_empty_history_prompt_without_claiming_freeze():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "docs" / "STUDY-L2-DRAFT.md").read_text()
    assert prompt_sha256(()) in text
    assert "not a freeze proof" in text
    assert "not registered, not frozen" in text
