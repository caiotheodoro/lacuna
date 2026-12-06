"""The owner-readable tree-cap governance packet decides nothing.

The packet joins the owner-decision status with the tree-cap owner package. These tests
hold its generated surfaces, the absence of any adoption or choice, the live-only byte
rule and the enforcement exits. They do not review or choose for the owner.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "owner_treecap_governance", ROOT / "scripts" / "owner_treecap_governance.py"
)
otg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(otg)


@pytest.fixture(scope="module")
def parts() -> dict:
    return otg.build(ROOT)


@pytest.fixture(scope="module")
def record(parts: dict) -> dict:
    return parts["record"]


def test_the_record_and_page_are_what_this_tree_gives(parts):
    assert (ROOT / otg.RECORD).read_text() == parts["record_text"], "make owner-treecap-governance"
    assert (ROOT / otg.PAGE).read_text() == parts["page_text"], "make owner-treecap-governance"


def test_owner_review_is_absent_and_forty_four_legacy_packets_remain_open(record):
    owner = record["owner"]
    assert owner["packet_count"] == 44
    assert owner["open_count"] == 44 and owner["closed_count"] == 0
    assert owner["none_adopted"] is True
    assert owner["owner_review"]["status"] == "all_packet_entries_explicitly_owner_unread"
    assert record["adopted"] is None and record["decided_by"] is None
    assert record["chosen"] is None


def test_the_committed_packet_keeps_volatile_byte_arithmetic_live(record):
    rule = record["treecap"]["byte_rule"]
    assert rule["limit_bytes"] == 64_000_000
    assert rule["owed_growth_bytes"] == 0
    assert rule["live_measurement_command"] == "make tree-cap-integration-check"
    assert rule["live_enforcement_command"] == "make owner-treecap-governance-enforce"
    assert rule["live_fields_not_in_this_committed_packet"] == [
        "tree_bytes",
        "headroom_bytes",
        "headroom_after_growth_bytes",
        "overflow_bytes",
        "verdict",
    ]
    assert "self-referential" in rule["why_live_only"]
    text = (ROOT / otg.PAGE).read_text()
    assert "not transcribed here" in text
    assert "tracked tree |" not in text


def test_static_carries_are_not_priced_twice(record):
    carries = record["treecap"]["static_carries"]
    assert carries["carry_incremental_bytes"] == 0
    assert carries["carry_records_not_in_tree"] == 0
    assert all(row["status"] == "already_in_tree" for row in carries["carries"])
    assert all(row["incremental_bytes"] == 0 for row in carries["carries"])


def test_the_packet_is_neutral_and_the_script_has_no_adoption_path(record):
    text = (ROOT / otg.PAGE).read_text()
    assert "**Nothing here is decided, ranked, recommended, adopted, applied or signed.**" in text
    assert "not an order of worth" in text
    source = (ROOT / "scripts" / "owner_treecap_governance.py").read_text()
    flags = sorted(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', source))
    assert flags == ["--check", "--enforce"]
    assert not {"--adopt", "--apply", "--sign"} & set(flags)
    assert record["enforcement"]["decides_nothing"] is True
    assert record["enforcement"]["owner_alone_decides"] is True


def test_the_enforcement_report_is_green_here_without_deciding():
    report = otg.enforce_report(ROOT)
    assert report["verdict"] == "enforced_undecided_within_cap"
    assert report["exit_code"] == 0
    assert report["problems"] == []
    assert report["legacy_packet_count"] == 44
    assert report["treecap_verdict"] == "within_cap_after_growth"
    assert report["tree_bytes"] == sum(r["bytes"] for r in otg.ts.rows(ROOT))
    assert report["headroom_bytes"] == 64_000_000 - report["tree_bytes"]
    assert report["chosen"] is None and report["adopted"] is None
    assert report["decides_nothing"] is True


def _fake_parts():
    return [], {
        "record": {
            "adopted": None,
            "decided_by": None,
            "chosen": None,
        },
        "base_plan": {},
    }


def test_enforcement_refuses_a_closed_packet_while_no_adoption_mechanism_exists(monkeypatch):
    status = {
        "packets": [{"id": "D241.1", "open": False}],
        "none_adopted": False,
        "owner_review": {"status": "all_packet_entries_explicitly_owner_unread"},
    }
    monkeypatch.setattr(otg, "check", lambda root=ROOT: _fake_parts())
    monkeypatch.setattr(otg.odp, "status_record", lambda root=ROOT: status)
    monkeypatch.setattr(
        otg,
        "cap_gate_from_plan",
        lambda plan: {
            "verdict": "within_cap_after_growth",
            "tree_bytes": 10,
            "headroom_bytes": 20,
            "owed_growth_bytes": 0,
        },
    )
    report = otg.enforce_report(ROOT)
    assert report["verdict"] == "governance_refusal"
    assert report["exit_code"] == 2
    assert any("no adoption mechanism exists" in p for p in report["problems"])


def test_enforcement_preserves_the_treecap_refusal(monkeypatch):
    status = {
        "packets": [{"id": "D241.1", "open": True}],
        "none_adopted": True,
        "owner_review": {"status": "all_packet_entries_explicitly_owner_unread"},
    }
    monkeypatch.setattr(otg, "check", lambda root=ROOT: _fake_parts())
    monkeypatch.setattr(otg.odp, "status_record", lambda root=ROOT: status)
    monkeypatch.setattr(
        otg,
        "cap_gate_from_plan",
        lambda plan: {
            "verdict": "refused_cap_unchanged",
            "tree_bytes": 10,
            "headroom_bytes": 1,
            "owed_growth_bytes": 2,
        },
    )
    report = otg.enforce_report(ROOT)
    assert report["verdict"] == "refused_cap_unchanged"
    assert report["exit_code"] == 3
    assert report["adopted"] is None and report["chosen"] is None


def test_the_makefile_exposes_the_packet_and_enforcement_targets():
    make = (ROOT / "Makefile").read_text()
    for target in (
        "owner-treecap-governance",
        "owner-treecap-governance-check",
        "owner-treecap-governance-enforce",
    ):
        assert re.search(rf"(?m)^{target}: ## ", make), target
        assert re.search(rf"(?m)^\.PHONY:.*\b{target}\b", make), target
