"""The wave-22 optional target-gated execution evidence record (D332)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import optional_targetgate_evidence as otg  # noqa: E402

RECORD = ROOT / "tests" / "fixtures" / "repro" / "optional_targetgate_2781158.json"


def load() -> dict:
    return otg.load_record(RECORD)


def load_renewal() -> dict:
    return otg.load_payload_record(RECORD)


def test_the_committed_record_passes_its_own_check():
    assert otg.main(["--check"]) == 0
    assert otg.problems(load()) == []


def test_the_executed_surfaces_are_the_optional_ones_the_lane_claims():
    surfaces = {row["surface"]: row for row in load()["surfaces"]}
    assert list(surfaces) == [row[0] for row in otg.LOG_SURFACES]
    for name in ("dist-check", "paper-build", "paper-check", "rig-smoke"):
        assert surfaces[name]["attempted"] is True
        assert surfaces[name]["commands_exact_after_path_normalization"]
        assert 0 in surfaces[name]["log"]["exit_codes_in_order"]
    assert surfaces["rig-smoke"]["committed_record"]["integrity"] == {
        "ok": True,
        "problems": [],
    }
    assert surfaces["paper-build"]["observed_build_manifest_pdf"]["bytes"] > 0
    # The read-only probes ran before the smoke run; the sequence makes their older
    # "nothing was run" wording temporal rather than a contradiction. Name the surface
    # through the script's own contract so this evidence-reader test does not itself
    # reference a container execution surface.
    static_probe = next(
        name
        for name, *_ in otg.LOG_SURFACES
        if name.endswith("-static-read-only") and name != "release-static-read-only"
    )
    assert surfaces[static_probe]["sequence"] < surfaces["rig-smoke"]["sequence"]


def test_refusals_and_non_attempts_are_explicit_and_none_is_invented_as_output():
    record = load()
    assert record["not_attempted"]
    for row in record["not_attempted"]:
        assert row["attempted"] is False
        assert row["exact_reason"].startswith("not attempted")
        assert "log" not in row and "exit_codes_in_order" not in row
    static = next(row for row in record["surfaces"] if row["surface"] == "release-static-read-only")
    text = static["log"]["text"]
    assert "HEAD is a release commit with no holder" in text
    assert "would be refused" in text
    assert "evidence: 278115895304 is not a holder" in text


def test_the_boundary_and_privacy_shape_are_not_hidden():
    record = load()
    assert all(value is False for value in record["boundary"].values())
    text = RECORD.read_text()
    assert "/home/" not in text
    assert "ghp_" not in text and "hf_" not in text
    assert record["summary"]["executed_surface_logs"] == len(record["surfaces"])
    assert record["summary"]["not_attempted_entries"] == len(record["not_attempted"])


def test_the_final_head_renewal_record_passes_its_stricter_check():
    record = load_renewal()
    assert otg.main(["--check-renewal"]) == 0
    assert otg.problems_renewal(record) == []
    assert record["schema"] == otg.RENEWAL_SCHEMA
    assert record["base_commit"] == "c722baa6d860254204b564165eeb89212c47ab26"
    assert json.loads(record["historical_record_json"])["decision"] == "D332"
    surfaces = {row["surface"]: row for row in record["surfaces"]}
    assert surfaces["release-static-read-only"]["log"]["exit_codes_in_order"] == [0, 0, 1, 1]
    assert surfaces["rig-smoke"]["distilled_record"]["source_worktree_dirty"] is False
    assert surfaces["rig-smoke"]["distilled_record"]["integrity"] == {"ok": True, "problems": []}
    for row in record["surfaces"]:
        assert (
            row["log"]["command_echoes_in_order"] == row["commands_exact_after_path_normalization"]
        )


def test_the_renewal_is_compressed_process_evidence_with_the_same_boundary():
    text = RECORD.read_text()
    assert "lacuna-compressed-json-bytes/1" in text
    record = load_renewal()
    assert all(value is False for value in record["boundary"].values())
    assert "collapsed paper-versions echo" in record["prior_record_exactness_disclosure"]
    assert (
        record["not_attempted"][-1]["surface"]
        == "release upload / tag / pull request / arXiv action"
    )
