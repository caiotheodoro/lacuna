"""The rehearsed quiet-start/second-environment evidence plan (D296)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_out_of_tree as oot  # noqa: E402
import quiet_second_environment_plan as qsp  # noqa: E402


def test_the_curated_plan_checks_and_makes_no_evidence_claim():
    plan = qsp.load()
    assert qsp.problems(plan) == []
    assert plan["status"].endswith("no evidence claim is created")
    assert "no run" in plan["nonclaims"][0]
    assert plan["resource_isolation"]["required_env"] == {
        "UV_CACHE_DIR": "$QSE_OUT/uv-cache",
        "TMPDIR": "$QSE_OUT/tmp",
    }
    assert plan["resource_isolation"]["parallelism"]["evidence_kinds_at_once"] == 1


def test_every_evidence_run_is_quiet_gated_and_none_claims_exclusivity():
    plan = qsp.load()
    for stage in plan["stages"]:
        text = " ".join(stage["command_template"])
        assert "--disclose-none" not in text and "--beside" not in text
        if stage["id"].endswith(("primary", "python", "doc" + "ker")):
            assert "--require-quiet" in text
            assert stage["serial"] is True
    read = next(s for s in plan["stages"] if s["id"] == "read")
    assert read["file_arguments"]["glob"] == "$QSE_OUT/exports/*.json"


def test_quietness_is_never_inferred_from_a_busy_unknown_or_waited_start():
    assert qsp.quiet_reading([])["claim"] is False
    for quiet in (False, None):
        got = qsp.quiet_reading([{"load": {"quiet_at_start": quiet}}])
        assert got["claim"] is False and got["code"] == "start-not-shown-quiet"
    assert qsp.quiet_reading([{"load": {"quiet_at_start": True}}])["claim"] is True


def test_copies_failed_attempts_and_same_environment_do_not_make_second_environment():
    a, b = qsp.row("a", "e1"), qsp.row("b", "e2")
    same = qsp.kind_reading("repro-fresh", [a, dict(b, environment_sha256="e1")])
    assert same["repeated"] is True and same["second_environment"] is False
    copy_ = qsp.kind_reading("repro-fresh", [a, dict(b, measured_sha256="a")])
    assert copy_["attempts"] == 1 and copy_["copies_not_attempts"] == 1
    failed = qsp.kind_reading("repro-fresh", [a, b, qsp.row("c", "e3", False)])
    assert failed["code"] == "failed-attempt-in-strongest-class"
    good = qsp.kind_reading("repro-fresh", [a, b])
    assert good["second_environment"] is True
    assert good["code"] == "second-environment-shown-not-a-machine-claim"


def test_the_environment_surface_is_the_out_of_tree_readers():
    body = {
        "machine": {"system": "Linux"},
        "environment": {"python": "3.11"},
        "python": "3.11",
        "python_requested": "3.11",
        "tools": {"uv": "uv x"},
        "docker_server": "29.0.0",
        "host_secretly_known": "not-read",
    }
    assert qsp.environment(body) == oot.environment(body)
    assert "host_secretly_known" not in qsp.environment(body)


def test_the_cli_check_and_interpreter_are_machine_readable(tmp_path):
    run = subprocess.run(
        [sys.executable, "scripts/quiet_second_environment_plan.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0 and "no evidence claim" in run.stdout
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps({"repro-fresh": [qsp.row("a", "e1"), qsp.row("b", "e2")]}))
    run = subprocess.run(
        [sys.executable, "scripts/quiet_second_environment_plan.py", "--interpret", str(rows)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    got = json.loads(run.stdout)
    assert run.returncode == 0 and got["schema"] == "lacuna-quiet-second-environment-reading/1"
    assert got["kinds"]["repro-fresh"]["second_environment"] is True
    assert got["second_environment"] is False  # the other two kinds have no attempts
