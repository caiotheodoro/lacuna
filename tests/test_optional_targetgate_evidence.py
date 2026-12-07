"""The wave-22 optional target-gated execution evidence record (D335)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import optional_targetgate_evidence as otg  # noqa: E402

RECORD = ROOT / "tests" / "fixtures" / "repro" / "optional_targetgate_2781158.json"


def load() -> dict:
    return json.loads(RECORD.read_text())


def test_the_committed_record_passes_its_own_check():
    assert otg.main(["--check"]) == 0
    assert otg.problems(load()) == []


def test_the_executed_surfaces_are_the_optional_ones_the_lane_claims():
    surfaces = {row["surface"]: row for row in load()["surfaces"]}
    assert list(surfaces) == [row[0] for row in otg.LOG_SURFACES]
    for name in ("dist-check", "paper-build", "paper-check", "rig-smoke"):
        assert surfaces[name]["attempted"] is True
        assert "commands" not in surfaces[name]
        assert 0 in surfaces[name]["log"]["exit_codes_in_order"]
    assert surfaces["rig-smoke"]["committed_record"]["integrity"] == {
        "ok": True,
        "problems": [],
    }
    assert surfaces["paper-build"]["observed_build_manifest_pdf"]["bytes"] > 0
    assert load()["exactness"] == otg.EXACTNESS
    assert surfaces["dist-check"]["command_echo"] == "exact"
    assert surfaces["paper-build"]["command_echo"] == "bare-python"
    assert surfaces["paper-versions"]["command_echo"] == "collapsed"
    assert surfaces["docker-static-read-only"]["command_echo"] == "absent"
    assert surfaces["rig-smoke"]["command_echo"] == "inner-only"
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


def test_an_exactness_upgrade_or_duplicated_command_field_is_refused():
    bad = json.loads(json.dumps(load()))
    bad["surfaces"][3]["command_echo"] = "exact"
    bad["surfaces"][0]["commands"] = ["invented"]
    problems = otg.problems(bad)
    assert any("paper-versions" in row for row in problems)
    assert any("dist-check" in row for row in problems)
