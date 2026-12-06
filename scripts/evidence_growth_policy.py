#!/usr/bin/env python3
"""The tree's evidence-growth policy: lossless compression, byte budgets, explicit absence.

  uv run python scripts/evidence_growth_policy.py           # text report; exit 1 on a violation
  uv run python scripts/evidence_growth_policy.py --json    # the same audit as JSON
  uv run python scripts/evidence_growth_policy.py --pending PATH  # price growth not yet in the tree
  uv run python scripts/evidence_growth_policy.py --decode FILE   # exact payload to stdout

Nothing here chooses removal, expiry, external storage or a larger cap. A compressed JSON
envelope is a representation of the same bytes, never a summary. An external reference is
never in-tree evidence. A tombstone is the only admissible absence of evidence that was
once tracked. D279.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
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
COMPRESSION = "zlib+base64"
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
        "compaction_decision": "D280",
        "commit": "cdaf2cde1acb2fc45018daf2aac02833040b4ab3",
    },
    "tests/fixtures/repro/profile_one_share_execution.json": {
        "writer": "scripts/profile_one_share_execution.py",
        "compaction_decision": "D290",
        "commit": "694d4670a1247d1c2b53b7ecd8a30761746f406a",
        "kind": "writer_format_migration",
    },
    "tests/fixtures/repro/availability_owner_rehearsal.json": {
        "writer": "scripts/availability_owner_rehearsal.py",
        "compaction_decision": "D295",
        "commit": "e963f0d4e581be557164cd331c042698cf909da3",
        "kind": "compressed_envelope_migration",
    },
}
EVIDENCE_PREFIXES = (
    "artifacts/",
    "tests/fixtures/repro/",
    "tests/fixtures/release/",
    "tests/fixtures/ci/",
    "tests/fixtures/dataset_upload/",
)
_SHA = re.compile(r"^[0-9a-f]{64}$")
_ENTRY = re.compile(r"(?ms)^\*\*D{n}\. .*?(?=^\*\*D[1-9][0-9]*\. |\Z)")


class PolicyError(Exception):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def compressed_envelope(raw: bytes) -> dict:
    packed = zlib.compress(raw, 9)
    return {
        "schema": COMPRESSED_SCHEMA,
        "compression": COMPRESSION,
        "payload_sha256": sha256(raw),
        "payload_bytes": len(raw),
        "packed_sha256": sha256(packed),
        "payload": base64.b64encode(packed).decode(),
    }


def dumps_compressed(obj: object) -> str:
    """Canonical compressed JSON for `obj`; the payload is canonical uncompressed JSON."""
    raw = canonical(obj).encode()
    return canonical(compressed_envelope(raw))


def _object(text: str, where: str) -> dict:
    repeated = []

    def pairs(items):
        keys = [k for k, _ in items]
        repeated.extend(k for k in set(keys) if keys.count(k) > 1)
        return dict(items)

    try:
        obj = json.loads(text, object_pairs_hook=pairs)
    except ValueError as e:
        raise PolicyError(f"{where}: does not parse as JSON ({e})") from e
    if repeated:
        raise PolicyError(f"{where}: repeats key {sorted(repeated)[0]!r}")
    if not isinstance(obj, dict):
        raise PolicyError(f"{where}: is not a JSON object")
    return obj


def _inflate(packed: bytes, expected: int) -> bytes:
    if expected > MAX_COMPRESSED_PAYLOAD_BYTES:
        raise PolicyError(
            f"declared payload is {expected} bytes, above the reader ceiling "
            f"{MAX_COMPRESSED_PAYLOAD_BYTES}"
        )
    inflater = zlib.decompressobj()
    try:
        out = inflater.decompress(packed, expected + 1)
    except zlib.error as e:
        raise PolicyError(f"payload is not the zlib stream it declares ({e})") from e
    if len(out) > expected:
        raise PolicyError("payload expands beyond its declared byte count")
    if not inflater.eof:
        raise PolicyError("payload is a truncated or overlong zlib stream")
    if inflater.unused_data:
        raise PolicyError("payload has bytes after the zlib stream")
    return out


def decode_compressed(text: str, where: str = "compressed JSON") -> bytes:
    """The exact uncompressed payload bytes, or PolicyError. No partial result is returned."""
    obj = _object(text, where)
    if obj.get("schema") != COMPRESSED_SCHEMA:
        raise PolicyError(f"{where}: schema is not {COMPRESSED_SCHEMA}")
    if set(obj) != COMPRESSED_KEYS:
        raise PolicyError(f"{where}: keys are not exactly {sorted(COMPRESSED_KEYS)}")
    if obj["compression"] != COMPRESSION:
        raise PolicyError(f"{where}: compression is not {COMPRESSION}")
    if not isinstance(obj["payload_bytes"], int) or obj["payload_bytes"] < 0:
        raise PolicyError(f"{where}: payload_bytes is not a nonnegative integer")
    for key in ("payload_sha256", "packed_sha256"):
        if not isinstance(obj[key], str) or not _SHA.fullmatch(obj[key]):
            raise PolicyError(f"{where}: {key} is not a lowercase SHA-256")
    if not isinstance(obj["payload"], str):
        raise PolicyError(f"{where}: payload is not a base64 string")
    try:
        packed = base64.b64decode(obj["payload"], validate=True)
    except (binascii.Error, ValueError) as e:
        raise PolicyError(f"{where}: payload is not strict base64") from e
    if sha256(packed) != obj["packed_sha256"]:
        raise PolicyError(f"{where}: packed bytes do not have the declared SHA-256")
    raw = _inflate(packed, obj["payload_bytes"])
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
    payload_obj = _object(payload_text, where + " payload")
    if canonical(payload_obj).encode() != raw:
        raise PolicyError(f"{where}: uncompressed payload is not canonical JSON")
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
        if COMPRESSED_SCHEMA in text:
            raw = decode_compressed(text, where)
            return raw, _object(raw.decode("utf-8"), where + " payload"), "compressed-envelope"
        return data, _object(text, where), "plain-json"
    except (PolicyError, UnicodeDecodeError):
        return None


def representation_rewrite_row(
    rel: str, commit: str, before_data: bytes, after_data: bytes, registered: bool
) -> dict | None:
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
        if len(parts) >= 5 and parts[4] == "M" and rel.endswith(".json") and evidence_path(rel):
            rows.append((rel, parts[2], parts[3]))
    return rows


def post_policy_rewrites(
    root: Path = ROOT, since: str = POLICY_COMMIT
) -> tuple[dict, list[str]]:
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
                rel, commit, before, after, spec.get("commit") == commit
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
        row = representation_rewrite_row(rel, "working-tree", before, after, False)
        if row is None:
            continue
        worktree_rows.append(row)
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


def representation_provenance(
    root: Path = ROOT, specs: dict[str, dict] = POST_WRITE_COMPACTIONS
) -> tuple[list[dict], list[str]]:
    """Exact byte provenance of records compacted after their writer ran."""
    rows, found = [], []
    for rel, spec in sorted(specs.items()):
        where = f"{rel} representation"
        compressed = spec.get("kind") == "compressed_envelope_migration"
        try:
            data = (root / rel).read_bytes()
            if compressed:
                raw = decode_compressed(data.decode("utf-8"), where)
                obj = _object(raw.decode("utf-8"), where + " payload")
            else:
                obj = _object(data.decode("utf-8"), where)
        except (OSError, PolicyError, UnicodeDecodeError) as e:
            found.append(f"{where}: cannot be read as JSON: {e}")
            continue
        writer = writer_indent1_bytes(obj)
        row = {
            "path": rel,
            "writer": spec["writer"],
            "compaction_decision": spec["compaction_decision"],
            "writer_bytes": data == writer,
            "sha256": sha256(data),
        }
        if data == writer:
            row["byte_provenance"] = "original_writer_bytes"
            rows.append(row)
            continue
        before, exact, commit = b"", False, spec["commit"]
        if compressed:
            try:
                git(root, "merge-base", "--is-ancestor", commit, "HEAD")
                before = git(root, "show", f"{commit}^:{rel}")
                compacted = git(root, "show", f"{commit}:{rel}")
                before_obj = _object(before.decode("utf-8"), where + " preimage")
                exact = (
                    before == writer_indent1_bytes(before_obj)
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
                provenance = "compressed_envelope_after_write_not_writer_bytes"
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
        if not rel.endswith(".json"):
            continue
        data = (root / rel).read_bytes()
        if COMPRESSED_SCHEMA.encode() not in data:
            continue
        text = data.decode("utf-8", errors="replace")
        errors = compressed_findings(text, rel)
        found += errors
        item = {"path": rel, "stored_bytes": len(data), "valid": not errors}
        if not errors:
            raw = decode_compressed(text, rel)
            item |= {
                "payload_bytes": len(raw),
                "payload_sha256": sha256(raw),
                "bytes_not_spent": len(raw) - len(data),
                "round_trip": dumps_compressed(json.loads(raw)).encode() == data,
            }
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
        "representation_policy_decision": "D292",
        "representation_scan_decision": "D295",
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
