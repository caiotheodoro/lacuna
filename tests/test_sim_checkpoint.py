"""The resumable sweep (`coverage.sweep_checkpointed`, `make sim-resume`) is the plain
sweep: the same result whether it runs once, in parallel, or is killed and started again,
and it never resumes a checkpoint another sweep wrote."""

from __future__ import annotations

import json

import numpy as np
import pytest

from lacuna import coverage
from lacuna.sim import SCENARIOS

# One scenario with three witnesses and the one with four, so both witness sets run.
NAMES = ["l0_independent", "l0_auditor_copies_trace"]
REPS, SEED = 2, 11


@pytest.fixture(scope="module")
def plain() -> dict:
    return coverage.sweep(NAMES, REPS, SEED)


def test_a_replicate_from_a_stream_state_is_the_one_the_plain_sweep_draws():
    s = SCENARIOS["l0_heterogeneous"]
    rng = np.random.default_rng([SEED, 0])
    tables = [s.sample(rng) for _ in range(4)]
    for state, table in zip(coverage.stream_states(s, 0, 4, SEED), tables, strict=True):
        again = np.random.default_rng()
        again.bit_generator.state = state
        assert (s.sample(again) == table).all()


def test_checkpointed_equals_plain_serial_and_parallel(tmp_path, plain):
    one, t1 = coverage.sweep_checkpointed(NAMES, REPS, SEED, tmp_path / "a.jsonl", jobs=1)
    two, t2 = coverage.sweep_checkpointed(NAMES, REPS, SEED, tmp_path / "b.jsonl", jobs=2)
    assert one == plain and two == plain
    assert json.dumps(one, sort_keys=True) == json.dumps(plain, sort_keys=True)
    for t in (t1, t2):
        assert (t["resumed_from_checkpoint"], t["computed_this_session"]) == (0, len(NAMES) * REPS)


def test_a_killed_run_resumes_and_runs_only_what_is_missing(tmp_path, plain, monkeypatch):
    ck = tmp_path / "c.jsonl"
    coverage.sweep_checkpointed(NAMES, REPS, SEED, ck)
    lines = ck.read_text().splitlines(keepends=True)
    # The header, the session's line, then one line per replicate.
    assert len(lines) == 2 + len(NAMES) * REPS
    # Killed after two replicates, in the middle of writing the third.
    ck.write_text("".join(lines[:4]) + lines[4][:25])

    ran = []
    real = coverage.replicate
    monkeypatch.setattr(coverage, "replicate", lambda n, st: ran.append(n) or real(n, st))
    result, timing = coverage.sweep_checkpointed(NAMES, REPS, SEED, ck)
    assert result == plain
    assert (timing["resumed_from_checkpoint"], timing["computed_this_session"]) == (2, 2)
    assert len(ran) == 2
    assert len(ck.read_text().splitlines()) == 3 + len(NAMES) * REPS
    assert [s["replicates"] for s in timing["sessions"]] == [2, 2]

    # Complete: a further run computes nothing and gives the same result.
    ran.clear()
    result, timing = coverage.sweep_checkpointed(NAMES, REPS, SEED, ck)
    assert result == plain and not ran and timing["computed_this_session"] == 0
    assert len(timing["sessions"]) == 2


def test_a_checkpoint_of_another_sweep_is_refused(tmp_path, monkeypatch):
    ck = tmp_path / "d.jsonl"
    coverage.sweep_checkpointed(["l0_independent"], 1, SEED, ck)
    before = ck.read_bytes()
    for names, reps, seed in (
        (["l0_independent"], 2, SEED),
        (["l0_independent"], 1, SEED + 1),
        (["l0_siloed"], 1, SEED),
    ):
        with pytest.raises(ValueError, match="another sweep"):
            coverage.sweep_checkpointed(names, reps, seed, ck)
    # Rows computed by other code are not mixed with this code's.
    monkeypatch.setattr(coverage, "source_fingerprint", lambda: "other")
    with pytest.raises(ValueError, match="another sweep"):
        coverage.sweep_checkpointed(["l0_independent"], 1, SEED, ck)
    assert ck.read_bytes() == before


def test_unbounded_and_nonfinite_estimates_survive_the_checkpoint(tmp_path):
    # l0_siloed is where intervals are unbounded: inf has to come back as inf.
    plain = coverage.sweep(["l0_siloed"], 2, SEED)
    again, _ = coverage.sweep_checkpointed(["l0_siloed"], 2, SEED, tmp_path / "e.jsonl")
    assert again == plain
    assert any(
        m["unbounded_rate"] > 0 for m in plain["scenarios"]["l0_siloed"]["estimators"].values()
    )
