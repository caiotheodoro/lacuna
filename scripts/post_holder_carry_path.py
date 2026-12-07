#!/usr/bin/env python3
"""The exact carry path of every noted run owed at HEAD, rehearsed as one sequence, priced
in bytes against the tree cap cumulatively, and refused while the cap is unchanged.

  uv run python scripts/post_holder_carry_path.py \\
      --carry RUN:FILE:FILE_SHA256:NOTE_SHA256 \\
      --carry RUN:FILE:FILE_SHA256:NOTE_SHA256 ...   # oldest holder first, both hashes
                                                     # pinned as the report of the release
                                                     # names them
  ... --json                                         # one JSON object on standard output
  ... --out FILE                                     # write the distilled path artifact

Reads no network, sends nothing, and writes nothing in this clone except the file `--out`
names. The rehearsal itself is `scripts/post_holder_carry_sequence.py` (D264), which is
`scripts/post_holder_carry_rehearsal.py` (D249) once per run and then the carries made one
after another in clones of HEAD that are thrown away. This script adds what neither of
those says (docs/DECISIONS.md D301):

- **every open link is in the path or named outside it.** `post-holder-notes-status`
  lists every last link the tree does not record. A link whose run is one of the carries
  is covered. A link in state `open-carriable` with no note -- the older zero-run holder
  link, 49154a910fd1 at wave 17 -- has nothing to carry while the host ran nothing
  there, and stays owed in every tree (D257); the path is void if a live
  `make post-holder-last-link` at execution time finds a run at one, because then the
  sequence owed is a different one and this rehearsal is of the wrong carries. A link in
  state `open-inherent` is the chain HEAD is on: nothing can be carried for it yet.
- **byte accounting is cumulative.** The rehearsal of one carry prices its record
  against the checkout as it is; two carries owed at once cost the sum of both records,
  and the second does not fit because the first fits. Here each record in the order
  given is priced against the exact tracked tree of HEAD with the records before it
  already in it: the cap, the headroom after each carry, and the first carry that does
  not fit. Visible working-copy bytes are diagnostic and never the clean-commit base.
- **the verdict is a refusal while the cap is unchanged.** If the cumulative cost does
  not fit, the verdict is `refused_cap_unchanged`: integration may execute the carries
  only after a compliant owner tree-cap/removal/expiry/external-substitution path
  (the tree-size owner execution rehearsal of D286,
  scripts/tree_size_owner_execution.py) makes the bytes fit, and this path must
  then be re-derived at the integration HEAD, because a rehearsal is of the HEAD it
  names. Nothing here moves the cap, and nothing is carried.

What it does not show. Everything the rehearsal it calls does not show: that a note is
what the host held, what `make validate` says of the tree with the records in it, the
ids of the real commits. That the owner will ever choose a cap path: the verdict is
derived, not decided.
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ci_runs as ci  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402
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
    "The exact carry path of the noted runs owed at `head`, by "
    "scripts/post_holder_carry_path.py (docs/DECISIONS.md D301): the sequence rehearsal "
    "of D264 with both export hashes pinned, every open link of `post-holder-notes-status` "
    "covered by a carry or named outside the path, and the byte price of the records "
    "cumulative in the order given from the exact tracked bytes of `head` against the "
    "unchanged tree cap; visible working-copy bytes are reported only as a diagnostic. "
    "`verdict` is "
    "`refused_cap_unchanged` while the cumulative cost does not fit: the carries are not "
    "made, and integration may execute them only after a compliant owner/cap path. It "
    "does not say a note is what the host held, and nothing was carried or sent."
)


class PathError(Exception):
    pass


def tracked_tree_bytes(repo: Path, ref: str) -> int:
    """Bytes of blobs tracked at `ref`, read from git rather than the working copy."""
    out = subprocess.check_output(
        ["git", "ls-tree", "-r", "--long", ref], cwd=repo, text=True, stderr=subprocess.DEVNULL
    )
    total = 0
    for line in out.splitlines():
        meta = line.split("\t", 1)[0].split()
        if len(meta) != 4 or not meta[3].isdigit():
            raise PathError(f"git ls-tree row has no blob byte size: {line[:80]}")
        total += int(meta[3])
    return total


def reprice(path: dict, base: int, visible: int) -> dict:
    """The same carry rows priced from exact tracked bytes, with visible bytes diagnostic."""
    out = copy.deepcopy(path)
    limit = hygiene.MAX_TREE_BYTES
    running, first_blocked = base, None
    for row in out["carries"]:
        running += row["record"]["bytes"]
        fits = running <= limit
        if not fits and first_blocked is None:
            first_blocked = row["run"]
        row["cumulative_tree_bytes"] = running
        row["headroom_after_bytes"] = limit - running
        row["fits_cap_cumulatively"] = fits
    total = sum(r["record"]["bytes"] for r in out["carries"])
    out["schema"] = SCHEMA
    out["corrected_by_decision"] = "D303"
    out["what"] = WHAT
    out["byte_accounting"] = {
        "basis": "head_tracked_tree_bytes",
        "head_tracked_tree_bytes": base,
        "visible_tree_bytes_at_build": visible,
        "visible_minus_head_tracked_bytes": visible - base,
        "limit_bytes": limit,
        "record_bytes_total": total,
        "headroom_before_bytes": limit - base,
        "headroom_after_all_bytes": limit - running,
        "first_carry_that_does_not_fit": first_blocked,
    }
    if not out["rehearsal_ok"]:
        out["verdict"] = "rehearsal_failed"
    elif not out["carries"] or not all(r["fits_cap_cumulatively"] for r in out["carries"]):
        out["verdict"] = "refused_cap_unchanged"
    else:
        out["verdict"] = "within_cap"
    return out


def load_artifact(text: str) -> dict:
    """A path artifact, whether a compressed envelope or the older plain JSON form."""
    value = json.loads(text)
    if egp.is_compressed_envelope_object(value):
        return egp.load_compressed_json(text, "post-holder carry path")
    return value


def artifact_text(path: dict) -> str:
    """The writer's lossless ordered compressed representation of a distilled path."""
    return egp.dumps_compressed_ordered(path)


def build(repo: Path, asked: list[dict]) -> dict:
    """The rehearsal, the open links and the cumulative byte price, in one object."""
    report = cs.rehearse(repo, asked)
    base = tracked_tree_bytes(repo, report["head"])
    visible = hygiene.visible_tree_bytes(repo)
    limit = hygiene.MAX_TREE_BYTES
    rows, running, first_blocked = [], base, None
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
        "corrected_by_decision": "D303",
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
            "basis": "head_tracked_tree_bytes",
            "head_tracked_tree_bytes": base,
            "visible_tree_bytes_at_build": visible,
            "visible_minus_head_tracked_bytes": visible - base,
            "limit_bytes": limit,
            "record_bytes_total": sum(r["record"]["bytes"] for r in rows),
            "headroom_before_bytes": limit - base,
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
        a.out.write_text(artifact_text(out))
    if a.json:
        print(ci.dump(out), end="")
    else:
        acc = out["byte_accounting"]
        print(
            f"carry path at HEAD {out['head'][:12]}: {len(out['carries'])} carries, "
            f"rehearsal {'ok' if out['rehearsal_ok'] else 'FAILED'}; "
            f"tree {acc['head_tracked_tree_bytes']} + {acc['record_bytes_total']} of records "
            f"against cap {acc['limit_bytes']}: headroom after all "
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
