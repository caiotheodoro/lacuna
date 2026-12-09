"""Endgame sequence orchestration is ordered, final-head-bound and custody-checked.

These tests use toy repositories and an injected runner. They never execute the serial
suite, a holder phase, an evidence phase or any command emitted for the real endgame.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import endgame_sequence as es  # noqa: E402
import integration_endgame as ie  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def toy_sequence(tmp_path: Path) -> tuple[Path, Path, str]:
    repo = tmp_path / "repo"
    out = tmp_path / "outside" / "endgame"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "integration/test")
    _git(repo, "config", "user.name", "Sequence Test")
    _git(repo, "config", "user.email", "sequence@example.invalid")
    (repo / "BASE.md").write_text("toy\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "content")
    commit = _git(repo, "rev-parse", "HEAD")
    es.prepare(repo, out, commit, "integration/test")
    return repo, out, commit


def ok_runner(out: Path, payload: bytes = b"phase output\n"):
    def run(argv: list[str], log: Path, cwd: Path) -> int:
        phase = argv[-1]
        with log.open("ab") as f:
            f.write(payload)
        head = _git(cwd, "rev-parse", "HEAD")
        (out / f"done-{phase}").write_text(f"{phase} {head}\n")
        return 0

    return run


def test_prepare_writes_a_fresh_lawful_envelope_and_check_passes_without_execution(tmp_path):
    repo, out, commit = toy_sequence(tmp_path)
    assert commit == _git(repo, "rev-parse", "HEAD")
    plan = json.loads((out / es.PLAN_NAME).read_text())
    assert plan["schema"] == es.SCHEMA
    assert plan["decision"] == "D359"
    assert plan["source"]["commit"] == commit
    assert plan["source"]["tree"] == _git(repo, "rev-parse", "HEAD^{tree}")
    assert plan["phase_order"] == [p["id"] for p in ie.PHASES]
    serial = plan["serial_precondition"]
    assert serial["command"] == ie.SERIAL_GATE
    assert serial["required_before"] == "pre-holder-prediction"
    assert serial["hosted_or_parallel_shares_substitute"] is False
    assert plan["worker_execution"] == {
        "endgame_phase_started_by_authoring_lane": False,
        "holder_or_evidence_phase_started_by_authoring_lane": False,
    }
    status = es.sequence_status(repo, out)
    assert status["ok"] is True
    assert status["successful_phases"] == []
    assert status["serial_precondition_present"] is False
    assert not (out / es.SEQUENCE_DIR / es.JOURNAL_NAME).exists()


def test_prepare_refuses_a_base_that_is_not_an_ancestor_of_the_final_head(tmp_path):
    repo, _out, commit = toy_sequence(tmp_path)
    with pytest.raises(es.SequenceError, match="not an ancestor"):
        es.prepare(repo, tmp_path / "bad-base-package", "0" * 40, "integration/test")
    assert commit == _git(repo, "rev-parse", "HEAD")


def test_every_forward_phase_has_one_explicit_start_state():
    ids = set(es.phase_ids())
    contracted = es.SOURCE_START | set(es.STATE_START)
    assert contracted == ids
    assert not es.SOURCE_START & set(es.STATE_START)
    assert es.COMMIT_PHASES == {"holder-1", "evidence-commit", "holder-2", "observe-holder-2"}
    assert es.DIRTY_EVIDENCE_PHASES == {"manual-register", "evidence-commit"}


def test_orchestrator_refuses_to_skip_repair_before_the_serial_gate(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    called = False

    def runner(argv, log, cwd):
        nonlocal called
        called = True
        return 0

    with pytest.raises(es.SequenceError, match="prior phase repair-gates"):
        es.run_phase(repo, out, "ordinary-broad-validation", runner=runner)
    assert called is False
    assert not (out / es.SEQUENCE_DIR / es.JOURNAL_NAME).exists()


def run_two_pre_holder_phases(repo: Path, out: Path) -> dict:
    first = es.run_phase(repo, out, "repair-gates", runner=ok_runner(out))
    assert first["exit_status"] == 0
    return es.run_phase(repo, out, "ordinary-broad-validation", runner=ok_runner(out))


def test_serial_certificate_is_exactly_bound_to_the_final_head_and_allows_prediction(tmp_path):
    repo, out, commit = toy_sequence(tmp_path)
    result = run_two_pre_holder_phases(repo, out)
    assert result["exit_status"] == 0
    assert result["serial_precondition"] is not None
    cert = json.loads((out / es.SEQUENCE_DIR / es.SERIAL_NAME).read_text())
    tree = _git(repo, "rev-parse", "HEAD^{tree}")
    assert cert["schema"] == es.SERIAL_SCHEMA
    assert cert["command"] == ie.SERIAL_GATE
    assert cert["commit"] == cert["head_before"] == cert["head_after"] == commit
    assert cert["tree"] == cert["tree_before"] == cert["tree_after"] == tree
    assert cert["exit_status"] == 0
    assert cert["clean_before"] is True and cert["clean_after"] is True
    assert es.environment_facts_sound(cert["environment_before"])
    assert es.environment_facts_sound(cert["environment_after"])
    assert "not proof of isolation" in cert["environment_before"]["boundary"]
    pkg, problems = ie.read_package(out)
    assert problems == []
    assert es.validate_serial_certificate(repo, out, pkg) == []
    status = es.sequence_status(repo, out)
    assert status["ok"] is True
    assert status["successful_phases"] == ["repair-gates", "ordinary-broad-validation"]

    # The runner is still fake: this proves the precondition path opens, not that a real
    # prediction or holder/evidence step ran.
    prediction = es.run_phase(repo, out, "pre-holder-prediction", runner=ok_runner(out))
    assert prediction["exit_status"] == 0
    assert es.sequence_status(repo, out)["successful_phases"][-1] == "pre-holder-prediction"


def test_a_red_serial_gate_leaves_no_positive_precondition_certificate(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    assert es.run_phase(repo, out, "repair-gates", runner=ok_runner(out))["exit_status"] == 0

    def red(argv: list[str], log: Path, cwd: Path) -> int:
        log.write_bytes(b"serial red\n")
        return 1

    result = es.run_phase(repo, out, "ordinary-broad-validation", runner=red)
    assert result["exit_status"] == 1
    assert not (out / es.SEQUENCE_DIR / es.SERIAL_NAME).exists()
    assert es.sequence_status(repo, out)["unresolved_failed_phases"] == [
        "ordinary-broad-validation"
    ]


def test_prediction_is_refused_when_the_serial_certificate_is_not_final_head_bound(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    run_two_pre_holder_phases(repo, out)
    path = out / es.SEQUENCE_DIR / es.SERIAL_NAME
    cert = json.loads(path.read_text())
    cert["commit"] = "0" * 40
    path.write_text(json.dumps(cert, indent=1, sort_keys=True) + "\n")
    es.update_manifest(out)
    pkg, problems = ie.read_package(out)
    assert problems == []
    serial_problems = es.validate_serial_certificate(repo, out, pkg)
    assert any("commit" in x for x in serial_problems)
    with pytest.raises(es.SequenceError, match="serial certificate commit"):
        es.run_phase(repo, out, "pre-holder-prediction", runner=ok_runner(out))


def test_custody_check_detects_log_tampering_and_key_shaped_bytes(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    run_two_pre_holder_phases(repo, out)
    rows, problems = es.custody_check(out)
    assert problems == [] and len(rows) == 2
    log = out / rows[-1]["log"]
    original = log.read_bytes()
    log.write_bytes(original + b"tampered\n")
    assert any("payload bytes do not match" in x for x in es.sequence_status(repo, out)["problems"])

    secret = b"sk-" + b"x" * 24 + b"\n"
    log.write_bytes(secret)
    es.update_manifest(out)
    findings = es.custody_check(out)[1]
    assert any("sk- key" in x for x in findings)


def test_journal_hash_chain_is_checked_and_tampering_fails_closed(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    run_two_pre_holder_phases(repo, out)
    journal = out / es.SEQUENCE_DIR / es.JOURNAL_NAME
    rows = [json.loads(x) for x in journal.read_text().splitlines()]
    assert len(rows) == 4
    assert rows[0]["previous_entry_hash"] is None
    assert rows[1]["previous_entry_hash"] == rows[0]["entry_hash"]
    rows[1]["phase"] = "forged-phase"
    journal.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in rows))
    es.update_manifest(out)
    problems = es.sequence_status(repo, out)["problems"]
    assert any("entry hash does not match" in x or "hash chain is broken" in x for x in problems)
    with pytest.raises(es.SequenceError, match="entry hash does not match"):
        es.run_phase(repo, out, "pre-holder-prediction", runner=ok_runner(out))


def full_state_runner(out: Path):
    writes = {
        "holder-1": "h1",
        "evidence-commit": "evidence",
        "holder-2": "h2",
        "observe-holder-2": "observation",
        "integration-counts-block": "counts-block",
    }

    def run(argv: list[str], log: Path, cwd: Path) -> int:
        phase = argv[-1]
        with log.open("ab") as f:
            f.write((phase + " output\n").encode())
        if phase == "collect":
            record = cwd / "tests/fixtures/repro/rig_smoke_toy.json"
            record.parent.mkdir(parents=True, exist_ok=True)
            record.write_text('{"toy": true}\n')
        if phase == "manual-register":
            ci = cwd / "docs/CI-RUNS.md"
            ci.parent.mkdir(exist_ok=True)
            ci.write_text("manual registration\n")
        if phase in es.COMMIT_PHASES:
            if phase != "evidence-commit":
                target = cwd / "artifacts/release" / (phase + ".json")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text('{"phase": ' + json.dumps(phase) + "}\n")
            _git(cwd, "add", "-A")
            _git(cwd, "commit", "-q", "-m", phase)
        head = _git(cwd, "rev-parse", "HEAD")
        if phase in writes:
            (out / writes[phase]).write_text(head + "\n")
        (out / f"done-{phase}").write_text(f"{phase} {head}\n")
        return 0

    return run


def test_the_whole_forward_order_can_be_rehearsed_with_an_injected_noop_runner(tmp_path):
    """State-machine rehearsal only: no real gate, holder, push, evidence or report runs."""
    repo, out, _commit = toy_sequence(tmp_path)
    runner = full_state_runner(out)
    for phase in es.phase_ids():
        result = es.run_phase(repo, out, phase, runner=runner)
        assert result["exit_status"] == 0, phase
    status = es.sequence_status(repo, out)
    assert status["successful_phases"] == es.phase_ids()
    assert status["ok"] is True
    assert _git(repo, "status", "--porcelain") == ""
    pkg, problems = ie.read_package(out)
    assert problems == []
    assert es.validate_serial_certificate(repo, out, pkg) == []


def test_a_missing_prior_done_marker_closes_the_sequence_after_a_rollback_shape(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    run_two_pre_holder_phases(repo, out)
    (out / "done-ordinary-broad-validation").unlink()
    with pytest.raises(es.SequenceError, match="no intact endgame done marker"):
        es.run_phase(repo, out, "pre-holder-prediction", runner=ok_runner(out))


def test_evidence_commit_allows_registration_files_but_refuses_unrelated_dirty_work(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    runner = full_state_runner(out)
    for phase in es.phase_ids()[: es.phase_ids().index("evidence-commit")]:
        assert es.run_phase(repo, out, phase, runner=runner)["exit_status"] == 0
    (repo / "UNRELATED.md").write_text("unrelated work\n")
    with pytest.raises(es.SequenceError, match="non-evidence dirty paths"):
        es.run_phase(repo, out, "evidence-commit", runner=runner)


def test_a_failed_noncommit_phase_is_visible_and_may_be_retried_before_mutation(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)

    def fail(argv: list[str], log: Path, cwd: Path) -> int:
        log.write_bytes(b"red output\n")
        return 1

    red = es.run_phase(repo, out, "repair-gates", runner=fail)
    assert red["exit_status"] == 1
    status = es.sequence_status(repo, out)
    assert status["failed_phases"] == ["repair-gates"]
    assert status["unresolved_failed_phases"] == ["repair-gates"]
    assert status["ok"] is False
    assert not (out / es.SEQUENCE_DIR / es.SERIAL_NAME).exists()
    with pytest.raises(es.SequenceError, match="prior phase repair-gates"):
        es.run_phase(repo, out, "ordinary-broad-validation", runner=ok_runner(out))

    green = es.run_phase(repo, out, "repair-gates", runner=ok_runner(out))
    assert green["exit_status"] == 0
    status = es.sequence_status(repo, out)
    assert status["failed_phases"] == ["repair-gates"]
    assert status["unresolved_failed_phases"] == []
    assert status["ok"] is True


def test_custody_manifest_refuses_traversal_even_before_reading_a_payload(tmp_path):
    _repo, out, _commit = toy_sequence(tmp_path)
    manifest = out / es.SEQUENCE_DIR / es.MANIFEST_NAME
    with manifest.open("a") as f:
        f.write("0" * 64 + "  sequence/../../etc/passwd\n")
    problems = es.custody_check(out)[1]
    assert any("unsafe payload path" in x for x in problems)


def test_plan_source_tampering_is_refused_even_if_the_manifest_is_updated(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    plan_path = out / es.PLAN_NAME
    plan = json.loads(plan_path.read_text())
    plan["source"]["commit"] = "0" * 40
    plan_path.write_text(json.dumps(plan, indent=1, sort_keys=True) + "\n")
    es.update_manifest(out)
    assert any(
        "final commit/tree/base/branch" in x for x in es.sequence_status(repo, out)["problems"]
    )
    with pytest.raises(es.SequenceError, match="final commit/tree/base/branch"):
        es.run_phase(repo, out, "repair-gates", runner=ok_runner(out))


def test_package_tampering_is_a_sequence_refusal_even_before_order_is_considered(tmp_path):
    repo, out, _commit = toy_sequence(tmp_path)
    commands = out / "commands.sh"
    commands.write_text(commands.read_text() + "# operator edit\n")
    with pytest.raises(es.SequenceError, match="not the bytes the sequence plan names"):
        es.run_phase(repo, out, "repair-gates", runner=ok_runner(out))
    assert es.sequence_status(repo, out)["ok"] is False
