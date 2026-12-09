"""Scratch preparation of the exact out-of-tree repro-fresh run (D285); continued in D295."""

# ruff: noqa: F811
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_out_of_tree as oot  # noqa: E402
from test_evidence_completeness import order, repo  # noqa: E402, F401

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")


def _run_shell(outside: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(outside / "commands.sh")], capture_output=True, text=True)


def _journal(outside: Path) -> list[dict]:
    return [json.loads(x) for x in (outside / "journal.jsonl").read_text().splitlines()]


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
    assert r["commands"]["execute"] == ["sh", str(outside / "commands.sh")]
    assert r["layout"]["journal"] == str(outside / "journal.jsonl")
    pkg = r["integration_package"]
    assert pkg["entrypoint"] == str(outside / "commands.sh")
    assert pkg["journal"]["schema"] == oot.EXACT_JOURNAL_SCHEMA
    assert "fixed machine words" in pkg["journal"]["detail"]
    assert pkg["resume_contract"]["stale_residue"].endswith("never evidence")
    assert "ended steps are not retried" in pkg["resume_contract"]["child_checks"]
    assert "non-empty clones or logs without a partial report" in pkg["refusal_conditions"]
    assert "journal.jsonl" in r["artifact_policy"]["always_keep"]
    shell = (outside / "commands.sh").read_text()
    subprocess.run(["sh", "-n", str(outside / "commands.sh")], check=True)
    assert "resume=--resume" in shell and "git status --porcelain" in shell
    assert "receipt.json exists before the run" in shell
    assert '"detail":"%s"' in shell and "jline resume.partial null" in shell
    assert "child-checks-same-commit-steps-lanes-and-clean-clones" in shell
    assert oot.EXACT_JOURNAL_SCHEMA in shell and 'jline "$name.exited"' in shell
    assert "phase repro " in shell and "phase receipt " in shell and "phase verify " in shell
    assert "trap 'jline shell.interrupted 130; exit 130' INT" in shell
    assert "jline refusal.report-exists 2" in shell and "jline package.verified null" in shell
    b = r["budget"]
    assert b["lanes"] == 4
    assert (
        b["reserve_bytes"]
        == 4
        * (b["committed_tree_bytes_per_clone"] + b["git_object_payload_reserve_bytes_per_clone"])
        + b["small_artifact_reserve_bytes"]
    )
    assert b["small_artifact_files_budgeted"] == 22
    assert r["artifact_policy"]["in_the_git_tree"].startswith("nothing")
    assert "--resume" in r["exit_handling"]["3"]


def test_shell_refusal_is_journaled_before_heavy_work(order, tmp_path):
    outside = tmp_path / "exact"
    r = oot.prepare_exact(order["repo"], order["H2"], outside, env_bytes=0)
    assert r["refusals"] == []
    (outside / "report.json").write_text("{}\n")
    done = _run_shell(outside)
    assert done.returncode == 2 and "report.json exists" in done.stderr
    rows = _journal(outside)
    assert [x["event"] for x in rows] == ["shell.started", "refusal.report-exists"]
    assert [x["exit"] for x in rows] == [None, 2]
    assert rows[1]["detail"] == "report-already-exists"
    assert {x["schema"] for x in rows} == {oot.EXACT_JOURNAL_SCHEMA}
    assert {x["commit"] for x in rows} == {order["H2"]}
    assert not (outside / "receipt.json").exists()
    assert sorted(p.name for p in (outside / "clones").iterdir()) == []


def test_shell_refuses_after_the_prepared_holder_is_no_longer_head(order, tmp_path):
    outside = tmp_path / "exact"
    assert oot.prepare_exact(order["repo"], order["H2"], outside, env_bytes=0)["refusals"] == []
    (order["repo"] / "moved").write_text("x\n")
    subprocess.run(["git", "-C", str(order["repo"]), "add", "moved"], check=True)
    subprocess.run(["git", "-C", str(order["repo"]), "commit", "-q", "-m", "moved"], check=True)
    done = _run_shell(outside)
    assert done.returncode == 2 and "HEAD moved" in done.stderr
    rows = _journal(outside)
    assert [x["event"] for x in rows] == ["shell.started", "refusal.not-current-holder"]
    assert rows[1]["detail"] == "head-moved-after-preparation"
    assert sorted(p.name for p in (outside / "clones").iterdir()) == []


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


def _w21_blocker() -> dict:
    import evidence_growth_policy as egp

    path = ROOT / "tests" / "fixtures" / "release" / "exact_reprofresh_blocker.json"
    text = path.read_text()
    assert not egp.compressed_findings(text, str(path))
    return json.loads(egp.decode_compressed(text, str(path)))


def test_blocker_and_wave24_renewal_are_refusals_and_never_evidence():
    body = _w21_blocker()
    r = body["renewals"][0]
    assert r["measured_commit"] == "44a0483bd3d96afe0ebeb309ac8c1a65e71ffbc0"
    assert not any(r["evidence_claims"].values())
    assert body["schema"] == "lacuna-exact-reprofresh-blocker/1"
    assert body["decision"] == "D324"
    assert body["measured_commit"] == "b56ba1dc36a76bb648afb9e2d5acbeb39bbb2e55"
    detail = "b56ba1dc36a7 is not the current final holder at HEAD"
    prep, run = body["preparation"], body["scoped_repro_run"]
    assert body["exact_blocker"]["kind"] == "current_final_holder_absent"
    assert body["exact_blocker"]["detail"] == detail and prep["refusals"] == [detail]
    assert prep["exit_code"] == 1 and prep["dry_run"] and not prep["ran_reproduction"]
    assert prep["outside_layout_entries_afterward"] == 0 and not prep["commands_sh_written"]
    assert run["exit_code"] == 2 and "HEAD is not a holder" in run["stdout"]
    assert run["ledger_absent_before_and_after"] and not run["refusals_file_created"]
    assert not any(body["evidence_claims"].values())
    assert body["interpretation"].startswith("a measured precondition refusal, not repro-fresh")
    rows = body["durable_worker_logs"]
    assert rows and all(x["path"].startswith(".git/w21-exact-reprofresh/") for x in rows)
    assert all(len(x["sha256"]) == 64 and x["sha256"].islower() for x in rows)


def test_wave26_renewal_is_a_measured_refusal_and_never_evidence():
    body = _w21_blocker()
    assert len(body["renewals"]) == 4
    r = body["renewals"][1]
    assert r["schema"] == "lacuna-exact-reprofresh-blocker-renewal/1" and r["wave"] == "w26"
    assert r["measured_commit"] == "eea302eff5d5e03198cf3dbce2fc64dd1811bedf"
    assert r["lane"] == "exactreprofresh-postholder-conditional"
    detail = "eea302eff5d5 is not the current final holder at HEAD"
    assert r["exact_blocker"]["kind"] == "current_final_holder_absent"
    assert r["exact_blocker"]["detail"] == detail and r["preparation"]["refusals"] == [detail]
    prep, run, scan = r["preparation"], r["scoped_repro_run"], r["out_of_tree_scan"]
    assert prep["exit_code"] == 1 and prep["dry_run"] and not prep["ran_reproduction"]
    assert prep["outside_layout_entries_afterward"] == 0 and not prep["commands_sh_written"]
    assert run["exit_code"] == 2 and not run["clone_started"]
    assert run["ledger_absent_before_and_after"] and not run["refusals_file_created"]
    assert run["stdout_equals_w21_holder_refusal"] is True
    assert scan["exit_code"] == 1 and scan["files"] == 0 and scan["refused"] == 0
    assert scan["claims"] == {
        "clone-dataset-exact": False,
        "exact-out-of-tree:repro-fresh": False,
        "no-impossible-record": True,
    }
    pos = r["position"]
    assert pos["head_is_holder"] is False and pos["status_exit_code"] == 1
    assert pos["plan_exit_code"] == 0 and pos["plan_arrow"] == "C, the last commit of work"
    assert pos["counting"] == {"dataset-profile": 0, "repro-fresh": 0}
    assert pos["missing"] == ["repro-fresh", "dataset-profile"]
    assert not any(r["evidence_claims"].values())
    assert r["interpretation"].startswith("a renewed measured precondition refusal")
    rows = r["durable_worker_logs"]
    assert rows and all(x["path"].startswith(".git/w26-exact-reprofresh/") for x in rows)
    assert all(len(x["sha256"]) == 64 and x["sha256"].islower() for x in rows)


def test_wave27_renewal_is_a_measured_refusal_and_never_evidence():
    body = _w21_blocker()
    assert len(body["renewals"]) == 4
    r = body["renewals"][2]
    assert r["schema"] == "lacuna-exact-reprofresh-blocker-renewal/1" and r["wave"] == "w27"
    assert r["measured_commit"] == "60595eb804421df30e65e070de9f3e912b98670b"
    assert r["lane"] == "exactreprofresh-postholder-conditional"
    detail = "60595eb80442 is not the current final holder at HEAD"
    assert r["exact_blocker"]["kind"] == "current_final_holder_absent"
    assert r["exact_blocker"]["detail"] == detail and r["preparation"]["refusals"] == [detail]
    prep, run, scan = r["preparation"], r["scoped_repro_run"], r["out_of_tree_scan"]
    assert prep["exit_code"] == 1 and prep["dry_run"] and not prep["ran_reproduction"]
    assert prep["outside_layout_entries_afterward"] == 0 and not prep["commands_sh_written"]
    assert run["exit_code"] == 2 and not run["clone_started"]
    assert run["ledger_absent_before_and_after"] and not run["refusals_file_created"]
    assert run["stdout_equals_w21_holder_refusal"] is True
    assert scan["exit_code"] == 1 and scan["files"] == 0 and scan["refused"] == 0
    assert scan["claims"] == {
        "clone-dataset-exact": False,
        "exact-out-of-tree:repro-fresh": False,
        "no-impossible-record": True,
    }
    pos = r["position"]
    assert pos["head_is_holder"] is False and pos["status_exit_code"] == 1
    assert pos["plan_exit_code"] == 0 and pos["plan_arrow"] == "C, the last commit of work"
    assert pos["counting"] == {"dataset-profile": 0, "repro-fresh": 0}
    assert pos["missing"] == ["repro-fresh", "dataset-profile"]
    assert not any(r["evidence_claims"].values())
    assert r["interpretation"].startswith("a renewed measured precondition refusal")
    assert "wave-26 integrated state" in r["interpretation"]
    rows = r["durable_worker_logs"]
    assert rows and all(x["path"].startswith(".git/w27-exact-reprofresh/") for x in rows)
    assert all(len(x["sha256"]) == 64 and x["sha256"].islower() for x in rows)


def test_wave28_renewal_is_a_refusal_contract_and_never_evidence():
    body = _w21_blocker()
    assert len(body["renewals"]) == 4
    r = body["renewals"][3]
    assert r["schema"] == "lacuna-exact-reprofresh-blocker-renewal/1" and r["wave"] == "w28"
    assert r["measured_commit"] == "4471c537f36437fa9a1c8659d79f95faeebaa47c"
    assert r["lane"] == "postholder-evidence-refusal-renewal-byteminimal"
    detail = "4471c537f364 is not the current final holder at HEAD"
    assert r["exact_blocker"] == {"kind": "current_final_holder_absent", "detail": detail}
    assert r["preparation"]["exit_code"] == 1 and r["preparation"]["refusals"] == [detail]
    assert r["preparation"]["dry_run"] and not r["preparation"]["ran_reproduction"]
    runs = r["scoped_release_evidence_runs"]
    assert runs["repro-fresh"]["exit_code"] == runs["dataset-profile"]["exit_code"] == 2
    assert not runs["repro-fresh"]["started"] and not runs["dataset-profile"]["started"]
    scan = r["out_of_tree_scan"]
    assert scan["exit_code"] == 1 and scan["files"] == 0 and scan["refused"] == 0
    assert scan["claims"] == {
        "clone-dataset-exact": False,
        "exact-out-of-tree:repro-fresh": False,
        "no-impossible-record": True,
    }
    assert scan["derived_absence"] == {
        "repeat": False,
        "quiet-second-environment": False,
        "dataset-profile-exact": False,
    }
    freshness = r["input_freshness_contract"]
    assert freshness["ledger_of_another_tree_is_refused_unless_new_moves_it_aside"] is True
    assert freshness["malformed_ledger_is_refused_and_not_repaired"] is True
    assert freshness["wrong_shape_or_encoding_ledger_is_refused_not_read"] is True
    assert freshness["quiet_runner_refuses_stale_ledger_export"] is True
    assert freshness["stale_residue_counts_as_evidence"] is False
    resume = r["resume_contract"]
    assert resume["exact_shell_journals_resume_partial_before_the_child"] is True
    assert resume["resume_detail"] == "child-checks-same-commit-steps-lanes-and-clean-clones"
    assert resume["clones_or_logs_without_partial_are_refused_not_resumed"] is True
    refusal = r["machine_readable_refusal_contract"]
    assert refusal["exact_journal_rows_carry_detail_field"] is True
    assert "head-moved-after-preparation" in refusal["exact_refusal_details"]
    assert refusal["quiet_runner_stage_refusal_carries_problems_array"] is True
    assert not any(r["evidence_claims"].values())
    assert "not repro-fresh, dataset-profile, repeat, quiet" in r["interpretation"]
    rows = r["durable_worker_logs"]
    assert rows and all(x["path"].startswith(".git/w28-postholder/clean/") for x in rows)
    assert all(len(x["sha256"]) == 64 and x["sha256"].islower() for x in rows)


def test_the_w21_blocker_decision_discloses_no_heavy_run():
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    start = text.index("**D324.")
    end = text.find("\n**D", start + 1)
    entry = text[start:] if end == -1 else text[start:end]
    assert "not the current final holder" in entry
    assert "No exact repro-fresh clone execution was started" in entry
    assert "not evidence" in entry
    assert "tests/fixtures/release/exact_reprofresh_blocker.json" in entry
