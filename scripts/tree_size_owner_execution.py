#!/usr/bin/env python3
"""Executable owner package for the tracked-tree byte limit (D286). Nothing is chosen.
This sharpens the tree-size owner execution rehearsal without moving the cap.

Committed carry evidence is detected by exact path, bytes and SHA-256 and is not priced
again. Removal and external substitution write the tombstones D279 requires, so metadata
cost is priced with payload bytes. Apply needs a clean tree, `--decision N --owner NAME
--yes`, and an owner-decided entry naming the exact choice, script, owner and external
terms. `--rehearse` exercises removal, external substitution with expiry and a cap edit
through apply, pre-commit restore, post-commit revert and byte comparison in a removed
clone. No network.

The final owner menu (D308) prices every non-dominated candidate subset exactly on union
paths and names the smallest sufficient cap move; `--integration-check` is the machine
gate integration runs on a candidate tree (exit 3 refuses growth that does not fit while
the cap is unchanged), and `--audit-movement BASE` names every cap move, tombstone or
external reference in BASE..HEAD that no owner-decided entry authorizes (exit 2).
`--compression-packet` (D319) adds disjoint exact-byte JSON/JSONL compression rows beside
the removal, external-substitution and cap accounting. Compression is representation
only: every row must round-trip to the same input bytes, frozen/sealed Study 5 evidence is
excluded, and registration cost is explicit rather than hidden. `--compression-reader-audit`
(D335) conservatively names plain, byte-sensitive or unclassified executable references;
`--compression-preconditions` fails closed unless the exact selection token, reader-audit
digest, aftercare terms, owner, clean tree and exclusions all line up; `--apply-compression`
is the only compression writer and `--rehearse-compression` exercises its byte-exact inverse
in a removed clone. The reporting paths apply nothing, no owner option is chosen here, and
no compression has been applied to this tree by this lane.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SELF = "scripts/tree_size_owner_execution.py"
LOG = "docs/DECISIONS.md"
HYGIENE = "scripts/hygiene.py"
EVIDENCE = "tests/fixtures/repro/tree_size_owner_evidence.json"
LINE = re.compile(r"(?m)^MAX_TREE_BYTES = ([0-9_]+)$")
CANDIDATES = [
    ("episodes-jsonl", "artifacts/episodes/", ".jsonl", "episode payloads leave the slim tree"),
    ("episodes-all", "artifacts/episodes/", "", "all episode evidence; overlaps episodes-jsonl"),
    ("floor-report", "", "artifacts/floor/report.json", "the floor report is rebuilt or external"),
    (
        "robustness-json",
        "artifacts/robustness/",
        ".json",
        "robustness records are rebuilt or external",
    ),
    (
        "repro-fixtures-json",
        "tests/fixtures/repro/",
        ".json",
        "fixture checks are rebuilt, changed or external",
    ),
]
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
COMPRESSION_NEVER = ("artifacts/study5/",)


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
        "payload_preserved": "byte_for_byte",
        "round_trip": True,
    }


def compression_scan(root: Path = ROOT) -> dict:
    """All disjoint positive exact-byte compression opportunities in tracked evidence.

    Frozen and sealed Study 5 paths are never candidates. Already compressed files are
    counted, not compressed again. Rows are disjoint, so their byte totals add exactly;
    nothing is written and no scientific evidence is deleted.
    """
    fz = frozen(root)
    rows_out, invalid, already, excluded, not_positive = [], [], 0, 0, 0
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
            compressed_rows = egp.compressed_envelopes_in_text(data.decode("utf-8"))
        except UnicodeDecodeError:
            compressed_rows = []
        if compressed_rows:
            already += 1
            continue
        considered += 1
        try:
            out = compression_file_row(root, rel)
        except egp.PolicyError as e:
            invalid.append({"path": rel, "reason": str(e)})
            continue
        if out["net_bytes_freed_before_registration"] > 0:
            rows_out.append(out)
        else:
            not_positive += 1
    stored = sum(x["plain_bytes"] for x in rows_out)
    packed = sum(x["compressed_envelope_bytes"] for x in rows_out)
    return {
        "schema": "lacuna-exact-byte-compression-scan/1",
        "files_scanned": considered,
        "positive_files": len(rows_out),
        "not_positive_files": not_positive,
        "already_compressed_files": already,
        "frozen_or_sealed_files_excluded": excluded,
        "invalid_files": invalid,
        "rows": rows_out,
        "plain_bytes": stored,
        "compressed_envelope_bytes": packed,
        "net_bytes_freed_before_registration": stored - packed,
        "rows_are_disjoint": True,
        "payload_preservation": "every row round-trips to the exact input bytes",
    }


def compression_packet(root: Path = ROOT) -> dict:
    """The owner's exact byte-cap compression/externalization packet. Nothing is chosen."""
    plan = build(root)
    scan = compression_scan(root)
    freed = scan["net_bytes_freed_before_registration"]
    head = plan["tree"]["headroom_bytes"]
    growth = plan["growth"]["total_bytes"]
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
        "schema": "lacuna-bytecap-compression-owner-packet/1",
        "decision": "D319",
        "chosen": None,
        "tree": plan["tree"],
        "owed_growth": plan["growth"],
        "exact_byte_compression": scan
        | {
            "metadata_bytes_added": 0,
            "content_bytes_removed": 0,
            "headroom_after_compression_bytes": head + freed,
            "headroom_after_compression_and_owed_growth_bytes": head + freed - growth,
            "registration_cost_bytes": None,
            "registration_cost_rule": (
                "variable decision/registration prose is outside the byte arithmetic, as it "
                "is for the removal and cap previews; a real compression migration is green "
                "only after its exact post-write chain is registered"
            ),
        },
        "externalization_and_removal_accounting": candidates,
        "cap_move_accounting": plan["limit_options"],
        "owner_options": [
            {"name": "leave", "chosen": False, "tree_bytes_changed": 0},
            {
                "name": "compress_all_positive_exact_byte_rows",
                "chosen": False,
                "tree_bytes_freed_before_registration": freed,
                "scientific_evidence_deleted": False,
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
            "compression is not safe to apply until readers and generated fixedpoints are audited",
            "an external reference is an index only and never counts as in-tree evidence",
            "frozen and sealed Study 5 evidence is excluded from compression candidates",
            "no scientific evidence is deleted by compression; removal remains a separate "
            "owner choice",
        ],
    }


# ---------------------------------------------------------------------------
# exact-byte compression apply machinery: gates first, representation only
# ---------------------------------------------------------------------------

COMPRESSION_INFRASTRUCTURE = {
    "scripts/evidence_growth_policy.py",
    "scripts/hygiene.py",
    SELF,
}
COMPRESSION_TOKEN_RE = re.compile(r"(?:artifacts|tests/fixtures)/[^\s\"'`\\]+")
COMPRESSION_AWARE_WORDS = (
    "decode_compressed",
    "load_compressed_json",
    "load_record_text",
    "exact_bytes_surface",
    "compressed_envelopes_in_text",
)
COMPRESSION_BYTE_WORDS = ("json.loads", "json.load", "read_bytes", "sha256", "hashlib")
COMPRESSION_AFTERCARE = (
    "post-write registration",
    "fixedpoint regeneration",
    "exact-commit validation",
)


def compression_rows_selected(root: Path, paths: list[str], all_positive=False) -> list[dict]:
    """Current positive rows for an exact path selection; every unsafe row refuses."""
    if all_positive:
        if paths:
            raise Refused("all-positive compression cannot also name paths")
        return compression_scan(root)["rows"]
    if not paths:
        raise Refused("no compression paths are selected")
    if len(set(paths)) != len(paths):
        raise Refused("compression selection repeats a path")
    fz = frozen(root)
    tracked = {r["path"] for r in rows(root)}
    out = []
    for rel in sorted(paths):
        if rel not in tracked:
            raise Refused(f"{rel}: not a tracked file")
        if rel in fz or rel.startswith(COMPRESSION_NEVER):
            raise Refused(f"{rel}: frozen or sealed evidence is never compressed here")
        if not egp.evidence_path(rel) or Path(rel).suffix not in COMPRESSION_SCHEMAS:
            raise Refused(f"{rel}: not exact-byte compressible JSON/JSONL evidence")
        data = (root / rel).read_bytes()
        try:
            if egp.compressed_envelopes_in_text(data.decode("utf-8")):
                raise Refused(f"{rel}: already compressed")
        except UnicodeDecodeError as e:
            raise Refused(f"{rel}: not UTF-8") from e
        try:
            row = compression_file_row(root, rel)
        except egp.PolicyError as e:
            raise Refused(f"{rel}: exact-byte compression refuses the payload: {e}") from e
        if row["net_bytes_freed_before_registration"] <= 0:
            raise Refused(f"{rel}: compression is not byte-positive")
        out.append(row)
    return out


def compression_selection_material(rows: list[dict]) -> list[dict]:
    keys = (
        "path",
        "schema",
        "plain_bytes",
        "compressed_envelope_bytes",
        "payload_sha256",
        "envelope_sha256",
    )
    return sorted(({k: row[k] for k in keys} for row in rows), key=lambda x: x["path"])


def compression_selection_token(rows: list[dict]) -> str:
    material = compression_selection_material(rows)
    return "compression-selection:" + hashlib.sha256(egp.canonical(material).encode()).hexdigest()


def compression_surface(path: str) -> str:
    if path in COMPRESSION_INFRASTRUCTURE:
        return "compression_infrastructure"
    if path == "Makefile" or path.startswith(("scripts/", "src/", "tests/", ".github/")):
        return "executable"
    if path.endswith((".md", ".tex", ".txt")):
        return "documentation"
    return "other"


def compression_reference_kind(token: str, rel: str) -> str | None:
    token = token.rstrip(".,);:]")
    if token.rstrip("/") in {"artifacts", "tests/fixtures"}:
        return None
    if token == rel:
        return "exact"
    stem = token.split("{", 1)[0].split("$", 1)[0]
    if stem != token or token.endswith("/"):
        stem = stem.rstrip(".,);:]")
        if len(stem) >= len("artifacts/x/") and rel.startswith(stem):
            return "dynamic-prefix"
    parent = str(Path(rel).parent)
    base = token.rstrip("/")
    if len(base) >= len("artifacts/x") and (parent == base or parent.startswith(base + "/")):
        return "directory"
    return None


def compression_reference_class(context: str) -> str:
    aware = any(word in context for word in COMPRESSION_AWARE_WORDS)
    byte_sensitive = any(word in context for word in COMPRESSION_BYTE_WORDS) or (
        "read_text" in context and not aware
    )
    if aware and not byte_sensitive:
        return "compression_aware_reader"
    if byte_sensitive:
        return "plain_or_byte_sensitive_reader"
    return "unclassified_reference"


def python_docstring_lines(text: str) -> set[int]:
    """Line numbers inside Python docstrings; parse failure means no exemption."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return set()
    lines = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        if not node.body or not isinstance(node.body[0], ast.Expr):
            continue
        value = node.body[0].value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            end = getattr(value, "end_lineno", value.lineno)
            lines.update(range(value.lineno, end + 1))
    return lines


def compression_path_trie(paths: list[str]) -> dict:
    """A tiny prefix index: each node carries every selected path at or below it."""
    root: dict = {"#": []}
    for rel in paths:
        node = root
        node["#"].append(rel)
        for char in rel:
            node = node.setdefault(char, {"#": []})
            node["#"].append(rel)
    return root


def compression_trie_lookup(trie: dict, token: str) -> list[str]:
    node = trie
    for char in token:
        if char not in node:
            return []
        node = node[char]
    return node["#"]


def compression_reader_audit(root: Path, rows: list[dict]) -> dict:
    """A conservative static reader audit for exactly these compression rows.

    This is not a proof that no dynamic reader exists. It is a machine-readable audit of
    exact and recognizable prefix references in tracked executable surfaces. A plain,
    byte-sensitive, mixed or unclassified executable reference blocks the gate; audit
    infrastructure and documentation are named rather than silently ignored.
    """
    selected = [row["path"] for row in rows]
    chosen = set(selected)
    hits = []
    seen_hits = set()
    scanned = 0
    trie = compression_path_trie(selected)
    consumers = [
        item["path"]
        for item in rows_of_interest(root)
        if item["path"] not in chosen and compression_scannable_consumer(item["path"])
    ]
    executable_consumers = sorted(
        x
        for x in consumers
        if compression_surface(x) in {"executable", "compression_infrastructure"}
    )
    executable_consumer_sha256 = hashlib.sha256(
        egp.canonical(executable_consumers).encode()
    ).hexdigest()
    for consumer in consumers:
        try:
            text = (root / consumer).read_text()
            lines = text.splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        docstring_lines = python_docstring_lines(text) if consumer.endswith(".py") else set()
        for number, line in enumerate(lines, 1):
            tokens = COMPRESSION_TOKEN_RE.findall(line)
            if not tokens:
                continue
            for token in tokens:
                clean_token = token.rstrip(".,);:]<>")
                lookup_token = clean_token.split("{", 1)[0].split("$", 1)[0]
                for rel in compression_trie_lookup(trie, lookup_token):
                    kind = compression_reference_kind(clean_token, rel)
                    if kind is None:
                        continue
                    key = (rel, consumer, number, clean_token, kind)
                    if key in seen_hits:
                        continue
                    seen_hits.add(key)
                    context = "\n".join(lines[max(0, number - 3) : number + 2])
                    surface = compression_surface(consumer)
                    if number in docstring_lines or line.lstrip().startswith("#"):
                        surface = "documentation"
                    hits.append(
                        {
                            "path": rel,
                            "consumer": consumer,
                            "line": number,
                            "token": clean_token,
                            "reference": kind,
                            "surface": surface,
                            "classification": compression_infrastructure_class(consumer)
                            if surface == "compression_infrastructure"
                            else compression_reference_class(context),
                        }
                    )
    hits.sort(key=lambda x: (x["path"], x["consumer"], x["line"], x["token"]))
    blocking = [
        x
        for x in hits
        if x["surface"] == "executable" and x["classification"] != "compression_aware_reader"
    ]
    executable_hits = [x for x in hits if x["surface"] == "executable"]
    digest_material = {
        "schema": "lacuna-bytecap-compression-reader-audit/1",
        "rows": compression_selection_material(rows),
        "executable_hits": executable_hits,
        "blocking_executable_references": blocking,
        "executable_consumer_files": len(executable_consumers),
        "executable_consumer_sha256": executable_consumer_sha256,
        "static_limit": (
            "string concatenation, generated paths, external readers and runtime behavior are "
            "outside this static audit; the owner decision must name this audit digest and the "
            "aftercare terms rather than treating the scan as a proof"
        ),
    }
    digest = hashlib.sha256(egp.canonical(digest_material).encode()).hexdigest()
    return digest_material | {
        "hits": hits,
        "documentation_reference_count": sum(x["surface"] == "documentation" for x in hits),
        "scanned_consumer_files": scanned,
        "audit_sha256": digest,
        "selected_files": len(selected),
        "references": len(hits),
        "blocking_reference_count": len(blocking),
        "paths_without_static_reference": sorted(set(selected) - {x["path"] for x in hits}),
        "verdict": "ready" if not blocking else "blocked",
    }


def rows_of_interest(root: Path) -> list[dict]:
    return rows(root)


def compression_scannable_consumer(path: str) -> bool:
    return path == "Makefile" or path.endswith(
        (".py", ".sh", ".yml", ".yaml", ".md", ".tex", ".txt")
    )


def compression_infrastructure_class(consumer: str) -> str:
    return "compression_infrastructure"


def compression_preconditions(
    root: Path, rows: list[dict], decision: int | None, owner: str | None, yes: bool
) -> dict:
    """Fail-closed owner gates for compression apply. No gate chooses or applies anything."""
    token = compression_selection_token(rows)
    audit = compression_reader_audit(root, rows)
    gates = []

    def gate(name, ok, detail):
        gates.append({"gate": name, "ok": bool(ok), "detail": detail})
        return ok

    current = True
    for row in rows:
        try:
            data = (root / row["path"]).read_bytes()
            current_row = compression_file_row(root, row["path"])
        except (OSError, Refused, egp.PolicyError):
            current = False
            continue
        current &= sha256(data) == row["payload_sha256"] and current_row == row
    gate(
        "selection_current_positive_and_round_tripping",
        current
        and bool(rows)
        and all(
            row["net_bytes_freed_before_registration"] > 0 and row["round_trip"] for row in rows
        ),
        "selected rows are tracked, byte-positive and hash-current",
    )
    fz = frozen(root)
    gate(
        "frozen_and_sealed_excluded",
        not any(row["path"] in fz or row["path"].startswith(COMPRESSION_NEVER) for row in rows),
        "no selected path is frozen-pinned or under artifacts/study5/",
    )
    gate(
        "reader_audit_ready",
        audit["verdict"] == "ready",
        f"audit {audit['audit_sha256']} has {audit['blocking_reference_count']} blocking "
        "executable references",
    )
    gate(
        "not_already_registered_as_post_write_compaction",
        not any(row["path"] in egp.POST_WRITE_COMPACTIONS for row in rows),
        "no selected path is already registered",
    )
    owner_ok = False
    owner_detail = "no owner-decided entry authorizes this exact selection and audit"
    try:
        authorize(
            root,
            decision,
            owner,
            token,
            yes,
            [audit["audit_sha256"], *COMPRESSION_AFTERCARE],
        )
        owner_ok = True
        owner_detail = "owner-decided entry names selection, audit digest and aftercare"
    except Refused as e:
        owner_detail = str(e)
    gate("owner_decision_exact_selection_audit_and_aftercare", owner_ok, owner_detail)
    try:
        clean(root)
        clean_ok, clean_detail = True, "work tree is clean"
    except Refused as e:
        clean_ok, clean_detail = False, str(e)
    gate("clean_work_tree", clean_ok, clean_detail)
    return {
        "schema": "lacuna-bytecap-compression-preconditions/1",
        "selection_token": token,
        "reader_audit_sha256": audit["audit_sha256"],
        "reader_audit": audit,
        "gates": gates,
        "ready": all(x["ok"] for x in gates),
        "chosen": None,
        "aftercare_required_after_apply": [
            "register every exact post-write compression chain in POST_WRITE_COMPACTIONS",
            "regenerate generated fixedpoints that compare or embed bytes",
            "run broad validation at the exact commit before calling the migration green",
        ],
    }


def compression_rollback_command(paths: list[str]) -> str:
    return "git restore --source=HEAD --staged --worktree -- " + shlex.join(sorted(paths))


def apply_compression(
    root: Path,
    paths: list[str],
    decision: int | None,
    owner: str | None,
    yes: bool,
    all_positive=False,
) -> dict:
    """Apply exact-byte compression after every owner precondition, atomically per file.

    The apply remains reversible because the tree is clean at entry: pre-commit rollback is
    an exact git restore, and a post-commit inverse is a revert of the registration and
    migration commits in reverse order. This function is never called by reporting paths.
    """
    selected = compression_rows_selected(root, paths, all_positive)
    pre = compression_preconditions(root, selected, decision, owner, yes)
    if not pre["ready"]:
        failed = ", ".join(x["gate"] for x in pre["gates"] if not x["ok"])
        raise Refused("compression preconditions failed: " + failed)
    originals = {}
    temporary = []
    written = []
    try:
        for row in selected:
            rel = row["path"]
            path = root / rel
            data = path.read_bytes()
            if sha256(data) != row["payload_sha256"]:
                raise Refused(f"{rel}: bytes moved after the owner-gated selection")
            packed = egp.dumps_compressed_exact(data, row["schema"], rel).encode()
            if sha256(packed) != row["envelope_sha256"]:
                raise Refused(f"{rel}: compression envelope moved after selection")
            tmp = path.with_name("." + path.name + ".compression-tmp")
            tmp.write_bytes(packed)
            temporary.append(tmp)
            os.replace(tmp, path)
            temporary.pop()
            originals[rel] = data
            written.append(rel)
    except Exception:
        for rel, data in originals.items():
            (root / rel).write_bytes(data)
        for tmp in temporary:
            tmp.unlink(missing_ok=True)
        raise
    return {
        "schema": "lacuna-bytecap-compression-apply/1",
        "selection_token": pre["selection_token"],
        "files": written,
        "payload_bytes": sum(x["plain_bytes"] for x in selected),
        "envelope_bytes": sum(x["compressed_envelope_bytes"] for x in selected),
        "net_bytes_freed_before_registration": sum(
            x["net_bytes_freed_before_registration"] for x in selected
        ),
        "payload_preservation": "byte_for_byte",
        "pre_commit_rollback": compression_rollback_command(written),
        "post_commit_rollback": (
            "before registration, revert the compression migration commit; after registration, "
            "revert the registration commit first and then the migration commit, because removing "
            "only the migration leaves registration pointing at absent provenance"
        ),
        "aftercare_required": pre["aftercare_required_after_apply"],
    }


def rehearse_compression(root=ROOT):
    """Exercise compression apply, registration and both inverse paths in a removed clone."""
    tmp = Path(tempfile.mkdtemp(prefix="compression-rehearsal-", dir=root / ".git"))
    try:
        c = tmp / "c"
        subprocess.run(["git", "clone", "-q", "--shared", str(root), str(c)], check=True)
        for rel in (SELF, "scripts/evidence_growth_policy.py"):
            (c / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, c / rel)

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

        rel = "artifacts/rehearsal-" + "compression.json"
        raw = (
            json.dumps({"padding": "x" * 4000, "rows": list(range(80))}, indent=1) + "\n"
        ).encode()
        (c / rel).write_bytes(raw)
        run("git", "add", SELF, "scripts/evidence_growth_policy.py", rel)
        commit("compression rehearsal fixture")
        selected = compression_rows_selected(c, [rel])
        audit = compression_reader_audit(c, selected)
        token = compression_selection_token(selected)
        with (c / LOG).open("a") as f:
            f.write(
                "\n**D999. Compression rehearsal only.** The owner decided "
                f"{token} through {SELF}; owner rehearsal; reader audit "
                f"{audit['audit_sha256']}; post-write registration; fixedpoint "
                "regeneration; exact-commit validation.\n"
            )
        run("git", "add", LOG)
        commit("compression rehearsal authorization")
        before = (c / rel).read_bytes()
        pre = compression_preconditions(c, selected, 999, "rehearsal", True)
        assert pre["ready"], pre
        steps = []
        for post in (False, True):
            result = apply_compression(c, [rel], 999, "rehearsal", True)
            packed = (c / rel).read_bytes()
            assert len(packed) < len(before)
            assert egp.decode_compressed(packed.decode(), rel) == before
            if not post:
                run(
                    "git",
                    "restore",
                    "--source=HEAD",
                    "--staged",
                    "--worktree",
                    "--",
                    rel,
                )
                assert (c / rel).read_bytes() == before
                steps.append("pre-commit git restore held byte for byte")
                continue
            assert result["files"] == [rel]
            run("git", "add", rel)
            commit("rehearse exact-byte compression")
            migration = git(c, "rev-parse", "HEAD").decode().strip()
            spec = {
                rel: {
                    "writer": "rehearsal-writer",
                    "compaction_decision": "D999",
                    "commit": migration,
                    "kind": "exact_byte_compression",
                }
            }
            provenance, problems = egp.representation_provenance(c, spec)
            assert not problems, problems
            assert provenance[0]["byte_provenance"] == (
                "exact_byte_compression_after_write_not_writer_bytes"
            )
            policy = c / "scripts/evidence_growth_policy.py"
            text = policy.read_text()
            marker = "POST_WRITE_COMPACTIONS = {\n"
            insertion = (
                f"    {json.dumps(rel)}: {{\n"
                '        "writer": "rehearsal-writer",\n'
                '        "compaction_decision": "D999",\n'
                f'        "commit": "{migration}",\n'
                '        "kind": "exact_byte_compression",\n'
                "    },\n"
            )
            assert marker in text and insertion not in text
            policy.write_text(text.replace(marker, marker + insertion, 1))
            run("git", "add", "scripts/evidence_growth_policy.py")
            commit("register rehearsed exact-byte compression")
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import sys; sys.path.insert(0, 'scripts'); "
                    "import evidence_growth_policy as e; "
                    "rows, found = e.representation_provenance(); "
                    "assert not found, found; "
                    "row = next(x for x in rows if "
                    "x['path'].endswith('rehearsal-compression.json')); "
                    "assert row['byte_provenance'] == "
                    "'exact_byte_compression_after_write_not_writer_bytes'",
                ],
                cwd=c,
                check=True,
                stdout=subprocess.DEVNULL,
            )
            steps.append("post-write registration made the exact chain readable")
            run("git", "revert", "--no-edit", "HEAD")
            run("git", "revert", "--no-edit", migration)
            assert (c / rel).read_bytes() == before
            steps.append("post-commit registration/migration reverts held byte for byte")
        return {
            "ok": True,
            "representative": [rel],
            "selection_token": token,
            "reader_audit_sha256": audit["audit_sha256"],
            "steps": steps + ["exact post-write provenance shape verified in the clone"],
            "clone": "removed",
            "applied_to_the_real_tree": False,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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


def build(
    root=ROOT, pending=(), extra=(), locator_template=DEFAULT_LOCATOR, expiry_when=PREVIEW_EXPIRY
):
    rs = rows(root)
    total = sum(r["bytes"] for r in rs)
    lim = limit(root)
    ev = json.loads((root / EVIDENCE).read_text())
    pins, pend = [], 0
    for name in pending:
        p = Path(name)
        if not p.exists():
            raise Refused(f"pending input does not exist: {name}")
        fs = sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]
        pins.append({"input": name, "files": len(fs), "bytes": sum(x.stat().st_size for x in fs)})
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
    overlaps = []
    for i, a in enumerate(parts):
        for b in parts[i + 1 :]:
            both = sorted(set(a["paths"]) & set(b["paths"]))
            if both:
                overlaps.append(
                    {"a": a["id"], "b": b["id"], "files": len(both), "rule": "alternatives"}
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
    """Every owner action that makes the owed growth fit, priced exactly on union paths.

    Candidates are alternatives where they overlap; a subset containing a candidate whose
    paths are wholly inside another member's is dominated and dropped. Byte arithmetic is
    exact for the preview assumptions (decision width, locator template, expiry text).
    Nothing is chosen: the menu is the owner's, `chosen` stays null.
    """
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
        "growth_bytes": growth,
        "headroom_bytes": head,
        "overflow_bytes": max(0, growth - head),
    }


OWNER_GATE = (
    "integration may execute growth that does not fit only after a compliant owner "
    "tree-cap/removal/expiry/external-substitution path through "
    "scripts/tree_size_owner_execution.py makes the bytes fit; the cap is never moved, "
    "removed or externally substituted without an owner-decided entry"
)


def integration_report(root=ROOT, pending=(), extra=()):
    """The machine gate integration runs on a candidate tree before accepting growth."""
    plan = build(root, pending, extra)
    menu = subset_menu(root, plan)
    head_after = plan["growth"]["headroom_after_it_bytes"]
    verdict = "within_cap_after_growth" if head_after >= 0 else "refused_cap_unchanged"
    return {
        "schema": "lacuna-tree-cap-integration-check/1",
        "chosen": None,
        "verdict": verdict,
        "tree_bytes": plan["tree"]["bytes"],
        "limit_bytes": plan["tree"]["limit_bytes"],
        "headroom_bytes": plan["tree"]["headroom_bytes"],
        "owed_growth_bytes": plan["growth"]["total_bytes"],
        "headroom_after_growth_bytes": head_after,
        "overflow_bytes": max(0, -head_after),
        "sufficient_without_cap_move": menu["sufficient_without_cap_move"],
        "sufficient_subset_count": menu["sufficient_subset_count"],
        "smallest_sufficient_cap_move_bytes": menu["smallest_sufficient_cap_move_bytes"],
        "owner_gate": OWNER_GATE,
        "machine_rule": (
            "exit 0 accepts growth; exit 3 refuses it while the cap is unchanged and no "
            "owner-decided path is applied; integration never applies one itself"
        ),
    }


def owner_authorization(root, choice, terms=()):
    """The decision number of an owner-decided entry naming the exact choice, or None."""
    for hit in re.finditer(
        r"(?ms)^\*\*D([1-9][0-9]*)\. .*?(?=^\*\*D[1-9][0-9]*\. |\Z)", (root / LOG).read_text()
    ):
        body = hit.group(0)
        if "owner has not read it" in body:
            continue
        low = body.lower()
        if "owner decided" not in low and "owner decides" not in low:
            continue
        if all(x in body for x in [choice, SELF, *terms]):
            return int(hit.group(1))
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
    body = entry(root, decision)
    if "owner has not read it" in body:
        raise Refused("the entry says the owner has not read it")
    if "owner decided" not in body.lower() and "owner decides" not in body.lower():
        raise Refused("the entry does not say the owner decided")
    if any(x not in body for x in [choice, SELF, owner, *terms]):
        raise Refused("the entry does not name the choice, script, owner and exact terms")


def candidate(root, cid):
    found = [c for c in build(root)["candidates"] if c["id"] == cid]
    if not found:
        raise Refused(f"unknown removal candidate {cid}")
    if found[0]["frozen_intersection"]:
        raise Refused(f"{cid} names frozen-pinned files")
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
        with (c / LOG).open("a") as f:
            f.write(
                "\n**D999. Rehearsal only.** The owner decided remove:floor-report, "
                f"external:floor-report and 65000000 through {SELF}; owner rehearsal; "
                f"{locator}; {expiry}.\n"
            )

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

        run("git", "add", SELF, EVIDENCE, LOG)
        commit("rehearsal authorization")
        steps = []
        payload = "artifacts/floor/report.json"
        for kind in ("remove", "external"):
            before = (c / payload).read_bytes()
            for post in (False, True):
                if kind == "remove":
                    apply_remove(c, "floor-report", 999, "rehearsal", True)
                else:
                    apply_external(c, "floor-report", 999, "rehearsal", True, locator, expiry)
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
        before = (c / HYGIENE).read_bytes()
        for post in (False, True):
            apply_limit(c, 65_000_000, 999, "rehearsal", True)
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
        (root / LOG).write_text("**D1. x.** the owner has not read it.\n")
        try:
            authorize(root, 1, "owner", "x", True)
        except Refused:
            pass
        else:
            raise AssertionError("an owner-unread entry authorized apply")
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
        "expiry and external metadata costs are positive and ordered",
    ]


def compression_cli_rows(selector: str | None, paths: list[str], default_all=False) -> list[dict]:
    chosen = list(paths)
    all_positive = selector == "all-positive" or (default_all and not chosen and not selector)
    if selector and selector != "all-positive":
        chosen += [x for x in selector.split(",") if x]
    return compression_rows_selected(ROOT, chosen, all_positive)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", action="store_true")
    p.add_argument("--candidate")
    p.add_argument("--pending", action="append", default=[])
    p.add_argument("--limit", type=int, action="append", default=[])
    p.add_argument("--locator-template", default=DEFAULT_LOCATOR)
    p.add_argument("--expiry-when")
    p.add_argument("--rollback-command")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--rehearse", action="store_true")
    p.add_argument("--integration-check", action="store_true")
    p.add_argument("--compression-packet", action="store_true")
    p.add_argument("--compression-path", action="append", default=[])
    p.add_argument("--compression-reader-audit", action="store_true")
    p.add_argument("--compression-preconditions", action="store_true")
    p.add_argument("--rollback-compression-command")
    p.add_argument("--rehearse-compression", action="store_true")
    p.add_argument("--apply-compression", metavar="PATHS|all-positive")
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
            report = integration_report(ROOT, a.pending, a.limit)
            print(json.dumps(report, indent=1, sort_keys=True))
            return 0 if report["verdict"] == "within_cap_after_growth" else 3
        elif a.compression_packet:
            print(json.dumps(compression_packet(ROOT), indent=1, sort_keys=True))
        elif a.compression_reader_audit:
            selected = compression_cli_rows(None, a.compression_path, default_all=True)
            print(json.dumps(compression_reader_audit(ROOT, selected), indent=1, sort_keys=True))
        elif a.compression_preconditions:
            selector = a.apply_compression if a.apply_compression else None
            selected = compression_cli_rows(selector, a.compression_path, default_all=True)
            report = compression_preconditions(ROOT, selected, a.decision, a.owner, a.yes)
            print(json.dumps(report, indent=1, sort_keys=True))
            return 0 if report["ready"] else 2
        elif a.rollback_compression_command:
            paths = a.compression_path + [x for x in a.rollback_compression_command.split(",") if x]
            if not paths:
                raise Refused("no compression rollback paths are selected")
            print(compression_rollback_command(paths))
        elif a.rehearse_compression:
            print(json.dumps(rehearse_compression(ROOT), indent=1, sort_keys=True))
        elif a.apply_compression:
            selected = compression_cli_rows(a.apply_compression, a.compression_path)
            result = apply_compression(
                ROOT,
                [] if a.apply_compression == "all-positive" else [x["path"] for x in selected],
                a.decision,
                a.owner,
                a.yes,
                a.apply_compression == "all-positive",
            )
            print(json.dumps(result, indent=1, sort_keys=True))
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
