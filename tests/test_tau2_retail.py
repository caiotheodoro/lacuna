from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import tau2_design  # noqa: E402

FIXTURE_DIR = ROOT / "tests" / "fixtures" / "tau2"


def test_canonical_sha256_is_key_order_invariant_and_compact():
    one = {"b": [1, {"z": 2, "a": 3}], "a": "x"}
    two = {"a": "x", "b": [1, {"a": 3, "z": 2}]}
    assert tau2_design.canonical_bytes(one) == tau2_design.canonical_bytes(two)
    assert tau2_design.canonical_sha256(one) == tau2_design.canonical_sha256(two)
    assert b" " not in tau2_design.canonical_bytes(one)


def test_canonical_sha256_distinguishes_values():
    assert tau2_design.canonical_sha256({"x": 1}) != tau2_design.canonical_sha256({"x": 2})


def test_provenance_schema_is_committed_and_names_required_files():
    schema = json.loads((FIXTURE_DIR / "provenance.schema.json").read_text())
    assert set(schema["required"]) == {
        "upstream_url",
        "release",
        "commit",
        "license_sha256",
        "files",
        "fetched_at",
        "fetched_by",
    }
    assert set(schema["properties"]["files"]["required"]) == {
        "db.json",
        "tasks.json",
        "policy.md",
        "LICENSE",
    }


def test_no_upstream_data_or_gold_replay_is_present_in_wave1():
    assert not (FIXTURE_DIR / "gold_replay.json").exists()
    assert not (ROOT / "src" / "lacuna" / "envs" / "tau2_retail").exists()


def test_tau2_design_refuses_cleanly_when_inputs_are_absent():
    proc = subprocess.run(
        [sys.executable, "scripts/tau2_design.py", "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "input missing" in proc.stderr
    assert "no τ² measurement artifact was written" in proc.stderr
    assert not (ROOT / "artifacts" / "tau2" / "design.json").exists()


def test_partial_environment_is_not_registered():
    registry = (ROOT / "src" / "lacuna" / "envs" / "registry.py").read_text()
    assert "TAU2_RETAIL" not in registry
