"""The wave-20 exact repro-fresh blocker is a refusal record, never evidence."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "release" / "exact-reprofresh-h1-blocker.json"
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def blocker() -> dict:
    return json.loads(ARTIFACT.read_text())


def test_the_blocker_is_machine_shaped_and_names_the_measured_commit():
    body = blocker()
    assert body["schema"] == "lacuna-exact-reprofresh-h1-blocker/1"
    assert body["decision"] == "D310"
    assert body["lane"] == "exact-reprofresh-h1-execution"
    assert HEX40.fullmatch(body["measured_commit"])
    assert body["preparation"]["report_ref"] == body["measured_commit"]


def test_the_blocker_is_the_current_final_holder_precondition_refusal():
    body = blocker()
    prep = body["preparation"]
    detail = body["exact_blocker"]["detail"]
    assert body["exact_blocker"]["kind"] == "current_final_holder_absent"
    assert detail == f"{body['measured_commit'][:12]} is not the current final holder at HEAD"
    assert prep["refusals"] == [detail]
    assert prep["exit_code"] == 1
    assert prep["report_schema"] == "lacuna-repro-exact-readiness/1"
    assert prep["report_decision"] == "D285"
    assert prep["outside_layout_existed_afterward"] is False


def test_the_record_cannot_be_read_as_a_reproduction_or_exact_evidence():
    body = blocker()
    prep = body["preparation"]
    assert prep["dry_run"] is True
    assert prep["ran_reproduction"] is False
    assert body["evidence_claims"] == {
        "reproduction_run_started": False,
        "exact_out_of_tree": False,
        "clone_dataset_exact": False,
        "heavy_runner_completed": False,
    }
    assert body["interpretation"] == (
        "a measured precondition refusal, not repro-fresh evidence and not a failed "
        "reproduction run"
    )
    assert HEX64.fullmatch(prep["stdout_sha256"])
    assert HEX64.fullmatch(prep["stderr_sha256"])
    assert prep["stderr_bytes"] == 0
    assert all(
        path.startswith(".git/w20-exact-reprofresh/") for path in body["durable_worker_logs"]
    )


def test_the_serialized_runner_reached_repro_primary_and_refused_before_a_clone():
    body = blocker()
    runner = body["heavy_runner"]
    assert runner["package_schema"] == "lacuna-heavy-evidence-execution/1"
    assert runner["emitted"] is True
    assert runner["emit_exit_code"] == 0
    assert runner["runner_exit_code"] == 2
    assert HEX40.fullmatch(runner["measured_commit"])
    assert runner["measured_commit"].startswith(runner["position_head"])
    assert runner["started_stages"] == ["position", "repro-primary"]
    assert runner["stage_exit_status"] == {"position": 0, "repro-primary": 2}
    assert runner["stopped_after_stage"] == "repro-primary"
    assert runner["heavy_reproduction_started"] is False
    assert runner["journal_disclaims_evidence"] is True
    assert runner["runner_stdout_bytes"] == 0
    assert runner["runner_stderr_bytes"] == 0
    refusal = "\n".join(runner["repro_primary_refusal_lines"])
    assert "HEAD is not a holder" in refusal
    assert "working copy has" not in refusal

    for meta in runner["preserved_files"].values():
        data = (ROOT / meta["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"]
    rows = [
        json.loads(line)
        for line in (ROOT / runner["preserved_files"]["runner-journal.jsonl"]["path"])
        .read_text()
        .splitlines()
        if line.strip()
    ]
    assert rows[-1]["event"] == "runner_exited"
    assert rows[-1]["exit_status"] == 2
    assert rows[-1]["heavy_evidence_claimed"] is False
    journal_meta = runner["preserved_files"]["runner-journal.jsonl"]
    assert journal_meta["redaction"] == "home-and-lane-paths-replaced"
    assert journal_meta["sha256"] != journal_meta["raw_sha256"]
    assert "/home/" not in (ROOT / journal_meta["path"]).read_text()
    assert runner["journal_redaction"]["repository_placeholder"] == "<repo>"
    assert runner["journal_redaction"]["scratch_placeholder"] == "<scratch>"


def test_the_decision_entry_discloses_no_heavy_run():
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    start = text.index("**D310.")
    end = text.find("\n**D", start + 1)
    entry = text[start:] if end == -1 else text[start:end]
    assert "not the current final holder" in entry
    assert "No exact repro-fresh clone execution was started" in entry
    assert "not evidence" in entry
