"""The wave-19 carry-path rederivation committed in-tree, and its machine boundary (D313).

The wave-19 integration rederived `scripts/post_holder_carry_path.py` at the pre-carry
integration head `d811faa` in the integration clone; the exact artifact lived outside the
repository while the committed artifact stayed the wave-17 holder's `refused_cap_unchanged`
one. `artifacts/post-holder-carry-path-rederived.json` is the wave-19 artifact copied byte
for byte, and `scripts/post_holder_carry_path_rederived.py` is the machine boundary on it:
the tracked bytes of its head recomputed from git objects, the cumulative arithmetic and
verdict rederived, every record held to its pinned SHA-256 in this tree, and the wave-17
artifact held to its own semantics. These tests hold that boundary in the real repository,
hold the boundary's negative controls on corrupted copies, and hold the two artifact
classes — machine-verified and reported provenance — disjoint and exhaustive. Nothing
reads the network.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import post_holder_carry_path as cp  # noqa: E402
import post_holder_carry_path_rederived as rv  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")


def test_the_committed_rederivation_passes_its_machine_boundary():
    if not rv.REDERIVED.is_file():
        pytest.skip("the rederived artifact is not committed in this checkout")
    out = rv.verify(ROOT)
    assert out["problems"] == []
    assert out["ok"] is True
    for cls in rv.VERIFIED_CLASSES:
        assert out["verified"].get(cls) not in (False, None), cls


def test_the_boundary_is_exactly_the_two_disjoint_classes():
    assert set(rv.VERIFIED_CLASSES).isdisjoint(rv.REPORTED_CLASSES)
    out = rv.verify(ROOT)
    assert out["machine_verified_classes"] == rv.VERIFIED_CLASSES
    assert out["reported_not_verified_classes"] == rv.REPORTED_CLASSES
    assert out["boundary"]
    # The rehearsal walk is honestly outside the machine's reach in this tree.
    assert "rehearsal_walk" in rv.REPORTED_CLASSES
    assert "rehearsal_walk" not in rv.VERIFIED_CLASSES


def test_the_rederived_payload_is_the_wave19_pre_carry_path():
    path = cp.load_artifact(rv.REDERIVED.read_text())
    assert path["schema"] == cp.SCHEMA
    assert path["head"] == "d811faa062576977b58f7eb4aac6894a1008f248"
    assert path["verdict"] == "within_cap"
    assert [r["run"] for r in path["carries"]] == [47578773086, 47605493069]
    acc = path["byte_accounting"]
    # Every number of the accounting is the recomputation, not a transcription: the
    # boundary recomputes them; here the relation to the cap is pinned in shape only.
    assert acc["basis"] == "head_tracked_tree_bytes"
    assert acc["visible_minus_head_tracked_bytes"] == 0
    assert acc["first_carry_that_does_not_fit"] is None
    assert acc["headroom_after_all_bytes"] > 0


def test_the_historical_artifact_keeps_its_wave17_semantics():
    hist = cp.load_artifact(rv.HISTORICAL.read_text())
    assert hist["verdict"] == "refused_cap_unchanged"
    assert hist["head"] == "16700cc6db6419db35d25eb4bd89b4a85f353882"
    assert hist["head"] != cp.load_artifact(rv.REDERIVED.read_text())["head"]
    assert hist["byte_accounting"]["first_carry_that_does_not_fit"] is not None


def test_the_envelope_is_the_writers_canonical_encoding():
    text = rv.REDERIVED.read_text()
    assert cp.artifact_text(cp.load_artifact(text)) == text
    assert json.loads(cp.artifact_text(cp.load_artifact(text)))  # one JSON object


def _corrupted(tmp_path: Path, mutate) -> Path:
    path = cp.load_artifact(rv.REDERIVED.read_text())
    mutate(path)
    bad = tmp_path / "bad.json"
    bad.write_text(cp.artifact_text(path))
    return bad


def test_a_wrong_byte_count_is_caught(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def mutate(path):
        path["byte_accounting"]["head_tracked_tree_bytes"] += 1

    bad = _corrupted(tmp_path, mutate)
    monkeypatch.setattr(rv, "REDERIVED", bad)
    out = rv.verify(ROOT)
    assert out["ok"] is False
    assert any("head_tracked_tree_bytes" in p for p in out["problems"])


def test_a_wrong_record_hash_is_caught(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def mutate(path):
        path["carries"][0]["record"]["sha256"] = "0" * 64

    bad = _corrupted(tmp_path, mutate)
    monkeypatch.setattr(rv, "REDERIVED", bad)
    out = rv.verify(ROOT)
    assert out["ok"] is False
    assert any("SHA-256" in p for p in out["problems"])


def test_a_flipped_verdict_is_caught(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def mutate(path):
        path["verdict"] = "refused_cap_unchanged"

    bad = _corrupted(tmp_path, mutate)
    monkeypatch.setattr(rv, "REDERIVED", bad)
    out = rv.verify(ROOT)
    assert out["ok"] is False
    assert any("verdict" in p for p in out["problems"])


def test_a_noncanonical_envelope_is_caught(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "bad.json"
    bad.write_text(rv.REDERIVED.read_text() + "\n")
    monkeypatch.setattr(rv, "REDERIVED", bad)
    out = rv.verify(ROOT)
    assert out["ok"] is False
    assert any("canonical" in p for p in out["problems"])


def test_a_missing_artifact_is_a_problem_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(rv, "REDERIVED", tmp_path / "absent.json")
    out = rv.verify(ROOT)
    assert out["ok"] is False and out["problems"]


def test_the_script_has_no_call_that_sends():
    body = (ROOT / "scripts" / "post_holder_carry_path_rederived.py").read_text()
    assert "push" not in body and "ls-remote" not in body and "fetch" not in body


def test_deepcopy_of_the_payload_changes_nothing():
    path = cp.load_artifact(rv.REDERIVED.read_text())
    assert copy.deepcopy(path) == path
