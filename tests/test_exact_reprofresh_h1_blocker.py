"""The wave-20 exact repro-fresh blocker is a refusal record, never evidence."""

from __future__ import annotations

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


def test_the_decision_entry_discloses_no_heavy_run():
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    start = text.index("**D310.")
    end = text.find("\n**D", start + 1)
    entry = text[start:] if end == -1 else text[start:end]
    assert "not the current final holder" in entry
    assert "No exact repro-fresh heavy execution was started" in entry
    assert "not evidence" in entry
