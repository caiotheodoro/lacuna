"""The wave-19 integration endgame package is exact, outside the tree and cap-aware."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import integration_endgame as ie  # noqa: E402


def fake_package() -> dict:
    return {
        "source": {
            "branch": "hillclimb/w19-integrated-lacuna",
            "base": "0" * 40,
            "commit": "1" * 40,
        },
        "report_required_facts": (ie.RED_RUN, ie.RED_COMMIT),
    }


def test_the_phase_order_covers_repair_holders_push_observation_and_post_holder_evidence():
    ids = [p["id"] for p in ie.PHASES]
    assert ids == [
        "repair-gates",
        "ordinary-broad-validation",
        "pre-holder-prediction",
        "holder-1",
        "validate-holder-1",
        "evidence-runs",
        "collect",
        "manual-register",
        "evidence-commit",
        "holder-2",
        "validate-holder-2",
        "push-holder-2",
        "observe-holder-2",
        "push-observation",
        "hosted-last-link",
        "note-last-link",
        "final-evidence-audit",
        "integration-counts-block",
        "integration-report-check",
    ]
    at = {name: ids.index(name) for name in ids}
    assert (
        at["repair-gates"]
        < at["ordinary-broad-validation"]
        < at["pre-holder-prediction"]
        < at["holder-1"]
        < at["validate-holder-1"]
    )
    assert at["evidence-runs"] < at["collect"] < at["manual-register"] < at["evidence-commit"]
    assert at["holder-2"] < at["validate-holder-2"] < at["push-holder-2"]
    assert at["push-holder-2"] < at["observe-holder-2"] < at["push-observation"]
    assert at["push-observation"] < at["hosted-last-link"] < at["note-last-link"]
    assert at["note-last-link"] < at["final-evidence-audit"] < at["integration-counts-block"]
    assert at["integration-counts-block"] < at["integration-report-check"]
    assert ids.index("manual-register") < ids.index("evidence-commit")


def test_holder_phases_gate_the_exact_reconciliation_state_before_and_after():
    by_id = {p["id"]: p for p in ie.PHASES}
    assert by_id["pre-holder-prediction"]["commands"][0] == ie.REQUIRE_MISSING_HOLDER
    assert by_id["holder-1"]["commands"] == (ie.REQUIRE_MISSING_HOLDER, "make release-holder")
    assert by_id["validate-holder-1"]["commands"][0] == ie.REQUIRE_HOLDER_CURRENT
    assert by_id["holder-2"]["commands"] == (ie.REQUIRE_MISSING_HOLDER, "make release-holder")
    assert by_id["validate-holder-2"]["commands"][0] == ie.REQUIRE_HOLDER_CURRENT
    assert ie.REQUIRE_HOLDER_CURRENT in by_id["observe-holder-2"]["commands"]


def test_repair_gates_name_every_wave18_content_fixed_point():
    repair = ie.PHASES[0]["commands"]
    for target in (
        "make owner-decision-packets-check",
        "make dataset-tests-one-share-decision-check",
        "uv run python scripts/study6_whatif.py --check",
        "make decision-reference-audit",
    ):
        assert target in repair
    pytest_line = next(x for x in repair if x.startswith("uv run pytest "))
    assert pytest_line.startswith("uv run pytest -q ")
    for path in ie.REPAIR_TESTS:
        assert path in pytest_line
    assert set(ie.REPAIR_TESTS) == {
        "tests/test_decisions_cited.py",
        "tests/test_owner_decision_packets.py",
        "tests/test_evidence_placement.py",
        "tests/test_profile_one_share_decision.py",
        "tests/test_study6_whatif.py",
    }
    for target in (
        "make dataset-tests-one-share-execution-check",
        "make availability-owner-execution-check",
        "make post-holder-notes-check",
        "make statistical-claim-audit-check",
        "make floor-census-fixtures-check",
        "make tree-cap-integration-check",
    ):
        assert target in repair


def test_ordinary_broad_validation_is_the_whole_suite_before_prediction():
    by_id = {p["id"]: p for p in ie.PHASES}
    assert by_id["ordinary-broad-validation"]["commands"] == (ie.SERIAL_GATE,)
    assert ie.SERIAL_GATE == "LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q"
    assert ie.SERIAL_GATE not in by_id["pre-holder-prediction"]["commands"]
    gates = ie.package(ROOT, "0" * 40, "hillclimb/w21/test")["machine_gates"]
    assert (
        f"{ie.SERIAL_GATE} exits 0 at C before prediction or holder creation"
        in gates["ordinary_validation"]
    )
    assert "done marker at the same HEAD" in gates["phase_order"]


def test_the_package_accounts_for_the_public_red_run_without_making_it_holder_evidence():
    pkg = ie.package(ROOT, "0" * 40, "hillclimb/w19-integrated-lacuna")
    account = pkg["wave18_account"]
    assert account["red_hosted_run"] == ie.RED_RUN
    assert account["red_hosted_run_commit"] == ie.RED_COMMIT
    assert account["must_be_in_integration_report"] is True
    assert account["in_tree_record_required"] is False
    src = pkg["source"]
    assert src["headroom_bytes"] == src["tree_cap_bytes"] - src["visible_tree_bytes"]
    assert src["headroom_bytes"] >= 0
    assert "No post-holder carry is executed" in pkg["byte_cap"]["carry_policy"]
    assert any("no owner decision" in x for x in pkg["non_goals"])
    assert any("no force push" in x for x in pkg["non_goals"])


def test_commands_shell_parses_and_has_no_force_tag_release_or_notes_send(tmp_path):
    text = ie.commands_sh(fake_package())
    script = tmp_path / "commands.sh"
    script.write_text(text)
    subprocess.run(["sh", "-n", str(script)], check=True)
    assert 'git push origin HEAD:refs/heads/"$BRANCH"' in text
    assert "git push --force" not in text and "--force-with-lease" not in text
    assert "git tag" not in text and "gh release" not in text
    assert "refs/notes/lacuna-post-holder" not in text
    assert "arxiv" not in text.lower()
    for needle in (
        ie.REQUIRE_MISSING_HOLDER,
        ie.REQUIRE_HOLDER_CURRENT,
        "make validate",
        "make release-manifest-check",
        'make post-holder-record RUN="$RUN"',
        'make post-holder-note RUN="$RUN"',
        'make post-holder-notes-export RUN="$RUN" OUT="$out"',
        'make integration-counts-place BASE="$BASE" REPORT="$REPORT"',
        'make integration-counts-check BASE="$BASE" REPORT="$REPORT"',
    ):
        assert needle in text
    assert ie.RED_RUN in text and ie.RED_COMMIT in text


def test_write_package_writes_outside_the_tree_and_check_round_trips(tmp_path, monkeypatch):
    monkeypatch.setattr(ie, "clean", lambda root: True)
    out = tmp_path / "package"
    pkg = ie.write_package(
        ROOT,
        out,
        "0" * 40,
        "hillclimb/w19-integrated-lacuna",
    )
    assert (out / "commands.sh").stat().st_mode & 0o111
    stored = json.loads((out / "package.json").read_text())
    data = (out / "commands.sh").read_bytes()
    assert stored["files"]["commands.sh"] == {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }
    assert stored["source"]["commit"] == pkg["source"]["commit"]
    again, problems = ie.read_package(out)
    assert problems == [] and again["schema"] == ie.SCHEMA
    moved = json.loads((out / "package.json").read_text())
    moved["phases"][1]["commands"] = ["uv run pytest -q"]
    (out / "package.json").write_text(json.dumps(moved))
    assert any("exact one-shard" in x for x in ie.read_package(out)[1])


def test_write_refuses_a_path_inside_the_tracked_tree_and_bad_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(ie, "clean", lambda root: True)
    with pytest.raises(SystemExit, match="outside the tracked working copy"):
        ie.write_package(ROOT, ROOT / "not allowed", "0" * 40, "valid/branch")
    with pytest.raises(SystemExit, match="full 40-character"):
        ie.write_package(ROOT, tmp_path / "x", "abc", "valid/branch")
    with pytest.raises(SystemExit, match="unsafe branch"):
        ie.write_package(ROOT, tmp_path / "x", "0" * 40, "bad branch")


def test_write_refuses_an_over_cap_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(ie, "clean", lambda root: True)
    monkeypatch.setattr(ie, "check_cap", lambda root: (101, 100, -1))
    with pytest.raises(SystemExit, match="headroom -1"):
        ie.write_package(ROOT, tmp_path / "x", "0" * 40, "valid/branch")


def test_manual_registration_is_the_runbooks_written_half():
    text = "\n".join(ie.MANUAL_REGISTER)
    assert "make release-evidence-register" in text
    assert "tests/test_repro_record.py" in text
    assert "tests/test_repro_runs.py" in text
    assert "docs/DECISIONS.md" in text
    assert "not copied" in text
    assert text.index("By hand") < text.index("evidence-commit")


def _write_json(path: Path, body: dict) -> None:
    path.write_text(json.dumps(body, indent=1) + "\n")


def _predictions(out: Path, commit: str, **order_updates) -> None:
    _write_json(
        out / ie.HOLDER_PREDICTION,
        {
            "schema": "lacuna-release-holder-prevalidate/2",
            "question": "predict",
            "commit": commit,
            "verdict": "nothing stale found",
            "tests": {"pass_at_the_commit_and_fail_at_the_made_up_holder": []},
        },
    )
    order = {
        "schema": "lacuna-evidence-order/1",
        "question": "predict",
        "commit": commit,
        "depth": None,
        "verdict": "every made-up record can be placed",
        "new": [],
        "outside": [],
        "registering_commands_failed": [],
        "placements_over_tree_limit": [],
        "flipped": {},
    }
    order.update(order_updates)
    _write_json(out / ie.ORDER_PREDICTION, order)


def test_exact_prediction_gate_passes_only_the_two_required_verdicts(tmp_path):
    commit = "a" * 40
    _predictions(tmp_path, commit)
    summary = ie.check_prediction_files(tmp_path, commit)
    assert summary["verdict"] == "pass"
    checked = json.loads((tmp_path / "predictions.checked.json").read_text())
    assert (
        checked["files"][ie.HOLDER_PREDICTION]["bytes"]
        == (tmp_path / ie.HOLDER_PREDICTION).stat().st_size
    )

    _predictions(tmp_path, commit, flipped={"tests/test_x.py::test_y": ["rig"]})
    summary = ie.check_prediction_files(tmp_path, commit)
    assert summary["verdict"] == "fail"
    assert any("flipped is not empty" in p for p in summary["problems"])
    _predictions(tmp_path, commit, depth=1)
    summary = ie.check_prediction_files(tmp_path, commit)
    assert any("depth is 1, not all" in p for p in summary["problems"])


def test_exact_sweep_gate_requires_this_head_a_holder_and_no_stale_test(tmp_path):
    head = "b" * 40
    body = {
        "schema": "lacuna-release-holder-prevalidate/2",
        "question": "sweep",
        "commit": head,
        "is_a_holder": True,
        "verdict": "nothing stale found",
        "tests": {"failing": []},
    }
    _write_json(tmp_path / ie.SWEEPS["h1"], body)
    assert ie.check_sweep_file(tmp_path, "h1", head) == []
    body["verdict"] = "stale"
    _write_json(tmp_path / ie.SWEEPS["h1"], body)
    problems = ie.check_sweep_file(tmp_path, "h1", head)
    assert any("verdict is 'stale'" in p for p in problems)


def test_commands_shell_has_exact_prediction_gates_logging_and_rollback(tmp_path):
    text = ie.commands_sh(fake_package())
    script = tmp_path / "commands.sh"
    script.write_text(text)
    subprocess.run(["sh", "-n", str(script)], check=True)
    for needle in (
        'make release-holder-predict "PREVALIDATE_ARGS=--out=$PKG/pre-holder-prediction.json"',
        "make evidence-order-predict "
        '"EVIDENCE_ORDER_ARGS=--depth all --out=$PKG/evidence-order-prediction.json"',
        'uv run python scripts/integration_endgame.py check-predictions "$PKG"',
        'uv run python scripts/integration_endgame.py check-sweep "$PKG" h1',
        'uv run python scripts/integration_endgame.py check-sweep "$PKG" h2',
        "uv run python scripts/integration_endgame.py expect-stage final",
        "need_done pre-holder-prediction",
        "need_done validate-holder-1",
        "need_done push-holder-2",
        "need_done observe-holder-2",
        "make release-holder\n  cap\n  write_state h1",
        'make post-holder-record RUN="$RUN"\n  cap\n  write_state observation',
        "ordinary-broad-validation) phase_ordinary_broad_validation ;;",
        "LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q",
        "uv run pytest -q tests/test_decisions_cited.py",
        'write_done "$1"',
        "rollback-c) phase_rollback c ;;",
        "rollback-h1) phase_rollback h1 ;;",
        "rollback-evidence) phase_rollback evidence ;;",
        "rollback-h2) phase_rollback h2 ;;",
        'log_base="$PKG/logs/$phase_name-$(date -u +%Y%m%dT%H%M%SZ)"',
        'uv run python scripts/serial_gate_custody.py pack "$PKG/serial-gate-custody"',
        "--provenance-kind runner_observed_endpoint",
        'test -z "$(git status --porcelain)" && clean_before=true',
        '--tracked-files-changed "$tracked_changed"',
        "$clean_before_arg",
        "measured_tree=$(git rev-parse 'HEAD^{tree}')",
        "trap endgame_exit EXIT",
    ):
        assert needle in text
    assert "git reset --hard" not in text  # rollback is implemented and checked in Python
    assert "git push --force" not in text and "--force-with-lease" not in text


def test_package_json_declares_the_exact_gates_and_rollback_contract():
    pkg = ie.package(ROOT, "0" * 40, "hillclimb/w20/test")
    assert pkg["machine_gates"]["pre_holder"][0] == "clean C on the prepared branch"
    assert any(
        "every made-up record can be placed" in x for x in pkg["machine_gates"]["pre_holder"]
    )
    assert pkg["rollback"]["commands"] == {
        name: f"sh commands.sh rollback-{name}" for name in ie.ROLLBACK_TARGETS
    }
    assert "never force-pushes" in pkg["rollback"]["publication_rule"]
    assert "commits.patch" in pkg["rollback"]["preservation_rule"]


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _toy_repo(tmp_path: Path) -> tuple[Path, str, str, Path]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "integration/test")
    _git(repo, "config", "user.name", "Endgame Test")
    _git(repo, "config", "user.email", "endgame@example.invalid")
    (repo / "docs").mkdir()
    (repo / "docs/REPRODUCE.md").write_text("base\n")
    (repo / "docs/CI-RUNS.md").write_text("base\n")
    (repo / "README.md").write_text("base\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "c")
    c = _git(repo, "rev-parse", "HEAD")
    out = tmp_path / "package"
    ie.write_package(repo, out, c, "integration/test")
    records = repo / "artifacts/release"
    records.mkdir(parents=True)
    (records / "manifest.json").write_text('{"toy": "manifest"}\n')
    (records / "rehearsal.json").write_text('{"toy": "rehearsal"}\n')
    _git(repo, "add", "artifacts/release/manifest.json", "artifacts/release/rehearsal.json")
    _git(repo, "commit", "-q", "-m", "h1")
    h1 = _git(repo, "rev-parse", "HEAD")
    (out / "h1").write_text(h1 + "\n")
    return repo, c, h1, out


def test_rollback_preserves_and_removes_only_local_endgame_work(tmp_path, monkeypatch):
    repo, c, h1, out = _toy_repo(tmp_path)
    committed = repo / "tests/fixtures/repro/rig_smoke_committed.json"
    committed.parent.mkdir(parents=True)
    committed.write_text('{"toy": "committed"}\n')
    _git(repo, "add", "tests/fixtures/repro/rig_smoke_committed.json")
    _git(repo, "commit", "-q", "-m", "evidence")
    evidence = _git(repo, "rev-parse", "HEAD")
    (out / "evidence").write_text(evidence + "\n")
    (out / "done-evidence-commit").write_text(f"evidence-commit {evidence}\n")
    (repo / "docs/CI-RUNS.md").write_text("manual registration edit\n")
    record = repo / "tests/fixtures/repro/rig_smoke_toy.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text('{"toy": true}\n')
    monkeypatch.setattr(ie, "remote_branch_tip", lambda *args: None)
    ie.verify_rollback_target(repo, out, "evidence", evidence, c)

    rollback = ie.rollback_package(repo, out, "h1")

    assert _git(repo, "rev-parse", "HEAD") == h1
    assert _git(repo, "status", "--porcelain") == ""
    assert rollback["target"] == h1 and rollback["head_before"] == evidence
    keep = (
        Path(rollback["rollback_dir"])
        if "rollback_dir" in rollback
        else next((out / "rollback").iterdir())
    )
    assert (keep / "commits.patch").read_bytes()
    assert json.loads((keep / "rollback.json").read_text())["untracked"][0]["path"].endswith(
        "rig_smoke_toy.json"
    )
    assert (keep / "untracked/tests/fixtures/repro/rig_smoke_toy.json").is_file()
    assert not record.exists()
    assert not (out / "evidence").exists()
    assert not (out / "done-evidence-commit").exists()
    assert rollback["done_markers_removed"]["done-evidence-commit"].startswith("evidence-commit ")


def test_rollback_targets_are_roles_not_bare_hashes(tmp_path):
    repo, c, h1, out = _toy_repo(tmp_path)
    record = repo / "tests/fixtures/repro/rig_smoke_committed.json"
    record.parent.mkdir(parents=True)
    record.write_text('{"toy": "committed"}\n')
    _git(repo, "add", "tests/fixtures/repro/rig_smoke_committed.json")
    _git(repo, "commit", "-q", "-m", "evidence")
    evidence = _git(repo, "rev-parse", "HEAD")
    (out / "evidence").write_text(evidence + "\n")
    for name in ("manifest.json", "rehearsal.json"):
        path = repo / "artifacts/release" / name
        path.write_text(path.read_text() + "again\n")
    _git(repo, "add", "artifacts/release/manifest.json", "artifacts/release/rehearsal.json")
    _git(repo, "commit", "-q", "-m", "h2")
    h2 = _git(repo, "rev-parse", "HEAD")

    ie.verify_rollback_target(repo, out, "h1", h1, c)
    ie.verify_rollback_target(repo, out, "evidence", evidence, c)
    ie.verify_rollback_target(repo, out, "h2", h2, c)
    with pytest.raises(SystemExit, match="not H2"):
        ie.verify_rollback_target(repo, out, "h2", evidence, c)


def test_rollback_refuses_unpublished_guesswork_and_unrelated_work(tmp_path, monkeypatch):
    repo, _c, h1, out = _toy_repo(tmp_path)
    (repo / "README.md").write_text("moved\n")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "after h1")
    head = _git(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(ie, "remote_branch_tip", lambda *args: head)
    with pytest.raises(SystemExit, match="remote branch tip"):
        ie.rollback_package(repo, out, "h1")
    assert _git(repo, "rev-parse", "HEAD") == head

    monkeypatch.setattr(ie, "remote_branch_tip", lambda *args: None)
    (repo / "src").mkdir()
    (repo / "src/unrelated.py").write_text("not evidence\n")
    with pytest.raises(SystemExit, match="outside the release/evidence"):
        ie.rollback_package(repo, out, "h1")
    assert _git(repo, "rev-parse", "HEAD") == head
    assert (repo / "src/unrelated.py").is_file()


def test_endpoint_custody_manifest_is_portable_and_refuses_tampering(tmp_path):
    repo, _c, _h1, out = _toy_repo(tmp_path)
    env = dict(os.environ, ENDGAME_LOGGED="1")
    run = subprocess.run(["sh", str(out / "commands.sh")], cwd=repo, capture_output=True, env=env)
    assert run.returncode == 2
    logs, manifest = out / "logs", out / "logs" / "SHA256SUMS"
    log = next(logs.glob("usage-*.log"))
    meta = Path(str(log) + ".meta")
    body = json.loads(meta.read_bytes())
    assert body["schema"] == ie.CUSTODY_SCHEMA and body["exit"] == 2
    assert body["schema"] == "lacuna-endpoint-custody-index/2"
    assert body["boundary"] == ie.CUSTODY_BOUNDARY
    assert body["evidence"] == ie.CUSTODY_EVIDENCE
    assert body["evidence"]["evidence_ceiling"] == "endpoint_only"
    assert body["evidence"]["transient_edit_revert"] == "not excluded"
    assert body["evidence"]["external_monitor"] == "none claimed"
    assert body["evidence"]["establishes_continuous_integrity"] is False
    assert len(list(logs.iterdir())) == 3
    assert len(manifest.read_text().splitlines()) == 2
    rows, problems = ie.custody_check(out)
    assert (problems, [x[1] for x in rows]) == ([], [body])
    assert ie.main(["check", str(out)]) == 0

    moved = tmp_path / "moved"
    shutil.copytree(out, moved)
    assert ie.custody_check(moved)[1] == []
    moved_log = moved / "logs" / log.name
    original = log.read_bytes()
    moved_log.write_bytes(original + b"x")
    assert any("do not match" in x for x in ie.custody_check(moved)[1])

    duplicated = tmp_path / "duplicated-keys"
    shutil.copytree(out, duplicated)
    duplicated_meta = duplicated / "logs" / meta.name
    key = b'"schema":"lacuna-endpoint-custody-index/2",'
    duplicated_meta.write_bytes(duplicated_meta.read_bytes().replace(key, key + key[:-1] + b",", 1))
    assert any("duplicate JSON object key 'schema'" in x for x in ie.custody_check(duplicated)[1])

    altered = dict(body, boundary="continuous monitoring")
    assert not ie.custody_meta_sound(altered)
    upgraded = dict(body, evidence=dict(body["evidence"], transient_edit_revert="excluded"))
    assert not ie.custody_meta_sound(upgraded)
    monitored = dict(body, evidence=dict(body["evidence"], external_monitor="independent"))
    assert not ie.custody_meta_sound(monitored)
    secret = b"sk-" + b"x" * 24 + b"\n"
    log.write_bytes(secret)
    old = hashlib.sha256(original).hexdigest()
    manifest.write_text(manifest.read_text().replace(old, hashlib.sha256(secret).hexdigest(), 1))
    assert any("key-shaped" in x for x in ie.custody_check(out)[1])
    (logs / "extra.log").write_text("x\n")
    assert any("unindexed" in x for x in ie.custody_check(out)[1])


BLOCKER = ROOT / "tests" / "fixtures" / "release" / "endgame_serial_validation_blocker.json"


def blocker_body() -> dict:
    text = BLOCKER.read_text()
    assert egp.compressed_findings(text, str(BLOCKER)) == []
    body = egp.load_compressed_json(text, str(BLOCKER))
    assert text == egp.dumps_compressed(body)
    return body


def test_wave26_blocker_binds_input_serial_correction_and_static_wiring():
    body = blocker_body()
    assert body["schema"] == "lacuna-endgame-serial-validation-blocker/6"
    assert body["decision"] == "D356"
    assert body["correction_decision"] == "D359"
    assert body["successor_correction_decision"] == "D370"
    candidate = body["candidate"]
    assert candidate["commit"] == "60595eb804421df30e65e070de9f3e912b98670b"
    assert candidate["tree"] == "ca0adfc8fe7f03b2514e00c29e65690a00623313"
    assert candidate["verifier_reported_serial_gate"] == "unrun_at_final_wave26_head"
    assert candidate["integration_observed_serial_gate"] == (
        "passed_by_wave27_worker_tree_empty_commit"
    )
    assert candidate["integration_observed_serial_gate_commit"] == (
        "fc2777c8bad6b184a8ca1a4b8752853116bec1ec"
    )
    assert candidate["verifier_reported_release_ready"] is False
    assert "not the literal serial gate" in candidate["verifier_reported_hosted_validation"]
    gate = body["serial_gate"]
    assert gate["command"] == ie.SERIAL_GATE
    assert gate["required_before"] == "pre-holder-prediction"
    assert gate["green_evidence_at_candidate"] is True
    assert gate["green_evidence_commit"] == "fc2777c8bad6b184a8ca1a4b8752853116bec1ec"
    assert "wave-26 input tree only" in gate["green_evidence_scope"]
    assert gate["red_evidence_at_candidate"] is False
    assert "endpoint provenance only" in gate["red_at_candidate_scope"]
    assert gate["run_at_candidate_by_this_lane"] is False
    assert gate["run_at_candidate_by_integrated_serial_lane"] is True
    assert gate["final_wave27_tree_serial_gate"] == (
        "passed_at_4471c53_by_independent_verifier_after_integration"
    )
    assert gate["final_wave27_tree_green_evidence"] is True
    assert (
        "4471c537f36437fa9a1c8659d79f95faeebaa47c" in gate["final_wave27_tree_green_evidence_scope"]
    )
    assert gate["final_wave28_tree_serial_gate"] == (
        "passed_at_e0a31ef_by_independent_verifier_after_integration"
    )
    assert gate["final_wave28_tree_green_evidence"] is True
    assert (
        "e0a31ef65a1fb1121319c2bbc75e93b991b1a575" in gate["final_wave28_tree_green_evidence_scope"]
    )
    assert gate["successor_tree_serial_gate"] == "reowed_by_any_commit_after_e0a31ef"
    assert gate["successor_tree_green_evidence_at_correction"] is False
    assert gate["hosted_or_parallel_shares_substitute"] is False
    wiring = body["wiring_probe"]
    assert wiring["commit"] == candidate["commit"]
    assert wiring["package_schema"] == ie.SCHEMA and wiring["phases"] == len(ie.PHASES)
    assert wiring["ordinary_broad_validation_command"] == ie.SERIAL_GATE
    assert wiring["ordinary_before_pre_holder"] is True
    assert wiring["package_write_exit"] == wiring["package_check_exit"] == 0
    assert wiring["commands_sh_syntax_exit"] == 0 and wiring["phase_execution_started"] is False


def test_wave26_blocker_is_nonexecution_provenance_never_release_evidence():
    body = blocker_body()
    assert set(body["executed"]) == {
        "serial_gate",
        "repair_gates_phase",
        "pre_holder_prediction",
        "holder_creation",
        "holder_validation",
        "evidence_run",
        "evidence_commit",
        "push_phase",
        "hosted_observation",
        "release_action",
    }
    assert body["executed"]["serial_gate"] is True
    assert "not execution of the emitted endgame package" in body["executed_scope"]
    assert not any(v for k, v in body["executed"].items() if k != "serial_gate")
    assert set(body["evidence_claims"]) == {
        "ordinary_head_serial_passed",
        "ordinary_head_serial_failed",
        "holder_prediction_passed",
        "holder_created",
        "holder_validated",
        "evidence_renewed",
        "release_ready",
    }
    assert body["evidence_claims"]["ordinary_head_serial_passed"] is True
    assert not any(
        v for k, v in body["evidence_claims"].items() if k != "ordinary_head_serial_passed"
    )
    assert "wave-26 input tree" in body["evidence_claims_scope"]
    assert "4471c537f36437fa9a1c8659d79f95faeebaa47c" in body["evidence_claims_scope"]
    assert "e0a31ef65a1fb1121319c2bbc75e93b991b1a575" in body["evidence_claims_scope"]
    assert "none is release evidence" in body["evidence_claims_scope"]
    assert body["exact_blocker"]["kind"] == (
        "serial_gate_green_evidence_absent_at_successor_tree_after_e0a31ef"
    )
    assert "wave-26 input-tree serial debt is closed" in body["exact_blocker"]["detail"]
    assert "every further commit re-owes" in body["exact_blocker"]["detail"]
    scope = body["worker_scope"]
    assert scope["lane_begins_heavy_allowed"] is False
    assert scope["broad_serial_pytest_permitted_in_worker_phase"] is False
    assert scope["serial_gate_started"] is False
    recon = body["integration_reconciliation"]
    assert recon["input_head_serial_gate"] == "passed_after_wave26_verifier_by_wave27_worker"
    assert recon["input_head_green_evidence"] is True
    assert recon["input_tree_differs_from_positive_serial_tree"] is True
    assert recon["input_tree_differs_from_wave26_positive_serial_tree"] is False
    assert recon["input_serial_debt_closed_as_endpoint_provenance"] is True
    assert recon["final_wave27_integrated_tree_serial_gate"] == (
        "passed_at_4471c53_by_independent_verifier_after_integration"
    )
    assert recon["final_wave27_integrated_tree_green_evidence"] is True
    assert (
        "not successor-tree validation"
        in recon["final_wave27_integrated_tree_green_evidence_scope"]
    )
    assert recon["final_wave28_integrated_tree_serial_gate"] == (
        "passed_at_e0a31ef_by_independent_verifier_after_integration"
    )
    assert recon["final_wave28_integrated_tree_green_evidence"] is True
    assert (
        "not successor-tree validation"
        in recon["final_wave28_integrated_tree_green_evidence_scope"]
    )
    assert recon["successor_tree_serial_gate"] == "reowed_by_any_commit_after_e0a31ef"
    assert recon["successor_tree_green_evidence_at_correction"] is False
    assert recon["hosted_or_parallel_shares_substitute"] is False
    assert recon["hosted_strict_shares_are_endpoint_validation_only"] is True
    assert recon["edit_and_revert"] == "not excluded"
    assert "release publication remains blocked" in recon["holder_or_release_implication"]
    prior = recon["prior_reconciliation"]
    assert prior["serial_retake_commit"] == "764e53d6dc05f06cb3a4739fe26a0375fc1be00c"
    assert prior["serial_retake_raw_log_sha256"] == (
        "025903932907552f45392930249487900ea414679bbdbd1fc4aa5dba124a160e"
    )
    assert prior["serial_retake_pytest_output_sha256"] == (
        "4e080c77f73870c70e23e1f572f1e263d2fda7e2b447257d24042223a073ebea"
    )
    assert prior["serial_retake_tracked_files_changed"] == 0
    assert prior["serial_retake_tree_empty"] is True
    assert "not continuous integrity evidence" in prior["serial_retake_custody"]
    assert prior["candidate_red_negative_provenance"] is True
    assert prior["candidate_red_summary"] == (
        "1 failed, 3679 passed, 20 skipped, 8 warnings in 3856.70s (1:04:16)"
    )
    assert prior["outer_failure"] == (
        "tests/test_mutations_in_validate.py::test_every_dataset_mutation_test_runs_once_and_passes_in_shares"
    )
    assert prior["inner_failure"] == (
        "tests/test_dataset_mutations.py::test_raw_runs_on_disk_change_nothing"
    )
    assert prior["isolation_repair_commit"] == "93099040aed979406486b66dfee1ff1da254835f"
    assert prior["final_integrated_head_serial_gate"] == "unrun_when_reconciled"
    assert prior["final_integrated_head_green_evidence"] is False
    assert prior["edit_and_revert"] == "not excluded"
    renewal = body["renewal_of_prior_blocker"]
    assert renewal["prior_schema"] == "lacuna-endgame-serial-validation-blocker/2"
    assert renewal["prior_candidate_commit"] == "44a0483bd3d96afe0ebeb309ac8c1a65e71ffbc0"
    assert renewal["current_candidate_is_prior_candidate"] is False
    assert "one compressed fixture rewritten in place" in renewal["byte_conservative_form"]
    logs = body["durable_worker_logs"]
    assert {x["path"] for x in logs} >= {"package/package.json", "package/commands.sh"}
    assert all(len(x["sha256"]) == 64 and x["sha256"].islower() for x in logs)
    entry = (ROOT / "docs" / "DECISIONS.md").read_text().split("**D356.", 1)[1]
    assert "compressed fixture" in entry
    assert "superseded before integration" in entry
    assert "Release publication remains blocked" in entry


def test_wave27_verifier_serial_correction_is_exact_endpoint_and_never_release():
    body = blocker_body()
    correction = body["wave27_final_tree_serial_validation"]
    assert correction["schema"] == "lacuna-wave27-final-tree-serial-validation/1"
    assert correction["corrects_decision"] == "D357"
    assert correction["corrected_by_decision"] == "D359"
    assert correction["verifier_report"] == "hillclimb-notes/w27-reports/lacuna-verifier.md"
    assert correction["verifier_report_sha256"] == (
        "e6098222580cd5aa5e0b61f243e0347dbfa485cf4bc40659a901845112769c7b"
    )
    assert correction["commit"] == "4471c537f36437fa9a1c8659d79f95faeebaa47c"
    assert correction["tree"] == "19dc8b0bc86c08823df0d9a7336a3512af99c40a"
    assert correction["command"] == ie.SERIAL_GATE
    assert correction["exit_code"] == 0
    assert correction["pytest_summary"] == "3703 passed, 20 skipped, 8 warnings in 2931.78 s"
    assert correction["dataset_mutation_summary"] == (
        "499 passed, 0 skipped, all 499 collected, 1 share, 675 s"
    )
    assert correction["log_sha256"] == (
        "7f0a9c5edf3af15ec71d95d270a42ff1cec17c896a7023d071d1d0557e94233e"
    )
    assert correction["head_clean_before_and_after"] is True
    assert "4471c537f36437fa9a1c8659d79f95faeebaa47c" in correction["validation_scope"]
    assert "19dc8b0bc86c08823df0d9a7336a3512af99c40a" in correction["validation_scope"]
    for key in (
        "holder_validation",
        "release_evidence",
        "release_ready",
        "continuous_integrity_evidence",
    ):
        assert correction[key] is False
    assert correction["edit_and_revert"] == "not excluded"
    assert "outside the tracked tree" in correction["provenance_custody"]
    assert "including the commit carrying this correction" in correction["successor_tree_scope"]
    assert "not holder validation, release evidence, or release readiness" in body["interpretation"]
    entry = (ROOT / "docs" / "DECISIONS.md").read_text().split("**D359.", 1)[1]
    assert "Correction, not rewritten history" in entry
    assert "successor trees re-owe" in entry
    assert "release publication remains blocked" in entry


def test_wave28_verifier_serial_correction_is_exact_endpoint_and_never_release():
    body = blocker_body()
    correction = body["wave28_final_tree_serial_validation"]
    assert correction["schema"] == "lacuna-wave28-final-tree-serial-validation/1"
    assert correction["corrects_decision"] == "D369"
    assert correction["corrected_by_decision"] == "D370"
    assert correction["verifier_report"] == "lacuna-w28-verifier.md"
    assert correction["verifier_report_sha256"] == (
        "7f6344a6881d80f95dea510de3bf38e08e087f2c1316c41a58d55fbd3b58befc"
    )
    commit = "e0a31ef65a1fb1121319c2bbc75e93b991b1a575"
    tree = "9aad05dc134bcad8871ab75d8e96bd4fd1a0de72"
    assert correction["commit"] == commit and correction["tree"] == tree
    assert _git(ROOT, "show", "-s", "--format=%T", commit) == tree
    assert correction["command"] == ie.SERIAL_GATE
    assert correction["interpreter_selection"] == "UV_PYTHON=3.11"
    assert correction["exit_code"] == 0
    assert correction["pytest_summary"] == "3748 passed, 20 skipped, 8 warnings in 2893.24 s"
    assert correction["dataset_mutation_summary"] == (
        "499 passed, 0 skipped, all 499 collected, 1 share, 664 s"
    )
    assert correction["log_sha256"] == (
        "58bdfe77324a25ade96bcfe195c56372775b45ec6ab1bbce1499bd0347cb9e84"
    )
    assert correction["head_clean_before_and_after"] is True
    assert commit in correction["validation_scope"] and tree in correction["validation_scope"]
    for key in (
        "holder_validation",
        "release_evidence",
        "release_ready",
        "continuous_integrity_evidence",
        "serial_gate_custody_package",
    ):
        assert correction[key] is False
    assert correction["edit_and_revert"] == "not excluded"
    assert "neither red nor green" in correction["superseded_incomplete_runs"]
    assert "outside the tracked tree" in correction["provenance_custody"]
    assert "including the commit carrying this correction" in correction["successor_tree_scope"]
    for holder in (body["serial_gate"], body["integration_reconciliation"]):
        assert holder["successor_tree_green_evidence_at_correction"] is False
    log = (ROOT / "docs" / "DECISIONS.md").read_text()
    entry = log.split("**D370.", 1)[1].split("\n**D", 1)[0]
    assert "Correction, not rewritten history" in entry
    assert "successor trees re-owe" in entry
    assert "including the commit carrying this correction, re-owes" in entry
    assert "release publication remains blocked" in entry
    assert correction["verifier_report_sha256"] in entry
    assert f"`{correction['pytest_summary']}`" in entry
    stale = log.split("**D369.", 1)[1].split("\n**D", 1)[0]
    assert "The serial ordinary-head gate is unrun at this tree as this entry is written" in stale


def test_wave25_positive_serial_provenance_is_tree_empty_and_commit_bound():
    body = blocker_body()
    recon = body["integration_reconciliation"]
    pos = recon["wave25_positive_serial_provenance"]
    assert pos["outcome"] == "exit 0"
    assert pos["tracked_files_changed"] == 0 and pos["tree_empty"] is True
    assert pos["release_evidence"] is False
    assert "not continuous integrity evidence" in pos["custody"]
    assert "wave-25 tree only" in pos["validation_scope"]
    commit = pos["commit"]
    assert _git(ROOT, "show", "-s", "--format=%P", commit) == pos["measured_commit"]
    assert _git(ROOT, "show", "-s", "--format=%T", commit) == pos["measured_tree"]
    assert _git(ROOT, "show", "-s", "--format=%T", pos["measured_commit"]) == pos["measured_tree"]
    input_head = recon["input_integrated_head"]
    input_tree = _git(ROOT, "show", "-s", "--format=%T", input_head)
    assert input_tree == recon["input_integrated_tree"] == body["candidate"]["tree"]
    assert input_tree != pos["measured_tree"]
    message = _git(ROOT, "show", "-s", "--format=%B", commit)
    for key in (
        "valid_raw_log_sha256",
        "valid_pytest_output_sha256",
        "invalid_rehearsal_raw_log_sha256",
        "invalid_rehearsal_pytest_output_sha256",
    ):
        assert pos[key] in message


def test_wave26_positive_serial_provenance_is_tree_empty_and_commit_bound():
    body = blocker_body()
    recon = body["integration_reconciliation"]
    pos = recon["wave26_positive_serial_provenance"]
    assert pos["outcome"] == "exit 0"
    assert pos["tracked_files_changed"] == 0 and pos["tree_empty"] is True
    assert pos["release_evidence"] is False and pos["holder_validation"] is False
    assert pos["edit_and_revert"] == "not excluded"
    assert "not continuous integrity evidence" in pos["custody"]
    assert "wave-26 input tree only" in pos["validation_scope"]
    assert pos["pytest_summary"] == ("3694 passed, 20 skipped, 8 warnings in 4282.09s (1:11:22)")
    assert pos["dataset_mutation_composition"] == (
        "499 passed, 0 skipped, all 499 collected, in 1 shares, 1740 s"
    )
    assert pos["environment"] == {
        "python": "CPython 3.11.18",
        "numpy": "2.4.6",
        "scipy": "1.17.1",
        "pytest": "9.1.1",
    }
    commit = pos["commit"]
    assert commit == "fc2777c8bad6b184a8ca1a4b8752853116bec1ec"
    assert _git(ROOT, "show", "-s", "--format=%P", commit) == pos["measured_commit"]
    assert _git(ROOT, "show", "-s", "--format=%T", commit) == pos["measured_tree"]
    assert _git(ROOT, "show", "-s", "--format=%T", pos["measured_commit"]) == pos["measured_tree"]
    input_head = recon["input_integrated_head"]
    input_tree = _git(ROOT, "show", "-s", "--format=%T", input_head)
    assert input_tree == recon["input_integrated_tree"] == body["candidate"]["tree"]
    assert input_tree == pos["measured_tree"]
    message = _git(ROOT, "show", "-s", "--format=%B", commit)
    for key in (
        "pytest_output_sha256",
        "result_facts_sha256",
        "environment_facts_sha256",
        "runner_metadata_sha256",
        "postflight_sha256",
        "pre_commit_residue_index_sha256",
    ):
        assert pos[key] in message
    assert pos["pytest_summary"] in message
