"""The scratch preparation of the exact out-of-tree repro-fresh run (D285)."""

# ruff: noqa: F811
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_out_of_tree as oot  # noqa: E402
from test_evidence_completeness import order, repo  # noqa: E402, F401

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")


def test_prepare_writes_exact_commands_layout_budget_and_no_heavy_artifact(order, tmp_path):
    outside = tmp_path / "exact"
    r = oot.prepare_exact(order["repo"], order["H2"], outside, env_bytes=0)
    assert r["refusals"] == [] and r["dry_run"] and not r["ran_reproduction"]
    assert r["decision"] == oot.EXACT_DECISION == "D285"
    written0 = json.loads((outside / "preflight.json").read_text())
    assert written0["decision"] == "D285"
    assert r["ref"] == order["H2"]
    run = r["commands"]["run"]
    assert order["H2"] in run and "--with-dataset" in run and "--lanes" in run
    assert str(outside / "report.json") in run and str(outside / "clones") in run
    receipt = " ".join(r["commands"]["receipt"])
    assert "exact-out-of-tree:repro-fresh" in receipt and "clone-dataset-exact" in receipt
    assert (outside / "commands.sh").is_file() and (outside / "preflight.json").is_file()
    assert not (outside / "report.json").exists() and not (outside / "receipt.json").exists()
    assert sorted(p.name for p in (outside / "clones").iterdir()) == []
    assert sorted(p.name for p in (outside / "logs").iterdir()) == []
    written = json.loads((outside / "preflight.json").read_text())
    assert written["commands"] == r["commands"] and written["budget"] == r["budget"]
    shell = (outside / "commands.sh").read_text()
    assert "resume=--resume" in shell and "git status --porcelain" in shell
    assert "receipt.json exists before the run" in shell
    b = r["budget"]
    assert b["lanes"] == 4
    assert (
        b["reserve_bytes"]
        == 4
        * (b["committed_tree_bytes_per_clone"] + b["git_object_payload_reserve_bytes_per_clone"])
        + b["small_artifact_reserve_bytes"]
    )
    assert b["small_artifact_files_budgeted"] == 20
    assert r["artifact_policy"]["in_the_git_tree"].startswith("nothing")
    assert "--resume" in r["exit_handling"]["3"]


def test_prepare_refuses_a_layout_inside_the_clone(order):
    inside = order["repo"] / "exact-outside"
    r = oot.prepare_exact(order["repo"], order["H2"], inside, env_bytes=0)
    assert any("inside the working copy" in why for why in r["refusals"])
    assert not inside.exists()


def test_prepare_refuses_a_nonempty_layout_and_deletes_nothing(order, tmp_path):
    outside = tmp_path / "exact"
    outside.mkdir()
    mine = outside / "mine"
    mine.write_text("keep me\n")
    r = oot.prepare_exact(order["repo"], order["H2"], outside, env_bytes=0)
    assert any("not empty" in why for why in r["refusals"])
    assert mine.read_text() == "keep me\n"
    assert not (outside / "commands.sh").exists()


def test_prepare_requires_the_current_final_holder(order):
    r = oot.prepare_exact(order["repo"], order["H1"], order["repo"].parent / "older", env_bytes=0)
    assert any("not the current final holder" in why for why in r["refusals"])


def test_the_decision_the_report_carries_is_the_final_entry_of_the_preparation():
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    assert "\n**D285. " in text
    start = text.index("\n**D285. ") + 1
    end = text.find("\n**D", start + 5)
    entry = text[start : end if end != -1 else len(text)]
    assert "exact repro-fresh path is prepared" in entry
    # The preparation provenance must not drift back to the lane's pre-integration
    # number, which is the evidence-growth policy entry, not this preparation.
    stale = "D" + "279"
    assert oot.EXACT_DECISION != stale


def test_the_user_facing_doc_names_the_final_preparation_entry():
    doc = (ROOT / "docs" / "EVIDENCE-OUT-OF-TREE.md").read_text()
    assert "prepared by D285" in doc
    stale = "prepared by " + "D" + "279"
    assert stale not in doc
