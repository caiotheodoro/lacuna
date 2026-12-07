"""Independent structural verifier for lacuna.raw-archive/v1 archives.

This script deliberately imports no lacuna analysis module.  It validates schema shape,
member names, hashes, privacy scan output, provenance classifications and simple integer
record counts.  A pass is deterministic archive verification on this machine only; it is
not independent scientific replication and not evidence that transcript redistribution
is licensed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import resource
import sys
import tarfile
import time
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
    path = PurePosixPath(name)
    return (
        bool(name)
        and not name.startswith("/")
        and not name.startswith("\\")
        and ".." not in path.parts
        and not any(part in {"", ".", ".."} for part in path.parts)
        and "\\" not in name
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


def verify(path: Path) -> dict[str, Any]:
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
        "transformations_accepted": manifest.get("transformations", []),
        "verification_scope": (
            "first-machine structural/archive verification only; not independent "
            "scientific replication and not transcript-license clearance"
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
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    report = verify(args.archive)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text)
    else:
        print(text, end="")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
