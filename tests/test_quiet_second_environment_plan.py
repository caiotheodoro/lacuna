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

import evidence_out_of_tree as oot  # noqa: E402
import quiet_second_environment_plan as qsp  # noqa: E402
import release_evidence as ev  # noqa: E402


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
    pre = execution["preconditions"]
    assert pre["heavy_stages"]["required_stage"] == "runs"
    assert pre["release_runs"]["exit"] == 2
    assert "passed repro-fresh" in pre["release_runs"]["dataset-profile"]
    assert pre["exact_prepare"]["required_stage"] == "final"
    assert "writes nothing" in pre["probe"]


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
    assert emitted["preconditions"]["heavy_stages"]["exit"] == 2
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
    ledger.write_text(
        json.dumps(
            {
                "schema": ev.SCHEMA,
                "content_sha256": ev.tree_digest(ROOT),
                "kinds": {"repro-fresh": {"attempts": attempts}},
            }
        )
    )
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


def test_the_emitted_runner_refuses_to_export_a_stale_ledger(tmp_path, monkeypatch):
    out = tmp_path / "heavy"
    qsp.emit(out, ROOT)
    mod = _load_runner(out / "heavy_runner.py")
    ledger = tmp_path / "lacuna-release-evidence.progress.json"
    ledger.write_text(json.dumps({"schema": ev.SCHEMA, "content_sha256": "0" * 64, "kinds": {}}))
    monkeypatch.setattr(mod, "LEDGER", ledger)
    monkeypatch.setattr(mod, "EXPORTS", tmp_path / "exports")
    monkeypatch.setattr(mod, "INDEX", tmp_path / "exports" / "index.jsonl")
    monkeypatch.setattr(mod, "JOURNAL", tmp_path / "journal.jsonl")
    assert mod.export_records() == []
    rows = [json.loads(x) for x in mod.JOURNAL.read_text().splitlines()]
    assert rows[0]["event"] == "export_refused"
    assert rows[0]["reason"] == "ledger is not of the current tree"
    assert "stale residue" in rows[0]["effect"]
    assert not (tmp_path / "exports").exists()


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


@pytest.mark.parametrize("second_holder", [False, True])
def test_scoped_runner_stops_before_heavy_stages_and_never_executes_exact_commands(
    tmp_path, monkeypatch, second_holder
):
    out = tmp_path / "heavy"
    qsp.emit(out, ROOT)
    mod = _load_runner(out / "heavy_runner.py")
    marker = tmp_path / "position-ran"
    forbidden = tmp_path / "heavy-ran"
    prepared = tmp_path / "prepare-ran"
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
    execution["exact_repro_handoff"] = {
        "prepare": [sys.executable, "-c", write_marker + ";sys.exit(1)", str(prepared)]
    }
    monkeypatch.setattr(mod, "EXECUTION", execution)
    monkeypatch.setattr(mod, "SCOPED", True)
    stage = "final" if second_holder else "content"
    monkeypatch.setattr(
        mod,
        "order_probe",
        lambda: {
            "stage": stage,
            "dirty": 0,
            "is_holder": second_holder,
            "records_ok": second_holder,
        },
    )
    assert mod.run() == 0
    assert marker.read_text() == "x" and not forbidden.exists()
    journal = [json.loads(x) for x in mod.JOURNAL.read_text().splitlines()]
    events = [x["event"] for x in journal]
    assert "stage_outside_scoped_execution" in events
    assert "runner_scoped_boundary" in events
    if second_holder:
        assert prepared.exists()
        prepare = next(x for x in journal if x["event"] == "exact_prepare_exited")
        assert prepare["exit_status"] == 1 and prepare["commands_sh_executed"] is False
    else:
        assert not prepared.exists()
        assert "exact_prepare_not_started" in events
        assert "exact_prepare_started" not in events
        refused = next(x for x in journal if x["event"] == "precondition_refused")
        assert refused["purpose"] == "exact-repro-preparation"
        assert refused["required_stage"] == "final"
    ended = journal[-1]
    assert ended["event"] == "runner_exited"
    assert ended["exit_status"] == 0 and ended["mode"] == "scoped"
    assert ended["heavy_evidence_claimed"] is False


def test_release_run_preflight_refuses_dataset_before_repro_fresh(tmp_path, monkeypatch):
    out = tmp_path / "heavy"
    qsp.emit(out, ROOT)
    mod = _load_runner(out / "heavy_runner.py")
    fake_dir = tmp_path / "scripts"
    fake_dir.mkdir()
    fake = fake_dir / "release_evidence.py"
    fake.write_text("import os,pathlib;pathlib.Path(os.environ['MARKER']).write_text('x')\n")

    def stage(sid, kind, marker):
        return {
            "id": sid,
            "command_template": [sys.executable, str(fake), "run", kind],
            "env": {"MARKER": str(marker)},
        }

    repro, dataset = tmp_path / "repro-ran", tmp_path / "dataset-ran"
    execution = dict(mod.EXECUTION)
    execution["stages"] = [
        stage("repro-primary", "repro-fresh", repro),
        stage("dataset-primary", "dataset-profile", dataset),
    ]
    monkeypatch.setattr(mod, "EXECUTION", execution)
    monkeypatch.setattr(mod, "SCOPED", False)
    monkeypatch.setattr(
        mod,
        "order_probe",
        lambda: {"stage": "runs", "dirty": 0, "is_holder": True, "records_ok": False},
    )
    calls = []

    def problems(kind):
        calls.append(kind)
        return ["repro-fresh missing"] if kind == "dataset-profile" else []

    monkeypatch.setattr(mod, "kind_problems", problems)
    assert mod.run() == 2
    assert repro.read_text() == "x" and not dataset.exists()
    assert calls == ["repro-fresh", "dataset-profile"]
    journal = [json.loads(x) for x in mod.JOURNAL.read_text().splitlines()]
    refused = next(x for x in journal if x["event"] == "stage_precondition_refused")
    assert refused["kind"] == "dataset-profile"
    assert refused["problems"] == ["repro-fresh missing"]


def test_full_runner_checks_the_order_before_starting_heavy_evidence(tmp_path, monkeypatch):
    out = tmp_path / "heavy"
    qsp.emit(out, ROOT)
    mod = _load_runner(out / "heavy_runner.py")
    forbidden = tmp_path / "heavy-ran"
    write = "import sys,pathlib;pathlib.Path(sys.argv[1]).write_text('x')"
    execution = dict(mod.EXECUTION)
    execution["stages"] = [
        {
            "id": "repro-primary",
            "command_template": [sys.executable, "-c", write, str(forbidden)],
            "env": {},
        }
    ]
    monkeypatch.setattr(mod, "EXECUTION", execution)
    monkeypatch.setattr(mod, "SCOPED", False)
    monkeypatch.setattr(
        mod,
        "order_probe",
        lambda: {"stage": "content", "dirty": 0, "is_holder": False, "records_ok": False},
    )
    assert mod.run() == 2 and not forbidden.exists()
    journal = [json.loads(x) for x in mod.JOURNAL.read_text().splitlines()]
    refused = next(x for x in journal if x["event"] == "precondition_refused")
    assert refused["purpose"] == "heavy-evidence-stages"
    assert refused["required_stage"] == "runs" and refused["actual_stage"] == "content"
    assert not any(x["event"] == "stage_started" for x in journal)


TOOLS = [t for needed in qsp.STAGE_NEEDS.values() for t in needed]
REPRO_TOOL, RIG_TOOL = qsp.STAGE_NEEDS["repro"][0], qsp.STAGE_NEEDS["rig"][0]


def _facts(**over):
    host = {
        "load": {"quiet": True},
        "interpreter": {"uv_python": "3.11"},
        "tools": dict.fromkeys(TOOLS, "v"),
        "alternates": {"python": "Python 3.12", "docker_host": "d2"},
    }
    facts = {
        "order": {"stage": "runs", "dirty": 0, "is_holder": True},
        "run_problems": {k: [] for k in qsp.KINDS},
        "ended_attempts": {},
        "serial_custody": {"status": "covered_endpoint_only", "reasons": []},
        "host": host,
    }
    return facts | over


def test_preconditions_name_exactly_what_is_missing_and_never_show_a_claim():
    plan = qsp.load()
    ready = qsp.classify(plan, _facts(ended_attempts={k: True for k in qsp.KINDS}))
    codes = {s["id"]: s["codes"] for s in ready["stages"]}
    # The reading is not a heavy stage: it waits for the exports and blocks no start.
    assert codes.pop("read") == ["awaits-exports-of-earlier-stages"] and not any(codes.values())
    assert ready["heavy_startable"] is True and ready["upstream"] == []
    assert ready["ran_evidence"] is False and ready["evidence_claimed"] is False
    assert ready["claims"]["quiet-start"] == {"shown": False, "missing": []}
    assert all(c["shown"] is False for c in ready["claims"].values())

    host = _facts()["host"] | {
        "load": {"quiet": None},
        "interpreter": {"uv_python": None},
        "tools": dict.fromkeys(TOOLS, "v") | {REPRO_TOOL: None, RIG_TOOL: None},
        "alternates": {"python": None, "docker_host": None},
    }
    bare = qsp.classify(
        plan,
        _facts(
            order={"stage": "content", "dirty": 0, "is_holder": False},
            run_problems={"repro-fresh": ["HEAD is not a holder"]},
            serial_custody=None,
            host=host,
        ),
    )
    codes = {s["id"]: s["codes"] for s in bare["stages"]}
    assert codes["position"] == []
    assert codes["repro-primary"] == [
        "not-at-first-holder",
        "release-run-refused:repro-fresh",
        f"tool-unavailable:{REPRO_TOOL}",
        "quiet-gate-would-refuse-at-this-reading",
    ]
    assert f"tool-unavailable:{RIG_TOOL}" in codes["rig-primary"]
    assert "alternate-python-unavailable" in codes["dataset-alt-python"]
    rig_alt = next(c for sid, c in codes.items() if sid.startswith("rig-alt"))
    assert [c for c in rig_alt if c.startswith("alternate-")] and len(rig_alt) == 4
    assert bare["heavy_startable"] is False
    assert bare["upstream"] == ["serial-gate-custody-not-supplied", "interpreter-unpinned"]
    quiet = bare["claims"]["quiet-start"]["missing"]
    assert "no-ended-passed-attempt:repro-fresh" in quiet
    assert "no-ended-passed-attempt:rig-smoke" not in quiet
    assert "no-ended-passed-attempt:rig-smoke" in bare["claims"]["repeated"]["missing"]

    moved = _facts(
        order={"stage": "final", "dirty": 2, "is_holder": True},
        serial_custody={"status": "reowed", "reasons": ["head_moved"]},
    )
    late = qsp.classify(plan, moved)
    assert late["upstream"] == ["serial-gate-reowed:head_moved"]
    assert late["stages"][1]["codes"] == ["dirty-worktree", "order-stage-final-not-runs"]


def test_the_preconditions_cli_is_read_only_and_starts_nothing(monkeypatch, capsys):
    def state():
        return subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
        ).stdout

    asked = []
    monkeypatch.setattr(qsp, "_line", lambda argv, env=None: asked.append(argv[0]))
    before = state()
    rc = qsp.main(["--preconditions"])
    got = json.loads(capsys.readouterr().out)
    assert rc == 1 and state() == before  # no tool answered, so heavy stages cannot start
    assert sorted(asked) == sorted(TOOLS)  # only version questions; none reaches a tool here
    assert got["schema"] == qsp.PRECONDITIONS_SCHEMA
    assert got["ran_evidence"] is False and got["evidence_claimed"] is False
    assert not any(c["shown"] for c in got["claims"].values())
    assert got["stages"][0] == {"id": "position", "heavy": False, "startable": True, "codes": []}
    assert f"tool-unavailable:{REPRO_TOOL}" in got["stages"][1]["codes"]
