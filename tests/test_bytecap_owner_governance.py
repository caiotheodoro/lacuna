"""The finalized byte-cap owner governance packet (D329): neutral, exact, current."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bytecap_owner_governance as gov  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="module")
def packet():
    return gov.governance_packet(ROOT)


def test_the_governance_packet_decides_and_applies_nothing(packet):
    assert packet["schema"] == "lacuna-bytecap-owner-governance/1"
    assert packet["chosen"] is None
    assert packet["applied"] is False
    for opt in packet["options"].values():
        assert opt["chosen"] is False
    assert gov.check(packet) == []


def test_compression_is_priced_only_and_compression_precedes_removal(packet):
    comp = packet["options"]["exact_byte_compression"]
    assert comp["status"] == "priced_only_no_apply_machinery"
    assert comp["apply_machinery_exists"] is False
    assert comp["preconditions_unmet_today"], "unmet preconditions must stay visible"
    joined = " ".join(packet["cross_option_dependency_order"])
    assert "compression-before-removal" in joined
    assert "frozen-and-sealed-never" in joined


def test_every_family_carries_consequences_rollback_and_dependency_order(packet):
    for name, opt in packet["options"].items():
        assert opt["exact_consequences"], name
        assert opt["rollback"]["pre_commit"], name
        assert opt["rollback"]["post_commit"], name
        assert opt["dependency_order"], name
    cap = packet["options"]["cap_move"]
    assert all(
        not r["files_removed"] and not r["content_bytes_removed"] for r in cap["limit_options"]
    )


def test_frozen_and_scientific_exclusions_are_enforced_in_the_pricing(packet):
    excl = packet["frozen_scientific_exclusions"]
    assert excl["frozen_pinned_files"] >= 1
    assert excl["sealed_study5_prefix"] == "artifacts/study5/"
    assert any(
        "artifacts/study5/" in x for x in packet["options"]["exact_byte_compression"]["exclusions"]
    )
    for fam in ("removal_with_tombstones", "external_substitution_with_expiry"):
        for row in packet["options"][fam]["candidates"]:
            assert row["apply_refused"] == bool(row["frozen_intersection"])


def test_expiry_costs_bytes_and_never_counts_as_in_tree_evidence(packet):
    ext = packet["options"]["external_substitution_with_expiry"]
    assert any("never counts as in-tree evidence" in x for x in ext["exact_consequences"])
    for row in ext["candidates"]:
        assert row["net_bytes_freed_with_expiry"] < row["net_bytes_freed_without_expiry"]


def test_the_owner_page_is_the_current_generated_page(packet):
    page_text = gov.PAGE.read_text()
    assert page_text == gov.page(), (
        "docs/BYTECAP-OWNER-GOVERNANCE.md is stale; run scripts/bytecap_owner_governance.py --doc"
    )
    # The page carries no volatile byte figure: the current exact headroom and tree
    # size are printed on demand, never transcribed into the generated owner page.
    for key in ("headroom_bytes", "tree_bytes"):
        figure = str(packet["state"][key])
        if len(figure) >= 5:
            assert figure not in page_text
