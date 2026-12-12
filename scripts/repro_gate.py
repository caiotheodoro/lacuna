#!/usr/bin/env python3
"""Project a recorded repro-headline report onto the registered non-sensitive surface.

This reads a `repro-report.json` that `scripts/repro_headline.py --report` already
wrote. It does not rerun the replay, change the workflow, create any reference
object, or make any leg a gate. Its output is operational regression provenance only,
never reproduction evidence: a machine-readable projection of the mismatches that
would remain after the solver-sensitive coupled configuration, H3, aggregate
`all_passed`, and sensitive-estimator nonconvergence are inventoried rather
than counted.

Usage: uv run python scripts/repro_gate.py REPRO_REPORT [--out FILE]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repro_headline import CFG, SENSITIVE_ESTIMATORS, cell_of, is_sensitive  # noqa: E402

SCHEMA = "lacuna.repro_gate.regression_projection.v1"
KIND = "regression projection"
RULE = "registered non-sensitive regression projection"
COUNTED_HYPOTHESES = frozenset({"H1 recovery", "H2 informativeness", "H4 floor"})
INFORMATIONAL_HYPOTHESIS = "H3 dependence"
HYPOTHESIS_FIELDS = frozenset({"passed", "detail"})
REQUIRED_LISTS = ("failures", "hypotheses_mismatches", "drift_within_envelope")
OUTCOMES = frozenset({"exact", "envelope", "failed"})
ATTESTATION_BOUNDARY = (
    "This projection is operational regression provenance only. It does not attest "
    "execution occurrence, byte custody, hardware truth, completeness, external "
    "retrievability, immutability, independent review, or scientific evidence."
)


def _structure_problems(report: Any) -> list[str]:
    """Required report shape, strict enough that an unknown shape cannot pass."""
    if not isinstance(report, dict):
        return ["report is not a JSON object"]
    problems = []
    outcome = report.get("outcome")
    if not isinstance(outcome, str):
        problems.append("outcome: missing or not a string")
    elif outcome not in OUTCOMES:
        problems.append(f"outcome: unrecognised outcome {outcome!r}")
    exit_status = report.get("exit_status")
    if not isinstance(exit_status, int) or isinstance(exit_status, bool):
        problems.append("exit_status: missing or not an integer")
    for key in REQUIRED_LISTS:
        value = report.get(key)
        if not isinstance(value, list):
            problems.append(f"{key}: missing or not a list")
        elif not all(isinstance(item, str) for item in value):
            problems.append(f"{key}: every entry must be a string")
    refused = report.get("nonconverged_replicates")
    if not isinstance(refused, dict):
        problems.append("nonconverged_replicates: missing or not an object")
    else:
        for config, counts in refused.items():
            if not isinstance(config, str) or len(config.split("/")) != 2:
                problems.append(f"nonconverged_replicates: bad config key {config!r}")
                continue
            if not isinstance(counts, dict):
                problems.append(f"nonconverged_replicates/{config}: not an object")
                continue
            for estimator, count in counts.items():
                if not isinstance(estimator, str):
                    problems.append(
                        f"nonconverged_replicates/{config}: estimator key is not a string"
                    )
                if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
                    problems.append(
                        f"nonconverged_replicates/{config}/{estimator}: not a positive integer"
                    )
    if "strict" in report and not isinstance(report["strict"], bool):
        problems.append("strict: when present it must be a boolean")
    if not problems:
        failures = bool(report["failures"])
        hypotheses = bool(report["hypotheses_mismatches"])
        drift = bool(report["drift_within_envelope"])
        strict = report.get("strict", False)
        # Legacy hosted diagnostics predate the strict field and are read as non-strict.
        impossible = {
            "exact": exit_status != 0 or failures or hypotheses or drift,
            "envelope": exit_status != 0 or failures or hypotheses or not drift or strict,
            "failed": exit_status != 1 or not (failures or hypotheses or (strict and drift)),
        }
        if impossible[outcome]:
            problems.append(
                "outcome/exit-status/list combination is impossible for the comparator; "
                "the report is malformed, not a variant"
            )
    return problems


def _items(report: dict, key: str) -> list[Any]:
    value = report.get(key)
    return value if isinstance(value, list) else []


def _entry(item: Any, surface: str, classification: str, reason: str) -> dict:
    return {"item": item, "surface": surface, "class": classification, "reason": reason}


def _hypothesis_path(item: str) -> tuple[str, str] | None:
    """(hypothesis, field) of a hypothesis mismatch; None when the shape is unknown."""
    if ":" not in item:
        return None
    parts = item.split(":", 1)[0].split("/")
    if parts == ["hypotheses", "all_passed"]:
        return ("all_passed", "aggregate")
    if (
        len(parts) == 4
        and parts[0] == "hypotheses"
        and parts[1] == "hypotheses"
        and parts[3] in HYPOTHESIS_FIELDS
    ):
        return (parts[2], parts[3])
    return None


def _classify_hypothesis(item: str) -> tuple[str, str] | None:
    """(counted|informational, reason) for a hypothesis mismatch, or None."""
    parsed = _hypothesis_path(item)
    if parsed is None:
        return None
    hypothesis, field = parsed
    if hypothesis in COUNTED_HYPOTHESES:
        return (
            "counted",
            f"{hypothesis} {field} mismatch counted by the registered non-sensitive "
            "regression projection",
        )
    if hypothesis == INFORMATIONAL_HYPOTHESIS:
        return (
            "informational",
            "H3 dependence mismatch; informational in the regression projection, not deleted",
        )
    if hypothesis == "all_passed":
        return (
            "informational",
            "aggregate all_passed mismatch is ambiguous because H3 is informational; "
            "informational in the regression projection, not deleted",
        )
    return None


def _classify_thinning(item: str, surface: str) -> tuple[str, str] | None:
    """(counted|informational, reason) for a thinning mismatch, or None."""
    if ":" not in item:
        return None
    cell = cell_of(item)
    if cell is None:
        return None
    if is_sensitive(cell):
        if surface == "drift_within_envelope":
            where = "within the envelope"
        else:
            where = "recorded as a failure"
        return (
            "informational",
            f"coupled-configuration sensitive-estimator mismatch {where}; informational "
            "in the regression projection, not deleted",
        )
    if surface == "drift_within_envelope":
        return None
    return (
        "counted",
        "non-sensitive thinning-cell mismatch counted by the registered non-sensitive "
        "regression projection",
    )


def _unclassifiable(item: Any, surface: str) -> dict:
    return _entry(
        item,
        surface,
        "unclassifiable",
        "unclassifiable mismatch string; the regression projection fails closed",
    )


def project_report(report: Any) -> dict:
    """The deterministic regression projection of one already written report."""
    problems = _structure_problems(report)
    counted: list[dict] = []
    informational: list[dict] = []
    unclassifiable: list[dict] = []
    if isinstance(report, dict):
        for surface in ("failures", "drift_within_envelope"):
            for item in _items(report, surface):
                classified = _classify_thinning(item, surface) if isinstance(item, str) else None
                if classified is None:
                    unclassifiable.append(_unclassifiable(item, surface))
                elif classified[0] == "counted":
                    counted.append(
                        _entry(item, surface, "non_sensitive_thinning_cell", classified[1])
                    )
                else:
                    informational.append(
                        _entry(item, surface, "coupled_sensitive_thinning_cell", classified[1])
                    )
        for item in _items(report, "hypotheses_mismatches"):
            classified = _classify_hypothesis(item) if isinstance(item, str) else None
            if classified is None:
                unclassifiable.append(_unclassifiable(item, "hypotheses_mismatches"))
            elif classified[0] == "counted":
                counted.append(
                    _entry(item, "hypotheses_mismatches", "counted_hypothesis", classified[1])
                )
            else:
                informational.append(
                    _entry(item, "hypotheses_mismatches", "informational_hypothesis", classified[1])
                )
        refused = report.get("nonconverged_replicates")
        if isinstance(refused, dict):
            for config, counts in refused.items():
                bad_config = not isinstance(config, str) or len(config.split("/")) != 2
                if bad_config:
                    item = {"config": config, "counts": counts}
                    unclassifiable.append(_unclassifiable(item, "nonconverged_replicates"))
                    continue
                if not isinstance(counts, dict):
                    item = {"config": config, "counts": counts}
                    unclassifiable.append(_unclassifiable(item, "nonconverged_replicates"))
                    continue
                for estimator, count in counts.items():
                    item = {"config": config, "estimator": estimator, "replicates": count}
                    valid = (
                        isinstance(estimator, str)
                        and isinstance(count, int)
                        and not isinstance(count, bool)
                        and count > 0
                    )
                    if not valid or estimator not in SENSITIVE_ESTIMATORS:
                        unclassifiable.append(_unclassifiable(item, "nonconverged_replicates"))
                    else:
                        informational.append(
                            _entry(
                                item,
                                "nonconverged_replicates",
                                "sensitive_estimator_nonconvergence",
                                "sensitive-estimator nonconvergence; informational in the "
                                "regression projection, not deleted",
                            )
                        )
    if problems or unclassifiable:
        status = "invalid_report"
    elif counted:
        status = "projection_failures"
    else:
        status = "no_projection_failures"
    return {
        "schema": SCHEMA,
        "kind": KIND,
        "projection_rule": RULE,
        "evidence_status": (
            "operational regression projection only; no execution or external reproduction evidence"
        ),
        "attestation_boundary": ATTESTATION_BOUNDARY,
        "status": status,
        "projection_failure_count": len(counted),
        "projection_failures": counted,
        "informational_count": len(informational),
        "informational_inventory": informational,
        "unclassifiable_count": len(unclassifiable),
        "unclassifiable_items": unclassifiable,
        "structure_problems": problems,
        "sensitive_surface": {"config": CFG, "estimators": sorted(SENSITIVE_ESTIMATORS)},
    }


def invalid_input_projection(problem: str) -> dict:
    """The fail-closed machine-readable answer when the report file cannot be read."""
    return {
        "schema": SCHEMA,
        "kind": KIND,
        "projection_rule": RULE,
        "evidence_status": (
            "operational regression projection only; no execution or external reproduction evidence"
        ),
        "attestation_boundary": ATTESTATION_BOUNDARY,
        "status": "invalid_report",
        "projection_failure_count": 0,
        "projection_failures": [],
        "informational_count": 0,
        "informational_inventory": [],
        "unclassifiable_count": 0,
        "unclassifiable_items": [],
        "structure_problems": [problem],
        "sensitive_surface": {"config": CFG, "estimators": sorted(SENSITIVE_ESTIMATORS)},
    }


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("report", type=Path, help="the already written repro-report.json")
    ap.add_argument("--out", type=Path, help="write the projection here instead of stdout")
    args = ap.parse_args(argv)
    try:
        report = json.loads(args.report.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        projection = invalid_input_projection(f"report could not be read as JSON: {exc}")
    else:
        projection = project_report(report)
    text = json.dumps(projection, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    else:
        print(text, end="")
    if projection["status"] == "no_projection_failures":
        return 0
    if projection["status"] == "projection_failures":
        return 1
    return 2


def main(argv: list[str] | None = None) -> int:
    """Fail-closed command entry: pass 0, defined projection failure 1, invalid 2."""
    try:
        return _main(argv)
    except Exception as exc:  # noqa: BLE001 - CLI boundary; no automation exception escapes
        print(f"repro-gate: invalid or incomplete invocation: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
