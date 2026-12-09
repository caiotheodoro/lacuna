"""Byte headroom under the unchanged cap: exact measure, admission ladder, endgame reserve.

D370, post hoc, AI-written. Reads git and the working copy; writes nothing, applies
nothing, moves no cap and chooses no owner path. Three things the fits/does-not-fit gate
of `tree_size_owner_execution.py --integration-check` does not say:

measure   the bytes of a commit from its git objects (`git ls-tree -r -l`), beside the
          working copy's file sizes the other gates read, with every path where the two
          differ; links and submodules are named, never counted as zero in silence.
reserve   what the endgame's own records cost by precedent: for each record the endgame
          commands write, the largest record of that kind tracked at the commit. A
          precedent of this tree, not a forecast; registration lines are not priced.
admit     a fixed ladder for growth not yet committed: reject what the slim rules refuse;
          let endgame records spend the reserve; admit other growth only from headroom
          above the reserve; past that, price exact-byte compression (a process record
          may be compressed first under a registered decision) and leave everything
          else, externalization and cap moves included, to the owner. Nothing is applied.

`--check` exits 0 if every row is admitted and the measures agree, 1 on a measurement
finding, 3 if the cap would be crossed, 4 on a rejected file, 5 if growth outside the
endgame's records would spend the reserve. `--base REF` adds the exact byte ledger of
REF..commit by path and class.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from fnmatch import fnmatchcase
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402
import hygiene  # noqa: E402
import release_evidence as rel  # noqa: E402
import tree_size_owner_execution as tso  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "lacuna-byte-headroom/1"
REGULAR = {"100644", "100755"}
OBSERVATION = rel.rm.OBSERVATIONS_DIR + "/*/*.json"
# One record for each command of the endgame that writes one (the three
# `make release-evidence-run KIND=` lines and `make post-holder-record` of
# scripts/integration_endgame.py; tests/test_byte_headroom.py holds the counts to them).
ENDGAME_RECORDS = {
    **{
        kind: rel.KINDS[kind]["pattern"] for kind in ("repro-fresh", "dataset-profile", "rig-smoke")
    },
    "post-holder-observation": OBSERVATION,
}
EXIT = {"measurement": 1, "over_cap": 3, "rejected": 4, "reserve_spent": 5}


class Refused(Exception):
    pass


def git(root: Path, *args: str) -> bytes:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=120)
    if r.returncode:
        raise Refused(f"git {' '.join(args)}: {r.stderr.decode().strip()}")
    return r.stdout


def tree_rows(root: Path, ref: str) -> list[dict]:
    """Every entry of the commit's tree with the byte count git holds for its object."""
    out = []
    for raw in git(root, "ls-tree", "-r", "-l", "-z", ref).split(b"\0"):
        if not raw:
            continue
        meta, path = raw.decode().split("\t", 1)
        mode, kind, _, size = meta.split()
        out.append({"path": path, "mode": mode, "bytes": int(size) if kind == "blob" else None})
    return out


def limit_at(root: Path, ref: str) -> int:
    hits = tso.LINE.findall(git(root, "show", f"{ref}:{tso.HYGIENE}").decode())
    if len(hits) != 1:
        raise Refused(f"{ref}:{tso.HYGIENE} does not define MAX_TREE_BYTES exactly once")
    return int(hits[0].replace("_", ""))


def matches(path: str, pattern: str) -> bool:
    return fnmatchcase(path, pattern) and path.count("/") == pattern.count("/")


def endgame_record(path: str) -> bool:
    """A record of a run, or an observation at a holder."""
    return rel.path_class(path) == "record" or matches(path, OBSERVATION)


def reserve(rows: list[dict]) -> dict:
    parts = []
    for kind, pattern in ENDGAME_RECORDS.items():
        got = [r for r in rows if r["mode"] in REGULAR and matches(r["path"], pattern)]
        top = max(got, key=lambda r: (r["bytes"], r["path"]), default=None)
        parts.append(
            {
                "kind": kind,
                "pattern": pattern,
                "tracked_records": len(got),
                "largest_bytes": top["bytes"] if top else None,
                "largest_path": top["path"] if top else None,
            }
        )
    return {
        "basis": "largest tracked record of each kind, one of each; a replaced record is "
        "counted whole; precedent, not a forecast",
        "not_priced": "lines the records add to files that register them",
        "unpriced_kinds": [p["kind"] for p in parts if p["largest_bytes"] is None],
        "records": parts,
        "bytes": sum(p["largest_bytes"] or 0 for p in parts),
    }


def measure(root: Path, ref: str) -> dict:
    rows = tree_rows(root, ref)
    regular = [r for r in rows if r["mode"] in REGULAR]
    total, limit = sum(r["bytes"] for r in regular), limit_at(root, ref)
    return {
        "commit": git(root, "rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip(),
        "tree": git(root, "rev-parse", "--verify", f"{ref}^{{tree}}").decode().strip(),
        "files": len(regular),
        "bytes": total,
        "limit_bytes": limit,
        "headroom_bytes": limit - total,
        "not_regular_files": sorted(r["path"] for r in rows if r["mode"] not in REGULAR),
        "rows": rows,
    }


def working_copy(root: Path, head: dict) -> dict:
    """The file sizes the other byte gates read, held against the commit's objects."""
    blob = {r["path"]: r["bytes"] for r in head["rows"] if r["mode"] in REGULAR}
    seen = hygiene.git_files(root, "-co", "--exclude-standard")
    tracked = set(hygiene.git_files(root))
    differs, pending, tracked_bytes = [], [], 0
    for path in seen:
        p = root / path
        size = p.stat().st_size if p.is_file() and not p.is_symlink() else None
        if path in tracked:
            tracked_bytes += size or 0
            if size != blob.get(path):
                differs.append({"path": path, "commit_bytes": blob.get(path), "file_bytes": size})
        else:
            pending.append({"path": path, "bytes": size or 0, "regular": size is not None})
    for path in sorted(set(blob) - tracked):
        differs.append({"path": path, "commit_bytes": blob[path], "file_bytes": None})
    return {
        "tracked_file_bytes": tracked_bytes,
        "tracked_minus_commit_bytes": tracked_bytes - head["bytes"],
        "differs_from_commit": differs,
        "untracked_visible": pending,
        "visible_bytes": tracked_bytes + sum(x["bytes"] for x in pending),
    }


def ledger(root: Path, base: str, head: dict) -> dict:
    """REF..commit by path: the deltas sum to the difference of the two trees exactly."""
    old = measure(root, base)
    a = {r["path"]: r["bytes"] for r in old["rows"] if r["mode"] in REGULAR}
    b = {r["path"]: r["bytes"] for r in head["rows"] if r["mode"] in REGULAR}
    frozen = egp.frozen_paths(root)
    moved, classes = [], {}
    for path in sorted(set(a) | set(b)):
        delta = b.get(path, 0) - a.get(path, 0)
        if a.get(path) == b.get(path):
            continue
        change = "added" if path not in a else "removed" if path not in b else "resized"
        moved.append({"path": path, "change": change, "delta_bytes": delta})
        part = classes.setdefault(egp.class_of(path, frozen), {"files": 0, "delta_bytes": 0})
        part["files"] += 1
        part["delta_bytes"] += delta
    total = sum(m["delta_bytes"] for m in moved)
    if total != head["bytes"] - old["bytes"]:
        raise Refused("the ledger does not sum to the difference of the two trees")
    return {
        "base": old["commit"],
        "base_bytes": old["bytes"],
        "base_files": old["files"],
        "base_headroom_bytes": old["headroom_bytes"],
        "base_reserve_bytes": reserve(old["rows"])["bytes"],
        "cap_moved_bytes": head["limit_bytes"] - old["limit_bytes"],
        "delta_bytes": total,
        "grown_bytes": sum(m["delta_bytes"] for m in moved if m["delta_bytes"] > 0),
        "shrunk_bytes": -sum(m["delta_bytes"] for m in moved if m["delta_bytes"] < 0),
        "by_class": dict(sorted(classes.items(), key=lambda kv: -kv[1]["delta_bytes"])),
        "paths": sorted(moved, key=lambda m: (-m["delta_bytes"], m["path"])),
    }


def exact_compression(root: Path, path: str) -> dict | None:
    """The exact-byte envelope price of one plain evidence JSON file, or None."""
    if Path(path).suffix not in tso.COMPRESSION_SCHEMAS or not egp.evidence_path(path):
        return None
    if path.startswith(tso.COMPRESSION_NEVER) or path in egp.frozen_paths(root):
        return None
    try:
        row = tso.compression_file_row(root, path)
    except (egp.PolicyError, tso.Refused, UnicodeDecodeError):
        return None
    return row if row["net_bytes_freed_before_registration"] > 0 else None


def admission(root: Path, head: dict, work: dict, held: int, outside: list[str]) -> dict:
    rows = []
    for d in work["differs_from_commit"]:
        delta = (d["file_bytes"] or 0) - (d["commit_bytes"] or 0)
        rows.append({"path": d["path"], "bytes": delta, "state": "tracked, changed"})
    for u in work["untracked_visible"]:
        rows.append({"path": u["path"], "bytes": u["bytes"], "state": "untracked"})
    for name in outside:
        p = Path(name)
        if not p.exists():
            raise Refused(f"pending input does not exist: {name}")
        files = sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]
        size = sum(x.stat().st_size for x in files)
        rows.append(
            {"path": name, "bytes": size, "state": "outside the checkout", "files": len(files)}
        )
    for r in rows:
        inside = r["state"] != "outside the checkout"
        present = inside and (root / r["path"]).exists()
        r["slim_findings"] = hygiene.slim_findings(root, [r["path"]]) if present else []
        r["endgame_evidence"] = inside and endgame_record(r["path"])
    # A file that registers records (the log, a generated page) spends the reserve only
    # beside a record: the same rule as an evidence-only commit. Alone it is other growth.
    if any(r["endgame_evidence"] for r in rows):
        for r in rows:
            if r["state"] != "outside the checkout" and rel.path_class(r["path"]):
                r["endgame_evidence"] = True
    growth = sum(r["bytes"] for r in rows)
    other = sum(r["bytes"] for r in rows if not r["endgame_evidence"])
    spendable = head["headroom_bytes"] - held
    other_fits = other <= max(spendable, 0)
    for r in rows:
        if r["slim_findings"]:
            r["verdict"] = "reject"
        elif r["endgame_evidence"]:
            r["verdict"] = "admit_from_reserve"
        elif other_fits or r["bytes"] <= 0:
            r["verdict"] = "admit"
        else:
            c = exact_compression(root, r["path"]) if r["state"] == "untracked" else None
            process = c is not None and c["class"] == "process_evidence"
            r["verdict"] = "compress_first" if process else "owner_path"
            if c:
                r["exact_compression"] = {
                    k: c[k]
                    for k in (
                        "class",
                        "compressed_envelope_bytes",
                        "net_bytes_freed_before_registration",
                    )
                }
    after = head["headroom_bytes"] - growth
    saved = sum(
        r["exact_compression"]["net_bytes_freed_before_registration"]
        for r in rows
        if r["verdict"] == "compress_first"
    )
    verdict = (
        "rejected"
        if any(r["verdict"] == "reject" for r in rows)
        else "over_cap"
        if after < 0
        else "reserve_spent"
        if not other_fits and other > 0
        else "admitted"
    )
    return {
        "verdict": verdict,
        "growth_bytes": growth,
        "endgame_evidence_bytes": growth - other,
        "other_growth_bytes": other,
        "spendable_above_reserve_bytes": spendable,
        "headroom_after_growth_bytes": after,
        "overflow_bytes": max(0, -after),
        "other_growth_if_process_rows_compressed_bytes": other - saved,
        "ladder": [
            "reject: a file the slim rules refuse is never priced as admissible",
            "admit_from_reserve: a record of the endgame, and beside one the files "
            "that register it",
            "admit: other growth, while all of it fits in headroom above the reserve",
            "compress_first: a process record with a positive exact-byte envelope; the "
            "compaction is registered under a decision before the record is admitted",
            "owner_path: compression of scientific or release evidence, external "
            "substitution, tombstones, expiry and a cap move are the owner's; "
            f"`python {tso.SELF} --owner-packet` prices them and nothing here applies one",
        ],
        "rows": rows,
    }


def report(root: Path = ROOT, ref: str = "HEAD", base: str | None = None, pending=()) -> dict:
    head = measure(root, ref)
    at_head = head["commit"] == git(root, "rev-parse", "HEAD").decode().strip()
    if pending and not at_head:
        raise Refused("pending growth is priced on the working copy's own commit only")
    held = reserve(head["rows"])
    out = {
        "schema": SCHEMA,
        "chosen": None,
        "measure": {k: v for k, v in head.items() if k != "rows"},
        "endgame_reserve": held,
        "spendable_above_reserve_bytes": head["headroom_bytes"] - held["bytes"],
    }
    findings = [f"{p}: in the commit and not a regular file" for p in head["not_regular_files"]]
    if at_head:
        work = working_copy(root, head)
        out["working_copy"] = work
        out["admission"] = admission(root, head, work, held["bytes"], list(pending))
        clean = not work["differs_from_commit"] and not work["untracked_visible"]
        if clean and work["visible_bytes"] != head["bytes"]:
            findings.append("a clean working copy and its commit disagree in bytes")
    else:
        out["admission"] = admission(
            root, head, {"differs_from_commit": [], "untracked_visible": []}, held["bytes"], []
        )
    if base:
        out["ledger"] = ledger(root, base, head)
        if out["ledger"]["cap_moved_bytes"]:
            findings.append(
                f"MAX_TREE_BYTES differs from {base}; `--audit-movement` of {tso.SELF} "
                "says whether an owner's entry authorizes it"
            )
    if head["headroom_bytes"] < 0:
        findings.append("the commit is above the cap")
    out["findings"] = findings
    out["verdict"] = "measurement" if findings else out["admission"]["verdict"]
    return out


def text(r: dict) -> str:
    m, a, h = r["measure"], r["admission"], r["endgame_reserve"]
    lines = [
        f"commit {m['commit'][:12]}: {m['bytes']} bytes in {m['files']} files; cap "
        f"{m['limit_bytes']}; headroom {m['headroom_bytes']}",
        f"endgame reserve {h['bytes']} ({h['basis']}); spendable above it "
        f"{r['spendable_above_reserve_bytes']}",
    ]
    lines += [f"  {p['kind']}: {p['largest_bytes']} ({p['largest_path']})" for p in h["records"]]
    if "working_copy" in r:
        w = r["working_copy"]
        lines.append(
            f"working copy: {len(w['differs_from_commit'])} tracked paths differ from the "
            f"commit, {len(w['untracked_visible'])} untracked; visible {w['visible_bytes']} bytes"
        )
    if "ledger" in r:
        g = r["ledger"]
        lines.append(
            f"since {g['base'][:12]}: {g['delta_bytes']:+d} bytes (+{g['grown_bytes']} "
            f"-{g['shrunk_bytes']}) in {len(g['paths'])} paths; headroom was "
            f"{g['base_headroom_bytes']}"
        )
        lines += [f"  {v['delta_bytes']:+d} {k} ({v['files']})" for k, v in g["by_class"].items()]
    lines += [f"  {x['verdict']}: {x['path']} {x['bytes']:+d}" for x in a["rows"]]
    lines += ["finding: " + f for f in r["findings"]]
    lines.append(
        f"{r['verdict']}: growth {a['growth_bytes']} (endgame records "
        f"{a['endgame_evidence_bytes']}, other {a['other_growth_bytes']}); headroom after "
        f"{a['headroom_after_growth_bytes']}; nothing chosen or applied"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--ref", default="HEAD")
    p.add_argument("--base", help="add the byte ledger of BASE..ref")
    p.add_argument("--pending", action="append", default=[], help="growth outside the checkout")
    p.add_argument("--json", action="store_true")
    p.add_argument("--check", action="store_true", help="exit by the verdict")
    a = p.parse_args(argv)
    try:
        r = report(ROOT, a.ref, a.base, a.pending)
    except (Refused, tso.Refused, egp.PolicyError, subprocess.SubprocessError, OSError) as e:
        print(f"byte-headroom: {e}", file=sys.stderr)
        return 1
    print(json.dumps(r, indent=1, sort_keys=True) if a.json else text(r))
    return EXIT.get(r["verdict"], 0) if a.check else 0


if __name__ == "__main__":
    sys.exit(main())
