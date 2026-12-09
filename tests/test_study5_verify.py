from __future__ import annotations

import json
import shutil
import sys
import tarfile
from pathlib import Path

from lacuna.rig.manifest import tree_hash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import study5_verify as v  # noqa: E402


def test_pin_matches_d100_and_analysis_metadata():
    pin = v.load_pin()
    assert pin["release"] == "v1.0.0rc1"
    assert pin["asset"] == "lacuna-study5-raw-runs.tar.gz"
    assert pin["sha256"] == "eadea62e8607a3491ff3be1f0a39ff9995a2671957fe1167d5de38384c2bb05a"
    confirm = json.loads((ROOT / "artifacts" / "study5" / "confirm.json").read_text())
    assert pin["analysis_commit"] == confirm["summarised_at"]["commit"]


def test_owner_repo_parses_ssh_and_https():
    assert v.owner_repo("git@github.com:caiotheodoro/lacuna.git") == "caiotheodoro/lacuna"
    assert v.owner_repo("https://github.com/caiotheodoro/lacuna.git") == "caiotheodoro/lacuna"
    assert v.release_url(v.load_pin(), "git@github.com:x/y.git") == (
        "https://github.com/x/y/releases/download/v1.0.0rc1/lacuna-study5-raw-runs.tar.gz"
    )


def make_toy_archive(tmp_path: Path) -> tuple[Path, Path, dict]:
    root = tmp_path / "payload" / "runs"
    folder = root / "s5-s0-000"
    folder.mkdir(parents=True)
    (folder / "a.txt").write_text("alpha")
    (folder / "b.txt").write_text("beta")
    archive = tmp_path / "toy.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root.parent, arcname="payload")
    digest = tree_hash(folder, [f for f in folder.rglob("*") if f.is_file()])
    seal = {"runs": {"s5-s0-000": digest}, "planned_and_not_made": []}
    return archive, root, seal


def test_unpack_uses_tar_gz_and_finds_the_s5_root(tmp_path):
    archive, root, _seal = make_toy_archive(tmp_path)
    assert v.unpack(archive, tmp_path / "unpacked") == (tmp_path / "unpacked" / "payload" / "runs")


def test_seal_check_accepts_a_matching_toy_archive(tmp_path):
    archive, root, seal = make_toy_archive(tmp_path)
    unpacked = v.unpack(archive, tmp_path / "unpacked")
    assert v.seal_problems(unpacked, seal) == []


def test_seal_check_reports_a_changed_file(tmp_path):
    archive, root, seal = make_toy_archive(tmp_path)
    unpacked = v.unpack(archive, tmp_path / "unpacked")
    (unpacked / "s5-s0-000" / "a.txt").write_text("changed")
    problems = v.seal_problems(unpacked, seal)
    assert len(problems) == 1
    assert "not the sealed" in problems[0]


def test_seal_check_reports_a_missing_run_folder(tmp_path):
    archive, _root, seal = make_toy_archive(tmp_path)
    unpacked = v.unpack(archive, tmp_path / "unpacked")
    shutil.rmtree(unpacked / "s5-s0-000")
    assert v.seal_problems(unpacked, seal) == ["s5-s0-000: missing"]


def test_a_missing_sealed_folder_fails_the_verify_entrypoint(tmp_path, capsys, monkeypatch):
    root = tmp_path / "payload" / "runs"
    present = root / "s5-s0-001"
    present.mkdir(parents=True)
    (present / "a.txt").write_text("present")
    archive = tmp_path / "missing-folder.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root.parent, arcname="payload")
    seal = {"runs": {"s5-s0-000": "0" * 64}, "planned_and_not_made": []}
    seal_path = tmp_path / "seal.json"
    seal_path.write_text(json.dumps(seal))
    pin = dict(v.load_pin())
    pin["sha256"] = v.sha256_file(archive)
    monkeypatch.setattr(v, "load_pin", lambda: pin)
    monkeypatch.setattr(v, "SEAL", seal_path)

    status = v.main(["--archive", str(archive), "--hashes-only", "--work", str(tmp_path / "work")])
    report = json.loads(capsys.readouterr().out)
    assert status == 1
    assert report["archive"]["is_the_pinned_one"] is True
    assert "s5-s0-000: missing" in report["seal"]["problems"]
    assert report["ok"] is False
    assert "rederived" not in report


def test_a_wrong_archive_sha256_is_refused_before_unpack_or_rederive(tmp_path, capsys):
    archive, _root, _seal = make_toy_archive(tmp_path)
    work = tmp_path / "verify-work"
    status = v.main(["--archive", str(archive), "--hashes-only", "--work", str(work)])
    report = json.loads(capsys.readouterr().out)
    assert status == 1
    assert report["archive"]["is_the_pinned_one"] is False
    assert report["ok"] is False
    assert "seal" not in report
    assert "rederived" not in report
    assert not (work / "unpacked").exists()


def test_compare_ignores_only_summarised_at_and_note():
    committed = {"note": "x", "summarised_at": {"commit": "old"}, "value": 1.0}
    derived = {"note": "y", "summarised_at": {"commit": "new"}, "value": 1.0 + 5e-10}
    assert v.differences(v.strip(committed), v.strip(derived)) == []
    derived["value"] = 1.1
    assert v.differences(v.strip(committed), v.strip(derived)) == ["/value: 1.0 != 1.1"]


def test_full_verify_is_not_run_offline_and_real_release_evidence_is_absent():
    # This branch creates only the machinery. It must not claim a successful network verification.
    assert not (ROOT / "artifacts" / "verify" / "study5-verify-report.json").exists()
