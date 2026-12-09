from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import frontier_cost  # noqa: E402
import lock_normalize  # noqa: E402


def test_lock_normalization_replaces_only_root_version():
    text = (ROOT / "uv.lock").read_text()
    normalized = lock_normalize.normalise_lock(text)
    assert 'name = "lacuna-mse"\nversion = "*"' in normalized
    assert (
        lock_normalize.normalised_lock_digest(text)
        == hashlib.sha256(normalized.encode()).hexdigest()
    )
    fixture = json.loads((ROOT / "tests" / "fixtures" / "registered-lock.json").read_text())
    assert fixture["normalised"] == lock_normalize.normalised_lock_digest(text)
    assert "prototype" in fixture["status"]


def test_lock_normalization_fails_without_exactly_one_root_version():
    try:
        lock_normalize.normalise_lock('name = "lacuna-mse"\nversion = "1"')
    except ValueError as e:
        assert "exactly one" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_frontier_cost_uses_committed_token_counts():
    tokens = frontier_cost.committed_tokens()
    assert tokens == {"input": 2420828, "output": 283390, "calls": 242}
    assert (
        frontier_cost.cost(tokens, 10.0, 20.0) == 2420828 * 10 / 1_000_000 + 283390 * 20 / 1_000_000
    )


def test_frontier_cost_cli_marks_price_provenance_explicit():
    proc = subprocess.run(
        [sys.executable, "scripts/frontier_cost.py", "--usd-per-m-in", "1", "--usd-per-m-out", "2"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0
    value = json.loads(proc.stdout)
    assert value["price_provenance"] == "command line; no live page read"
    assert value["tokens"]["input"] == 2420828
