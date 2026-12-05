#!/usr/bin/env python3
"""Executable owner package for the tracked-tree byte limit (D273).

Usage: `--json` prints the measured plan; `--candidate ID` one candidate; `--pending PATH`
adds bytes that must still fit; `--self-test` runs negative controls. Removal candidates
are alternatives, never a recommendation and never additive where they overlap. Nothing is
chosen. An apply needs `--decision N --owner NAME --yes`; the entry must name the choice
and this script, say the owner decided, and not say the owner has not read it. No network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HYGIENE = "scripts/hygiene.py"
LOG = "docs/DECISIONS.md"
FROZEN_RECORD = "tests/fixtures/frozen-sha256.json"
SELF = "scripts/tree_size_owner_decision.py"


class PackageError(Exception):
    pass


# Typed alternatives; every byte, overlap, reference and consequence count is measured.
CANDIDATES = [
    {
        "id": "episodes-jsonl",
        "prefix": "artifacts/episodes/",
        "suffix": ".jsonl",
        "kind": "episode-level run payloads",
        "if_removed": "episode-level audit reads the external copy; the slim tree keeps summaries",
        "regeneration": "not a byte-for-byte regeneration of the original runs",
    },
    {
        "id": "episodes-all",
        "prefix": "artifacts/episodes/",
        "suffix": "",
        "kind": "episode payloads, receipts and side records",
        "if_removed": "the whole episode evidence directory is outside the slim tree",
        "regeneration": "not a byte-for-byte regeneration of the original runs",
    },
    {
        "id": "floor-report",
        "paths": ["artifacts/floor/report.json"],
        "kind": "generated floor report",
        "if_removed": "floor tables, cards and tests that pin it need the copy or a rebuild",
        "regeneration": "reproducible in principle by the floor commands, at processor cost",
    },
    {
        "id": "robustness-json",
        "prefix": "artifacts/robustness/",
        "suffix": ".json",
        "kind": "generated robustness records",
        "if_removed": "post hoc audit, paper and card inputs are external or must be rebuilt",
        "regeneration": "reproducible in principle by their own commands, at processor cost",
    },
    {
        "id": "repro-fixtures-json",
        "prefix": "tests/fixtures/repro/",
        "suffix": ".json",
        "kind": "test and reproduction fixture records",
        "if_removed": "tests that compare pinned records need the copy or regenerated fixtures",
        "regeneration": "mixed: generated fixtures and records of particular runs",
    },
]
LIMIT_EXAMPLES = (64_000_000, 65_000_000, 68_000_000, 72_000_000, 80_000_000)
CONTROL_NAMES = (
    "byte accounting in a toy git tree, including an empty file",
    "a candidate touching a frozen path is blocked",
    "overlapping candidates are alternatives and their bytes are never summed",
    "a limit edit rewrites only the limit line and never removes content",
    "an AI-written owner-unread entry does not authorize apply",
)


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root)


def tracked_rows(root: Path) -> list[dict]:
    out = git(root, "ls-files", "-z")
    rows = []
    for raw in sorted(x for x in out.split(b"\0") if x):
        rel = raw.decode()
        path = root / rel
        if path.is_file() and not path.is_symlink():
            rows.append({"path": rel, "bytes": path.stat().st_size})
    return rows


def read_limit(root: Path) -> int:
    hits = re.findall(r"(?m)^MAX_TREE_BYTES = ([0-9_]+)$", (root / HYGIENE).read_text())
    if len(hits) != 1:
        raise PackageError(f"{HYGIENE} does not define MAX_TREE_BYTES exactly once")
    return int(hits[0].replace("_", ""))


def frozen_paths(root: Path) -> set[str]:
    return set(json.loads((root / FROZEN_RECORD).read_text()).get("sha256", {}))


def match(candidate: dict, rel: str) -> bool:
    if "paths" in candidate:
        return rel in candidate["paths"]
    return rel.startswith(candidate["prefix"]) and rel.endswith(candidate["suffix"])


def blocked_paths(paths: list[str], frozen: set[str]) -> list[str]:
    return sorted(set(paths) & frozen)


def exact_references(root: Path, rows: list[dict], targets: list[str]) -> dict[str, list[str]]:
    """Exact path-string references only; globs and constructed paths are not counted."""
    refs: dict[str, list[str]] = {t: [] for t in targets}
    for row in rows:
        rel = row["path"]
        try:
            data = (root / rel).read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue
        try:
            text = data.decode()
        except UnicodeDecodeError:
            continue
        for target in targets:
            if target != rel and target in text:
                refs[target].append(rel)
    return {k: sorted(v) for k, v in refs.items() if v}


def reference_summary(refs: dict[str, list[str]]) -> dict:
    files = sorted({x for xs in refs.values() for x in xs})
    by_area: dict[str, int] = {}
    for rel in files:
        top = rel.split("/", 1)[0] if "/" in rel else "(root)"
        by_area[top] = by_area.get(top, 0) + 1
    return {
        "target_files_with_exact_references": len(refs),
        "referring_files": len(files),
        "referring_files_by_area": dict(sorted(by_area.items())),
        "exact_references": refs,
        "not_counted": "glob patterns, constructed paths, and prose naming only a directory",
    }


def overlaps(parts: list[dict]) -> list[dict]:
    out = []
    for i, a in enumerate(parts):
        aa = {x["path"]: x["bytes"] for x in a["file_rows"]}
        for b in parts[i + 1 :]:
            both = set(aa) & {x["path"] for x in b["file_rows"]}
            if both:
                out.append(
                    {
                        "a": a["id"],
                        "b": b["id"],
                        "files": len(both),
                        "bytes": sum(aa[x] for x in both),
                        "rule": "choose at most one; overlap bytes are never summed",
                    }
                )
    return out


def pending_bytes(paths: list[str] | None) -> dict | None:
    if not paths:
        return None
    rows = []
    for name in paths:
        path = Path(name)
        if not path.exists():
            raise PackageError(f"pending input does not exist: {name}")
        files = sorted(x for x in path.rglob("*") if x.is_file()) if path.is_dir() else [path]
        rows.append(
            {"input": str(path), "files": len(files), "bytes": sum(x.stat().st_size for x in files)}
        )
    return {"inputs": rows, "bytes": sum(x["bytes"] for x in rows)}


def hash_holders(root: Path, rows: list[dict], rel: str) -> list[str]:
    data = (root / rel).read_bytes()
    needles = (hashlib.sha256(data).hexdigest().encode(), git(root, "hash-object", rel).strip())
    found = []
    for row in rows:
        if row["path"] != rel:
            try:
                other = (root / row["path"]).read_bytes()
            except OSError:
                continue
            if any(n in other for n in needles):
                found.append(row["path"])
    return sorted(found)


def candidate_part(
    root: Path,
    rows: list[dict],
    frozen: set[str],
    total: int,
    limit: int,
    pend: dict | None,
    c: dict,
) -> dict:
    file_rows = [r for r in rows if match(c, r["path"])]
    paths = [x["path"] for x in file_rows]
    outside = [r for r in rows if r["path"] not in set(paths)]
    refs = exact_references(root, outside, paths)
    closed = blocked_paths(paths, frozen)
    size = sum(x["bytes"] for x in file_rows)
    return {
        **{k: c[k] for k in ("id", "kind", "if_removed", "regeneration")},
        "files": len(file_rows),
        "bytes": size,
        "new_headroom_bytes": limit - (total - size),
        "headroom_after_pending_bytes": None
        if pend is None
        else limit - (total - size) - pend["bytes"],
        "frozen_intersection": closed,
        "blocked": bool(closed),
        "file_rows": file_rows,
        "references": reference_summary(refs),
    }


def build(
    root: Path = ROOT, pending: list[str] | None = None, extra_limits: list[int] | None = None
) -> dict:
    rows = tracked_rows(root)
    total = sum(r["bytes"] for r in rows)
    limit = read_limit(root)
    frozen = frozen_paths(root)
    frozen_rows = [r for r in rows if r["path"] in frozen]
    pend = pending_bytes(pending)
    parts = [candidate_part(root, rows, frozen, total, limit, pend, c) for c in CANDIDATES]
    holders = hash_holders(root, rows, HYGIENE)
    limits = sorted(set(LIMIT_EXAMPLES) | set(extra_limits or ()))
    limit_rows = [
        {
            "bytes": n,
            "delta_from_current": n - limit,
            "headroom_after_move": n - total,
            "headroom_after_pending": None if pend is None else n - total - pend["bytes"],
            "files_removed": 0,
            "content_bytes_removed": 0,
            "direct_hash_holders_of_hygiene": holders,
            "refused_if_below_tree": n < total,
        }
        for n in limits
    ]
    return {
        "package": "tree-size-limit-owner-decision",
        "decision_open": "D273 leaves removal or movement of the limit to the owner",
        "chosen": None,
        "counting_rule": "regular files listed by git ls-files and present in the work tree",
        "tree": {
            "files": len(rows),
            "bytes": total,
            "limit_bytes": limit,
            "headroom_bytes": limit - total,
            "pending": pend,
            "headroom_after_pending_bytes": None if pend is None else limit - total - pend["bytes"],
        },
        "closed_to_removal": {
            "files": len(frozen_rows),
            "bytes": sum(r["bytes"] for r in frozen_rows),
            "rule": "paths pinned in tests/fixtures/frozen-sha256.json are never candidates",
        },
        "largest_files": sorted(rows, key=lambda r: (-r["bytes"], r["path"]))[:20],
        "candidates": parts,
        "candidate_overlaps": overlaps(parts),
        "limit_options": limit_rows,
        "negative_controls": list(CONTROL_NAMES),
        "exactness_limits": [
            "references are exact path strings only",
            "processor time and release-storage cost are not measured here",
            "a pending file is measured only with --pending; absence is not zero",
        ],
    }


def public(part: dict) -> dict:
    out = dict(part)
    out["paths"] = [x["path"] for x in out.pop("file_rows")]
    return out


def printable(plan: dict) -> dict:
    out = dict(plan)
    out["candidates"] = [public(c) for c in plan["candidates"]]
    return out


def text(plan: dict) -> str:
    t = plan["tree"]
    lines = [
        f"tree: {t['bytes']} bytes in {t['files']} files; limit {t['limit_bytes']}; "
        f"headroom {t['headroom_bytes']}",
        "pending: not measured (pass --pending; absence is not zero)"
        if t["pending"] is None
        else f"pending: {t['pending']['bytes']} bytes; headroom after it "
        f"{t['headroom_after_pending_bytes']}",
        f"closed to removal: {plan['closed_to_removal']['bytes']} bytes in "
        f"{plan['closed_to_removal']['files']} frozen-pinned files",
        "candidates (alternatives; overlaps are never additive):",
    ]
    for c in plan["candidates"]:
        lines.append(
            f"  {c['id']}: {c['bytes']} bytes, {c['files']} files; headroom after removal "
            f"{c['new_headroom_bytes']}; exact-reference files "
            f"{c['references']['referring_files']}; {c['kind']}"
        )
    lines.append("limit examples (no content leaves; no recommendation):")
    for row in plan["limit_options"]:
        lines.append(
            f"  {row['bytes']}: delta {row['delta_from_current']}, "
            f"headroom {row['headroom_after_move']}"
        )
    lines.append("nothing is chosen; --self-test runs the negative controls")
    return "\n".join(lines)


def entry(root: Path, number: int) -> str:
    hit = re.search(
        rf"(?ms)^\*\*D{number}\. .*?(?=^\*\*D[1-9][0-9]*\. |\Z)", (root / LOG).read_text()
    )
    if not hit:
        raise PackageError(f"{LOG} has no entry D{number}")
    return hit.group(0)


def authorize(root: Path, decision: int | None, owner: str | None, choice: str, yes: bool) -> None:
    if decision is None or not owner or not yes:
        raise PackageError("apply needs --decision N, --owner NAME and --yes")
    body = entry(root, decision)
    if "owner has not read it" in body:
        raise PackageError(f"D{decision} says the owner has not read it")
    if "owner decided" not in body.lower() and "owner decides" not in body.lower():
        raise PackageError(f"D{decision} does not say the owner decided")
    if choice not in body or SELF not in body or owner not in body:
        raise PackageError(f"D{decision} does not name {choice}, {SELF} and the owner")


def require_clean(root: Path) -> None:
    if git(root, "status", "--porcelain").strip():
        raise PackageError("apply requires a clean work tree")


def apply_removal(
    root: Path, cid: str, decision: int | None, owner: str | None, yes: bool
) -> list[str]:
    require_clean(root)
    plan = build(root)
    found = [c for c in plan["candidates"] if c["id"] == cid]
    if not found:
        raise PackageError(f"unknown removal candidate {cid}")
    c = found[0]
    authorize(root, decision, owner, cid, yes)
    if c["blocked"]:
        raise PackageError(f"{cid} names frozen-pinned files")
    for row in c["file_rows"]:
        (root / row["path"]).unlink(missing_ok=True)
    return [x["path"] for x in c["file_rows"]]


def limit_edit(text: str, new: int) -> str:
    hits = re.findall(r"(?m)^MAX_TREE_BYTES = ([0-9_]+)$", text)
    if len(hits) != 1:
        raise PackageError("limit line is not present exactly once")
    old = f"MAX_TREE_BYTES = {hits[0]}"
    return text.replace(old, f"MAX_TREE_BYTES = {new:_}", 1)


def apply_limit(root: Path, new: int, decision: int | None, owner: str | None, yes: bool) -> int:
    require_clean(root)
    authorize(root, decision, owner, str(new), yes)
    old = read_limit(root)
    total = sum(r["bytes"] for r in tracked_rows(root))
    if new < total:
        raise PackageError(f"limit {new} is below the tracked tree's {total} bytes")
    path = root / HYGIENE
    path.write_text(limit_edit(path.read_text(), new))
    return old


def self_test() -> list[str]:
    """Negative controls; no repository file is touched."""
    done = []
    with tempfile.TemporaryDirectory() as td:
        toy = Path(td)
        subprocess.run(["git", "init", "-q"], cwd=toy, check=True)
        (toy / "empty").write_bytes(b"")
        (toy / "x").write_bytes(b"x" * 17)
        subprocess.run(["git", "add", "."], cwd=toy, check=True, stdout=subprocess.DEVNULL)
        rows = tracked_rows(toy)
        assert [(r["path"], r["bytes"]) for r in rows] == [("empty", 0), ("x", 17)]
    done.append(CONTROL_NAMES[0])

    paths = ["ok", "artifacts/study5/confirm.json"]
    assert blocked_paths(paths, {"artifacts/study5/confirm.json"}) == [
        "artifacts/study5/confirm.json"
    ]
    done.append(CONTROL_NAMES[1])

    a = {"id": "a", "file_rows": [{"path": "x", "bytes": 3}, {"path": "y", "bytes": 5}]}
    b = {"id": "b", "file_rows": [{"path": "y", "bytes": 5}]}
    assert overlaps([a, b])[0]["bytes"] == 5
    done.append(CONTROL_NAMES[2])

    before = "x\nMAX_TREE_BYTES = 64_000_000\ny\n"
    after = limit_edit(before, 65_000_000)
    assert after == "x\nMAX_TREE_BYTES = 65_000_000\ny\n" and after.count("65_000_000") == 1
    done.append(CONTROL_NAMES[3])

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / LOG).parent.mkdir()
        (root / LOG).write_text("**D1. x.** the owner has not read it.\n")
        try:
            authorize(root, 1, "owner", "x", True)
        except PackageError as e:
            assert "has not read" in str(e)
        else:
            raise AssertionError("owner-unread entry authorized apply")
    done.append(CONTROL_NAMES[4])
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print the whole measured plan as JSON")
    ap.add_argument("--candidate", help="print one removal candidate as JSON")
    ap.add_argument(
        "--pending", action="append", help="file or directory whose bytes must still fit"
    )
    ap.add_argument("--limit", type=int, action="append", default=[], help="add a limit value")
    ap.add_argument("--self-test", action="store_true", help="run negative controls; write nothing")
    ap.add_argument(
        "--apply-remove", metavar="ID", help="remove a candidate after owner authorization"
    )
    ap.add_argument(
        "--apply-limit",
        metavar="N",
        type=int,
        help="write MAX_TREE_BYTES=N after owner authorization",
    )
    ap.add_argument("--decision", type=int, help="decision entry that authorizes an apply")
    ap.add_argument("--owner", help="owner name required by an apply")
    ap.add_argument("--yes", action="store_true", help="required by an apply")
    args = ap.parse_args(argv)
    try:
        if args.self_test:
            for line in self_test():
                print(f"control held: {line}")
            return 0
        if args.apply_remove:
            paths = apply_removal(ROOT, args.apply_remove, args.decision, args.owner, args.yes)
            print(f"removed {len(paths)} files for {args.apply_remove}; inspect, test and commit")
            return 0
        if args.apply_limit is not None:
            old = apply_limit(ROOT, args.apply_limit, args.decision, args.owner, args.yes)
            print(f"MAX_TREE_BYTES {old} -> {args.apply_limit}; inspect, test and commit")
            return 0
        plan = build(ROOT, args.pending, args.limit)
        if args.candidate:
            found = [c for c in printable(plan)["candidates"] if c["id"] == args.candidate]
            if not found:
                raise PackageError(f"unknown candidate {args.candidate}")
            print(json.dumps(found[0], indent=1, sort_keys=True) + "\n")
        elif args.json:
            print(json.dumps(printable(plan), indent=1, sort_keys=True) + "\n")
        else:
            print(text(plan))
        return 0
    except (PackageError, subprocess.CalledProcessError, OSError) as e:
        print(f"tree-size-owner-decision: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
