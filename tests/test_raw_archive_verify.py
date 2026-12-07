"""Tests for the independent raw-archive structural verifier."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "raw_archive_verify.py"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_archive(path: Path, unsafe: bool = False) -> None:
    payload = b'{"witness":"trace","n":1}\n{"witness":"trace","n":2}\n'
    files: dict[str, bytes] = {"runs/r1/trace.jsonl": payload}
    provenance = {
        "schema": "lacuna.provenance/v1",
        "files": {
            "runs/r1/trace.jsonl": {
                "class": "synthetic-scripted",
                "redistribution_status": "not-present",
                "content_class": "text/jsonl",
            }
        },
    }
    manifest = {
        "schema": "lacuna.raw-archive/v1",
        "study": "study5",
        "source_archive": {"uri": "test://source.tar.gz", "sha256": "0" * 64, "bytes": 1},
        "derivative_of_source": True,
        "created_utc": "2026-12-05T00:00:00Z",
        "creator": {"name": "test", "machine": "test", "commit": "0" * 40},
        "transformations": [{"op": "drop", "pattern": "**/._*", "count": 1}],
        "runs": {"folders": 1, "ledgers": 0, "files": 1},
        "sha256sums": "SHA256SUMS",
        "license": "Apache-2.0",
        "license_scope": (
            "Apache-2.0 covers repository-authored material only; "
            "model output is separately classified"
        ),
        "privacy_scan": {
            "tool": "scripts/hygiene.py",
            "report": "PRIVACY-REPORT.json",
            "findings": 0,
        },
        "provenance": "PROVENANCE.json",
    }
    transform = {"schema": "lacuna.transform-report/v1", "transformation_count": 1, "rows": []}
    privacy = {"findings": 0, "independent_key_scan": True}
    files["ARCHIVE-MANIFEST.json"] = json.dumps(manifest).encode()
    files["PROVENANCE.json"] = json.dumps(provenance).encode()
    files["TRANSFORM-REPORT.json"] = json.dumps(transform).encode()
    files["PRIVACY-REPORT.json"] = json.dumps(privacy).encode()
    files["SOURCE-SHA256SUMS"] = f"{_sha(payload)}  runs/r1/trace.jsonl\n".encode()
    sums = "".join(
        f"{_sha(data)}  {name}\n" for name, data in sorted(files.items()) if name != "SHA256SUMS"
    )
    files["SHA256SUMS"] = sums.encode()
    with tarfile.open(path, "w:gz") as tf:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        if unsafe:
            info = tarfile.TarInfo("../escape")
            data = b"x"
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))


def run_verify(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, cwd=ROOT
    )


def test_structural_verifier_accepts_a_minimal_clean_derivative(tmp_path):
    archive = tmp_path / "clean.tar.gz"
    make_archive(archive)
    got = run_verify(archive)
    assert got.returncode == 0, got.stdout + got.stderr
    report = json.loads(got.stdout)
    assert report["schema"] == "lacuna.verify-report/v1"
    assert report["ok"] is True
    assert report["witness_jsonl_counts"] == {"runs/r1/trace.jsonl": 2}
    assert "not independent" in report["verification_scope"]


def test_structural_verifier_rejects_path_traversal_and_missing_archive(tmp_path):
    archive = tmp_path / "unsafe.tar.gz"
    make_archive(archive, unsafe=True)
    got = run_verify(archive)
    assert got.returncode == 1
    assert "unsafe member path" in got.stdout
    missing = run_verify(tmp_path / "missing.tar.gz")
    assert missing.returncode == 1
    assert "archive does not exist" in missing.stdout


def test_structural_verifier_denies_unreviewed_binary_payload(tmp_path):
    archive = tmp_path / "binary.tar.gz"
    make_archive(archive)
    # Rebuild the tiny fixture with one unreviewed PNG payload. The denial is structural:
    # correct hashes and provenance are not an allowlist decision.
    import io as _io
    import tarfile as _tarfile

    source = tmp_path / "source.tar.gz"
    make_archive(source)
    rows = {}
    with _tarfile.open(source, "r:gz") as tf:
        for member in tf.getmembers():
            if member.isfile():
                rows[member.name] = tf.extractfile(member).read()
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    rows["runs/r1/image.png"] = png
    provenance = json.loads(rows["PROVENANCE.json"])
    provenance["files"]["runs/r1/image.png"] = {
        "class": "telemetry",
        "redistribution_status": "not-present",
        "content_class": "image/png",
    }
    rows["PROVENANCE.json"] = json.dumps(provenance).encode()
    rows["SHA256SUMS"] = "".join(
        f"{_sha(data)}  {name}\n" for name, data in sorted(rows.items()) if name != "SHA256SUMS"
    ).encode()
    with _tarfile.open(archive, "w:gz") as tf:
        for name, data in sorted(rows.items()):
            info = _tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, _io.BytesIO(data))
    got = run_verify(archive)
    assert got.returncode == 1
    assert "binary payload lacks an explicit review decision" in got.stdout
