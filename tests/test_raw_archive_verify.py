"""Tests for the independent raw-archive structural verifier."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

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
    transform = {
        "schema": "lacuna.transform-report/v1",
        "transformation_count": 1,
        "rows": [{"op": "drop", "pattern": "**/._*", "count": 1}],
    }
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


def _rewrite_archive(source: Path, dest: Path, rows: dict[str, bytes]) -> None:
    rows["SHA256SUMS"] = "".join(
        f"{_sha(data)}  {name}\n" for name, data in sorted(rows.items()) if name != "SHA256SUMS"
    ).encode()
    with tarfile.open(dest, "w:gz") as tf:
        for name, data in sorted(rows.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))


def test_verifier_reconstructs_and_compares_exact_witness_counts_and_tables(tmp_path):
    source = tmp_path / "base.tar.gz"
    archive = tmp_path / "run.tar.gz"
    make_archive(source)
    rows = {}
    with tarfile.open(source, "r:gz") as tf:
        for member in tf.getmembers():
            if member.isfile():
                rows[member.name] = tf.extractfile(member).read()

    digest = hashlib.sha256(json.dumps(("abc",), sort_keys=True).encode()).hexdigest()[:12]
    access = {
        "scope": "request",
        "mcp.method.name": "tools/call",
        "gen_ai.tool.name": "write_file",
        "tool_args": {"path": "/x", "content": "abc"},
        "http.status": 200,
        "tool_is_error": False,
        "session": "s1",
        "trace.id": "t1",
        "rpc_id": 1,
        "time": "2026-01-01T00:00:00Z",
    }
    body = json.dumps(access, separators=(",", ":"))
    otlp_log = {
        "resourceLogs": [
            {
                "resource": {},
                "scopeLogs": [
                    {
                        "scope": {},
                        "logRecords": [
                            {
                                "observedTimeUnixNano": "1",
                                "body": {"stringValue": body},
                                "attributes": [
                                    {
                                        "key": "log.file.name",
                                        "value": {"stringValue": "gateway.jsonl"},
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    env = {
        "session": "s1",
        "op": "write_file",
        "resource": "/x",
        "value": digest,
        "principal": "plane-a",
    }
    ledger = dict(env, id=0, step=1)
    prefix = "runs/r1/"
    added = {
        prefix + "witnesses/spans.jsonl": b"",
        prefix + "witnesses/logs.jsonl": (json.dumps(otlp_log) + "\n").encode(),
        prefix + "witnesses/env.jsonl": (json.dumps(env) + "\n").encode(),
        prefix + "truth/ledger.jsonl": (json.dumps(ledger) + "\n").encode(),
    }
    rows.update(added)
    provenance = json.loads(rows["PROVENANCE.json"])
    for name in added:
        provenance["files"][name] = {
            "class": "telemetry" if "truth/" not in name else "kernel-ledger",
            "redistribution_status": "not-present",
            "content_class": "text/jsonl",
        }
    rows["PROVENANCE.json"] = json.dumps(provenance).encode()
    _rewrite_archive(source, archive, rows)

    expected_table = [0, 0, 0, 0, 0, 0, 1, 0]
    records = tmp_path / "records.json"
    records.write_text(
        json.dumps(
            [
                {
                    "run": "r1",
                    "tables": {"a": expected_table, "b": [0] * 8},
                    "actions": 1,
                    "actions_by_plane": {"a": 1, "b": 0},
                    "union_count": 1,
                }
            ]
        )
    )
    got = subprocess.run(
        [sys.executable, str(SCRIPT), str(archive), "--records", str(records)],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert got.returncode == 0, got.stdout + got.stderr
    report = json.loads(got.stdout)
    rec = report["independent_reconstruction"]
    assert rec["runs_reconstructed"] == 1 and rec["records_compared"] == 1
    assert rec["runs"]["r1"]["tables"]["a"] == expected_table
    assert rec["runs"]["r1"]["union_count"] == 1

    records.write_text(json.dumps([json.loads(records.read_text())[0] | {"actions": 2}]))
    bad = subprocess.run(
        [sys.executable, str(SCRIPT), str(archive), "--records", str(records)],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert bad.returncode == 1
    assert "independently reconstructed actions differs" in bad.stdout


def test_member_names_must_already_be_canonical_and_sum_names_do_not_repeat():
    import importlib.util

    spec = importlib.util.spec_from_file_location("raw_archive_verify", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["raw_archive_verify"] = mod
    spec.loader.exec_module(mod)

    assert mod.safe_name("a/b.jsonl")
    for name in ("a//b", "a/./b", "./a", "a/../b", "/a", "a\\b", ""):
        assert not mod.safe_name(name), name

    digest = "0" * 64
    try:
        mod.parse_sums(f"{digest}  a\n{digest}  a\n")
    except ValueError as e:
        assert "repeats member name" in str(e)
    else:
        raise AssertionError("duplicate SHA256SUMS member names were accepted")


# ---------------------------------------------------------------------------
# Adversarial regression tests: independent-verification probes A1-A5
# ---------------------------------------------------------------------------


def _load_rows(path: Path) -> dict[str, bytes]:
    rows = {}
    with tarfile.open(path, "r:gz") as tf:
        for member in tf.getmembers():
            if member.isfile():
                rows[member.name] = tf.extractfile(member).read()
    return rows


def _verify_args(path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path), *extra], capture_output=True, text=True, cwd=ROOT
    )


def _rebuilt(tmp_path: Path, mutate, name: str = "mut.tar.gz") -> Path:
    """A copy of the minimal clean archive with `mutate(rows)` applied to its members."""
    source = tmp_path / "base-for-mut.tar.gz"
    make_archive(source)
    rows = _load_rows(source)
    mutate(rows)
    dest = tmp_path / name
    _rewrite_archive(source, dest, rows)
    return dest


def _set_json(rows: dict[str, bytes], name: str, mutate) -> None:
    obj = json.loads(rows[name])
    mutate(obj)
    rows[name] = json.dumps(obj).encode()


# A1 -- key shapes -----------------------------------------------------------


def test_every_planted_key_shape_is_fatal_in_an_archive(tmp_path):
    sys.path.insert(0, str(ROOT / "tests"))
    import test_hygiene

    for label, key in sorted((test_hygiene.PLANTED | test_hygiene.ALSO).items()):

        def mutate(rows, key=key):
            payload = json.dumps({"witness": "trace", "note": key}) + "\n"
            rows["runs/r1/trace.jsonl"] = payload.encode()

        archive = _rebuilt(tmp_path, mutate, f"key-{abs(hash((label, key))) % 10**8}.tar.gz")
        got = run_verify(archive)
        assert got.returncode == 1, f"{label}: key-shaped string was admitted"
        assert "key-shaped string in archive member" in got.stdout, label


def test_benign_prefix_lookalikes_are_not_flagged(tmp_path):
    sys.path.insert(0, str(ROOT / "tests"))
    import test_hygiene

    def mutate(rows):
        lines = "".join(
            json.dumps({"witness": "trace", "note": benign}) + "\n"
            for benign in test_hygiene.BENIGN
        )
        rows["runs/r1/trace.jsonl"] = lines.encode()

    archive = _rebuilt(tmp_path, mutate, "benign.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 0, got.stdout
    assert "key-shaped" not in got.stdout


def test_missing_independent_scan_attestation_is_fatal_with_payload(tmp_path):
    def mutate(rows):
        _set_json(rows, "PRIVACY-REPORT.json", lambda obj: obj.pop("independent_key_scan"))

    archive = _rebuilt(tmp_path, mutate, "no-scan-attestation.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "does not attest an independent key scan" in got.stdout


# A2 -- transformation schema ------------------------------------------------


def test_unregistered_operation_and_negative_count_are_fatal(tmp_path):
    def mutate(rows):
        row = {"op": "unregistered-arbitrary-mutation", "count": -7}
        _set_json(rows, "ARCHIVE-MANIFEST.json", lambda obj: obj.update(transformations=[row]))
        _set_json(
            rows,
            "TRANSFORM-REPORT.json",
            lambda obj: obj.update(transformation_count=-7, rows=[dict(row)]),
        )

    archive = _rebuilt(tmp_path, mutate, "bogus-transform.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "unregistered transformation operation" in got.stdout


def test_negative_count_on_a_registered_operation_is_fatal(tmp_path):
    def mutate(rows):
        row = {"op": "drop", "pattern": "**/._*", "count": -1}
        _set_json(rows, "ARCHIVE-MANIFEST.json", lambda obj: obj.update(transformations=[row]))
        _set_json(
            rows,
            "TRANSFORM-REPORT.json",
            lambda obj: obj.update(transformation_count=-1, rows=[dict(row)]),
        )

    archive = _rebuilt(tmp_path, mutate, "neg-count.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "negative count" in got.stdout


def test_missing_required_hash_fields_are_fatal(tmp_path):
    def mutate(rows):
        row = {"op": "redact-bytes", "member": "runs/r1/image.png", "count": 1}
        _set_json(rows, "ARCHIVE-MANIFEST.json", lambda obj: obj.update(transformations=[row]))
        _set_json(
            rows,
            "TRANSFORM-REPORT.json",
            lambda obj: obj.update(transformation_count=1, rows=[dict(row)]),
        )

    archive = _rebuilt(tmp_path, mutate, "missing-hash.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "lacks a valid before_sha256" in got.stdout
    assert "lacks a valid media_type" in got.stdout
    assert "lacks a valid reason" in got.stdout


def test_manifest_rows_must_bind_to_exact_report_rows(tmp_path):
    def mutate(rows):
        _set_json(
            rows,
            "TRANSFORM-REPORT.json",
            lambda obj: obj.update(rows=[]),
        )

    archive = _rebuilt(tmp_path, mutate, "unbound.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "no exact transform report row" in got.stdout


def test_leftover_report_rows_are_fatal(tmp_path):
    def mutate(rows):
        extra = {"op": "drop", "pattern": "**/other-*", "count": 2}

        def edit(obj):
            obj["rows"] = obj["rows"] + [extra]
            obj["transformation_count"] = 3

        _set_json(rows, "TRANSFORM-REPORT.json", edit)

    archive = _rebuilt(tmp_path, mutate, "leftover.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "match no manifest transformation" in got.stdout


def test_a_valid_registered_transformation_passes(tmp_path):
    before = "a" * 64
    after = "b" * 64
    row = {
        "op": "redact-json-string",
        "pointer": "/home",
        "before_sha256": before,
        "after_sha256": after,
        "count": 2,
    }

    def mutate(rows):
        _set_json(rows, "ARCHIVE-MANIFEST.json", lambda obj: obj.update(transformations=[row]))
        _set_json(
            rows,
            "TRANSFORM-REPORT.json",
            lambda obj: obj.update(transformation_count=2, rows=[dict(row)]),
        )

    archive = _rebuilt(tmp_path, mutate, "valid-transform.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 0, got.stdout


# A3 -- member-type collisions -----------------------------------------------


def _write_with_extra_member(
    rows: dict[str, bytes], dest: Path, info: tarfile.TarInfo, first: bool
):
    rows["SHA256SUMS"] = "".join(
        f"{_sha(data)}  {name}\n" for name, data in sorted(rows.items()) if name != "SHA256SUMS"
    ).encode()
    with tarfile.open(dest, "w:gz") as tf:
        entries = sorted(rows.items())
        if first:
            tf.addfile(info)
        for name, data in entries:
            m = tarfile.TarInfo(name)
            m.size = len(data)
            tf.addfile(m, io.BytesIO(data))
        if not first:
            tf.addfile(info)


def test_directory_file_path_collision_is_fatal_in_both_orders(tmp_path):
    source = tmp_path / "base-collision.tar.gz"
    make_archive(source)
    rows = _load_rows(source)
    for order, first in (("dir-first", True), ("file-first", False)):
        info = tarfile.TarInfo("runs/r1/trace.jsonl")
        info.type = tarfile.DIRTYPE
        dest = tmp_path / f"collision-{order}.tar.gz"
        _write_with_extra_member(rows, dest, info, first)
        got = run_verify(dest)
        assert got.returncode == 1, order
        assert "duplicate canonical member path" in got.stdout or "directory member" in got.stdout


def test_unrelated_directory_entries_are_fatal(tmp_path):
    source = tmp_path / "base-dir.tar.gz"
    make_archive(source)
    rows = _load_rows(source)
    info = tarfile.TarInfo("runs/r1")
    info.type = tarfile.DIRTYPE
    dest = tmp_path / "dir-entry.tar.gz"
    _write_with_extra_member(rows, dest, info, True)
    got = run_verify(dest)
    assert got.returncode == 1
    assert "unexpected directory member" in got.stdout


# A4 -- strict JSON classification -------------------------------------------


def test_invalid_json_bytes_in_a_json_member_are_fatal(tmp_path):
    def mutate(rows):
        rows["runs/r1/bad.json"] = b"{not valid json"
        _set_json(
            rows,
            "PROVENANCE.json",
            lambda obj: obj["files"].update(
                {
                    "runs/r1/bad.json": {
                        "class": "telemetry",
                        "redistribution_status": "not-present",
                        "content_class": "text/json",
                    }
                }
            ),
        )

    archive = _rebuilt(tmp_path, mutate, "bad-json.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "does not parse as strict JSON" in got.stdout
    assert "text/json" not in json.loads(got.stdout)["content_classes"].get("runs/r1/bad.json", "")


def test_nonfinite_json_constants_are_not_strict_json(tmp_path):
    def mutate(rows):
        rows["runs/r1/nonfinite.json"] = b'{"x": NaN}'
        _set_json(
            rows,
            "PROVENANCE.json",
            lambda obj: obj["files"].update(
                {
                    "runs/r1/nonfinite.json": {
                        "class": "telemetry",
                        "redistribution_status": "not-present",
                        "content_class": "text/json",
                    }
                }
            ),
        )

    archive = _rebuilt(tmp_path, mutate, "nonfinite.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 1
    assert "does not parse as strict JSON" in got.stdout


def test_valid_json_payload_still_passes(tmp_path):
    def mutate(rows):
        rows["runs/r1/meta.json"] = b'{"x": 1}\n'
        _set_json(
            rows,
            "PROVENANCE.json",
            lambda obj: obj["files"].update(
                {
                    "runs/r1/meta.json": {
                        "class": "telemetry",
                        "redistribution_status": "not-present",
                        "content_class": "text/json",
                    }
                }
            ),
        )

    archive = _rebuilt(tmp_path, mutate, "good-json.tar.gz")
    got = run_verify(archive)
    assert got.returncode == 0, got.stdout


# A5 -- records comparison bound to plan and exclusion ledger -----------------


def _witness_rows(rows: dict[str, bytes], prefix: str, session: str) -> None:
    """Add one reconstructable witness run layout under `prefix` to archive `rows`."""
    digest = hashlib.sha256(json.dumps((session,), sort_keys=True).encode()).hexdigest()[:12]
    access = {
        "scope": "request",
        "mcp.method.name": "tools/call",
        "gen_ai.tool.name": "write_file",
        "tool_args": {"path": "/x", "content": session},
        "http.status": 200,
        "tool_is_error": False,
        "session": session,
        "trace.id": "t1",
        "rpc_id": 1,
        "time": "2026-01-01T00:00:00Z",
    }
    body = json.dumps(access, separators=(",", ":"))
    otlp_log = {
        "resourceLogs": [
            {
                "resource": {},
                "scopeLogs": [
                    {
                        "scope": {},
                        "logRecords": [
                            {
                                "observedTimeUnixNano": "1",
                                "body": {"stringValue": body},
                                "attributes": [
                                    {
                                        "key": "log.file.name",
                                        "value": {"stringValue": "gateway.jsonl"},
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    env = {
        "session": session,
        "op": "write_file",
        "resource": "/x",
        "value": digest,
        "principal": "plane-a",
    }
    ledger = dict(env, id=0, step=1)
    added = {
        prefix + "witnesses/spans.jsonl": b"",
        prefix + "witnesses/logs.jsonl": (json.dumps(otlp_log) + "\n").encode(),
        prefix + "witnesses/env.jsonl": (json.dumps(env) + "\n").encode(),
        prefix + "truth/ledger.jsonl": (json.dumps(ledger) + "\n").encode(),
    }
    rows.update(added)
    _set_json(
        rows,
        "PROVENANCE.json",
        lambda obj: obj["files"].update(
            {
                name: {
                    "class": "telemetry" if "truth/" not in name else "kernel-ledger",
                    "redistribution_status": "not-present",
                    "content_class": "text/jsonl",
                }
                for name in added
            }
        ),
    )


def _record(run: str) -> dict:
    table = [0, 0, 0, 0, 0, 0, 1, 0]
    return {
        "run": run,
        "tables": {"a": table, "b": [0] * 8},
        "actions": 1,
        "actions_by_plane": {"a": 1, "b": 0},
        "union_count": 1,
    }


@pytest.fixture
def two_run_archive(tmp_path: Path) -> Path:
    source = tmp_path / "base-two.tar.gz"
    make_archive(source)
    rows = _load_rows(source)
    _witness_rows(rows, "runs/r1/", "s1")
    _witness_rows(rows, "runs/r2/", "s2")
    archive = tmp_path / "two-runs.tar.gz"
    _rewrite_archive(source, archive, rows)
    return archive


def _write_json(path: Path, obj) -> str:
    path.write_text(json.dumps(obj))
    return str(path)


def test_excluded_runs_with_evidence_pass_and_extra_runs_fail(tmp_path, two_run_archive):
    records = _write_json(tmp_path / "records.json", [_record("r1")])
    exclusions = _write_json(
        tmp_path / "exclusions.json", {"r2": ["schedule: kill took effect 6 s late"]}
    )
    plan = _write_json(tmp_path / "plan.json", {"runs": {"r1": "0" * 64, "r2": "1" * 64}})

    # r2 is legitimately present but not analysed: excluded with evidence, in the plan.
    ok = _verify_args(
        two_run_archive, "--records", records, "--exclusions", exclusions, "--plan", plan
    )
    assert ok.returncode == 0, ok.stdout

    # Without the ledger, the same archive fails: r2 is an unexplained extra.
    bare = _verify_args(two_run_archive, "--records", records)
    assert bare.returncode == 1
    assert "absent from records.json" in bare.stdout

    # A plan the analysed+excluded runs do not account for fails.
    bigger_plan = _write_json(tmp_path / "plan-big.json", ["r1", "r2", "r3"])
    unaccounted = _verify_args(
        two_run_archive, "--records", records, "--exclusions", exclusions, "--plan", bigger_plan
    )
    assert unaccounted.returncode == 1
    assert "neither analysed nor excluded" in unaccounted.stdout

    # Analysed runs outside the plan fail.
    small_plan = _write_json(tmp_path / "plan-small.json", ["r1"])
    unplanned = _verify_args(
        two_run_archive, "--records", records, "--exclusions", exclusions, "--plan", small_plan
    )
    assert unplanned.returncode == 1
    assert "not in the plan" in unplanned.stdout


def test_dropping_excluded_runs_to_pass_is_fatal(tmp_path, two_run_archive):
    # A one-run archive "passes" the naive comparison but the ledger says r2 must be
    # preserved as exclusion evidence.
    source = two_run_archive
    rows = _load_rows(source)
    rows = {k: v for k, v in rows.items() if not k.startswith("runs/r2/")}
    dest = tmp_path / "dropped.tar.gz"
    _rewrite_archive(source, dest, rows)
    records = _write_json(tmp_path / "records.json", [_record("r1")])
    exclusions = _write_json(tmp_path / "exclusions.json", {"r2": ["integrity: late call"]})
    got = _verify_args(dest, "--records", records, "--exclusions", exclusions)
    assert got.returncode == 1
    assert "excluded runs are not preserved" in got.stdout


def test_duplicate_record_run_names_are_fatal(tmp_path, two_run_archive):
    records = _write_json(tmp_path / "records.json", [_record("r1"), _record("r1")])
    exclusions = _write_json(tmp_path / "exclusions.json", {"r2": ["integrity: late call"]})
    got = _verify_args(two_run_archive, "--records", records, "--exclusions", exclusions)
    assert got.returncode == 1
    assert "records.json repeats run name" in got.stdout


def test_overlap_between_records_and_exclusions_is_fatal(tmp_path, two_run_archive):
    records = _write_json(tmp_path / "records.json", [_record("r1")])
    exclusions = _write_json(
        tmp_path / "exclusions.json", {"r1": ["x"], "r2": ["integrity: late call"]}
    )
    got = _verify_args(two_run_archive, "--records", records, "--exclusions", exclusions)
    assert got.returncode == 1
    assert "both analysed records and excluded" in got.stdout


def test_exclusion_ledger_without_evidence_is_fatal(tmp_path, two_run_archive):
    records = _write_json(tmp_path / "records.json", [_record("r1")])
    empty = _write_json(tmp_path / "exclusions.json", {"r2": []})
    got = _verify_args(two_run_archive, "--records", records, "--exclusions", empty)
    assert got.returncode == 1
    assert "lacks evidence reasons" in got.stdout


def test_committed_study_ledgers_are_machine_readable_and_consistent():
    """The artifacts the Makefile archive targets pass really bind: plan and exclusion
    ledger cover each other exactly for study 6S and 7S."""
    for study in ("study6s", "study7s"):
        confirm = json.loads((ROOT / "artifacts" / study / "confirm.json").read_text())
        runs = json.loads((ROOT / "artifacts" / study / "runs-sha256.json").read_text())["runs"]
        records = json.loads((ROOT / "artifacts" / study / "records.json").read_text())
        excluded = set(confirm["not_analysed"])
        analysed = {row["run"] for row in records}
        assert len(records) == len(analysed), f"{study}: duplicate record run names"
        assert not (analysed & excluded), f"{study}: overlap"
        assert analysed | excluded == set(runs), f"{study}: plan not exactly accounted"
        assert len(runs) == confirm["plan_runs"], f"{study}: plan count mismatch"
        assert all(confirm["not_analysed"][run] for run in excluded), f"{study}: empty evidence"
