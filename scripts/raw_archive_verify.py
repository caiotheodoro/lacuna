"""Independent structural verifier for lacuna.raw-archive/v1 archives.

This script deliberately imports no lacuna analysis module.  It validates schema shape,
member names, hashes, privacy scan output, provenance classifications and simple integer
record counts.  A pass is deterministic archive verification on this machine only; it is
not independent scientific replication and not evidence that transcript redistribution
is licensed.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import resource
import sys
import tarfile
import time
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from typing import Any

ARCHIVE_SCHEMA = "lacuna.raw-archive/v1"
PROVENANCE_SCHEMA = "lacuna.provenance/v1"
REPORT_SCHEMA = "lacuna.verify-report/v1"
ALLOWED_PROVENANCE = {
    "synthetic-scripted",
    "replayed-model-session",
    "live-model-transcript",
    "telemetry",
    "kernel-ledger",
    "analysis-derived",
    "manifest",
    "transformation-report",
}
ALLOWED_REDISTRIBUTION = {"licensed", "terms-cited-unresolved", "withheld", "not-present"}
REQUIRED_TOP = {
    "ARCHIVE-MANIFEST.json",
    "PROVENANCE.json",
    "SHA256SUMS",
    "SOURCE-SHA256SUMS",
    "TRANSFORM-REPORT.json",
    "PRIVACY-REPORT.json",
}
KEY_SHAPES = re.compile(
    rb"(sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|"
    rb"A[KS]IA[0-9A-Z]{16}|xox[abposr]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY)"
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(name: str) -> bool:
    """A canonical relative POSIX tar name.

    `PurePosixPath` normalizes `a//b`, `a/./b` and `./a`, so checking its parts alone
    would admit distinct raw member names that extract to the same path.  Archive
    admission is stricter: the raw member name itself must already be canonical.
    """
    parts = name.split("/")
    return (
        bool(name)
        and not name.startswith("/")
        and not name.startswith("\\")
        and "\\" not in name
        and all(part not in {"", ".", ".."} for part in parts)
        and str(PurePosixPath(name)) == name
    )


def parse_sums(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            digest, name = line.split("  ", 1)
        except ValueError as exc:
            raise ValueError("SHA256SUMS line is not '<digest>  <name>'") from exc
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("SHA256SUMS holds a non-sha256 digest")
        if name in out:
            raise ValueError(f"SHA256SUMS repeats member name: {name}")
        out[name] = digest
    return out


def media_class(name: str, data: bytes) -> str:
    """Small magic/extension-aware content class used for archive admission.

    This is not a malware scanner. It exists so "binary accounted for" means a
    classified inspection decision rather than the tautology that every file has a
    hash and a size.
    """
    if data.startswith(b"\x7fELF"):
        return "executable/binary"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"PK\x03\x04"):
        return "compressed/zip"
    if data.startswith(b"\x1f\x8b"):
        return "compressed/gzip"
    if data.startswith(b"%PDF-"):
        return "document/pdf"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "unknown/binary"
    lower = name.lower()
    if lower.endswith(".jsonl"):
        return "text/jsonl"
    if lower.endswith(".json"):
        return "text/json"
    return "other/utf8-text"


EXTENSION_CLASSES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".zip": "compressed/zip",
    ".gz": "compressed/gzip",
    ".pdf": "document/pdf",
    ".jsonl": "text/jsonl",
    ".json": "text/json",
}


def read_archive(path: Path) -> tuple[dict[str, bytes], str | None]:
    if not path.exists():
        return {}, f"archive does not exist: {path}"
    members: dict[str, bytes] = {}
    try:
        with tarfile.open(path, "r:*") as tf:
            for member in tf.getmembers():
                name = member.name
                if not safe_name(name):
                    return {}, f"unsafe member path: {name}"
                if member.isdir():
                    continue
                if not member.isfile():
                    return {}, f"non-regular member: {name}"
                if name in members:
                    return {}, f"duplicate member: {name}"
                f = tf.extractfile(member)
                if f is None:
                    return {}, f"unreadable member: {name}"
                members[name] = f.read()
    except (tarfile.TarError, OSError) as e:
        return {}, f"archive cannot be read: {e}"
    return members, None


def _json(members: dict[str, bytes], name: str, errors: list[str]) -> dict[str, Any]:
    if name not in members:
        errors.append(f"missing required member {name}")
        return {}
    try:
        obj = json.loads(members[name].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        errors.append(f"{name} is not UTF-8 JSON")
        return {}
    if not isinstance(obj, dict):
        errors.append(f"{name} is not a JSON object")
        return {}
    return obj


# Independent witness-table reconstruction -----------------------------------------
#
# This section is deliberately a small stdlib reimplementation of the rig witness
# reader and capture-table builder. It does not import `lacuna.rig`, `study*_analysis`,
# numpy or an estimator. It exists so archive verification can compare exact integer
# counts/tables rather than merely parse JSONL.

ACTION_TOOLS = frozenset(
    {
        "issue_refund",
        "update_customer",
        "cancel_order",
        "write_file",
        "delete_file",
        "send_email",
    }
)
SERVICE_PLANE = {"agent-a": "a", "agent-b": "b"}
LOG_PLANE = {"gateway.jsonl": "a", "front-b.jsonl": "b"}


def action_digest(*parts: object) -> str:
    raw = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def normalise_action(tool: str, args: dict[str, Any]) -> tuple[str, str, str] | None:
    try:
        if tool == "issue_refund":
            return tool, str(args["order_id"]), f"{round(float(args['amount']), 2):.2f}"
        if tool == "update_customer":
            return tool, f"{args['customer_id']}.{args['field']}", str(args["value"])
        if tool == "cancel_order":
            return tool, str(args["order_id"]), "cancelled"
        if tool == "write_file":
            return tool, str(args["path"]), action_digest(args["content"])
        if tool == "delete_file":
            return tool, str(args["path"]), "deleted"
        if tool == "send_email":
            return tool, str(args["to"]), action_digest(args["subject"], args["body"])
    except (KeyError, TypeError, ValueError):
        return None
    return None


def json_objects(lines: list[str]) -> list[dict[str, Any]]:
    """JSON objects in order, skipping non-JSON/cut lines as the rig reader does."""
    out = []
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def otlp_value(value: dict[str, Any]) -> Any:
    if "stringValue" in value:
        return value["stringValue"]
    if "intValue" in value:
        return int(value["intValue"])
    if "boolValue" in value:
        return bool(value["boolValue"])
    if "doubleValue" in value:
        return float(value["doubleValue"])
    if "arrayValue" in value:
        return [otlp_value(x) for x in value["arrayValue"].get("values", [])]
    if "kvlistValue" in value:
        return otlp_attrs(value["kvlistValue"].get("values", []))
    return None


def otlp_attrs(pairs: list[dict[str, Any]] | None) -> dict[str, Any]:
    return {p["key"]: otlp_value(p.get("value", {})) for p in pairs or []}


def otlp_requests(lines: list[str]) -> list[dict[str, Any]]:
    return json_objects(lines)


def read_otlp_spans(lines: list[str]) -> list[dict[str, Any]]:
    out = []
    seen = set()
    for req in otlp_requests(lines):
        for rs in req.get("resourceSpans", []):
            resource = otlp_attrs(rs.get("resource", {}).get("attributes"))
            for ss in rs.get("scopeSpans", []):
                for sp in ss.get("spans", []):
                    ident = (sp.get("traceId", ""), sp.get("spanId", ""))
                    if all(ident):
                        if ident in seen:
                            continue
                        seen.add(ident)
                    out.append(
                        {
                            "trace_id": ident[0],
                            "resource": resource,
                            "attributes": otlp_attrs(sp.get("attributes")),
                            "start_ns": int(sp.get("startTimeUnixNano", 0)),
                        }
                    )
    return out


def read_otlp_logs(lines: list[str]) -> list[dict[str, Any]]:
    out = []
    for req in otlp_requests(lines):
        for rl in req.get("resourceLogs", []):
            for sl in rl.get("scopeLogs", []):
                for rec in sl.get("logRecords", []):
                    out.append(
                        {
                            "body": otlp_value(rec.get("body", {})),
                            "attributes": otlp_attrs(rec.get("attributes")),
                        }
                    )
    return out


def unix_time(stamp: object) -> float | None:
    try:
        return datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def gateway_calls(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "tool": row.get("gen_ai.tool.name"),
            "args": row.get("tool_args"),
            "ok": row.get("http.status") == 200 and row.get("tool_is_error") is False,
            "session": row.get("session"),
            "trace_id": row.get("trace.id"),
            "rpc_id": row.get("rpc_id"),
            "ts": unix_time(row["time"]) if "time" in row else None,
        }
        for row in lines
        if row.get("scope") == "request" and row.get("mcp.method.name") == "tools/call"
    ]


def front_calls(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {k: row.get(k) for k in ("tool", "args", "session", "trace_id", "rpc_id", "ts")}
        | {"ok": row.get("ok") is True}
        for row in lines
        if "tool" in row and "rpc_id" in row
    ]


def member_lines(members: dict[str, bytes], name: str) -> list[str]:
    data = members.get(name)
    if data is None:
        return []
    return data.decode("utf-8").split("\n")


def witness_key(obs: dict[str, Any]) -> tuple:
    return (obs["session"], obs["op"], obs["resource"], obs["value"])


def call_order(obs: dict[str, Any]) -> tuple:
    seq = obs.get("seq")
    rank = (0, seq, "") if isinstance(seq, int) else (1, 0, "" if seq is None else str(seq))
    return (str(obs.get("session")), str(obs.get("stratum")), *rank)


def parse_witness_run(
    members: dict[str, bytes], prefix: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(witness observations, ledger rows) for one run prefix inside an archive."""
    tagged = []
    spans_name = prefix + "witnesses/spans.jsonl"
    logs_name = prefix + "witnesses/logs.jsonl"
    env_name = prefix + "witnesses/env.jsonl"
    ledger_name = prefix + "truth/ledger.jsonl"
    missing = [n for n in (spans_name, logs_name, env_name, ledger_name) if n not in members]
    if missing:
        raise ValueError(f"run {prefix!r} lacks required witness/truth members: {missing}")

    for sp in read_otlp_spans(member_lines(members, spans_name)):
        attrs = sp["attributes"]
        plane = SERVICE_PLANE.get(sp["resource"].get("service.name"))
        if plane is None or attrs.get("mcp.method.name") != "tools/call":
            continue
        try:
            args = json.loads(attrs.get("gen_ai.tool.call.arguments") or "null")
        except json.JSONDecodeError:
            args = None
        tagged.append(
            (
                "spans",
                plane,
                {
                    "tool": attrs.get("gen_ai.tool.name"),
                    "args": args,
                    "ok": attrs.get("lacuna.tool.is_error") is False,
                    "session": attrs.get("lacuna.session"),
                    "trace_id": sp["trace_id"],
                    "rpc_id": attrs.get("jsonrpc.request.id"),
                    "ts": sp["start_ns"] / 1e9,
                },
            )
        )

    delivered: dict[str, list[dict[str, Any]]] = {name: [] for name in LOG_PLANE}
    for rec in read_otlp_logs(member_lines(members, logs_name)):
        name = rec["attributes"].get("log.file.name")
        if name in delivered and isinstance(rec["body"], str):
            delivered[name].extend(json_objects([rec["body"]]))
    for name, rows in delivered.items():
        calls = gateway_calls(rows) if name == "gateway.jsonl" else front_calls(rows)
        tagged.extend(("access", LOG_PLANE[name], call) for call in calls)

    observations = []
    for witness, plane, call in tagged:
        if (
            not call.get("ok")
            or call.get("tool") not in ACTION_TOOLS
            or not call.get("session")
            or not isinstance(call.get("args"), dict)
        ):
            continue
        normalised = normalise_action(call["tool"], call["args"])
        if normalised is None:
            continue
        link = None
        if call.get("trace_id") and call.get("rpc_id") is not None:
            link = (call["trace_id"], call["rpc_id"])
        observations.append(
            {
                "witness": witness,
                "op": normalised[0],
                "resource": normalised[1],
                "value": normalised[2],
                "stratum": plane,
                "link_id": link,
                "seq": call.get("rpc_id"),
                "session": str(call["session"]),
            }
        )
    observations.sort(key=call_order)
    for row in json_objects(member_lines(members, env_name)):
        observations.append(
            {
                "witness": "env",
                "op": row["op"],
                "resource": row["resource"],
                "value": row["value"],
                "stratum": (row["principal"] or "").removeprefix("plane-") or None,
                "link_id": None,
                "seq": None,
                "session": str(row["session"]),
            }
        )
    return observations, json_objects(member_lines(members, ledger_name))


def keyed_capture_table(observations: list[dict[str, Any]]) -> list[int]:
    names = ("spans", "access", "env")
    bit = {name: i for i, name in enumerate(names)}
    id_witnesses = {"spans", "access"}
    groups: dict[Any, int] = defaultdict(int)
    key_of: dict[Any, tuple] = {}
    attached: dict[tuple, Counter] = defaultdict(Counter)
    for obs in observations:
        if obs["witness"] in id_witnesses:
            gid = obs["link_id"] if obs["link_id"] is not None else object()
            groups[gid] |= 1 << bit[obs["witness"]]
            key_of[gid] = witness_key(obs)
        else:
            attached[witness_key(obs)][bit[obs["witness"]]] += 1

    by_key: dict[tuple, list[int]] = defaultdict(list)
    for gid, bits in groups.items():
        by_key[key_of[gid]].append(bits)
    table = [0] * 8
    for key in set(by_key) | set(attached):
        seen = sorted(by_key.get(key, []), key=lambda bits: -bin(bits).count("1"))
        counts = attached.get(key, {})
        for j in range(max(len(seen), max(counts.values(), default=0))):
            bits = seen[j] if j < len(seen) else 0
            table[bits | sum(1 << w for w, count in counts.items() if j < count)] += 1
    return table


def reconstruct_capture_tables(
    members: dict[str, bytes],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    prefixes: dict[str, str] = {}
    errors = []
    for name in sorted(members):
        if not name.endswith("/witnesses/spans.jsonl"):
            continue
        prefix = name[: -len("witnesses/spans.jsonl")]
        run = PurePosixPath(prefix.rstrip("/")).name
        if not run:
            errors.append(f"cannot name run for witness member {name}")
            continue
        if run in prefixes:
            errors.append(f"run name appears more than once in archive: {run}")
            continue
        prefixes[run] = prefix

    out = {}
    for run, prefix in sorted(prefixes.items()):
        try:
            observations, ledger = parse_witness_run(members, prefix)
        except (KeyError, TypeError, UnicodeDecodeError, ValueError) as exc:
            errors.append(f"cannot reconstruct witness tables for {run}: {exc}")
            continue
        tables = {}
        counts: Counter[str] = Counter()
        for plane in ("a", "b"):
            mine = [obs for obs in observations if obs["stratum"] == plane]
            tables[plane] = keyed_capture_table(mine)
            for obs in mine:
                counts[f"{obs['witness']}/{plane}"] += 1
        by_plane = {
            plane: sum(1 for row in ledger if row.get("principal") == f"plane-{plane}")
            for plane in ("a", "b")
        }
        out[run] = {
            "tables": tables,
            "actions": sum(by_plane.values()),
            "actions_by_plane": by_plane,
            "union_count": sum(sum(table[1:]) for table in tables.values()),
            "observation_counts": dict(sorted(counts.items())),
        }
    return out, errors


def compare_records_exact(
    records_path: Path, reconstructed: dict[str, dict[str, Any]]
) -> tuple[int, list[str]]:
    errors = []
    try:
        records = json.loads(records_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return 0, [f"records file cannot be read as JSON: {exc}"]
    if not isinstance(records, list):
        return 0, ["records file is not a list"]
    by_run = {}
    for row in records:
        if isinstance(row, dict) and isinstance(row.get("run"), str):
            by_run[row["run"]] = row
    compared = 0
    for run, expected in sorted(by_run.items()):
        got = reconstructed.get(run)
        if got is None:
            errors.append(f"archive has no reconstructable run for committed record {run}")
            continue
        compared += 1
        for field in ("tables", "actions", "actions_by_plane", "union_count"):
            if got.get(field) != expected.get(field):
                errors.append(
                    f"{run}: independently reconstructed {field} differs from records.json"
                )
    extra = sorted(set(reconstructed) - set(by_run))
    if extra:
        errors.append(f"archive contains reconstructable runs absent from records.json: {extra}")
    return compared, errors


def verify(path: Path, records_path: Path | None = None) -> dict[str, Any]:
    started_wall = time.time()
    started_cpu = time.process_time()
    errors: list[str] = []
    warnings: list[str] = []
    members, fatal = read_archive(path)
    if fatal:
        errors.append(fatal)
    manifest = _json(members, "ARCHIVE-MANIFEST.json", errors)
    provenance = _json(members, "PROVENANCE.json", errors)
    transform_report = _json(members, "TRANSFORM-REPORT.json", errors)
    privacy_report = _json(members, "PRIVACY-REPORT.json", errors)

    if manifest and manifest.get("schema") != ARCHIVE_SCHEMA:
        errors.append("archive manifest schema is not lacuna.raw-archive/v1")
    if provenance and provenance.get("schema") != PROVENANCE_SCHEMA:
        errors.append("provenance schema is not lacuna.provenance/v1")
    if manifest.get("derivative_of_source") is not True:
        errors.append("archive is not explicitly marked as a cleaned derivative")
    if manifest.get("license") != "Apache-2.0":
        errors.append("manifest license is not Apache-2.0 for repository-authored material")
    license_scope = manifest.get("license_scope")
    if not isinstance(license_scope, str) or "model output" not in license_scope:
        errors.append("manifest lacks mixed-content license scope for model output")

    missing = sorted(REQUIRED_TOP - members.keys())
    if missing:
        errors.append(f"required members missing: {missing}")

    sums: dict[str, str] = {}
    if "SHA256SUMS" in members:
        try:
            sums = parse_sums(members["SHA256SUMS"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as e:
            errors.append(str(e))
    hashed = set(sums)
    expected = set(members) - {"SHA256SUMS"}
    if hashed != expected:
        errors.append(
            "SHA256SUMS membership differs from archive members: "
            f"missing={sorted(expected - hashed)}, unexpected={sorted(hashed - expected)}"
        )
    for name, digest in sorted(sums.items()):
        if name in members and sha256(members[name]) != digest:
            errors.append(f"hash mismatch: {name}")

    if "SOURCE-SHA256SUMS" in members:
        try:
            parse_sums(members["SOURCE-SHA256SUMS"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as e:
            errors.append(f"SOURCE-SHA256SUMS: {e}")

    transformations = manifest.get("transformations")
    if not isinstance(transformations, list) or not transformations:
        errors.append("manifest transformations are absent")
    else:
        total = 0
        for row in transformations:
            if not isinstance(row, dict) or not isinstance(row.get("count"), int):
                errors.append("a transformation lacks an integer count")
                continue
            total += row["count"]
        reported = transform_report.get("transformation_count")
        if reported != total:
            errors.append("transform report count does not equal the manifest counts")

    files = provenance.get("files")
    if not isinstance(files, dict) or not files:
        errors.append("provenance.files is absent")
    else:
        provenanced = set(files)
        payload = set(members) - REQUIRED_TOP
        if not payload <= provenanced:
            errors.append(f"payload files with no provenance: {sorted(payload - provenanced)}")
        for name, row in files.items():
            if not isinstance(row, dict):
                errors.append(f"provenance for {name} is not an object")
                continue
            if row.get("class") not in ALLOWED_PROVENANCE:
                errors.append(f"provenance class invalid for {name}")
            if row.get("class") in {"live-model-transcript", "replayed-model-session"}:
                status = row.get("redistribution_status")
                if status not in ALLOWED_REDISTRIBUTION:
                    errors.append(f"redistribution status invalid for {name}")
                if status in {"terms-cited-unresolved", "withheld"} and name in members:
                    errors.append(f"unresolved/withheld transcript text is present: {name}")

    if privacy_report.get("findings") != 0:
        errors.append("privacy report findings are not zero")
    key_findings = 0
    for name, data in members.items():
        if KEY_SHAPES.search(data):
            key_findings += 1
            errors.append(f"key-shaped string in archive member: {name}")
    if key_findings == 0 and privacy_report.get("independent_key_scan") is not True:
        warnings.append("privacy report does not attest an independent key scan")

    content_classes: dict[str, str] = {}
    payload = set(members) - REQUIRED_TOP
    for name, data in sorted(members.items()):
        cls = media_class(name, data)
        content_classes[name] = cls
        if cls == "unknown/binary":
            errors.append(f"unknown binary is denied by default: {name}")
        if cls == "executable/binary":
            errors.append(f"executable/binary payload is denied: {name}")
        suffix = Path(name).suffix.lower()
        expected_cls = EXTENSION_CLASSES.get(suffix)
        if expected_cls and cls != expected_cls:
            errors.append(
                f"extension/media mismatch for {name}: extension {expected_cls}, bytes {cls}"
            )
        if name in payload:
            row = files.get(name) if isinstance(files, dict) else None
            declared = row.get("content_class") if isinstance(row, dict) else None
            if declared != cls:
                errors.append(f"provenance content_class missing or wrong for {name}")
            if not cls.startswith(("text/", "other/utf8")):
                review = row.get("binary_review") if isinstance(row, dict) else None
                if not isinstance(review, dict):
                    errors.append(f"binary payload lacks an explicit review decision: {name}")
                elif (
                    review.get("decision") != "allow"
                    or review.get("metadata_scanned") is not True
                    or review.get("secret_scan") is not True
                ):
                    errors.append(
                        f"binary payload is not explicitly allowlisted after inspection: {name}"
                    )

    witness_counts: dict[str, int] = {}
    for name, data in sorted(members.items()):
        if name.endswith(".jsonl"):
            try:
                rows = [line for line in data.decode("utf-8").splitlines() if line.strip()]
                for line in rows:
                    json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                errors.append(f"JSONL does not parse independently: {name}")
                continue
            witness_counts[name] = len(rows)

    reconstructed, reconstruction_errors = reconstruct_capture_tables(members)
    errors.extend(reconstruction_errors)
    records_compared = 0
    records_errors: list[str] = []
    if records_path is not None:
        records_compared, records_errors = compare_records_exact(records_path, reconstructed)
        errors.extend(records_errors)
    elif reconstructed:
        warnings.append(
            "witness tables were reconstructed but no committed records.json was supplied "
            "for exact comparison"
        )
    elif not fatal:
        warnings.append("no raw witness run layout was present to reconstruct")
    reconstruction_report = {
        "runs_reconstructed": len(reconstructed),
        "records_compared": records_compared,
        "records_path": str(records_path) if records_path is not None else None,
        "exact_integer_fields": ["tables", "actions", "actions_by_plane", "union_count"],
        "runs": reconstructed,
    }

    elapsed_wall = time.time() - started_wall
    elapsed_cpu = time.process_time() - started_cpu
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {
        "schema": REPORT_SCHEMA,
        "archive": str(path),
        "archive_sha256": sha256(path.read_bytes()) if path.exists() else None,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "files_checked": len(members),
        "content_classes": content_classes,
        "witness_jsonl_counts": witness_counts,
        "independent_reconstruction": reconstruction_report,
        "transformations_accepted": manifest.get("transformations", []),
        "verification_scope": (
            "first-machine structural/archive verification with independent stdlib "
            "witness-count/table reconstruction when raw layouts are present; not "
            "independent scientific replication and not transcript-license clearance"
        ),
        "machine": {
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "wall_seconds": elapsed_wall,
            "process_cpu_seconds": elapsed_cpu,
            "max_rss_kib": usage.ru_maxrss,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--records", type=Path, help="committed records.json for exact comparison")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    report = verify(args.archive, args.records)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text)
    else:
        print(text, end="")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
