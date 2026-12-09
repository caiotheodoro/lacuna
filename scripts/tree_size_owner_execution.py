#!/usr/bin/env python3
"""Byte-cap owner execution for the byte limit (D286); nothing is chosen or applied.

Candidates are alternatives. Tombstones follow D279: external payloads never count as
in-tree evidence. Compression pricing is representation only; frozen/sealed Study 5 is
excluded. No compression, removal, external substitution, expiry, cap movement or owner
choice is made or authorized.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402
import hygiene  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SELF = "scripts/tree_size_owner_execution.py"
LOG = "docs/DECISIONS.md"
HYGIENE = "scripts/hygiene.py"
EVIDENCE = "tests/fixtures/repro/tree_size_owner_evidence.json"
LINE = re.compile(r"(?m)^MAX_TREE_BYTES = ([0-9_]+)$")
CANDIDATES = [
    ("episodes-jsonl", "artifacts/episodes/", ".jsonl", "episode payloads leave the slim tree"),
    ("episodes-all", "artifacts/episodes/", "", "all episode evidence; overlaps episodes-jsonl"),
    ("floor-report", "", "artifacts/floor/report.json", "recomputable; not frozen/sealed"),
    (
        "robustness-json",
        "artifacts/robustness/",
        ".json",
        "recomputable; not frozen/sealed",
    ),
    (
        "repro-fixtures-json",
        "tests/fixtures/repro/",
        ".json",
        "mixed: check fixtures recompute, commit-bound records do not; not frozen/sealed",
    ),
]
SEALED_PREFIX = "artifacts/study5/"
LIMITS = (64_000_000, 65_000_000, 68_000_000, 72_000_000, 80_000_000)
PREVIEW_DECISION = 999  # three digits, like every owner decision this package can now meet
PREVIEW_EXPIRY = "when the owner-written expiry decision says"
DEFAULT_LOCATOR = "urn:unowned-preview:{sha256}"
REASON = "owner-directed byte-cap removal or external substitution"


class Refused(Exception):
    pass


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE)


def rows(root: Path) -> list[dict]:
    out = []
    for b in sorted(x for x in git(root, "ls-files", "-z").split(b"\0") if x):
        rel = b.decode()
        p = root / rel
        if p.is_file() and not p.is_symlink():
            out.append({"path": rel, "bytes": p.stat().st_size})
    return out


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def limit(root: Path) -> int:
    hit = LINE.findall((root / HYGIENE).read_text())
    if len(hit) != 1:
        raise Refused(f"{HYGIENE} does not define MAX_TREE_BYTES exactly once")
    return int(hit[0].replace("_", ""))


def frozen(root: Path) -> set[str]:
    return set(json.loads((root / "tests/fixtures/frozen-sha256.json").read_text())["sha256"])


def match(c: tuple, rel: str) -> bool:
    return rel == c[2] if not c[1] else rel.startswith(c[1]) and rel.endswith(c[2])


def carry_states(root: Path, ev: dict, tracked: set[str] | None = None) -> list[dict]:
    """Classify static carry evidence; only exact tracked bytes cost zero. Ambiguity refuses."""
    if tracked is None:
        tracked = {r["path"] for r in rows(root)}
    out = []
    for c in ev["carries"]:
        expected = c.get("path")
        derived = None
        if c.get("release_commit"):
            derived = f"artifacts/release/observations/{c['release_commit']}/{c['run']}.json"
        if expected and not expected.endswith(f"/{c['run']}.json"):
            raise Refused(f"carry {c['run']}: evidence path does not name its run")
        if expected and derived and expected != derived:
            raise Refused(f"carry {c['run']}: evidence path and release commit disagree")
        hits = sorted((root / "artifacts/release/observations").glob(f"*/{c['run']}.json"))
        hits = [str(p.relative_to(root)) for p in hits if str(p.relative_to(root)) in tracked]
        if len(hits) > 1:
            raise Refused(f"carry {c['run']}: {len(hits)} tracked observation paths name the run")
        hit = hits[0] if hits else None
        path = expected or derived or hit
        if hit and path and hit != path:
            raise Refused(f"carry {c['run']}: present at {hit}, not the foretold {path}")
        row = dict(c) | {"path": path, "incremental_bytes": c["bytes"]}
        if path and path in tracked and (root / path).is_file():
            data = (root / path).read_bytes()
            row |= {"present_bytes": len(data), "present_sha256": sha256(data)}
            same = len(data) == c["bytes"] and sha256(data) == c["sha256"]
            if not same:
                raise Refused(f"carry {c['run']}: {path} is tracked with other bytes")
            row["status"] = "already_in_tree"
            row["incremental_bytes"] = 0
        else:
            row["status"] = "not_in_tree" if path else "path_unknown"
        out.append(row)
    return out


def observation_rows(rs: list[dict]) -> list[dict]:
    pat = r"artifacts/release/observations/[0-9a-f]{40}/[1-9][0-9]*\.json"
    return [r for r in rs if re.fullmatch(pat, r["path"])]


def external_obj(path, payload, locator, decision, expiry_when):
    return {
        "schema": egp.EXTERNAL_SCHEMA,
        "path": path,
        "kind": "tree-byte-cap external substitution",
        "payload_sha256": sha256(payload),
        "payload_bytes": len(payload),
        "locator": locator,
        "decision": decision,
        "reason": REASON,
        "payload_in_tree": False,
        "counts_as_in_tree_evidence": False,
        "expiry": None if expiry_when is None else {"decision": decision, "when": expiry_when},
    }


def tombstone_obj(path, payload, decision, replacement):
    return {
        "schema": egp.TOMBSTONE_SCHEMA,
        "path": path,
        "payload_sha256": sha256(payload),
        "payload_bytes": len(payload),
        "decision": decision,
        "reason": REASON,
        "replacement": replacement,
    }


def render_locator(template, path, payload):
    try:
        out = template.format(path=path, sha256=sha256(payload))
    except (KeyError, IndexError, ValueError) as e:
        raise Refused(f"locator template does not render: {e}") from e
    if not out or out.startswith(("/", "../")) or "/../" in out:
        raise Refused("locator template renders an empty or local path")
    return out


def one_metadata(root, rel, decision, locator_template, expiry_when, external, payload=None):
    if payload is None:
        payload = (root / rel).read_bytes()
    replacement = None
    if external:
        locator = render_locator(locator_template, rel, payload)
        replacement = external_obj(rel, payload, locator, decision, expiry_when)
    obj = tombstone_obj(rel, payload, decision, replacement)
    return obj, egp.canonical(obj).encode(), len(payload), sha256(payload)


def metadata_plan(
    root,
    paths,
    decision=PREVIEW_DECISION,
    locator_template=DEFAULT_LOCATOR,
    expiry_when=None,
    external=False,
):
    files = []
    for rel in paths:
        obj, data, payload_bytes, payload_sha = one_metadata(
            root, rel, decision, locator_template, expiry_when, external
        )
        files.append(
            {
                "path": rel,
                "payload_bytes": payload_bytes,
                "payload_sha256": payload_sha,
                "tombstone": egp.tombstone_name(rel),
                "tombstone_bytes": len(data),
            }
        )
    return {
        "files": files,
        "metadata_bytes": sum(x["tombstone_bytes"] for x in files),
        "decision_width": len(str(decision)),
        "digit_adjustment": (1 + bool(external) + bool(external and expiry_when is not None))
        * len(paths),
    }


COMPRESSION_SCHEMAS = {".json": egp.JSON_BYTES_SCHEMA, ".jsonl": egp.JSONL_BYTES_SCHEMA}
COMPRESSION_NEVER = (SEALED_PREFIX,)
COMPRESSION_PROCESS_PREFIXES = (
    "tests/fixtures/ci/",
    "tests/fixtures/release/",
    "tests/fixtures/dataset_upload/",
    "tests/fixtures/paper/",
    "artifacts/dataset_tests/",
)
COMPRESSION_PROCESS_PATHS = {
    "artifacts/availability.json",
    "artifacts/dataset_card/dry-run.json",
    "artifacts/paper_versions.json",
}
COMPRESSION_PROCESS_CHOICE = "compress_process_positive_exact_byte_rows"
COMPRESSION_SCIENCE_CHOICE = "compress_owner_gated_scientific_or_release_rows"

# D352's dataset-profile batch is a process-record representation repair, not the
# owner compression option above. Every guard below is scoped to these four paths;
# scientific, release, reproduction, frozen and sealed evidence is outside them.
PROCESS_REPAIR_DECISION = 352
PROCESS_REPAIR_CHOICE = "dataset_profile_process_exact_byte_representation_repair"
PROCESS_REPAIR_PREIMAGE_PLAN_SHA256 = (
    "73986da2f21f79a043846348875ddb3c412b14e9c88f172e640cd9c0d4a736b2"
)
PROCESS_REPAIR_POSTIMAGE_PLAN_SHA256 = (
    "9af923b276721f333b2a990a3e528f4480e0a946fd308ca0f3ac024b5fceb7f1"
)
PROCESS_REPAIR_PATHS = (
    "artifacts/dataset_tests/profile_eight_shares.json",
    "artifacts/dataset_tests/profile_one_share.json",
    "artifacts/dataset_tests/profile.json",
    "artifacts/dataset_tests/repeat.json",
)
PROCESS_REPAIR_WRITER_PINS = {
    "scripts/dataset_tests_profile.py": (
        "egp.dumps_compressed_exact",
        "def record_json(body: dict)",
    ),
    "scripts/dataset_tests_profile_repeat.py": (
        "egp.dumps_compressed_exact",
        "egp.read_json_representation",
    ),
}
PROCESS_REPAIR_READER_PINS = {
    "scripts/evidence_growth_policy.py": (
        "def load_json_representation",
        "def read_json_payload",
    ),
    "scripts/dataset_tests_profile.py": ("egp.read_json_representation",),
    "scripts/dataset_tests_profile_repeat.py": ("egp.read_json_payload",),
    "scripts/dataset_tests_profile_staleness.py": ("egp.read_json_representation",),
    "scripts/dataset_tests_profile_doc.py": ("egp.read_json_representation",),
    "scripts/dataset_records_freshness.py": ("egp.read_json_representation",),
    "scripts/dataset_profile_renewal.py": ("egp.read_json_representation",),
    "scripts/profile_one_share_decision.py": ("egp.read_json_payload",),
    "scripts/profile_one_share_execution.py": ("egp.read_json_representation",),
    "scripts/evidence_order.py": ("egp.read_json_representation",),
    "scripts/release_evidence.py": ("egp.load_json_representation",),
}


def compression_class(rel: str) -> str:
    # Reproduction fixtures are validation/scientific evidence even when they are
    # process-shaped records; never let the repro prefix pool them into process relief.
    if rel.startswith(COMPRESSION_PROCESS_PREFIXES) or rel in COMPRESSION_PROCESS_PATHS:
        return "process_evidence"
    if rel.startswith("tests/fixtures/repro/") or rel.startswith("artifacts/"):
        return "owner_gated_scientific_or_release_evidence"
    return "owner_review_evidence"


def compression_file_row(root: Path, rel: str) -> dict:
    """Exact byte accounting for one plain JSON/JSONL evidence file; never writes it."""
    schema = COMPRESSION_SCHEMAS[Path(rel).suffix]
    data = (root / rel).read_bytes()
    envelope = egp.dumps_compressed_exact(data, schema, rel).encode()
    if egp.decode_compressed(envelope.decode(), rel) != data:
        raise Refused(f"{rel}: exact-byte compression did not round-trip")
    return {
        "path": rel,
        "schema": schema,
        "plain_bytes": len(data),
        "compressed_envelope_bytes": len(envelope),
        "net_bytes_freed_before_registration": len(data) - len(envelope),
        "payload_sha256": sha256(data),
        "envelope_sha256": sha256(envelope),
        "class": compression_class(rel),
        "payload_preserved": "byte_for_byte",
        "round_trip": True,
    }


def compression_invalid_row(rel: str, data: bytes, error: egp.PolicyError) -> dict:
    """One exact-JSON admission refusal; it contributes zero savings and is never written."""
    reason = str(error)
    hit = re.search(r"nonstandard JSON number (NaN|Infinity|-Infinity)", reason)
    kind = compression_class(rel)
    return {
        "path": rel,
        "class": kind,
        "plain_bytes": len(data),
        "reason": reason,
        "nonstandard_json_number": hit.group(1) if hit else None,
        "exact_json_admission": "refused",
        "generic_byte_compressibility": "unpriced_not_an_exact_json_candidate",
        "gross_bytes_before_required_costs": 0,
        "bankable_net_bytes_freed_now": 0,
        "tree_bytes_changed": 0,
        "owner_gated": kind == "owner_gated_scientific_or_release_evidence",
        "known_nonfinite_result_exception": rel in hygiene.NONFINITE_KNOWN,
    }


def compressed_class_totals(rows: list[dict]) -> dict:
    """Stored/payload accounting of already compressed rows by recomputed class."""
    out = {}
    for row in rows:
        kind = compression_class(row["path"])
        x = out.setdefault(
            kind,
            {"files": 0, "payload_bytes": 0, "stored_bytes": 0, "bytes_not_spent": 0},
        )
        x["files"] += 1
        x["payload_bytes"] += row["payload_bytes"]
        x["stored_bytes"] += row["stored_bytes"]
        x["bytes_not_spent"] += row["stored_bytes_below_payload_bytes"]
    return dict(sorted(out.items()))


def compressed_decision_totals(rows: list[dict]) -> dict:
    """Already compressed representation savings by registered compaction decision."""
    out = {}
    for row in rows:
        key = row.get("compaction_decision") or "unregistered"
        x = out.setdefault(
            key,
            {"files": 0, "payload_bytes": 0, "stored_bytes": 0, "bytes_not_spent": 0},
        )
        x["files"] += 1
        x["payload_bytes"] += row["payload_bytes"]
        x["stored_bytes"] += row["stored_bytes"]
        x["bytes_not_spent"] += row["stored_bytes_below_payload_bytes"]
    return dict(sorted(out.items()))


def compression_scan(root: Path = ROOT) -> dict:
    """All disjoint positive exact-byte compression opportunities in tracked evidence.

    Frozen/sealed Study 5 paths are never candidates; valid top-level compressed files
    are accounted exactly, not compressed again; rows are disjoint so byte totals add
    exactly; nested/repeated envelopes are exclusions, never compression relief; nothing
    is written.
    """
    fz = frozen(root)
    rows_out, invalid, already_rows, already_invalid = [], [], [], []
    excluded, not_positive, nested_excluded = 0, 0, 0
    considered = 0
    for row in rows(root):
        rel = row["path"]
        schema = COMPRESSION_SCHEMAS.get(Path(rel).suffix)
        if not schema or not egp.evidence_path(rel):
            continue
        if rel in fz or rel.startswith(COMPRESSION_NEVER):
            excluded += 1
            continue
        data = (root / rel).read_bytes()
        try:
            text = data.decode("utf-8")
            compressed_rows = egp.compressed_envelopes_in_text(text)
            top_level = (
                compressed_rows[0]["object"]
                if len(compressed_rows) == 1
                and compressed_rows[0]["document"] == 1
                and compressed_rows[0]["location"] == "$"
                else None
            )
        except UnicodeDecodeError:
            compressed_rows, top_level = [], None
        if top_level is not None:
            try:
                payload, _ = egp.json_representation_payload(data, rel)
            except egp.PolicyError as e:
                already_invalid.append({"path": rel, "reason": str(e), "tree_bytes_changed": 0})
            else:
                spec = egp.POST_WRITE_COMPACTIONS.get(rel, {})
                already_rows.append(
                    {
                        "path": rel,
                        "class": compression_class(rel),
                        "schema": top_level.get("schema"),
                        "payload_bytes": len(payload),
                        "payload_sha256": sha256(payload),
                        "stored_bytes": len(data),
                        "stored_bytes_below_payload_bytes": len(payload) - len(data),
                        "compaction_decision": spec.get("compaction_decision"),
                        "writer": spec.get("writer"),
                        "tree_bytes_changed": 0,
                    }
                )
            continue
        if compressed_rows:
            nested_excluded += 1
            continue
        considered += 1
        try:
            out = compression_file_row(root, rel)
        except egp.PolicyError as e:
            invalid.append(compression_invalid_row(rel, data, e))
            continue
        if out["net_bytes_freed_before_registration"] > 0:
            rows_out.append(out)
        else:
            not_positive += 1
    stored = sum(x["plain_bytes"] for x in rows_out)
    packed = sum(x["compressed_envelope_bytes"] for x in rows_out)
    invalid_plain = sum(x["plain_bytes"] for x in invalid)
    overlap = sorted({x["path"] for x in rows_out} & {x["path"] for x in invalid})
    already_payload = sum(x["payload_bytes"] for x in already_rows)
    already_stored = sum(x["stored_bytes"] for x in already_rows)
    return {
        "schema": "lacuna-exact-byte-compression-scan/3",
        "files_scanned": considered,
        "positive_files": len(rows_out),
        "not_positive_files": not_positive,
        "already_compressed_files": len(already_rows),
        "already_compressed_rows": already_rows,
        "already_compressed_payload_bytes": already_payload,
        "already_compressed_stored_bytes": already_stored,
        "already_compressed_bytes_not_spent": already_payload - already_stored,
        "already_compressed_class_totals": compressed_class_totals(already_rows),
        "already_compressed_decision_totals": compressed_decision_totals(already_rows),
        "already_compressed_invalid_files": already_invalid,
        "nested_or_repeated_envelope_files_excluded": nested_excluded,
        "frozen_or_sealed_files_excluded": excluded,
        "invalid_files": invalid,
        "invalid_files_plain_bytes": invalid_plain,
        "invalid_files_gross_bytes_before_required_costs": 0,
        "invalid_files_bankable_net_bytes_freed_now": 0,
        "invalid_class_totals": compression_invalid_class_totals(invalid),
        "positive_and_invalid_rows_disjoint": not overlap,
        "rows": rows_out,
        "plain_bytes": stored,
        "compressed_envelope_bytes": packed,
        "net_bytes_freed_before_registration": stored - packed,
        "rows_are_disjoint": True,
        "payload_preservation": "every positive row round-trips to the exact input bytes",
    }


def compression_invalid_class_totals(rows: list[dict]) -> dict:
    """Exact admission-refusal totals by recomputed path class; relief stays zero."""
    out = {}
    for row in rows:
        kind = compression_class(row["path"])
        x = out.setdefault(
            kind,
            {
                "files": 0,
                "plain_bytes": 0,
                "gross_bytes_before_required_costs": 0,
                "bankable_net_bytes_freed_now": 0,
                "tree_bytes_changed": 0,
                "nonstandard_json_number_files": 0,
            },
        )
        x["files"] += 1
        x["plain_bytes"] += row["plain_bytes"]
        x["gross_bytes_before_required_costs"] += row["gross_bytes_before_required_costs"]
        x["bankable_net_bytes_freed_now"] += row["bankable_net_bytes_freed_now"]
        x["tree_bytes_changed"] += row["tree_bytes_changed"]
        x["nonstandard_json_number_files"] += bool(row["nonstandard_json_number"])
    return dict(sorted(out.items()))


def compression_class_totals(rows: list[dict]) -> dict:
    out = {}
    for row in rows:
        kind = compression_class(row["path"])
        x = out.setdefault(
            kind, {"files": 0, "plain_bytes": 0, "compressed_envelope_bytes": 0, "gross_bytes": 0}
        )
        x["files"] += 1
        x["plain_bytes"] += row["plain_bytes"]
        x["compressed_envelope_bytes"] += row["compressed_envelope_bytes"]
        x["gross_bytes"] += row["net_bytes_freed_before_registration"]
    return dict(sorted(out.items()))


def compression_batch(rows: list[dict]) -> dict:
    def plan_hash(preimage: bool) -> str:
        size = "plain_bytes" if preimage else "compressed_envelope_bytes"
        digest = "payload_sha256" if preimage else "envelope_sha256"
        rows_in = [[r["path"], r[size], r[digest]] for r in rows]
        return sha256(egp.canonical(rows_in).encode())

    plain = sum(r["plain_bytes"] for r in rows)
    packed = sum(r["compressed_envelope_bytes"] for r in rows)
    return {
        "files": len(rows),
        "plain_bytes": plain,
        "compressed_envelope_bytes": packed,
        "gross_bytes_before_required_costs": plain - packed,
        "preimage_plan_sha256": plan_hash(True),
        "postimage_plan_sha256": plan_hash(False),
    }


COMPRESSION_PRECONDITION_TARGETS = {
    "preimage_plan": "registered_exact_batch_plan",
    "reader_migration": "rehearsed_exact_postimage",
    "writer_migration": "rehearsed_no_plain_restore",
    "fixedpoint_migration": "audited_exact_representation_pins",
    "owner_entry": "present",
    "apply_register_validate": "machinery_ready_not_applied",
}
COMPRESSION_PRECONDITION_ORDER = tuple(COMPRESSION_PRECONDITION_TARGETS)


def compression_preconditions(root: Path, batch: dict) -> dict:
    terms = [batch["preimage_plan_sha256"], batch["postimage_plan_sha256"]]
    auth = owner_authorization(root, COMPRESSION_PROCESS_CHOICE, terms)
    out = {
        "schema": "lacuna-compression-preconditions/1",
        "preimage_plan": {
            "status": "exact_in_memory_unregistered",
            "preimage_plan_sha256": terms[0],
            "postimage_plan_sha256": terms[1],
        },
        "reader_migration": {
            "status": "unmet_not_rehearsed",
            "reason": "no batch-specific reader migration rehearsal is registered",
        },
        "writer_migration": {
            "status": "unmet_not_rehearsed",
            "reason": "regenerated writers must not silently restore plain bytes",
        },
        "fixedpoint_migration": {
            "status": "unmet_not_rehearsed",
            "reason": "before migration a plain file's stored hash and payload hash are "
            "identical, so existing pins are representation-ambiguous until audited",
        },
        "owner_entry": {
            "status": "absent" if auth is None else "present_active_exact_machine_grant",
            "authorizing_decision": auth,
            "required_choice": COMPRESSION_PROCESS_CHOICE,
            "required_terms": terms,
            "required_machine_grant": owner_grant_text(COMPRESSION_PROCESS_CHOICE, terms=terms),
            "prose_mentions_count": False,
            "withdrawal_form": "owner-apply-withdrawal: D<N>",
        },
        "apply_register_validate": {
            "status": "blocked_no_apply_machinery",
            "rule": "never compress or apply without the owner entry naming this exact batch",
        },
    }
    unmet = [
        key
        for key in COMPRESSION_PRECONDITION_ORDER
        if out[key]["status"] != COMPRESSION_PRECONDITION_TARGETS[key]
    ]
    out["apply_gate"] = {
        "status": "blocked" if unmet else "preconditions_met_apply_still_not_evidence",
        "apply_permitted_now": not unmet,
        "first_unmet_stage": unmet[0] if unmet else None,
        "unmet_stages": unmet,
        "owner_entry_necessary_not_sufficient": True,
        "owner_path_apply": "forbidden_even_if_this_process_batch_is_authorized",
    }
    return out


def process_repair_rows(root: Path = ROOT) -> list[dict]:
    """D352's exact process batch as positive plain rows; any other state refuses."""
    fz = frozen(root)
    rows_out = []
    for rel in PROCESS_REPAIR_PATHS:
        path = root / rel
        if not path.is_file():
            raise Refused(f"{rel}: process-repair target is absent")
        if compression_class(rel) != "process_evidence":
            raise Refused(f"{rel}: is not process evidence")
        if rel in fz or rel.startswith(COMPRESSION_NEVER):
            raise Refused(f"{rel}: frozen or sealed evidence is never in this batch")
        data = path.read_bytes()
        if egp.compressed_envelopes_in_text(data.decode("utf-8")):
            raise Refused(f"{rel}: already compressed; the write phase is not idempotent")
        row = compression_file_row(root, rel)
        if row["net_bytes_freed_before_registration"] <= 0:
            raise Refused(f"{rel}: exact compression is not byte-positive")
        rows_out.append(row)
    return rows_out


def source_pin_missing(root: Path, pins: dict[str, tuple[str, ...]]) -> dict[str, list[str]]:
    """Exact source needles absent from a required writer/reader migration."""
    missing = {}
    for rel, needles in pins.items():
        try:
            text = (root / rel).read_text()
        except OSError:
            missing[rel] = ["<file absent>"]
            continue
        absent = [needle for needle in needles if needle not in text]
        if absent:
            missing[rel] = absent
    return missing


def process_repair_entry(root: Path, terms: list[str]) -> dict:
    """The lane-entry authorization for a process repair; never owner authorization."""
    try:
        body = entry(root, PROCESS_REPAIR_DECISION)
    except Refused as e:
        return {"status": "absent", "decision": PROCESS_REPAIR_DECISION, "missing": [str(e)]}
    required = [
        PROCESS_REPAIR_CHOICE,
        SELF,
        *PROCESS_REPAIR_PATHS,
        *terms,
        "not an owner decision",
        "no owner path is chosen, adopted or applied",
    ]
    missing = [x for x in required if x not in body]
    return {
        "status": "absent" if missing else "present",
        "decision": PROCESS_REPAIR_DECISION,
        "missing": missing,
        "owner_authorization": False,
        "owner_authorization_required": False,
    }


def process_repair_preconditions(root: Path, batch: dict) -> dict:
    """Prewrite controls for the dataset-profile process representation repair."""
    terms = [batch["preimage_plan_sha256"], batch["postimage_plan_sha256"]]
    writer_missing = source_pin_missing(root, PROCESS_REPAIR_WRITER_PINS)
    reader_missing = source_pin_missing(root, PROCESS_REPAIR_READER_PINS)
    return {
        "schema": "lacuna-process-representation-repair-preconditions/1",
        "choice": PROCESS_REPAIR_CHOICE,
        "paths": list(PROCESS_REPAIR_PATHS),
        "preimage_plan_sha256": terms[0],
        "postimage_plan_sha256": terms[1],
        "scope": {
            "status": "exact_process_evidence_only",
            "scientific_or_release_evidence": 0,
            "reproduction_fixtures": 0,
            "frozen_or_sealed": 0,
            "owner_gated_rows": 0,
        },
        "writer_migration": {
            "status": "met" if not writer_missing else "unmet",
            "missing": writer_missing,
        },
        "reader_migration": {
            "status": "met" if not reader_missing else "unmet",
            "missing": reader_missing,
        },
        "fixedpoint_registration": {
            "status": "owed_after_write_exact_commit",
            "required_after_write": "POST_WRITE_COMPACTIONS names the exact commit chain",
        },
        "decision_entry": process_repair_entry(root, terms),
        "owner_boundary": {
            "not_an_owner_decision": True,
            "owner_path_chosen_adopted_or_applied": False,
            "owner_compression_apply machinery": "not built here",
            "scientific_evidence_deleted": False,
            "external_evidence_created": False,
        },
    }


def process_repair_batch(root: Path = ROOT) -> tuple[list[dict], dict, dict]:
    rows_out = process_repair_rows(root)
    batch = compression_batch(rows_out)
    return rows_out, batch, process_repair_preconditions(root, batch)


def process_repair_targets_unmodified(root: Path) -> bool:
    """True when the four evidence targets are byte-for-byte HEAD in index and worktree."""
    got = subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", *PROCESS_REPAIR_PATHS],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return got.returncode == 0


def write_process_repair(root: Path = ROOT, decision: int | None = None) -> dict:
    """Write D352's exact compressed representations. No byte leaves the tree."""
    if decision != PROCESS_REPAIR_DECISION:
        raise Refused(f"the process repair needs --decision {PROCESS_REPAIR_DECISION}")
    rows_out, batch, pre = process_repair_batch(root)
    missing = {}
    for key in ("writer_migration", "reader_migration"):
        if pre[key]["status"] != "met":
            missing[key] = pre[key]["missing"]
    if pre["decision_entry"]["status"] != "present":
        missing["decision_entry"] = pre["decision_entry"]["missing"]
    if missing:
        raise Refused(
            "process-repair preconditions are unmet: " + json.dumps(missing, sort_keys=True)
        )
    if not process_repair_targets_unmodified(root):
        raise Refused("a process-repair target already differs from HEAD")
    before = sum(row["plain_bytes"] for row in rows_out)
    written = []
    try:
        for row in rows_out:
            rel = row["path"]
            data = (root / rel).read_bytes()
            if sha256(data) != row["payload_sha256"]:
                raise Refused(f"{rel}: changed while the batch was priced")
            envelope = egp.dumps_compressed_exact(data, row["schema"], rel).encode()
            if sha256(envelope) != row["envelope_sha256"]:
                raise Refused(f"{rel}: compressed encoding is not the priced postimage")
            (root / rel).write_bytes(envelope)
            written.append(rel)
            if egp.decode_compressed(envelope.decode(), rel) != data:
                raise Refused(f"{rel}: written envelope does not decode to its preimage")
    except Exception:
        git(root, "restore", "--source=HEAD", "--staged", "--worktree", "--", *written)
        raise
    after = sum((root / rel).stat().st_size for rel in written)
    return {
        "schema": "lacuna-process-representation-repair-write/1",
        "choice": PROCESS_REPAIR_CHOICE,
        "decision": decision,
        "files": written,
        "plain_bytes_before": before,
        "stored_bytes_after": after,
        "stored_bytes_below_payload_bytes": before - after,
        "preimage_plan_sha256": batch["preimage_plan_sha256"],
        "postimage_plan_sha256": batch["postimage_plan_sha256"],
        "payloads_deleted_or_summarized": False,
        "owner_path_chosen_adopted_or_applied": False,
    }


def process_repair_registration(root: Path = ROOT) -> dict:
    specs = {rel: egp.POST_WRITE_COMPACTIONS.get(rel, {}) for rel in PROCESS_REPAIR_PATHS}
    missing = sorted(
        rel
        for rel, spec in specs.items()
        if spec.get("kind") != "exact_byte_compression"
        or spec.get("compaction_decision") != f"D{PROCESS_REPAIR_DECISION}"
    )
    return {"missing_or_wrong": missing, "specs": specs}


def process_repair_state(root: Path = ROOT) -> dict:
    """Final-state audit of D352's process repair; findings empty means exact."""
    findings, rows_out = [], []
    registration = process_repair_registration(root)
    for rel in PROCESS_REPAIR_PATHS:
        path = root / rel
        row = {"path": rel}
        if not path.is_file():
            findings.append(f"{rel}: absent")
            rows_out.append(row | {"status": "absent"})
            continue
        data = path.read_bytes()
        try:
            payload, kind = egp.json_representation_payload(data, rel)
            if kind != "compressed-envelope":
                findings.append(f"{rel}: is not a compressed exact representation")
                row["status"] = "plain"
            else:
                envelope = json.loads(data.decode("utf-8"))
                if envelope.get("schema") != egp.JSON_BYTES_SCHEMA:
                    findings.append(f"{rel}: compressed schema is not exact JSON bytes")
                row |= {
                    "status": "compressed_exact",
                    "payload_bytes": len(payload),
                    "payload_sha256": sha256(payload),
                    "stored_bytes": len(data),
                    "stored_sha256": sha256(data),
                    "stored_bytes_below_payload_bytes": len(payload) - len(data),
                }
        except (UnicodeDecodeError, ValueError, egp.PolicyError) as e:
            findings.append(f"{rel}: cannot be decoded exactly: {e}")
            row["status"] = "invalid"
        rows_out.append(row)
    for rel in registration["missing_or_wrong"]:
        findings.append(f"{rel}: exact D352 compaction registration is absent or wrong")
    specs = {
        rel: spec
        for rel, spec in registration["specs"].items()
        if rel not in registration["missing_or_wrong"]
    }
    provenance, provenance_problems = egp.representation_provenance(root, specs)
    findings += provenance_problems
    exact_rows = [row for row in rows_out if row.get("status") == "compressed_exact"]
    preimage_rows = [
        [row["path"], row["payload_bytes"], row["payload_sha256"]] for row in exact_rows
    ]
    postimage_rows = [
        [row["path"], row["stored_bytes"], row["stored_sha256"]] for row in exact_rows
    ]
    preimage_plan = sha256(egp.canonical(preimage_rows).encode())
    postimage_plan = sha256(egp.canonical(postimage_rows).encode())
    if preimage_plan != PROCESS_REPAIR_PREIMAGE_PLAN_SHA256:
        findings.append("the compressed rows do not reconstruct D352's preimage plan digest")
    if postimage_plan != PROCESS_REPAIR_POSTIMAGE_PLAN_SHA256:
        findings.append("the compressed rows do not reconstruct D352's postimage plan digest")
    writer_missing = source_pin_missing(root, PROCESS_REPAIR_WRITER_PINS)
    reader_missing = source_pin_missing(root, PROCESS_REPAIR_READER_PINS)
    findings += [f"writer migration missing {rel}: {x}" for rel, x in writer_missing.items()]
    findings += [f"reader migration missing {rel}: {x}" for rel, x in reader_missing.items()]
    return {
        "schema": "lacuna-process-representation-repair-state/1",
        "choice": PROCESS_REPAIR_CHOICE,
        "decision": f"D{PROCESS_REPAIR_DECISION}",
        "rows": rows_out,
        "files_compressed_exact": sum(row.get("status") == "compressed_exact" for row in rows_out),
        "stored_bytes_below_payload_bytes": sum(
            row.get("stored_bytes_below_payload_bytes", 0) for row in rows_out
        ),
        "preimage_plan_sha256": preimage_plan,
        "postimage_plan_sha256": postimage_plan,
        "registration": registration,
        "representation_provenance": provenance,
        "writer_migration_missing": writer_missing,
        "reader_migration_missing": reader_missing,
        "owner_path_chosen_adopted_or_applied": False,
        "scientific_or_release_rows_touched": 0,
        "findings": findings,
    }


def process_repair_summary(root: Path, scan: dict) -> dict:
    """The byte ownership of the process repair beside, never inside, owner compression."""
    positive = {row["path"]: row for row in scan.get("rows", [])}
    unwritten = [positive[rel] for rel in PROCESS_REPAIR_PATHS if rel in positive]
    state_rows = []
    stored_below = 0
    compressed = 0
    for rel in PROCESS_REPAIR_PATHS:
        path = root / rel
        if not path.is_file():
            continue
        data = path.read_bytes()
        try:
            payload, kind = egp.json_representation_payload(data, rel)
        except (UnicodeDecodeError, egp.PolicyError):
            continue
        compressed_now = kind == "compressed-envelope"
        compressed += compressed_now
        stored_below += max(0, len(payload) - len(data)) if compressed_now else 0
        state_rows.append(
            {
                "path": rel,
                "representation": kind,
                "payload_bytes": len(payload),
                "stored_bytes": len(data),
            }
        )
    batch = compression_batch(unwritten) if unwritten else None
    return {
        "schema": "lacuna-process-representation-repair-summary/1",
        "choice": PROCESS_REPAIR_CHOICE,
        "decision": f"D{PROCESS_REPAIR_DECISION}",
        "paths": list(PROCESS_REPAIR_PATHS),
        "rows": state_rows,
        "files_compressed_exact_now": compressed,
        "unwritten_positive_files_in_scan": len(unwritten),
        "unwritten_gross_bytes_before_required_costs": (
            batch["gross_bytes_before_required_costs"] if batch else 0
        ),
        "unwritten_preimage_plan_sha256": batch["preimage_plan_sha256"] if batch else None,
        "unwritten_postimage_plan_sha256": batch["postimage_plan_sha256"] if batch else None,
        "stored_bytes_below_payload_bytes_now": stored_below,
        "decision_preimage_plan_sha256": PROCESS_REPAIR_PREIMAGE_PLAN_SHA256,
        "decision_postimage_plan_sha256": PROCESS_REPAIR_POSTIMAGE_PLAN_SHA256,
        "owner_compression_choice": COMPRESSION_PROCESS_CHOICE,
        "not_the_owner_compression_choice": True,
        "owner_path_chosen_adopted_or_applied": False,
        "scientific_or_release_rows_touched": 0,
        "remaining_process_rows_are_not_in_batch": True,
    }


COMPRESSION_REQUIRED_COSTS = (
    ("owner_decision_log_bytes", "the owner entry must name this exact batch and both digests"),
    ("migration_registration_bytes", "the batch preimage/postimage migration must be registered"),
    ("reader_migration_bytes", "readers must be rehearsed against the exact postimage"),
    ("writer_migration_bytes", "writers must not silently restore plain bytes"),
    ("fixedpoint_migration_bytes", "hash pins and generated fixedpoints must be audited"),
    ("validation_bytes", "the exact migration must be validated before any relief is banked"),
)


def compression_cost_boundary(scan: dict, process: dict, science: dict) -> dict:
    """Byte-conservative compression economics: exact zeros now, unknown future costs unpriced."""
    invalid = scan.get("invalid_files", [])
    nonfinite = sorted(x["path"] for x in invalid if x.get("nonstandard_json_number"))
    return {
        "schema": "lacuna-compression-net-cost-boundary/1",
        "tree_bytes_changed_by_scan_or_packet": 0,
        "content_bytes_removed_now": 0,
        "metadata_bytes_added_now": 0,
        "tree_files_rewritten_compressed_or_applied_now": 0,
        "tree_bytes_rewritten_compressed_or_applied_now": 0,
        "bankable_net_bytes_freed_now": 0,
        "net_bytes_freed_after_required_costs_bytes": None,
        "process_positive_gross_upper_bound_before_required_costs_bytes": process[
            "gross_bytes_before_required_costs"
        ],
        "owner_gated_scientific_or_release_gross_upper_bound_before_required_costs_bytes": (
            science["gross_bytes_before_required_costs"]
        ),
        "combined_gross_is_not_a_batch": True,
        "required_costs_unpriced": [
            {"item": item, "bytes": None, "why_required": why}
            for item, why in COMPRESSION_REQUIRED_COSTS
        ],
        "byte_conservative_rule": (
            "unknown required costs are never estimated and gross savings are never banked; "
            "exact current relief is zero because nothing is applied"
        ),
        "exact_json_admission_boundary": {
            "admitted_payloads": ("UTF-8 strict JSON/JSONL without repeated keys or NaN/Infinity"),
            "invalid_files": len(invalid),
            "invalid_plain_bytes": sum(x.get("plain_bytes", 0) for x in invalid),
            "invalid_gross_bytes_before_required_costs": 0,
            "invalid_bankable_net_bytes_freed_now": 0,
            "nonstandard_json_number_files": nonfinite,
            "known_nonfinite_result_exception_files": sorted(
                x["path"] for x in invalid if x.get("known_nonfinite_result_exception")
            ),
            "frozen_or_sealed_files_excluded_before_admission": scan.get(
                "frozen_or_sealed_files_excluded", 0
            ),
            "owner_gated_invalid_files": sorted(x["path"] for x in invalid if x.get("owner_gated")),
            "invalid_class_totals": scan.get("invalid_class_totals", {}),
            "positive_and_invalid_rows_disjoint": scan.get("positive_and_invalid_rows_disjoint"),
            "nonfinite_result_files_are_untouched": True,
            "generic_byte_compression_of_invalid_files": ("unpriced_not_exact_json_compression"),
            "exact_json_refusal_is_integrity_defect": False,
            "artifact_form_gate_decides_underlying_integrity": True,
        },
        "owner_path_apply_boundary": {
            "owner_gated_scientific_or_release_files_priced_in_memory": science["files"],
            "owner_paths_rewritten_compressed_or_applied": 0,
            "owner_paths_rewritten_compressed_or_applied_bytes": 0,
            "process_rows_rewritten_compressed_or_applied": 0,
            "rule": (
                "scanning prices bytes in memory only; this packet never rewrites "
                "owner paths into compressed or applied representations"
            ),
        },
    }


def compression_packet(root: Path = ROOT, plan=None, scan=None) -> dict:
    """The owner's exact byte-cap compression/externalization packet. Nothing is chosen."""
    plan = build(root) if plan is None else plan
    scan = compression_scan(root) if scan is None else scan
    freed = scan["net_bytes_freed_before_registration"]
    head = plan["tree"]["headroom_bytes"]
    growth = plan["growth"]["total_bytes"]
    rows = scan.get("rows", [])
    process_rows = [r for r in rows if compression_class(r["path"]) == "process_evidence"]
    science_rows = [
        r
        for r in rows
        if compression_class(r["path"]) == "owner_gated_scientific_or_release_evidence"
    ]
    process = compression_batch(process_rows)
    science = compression_batch(science_rows)
    preconditions = compression_preconditions(root, process)
    process_gross = process["gross_bytes_before_required_costs"]
    candidates = []
    for c in plan["candidates"]:
        candidates.append(
            {
                "id": c["id"],
                "files": c["files"],
                "payload_bytes": c["bytes"],
                "consequence": c["consequence"],
                "actions": c["actions"],
            }
        )
    return {
        "schema": "lacuna-bytecap-compression-owner-packet/4",
        "decision": "D319",
        "chosen": None,
        "dependency_order": OPTION_DEPENDENCIES,
        "tree": plan["tree"],
        "owed_growth": plan["growth"],
        "exact_byte_compression": scan
        | {
            "metadata_bytes_added": 0,
            "content_bytes_removed": 0,
            "class_totals": compression_class_totals(rows),
            "already_compressed_representation_accounting": {
                "files": scan.get("already_compressed_files", 0),
                "payload_bytes": scan.get("already_compressed_payload_bytes", 0),
                "stored_bytes": scan.get("already_compressed_stored_bytes", 0),
                "bytes_not_spent": scan.get("already_compressed_bytes_not_spent", 0),
                "class_totals": scan.get("already_compressed_class_totals", {}),
                "decision_totals": scan.get("already_compressed_decision_totals", {}),
                "byte_rule": (
                    "these savings are already inside current tree bytes; they are never "
                    "added to positive-row or owner compression relief"
                ),
            },
            "process_batch": process,
            "owner_gated_scientific_or_release_batch": science,
            "preconditions": preconditions,
            "separate_process_representation_repair": process_repair_summary(root, scan),
            "gross_bytes_before_required_costs": freed,
            "bankable_net_bytes_freed_now": 0,
            "net_bytes_freed_after_required_costs_bytes": None,
            "headroom_upper_bound_after_process_compression_before_required_costs_bytes": (
                head + process_gross
            ),
            "headroom_upper_bound_after_process_compression_and_owed_growth_bytes": (
                head + process_gross - growth
            ),
            "registration_cost_bytes": None,
            "registration_cost_rule": (
                "decision, registration, reader/writer migration, fixedpoint regeneration "
                "and validation costs are unpriced until the owner entry names an exact "
                "batch; gross savings are an upper bound, never bankable headroom"
            ),
            "net_cost_boundary": compression_cost_boundary(scan, process, science),
        },
        "externalization_and_removal_accounting": candidates,
        "cap_move_accounting": plan["limit_options"],
        "owner_options": [
            {"name": "leave", "chosen": False, "tree_bytes_changed": 0},
            {
                "name": COMPRESSION_PROCESS_CHOICE,
                "chosen": False,
                "gross_upper_bound_bytes_before_required_costs": process_gross,
                "bankable_net_bytes_freed_now": 0,
                "scientific_evidence_deleted": False,
                "external_evidence_created": False,
                "owner_entry": preconditions["owner_entry"],
            },
            {
                "name": COMPRESSION_SCIENCE_CHOICE,
                "chosen": False,
                "gross_upper_bound_bytes_before_required_costs": science[
                    "gross_bytes_before_required_costs"
                ],
                "bankable_net_bytes_freed_now": 0,
                "scientific_evidence_deleted": False,
                "stored_representation_hash_pins_must_migrate": True,
                "external_evidence_created": False,
            },
            {
                "name": "owner-directed external substitution",
                "chosen": False,
                "accounting": "externalization_and_removal_accounting",
                "external_payload_counts_as_in_tree_evidence": False,
            },
            {
                "name": "owner-directed removal with tombstones",
                "chosen": False,
                "accounting": "externalization_and_removal_accounting",
                "scientific_evidence_may_leave_the_tree": True,
            },
            {
                "name": "owner-directed cap move",
                "chosen": False,
                "accounting": "cap_move_accounting",
                "content_bytes_removed": 0,
            },
        ],
        "boundaries": [
            "this packet applies nothing and adopts nothing",
            "exact-byte compression is representation only: the payload is recoverable "
            "byte for byte",
            "compression is not safe or byte-positive until owner, reader, writer and "
            "fixedpoint migrations are exact; scientific/release rows are separately owner-gated",
            "tests/fixtures/repro rows are never pooled into process-only compression relief",
            "an external reference is an index only and never counts as in-tree evidence",
            "frozen and sealed Study 5 evidence is excluded from compression candidates",
            "exact JSON admission excludes nonstandard NaN/Infinity; those result bytes are "
            "untouched and contribute zero gross or bankable compression savings",
            "owner-gated scientific/release rows are priced in memory only and are never "
            "rewritten into compressed or applied representations by this packet",
            "no scientific evidence is deleted by compression; removal remains a separate "
            "owner choice",
        ],
    }


def action_summary(meta, payload, lim, total, growth, cid, action):
    written = meta["metadata_bytes"]
    head = lim - (total - payload + written)
    cmd = f"python {SELF} --apply-{action} {cid} --decision N --owner NAME --yes"
    if action == "external":
        cmd += " --locator-template LOCATOR [--expiry-when WHEN]"
    return {
        "payload_bytes_removed": payload,
        "metadata_bytes_added": written,
        "net_bytes_freed": payload - written,
        "headroom_after_apply_bytes": head,
        "headroom_after_growth_bytes": head - growth,
        "decision_width_in_preview": meta["decision_width"],
        "byte_adjustment_per_extra_decision_digit": meta["digit_adjustment"],
        "apply": cmd,
        "rollback_before_commit": f"python {SELF} --rollback-command {cid} prints exact commands",
        "rollback_after_commit": "git revert --no-edit the apply commit; remake generated records",
    }


def declared_input(name, essential):
    return any(name == (y := x.rstrip("/")) or name.startswith(y + "/") for x in essential)


def build(
    root=ROOT,
    pending=(),
    extra=(),
    locator_template=DEFAULT_LOCATOR,
    expiry_when=PREVIEW_EXPIRY,
    essential=(),
):
    rs = rows(root)
    total = sum(r["bytes"] for r in rs)
    lim = limit(root)
    ev = egp.load_compressed_json((root / EVIDENCE).read_text(), EVIDENCE)
    pins, pend = [], 0
    for name in pending:
        p = Path(name)
        if not p.exists():
            raise Refused(f"pending input does not exist: {name}")
        fs = sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]
        pins.append(
            {
                "input": name,
                "files": len(fs),
                "bytes": sum(x.stat().st_size for x in fs),
                "essential": declared_input(name, essential),
            }
        )
        pend += pins[-1]["bytes"]
    carries = carry_states(root, ev, {r["path"] for r in rs})
    bad = [x for x in carries if x["status"] == "path_present_with_other_bytes"]
    if bad:
        raise Refused("a carry path holds other bytes: " + ", ".join(str(x["run"]) for x in bad))
    head = lim - total
    for x in carries:
        x["fits_alone"] = x["incremental_bytes"] <= head
        x["headroom_if_carried_alone_bytes"] = head - x["incremental_bytes"]
    carry = sum(x["incremental_bytes"] for x in carries)
    carry_total = sum(x["bytes"] for x in carries)
    growth = carry + pend
    observations = observation_rows(rs)
    smallest = min((x["bytes"] for x in observations), default=None)
    fz, parts = frozen(root), []
    for c in CANDIDATES:
        got = [r for r in rs if match(c, r["path"])]
        paths = [r["path"] for r in got]
        size = sum(r["bytes"] for r in got)
        actions = {}
        for name, external, expiry in (
            ("remove_with_tombstones", False, None),
            ("external_substitution", True, None),
            ("external_substitution_with_expiry", True, expiry_when),
        ):
            meta = metadata_plan(root, paths, PREVIEW_DECISION, locator_template, expiry, external)
            actions[name] = action_summary(
                meta, size, lim, total, growth, c[0], "external" if external else "remove"
            )
        parts.append(
            {
                "id": c[0],
                "consequence": c[3],
                "files": len(got),
                "bytes": size,
                "paths": paths,
                "frozen_intersection": sorted(set(paths) & fz),
                "sealed_intersection": sorted(p for p in paths if p.startswith(SEALED_PREFIX)),
                "actions": actions,
                "external_substitution_meaning": (
                    "payload bytes leave; tombstones carry hash, bytes, locator and expiry; "
                    "the external payload never counts as in-tree evidence"
                ),
            }
        )
    limits = [
        {
            "bytes": n,
            "files_removed": 0,
            "content_bytes_removed": 0,
            "headroom_after_move_bytes": n - total,
            "headroom_after_growth_bytes": n - total - growth,
            "refused_if_below_tree": n < total,
            "apply": f"python {SELF} --apply-limit {n} --decision N --owner NAME --yes",
            "rollback_before_commit": f"git restore --source=HEAD --staged --worktree -- {HYGIENE}",
            "rollback_after_commit": "git revert --no-edit the commit that applied it",
        }
        for n in sorted(set(LIMITS) | set(extra))
    ]
    pathsets = {c["id"]: set(c["paths"]) for c in parts}
    sizes = {r["path"]: r["bytes"] for r in rs}
    overlaps = []
    for a, b in itertools.combinations(sorted(pathsets), 2):
        shared = sorted(pathsets[a] & pathsets[b])
        overlaps.append(
            {
                "candidates": [a, b],
                "shared_files": len(shared),
                "shared_payload_bytes": sum(sizes[p] for p in shared),
                "rule": "alternatives; no shared byte is priced twice",
            }
        )
    return {
        "package": "tree-size-owner-execution",
        "chosen": None,
        "tree": {
            "files": len(rs),
            "bytes": total,
            "limit_bytes": lim,
            "headroom_bytes": lim - total,
            "smallest_observation_record_bytes": smallest,
            "smallest_observation_record_fits": None
            if smallest is None
            else smallest <= lim - total,
        },
        "wave15_final_evidence": ev["wave15_final"],
        "wave17_final_evidence": ev.get("wave17_final"),
        "rejected_lane_evidence": ev["rejected_lanes"],
        "growth": {
            "carry_evidence_bytes": carry_total,
            "carry_bytes_already_in_tree": carry_total - carry,
            "carry_incremental_bytes": carry,
            "carry_records_already_in_tree": sum(x["status"] == "already_in_tree" for x in carries),
            "carry_records_not_in_tree": sum(x["status"] == "not_in_tree" for x in carries),
            "carries": carries,
            "pending_bytes": pend,
            "undeclared_bytes": sum(x["bytes"] for x in pins if not x["essential"]),
            "pending": pins,
            "total_bytes": growth,
            "headroom_after_it_bytes": lim - total - growth,
        },
        "candidates": parts,
        "candidate_overlaps": overlaps,
        "limit_options": limits,
        "preview_assumptions": {
            "decision_width": len(str(PREVIEW_DECISION)),
            "locator_template": locator_template,
            "expiry_when": expiry_when,
            "exact_for_these_values": True,
        },
        "rehearsal": f"python {SELF} --rehearse",
    }


def text(plan):
    t, g = plan["tree"], plan["growth"]
    out = [
        f"tree {t['bytes']} bytes; limit {t['limit_bytes']}; headroom {t['headroom_bytes']}",
        f"smallest observation record {t['smallest_observation_record_bytes']} bytes; fits: "
        f"{t['smallest_observation_record_fits']}",
        f"growth {g['total_bytes']} bytes ({g['carry_incremental_bytes']} carries not in tree, "
        f"{g['pending_bytes']} pending; {g['carry_bytes_already_in_tree']} already in tree); "
        f"headroom after it {g['headroom_after_it_bytes']}",
    ]
    w17 = plan.get("wave17_final_evidence")
    if w17:
        out.append(
            f"wave-17 final {w17['commit'][:12]}: tree {w17['tree_bytes']}; "
            f"headroom {w17['headroom_bytes']}"
        )
    for x in g["carries"]:
        if x["incremental_bytes"]:
            out.append(
                f"  carry run {x['run']}: {x['incremental_bytes']} bytes; alone headroom "
                f"{x['headroom_if_carried_alone_bytes']}; fits alone: {x['fits_alone']}"
            )
    out.append("candidates are alternatives; nothing is chosen (chosen null):")
    for c in plan["candidates"]:
        a = c["actions"]
        out.append(
            f"  {c['id']}: payload {c['bytes']} in {c['files']} files; net freed remove "
            f"{a['remove_with_tombstones']['net_bytes_freed']}, external "
            f"{a['external_substitution']['net_bytes_freed']}, external+expiry "
            f"{a['external_substitution_with_expiry']['net_bytes_freed']}; headroom after "
            f"all growth remove {a['remove_with_tombstones']['headroom_after_growth_bytes']}, "
            f"external {a['external_substitution']['headroom_after_growth_bytes']}, "
            "external+expiry "
            f"{a['external_substitution_with_expiry']['headroom_after_growth_bytes']}"
        )
    out += [
        f"limit {x['bytes']}: no content removed; headroom after move "
        f"{x['headroom_after_move_bytes']}; after growth {x['headroom_after_growth_bytes']}"
        for x in plan["limit_options"]
    ]
    menu = plan.get("owner_menu")
    if menu:
        out.append(
            f"owner menu: {menu['sufficient_subset_count']} removal/substitution subsets "
            f"of {menu['subsets_priced']} priced make the owed growth fit under the "
            "unchanged cap; smallest payload losses first:"
        )
        for x in menu["sufficient_without_cap_move"]:
            out.append(
                f"  {'+'.join(x['candidates'])}: payload {x['payload_bytes']} in "
                f"{x['files']} files; headroom after growth remove "
                f"{x['remove_with_tombstones']['headroom_after_growth_bytes']}, "
                "external+expiry "
                f"{x['external_substitution_with_expiry']['headroom_after_growth_bytes']}"
            )
        out.append(
            "smallest sufficient cap move: "
            f"{menu['smallest_sufficient_cap_move_bytes']}; nothing is chosen"
        )
    out.append(
        "rollback/rehearsal: --rollback-command ID prints the pre-commit restore; "
        "--rehearse exercises apply, restore, commit and revert; no owner choice is made"
    )
    return "\n".join(out)


def subset_menu(root, plan):
    """Exact preview subset prices on union paths; overlaps are alternatives; chosen null."""
    rs = rows(root)
    size = {r["path"]: r["bytes"] for r in rs}
    cands = {c["id"]: set(c["paths"]) for c in plan["candidates"]}
    growth = plan["growth"]["total_bytes"]
    head = plan["tree"]["headroom_bytes"]
    out = []
    cache: dict[str, bytes] = {}

    def meta_bytes(paths, external, expiry):
        total = 0
        for rel in paths:
            if rel not in cache:
                cache[rel] = (root / rel).read_bytes()
            _, data, _, _ = one_metadata(
                root, rel, PREVIEW_DECISION, DEFAULT_LOCATOR, expiry, external, cache[rel]
            )
            total += len(data)
        return total

    for r in range(1, len(cands) + 1):
        for subset in itertools.combinations(sorted(cands), r):
            union = sorted(set().union(*(cands[x] for x in subset)))
            dominated = any(cands[x] < cands[y] for x in subset for y in subset if x != y) or any(
                cands[x] <= set().union(*(cands[y] for y in subset if y != x)) for x in subset
            )
            if dominated:
                continue
            payload = sum(size[p] for p in union)
            row = {"candidates": list(subset), "files": len(union), "payload_bytes": payload}
            cascade = []
            so_far: set[str] = set()
            for x in subset:
                marginal = sorted(cands[x] - so_far)
                so_far |= cands[x]
                cascade.append(
                    {
                        "candidate": x,
                        "marginal_files": len(marginal),
                        "marginal_payload_bytes": sum(size[p] for p in marginal),
                        "union_files_so_far": len(so_far),
                        "union_payload_bytes_so_far": sum(size[p] for p in so_far),
                    }
                )
            row["payload_cascade"] = cascade
            for key, external, expiry in (
                ("remove_with_tombstones", False, None),
                ("external_substitution_with_expiry", True, PREVIEW_EXPIRY),
            ):
                written = meta_bytes(union, external, expiry)
                freed = payload - written
                row[key] = {
                    "net_bytes_freed": freed,
                    "headroom_after_growth_bytes": head + freed - growth,
                    "suffices": head + freed - growth >= 0,
                }
            out.append(row)
    sufficient = [x for x in out if x["remove_with_tombstones"]["suffices"]]
    sufficient.sort(key=lambda x: (x["payload_bytes"], len(x["candidates"])))
    moves = [
        x["bytes"]
        for x in plan["limit_options"]
        if not x["refused_if_below_tree"] and x["headroom_after_growth_bytes"] >= 0
    ]
    return {
        "subsets_priced": len(out),
        "sufficient_without_cap_move": sufficient[:5],
        "sufficient_subset_count": len(sufficient),
        "smallest_sufficient_cap_move_bytes": min(moves) if moves else None,
        "overlap_pairs": plan["candidate_overlaps"],
        "growth_bytes": growth,
        "headroom_bytes": head,
        "overflow_bytes": max(0, growth - head),
    }


OWNER_GATE = (
    "integration may execute growth that does not fit only after a compliant owner "
    "tree-cap/removal/expiry/external-substitution path through "
    "scripts/tree_size_owner_execution.py makes the bytes fit; the cap is never moved, "
    "removed or externally substituted without an owner-decided entry; integration never "
    "applies an owner path itself"
)

OPTION_DEPENDENCIES = {
    "compression": "preimage readers writers fixedpoints rehearsed owner_entry "
    "apply_register validate".split(),
    "removal": "owner_entry clean_tree tombstones_first verify_absence validate".split(),
    "external_substitution": "owner_entry expiry_first clean_tree reference_first validate".split(),
    "cap_move": "owner_entry clean_tree not_below_tree one_line validate".split(),
    "cross_option": "compression_first alternatives_not_sums expiry_never_first "
    "frozen_sealed_never integration_last".split(),
}


def guard_fields(plan, menu):
    """The machine gate integration runs on a candidate tree before accepting growth."""
    head_after = plan["growth"]["headroom_after_it_bytes"]
    undeclared = plan["growth"]["undeclared_bytes"]
    verdict = (
        "refused_undeclared_growth"
        if undeclared
        else "within_cap_after_growth"
        if head_after >= 0
        else "refused_cap_unchanged"
    )
    return {
        "chosen": None,
        "verdict": verdict,
        "tree_bytes": plan["tree"]["bytes"],
        "limit_bytes": plan["tree"]["limit_bytes"],
        "headroom_bytes": plan["tree"]["headroom_bytes"],
        "owed_growth_bytes": plan["growth"]["total_bytes"],
        "undeclared_bytes": undeclared,
        "headroom_after_growth_bytes": head_after,
        "overflow_bytes": max(0, -head_after),
        "sufficient_without_cap_move": menu["sufficient_without_cap_move"],
        "sufficient_subset_count": menu["sufficient_subset_count"],
        "smallest_sufficient_cap_move_bytes": menu["smallest_sufficient_cap_move_bytes"],
        "candidate_overlap_pairs": menu["overlap_pairs"],
        "dependency_order": OPTION_DEPENDENCIES,
        "owner_gate": OWNER_GATE,
    }


def integration_report(root=ROOT, pending=(), extra=(), essential=()):
    plan = build(root, pending, extra, essential=essential)
    return {
        "schema": "lacuna-tree-cap-integration-check/1",
        **guard_fields(plan, subset_menu(root, plan)),
        "owner_packet": f"python {SELF} --owner-packet",
        "machine_rule": (
            "exit 0 accepts growth; exit 3 refuses it while the cap is unchanged and no "
            "owner-decided path is applied; exit 4 refuses undeclared pending growth; "
            "integration never applies an owner path itself"
        ),
    }


def owner_packet(root=ROOT):
    """The owner-facing byte-cap decision packet: exact, validated, and never an adoption."""
    plan = build(root)
    menu = subset_menu(root, plan)
    guard = guard_fields(plan, menu)
    pricing = compression_packet(root, plan, compression_scan(root))

    def fam(status, consequences, rollback, order, priced_at, **extra):
        return {
            "chosen": False,
            "applied": False,
            "status": status,
            "consequences": consequences,
            "rollback": rollback,
            "dependency_order": order,
            "pricing": priced_at,
            **extra,
        }

    rehearsed = "machinery_rehearsed_never_applied"
    tombstone_rollback = {
        "pre_commit": f"python {SELF} --rollback-command ID",
        "post_commit": "git revert --no-edit the apply commit; remake generated records",
        "rehearsed": True,
    }
    families = {
        "exact_byte_compression": fam(
            "priced_only_no_apply_machinery",
            [
                "payload stays byte-for-byte; the stored envelope hash changes",
                "gross savings are only an upper bound until registration, reader/writer "
                "and fixedpoint migration costs are paid",
                "scientific/release rows are separately owner-gated, never pooled with "
                "process rows",
            ],
            "decode exact bytes; no apply exists now, so nothing is rolled back",
            OPTION_DEPENDENCIES["compression"],
            "pricing.exact_byte_compression",
            apply_machinery_exists=False,
            exclusions=(
                "frozen sealed_study5 already_compressed not_positive writer_refused".split()
            ),
            unmet_preconditions=pricing["exact_byte_compression"]["preconditions"],
            owner_entry=pricing["exact_byte_compression"]["preconditions"]["owner_entry"],
            executable_headroom_relief_bytes=0,
            priced_scope=(
                "theoretical scan only; registered process-record representation repairs "
                "are separate and create no owner compression apply path"
            ),
        ),
        "removal_with_tombstones": fam(
            rehearsed,
            [
                "payload bytes leave the tree; scientific evidence may leave it",
                "tombstones first carry hash, bytes, decision, reason; overlaps are alternatives",
            ],
            tombstone_rollback,
            OPTION_DEPENDENCIES["removal"],
            "pricing.externalization_and_removal_accounting",
        ),
        "external_substitution_with_expiry": fam(
            rehearsed,
            [
                "the locator is an index only and never counts as in-tree evidence",
                "expiry is null without its own owner-decided entry and strictly costs bytes",
            ],
            tombstone_rollback
            | {"post_commit": tombstone_rollback["post_commit"] + "; payloads are not recalled"},
            OPTION_DEPENDENCIES["external_substitution"],
            "pricing.externalization_and_removal_accounting",
        ),
        "cap_move": fam(
            rehearsed,
            [
                "exactly MAX_TREE_BYTES moves; zero files and zero content bytes are removed",
                "a move below the tracked tree is refused",
            ],
            {
                "pre_commit": f"git restore --source=HEAD --staged --worktree -- {HYGIENE}",
                "post_commit": "git revert --no-edit the apply commit",
                "rehearsed": True,
            },
            OPTION_DEPENDENCIES["cap_move"],
            "pricing.cap_move_accounting",
        ),
    }
    return {
        "schema": "lacuna-bytecap-owner-governance/2",
        "chosen": None,
        "applied": False,
        "owner_question": "leave the cap unchanged or personally authorize exactly one priced path",
        "not_a_resolution": (
            "the owner has not read or adopted this; no path is lawful until that entry exists"
        ),
        "state": {
            "tree_bytes": plan["tree"]["bytes"],
            "tree_files": plan["tree"]["files"],
            "limit_bytes": plan["tree"]["limit_bytes"],
            "headroom_bytes": plan["tree"]["headroom_bytes"],
            "owed_growth_bytes": plan["growth"]["total_bytes"],
            "headroom_after_growth_bytes": guard["headroom_after_growth_bytes"],
            "overflow_bytes": guard["overflow_bytes"],
        },
        "integration_guard": guard,
        "families": families,
        "pricing": pricing,
        "lawful_process_representation_relief": pricing["exact_byte_compression"][
            "separate_process_representation_repair"
        ],
        "candidate_scope_boundary": (
            "floor/robustness/repro-fixture families are priced owner candidates, not "
            "permanently sealed non-candidates; they are scientific/validation evidence, "
            "not mere cache, and pricing neither certifies recompute nor authorizes "
            "removal or external substitution"
        ),
        "byte_governance_controls": {
            "schema": "lacuna-bytecap-governance-controls/1",
            "candidate_overlap_pairs": menu["overlap_pairs"],
            "overlap_rule": "exact shared files/bytes",
            "payload_cascade_rule": "marginal/running union files/bytes; no byte priced twice",
            "owner_review_packet_link": "owner_decision_packets.py marks candidate edits; "
            "neither script adopts, applies or ranks",
            "adopts_or_applies_nothing": True,
        },
        "cross_option_dependency_order": OPTION_DEPENDENCIES["cross_option"],
        "candidate_scope_clarity": {
            "no_candidate_is_frozen_or_sealed": not any(
                c["frozen_intersection"] or c["sealed_intersection"] for c in plan["candidates"]
            ),
            "meaning": (
                "floor-report, robustness-json and repro-fixtures-json are owner-removable "
                "evidence, not permanently sealed non-candidates; consequences mark "
                "recomputable or mixed; chooses nothing"
            ),
        },
        "frozen_scientific_exclusions": {
            "frozen_pin_record": "tests/fixtures/frozen-sha256.json",
            "sealed_study5_prefix": SEALED_PREFIX,
            "priced_candidate_scope": {
                c["id"]: not c["frozen_intersection"] and not c["sealed_intersection"]
                for c in plan["candidates"]
            },
            "candidate_scope_rule": (
                "true: owner-priced, not frozen/sealed at this tree; never permission/apply"
            ),
            "never_candidates": [
                "src/",
                "README.md",
                "MEASUREMENT_CARD.json",
                "paper/",
                "rig/",
                "docs/PRE-REGISTRATION.md and docs/PREREG-*.md",
                "scripts/study5_lib.py and scripts/study5_posthoc3.py",
            ],
        },
    }


def owner_packet_findings(packet):
    """Invariant violations in the owner packet; empty means coherent."""
    bad = []

    def x(condition, code):
        if condition and code not in bad:
            bad.append(code)

    x(packet["schema"] != "lacuna-bytecap-owner-governance/2", "schema")
    x(
        not packet["candidate_scope_clarity"]["no_candidate_is_frozen_or_sealed"],
        "candidate frozen/sealed intersection",
    )
    x(packet["chosen"] is not None or packet["applied"], "packet chosen/applied")
    need = ("consequences", "rollback", "dependency_order", "pricing")
    for name, family in packet["families"].items():
        x(family["chosen"] is not False or family["applied"] is not False, name + " chosen/applied")
        x(any(not family.get(k) for k in need), name + " incomplete")
    state, guard = packet["state"], packet["integration_guard"]
    x(state["headroom_bytes"] != state["limit_bytes"] - state["tree_bytes"], "headroom")
    x(
        state["headroom_after_growth_bytes"]
        != state["headroom_bytes"] - state["owed_growth_bytes"],
        "growth",
    )
    verdicts = {"refused_undeclared_growth", "within_cap_after_growth", "refused_cap_unchanged"}
    x(
        guard["verdict"] not in verdicts
        or "never applies an owner path" not in guard["owner_gate"],
        "integration guard",
    )
    comp = packet["families"]["exact_byte_compression"]
    pre = comp["unmet_preconditions"]
    x(
        comp["apply_machinery_exists"] or not pre,
        "compression preconditions",
    )
    x(comp.get("executable_headroom_relief_bytes") != 0, "compression relief")
    x(
        "not permanently sealed non-candidates" not in packet.get("candidate_scope_boundary", "")
        or "not mere cache" not in packet.get("candidate_scope_boundary", ""),
        "candidate scope",
    )
    need_pre = {
        "preimage_plan",
        "reader_migration",
        "writer_migration",
        "fixedpoint_migration",
        "owner_entry",
        "apply_register_validate",
        "apply_gate",
    }
    x(not isinstance(pre, dict) or any(k not in pre for k in need_pre), "precondition shape")
    gate = pre.get("apply_gate", {}) if isinstance(pre, dict) else {}
    x(
        gate.get("apply_permitted_now") is not False
        or gate.get("owner_entry_necessary_not_sufficient") is not True
        or "forbidden_even_if" not in gate.get("owner_path_apply", ""),
        "compression apply gate",
    )
    comp_pricing = packet["pricing"]["exact_byte_compression"]
    x(comp_pricing.get("bankable_net_bytes_freed_now") != 0, "compression gross banked")
    already = comp_pricing.get("already_compressed_representation_accounting", {})
    x(
        already.get("payload_bytes", 0) - already.get("stored_bytes", 0)
        != already.get("bytes_not_spent", 0)
        or "already inside current tree bytes" not in already.get("byte_rule", ""),
        "compressed representation accounting",
    )
    repair = packet.get("lawful_process_representation_relief", {})
    x(
        repair.get("not_the_owner_compression_choice") is not True
        or repair.get("owner_path_chosen_adopted_or_applied") is not False
        or repair.get("scientific_or_release_rows_touched") != 0,
        "process repair boundary",
    )
    boundary = comp_pricing.get("net_cost_boundary", {})
    x(
        boundary.get("tree_bytes_changed_by_scan_or_packet") != 0
        or boundary.get("tree_files_rewritten_compressed_or_applied_now") != 0
        or boundary.get("tree_bytes_rewritten_compressed_or_applied_now") != 0,
        "compression apply boundary",
    )
    x(
        boundary.get("bankable_net_bytes_freed_now") != 0
        or boundary.get("net_bytes_freed_after_required_costs_bytes") is not None,
        "compression net boundary",
    )
    admission = boundary.get("exact_json_admission_boundary", {})
    x(
        admission.get("invalid_gross_bytes_before_required_costs") != 0
        or admission.get("invalid_bankable_net_bytes_freed_now") != 0
        or admission.get("positive_and_invalid_rows_disjoint") is not True
        or admission.get("exact_json_refusal_is_integrity_defect") is not False
        or admission.get("artifact_form_gate_decides_underlying_integrity") is not True,
        "compression invalid boundary",
    )
    owner_boundary = boundary.get("owner_path_apply_boundary", {})
    x(
        owner_boundary.get("owner_paths_rewritten_compressed_or_applied") != 0
        or owner_boundary.get("owner_paths_rewritten_compressed_or_applied_bytes") != 0,
        "compression owner path apply",
    )
    classes = comp_pricing.get("class_totals")
    x(not isinstance(classes, dict), "compression classes missing")
    x(
        not isinstance(classes, dict)
        or sum(row["gross_bytes"] for row in classes.values())
        != comp_pricing.get("gross_bytes_before_required_costs"),
        "compression classes overlap",
    )
    x(packet["pricing"]["chosen"] is not None, "pricing chooses")
    for row in packet["pricing"]["externalization_and_removal_accounting"]:
        acts = row["actions"]
        x(
            acts["external_substitution_with_expiry"]["net_bytes_freed"]
            >= acts["external_substitution"]["net_bytes_freed"],
            "expiry free",
        )
    for row in packet["pricing"]["cap_move_accounting"]:
        x(row["files_removed"] or row["content_bytes_removed"], "cap content removal")
    x(packet["cross_option_dependency_order"][0] != "compression_first", "compression not first")
    ctl = packet.get("byte_governance_controls", {})
    x(ctl.get("adopts_or_applies_nothing") is not True, "controls adopt")
    payloads = {
        row["id"]: row["payload_bytes"]
        for row in packet["pricing"]["externalization_and_removal_accounting"]
    }
    for pair in ctl.get("candidate_overlap_pairs", []):
        a, b = pair["candidates"]
        files, paid = pair["shared_files"], pair["shared_payload_bytes"]
        x(
            files < 0
            or paid < 0
            or paid > min(payloads.get(a, 0), payloads.get(b, 0))
            or bool(files) != bool(paid),
            "overlap incoherent",
        )
    for row in guard.get("sufficient_without_cap_move", []):
        cascade = row.get("payload_cascade", [])
        x(
            [c["candidate"] for c in cascade] != row["candidates"]
            or sum(c["marginal_payload_bytes"] for c in cascade) != row["payload_bytes"]
            or bool(cascade)
            and cascade[-1]["union_payload_bytes_so_far"] != row["payload_bytes"]
            or bool(cascade)
            and cascade[-1]["union_files_so_far"] != row["files"],
            "cascade incoherent",
        )
    return sorted(bad)


def owner_grant_text(choice, owner="OWNER", terms=()):
    """The only machine grant an apply accepts; prose mentions never count."""
    return (
        f"owner-apply-authorization: {choice} through {SELF} by {owner}; "
        f"terms={','.join(terms) or '-'}"
    )


def owner_apply_grants(root):
    """Active exact machine grants in the decision log; withdrawals are already applied."""
    return egp.owner_apply_grants((root / LOG).read_text())


def owner_authorization(root, choice, terms=()):
    """The decision number of an active exact machine grant for this choice, or None."""
    for number, grant in owner_apply_grants(root).items():
        if grant[0] == choice and grant[1] == SELF and grant[3] == tuple(terms):
            return number
    return None


def audit_movement(root, base):
    """Every cap movement in base..HEAD, each owner-authorized or not. Never authorizes."""
    movements = []

    def blob_text(ref, path):
        try:
            return git(root, "show", f"{ref}:{path}").decode()
        except subprocess.CalledProcessError:
            return None

    old_text = blob_text(base, HYGIENE)
    if old_text is not None:
        hit = LINE.findall(old_text)
        old = int(hit[0].replace("_", "")) if len(hit) == 1 else None
        new = limit(root)
        if old != new:
            movements.append(
                {
                    "kind": "cap_move",
                    "from_bytes": old,
                    "to_bytes": new,
                    "authorizing_decision": owner_authorization(root, str(new)),
                }
            )
    added = git(
        root,
        "diff",
        "--diff-filter=A",
        "--name-only",
        "-z",
        base,
        "HEAD",
        "--",
        "artifacts/evidence-tombstones",
        "artifacts/evidence-refs",
    )
    for raw in sorted(x for x in added.split(b"\0") if x):
        rel = raw.decode()
        p = root / rel
        if not p.is_file():
            continue
        try:
            obj = json.loads(p.read_text())
        except (ValueError, UnicodeDecodeError):
            obj = {}
        dec = obj.get("decision")
        auth = None
        if isinstance(dec, int):
            try:
                body = entry(root, dec)
                if (
                    "owner has not read it" not in body
                    and ("owner decided" in body.lower() or "owner decides" in body.lower())
                    and obj.get("path", "") in body
                    and SELF in body
                ):
                    auth = dec
            except Refused:
                auth = None
        movements.append(
            {
                "kind": "tombstone_or_external_ref",
                "path": rel,
                "payload_path": obj.get("path"),
                "decision_named": dec,
                "authorizing_decision": auth,
            }
        )
    unauthorized = [m for m in movements if not m.get("authorizing_decision")]
    return {
        "schema": "lacuna-tree-cap-movement-audit/1",
        "base": base,
        "movements": movements,
        "unauthorized": unauthorized,
        "verdict": "clean"
        if not movements
        else ("owner_authorized" if not unauthorized else "unauthorized_movement"),
    }


def entry(root, n):
    hit = re.search(rf"(?ms)^\*\*D{n}\. .*?(?=^\*\*D[1-9][0-9]*\. |\Z)", (root / LOG).read_text())
    if not hit:
        raise Refused(f"{LOG} has no entry D{n}")
    return hit.group(0)


def authorize(root, decision, owner, choice, yes, terms=()):
    if decision is None or not owner or not yes:
        raise Refused("apply needs --decision N, --owner NAME and --yes")
    grant = owner_apply_grants(root).get(decision)
    if grant != (choice, SELF, owner, tuple(terms)):
        raise Refused(
            "the decision is not an active exact owner-apply grant for the choice, "
            "script, owner and ordered terms"
        )


def candidate(root, cid):
    found = [c for c in build(root)["candidates"] if c["id"] == cid]
    if not found:
        raise Refused(f"unknown removal candidate {cid}")
    if found[0]["frozen_intersection"] or found[0]["sealed_intersection"]:
        raise Refused(f"{cid} names frozen or sealed files")
    return found[0]


def clean(root):
    if git(root, "status", "--porcelain").strip():
        raise Refused("apply requires a clean work tree")


def apply_payload_action(root, cid, decision, owner, yes, external, locator_template, expiry_when):
    clean(root)
    c = candidate(root, cid)
    action = "external" if external else "remove"
    terms = [locator_template] if external else []
    if expiry_when is not None:
        terms.append(expiry_when)
    authorize(root, decision, owner, f"{action}:{cid}", yes, terms)
    written = []
    try:
        for rel in c["paths"]:
            obj, data, _, _ = one_metadata(
                root, rel, decision, locator_template, expiry_when, external
            )
            target = root / egp.tombstone_name(rel)
            if target.exists():
                raise Refused(f"tombstone target exists: {target.relative_to(root)}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written.append(target)
        for rel in c["paths"]:
            (root / rel).unlink()
    except Exception:
        for target in written:
            target.unlink(missing_ok=True)
        git(root, "restore", "--source=HEAD", "--staged", "--worktree", "--", *c["paths"])
        raise
    return {"files": c["paths"], "tombstones": [str(x.relative_to(root)) for x in written]}


def apply_remove(root, cid, decision, owner, yes):
    return apply_payload_action(root, cid, decision, owner, yes, False, DEFAULT_LOCATOR, None)


def apply_external(root, cid, decision, owner, yes, locator_template, expiry_when):
    return apply_payload_action(
        root, cid, decision, owner, yes, True, locator_template, expiry_when
    )


def limit_edit(text, new):
    hit = LINE.findall(text)
    if len(hit) != 1:
        raise Refused("the limit line is not present exactly once")
    return text.replace(f"MAX_TREE_BYTES = {hit[0]}", f"MAX_TREE_BYTES = {new:_}", 1)


def apply_limit(root, new, decision, owner, yes):
    clean(root)
    authorize(root, decision, owner, str(new), yes)
    old = limit(root)
    if new < sum(r["bytes"] for r in rows(root)):
        raise Refused("the new limit is below the tracked tree")
    (root / HYGIENE).write_text(limit_edit((root / HYGIENE).read_text(), new))
    return old


def rollback_parts(root, cid):
    cdefs = [c for c in CANDIDATES if c[0] == cid]
    if not cdefs:
        raise Refused(f"unknown removal candidate {cid}")
    tracked = sorted(x for x in git(root, "ls-files", "-z").split(b"\0") if x)
    paths = [x.decode() for x in tracked if match(cdefs[0], x.decode())]
    return paths, [egp.tombstone_name(x) for x in paths]


def rollback_command(root, cid):
    paths, stones = rollback_parts(root, cid)
    return (
        "git restore --source=HEAD --staged --worktree -- "
        + shlex.join(paths)
        + " && rm -- "
        + shlex.join(stones)
    )


def rollback_pre(root, cid):
    paths, stones = rollback_parts(root, cid)
    git(root, "restore", "--source=HEAD", "--staged", "--worktree", "--", *paths)
    for x in stones:
        (root / x).unlink(missing_ok=True)


def rehearse(root=ROOT):
    tmp = Path(tempfile.mkdtemp(prefix="tree-size-rehearsal-", dir=root / ".git"))
    try:
        c = tmp / "c"
        subprocess.run(["git", "clone", "-q", "--shared", str(root), str(c)], check=True)
        for rel in (SELF, EVIDENCE):
            (c / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, c / rel)
        locator = "urn:rehearsal:{sha256}"
        expiry = "the rehearsal expiry decision says"
        grants = {
            "remove": owner_grant_text("remove:floor-report", "rehearsal"),
            "external": owner_grant_text("external:floor-report", "rehearsal", (locator, expiry)),
            "limit": owner_grant_text("65000000", "rehearsal"),
        }

        def run(*args):
            subprocess.run(list(args), cwd=c, check=True, stdout=subprocess.DEVNULL)

        def commit(msg):
            run(
                "git",
                "-c",
                "user.name=r",
                "-c",
                "user.email=r@x.invalid",
                "commit",
                "-q",
                "-m",
                msg,
            )

        def grant(kind):
            # One placeholder number carries one active grant: each stage's entry is
            # written before that stage, and the later entry replaces the earlier grant.
            with (c / LOG).open("a") as f:
                f.write(f"\n**D{PREVIEW_DECISION}. Rehearsal only.**\n{grants[kind]}\n")
            run("git", "add", LOG)
            commit("rehearsal authorization: " + kind)

        run("git", "add", SELF, EVIDENCE)
        commit("rehearsal package")
        steps = []
        payload = "artifacts/floor/report.json"
        for kind in ("remove", "external"):
            grant(kind)
            before = (c / payload).read_bytes()
            for post in (False, True):
                if kind == "remove":
                    apply_remove(c, "floor-report", PREVIEW_DECISION, "rehearsal", True)
                else:
                    apply_external(
                        c, "floor-report", PREVIEW_DECISION, "rehearsal", True, locator, expiry
                    )
                stone = c / egp.tombstone_name(payload)
                assert not (c / payload).exists() and stone.exists()
                stone_rel = str(stone.relative_to(c))
                stone_obj = json.loads(stone.read_text())
                assert not egp.tombstone_findings(stone_obj, stone_rel, c)
                if post:
                    run("git", "add", "-A")
                    commit("rehearse " + kind)
                    objects, problems = egp.metadata_objects(c)
                    problems += egp.deletion_findings(c, objects)[0]
                    assert not problems, problems
                    run("git", "revert", "--no-edit", "HEAD")
                else:
                    rollback_pre(c, "floor-report")
                assert (c / payload).read_bytes() == before and not stone.exists()
                steps.append(
                    f"{kind} {'post-commit revert' if post else 'pre-commit restore'} held"
                )
        grant("limit")
        before = (c / HYGIENE).read_bytes()
        for post in (False, True):
            apply_limit(c, 65_000_000, PREVIEW_DECISION, "rehearsal", True)
            assert (c / HYGIENE).read_bytes() != before
            if post:
                run("git", "add", HYGIENE)
                commit("rehearse limit")
                run("git", "revert", "--no-edit", "HEAD")
            else:
                run("git", "restore", "--source=HEAD", "--staged", "--worktree", "--", HYGIENE)
            assert (c / HYGIENE).read_bytes() == before
            steps.append(f"limit {'post-commit revert' if post else 'pre-commit restore'} held")
        return {
            "ok": True,
            "representative": ["remove:floor-report", "external+expiry:floor-report", "65000000"],
            "steps": steps,
            "clone": "removed",
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def self_test():
    assert limit_edit("x\nMAX_TREE_BYTES = 64_000_000\ny\n", 65_000_000) == (
        "x\nMAX_TREE_BYTES = 65_000_000\ny\n"
    )
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / LOG).parent.mkdir()
        grant = owner_grant_text("x", "owner")
        (root / LOG).write_text("**D1. x.** the owner has not read it.\n" + grant + "\n")
        try:
            authorize(root, 1, "owner", "x", True)
        except Refused:
            pass
        else:
            raise AssertionError("an owner-unread entry authorized apply")
        (root / LOG).write_text("**D1. x.**\n" + grant + "\n")
        authorize(root, 1, "owner", "x", True)
        with (root / LOG).open("a") as f:
            f.write("\n**D2. x.**\nowner-apply-withdrawal: D1\n")
        try:
            authorize(root, 1, "owner", "x", True)
        except Refused:
            pass
        else:
            raise AssertionError("a withdrawn grant authorized apply")
    payload = b"x"
    noexp = external_obj("a", payload, "urn:x", 999, None)
    exp = external_obj("a", payload, "urn:x", 999, "later")
    sizes = [
        len(egp.canonical(tombstone_obj("a", payload, 999, x)).encode()) for x in (None, noexp, exp)
    ]
    assert sizes[0] < sizes[1] < sizes[2]
    return [
        "limit edit is exact",
        "an owner-unread entry is refused",
        "an exact grant applies and a withdrawal revokes it",
        "expiry and external metadata costs are positive and ordered",
    ]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", action="store_true")
    p.add_argument("--candidate")
    p.add_argument("--pending", action="append", default=[])
    p.add_argument("--essential", action="append", default=[])
    p.add_argument("--limit", type=int, action="append", default=[])
    p.add_argument("--locator-template", default=DEFAULT_LOCATOR)
    p.add_argument("--expiry-when")
    p.add_argument("--rollback-command")
    for flag in (
        "self-test",
        "rehearse",
        "integration-check",
        "owner-packet",
        "compression-packet",
        "process-repair-plan",
        "process-repair-write",
        "process-repair-check",
    ):
        p.add_argument("--" + flag, action="store_true")
    p.add_argument("--audit-movement", metavar="BASE")
    p.add_argument("--apply-remove")
    p.add_argument("--apply-external")
    p.add_argument("--apply-limit", type=int)
    p.add_argument("--decision", type=int)
    p.add_argument("--owner")
    p.add_argument("--yes", action="store_true")
    a = p.parse_args(argv)
    try:
        if a.self_test:
            print("\n".join("control held: " + x for x in self_test()))
        elif a.integration_check:
            report = integration_report(ROOT, a.pending, a.limit, a.essential)
            print(json.dumps(report, indent=1, sort_keys=True))
            if report["verdict"] == "within_cap_after_growth":
                return 0
            return 4 if report["verdict"] == "refused_undeclared_growth" else 3
        elif a.owner_packet:
            packet = owner_packet(ROOT)
            bad = owner_packet_findings(packet)
            if bad:
                raise Refused("owner packet invariant failed: " + ", ".join(bad))
            print(json.dumps(packet, indent=1, sort_keys=True))
        elif a.compression_packet:
            print(json.dumps(compression_packet(ROOT), indent=1, sort_keys=True))
        elif a.process_repair_plan:
            rows_out, batch, pre = process_repair_batch(ROOT)
            print(
                json.dumps(
                    {"batch": batch, "rows": rows_out, "preconditions": pre},
                    indent=1,
                    sort_keys=True,
                )
            )
        elif a.process_repair_write:
            print(json.dumps(write_process_repair(ROOT, a.decision), indent=1, sort_keys=True))
        elif a.process_repair_check:
            state = process_repair_state(ROOT)
            print(json.dumps(state, indent=1, sort_keys=True))
            return 1 if state["findings"] else 0
        elif a.audit_movement:
            report = audit_movement(ROOT, a.audit_movement)
            print(json.dumps(report, indent=1, sort_keys=True))
            return 2 if report["unauthorized"] else 0
        elif a.rehearse:
            print(json.dumps(rehearse(ROOT), indent=1, sort_keys=True))
        elif a.rollback_command:
            print(rollback_command(ROOT, a.rollback_command))
        elif a.apply_remove:
            plan = apply_remove(ROOT, a.apply_remove, a.decision, a.owner, a.yes)
            print(f"removed {len(plan['files'])} files with tombstones; inspect, test and commit")
        elif a.apply_external:
            plan = apply_external(
                ROOT,
                a.apply_external,
                a.decision,
                a.owner,
                a.yes,
                a.locator_template,
                a.expiry_when,
            )
            print(f"substituted {len(plan['files'])} files externally; inspect, test and commit")
        elif a.apply_limit is not None:
            old = apply_limit(ROOT, a.apply_limit, a.decision, a.owner, a.yes)
            print(f"MAX_TREE_BYTES {old} -> {a.apply_limit}; inspect, test and commit")
        else:
            plan = build(
                ROOT, a.pending, a.limit, a.locator_template, a.expiry_when or PREVIEW_EXPIRY
            )
            if not a.candidate:
                plan["owner_menu"] = subset_menu(ROOT, plan)
            if a.candidate:
                found = [c for c in plan["candidates"] if c["id"] == a.candidate]
                if not found:
                    raise Refused(f"unknown candidate {a.candidate}")
                print(json.dumps(found[0], indent=1, sort_keys=True))
            elif a.json:
                print(json.dumps(plan, indent=1, sort_keys=True))
            else:
                print(text(plan))
        return 0
    except (Refused, subprocess.CalledProcessError, OSError, ValueError) as e:
        print(f"tree-size-owner-execution: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
