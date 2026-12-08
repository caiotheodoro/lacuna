#!/usr/bin/env python3
"""Write or check a portable custody package for endpoint-validation artifacts.

  uv run python scripts/endpoint_custody.py write OUT --commit COMMIT --command CMD \
      --artifact FILE=ROLE [--artifact FILE=ROLE ...]
  uv run python scripts/endpoint_custody.py check OUT

The package copies bytes, binds them to one full commit id and exact command by SHA-256,
extracts pytest-share endpoint facts, scans for key-shaped strings, and writes a small
receipt digest. It is custody/provenance only: endpoint evidence, never continuous
monitoring, holder validation or release evidence. It runs no test and uses no network.
D347.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hygiene  # noqa: E402

SCHEMA = "lacuna-endpoint-custody/1"
RECEIPT_SCHEMA = "lacuna-endpoint-custody-receipt/1"
DECISION = "D347"
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
ROLE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}\Z")
PAYLOAD = re.compile(r"payloads/[0-9]{3}-[A-Za-z0-9._-]+\Z")
BOUNDARY = {
    "endpoint_only": True,
    "continuous_monitoring": False,
    "transient_edit_revert": "not excluded",
    "external_monitor": "none claimed",
    "holder_validation": False,
    "release_evidence": False,
    "evidence_upgrade": "none",
}
PORTABILITY = {
    "payloads_copied": True,
    "git_residue_required_after_export": False,
    "self_authenticating": False,
    "custody_anchor": "receipt manifest_sha256 must be carried or compared independently",
}
ARTIFACT_KEYS = {
    "role",
    "source_name",
    "source_custody",
    "payload",
    "sha256",
    "bytes",
    "report",
}


class CustodyError(Exception):
    pass


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def in_git_checkout(path: Path) -> bool:
    """A conservative local-checkout test: inside .git, or below a directory with one."""
    try:
        p = path.resolve()
    except OSError:
        p = path.absolute()
    if ".git" in p.parts:
        return True
    start = p if p.is_dir() else p.parent
    return any((parent / ".git").exists() for parent in (start, *start.parents))


def inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except (OSError, ValueError):
        return False
    return True


def custody_class(path: Path) -> str:
    try:
        parts = path.resolve().parts
    except OSError:
        parts = path.absolute().parts
    if ".git" in parts:
        return "git-residue"
    return "checkout" if in_git_checkout(path) else "outside-checkout"


def key_problems(data: bytes, name: str) -> list[str]:
    text = data.decode("utf-8", errors="ignore")
    return [
        f"{name}: key-shaped string ({label}); value not echoed"
        for label, rx in hygiene.KEY_SHAPES.items()
        if rx.search(text)
    ]


def report_facts(data: bytes) -> dict | None:
    """Scalar endpoint facts of a pytest-shard report, or None for another artifact."""
    try:
        body = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(body, dict) or not isinstance(body.get("shard"), dict):
        return None
    if not isinstance(body.get("results"), dict):
        return None
    commit = body.get("commit") if isinstance(body.get("commit"), dict) else {}
    results = body["results"].values()
    outcomes = [x.get("outcome") for x in results if isinstance(x, dict)]
    return {
        "version": body.get("version"),
        "shard_index": body["shard"].get("index"),
        "shard_count": body["shard"].get("count"),
        "finished": body.get("finished"),
        "exitstatus": body.get("exitstatus"),
        "commit_head": commit.get("head"),
        "commit_dirty": commit.get("dirty"),
        "end_head": commit.get("end_head"),
        "end_dirty": commit.get("end_dirty"),
        "selected": len(body.get("selected") or []),
        "results": len(body.get("results") or {}),
        "passed": outcomes.count("passed"),
        "failed": outcomes.count("failed"),
        "skipped": outcomes.count("skipped"),
    }


def safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.")
    return cleaned or "artifact"


def parse_artifact(text: str) -> tuple[Path, str]:
    path_text, sep, role = text.rpartition("=")
    if not sep:
        path_text, role = text, "artifact"
    if not path_text or not ROLE.fullmatch(role):
        raise CustodyError(f"--artifact wants FILE=role with a lowercase short role: {text!r}")
    return Path(path_text), role


def artifact_entry(path: Path, role: str, index: int) -> tuple[dict, bytes]:
    if not path.is_file() or path.is_symlink():
        raise CustodyError(f"{path}: artifact must be a regular file, not a link")
    data = path.read_bytes()
    problems = key_problems(data, path.name)
    if problems:
        raise CustodyError("; ".join(problems))
    return (
        {
            "role": role,
            "source_name": path.name,
            "source_custody": custody_class(path),
            "payload": f"payloads/{index:03d}-{safe_name(path.name)}",
            "sha256": sha256(data),
            "bytes": len(data),
            "report": report_facts(data),
        },
        data,
    )


def receipt(manifest: dict) -> dict:
    return {
        "schema": RECEIPT_SCHEMA,
        "decision": DECISION,
        "commit": manifest["commit"],
        "command_sha256": hashlib.sha256(manifest["command"].encode()).hexdigest(),
        "manifest_sha256": digest(manifest),
        "artifacts": len(manifest["artifacts"]),
        "payload_bytes": sum(x["bytes"] for x in manifest["artifacts"]),
        "boundary": dict(BOUNDARY),
    }


def write_package(out: Path, commit: str, command: str, artifacts: list[tuple[Path, str]]) -> dict:
    if not HEX40.fullmatch(commit):
        raise CustodyError("--commit must be the full 40-character commit id")
    if not command.strip():
        raise CustodyError("--command must be the exact command as one nonempty string")
    if not artifacts:
        raise CustodyError("at least one --artifact is required")
    if any(not ROLE.fullmatch(role) for _, role in artifacts):
        raise CustodyError("artifact roles must be lowercase short hyphenated names")
    if inside(out, ROOT) and not inside(out, ROOT / ".git"):
        raise CustodyError(f"{out}: output must be outside the tracked working copy or inside .git")
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise CustodyError(f"{out}: output must be a new or empty directory")
    if out.exists() and any(out.iterdir()):
        raise CustodyError(f"{out}: output directory is not empty")
    rows = [artifact_entry(path, role, i) for i, (path, role) in enumerate(artifacts)]
    manifest = {
        "schema": SCHEMA,
        "decision": DECISION,
        "commit": commit,
        "command": command,
        "artifacts": [row for row, _ in rows],
        "boundary": dict(BOUNDARY),
        "portability": dict(PORTABILITY),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "payloads").mkdir()
    for row, data in rows:
        (out / row["payload"]).write_bytes(data)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    (out / "receipt.json").write_text(
        json.dumps(receipt(manifest), indent=1, sort_keys=True) + "\n"
    )
    return manifest


def object_problems(manifest: object) -> list[str]:
    if not isinstance(manifest, dict):
        return ["manifest.json is not a JSON object"]
    problems = []
    want = {"schema", "decision", "commit", "command", "artifacts", "boundary", "portability"}
    if set(manifest) != want:
        problems.append("manifest keys are not exactly the schema-/1 keys")
    if manifest.get("schema") != SCHEMA or manifest.get("decision") != DECISION:
        problems.append("manifest schema or decision is wrong")
    if not isinstance(manifest.get("commit"), str) or not HEX40.fullmatch(manifest["commit"]):
        problems.append("manifest commit is not a full 40-character id")
    if not isinstance(manifest.get("command"), str) or not manifest["command"].strip():
        problems.append("manifest command is empty")
    if manifest.get("boundary") != BOUNDARY:
        problems.append("endpoint/not-continuous-monitoring boundary was altered")
    port = manifest.get("portability")
    if port != PORTABILITY:
        problems.append("portability/custody limitations were altered")
    arts = manifest.get("artifacts")
    if not isinstance(arts, list) or not arts:
        problems.append("manifest has no artifact list")
        arts = []
    names = []
    for i, row in enumerate(arts):
        if not isinstance(row, dict):
            problems.append(f"artifact {i}: not an object")
            continue
        if set(row) != ARTIFACT_KEYS:
            problems.append(f"artifact {i}: keys are not exactly the schema-/1 artifact keys")
        payload = row.get("payload")
        names.append(payload)
        if not isinstance(payload, str) or not PAYLOAD.fullmatch(payload):
            problems.append(f"artifact {i}: unsafe payload name")
        if not isinstance(row.get("role"), str) or not ROLE.fullmatch(row.get("role", "")):
            problems.append(f"artifact {i}: bad role")
        if not isinstance(row.get("sha256"), str) or not HEX64.fullmatch(row.get("sha256", "")):
            problems.append(f"artifact {i}: bad sha256")
        if type(row.get("bytes")) is not int or row.get("bytes", -1) < 0:
            problems.append(f"artifact {i}: bad byte count")
        if row.get("source_custody") not in ("git-residue", "checkout", "outside-checkout"):
            problems.append(f"artifact {i}: bad source custody class")
        if not isinstance(row.get("source_name"), str) or not row.get("source_name"):
            problems.append(f"artifact {i}: bad source name")
        if row.get("report") is not None and not isinstance(row.get("report"), dict):
            problems.append(f"artifact {i}: report facts are not an object or null")
    if len(names) != len(set(names)):
        problems.append("two artifacts use one payload name")
    return problems


def check_package(out: Path) -> tuple[list[str], dict | None]:
    problems = []
    try:
        manifest = json.loads((out / "manifest.json").read_text())
    except (OSError, ValueError) as e:
        return [f"manifest.json cannot be read: {type(e).__name__}"], None
    problems += object_problems(manifest)
    if problems:
        return problems, manifest
    entries = manifest["artifacts"]
    expected = {"manifest.json", "receipt.json", "payloads"}
    actual = {p.name for p in out.iterdir()}
    if actual != expected:
        problems.append(
            "package top level is not exactly manifest.json, receipt.json and payloads/"
        )
    payload_dir = out / "payloads"
    if not payload_dir.is_dir() or payload_dir.is_symlink():
        problems.append("payloads is not a plain directory")
        names = []
    else:
        names = sorted(p.name for p in payload_dir.iterdir())
    wanted_names = sorted(Path(row["payload"]).name for row in entries)
    if names != wanted_names:
        problems.append("payload files are missing, repeated or unexpected")
    for row in entries:
        payload = out / row["payload"]
        if not payload.is_file() or payload.is_symlink():
            problems.append(f"{row['payload']}: missing regular payload")
            continue
        data = payload.read_bytes()
        if len(data) != row["bytes"] or sha256(data) != row["sha256"]:
            problems.append(f"{row['payload']}: bytes do not match the manifest")
        problems += key_problems(data, row["payload"])
        facts = report_facts(data)
        if row.get("report") != facts:
            problems.append(f"{row['payload']}: report facts do not match the payload")
        if facts:
            heads = [x for x in (facts["commit_head"], facts["end_head"]) if isinstance(x, str)]
            wrong = [x for x in heads if HEX40.fullmatch(x) and x != manifest["commit"]]
            if wrong:
                problems.append(f"{row['payload']}: pytest report binds another commit")
    try:
        got_receipt = json.loads((out / "receipt.json").read_text())
    except (OSError, ValueError):
        got_receipt = None
    if got_receipt != receipt(manifest):
        problems.append("receipt.json is not the receipt of this exact manifest")
    return problems, manifest


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = p.add_subparsers(dest="mode", required=True)
    w = sub.add_parser("write", help="copy artifacts and write manifest/receipt")
    w.add_argument("out", type=Path)
    w.add_argument("--commit", required=True)
    w.add_argument("--command", required=True)
    w.add_argument("--artifact", action="append", default=[], required=True)
    c = sub.add_parser("check", help="verify package bytes, facts, receipt and boundary")
    c.add_argument("out", type=Path)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.mode == "write":
            artifacts = [parse_artifact(x) for x in args.artifact]
            manifest = write_package(args.out, args.commit, args.command, artifacts)
            print(
                f"endpoint-custody: wrote {args.out}; manifest sha256 {digest(manifest)}; "
                "endpoint custody only, no continuous-monitoring or release-evidence claim"
            )
            return 0
        problems, manifest = check_package(args.out)
    except (OSError, CustodyError) as e:
        print(f"endpoint-custody: {e}", file=sys.stderr)
        return 2
    if problems:
        for line in problems:
            print(f"endpoint-custody: {line}", file=sys.stderr)
        print("endpoint-custody: FAIL", file=sys.stderr)
        return 1
    print(
        f"endpoint-custody: PASS ({len(manifest['artifacts'])} artifacts, "
        f"manifest sha256 {digest(manifest)}; endpoint only; transient edit/revert not excluded)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
