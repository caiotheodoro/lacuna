#!/usr/bin/env python3
"""Byte budgets for representing repeated clone evidence inside a bounded tree.

  uv run python scripts/repeat_evidence_tree_design.py           # write the artifact
  uv run python scripts/repeat_evidence_tree_design.py --check   # compare, write nothing
  uv run python scripts/repeat_evidence_tree_design.py --json    # print it

This is a rehearsal, not evidence of a run. The proxy payload is the committed report
of the second clone attempt at the fourteenth wave's first holder, perturbed in memory
where two attempts are needed. Nothing is compressed into the tree, expired, excluded or
deleted here. D274.
"""

from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import json
import lzma
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import repro_repeat as rr  # noqa: E402

SCHEMA = "lacuna-repeat-evidence-tree-design/1"
DECISION = "D274"
ART = "tests/fixtures/repro/repeat_evidence_tree_design.json"
DOC = "docs/REPEAT-EVIDENCE-TREE-DESIGN.md"
TEST = "tests/test_repeat_evidence_tree_design.py"
SCRIPT = "scripts/repeat_evidence_tree_design.py"
PROXY = "tests/fixtures/repro/fresh_clone_lanes_43c0f17.json"
OWNER_PACKETS = "tests/fixtures/repro/owner_decision_packets.json"
LIMIT = 64_000_000


def canon(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git_files(root: Path) -> set[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True, timeout=30
    ).stdout
    return {p.decode() for p in out.split(b"\0") if p}


def tree_bytes_without_artifact(root: Path) -> tuple[int, int]:
    """Tracked bytes, with this lane's files counted before they are added and the
    artifact left out (its size is a fixed point of the artifact itself)."""
    files = git_files(root) | {SCRIPT, TEST, DOC}
    files.discard(ART)
    total, missing = 0, []
    for rel in sorted(files):
        path = root / rel
        if path.is_file() and not path.is_symlink():
            total += path.stat().st_size
        else:
            missing.append(rel)
    if missing:
        raise RuntimeError("tracked or lane file missing: " + ", ".join(missing))
    return total, len(files)


def mutated_pair(body: dict) -> dict:
    """A copy whose measured seconds differ, so the comparator reads it as a second
    attempt. Used only to measure the size of an agreement packet."""
    other = copy.deepcopy(body)
    for rows in (other.get("steps") or [], other.get("lane_installs") or []):
        for row in rows:
            if isinstance(row.get("seconds"), (int, float)):
                row["seconds"] += 0.01
    return other


def ref_for(raw: bytes, commit: str, label: str) -> dict:
    return {
        "schema": "lacuna-external-evidence-ref/1",
        "kind": "repro-fresh",
        "commit": commit,
        "label": label,
        "payload_sha256": sha(raw),
        "payload_bytes": len(raw),
        "payload_media_type": "application/json",
        "payload_in_tree": False,
        "meaning": "an index to evidence outside the tree; never evidence by itself",
    }


def agreement_packet(body: dict, raw: bytes) -> tuple[dict, bytes]:
    other = mutated_pair(body)
    other_raw = canon(other).encode()
    cmp = rr.compare([("first", body), ("second", other)])
    packet = {
        "schema": "lacuna-repeat-agreement-packet/1",
        "meaning": "the comparison is in the tree; both full payloads are "
        "content-addressed outside it",
        "payloads": [
            ref_for(raw, str(body.get("commit")), "first"),
            ref_for(other_raw, str(body.get("commit")), "second-synthetic-size-proxy"),
        ],
        "comparison": cmp,
    }
    return packet, canon(packet).encode()


def envelope(raw: bytes) -> tuple[dict, bytes]:
    packed = lzma.compress(raw, preset=9)
    obj = {
        "schema": "lacuna-repeat-evidence-envelope/1",
        "encoding": "base64",
        "compression": "xz",
        "payload_sha256": sha(raw),
        "payload_bytes": len(raw),
        "packed_bytes": len(packed),
        "payload": base64.b64encode(packed).decode(),
    }
    return obj, canon(obj).encode()


def exclusion_record(raw: bytes, commit: str) -> dict:
    """The sort of record an owner-gated exclusion would need. Rehearsal only."""
    return {
        "schema": "lacuna-owner-gated-exclusion/1",
        "decision": None,
        "kind": "repro-fresh",
        "commit": commit,
        "payload_sha256": sha(raw),
        "payload_bytes": len(raw),
        "state": "rehearsal only; no payload is excluded here",
        "required": "owner decision, explicit absence, content address, reversal path",
    }


def tombstones(root: Path) -> tuple[list[dict], int, int]:
    """Rehearse expiry of superseded lane-clone reports. No file is removed."""
    rows, freed, cost = [], 0, 0
    for rel in sorted(git_files(root)):
        if not rel.startswith("tests/fixtures/repro/fresh_clone_lanes_") or "43c0f17" in rel:
            continue
        raw = (root / rel).read_bytes()
        commit = subprocess.run(
            ["git", "log", "-1", "--format=%H", "--", rel],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout.strip()
        tomb = {
            "schema": "lacuna-expired-evidence-tombstone/1",
            "path": rel,
            "payload_sha256": sha(raw),
            "payload_bytes": len(raw),
            "last_commit_with_payload": commit,
            "state": "rehearsal only; expiry needs an owner decision and tests "
            "with synthetic fixtures",
        }
        rows.append({"path": rel, "bytes": len(raw), "tombstone_bytes": len(canon(tomb))})
        freed += len(raw)
        cost += len(canon(tomb))
    return rows, freed, cost


def owner_packet_compaction(root: Path) -> dict:
    raw = (root / OWNER_PACKETS).read_bytes()
    obj = json.loads(raw)
    compact = canon(obj).encode()
    pretty = (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()
    return {
        "path": OWNER_PACKETS,
        "pretty_json_bytes": len(pretty),
        "compact_json_bytes": len(compact),
        "bytes_freed": len(pretty) - len(compact),
        "applied_in_this_tree": raw == compact,
        "meaning": "whitespace alone; the parsed object is unchanged and no field is dropped",
    }


def budget(name: str, added: int, base: int, own: int, **kw) -> dict:
    final = base + own + added - kw.pop("freed", 0)
    return {
        "name": name,
        "added_bytes": added,
        "freed_bytes": base + own + added - final,
        "final_tree_bytes": final,
        "fits_limit": final <= LIMIT,
        "headroom_afterwards": LIMIT - final,
    } | kw


def build(root: Path, own_bytes: int = 0) -> dict:
    base, count = tree_bytes_without_artifact(root)
    raw = (root / PROXY).read_bytes()
    body = json.loads(raw)
    env_obj, env_raw = envelope(raw)
    packet, packet_raw = agreement_packet(body, raw)
    expired, expired_free, tomb_cost = tombstones(root)
    compaction = owner_packet_compaction(root)
    tree = base + own_bytes
    budgets = [
        budget("plain second payload in the tree", len(raw), base, own_bytes),
        budget(
            "second payload as a checksummed xz/base64 JSON envelope",
            len(env_raw),
            base,
            own_bytes,
            envelope_schema_bytes=len(env_raw),
            xz_payload_bytes=env_obj["packed_bytes"],
        ),
        budget(
            "external payload refs plus an in-tree agreement packet",
            len(packet_raw),
            base,
            own_bytes,
            packet_bytes=len(packet_raw),
        ),
        budget(
            "owner-gated exclusion of the new payload, with the same agreement packet",
            len(packet_raw) + len(canon(exclusion_record(raw, str(body.get("commit"))))),
            base,
            own_bytes,
            exclusion_record_bytes=len(canon(exclusion_record(raw, str(body.get("commit"))))),
        ),
        budget(
            "plain second payload after owner-gated expiry of superseded clone reports",
            len(raw) + tomb_cost,
            base,
            own_bytes,
            freed=expired_free,
            expired_reports={
                "count": len(expired),
                "bytes": sum(x["bytes"] for x in expired),
                "tombstone_bytes": sum(x["tombstone_bytes"] for x in expired),
                "paths": [x["path"] for x in expired],
            },
        ),
    ]
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "kind": "byte-budget rehearsal, not evidence of a run",
        "tree": {
            "limit_bytes": LIMIT,
            "files_counted": count,
            "bytes_without_this_artifact": base,
            "this_artifact_bytes": own_bytes,
            "tracked_bytes_as_designed": tree,
            "free_bytes_as_designed": LIMIT - tree,
        },
        "proxy": {
            "path": PROXY,
            "plain_bytes": len(raw),
            "sha256": sha(raw),
            "use": "size proxy only: it is the committed second attempt, "
            "not the missing first attempt",
        },
        "compaction_rehearsed": compaction,
        "budgets": budgets,
        "design": {
            "chosen_for_implementation_in_this_lane": "lossless compaction of the generated "
            "owner-packet JSON only",
            "sound_long_term_form": "external payload refs plus a reproducible "
            "in-tree agreement packet",
            "not_adopted": [
                "no raw scientific artifact is compacted",
                "no evidence file is expired or excluded",
                "the tree limit is not moved",
                "an external reference never makes repeated or repeated-agree true by itself",
            ],
            "required_invariants": [
                "payload bytes are content-addressed by SHA-256 and byte count",
                "absence from the tip is explicit and machine-readable",
                "the comparator output names agreement and disagreement, not only a count",
                "expiry or exclusion is owner-adopted, enumerated and reversible from git history",
                "tests that need a report use synthetic fixtures rather than "
                "reading expired evidence",
            ],
        },
    }


def artifact(root: Path = ROOT) -> dict:
    built = build(root, 0)
    for _ in range(10):
        size = len(canon(built).encode())
        if size == built["tree"]["this_artifact_bytes"]:
            return built
        built = build(root, size)
    raise RuntimeError("artifact size did not reach a fixed point")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        text = canon(artifact())
    except (RuntimeError, OSError, subprocess.CalledProcessError) as e:
        print(f"repeat-evidence-tree-design: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(text, end="")
        return 0
    path = ROOT / ART
    if args.check:
        same = path.is_file() and path.read_text() == text
        print("current: repeat-evidence tree byte budgets" if same else f"{ART} is stale")
        return 0 if same else 1
    path.write_text(text)
    print(f"wrote {ART}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
