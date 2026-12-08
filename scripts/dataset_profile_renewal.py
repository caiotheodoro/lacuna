#!/usr/bin/env python3
"""The smallest machine-checked renewal path for dataset-profile evidence (D298).

  uv run python scripts/dataset_profile_renewal.py           # write the design files
  uv run python scripts/dataset_profile_renewal.py --check   # compare them; run nothing
  uv run python scripts/dataset_profile_renewal.py --report  # live bytes and evidence state

This is a design, not a run. It times no dataset test, collects no record, moves no
owner choice, and does not claim that the evidence-order debt is closed. The compact
writer representation is the smallest in-tree renewal enabler because a new record
replaces `artifacts/dataset_tests/profile.json`; its whole byte count is not new growth.
The exact fit decision is made only after a real run, collection and registration, by
the visible-tree byte gates already in `scripts/evidence_order.py`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_growth_policy as egp  # noqa: E402
import evidence_order as eo  # noqa: E402
import hygiene  # noqa: E402
import release_evidence as rel  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D298"
SCHEMA = "lacuna-dataset-profile-renewal/1"
SELF = "scripts/dataset_profile_renewal.py"
RECORD = "tests/fixtures/repro/dataset_profile_renewal.json"
PAGE = "docs/DATASET-PROFILE-RENEWAL.md"
PROFILE = "artifacts/dataset_tests/profile.json"
WRITER = "scripts/dataset_tests_profile.py"
BLOCKER = "tests/fixtures/repro/dataset_profile_renewal_blocker.json"
BLOCKER_SCHEMA = "lacuna-profile-blocker/1"
RUNBOOK = "docs/EVIDENCE-ORDER-RUNBOOK.md"
BLOCKER_WHY = (
    "the observed commit is C, the last commit of work, not H1; "
    "the runbook puts dataset-profile at R4 only where HEAD is H1"
)

FORBIDDEN = (
    "dataset-profile evidence is renewed",
    "the dataset-profile debt is closed",
    "an external reference is in-tree evidence",
    "the new record fits before it exists",
)
REQUIRED = (
    "No dataset test was run for this design.",
    "No external reference counts as in-tree evidence.",
    "The size of a future record is unknown until that record exists.",
)


def _text(root: Path, rel: str) -> str:
    return (root / rel).read_text()


def controls(root: Path = ROOT) -> dict:
    """The machine-checked pins of the design. True means the mechanism exists only."""
    writer = _text(root, WRITER)
    order = _text(root, "scripts/evidence_order.py")
    growth = _text(root, "scripts/evidence_growth_policy.py")
    tree_owner = _text(root, "scripts/tree_size_owner_execution.py")
    return {
        "writer_emits_exact_compressed_json": (
            "def record_json(body: dict)" in writer
            and "egp.dumps_compressed_exact" in writer
            and "args.out.write_text(record_json(body))" in writer
        ),
        "prediction_uses_writer_representation": "profiler.record_json(body)" in order,
        "prediction_prices_visible_tree_bytes": (
            "tree_bytes_above_slim_limit" in order and "placements_over_tree_limit" in order
        ),
        "closure_prices_visible_tree_bytes": (
            "visible_tree_bytes(repo)" in order and "MAX_TREE_BYTES" in order
        ),
        "provenance_distinguishes_writer_from_postwrite_compaction": (
            "dataset_profile_writer_bytes" in growth
            and "exact_compressed_writer_from_D352" in growth
        ),
        "external_substitution_is_not_in_tree_evidence": (
            '"counts_as_in_tree_evidence": False' in tree_owner
            and "counts_as_in_tree_evidence" in growth
        ),
        "dataset_profile_is_the_evidence_record": (
            rel.KINDS["dataset-profile"]["tree_path"] == PROFILE
        ),
        "runner_requires_h1_for_dataset_profile": (
            rel.KINDS["dataset-profile"]["at_holder"] is True
        ),
        "runner_requires_passed_r3_before_r4": (
            rel.RUN_AFTER.get("dataset-profile") == ("repro-fresh",)
            and "finish R1-R3 before the timing" in _text(root, "scripts/release_evidence.py")
        ),
        "order_model_puts_r4_after_r3": eo.STEPS["profile"]["needs"] == ("holder-1", "clone"),
    }


def missing_controls(model: dict) -> list[str]:
    return sorted(k for k, v in model["controls"].items() if v is not True)


def build(root: Path = ROOT) -> dict:
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "written_by": SELF,
        "about": "The smallest machine-checked renewal path for dataset-profile evidence.",
        "claim_control": {
            "no_dataset_test_was_run": True,
            "no_evidence_is_renewed_by_this_design": True,
            "external_reference_counts_as_in_tree_evidence": False,
            "future_record_size_is_known_before_the_run": False,
            "forbidden_overclaims": list(FORBIDDEN),
            "required_qualifiers": list(REQUIRED),
        },
        "renewal_path": [
            "finish this commit of work and make the first holder in D202's order (R1)",
            "run R2 there: verify the holder and `make validate`; continue only when all exit 0",
            "run `make release-evidence-run KIND=repro-fresh` as R3 and let an attempt end passed",
            "run `make release-evidence-run KIND=dataset-profile` as R4 at that holder",
            "collect only a passing record, register generated files, write the log entry, "
            "and commit evidence alone",
            "let `evidence_order.py closure` and hygiene decide the visible byte budget "
            "before that commit",
            "make the second holder; only then can release-evidence status and the walk "
            "be asked again",
        ],
        "byte_budget": {
            "limit_bytes": hygiene.MAX_TREE_BYTES,
            "replacement_rule": (
                "the profile path already exists, so renewal growth is the new record's bytes "
                "minus the old record's bytes plus registration deltas; it is not the whole record"
            ),
            "unknown_until_the_run": [
                "the new measurement's bytes",
                "generated registration deltas",
                "whether the visible tree fits the limit",
            ],
            "smallest_in_tree_enabler": (
                "writer-original exact compressed JSON, not post-write compaction"
            ),
            "live_pricing_command": f"python {SELF} --report",
        },
        "alternatives": [
            {
                "name": "in-tree-exact-compressed-writer",
                "chosen_for_the_writer_representation": True,
                "can_close_the_evidence_order_regression": (
                    "yes, only if a real run passes and the evidence commit fits"
                ),
                "owner_choice_needed": False,
            },
            {
                "name": "external-report-receipt",
                "chosen_as_a_substitute": False,
                "can_close_the_evidence_order_regression": False,
                "use": "a complement read by evidence_out_of_tree.py; bytes must be supplied again",
            },
            {
                "name": "post-write-compaction",
                "chosen": False,
                "why_not_smallest": (
                    "weaker byte provenance than writer-original compact bytes "
                    "and another exact chain to register"
                ),
            },
            {
                "name": "owner-byte-cap-removal-or-external-substitution",
                "chosen": False,
                "why_not_smallest": "an owner decision; this design neither needs nor makes one",
            },
        ],
        "controls": controls(root),
    }


def _git_show(root: Path, commit: str, path: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), "show", f"{commit}:{path}"], text=True)


def blocker_assessment(root: Path = ROOT, ref: str = "HEAD") -> dict:
    """The committed release-order blocker at `ref`; never a timing or evidence."""
    report = rel.status(root, ref=ref)
    commit = report["ref"]
    if report["is_holder"]:
        raise ValueError("a holder is not certified by this blocker writer")
    if rel.chain(root, ref=commit)["steps"]:
        raise ValueError("only a content commit's pre-holder blocker is written here")
    row = next(
        (x for x in _git_show(root, commit, RUNBOOK).splitlines() if x.startswith("| R4 |")),
        None,
    )
    rec = report["kinds"]["dataset-profile"]["records"].get(PROFILE, {})
    relation = rec.get("relation") or {}
    return {
        "schema": BLOCKER_SCHEMA,
        "decision": "D325",
        "obs": {
            "commit": commit,
            "stage": "content",
            "is_holder": False,
            "working_copy_assessed": False,
        },
        "order": {
            "lawful": False,
            "blocker": BLOCKER_WHY,
            "missing_before_r4": ["R1", "R2", "R3"],
            "r4_row": row,
        },
        "heavy": {
            "executed": False,
            "serial_execution_attempted": False,
            "why_not_executed": "order.blocker",
        },
        "profile": {
            "record_commit": rec.get("commit"),
            "record_passed": rec.get("passed"),
            "counts": rec.get("counts"),
            "relation": relation.get("class"),
            "inputs_moved": list(relation.get("inputs_moved") or []),
            "missing": "dataset-profile" in report["missing"],
        },
        "controls": {
            "dataset_tests_were_timed": False,
            "record_was_collected": False,
            "evidence_was_renewed": False,
            "registration_was_written": False,
            "holder_was_created": False,
            "dry_run_counts_as_evidence": False,
            "external_report_counts_as_in_tree_evidence": False,
        },
    }


def blocker_dump(model: dict) -> str:
    return json.dumps(model, sort_keys=True, separators=(",", ":")) + "\n"


def write_blocker(ref: str = "HEAD") -> dict:
    model = blocker_assessment(ROOT, ref)
    (ROOT / BLOCKER).write_text(blocker_dump(model))
    return model


def check_blocker() -> list[str]:
    try:
        model = json.loads((ROOT / BLOCKER).read_text())
        again = blocker_assessment(ROOT, model["obs"]["commit"])
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as e:
        return [f"artifact does not recompute: {e}"]
    return [] if model == again else ["historical assessment does not recompute exactly"]


def dump(model: dict) -> str:
    return egp.dumps_compressed(model)


def load(text: str) -> dict:
    return egp.load_compressed_json(text, RECORD)


def page(model: dict) -> str:
    bad = missing_controls(model)

    def boundary(a: dict) -> str:
        for key in ("use", "why_not_smallest", "can_close_the_evidence_order_regression"):
            if key in a:
                return str(a[key])
        return ""

    rows = "\n".join(f"| `{a['name']}` | {boundary(a)} |" for a in model["alternatives"])
    return f"""# Dataset-profile evidence renewal design ({DECISION})

This page and `{RECORD}` are generated by `{SELF}`. They are process design, not evidence.
No dataset test was run for this design.
No external reference counts as in-tree evidence.
The size of a future record is unknown until that record exists.

## Smallest in-tree path

1. Finish this commit of work and make the first holder in D202's order (R1).
2. Run R2 there: verify the holder and `make validate`; continue only when all exit 0.
3. Run `make release-evidence-run KIND=repro-fresh` as R3 and let an attempt end passed.
4. Run `make release-evidence-run KIND=dataset-profile` as R4 at that holder.
5. Collect only a passing record, register generated files, write the log entry, and
   commit the evidence alone.
6. Before that commit, `scripts/evidence_order.py closure` prices the visible tree. The
   replacement rule is exact: `{PROFILE}` already exists, so growth is the new record's
   bytes minus the old record's bytes plus registration deltas, not the whole record.
7. Make the second holder. Only then ask `release-evidence status` and the evidence-order
   walk again.

The writer now emits exact compressed JSON directly. That is representation only: the
measured object is unchanged, the compact payload decodes byte for byte, and the post-write
compactions needed for older records are not repeated as writer-byte provenance.
`make evidence-order-predict` uses the same writer representation for its made-up placement.

## Alternatives and boundaries

| alternative | boundary |
|---|---|
{rows}

A report kept outside the tree may still be useful through `scripts/evidence_out_of_tree.py`,
but it is a complement: it cannot close the in-tree evidence-order regression. A byte-cap
move, removal, expiry or external substitution remains owner work and is not made here.

## Machine checks

The JSON record carries live booleans for the writer representation, prediction and
closure byte pricing, provenance separation, and the rule that external substitution is
not in-tree evidence. `python {SELF} --report` prints current bytes and evidence state
without storing them. Missing controls now: {", ".join(bad) if bad else "none"}.
"""


def live_report(root: Path = ROOT) -> list[str]:
    visible = hygiene.visible_tree_bytes(root)
    lines = [
        f"renewal: visible tree {visible} bytes; limit {hygiene.MAX_TREE_BYTES}; "
        f"headroom {hygiene.MAX_TREE_BYTES - visible}",
    ]
    path = root / PROFILE
    if path.is_file():
        obj = egp.read_json_representation(path)
        compact = len(egp.compact_json_bytes(obj))
        legacy = len(egp.writer_indent1_bytes(obj))
        lines.append(
            f"renewal: the record on file is {path.stat().st_size} bytes; its own JSON value "
            f"would be {compact} compact bytes or {legacy} legacy-writer bytes. "
            "This is a model of the old value, never the size of a future run."
        )
    try:
        st = rel.status(root)
        dk = st["kinds"]["dataset-profile"]
        lines.append(
            "renewal: release-evidence status now: "
            f"missing={st['missing']} dataset-profile counting={len(dk.get('counting', ()))}; "
            "this live fact is not stored in the design record"
        )
        wk = eo.walk(root)
        lines.append(
            f"renewal: evidence-order walk now: verdict={wk['verdict']} regressed={wk['regressed']}"
        )
    except Exception as e:  # a report is diagnostic; the machine-checked artifact is the gate
        lines.append(f"renewal: live evidence state could not be read here: {e}")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write-blocker", action="store_true")
    ap.add_argument("--check-blocker", action="store_true")
    args = ap.parse_args(argv)
    if args.report:
        print("\n".join(live_report()))
        return 0
    model = build()
    if args.json:
        print(json.dumps(model, indent=1, sort_keys=True))
        return 0
    if args.write_blocker:
        made = write_blocker()
        print(f"dataset-profile-renewal: wrote {BLOCKER} for {made['obs']['commit'][:12]}")
        return 0
    if args.check_blocker:
        bad = check_blocker()
        for line in bad:
            print(f"dataset-profile-renewal-blocker: {line}")
        return 1 if bad else 0
    wanted = {RECORD: dump(model), PAGE: page(model)}
    if args.check:
        bad = [
            p
            for p, text in wanted.items()
            if not (ROOT / p).is_file() or (ROOT / p).read_text() != text
        ]
        bad += missing_controls(model)
        for p in bad:
            print(f"dataset-profile-renewal: {p} is not current or a control is missing")
        return 1 if bad else 0
    for p, text in wanted.items():
        (ROOT / p).write_text(text)
        print(f"dataset-profile-renewal: wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
