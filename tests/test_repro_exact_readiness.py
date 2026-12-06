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
    assert r["decision"] == "D285" and r["ref"] == order["H2"]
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
