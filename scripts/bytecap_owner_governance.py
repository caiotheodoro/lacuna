#!/usr/bin/env python3
"""The finalized byte-cap owner governance packet (D329). Nothing is chosen or applied.

  uv run python scripts/bytecap_owner_governance.py           # the priced packet as JSON
  uv run python scripts/bytecap_owner_governance.py --doc     # rewrite the generated owner page
  uv run python scripts/bytecap_owner_governance.py --check   # invariant audit, exit 1 on violation

The byte cap is mitigated, not governance-resolved (wave-21 verifier, nonblocking finding
5). D286/D308 built and rehearsed the removal, external-substitution and cap-move
machinery; D319 priced exact-byte compression. What was missing is one final packet that
states, for each of the four option families, the exact consequences, the rollback path,
the frozen/scientific exclusions and the order in which dependent steps must occur. This
script is that packet. It composes the existing machinery of
`scripts/tree_size_owner_execution.py` and `scripts/evidence_growth_policy.py`; it adds
no apply path, no compression, no removal, no expiry, no cap move and no owner choice.
`chosen` is null in every option and in the packet.

The priced packet is printed on demand because its byte figures move with every commit.
The generated page `docs/BYTECAP-OWNER-GOVERNANCE.md` deliberately carries no volatile
byte figure: it states the exact consequence rules, rollback commands, exclusions and
dependency order, and names the commands whose output prices them at the current tree.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402
import tree_size_owner_execution as ts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "BYTECAP-OWNER-GOVERNANCE.md"
SCHEMA = "lacuna-bytecap-owner-governance/1"
DECISION = "D329"

COMPRESSION_DEPENDENCY_ORDER = [
    "1. readers-audited: every reader of a candidate file must route through a "
    "structural compressed-envelope-aware reader (the pattern of ci.load_record_text); "
    "a plain json.loads of an envelope fails loudly, as the D328 integration repair "
    "showed in the release-evidence tests",
    "2. fixedpoints-audited: every generated fixedpoint or review-pack check that "
    "compares file bytes must be re-pointed at the envelope or at decoded payload bytes",
    "3. apply-machinery-written-and-rehearsed: no compression apply command exists; one "
    "must be written and rehearsed in a removed clone the way --rehearse exercises "
    "removal, external substitution and the cap edit, before any owner can be asked",
    "4. owner-decided-entry: an entry the owner has decided, naming the exact rows, the "
    "script, the owner and the terms; an entry the owner has not read authorizes nothing",
    "5. apply-then-register: the migration is applied and then registered in "
    "POST_WRITE_COMPACTIONS with its compaction decision and commit, because a "
    "registered post-write representation change is never prior writer-byte provenance",
    "6. validate-green-at-exact-commit: the migration is green only after broad "
    "validation at the exact commit that holds it",
]

REMOVAL_DEPENDENCY_ORDER = [
    "1. owner-decided-entry: an entry naming remove:<candidate>, "
    "scripts/tree_size_owner_execution.py, the owner and the exact terms; the apply "
    "refuses entries the owner has not read or that do not name the choice",
    "2. clean-tree: apply requires a clean work tree",
    "3. tombstones-before-unlink: the apply writes every tombstone before unlinking any "
    "payload; a failure mid-way removes the written tombstones and restores the payloads",
    "4. tombstone-verification: a tombstone is the only admissible absence of evidence "
    "that was once tracked; deletion_findings must be clean",
    "5. commit-and-validate: inspect, test and commit at the exact tree",
]

EXTERNAL_DEPENDENCY_ORDER = [
    "1. owner-decided-entry: as for removal, naming external:<candidate>, the locator "
    "template and, where expiry is asked, the exact expiry text",
    "2. expiry-decision-first: expiry is null unless an owner-decided entry says "
    "otherwise; the expiry object is exactly decision/when and its decision must itself "
    "be an owner-decided entry, so the expiry decision precedes the substitution that "
    "carries it",
    "3. clean-tree, tombstones-before-unlink, tombstone-verification, "
    "commit-and-validate: as for removal, with the external reference in the tombstone's "
    "replacement",
]

CAP_MOVE_DEPENDENCY_ORDER = [
    "1. owner-decided-entry: an entry naming the exact new limit and "
    "scripts/tree_size_owner_execution.py",
    "2. clean-tree: apply requires a clean work tree",
    "3. not-below-tree: the apply refuses a limit below the tracked tree",
    "4. single-line-edit: exactly the MAX_TREE_BYTES line of scripts/hygiene.py changes; "
    "no content byte is removed",
    "5. commit-and-validate: the hygiene gate and the movement audit read the new line",
]

CROSS_OPTION_ORDER = [
    "compression-before-removal: for any path, exact-byte compression, if ever taken, "
    "precedes removal or external substitution of the same path, because compression "
    "preserves the payload byte for byte in the tree while removal ends its in-tree "
    "evidence; compression rows and removal candidates are priced independently and no "
    "byte is counted twice",
    "alternatives-not-sums: overlapping removal candidates are alternatives, and a cap "
    "move and a removal or substitution are alternative sufficiencies; the owner menu "
    "prices subsets that suffice under the unchanged cap and names the smallest "
    "sufficient cap move, and combining paths is exact addition, never a requirement",
    "expiry-never-first: no external reference carries a non-null expiry before the "
    "owner-decided expiry entry exists",
    "frozen-and-sealed-never: no option may touch a frozen-pinned path or sealed Study 5 "
    "evidence; the removal apply refuses a candidate whose frozen intersection is "
    "nonempty and the compression scan excludes those paths before pricing",
    "integration-gate-last: the machine gate of --integration-check is read at the tree "
    "integration stands on; exit 3 refuses growth the unchanged cap cannot hold, and "
    "integration never applies an owner path itself",
]


def compression_option() -> dict:
    return {
        "family": "exact_byte_compression",
        "schema_basis": sorted(egp.EXACT_BYTES_SCHEMAS),
        "status": "priced_only_no_apply_machinery",
        "apply_machinery_exists": False,
        "chosen": False,
        "exact_consequences": [
            "the payload bytes stay at the same path inside a lossless envelope; every "
            "row must round-trip to the exact input bytes before it is priced, so "
            "payload preservation is byte-for-byte, not value-level",
            "metadata_bytes_added is 0 and content_bytes_removed is 0: compression adds "
            "no tombstone because the payload never leaves its path",
            "net_bytes_freed_before_registration is plain bytes minus envelope bytes, "
            "priced per file and disjoint across rows, so totals add without overlap",
            "registration cost is variable decision and registration prose, explicitly "
            "outside the byte arithmetic rather than hidden; a real migration is green "
            "only after its exact post-write chain is registered",
            "no scientific evidence is deleted; compression is representation only",
        ],
        "exclusions": [
            "frozen-pinned paths of tests/fixtures/frozen-sha256.json are never candidates",
            "sealed Study 5 evidence under artifacts/study5/ is never a candidate",
            "already-compressed files are counted and never compressed again",
            "rows whose envelope is not smaller than the plain file are not positive and "
            "are excluded",
            "files the exact-byte writer refuses are invalid and are listed with their "
            "reason rather than compressed",
        ],
        "rollback": {
            "representation_inverse": "egp.decode_compressed reconstructs the exact "
            "input bytes; the round-trip is proven per row at scan time",
            "pre_commit": "no apply machinery exists, so there is nothing to roll back; "
            "once one exists, its pre-commit rollback is decode-in-place plus git "
            "restore of the plain files",
            "post_commit": "git revert --no-edit the migration commit; regenerate the "
            "generated fixedpoints that compare bytes",
        },
        "dependency_order": COMPRESSION_DEPENDENCY_ORDER,
        "preconditions_unmet_today": [
            "no compression apply command exists in scripts/tree_size_owner_execution.py",
            "no reader audit of compression candidates beyond the CI-record readers "
            "repaired under D320/D328 is on record",
            "no owner-decided entry exists",
        ],
        "priced_by": "make bytecap-compression-packet",
    }


def removal_option(plan: dict) -> dict:
    rows = []
    for c in plan["candidates"]:
        a = c["actions"]["remove_with_tombstones"]
        rows.append(
            {
                "candidate": c["id"],
                "files": c["files"],
                "payload_bytes": c["bytes"],
                "consequence": c["consequence"],
                "net_bytes_freed": a["net_bytes_freed"],
                "metadata_bytes_added": a["metadata_bytes_added"],
                "headroom_after_apply_bytes": a["headroom_after_apply_bytes"],
                "headroom_after_growth_bytes": a["headroom_after_growth_bytes"],
                "frozen_intersection": c["frozen_intersection"],
                "apply_refused": bool(c["frozen_intersection"]),
            }
        )
    return {
        "family": "removal_with_tombstones",
        "status": "machinery_rehearsed_never_applied",
        "apply_machinery_exists": True,
        "chosen": False,
        "exact_consequences": [
            "payload bytes leave the tracked tree; this is the one family in which "
            "scientific evidence may leave the tree, and the packet says so rather than "
            "hiding it",
            "every removed file leaves a tombstone carrying the payload SHA-256, byte "
            "count, decision and reason; metadata cost is priced with payload bytes, so "
            "net freed is payload minus tombstones exactly for the preview assumptions",
            "the tombstone is the only admissible absence; deletion_findings must be "
            "clean after the apply",
        ],
        "candidates": rows,
        "candidates_are_alternatives_where_they_overlap": plan["candidate_overlaps"],
        "rollback": {
            "pre_commit": "python scripts/tree_size_owner_execution.py "
            "--rollback-command <id> prints the exact restore-and-remove command, "
            "exercised as rollback_pre",
            "post_commit": "git revert --no-edit the apply commit; remake generated records",
            "rehearsal_evidence": "--rehearse exercised both paths for "
            "remove:floor-report in a removed clone; byte comparison held",
        },
        "dependency_order": REMOVAL_DEPENDENCY_ORDER,
        "priced_by": "uv run python scripts/tree_size_owner_execution.py --json",
    }


def external_option(plan: dict) -> dict:
    rows = []
    for c in plan["candidates"]:
        plain = c["actions"]["external_substitution"]
        exp = c["actions"]["external_substitution_with_expiry"]
        rows.append(
            {
                "candidate": c["id"],
                "files": c["files"],
                "payload_bytes": c["bytes"],
                "net_bytes_freed_without_expiry": plain["net_bytes_freed"],
                "net_bytes_freed_with_expiry": exp["net_bytes_freed"],
                "headroom_after_growth_with_expiry_bytes": exp["headroom_after_growth_bytes"],
                "frozen_intersection": c["frozen_intersection"],
                "apply_refused": bool(c["frozen_intersection"]),
            }
        )
    return {
        "family": "external_substitution_with_expiry",
        "status": "machinery_rehearsed_never_applied",
        "apply_machinery_exists": True,
        "chosen": False,
        "exact_consequences": [
            "payload bytes leave the tracked tree for a locator that must not render a "
            "local path; the tombstone's replacement carries hash, bytes, locator and "
            "expiry",
            "the external payload never counts as in-tree evidence: payload_in_tree is "
            "false and counts_as_in_tree_evidence is false in every reference object",
            "expiry is null unless an owner-decided entry says otherwise; a non-null "
            "expiry is exactly decision/when and its decision must itself be decided",
            "the expiry costs bytes: the with-expiry net freed is smaller than the "
            "without-expiry net freed by the exact metadata difference, priced in the "
            "rows below",
        ],
        "candidates": rows,
        "rollback": {
            "pre_commit": "the same restore-and-remove command as removal",
            "post_commit": "git revert --no-edit the apply commit; remake generated "
            "records; the external payload is not recalled by any machinery here",
            "rehearsal_evidence": "--rehearse exercised external+expiry:floor-report "
            "pre-commit restore and post-commit revert in a removed clone",
        },
        "dependency_order": EXTERNAL_DEPENDENCY_ORDER,
        "priced_by": "uv run python scripts/tree_size_owner_execution.py --json",
    }


def cap_move_option(plan: dict) -> dict:
    return {
        "family": "cap_move",
        "status": "machinery_rehearsed_never_applied",
        "apply_machinery_exists": True,
        "chosen": False,
        "exact_consequences": [
            "exactly the MAX_TREE_BYTES line of scripts/hygiene.py changes; "
            "files_removed is 0 and content_bytes_removed is 0",
            "the apply refuses a limit below the tracked tree",
            "a cap move is the one family that frees no bytes and removes no evidence; "
            "it raises the ceiling instead",
        ],
        "limit_options": plan["limit_options"],
        "rollback": {
            "pre_commit": "git restore --source=HEAD --staged --worktree -- scripts/hygiene.py",
            "post_commit": "git revert --no-edit the commit that applied it",
            "rehearsal_evidence": "--rehearse exercised the cap edit pre-commit restore "
            "and post-commit revert in a removed clone",
        },
        "dependency_order": CAP_MOVE_DEPENDENCY_ORDER,
        "movement_audit": "make tree-cap-movement-audit BASE=<base> names any cap move, "
        "tombstone or external reference no owner-decided entry authorizes; exit 2 is "
        "unauthorized movement",
        "priced_by": "uv run python scripts/tree_size_owner_execution.py --json",
    }


def frozen_scientific_exclusions(root: Path) -> dict:
    pins = json.loads((root / "tests/fixtures/frozen-sha256.json").read_text())["sha256"]
    return {
        "frozen_pinned_files": len(pins),
        "frozen_pin_record": "tests/fixtures/frozen-sha256.json",
        "sealed_study5_prefix": "artifacts/study5/",
        "enforcement": [
            "the removal and external apply refuse any candidate whose frozen "
            "intersection is nonempty",
            "the compression scan excludes frozen-pinned and sealed Study 5 paths "
            "before pricing and never compresses them",
        ],
        "scientific_surfaces_never_priced_as_candidates": [
            "src/",
            "README.md",
            "MEASUREMENT_CARD.json",
            "paper/",
            "rig/",
            "docs/PRE-REGISTRATION.md and docs/PREREG-*.md",
            "scripts/study5_lib.py and scripts/study5_posthoc3.py",
        ],
    }


def governance_packet(root: Path = ROOT) -> dict:
    plan = ts.build(root)
    menu = ts.subset_menu(root, plan)
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "chosen": None,
        "applied": False,
        "state": {
            "tree_bytes": plan["tree"]["bytes"],
            "tree_files": plan["tree"]["files"],
            "limit_bytes": plan["tree"]["limit_bytes"],
            "headroom_bytes": plan["tree"]["headroom_bytes"],
            "owed_growth_bytes": plan["growth"]["total_bytes"],
            "headroom_after_growth_bytes": plan["growth"]["headroom_after_it_bytes"],
            "sufficient_subset_count": menu["sufficient_subset_count"],
            "smallest_sufficient_cap_move_bytes": menu["smallest_sufficient_cap_move_bytes"],
            "overflow_bytes": menu["overflow_bytes"],
        },
        "options": {
            "exact_byte_compression": compression_option(),
            "removal_with_tombstones": removal_option(plan),
            "external_substitution_with_expiry": external_option(plan),
            "cap_move": cap_move_option(plan),
        },
        "cross_option_dependency_order": CROSS_OPTION_ORDER,
        "frozen_scientific_exclusions": frozen_scientific_exclusions(root),
        "preview_assumptions": plan["preview_assumptions"],
        "owner_gate": ts.OWNER_GATE,
        "boundaries": [
            "this packet decides nothing: chosen is null in the packet and false in "
            "every option family",
            "this packet applies nothing: no compression, removal, expiry, external "
            "substitution or cap move is made or authorized here",
            "the byte figures move with every commit; the generated owner page carries "
            "no volatile figure and the priced packet is printed on demand",
            "compression remains priced only: it is not safe to apply until readers and "
            "generated fixedpoints are audited and apply machinery exists",
            "an external reference is an index only and never counts as in-tree evidence",
            "frozen and sealed Study 5 evidence is excluded from every option family",
        ],
    }


def check(packet: dict) -> list[str]:
    """Invariant audit of a governance packet. Returns violations; empty is clean."""
    bad = []
    if packet["schema"] != SCHEMA:
        bad.append("schema is not " + SCHEMA)
    if packet["chosen"] is not None or packet["applied"]:
        bad.append("the packet chooses or applies something")
    for name, opt in packet["options"].items():
        if opt["chosen"] is not False:
            bad.append(f"option {name} is chosen")
        if not opt["dependency_order"]:
            bad.append(f"option {name} has no dependency order")
        for key in ("rollback", "exact_consequences"):
            if not opt.get(key):
                bad.append(f"option {name} lacks {key}")
    comp = packet["options"]["exact_byte_compression"]
    if comp["apply_machinery_exists"]:
        bad.append("compression apply machinery appeared without a packet revision")
    if not comp["preconditions_unmet_today"]:
        bad.append("compression names no unmet precondition while it has no apply path")
    state = packet["state"]
    if state["headroom_bytes"] != state["limit_bytes"] - state["tree_bytes"]:
        bad.append("headroom arithmetic is inconsistent")
    if state["headroom_after_growth_bytes"] != state["headroom_bytes"] - state["owed_growth_bytes"]:
        bad.append("growth arithmetic is inconsistent")
    cap = packet["options"]["cap_move"]
    for row in cap["limit_options"]:
        if row["headroom_after_move_bytes"] != row["bytes"] - state["tree_bytes"]:
            bad.append(f"cap option {row['bytes']} headroom arithmetic is inconsistent")
        if row["files_removed"] or row["content_bytes_removed"]:
            bad.append(f"cap option {row['bytes']} removes content")
    for fam in ("removal_with_tombstones", "external_substitution_with_expiry"):
        for row in packet["options"][fam]["candidates"]:
            if row["frozen_intersection"] and not row["apply_refused"]:
                bad.append(f"{fam}:{row['candidate']} frozen intersection not refused")
    for row in packet["options"]["removal_with_tombstones"]["candidates"]:
        if row["net_bytes_freed"] != row["payload_bytes"] - row["metadata_bytes_added"]:
            bad.append(f"removal:{row['candidate']} net freed arithmetic is inconsistent")
    ext = packet["options"]["external_substitution_with_expiry"]
    for row in ext["candidates"]:
        if row["net_bytes_freed_with_expiry"] >= row["net_bytes_freed_without_expiry"]:
            bad.append(f"external:{row['candidate']} expiry does not cost bytes")
    excl = packet["frozen_scientific_exclusions"]
    if excl["frozen_pinned_files"] < 1:
        bad.append("no frozen pin is on record")
    if "compression-before-removal" not in " ".join(packet["cross_option_dependency_order"]):
        bad.append("the cross-option order does not put compression before removal")
    return bad


def page() -> str:
    """The owner page. Deterministic and free of volatile byte figures by design."""
    comp = compression_option()
    lines = [
        "# Byte-cap owner governance: the final packet",
        "",
        "Generated by `scripts/bytecap_owner_governance.py --doc` (D329). Do not edit by",
        "hand; `tests/test_bytecap_owner_governance.py` holds this page byte-for-byte to",
        "the generator. The packet decides nothing and applies nothing: `chosen` is null,",
        "no compression, removal, expiry, external substitution or cap move is made or",
        "authorized, and `MAX_TREE_BYTES` is unchanged.",
        "",
        "This page carries no byte figure that moves with a commit. The exact pricing is",
        "printed on demand: `make bytecap-owner-governance` prints the full packet as",
        "JSON; `make bytecap-compression-packet` prices the compression rows;",
        "`uv run python scripts/tree_size_owner_execution.py --json` prices removal,",
        "external substitution and the cap options on the current tree.",
        "",
        "## The four option families",
        "",
        "### 1. Exact-byte compression — priced only, no apply machinery",
        "",
        "Status: `priced_only_no_apply_machinery`. Exact consequences:",
        "",
    ]
    lines += [f"- {x}" for x in comp["exact_consequences"]]
    lines += ["", "Exclusions:", ""]
    lines += [f"- {x}" for x in comp["exclusions"]]
    lines += [
        "",
        "Rollback: the representation inverse is exact — `decode_compressed` reconstructs",
        "the input bytes and the round-trip is proven per row at scan time. No apply",
        "machinery exists, so there is nothing to roll back; once one exists, pre-commit",
        "rollback is decode-in-place plus `git restore` of the plain files, and",
        "post-commit rollback is `git revert --no-edit` of the migration commit plus",
        "regeneration of the byte-comparing fixedpoints.",
        "",
        "Dependency order:",
        "",
    ]
    lines += [f"- {x}" for x in COMPRESSION_DEPENDENCY_ORDER]
    lines += [
        "",
        "Preconditions unmet today:",
        "",
    ]
    lines += [f"- {x}" for x in comp["preconditions_unmet_today"]]
    lines += [
        "",
        "### 2. Removal with tombstones — machinery rehearsed, never applied",
        "",
        "Exact consequences: payload bytes leave the tracked tree — the one family in",
        "which scientific evidence may leave the tree — and every removed file leaves a",
        "tombstone with the payload SHA-256, byte count, decision and reason. Metadata",
        "cost is priced with payload bytes: net freed is payload minus tombstones, exact",
        "for the preview assumptions. Candidates that overlap are alternatives, never",
        "sums. The apply refuses any candidate whose frozen intersection is nonempty.",
        "",
        "Rollback: pre-commit, `--rollback-command <id>` prints the exact",
        "restore-and-remove command; post-commit, `git revert --no-edit` the apply commit",
        "and remake generated records. Both paths were exercised for",
        "`remove:floor-report` in a removed clone by `--rehearse`, with byte comparison.",
        "",
        "Dependency order:",
        "",
    ]
    lines += [f"- {x}" for x in REMOVAL_DEPENDENCY_ORDER]
    lines += [
        "",
        "### 3. External substitution with expiry — machinery rehearsed, never applied",
        "",
        "Exact consequences: payload bytes leave for a locator that may not render a",
        "local path; the replacement carries hash, bytes, locator and expiry; the",
        "external payload never counts as in-tree evidence (`payload_in_tree` and",
        "`counts_as_in_tree_evidence` are false). Expiry is null unless an owner-decided",
        "entry says otherwise; a non-null expiry is exactly decision/when and its",
        "decision must itself be owner-decided. Expiry costs bytes: the with-expiry net",
        "freed is strictly smaller than the without-expiry net freed, priced exactly in",
        "the printed packet. Nothing here recalls an external payload once the apply is",
        "reverted.",
        "",
        "Dependency order:",
        "",
    ]
    lines += [f"- {x}" for x in EXTERNAL_DEPENDENCY_ORDER]
    lines += [
        "",
        "### 4. Cap move — machinery rehearsed, never applied",
        "",
        "Exact consequences: exactly the `MAX_TREE_BYTES` line of `scripts/hygiene.py`",
        "changes; zero files and zero content bytes are removed; a limit below the",
        "tracked tree is refused. A cap move frees no bytes and removes no evidence — it",
        "raises the ceiling. `make tree-cap-movement-audit BASE=<base>` names any cap",
        "move, tombstone or external reference no owner-decided entry authorizes.",
        "",
        "Rollback: pre-commit `git restore --source=HEAD --staged --worktree --",
        "scripts/hygiene.py`; post-commit `git revert --no-edit`. Both rehearsed.",
        "",
        "Dependency order:",
        "",
    ]
    lines += [f"- {x}" for x in CAP_MOVE_DEPENDENCY_ORDER]
    lines += [
        "",
        "## Cross-option dependency order",
        "",
    ]
    lines += [f"- {x}" for x in CROSS_OPTION_ORDER]
    lines += [
        "",
        "## Frozen and scientific exclusions",
        "",
        "Frozen-pinned paths of `tests/fixtures/frozen-sha256.json` and sealed Study 5",
        "evidence under `artifacts/study5/` are excluded from every option family: the",
        "removal and external applies refuse a candidate whose frozen intersection is",
        "nonempty, and the compression scan excludes those paths before pricing.",
        "`src/`, `README.md`, `MEASUREMENT_CARD.json`, `paper/`, `rig/`, the",
        "pre-registration files and the frozen study-5 scripts are never candidates.",
        "",
        "## What this packet is not",
        "",
        "Not an owner choice, not an adoption, not evidence that compression is safe,",
        "not a cap movement, not a removal, not an expiry. The owner gate stands:",
        "integration may execute growth that does not fit only after a compliant owner",
        "tree-cap/removal/expiry/external-substitution path makes the bytes fit, and",
        "integration never applies one itself.",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--doc", action="store_true")
    p.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    if a.doc:
        PAGE.write_text(page())
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    packet = governance_packet(ROOT)
    if a.check:
        bad = check(packet)
        if bad:
            for x in bad:
                print("violation: " + x, file=sys.stderr)
            return 1
        print("bytecap owner governance packet: invariants held; nothing chosen or applied")
        return 0
    print(json.dumps(packet, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
