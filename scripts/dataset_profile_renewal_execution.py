#!/usr/bin/env python3
"""Observed release-order blocker for dataset-profile renewal (D310).

  uv run python scripts/dataset_profile_renewal_execution.py --write
  uv run python scripts/dataset_profile_renewal_execution.py --check
  uv run python scripts/dataset_profile_renewal_execution.py --assess [REF]

This writes and checks a historical observation. It times no dataset test, collects no
record and never treats a dry run or an outside-tree report as release evidence. The
heavy command remains `make release-evidence-run KIND=dataset-profile`; this script's
purpose is to say exactly why that command was or was not lawful at the observed commit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_evidence as rel  # noqa: E402
import release_holder as rh  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D310"
SCHEMA = "lacuna-dataset-profile-renewal-execution/1"
SELF = "scripts/dataset_profile_renewal_execution.py"
ARTIFACT = "artifacts/dataset_tests/profile_renewal_blocker.json"
PROFILE = "artifacts/dataset_tests/profile.json"
RUNBOOK = "docs/EVIDENCE-ORDER-RUNBOOK.md"
HEAVY_COMMAND = "make release-evidence-run KIND=dataset-profile"
FORBIDDEN = (
    "dataset-profile evidence is renewed",
    "the dataset-profile debt is closed",
    "the heavy path was run",
    "a dry run is evidence",
)


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"git {' '.join(args)} failed")
    return r.stdout


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _runbook_rows(repo: Path, ref: str) -> dict[str, str]:
    text = _git(repo, "show", f"{ref}:{RUNBOOK}")
    rows = {}
    for line in text.splitlines():
        if line.startswith("| R") and "|" in line[1:]:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and cells[0].startswith("R"):
                rows[cells[0]] = line
    return rows


def _committed_stage(chain: dict, report: dict) -> str:
    """release_evidence.stage's committed part: working-copy dirt is not assessed here."""
    top = chain["steps"][0]["role"] if chain["steps"] else None
    if top == "evidence":
        return "evidence"
    if not report["is_holder"]:
        return "content"
    return "final" if report["ok"] else "runs"


def assess(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    """The committed release-order state of `ref`; no working-copy state is hidden in it."""
    commit = rh.head_of(repo, ref)
    report = rel.status(repo, ref=commit)
    chain = rel.chain(repo, ref=commit)
    rows = _runbook_rows(repo, commit)
    stage = _committed_stage(chain, report)
    holders = rh.holders_of(repo, commit)
    k = report["kinds"]["dataset-profile"]
    record = k["records"].get(PROFILE, {})
    relation = record.get("relation") or {}
    missing = "dataset-profile" in report["missing"]
    inputs_moved = list(relation.get("inputs_moved") or [])

    if not report["is_holder"]:
        why = (
            "the observed commit is C, the last commit of work, not H1; "
            "the runbook puts dataset-profile at R4 only where HEAD is H1"
        )
        missing_steps = ["R1", "R2", "R3"]
    else:
        # This lane never certifies later steps: holder validation and earlier evidence
        # attempts are operational facts outside this small blocker record.
        why = "the observed commit is a holder; this record does not certify R2/R3 completion"
        missing_steps = []

    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "written_by": SELF,
        "about": (
            "A historical release-order blocker observation for dataset-profile renewal; "
            "it is a diagnostic record, not evidence."
        ),
        "inputs_sha256": {
            SELF: _sha256(repo / SELF) if (repo / SELF).is_file() else None,
            RUNBOOK: hashlib.sha256(_git(repo, "show", f"{commit}:{RUNBOOK}").encode()).hexdigest(),
        },
        "observation": {
            "ref": ref,
            "commit": commit,
            "content_commit": chain["content_commit"],
            "committed_stage": stage,
            "is_holder": report["is_holder"],
            "holder_commits": holders,
            "working_copy_assessed": False,
            "historical_after_any_later_commit": True,
        },
        "release_order": {
            "runbook_rows": {step: rows.get(step) for step in ("R1", "R2", "R3", "R4")},
            "dataset_profile_step": "R4",
            "dataset_profile_where": "H1",
            "lawful_here": False,
            "exact_blocker": why,
            "ordered_steps_missing_before_r4": missing_steps,
            "first_required_command": "make release-holder-preflight",
        },
        "heavy_path": {
            "command": HEAVY_COMMAND,
            "executed": False,
            "serial_execution_attempted": False,
            "why_not_executed": why,
            "dry_run_is_not_evidence": True,
        },
        "dataset_profile_evidence": {
            "record_path": PROFILE,
            "record_present": bool(record),
            "record_commit": record.get("commit"),
            "record_verdict": record.get("verdict"),
            "record_passed": record.get("passed"),
            "counts_at_observed_ref": record.get("counts"),
            "relation_class": relation.get("class"),
            "inputs_moved": inputs_moved,
            "release_evidence_missing": missing,
        },
        "negative_controls": {
            "dataset_tests_were_timed": False,
            "record_was_collected": False,
            "evidence_was_renewed": False,
            "registration_was_written": False,
            "holder_was_created": False,
            "dry_run_counts_as_evidence": False,
            "external_report_counts_as_in_tree_evidence": False,
        },
    }


def dump(model: dict) -> str:
    return json.dumps(model, indent=1, sort_keys=True) + "\n"


def load_artifact(root: Path = ROOT) -> dict:
    return json.loads((root / ARTIFACT).read_text())


def problems(model: dict) -> list[str]:
    found = []
    if model.get("schema") != SCHEMA:
        found.append("schema")
    if model.get("decision") != DECISION:
        found.append("decision")
    heavy = model.get("heavy_path") or {}
    controls = model.get("negative_controls") or {}
    if heavy.get("executed") is not False or heavy.get("serial_execution_attempted") is not False:
        found.append("the heavy path is represented as run")
    for key, value in (
        ("dataset_tests_were_timed", False),
        ("record_was_collected", False),
        ("evidence_was_renewed", False),
        ("registration_was_written", False),
        ("holder_was_created", False),
        ("dry_run_counts_as_evidence", False),
        ("external_report_counts_as_in_tree_evidence", False),
    ):
        if controls.get(key) is not value:
            found.append(f"negative control {key}")
    order = model.get("release_order") or {}
    if order.get("lawful_here") is not False or not order.get("exact_blocker"):
        found.append("release-order blocker")
    rows = order.get("runbook_rows") or {}
    row4 = rows.get("R4") or ""
    if "| R4 | H1 | `make release-evidence-run KIND=dataset-profile`" not in row4:
        found.append("runbook R4 row")
    evidence = model.get("dataset_profile_evidence") or {}
    if evidence.get("release_evidence_missing") is not True:
        found.append("dataset-profile missing flag")
    if evidence.get("counts_at_observed_ref") is not False:
        found.append("dataset-profile counts flag")
    if not evidence.get("inputs_moved"):
        found.append("stale inputs list")
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help="write the blocker artifact for --ref")
    ap.add_argument("--check", action="store_true", help="validate the committed blocker artifact")
    ap.add_argument("--assess", nargs="?", const="HEAD", help="print an assessment as JSON")
    ap.add_argument("--ref", default="HEAD")
    args = ap.parse_args(argv)

    if args.assess is not None:
        print(dump(assess(ROOT, args.assess)), end="")
        return 0
    if args.write:
        model = assess(ROOT, args.ref)
        path = ROOT / ARTIFACT
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump(model))
        short = model["observation"]["commit"][:12]
        print(f"dataset-profile-renewal-execution: wrote {ARTIFACT} for {short}")
        return 0
    if args.check:
        try:
            model = load_artifact(ROOT)
        except (OSError, json.JSONDecodeError) as e:
            print(f"dataset-profile-renewal-execution: artifact unreadable: {e}")
            return 1
        bad = problems(model)
        for line in bad:
            print(f"dataset-profile-renewal-execution: {line} is not right")
        return 1 if bad else 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
