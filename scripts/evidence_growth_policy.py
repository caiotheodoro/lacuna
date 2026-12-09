#!/usr/bin/env python3
"""Evidence-growth policy: lossless compression, byte budgets and explicit absence.

  uv run python scripts/evidence_growth_policy.py [--json] [--pending PATH] [--decode FILE]

Nothing here chooses removal, expiry, external storage, compression or a larger cap.
Compressed envelopes are representations, never summaries; exact-byte JSON/JSONL
envelopes preserve formatting byte for byte. External references are never in-tree
evidence. A tombstone is the only admissible absence of evidence once tracked. D279.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import lzma
import re
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HYGIENE = "scripts/hygiene.py"
LOG = "docs/DECISIONS.md"
FROZEN_RECORD = "tests/fixtures/frozen-sha256.json"
COMPRESSED_SCHEMA = "lacuna-compressed-json/1"
ORDERED_COMPRESSED_SCHEMA = "lacuna-ordered-compressed-json/1"
JSON_BYTES_SCHEMA = "lacuna-compressed-json-bytes/1"
JSONL_BYTES_SCHEMA = "lacuna-compressed-jsonl-bytes/1"
EXACT_BYTES_SCHEMAS = {JSON_BYTES_SCHEMA, JSONL_BYTES_SCHEMA}
COMPRESSED_SCHEMAS = {
    COMPRESSED_SCHEMA,
    ORDERED_COMPRESSED_SCHEMA,
    JSON_BYTES_SCHEMA,
    JSONL_BYTES_SCHEMA,
}
COMPRESSION = "lzma+base85"
LEGACY_COMPRESSION = "zlib+base64"
COMPRESSIONS = {COMPRESSION, LEGACY_COMPRESSION}
# The two pre-lzma rehearsal envelopes decode exactly but do not re-encode to their
# stored bytes. Those two legacy representations are pinned here; a round-trip mismatch
# anywhere else, or a changed payload in one of these two, is an integrity finding.
LEGACY_ROUND_TRIP_EXCEPTIONS = {
    "tests/fixtures/repro/availability_owner_rehearsal.json": {
        "compression": LEGACY_COMPRESSION,
        "payload_sha256": ("d58fecbb1fe37ea01e4ee0bbb23aa868d448b82bd9d7559e26ebd779215e70c7"),
    },
    "tests/fixtures/repro/profile_one_share_rehearsal.json": {
        "compression": LEGACY_COMPRESSION,
        "payload_sha256": ("04d75b3632aeb8afa0d4a7b29958f32430b40d5ba385b44ee182261805ec3c3a"),
    },
}
COMPRESSED_KEYS = {
    "schema",
    "compression",
    "payload_sha256",
    "payload_bytes",
    "packed_sha256",
    "payload",
}
# A compressed file is still a file in a slim tree. This is a resource ceiling for the
# reader, not permission for evidence of that size.
MAX_COMPRESSED_PAYLOAD_BYTES = 8_000_000
EXTERNAL_SCHEMA = "lacuna-external-evidence-ref/1"
TOMBSTONE_SCHEMA = "lacuna-evidence-tombstone/1"
EXTERNAL_KEYS = {
    "schema",
    "path",
    "kind",
    "payload_sha256",
    "payload_bytes",
    "locator",
    "decision",
    "reason",
    "payload_in_tree",
    "counts_as_in_tree_evidence",
    "expiry",
}
TOMBSTONE_KEYS = {
    "schema",
    "path",
    "payload_sha256",
    "payload_bytes",
    "decision",
    "reason",
    "replacement",
}
REFERENCE_DIRS = ("artifacts/evidence-refs", "artifacts/evidence-tombstones")
# Registered post-write representation changes are never prior writer-byte provenance.
POST_WRITE_COMPACTIONS = {
    "artifacts/dataset_tests/profile.json": {
        "writer": "scripts/dataset_tests_profile.py",
        "compaction_decision": "D352",
        "commit": "3e8fbb8049ae0e59c924ed9773411066180c1468",
        "kind": "exact_byte_compression",
        "prior_compaction": {
            "compaction_decision": "D280",
            "commit": "cdaf2cde1acb2fc45018daf2aac02833040b4ab3",
            "kind": "whitespace_compaction",
        },
    },
    "tests/fixtures/repro/profile_one_share_execution.json": {
        "writer": "scripts/profile_one_share_execution.py",
        "compaction_decision": "D290",
        "commit": "694d4670a1247d1c2b53b7ecd8a30761746f406a",
        "kind": "writer_format_migration",
    },
    "tests/fixtures/repro/availability_owner_rehearsal.json": {
        "writer": "scripts/availability_owner_rehearsal.py",
        "compaction_decision": "D299",
        "commit": "e963f0d4e581be557164cd331c042698cf909da3",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/repro/profile_one_share_rehearsal.json": {
        "writer": "scripts/profile_one_share_execution.py",
        "compaction_decision": "D298",
        "commit": "8ab5a72edf8052071bf4c05c03135420b15a7fe2",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/repro/floor_census_fixtures.json": {
        "writer": "scripts/floor_census_fixtures.py",
        "compaction_decision": "D302",
        "commit": "403914e943a557fe4da62a7ddc1b650ec5483ec6",
        "kind": "compressed_envelope_reencoding",
    },
    "tests/fixtures/repro/sim_gate_owner_attack.json": {
        "writer": "scripts/sim_gate_owner_attack.py",
        "compaction_decision": "D304",
        "commit": "a2f44e4799aac4baafe3cba71f1ef09cefdfc5ff",
        "kind": "writer_format_migration",
        "writer_format": "compact_json",
    },
    "tests/fixtures/repro/sim_gate_owner_consequences.json": {
        "writer": "scripts/sim_gate_owner_consequences.py",
        "compaction_decision": "D304",
        "commit": "a2f44e4799aac4baafe3cba71f1ef09cefdfc5ff",
        "kind": "writer_format_migration",
        "writer_format": "compact_json",
    },
    "tests/fixtures/repro/availability_owner_execution.json": {
        "writer": "scripts/availability_owner_execution.py",
        "compaction_decision": "D306",
        "commit": "b2313a6afc1f55b270be5bebc52ac78a85b2f48c",
        "kind": "writer_format_migration",
    },
    "tests/fixtures/ci/runs/46630516146.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46635011823.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46640853134.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46647756538.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46649753505.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46811868271.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46812348174.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46813050769.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46823267696.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46824139436.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46851635938.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46920403750.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/ci/runs/46983970661.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D319",
        "commit": "accdab5a7147f4764e02178c699c396e8d9fbd6e",
        "kind": "compressed_envelope_migration",
    },
    "tests/fixtures/repro/optional_targetgate_2781158.json": {
        "writer": "scripts/optional_targetgate_evidence.py",
        "compaction_decision": "D335",
        "commit": "008b4f1cfe67d4a810e8b3bf2aa5d99062c8acb1",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/repro/tree_size_owner_evidence.json": {
        "writer": "wave-16 measurement assembly",
        "compaction_decision": "D338",
        "commit": "d4ca45a9fa77193fab6f7c426702aa4eda1b816b",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/ci/shares_runs.json": {
        "writer": "scripts/ci_runs.py",
        "compaction_decision": "D340",
        "commit": "2615c1111dec4c0cea4ea8ff91bd96bf30602bf9",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/release/drift_5ab91b2_at_7e63ea4.json": {
        "writer": "scripts/release_drift.py",
        "compaction_decision": "D341",
        "commit": "65da0b6ab50e8bcf634a546276fe9f8da5cfa55b",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/paper/bibliography.json": {
        "writer": "scripts/check_bibliography.py",
        "compaction_decision": "D342",
        "commit": "e6d22ef0156f0317159b7fc126f19be2e99d094c",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/repro/stopped_marks_7e63ea4.json": {
        "writer": "scripts/stopped_marks.py",
        "compaction_decision": "D343",
        "commit": "27277ea568889aa1a8a0ad69d6c1f1e21732b24d",
        "kind": "exact_byte_compression",
    },
    "artifacts/dataset_tests/profile_eight_shares.json": {
        "writer": "scripts/dataset_tests_profile.py",
        "compaction_decision": "D352",
        "commit": "3e8fbb8049ae0e59c924ed9773411066180c1468",
        "kind": "exact_byte_compression",
    },
    "artifacts/dataset_tests/profile_one_share.json": {
        "writer": "scripts/dataset_tests_profile.py",
        "compaction_decision": "D352",
        "commit": "3e8fbb8049ae0e59c924ed9773411066180c1468",
        "kind": "exact_byte_compression",
    },
    "artifacts/dataset_tests/repeat.json": {
        "writer": "scripts/dataset_tests_profile_repeat.py",
        "compaction_decision": "D352",
        "commit": "3e8fbb8049ae0e59c924ed9773411066180c1468",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/release/evidence_order_predict_854f2f6.json": {
        "writer": "scripts/evidence_order.py",
        "compaction_decision": "D367",
        "commit": "4a21f1ccafdf5ef1cf27e91fb86338b98f231229",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/release/holder_chain_2e8523e.json": {
        "writer": "scripts/release_movement.py",
        "compaction_decision": "D367",
        "commit": "4a21f1ccafdf5ef1cf27e91fb86338b98f231229",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/release/holder_chain_7e63ea4.json": {
        "writer": "scripts/release_movement.py",
        "compaction_decision": "D367",
        "commit": "4a21f1ccafdf5ef1cf27e91fb86338b98f231229",
        "kind": "exact_byte_compression",
    },
    "tests/fixtures/release/prevalidate_predict_fae7dfb.json": {
        "writer": "scripts/release_holder_prevalidate.py",
        "compaction_decision": "D367",
        "commit": "4a21f1ccafdf5ef1cf27e91fb86338b98f231229",
        "kind": "exact_byte_compression",
    },
}
EVIDENCE_PREFIXES = (
    "artifacts/",
    "tests/fixtures/repro/",
    "tests/fixtures/release/",
    "tests/fixtures/ci/",
    "tests/fixtures/dataset_upload/",
    "tests/fixtures/paper/",
)
_SHA = re.compile(r"^[0-9a-f]{64}$")
_ENTRY = re.compile(r"(?ms)^\*\*D{n}\. .*?(?=^\*\*D[1-9][0-9]*\. |\Z)")
ENTRY_RE = re.compile(_ENTRY.pattern.replace("{n}", "([1-9][0-9]*)"))
OWNER_GRANT_RE = re.compile(
    r"(?m)^owner-apply-authorization: (?P<choice>\S+) through (?P<script>\S+) "
    r"by (?P<owner>\S+); terms=(?P<terms>\S+)[ \t]*$"
)
OWNER_WITHDRAW_RE = re.compile(r"(?m)^owner-apply-withdrawal: D(?P<decision>[1-9][0-9]*)[ \t]*$")
OWNER_UNREAD_MARKS = ("owner has not read it", "ai-written", "written by an ai")


def owner_apply_grants(log: str) -> dict[int, tuple[str, str, str, tuple[str, ...]]]:
    """Active exact machine grants in decision order; later exact withdrawals remove them."""
    active = {}
    for hit in ENTRY_RE.finditer(log):
        number, body = int(hit.group(1)), hit.group(0)
        lowered = body.lower()
        if any(mark in lowered for mark in OWNER_UNREAD_MARKS):
            continue
        events = []
        for m in OWNER_GRANT_RE.finditer(body):
            terms = () if m["terms"] == "-" else tuple(m["terms"].split(","))
            events.append(
                (m.start(), "grant", (m["choice"], m["script"], m["owner"], terms))
            )
        for m in OWNER_WITHDRAW_RE.finditer(body):
            events.append((m.start(), "withdrawal", int(m["decision"])))
        for _, kind, value in sorted(events):
            if kind == "grant":
                active[number] = value
            else:
                active.pop(value, None)
    return active


class PolicyError(Exception):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def compressed_envelope_as(raw: bytes, schema: str, compression: str) -> dict:
    """An envelope in exactly the declared compression; legacy is readback only."""
    if schema not in COMPRESSED_SCHEMAS:
        raise PolicyError(f"unknown compressed JSON schema {schema}")
    if compression == COMPRESSION:
        packed = lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME)
        encoded = base64.b85encode(packed).decode()
    elif compression == LEGACY_COMPRESSION:
        packed = zlib.compress(raw, 9)
        encoded = base64.b64encode(packed).decode()
    else:
        raise PolicyError(f"compression is not one of {sorted(COMPRESSIONS)}")
    return {
        "schema": schema,
        "compression": compression,
        "payload_sha256": sha256(raw),
        "payload_bytes": len(raw),
        "packed_sha256": sha256(packed),
        "payload": encoded,
    }


def compressed_envelope(raw: bytes, schema: str = COMPRESSED_SCHEMA) -> dict:
    return compressed_envelope_as(raw, schema, COMPRESSION)


def ordered_json_bytes(obj: object) -> bytes:
    """Compact JSON in the object's own insertion order."""
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def dumps_compressed(obj: object) -> str:
    """Canonical compressed JSON for `obj`; the payload is canonical uncompressed JSON."""
    raw = canonical(obj).encode()
    return canonical(compressed_envelope(raw))


def dumps_compressed_ordered(obj: object) -> str:
    """Lossless compressed JSON whose payload preserves insertion order."""
    return canonical(compressed_envelope(ordered_json_bytes(obj), ORDERED_COMPRESSED_SCHEMA))


def dump_compressed_value(obj: object, schema: str, compression: str = COMPRESSION) -> str:
    raw = (
        ordered_json_bytes(obj) if schema == ORDERED_COMPRESSED_SCHEMA else canonical(obj).encode()
    )
    return canonical(compressed_envelope_as(raw, schema, compression))


def _json_value(text: str, where: str) -> object:
    repeated = []

    def pairs(items):
        keys = [k for k, _ in items]
        repeated.extend(k for k in set(keys) if keys.count(k) > 1)
        return dict(items)

    def constant(value):
        raise ValueError(f"nonstandard JSON number {value}")

    try:
        obj = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except ValueError as e:
        raise PolicyError(f"{where}: does not parse as JSON ({e})") from e
    if repeated:
        raise PolicyError(f"{where}: repeats key {sorted(repeated)[0]!r}")
    return obj


def _object(text: str, where: str) -> dict:
    obj = _json_value(text, where)
    if not isinstance(obj, dict):
        raise PolicyError(f"{where}: is not a JSON object")
    return obj


def validate_exact_payload(raw: bytes, schema: str, where: str) -> None:
    """Refuse bytes the named exact-byte evidence encoding does not admit."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise PolicyError(f"{where}: exact-byte payload is not UTF-8") from e
    if schema == JSON_BYTES_SCHEMA:
        _json_value(text, where + " exact JSON payload")
    elif schema == JSONL_BYTES_SCHEMA:
        lines = text.splitlines()
        if not lines or any(not line for line in lines):
            raise PolicyError(f"{where}: exact JSONL payload is empty or has an empty line")
        for number, line in enumerate(lines, 1):
            _json_value(line, f"{where} exact JSONL line {number}")
    else:
        raise PolicyError(f"{where}: schema is not an exact-byte compression schema")


def dumps_compressed_exact(
    raw: bytes,
    schema: str,
    where: str = "exact-byte compression",
    compression: str = COMPRESSION,
) -> str:
    """A lossless envelope whose payload is byte-for-byte `raw`, not canonicalized JSON."""
    validate_exact_payload(raw, schema, where)
    return canonical(compressed_envelope_as(raw, schema, compression))


def _inflate(packed: bytes, expected: int, compression: str) -> bytes:
    if expected > MAX_COMPRESSED_PAYLOAD_BYTES:
        raise PolicyError(
            f"declared payload is {expected} bytes, above the reader ceiling "
            f"{MAX_COMPRESSED_PAYLOAD_BYTES}"
        )
    if compression == LEGACY_COMPRESSION:
        inflater = zlib.decompressobj()
        try:
            out = inflater.decompress(packed, expected + 1)
        except zlib.error as e:
            raise PolicyError(f"payload is not the zlib stream it declares ({e})") from e
    elif compression == COMPRESSION:
        inflater = lzma.LZMADecompressor()
        try:
            out = inflater.decompress(packed, expected + 1)
        except lzma.LZMAError as e:
            raise PolicyError(f"payload is not the lzma stream it declares ({e})") from e
    else:
        raise PolicyError(f"compression is not one of {sorted(COMPRESSIONS)}")
    if len(out) > expected:
        raise PolicyError("payload expands beyond its declared byte count")
    if not inflater.eof:
        raise PolicyError(f"payload is a truncated or overlong {compression.split('+')[0]} stream")
    if inflater.unused_data:
        raise PolicyError(f"payload has bytes after the {compression.split('+')[0]} stream")
    return out


def decode_compressed_object(obj: dict, where: str = "compressed JSON") -> bytes:
    """The validated payload of one compressed-envelope object, or PolicyError.

    Unlike `decode_compressed`, this does not ask whether the bytes that carried `obj`
    were the canonical outer encoding. That separation matters for audit only: a
    noncanonical or nested object is never accepted as evidence representation, but its
    hash-valid payload is still decoded so opacity cannot hide a key-shaped string from
    the privacy scanner.
    """
    if not is_compressed_envelope_object(obj):
        raise PolicyError(f"{where}: schema is not one of {sorted(COMPRESSED_SCHEMAS)}")
    if set(obj) != COMPRESSED_KEYS:
        raise PolicyError(f"{where}: keys are not exactly {sorted(COMPRESSED_KEYS)}")
    compression = obj["compression"]
    if not isinstance(compression, str) or compression not in COMPRESSIONS:
        raise PolicyError(f"{where}: compression is not one of {sorted(COMPRESSIONS)}")
    if not isinstance(obj["payload_bytes"], int) or obj["payload_bytes"] < 0:
        raise PolicyError(f"{where}: payload_bytes is not a nonnegative integer")
    for key in ("payload_sha256", "packed_sha256"):
        if not isinstance(obj[key], str) or not _SHA.fullmatch(obj[key]):
            raise PolicyError(f"{where}: {key} is not a lowercase SHA-256")
    legacy = obj["compression"] == LEGACY_COMPRESSION
    encoding = "base64" if legacy else "base85"
    if not isinstance(obj["payload"], str):
        raise PolicyError(f"{where}: payload is not a {encoding} string")
    try:
        packed = (
            base64.b64decode(obj["payload"], validate=True)
            if legacy
            else base64.b85decode(obj["payload"])
        )
    except (binascii.Error, ValueError) as e:
        raise PolicyError(f"{where}: payload is not strict {encoding}") from e
    canonical_packed = (
        base64.b64encode(packed).decode() if legacy else base64.b85encode(packed).decode()
    )
    if canonical_packed != obj["payload"]:
        raise PolicyError(f"{where}: payload is not canonical {encoding}")
    if sha256(packed) != obj["packed_sha256"]:
        raise PolicyError(f"{where}: packed bytes do not have the declared SHA-256")
    raw = _inflate(packed, obj["payload_bytes"], obj["compression"])
    if len(raw) != obj["payload_bytes"]:
        raise PolicyError(
            f"{where}: payload is {len(raw)} bytes, not the declared {obj['payload_bytes']}"
        )
    if sha256(raw) != obj["payload_sha256"]:
        raise PolicyError(f"{where}: uncompressed bytes do not have the declared SHA-256")
    try:
        payload_text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise PolicyError(f"{where}: uncompressed payload is not UTF-8 JSON") from e
    if obj["schema"] in EXACT_BYTES_SCHEMAS:
        validate_exact_payload(raw, obj["schema"], where)
    else:
        payload_obj = _object(payload_text, where + " payload")
        expected_payload = (
            ordered_json_bytes(payload_obj)
            if obj["schema"] == ORDERED_COMPRESSED_SCHEMA
            else canonical(payload_obj).encode()
        )
        if expected_payload != raw:
            raise PolicyError(f"{where}: uncompressed payload is not canonical JSON")
    return raw


def decode_compressed(text: str, where: str = "compressed JSON") -> bytes:
    """The exact uncompressed payload bytes, or PolicyError. No partial result is returned."""
    obj = _object(text, where)
    raw = decode_compressed_object(obj, where)
    if text != canonical(obj):
        raise PolicyError(f"{where}: envelope is not the canonical encoding")
    return raw


def compressed_findings(text: str, where: str) -> list[str]:
    try:
        decode_compressed(text, where)
    except PolicyError as e:
        return [str(e)]
    return []


def load_compressed_json(text: str, where: str = "compressed JSON") -> object:
    return json.loads(decode_compressed(text, where))


def load_json_representation(text: str, where: str = "JSON record") -> object:
    """The value of a plain JSON object record or of its compressed envelope.

    Compression is representation, never the record's value. This helper is deliberately
    small: it accepts exactly the two stored forms and performs no repair of either.
    """
    if top_level_compressed_envelope(text) is not None:
        return load_compressed_json(text, where)
    return json.loads(text)


def json_representation_payload(data: bytes, where: str = "JSON record") -> tuple[bytes, str]:
    """The record payload bytes behind a plain or compressed representation."""
    text = data.decode("utf-8")
    if top_level_compressed_envelope(text) is not None:
        return decode_compressed(text, where), "compressed-envelope"
    return data, "plain-bytes"


def read_json_representation(path: Path) -> object:
    """The JSON value of `path`, whether stored plain or compressed."""
    return load_json_representation(path.read_text(), str(path))


def read_json_payload(path: Path) -> tuple[bytes, str]:
    """The payload bytes and storage kind of `path`, whether plain or compressed."""
    return json_representation_payload(path.read_bytes(), str(path))


def _path_key(key: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
        return "." + key
    return "[" + json.dumps(key, ensure_ascii=False) + "]"


def is_compressed_envelope_object(obj: object) -> bool:
    """Whether a parsed value structurally claims one of the compressed-envelope schemas."""
    return (
        isinstance(obj, dict)
        and isinstance(obj.get("schema"), str)
        and obj["schema"] in COMPRESSED_SCHEMAS
    )


def compressed_envelope_locations(obj: object) -> list[tuple[str, dict]]:
    """Every parsed object that structurally claims a compressed-envelope schema.

    The scan is deliberately after JSON parsing, never a substring search. Unicode
    escapes, whitespace and key order cannot make an envelope invisible to it. A matched
    object is not descended into: envelope metadata is scalar by contract, and anything
    else about it is refused by the decoder.
    """
    found = []

    def walk(value: object, path: str) -> None:
        if isinstance(value, dict):
            if is_compressed_envelope_object(value):
                found.append((path, value))
                return
            for key, child in value.items():
                walk(child, path + _path_key(str(key)))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")

    walk(obj, "$")
    return found


def compressed_envelopes_in_text(text: str) -> list[dict]:
    """Compressed-looking objects in one JSON document or in JSON-lines text.

    Rows carry only the document number, location and parsed object. Invalid JSON is
    left to the artifact-form gate; this scanner simply cannot see structure there.
    """
    rows = []

    def collect(obj: object, document: int) -> None:
        rows.extend(
            {"document": document, "location": location, "object": envelope}
            for location, envelope in compressed_envelope_locations(obj)
        )

    try:
        collect(json.loads(text), 1)
    except ValueError:
        for number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                collect(json.loads(line), number)
            except ValueError:
                continue
    return rows


def top_level_compressed_envelope(text: str) -> dict | None:
    """The one top-level compressed-envelope object in `text`, or None."""
    rows = compressed_envelopes_in_text(text)
    if len(rows) == 1 and rows[0]["document"] == 1 and rows[0]["location"] == "$":
        return rows[0]["object"]
    return None


def nested_compressed_envelopes(raw: bytes) -> list[dict]:
    """Compressed-looking objects inside an already decoded payload."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return []
    return compressed_envelopes_in_text(text)


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root, timeout=60, stderr=subprocess.DEVNULL)


def tracked_rows(root: Path) -> list[dict]:
    rows = []
    for raw in sorted(x for x in git(root, "ls-files", "-z").split(b"\0") if x):
        rel = raw.decode()
        path = root / rel
        if path.is_file() and not path.is_symlink():
            rows.append({"path": rel, "bytes": path.stat().st_size})
    return rows


def visible_rows(root: Path) -> list[dict]:
    """Regular files git sees: tracked plus untracked and not ignored."""
    rows = []
    out = git(root, "ls-files", "-co", "--exclude-standard", "-z")
    for raw in sorted(x for x in out.split(b"\0") if x):
        rel = raw.decode()
        path = root / rel
        if path.is_file() and not path.is_symlink():
            rows.append({"path": rel, "bytes": path.stat().st_size})
    return rows


def read_limit(root: Path) -> int:
    text = (root / HYGIENE).read_text()
    hits = re.findall(r"(?m)^MAX_TREE_BYTES = ([0-9_]+)$", text)
    if len(hits) != 1:
        raise PolicyError(f"{HYGIENE} does not define MAX_TREE_BYTES exactly once")
    return int(hits[0].replace("_", ""))


def frozen_paths(root: Path) -> set[str]:
    try:
        return set(json.loads((root / FROZEN_RECORD).read_text()).get("sha256", {}))
    except (OSError, ValueError):
        return set()


def evidence_path(rel: str) -> bool:
    return rel.startswith(EVIDENCE_PREFIXES)


def tombstone_name(path: str) -> str:
    return "artifacts/evidence-tombstones/" + sha256(path.encode()) + ".json"


def decision_problem(root: Path, number: object) -> str | None:
    if not isinstance(number, int) or number <= 0:
        return "decision is not a positive integer"
    try:
        log = (root / LOG).read_text()
    except OSError:
        return f"{LOG} cannot be read"
    hit = re.search(_ENTRY.pattern.format(n=number), log)
    if not hit:
        return f"{LOG} has no entry D{number}"
    body = hit.group(0)
    lowered = body.lower()
    if "owner has not read it" in lowered:
        return f"D{number} says the owner has not read it"
    if number in owner_apply_grants(log):
        return None
    if "owner decided" not in lowered and "owner decides" not in lowered:
        return f"D{number} does not say the owner decided"
    return None


def _sha_bytes(obj: dict, where: str) -> list[str]:
    found = []
    if not isinstance(obj.get("payload_sha256"), str) or not _SHA.fullmatch(obj["payload_sha256"]):
        found.append(f"{where}: payload_sha256 is not a lowercase SHA-256")
    if not isinstance(obj.get("payload_bytes"), int) or obj["payload_bytes"] < 0:
        found.append(f"{where}: payload_bytes is not a nonnegative integer")
    return found


def external_ref_findings(obj: dict, where: str, root: Path = ROOT) -> list[str]:
    found = [] if obj.get("schema") == EXTERNAL_SCHEMA else [f"{where}: wrong schema"]
    if set(obj) != EXTERNAL_KEYS:
        found.append(f"{where}: keys are not exactly {sorted(EXTERNAL_KEYS)}")
    found += _sha_bytes(obj, where)
    for key in ("path", "kind", "locator", "reason"):
        if not isinstance(obj.get(key), str) or not obj[key]:
            found.append(f"{where}: {key} is empty")
    locator = obj.get("locator")
    if isinstance(locator, str) and (
        locator.startswith("/") or locator.startswith("../") or "/../" in locator
    ):
        found.append(f"{where}: locator names a local path, not an external artifact")
    if obj.get("payload_in_tree") is not False:
        found.append(f"{where}: payload_in_tree is not false")
    if obj.get("counts_as_in_tree_evidence") is not False:
        found.append(f"{where}: counts_as_in_tree_evidence is not false")
    if "decision" in obj:
        problem = decision_problem(root, obj.get("decision"))
        if problem:
            found.append(f"{where}: {problem}")
    expiry = obj.get("expiry")
    if expiry is not None:
        if not isinstance(expiry, dict) or set(expiry) != {"decision", "when"}:
            found.append(f"{where}: expiry is not null or exactly decision/when")
        elif not isinstance(expiry.get("when"), str) or not expiry["when"]:
            found.append(f"{where}: expiry has no explicit when")
        elif problem := decision_problem(root, expiry.get("decision")):
            found.append(f"{where}: expiry {problem}")
    return found


def tombstone_findings(obj: dict, where: str, root: Path = ROOT) -> list[str]:
    found = [] if obj.get("schema") == TOMBSTONE_SCHEMA else [f"{where}: wrong schema"]
    if set(obj) != TOMBSTONE_KEYS:
        found.append(f"{where}: keys are not exactly {sorted(TOMBSTONE_KEYS)}")
    found += _sha_bytes(obj, where)
    if not isinstance(obj.get("path"), str) or not evidence_path(obj.get("path", "")):
        found.append(f"{where}: path is not an evidence path")
    if not isinstance(obj.get("reason"), str) or not obj["reason"]:
        found.append(f"{where}: reason is empty")
    if "decision" in obj and (problem := decision_problem(root, obj.get("decision"))):
        found.append(f"{where}: {problem}")
    replacement = obj.get("replacement")
    if replacement is not None:
        if not isinstance(replacement, dict):
            found.append(f"{where}: replacement is neither null nor an external reference")
        else:
            found += external_ref_findings(replacement, where + " replacement", root)
            if replacement.get("payload_sha256") == obj.get("payload_sha256") and replacement.get(
                "payload_bytes"
            ) != obj.get("payload_bytes"):
                found.append(
                    f"{where}: replacement carries the same payload hash with another byte count"
                )
    if where != tombstone_name(obj.get("path", "")):
        found.append(f"{where}: is not the content-addressed name of its path")
    return found


def metadata_objects(root: Path) -> tuple[list[tuple[str, dict]], list[str]]:
    objects, found = [], []
    for directory in REFERENCE_DIRS:
        base = root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.json")):
            rel = str(path.relative_to(root))
            try:
                obj = _object(path.read_text(), rel)
            except PolicyError as e:
                found.append(str(e))
                continue
            objects.append((rel, obj))
    return objects, found


def deleted_evidence(root: Path) -> list[str]:
    """Evidence paths deleted anywhere in HEAD's history, read once each.

    The repository's evidence rule is additive. If a later owner-directed policy removes
    bytes, the deletion remains visible here and is admissible only with a tombstone.
    """
    prefixes = [p.rstrip("/") for p in EVIDENCE_PREFIXES]
    out = git(
        root,
        "log",
        "-m",
        "--diff-filter=D",
        "--name-only",
        "--format=",
        "--",
        "artifacts",
        *prefixes[1:],
    ).decode(errors="replace")
    return sorted({x for x in out.splitlines() if evidence_path(x)})


def deletion_commits(root: Path, path: str) -> list[str]:
    out = git(
        root,
        "log",
        "-m",
        "--diff-filter=D",
        "--name-only",
        "--format=commit:%H",
        "--",
        path,
    ).decode(errors="replace")
    commits, current = [], None
    for line in out.splitlines():
        if line.startswith("commit:"):
            current = line.removeprefix("commit:")
        elif line == path and current:
            commits.append(current)
    return sorted(set(commits))


def deletion_preimages(root: Path, path: str) -> list[bytes]:
    """The distinct parent-side bytes immediately before each deletion of `path`."""
    payloads = {}
    for commit in deletion_commits(root, path):
        parents = git(root, "rev-list", "--parents", "-n", "1", commit).decode().split()[1:]
        for parent in parents:
            try:
                data = git(root, "show", f"{parent}:{path}")
            except subprocess.CalledProcessError:
                continue
            payloads[sha256(data)] = data
    return [payloads[k] for k in sorted(payloads)]


def payload_before_deletion(root: Path, path: str) -> bytes | None:
    found = deletion_preimages(root, path)
    return found[0] if len(found) == 1 else None


def deletion_findings(root: Path, objects: list[tuple[str, dict]]) -> tuple[list[str], list[str]]:
    stones = {}
    refs = {}
    found = []
    replaced = []
    for rel, obj in objects:
        if rel.startswith("artifacts/evidence-tombstones/"):
            stones[obj.get("path")] = rel
            found += tombstone_findings(obj, rel, root)
        elif rel.startswith("artifacts/evidence-refs/"):
            refs[obj.get("path")] = rel
            found += external_ref_findings(obj, rel, root)
    for path, rel in sorted((p, r) for p, r in stones.items() if isinstance(p, str)):
        if (root / path).exists():
            found.append(f"{rel}: tombstone for {path}, which is still in the tree")
        raw = payload_before_deletion(root, path)
        if raw is None:
            found.append(f"{rel}: {path} has no single parent-side payload before deletion")
            continue
        obj = next(o for r, o in objects if r == rel)
        if len(raw) != obj.get("payload_bytes") or sha256(raw) != obj.get("payload_sha256"):
            found.append(f"{rel}: does not carry the final tracked bytes of {path}")
    for path, rel in sorted((p, r) for p, r in refs.items() if isinstance(p, str)):
        if (root / path).exists():
            found.append(f"{rel}: says {path} is outside the tree, and it is present")
    for path in deleted_evidence(root):
        if (root / path).exists():
            old = payload_before_deletion(root, path)
            now = (root / path).read_bytes()
            replaced.append(
                {
                    "path": path,
                    "deleted_payload_sha256": None if old is None else sha256(old),
                    "deleted_payload_bytes": None if old is None else len(old),
                    "present_payload_sha256": sha256(now),
                    "present_payload_bytes": len(now),
                }
            )
            continue
        if path not in stones:
            found.append(f"{path}: evidence was deleted in history without {tombstone_name(path)}")
    working = git(root, "ls-files", "-d", "-z").decode(errors="replace")
    for path in sorted(x for x in working.split("\0") if evidence_path(x)):
        if path not in stones:
            found.append(f"{path}: deleted in the working copy without a tombstone")
    return found, replaced


def class_of(rel: str, frozen: set[str]) -> str:
    if rel in frozen:
        return "frozen or sealed"
    if rel.startswith("artifacts/episodes/"):
        return "episode payloads and receipts"
    if rel.startswith(("artifacts/floor/", "artifacts/robustness/")):
        return "scientific result artifacts"
    if rel.startswith("artifacts/"):
        return "other artifacts and process records"
    if rel.startswith("tests/fixtures/"):
        return "test and reproduction fixtures"
    if rel.startswith("tests/"):
        return "tests"
    if rel.startswith("docs/"):
        return "documents"
    if rel.startswith(("src/", "scripts/", "rig/", "paper/")):
        return "code and paper source"
    return "other"


def byte_budgets(rows: list[dict], frozen: set[str], limit: int) -> list[dict]:
    grouped: dict[str, dict] = {}
    for row in rows:
        name = class_of(row["path"], frozen)
        part = grouped.setdefault(name, {"class": name, "files": 0, "bytes": 0})
        part["files"] += 1
        part["bytes"] += row["bytes"]
    total = sum(r["bytes"] for r in rows)
    return [
        part | {"share_of_tree": part["bytes"] / total if total else 0}
        for part in sorted(grouped.values(), key=lambda x: (-x["bytes"], x["class"]))
    ]


def pending_bytes(paths: list[str] | None) -> dict | None:
    if not paths:
        return None
    rows = []
    for name in paths:
        path = Path(name)
        if not path.exists():
            raise PolicyError(f"pending input does not exist: {name}")
        files = sorted(x for x in path.rglob("*") if x.is_file()) if path.is_dir() else [path]
        rows.append(
            {"input": str(path), "files": len(files), "bytes": sum(x.stat().st_size for x in files)}
        )
    return {"inputs": rows, "bytes": sum(x["bytes"] for x in rows)}


def writer_indent1_bytes(obj: object) -> bytes:
    return (json.dumps(obj, indent=1) + "\n").encode()


def compact_json_bytes(obj: object) -> bytes:
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode()


POLICY_COMMIT = "16700cc6db6419db35d25eb4bd89b4a85f353882"


def ordered_key(obj: object) -> object:
    if isinstance(obj, dict):
        return ("object", tuple((k, ordered_key(v)) for k, v in obj.items()))
    if isinstance(obj, list):
        return ("array", tuple(ordered_key(v) for v in obj))
    return (type(obj).__name__, obj)


def serialization_name(obj: object, data: bytes) -> str:
    forms = (
        ("indent1", writer_indent1_bytes),
        ("compact", compact_json_bytes),
        ("canonical-sorted", lambda x: canonical(x).encode()),
    )
    names = [name for name, form in forms if data == form(obj)]
    return "|".join(names) if names else "other-whitespace"


def json_surface(data: bytes, where: str) -> tuple[bytes, object, str] | None:
    """Payload bytes, value and encoding of a plain or compressed JSON record."""
    try:
        text = data.decode("utf-8")
        if top_level_compressed_envelope(text) is not None:
            raw = decode_compressed(text, where)
            return raw, _object(raw.decode("utf-8"), where + " payload"), "compressed-envelope"
        return data, _object(text, where), "plain-json"
    except (PolicyError, UnicodeDecodeError):
        return None


def exact_bytes_surface(data: bytes, where: str) -> tuple[bytes, str] | None:
    """The exact payload and schema of an exact-byte compressed envelope, if it is one."""
    try:
        text = data.decode("utf-8")
        obj = _object(text, where)
        if obj.get("schema") not in EXACT_BYTES_SCHEMAS:
            return None
        return decode_compressed(text, where), obj["schema"]
    except (PolicyError, UnicodeDecodeError):
        return None


def representation_rewrite_row(
    rel: str, commit: str, before_data: bytes, after_data: bytes, registered: bool
) -> dict | None:
    before_exact = exact_bytes_surface(before_data, rel + " preimage")
    after_exact = exact_bytes_surface(after_data, rel + " rewritten image")
    if (after_exact and after_exact[0] == before_data) or (
        before_exact and before_exact[0] == after_data
    ):
        schema = (after_exact or before_exact)[1]
        return {
            "path": rel,
            "commit": commit,
            "byte_relation": "stored_envelope_bytes_changed",
            "semantic_relation": "same_bytes_exactly",
            "key_order_preserved": True,
            "before_encoding": "plain-bytes" if after_exact else schema,
            "after_encoding": schema if after_exact else "plain-bytes",
            "before_serialization": "exact-input-bytes",
            "after_serialization": "exact-input-bytes",
            "registered_post_write_compaction": registered,
        }
    before = json_surface(before_data, rel + " preimage")
    after = json_surface(after_data, rel + " rewritten image")
    if before is None or after is None:
        return None
    before_payload, before_obj, before_encoding = before
    after_payload, after_obj, after_encoding = after
    if before_data == after_data or canonical(before_obj) != canonical(after_obj):
        return None
    return {
        "path": rel,
        "commit": commit,
        "byte_relation": "payload_bytes_changed"
        if before_payload != after_payload
        else "stored_envelope_bytes_changed",
        "semantic_relation": "same_json_value",
        "key_order_preserved": ordered_key(before_obj) == ordered_key(after_obj),
        "before_encoding": before_encoding,
        "after_encoding": after_encoding,
        "before_serialization": serialization_name(before_obj, before_payload),
        "after_serialization": serialization_name(after_obj, after_payload),
        "registered_post_write_compaction": registered,
    }


def raw_json_modifications(raw: str) -> list[tuple[str, str, str]]:
    rows = []
    for item in raw.splitlines():
        if not item.startswith(":") or "\t" not in item:
            continue
        meta, rel = item.split("\t", 1)
        parts = meta.split()
        if (
            len(parts) >= 5
            and parts[4] == "M"
            and rel.endswith((".json", ".jsonl"))
            and evidence_path(rel)
        ):
            rows.append((rel, parts[2], parts[3]))
    return rows


def registered_rewrite_pair(root: Path, rel: str, spec: dict, before: bytes, after: bytes) -> bool:
    """True when before/after are exactly the rewrite pair a registered commit holds.

    Integration applies a registered lane rewrite again in a consolidated commit. That
    application is not a new unregistered compaction when both sides are byte-identical
    to the registered pair already in ancestry.
    """
    commit = spec.get("commit")
    if not commit:
        return False
    try:
        return (
            git(root, "show", f"{commit}^:{rel}") == before
            and git(root, "show", f"{commit}:{rel}") == after
        )
    except subprocess.CalledProcessError:
        return False


def post_policy_rewrites(root: Path = ROOT, since: str = POLICY_COMMIT) -> tuple[dict, list[str]]:
    """Representation-only JSON rewrites in generated/evidence records after D292.

    A byte rewrite that preserves the parsed JSON value is not writer-byte provenance for
    the earlier record, whether or not it was an intentional compaction. The scan reads
    commits after the provenance policy and the working tree against HEAD; D292's
    registered historical compaction is verified separately by `representation_provenance`.
    """
    try:
        git(root, "merge-base", "--is-ancestor", since, "HEAD")
    except subprocess.CalledProcessError:
        return {"since_commit": since, "status": "policy-commit-not-in-history"}, []
    commits = git(root, "rev-list", "--reverse", f"{since}..HEAD").decode().split()
    rows, problems, modified = [], [], 0
    for commit in commits:
        line = git(root, "rev-list", "--parents", "-n", "1", commit).decode().split()
        if len(line) < 2:
            continue
        diff = git(root, "diff-tree", "-r", "--raw", "--no-renames", line[1], commit).decode(
            errors="replace"
        )
        for rel, before_id, after_id in raw_json_modifications(diff):
            modified += 1
            try:
                before = git(root, "cat-file", "blob", before_id)
                after = git(root, "cat-file", "blob", after_id)
            except subprocess.CalledProcessError:
                continue
            spec = POST_WRITE_COMPACTIONS.get(rel, {})
            row = representation_rewrite_row(
                rel, commit, before, after, registered_rewrite_pair(root, rel, spec, before, after)
            )
            if row is None:
                continue
            rows.append(row)
            if not row["registered_post_write_compaction"]:
                problems.append(
                    f"{rel}: representation-only JSON rewrite at {commit} is not a "
                    "registered post-write compaction"
                )
    worktree_rows = []
    diff = git(root, "diff", "HEAD", "--raw", "--no-renames").decode(errors="replace")
    for rel, before_id, _ in raw_json_modifications(diff):
        try:
            before = git(root, "cat-file", "blob", before_id)
            after = (root / rel).read_bytes()
        except (OSError, subprocess.CalledProcessError):
            continue
        spec = POST_WRITE_COMPACTIONS.get(rel, {})
        row = representation_rewrite_row(
            rel,
            "working-tree",
            before,
            after,
            registered_rewrite_pair(root, rel, spec, before, after),
        )
        if row is None:
            continue
        worktree_rows.append(row)
        if not row["registered_post_write_compaction"]:
            problems.append(
                f"{rel}: representation-only JSON rewrite in the working tree is not a "
                "registered post-write compaction"
            )
    return (
        {
            "since_commit": since,
            "status": "scanned",
            "commits_scanned": len(commits),
            "json_modifications_scanned": modified,
            "representation_only_rewrites": rows,
            "worktree_representation_only_rewrites": worktree_rows,
        },
        problems,
    )


def dataset_profile_writer_bytes(obj: object, root: Path = ROOT) -> tuple[bytes, str]:
    """The byte form the writer named by a dataset-profile record would use.

    Records made before D298 were written with one-space indentation and some were
    compacted afterwards. From D298 the writer emitted compact JSON; from D352 it emits
    exact compressed bytes of that compact payload. A record that binds the current
    writer's hash in `inputs` is therefore read against the exact compressed form; any
    other record is read against the legacy form. This is representation provenance,
    never a judgement of the measurement in the object.
    """
    legacy = writer_indent1_bytes(obj)
    writer = "scripts/dataset_tests_profile.py"
    inputs = obj.get("inputs") if isinstance(obj, dict) else None
    try:
        current = sha256((root / writer).read_bytes())
    except OSError:
        return legacy, "legacy_indent1_writer_unread"
    if isinstance(inputs, dict) and inputs.get(writer) == current:
        raw = compact_json_bytes(obj)
        return (
            dumps_compressed_exact(raw, JSON_BYTES_SCHEMA, "dataset-profile writer").encode(),
            "exact_compressed_writer_from_D352",
        )
    return legacy, "legacy_indent1_writer"


def prior_whitespace_compaction(
    root: Path, rel: str, spec: dict, exact_preimage: bytes
) -> tuple[dict | None, list[str]]:
    """Verify a registered whitespace compaction below an exact compression layer."""
    prior = spec.get("prior_compaction")
    if prior is None:
        return None, []
    where = f"{rel} prior whitespace compaction"
    if prior.get("kind") != "whitespace_compaction":
        return None, [f"{where}: kind is not whitespace_compaction"]
    try:
        commit = prior["commit"]
        git(root, "merge-base", "--is-ancestor", commit, spec["commit"])
        before = git(root, "show", f"{commit}^:{rel}")
        compacted = git(root, "show", f"{commit}:{rel}")
        obj = _object(compacted.decode("utf-8"), where + " compact bytes")
        before_obj = _object(before.decode("utf-8"), where + " preimage")
        exact = (
            before == writer_indent1_bytes(obj)
            and compacted == compact_json_bytes(obj)
            and before_obj == obj
            and list(before_obj) == list(obj)
            and compacted == exact_preimage
        )
    except (OSError, PolicyError, UnicodeDecodeError, subprocess.CalledProcessError) as e:
        return None, [f"{where}: chain cannot be read: {e}"]
    row = {
        "compaction_decision": prior["compaction_decision"],
        "commit": commit,
        "kind": prior["kind"],
        "preimage_bytes": len(before),
        "preimage_sha256": sha256(before),
        "compacted_bytes": len(compacted),
        "compacted_sha256": sha256(compacted),
        "same_value_and_key_order": before_obj == obj and list(before_obj) == list(obj),
        "feeds_exact_compression_preimage": compacted == exact_preimage,
        "exact": exact,
    }
    if not exact:
        return row, [f"{where}: not the registered whitespace compaction chain"]
    return row, []


def representation_provenance(
    root: Path = ROOT, specs: dict[str, dict] = POST_WRITE_COMPACTIONS
) -> tuple[list[dict], list[str]]:
    """Exact byte provenance of records compacted after their writer ran."""
    rows, found = [], []
    for rel, spec in sorted(specs.items()):
        where = f"{rel} representation"
        if spec.get("kind") == "exact_byte_compression":
            before, exact, data = b"", False, b""
            try:
                data = (root / rel).read_bytes()
                surface = exact_bytes_surface(data, where)
                if surface is None:
                    raise PolicyError("not a valid exact-byte compressed envelope")
                raw, schema = surface
                writer = canonical(compressed_envelope(raw, schema)).encode()
                commit = spec["commit"]
                git(root, "merge-base", "--is-ancestor", commit, "HEAD")
                before = git(root, "show", f"{commit}^:{rel}")
                compacted = git(root, "show", f"{commit}:{rel}")
                exact = before == raw and compacted == data
            except (OSError, PolicyError, subprocess.CalledProcessError, UnicodeDecodeError) as e:
                found.append(f"{where}: exact-byte compression chain cannot be read: {e}")
                writer = b""
                commit = spec["commit"]
            row = {
                "path": rel,
                "writer": spec["writer"],
                "writer_representation": "exact_byte_compressed_writer",
                "compaction_decision": spec["compaction_decision"],
                "writer_bytes": bool(writer) and data == writer,
                "sha256": sha256(data),
                "compaction_commit": commit,
            }
            if exact:
                row |= {
                    "byte_provenance": "exact_byte_compression_after_write_not_writer_bytes",
                    "json_value_relation": "same_bytes_exactly",
                    "writer_preimage_sha256": sha256(before),
                }
            else:
                row |= {
                    "byte_provenance": "unproven_not_writer_bytes",
                    "json_value_relation": "unproven",
                }
                found.append(f"{where}: not the registered exact-byte compression chain")
            prior_row, prior_problems = prior_whitespace_compaction(root, rel, spec, before)
            if prior_row is not None:
                row["prior_compaction"] = prior_row
            found += prior_problems
            rows.append(row)
            continue
        try:
            data = (root / rel).read_bytes()
            text = data.decode("utf-8")
            compressed = (
                spec.get("kind")
                in {
                    "compressed_envelope_migration",
                    "compressed_envelope_reencoding",
                }
                or top_level_compressed_envelope(text) is not None
            )
            if compressed:
                raw = decode_compressed(text, where)
                obj = _object(raw.decode("utf-8"), where + " payload")
            else:
                obj = _object(text, where)
        except (OSError, PolicyError, UnicodeDecodeError) as e:
            found.append(f"{where}: cannot be read as JSON: {e}")
            continue
        if spec["writer"] == "scripts/dataset_tests_profile.py":
            writer, writer_form = dataset_profile_writer_bytes(obj, root)
        elif spec["writer"] == "scripts/ci_runs.py":
            writer, writer_form = (
                dumps_compressed_ordered(obj).encode(),
                "ordered_compressed_writer",
            )
        elif spec["writer"] in {
            "scripts/profile_one_share_execution.py",
            "scripts/availability_owner_execution.py",
            "scripts/availability_owner_rehearsal.py",
            "scripts/floor_census_fixtures.py",
        }:
            writer, writer_form = dumps_compressed(obj).encode(), "compressed_writer"
        elif spec.get("writer_format") == "compact_json":
            writer, writer_form = compact_json_bytes(obj), "compact_writer"
        else:
            writer, writer_form = writer_indent1_bytes(obj), "indent1_writer"
        row = {
            "path": rel,
            "writer": spec["writer"],
            "writer_representation": writer_form,
            "compaction_decision": spec["compaction_decision"],
            "writer_bytes": data == writer,
            "sha256": sha256(data),
        }
        if data == writer and spec.get("kind") != "compressed_envelope_migration":
            row["byte_provenance"] = "original_writer_bytes"
            rows.append(row)
            continue
        before, exact, commit = b"", False, spec["commit"]
        if compressed:
            try:
                git(root, "merge-base", "--is-ancestor", commit, "HEAD")
                before = git(root, "show", f"{commit}^:{rel}")
                compacted = git(root, "show", f"{commit}:{rel}")
                surface = json_surface(before, where + " preimage")
                if surface is None:
                    raise PolicyError("preimage is not plain or compressed JSON")
                before_payload, before_obj, _before_encoding = surface
                plain_chain = before == writer_indent1_bytes(before_obj)
                compressed_chain = before_payload == canonical(before_obj).encode()
                exact = (
                    (plain_chain or compressed_chain)
                    and compacted == data
                    and canonical(before_obj) == canonical(obj)
                )
            except (PolicyError, subprocess.CalledProcessError, UnicodeDecodeError) as e:
                found.append(f"{where}: compression chain cannot be read: {e}")
        elif data == compact_json_bytes(obj):
            try:
                git(root, "merge-base", "--is-ancestor", commit, "HEAD")
                before = git(root, "show", f"{commit}^:{rel}")
                compacted = git(root, "show", f"{commit}:{rel}")
                before_obj = _object(before.decode("utf-8"), where + " preimage")
                exact = (
                    before == writer_indent1_bytes(before_obj)
                    and compacted == compact_json_bytes(before_obj)
                    and data == compacted
                    and data != writer_indent1_bytes(before_obj)
                )
            except (PolicyError, subprocess.CalledProcessError, UnicodeDecodeError) as e:
                found.append(f"{where}: compaction chain cannot be read: {e}")
        row["compaction_commit"] = commit
        if exact:
            if compressed:
                provenance = (
                    "compressed_envelope_reencoding_not_writer_bytes"
                    if spec.get("kind") == "compressed_envelope_reencoding"
                    else "compressed_envelope_after_write_not_writer_bytes"
                )
            elif spec.get("kind") == "writer_format_migration":
                provenance = "writer_format_migration_not_prior_writer_bytes"
            else:
                provenance = "compacted_after_write_not_writer_bytes"
            order = ordered_key(before_obj) == ordered_key(obj) if before else False
            row |= {
                "byte_provenance": provenance,
                "json_value_relation": "same_value_and_key_order_as_writer_preimage"
                if order
                else "same_value_as_writer_preimage_key_order_canonicalized",
                "writer_preimage_sha256": sha256(before),
            }
        else:
            row |= {
                "byte_provenance": "unproven_not_writer_bytes",
                "json_value_relation": "unproven",
            }
            found.append(f"{where}: not writer bytes or the registered exact compaction")
        rows.append(row)
    return rows, found


def compressed_inventory(root: Path, rows: list[dict]) -> tuple[list[dict], list[str]]:
    inventory, found = [], []
    for row in rows:
        rel = row["path"]
        if not rel.endswith((".json", ".jsonl")):
            continue
        data = (root / rel).read_bytes()
        text = data.decode("utf-8", errors="replace")
        envelopes = compressed_envelopes_in_text(text)
        if not envelopes:
            if any(schema.encode() in data for schema in COMPRESSED_SCHEMAS):
                found.append(
                    f"{rel}: compressed schema marker is present, but no compressed envelope parses"
                )
                inventory.append(
                    {
                        "path": rel,
                        "stored_bytes": len(data),
                        "detection": "schema-marker-unparsed",
                        "valid": False,
                    }
                )
            continue
        errors = []
        top_level = (
            len(envelopes) == 1
            and envelopes[0]["document"] == 1
            and envelopes[0]["location"] == "$"
        )
        if not top_level:
            where = ", ".join(f"document {x['document']} at {x['location']}" for x in envelopes[:3])
            errors.append(
                f"{rel}: compressed envelope is nested or repeated ({where}); "
                "only one top-level envelope is admissible"
            )
        else:
            errors += compressed_findings(text, rel)
            schema = envelopes[0]["object"].get("schema")
            if schema == JSONL_BYTES_SCHEMA and not rel.endswith(".jsonl"):
                errors.append(f"{rel}: exact JSONL compression cannot stand in for a .json file")
            elif schema == JSON_BYTES_SCHEMA and not rel.endswith(".json"):
                errors.append(f"{rel}: exact JSON compression cannot stand in for a .jsonl file")
            elif schema not in EXACT_BYTES_SCHEMAS and rel.endswith(".jsonl"):
                errors.append(
                    f"{rel}: a compressed JSON object envelope cannot stand in for JSONL rows"
                )
        item = {
            "path": rel,
            "stored_bytes": len(data),
            "detection": "structural-json",
            "valid": False,
        }
        if top_level and not errors:
            raw = decode_compressed(text, rel)
            envelope = json.loads(text)
            schema = envelope["schema"]
            nested = nested_compressed_envelopes(raw)
            item["nested_compressed_envelopes"] = len(nested)
            if nested:
                where = ", ".join(
                    f"document {x['document']} at {x['location']}" for x in nested[:3]
                )
                errors.append(
                    f"{rel}: compressed payload contains a compressed envelope ({where}); "
                    "layered opaque evidence is not admissible"
                )
            else:
                encoded = (
                    dumps_compressed_exact(
                        raw, schema, rel, compression=envelope["compression"]
                    ).encode()
                    if schema in EXACT_BYTES_SCHEMAS
                    else dump_compressed_value(
                        json.loads(raw), schema, envelope["compression"]
                    ).encode()
                )
                round_trip = encoded == data
                item |= {
                    "payload_bytes": len(raw),
                    "payload_sha256": sha256(raw),
                    "bytes_not_spent": len(raw) - len(data),
                    "round_trip": round_trip,
                }
                if not round_trip:
                    exception = LEGACY_ROUND_TRIP_EXCEPTIONS.get(rel)
                    if (
                        exception is None
                        or envelope.get("compression") != exception["compression"]
                        or sha256(raw) != exception["payload_sha256"]
                    ):
                        errors.append(
                            f"{rel}: decodes exactly but does not re-encode to its stored bytes, "
                            "and is not a pinned legacy round-trip exception"
                        )
                    else:
                        item["round_trip_exception"] = "pinned-legacy-zlib-base64"
        item["valid"] = not errors
        found += errors
        inventory.append(item)
    return inventory, found


def audit(root: Path = ROOT, pending: list[str] | None = None) -> dict:
    rows = tracked_rows(root)
    visible = visible_rows(root)
    frozen = frozen_paths(root)
    total = sum(r["bytes"] for r in rows)
    visible_total = sum(r["bytes"] for r in visible)
    limit = read_limit(root)
    objects, problems = metadata_objects(root)
    inventory, compressed_problems = compressed_inventory(root, visible)
    compressed_summary = {
        "detection": "structural-json",
        "envelopes": len(inventory),
        "valid": sum(1 for x in inventory if x["valid"]),
        "invalid": sum(1 for x in inventory if not x["valid"]),
        "round_trip_false": sum(1 for x in inventory if x.get("round_trip") is False),
        "pinned_legacy_round_trip_exceptions": sum(
            1 for x in inventory if x.get("round_trip_exception") == "pinned-legacy-zlib-base64"
        ),
        "nested_compressed_envelopes": sum(
            x.get("nested_compressed_envelopes", 0) for x in inventory
        ),
    }
    representations, representation_problems = representation_provenance(root)
    rewrite_scan, rewrite_problems = post_policy_rewrites(root)
    deletion_problems, replaced = deletion_findings(root, objects)
    problems += compressed_problems + representation_problems + rewrite_problems + deletion_problems
    pend = pending_bytes(pending)
    return {
        "schema": "lacuna-evidence-growth-policy/1",
        "decision": "D279",
        "chosen": None,
        "tree": {
            "files": len(rows),
            "bytes": total,
            "limit_bytes": limit,
            "headroom_bytes": limit - total,
            "visible_files": len(visible),
            "visible_bytes": visible_total,
            "visible_headroom_bytes": limit - visible_total,
            "pending": pend,
            "headroom_after_pending_bytes": None
            if pend is None
            else limit - visible_total - pend["bytes"],
        },
        "byte_budgets": byte_budgets(rows, frozen, limit),
        "compressed_json": inventory,
        "compressed_integrity": compressed_summary,
        "representation_policy_decision": "D292",
        "representation_scan_decision": "D299",
        "representation_provenance": representations,
        "post_policy_rewrites": rewrite_scan,
        "retention_objects": len(objects),
        "deleted_and_later_replaced": replaced,
        "cap_move_examples": [
            {
                "limit_bytes": n,
                "delta_from_current": n - limit,
                "headroom_after_move": n - total,
                "content_bytes_removed": 0,
                "chosen": False,
            }
            for n in (limit, limit + 1_000_000, limit + 4_000_000, limit + 8_000_000)
        ],
        "rules": [
            "a compressed envelope must round-trip to byte-identical canonical JSON",
            "an external reference is an index only and never counts as in-tree evidence",
            "expiry is null unless an owner-decided entry says otherwise",
            "absent evidence deleted in history needs a tombstone verified against its last "
            "tracked bytes",
            "repeated deletion cycles with different bytes are refused, not collapsed",
            "a cap move removes nothing and is reported, never applied, by this script",
            "whitespace compaction after a run is representation, never original writer bytes",
            "a compacted record must match its registered writer-preimage/compaction chain exactly",
            "a later byte rewrite preserving the JSON value is representation, not prior "
            "writer bytes",
            "an exact-byte compressed payload must decode to every input byte, formatting included",
            "compressed envelopes are found structurally after JSON parsing, not by a substring",
            "a nested, repeated or layered compressed envelope is opaque evidence and is refused",
            "an exact JSON or JSONL envelope must stand at a path with the matching suffix",
            "a round-trip mismatch is admitted only for a pinned legacy zlib rehearsal envelope",
        ],
        "problems": sorted(problems),
    }


def text(report: dict) -> str:
    t = report["tree"]
    lines = [
        f"evidence-growth: {t['bytes']} bytes in {t['files']} tracked files; limit "
        f"{t['limit_bytes']}; headroom {t['headroom_bytes']}; visible to git "
        f"{t['visible_bytes']} bytes, headroom {t['visible_headroom_bytes']}",
        "pending: not measured (pass --pending; absence is not zero)"
        if t["pending"] is None
        else f"pending: {t['pending']['bytes']} bytes; headroom after it "
        f"{t['headroom_after_pending_bytes']}",
        "byte budgets:",
    ]
    lines += [
        f"  {x['class']}: {x['bytes']} bytes in {x['files']} files" for x in report["byte_budgets"]
    ]
    summary = report["compressed_integrity"]
    lines.append(
        "compressed integrity: "
        f"{summary['envelopes']} envelopes, {summary['valid']} valid, "
        f"{summary['invalid']} invalid, {summary['round_trip_false']} round-trip false "
        f"({summary['pinned_legacy_round_trip_exceptions']} pinned legacy), "
        f"{summary['nested_compressed_envelopes']} nested in payloads"
    )
    lines.append("compressed JSON:")
    if report["compressed_json"]:
        for x in report["compressed_json"]:
            lines.append(
                f"  {x['path']}: {x['stored_bytes']} stored; payload "
                f"{x.get('payload_bytes')} bytes; round_trip {x.get('round_trip')}"
            )
    else:
        lines.append("  none")
    if report["representation_provenance"]:
        lines.append("representation provenance:")
        for x in report["representation_provenance"]:
            lines.append(f"  {x['path']}: {x['byte_provenance']} ({x['compaction_decision']})")
    scan = report["post_policy_rewrites"]
    lines.append(
        "post-policy representation rewrites: "
        f"{len(scan.get('representation_only_rewrites', []))} in "
        f"{scan.get('commits_scanned', 0)} commits"
    )
    if report["deleted_and_later_replaced"]:
        lines.append(
            "deleted and later replaced, visible rather than tombstoned: "
            + ", ".join(x["path"] for x in report["deleted_and_later_replaced"])
        )
    lines.append("cap moves are examples only; nothing is chosen, expired, moved or removed")
    lines += [f"PROBLEM: {p}" for p in report["problems"]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--pending", action="append", help="file or directory whose bytes must fit")
    ap.add_argument("--decode", metavar="FILE", help="write a compressed JSON payload to stdout")
    args = ap.parse_args(argv)
    try:
        if args.decode:
            sys.stdout.buffer.write(decode_compressed(Path(args.decode).read_text(), args.decode))
            return 0
        report = audit(ROOT, args.pending)
    except (OSError, PolicyError, subprocess.CalledProcessError) as e:
        print(f"evidence-growth-policy: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(canonical(report), end="")
    else:
        print(text(report))
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
