#!/usr/bin/env python3
"""The owner-readable tree-cap governance packet, with machine enforcement.

  uv run python scripts/owner_treecap_governance.py            # write record and page
  uv run python scripts/owner_treecap_governance.py --check    # compare both, write nothing
  uv run python scripts/owner_treecap_governance.py --enforce  # machine governance gate

Earlier governance hardening made owner-packet status machine-readable; the tree-cap
owner package made the byte-cap choice executable and integration-safe. This script joins
those machine-readable surfaces in one short packet the owner can read. It decides
nothing: `adopted`, `decided_by` and `chosen` are null, no option is ranked, and no
command here adopts, applies, signs or publishes.

Current tree bytes and headroom are deliberately not written into the committed packet.
A tracked file quoting the tracked tree's size is self-referential, and any later byte
makes the quote stale. The machine enforcement report measures those figures live on
every invocation; the packet fixes the rules, options, static carry state and stopping
conditions around them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402
import owner_decision_packets as odp  # noqa: E402
import tree_size_owner_execution as ts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/owner_treecap_governance.py"
RECORD = "tests/fixtures/repro/owner_treecap_governance.json"
PAGE = "docs/OWNER-TREECAP-GOVERNANCE.md"
SCHEMA = "lacuna-owner-treecap-governance/1"
ENFORCEMENT_SCHEMA = "lacuna-owner-treecap-enforcement/1"
GENERATED = (RECORD, PAGE)


class PacketError(Exception):
    pass


def carry_summary(plan: dict) -> dict:
    rows = []
    for row in plan["growth"]["carries"]:
        rows.append(
            {
                "run": row["run"],
                "status": row["status"],
                "path": row["path"],
                "bytes": row["bytes"],
                "incremental_bytes": row["incremental_bytes"],
            }
        )
    return {
        "carry_evidence_bytes": plan["growth"]["carry_evidence_bytes"],
        "carry_bytes_already_in_tree": plan["growth"]["carry_bytes_already_in_tree"],
        "carry_incremental_bytes": plan["growth"]["carry_incremental_bytes"],
        "carry_records_already_in_tree": plan["growth"]["carry_records_already_in_tree"],
        "carry_records_not_in_tree": plan["growth"]["carry_records_not_in_tree"],
        "carries": rows,
    }


def candidate_summary(plan: dict) -> list[dict]:
    """Owner actions, without volatile headroom figures.

    Payload and tombstone costs are properties of the candidate files and the preview
    terms. Headroom is not: it belongs to the live gate, not to a committed snapshot.
    """
    out = []
    for cand in plan["candidates"]:
        self_referential = cand["id"] == "repro-fixtures-json"
        actions = {}
        for name, action in cand["actions"].items():
            actions[name] = {
                "net_bytes_freed": None if self_referential else action["net_bytes_freed"],
                "apply_shape": action["apply"],
                "rollback_before_commit": action["rollback_before_commit"],
                "rollback_after_commit": action["rollback_after_commit"],
            }
        out.append(
            {
                "id": cand["id"],
                "consequence": cand["consequence"],
                "files": cand["files"],
                "payload_bytes": None if self_referential else cand["bytes"],
                "costs_live_only": self_referential,
                "costs_live_only_why": (
                    "this packet's own record is inside the candidate, so a committed "
                    "byte price would be self-referential; the live gate prices it exactly"
                )
                if self_referential
                else "",
                "frozen_intersection": cand["frozen_intersection"],
                "external_substitution_meaning": cand["external_substitution_meaning"],
                "actions": actions,
            }
        )
    return out


def limit_summary(plan: dict) -> list[dict]:
    return [
        {
            "bytes": opt["bytes"],
            "files_removed": opt["files_removed"],
            "content_bytes_removed": opt["content_bytes_removed"],
            "apply_shape": opt["apply"],
            "rollback_before_commit": opt["rollback_before_commit"],
            "rollback_after_commit": opt["rollback_after_commit"],
        }
        for opt in plan["limit_options"]
    ]


def byte_rule(plan: dict) -> dict:
    return {
        "limit_bytes": plan["tree"]["limit_bytes"],
        "owed_growth_bytes": plan["growth"]["total_bytes"],
        "live_measurement_command": "make tree-cap-integration-check",
        "live_enforcement_command": "make owner-treecap-governance-enforce",
        "live_fields_not_in_this_committed_packet": [
            "tree_bytes",
            "headroom_bytes",
            "headroom_after_growth_bytes",
            "overflow_bytes",
            "verdict",
        ],
        "why_live_only": (
            "a committed file quoting the tracked tree's size is self-referential and is "
            "stale after any later byte; the enforcement command measures those fields "
            "at invocation instead"
        ),
    }


def owner_summary(status: dict) -> dict:
    packets = status["packets"]
    open_count = sum(bool(p["open"]) for p in packets)
    return {
        "schema": status["schema"],
        "packet_count": len(packets),
        "open_count": open_count,
        "closed_count": len(packets) - open_count,
        "none_adopted": status["none_adopted"],
        "none_adopted_meaning": status["none_adopted_meaning"],
        "owner_review": status["owner_review"],
        "post_ledger_entries_with_an_owner_line_and_no_packet": status[
            "entries_after_the_packet_ledger_with_an_owner_line_and_no_packet"
        ],
        "detail_record": odp.RECORD,
        "detail_page": odp.PAGE,
    }


def enforcement_rules() -> dict:
    return {
        "schema": ENFORCEMENT_SCHEMA,
        "decides_nothing": True,
        "owner_alone_decides": True,
        "commands": [
            {
                "command": "make owner-treecap-governance-check",
                "effect": "exit 1 if the record or page is not what this tree renders",
            },
            {
                "command": "make owner-treecap-governance-enforce",
                "effect": "exit 2 on a governance violation; exit 3 on the unchanged-cap refusal",
            },
            {
                "command": "make owner-decision-status",
                "effect": "exit 3 if any legacy owner-packet state reads closed",
            },
            {
                "command": "make tree-cap-integration-check",
                "effect": "exit 3 when owed growth does not fit while the cap is unchanged",
            },
            {
                "command": "make tree-cap-movement-audit BASE=<ref>",
                "effect": (
                    "exit 2 when a cap move, tombstone or external reference lacks "
                    "an owner-decided entry"
                ),
            },
        ],
        "treecap_apply_requires": [
            "a clean working tree",
            "an explicit --decision, --owner and --yes",
            "a decision entry that does not say the owner has not read it",
            "that entry naming the exact choice, script, owner and terms",
        ],
        "machine_cannot_prove": [
            "that the owner personally read anything",
            "identity or intent from a shape-valid attestation",
            "that prose in a later entry is owner assent",
        ],
        "this_script_may": [
            "read the log, records, git file list and working-copy bytes",
            "render and compare this packet",
            "measure and report the live enforcement verdict",
        ],
        "this_script_may_not": [
            "adopt an owner-packet option",
            "apply a tree-cap removal, substitution or cap edit",
            "write or sign an owner attestation",
            "infer assent from an AI-written entry",
            "edit a frozen file or sealed artifact",
        ],
    }


def make_record(owner: dict, plan: dict) -> dict:
    return {
        "schema": SCHEMA,
        "about": (
            "The owner-readable packet joining the legacy owner-decision packets with "
            "the tracked-tree byte-cap governance surface. It is generated and "
            "adopts, chooses, ranks or signs nothing. Live tree bytes and headroom are "
            "measured by the enforcement command rather than transcribed here."
        ),
        "adopted": None,
        "decided_by": None,
        "chosen": None,
        "owner": owner,
        "treecap": {
            "byte_rule": byte_rule(plan),
            "owner_gate": ts.OWNER_GATE,
            "static_carries": carry_summary(plan),
            "removal_or_substitution_candidates": candidate_summary(plan),
            "candidate_order": "inventory order, not an order of worth",
            "candidate_overlaps": plan["candidate_overlaps"],
            "limit_options": limit_summary(plan),
            "preview_assumptions": plan["preview_assumptions"],
        },
        "enforcement": enforcement_rules(),
        "no_network": True,
        "writes": list(GENERATED),
    }


def dump(record: dict) -> str:
    return egp.dumps_compressed(record)


def load(text: str) -> dict:
    return egp.load_compressed_json(text, RECORD)


def candidate_rows(record: dict) -> list[str]:
    rows = [
        (
            "| candidate | payload bytes | consequence | net bytes freed: removal | "
            "net bytes freed: external | net bytes freed: external+expiry |"
        ),
        "|---|---:|---|---:|---:|---:|",
    ]
    for cand in record["treecap"]["removal_or_substitution_candidates"]:
        actions = cand["actions"]
        if cand["costs_live_only"]:
            payload = remove = external = expiry = "live"
        else:
            payload = str(cand["payload_bytes"])
            remove = str(actions["remove_with_tombstones"]["net_bytes_freed"])
            external = str(actions["external_substitution"]["net_bytes_freed"])
            expiry = str(actions["external_substitution_with_expiry"]["net_bytes_freed"])
        rows.append(
            f"| `{cand['id']}` | {payload} | {cand['consequence']} | "
            f"{remove} | {external} | {expiry} |"
        )
    return rows


def limit_rows(record: dict) -> list[str]:
    rows = [
        "| cap bytes | files removed | content bytes removed |",
        "|---:|---:|---:|",
    ]
    for opt in record["treecap"]["limit_options"]:
        rows.append(f"| {opt['bytes']} | {opt['files_removed']} | {opt['content_bytes_removed']} |")
    return rows


def page(record: dict) -> str:
    owner = record["owner"]
    byte_rule = record["treecap"]["byte_rule"]
    review = owner["owner_review"]
    later = owner["post_ledger_entries_with_an_owner_line_and_no_packet"]
    later_text = ", ".join(later) if later else "none"
    carries = record["treecap"]["static_carries"]
    lines = [
        "# Owner tree-cap governance packet",
        "",
        f"Generated by `{SCRIPT}`; machine-readable record `{RECORD}`. Do not edit. "
        "`make owner-treecap-governance` writes both and "
        "`make owner-treecap-governance-check` compares them.",
        "",
        "**Nothing here is decided, ranked, recommended, adopted, applied or signed.** "
        "This packet finalizes the owner-readable reading surface and the machine stopping "
        "rules. It does not close owner review: the owner has still read nothing here.",
        "",
        "## 1. Governance state at generation",
        "",
        f"- Legacy owner packets: {owner['open_count']} open, {owner['closed_count']} closed, "
        f"{owner['packet_count']} in all; none adopted: `{str(owner['none_adopted']).lower()}`.",
        f"- Owner-review status: `{review['status']}`. This is read from explicit decision-entry "
        "sentences; absence of a mark would mean unknown, never evidence of review.",
        f"- Entries after the packet ledger with an owner line and no legacy packet: {later_text}.",
        "- An attestation shape check is not identity, review or intent. "
        "No adoption mechanism is created here.",
        "",
        "## 2. Byte-cap rule: exact arithmetic is live-only",
        "",
        f"- Unchanged cap in this tree: {byte_rule['limit_bytes']} bytes.",
        f"- Static owed growth priced by the package at generation: "
        f"{byte_rule['owed_growth_bytes']} bytes.",
        "- Current tracked-tree bytes, headroom, overflow and verdict are **not "
        "transcribed here**. A committed file quoting the tracked tree's size is "
        "self-referential and stale after any "
        "later byte. `make owner-treecap-governance-enforce` prints those exact fields as measured "
        "when it runs; `make tree-cap-integration-check` prints the full priced union-path menu.",
        "",
        f"Static carry evidence: {carries['carry_records_already_in_tree']} records "
        "already in tree, "
        f"{carries['carry_records_not_in_tree']} not in tree, {carries['carry_incremental_bytes']} "
        "incremental carry bytes owed. Exact per-run rows are in the machine-readable record.",
        "",
        "## 3. Owner actions priced, none chosen",
        "",
        "Removal candidates are alternatives where they overlap; the order below is "
        "inventory order, not an order of worth. External substitution never counts as "
        "in-tree evidence. Costs use the preview decision width, locator template and "
        "expiry text named in the machine-readable record. "
        "Compare a net byte cost with the live headroom printed by the enforcement command. "
        "`repro-fixtures-json` is marked `live` because this packet's own record is inside it; "
        "printing that price here would be self-referential, so the live gate prices it.",
        "",
        *candidate_rows(record),
        "",
        "For a payload action, rollback before commit is the exact command printed by "
        "`scripts/tree_size_owner_execution.py --rollback-command ID`; after commit it is "
        "an ordinary revert plus regeneration. Exact per-option apply and rollback text is "
        "in the machine-readable record.",
        "",
        "Cap-move options remove no content:",
        "",
        *limit_rows(record),
        "",
        "The smallest sufficient cap move is not chosen here; the live union-path menu is "
        "printed by `make tree-cap-integration-check`.",
        "",
        "## 4. Machine enforcement",
        "",
    ]
    for command in record["enforcement"]["commands"]:
        lines.append(f"- `{command['command']}`: {command['effect']}.")
    lines += [
        "- Tree-cap apply refuses unless the working tree is clean and an owner-decided "
        "entry names the exact choice, script, owner and terms; owner-unread entries refuse.",
        "- A closed legacy packet state is a governance refusal while no adoption "
        "mechanism exists. If the owner later creates one, the packet and its enforcement "
        "must be regenerated and reviewed.",
        "",
        "## 5. What remains for the owner alone",
        "",
        "Read the detailed packet surface (`docs/OWNER-DECISION-PACKETS.md` and the "
        "operator packet for any packet being considered), personally choose or decline "
        "each option, write or dictate the decision entry, and supply any attestation the "
        "relevant schema describes. Stop before an edit without that owner action. This "
        "script cannot supply it and cannot judge its truth.",
        "",
        "## 6. Explicit non-claims",
        "",
        "- No scientific result, frozen file, sealed artifact, estimator, verdict or "
        "public claim is changed by this packet.",
        "- No evidence is removed, expired, externally substituted or counted by reference.",
        "- No owner review, adoption, signature, cap movement or release clearance is claimed.",
    ]
    return "\n".join(lines) + "\n"


def build(root: Path = ROOT) -> dict:
    base = ts.build(root)
    status = odp.status_record(root)
    owner = owner_summary(status)
    record = make_record(owner, base)
    return {
        "record": record,
        "record_text": dump(record),
        "page_text": page(record),
        "base_plan": base,
        "owner_status": owner,
        "owner_status_full": status,
    }


def check(root: Path = ROOT) -> tuple[list[str], dict]:
    parts = build(root)
    want = {RECORD: parts["record_text"], PAGE: parts["page_text"]}
    stale = [
        rel
        for rel, text in want.items()
        if not (root / rel).is_file() or (root / rel).read_text() != text
    ]
    return stale, parts


def cap_gate_from_plan(plan: dict) -> dict:
    """The verdict arithmetic of the integration gate, without its priced union menu."""
    after = plan["growth"]["headroom_after_it_bytes"]
    return {
        "verdict": "within_cap_after_growth" if after >= 0 else "refused_cap_unchanged",
        "tree_bytes": plan["tree"]["bytes"],
        "headroom_bytes": plan["tree"]["headroom_bytes"],
        "owed_growth_bytes": plan["growth"]["total_bytes"],
        "headroom_after_growth_bytes": after,
    }


def enforce_report(root: Path = ROOT) -> dict:
    problems = []
    try:
        stale, parts = check(root)
    except (PacketError, ts.Refused, odp.PacketError, egp.PolicyError) as e:
        stale, parts = [], None
        problems.append(f"the packet cannot be rebuilt: {e}")
    if stale:
        problems.append("generated packet surfaces are stale: " + ", ".join(stale))
    owner_status = None
    try:
        owner_status = parts.get("owner_status_full") if parts is not None else None
        if owner_status is None:
            owner_status = odp.status_record(root)
    except (PacketError, egp.PolicyError, KeyError) as e:
        problems.append(f"owner-packet status cannot be read: {e}")
    cap = None
    try:
        base_plan = parts["base_plan"] if parts is not None else ts.build(root)
        cap = cap_gate_from_plan(base_plan)
    except (ts.Refused, KeyError) as e:
        problems.append(f"tree-cap integration gate cannot be read: {e}")
    if owner_status is not None:
        closed = [p["id"] for p in owner_status["packets"] if not p["open"]]
        if closed:
            problems.append(
                "legacy packet state reads closed while no adoption mechanism exists: "
                + ", ".join(closed)
            )
        if not owner_status["none_adopted"]:
            problems.append("owner-packet status does not read as none adopted")
    if parts is not None:
        record = parts["record"]
        if record["adopted"] is not None or record["decided_by"] is not None:
            problems.append("the packet record claims an adoption")
        if record["chosen"] is not None:
            problems.append("the packet record claims a tree-cap choice")
    if problems:
        verdict = "governance_refusal"
        code = 2
    elif cap is not None and cap["verdict"] == "refused_cap_unchanged":
        verdict = "refused_cap_unchanged"
        code = 3
    else:
        verdict = "enforced_undecided_within_cap"
        code = 0
    return {
        "schema": ENFORCEMENT_SCHEMA,
        "verdict": verdict,
        "exit_code": code,
        "problems": problems,
        "owner_review": owner_status["owner_review"] if owner_status else None,
        "legacy_packets_open": (
            sum(bool(p["open"]) for p in owner_status["packets"]) if owner_status else None
        ),
        "legacy_packet_count": len(owner_status["packets"]) if owner_status else None,
        "treecap_verdict": cap["verdict"] if cap else None,
        "tree_bytes": cap["tree_bytes"] if cap else None,
        "headroom_bytes": cap["headroom_bytes"] if cap else None,
        "owed_growth_bytes": cap["owed_growth_bytes"] if cap else None,
        "chosen": None,
        "adopted": None,
        "decides_nothing": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--check", action="store_true", help="compare; write nothing")
    parser.add_argument(
        "--enforce", action="store_true", help="print the machine enforcement report; write nothing"
    )
    args = parser.parse_args(argv)
    try:
        if args.enforce:
            report = enforce_report()
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return report["exit_code"]
        stale, parts = check()
    except (PacketError, ts.Refused, odp.PacketError, egp.PolicyError) as e:
        print(f"owner-treecap-governance: {e}", file=sys.stderr)
        return 1
    if args.check:
        for rel in stale:
            print(f"{rel} is not what this tree gives: run `make owner-treecap-governance`")
        if not stale:
            count = parts["record"]["owner"]["packet_count"]
            print(f"current: {count} legacy packets open, nothing adopted or chosen")
        return 1 if stale else 0
    for rel, text in ((RECORD, parts["record_text"]), (PAGE, parts["page_text"])):
        (ROOT / rel).write_text(text)
        print(f"wrote {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
