"""The `._*` files a macOS copy leaves in the run folders, and the seal.

`artifacts/study5/runs-sha256.json` is one hash per run folder over every file in it. A
copy of `artifacts/rig/runs` that carries AppleDouble sidecars is therefore not the
sealed one, and `scripts/study5_posthoc3.py` refuses it (D119). The repair is to take the
sidecars out of the copy with `scripts/clean_sidecars.py`; the hash is not taught to
skip them. These tests hold the cleaner to removing nothing else, hold the strict hash
to still seeing a sidecar, and, where the raw runs are present, hold the copy to the
seal with no file left out.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import clean_sidecars as cs  # noqa: E402
import study5_posthoc3 as post3  # noqa: E402
import study5_runs  # noqa: E402

RUNS = ROOT / "artifacts" / "rig" / "runs"
SEAL = ROOT / "artifacts" / "study5" / "runs-sha256.json"
# What macOS writes: the magic number, version 2, then the entries.
SIDECAR = bytes.fromhex("0005160700020000") + b"Mac OS X        " + bytes(196)

raw_runs = pytest.mark.skipif(
    not (RUNS / "s5-s1-219").exists(), reason="the raw runs are a release asset"
)
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")


def _run_folder(root: Path, name: str = "s5-s1-000") -> Path:
    folder = root / name
    (folder / "witnesses").mkdir(parents=True)
    (folder / "summary.json").write_text("{}")
    (folder / "witnesses" / "logs.jsonl").write_text('{"a": 1}\n')
    (folder / "witnesses" / "spans.jsonl").write_text('{"b": 2}\n')
    return folder


def _add_sidecars(folder: Path) -> list[Path]:
    made = [folder / "witnesses" / "._logs.jsonl", folder / "witnesses" / "._spans.jsonl"]
    for p in made:
        p.write_bytes(SIDECAR)
    return made


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _files(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_a_sidecar_is_an_appledouble_file_beside_the_file_it_describes(tmp_path):
    folder = _run_folder(tmp_path)
    good, _ = _add_sidecars(folder)
    assert cs.is_sidecar(good) is None

    assert "name" in cs.is_sidecar(folder / "summary.json")
    bare = folder / "._"
    bare.write_bytes(SIDECAR)
    assert "name" in cs.is_sidecar(bare)

    data = folder / "witnesses" / "._metrics.jsonl"  # real data that only has the name
    data.write_text('{"c": 3}\n')
    (folder / "witnesses" / "metrics.jsonl").write_text("x")
    assert "magic" in cs.is_sidecar(data)

    orphan = folder / "._gone.json"
    orphan.write_bytes(SIDECAR)
    assert "not beside it" in cs.is_sidecar(orphan)

    link = folder / "witnesses" / "._link"
    (folder / "witnesses" / "link").write_text("x")
    link.symlink_to(good)
    assert "regular file" in cs.is_sidecar(link)


def test_scan_names_the_sidecars_and_says_why_it_leaves_the_rest(tmp_path):
    folder = _run_folder(tmp_path)
    made = _add_sidecars(folder)
    orphan = folder / "._gone.json"
    orphan.write_bytes(SIDECAR)
    (folder / "._dir").mkdir()  # a folder is never a sidecar and is not listed
    junk, kept = cs.scan(tmp_path)
    assert junk == sorted(made)
    assert list(kept) == [orphan]
    # A file git tracks is left, whatever it looks like.
    junk, kept = cs.scan(tmp_path, {made[0].resolve()})
    assert junk == [made[1]] and kept[made[0]] == "git tracks it"


@needs_git
def test_the_default_removes_nothing_and_delete_removes_only_the_sidecars(tmp_path, capsys):
    _git(tmp_path, "init", "-q")
    folder = _run_folder(tmp_path)
    clean = _files(tmp_path)
    made = _add_sidecars(folder)
    with_sidecars = _files(tmp_path)

    assert cs.main(["--root", str(tmp_path)]) == 0
    assert "2 AppleDouble sidecars, 0 other" in capsys.readouterr().out
    assert cs.main(["--root", str(tmp_path), "--check"]) == 1
    assert _files(tmp_path) == with_sidecars

    assert cs.main(["--root", str(tmp_path), "--delete"]) == 0
    assert not any(p.exists() for p in made)
    assert _files(tmp_path) == clean  # every real file is there, byte for byte
    assert cs.main(["--root", str(tmp_path), "--check"]) == 0


@needs_git
def test_delete_leaves_what_is_not_a_sidecar_or_is_tracked_and_says_so(tmp_path, capsys):
    _git(tmp_path, "init", "-q")
    folder = _run_folder(tmp_path)
    tracked, untracked = _add_sidecars(folder)
    _git(tmp_path, "add", "-f", str(tracked))
    data = folder / "._notes.txt"
    data.write_text("not AppleDouble")
    (folder / "notes.txt").write_text("x")

    assert cs.main(["--root", str(tmp_path), "--delete"]) == 1
    err = capsys.readouterr().err
    assert tracked.exists() and data.exists() and not untracked.exists()
    assert "git tracks it" in err and "magic number" in err
    assert cs.main(["--root", str(tmp_path), "--check"]) == 1


def test_delete_refuses_where_git_cannot_say_what_is_tracked(tmp_path, monkeypatch, capsys):
    folder = _run_folder(tmp_path)
    made = _add_sidecars(folder)
    monkeypatch.setattr(cs, "tracked", lambda root: None)
    assert cs.main(["--root", str(tmp_path), "--delete"]) == 2
    assert all(p.exists() for p in made)
    assert "nothing removed" in capsys.readouterr().err
    assert cs.main(["--root", str(tmp_path / "absent"), "--delete"]) == 0


def test_the_seal_still_sees_a_sidecar_and_cleaning_gives_the_sealed_hash_back(tmp_path):
    """The strict hash is not weakened: one sidecar makes a folder a different folder, to
    `--seal` and to posthoc3 alike, and the cleaner restores the sealed hash exactly."""
    folder = _run_folder(tmp_path)
    (tmp_path / "s5-s0-000").mkdir()
    sealed = study5_runs.seal(tmp_path)["runs"]
    assert post3._folder_sha256(folder) == sealed["s5-s1-000"]

    _add_sidecars(folder)
    assert post3._folder_sha256(folder) != sealed["s5-s1-000"]
    assert study5_runs.seal(tmp_path)["runs"]["s5-s1-000"] != sealed["s5-s1-000"]

    junk, kept = cs.scan(tmp_path)
    assert len(junk) == 2 and not kept
    for p in junk:
        p.unlink()
    assert post3._folder_sha256(folder) == sealed["s5-s1-000"]
    assert study5_runs.seal(tmp_path)["runs"] == sealed


@needs_git
def test_git_ignores_sidecars_wherever_they_land():
    r = subprocess.run(
        ["git", "check-ignore", "paper/._lacuna-v1.tex", "src/lacuna/._cli.py", "docs/.DS_Store"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if r.returncode == 128:
        pytest.skip("not a git checkout")
    assert r.stdout.split() == ["paper/._lacuna-v1.tex", "src/lacuna/._cli.py", "docs/.DS_Store"]
    tracked = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.split(b"\0")
    bad = [p.decode() for p in tracked if Path(p.decode()).name.startswith("._")]
    assert not bad, f"AppleDouble sidecars are committed: {bad[:5]}"


@raw_runs
def test_the_raw_runs_hold_no_sidecar():
    left = sorted(str(p.relative_to(RUNS)) for p in RUNS.rglob("._*"))
    assert not left, (
        f"{len(left)} ._* files under artifacts/rig/runs (first: {left[:3]}); "
        "run `uv run python scripts/clean_sidecars.py --delete`"
    )


@raw_runs
def test_every_sealed_run_folder_is_the_sealed_one_with_no_file_left_out():
    """All 420, by the hash `--seal` took: every file counted, none skipped by name."""
    seal = json.loads(SEAL.read_text())
    assert len(seal["runs"]) == 420 and not seal["planned_and_not_made"]
    absent = [n for n in seal["runs"] if not (RUNS / n).is_dir()]
    here = {n: h for n, h in seal["runs"].items() if n not in absent}
    differ = [n for n, h in here.items() if post3._folder_sha256(RUNS / n) != h]
    assert not absent, f"{len(absent)} sealed runs are not in this copy: {absent[:5]}"
    assert not differ, f"{len(differ)} run folders are not the sealed ones: {differ[:5]}"
    assert study5_runs.seal(RUNS) == seal
