"""Adversarial tests of the evidence-growth policy (D279).

Compression is accepted only when it is a byte-exact, canonical, checksummed
representation. External evidence and expiry are explicit and never silent substitutes
for in-tree evidence. The deletion tests use toy repositories; no fixture of this
repository is removed or rewritten.
"""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import hygiene  # noqa: E402

OWNER_RECORD = "tests/fixtures/repro/owner_decision_packets.json"


def mutate_envelope(obj: dict, **changes) -> str:
    return egp.canonical(obj | changes)


def valid_parts() -> tuple[dict, bytes, str]:
    obj = {"b": [1, 2], "a": "ü"}
    raw = egp.canonical(obj).encode()
    text = egp.dumps_compressed(obj)
    return obj, raw, text


def test_the_envelope_is_lossless_canonical_and_smaller_for_the_owner_record():
    data = (ROOT / OWNER_RECORD).read_bytes()
    raw = egp.decode_compressed(data.decode(), OWNER_RECORD)
    assert json.loads(raw)["packets"], "the payload is the owner-packet record"
    assert egp.dumps_compressed(json.loads(raw)).encode() == data
    assert len(data) < len(raw), "compression is the reason this representation exists"


def test_a_synthetic_envelope_round_trips_exactly():
    obj, raw, text = valid_parts()
    assert egp.decode_compressed(text) == raw
    assert egp.load_compressed_json(text) == obj


def test_exact_byte_json_and_jsonl_envelopes_preserve_formatting():
    raw = b'{"b": 1, "a": [true,  2]}\n'
    text = egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, "x.json")
    assert egp.decode_compressed(text, "x.json") == raw
    assert raw != egp.canonical(json.loads(raw)).encode()
    lines = b'{"b": 1}\n{"a": [true,  2]}\n'
    text = egp.dumps_compressed_exact(lines, egp.JSONL_BYTES_SCHEMA, "x.jsonl")
    assert egp.decode_compressed(text, "x.jsonl") == lines
    for bad in (b"", b'{"a":1}\n\n', b'{"a":1,"a":2}\n'):
        with pytest.raises(egp.PolicyError):
            egp.dumps_compressed_exact(bad, egp.JSONL_BYTES_SCHEMA, "bad.jsonl")
    with pytest.raises(egp.PolicyError, match="nonstandard JSON number"):
        egp.dumps_compressed_exact(b'{"a": NaN}\n', egp.JSON_BYTES_SCHEMA, "bad.json")


def test_exact_byte_compression_is_a_detected_representation_rewrite():
    before = b'{"b": 1, "a": [true,  2]}\n'
    after = egp.dumps_compressed_exact(before, egp.JSON_BYTES_SCHEMA, "x.json").encode()
    row = egp.representation_rewrite_row("artifacts/x.json", "c", before, after, True)
    assert row["semantic_relation"] == "same_bytes_exactly"
    assert row["byte_relation"] == "stored_envelope_bytes_changed"
    assert row["after_encoding"] == egp.JSON_BYTES_SCHEMA
    assert row["registered_post_write_compaction"] is True


def _unicode_escaped_envelope(text: str) -> str:
    schema = egp.COMPRESSED_SCHEMA
    literal = '"' + schema + '"'
    assert literal in text
    return text.replace(literal, '"\\u006c' + schema[1:] + '"', 1)


def test_a_unicode_escaped_schema_cannot_hide_an_envelope_from_the_structural_scan():
    assert not egp.is_compressed_envelope_object({"schema": {"nested": "not-a-schema-name"}})
    _, raw, text = valid_parts()
    hidden = _unicode_escaped_envelope(text)
    assert ('"schema":"' + egp.COMPRESSED_SCHEMA + '"') not in hidden
    rows = egp.compressed_envelopes_in_text(hidden)
    assert len(rows) == 1 and rows[0]["location"] == "$"
    assert any("canonical encoding" in x for x in egp.compressed_findings(hidden, "x.json"))
    assert egp.decode_compressed_object(rows[0]["object"], "x.json") == raw


def test_nested_and_layered_envelopes_are_refused_structurally(tmp_path):
    inner = json.loads(egp.dumps_compressed({"x": 1}))
    folder = tmp_path / "artifacts"
    folder.mkdir()
    plain = folder / "nested.json"
    plain.write_text(egp.canonical({"wrapper": inner}))
    inventory, problems = egp.compressed_inventory(tmp_path, [{"path": "artifacts/nested.json"}])
    assert inventory[0]["valid"] is False
    assert any("nested or repeated" in x for x in problems)

    layered = folder / "layered.json"
    layered.write_text(egp.dumps_compressed({"nested": inner}))
    inventory, problems = egp.compressed_inventory(tmp_path, [{"path": "artifacts/layered.json"}])
    assert inventory[0]["valid"] is False
    assert inventory[0]["nested_compressed_envelopes"] == 1
    assert any("layered opaque evidence" in x for x in problems)


def test_exact_byte_compression_must_match_the_evidence_path_suffix(tmp_path):
    folder = tmp_path / "artifacts"
    folder.mkdir()
    wrong_json = folder / "x.jsonl"
    wrong_json.write_text(egp.dumps_compressed_exact(b'{"a": 1}\n', egp.JSON_BYTES_SCHEMA))
    _, problems = egp.compressed_inventory(tmp_path, [{"path": "artifacts/x.jsonl"}])
    assert any("exact JSON compression cannot stand in" in x for x in problems)

    wrong_jsonl = folder / "y.json"
    wrong_jsonl.write_text(egp.dumps_compressed_exact(b'{"a":1}\n', egp.JSONL_BYTES_SCHEMA))
    _, problems = egp.compressed_inventory(tmp_path, [{"path": "artifacts/y.json"}])
    assert any("exact JSONL compression cannot stand in" in x for x in problems)


def test_an_unparseable_compressed_schema_marker_is_counted_invalid(tmp_path):
    folder = tmp_path / "artifacts"
    folder.mkdir()
    (folder / "bad.json").write_text('{"schema":"' + egp.COMPRESSED_SCHEMA + '"')
    inventory, problems = egp.compressed_inventory(tmp_path, [{"path": "artifacts/bad.json"}])
    assert inventory[0]["valid"] is False
    assert inventory[0]["detection"] == "schema-marker-unparsed"
    assert any("no compressed envelope parses" in x for x in problems)


def test_a_round_trip_mismatch_is_refused_outside_the_pinned_legacy_exceptions(tmp_path):
    raw = egp.canonical({"x": 1}).encode()
    packed = zlib.compress(raw, 1)
    envelope = {
        "schema": egp.COMPRESSED_SCHEMA,
        "compression": egp.LEGACY_COMPRESSION,
        "payload_sha256": hashlib.sha256(raw).hexdigest(),
        "payload_bytes": len(raw),
        "packed_sha256": hashlib.sha256(packed).hexdigest(),
        "payload": base64.b64encode(packed).decode(),
    }
    folder = tmp_path / "artifacts"
    folder.mkdir()
    (folder / "legacy.json").write_text(egp.canonical(envelope))
    inventory, problems = egp.compressed_inventory(tmp_path, [{"path": "artifacts/legacy.json"}])
    assert inventory[0]["valid"] is False
    assert inventory[0]["round_trip"] is False
    assert any("not a pinned legacy round-trip exception" in x for x in problems)


def test_the_dataset_profile_compaction_is_exact_and_registered():
    rows, found = egp.representation_provenance(ROOT)
    assert found == []
    bypath = {row["path"]: row for row in rows}
    row = bypath["artifacts/dataset_tests/profile.json"]
    assert row["writer_bytes"] is True
    assert row["writer_representation"] == "exact_byte_compressed_writer"
    assert row["byte_provenance"] == "exact_byte_compression_after_write_not_writer_bytes"
    assert row["json_value_relation"] == "same_bytes_exactly"
    assert row["writer_preimage_sha256"] != row["sha256"]
    prior = row["prior_compaction"]
    assert prior["compaction_decision"] == "D280"
    assert prior["exact"] is True
    assert prior["same_value_and_key_order"] is True
    assert prior["feeds_exact_compression_preimage"] is True
    for rel in (
        "artifacts/dataset_tests/profile_eight_shares.json",
        "artifacts/dataset_tests/profile_one_share.json",
        "artifacts/dataset_tests/profile.json",
        "artifacts/dataset_tests/repeat.json",
    ):
        assert bypath[rel]["compaction_decision"] == "D352"
        assert bypath[rel]["byte_provenance"] == (
            "exact_byte_compression_after_write_not_writer_bytes"
        )
        assert bypath[rel]["json_value_relation"] == "same_bytes_exactly"
    moved = bypath["tests/fixtures/repro/profile_one_share_execution.json"]
    assert moved["byte_provenance"] == "original_writer_bytes"
    assert moved["compaction_decision"] == "D290"
    packed = bypath["tests/fixtures/repro/availability_owner_rehearsal.json"]
    assert packed["byte_provenance"] == "compressed_envelope_after_write_not_writer_bytes"
    assert packed["json_value_relation"] == "same_value_and_key_order_as_writer_preimage"
    for rel in (
        "tests/fixtures/repro/sim_gate_owner_attack.json",
        "tests/fixtures/repro/sim_gate_owner_consequences.json",
    ):
        assert bypath[rel]["byte_provenance"] == "original_writer_bytes"
        assert bypath[rel]["writer_representation"] == "compact_writer"
        assert bypath[rel]["compaction_decision"] == "D304"
    execution = bypath["tests/fixtures/repro/availability_owner_execution.json"]
    assert execution["byte_provenance"] == "original_writer_bytes"
    assert execution["compaction_decision"] == "D306"
    assert execution["writer_representation"] == "compressed_writer"
    ci = [row for row in rows if row["path"].startswith("tests/fixtures/ci/runs/")]
    assert len(ci) == 13
    assert {row["byte_provenance"] for row in ci} == {
        "compressed_envelope_after_write_not_writer_bytes"
    }
    assert {row["compaction_decision"] for row in ci} == {"D319"}
    assert all(row["writer_bytes"] is True for row in ci)
    assert all(row["writer_representation"] == "ordered_compressed_writer" for row in ci)


@pytest.mark.parametrize(
    "change",
    [
        {"schema": "other"},
        {"compression": "xz"},
        {"payload_sha256": "0" * 64},
        {"packed_sha256": "0" * 64},
        {"payload": 3},
    ],
)
def test_tampered_declarations_are_refused(change):
    _, _, text = valid_parts()
    obj = json.loads(text)
    assert egp.compressed_findings(mutate_envelope(obj, **change), "x.json")


def test_missing_extra_and_wrong_byte_count_fields_are_refused():
    _, raw, text = valid_parts()
    obj = json.loads(text)
    for changed in (
        {k: v for k, v in obj.items() if k != "payload"},
        obj | {"extra": None},
    ):
        assert egp.compressed_findings(egp.canonical(changed), "x.json")
    for count in (len(raw) - 1, len(raw) + 1, -1, 1.5, "many"):
        assert egp.compressed_findings(mutate_envelope(obj, payload_bytes=count), "x.json"), count


def test_noncanonical_outer_json_duplicate_keys_and_bad_base64_are_refused():
    _, _, text = valid_parts()
    assert egp.compressed_findings(" " + text, "x")
    dup = text.replace(
        '"compression":', '"schema":"' + egp.COMPRESSED_SCHEMA + '","compression":', 1
    )
    assert any("repeats key" in x for x in egp.compressed_findings(dup, "x"))
    obj = json.loads(text)
    for bad in (obj["payload"] + "*", obj["payload"] + "\n"):
        assert egp.compressed_findings(mutate_envelope(obj, payload=bad), "x")


def repacked(obj: dict, mutate) -> str:
    packed = bytearray(base64.b85decode(obj["payload"]))
    mutate(packed)
    payload = base64.b85encode(bytes(packed)).decode()
    return mutate_envelope(
        obj, payload=payload, packed_sha256=hashlib.sha256(bytes(packed)).hexdigest()
    )


def test_corrupt_truncated_and_trailing_lzma_bytes_are_refused_even_with_updated_hashes():
    _, _, text = valid_parts()
    obj = json.loads(text)
    assert egp.compressed_findings(repacked(obj, lambda p: p.__setitem__(1, p[1] ^ 1)), "x")
    assert egp.compressed_findings(repacked(obj, lambda p: p.pop()), "x")
    assert egp.compressed_findings(repacked(obj, lambda p: p.extend(b"tail")), "x")


def test_payload_must_be_canonical_json_and_the_reader_ceiling_binds(monkeypatch):
    raw = b'{ "not canonical": true }\n'
    text = egp.canonical(egp.compressed_envelope(raw))
    assert any("not canonical JSON" in x for x in egp.compressed_findings(text, "x"))
    not_json = egp.canonical(egp.compressed_envelope(b"not json"))
    assert any(
        "UTF-8 JSON" in x or "does not parse" in x for x in egp.compressed_findings(not_json, "x")
    )
    for bad in (b'{"x": NaN}\n', b'{"x": Infinity}\n'):
        packed = egp.canonical(egp.compressed_envelope(bad))
        assert any("nonstandard JSON" in x for x in egp.compressed_findings(packed, "x"))
    _, _, valid = valid_parts()
    monkeypatch.setattr(egp, "MAX_COMPRESSED_PAYLOAD_BYTES", 1)
    assert any("reader ceiling" in x for x in egp.compressed_findings(valid, "x"))


def test_ordered_and_canonical_envelopes_speak_of_key_order_exactly():
    obj = {"b": 1, "a": {"d": 2, "c": 3}}
    ordered = egp.dumps_compressed_ordered(obj)
    assert egp.decode_compressed(ordered) == egp.ordered_json_bytes(obj)
    assert json.loads(egp.decode_compressed(ordered)) == obj
    plain = egp.dumps_compressed(obj)
    assert egp.decode_compressed(plain) == egp.canonical(obj).encode()
    assert egp.decode_compressed(plain) != egp.ordered_json_bytes(obj)


def test_legacy_zlib_envelopes_reencode_in_their_declared_compression():
    obj, raw, _ = valid_parts()
    legacy = egp.canonical(egp.compressed_envelope_as(raw, egp.COMPRESSED_SCHEMA, "zlib+base64"))
    assert egp.compressed_findings(legacy, "legacy.json") == []
    assert egp.dump_compressed_value(obj, egp.COMPRESSED_SCHEMA, "zlib+base64") == legacy
    assert json.loads(legacy)["compression"] == "zlib+base64"
    exact_raw = b'{"b": 1, "a": [true,  2]}\n'
    exact_legacy = egp.dumps_compressed_exact(
        exact_raw, egp.JSON_BYTES_SCHEMA, "legacy.json", compression="zlib+base64"
    )
    assert egp.decode_compressed(exact_legacy, "legacy.json") == exact_raw
    assert egp.compressed_findings(exact_legacy, "legacy.json") == []
    with pytest.raises(egp.PolicyError, match="compression is not one of"):
        egp.compressed_envelope_as(raw, egp.COMPRESSED_SCHEMA, "xz")


def _git(cwd: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )
    return r.stdout.strip()


@pytest.fixture
def toy(tmp_path: Path) -> Path:
    root = tmp_path / "toy"
    (root / "scripts").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "tests/fixtures").mkdir(parents=True)
    (root / "scripts/hygiene.py").write_text("MAX_TREE_BYTES = 1_000_000\n")
    (root / "tests/fixtures/frozen-sha256.json").write_text('{"sha256": {}}\n')
    (root / "docs/DECISIONS.md").write_text(
        "**D6. Wait (2026-01-01 UTC).** the owner has not read it.\n\n"
        "**D7. Move one toy artifact (2026-01-02 UTC).** The owner decided this toy move.\n"
    )
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "start")
    return root


def commit_file(root: Path, rel: str, text: str, message: str) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    return _git(root, "rev-parse", "HEAD")


def valid_ref(path: str, raw: bytes) -> dict:
    return {
        "schema": egp.EXTERNAL_SCHEMA,
        "path": path,
        "kind": "toy",
        "payload_sha256": hashlib.sha256(raw).hexdigest(),
        "payload_bytes": len(raw),
        "locator": "release-asset:toy/old.json",
        "decision": 7,
        "reason": "owner-chosen external copy",
        "payload_in_tree": False,
        "counts_as_in_tree_evidence": False,
        "expiry": None,
    }


def compacted_toy(toy: Path) -> tuple[str, dict, dict[str, dict]]:
    rel, obj = "artifacts/run.json", {"b": [1, 2], "a": "x"}
    commit_file(toy, rel, egp.writer_indent1_bytes(obj).decode(), "writer bytes")
    commit = commit_file(toy, rel, egp.compact_json_bytes(obj).decode(), "compact")
    spec = {"writer": "toy-writer", "compaction_decision": "D7", "commit": commit}
    return rel, obj, {rel: spec}


def test_compaction_is_representation_and_changed_or_spaced_bytes_are_not_writer_bytes(toy):
    rel, obj, specs = compacted_toy(toy)
    rows, found = egp.representation_provenance(toy, specs)
    assert found == []
    assert rows[0]["writer_bytes"] is False
    assert rows[0]["byte_provenance"] == "compacted_after_write_not_writer_bytes"
    changed = egp.compact_json_bytes(obj | {"c": 3}).decode()
    commit_file(toy, rel, changed, "another compact value")
    _, found = egp.representation_provenance(toy, specs)
    assert any("not writer bytes or the registered exact compaction" in x for x in found)
    (toy / rel).write_text(json.dumps(obj) + "\n")
    rows, found = egp.representation_provenance(toy, specs)
    assert rows[0]["byte_provenance"] == "unproven_not_writer_bytes"
    assert any("not writer bytes or the registered exact compaction" in x for x in found)
    commit_file(toy, rel, egp.writer_indent1_bytes(obj).decode(), "writer bytes again")
    rows, found = egp.representation_provenance(toy, specs)
    assert found == [] and rows[0]["byte_provenance"] == "original_writer_bytes"


def test_post_policy_scan_separates_bytes_from_semantics_and_flags_new_compaction(toy, monkeypatch):
    rel, obj, specs = compacted_toy(toy)
    since = _git(toy, "rev-parse", specs[rel]["commit"] + "^")
    scan, found = egp.post_policy_rewrites(toy, since)
    assert len(scan["representation_only_rewrites"]) == 1
    row = scan["representation_only_rewrites"][0]
    assert row["path"] == rel
    assert row["semantic_relation"] == "same_json_value"
    assert row["byte_relation"] == "payload_bytes_changed"
    assert row["key_order_preserved"] is True
    assert (row["before_serialization"], row["after_serialization"]) == ("indent1", "compact")
    assert row["registered_post_write_compaction"] is False
    assert any("not a registered post-write compaction" in x for x in found)
    monkeypatch.setattr(egp, "POST_WRITE_COMPACTIONS", specs)
    scan, found = egp.post_policy_rewrites(toy, since)
    assert found == []
    assert scan["representation_only_rewrites"][0]["registered_post_write_compaction"] is True
    changed = egp.compact_json_bytes(obj | {"c": 3}).decode()
    commit_file(toy, rel, changed, "a real value change")
    scan, found = egp.post_policy_rewrites(toy, since)
    assert len(scan["representation_only_rewrites"]) == 1


def test_post_policy_scan_compares_compressed_payloads_without_rewriting_them(toy):
    rel, obj = "artifacts/run.json", {"b": [1, 2], "a": "x"}
    first = commit_file(toy, rel, egp.writer_indent1_bytes(obj).decode(), "writer bytes")
    commit = commit_file(toy, rel, egp.dumps_compressed(obj), "compress the record")
    stored = (toy / rel).read_bytes()
    scan, found = egp.post_policy_rewrites(toy, first)
    assert (toy / rel).read_bytes() == stored
    (row,) = scan["representation_only_rewrites"]
    assert row["commit"] == commit
    assert (row["before_encoding"], row["after_encoding"]) == (
        "plain-json",
        "compressed-envelope",
    )
    assert row["semantic_relation"] == "same_json_value"
    assert row["byte_relation"] == "payload_bytes_changed"
    assert row["registered_post_write_compaction"] is False
    assert any("not a registered post-write compaction" in x for x in found)


def test_exact_byte_compression_has_exact_provenance_and_scan_detection(toy, monkeypatch):
    rel = "artifacts/lines.jsonl"
    raw = b'{"b": 1}\n{"a": [true,  2]}\n'
    first = commit_file(toy, rel, raw.decode(), "plain jsonl writer bytes")
    packed = egp.dumps_compressed_exact(raw, egp.JSONL_BYTES_SCHEMA, rel)
    commit = commit_file(toy, rel, packed, "exact-byte compression")
    scan, found = egp.post_policy_rewrites(toy, first)
    (row,) = scan["representation_only_rewrites"]
    assert row["semantic_relation"] == "same_bytes_exactly"
    assert row["after_encoding"] == egp.JSONL_BYTES_SCHEMA
    assert any("not a registered post-write compaction" in x for x in found)
    spec = {
        rel: {
            "writer": "toy-writer",
            "compaction_decision": "D7",
            "commit": commit,
            "kind": "exact_byte_compression",
        }
    }
    rows, found = egp.representation_provenance(toy, spec)
    assert found == []
    assert rows[0]["byte_provenance"] == "exact_byte_compression_after_write_not_writer_bytes"
    assert rows[0]["json_value_relation"] == "same_bytes_exactly"
    assert rows[0]["writer_preimage_sha256"] == hashlib.sha256(raw).hexdigest()
    inventory, problems = egp.compressed_inventory(toy, [{"path": rel}])
    assert problems == []
    assert inventory[0]["payload_sha256"] == hashlib.sha256(raw).hexdigest()
    assert inventory[0]["round_trip"] is True
    monkeypatch.setattr(egp, "POST_WRITE_COMPACTIONS", spec)
    scan, found = egp.post_policy_rewrites(toy, first)
    assert found == []
    assert scan["representation_only_rewrites"][0]["registered_post_write_compaction"] is True


def test_post_policy_scan_sees_an_uncommitted_compaction_before_it_is_committed(toy):
    rel, obj = "artifacts/run.json", {"b": [1, 2], "a": "x"}
    first = commit_file(toy, rel, egp.writer_indent1_bytes(obj).decode(), "writer bytes")
    (toy / rel).write_text(egp.compact_json_bytes(obj).decode())
    scan, found = egp.post_policy_rewrites(toy, first)
    assert scan["representation_only_rewrites"] == []
    (row,) = scan["worktree_representation_only_rewrites"]
    assert row["commit"] == "working-tree"
    assert row["semantic_relation"] == "same_json_value"
    assert row["byte_relation"] == "payload_bytes_changed"
    assert any("working tree" in x for x in found)


def deleted_toy(toy: Path) -> tuple[str, bytes, str]:
    raw = b'{"old": true}\n'
    commit_file(toy, "artifacts/old.json", raw.decode(), "add evidence")
    (toy / "artifacts/old.json").unlink()
    _git(toy, "add", "-A")
    _git(toy, "commit", "-qm", "delete evidence")
    return "artifacts/old.json", raw, _git(toy, "rev-parse", "HEAD")


def test_history_deletion_is_visible_and_only_a_valid_tombstone_answers_it(toy):
    path, raw, removed = deleted_toy(toy)
    report = egp.audit(toy)
    assert any(path in x and "without" in x for x in report["problems"])
    stone = {
        "schema": egp.TOMBSTONE_SCHEMA,
        "path": path,
        "payload_sha256": hashlib.sha256(raw).hexdigest(),
        "payload_bytes": len(raw),
        "decision": 7,
        "reason": "owner-chosen external retention",
        "replacement": valid_ref(path, raw),
    }
    name = egp.tombstone_name(path)
    commit_file(toy, name, egp.canonical(stone), "tombstone")
    report = egp.audit(toy)
    assert not any(path in x and "without" in x for x in report["problems"])
    assert report["retention_objects"] == 1


def test_repeated_deletion_cycles_with_different_bytes_cannot_use_one_tombstone(toy):
    commit_file(toy, "artifacts/old.json", '{"v": 1}\n', "add v1")
    (toy / "artifacts/old.json").unlink()
    _git(toy, "add", "-A")
    _git(toy, "commit", "-qm", "delete v1")
    commit_file(toy, "artifacts/old.json", '{"v": 2}\n', "add v2")
    (toy / "artifacts/old.json").unlink()
    _git(toy, "add", "-A")
    _git(toy, "commit", "-qm", "delete v2")
    raw = b'{"v": 2}\n'
    stone = {
        "schema": egp.TOMBSTONE_SCHEMA,
        "path": "artifacts/old.json",
        "payload_sha256": hashlib.sha256(raw).hexdigest(),
        "payload_bytes": len(raw),
        "decision": 7,
        "reason": "owner-chosen external retention",
        "replacement": valid_ref("artifacts/old.json", raw),
    }
    commit_file(toy, egp.tombstone_name("artifacts/old.json"), egp.canonical(stone), "tombstone")
    assert any("no single parent-side payload" in x for x in egp.audit(toy)["problems"])


def test_a_tombstone_is_held_to_name_owner_hash_commit_and_replacement(toy):
    path, raw, removed = deleted_toy(toy)
    stone = {
        "schema": egp.TOMBSTONE_SCHEMA,
        "path": path,
        "payload_sha256": hashlib.sha256(raw).hexdigest(),
        "payload_bytes": len(raw),
        "decision": 7,
        "reason": "owner-chosen external retention",
        "replacement": valid_ref(path, raw),
    }
    where = egp.tombstone_name(path)
    assert egp.tombstone_findings(stone, where, toy) == []
    assert egp.tombstone_findings(stone, "artifacts/evidence-tombstones/wrong.json", toy)
    for change in (
        {"decision": 6},
        {"decision": 8},
        {"payload_bytes": len(raw) + 1},
        {"replacement": valid_ref(path, raw) | {"counts_as_in_tree_evidence": True}},
    ):
        assert egp.tombstone_findings(stone | change, where, toy), change


def test_external_refs_never_count_as_in_tree_and_expiry_needs_an_owner_decision(toy):
    path, raw, _ = deleted_toy(toy)
    ref = valid_ref(path, raw)
    assert egp.external_ref_findings(ref, "ref.json", toy) == []
    bad_expiry = ref | {"expiry": {"decision": 6, "when": "after the next holder"}}
    for changed in (
        ref | {"payload_in_tree": True},
        ref | {"counts_as_in_tree_evidence": True},
        ref | {"locator": "/tmp/old.json"},
        ref | {"locator": "../old.json"},
        bad_expiry,
        ref | {"expiry": {"decision": 7}},
    ):
        assert egp.external_ref_findings(changed, "ref.json", toy)


def test_a_merge_commit_cannot_hide_an_evidence_deletion(toy):
    base = _git(toy, "branch", "--show-current")
    commit_file(toy, "artifacts/old.json", '{"old": true}\n', "add evidence")
    _git(toy, "checkout", "-qb", "side")
    commit_file(toy, "side.txt", "side\n", "side work")
    _git(toy, "checkout", "-q", base)
    commit_file(toy, "main.txt", "main\n", "main work")
    _git(toy, "checkout", "-q", "side")
    _git(toy, "merge", "--no-commit", base)
    (toy / "artifacts/old.json").unlink()
    _git(toy, "add", "-A")
    _git(toy, "commit", "-qm", "merge with deletion")
    found = egp.audit(toy)["problems"]
    assert any("artifacts/old.json" in x and "without" in x for x in found)


def test_replacement_is_visible_without_being_misread_as_absent_evidence(toy):
    commit_file(toy, "artifacts/old.json", '{"old": true}\n', "add evidence")
    (toy / "artifacts/old.json").unlink()
    _git(toy, "add", "-A")
    _git(toy, "commit", "-qm", "delete evidence")
    commit_file(toy, "artifacts/old.json", '{"new": true}\n', "replace evidence")
    report = egp.audit(toy)
    (row,) = report["deleted_and_later_replaced"]
    assert row["path"] == "artifacts/old.json"
    assert row["deleted_payload_sha256"] != row["present_payload_sha256"]
    assert row["deleted_payload_bytes"] and row["present_payload_bytes"]
    assert not any("artifacts/old.json" in x for x in report["problems"])


def test_decode_cli_writes_the_exact_payload(tmp_path):
    _, raw, text = valid_parts()
    path = tmp_path / "x.json"
    path.write_text(text)
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts/evidence_growth_policy.py"), "--decode", str(path)],
        check=True,
        capture_output=True,
    )
    assert r.stdout == raw


def test_hygiene_holds_a_compressed_artifact_to_the_same_negative_controls():
    _, _, text = valid_parts()
    assert hygiene.artifact_findings("x.json", text.encode()) == []
    broken = json.loads(text) | {"payload_bytes": 0}
    found = hygiene.artifact_findings("x.json", egp.canonical(broken).encode())
    assert any("declared" in x or "overlong" in x for x in found)


def test_a_working_copy_deletion_is_not_a_hidden_absence(toy):
    raw = b'{"old": true}\n'
    commit_file(toy, "artifacts/old.json", raw.decode(), "add evidence")
    (toy / "artifacts/old.json").unlink()
    found = egp.audit(toy)["problems"]
    assert any("artifacts/old.json" in x and "working copy" in x for x in found)


def test_the_tree_audit_accounts_for_every_byte_and_makes_no_choice():
    report = egp.audit(ROOT)
    assert report["problems"] == []
    assert sum(x["bytes"] for x in report["byte_budgets"]) == report["tree"]["bytes"]
    assert sum(x["files"] for x in report["byte_budgets"]) == report["tree"]["files"]
    assert all(
        not x["chosen"] and x["content_bytes_removed"] == 0 for x in report["cap_move_examples"]
    )
    assert report["representation_policy_decision"] == "D292"
    compressed = {x["path"]: x for x in report["compressed_json"]}
    assert compressed[OWNER_RECORD]["round_trip"] is True
    assert compressed[OWNER_RECORD]["payload_bytes"] > compressed[OWNER_RECORD]["stored_bytes"]
    optional = compressed["tests/fixtures/repro/optional_targetgate_2781158.json"]
    assert optional["bytes_not_spent"] == optional["payload_bytes"] - optional["stored_bytes"]
    biblio = compressed["tests/fixtures/paper/bibliography.json"]
    assert biblio["round_trip"] is True and biblio["bytes_not_spent"] > 0
    provenance = {x["path"]: x for x in report["representation_provenance"]}
    optional_chain = provenance["tests/fixtures/repro/optional_targetgate_2781158.json"]
    assert optional_chain["json_value_relation"] == "same_bytes_exactly"
    assert optional_chain["writer_bytes"] is True
    drift_chain = provenance["tests/fixtures/release/drift_5ab91b2_at_7e63ea4.json"]
    assert drift_chain["json_value_relation"] == "same_bytes_exactly"
    assert drift_chain["compaction_decision"] == "D341"
    release_paths = [
        "tests/fixtures/release/evidence_order_predict_854f2f6.json",
        "tests/fixtures/release/holder_chain_2e8523e.json",
        "tests/fixtures/release/holder_chain_7e63ea4.json",
        "tests/fixtures/release/prevalidate_predict_fae7dfb.json",
    ]
    release_rows = []
    for rel in release_paths:
        data = (ROOT / rel).read_bytes()
        payload, kind = egp.json_representation_payload(data, rel)
        assert kind == "compressed-envelope"
        release_rows.append((rel, payload, data))
        assert provenance[rel]["compaction_decision"] == "D359"
    pre = [[rel, len(payload), egp.sha256(payload)] for rel, payload, _ in release_rows]
    post = [[rel, len(data), egp.sha256(data)] for rel, _, data in release_rows]
    assert egp.sha256(egp.canonical(pre).encode()) == (
        "66d35e4b6fe3f54e8b95f74f1e79d16cc5b2a3459282f88809cffec1332b2d91"
    )
    assert egp.sha256(egp.canonical(post).encode()) == (
        "08017c97f685caea3566f76b4d4d9b51bf0c9857790e17b191f1177451ab55eb"
    )
    biblio_chain = provenance["tests/fixtures/paper/bibliography.json"]
    assert biblio_chain["byte_provenance"] == (
        "exact_byte_compression_after_write_not_writer_bytes"
    )
    assert biblio_chain["writer_preimage_sha256"] == biblio["payload_sha256"]
    assert biblio_chain["compaction_decision"] == "D342"
    assert "tests/fixtures/paper/" in egp.EVIDENCE_PREFIXES
    assert all(row.get("round_trip") is True for row in compressed.values())
    assert all(row["nested_compressed_envelopes"] == 0 for row in compressed.values())
    for rel in (
        "tests/fixtures/repro/availability_owner_rehearsal.json",
        "tests/fixtures/repro/profile_one_share_rehearsal.json",
    ):
        assert compressed[rel]["round_trip"] is True
    summary = report["compressed_integrity"]
    assert summary["envelopes"] == len(compressed)
    assert summary["valid"] + summary["invalid"] == len(compressed)
    assert summary["invalid"] == 0
    assert summary["round_trip_false"] == 0
    assert summary["pinned_legacy_round_trip_exceptions"] == 0
    assert summary["nested_compressed_envelopes"] == 0
    scan = report["post_policy_rewrites"]
    assert scan["status"] == "scanned"
    assert all(x["registered_post_write_compaction"] for x in scan["representation_only_rewrites"])


def test_visible_bytes_price_untracked_growth_before_it_is_staged(toy):
    before = egp.audit(toy)["tree"]
    (toy / "new.txt").write_text("12345")
    after = egp.audit(toy)["tree"]
    assert after["bytes"] == before["bytes"]
    assert after["visible_bytes"] == before["visible_bytes"] + 5
    assert after["visible_headroom_bytes"] == before["visible_headroom_bytes"] - 5


def test_pending_input_is_measured_and_absence_is_not_zero(tmp_path):
    pending = tmp_path / "pending.json"
    pending.write_bytes(b"x" * 17)
    report = egp.audit(ROOT, [str(pending)])
    assert report["tree"]["pending"]["bytes"] == 17
    assert report["tree"]["headroom_after_pending_bytes"] == (
        report["tree"]["visible_headroom_bytes"] - 17
    )
    assert egp.audit(ROOT)["tree"]["pending"] is None
    with pytest.raises(egp.PolicyError):
        egp.audit(ROOT, [str(tmp_path / "missing")])
