"""Portable serial-gate custody is byte-exact and every later commit re-owes the gate."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import serial_gate_custody as sgc  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def toy_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "Test")
    (repo / "README.md").write_text("toy\n")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "initial")
    commit = _git(repo, "rev-parse", "HEAD")
    tree = _git(repo, "rev-parse", "HEAD^{tree}")
    return repo, commit, tree


def write_log(tmp_path: Path, text: str = "3703 passed, 20 skipped\n") -> Path:
    log = tmp_path / "serial.log"
    log.write_text(text)
    return log


def pack_at(repo: Path, out: Path, log: Path, commit: str, tree: str, **updates) -> dict:
    options = {
        "log": log,
        "measured_commit": commit,
        "measured_tree": tree,
        "head_before": commit,
        "head_after": commit,
        "clean_before": True,
        "clean_after": True,
        "tracked_files_changed": 0,
        "exit_code": 0,
        "provenance_kind": "runner_observed_endpoint",
        "started_utc": "2026-12-09T00:00:00Z",
        "ended_utc": "2026-12-09T00:00:01Z",
        "environment": {"python": "CPython"},
    }
    options.update(updates)
    return sgc.pack_package(repo, out, **options)


def test_package_round_trips_after_copying_and_refuses_tampering(tmp_path):
    repo, commit, tree = toy_repo(tmp_path)
    out = tmp_path / "custody"
    meta = pack_at(repo, out, write_log(tmp_path), commit, tree)
    assert meta["schema"] == sgc.SCHEMA
    assert meta["command"] == sgc.SERIAL_GATE
    assert meta["boundary"] == sgc.BOUNDARY
    assert meta["claims"]["continuous_integrity"] is False
    assert meta["claims"]["edit_and_revert"] == "not excluded"
    checked, problems = sgc.check_package(repo, out)
    assert problems == [] and checked == meta
    rows = (out / "SHA256SUMS").read_text().splitlines()
    assert len(rows) == 2
    assert rows[0].endswith("  custody.json")
    assert rows[1].endswith("  payloads/serial-gate.log")

    moved = tmp_path / "moved"
    shutil.copytree(out, moved)
    assert sgc.check_package(repo, moved)[1] == []

    tampered = tmp_path / "tampered"
    shutil.copytree(out, tampered)
    log = tampered / "payloads" / "serial-gate.log"
    log.write_bytes(log.read_bytes() + b"x")
    assert any("do not match" in p for p in sgc.check_package(repo, tampered)[1])

    altered = tmp_path / "altered"
    shutil.copytree(out, altered)
    body = json.loads((altered / "custody.json").read_text())
    body["claims"]["continuous_integrity"] = True
    (altered / "custody.json").write_text(json.dumps(body))
    assert any("claims" in p for p in sgc.check_package(repo, altered)[1])

    extra = tmp_path / "extra"
    shutil.copytree(out, extra)
    (extra / "payloads" / "unindexed.txt").write_text("x")
    assert any("exactly the same set" in p for p in sgc.check_package(repo, extra)[1])


def test_reowing_is_zero_only_at_the_exact_clean_measured_commit(tmp_path):
    repo, commit, tree = toy_repo(tmp_path)
    out = tmp_path / "custody"
    pack_at(repo, out, write_log(tmp_path), commit, tree)
    report = sgc.reowing_report(repo, out)
    assert report["status"] == "covered_endpoint_only"
    assert report["reasons"] == []
    assert report["measurement"] == {
        "commit": commit,
        "tree": tree,
        "provenance_kind": "runner_observed_endpoint",
        "command": sgc.SERIAL_GATE,
    }
    assert sgc.main(["reowing", str(out), "--repo", str(repo)]) == 0

    (repo / "untracked.txt").write_text("dirty\n")
    report = sgc.reowing_report(repo, out)
    assert report["status"] == "reowed"
    assert "worktree_not_endpoint_clean" in report["reasons"]
    (repo / "untracked.txt").unlink()

    _git(repo, "commit", "-q", "--allow-empty", "-m", "tree empty provenance")
    report = sgc.reowing_report(repo, out)
    assert report["status"] == "reowed"
    assert "head_moved" in report["reasons"]
    assert "tree_moved" not in report["reasons"]
    assert report["same_tree_as_measurement"] is True
    assert "even a tree-empty later commit" in report["rule"]


def test_tree_empty_provenance_commit_is_described_but_does_not_carry_coverage(tmp_path):
    repo, commit, tree = toy_repo(tmp_path)
    _git(repo, "commit", "-q", "--allow-empty", "-m", "provenance")
    provenance = _git(repo, "rev-parse", "HEAD")
    out = tmp_path / "custody"
    pack_at(
        repo,
        out,
        write_log(tmp_path),
        commit,
        tree,
        provenance_kind="tree_empty_provenance_commit",
        provenance_commit=provenance,
    )
    meta, problems = sgc.check_package(repo, out)
    assert problems == []
    assert meta["provenance"] == {
        "kind": "tree_empty_provenance_commit",
        "commit": provenance,
        "self_authenticating": False,
    }
    report = sgc.reowing_report(repo, out)
    assert report["status"] == "reowed"
    assert report["reasons"] == ["head_moved"]


def test_red_or_invalid_custody_is_reowed_and_never_coverage(tmp_path):
    repo, commit, tree = toy_repo(tmp_path)
    red = tmp_path / "red"
    pack_at(repo, red, write_log(tmp_path, "1 failed\n"), commit, tree, exit_code=1)
    report = sgc.reowing_report(repo, red)
    assert report["status"] == "reowed"
    assert report["reasons"] == ["serial_gate_exit_not_zero"]
    assert sgc.main(["reowing", str(red), "--repo", str(repo), "--json"]) == 1

    missing = sgc.reowing_report(repo, tmp_path / "missing")
    assert missing["status"] == "reowed"
    assert "no_valid_portable_custody" in missing["reasons"]
    assert missing["custody_problems"]


def test_packaging_refuses_key_shaped_or_home_path_bytes(tmp_path):
    repo, commit, tree = toy_repo(tmp_path)
    key_log = write_log(tmp_path, ("sk-" + "x" * 24) + "\n")
    with pytest.raises(sgc.CustodyError, match="key-shaped"):
        pack_at(repo, tmp_path / "key", key_log, commit, tree)

    home_log = write_log(tmp_path, "/home/" + "tester/work/serial.log\n")
    with pytest.raises(sgc.CustodyError, match="home-path"):
        pack_at(repo, tmp_path / "home", home_log, commit, tree)


def test_git_links_and_strict_endpoint_fields_are_verified(tmp_path):
    repo, commit, tree = toy_repo(tmp_path)
    log = write_log(tmp_path)
    with pytest.raises(sgc.CustodyError, match="measured_tree"):
        pack_at(repo, tmp_path / "bad-tree", log, commit, "0" * 40)
    with pytest.raises(sgc.CustodyError, match="head_after"):
        pack_at(repo, tmp_path / "bad-head", log, commit, tree, head_after="0" * 40)
    with pytest.raises(sgc.CustodyError, match="OUT exists"):
        out = tmp_path / "occupied"
        out.mkdir()
        (out / "x").write_text("x")
        pack_at(repo, out, log, commit, tree)
