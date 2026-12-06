#!/usr/bin/env python3
"""The exact carry path of the noted runs owed at HEAD, rehearsed as one sequence and
priced cumulatively against the unchanged tree cap.

  uv run python scripts/post_holder_carry_path.py \
      --carry RUN:FILE:FILE_SHA256:NOTE_SHA256 [--carry ...] --json --out FILE

Reads no network, sends nothing, and writes nothing in this clone except `--out`. It
calls the sequence rehearsal of D264 (scripts/post_holder_carry_sequence.py), requires
both export hashes for every carry, and covers every open link or names it outside the
path. The older zero-run holder link keeps its execution-time last-link branch (D257).

Byte accounting is the D303 repair of D301: the baseline is the exact sum of blob sizes
in the git tree of the rehearsal HEAD (`git ls-tree -r --long`), not the working copy,
so untracked or modified files cannot move the baseline. Each foretold record is added
in the order given; the first cumulative row over `MAX_TREE_BYTES` is the first carry
that does not fit. If the cumulative cost does not fit, the verdict is
`refused_cap_unchanged`: integration may execute only after a compliant owner
tree-cap/removal/expiry/external-substitution path makes the bytes fit, and must
rederive this path at the integration HEAD. Nothing here moves the cap, carries a record,
or decides that the owner will choose a cap path.

What it does not show is everything the rehearsal does not show: that a note is what the
host held, what validation says of the tree with the records in it, or the ids of real
commits.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as ci  # noqa: E402
import hygiene  # noqa: E402
import post_holder_carry_sequence as cs  # noqa: E402
import post_holder_notes as pn  # noqa: E402
import release_holder as rh  # noqa: E402

DECISION = "D301"
SCHEMA = "lacuna-post-holder-carry-path/2"
OWNER_GATE = (
    "integration may execute these carries only after a compliant owner "
    "tree-cap/removal/expiry/external-substitution path through the "
    "tree-size owner execution rehearsal of D286 "
    "(scripts/tree_size_owner_execution.py) makes the bytes fit, and this path "
    "must then be re-derived at the integration HEAD"
)
WHAT = (
    "D301 carry path at `head`: D264 sequence rehearsal, both export hashes pinned, open "
    "links covered or named. Records are priced cumulatively from exact committed git-tree "
    "bytes of `head` (D303), never working-copy bytes. If they do not fit the unchanged cap "
    "the verdict is `refused_cap_unchanged`; nothing is carried, and execution requires a "
    "compliant owner/cap path and rederivation at integration HEAD. Notes are not host-verified."
)


class PathError(Exception):
    pass


def committed_tree_bytes(repo: Path, commit: str) -> int:
    """Bytes of blobs in the git tree of `commit`; the working copy is not read."""
    total = 0
    for row in rh._git(repo, "ls-tree", "-r", "--long", commit).splitlines():
        meta = row.split("\t", 1)[0].split()
        if len(meta) != 4 or not meta[3].isdigit():
            raise PathError(f"git ls-tree row has no blob byte size: {row[:80]}")
        total += int(meta[3])
    return total


def build(repo: Path, asked: list[dict]) -> dict:
    """The rehearsal, the open links and the cumulative byte price, in one object."""
    report = cs.rehearse(repo, asked)
    committed = committed_tree_bytes(repo, report["head"])
    limit = hygiene.MAX_TREE_BYTES
    rows, running, first_blocked = [], committed, None
    for c in report["carries"]:
        rec = c["record"] or {"bytes": 0, "path": None, "sha256": None}
        running += rec["bytes"]
        fits = running <= limit
        if not fits and first_blocked is None:
            first_blocked = c["run"]
        rows.append(
            {
                "run": c["run"],
                "note_commit": c["note_commit"],
                "release_commit": c["release_commit"],
                "file_sha256": c["file_sha256"],
                "note_sha256": c["note_sha256"],
                "hashes_given": c["hashes_given"],
                "alone_ok": c["alone_ok"],
                "record": rec,
                "message": c["message"],
                "cumulative_tree_bytes": running,
                "headroom_after_bytes": limit - running,
                "fits_cap_cumulatively": fits,
            }
        )
    status = pn.status(repo)
    owed, links = [], []
    covered_holders = {c["note_commit"] for c in report["carries"]}
    covered_runs = {c["run"] for c in report["carries"]}
    for o in status["owed"]:
        covered = o["holder"] in covered_holders or o["noted_run"] in covered_runs
        row = dict(o)
        row["covered_by_this_path"] = covered
        if not covered and o["state"] not in ("open-inherent",):
            row["execution_time_step"] = (
                "run `make post-holder-last-link` before executing: if the host ran "
                "anything at this link, this path is void and must be re-derived with "
                "that run among the carries; if it ran nothing, there is nothing to "
                "carry and the link stays owed in every tree (D257)"
            )
        links.append(row)
        if not covered:
            owed.append(row)
    fits_all = bool(rows) and all(r["fits_cap_cumulatively"] for r in rows)
    if not report["ok"]:
        verdict = "rehearsal_failed"
    elif not fits_all:
        verdict = "refused_cap_unchanged"
    else:
        verdict = "within_cap"
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "what": WHAT,
        "head": report["head"],
        "head_is_a_holder": report["head_is_a_holder"],
        "rehearsal_ok": report["ok"],
        "rehearsal_steps": len(report["steps"]),
        "rehearsal_steps_failed": [s["step"] for s in report["steps"] if not s["ok"]],
        "orders_walked": len(report["orders"]),
        "orders_same_tree": len({o["tree"] for o in report["orders"]}) <= 1,
        "carries": rows,
        "byte_accounting": {
            "visible_tree_bytes": committed,
            "limit_bytes": limit,
            "record_bytes_total": sum(r["record"]["bytes"] for r in rows),
            "headroom_before_bytes": limit - committed,
            "headroom_after_all_bytes": limit - running,
            "first_carry_that_does_not_fit": first_blocked,
        },
        "open_links": links,
        "open_links_not_covered": owed,
        "verdict": verdict,
        "owner_gate": OWNER_GATE,
        "sequence": report,
    }


def distill(path: dict) -> dict:
    """The artifact: everything integration is held to, without the rehearsal's steps."""
    return {k: v for k, v in path.items() if k != "sequence"}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    p.add_argument(
        "--carry",
        action="append",
        required=True,
        metavar="RUN:FILE:FILE_SHA256:NOTE_SHA256",
        help="one carry; oldest holder first, both hashes pinned; once per run",
    )
    p.add_argument("--json", action="store_true", help="one JSON object on standard output")
    p.add_argument("--out", type=Path, help="write the distilled path artifact here")
    a = p.parse_args(argv)
    try:
        asked = [cs.parse_carry(c) for c in a.carry]
        if len(asked) < 2:
            raise PathError(
                "one carry is the rehearsal of D249 alone: "
                "scripts/post_holder_carry_rehearsal.py; the path is of several owed at once"
            )
        missing = [str(c["file"]) for c in asked if not c["file"].is_file()]
        if missing:
            raise PathError("export file(s) not found: " + ", ".join(missing))
        for c in asked:
            if c["file_sha256"] is None or c["note_sha256"] is None:
                raise PathError(
                    f"run {c['run']}: the path holds every carry to both hashes the "
                    "report of the release names; give FILE_SHA256 and NOTE_SHA256"
                )
        path = build(ROOT, asked)
    except (PathError, cs.SequenceError, rh.HolderError, OSError) as e:
        print(f"post-holder-carry-path: {e}", file=sys.stderr)
        return 1
    out = distill(path)
    if a.out is not None:
        a.out.write_text(ci.dump(out))
    if a.json:
        print(ci.dump(out), end="")
    else:
        acc = out["byte_accounting"]
        print(
            f"carry path at HEAD {out['head'][:12]}: {len(out['carries'])} carries, "
            f"rehearsal {'ok' if out['rehearsal_ok'] else 'FAILED'}; "
            f"committed tree {acc['visible_tree_bytes']} + {acc['record_bytes_total']} "
            f"of records against cap {acc['limit_bytes']}: headroom after all "
            f"{acc['headroom_after_all_bytes']}"
        )
        for r in out["carries"]:
            print(
                f"  run {r['run']}: {r['record']['path']}, {r['record']['bytes']} bytes, "
                f"SHA-256 {r['record']['sha256']}, fits cumulatively: "
                f"{r['fits_cap_cumulatively']}"
            )
        for o in out["open_links_not_covered"]:
            print(
                f"  open link not covered: {o['holder'][:12]} of {o['release_commit'][:12]} "
                f"({o['state']})"
            )
        suffix = "" if out["verdict"] == "within_cap" else f"; {OWNER_GATE}"
        print(f"verdict: {out['verdict']}" + suffix)
    if not path["rehearsal_ok"]:
        return 1
    return 3 if out["verdict"] == "refused_cap_unchanged" else 0


if __name__ == "__main__":
    sys.exit(main())
