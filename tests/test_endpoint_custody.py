"""Portable custody packages for endpoint-validation artifacts (D347).

The control copies bytes and binds their hashes, command, commit and pytest endpoint facts
without turning custody into continuous monitoring, holder validation or release evidence.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "endpoint_custody", ROOT / "scripts" / "endpoint_custody.py"
)
ec = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ec
spec.loader.exec_module(ec)

COMMIT = "a" * 40
COMMAND = "LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q"


def share_report(commit=COMMIT, dirty=False):
    return {
        "version": 3,
        "shard": {"index": 1, "count": 4},
        "commit": {"head": commit, "dirty": dirty, "end_head": commit, "end_dirty": dirty},
        "by": "file",
        "finished": True,
        "exitstatus": 0,
        "collect_only": False,
        "collected": ["tests/test_x.py::test_a", "tests/test_x.py::test_b"],
        "selected": ["tests/test_x.py::test_a", "tests/test_x.py::test_b"],
        "results": {
            "tests/test_x.py::test_a": {"outcome": "passed"},
            "tests/test_x.py::test_b": {"outcome": "skipped"},
        },
    }


def write_fixture(tmp_path: Path):
    src = tmp_path / "src"
    (src / ".git" / "lane").mkdir(parents=True)
    report = src / ".git" / "lane" / "share-1.json"
    log = src / ".git" / "lane" / "pytest.log"
    report.write_text(json.dumps(share_report()))
    log.write_text("pytest output\n")
    out = tmp_path / "handoff"
    manifest = ec.write_package(
        out,
        COMMIT,
        COMMAND,
        [(report, "share-report"), (log, "pytest-log")],
    )
    return out, manifest, report.read_bytes(), log.read_bytes()


def test_write_copies_git_residue_into_a_hash_bound_portable_package(tmp_path):
    out, manifest, report_bytes, log_bytes = write_fixture(tmp_path)
    assert manifest["schema"] == ec.SCHEMA and manifest["decision"] == "D347"
    assert manifest["commit"] == COMMIT and manifest["command"] == COMMAND
    assert manifest["boundary"] == ec.BOUNDARY
    assert manifest["portability"]["payloads_copied"] is True
    assert manifest["portability"]["git_residue_required_after_export"] is False
    rows = manifest["artifacts"]
    assert [x["source_custody"] for x in rows] == ["git-residue", "git-residue"]
    assert (out / rows[0]["payload"]).read_bytes() == report_bytes
    assert (out / rows[1]["payload"]).read_bytes() == log_bytes
    facts = rows[0]["report"]
    assert facts["version"] == 3 and facts["shard_index"] == 1
    assert facts["shard_count"] == 4 and facts["passed"] == facts["skipped"] == 1
    assert facts["commit_head"] == facts["end_head"] == COMMIT
    receipt = json.loads((out / "receipt.json").read_text())
    assert receipt == ec.receipt(manifest)
    assert len(receipt["manifest_sha256"]) == 64
    assert ec.check_package(out) == ([], manifest)


def test_write_is_deterministic_for_the_same_inputs(tmp_path):
    one, manifest1, _, _ = write_fixture(tmp_path / "one")
    two, manifest2, _, _ = write_fixture(tmp_path / "two")
    assert (one / "manifest.json").read_bytes() == (two / "manifest.json").read_bytes()
    assert manifest1 == manifest2 and ec.digest(manifest1) == ec.digest(manifest2)


def test_check_refuses_changed_missing_or_extra_payload_bytes(tmp_path):
    out, _, _, _ = write_fixture(tmp_path)
    row = json.loads((out / "manifest.json").read_text())["artifacts"][0]
    payload = out / row["payload"]
    original = payload.read_bytes()
    payload.write_bytes(original + b"x")
    problems, _ = ec.check_package(out)
    assert any("bytes do not match" in x for x in problems)
    payload.write_bytes(original)
    assert ec.check_package(out)[0] == []
    payload.unlink()
    assert any(
        "missing regular payload" in x or "missing, repeated" in x for x in ec.check_package(out)[0]
    )
    payload.write_bytes(original)
    (out / "payloads" / "extra").write_text("x")
    assert any("missing, repeated or unexpected" in x for x in ec.check_package(out)[0])


def test_check_refuses_boundary_receipt_or_report_fact_tampering(tmp_path):
    out, manifest, _, _ = write_fixture(tmp_path)
    original = (out / "manifest.json").read_text()
    changed = json.loads(original)
    changed["boundary"]["continuous_monitoring"] = True
    (out / "manifest.json").write_text(json.dumps(changed, indent=1, sort_keys=True) + "\n")
    assert any("boundary was altered" in x for x in ec.check_package(out)[0])

    changed = json.loads(original)
    changed["artifacts"][0]["report"]["passed"] = 2
    (out / "manifest.json").write_text(json.dumps(changed, indent=1, sort_keys=True) + "\n")
    assert any("report facts do not match" in x for x in ec.check_package(out)[0])

    (out / "manifest.json").write_text(original)
    receipt = json.loads((out / "receipt.json").read_text())
    receipt["manifest_sha256"] = "0" * 64
    (out / "receipt.json").write_text(json.dumps(receipt))
    assert any("receipt" in x for x in ec.check_package(out)[0])
    (out / "receipt.json").write_text(
        json.dumps(ec.receipt(manifest), indent=1, sort_keys=True) + "\n"
    )
    assert ec.check_package(out)[0] == []


def test_check_refuses_a_pytest_report_bound_to_another_commit(tmp_path):
    src = tmp_path / "share-0.json"
    src.write_text(json.dumps(share_report(commit="b" * 40)))
    out = tmp_path / "handoff"
    manifest = ec.write_package(out, COMMIT, COMMAND, [(src, "share-report")])
    problems, _ = ec.check_package(out)
    assert any("binds another commit" in x for x in problems)
    assert manifest["artifacts"][0]["report"]["commit_head"] == "b" * 40


def test_write_refuses_bad_commit_bad_role_links_nonempty_output_and_key_material(tmp_path):
    src = tmp_path / "x.log"
    src.write_text("ordinary log\n")
    with pytest.raises(ec.CustodyError, match="full 40-character"):
        ec.write_package(tmp_path / "x", "abc", COMMAND, [(src, "log")])
    with pytest.raises(ec.CustodyError, match="outside the tracked working copy"):
        ec.write_package(ROOT / "custody-not-allowed", COMMIT, COMMAND, [(src, "log")])
    with pytest.raises(ec.CustodyError, match="lowercase short hyphenated"):
        ec.write_package(tmp_path / "x", COMMIT, COMMAND, [(src, "Bad Role")])
    link = tmp_path / "link.log"
    link.symlink_to(src)
    with pytest.raises(ec.CustodyError, match="not a link"):
        ec.write_package(tmp_path / "x", COMMIT, COMMAND, [(link, "log")])
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "old").write_text("old")
    with pytest.raises(ec.CustodyError, match="not empty"):
        ec.write_package(occupied, COMMIT, COMMAND, [(src, "log")])
    src.write_text("token sk-" + "x" * 24 + "\n")
    with pytest.raises(ec.CustodyError, match="key-shaped"):
        ec.write_package(tmp_path / "x", COMMIT, COMMAND, [(src, "log")])


def test_cli_write_and_check_round_trip(tmp_path, capsys):
    src = tmp_path / "share-1.json"
    src.write_text(json.dumps(share_report()))
    out = tmp_path / "handoff"
    assert (
        ec.main(
            [
                "write",
                str(out),
                "--commit",
                COMMIT,
                "--command",
                COMMAND,
                "--artifact",
                f"{src}=share-report",
            ]
        )
        == 0
    )
    assert "no continuous-monitoring" in capsys.readouterr().out
    assert ec.main(["check", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "endpoint-custody: PASS" in printed and "transient edit/revert not excluded" in printed


def test_custody_is_not_an_evidence_upgrade():
    assert ec.BOUNDARY == {
        "endpoint_only": True,
        "continuous_monitoring": False,
        "transient_edit_revert": "not excluded",
        "external_monitor": "none claimed",
        "holder_validation": False,
        "release_evidence": False,
        "evidence_upgrade": "none",
    }
    entry = (ROOT / "docs" / "DECISIONS.md").read_text().split("**D347.", 1)[-1]
    assert "endpoint_custody.py" in entry
    assert "does not upgrade" in entry
    assert "transient edit-and-revert" in entry
