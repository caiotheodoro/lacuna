"""Custody checks for the noncanonical SIM500 byte-nonreproduction records.

These tests read committed evidence only. They do not rerun the simulator or compare a
new output with the canonical artifact.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
COMPARISON = FIXTURES / "sim500_byte_nonreproduction_comparison.json"
DIFFERING = FIXTURES / "sim500_byte_nonreproduction_differing_cells.json"

COMPARISON_SHA256 = "27e1b2dc342a4361e5da960911449079193d33a852769b29942708567590c98c"
DIFFERING_SHA256 = "99241635693a2bb5f70b87d0c01e7bad153d65e0c661983767c52773730b0a17"
CANONICAL_SHA256 = "17f94c74ab86d444b9ad6b8a128d3ccdf52de79c0466272448ad62b8ec83cc02"
REGENERATED_SHA256 = "b1cb8d22f44c95b5cab12a95109d1ced5ac1a7041a449b4bc2aaaeeca15961e8"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_two_custody_records_are_byte_exact_and_machine_local_path_free():
    assert _sha256(COMPARISON) == COMPARISON_SHA256
    assert COMPARISON.stat().st_size == 1177
    assert _sha256(DIFFERING) == DIFFERING_SHA256
    assert DIFFERING.stat().st_size == 2344
    for path in (COMPARISON, DIFFERING):
        text = path.read_text()
        assert "/home/" not in text and "/Users/" not in text


def test_the_comparison_record_is_the_accepted_negative_byte_result_only():
    record = json.loads(COMPARISON.read_text())
    assert record["classification"] == "ARTIFACT_BYTE_NONREPRODUCTION"
    assert record["artifact_byte_nonreproduction"] is True
    assert record["byte_comparison_performed"] is True
    assert record["byte_reproduced"] is False
    assert record["canonical_ref"] == "a2b4e8697e1327d4cdeb88400df72e8471385b34"
    assert record["measurement_exit_status"] == 0
    assert record["timed_out"] is False
    assert record["canonical_comparator"]["sha256"] == CANONICAL_SHA256
    assert record["canonical_comparator"]["bytes"] == 25208
    assert record["regenerated_output_sha256"] == REGENERATED_SHA256
    assert record["regenerated_output_bytes"] == 25207
    assert record["differing_cell_count"] == 10


def test_the_differing_cells_record_is_internally_consistent_and_cell_level():
    record = json.loads(DIFFERING.read_text())
    mismatches = record["value_mismatches"]
    assert record["differing_cell_count"] == 10
    assert len(mismatches) == 10
    assert record["missing_in_regenerated"] == []
    assert record["extra_in_regenerated"] == []
    assert record["type_mismatches"] == []
    assert len({row["path"] for row in mismatches}) == 10
    assert max(row["absolute_difference"] for row in mismatches) == pytest.approx(
        4.7000000000000455
    )


def test_the_canonical_artifact_still_matches_the_record_and_regenerated_output_is_absent():
    artifact = ROOT / "artifacts" / "sim_coverage.json"
    assert _sha256(artifact) == CANONICAL_SHA256
    assert artifact.stat().st_size == 25208
    assert CANONICAL_SHA256 != REGENERATED_SHA256
    assert not (FIXTURES / "sim_coverage.regen.json").exists()
    assert not (ROOT / "artifacts" / "sim_coverage.regen.json").exists()
