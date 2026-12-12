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


APPLEDOUBLE_MAGIC = bytes.fromhex("00051607")


def toy_inventory_setup(tmp_path: Path) -> tuple[Path, dict]:
    """A toy archive tree with one sealed run; (unpacked root, seal)."""
    archive, _root, seal = make_toy_archive(tmp_path)
    unpacked = tmp_path / "unpacked"
    runs = v.unpack(archive, unpacked)
    return unpacked, runs, seal


def test_clean_archive_inventories_no_contaminants(tmp_path):
    unpacked, runs, seal = toy_inventory_setup(tmp_path)
    inv = v.contaminant_inventory(unpacked)
    assert inv["certified_appledouble_sidecars"]["count"] == 0
    assert inv["uncertified_dot_underscore"]["count"] == 0
    assert inv["other_residue"]["count"] == 0
    assert inv["home_path_count"] == 0
    assert inv["key_shaped_counts"] == {}
    diag = v.cleaned_payload_copy_diagnostic(unpacked, runs, seal)
    assert diag["post_hoc"] is True
    assert "post hoc" in diag["statement"]
    assert diag["certified_sidecars_removed"] == 0
    assert diag["seal_problems_after_cleaning"] == []
    assert diag["strict_seal_problems_remain"] is False


def test_run_folder_certified_sidecar_is_inventoried_removed_and_strict_still_fails(tmp_path):
    unpacked, runs, seal = toy_inventory_setup(tmp_path)
    sidecar = runs / "s5-s0-000" / "._a.txt"
    sidecar.write_bytes(APPLEDOUBLE_MAGIC + b"xattr")
    # Strict semantics: the extra file breaks the seal before anything is removed.
    assert v.seal_problems(runs, seal) != []
    inv = v.contaminant_inventory(unpacked)
    assert inv["certified_appledouble_sidecars"]["count"] == 1
    assert inv["uncertified_dot_underscore"]["count"] == 0
    diag = v.cleaned_payload_copy_diagnostic(unpacked, runs, seal)
    assert diag["certified_sidecars_removed"] == 1
    assert not sidecar.exists()
    # The payload itself is intact once the certified sidecar is out of the copy.
    assert diag["seal_problems_after_cleaning"] == []
    assert diag["strict_seal_problems_remain"] is False
    assert "does not make verify.yml green" in diag["statement"]
    assert "never a verification of the original archive tree" in diag["statement"]


def test_uncertified_dot_underscore_is_reported_and_never_removed(tmp_path):
    unpacked, runs, seal = toy_inventory_setup(tmp_path)
    no_magic = runs / "s5-s0-000" / "._b.txt"
    no_magic.write_bytes(b"not an appledouble")
    orphan = runs / "s5-s0-000" / "._nothere.txt"
    orphan.write_bytes(APPLEDOUBLE_MAGIC + b"orphan")
    inv = v.contaminant_inventory(unpacked)
    assert inv["certified_appledouble_sidecars"]["count"] == 0
    assert inv["uncertified_dot_underscore"]["count"] == 2
    whys = {e["path"]: e["why"] for e in inv["uncertified_dot_underscore"]["examples"]}
    name = "s5-s0-000/._b.txt"
    assert any(k.endswith(name) for k in whys)
    diag = v.cleaned_payload_copy_diagnostic(unpacked, runs, seal)
    assert diag["certified_sidecars_removed"] == 0
    assert no_magic.exists() and orphan.exists()
    assert diag["strict_seal_problems_remain"] is True


def test_macosx_residue_is_inventoried_but_not_deleted(tmp_path):
    unpacked, runs, seal = toy_inventory_setup(tmp_path)
    residue = unpacked / "payload" / "__MACOSX" / "resource.txt"
    residue.parent.mkdir(parents=True)
    residue.write_text("finder residue")
    ds = runs / "s5-s0-000" / ".DS_Store"
    ds.write_bytes(b"\x00\x00\x00\x01")
    inv = v.contaminant_inventory(unpacked)
    assert inv["other_residue"]["count"] == 2
    diag = v.cleaned_payload_copy_diagnostic(unpacked, runs, seal)
    assert residue.exists() and ds.exists()
    assert diag["certified_sidecars_removed"] == 0
    assert diag["strict_seal_problems_remain"] is True


def test_payload_mutation_still_mismatches_after_certified_sidecar_removal(tmp_path):
    unpacked, runs, seal = toy_inventory_setup(tmp_path)
    (runs / "s5-s0-000" / "._a.txt").write_bytes(APPLEDOUBLE_MAGIC + b"xattr")
    (runs / "s5-s0-000" / "a.txt").write_text("mutated payload")
    diag = v.cleaned_payload_copy_diagnostic(unpacked, runs, seal)
    assert diag["certified_sidecars_removed"] == 1
    assert diag["strict_seal_problems_remain"] is True
    assert any("not the sealed" in p for p in diag["seal_problems_after_cleaning"])


def test_home_paths_are_counted_without_echoing_values(tmp_path):
    unpacked, _runs, _seal = toy_inventory_setup(tmp_path)
    secret_user = "zzoperatorzz"
    (unpacked / "payload" / "runs" / "s5-s0-000" / "c.json").write_text(
        json.dumps({"cwd": f"/Users/{secret_user}/work/runs", "home": f"/Users/{secret_user}/"})
    )
    inv = v.contaminant_inventory(unpacked)
    assert inv["home_path_count"] == 2
    assert secret_user not in json.dumps(inv)


def test_key_shaped_counts_have_no_values(tmp_path):
    unpacked, _runs, _seal = toy_inventory_setup(tmp_path)
    planted = "sk-" + "a1" * 20
    (unpacked / "payload" / "runs" / "s5-s0-000" / "c.txt").write_text(f"key: {planted}")
    inv = v.contaminant_inventory(unpacked)
    assert inv["key_shaped_counts"] == {"sk- key": 1}
    assert planted not in json.dumps(inv)


def run_main_with_toy(tmp_path, monkeypatch, capsys):
    """Run the verify entrypoint on the toy archive as if it were the pinned one."""
    archive, _root, seal = make_toy_archive(tmp_path)
    seal_path = tmp_path / "seal.json"
    seal_path.write_text(json.dumps(seal))
    pin = dict(v.load_pin())
    pin["sha256"] = v.sha256_file(archive)
    monkeypatch.setattr(v, "load_pin", lambda: pin)
    monkeypatch.setattr(v, "SEAL", seal_path)
    status = v.main(["--archive", str(archive), "--hashes-only", "--work", str(tmp_path / "work")])
    return status, json.loads(capsys.readouterr().out)


def test_end_to_end_clean_archive_reports_empty_inventory(tmp_path, monkeypatch, capsys):
    status, report = run_main_with_toy(tmp_path, monkeypatch, capsys)
    assert status == 0 and report["ok"] is True
    assert report["contaminants"]["certified_appledouble_sidecars"]["count"] == 0
    diag = report["post_hoc_cleaned_payload_copy_diagnostic"]
    assert diag["post_hoc"] is True
    assert diag["strict_seal_problems_remain"] is False


def test_outer_tree_residue_preserves_strict_ok_and_appears_in_diagnostic(
    tmp_path, monkeypatch, capsys
):
    _archive, root, seal = make_toy_archive(tmp_path)
    (root.parent / ".DS_Store").write_bytes(b"finder residue outside the sealed run folders")
    residue_archive = tmp_path / "outer-residue.tar.gz"
    with tarfile.open(residue_archive, "w:gz") as tar:
        tar.add(root.parent, arcname="payload")
    seal_path = tmp_path / "seal.json"
    seal_path.write_text(json.dumps(seal))
    pin = dict(v.load_pin())
    pin["sha256"] = v.sha256_file(residue_archive)
    monkeypatch.setattr(v, "load_pin", lambda: pin)
    monkeypatch.setattr(v, "SEAL", seal_path)

    status = v.main(
        ["--archive", str(residue_archive), "--hashes-only", "--work", str(tmp_path / "work")]
    )
    report = json.loads(capsys.readouterr().out)

    assert status == 0
    assert report["ok"] is True
    assert report["archive"]["is_the_pinned_one"] is True
    assert report["seal"]["problems"] == []
    assert report["contaminants"]["other_residue"]["count"] == 1
    assert report["contaminants"]["other_residue"]["examples"] == ["payload/.DS_Store"]
    diag = report["post_hoc_cleaned_payload_copy_diagnostic"]
    assert diag["post_hoc"] is True
    assert diag["non_sidecar_residue_before_cleaning"]["examples"] == ["payload/.DS_Store"]
    assert diag["seal_problems_after_cleaning"] == []
    assert diag["strict_seal_problems_remain"] is False
    assert (tmp_path / "work" / "unpacked" / "payload" / ".DS_Store").exists()
    assert "not an independent strict failure" in diag["statement"]
    assert "can coexist with strict ok" in diag["statement"]
    assert "does not hash every file in the outer unpacked tree" in diag["statement"]
    scope = report["seal"]["scope"]
    assert "files or directories anywhere else" in scope["seal_problems_do_not_cover"]
    assert "not an input to seal_problems" in scope["outer_tree_residue_role"]


def test_end_to_end_run_folder_contamination_keeps_strict_ok_false(tmp_path, monkeypatch, capsys):
    root = tmp_path / "payload" / "runs"
    folder = root / "s5-s0-000"
    folder.mkdir(parents=True)
    (folder / "a.txt").write_text("alpha")
    (folder / "b.txt").write_text("beta")
    clean = tree_hash(folder, [f for f in folder.rglob("*") if f.is_file()])
    (folder / "._a.txt").write_bytes(APPLEDOUBLE_MAGIC + b"xattr")
    archive = tmp_path / "contaminated.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root.parent, arcname="payload")
    seal_path = tmp_path / "seal.json"
    seal_path.write_text(json.dumps({"runs": {"s5-s0-000": clean}, "planned_and_not_made": []}))
    pin = dict(v.load_pin())
    pin["sha256"] = v.sha256_file(archive)
    monkeypatch.setattr(v, "load_pin", lambda: pin)
    monkeypatch.setattr(v, "SEAL", seal_path)
    status = v.main(["--archive", str(archive), "--hashes-only", "--work", str(tmp_path / "work")])
    report = json.loads(capsys.readouterr().out)
    assert status == 1
    assert report["ok"] is False
    assert report["seal"]["problems"] != []
    assert report["contaminants"]["certified_appledouble_sidecars"]["count"] == 1
    diag = report["post_hoc_cleaned_payload_copy_diagnostic"]
    assert diag["certified_sidecars_removed"] == 1
    assert diag["strict_seal_problems_remain"] is False
    assert "does not authorize archive replacement" in diag["statement"]
    assert "rederived" not in report


def test_entrypoint_missing_archive_is_invalid_exit_2_without_traceback(tmp_path, capsys):
    missing = tmp_path / "absent.tar.gz"
    status = v.main(["--archive", str(missing), "--hashes-only", "--work", str(tmp_path / "work")])
    assert status == 2
    err = capsys.readouterr().err
    assert "invalid or incomplete input/setup" in err and "Traceback" not in err


def test_entrypoint_malformed_archive_bytes_are_invalid_exit_2_without_traceback(
    tmp_path, monkeypatch, capsys
):
    malformed = tmp_path / "malformed.tar.gz"
    malformed.write_bytes(b"not a gzip tar archive")
    pin = dict(v.load_pin())
    pin["sha256"] = v.sha256_file(malformed)
    monkeypatch.setattr(v, "load_pin", lambda: pin)
    status = v.main(
        ["--archive", str(malformed), "--hashes-only", "--work", str(tmp_path / "work")]
    )
    assert status == 2
    err = capsys.readouterr().err
    assert "invalid or incomplete input/setup" in err and "Traceback" not in err
