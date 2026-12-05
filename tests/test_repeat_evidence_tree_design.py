"""The byte-budget rehearsal for repeated evidence (D274)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "repeat_evidence_tree_design", ROOT / "scripts" / "repeat_evidence_tree_design.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_the_committed_artifact_is_what_the_tree_gives():
    assert (ROOT / mod.ART).read_text() == mod.canon(mod.artifact())


def test_the_budget_arithmetic_and_the_no_hidden_deletion_invariants():
    found = json.loads((ROOT / mod.ART).read_text())
    assert found["schema"] == mod.SCHEMA and found["decision"] == "D274"
    tree = found["tree"]
    assert tree["tracked_bytes_as_designed"] == (
        tree["bytes_without_this_artifact"] + tree["this_artifact_bytes"]
    )
    assert tree["tracked_bytes_as_designed"] <= tree["limit_bytes"]
    assert tree["this_artifact_bytes"] == len((ROOT / mod.ART).read_bytes())
    for row in found["budgets"]:
        assert row["final_tree_bytes"] == (
            tree["tracked_bytes_as_designed"] + row["added_bytes"] - row["freed_bytes"]
        )
        assert row["fits_limit"] == (row["final_tree_bytes"] <= tree["limit_bytes"])
    design = found["design"]
    assert "no evidence file is expired or excluded" in design["not_adopted"]
    assert any("content-addressed" in x for x in design["required_invariants"])
    assert any("owner-adopted" in x for x in design["required_invariants"])
    assert found["compaction_rehearsed"]["applied_in_this_tree"] is True
    assert found["compaction_rehearsed"]["bytes_freed"] > 0
    expired = next(x for x in found["budgets"] if "expiry" in x["name"])["expired_reports"]
    assert all((ROOT / p).is_file() for p in expired["paths"]), "rehearsal deletes nothing"


def test_the_rehearsal_is_labelled_as_not_evidence_and_the_proxy_is_not_the_missing_attempt():
    found = json.loads((ROOT / mod.ART).read_text())
    assert found["kind"] == "byte-budget rehearsal, not evidence of a run"
    assert "not the missing first attempt" in found["proxy"]["use"]
    packet = next(x for x in found["budgets"] if x["name"].startswith("external payload refs"))
    assert packet["packet_bytes"] < found["proxy"]["plain_bytes"]
