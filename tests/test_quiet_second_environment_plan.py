"""The rehearsed quiet-start/second-environment evidence plan (D296)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import py_compile
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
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
    execution = plan["execution"]
    assert execution["schema"] == qsp.EXECUTION_SCHEMA
    assert execution["state"] == "emittable-only; emitting writes a runner and runs nothing"
    assert execution["durable_logs"]["journal_schema"] == qsp.RUNNER_JOURNAL_SCHEMA
    assert execution["exact_repro_handoff"]["execute"] == ["sh", "$QSE_OUT/exact/commands.sh"]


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


def _load_runner(path: Path):
    spec = importlib.util.spec_from_file_location("heavy_runner", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["heavy_runner"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_emit_writes_an_executable_package_and_runs_nothing(tmp_path):
    out = tmp_path / "heavy"
    body = qsp.emit(out, ROOT, alt_python="3.11")
    assert body["ran_evidence"] is False and body["evidence_claimed"] is False
    assert sorted(p.name for p in out.iterdir()) == ["emitted-plan.json", "heavy_runner.py"]
    assert not (out / "journal.jsonl").exists() and not (out / "logs").exists()
    emitted = json.loads((out / "emitted-plan.json").read_text())
    assert emitted["stages"] == qsp.load()["stages"]
    assert emitted["exact_repro_handoff"]["prepare"][-1] == "$QSE_OUT/exact"
    assert emitted["scoped_execution"]["stages"] == ["position"]
    assert body["variables"]["$QSE_OUT"] == str(out)
    assert body["variables"]["$GITDIR"] == str((ROOT / ".git").resolve())
    assert body["variables"]["$ALT_PYTHON"] == "3.11"
    assert body["unresolved_optional"] == ["$ALT_DOCKER_HOST"]
    py_compile.compile(str(out / "heavy_runner.py"), doraise=True)
    text = (out / "heavy_runner.py").read_text()
    assert qsp.RUNNER_JOURNAL_SCHEMA in text and "export_records()" in text
    assert "heavy_evidence_claimed=False" in text


def test_emit_refuses_inside_or_nonempty_layouts(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        qsp.emit(ROOT / "emitted-inside", ROOT)
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "mine").write_text("keep\n")
    with pytest.raises(ValueError, match="not empty"):
        qsp.emit(occupied, ROOT)
    assert (occupied / "mine").read_text() == "keep\n"
    assert not (occupied / "heavy_runner.py").exists()


def test_the_emitted_runner_exports_ended_attempts_with_ledger_hashes(tmp_path, monkeypatch):
    out = tmp_path / "heavy"
    qsp.emit(out, ROOT)
    mod = _load_runner(out / "heavy_runner.py")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    records = []
    attempts = []
    for n, passed in ((1, True), (2, False)):
        src = scratch / f"record{n}.json"
        src.write_text(json.dumps({"n": n, "passed": passed}))
        attempts.append(
            {
                "state": "ended",
                "n": n,
                "file": str(src),
                "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
                "passed": passed,
            }
        )
        records.append(src)
    attempts.append({"state": "running", "n": 3, "file": str(records[0])})
    ledger = tmp_path / "lacuna-release-evidence.progress.json"
    ledger.write_text(json.dumps({"kinds": {"repro-fresh": {"attempts": attempts}}}))
    monkeypatch.setattr(mod, "LEDGER", ledger)
    monkeypatch.setattr(mod, "EXPORTS", tmp_path / "exports")
    monkeypatch.setattr(mod, "INDEX", tmp_path / "exports" / "index.jsonl")
    monkeypatch.setattr(mod, "JOURNAL", tmp_path / "journal.jsonl")
    rows = mod.export_records()
    ledger_hash = hashlib.sha256(ledger.read_bytes()).hexdigest()
    assert len(rows) == 2 and [r["passed"] for r in rows] == [True, False]
    assert rows[0]["export"].endswith(f"repro-fresh-{ledger_hash[:12]}-attempt1.json")
    assert Path(rows[0]["export"]).read_bytes() == records[0].read_bytes()
    index = [json.loads(x) for x in mod.INDEX.read_text().splitlines()]
    journal = [json.loads(x) for x in mod.JOURNAL.read_text().splitlines()]
    assert [x["schema"] for x in journal] == [qsp.RUNNER_JOURNAL_SCHEMA] * 2
    assert {x["event"] for x in journal} == {"export_copied"}
    assert [x["attempt"] for x in index] == [1, 2]


def test_the_runner_inserts_read_files_before_options_and_marks_missing_alternates(
    tmp_path, monkeypatch
):
    out = tmp_path / "heavy"
    qsp.emit(out, ROOT)
    mod = _load_runner(out / "heavy_runner.py")
    exports = out / "exports"
    exports.mkdir()
    report = exports / "report.json"
    report.write_text("{}\n")
    read = next(s for s in mod.EXECUTION["stages"] if s["id"] == "read")
    argv, env, missing, files = mod.stage_command(read)
    assert missing == [] and files == [str(report)]
    assert argv.index(str(report)) < argv.index("--require")
    alt = next(s for s in mod.EXECUTION["stages"] if s["id"] == "repro-alt-python")
    _argv, env, missing, _files = mod.stage_command(alt)
    assert "$ALT_PYTHON" in missing and env["UV_PYTHON"] == "$ALT_PYTHON"


def test_scoped_runner_stops_before_heavy_stages_and_never_executes_exact_commands(
    tmp_path, monkeypatch
):
    out = tmp_path / "heavy"
    qsp.emit(out, ROOT)
    mod = _load_runner(out / "heavy_runner.py")
    marker = tmp_path / "position-ran"
    forbidden = tmp_path / "heavy-ran"
    write_marker = "import sys,pathlib;pathlib.Path(sys.argv[1]).write_text('x')"
    stages = [
        {
            "id": "position",
            "command_template": [sys.executable, "-c", write_marker, str(marker)],
            "env": {},
        },
        {
            "id": "repro-primary",
            "command_template": [sys.executable, "-c", write_marker, str(forbidden)],
            "env": {},
        },
    ]
    execution = dict(mod.EXECUTION)
    execution["stages"] = stages
    execution["exact_repro_handoff"] = {"prepare": [sys.executable, "-c", "import sys;sys.exit(1)"]}
    monkeypatch.setattr(mod, "EXECUTION", execution)
    monkeypatch.setattr(mod, "SCOPED", True)
    assert mod.run() == 0
    assert marker.read_text() == "x" and not forbidden.exists()
    journal = [json.loads(x) for x in mod.JOURNAL.read_text().splitlines()]
    events = [x["event"] for x in journal]
    assert "stage_outside_scoped_execution" in events
    assert "runner_scoped_boundary" in events
    prepare = next(x for x in journal if x["event"] == "exact_prepare_exited")
    assert prepare["exit_status"] == 1 and prepare["commands_sh_executed"] is False
    ended = journal[-1]
    assert ended["event"] == "runner_exited"
    assert ended["exit_status"] == 0 and ended["mode"] == "scoped"
    assert ended["heavy_evidence_claimed"] is False


def _w22_blocker() -> tuple[str, dict]:
    path = ROOT / "tests" / "fixtures" / "repro" / "quiet_second_environment_blocker.json"
    text = path.read_text()
    assert not egp.compressed_findings(text, str(path))
    return text, json.loads(egp.decode_compressed(text, str(path)))


def test_the_w22_blocker_is_the_holder_and_primary_repro_precondition_refusal():
    _text, body = _w22_blocker()
    assert body["schema"] == qsp.BLOCKER_SCHEMA
    assert body["decision"] == "D329"
    assert body["lane"] == "repeat-quiet-second-environment-heavy-execution"
    assert body["measured_commit"] == "2781158953045ae7b1bcdc19a73d009042a75c64"
    assert qsp.blocker_problems(body) == []

    pos = body["position"]
    assert pos["head_is_holder"] is False and pos["status_exit_code"] == 1
    assert pos["current_passing_records"]["repro-fresh"] == 0
    assert "repro-fresh" in pos["missing_kinds"]

    prep = body["measured_commands"]["exact_prepare"]
    refusal = "278115895304 is not the current final holder at HEAD"
    assert prep["exit_code"] == 1 and prep["refusals"] == [refusal]
    assert prep["dry_run"] is True and prep["ran_reproduction"] is False
    assert prep["commands_sh_written"] is False
    assert prep["outside_layout_entries_afterward"] == 0

    run = body["measured_commands"]["repro_primary_preflight"]
    assert run["exit_code"] == 2 and "HEAD is not a holder" in run["stdout"]
    assert run["clone_started"] is False and run["quiet_gate_reached"] is False
    assert run["ledger_absent_after_preflight"] is True
    assert run["refusals_file_created"] is False
    assert hashlib.sha256(run["stdout"].encode()).hexdigest() == run["stdout_sha256"]

    blocker = body["blocker"]
    assert blocker["kind"] == "holder_and_primary_repro_fresh_preconditions_absent"
    assert blocker["exact_handoff_precondition"] == refusal
    assert "no primary attempt" in blocker["repro_fresh_precondition"]
    assert (
        "no rig, dataset, alternate, collect or read stage starts"
        in blocker["serialized_consequence"]
    )
    assert "not assessed" in blocker["alternate_environments"]
    assert not any(body["evidence_claims"].values())
    assert body["scoped_rehearsal_boundary"]["prior_scoped_rehearsal_used_as_evidence"] is False


def test_the_w22_blocker_plan_reading_and_negative_controls_are_machine_checked():
    _text, body = _w22_blocker()
    plan = qsp.load()
    ids = [s["id"] for s in plan["stages"]]
    assert body["plan_static"]["first_heavy_stage"] == "repro-primary"
    assert (
        body["plan_static"]["heavy_stages_before_collect"]
        == ids[ids.index("repro-primary") : ids.index("collect")]
    )
    assert "no later heavy stage starts" in body["plan_static"]["serialization_stop"]
    assert body["plan_static"]["scoped_claims"] == plan["execution"]["scoped"]["claims"]

    changed = json.loads(json.dumps(body))
    changed["evidence_claims"]["repeated"] = True
    assert "an evidence claim is true, missing or unexpected" in qsp.blocker_problems(changed)
    changed = json.loads(json.dumps(body))
    changed["measured_commands"]["repro_primary_preflight"]["stdout"] += "x"
    assert any("does not hash" in x for x in qsp.blocker_problems(changed))
    changed = json.loads(json.dumps(body))
    status_log = next(
        x for x in changed["durable_worker_logs"] if x["path"].endswith("status.stdout")
    )
    status_log["sha256"] = "0" * 64
    assert any("custody hashes" in x for x in qsp.blocker_problems(changed))
    changed = json.loads(json.dumps(body))
    changed["scoped_rehearsal_boundary"]["prior_scoped_rehearsal_used_as_evidence"] = True
    assert "a scoped rehearsal is used as evidence" in qsp.blocker_problems(changed)


def test_the_blocker_writer_refuses_a_holder_measurement(tmp_path):
    commit = "a" * 40
    refusal = f"{commit[:12]} is not the current final holder at HEAD"
    status = {
        "ref": commit,
        "is_holder": True,
        "missing": [],
        "kinds": {
            "repro-fresh": {"counting": []},
            "dataset-profile": {"counting": []},
        },
    }
    prepare = {"dry_run": True, "ran_reproduction": False, "refusals": [refusal]}
    repro = b"evidence: HEAD is not a holder\n"
    blobs = {
        "status.stdout": (json.dumps(status) + "\n").encode(),
        "prepare.stdout": (json.dumps(prepare) + "\n").encode(),
        "repro_preflight.stdout": repro,
    }
    summary = {
        "measured_commit": commit,
        "recorded_at_utc": "2026-12-07T00:00:00Z",
        "ledger_exists_afterward": False,
        "refusals_file_exists_afterward": False,
        "prepare_dir_entries_afterward": 0,
    }
    commands = {
        "status": ["status"],
        "prepare": ["prepare"],
        "repro_preflight": ["repro"],
    }
    exits = {"status": 1, "prepare": 1, "repro_preflight": 2}
    for name, data in blobs.items():
        (tmp_path / name).write_bytes(data)
    for name in commands:
        stem = f"{name}.stdout"
        data = blobs[stem]
        (tmp_path / f"{name}.stderr").write_bytes(b"")
        summary[name] = {
            "command": commands[name],
            "exit_code": exits[name],
            "stdout_sha256": hashlib.sha256(data).hexdigest(),
            "stdout_bytes": len(data),
            "stderr_sha256": hashlib.sha256(b"").hexdigest(),
            "stderr_bytes": 0,
        }
    (tmp_path / "measurement-summary.json").write_text(json.dumps(summary) + "\n")
    with pytest.raises(ValueError, match="non-holder"):
        qsp.blocker_model(tmp_path)


def test_the_w22_blocker_cli_and_decision_disclose_no_heavy_execution():
    run = subprocess.run(
        [sys.executable, "scripts/quiet_second_environment_plan.py", "--check-blocker"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0 and "no evidence claim" in run.stdout
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    start = text.index("**D329.")
    end = text.find("\n**D", start + 1)
    entry = text[start:] if end == -1 else text[start:end]
    assert "tests/fixtures/repro/quiet_second_environment_blocker.json" in entry
    assert "No serialized heavy runner" in entry
    assert "not evidence" in entry
    assert "scoped rehearsal" in entry
