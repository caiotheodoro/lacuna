#!/usr/bin/env python3
"""Owner choices left open by the decision log, each as an evidence packet.

  uv run python scripts/owner_decision_packets.py [--check|--status|--packet ID|
                                                   --validate-attestation FILE]

Typed prose is an AI reading; quoted clauses are held to entries. The scan reads state,
holders and readers, decoding compressed envelopes; holders are recursive but partial or
copied pins are missed and enforcement is not distinguished from history. `artifacts/release/*`
and this script's own files are excluded; readers are `scripts/` and `tests/` files naming
the path. No network.
This script prints and shape-validates only: it never adopts, signs, infers assent,
edits frozen files or treats shape as identity, review or intent. Constants below govern
adoption and rollback.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import hashlib
import json
import re
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402
import tree_size_owner_execution as tse  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOG = "docs/DECISIONS.md"
RECORD = "tests/fixtures/repro/owner_decision_packets.json"
PAGE = "docs/OWNER-DECISION-PACKETS.md"
SELF = ("scripts/owner_decision_packets.py", "tests/test_owner_decision_packets.py", RECORD, PAGE)
FROZEN_MANIFEST = "tests/fixtures/frozen-sha256.json"
SCAN_LEFT_OUT = ("artifacts/release/*",)
LEDGER = 247  # the entry whose last line but one lists the open choices
LEAVE = "leave"
COMPACT_PAGE_BYTE_CAP = 10_000
W27_PROCESS_DECISIONS = tuple(range(352, 359))
W28_PROCESS_DECISIONS = tuple(range(359, 370))
# The byte-cap script owns the registered process-repair path list. Using it here keeps
# removal accounting in one place instead of making this review surface a second copy.
PROCESS_REPRESENTATION_PATHS = tse.PROCESS_REPAIR_PATHS

_ENTRY = re.compile(r"(?m)^(?=\*\*D[1-9][0-9]*\. )")
_NUMBER = re.compile(r"\*\*D([1-9][0-9]*)\. ")
_OWNER_BULLET = re.compile(r"^- \*\*(For the owner|The owner's part|Decided|Not decided)\.\*\* ")
_HEX = re.compile(rb"(?<![0-9a-f])(?:[0-9a-f]{64}|[0-9a-f]{40})(?![0-9a-f])")
_CITES = re.compile(r"(?<![A-Za-z0-9_])D([1-9][0-9]{0,2})(?![A-Za-z0-9_])")
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


class PacketError(Exception):
    pass


# --------------------------------------------------------------------------- the packets
#
# One dict a question. `options[0]` is always `leave`: what holds if the owner says
# nothing. An option's `edits` are files of the tree it would change by hand; `remake`
# are make targets that write the generated files that follow. `waits_for` names packets
# whose answer changes what this one's options mean; `same_as` names packets that ask the
# same thing in another entry. `package` names a record that already lays the choice
# out, with the command that prints or applies it. `state` says where an adoption would
# be written; None means no file would hold one, only an entry of the log.


def _opt(name, means, *, edits=(), remake=(), back="", science="", outside=""):
    return {
        "name": name,
        "means": means,
        "edits": list(edits),
        "remake": list(remake),
        "way_back": back,
        "for_the_results": science,
        "outside_the_tree": outside,
    }


def _leave(means, science=""):
    return _opt(LEAVE, means, science=science)


# --------------------------------------------------------------------------- governance
#
# The packet record is written by an AI assistant. These blocks make that limit explicit
# in data rather than only in prose. They authorize nothing: there is no adoption command
# in this repository, and the attestation schema is a shape check for a statement the owner
# alone can truthfully make. `signature` is required to be null because no owner key or
# signature exists here; a shape-valid attestation is evidence of neither identity nor intent.

OWNER_UNREAD_MARKS = (
    "the owner has not read it",
    "not read by the owner",
    "none has been read by the owner",
)
ATTESTATION_VERSION = "lacuna-owner-attestation/1"
ATTESTATION_STATEMENT = (
    "I am the owner; I have read the packet, the evidence it names and the rollback text; "
    "I authorize exactly the named option."
)
ATTESTATION_REQUIRED = {
    "schema": f"exactly {ATTESTATION_VERSION}",
    "packet_id": "a packet id of the current record",
    "option": "exactly one option name of that packet",
    "owner": "a non-empty string naming the owner",
    "statement": f"exactly: {ATTESTATION_STATEMENT}",
    "decision_entry": "D followed by the number of an entry present in docs/DECISIONS.md",
    "record_sha256": "the lowercase SHA-256 of the current packet record's bytes",
    "date_utc": "a UTC calendar date as YYYY-MM-DD",
    "rollback_read": "true",
    "signature": "null: no owner key or signature exists in this repository",
}
ATTESTATION_OPTIONAL = {"notes": "a string; it changes no requirement"}
ADOPTION_BOUNDARIES = {
    "schema": "lacuna-owner-adoption-boundaries/1",
    "authority": "the owner alone",
    "no_adoption_mechanism_exists": True,
    "this_script_may": [
        "read the log, records and working copy",
        "print packets, status and the attestation shape",
        "validate the shape of an attestation file without judging its truth",
    ],
    "this_script_may_not": [
        "adopt an option",
        "write or sign an attestation as the owner",
        "infer owner assent from an AI-written entry",
        "edit a frozen file",
        "treat a shape-valid attestation as proof of identity, review or intent",
    ],
    "required_before_any_adoption": [
        "the owner personally chooses exactly one named option",
        "the owner writes or dictates a new decision-log entry for that choice",
        "the attestation has the schema below, with rollback_read true and signature null",
        "the packet record hash in the attestation is the hash of the record then current",
        "the rollback text of the chosen option is copied into the operator's plan",
        "every packet the choice waits for is resolved or explicitly left unresolved in that entry",
        "an option that edits a frozen file is not delegated at all: it is owner-alone",
    ],
    "after_an_adoption": [
        "the status output is read; where the packet has a state file it must read not open, "
        "and where it has none the adopting later entry must be named",
        "the packet record and page are regenerated and their check is run",
        "the adoption commit and any rollback commit remain visible in git history",
    ],
}
OPERATOR_PACKET_RULES = {
    "schema": "lacuna-owner-operator-packet/1",
    "read_only_commands": [
        "uv run python scripts/owner_decision_packets.py --packet PACKET_ID",
        "uv run python scripts/owner_decision_packets.py --operator-packet PACKET_ID",
        "uv run python scripts/owner_decision_packets.py --status-json",
        "uv run python scripts/owner_decision_packets.py --review-packet PACKET_ID",
        "uv run python scripts/owner_decision_packets.py --review-census",
        "uv run python scripts/owner_decision_packets.py --validate-attestation FILE",
    ],
    "forbidden_as_operator_actions": [
        "creating an attestation whose statement the owner did not personally make",
        "signing for the owner or enrolling a key for the owner",
        "changing a packet option, frozen file, registered verdict or sealed artifact",
        "using validation of shape as adoption",
    ],
    "rollback_rule": "rollback is the chosen option's way_back text; it is never automatic",
    "adoption_is_not_one_of_the_commands": True,
}


def owner_review_of(entry: str) -> dict:
    """The owner-review status an entry itself records, as data.

    This reads only explicit sentences. `not_recorded` is not evidence that the owner read
    anything; it means the entry does not carry one of the exact marks above.
    """
    lower = entry.lower()
    mark = next((m for m in OWNER_UNREAD_MARKS if m in lower), None)
    return {
        "status": "explicitly_owner_unread" if mark else "not_recorded",
        "mark": mark,
    }


def rollback_of(option: dict) -> dict:
    """A normalized reading of the typed `way_back` text; the text remains authoritative."""
    if option["name"] == LEAVE:
        kind = "no_change_to_roll_back"
    elif option["way_back"].startswith("Not laid out"):
        kind = "not_laid_out"
    elif "`git revert`" in option["way_back"]:
        kind = (
            "git_revert_plus_named_regeneration"
            if option["remake"] or "made again" in option["way_back"]
            else "git_revert"
        )
    else:
        kind = "recorded_text_only"
    out = {"kind": kind}
    if "bytes return" in option["way_back"] or "gives_the_bytes_before" in option["way_back"]:
        out["restores_bytes_claimed"] = True
    return out


def cascade_for(packets: list[dict]) -> dict:
    pairs = {
        frozenset((f"{p['id']}/{o['name']}", ref))
        for p in packets
        for o in p["options"]
        for ref in o["shares_edits_with"]
    }
    return {
        "schema": "lacuna-owner-cascade/1",
        "max_dependency_depth": max((p["dependency_depth"] for p in packets), default=0),
        "packets_waiting": sum(bool(p["waits_for"]) for p in packets),
        "packets_waited_on": sum(bool(p["waited_on_by"]) for p in packets),
        "edit_overlap_option_pairs": len(pairs),
        "options_editing_byte_cap_candidates": sum(
            bool(o["byte_cap_candidate_edits"]) for p in packets for o in p["options"]
        ),
        "acyclic_waiting_order": True,
        "detail_stored_in_fixedpoint": False,
        "adopts_or_ranks_nothing": True,
    }


def option_consequence_row(packet: dict, option: dict) -> dict:
    """Derived counts for one option; every null below is unknown, never zero cost."""
    edit_bytes = option.get("edit_bytes", {})
    shared = option.get("shares_edits_with", [])
    return {
        "option": option["name"],
        "tree_edit": {
            "files": len(option["edits"]),
            "bytes_now": sum(edit_bytes.values()),
            "frozen_files": len(option["edits_a_frozen_file"]),
            "outside_tree_effect": bool(option["outside_the_tree"]),
        },
        "cascade": {
            "regeneration_targets": len(option["remake"]),
            "direct_holders": len(
                {h for rel in option["edits"] for h in option["holders"].get(rel, ())}
            ),
            "frozen_holders": len(option["frozen_holders"]),
            "recursive_holders": len(option["further_holders"]),
            "readers": len({r for rel in option["edits"] for r in option["readers"].get(rel, ())}),
            "shares_edits_with": shared,
        },
        "rollback": {
            "kind": option["rollback"]["kind"],
            "authoritative_text_bytes": len(option["way_back"].encode()),
            "automatic": False,
            "rehearsed": False,
        },
        "result_consequence_recorded": bool(option["for_the_results"]),
        "byte_cost": {
            "current_input_bytes_by_file": edit_bytes,
            "current_input_bytes_total": sum(edit_bytes.values()),
            "byte_cap_candidate_classes_by_file": option.get("byte_cap_candidate_edits", {}),
            "regenerated_output_bytes": None,
            "command_execution_cost": None,
            "outside_tree_bytes_or_cost": None,
            "null_means_unpriced_not_zero": True,
            "shared_or_alternative_edits_make_totals_nonadditive": bool(shared),
        },
    }


def consequence_matrix(packet: dict) -> dict:
    rows = [option_consequence_row(packet, o) for o in packet["options"]]
    return {
        "schema": "lacuna-owner-option-consequence-matrix/1",
        "packet_id": packet["id"],
        "rows": rows,
        "matrix_is_derived_from_the_packet_scan": True,
        "adopts_or_ranks_nothing": True,
        "not_a_cost_estimate": "execution time, regenerated bytes and outside-tree cost "
        "are unpriced nulls",
    }


def adoption_preconditions(packet: dict, option: dict) -> dict:
    """The ordered gate an owner/operator would have to satisfy.

    Only the open-state and frozen-file surfaces are machine-assessed. Owner steps are
    unverified by construction; the output is never permission.
    """
    open_state = packet["state"]["open"]
    rows = [
        {
            "order": 1,
            "precondition": "the packet reads open in the current tree",
            "status": "machine_satisfied" if open_state else "blocked_not_open",
            "machine_checkable": True,
        },
        {
            "order": 2,
            "precondition": "the owner personally chooses exactly this one option",
            "status": "owner_required_unverified",
            "machine_checkable": False,
        },
        {
            "order": 3,
            "precondition": "the owner writes or dictates a new decision-log entry",
            "status": "owner_required_unverified",
            "machine_checkable": False,
        },
        {
            "order": 4,
            "precondition": "the evidence, holders and rollback text are read; "
            "the attestation says so",
            "status": "owner_required_unverified_shape_is_not_proof",
            "machine_checkable": False,
        },
        {
            "order": 5,
            "precondition": "the exact current record hash is copied into the attestation",
            "status": "owner_required_unverified",
            "machine_checkable": False,
            "shape_check_is_never_truth": True,
        },
        {
            "order": 6,
            "precondition": "the rollback text is copied into the operator plan before any edit",
            "status": (
                "operator_required_after_owner_entry"
                if option["name"] != LEAVE
                else "not_applicable_leave_makes_no_edit"
            ),
            "machine_checkable": False,
        },
    ]
    if packet["waits_for"]:
        rows.append(
            {
                "order": 7,
                "precondition": "every packet this choice waits for is resolved or "
                "explicitly left unresolved",
                "status": "owner_entry_required_unverified",
                "machine_checkable": False,
                "waits_for": packet["waits_for"],
            }
        )
    if option.get("shares_edits_with"):
        rows.append(
            {
                "order": 8,
                "precondition": "overlapping options are reconciled so no edit or byte "
                "is counted twice",
                "status": "owner_entry_required_unverified",
                "machine_checkable": False,
                "shares_edits_with": option["shares_edits_with"],
            }
        )
    rows.append(
        {
            "order": 9,
            "precondition": "frozen-file edits are owner-alone and never delegated",
            "status": (
                "owner_alone_required"
                if option["edits_a_frozen_file"]
                else "not_applicable_no_frozen_edit"
            ),
            "machine_checkable": True,
            "frozen_files": option["edits_a_frozen_file"],
        }
    )
    rows.append(
        {
            "order": 10,
            "precondition": "byte-cost accounting is read with null unpriced cost "
            "not treated as zero",
            "status": (
                "owner_required_unverified"
                if option["name"] != LEAVE
                else "not_applicable_leave_makes_no_edit"
            ),
            "machine_checkable": False,
        }
    )
    rows.append(
        {
            "order": 11,
            "precondition": "the after-adoption regeneration and status checks are "
            "named before edits",
            "status": (
                "operator_required_after_owner_entry"
                if option["name"] != LEAVE
                else "not_applicable_leave_makes_no_edit"
            ),
            "machine_checkable": False,
            "regeneration_targets": option["remake"],
        }
    )
    for order, row in enumerate(rows, 1):
        row["order"] = order
    return {
        "schema": "lacuna-owner-adoption-preconditions/1",
        "packet_id": packet["id"],
        "option": option["name"],
        "ordered_preconditions": rows,
        "owner_steps_this_script_cannot_satisfy": True,
        "chosen_or_permitted_by_this_output": False,
    }


def review_packet(packet: dict) -> dict:
    matrix = consequence_matrix(packet)
    return {
        "schema": "lacuna-owner-review-packet/1",
        "packet_id": packet["id"],
        "decision": packet["decision"],
        "owner_review": packet["owner_review"],
        "adopted": None,
        "chosen_applied_or_signed": False,
        "consequence_matrix": matrix,
        "adoption_preconditions_by_option": {
            o["name"]: adoption_preconditions(packet, o) for o in packet["options"]
        },
    }


def process_representation_accounting(root: Path = ROOT) -> dict:
    """Exact payload/envelope accounting of D352's four process records, read-only."""
    rows = []
    for rel in PROCESS_REPRESENTATION_PATHS:
        path = root / rel
        if not path.is_file():
            rows.append(
                {
                    "path": rel,
                    "present": False,
                    "storage": "absent",
                    "stored_envelope_or_plain_bytes": None,
                    "payload_bytes": None,
                    "payload_minus_stored_bytes": None,
                    "payload_hash_validated_by_reader": False,
                }
            )
            continue
        data = path.read_bytes()
        payload, kind = egp.json_representation_payload(data, rel)
        rows.append(
            {
                "path": rel,
                "present": True,
                "storage": kind,
                "stored_envelope_or_plain_bytes": len(data),
                "payload_bytes": len(payload),
                "payload_minus_stored_bytes": len(payload) - len(data),
                "payload_hash_validated_by_reader": kind == "compressed-envelope",
            }
        )
    present = [r for r in rows if r["present"]]
    return {
        "schema": "lacuna-process-representation-accounting/1",
        "rows": rows,
        "totals": {
            "present_files": len(present),
            "absent_files": len(rows) - len(present),
            "stored_envelope_or_plain_bytes": sum(
                r["stored_envelope_or_plain_bytes"] for r in present
            ),
            "payload_bytes": sum(r["payload_bytes"] for r in present),
            "payload_minus_stored_bytes": sum(r["payload_minus_stored_bytes"] for r in present),
            "totals_cover_present_rows_only": True,
        },
        "bankable_net_bytes_freed_now": 0,
        "already_applied_process_representation_not_owner_compression_relief": True,
        "machinery_registration_and_validation_costs_not_subtracted_here": True,
        "owner_compression_path_chosen_adopted_or_applied": False,
    }


def byte_cost_accounting(root: Path = ROOT) -> dict:
    tracked = tse.rows(root)
    tree_bytes = sum(r["bytes"] for r in tracked)
    limit_bytes = tse.limit(root)
    record_path = root / RECORD
    record = None
    if record_path.is_file():
        data = record_path.read_bytes()
        payload, kind = egp.json_representation_payload(data, RECORD)
        record = {
            "stored_envelope_bytes": len(data),
            "payload_bytes": len(payload),
            "payload_minus_stored_bytes": len(payload) - len(data),
            "storage": kind,
        }
    return {
        "schema": "lacuna-owner-review-byte-costs/1",
        "tracked_tree_bytes": tree_bytes,
        "tracked_tree_bytes_meaning": "tracked files as sized in the current working copy; "
        "uncommitted edits make this other than a commit invariant",
        "tracked_tree_files": len(tracked),
        "limit_bytes": limit_bytes,
        "headroom_bytes": limit_bytes - tree_bytes,
        "owner_decision_record": record,
        "d352_process_representation": process_representation_accounting(root),
        "option_cost_rule": "current input bytes are exact; unpriced regeneration, "
        "execution and outside-tree costs are null, never zero",
        "bytecap_owner_governance_command": "make bytecap-owner-governance",
        "bytecap_owner_governance_schema": "lacuna-bytecap-owner-governance/2",
        "compression_precondition_order": list(tse.COMPRESSION_PRECONDITION_ORDER),
        "scan_writes_nothing_and_applies_nothing": True,
    }


def post_ledger_review_rows(log: dict[int, str], packets: list[dict]) -> list[dict]:
    packeted = {p["decision"] for p in packets}
    rows = []
    for n in sorted(k for k in log if k > LEDGER + 1):
        text = log[n]
        owner_line = any(_OWNER_BULLET.match(line) for line in text.splitlines())
        rows.append(
            {
                "decision": f"D{n}",
                "owner_review": owner_review_of(text),
                "has_a_line_for_the_owner": owner_line,
                "packeted_choice": n in packeted,
                "surface": (
                    "packeted_owner_choice"
                    if n in packeted
                    else "owner_line_without_packet"
                    if owner_line
                    else "process_or_integration_entry"
                ),
            }
        )
    return rows


def owner_review_census(record: dict, root: Path = ROOT) -> dict:
    log = entries((root / LOG).read_text())
    rows = post_ledger_review_rows(log, record["packets"])
    wave27 = [r for r in rows if int(r["decision"][1:]) in W27_PROCESS_DECISIONS]
    wave28 = [r for r in rows if int(r["decision"][1:]) in W28_PROCESS_DECISIONS]
    matrix_rows = [row for p in record["packets"] for row in consequence_matrix(p)["rows"]]
    non_leave = [r for r in matrix_rows if r["option"] != LEAVE]
    distinct_files = sorted(
        {
            rel
            for p in record["packets"]
            for o in p["options"]
            if o["name"] != LEAVE
            for rel in o["edits"]
        }
    )
    return {
        "schema": "lacuna-owner-review-census/1",
        "adopted": None,
        "decided_by": None,
        "no_path_chosen_adopted_applied_or_signed": True,
        "owner_review": record["governance"]["owner_review"],
        "packets": {
            "total": len(record["packets"]),
            "open": sum(p["state"]["open"] for p in record["packets"]),
            "explicitly_owner_unread": sum(
                p["owner_review"]["status"] == "explicitly_owner_unread" for p in record["packets"]
            ),
            "consequence_matrix_summary": {
                "option_rows_including_leave": len(matrix_rows),
                "non_leave_options": len(non_leave),
                "options_editing_files": sum(bool(r["tree_edit"]["files"]) for r in non_leave),
                "options_with_outside_tree_effect": sum(
                    r["tree_edit"]["outside_tree_effect"] for r in non_leave
                ),
                "options_sharing_edits": sum(
                    bool(r["cascade"]["shares_edits_with"]) for r in non_leave
                ),
                "distinct_edited_files": len(distinct_files),
                "max_current_input_bytes_by_one_option": max(
                    (r["byte_cost"]["current_input_bytes_total"] for r in non_leave), default=0
                ),
                "totals_not_additive_across_options_or_alternatives": True,
                "unpriced_null_costs_are_not_zero": True,
            },
        },
        "post_ledger_entries": {
            "rows": rows,
            "explicitly_owner_unread": sum(
                r["owner_review"]["status"] == "explicitly_owner_unread" for r in rows
            ),
            "wave27_process_entries_d352_through_d358": wave27,
            "d352_through_d358_all_explicitly_owner_unread": len(wave27)
            == len(W27_PROCESS_DECISIONS)
            and all(r["owner_review"]["status"] == "explicitly_owner_unread" for r in wave27),
            "wave28_process_entries_d359_through_d369": wave28,
            "d359_through_d369_all_explicitly_owner_unread": len(wave28)
            == len(W28_PROCESS_DECISIONS)
            and all(r["owner_review"]["status"] == "explicitly_owner_unread" for r in wave28),
            "process_entries_are_not_owner_choices_by_this_scan": True,
        },
        "byte_cost_accounting": byte_cost_accounting(root),
        "adoption_precondition_surfaces": {
            "owner_decision_packets": ADOPTION_BOUNDARIES["required_before_any_adoption"],
            "exact_byte_compression_ordered_gate": [
                {"stage": stage, "target": tse.COMPRESSION_PRECONDITION_TARGETS[stage]}
                for stage in tse.COMPRESSION_PRECONDITION_ORDER
            ],
            "owner_entry_necessary_not_sufficient": True,
        },
        "machine_readable": True,
        "writes_nothing": True,
    }


def governance_for(packets: list[dict]) -> dict:
    unread, not_recorded = [], []
    for n in sorted({p["decision"] for p in packets}):
        statuses = {p["owner_review"]["status"] for p in packets if p["decision"] == n}
        (unread if statuses == {"explicitly_owner_unread"} else not_recorded).append(f"D{n}")
    return {
        "cascade": cascade_for(packets),
        "owner_review": {
            "schema": "lacuna-owner-review-status/1",
            "status": "all_packet_entries_explicitly_owner_unread" if not not_recorded else "mixed",
            "explicitly_owner_unread_decisions": unread,
            "without_an_exact_unread_mark": not_recorded,
            "not_recorded_means_unknown_not_read": True,
            "source": "the decision entries' own sentences, not a statement by the owner",
        },
        "adoption_boundaries": ADOPTION_BOUNDARIES,
        "attestation_schema": {
            "type": "object",
            "additional_properties": False,
            "required": ATTESTATION_REQUIRED,
            "optional": ATTESTATION_OPTIONAL,
            "shape_valid_is_not_true_or_authorized": True,
        },
        "operator_packet": OPERATOR_PACKET_RULES,
        "rollback": {
            "normalized_field": "rollback",
            "authoritative_text_field": "way_back",
            "automatic": False,
            "owner_authorization_required": True,
            "rehearsed": False,
        },
        "compact_keys": {
            "owner_review": "status and mark only; no mark means unknown, not evidence of reading",
            "authorization": "variable parts; all packets owner-only; scripts never adopt or sign",
            "rollback": "kind, with restores_bytes_claimed present only when true",
        },
    }


REVERT = "`git revert` of the commit that made it"
PAPER = "paper/lacuna-v1.tex"
PAPER_BACK = (
    REVERT + ", then `make paper`. The bytes return; the commit that last changed a source "
    "of the paper is then the revert, so the day git gives for the last source change is no "
    "longer the day the build record was made from (section 4 of "
    "docs/AVAILABILITY-OWNER-EXECUTION.md says this of any edit of a source)."
)
PAPER_SCIENCE = (
    "No figure of the paper moves. The paper then differs from the text on arXiv and at "
    "Zenodo by one more sentence, so it needs a version and a build record, and the choice "
    "of the day on the draft (D218) is asked again by the commit."
)
LISTING_EDITS = ("scripts/two_list_exact_coverage.py", "scripts/two_list_blocks_mnar.py")
LISTING_REMAKE = (
    "two-list-exact",
    "two-list-dependence",
    "two-list-alt-intervals",
    "two-list-blocks-mnar",
    "two-list-alt-dependence",
    "two-list-exact-peak-audit",
    "two-list-profile-peak-audit",
    "two-list-peak-audits-held",
    "statistical-claim-audit",
    "dataset-card-caveats",
    "floor",
    "card",
)
LISTING_BACK = (
    REVERT + " and of the commits of the records made again after it. Nothing is lost: "
    "every record is made from the scripts by its own target. The cost is the processor "
    "time of making them twice."
)
LISTING_SCIENCE = (
    "Post hoc records only. Every coverage of the profile interval that moves, moves down "
    "(section 6 of docs/TWO-LIST-PROFILE-PEAK-AUDIT.md), so D183's finding that the "
    "interval is under nominal with its own model true is not softened. No registered "
    "verdict, sealed artifact or figure of the paper at its printed places moves; one cell "
    "of the card does, which the audit's record names."
)

PACKETS: list[dict] = [
    # ------------------------------------------------------------------ D241
    {
        "id": "D241.1",
        "decision": 241,
        "topic": "the rig",
        "clause": "Whether `make release-evidence-run KIND=rig-smoke` should refuse "
        "without the gate.",
        "state": None,
        "evidence": ["docs/RIG-RUN-ENVELOPE.md", "scripts/rig_run_envelope.py"],
        "options": [
            _leave(
                "`make rig-run-gate` stays the first of the eight commands `make rig-run-steps` "
                "prints, and a person may still start the run without it. A run started on a "
                "working copy the gate would refuse leaves a record that "
                "`make rig-run-envelope` then holds to its commit after the fact.",
                "None. What is on file stays as it is; the check of a record against its "
                "commit is made after a run and not before it.",
            ),
            _opt(
                "require_the_gate",
                "`scripts/release_evidence.py run` calls the gate for the rig and refuses on "
                "its reasons.",
                edits=("scripts/release_evidence.py",),
                back=REVERT + ". No record is made from this file's bytes by a run.",
                science="None for a record on file. A later run cannot be started where a "
                "copied file is missing, of another mode or absent from the commit, so the "
                "class of record D241 could only detect afterwards is refused beforehand. "
                "The gate asks docker three reading commands, so the run command then needs "
                "docker to answer before it starts anything.",
            ),
        ],
    },
    {
        "id": "D241.2",
        "decision": 241,
        "topic": "the rig",
        "clause": "Whether the driver should hash what the gate checks (the modes, "
        "`.dockerignore`), "
        "which is a change to `scripts/rig_run.py` and makes every record on file `stale`.",
        "state": None,
        "same_as": ["D229.1"],
        "evidence": [
            "docs/RIG-RUN-ENVELOPE.md",
            "docs/RIG-INPUTS-EQUAL.md",
            "docs/PREREG-STUDY5.md",
        ],
        "options": [
            _leave(
                "The manifest of a run hashes what it hashes now. That the image copies the "
                "hashed set and no more is a check made beside the run (`copy-is-hashed`, "
                "`copied-equal`), not a field of the record. A file mode stays in no hash of "
                "the manifest.",
                "Every rig record on file keeps the word it has. A record does not by itself "
                "show the modes or the `.dockerignore` it ran under.",
            ),
            _opt(
                "hash_in_the_driver",
                "`scripts/rig_run.py` writes the modes and the `.dockerignore` into the "
                "manifest of each run.",
                edits=("scripts/rig_run.py",),
                remake=("rig-inputs-equal-doc", "rig-run-envelope-doc"),
                back=REVERT + ", then the two pages made again. A record made by the changed "
                "driver stays on file as a record of that driver.",
                science="The driver is not in the frozen list, and a frozen registration "
                "holds its present hash: the holders listed say which. After the edit that "
                "registration names bytes the tree no longer has, and it cannot be edited to "
                "follow. Every rig record on file reads `stale` (D241), so no release has a "
                "rig record until the rig is run again under the new driver. What a run "
                "under a driver other than the one a registration names is worth to that "
                "registration is the owner's to say and is not judged here.",
            ),
        ],
    },
    {
        "id": "D241.3",
        "decision": 241,
        "topic": "the rig",
        "clause": "Whether `rig-smoke-record`'s own refusal, which reads `git status` of "
        "four paths, "
        "should read the whole working copy: a change to a recipe D229 compares.",
        "state": None,
        "evidence": ["docs/RIG-INPUTS-EQUAL.md", "docs/RIG-RUN-ENVELOPE.md", "Makefile"],
        "options": [
            _leave(
                "The recipe refuses a change under `src`, `rig`, `scripts` or to `uv.lock` and "
                "nothing else. An uncommitted change elsewhere that the image copies is "
                "caught by `make rig-run-gate` if it is run, and by nothing in the recipe.",
                "A record's `source_worktree_dirty: false` keeps meaning those four paths.",
            ),
            _opt(
                "read_the_whole_working_copy",
                "The recipe of `rig-smoke-record` in the `Makefile` refuses any uncommitted "
                "change.",
                edits=("Makefile",),
                remake=("rig-inputs-equal-doc", "rig-run-envelope-doc"),
                back=REVERT + ", then the two pages made again.",
                science="None for a figure. `make rig-inputs-equal` compares the two recipes "
                "at a record's commit and at a ref, so every record made before the edit "
                "then reads as made under another recipe, in the column that says a change "
                "reaches the record and not the run.",
            ),
        ],
    },
    # ------------------------------------------------------------------ D243
    {
        "id": "D243.1",
        "decision": 243,
        "topic": "the printed claims",
        "clause": "Whether the card should carry the library's figures and the floor "
        "rows, with D234's "
        "record made again or its pin narrowed to the cells it copies;",
        "state": None,
        "waits_for": ["D234.1"],
        "evidence": [
            "docs/STATISTICAL-CLAIM-AUDIT.md",
            "tests/fixtures/repro/statistical_claim_audit.json",
            "artifacts/robustness/two-list-profile-peak-audit.json",
        ],
        "options": [
            _leave(
                "The card's `two_list_exact` block keeps the listing's figures and no floor "
                "row. The first table of docs/STATISTICAL-CLAIM-AUDIT.md holds what the block "
                "would hold.",
                "Rule 5 of AGENTS.md asks for the floor in every table, and this block of "
                "the card has none. The lowest figure of D183's grid stays printed above "
                "the library's in the last place the card prints.",
            ),
            _opt(
                "card_and_d234_made_again",
                "`scripts/make_card.py` writes the library's figures and the floor rows beside "
                "the block, and D234's record, which pins the card whole, is made again.",
                edits=("scripts/make_card.py", "MEASUREMENT_CARD.json"),
                remake=(
                    "card",
                    "two-list-profile-peak-audit",
                    "statistical-claim-audit",
                    "floor",
                    "dataset-card-caveats",
                ),
                back=REVERT + " and of the records made again; each is made from the scripts.",
                science="The card gains rows that are less flattering than the ones it has. "
                "No verdict moves. If D234.1 is answered with a corrected listing the card's "
                "cell moves again, so made before that answer this is made twice.",
            ),
            _opt(
                "card_and_pin_narrowed",
                "The same block, and `scripts/two_list_profile_peak_audit.py` pins only the "
                "cells of the card it copies.",
                edits=(
                    "scripts/make_card.py",
                    "MEASUREMENT_CARD.json",
                    "scripts/two_list_profile_peak_audit.py",
                ),
                remake=("card", "two-list-profile-peak-audit", "statistical-claim-audit"),
                back=REVERT + " and of the records made again.",
                science="As the option above for the card. D234's record then no longer "
                "says the whole card is the one it read: a later change to another block of "
                "the card would not stop its quick check.",
            ),
        ],
    },
    {
        "id": "D243.2",
        "decision": 243,
        "topic": "the printed claims",
        "clause": "whether the paper's item should gain a sentence naming D208, D222 and D233;",
        "state": None,
        "same_as": ["D222.4", "D233.2"],
        "waits_for": ["D218.3"],
        "evidence": ["docs/STATISTICAL-CLAIM-AUDIT.md", PAPER, "paper/lacuna-v1.build.json"],
        "options": [
            _leave(
                "The paper's item says no other interval was tried in its listings, which is "
                "true of the two it reports. The later entries are named in the README and "
                "in `llms.txt` and not in the paper.",
                "A reader of the paper alone does not learn that four other intervals were "
                "listed since, or that the listing was audited against the library.",
            ),
            _opt(
                "add_the_sentence",
                "One sentence in the limitations of the paper's source.",
                edits=(PAPER,),
                remake=("paper", "statistical-claim-audit", "availability-owner-execution"),
                back=PAPER_BACK,
                science=PAPER_SCIENCE,
                outside="arXiv and Zenodo hold the text without the sentence; replacing "
                "either is the owner's and no script here does it.",
            ),
        ],
    },
    {
        "id": "D243.3",
        "decision": 243,
        "topic": "the printed claims",
        "clause": "whether the Status table should carry a floor column;",
        "state": None,
        "evidence": [
            "docs/STATISTICAL-CLAIM-AUDIT.md",
            "docs/FLOOR-REPORT.md",
            "docs/FLOOR-LINKAGE.md",
            "tests/claims_map.json",
        ],
        "options": [
            _leave(
                "The Status section prints simulated coverages with no floor beside each; "
                "the generated block D243 added says the tally and points at the page.",
                "The floor is reported for the section as a count, on another line than "
                "the figures it is about.",
            ),
            _opt(
                "floor_column",
                "A column of the README's Status table, each cell bound in "
                "`tests/claims_map.json` to the ledger it is read from.",
                edits=("README.md", "tests/claims_map.json"),
                remake=("statistical-claim-audit", "availability-owner-execution"),
                back=REVERT + ", then the two records made again.",
                science="Most of the coverages a ledger reads lose to `union_bound` by the "
                "ledgers' rule (D243), and the table would say so cell by cell. The rule "
                "asks for the nominal level and is not a study's registered criterion; a "
                "column needs that said beside it. Part of the figures have no ledger "
                "reading, and their cells would have to say that and not be left empty.",
            ),
        ],
    },
    {
        "id": "D243.4",
        "decision": 243,
        "topic": "the printed claims",
        "clause": "whether D222's page should print its gap before rounding, which moves "
        "its pinned hash.",
        "state": None,
        "waits_for": ["D234.1"],
        "evidence": [
            "docs/STATISTICAL-CLAIM-AUDIT.md",
            "docs/TWO-LIST-ALT-DEPENDENCE.md",
            "artifacts/robustness/two-list-alt-dependence.json",
        ],
        "options": [
            _leave(
                "D222's page prints a zero for the furthest its part 4 sits from its own "
                "listing. Section 3 of docs/STATISTICAL-CLAIM-AUDIT.md says how to read it: "
                "the two listings agree to the record's places.",
                "A reader of D222's page alone reads a zero that is a gap between rounded figures.",
            ),
            _opt(
                "print_the_gap_before_rounding",
                "`scripts/two_list_alt_dependence.py` takes the gap before it rounds, and its "
                "record and page are made again.",
                edits=("scripts/two_list_alt_dependence.py",),
                remake=(
                    "two-list-alt-dependence",
                    "two-list-profile-peak-audit",
                    "statistical-claim-audit",
                    "dataset-card-caveats",
                ),
                back=REVERT + " and of the records made again.",
                science="One printed line of a post hoc page. No coverage, interval or "
                "verdict moves. D234's record pins the script and the record, so it is "
                "made again with them; if D234.1 is answered with a corrected listing the "
                "same record is made again for that too, and the two are one job.",
            ),
        ],
    },
    # ------------------------------------------------------------------ D244
    {
        "id": "D244.1",
        "decision": 244,
        "topic": "the dataset",
        "clause": "which option ships;",
        "state": None,
        "same_as": ["D236.1"],
        "waits_for": ["D234.1"],
        "package": {
            "record": "tests/fixtures/dataset_upload/readiness.json",
            "page": "docs/DATASET-UPLOAD.md",
            "command": "make dataset-upload-readiness-check",
            "options_at": "options",
            "option_key": "option",
            "option_fields": [
                "what",
                "builds",
                "files_added_to_todays_build",
                "files_removed_from_todays_build",
                "files_changed_from_todays_build",
                "validator_checks_failed",
                "privacy_rescan_passed",
            ],
        },
        "evidence": ["docs/DATASET-UPLOAD.md", "docs/DATASET-CAVEATS.md"],
        "options": [
            _leave(
                "Option A of the page: the page of caveats ships and the records it is made "
                "from do not.",
                "A user of the dataset reads the later negative results as a generated "
                "summary and cannot open the records behind it without the code repository.",
            ),
            _opt(
                "ship_the_records",
                "Options B or C of the page: the six records, or those and the two audits, "
                "move from `NOT_SHIPPED` to `SHIPPED_RESULTS` in the builder and the "
                "validator, and the dataset tests' pins follow.",
                edits=(
                    "scripts/build_dataset.py",
                    "scripts/validate_dataset.py",
                    "tests/test_dataset.py",
                    "tests/test_dataset_mutations.py",
                ),
                remake=(
                    "dataset-card-dry-run",
                    "dataset-upload-readiness",
                    "dataset-tests-profile",
                ),
                back=REVERT + ", then the three records made again. Once uploaded, see D244.4.",
                science="The gates pass on each option as built in memory (the record's "
                "table). The card is byte for byte the same and would not name the records "
                "shipped. A shipped record cannot be made again from the dataset alone: its "
                "inputs stay in the code repository, which is the reason on file for not "
                "shipping and which no gate speaks to. The dataset tests were run on no "
                "option.",
                outside="Nothing until an upload; an upload is public.",
            ),
            _opt(
                "ship_neither",
                "Option D of the page: D236 taken back, so the page of caveats does not ship.",
                edits=("scripts/build_dataset.py", "scripts/validate_dataset.py"),
                remake=("dataset-card-dry-run", "dataset-upload-readiness"),
                back=REVERT + ", then the two records made again.",
                science="The dataset then carries none of the later negative results. The "
                "record shows the validator still passes although the card sends a reader "
                "to the page: no check holds that sentence of the card to a file that ships.",
            ),
        ],
    },
    {
        "id": "D244.2",
        "decision": 244,
        "topic": "the dataset",
        "clause": "whether D234's choice comes first;",
        "state": None,
        "waits_for": ["D234.1"],
        "evidence": ["docs/DATASET-UPLOAD.md", "docs/TWO-LIST-PROFILE-PEAK-AUDIT.md"],
        "options": [
            _leave(
                "No order is fixed. A revision that ships records before D234.1 is answered "
                "ships the figures the audit lists as slightly above the library's.",
                "Bears only on D244.1's options that ship records; the page of caveats "
                "already reports both audits.",
            ),
            _opt(
                "d234_first",
                "No record of the listing ships until D234.1 is answered and, if it is "
                "answered with a corrected listing, until the records are made again.",
                back="An order, not an edit: nothing to take back.",
                science="A shipped record then never needs a later revision for the "
                "listing's sake. The dataset's next revision waits for the hours D234.1's "
                "options B and C cost.",
            ),
        ],
    },
    {
        "id": "D244.3",
        "decision": 244,
        "topic": "the dataset",
        "clause": "whether the dataset goes up before the next holder or only by the "
        "release's runbook;",
        "state": None,
        "same_as": ["D236.2"],
        "evidence": ["docs/DATASET-UPLOAD.md", "docs/RELEASE.md"],
        "options": [
            _leave(
                "Nothing is uploaded. The Hub keeps the revision it has; the build recorded "
                "in the tree is of a later tree than the one published.",
                "The published dataset does not carry the page of caveats.",
            ),
            _opt(
                "before_the_next_holder",
                "The commands of docs/DATASET-UPLOAD.md, run by the owner with a key.",
                back="`scripts/dataset_rollback.py --yes-rollback`, the owner's; see D244.4 "
                "for what it does not undo.",
                science="None for a figure. The rehearsal of the next release holder reads "
                "the Hub, so it is then made against the new head, and `make release-drift` "
                "at the present holders says moved.",
                outside="A public commit on the Hub.",
            ),
            _opt(
                "by_the_runbook_only",
                "The dataset goes up as a step of `make release-runbook`'s script, at a "
                "holder, with the publisher told which Hub commit it may replace.",
                back="As above.",
                science="None for a figure. The dataset and the code are then published "
                "from one commit, which the release manifest names.",
                outside="A public commit on the Hub, at the release.",
            ),
        ],
    },
    {
        "id": "D244.4",
        "decision": 244,
        "topic": "the dataset",
        "clause": "whether a rollback that leaves the upload's commit in history is enough.",
        "state": None,
        "evidence": ["docs/DATASET-UPLOAD.md", "scripts/dataset_rollback.py"],
        "options": [
            _leave(
                "The way back on file is one new commit that restores the files of an "
                "earlier Hub commit. The upload's commit stays reachable by its id, and a "
                "copy made in between stays where it is.",
                "Enough for a wrong figure or a wrong file. Not enough for a file that "
                "should never have been public.",
            ),
            _opt(
                "ask_for_more_than_a_rollback",
                "A removal of history on the Hub is wanted before any upload is allowed. "
                "docs/DATASET-UPLOAD.md says the Hub's client has an operation that squashes "
                "a branch and that it is not run, rehearsed or scripted here.",
                back="None: the Hub's documentation calls that operation not revertible, "
                "by the page's account.",
                science="None for a figure. It would take the earlier revisions of the "
                "dataset with it, which earlier releases name.",
                outside="The Hub; nothing in the tree.",
            ),
        ],
    },
    # ------------------------------------------------------------------ D245
    {
        "id": "D245.1",
        "decision": 245,
        "topic": "the listing",
        "clause": "Whether D233's corrected figures should be summed rather than "
        "subtracted from rounded "
        "ones, when D233 and D234 are decided;",
        "state": None,
        "waits_for": ["D234.1"],
        "evidence": [
            "docs/TWO-LIST-PEAK-AUDITS-HELD.md",
            "tests/fixtures/repro/two_list_peak_audits_held.json",
            "artifacts/robustness/two-list-exact-peak-audit.json",
        ],
        "options": [
            _leave(
                "D233's record keeps figures made by subtracting from a figure D183 had "
                "rounded; D234's are summed and rounded once. On a few figures the two "
                "differ in the last place, and docs/TWO-LIST-PEAK-AUDITS-HELD.md lists each.",
                "Two records in the tree give two last digits for the same quantity, and a "
                "third page says which and why. No surface prints that place.",
            ),
            _opt(
                "sum_in_d233",
                "`scripts/two_list_exact_peak_audit.py` sums and rounds once, and its "
                "record and page are made again.",
                edits=("scripts/two_list_exact_peak_audit.py",),
                remake=(
                    "two-list-exact-peak-audit",
                    "two-list-peak-audits-held",
                    "statistical-claim-audit",
                    "dataset-card-caveats",
                ),
                back=REVERT + " and of the records made again.",
                science="A last place of a post hoc audit. The README prints the figure to "
                "fewer places and is not affected (D245). If D234.1 is answered with a "
                "corrected listing, D233's record is made again in any case and this is "
                "part of that job.",
            ),
        ],
    },
    {
        "id": "D245.2",
        "decision": 245,
        "topic": "the listing",
        "clause": "and whether the third reading should be run to the audits' largest count before "
        "either is.",
        "state": None,
        "evidence": [
            "docs/TWO-LIST-PEAK-AUDITS-HELD.md",
            "tests/fixtures/repro/two_list_peak_audits_held.json",
        ],
        "options": [
            _leave(
                "Above the count the page names, the two audits are held only to each "
                "other, and both find the top of the profile by a walk that is the top only "
                "if the profile has one peak. The page says how many worlds and rows that "
                "leaves.",
                "D234.1 is then answered on two programs that share a premise for the "
                "larger counts.",
            ),
            _opt(
                "run_it_first",
                "`scripts/two_list_peak_audits_held.py --largest N` to the audits' largest "
                "count, and the record and page written from it.",
                edits=("tests/fixtures/repro/two_list_peak_audits_held.json",),
                remake=("two-list-peak-audits-held",),
                back="`git checkout` of the record and the page: a run edits no script.",
                science="Either the premise holds to the largest count, or a profile with "
                "two peaks is found there and both audits' corrected figures are in "
                "question for those tables. D245 started it twice on a busy machine and "
                "neither run ended with a record; its cost on a quiet one is not on file.",
            ),
        ],
    },
    # ------------------------------------------------------------------ earlier entries
    {
        "id": "D207.1",
        "decision": 207,
        "topic": "the sealed comparison",
        "clause": "What is left to the owner is three choices, each with what follows.",
        "state": None,
        "evidence": [
            "tests/fixtures/repro/study5_dependence2_tolerance.json",
            "scripts/study5_dependence2_tolerance.py",
        ],
        "options": [
            _leave(
                "D207's choice C: the committed figures stay one kernel's rounding inside "
                "an envelope, as D169 decided.",
                "On the libraries D189 names the figure cannot be made twice; the envelope "
                "tests hold it to a range and not to a value.",
            ),
            _opt(
                "A_unseal_and_apply",
                "D207's choice A: the line `scripts/study5_dependence2_tolerance.py --patch` "
                "prints, applied to the sealed function.",
                edits=("scripts/study5_posthoc3.py",),
                back=REVERT + " and `scripts/hygiene.py --write-frozen` back to the "
                "earlier list. The entry that recorded the unsealing stays.",
                science="The edited file is frozen: its hash is in the frozen list and no "
                "lane may edit it, so this is the owner's alone and needs its own entry. "
                "D207 says three post hoc figures move and none of the sealed artifact's, "
                "and that whether the sealed artifact would be made again byte for byte "
                "was not tested.",
            ),
            _opt(
                "B_call_the_patched_text",
                "D207's choice B: the two scripts that are not sealed call the sealed text "
                "with one expression replaced, as D207's script does.",
                edits=("scripts/study5_dependence2.py", "scripts/study5_dependence.py"),
                back=REVERT + " and of the artifacts made again.",
                science="The same three post hoc figures move and no frozen hash does. "
                "Those artifacts then say they come from the sealed text with one "
                "expression replaced and not from the sealed function (D207).",
            ),
        ],
    },
    {
        "id": "D216.1",
        "decision": 216,
        "topic": "the evidence at a holder",
        "clause": "Whether `clone-dataset-step` or `hosted-at-holder` should be asked "
        "for by a release "
        "(`--require`), which would make them conditions and is not done here;",
        "state": None,
        "evidence": ["docs/EVIDENCE-COMPLETENESS.md", "scripts/evidence_completeness.py"],
        "options": [
            _leave(
                "`make evidence-completeness` requires `held` and prints the other claims as "
                "true or false with the reason.",
                "A release can be made whose clone did not run the dataset step; the "
                "twelfth wave's was, and its entry says so.",
            ),
            _opt(
                "require_them",
                "The release's steps call the command with `--require` naming the claims.",
                edits=("Makefile",),
                back=REVERT + ".",
                science="None for a figure. A release then cannot be called complete "
                "without a clone that built the dataset and a hosted run at the holder; the "
                "first adds the dataset's tests to the clone's hour.",
            ),
        ],
    },
    {
        "id": "D216.2",
        "decision": 216,
        "topic": "the evidence at a holder",
        "clause": "whether a second machine is worth its hour.",
        "state": None,
        "same_as": ["D230.5"],
        "evidence": ["docs/EVIDENCE-COMPLETENESS.md", "docs/EVIDENCE-OUT-OF-TREE.md"],
        "options": [
            _leave(
                "Every run on record is of one machine, shared with other jobs, and the "
                "pages say so.",
                "No claim of a second environment is made or can be.",
            ),
            _opt(
                "a_second_machine",
                "The protocol of docs/EVIDENCE-OUT-OF-TREE.md, on a machine the owner has.",
                back="A report kept outside the tree: nothing to take back.",
                science="The word a release may then use is the one that page fixes, and "
                "only where the records differ.",
                outside="A machine nothing in this work has.",
            ),
        ],
    },
    {
        "id": "D218.1",
        "decision": 218,
        "topic": "the citation files and arXiv",
        "clause": "`cite_arxiv` or not;",
        "state": {
            "file": "tests/fixtures/repro/availability_owner_adoption.json",
            "key": "adopted",
            "open_when": [],
        },
        "package": {
            "record": "tests/fixtures/repro/availability_owner_execution.json",
            "page": "docs/AVAILABILITY-OWNER-EXECUTION.md",
            "command": "uv run python scripts/availability_owner_execution.py --plan "
            "cite_arxiv --diff",
            "plan": "cite_arxiv",
        },
        "evidence": ["docs/AVAILABILITY-OWNER-DECISION.md", "docs/AVAILABILITY-OWNER-EXECUTION.md"],
        "options": [
            _leave(
                "`CITATION.cff` and `.zenodo.json` do not name the arXiv record.",
                "A reader of the citation files is not sent to the text on arXiv.",
            ),
            _opt(
                "cite_arxiv",
                "The plan of that name: the patch on file, applied by the owner's command, "
                "which refuses other bytes and writes who adopted it.",
                edits=(".zenodo.json", "CITATION.cff"),
                remake=("availability-owner-decision", "availability-owner-execution"),
                back="`scripts/availability_owner_execution.py --revert` before a commit; "
                "the table of section 4 of the page for each later stage.",
                science="No result. Which relation and type the files give the arXiv "
                "record is part of the choice (D218).",
            ),
        ],
    },
    {
        "id": "D218.2",
        "decision": 218,
        "topic": "the citation files and arXiv",
        "clause": "`replace_on_arxiv` or not;",
        "state": None,
        "evidence": ["docs/AVAILABILITY-OWNER-DECISION.md"],
        "options": [
            _leave(
                "The record at arXiv stays the text it is; the tree's paper is a later draft.",
                "The public text and the tree's differ, and the availability page says by "
                "which versions.",
            ),
            _opt(
                "replace_on_arxiv",
                "The owner replaces the record at arXiv. No script here sends anything to "
                "arXiv and no lane may.",
                back="None in the tree. arXiv keeps every version it was sent.",
                science="No result. The text replaced should be a tagged, built version; "
                "D243.2, D222.4 and D233.2 ask for sentences that would belong in it.",
                outside="arXiv, by the owner only.",
            ),
        ],
    },
    {
        "id": "D218.3",
        "decision": 218,
        "topic": "the citation files and arXiv",
        "clause": "`day_of_source`, `day_at_the_tag` or `leave`.",
        "state": {
            "file": "tests/fixtures/repro/availability_owner_adoption.json",
            "key": "day",
            "open_when": None,
        },
        "package": {
            "record": "tests/fixtures/repro/availability_owner_execution.json",
            "page": "docs/AVAILABILITY-OWNER-EXECUTION.md",
            "command": "uv run python scripts/availability_owner_execution.py --plan "
            "day_of_source --diff",
            "plan": "day_of_source",
        },
        "evidence": ["docs/AVAILABILITY-OWNER-DECISION.md", "docs/AVAILABILITY-OWNER-EXECUTION.md"],
        "options": [
            _leave(
                "The four surfaces keep the day they carry.",
                "The day on the draft is not the day of the last change to a source of "
                "the paper, and the decision page says by how much.",
            ),
            _opt(
                "day_of_source",
                "The plan of that name. The date line is itself a source of the paper, so "
                "the typed day is the source's day only if the commit is made on the day "
                "typed (D218).",
                edits=(".zenodo.json", "CITATION.cff", PAPER),
                remake=("paper", "availability-owner-decision", "availability-owner-execution"),
                back="As D218.1; for an edit of a source, the row of section 4 that says "
                "what a revert does to the day git gives.",
                science="No result. The build record of the paper is made again.",
            ),
            _opt(
                "day_at_the_tag",
                "The day is set when a version is tagged and not before; D218 calls it the "
                "choice that does not chase the day.",
                back="Nothing is edited until a tag.",
                science="No result.",
            ),
        ],
    },
    {
        "id": "D227.1",
        "decision": 227,
        "topic": "the citation files and arXiv",
        "clause": "Added: whether a release on GitHub deposits at Zenodo for this "
        "repository, which "
        "decides whether a release is a GitHub action only.",
        "state": None,
        "evidence": ["docs/AVAILABILITY-OWNER-EXECUTION.md", "docs/RELEASE.md"],
        "options": [
            _leave(
                "Not stated. Section 5 of the page lists the commands by the service each "
                "reaches, and cannot say whether a GitHub release reaches Zenodo.",
                "The runbook cannot say what a release publishes beyond GitHub.",
            ),
            _opt(
                "state_it",
                "The owner reads the setting at Zenodo and says which it is; an entry records it.",
                back="A fact, not an edit.",
                science="No result. If a release deposits, every release is a public "
                "deposit that cannot be withdrawn, and the citation files' identifiers "
                "follow it.",
                outside="Zenodo's settings for the repository, which only the owner can read.",
            ),
        ],
    },
    {
        "id": "D221.1",
        "decision": 221,
        "topic": "the indeterminate gate",
        "clause": "Which criterion the gate serves.",
        "state": {
            "file": "tests/fixtures/repro/sim_gate_owner_package.json",
            "key": "adopted",
            "open_when": None,
        },
        "same_as": ["D232.1"],
        "package": {
            "record": "tests/fixtures/repro/sim_gate_owner_package.json",
            "page": "docs/SIM-GATE-OWNER-PACKAGE.md",
            "command": "uv run python scripts/sim_gate_owner_package.py --plan CHOICE",
            "options_at": "choices",
        },
        "evidence": [
            "docs/SIM-GATE-OWNER-PACKAGE.md",
            "docs/SIM-GATE-OWNER-ATTACK.md",
            "docs/SIM-GATE-OWNER-CONSEQUENCES.md",
            "tests/fixtures/repro/sim_gate_owner_attack.json",
        ],
        "options": [
            _leave(
                "`lc_gated` is as registered. The record's default is `leave`.",
                "The gate keeps what it does with an indeterminate ratio handed to it, "
                "which D175 to D206 "
                "describe; the artifact's unreproduced values stay unreproduced under "
                "every option (section 7 of the package's page).",
            ),
            _opt(
                "a_new_name",
                "`new_name:refuse_tolerant` or `new_name:drop_tolerant`: a second estimator "
                "beside the registered one. The package's `--plan` prints the steps and "
                "`--apply` drafts the entry.",
                edits=("src/lacuna/estimators/diagnostics.py",),
                back=REVERT + "; the package's page gives the records to make again.",
                science="An estimator added after the freeze: AGENTS.md asks for an entry "
                "that marks every affected table post hoc. The registered rows do not "
                "move. Which of the two follows from the criterion: D221's record names "
                "three criteria and the choice each leads to, with a world for and worlds "
                "against.",
            ),
            _opt(
                "change_in_place",
                "`change_in_place:refuse_tolerant` or `change_in_place:drop_tolerant`: the "
                "registered function edited.",
                edits=("src/lacuna/estimators/diagnostics.py",),
                back=REVERT + ", and every record that pins a file of `src/` made again "
                "twice; the package's record lists them.",
                science="Every `lc_gated` row is then of a function other than the one "
                "registered, and the records that pin `src/` are made again. The package's "
                "record says what holds such a row.",
            ),
        ],
    },
    {
        "id": "D232.1",
        "decision": 232,
        "topic": "the indeterminate gate",
        "clause": "Two numbers and a choice: how many right bounded reports to give up "
        "for one wrong one "
        "spared, and how likely a world with an unseen share is against one with none that looks "
        "the same.",
        "state": {
            "file": "tests/fixtures/repro/sim_gate_owner_consequences.json",
            "key": "adopted",
            "open_when": None,
        },
        "same_as": ["D221.1"],
        "package": {
            "record": "tests/fixtures/repro/sim_gate_owner_consequences.json",
            "page": "docs/SIM-GATE-OWNER-CONSEQUENCES.md",
            "command": "uv run python scripts/sim_gate_owner_consequences.py --tradeoff "
            "--cost C --prior P",
        },
        "evidence": ["docs/SIM-GATE-OWNER-CONSEQUENCES.md"],
        "options": [
            _leave(
                "No weight and no prior are stated, and D221.1 is answered, if at all, by "
                "a criterion in words.",
                "The record's break-even priors stay arithmetic on worlds chosen to be "
                "hard; its page says they are not a recommendation.",
            ),
            _opt(
                "state_the_two_numbers",
                "The owner gives a weight and a prior; the command prints what each option "
                "costs at them and `--apply CHOICE --cost C --prior P` writes them into "
                "the draft entry.",
                back="Numbers in a draft entry; nothing in the tree moves until D221.1's "
                "option is applied.",
                science="The choice between refusing and dropping is then a stated trade "
                "and can be checked against the record by anyone. The worlds are not the "
                "registered scenarios and are in no sweep or artifact.",
            ),
        ],
    },
    {
        "id": "D222.1",
        "decision": 222,
        "topic": "the two-list intervals",
        "clause": "Whether D208's candidates are still candidates given this record;",
        "state": None,
        "evidence": ["docs/TWO-LIST-ALT-DEPENDENCE.md", "docs/TWO-LIST-ALT-INTERVALS.md"],
        "options": [
            _leave(
                "None of D208's intervals is adopted, and none is ruled out in words.",
                "The profile interval's results stand; the pages list the others beside "
                "it under independence and under dependence.",
            ),
            _opt(
                "rule_them_out",
                "An entry that says the candidates are closed on D222's record.",
                back="An entry is not removed; a later entry may reopen them.",
                science="No estimator, table or verdict moves. It closes a line of post "
                "hoc work and should say on which worlds, since the listings are of the "
                "model's worlds and not of runs.",
            ),
        ],
    },
    {
        "id": "D222.2",
        "decision": 222,
        "topic": "the two-list intervals",
        "clause": "whether the next interval tried is one over a stated range of odds ratios;",
        "state": None,
        "evidence": ["docs/TWO-LIST-ALT-DEPENDENCE.md", "docs/TWO-LIST-DEPENDENCE.md"],
        "options": [
            _leave(
                "No further interval is tried.", "The open item of the findings page stays open."
            ),
            _opt(
                "try_it",
                "A new post hoc script and record; nothing on file is edited.",
                back="Its commits reverted; nothing reads them.",
                science="An interval added after the freeze is post hoc and needs the "
                "entry AGENTS.md asks for. The range of odds ratios would be chosen "
                "knowing every result, and the entry has to say so.",
            ),
        ],
    },
    {
        "id": "D222.3",
        "decision": 222,
        "topic": "the two-list intervals",
        "clause": "whether D183's listing should search further for the top of the "
        "profile, which would "
        "move its pinned hash and every record that pins it;",
        "state": None,
        "same_as": ["D233.1", "D234.1"],
        "evidence": ["docs/TWO-LIST-PROFILE-PEAK-AUDIT.md"],
        "options": [
            _leave("See D234.1, which lays the same question out with its record.", ""),
        ],
    },
    {
        "id": "D222.4",
        "decision": 222,
        "topic": "the two-list intervals",
        "clause": "whether the paper's limitations should say that an exact interval "
        "under the model is "
        "not a robust one.",
        "state": None,
        "same_as": ["D243.2", "D233.2"],
        "waits_for": ["D218.3"],
        "evidence": ["docs/TWO-LIST-ALT-DEPENDENCE.md", PAPER],
        "options": [
            _leave(
                "The paper does not say it; the README's limitations and `llms.txt` do, in "
                "words held to the artifacts by tests.",
                "As D243.2.",
            ),
            _opt(
                "add_the_sentence",
                "One sentence in the limitations of the paper's source; one edit with "
                "D243.2 and D233.2 if those are also wanted.",
                edits=(PAPER,),
                remake=("paper", "statistical-claim-audit", "availability-owner-execution"),
                back=PAPER_BACK,
                science=PAPER_SCIENCE,
                outside="As D243.2.",
            ),
        ],
    },
    {
        "id": "D226.1",
        "decision": 226,
        "topic": "the rig",
        "clause": "Whether a rig record that is `inputs-equal` is enough at a release, "
        "or a run at each "
        "holder is wanted.",
        "state": None,
        "evidence": [
            "docs/RIG-INPUTS-EQUAL.md",
            "docs/RIG-RUN-ENVELOPE.md",
            "docs/EVIDENCE-COMPLETENESS.md",
        ],
        "options": [
            _leave(
                "D229's default: `inputs-equal` with `unhashed-equal` yes is accepted, and "
                "the collection does not ask for a run.",
                "A release may carry a rig record of an earlier commit whose hashed inputs "
                "are this commit's. It is not a run of this release, and the page says "
                "what the word does not compare.",
            ),
            _opt(
                "a_run_at_each_holder",
                "`--require-run=rig-smoke` at the collection and "
                "`make rig-inputs-equal RIG_INPUTS_EQUAL_ARGS=--require=run-at-this-holder` "
                "at the tip (D229). No file is edited: both are flags.",
                back="The flags left off.",
                science="Each release then has a rig run of its own tree. It costs a run "
                "with docker at each holder; the twelfth wave made one (D248), so the "
                "order is known to be walkable.",
            ),
        ],
    },
    {
        "id": "D229.1",
        "decision": 229,
        "topic": "the rig",
        "clause": "Whether `.dockerignore` should be among the files the manifest hashes "
        "is a change to "
        "the sealed driver's neighbourhood and is not made here.",
        "state": None,
        "same_as": ["D241.2"],
        "evidence": ["docs/RIG-INPUTS-EQUAL.md"],
        "options": [
            _leave("See D241.2, which asks it with the modes and with what D241 computed.", "")
        ],
    },
    {
        "id": "D230.1",
        "decision": 230,
        "topic": "the evidence at a holder",
        "clause": "whether an `exact` report of the last holder is worth its hour at each release;",
        "state": None,
        "evidence": ["docs/EVIDENCE-OUT-OF-TREE.md", "docs/EVIDENCE-COMPLETENESS.md"],
        "options": [
            _leave(
                "A release says `evidence-only`, with the hosted run at the tip as the run "
                "that saw the files the long runs did not (D216).",
                "No run of a clone has seen every file of the commit that is released.",
            ),
            _opt(
                "make_it",
                "One more run of the clone after the tip is made, its report kept outside "
                "the tree and a receipt in the integration's report.",
                back="A file outside the tree: nothing to take back.",
                science="The release then has a run that saw every file it holds. The tree "
                "cannot hold that report at the tip it is of; D230.2 asks where it lives.",
            ),
        ],
    },
    {
        "id": "D230.2",
        "decision": 230,
        "topic": "the evidence at a holder",
        "clause": "where the file is kept if made;",
        "state": None,
        "waits_for": ["D230.1"],
        "evidence": ["docs/EVIDENCE-OUT-OF-TREE.md"],
        "options": [
            _leave("Not asked unless D230.1 is yes.", "No report is kept, since none is made."),
            _opt(
                "one_of_the_pages_three",
                "With the owner, given on request; beside a published release, outside the "
                "git tree; or committed in the next wave as a record of a past holder.",
                back="By the place chosen.",
                science="Only the last can be checked by a reader of the repository "
                "alone, and there it is no longer of the tip (the page's words).",
            ),
        ],
    },
    {
        "id": "D230.3",
        "decision": 230,
        "topic": "the evidence at a holder",
        "clause": "whether the folder of observations should admit a local report (not "
        "done, and argued "
        "against there);",
        "state": None,
        "evidence": ["docs/EVIDENCE-OUT-OF-TREE.md", "docs/POST-HOLDER-NOTES-POLICY.md"],
        "options": [
            _leave(
                "The folder the content hash leaves out admits records of hosted runs only "
                "(D201, D215).",
                "A local report of the tip has no place in the tree at the tip.",
            ),
            _opt(
                "admit_local_reports",
                "The folder's rule widened. No edit for it is written anywhere in the tree, "
                "so this packet names no file; the entry's author argues against it on "
                "the page.",
                back="Not laid out, since the edit is not.",
                science="A hosted record can be read again from the host by anyone and a "
                "local one cannot. D215 narrowed that folder after it was attacked; a "
                "wider folder is a wider way round the holder.",
            ),
        ],
    },
    {
        "id": "D230.4",
        "decision": 230,
        "topic": "the evidence at a holder",
        "clause": "whether a release asks for `repeated`, which as written is false for "
        "the rig while the "
        "run of D184 is on file;",
        "state": None,
        "evidence": [
            "docs/EVIDENCE-OUT-OF-TREE.md",
            "tests/fixtures/repro/rig_failed_7e63ea4.json",
        ],
        "options": [
            _leave(
                "`repeated` is printed as false and no release asks for it.",
                "Each run on record is one attempt, and the pages say so.",
            ),
            _opt(
                "ask_for_it",
                "A release requires the claim. For the rig it stays false while the record "
                "of the run that did not pass is counted in the class of those that "
                "passed, so the owner also says whether that run is answered by D184's "
                "account of its cause; the script does not judge a cause.",
                back="The flag left off.",
                science="A second attempt of each long run at each release. A record of a "
                "failed run is not removed to make the claim true.",
            ),
        ],
    },
    {
        "id": "D230.5",
        "decision": 230,
        "topic": "the evidence at a holder",
        "clause": "and a second machine, which nothing in this work has.",
        "state": None,
        "same_as": ["D216.2"],
        "evidence": ["docs/EVIDENCE-OUT-OF-TREE.md"],
        "options": [_leave("See D216.2.", "")],
    },
    {
        "id": "D231.1",
        "decision": 231,
        "topic": "the post-holder notes",
        "clause": "Which of the four choices;",
        "state": {
            "constant": "scripts/post_holder_notes.py",
            "name": "OWNER_CHOICE",
            "open_when": "None",
        },
        "package": {
            "record": "scripts/post_holder_notes.py",
            "page": "docs/POST-HOLDER-NOTES-POLICY.md",
            "command": "make post-holder-notes-policy",
        },
        "evidence": ["docs/POST-HOLDER-NOTES-POLICY.md"],
        "options": [
            _leave(
                "The default `file-beside-report` is in force: a note is made and leaves "
                "the clone as a file beside the report. It was picked by the assistant "
                "that wrote the page and is not the owner's decision.",
                "The last link of a chain is in no tree and on no host; it lasts as long "
                "as the file is kept. The twelfth wave's is such a file, and "
                "`make post-holder-carry` is owed for it.",
            ),
            _opt(
                "set_the_choice",
                "`OWNER_CHOICE` in `scripts/post_holder_notes.py` set to `no-notes`, "
                "`keep-local`, `file-beside-report` or `send-ref`, with an entry that "
                "quotes the line; a test fails if the line is set and no entry quotes it.",
                edits=("scripts/post_holder_notes.py",),
                back=REVERT + ". A notes ref already sent stays on the host until the "
                "owner deletes it there.",
                science="No result. `send-ref` puts a second statement about a release on "
                "the host, in no tree, hash or archive; section 4 of the page says what a "
                "send would start there, as read and not tried.",
                outside="For `send-ref` only: a ref on GitHub.",
            ),
        ],
    },
    {
        "id": "D231.2",
        "decision": 231,
        "topic": "the post-holder notes",
        "clause": "whether `validate.yml` should name branches and tags under `push` "
        "(the edit is on the "
        "page, not made);",
        "state": None,
        "waits_for": ["D231.1"],
        "evidence": ["docs/POST-HOLDER-NOTES-POLICY.md", "docs/CI-RUNS.md"],
        "options": [
            _leave(
                "The workflow's `push` trigger is as it is.",
                "What a send of the notes ref would start on the host is as section 4 of "
                "the page reads it.",
            ),
            _opt(
                "name_branches_and_tags",
                "The edit printed on the page, made in the workflow.",
                edits=(".github/workflows/validate.yml",),
                back=REVERT + ". Runs already started on the host stay in its history.",
                science="No result. It changes which pushes the host validates, which is "
                "the evidence every holder's hosted run rests on, so the first push after "
                "it should be read on the host before it is relied on.",
                outside="GitHub Actions for the repository.",
            ),
        ],
    },
    {
        "id": "D231.3",
        "decision": 231,
        "topic": "the post-holder notes",
        "clause": "whether a release's report must carry the exported file and quote "
        "`make post-holder-last-link`.",
        "state": None,
        "evidence": ["docs/POST-HOLDER-NOTES-POLICY.md"],
        "options": [
            _leave(
                "A report may carry them; the twelfth wave's did.",
                "Nothing fails if a later report does not, and the last link is then in "
                "no place a reader can find.",
            ),
            _opt(
                "require_it",
                "A rule for the integration's report. The report is outside the tree, so "
                "no file of the tree is edited.",
                back="A rule of practice.",
                science="No result. The chain on top of a release then always ends in a "
                "file someone holds.",
            ),
        ],
    },
    {
        "id": "D233.1",
        "decision": 233,
        "topic": "the listing",
        "clause": "Whether D183's listing should climb to the top and the records that "
        "use it be made "
        "again;",
        "state": None,
        "same_as": ["D234.1", "D222.3"],
        "evidence": ["docs/TWO-LIST-EXACT-PEAK-AUDIT.md"],
        "options": [_leave("See D234.1.", "")],
    },
    {
        "id": "D233.2",
        "decision": 233,
        "topic": "the listing",
        "clause": "whether the paper should carry the audit's sentence beside D183's figures.",
        "state": None,
        "same_as": ["D243.2", "D222.4"],
        "waits_for": ["D218.3", "D234.1"],
        "evidence": ["docs/TWO-LIST-EXACT-PEAK-AUDIT.md", PAPER],
        "options": [
            _leave(
                "The paper prints D183's figures with no word of the audit. D243 found "
                "that no figure of the paper's item moves at the places it prints.",
                "As D243.2.",
            ),
            _opt(
                "add_the_sentence",
                "One sentence beside the figures; one edit with D243.2 and D222.4 if "
                "those are also wanted. What it says depends on D234.1: with a corrected "
                "listing there is nothing left to caveat but the history.",
                edits=(PAPER,),
                remake=("paper", "statistical-claim-audit", "availability-owner-execution"),
                back=PAPER_BACK,
                science=PAPER_SCIENCE,
                outside="As D243.2.",
            ),
        ],
    },
    {
        "id": "D234.1",
        "decision": 234,
        "topic": "the listing",
        "clause": "One of the page's three:",
        "state": None,
        "same_as": ["D233.1", "D222.3"],
        "waits_for": ["D245.2"],
        "package": {
            "record": "artifacts/robustness/two-list-profile-peak-audit.json",
            "page": "docs/TWO-LIST-PROFILE-PEAK-AUDIT.md",
            "command": "make two-list-profile-peak-audit-check",
            "options_at": "options",
            "option_key": "option",
            "option_fields": [
                "what",
                "records_to_make_again",
                "records_whose_figures_move",
                "pages_with_changed_lines",
                "paper_figures_that_change",
                "card_cells_that_change",
            ],
        },
        "evidence": [
            "docs/TWO-LIST-PROFILE-PEAK-AUDIT.md",
            "docs/TWO-LIST-EXACT-PEAK-AUDIT.md",
            "docs/TWO-LIST-PEAK-AUDITS-HELD.md",
        ],
        "options": [
            _leave(
                "The page's A: every record stays and the audit's page stays beside them.",
                "D183's page prints, in the cells the audit lists, a coverage slightly "
                "above the library's (D234). The records the audit names keep figures that "
                "differ from the library's, and three pages say so.",
            ),
            _opt(
                "B_climb_in_the_listing",
                "The page's B: the walk to the top goes into the listing and into the copy "
                "of it, and the records are made again, with the pages, the generated "
                "blocks, the card and the floor report after them.",
                edits=LISTING_EDITS,
                remake=LISTING_REMAKE,
                back=LISTING_BACK,
                science=LISTING_SCIENCE,
            ),
            _opt(
                "C_send_those_tables_to_the_library",
                "The page's C: the listing sends to the library every table whose top is "
                "outside the five counts. The same files as B, by the page's account, and "
                "slower.",
                edits=LISTING_EDITS,
                remake=LISTING_REMAKE,
                back=LISTING_BACK,
                science=LISTING_SCIENCE + " C gives B's verdicts wherever the library "
                "agrees with the corrected listing.",
            ),
        ],
    },
    {
        "id": "D235.1",
        "decision": 235,
        "topic": "the floor",
        "clause": "Whether the paper's study 4 and transfer tables should cite the page;",
        "state": None,
        "waits_for": ["D218.3"],
        "evidence": ["docs/FLOOR-LINKAGE.md", PAPER],
        "options": [
            _leave(
                "The paper's tables of study 4 and of the transfer batteries do not point "
                "at docs/FLOOR-LINKAGE.md.",
                "The floor of those summaries is in the repository and not in the paper.",
            ),
            _opt(
                "cite_the_page",
                "A sentence or a footnote in the paper's source.",
                edits=(PAPER,),
                remake=("paper", "statistical-claim-audit", "availability-owner-execution"),
                back=PAPER_BACK,
                science=PAPER_SCIENCE + " The page lists losses to the floor apart, so the "
                "citation points a reader at them.",
            ),
        ],
    },
    {
        "id": "D235.2",
        "decision": 235,
        "topic": "the floor",
        "clause": "whether `two_list_exact_coverage.py` should store a floor row for its listed "
        "scenarios, which would empty the list;",
        "state": None,
        "waits_for": ["D234.1"],
        "evidence": ["docs/FLOOR-LINKAGE.md", "tests/floor_linkage_no_floor.json"],
        "options": [
            _leave(
                "The listed scenarios stay in the list of summaries with no floor row, "
                "each with its reason in words.",
                "Rule 5 is met for them by a reason and not by a row.",
            ),
            _opt(
                "store_the_row",
                "The listing's script writes a floor row, and its record is made again.",
                edits=("scripts/two_list_exact_coverage.py", "tests/floor_linkage_no_floor.json"),
                remake=LISTING_REMAKE + ("floor-linkage",),
                back=LISTING_BACK,
                science="A floor row beside every listed scenario. It is an edit of the "
                "script D234.1's options B and C edit, and every record that pins the "
                "script is made again for it whether or not a figure moves, so it is one "
                "job with D234.1 or the same hours twice.",
            ),
        ],
    },
    {
        "id": "D235.3",
        "decision": 235,
        "topic": "the floor",
        "clause": "whether a summary that covers within two standard errors under "
        "nominal and is read as "
        "a loss against `[n, inf)` (the floor report's rule since D125) should be worded "
        "otherwise for a control whose registered criterion it passes.",
        "state": None,
        "evidence": ["docs/FLOOR-LINKAGE.md", "docs/FLOOR-REPORT.md"],
        "options": [
            _leave(
                "The ledgers call it a loss, by one rule for every summary.",
                "A control that passes its registered criterion is listed among the "
                "losses; D243's page says the rule is not a study's registered criterion.",
            ),
            _opt(
                "another_word_for_such_a_control",
                "A second word in the floor report's rule. No edit for it is written "
                "anywhere in the tree, so this packet names no file.",
                back="Not laid out, since the edit is not.",
                science="A softer word for a method that does not beat the floor at the "
                "nominal level. Rule 5 says a method that loses to the floor is reported "
                "as losing; a second word has to keep the loss visible, and every count "
                "of losses the README and the pages print would be defined again.",
            ),
        ],
    },
    {
        "id": "D236.1",
        "decision": 236,
        "topic": "the dataset",
        "clause": "Whether a generated summary of records that do not ship belongs in "
        "the dataset, or the "
        "six records should ship instead once what the privacy gate refuses in study 5's "
        "analysis is settled;",
        "state": None,
        "same_as": ["D244.1"],
        "evidence": ["docs/DATASET-UPLOAD.md", "docs/DATASET-CAVEATS.md"],
        "options": [
            _leave(
                "See D244.1, which built each option and asked the gates. D244 found the "
                "privacy scan passes on each record's own bytes.",
                "",
            )
        ],
    },
    {
        "id": "D236.2",
        "decision": 236,
        "topic": "the dataset",
        "clause": "whether the next dataset revision carries it.",
        "state": None,
        "same_as": ["D244.3"],
        "evidence": ["docs/DATASET-UPLOAD.md"],
        "options": [_leave("See D244.3.", "")],
    },
]


# --------------------------------------------------------------------------- reading the tree


def visible(root: Path) -> list[str]:
    """Tracked files and untracked files git sees (ignored ones excluded).

    `git ls-files` alone is the index, not the working copy. A record copied by
    `release_evidence collect` is untracked until `release_evidence commit` stages it;
    scanning the index alone leaves this record unchanged through the whole registration
    (D273's gap). `-co --exclude-standard` is the same visibility rule the privacy and
    hygiene scans use.
    """
    out = subprocess.run(
        ["git", "ls-files", "-z", "-co", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if out.returncode != 0:
        raise PacketError("git could not list the files it sees: " + out.stderr.decode().strip())
    return sorted(p for p in out.stdout.decode().split("\0") if p)


def _blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def frozen_paths(root: Path) -> set[str]:
    path = root / FROZEN_MANIFEST
    if not path.is_file():
        return set()
    return set(json.loads(path.read_text()).get("sha256", {}))


class Tree:
    """The files git sees in a tree, who holds a hash of whom, and who names whom."""

    def __init__(self, root: Path, files: list[str] | None = None):
        self.root = root
        self.files = [
            f
            for f in (visible(root) if files is None else files)
            if (root / f).is_file() and f not in SELF
        ]
        self.frozen = frozen_paths(root)
        self._bytes: dict[str, bytes] = {f: (root / f).read_bytes() for f in self.files}
        of: dict[str, set[str]] = {}
        for f, data in self._bytes.items():
            of.setdefault(hashlib.sha256(data).hexdigest(), set()).add(f)
            of.setdefault(_blob_id(data), set()).add(f)
        self._holders: dict[str, set[str]] = {}
        for f, data in self._bytes.items():
            if any(fnmatch(f, pat) for pat in SCAN_LEFT_OUT):
                continue
            parts = [data]
            if any(schema.encode() in data for schema in egp.COMPRESSED_SCHEMAS):
                try:
                    text = data.decode("utf-8")
                    if egp.top_level_compressed_envelope(text) is not None:
                        parts.append(egp.decode_compressed(text, f))
                except (UnicodeDecodeError, egp.PolicyError):
                    pass
            for part in parts:
                for token in set(_HEX.findall(part)):
                    for held in of.get(token.decode(), ()):
                        if held != f:
                            self._holders.setdefault(held, set()).add(f)

    def exists(self, rel: str) -> bool:
        return rel in self._bytes or (self.root / rel).is_file()

    def holders(self, rel: str) -> list[str]:
        return sorted(self._holders.get(rel, ()))

    def further(self, rels: list[str]) -> list[str]:
        """Holders of the holders of `rels`, and so on, not walking past a frozen file."""
        first = {h for r in rels for h in self._holders.get(r, ())}
        seen, todo = set(first), [h for h in first if h not in self.frozen]
        while todo:
            for h in self._holders.get(todo.pop(), ()):
                if h not in seen:
                    seen.add(h)
                    if h not in self.frozen:
                        todo.append(h)
        return sorted(seen - first - set(rels))

    def readers(self, rel: str) -> list[str]:
        needle = rel.encode()
        return sorted(
            f
            for f, data in self._bytes.items()
            if f != rel
            and (f.startswith("scripts/") or f.startswith("tests/"))
            and f.endswith(".py")
            and needle in data
        )


def entries(text: str) -> dict[int, str]:
    out: dict[int, str] = {}
    for chunk in _ENTRY.split(text):
        m = _NUMBER.match(chunk)
        if m:
            n = int(m.group(1))
            if n in out:
                raise PacketError(f"D{n} has two entries")
            out[n] = chunk.rstrip() + "\n"
    return out


def flat(text: str) -> str:
    return " ".join(text.split())


def make_targets(makefile: str) -> set[str]:
    return set(re.findall(r"(?m)^([A-Za-z0-9][A-Za-z0-9_.-]*):", makefile))


def ledger_counts(entry: str) -> dict[int, int]:
    """`D241 (three), D243 (four)` in the ledger entry's line for the owner."""
    line = next((b for b in entry.splitlines() if b.startswith("- **For the owner.**")), "")
    return {
        int(n): _WORDS[w] for n, w in re.findall(r"D([0-9]+) \(([a-z]+)\)", line) if w in _WORDS
    }


def ledger_still_open(entry: str) -> list[int]:
    """The decisions the ledger's line names after `The choices of`, ranges opened."""
    line = next((b for b in entry.splitlines() if b.startswith("- **For the owner.**")), "")
    tail = line.split("The choices of", 1)[1] if "The choices of" in line else ""
    out: set[int] = set()
    for a, b in re.findall(r"D([0-9]+) to D([0-9]+)", tail):
        out.update(range(int(a), int(b) + 1))
    out.update(int(n) for n in re.findall(r"D([0-9]+)", tail))
    return sorted(out)


def read_json(path: Path) -> object:
    """JSON at `path`, exact payload first when it is a compressed envelope."""
    text = path.read_text()
    value = json.loads(text)
    if egp.is_compressed_envelope_object(value):
        return egp.load_compressed_json(text, str(path))
    return value


def read_state(root: Path, spec: dict | None) -> dict:
    """Whether the place an adoption would be written holds one."""
    if spec is None:
        return {
            "where": None,
            "open": True,
            "says": "no file holds an adoption",
        }
    if "constant" in spec:
        text = (root / spec["constant"]).read_text()
        m = re.search(rf"(?m)^{spec['name']}\b[^=\n]*= *(.+)$", text)
        if not m:
            raise PacketError(f"{spec['constant']} has no line that sets {spec['name']}")
        value = m.group(1).strip()
        return {
            "where": f"{spec['constant']}: {spec['name']}",
            "open": value == spec["open_when"],
            "says": f"{spec['name']} = {value}",
        }
    data = read_json(root / spec["file"])
    if spec["key"] not in data:
        raise PacketError(f"{spec['file']} has no key {spec['key']}")
    value = data[spec["key"]]
    return {
        "where": f"{spec['file']}: {spec['key']}",
        "open": value == spec["open_when"],
        "says": f"{spec['key']} is {json.dumps(value)}",
    }


def read_package(root: Path, spec: dict | None) -> dict | None:
    """What a record that already lays the choice out says its options are."""
    if spec is None:
        return None
    out = {k: spec[k] for k in ("record", "page", "command")}
    path = root / spec["record"]
    if not path.is_file() or not (root / spec["page"]).is_file():
        raise PacketError(f"the package {spec['record']} or its page is not in the tree")
    if "plan" in spec:
        plan = read_json(path)["plans"][spec["plan"]]
        cons = plan["consequences"]
        out["read_from_the_record"] = {
            "plan": spec["plan"],
            "files_edited": sorted(plan["files"]),
            "patch": plan["patch"],
            "taking_it_back_gives_the_bytes_before": plan["taking_it_back_gives_the_bytes_before"],
            "every_required_check_holds_after": cons["every_required_check_holds_after"],
            "checks_that_move": sorted(cons["checks_that_move"]),
            "records_that_carry_a_hash_of_an_edited_file": cons[
                "records_that_carry_a_hash_of_an_edited_file"
            ],
        }
    elif "options_at" in spec:
        options = read_json(path)[spec["options_at"]]
        if "option_key" in spec:
            out["read_from_the_record"] = [
                {spec["option_key"]: o[spec["option_key"]]}
                | {k: o[k] for k in spec["option_fields"] if k in o}
                for o in options
            ]
        else:
            out["read_from_the_record"] = options
    return out


def order_of_reading(packets: list[dict]) -> list[str]:
    """The ids so that a packet comes after those it waits for; ties in the order typed."""
    ids = [p["id"] for p in packets]
    waits = {p["id"]: [w for w in p.get("waits_for", [])] for p in packets}
    done: list[str] = []
    while len(done) < len(ids):
        ready = [i for i in ids if i not in done and all(w in done for w in waits[i])]
        if not ready:
            left = [i for i in ids if i not in done]
            raise PacketError(f"the packets wait for each other in a ring: {left}")
        done.append(ready[0])
    return done


def build(root: Path = ROOT, packets: list[dict] | None = None, tree: Tree | None = None) -> dict:
    packets = PACKETS if packets is None else packets
    tree = Tree(root) if tree is None else tree
    log = entries((root / LOG).read_text())
    targets = make_targets((root / "Makefile").read_text())
    ids = [p["id"] for p in packets]
    if len(set(ids)) != len(ids):
        raise PacketError("two packets have one id")
    out_packets = []
    for p in packets:
        n = p["decision"]
        if not p["id"].startswith(f"D{n}."):
            raise PacketError(f"{p['id']} is not a packet of D{n}")
        if n not in log:
            raise PacketError(f"{p['id']}: the log has no entry D{n}")
        if flat(p["clause"]) not in flat(log[n]):
            raise PacketError(f"{p['id']}: the entry D{n} does not hold the clause quoted")
        for key in ("same_as", "waits_for"):
            for other in p.get(key, []):
                if other not in ids or other == p["id"]:
                    raise PacketError(f"{p['id']}: {key} names {other}, which is no other packet")
        for rel in p["evidence"]:
            if not tree.exists(rel):
                raise PacketError(f"{p['id']}: the evidence {rel} is not in the tree")
        if not p["options"] or p["options"][0]["name"] != LEAVE:
            raise PacketError(f"{p['id']}: the first option is not `{LEAVE}`")
        options = []
        for o in p["options"]:
            for rel in o["edits"]:
                if not tree.exists(rel):
                    raise PacketError(f"{p['id']}/{o['name']}: {rel} is not in the tree")
            for t in o["remake"]:
                if t not in targets:
                    raise PacketError(f"{p['id']}/{o['name']}: the Makefile has no target {t}")
            holders = {rel: tree.holders(rel) for rel in o["edits"]}
            direct = sorted({h for hs in holders.values() for h in hs})
            further = tree.further(o["edits"])
            enriched = {
                "edits_a_frozen_file": sorted(set(o["edits"]) & tree.frozen),
                "holders": holders,
                "frozen_holders": sorted((set(direct) | set(further)) & tree.frozen),
                "further_holders": further,
                "readers": {rel: tree.readers(rel) for rel in o["edits"]},
                "rollback": rollback_of(o),
            }
            options.append(o | enriched)
        frozen_edit = any(o["edits_a_frozen_file"] for o in options)
        out_packets.append(
            {
                "id": p["id"],
                "decision": n,
                "topic": p["topic"],
                "clause": flat(p["clause"]),
                "entry_says_the_owner_has_not_read_it": "the owner has not read it" in log[n],
                "owner_review": owner_review_of(log[n]),
                "authorization": {
                    "frozen_edit_owner_alone": frozen_edit,
                    "waits": p.get("waits_for", []),
                },
                "state": read_state(root, p["state"]),
                "same_as": p.get("same_as", []),
                "waits_for": p.get("waits_for", []),
                "package": read_package(root, p.get("package")),
                "evidence": p["evidence"],
                "options": options,
            }
        )
    order = order_of_reading(packets)  # a ring is refused before the depth walk
    waits_of = {p["id"]: p["waits_for"] for p in out_packets}
    depth: dict[str, int] = {}
    for pid in order:
        depth[pid] = 1 + max((depth[w] for w in waits_of[pid]), default=-1)
    edited_by: dict[str, set[str]] = {}
    for p in out_packets:
        for o in p["options"]:
            for rel in o["edits"]:
                edited_by.setdefault(rel, set()).add(f"{p['id']}/{o['name']}")
    for p in out_packets:
        p["waited_on_by"] = sorted(q["id"] for q in out_packets if p["id"] in q["waits_for"])
        p["dependency_depth"] = depth[p["id"]]
        for o in p["options"]:
            o["edit_bytes"] = {rel: (root / rel).stat().st_size for rel in o["edits"]}
            o["byte_cap_candidate_edits"] = {
                rel: [c[0] for c in tse.CANDIDATES if tse.match(c, rel)]
                for rel in o["edits"]
                if any(tse.match(c, rel) for c in tse.CANDIDATES)
            }
            me = f"{p['id']}/{o['name']}"
            o["shares_edits_with"] = sorted(
                {ref for rel in o["edits"] for ref in edited_by.get(rel, ())} - {me}
            )
    by_decision: dict[int, int] = {}
    for p in packets:
        by_decision[p["decision"]] = by_decision.get(p["decision"], 0) + 1
    counts = ledger_counts(log[LEDGER]) if LEDGER in log else {}
    named = ledger_still_open(log[LEDGER]) if LEDGER in log else []
    unpacked_later = later_with_a_line_for_the_owner(log, out_packets)
    return {
        "about": "The choices docs/DECISIONS.md leaves to the owner, each with its options, "
        "the files an option edits, the files of the working copy that hold a hash of those, the "
        "commands that follow, the way back and what it means. Written by "
        "scripts/owner_decision_packets.py (D258). It adopts nothing and ranks nothing: "
        "`adopted` is null in every packet because this script has no way to write "
        "anything else.",
        "adopted": None,
        "decided_by": None,
        "typed_and_read": {
            "typed": "the words of each option, by an AI assistant from the entries and "
            "pages named as evidence; no figure",
            "read": "clause (held to the entry), state, package, edits_a_frozen_file, "
            "holders, frozen_holders, further_holders, readers",
        },
        "scan": {
            "holder": "a file git sees in the working copy (tracked, or untracked and not "
            "ignored) that contains the SHA-256 or the git blob id of the edited file's bytes; "
            "for a compressed JSON envelope, contains means its exact uncompressed payload",
            "left_out": list(SCAN_LEFT_OUT) + list(SELF),
            "left_out_why": "artifacts/release/ is written again by every release holder "
            "and its manifest holds a hash of every released file; the other four are "
            "this script's own files",
            "does_not_find": "a pin of part of a file, of several files together, or a "
            "copied figure; whether a holder is a pin a check enforces or a record of a "
            "past run",
        },
        "ledger": {
            "entry": LEDGER,
            "counts_it_gives": {f"D{k}": v for k, v in sorted(counts.items())},
            "packets_of_those": {f"D{k}": by_decision.get(k, 0) for k in sorted(counts)},
            "decisions_it_calls_still_open": [f"D{k}" for k in named],
            "of_those_with_no_packet": [f"D{k}" for k in named if k not in by_decision],
            "packets_of_entries_it_does_not_name": sorted(
                {f"D{k}" for k in by_decision if k not in named and k not in counts},
                key=lambda s: int(s[1:]),
            ),
            "after_ledger_owner_line_entries_without_packets": [f"D{k}" for k in unpacked_later],
        },
        "order_of_reading": order,
        "governance": governance_for(out_packets),
        "packets": out_packets,
    }


# --------------------------------------------------------------------------- the page


def _names(xs: list[str]) -> str:
    return ", ".join(f"`{x}`" for x in xs) if xs else "none"


def _packet_lines(p: dict, level: str = "###") -> list[str]:
    out = [f"{level} {p['id']}", "", f"> {p['clause']}", ""]
    st = p["state"]
    out.append(
        f"- State: {'open' if st['open'] else 'NOT OPEN'}. "
        + (
            f"Read from `{st['where']}`: {st['says']}."
            if st["where"]
            else "No file would hold an adoption; open unless a later entry of the log "
            "says the owner decided (`--status` lists the later entries that name it)."
        )
    )
    if p["same_as"]:
        out.append(f"- The same question as: {', '.join(p['same_as'])}.")
    if p["waits_for"]:
        out.append(f"- Waits for: {', '.join(p['waits_for'])}.")
    if p["waited_on_by"]:
        out.append(f"- Waited on by: {', '.join(p['waited_on_by'])}.")
    out.append(f"- Dependency depth in the waiting order: {p['dependency_depth']}.")
    out.append(f"- Evidence: {_names(p['evidence'])}.")
    pk = p["package"]
    if pk:
        out.append(
            f"- Already laid out in `{pk['record']}` and `{pk['page']}`; the command is "
            f"`{pk['command']}`."
        )
        got = pk.get("read_from_the_record")
        if isinstance(got, dict):
            for k, v in got.items():
                out.append(f"  - {k}: `{json.dumps(v)}`")
        elif isinstance(got, list):
            for o in got:
                out.append(f"  - `{json.dumps(o)}`")
    out.append("")
    for o in p["options"]:
        out.append(f"**`{o['name']}`.** {o['means']}")
        if o["name"] == LEAVE:
            if o["for_the_results"]:
                out.append(f"- What no change means: {o['for_the_results']}")
            out.append("")
            continue
        out.append(f"- Edits: {_names(o['edits'])}.")
        if o["edits"]:
            out.append("- Exact bytes now: " + json.dumps(o["edit_bytes"], sort_keys=True) + ".")
        if o["byte_cap_candidate_edits"]:
            out.append(
                "- Byte-cap candidate edits: "
                + json.dumps(o["byte_cap_candidate_edits"], sort_keys=True)
                + "."
            )
        if o["shares_edits_with"]:
            out.append("- Shares edited files with: " + ", ".join(o["shares_edits_with"]) + ".")
        if o["edits_a_frozen_file"]:
            out.append(f"- **Frozen files among the edits: {_names(o['edits_a_frozen_file'])}.**")
        for rel in o["edits"]:
            out.append(f"- Holds a hash of `{rel}`: {_names(o['holders'][rel])}.")
        if o["edits"]:
            out.append(
                f"- **Frozen files among the holders: {_names(o['frozen_holders'])}.**"
                if o["frozen_holders"]
                else "- Frozen files among the holders: none."
            )
            out.append(
                f"- Further holders, if every holder is written again: "
                f"{_names(o['further_holders'])}."
            )
            for rel in o["edits"]:
                out.append(f"- Names `{rel}`: {_names(o['readers'][rel])}.")
        if o["remake"]:
            out.append(
                "- Made again after it: " + ", ".join(f"`make {t}`" for t in o["remake"]) + "."
            )
        out.append(f"- The way back: {o['way_back']}")
        out.append(f"- For the results: {o['for_the_results']}")
        if o["outside_the_tree"]:
            out.append(f"- Outside the tree: {o['outside_the_tree']}")
        out.append("")
    return out


def _compact_flags(p: dict) -> str:
    flags = []
    if not p["state"]["open"]:
        flags.append("CLOSED")
    if p["authorization"]["frozen_edit_owner_alone"]:
        flags.append("F")
    if any(o["frozen_holders"] for o in p["options"]):
        flags.append("f")
    if any(o["outside_the_tree"] for o in p["options"]):
        flags.append("X")
    if p["package"]:
        flags.append("P")
    if p["waits_for"]:
        flags.append("after=" + ",".join(p["waits_for"]))
    if p["same_as"]:
        flags.append("same=" + ",".join(p["same_as"]))
    return " [" + " ".join(flags) + "]" if flags else ""


def _compact_row(i: int, p: dict) -> str:
    options = "/".join(o["name"] for o in p["options"])
    return f"{i}. {p['id']} {p['topic']}: {p['clause']} => {options}{_compact_flags(p)}"


def _coverage_line(led: dict) -> str:
    exact = led["counts_it_gives"] == led["packets_of_those"] and not led["of_those_with_no_packet"]
    state = "counts/still-open list exact" if exact else "MISMATCH: see the JSON record"
    extras = ",".join(led["packets_of_entries_it_does_not_name"]) or "none"
    return (
        f"Coverage: D{led['entry']} {state}; extra packet decisions {extras}. "
        f"Entries after D{LEDGER + 1} with owner lines are outside this ballot: "
        f"{','.join(led['after_ledger_owner_line_entries_without_packets']) or 'none'}. "
        "`make owner-decision-status` names later citations."
    )


def page(record: dict, root: Path = ROOT) -> str:
    led = record["ledger"]
    review = record["governance"]["owner_review"]
    log = entries((root / LOG).read_text())
    post_rows = post_ledger_review_rows(log, record["packets"])
    process = W27_PROCESS_DECISIONS + W28_PROCESS_DECISIONS
    wave27 = [r for r in post_rows if int(r["decision"][1:]) in process]
    wave27_state = (
        "all explicitly owner-unread"
        if len(wave27) == len(process)
        and all(r["owner_review"]["status"] == "explicitly_owner_unread" for r in wave27)
        else "mixed or absent: see the census"
    )
    total = len(record["packets"])
    open_count = sum(p["state"]["open"] for p in record["packets"])
    by_id = {p["id"]: p for p in record["packets"]}
    out = [
        "# Owner decision/adoption package: compact ballot",
        "",
        f"Generated by `scripts/owner_decision_packets.py`; machine record `{RECORD}`. "
        "Write/check: `make owner-decision-packets` / `make owner-decision-packets-check`. "
        f"Page cap {COMPACT_PAGE_BYTE_CAP} bytes. Do not edit.",
        "",
        "**Nothing here is decided, ranked or recommended.** **Nothing is adopted, "
        "applied or signed.** "
        f"{open_count}/{total} packets read open at generation; owner review "
        f"`{review['status']}`. Unread marks are decision-entry sentences, not owner "
        "confirmation. This ballot is a compact index, not the evidence or a decision.",
        "",
        "Read in order. `=>` introduces exact option tokens in order (`leave` first). "
        "Flags: `F` edits a frozen file (owner-alone); `f` a frozen file holds an edited "
        "file's hash; `X` outside-tree effect; `P` existing package; `after=`/`same=` "
        "dependency/aliases; `CLOSED` state not open. A row with only `leave` and `same=` "
        "is a pointer: act at the referenced row, not twice. Before any non-`leave` "
        "authorization read `uv run python scripts/owner_decision_packets.py "
        "--operator-packet ID`; it carries evidence, holders, consequences, rollback and "
        "the stopping rule. The JSON record is the full scan; `--review-census` and "
        "`--review-packet ID` print derived matrices, adoption preconditions and byte-cost "
        "accounting, and write nothing.",
        "",
        "Adoption is the owner's alone: personally choose exactly one token, write or "
        "dictate a new decision entry, and supply the attestation shape (`schema` exactly "
        f"`{ATTESTATION_VERSION}`, "
        "`packet_id`, `option`, `owner`, `statement`, `decision_entry`, `record_sha256`, "
        "`date_utc`, `rollback_read=true`, `signature=null`; optional `notes`). "
        "`--validate-attestation FILE` checks shape only; shape validity proves neither "
        "identity, review nor intent. Rollback text is authoritative, never automatic or "
        "rehearsed. No command adopts, applies or signs. Stop before edits without that "
        "owner action.",
        "",
        _coverage_line(led),
        "",
        "Post-ledger process entries are outside the ballot; `--review-census` classifies "
        f"them. D{process[0]}-D{process[-1]}: {wave27_state}. Unread marks are entry text, "
        "not owner confirmation.",
        "",
        "## Ballot",
        "",
    ]
    out += [_compact_row(i, by_id[pid]) for i, pid in enumerate(record["order_of_reading"], 1)]
    out += [
        "",
        "Not shown: full evidence, hashes/holders/readers, rollback text, timing, "
        "outside-tree detail or cost. Detail is delegated, never waived.",
        "",
    ]
    return "\n".join(out)


def fixedpoint_form(record: dict) -> dict:
    out = copy.deepcopy(record)
    for p in out["packets"]:
        p.pop("waited_on_by", None)
        p.pop("dependency_depth", None)
        for o in p["options"]:
            for key in ("edit_bytes", "byte_cap_candidate_edits", "shares_edits_with"):
                o.pop(key, None)
    return out


def dump(record: dict) -> str:
    # A lossless compressed envelope: representation is not evidence (D279). The payload
    # is the compact stored JSON value byte for byte, with its byte count and SHA-256 declared.
    return egp.dumps_compressed(fixedpoint_form(record))


def load(text: str) -> dict:
    return egp.load_compressed_json(text, RECORD)


# ------------------------------------------------------------- read-only governance operators


def validate_attestation(obj: object, root: Path = ROOT) -> list[str]:
    """Shape-check a would-be owner attestation. This never adopts anything.

    A return value of `[]` means only that the object has the declared shape against the
    packet record currently in the tree. It does not mean the owner wrote it, read the
    packet, meant the statement, or authorized anything.
    """
    errors: list[str] = []
    if not isinstance(obj, dict):
        return ["the attestation is not a JSON object"]
    required = set(ATTESTATION_REQUIRED)
    optional = set(ATTESTATION_OPTIONAL)
    keys = set(obj)
    for key in sorted(required - keys):
        errors.append(f"missing required key {key}")
    for key in sorted(keys - required - optional):
        errors.append(f"unexpected key {key}")
    if obj.get("schema") != ATTESTATION_VERSION:
        errors.append(f"schema is not {ATTESTATION_VERSION}")
    packet_id = obj.get("packet_id")
    option = obj.get("option")
    record_path = root / RECORD
    record = None
    record_bytes = b""
    if not record_path.is_file():
        errors.append(f"{RECORD} is not in the tree")
    else:
        record_bytes = record_path.read_bytes()
        try:
            record = load(record_bytes.decode())
        except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
            errors.append(f"{RECORD} is not a readable compressed JSON envelope")
    packet = None
    if record is not None:
        packet = next((p for p in record.get("packets", []) if p.get("id") == packet_id), None)
        if packet is None:
            errors.append("packet_id is not a packet of the current record")
    if packet is not None:
        names = [o.get("name") for o in packet.get("options", [])]
        if option not in names:
            errors.append("option is not exactly one option name of the packet")
    if not isinstance(obj.get("owner"), str) or not obj.get("owner", "").strip():
        errors.append("owner is not a non-empty string")
    if obj.get("statement") != ATTESTATION_STATEMENT:
        errors.append("statement is not the exact owner statement")
    decision = obj.get("decision_entry")
    if not isinstance(decision, str) or not re.fullmatch(r"D[1-9][0-9]*", decision):
        errors.append("decision_entry is not D followed by a number")
    else:
        log = entries((root / LOG).read_text())
        if int(decision[1:]) not in log:
            errors.append(f"{decision} has no entry in {LOG}")
    want = hashlib.sha256(record_bytes).hexdigest() if record_bytes else ""
    if obj.get("record_sha256") != want:
        errors.append(f"record_sha256 is not the SHA-256 of {RECORD} as the tree has it")
    date = obj.get("date_utc")
    if not isinstance(date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
        errors.append("date_utc is not YYYY-MM-DD")
    else:
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            errors.append("date_utc is not a calendar date")
    if obj.get("rollback_read") is not True:
        errors.append("rollback_read is not true")
    if "signature" in obj and obj.get("signature") is not None:
        errors.append("signature is not null; no owner key or signature exists here")
    if "notes" in obj and not isinstance(obj.get("notes"), str):
        errors.append("notes is not a string")
    return errors


def attestation_report(obj: object, root: Path = ROOT) -> dict:
    errors = validate_attestation(obj, root)
    return {
        "schema": "lacuna-owner-attestation-check/1",
        "shape_valid": not errors,
        "errors": errors,
        "shape_valid_means_reviewed_or_authorized": False,
        "adopted": False,
        "signed": False,
    }


def status_record(root: Path = ROOT) -> dict:
    record = build(root)
    log = entries((root / LOG).read_text())
    packets = []
    for p in record["packets"]:
        packets.append(
            {
                "id": p["id"],
                "decision": p["decision"],
                "open": p["state"]["open"],
                "state_where": p["state"]["where"],
                "owner_review": p["owner_review"],
                "authorization": p["authorization"],
                "later_entries_citing_decision": [
                    k for k in later_entries(log, p["decision"]) if k > LEDGER + 1
                ],
            }
        )
    return {
        "schema": "lacuna-owner-status/1",
        "owner_review": record["governance"]["owner_review"],
        "none_adopted": all(p["state"]["open"] for p in record["packets"])
        and record["adopted"] is None
        and record["decided_by"] is None,
        "none_adopted_meaning": "no packet state reads closed and this script adopted none; "
        "prose in later entries is not machine-judged",
        "prose_adoption_not_machine_judged": True,
        "adoption_boundaries": record["governance"]["adoption_boundaries"],
        "attestation_schema": record["governance"]["attestation_schema"],
        "entries_after_the_packet_ledger_with_an_owner_line_and_no_packet": [
            f"D{n}" for n in later_with_a_line_for_the_owner(log, record["packets"])
        ],
        "packets": packets,
        "machine_readable": True,
        "writes_nothing": True,
    }


def operator_packet_text(packet: dict) -> str:
    pid = packet["id"]
    out = [
        f"# Exact operator packet for {pid}",
        "",
        "This is a read-only operator packet. It is not an adoption, a recommendation, "
        "an owner attestation or a signature. The owner has not adopted any option here.",
        "",
        "## Exact read-only commands",
        "",
        f"1. `uv run python scripts/owner_decision_packets.py --packet {pid}`",
        f"2. `uv run python scripts/owner_decision_packets.py --operator-packet {pid}`",
        "3. `uv run python scripts/owner_decision_packets.py --status-json`",
        f"4. `uv run python scripts/owner_decision_packets.py --review-packet {pid}`",
        "5. `uv run python scripts/owner_decision_packets.py --review-census`",
        "6. `uv run python scripts/owner_decision_packets.py --validate-attestation FILE`",
        "",
        "The last command checks shape only. Every command above writes nothing; "
        "shape proves neither identity nor review. No command of this script applies an option.",
        "",
        "## Authorization boundary",
        "",
    ]
    for item in ADOPTION_BOUNDARIES["required_before_any_adoption"]:
        out.append(f"- Required before any adoption: {item}.")
    for item in ADOPTION_BOUNDARIES["this_script_may_not"]:
        out.append(f"- This script may not: {item}.")
    out += [
        "",
        "## Attestation schema",
        "",
    ]
    for key, rule in ATTESTATION_REQUIRED.items():
        out.append(f"- `{key}`: {rule}.")
    out += [
        "- `notes` is optional and must be a string. No other key is allowed.",
        "",
        "## Rollback",
        "",
    ]
    for o in packet["options"]:
        rb = o["rollback"]
        out.append(
            f"- `{o['name']}`: {rb['kind']}; automatic: no; rehearsed: no; "
            f"owner authorization required: yes. Text: {o['way_back'] or o['means']}"
        )
    out += [
        "",
        "## The packet as read from the tree",
        "",
    ]
    out += _packet_lines(packet, "###")
    out += [
        "",
        "## Derived consequence matrix and byte-cost accounting",
        "",
        "Counts below are exact surfaces of the current scan. Null cost is unknown, not zero; "
        "regenerated bytes, execution time and outside-tree cost are not priced here.",
        "",
    ]
    for row in consequence_matrix(packet)["rows"]:
        cost = row["byte_cost"]
        out.append(
            f"- `{row['option']}`: edit files {row['tree_edit']['files']}; current input "
            f"bytes {cost['current_input_bytes_total']}; regeneration targets "
            f"{row['cascade']['regeneration_targets']}; direct holders "
            f"{row['cascade']['direct_holders']}; recursive holders "
            f"{row['cascade']['recursive_holders']}; frozen files edited "
            f"{row['tree_edit']['frozen_files']}; shared-edit options "
            f"{len(row['cascade']['shares_edits_with'])}; outside-tree effect: "
            + ("yes" if row["tree_edit"]["outside_tree_effect"] else "no")
            + "."
        )
    out += [
        "",
        "## Ordered adoption preconditions (baseline `leave`; owner steps are not "
        "satisfied by this output)",
        "",
        "A non-`leave` option may add overlap, frozen-file and byte-cost rows. The baseline is "
        "never a sufficient gate for another option.",
        "",
    ]
    first_option = packet["options"][0]
    for row in adoption_preconditions(packet, first_option)["ordered_preconditions"]:
        out.append(f"- {row['order']}. {row['precondition']}: `{row['status']}`.")
    out += [
        "",
        "Run `uv run python scripts/owner_decision_packets.py --review-packet "
        + pid
        + "` for the same matrix and the preconditions of every option as JSON; it writes nothing.",
        "",
        "## Exact stopping rule",
        "",
        "Stop before any edit unless the owner personally supplies the decision entry and "
        "attestation described above. A shape-valid attestation alone is not authorization.",
        "",
    ]
    return "\n".join(out)


def later_entries(log: dict[int, str], n: int) -> list[int]:
    return sorted(
        k for k, text in log.items() if k > n and n in {int(c) for c in _CITES.findall(text)}
    )


def later_with_a_line_for_the_owner(log: dict[int, str], packets: list[dict]) -> list[int]:
    """Entries written after the ledger and its integration that carry a line for the
    owner and have no packet. The packets were typed from the log as it stood at D247;
    an entry after it that leaves a choice is on no page of this script's (D270)."""
    have = {p["decision"] for p in packets}
    return sorted(
        n
        for n, text in log.items()
        if n > LEDGER + 1
        and n not in have
        and any(_OWNER_BULLET.match(line) for line in text.splitlines())
    )


def status(root: Path = ROOT) -> tuple[int, list[str]]:
    record = build(root)
    log = entries((root / LOG).read_text())
    lines, closed = [], 0
    for p in record["packets"]:
        st = p["state"]
        closed += not st["open"]
        lines.append(
            f"{p['id']:8} {'open' if st['open'] else 'NOT OPEN':8} "
            + (st["where"] or "no file holds an adoption")
        )
    lines.append("")
    for n in sorted({p["decision"] for p in record["packets"]}):
        later = [k for k in later_entries(log, n) if k > LEDGER + 1]
        if later:
            lines.append(
                f"D{n} is named by later entries "
                + ", ".join(f"D{k}" for k in later)
                + ": read them for a decision this script cannot see"
            )
    unpacked = later_with_a_line_for_the_owner(log, record["packets"])
    if unpacked:
        lines += [
            "",
            f"entries after D{LEDGER + 1} with a line for the owner and no packet here: "
            + ", ".join(f"D{n}" for n in unpacked)
            + ": what each leaves to the owner is in the entry alone",
        ]
    return (3 if closed else 0), lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--check", action="store_true", help="compare; write nothing")
    ap.add_argument("--status", action="store_true", help="exit 3 if a choice reads as made")
    ap.add_argument(
        "--status-json", action="store_true", help="machine-readable status; write nothing"
    )
    ap.add_argument("--packet", metavar="ID", help="print one packet")
    ap.add_argument(
        "--operator-packet", metavar="ID", help="print one exact read-only operator packet"
    )
    ap.add_argument(
        "--validate-attestation",
        metavar="FILE",
        help="shape-check an attestation file; never adopts; write nothing",
    )
    ap.add_argument(
        "--review-packet",
        metavar="ID",
        help="print one packet's derived consequence matrix and adoption preconditions; "
        "write nothing",
    )
    ap.add_argument(
        "--review-census",
        action="store_true",
        help="print owner-review, post-ledger and byte-cost accounting; write nothing",
    )
    ap.add_argument("--list", action="store_true", help="print the ids in the order of reading")
    args = ap.parse_args(argv)
    if args.validate_attestation:
        try:
            obj = json.loads((ROOT / args.validate_attestation).read_text())
        except (OSError, json.JSONDecodeError) as e:
            print(
                f"owner-decision-packets: attestation file is not readable JSON: {e}",
                file=sys.stderr,
            )
            return 2
        report = attestation_report(obj)
        print(json.dumps(report, separators=(",", ":"), sort_keys=True))
        return 0 if report["shape_valid"] else 3
    try:
        if args.status:
            code, lines = status()
            print("\n".join(lines))
            return code
        if args.status_json:
            print(json.dumps(status_record(), separators=(",", ":"), sort_keys=True))
            return 0
        record = build()
    except PacketError as e:
        print(f"owner-decision-packets: {e}", file=sys.stderr)
        return 1
    if args.list:
        print("\n".join(record["order_of_reading"]))
        return 0
    if args.review_census:
        print(json.dumps(owner_review_census(record), separators=(",", ":"), sort_keys=True))
        return 0
    if args.review_packet:
        found = [p for p in record["packets"] if p["id"] == args.review_packet]
        if not found:
            print(f"no packet {args.review_packet}; --list prints the ids", file=sys.stderr)
            return 2
        print(json.dumps(review_packet(found[0]), separators=(",", ":"), sort_keys=True))
        return 0
    if args.packet:
        found = [p for p in record["packets"] if p["id"] == args.packet]
        if not found:
            print(f"no packet {args.packet}; --list prints the ids", file=sys.stderr)
            return 2
        print("\n".join(_packet_lines(found[0], "#")))
        return 0
    if args.operator_packet:
        found = [p for p in record["packets"] if p["id"] == args.operator_packet]
        if not found:
            print(f"no packet {args.operator_packet}; --list prints the ids", file=sys.stderr)
            return 2
        print(operator_packet_text(found[0]))
        return 0
    page_text = page(record)
    if len(page_text.encode()) > COMPACT_PAGE_BYTE_CAP:
        print(
            f"owner-decision-packets: compact page is {len(page_text.encode())} bytes, "
            f"above {COMPACT_PAGE_BYTE_CAP}",
            file=sys.stderr,
        )
        return 1
    want = {RECORD: dump(record), PAGE: page_text}
    if args.check:
        stale = [
            rel
            for rel, text in want.items()
            if not (ROOT / rel).is_file() or (ROOT / rel).read_text() != text
        ]
        for rel in stale:
            print(f"{rel} is not what this tree gives: run `make owner-decision-packets`")
        if not stale:
            print(f"current: {len(record['packets'])} packets, none adopted")
        return 1 if stale else 0
    for rel, text in want.items():
        (ROOT / rel).write_text(text)
        print(f"wrote {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
