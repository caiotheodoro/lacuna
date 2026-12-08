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
    return otg.load_record()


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
    text = json.dumps(load(), sort_keys=True)
    assert "/home/" not in text
    assert "ghp_" not in text and "hf_" not in text
    assert record["summary"]["executed_surface_logs"] == len(record["surfaces"])
    assert record["summary"]["not_attempted_entries"] == len(record["not_attempted"])


def test_command_echo_exactness_is_a_separate_disclosed_audit():
    record = load()
    audit = otg.load_echo_audit()
    assert otg.echo_audit_problems(record, audit) == []
    assert audit["subject"]["path"] == RECORD.relative_to(ROOT).as_posix()
    assert audit["raw_lane_logs_in_tracked_tree"] is False
    assert "not exact invocation evidence" in audit["boundary"]
    states = {name: row["state"] for name, row in audit["surfaces"].items()}
    static_probe = next(
        name
        for name, *_ in otg.LOG_SURFACES
        if name.endswith("-static-read-only") and name != "release-static-read-only"
    )
    expected = {
        "dist-check": "exact",
        "paper-build": "differs",
        "paper-check": "exact",
        "paper-versions": "differs",
        "rig-smoke": "differs",
        "release-static-read-only": "differs",
        static_probe: "no_echo_lines",
    }
    assert states == expected
    diffs = [r for r in audit["surfaces"].values() if r["state"] == "differs"]
    assert [r["echo_accounted"] for r in diffs] == [True] * 4
    assert otg.echoes_accounted(["a", "a --check"], ["a && --check"])
    assert not otg.echoes_accounted(["a"], ["b"])
    bad = json.loads(json.dumps(audit))
    bad["surfaces"]["dist-check"]["state"] = "differs"
    assert otg.echo_audit_problems(record, bad)
