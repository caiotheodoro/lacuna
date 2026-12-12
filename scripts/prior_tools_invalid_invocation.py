#!/usr/bin/env python3
"""Fail-closed validation for the terminal invalid prior-tools invocation record.

This validator reads static bytes only. It never executes Docker, R, a runner, a
measurement, or a repair. ``--mode clean`` validates the committed record's
internal/type exactness and the repository runner/Dockerfile pins. ``--mode
host`` additionally compares the already preserved evidence files, their
metadata, and the empty output directory without modifying them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "artifacts" / "robustness" / "prior-tools-invalid-invocation.json"
MEASUREMENT_ROOT = "/" + "home/ubuntu/research-measurements/lacuna-prior-tools-run"
SCHEMA = "lacuna-prior-tools-invalid-invocation/v2"
STDERR_TEXT = (
    "Error: '\\(' is an unrecognized escape in character string (<input>:12:27)\nExecution halted\n"
)
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

EXPECTED: dict[str, Any] = {
    "schema": SCHEMA,
    "record_type": "terminal-infrastructure-negative-evidence",
    "measurement": "prior-tools-head-to-head",
    "result_artifact": False,
    "terminal": {
        "status": "invalid-terminal-no-repair-no-retry",
        "same_measurement_continuable": False,
        "repair_or_retry_permitted": False,
        "success_closure": False,
    },
    "invocation": {
        "governance_decisions": ["D165", "D166", "D169"],
        "base_commit": "a55666d4a96c072e9e0599490a46ec711334fae5",
        "evidence_root": MEASUREMENT_ROOT,
        "image_id": "sha256:eadf81ce3858b80e94d93d615bdd102215cc8ff812fa4ec05fb7f58fe832de16",
        "runner": {
            "path": "containers/prior-tools/runner.R",
            "bytes": 24914,
            "sha256": "4806b0220dd11a288b03e2fcd5cbc166154ea0956c3c7f0bc2b25eb19c91cba0",
        },
        "dockerfile": {
            "path": "containers/prior-tools/Dockerfile",
            "bytes": 11800,
            "sha256": "606811a5db3a0529b135e66f7be39a94147104d694fd8eae06f5304044901655",
        },
        "input": {
            "path": f"{MEASUREMENT_ROOT}/estimation.csv",
            "rows": 480,
            "bytes": 20901,
            "sha256": "d492061c0cb1c83092317713fc847cf2e632a65d124d170ed09914b33ba8ce79",
        },
        "manifest": {
            "path": f"{MEASUREMENT_ROOT}/execution-manifest.json",
            "bytes": 7174,
            "sha256": "abdb45156270306d9351b91cf9100f57d74454bf7488c16ab630c3aeb0fd2c0d",
        },
        "preinvocation": {
            "path": f"{MEASUREMENT_ROOT}/preinvocation-consistency.json",
            "bytes": 878,
            "sha256": "0b6f4ff9255c62ee768535eb6a422b32fb8d925c22b04dee69bc8496c0852b76",
            "recorded_at_utc": "2026-12-10T20:40:28.500050Z",
        },
        "shell": {
            "path": f"{MEASUREMENT_ROOT}/measure-invocation.sh",
            "bytes": 1200,
            "sha256": "e5222b6c0d44bef6b60f2922c78aef4bdcff3ae121c4fae5b567462087993921",
        },
    },
    "process": {
        "exit_status": 1,
        "exit_status_file": {
            "path": f"{MEASUREMENT_ROOT}/exit-status.txt",
            "bytes": 2,
            "sha256": "4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865",
            "mtime_utc": "2026-12-10T20:40:30.700831500Z",
            "text": "1\n",
        },
        "stdout": {
            "path": f"{MEASUREMENT_ROOT}/stdout.txt",
            "bytes": 0,
            "sha256": EMPTY_SHA256,
            "mtime_utc": "2026-12-10T20:40:30.247839381Z",
        },
        "stderr": {
            "path": f"{MEASUREMENT_ROOT}/stderr.txt",
            "bytes": 91,
            "sha256": "a13dea23160de181ba4df6eb9e7f7beeee927966ae548ef71b0f640b79c839ed",
            "mtime_utc": "2026-12-10T20:40:30.646832440Z",
            "text": STDERR_TEXT,
        },
    },
    "root_defect": {
        "class": "runner-parse-error-before-execution",
        "before_input_validation": True,
        "before_study_rows": True,
        "input_validation_reached": False,
        "study_rows_completed": 0,
        "summary": (
            "The frozen R runner text did not parse, so no runner statement, input "
            "validation or study-row processing executed."
        ),
    },
    "output_directory": {
        "path": f"{MEASUREMENT_ROOT}/output",
        "empty_at_record_time": True,
        "entries": [],
        "raw_output_json_present": False,
        "raw_output_schema": None,
        "portable_directory_hash": None,
    },
    "certification": {
        "raw_output_present": False,
        "tool_outcomes_present": False,
        "estimator_evidence": False,
        "scientific_comparison": False,
        "measurement_card_member": False,
    },
    "governance": {
        "frozen_by": ["D165", "D166"],
        "negative_record_authorized_by": "D169",
        "issue_12_successful_comparison_closed": False,
        "second_attempt_protocol_registered": False,
        "second_attempt_authorized_by_record": False,
        "future_measurement_note": (
            "Only a separate owner-authorized pre-outcome registration could define a "
            "different measurement; this record authorizes none."
        ),
    },
    "nonclaims": [
        "No raw-output.json exists or is claimed.",
        "No study row, tool outcome, estimator interval, score, coverage value or "
        "existence-agreement result exists from this invocation.",
        "This is terminal invalid infrastructure evidence, not a result artifact or "
        "scientific comparison.",
        "The spent D166 invocation is never repaired, retried, reinterpreted or "
        "completed as that measurement.",
        "Issue #12 is not closed as a successful comparison.",
        "A future second attempt would require a separately registered pre-outcome "
        "protocol and would not continue this invocation.",
    ],
}

FORBIDDEN_OUTCOME_KEYS = {
    "rows",
    "tools",
    "tables",
    "estimates",
    "intervals",
    "scores",
    "coverage",
    "readings",
    "existence_agreement",
    "raw_output",
}
EVIDENCE_SPECS = (
    ("preinvocation-consistency.json", ("invocation", "preinvocation"), False),
    ("measure-invocation.sh", ("invocation", "shell"), False),
    ("exit-status.txt", ("process", "exit_status_file"), True),
    ("stdout.txt", ("process", "stdout"), True),
    ("stderr.txt", ("process", "stderr"), True),
    ("execution-manifest.json", ("invocation", "manifest"), False),
    ("estimation.csv", ("invocation", "input"), False),
)


class DuplicateKeyError(ValueError):
    pass


def _object_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def load_json_strict(path: Path) -> Any:
    def bad_constant(value: str) -> None:
        raise ValueError(f"non-standard JSON constant: {value}")

    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_object_no_duplicates,
        parse_constant=bad_constant,
    )


def exact_equal(actual: Any, expected: Any, path: str = "record") -> list[str]:
    """Type-exact recursive equality; unlike `==`, True never equals 1."""
    if type(actual) is not type(expected):
        return [f"{path}: type {type(actual).__name__}, expected {type(expected).__name__}"]
    if isinstance(expected, dict):
        errors = []
        if set(actual) != set(expected):
            missing = sorted(set(expected) - set(actual))
            extra = sorted(set(actual) - set(expected))
            errors.append(f"{path}: keys differ; missing={missing}; extra={extra}")
            if missing or extra:
                return errors
        for key in expected:
            errors.extend(exact_equal(actual[key], expected[key], f"{path}.{key}"))
        return errors
    if isinstance(expected, list):
        if len(actual) != len(expected):
            return [f"{path}: list length {len(actual)}, expected {len(expected)}"]
        errors = []
        for index, (left, right) in enumerate(zip(actual, expected, strict=True)):
            errors.extend(exact_equal(left, right, f"{path}[{index}]"))
        return errors
    if actual != expected:
        return [f"{path}: value differs from the pinned terminal invalid-invocation fact"]
    return []


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iso_utc_from_ns(ns: int) -> str:
    seconds, nanos = divmod(ns, 1_000_000_000)
    base = datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S")
    return f"{base}.{nanos:09d}Z"


def _hex64(value: str) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def validate_record(record: Any) -> list[str]:
    """Validate the serialized negative-evidence record without host evidence."""
    if not isinstance(record, dict):
        return ["record must be a JSON object"]
    errors = exact_equal(record, EXPECTED)
    errors.extend(
        f"forbidden outcome key at top level: {key}"
        for key in sorted(FORBIDDEN_OUTCOME_KEYS.intersection(record))
    )
    if errors:
        return errors

    process = record["process"]
    stderr_bytes = process["stderr"]["text"].encode("utf-8")
    if len(stderr_bytes) != process["stderr"]["bytes"]:
        errors.append("serialized stderr text contradicts its byte count")
    if sha256_bytes(stderr_bytes) != process["stderr"]["sha256"]:
        errors.append("serialized stderr text contradicts its sha256")
    exit_bytes = process["exit_status_file"]["text"].encode("utf-8")
    if len(exit_bytes) != process["exit_status_file"]["bytes"]:
        errors.append("serialized exit-status text contradicts its byte count")
    if sha256_bytes(exit_bytes) != process["exit_status_file"]["sha256"]:
        errors.append("serialized exit-status text contradicts its sha256")
    for container, key in (
        (record["invocation"]["runner"], "sha256"),
        (record["invocation"]["dockerfile"], "sha256"),
        (record["invocation"]["input"], "sha256"),
        (record["invocation"]["manifest"], "sha256"),
        (record["invocation"]["preinvocation"], "sha256"),
        (record["invocation"]["shell"], "sha256"),
        (process["exit_status_file"], "sha256"),
        (process["stdout"], "sha256"),
        (process["stderr"], "sha256"),
    ):
        if not _hex64(container[key]):
            errors.append(f"hash is not exactly 64 lowercase hex characters: {container['path']}")
    return errors


def validate_repository_pins(record: dict[str, Any], root: Path = ROOT) -> list[str]:
    """Check the pinned frozen runner/Dockerfile bytes in this source tree."""
    errors = validate_record(record)
    if errors:
        return errors
    for label in ("runner", "dockerfile"):
        item = record["invocation"][label]
        path = root / item["path"]
        if path.is_symlink() or not path.is_file():
            errors.append(f"repository {label} pin is absent or not a regular file")
            continue
        data = path.read_bytes()
        if len(data) != item["bytes"]:
            errors.append(f"repository {label} byte count differs")
        if sha256_bytes(data) != item["sha256"]:
            errors.append(f"repository {label} sha256 differs")
    return errors


def validate_host_evidence(record: dict[str, Any], evidence_root: Path) -> list[str]:
    """Read-only exact comparison with an already preserved evidence root."""
    errors = validate_repository_pins(record)
    if errors:
        return errors
    root = evidence_root.expanduser()
    if not root.is_absolute():
        return ["evidence root must be absolute"]
    if root.is_symlink() or not root.is_dir():
        return [f"evidence root is absent or not a directory: {root}"]

    for filename, location, has_mtime in EVIDENCE_SPECS:
        item: dict[str, Any] = record
        for key in location:
            item = item[key]
        path = root / filename
        if path.is_symlink() or not path.is_file():
            errors.append(f"preserved evidence file is absent or not a regular file: {filename}")
            continue
        stat = path.stat()
        if stat.st_size != item["bytes"]:
            errors.append(f"live byte count mismatch for {filename}")
        if sha256_file(path) != item["sha256"]:
            errors.append(f"live sha256 mismatch for {filename}")
        if has_mtime and iso_utc_from_ns(stat.st_mtime_ns) != item["mtime_utc"]:
            errors.append(f"live mtime mismatch for {filename}")

    output = root / "output"
    if output.is_symlink() or not output.is_dir():
        errors.append("preserved output path is absent or not a directory")
    else:
        entries = sorted(child.name for child in output.iterdir())
        if entries != []:
            errors.append(f"preserved output directory is not empty: {entries!r}")
        if (output / "raw-output.json").exists():
            errors.append("raw-output.json exists in preserved output")
    return errors


REPAIR_RETRY = re.compile(r"\b(repair(?:ed|ing|s)?|retr(?:y|ied|ying|ies))\b", re.I)
TARGET = re.compile(r"\b(spent|d166|invocation|measurement|run)\b", re.I)
LOCAL_NEGATION = re.compile(
    r"(?:never|not|cannot|can't|must\s+not|no|forbidden|prohibited|unauthorized)"
    r"(?:\W+\w+){0,4}\W*$",
    re.I,
)
# Bounded affirmative shapes. The scanner is deliberately explicit rather than a
# claim of general natural-language understanding.
AFFIRMATIVE_PERMISSION_PATTERNS = (
    # Modal/adverbial: "may later be repaired", "can optionally be retried".
    re.compile(
        r"\b(?:may|might|can|could)\s+(?:[a-z-]+\s+){0,4}?"
        r"(?:be\s+)?(?:repaired|retried|repair|retry)\b",
        re.I,
    ),
    # Noun/gerund copular forms: "retry ... is permitted", "repairing ... is allowed".
    re.compile(
        r"\b(?:repairing|retrying|repair|retry)\b(?:\W+\w+){0,8}"
        r"\s+(?:permitted|allowed|permissible|possible|authorized)\b",
        re.I,
    ),
    # Infinitival forms: "permissible to retry", "allowed subsequently to repair".
    re.compile(
        r"\b(?:permissible|possible|allowed|permitted|authorized)"
        r"(?:\s+[a-z-]+){0,4}\s+to\s+(?:repair|retry)\b",
        re.I,
    ),
    # Permission nouns and open/free infinitives.
    re.compile(
        r"\b(?:permission|authorization)\s+(?:exists\s+)?to\s+(?:repair|retry)\b",
        re.I,
    ),
    re.compile(r"\b(?:free|open)\s+to\s+(?:be\s+)?(?:repaired|retried|repair|retry)\b", re.I),
)
CORE_PROSE_SURFACES = ("AGENTS.md", "README.md", "llms.txt")


def controlled_prose_surface_names(root: Path = ROOT) -> tuple[str, ...]:
    """Every top-level reader surface and every top-level docs markdown surface."""
    docs = tuple(
        f"docs/{path.name}" for path in sorted((root / "docs").glob("*.md")) if path.is_file()
    )
    return CORE_PROSE_SURFACES + docs


def repair_retry_permission_findings(text: str, where: str = "<text>") -> list[str]:
    """Bounded lexical scan for affirmative permission to repair/retry the spent run.

    This is not claimed as natural-language omniscience. It recognizes modal,
    adverbial, noun, gerund, and infinitival permission shapes near repair/retry
    terms and exempts text carrying explicit negation/prohibition in the same
    sentence-like unit.
    """
    findings = []
    paragraphs = re.split(r"\n\s*\n", text)
    for paragraph in paragraphs:
        normalized = " ".join(paragraph.split())
        for sentence in re.split(r"(?<=[.!?])\s+", normalized):
            if not (REPAIR_RETRY.search(sentence) and TARGET.search(sentence)):
                continue
            affirmative = False
            for pattern in AFFIRMATIVE_PERMISSION_PATTERNS:
                for match in pattern.finditer(sentence):
                    prefix = sentence[: match.start()]
                    inside = match.group(0)
                    if LOCAL_NEGATION.search(prefix) or re.search(
                        r"\b(?:not|never)\b", inside, re.I
                    ):
                        continue
                    affirmative = True
                    break
                if affirmative:
                    break
            if affirmative:
                findings.append(
                    f"{where}: possible affirmative repair/retry permission: {sentence}"
                )
    return findings


def controlled_prose_findings(root: Path = ROOT) -> list[str]:
    findings: list[str] = []
    for relative in controlled_prose_surface_names(root):
        path = root / relative
        if path.is_file():
            findings.extend(repair_retry_permission_findings(path.read_text(), relative))
        else:
            findings.append(f"{relative}: controlled prose surface is missing")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validate the committed record")
    parser.add_argument(
        "--mode",
        choices=("clean", "host"),
        default="clean",
        help="clean: internal/repository exactness; host: additionally inspect preserved bytes",
    )
    parser.add_argument("--evidence-root", type=Path, default=Path(MEASUREMENT_ROOT))
    args = parser.parse_args(argv)
    if not args.check:
        parser.error("only --check is supported; this program never runs measurement machinery")
    try:
        record = load_json_strict(RECORD)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"invalid-invocation record is unreadable: {exc}", file=sys.stderr)
        return 2
    if args.mode == "clean":
        errors = validate_repository_pins(record)
    else:
        errors = validate_host_evidence(record, args.evidence_root)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    prose_errors = controlled_prose_findings()
    if prose_errors:
        for error in prose_errors:
            print(error, file=sys.stderr)
        return 1
    print(f"invalid prior-tools invocation record validated ({args.mode}); no outcome exists")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
