#!/usr/bin/env python3
"""Audit references to the wave-16 renumbered decisions (D290).

Final numbers are read from the integration account in `docs/DECISIONS.md`. Every tracked
UTF-8 file is scanned except that immutable input and this audit's own report. Compressed
JSON envelopes are decoded in memory and their exact payloads scanned; they are never
rewritten. `--apply` repairs stale mutable plain-text references only, never the decision
log, a pre-registration, `rig/`, a frozen study-5 script, a compressed payload, or a
sealed study-5/robustness artifact.

  uv run python scripts/decision_reference_audit.py --check
  uv run python scripts/decision_reference_audit.py --apply --write
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOG = "docs/DECISIONS.md"
OUT = "tests/fixtures/repro/decision_reference_audit.json"
FIRST, LAST = 279, 287
CITED = re.compile(
    r"(?<![A-Za-z0-9_])D(" + "|".join(str(n) for n in range(FIRST, LAST + 1)) + r")(?![A-Za-z0-9_])"
)
ENTRY = re.compile(r"^\*\*D(\d+)\. ", re.M)
SPEC = (
    (
        "growth",
        "evidence-growth policy",
        (
            "evidence-growth policy,evidence policy,evidence_policy,evidence-growth,"
            "envelope,byte limit,tombstone,tombstones"
        ),
    ),
    ("mnar", "MNAR/union-floor scientific depth", "mnar,compaction_decision,compaction decision"),
    ("packets", "owner-packet governance hardening", "owner-packet governance,attestation-shape"),
    (
        "passcount",
        "optional pass-count clarification",
        "optional-feature-matrix,matrix_schema,validation skip,"
        "optional_pass_count,optional-pass-count",
    ),
    ("redholder", "typed first-holder red ancestry", "red-holder,validate_failed,holder_only"),
    ("hostile", "hostile wave-15 evidence audit", "hostile wave-15,evidence-order-walk"),
    (
        "exact",
        "exact repro-fresh preparation",
        "exact out-of-tree,repro-exact-readiness,exact_schema,exact path,"
        "exact_decision,exact repro-fresh,prepare_exact",
    ),
    (
        "treesize",
        "tree-size owner execution rehearsal",
        "tree-size owner execution rehearsal,tree-cap package,tree_cap,byte limit (d",
    ),
    (
        "carries",
        "three hosted-run carry rehearsal account",
        "hosted-run carry rehearsal,carry rehearsal",
    ),
)
TOPICS = tuple((k, p, ns.split(",")) for k, p, ns in SPEC)
FROZEN_FILES = {"docs/PRE-REGISTRATION.md", "scripts/study5_lib.py", "scripts/study5_posthoc3.py"}
FROZEN_PREFIXES = ("rig/", "artifacts/study5/", "artifacts/robustness/")
EXCLUDED = {LOG: "immutable input", OUT: "self-report"}
ENCODED_SCHEMAS: tuple[str, ...] = tuple(sorted(egp.COMPRESSED_SCHEMAS))


def compressed_envelope_rows(text: str) -> list[dict]:
    """Compressed-looking parsed objects in a whole-file JSON/JSONL document."""
    if not text.lstrip().startswith(("{", "[")):
        return []
    return egp.compressed_envelopes_in_text(text)


def top_level_envelope(text: str) -> bool:
    return egp.top_level_compressed_envelope(text) is not None


def encoded_envelope(text: str) -> bool:
    """Conservative repair stop: structure, or even a raw schema marker in partial text."""
    return bool(compressed_envelope_rows(text)) or (
        text.lstrip().startswith("{") and any(x in text for x in ENCODED_SCHEMAS)
    )


def finals(root=ROOT):
    text = (root / LOG).read_text()
    entries = set(ENTRY.findall(text))
    out = {}
    for key, phrase, _ in TOPICS:
        m = re.search(re.escape(phrase) + r" as (D\d+)", text)
        if not m or m.group(1)[1:] not in entries:
            raise SystemExit(f"the integration account does not anchor {key}")
        out[key] = m.group(1)
    return out


def tracked(root=ROOT):
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return sorted(p.decode() for p in raw.split(b"\0") if p)


def immutable(path):
    return (
        path in FROZEN_FILES
        or path.startswith(FROZEN_PREFIXES)
        or (path.startswith("docs/PREREG-") and path.endswith(".md"))
    )


def topic_for(text, start, end):
    """Classify by the nearest subject needle; a more specific needle wins a tie.

    A subject ordinarily introduces its citation, so a needle before the citation is
    stronger evidence than the next subject after it. The forward/backward fallbacks keep
    the audit useful for prose written in the other order.
    """
    lo = max(0, start - 240)
    context = text[lo : end + 240].lower()
    center = start - lo + (end - start) // 2
    best = []
    for key, _, needles in TOPICS:
        hits = []
        for needle in needles:
            at = context.find(needle)
            while at != -1:
                distance = abs(at - center)
                direction_priority = 0 if at < center else 1
                hits.append((direction_priority, distance, -len(needle), needle))
                at = context.find(needle, at + 1)
        if hits:
            best.append((min(hits), key))
    if not best:
        return None, "unclassified"
    best.sort()
    if len(best) > 1 and best[0][0] == best[1][0]:
        return None, "ambiguous:" + "+".join(sorted(k for _, k in best[:2]))
    return best[0][1], "classified"


def scan_text(path, text, final):
    rows = []
    for m in CITED.finditer(text):
        key, why = topic_for(text, m.start(), m.end())
        before = text[max(0, m.start() - 240) : m.start()]
        owner_review_index = '"decisions_owner_review"' in before
        ballot_gap = (
            path == "docs/OWNER-DECISION-PACKETS.md"
            and "Entries after" in before
            and "outside this ballot:" in before
        )
        ballot_index = '"after_ledger_owner_line_entries_without_packets"' in before
        if (owner_review_index or ballot_gap or ballot_index) and m.group(0) in final.values():
            # These surfaces list current decision numbers as numbers; they do not use one
            # as the subject of a topic-sensitive renumbering claim.
            state = "ok"
        elif key is None:
            state = why
        elif m.group(0) == final[key]:
            state = "ok"
        else:
            state = "frozen-stale" if immutable(path) else "stale"
        rows.append([path, text.count("\n", 0, m.start()) + 1, m.group(0), key or "-", state])
    return rows


def scan_encoded_text(path, text, final):
    """Citation rows in an exact compressed payload; the envelope itself is not rewritten."""
    try:
        payload = egp.decode_compressed(text, path).decode("utf-8")
    except (egp.PolicyError, UnicodeDecodeError) as e:
        return [], [f"{path}: compressed payload cannot be scanned: {e}"]
    rows = scan_text(path, payload, final)
    for row in rows:
        if row[-1] == "stale":
            row[-1] = "encoded-stale"
    return rows, []


def scan(root=ROOT, coverage=None):
    """The audit. File counts go to `coverage` only (D376): a stored count went stale
    with every tracked file added, a reference or not."""
    final, rows, files, encoded = finals(root), [], 0, 0
    encoded_errors, encoded_references = [], 0
    for rel in tracked(root):
        if rel in EXCLUDED:
            continue
        try:
            text = (root / rel).read_text()
        except (OSError, UnicodeDecodeError):
            continue
        envelope_rows = compressed_envelope_rows(text)
        if envelope_rows:
            encoded += 1
            if not top_level_envelope(text):
                where = ", ".join(
                    f"document {x['document']} at {x['location']}" for x in envelope_rows[:3]
                )
                encoded_errors.append(
                    f"{rel}: compressed envelope is nested or repeated ({where}); "
                    "payload references cannot be scanned as one top-level record"
                )
                continue
            payload_rows, encoded_errors_found = scan_encoded_text(rel, text, final)
            rows += payload_rows
            encoded_errors += encoded_errors_found
            encoded_references += len(payload_rows)
            continue
        files += 1
        rows += scan_text(rel, text, final)
    findings = [r for r in rows if r[-1] != "ok"]
    if coverage is not None:
        coverage.update(scanned_files=files, encoded_files=encoded)
    return {
        "schema": "lacuna-decision-reference-audit/3",
        "decision": "D290",
        "extension": "D299",
        "source": "D288",
        "window": [FIRST, LAST],
        "encoded_payload_references": encoded_references,
        "encoded_errors": encoded_errors,
        "references": len(rows),
        "by_topic": {k: sum(r[3] == k for r in rows) for k, _, _ in TOPICS},
        "finals": final,
        "bad": len(findings) + len(encoded_errors),
        "reference_fields": ["file", "line", "cited", "topic", "status"],
        "reference_rows": rows,
        "findings": findings,
    }


def canonical(report):
    return json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"


def stored(report):
    """The audit's lossless storage representation: process metadata, not evidence."""
    return egp.dumps_compressed(report)


def repair_text(path, text, final):
    if immutable(path) or path in EXCLUDED or encoded_envelope(text):
        return text, 0
    pieces, moved, last = [], 0, 0
    for m in CITED.finditer(text):
        key, _ = topic_for(text, m.start(), m.end())
        if key is None or m.group(0) == final[key]:
            continue
        pieces += [text[last : m.start()], final[key]]
        last, moved = m.end(), moved + 1
    return ("".join(pieces) + text[last:], moved) if moved else (text, 0)


def apply(root=ROOT):
    final, changed = finals(root), []
    for rel in tracked(root):
        try:
            text = (root / rel).read_text()
        except (OSError, UnicodeDecodeError):
            continue
        new, moved = repair_text(rel, text, final)
        if moved:
            (root / rel).write_text(new)
            changed.append(rel)
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser()
    for flag in ("apply", "write", "check"):
        ap.add_argument("--" + flag, action="store_true")
    args = ap.parse_args(argv)
    if args.apply:
        print("repaired: " + (", ".join(apply(ROOT)) or "nothing"))
    seen = {}
    report = scan(ROOT, seen)
    failure = report["bad"] != 0
    if args.write:
        (ROOT / OUT).write_text(stored(report))
    if args.check:
        try:
            same = (ROOT / OUT).read_text() == stored(report)
        except OSError:
            same = False
        if not same:
            print(f"{OUT}: not what the scan writes", file=sys.stderr)
            failure = True
    if not failure:
        print(
            f"decision-references: clean ({report['references']} references; "
            f"{seen['scanned_files']} plain and {seen['encoded_files']} encoded files read)"
        )
    return 1 if failure else 0


if __name__ == "__main__":
    sys.exit(main())
