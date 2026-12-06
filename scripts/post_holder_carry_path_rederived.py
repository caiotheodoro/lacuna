#!/usr/bin/env python3
"""The wave-19 carry-path rederivation, in-tree: every machine-checkable leaf of the
committed copy verified against git objects and the tracked records, and the rest named
as reported provenance rather than silently carried (D313).

  uv run python scripts/post_holder_carry_path_rederived.py         # text report
  uv run python scripts/post_holder_carry_path_rederived.py --json  # the same as JSON

Reads no network, sends nothing, writes nothing. Why this exists: the wave-19 integration
rederived `scripts/post_holder_carry_path.py` at the pre-carry integration head in the
integration clone and kept the exact artifact outside the repository, while the committed
`artifacts/post-holder-carry-path.json` is the wave-17-holder artifact whose verdict is
`refused_cap_unchanged`. `artifacts/post-holder-carry-path-rederived.json` is the wave-19
artifact copied byte for byte; this script is the machine boundary on what that copy says.

Machine-verified in-tree, from git objects and tracked files alone:

- `head` is a commit in the ancestry of HEAD, and `byte_accounting` reprices exactly:
  the tracked tree bytes of that head are recomputed with `git ls-tree` here, the
  cumulative rows, headrooms, fits flags, totals and the first carry that does not fit
  are rederived arithmetic, and the verdict follows the arithmetic the artifact states.
- every carry's record is in the tree at HEAD, byte for byte: the pinned path exists,
  and its SHA-256 and byte count are the record's. The carries the path priced are the
  carries that were made.
- the note and release commits each carry names are commit objects of this repository.
- the compressed envelope is the writer's canonical encoding of its own payload, so the
  copy is the artifact losslessly, not a transcription of it.
- the wave-17 artifact keeps its semantics: it still decodes, its head is the wave-17
  holder's, and its verdict is still `refused_cap_unchanged`. The two artifacts are
  distinct heads of one machine schema, not a corrected number overwriting itself.

Reported provenance, not machine-verified here, and printed as such:

- `rehearsal_ok`, `rehearsal_steps`, `rehearsal_steps_failed`, `orders_walked` and
  `orders_same_tree`: the D264 sequence rehearsal ran in scratch clones of the
  integration clone. The records it produced are verified above; the walk is not re-run,
  because the carries exist now and a fresh walk would rehearse a different sequence.
- the file/note SHA-256 pins: the exported note files are local-only by design and are
  not in the tree of any clone; the pins are checked for shape only.
- `visible_tree_bytes_at_build`: what the integration clone's working copy held at build
  time is that clone's observation. Its difference from the exact tracked bytes is zero
  in the record, and the byte basis itself is recomputed exactly.
- `open_links` and `open_links_not_covered`: the owed-link status is a function of the
  git notes of the clone that built it, and notes are local only. The zero-run holder
  link it names is still owed in every tree (D257); nothing here carries it.

What it does not show: that a note is what the host held, what `make validate` says of
any tree, or that a future path at another head has this one's arithmetic. A path is of
the head it names.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hygiene  # noqa: E402
import post_holder_carry_path as cp  # noqa: E402

REDERIVED = ROOT / "artifacts" / "post-holder-carry-path-rederived.json"
HISTORICAL = ROOT / "artifacts" / "post-holder-carry-path.json"
HEX = set("0123456789abcdef")

VERIFIED_CLASSES = [
    "head_in_ancestry",
    "tracked_tree_bytes_recomputed",
    "cumulative_byte_arithmetic",
    "verdict_follows_arithmetic",
    "records_in_tree_byte_for_byte",
    "named_commits_exist",
    "canonical_envelope",
    "historical_artifact_semantics_preserved",
]
REPORTED_CLASSES = [
    "rehearsal_walk",
    "export_file_note_hash_pins",
    "visible_tree_bytes_at_build",
    "open_links_status",
]


def is_commit(repo: Path, ref: str) -> bool:
    try:
        subprocess.check_output(
            ["git", "cat-file", "-e", f"{ref}^{{commit}}"],
            cwd=repo,
            stderr=subprocess.DEVNULL,
        )
        return True
    except subprocess.CalledProcessError:
        return False


def is_ancestor(repo: Path, ref: str) -> bool:
    return (
        subprocess.call(
            ["git", "merge-base", "--is-ancestor", ref, "HEAD"],
            cwd=repo,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        == 0
    )


def verify(repo: Path = ROOT) -> dict:
    """The boundary: every problem found, the verified classes, the reported classes."""
    problems: list[str] = []
    verified: dict[str, object] = {}
    if not REDERIVED.is_file():
        problems.append(f"{REDERIVED} is not committed in this checkout")
        return {"ok": False, "problems": problems, "verified": verified}
    text = REDERIVED.read_text()
    try:
        path = cp.load_artifact(text)
    except Exception as e:
        problems.append(f"the committed copy does not decode as its schema: {e}")
        return {"ok": False, "problems": problems, "verified": verified}
    verified["canonical_envelope"] = cp.artifact_text(path) == text
    if not verified["canonical_envelope"]:
        problems.append("the committed copy is not the writer's canonical encoding of its payload")
    if path.get("schema") != cp.SCHEMA:
        problems.append(f"schema is {path.get('schema')!r}, not {cp.SCHEMA!r}")
    head = path.get("head", "")
    if not (len(head) == 40 and set(head) <= HEX):
        problems.append(f"head {head!r} is not a full hex commit")
    elif not is_commit(repo, head):
        problems.append(f"head {head[:12]} is not a commit of this repository")
    elif not is_ancestor(repo, head):
        problems.append(f"head {head[:12]} is not in the ancestry of HEAD")
    else:
        verified["head_in_ancestry"] = True
        base = cp.tracked_tree_bytes(repo, head)
        acc = path["byte_accounting"]
        verified["tracked_tree_bytes_recomputed"] = base
        if acc["head_tracked_tree_bytes"] != base:
            problems.append(
                f"head_tracked_tree_bytes {acc['head_tracked_tree_bytes']} is not the "
                f"recomputed {base}"
            )
        if acc["basis"] != "head_tracked_tree_bytes":
            problems.append(f"basis is {acc['basis']!r}")
        if acc["visible_minus_head_tracked_bytes"] != (
            acc["visible_tree_bytes_at_build"] - acc["head_tracked_tree_bytes"]
        ):
            problems.append("visible-minus-tracked is not the difference it states")
        if acc["limit_bytes"] != hygiene.MAX_TREE_BYTES:
            problems.append("the limit is not the tree cap of this repository")
        running, first_blocked, arithmetic_ok = base, None, True
        rows = []
        for r in path["carries"]:
            running += r["record"]["bytes"]
            fits = running <= acc["limit_bytes"]
            if not fits and first_blocked is None:
                first_blocked = r["run"]
            rows.append(
                r["cumulative_tree_bytes"] == running
                and r["headroom_after_bytes"] == acc["limit_bytes"] - running
                and r["fits_cap_cumulatively"] is fits
            )
        arithmetic_ok = all(rows) and len(rows) == len(path["carries"])
        if acc["record_bytes_total"] != sum(r["record"]["bytes"] for r in path["carries"]):
            arithmetic_ok = False
        if acc["headroom_before_bytes"] != acc["limit_bytes"] - base:
            arithmetic_ok = False
        if acc["headroom_after_all_bytes"] != acc["limit_bytes"] - running:
            arithmetic_ok = False
        if acc["first_carry_that_does_not_fit"] != first_blocked:
            arithmetic_ok = False
        verified["cumulative_byte_arithmetic"] = arithmetic_ok
        if not arithmetic_ok:
            problems.append("the cumulative byte arithmetic does not rederive")
        fits_all = bool(path["carries"]) and all(
            r["fits_cap_cumulatively"] for r in path["carries"]
        )
        if path["rehearsal_ok"] and fits_all:
            expect = "within_cap"
        elif not path["rehearsal_ok"]:
            expect = "rehearsal_failed"
        else:
            expect = "refused_cap_unchanged"
        verified["verdict_follows_arithmetic"] = path["verdict"] == expect
        if path["verdict"] != expect:
            problems.append(f"verdict {path['verdict']!r} is not the arithmetic's {expect!r}")
    records_ok = True
    for r in path["carries"]:
        rel = r["record"]["path"]
        f = repo / rel
        if not f.is_file():
            problems.append(f"run {r['run']}: {rel} is not in the tree at this checkout")
            records_ok = False
            continue
        data = f.read_bytes()
        if hashlib.sha256(data).hexdigest() != r["record"]["sha256"]:
            problems.append(f"run {r['run']}: {rel} is not the pinned SHA-256 byte for byte")
            records_ok = False
        if len(data) != r["record"]["bytes"]:
            problems.append(f"run {r['run']}: {rel} is not the pinned byte count")
            records_ok = False
        for key in ("file_sha256", "note_sha256"):
            if not (len(r[key]) == 64 and set(r[key]) <= HEX):
                problems.append(f"run {r['run']}: {key} is not a hex SHA-256 in shape")
        for key in ("note_commit", "release_commit"):
            if not is_commit(repo, r[key]):
                problems.append(f"run {r['run']}: {key} {r[key][:12]} is not a commit here")
    verified["records_in_tree_byte_for_byte"] = records_ok
    verified["named_commits_exist"] = all(
        is_commit(repo, r[k]) for r in path["carries"] for k in ("note_commit", "release_commit")
    )
    historical_ok = False
    if HISTORICAL.is_file():
        try:
            hist = cp.load_artifact(HISTORICAL.read_text())
        except Exception:
            hist = {}
        historical_ok = bool(hist) and (
            hist.get("schema") == cp.SCHEMA
            and hist.get("head") != path.get("head")
            and hist.get("verdict") == "refused_cap_unchanged"
            and HISTORICAL.read_text() == cp.artifact_text(hist)
        )
        if hist.get("head") == path.get("head"):
            problems.append("the two artifacts name one head: the historical one is overwritten")
    else:
        problems.append("the historical wave-17 artifact is not committed in this checkout")
    verified["historical_artifact_semantics_preserved"] = historical_ok
    if not historical_ok:
        problems.append(
            "the historical artifact does not keep its wave-17 semantics "
            "(distinct head, verdict refused_cap_unchanged, canonical encoding)"
        )
    return {
        "ok": not problems,
        "problems": problems,
        "verified": verified,
        "machine_verified_classes": VERIFIED_CLASSES,
        "reported_not_verified_classes": REPORTED_CLASSES,
        "head": path.get("head"),
        "verdict": path.get("verdict"),
        "carries": [r["run"] for r in path["carries"]],
        "headroom_after_all_bytes": path["byte_accounting"]["headroom_after_all_bytes"],
        "boundary": (
            "the rehearsal walk, the export-file/note hash pins, the visible working-copy "
            "bytes at build and the open-link status are reported provenance of the "
            "integration clone, verified for shape and consistency only; everything else "
            "is recomputed here from git objects and tracked files"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    p.add_argument("--json", action="store_true", help="the boundary as one JSON object")
    a = p.parse_args(argv)
    out = verify(ROOT)
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(
            f"rederived carry path at {str(out.get('head'))[:12]}: verdict "
            f"{out.get('verdict')}, carries {out.get('carries')}, headroom after all "
            f"{out.get('headroom_after_all_bytes')}"
        )
        for cls in VERIFIED_CLASSES:
            state = out["verified"].get(cls)
            print(f"  machine-verified in-tree: {cls}: {state}")
        for cls in REPORTED_CLASSES:
            print(f"  reported provenance, not re-verified: {cls}")
        for prob in out["problems"]:
            print(f"  problem: {prob}")
        print("ok" if out["ok"] else "problems found")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
