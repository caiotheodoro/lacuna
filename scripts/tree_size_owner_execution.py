#!/usr/bin/env python3
"""Executable owner package for the tracked-tree byte limit (D279). Nothing is chosen.

Wave-15 evidence is in `tests/fixtures/repro/tree_size_owner_evidence.json`; the present
checkout is measured at each invocation. `--pending PATH` prices growth that must fit.
Apply needs a clean tree, `--decision N --owner NAME --yes`, and an owner-decided entry
naming the choice, this script and the owner. `--rehearse` exercises apply, pre-commit
restore and post-commit revert in a removed clone. `--rollback-command ID` prints the
exact pre-commit restore command. No network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = "scripts/tree_size_owner_execution.py"
LOG = "docs/DECISIONS.md"
HYGIENE = "scripts/hygiene.py"
EVIDENCE = "tests/fixtures/repro/tree_size_owner_evidence.json"
LINE = re.compile(r"(?m)^MAX_TREE_BYTES = ([0-9_]+)$")
CANDIDATES = [
    (
        "episodes-jsonl",
        "artifacts/episodes/",
        ".jsonl",
        "episode payloads; run outputs leave the slim tree",
    ),
    ("episodes-all", "artifacts/episodes/", "", "all episode evidence; overlaps episodes-jsonl"),
    (
        "floor-report",
        "",
        "artifacts/floor/report.json",
        "generated floor report; floor outputs must be rebuilt or external",
    ),
    (
        "robustness-json",
        "artifacts/robustness/",
        ".json",
        "generated robustness records; post hoc inputs must be rebuilt or external",
    ),
    (
        "repro-fixtures-json",
        "tests/fixtures/repro/",
        ".json",
        "reproduction fixtures; checks needing them must be rebuilt, changed or external",
    ),
]
LIMITS = (64_000_000, 65_000_000, 68_000_000, 72_000_000, 80_000_000)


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


def limit(root: Path) -> int:
    hit = LINE.findall((root / HYGIENE).read_text())
    if len(hit) != 1:
        raise Refused(f"{HYGIENE} does not define MAX_TREE_BYTES exactly once")
    return int(hit[0].replace("_", ""))


def frozen(root: Path) -> set[str]:
    return set(json.loads((root / "tests/fixtures/frozen-sha256.json").read_text())["sha256"])


def match(c: tuple, rel: str) -> bool:
    return rel == c[2] if not c[1] else rel.startswith(c[1]) and rel.endswith(c[2])


def carry_accounting(root: Path, carries: list[dict], rs: list[dict]) -> dict:
    """Price only carry records not already in the tracked tree.

    A foretold carry is future growth only while its exact bytes are absent. Once the
    record is committed, its bytes are already inside `tree.bytes`; adding its rehearsal
    size again double-counts it (the wave-16 verifier's B1). A same-named observation
    with other bytes is refused rather than priced as either presence or growth.
    """
    rows_out = []
    for x in carries:
        name = f"{x['run']}.json"
        exact, wrong = [], []
        for r in rs:
            rel = r["path"]
            if not rel.startswith("artifacts/release/observations/") or Path(rel).name != name:
                continue
            digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
            (exact if digest == x["sha256"] else wrong).append(rel)
        if wrong:
            raise Refused(
                f"tracked observation for run {x['run']} does not match the foretold carry: "
                + ", ".join(wrong)
            )
        rows_out.append(
            {
                "run": x["run"],
                "sha256": x["sha256"],
                "bytes": x["bytes"],
                "state": "present" if exact else "absent",
                "incremental_bytes": 0 if exact else x["bytes"],
                "paths": exact,
            }
        )
    listed = sum(x["bytes"] for x in rows_out)
    present = sum(x["bytes"] for x in rows_out if x["state"] == "present")
    return {
        "carries": rows_out,
        "listed_bytes": listed,
        "present_bytes": present,
        "incremental_bytes": listed - present,
    }


def build(root: Path = ROOT, pending: list[str] = (), extra: list[int] = ()) -> dict:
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
    carries = carry_accounting(root, ev["carries"], rs)
    carry = carries["incremental_bytes"]
    growth = carry + pend
    fz, parts = frozen(root), []
    for c in CANDIDATES:
        got = [r for r in rs if match(c, r["path"])]
        paths = [r["path"] for r in got]
        size = sum(r["bytes"] for r in got)
        new = lim - (total - size)
        parts.append(
            {
                "id": c[0],
                "consequence": c[3],
                "files": len(got),
                "bytes": size,
                "paths": paths,
                "frozen_intersection": sorted(set(paths) & fz),
                "new_headroom_bytes": new,
                "headroom_after_growth_bytes": new - growth,
                "apply": f"python {SELF} --apply-remove {c[0]} --decision N --owner NAME --yes",
                "rollback_before_commit": (
                    f"python {SELF} --rollback-command {c[0]} prints the exact git restore command"
                ),
                "rollback_after_commit": (
                    "git revert --no-edit the commit that applied it; "
                    "generated records are then remade by their own commands"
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
                    {
                        "a": a["id"],
                        "b": b["id"],
                        "files": len(both),
                        "rule": "alternatives; overlap is never summed",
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
        },
        "wave15_final_evidence": ev["wave15_final"],
        "rejected_lane_evidence": ev["rejected_lanes"],
        "growth": {
            "foretold_carry_bytes": carry,
            "foretold_carry_listed_bytes": carries["listed_bytes"],
            "foretold_carry_present_bytes": carries["present_bytes"],
            "foretold_carries": carries["carries"],
            "pending_bytes": pend,
            "pending": pins,
            "total_bytes": growth,
            "headroom_after_it_bytes": lim - total - growth,
        },
        "candidates": parts,
        "candidate_overlaps": overlaps,
        "limit_options": limits,
        "rehearsal": f"python {SELF} --rehearse",
    }


def text(plan: dict) -> str:
    t, g = plan["tree"], plan["growth"]
    out = [
        f"tree {t['bytes']} bytes; limit {t['limit_bytes']}; headroom {t['headroom_bytes']}",
        (
            f"growth {g['total_bytes']} bytes ({g['foretold_carry_bytes']} foretold carries, "
            f"{g['pending_bytes']} pending; {g['foretold_carry_present_bytes']} carry bytes "
            f"already present at zero incremental cost); headroom after it "
            f"{g['headroom_after_it_bytes']}"
        ),
        "candidates are alternatives; nothing is chosen:",
    ]
    out += [
        (
            f"  {c['id']}: {c['bytes']} bytes, {c['files']} files; "
            f"headroom {c['new_headroom_bytes']}; after growth {c['headroom_after_growth_bytes']}"
        )
        for c in plan["candidates"]
    ]
    out += [
        (
            f"limit {x['bytes']}: no content removed; "
            f"headroom after growth {x['headroom_after_growth_bytes']}"
        )
        for x in plan["limit_options"]
    ]
    return "\n".join(out)


def entry(root: Path, n: int) -> str:
    hit = re.search(rf"(?ms)^\*\*D{n}\. .*?(?=^\*\*D[1-9][0-9]*\. |\Z)", (root / LOG).read_text())
    if not hit:
        raise Refused(f"{LOG} has no entry D{n}")
    return hit.group(0)


def authorize(root: Path, decision: int | None, owner: str | None, choice: str, yes: bool) -> None:
    if decision is None or not owner or not yes:
        raise Refused("apply needs --decision N, --owner NAME and --yes")
    body = entry(root, decision)
    if "owner has not read it" in body:
        raise Refused("the entry says the owner has not read it")
    if "owner decided" not in body.lower() and "owner decides" not in body.lower():
        raise Refused("the entry does not say the owner decided")
    if choice not in body or SELF not in body or owner not in body:
        raise Refused("the entry does not name the choice, this script and the owner")


def candidate(root: Path, cid: str) -> dict:
    found = [c for c in build(root)["candidates"] if c["id"] == cid]
    if not found:
        raise Refused(f"unknown removal candidate {cid}")
    if found[0]["frozen_intersection"]:
        raise Refused(f"{cid} names frozen-pinned files")
    return found[0]


def clean(root: Path) -> None:
    if git(root, "status", "--porcelain").strip():
        raise Refused("apply requires a clean work tree")


def apply_remove(
    root: Path, cid: str, decision: int | None, owner: str | None, yes: bool
) -> list[str]:
    clean(root)
    c = candidate(root, cid)
    authorize(root, decision, owner, cid, yes)
    for rel in c["paths"]:
        (root / rel).unlink(missing_ok=True)
    return c["paths"]


def limit_edit(text: str, new: int) -> str:
    hit = LINE.findall(text)
    if len(hit) != 1:
        raise Refused("the limit line is not present exactly once")
    return text.replace(f"MAX_TREE_BYTES = {hit[0]}", f"MAX_TREE_BYTES = {new:_}", 1)


def apply_limit(root: Path, new: int, decision: int | None, owner: str | None, yes: bool) -> int:
    clean(root)
    authorize(root, decision, owner, str(new), yes)
    old = limit(root)
    if new < sum(r["bytes"] for r in rows(root)):
        raise Refused("the new limit is below the tracked tree")
    (root / HYGIENE).write_text(limit_edit((root / HYGIENE).read_text(), new))
    return old


def rollback_command(root: Path, cid: str) -> str:
    return "git restore --source=HEAD --staged --worktree -- " + shlex.join(
        candidate(root, cid)["paths"]
    )


def rehearse(root: Path = ROOT) -> dict:
    """Representative executable rehearsal: one removal candidate and one limit edit, each
    applied, restored before commit, applied again, committed and reverted in a clone."""
    tmp = Path(tempfile.mkdtemp(prefix="tree-size-rehearsal-", dir=root / ".git"))
    try:
        c = tmp / "c"
        subprocess.run(["git", "clone", "-q", "--shared", str(root), str(c)], check=True)
        for rel in (SELF, EVIDENCE):
            (c / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, c / rel)
        with (c / LOG).open("a") as f:
            f.write(
                "\n**D999. Rehearsal only.** The owner decided floor-report and 65000000 "
                f"through {SELF}; owner rehearsal.\n"
            )

        def run(*args):
            subprocess.run(list(args), cwd=c, check=True, stdout=subprocess.DEVNULL)

        run("git", "add", SELF, EVIDENCE, LOG)
        run(
            "git",
            "-c",
            "user.name=r",
            "-c",
            "user.email=r@x.invalid",
            "commit",
            "-q",
            "-m",
            "rehearsal authorization",
        )
        steps = []
        for kind, rel in (("remove", "artifacts/floor/report.json"), ("limit", HYGIENE)):
            before = (c / rel).read_bytes()
            for post in (False, True):
                if kind == "remove":
                    apply_remove(c, "floor-report", 999, "rehearsal", True)
                    assert not (c / rel).exists()
                else:
                    apply_limit(c, 65_000_000, 999, "rehearsal", True)
                    assert (c / rel).read_bytes() != before
                if post:
                    run("git", "add", "-A")
                    run(
                        "git",
                        "-c",
                        "user.name=r",
                        "-c",
                        "user.email=r@x.invalid",
                        "commit",
                        "-q",
                        "-m",
                        "rehearse " + kind,
                    )
                    run("git", "revert", "--no-edit", "HEAD")
                else:
                    run("git", "restore", "--source=HEAD", "--staged", "--worktree", "--", rel)
                assert (c / rel).read_bytes() == before
                steps.append(
                    f"{kind} {'after-commit revert' if post else 'pre-commit restore'} held"
                )
        return {
            "ok": True,
            "representative": ["floor-report", "65000000"],
            "steps": steps,
            "clone": "removed",
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def self_test() -> list[str]:
    assert (
        limit_edit("x\nMAX_TREE_BYTES = 64_000_000\ny\n", 65_000_000)
        == "x\nMAX_TREE_BYTES = 65_000_000\ny\n"
    )
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / LOG).parent.mkdir()
        (root / LOG).write_text("**D1. x.** the owner has not read it.\n")
        try:
            authorize(root, 1, "owner", "x", True)
        except Refused:
            return ["limit edit is exact", "an owner-unread entry is refused"]
        raise AssertionError("an owner-unread entry authorized apply")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", action="store_true")
    p.add_argument("--candidate")
    p.add_argument("--pending", action="append", default=[])
    p.add_argument("--limit", type=int, action="append", default=[])
    p.add_argument("--rollback-command")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--rehearse", action="store_true")
    p.add_argument("--apply-remove")
    p.add_argument("--apply-limit", type=int)
    p.add_argument("--decision", type=int)
    p.add_argument("--owner")
    p.add_argument("--yes", action="store_true")
    a = p.parse_args(argv)
    try:
        if a.self_test:
            print("\n".join("control held: " + x for x in self_test()))
        elif a.rehearse:
            print(json.dumps(rehearse(ROOT), indent=1, sort_keys=True))
        elif a.rollback_command:
            print(rollback_command(ROOT, a.rollback_command))
        elif a.apply_remove:
            gone = apply_remove(ROOT, a.apply_remove, a.decision, a.owner, a.yes)
            print(f"removed {len(gone)} files; inspect, test and commit")
        elif a.apply_limit is not None:
            old = apply_limit(ROOT, a.apply_limit, a.decision, a.owner, a.yes)
            print(f"MAX_TREE_BYTES {old} -> {a.apply_limit}; inspect, test and commit")
        else:
            plan = build(ROOT, a.pending, a.limit)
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
    except (Refused, subprocess.CalledProcessError, OSError) as e:
        print(f"tree-size-owner-execution: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
