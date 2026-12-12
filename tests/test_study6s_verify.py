"""`scripts/study6s_verify.py`: the checks that need no network, and that the pin is whole."""

import importlib.util
import io
import json
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


verify = _load("study6s_verify")
analysis = _load("study6s_analysis")


def _runs(tmp_path):
    runs = tmp_path / "s"
    for lane, run in (("lane0", "r-000"), ("lane1", "r-001")):
        folder = runs / lane / run
        (folder / "sub").mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps({"run": run}))
        (folder / "sub" / "x.jsonl").write_text(f"{run}\n")
        (runs / lane / verify.LEDGER).write_text(f'{{"run": "{run}"}}\n')
    seal = {
        "ledgers": {
            p.parent.name: verify.sha256_file(p) for p in sorted(runs.glob("lane*/*.jsonl"))
        },
        "runs": {p.name: verify.folder_hash(p) for p in sorted(runs.glob("lane*/r-*"))},
    }
    return runs, seal


def test_its_folder_hash_is_the_analysis_own(tmp_path):
    runs, _ = _runs(tmp_path)
    for folder in runs.glob("lane*/r-*"):
        assert verify.folder_hash(folder) == analysis.folder_hash(folder)
    assert verify.LEDGER == analysis.LEDGER if hasattr(analysis, "LEDGER") else True


def test_untouched_folders_have_no_problem_and_each_kind_of_change_is_named(tmp_path):
    runs, seal = _runs(tmp_path)
    assert verify.seal_problems(runs, seal) == []
    (runs / "lane0" / "r-000" / "sub" / "x.jsonl").write_text("edited\n")
    assert verify.seal_problems(runs, seal) == ["r-000: not the sealed folder"]
    (runs / "lane1" / verify.LEDGER).write_text("{}\n")
    assert "lane1: the ledger is not the sealed one" in verify.seal_problems(runs, seal)
    (runs / "lane1" / "r-009").mkdir()
    assert "r-009: in the archive and not sealed" in verify.seal_problems(runs, seal)
    seal["runs"]["r-777"] = "0" * 64
    assert "r-777: sealed and not in the archive" in verify.seal_problems(runs, seal)


def test_the_analysis_cache_folder_is_not_a_run(tmp_path):
    runs, seal = _runs(tmp_path)
    (runs / "lane0" / "_records").mkdir()
    assert verify.seal_problems(runs, seal) == []


def test_differences_names_the_place_and_lets_only_rounding_through():
    want = {"a": [1, 2.0, {"b": "x"}], "c": None}
    assert verify.differences(want, json.loads(json.dumps(want))) == []
    assert verify.differences(want, {"a": [1, 2.0 + 1e-13, {"b": "x"}], "c": None}) == []
    got = {"a": [1, 2.1, {"b": "y"}], "c": None}
    out = verify.differences(want, got)
    assert len(out) == 2 and any("/a/1" in o for o in out) and any("b" in o for o in out)
    assert verify.differences({"a": 1}, {"a": 1, "z": 2})
    assert verify.differences([1, 2], [1])
    assert verify.differences({"a": True}, {"a": 1})


def test_unpack_refuses_a_member_that_leaves_the_folder(tmp_path):
    bad = tmp_path / "bad.tar.xz"
    with tarfile.open(bad, "w:xz") as tar:
        info = tarfile.TarInfo("../outside.txt")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(tarfile.TarError):
        verify.unpack(bad, tmp_path / "to")
    assert not (tmp_path / "outside.txt").exists()


@pytest.mark.parametrize("study", sorted(verify.STUDIES))
def test_the_pin_names_one_commit_one_hash_and_as_many_folders_as_the_seal(study):
    art = ROOT / "artifacts" / verify.STUDIES[study][0]
    if not (art / "runs-archive.json").exists():
        pytest.skip("this study's run folders are not published yet")
    pin = json.loads((art / "runs-archive.json").read_text())
    seal = json.loads((art / "runs-sha256.json").read_text())
    assert len(pin["commit"]) == 40 and len(pin["sha256"]) == 64
    assert pin["run_folders"] == len(seal["runs"]) and pin["ledgers"] == len(seal["ledgers"])
    assert pin["bytes"] > 0 and pin["file"].endswith(".tar.xz")


@pytest.mark.parametrize("study", sorted(verify.STUDIES))
def test_entrypoint_missing_archive_is_invalid_exit_2_without_traceback(tmp_path, capsys, study):
    missing = tmp_path / "absent.tar.xz"
    status = verify.main(
        [
            "--study",
            study,
            "--archive",
            str(missing),
            "--hashes-only",
            "--work",
            str(tmp_path / "work"),
        ]
    )
    assert status == 2
    err = capsys.readouterr().err
    assert "invalid or incomplete input/setup" in err and "Traceback" not in err


@pytest.mark.parametrize("study", sorted(verify.STUDIES))
def test_entrypoint_malformed_archive_bytes_are_invalid_exit_2_without_traceback(
    tmp_path, monkeypatch, capsys, study
):
    malformed = tmp_path / "malformed.tar.xz"
    malformed.write_bytes(b"not an xz tar archive")
    art = ROOT / "artifacts" / verify.STUDIES[study][0]
    pinned = json.loads((art / "runs-archive.json").read_text())["sha256"]
    monkeypatch.setattr(verify, "sha256_file", lambda _path: pinned)
    status = verify.main(
        [
            "--study",
            study,
            "--archive",
            str(malformed),
            "--hashes-only",
            "--work",
            str(tmp_path / "work"),
        ]
    )
    assert status == 2
    err = capsys.readouterr().err
    assert "invalid or incomplete input/setup" in err and "Traceback" not in err


def _valid_synthetic_input(tmp_path, monkeypatch, study):
    """A synthetic valid input boundary; no archive is fetched or really verified."""
    archive = tmp_path / f"{study}-synthetic.tar.xz"
    archive.write_bytes(b"synthetic bytes; archive verification seams are monkeypatched")
    art = ROOT / "artifacts" / verify.STUDIES[study][0]
    pin = json.loads((art / "runs-archive.json").read_text())
    monkeypatch.setattr(verify, "sha256_file", lambda _path: pin["sha256"])
    runs = tmp_path / f"{study}-runs"
    runs.mkdir()
    monkeypatch.setattr(verify, "unpack", lambda _archive, _to: runs)
    monkeypatch.setattr(verify, "seal_problems", lambda _runs, _seal: [])
    return archive


def _verification_args(archive, tmp_path, study):
    return [
        "--study",
        study,
        "--archive",
        str(archive),
        "--work",
        str(tmp_path / f"{study}-work"),
    ]


def _complete_rederived(confirm_differences=0, records_differences=0):
    return {
        "ran": True,
        "files": {
            "confirm.json": {"differences_beyond_tolerance": confirm_differences},
            "records.json": {"differences_beyond_tolerance": records_differences},
        },
    }


def _captured_without_traceback(capsys):
    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    assert "Traceback" not in captured.out
    return captured


@pytest.mark.parametrize("study", sorted(verify.STUDIES))
def test_analysis_subprocess_failure_is_blocked_exit_2_not_a_negative_comparison(
    tmp_path, monkeypatch, capsys, study
):
    archive = _valid_synthetic_input(tmp_path, monkeypatch, study)
    monkeypatch.setattr(
        verify,
        "rederive",
        lambda *_args: {"ran": False, "stderr": "synthetic subprocess failure"},
    )
    status = verify.main(_verification_args(archive, tmp_path, study))
    assert status == 2
    captured = _captured_without_traceback(capsys)
    report = json.loads(captured.out)
    assert report["rederived"]["ran"] is False
    assert report["blocked"] == "the analysis subprocess did not complete"
    assert report["ok"] is False


@pytest.mark.parametrize("study", sorted(verify.STUDIES))
def test_incomplete_rederived_output_is_blocked_exit_2_not_a_pass_or_mismatch(
    tmp_path, monkeypatch, capsys, study
):
    archive = _valid_synthetic_input(tmp_path, monkeypatch, study)
    incomplete = {
        "ran": True,
        "files": {"confirm.json": {"differences_beyond_tolerance": 0}},
    }
    monkeypatch.setattr(verify, "rederive", lambda *_args: incomplete)
    status = verify.main(_verification_args(archive, tmp_path, study))
    assert status == 2
    captured = _captured_without_traceback(capsys)
    report = json.loads(captured.out)
    assert report["blocked"] == "the analysis did not produce the complete registered output pair"
    assert report["ok"] is False


@pytest.mark.parametrize("study", sorted(verify.STUDIES))
def test_complete_defined_negative_comparison_is_exit_1_without_traceback(
    tmp_path, monkeypatch, capsys, study
):
    archive = _valid_synthetic_input(tmp_path, monkeypatch, study)
    monkeypatch.setattr(
        verify, "rederive", lambda *_args: _complete_rederived(confirm_differences=1)
    )
    status = verify.main(_verification_args(archive, tmp_path, study))
    assert status == 1
    captured = _captured_without_traceback(capsys)
    report = json.loads(captured.out)
    assert "blocked" not in report
    assert report["rederived"]["files"]["confirm.json"]["differences_beyond_tolerance"] == 1
    assert report["ok"] is False


def test_study6s_and_7s_reports_are_labelled_nonconforming_machinery():
    text = (ROOT / "scripts" / "study6s_verify.py").read_text()
    assert "nonconforming machinery" in text
    assert "lacks analysis-commit and registered-lock data" in text
    assert "current checkout" in text
