#!/usr/bin/env python3
"""Fail-closed validation for the terminal invalid prior-tools invocation record.

This validator reads static bytes and read-only filesystem metadata only. It never
executes Docker, R, a runner, a measurement, or a repair. ``--mode clean``
validates the committed record's internal/type exactness and the repository
runner/Dockerfile pins. ``--mode content`` validates bytes, hashes and mtimes
for a copied or otherwise unauthenticated evidence root without certifying host
object identity. ``--mode host`` is narrower original-host current-object
certification: it pins the exact canonical root and serialized object metadata.
Neither evidence mode mutates the inspected objects, and neither proves the
negative of unrecorded historical host actions.

Governance validation is deny-by-default. The artifact carries the exact
structured enumeration ``same_measurement_retry: never``; controlled prose is
not interpreted for permission, prohibition or owner intent. Sensitive logical
units are accepted only as complete exact template matches after expanding the
registry's explicit placeholders. Unregistered wording is unreviewed governance
and fails closed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "artifacts" / "robustness" / "prior-tools-invalid-invocation.json"
MEASUREMENT_ROOT = "/" + "home/ubuntu/research-measurements/lacuna-prior-tools-run"
SCHEMA = "lacuna-prior-tools-invalid-invocation/v4"
STDERR_TEXT = (
    "Error: '\\(' is an unrecognized escape in character string (<input>:12:27)\nExecution halted\n"
)
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def host_identity(
    device: int, inode: int, nlink: int, ctime_ns: int, mtime_ns: int
) -> dict[str, int]:
    """Serialize exact current-object metadata for the one original evidence host."""
    return {
        "device": device,
        "inode": inode,
        "nlink": nlink,
        "ctime_ns": ctime_ns,
        "mtime_ns": mtime_ns,
    }


ROOT_HOST_IDENTITY = host_identity(64769, 7244964, 3, 1796935230700831500, 1796935230700831500)
OUTPUT_HOST_IDENTITY = host_identity(64769, 7244965, 2, 1796923586148743240, 1796923586148743240)

EXPECTED: dict[str, Any] = {
    "schema": SCHEMA,
    "record_type": "terminal-infrastructure-negative-evidence",
    "measurement": "prior-tools-head-to-head",
    "result_artifact": False,
    "terminal": {
        "status": "invalid-terminal-no-repair-no-retry",
        "same_measurement_retry": "never",
        "same_measurement_continuable": False,
        "repair_or_retry_permitted": False,
        "success_closure": False,
    },
    "invocation": {
        "governance_decisions": ["D165", "D166", "D169", "D170", "D171"],
        "base_commit": "a55666d4a96c072e9e0599490a46ec711334fae5",
        "evidence_root": MEASUREMENT_ROOT,
        "evidence_root_identity": ROOT_HOST_IDENTITY,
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
            "host_identity": host_identity(
                64769, 7245544, 1, 1796928854297935251, 1796928843922116089
            ),
        },
        "manifest": {
            "path": f"{MEASUREMENT_ROOT}/execution-manifest.json",
            "bytes": 7174,
            "sha256": "abdb45156270306d9351b91cf9100f57d74454bf7488c16ab630c3aeb0fd2c0d",
            "host_identity": host_identity(
                64769, 7245497, 1, 1796929585013199753, 1796929585013199753
            ),
        },
        "preinvocation": {
            "path": f"{MEASUREMENT_ROOT}/preinvocation-consistency.json",
            "bytes": 878,
            "sha256": "0b6f4ff9255c62ee768535eb6a422b32fb8d925c22b04dee69bc8496c0852b76",
            "host_identity": host_identity(
                64769, 7280664, 1, 1796935228499869795, 1796935228499869795
            ),
            "recorded_at_utc": "2026-12-10T20:40:28.500050Z",
        },
        "shell": {
            "path": f"{MEASUREMENT_ROOT}/measure-invocation.sh",
            "bytes": 1200,
            "sha256": "e5222b6c0d44bef6b60f2922c78aef4bdcff3ae121c4fae5b567462087993921",
            "host_identity": host_identity(
                64769, 7280665, 1, 1796935228499869795, 1796935228499869795
            ),
        },
    },
    "process": {
        "exit_status": 1,
        "exit_status_file": {
            "path": f"{MEASUREMENT_ROOT}/exit-status.txt",
            "bytes": 2,
            "sha256": "4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865",
            "mtime_utc": "2026-12-10T20:40:30.700831500Z",
            "host_identity": host_identity(
                64769, 7280668, 1, 1796935230700831500, 1796935230700831500
            ),
            "text": "1\n",
        },
        "stdout": {
            "path": f"{MEASUREMENT_ROOT}/stdout.txt",
            "bytes": 0,
            "sha256": EMPTY_SHA256,
            "mtime_utc": "2026-12-10T20:40:30.247839381Z",
            "host_identity": host_identity(
                64769, 7280666, 1, 1796935230247839381, 1796935230247839381
            ),
        },
        "stderr": {
            "path": f"{MEASUREMENT_ROOT}/stderr.txt",
            "bytes": 91,
            "sha256": "a13dea23160de181ba4df6eb9e7f7beeee927966ae548ef71b0f640b79c839ed",
            "mtime_utc": "2026-12-10T20:40:30.646832440Z",
            "host_identity": host_identity(
                64769, 7280667, 1, 1796935230646832440, 1796935230646832440
            ),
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
        "host_identity": OUTPUT_HOST_IDENTITY,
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
        "control_correction_authorized_by": "D170",
        "structured_redesign_authorized_by": "D171",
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
        "Unknown or absent governance wording is unreviewed and is neither permission "
        "nor prohibition.",
        "No prose scanner or controlled-template registration proves owner intent or "
        "creates a retry exception.",
        "Copied or static content-mode agreement is not original-host certification.",
        "Original-host certification binds current-object continuity only and does "
        "not prove historical nonexecution.",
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


def validate_structured_terminal_state(record: dict[str, Any]) -> list[str]:
    """Validate the exact retry enumeration bound inside this negative record.

    The field has no default. Absence, a wrong type, or any spelling outside the
    single registered enumerant is a validation failure; it is never interpreted
    as permission or prohibition. Exact whole-record equality below is what binds
    the state immutably to this artifact's schema, measurement and evidence pins.
    """
    terminal = record.get("terminal")
    if not isinstance(terminal, dict):
        return ["terminal structured governance state is missing or not an object"]
    if "same_measurement_retry" not in terminal:
        return ["terminal.same_measurement_retry is missing; absence never means permission"]
    value = terminal["same_measurement_retry"]
    if type(value) is not str or value not in SAME_MEASUREMENT_RETRY_ENUM:
        return ["terminal.same_measurement_retry must be exactly the registered enum 'never'"]
    return []


def validate_record(record: Any) -> list[str]:
    """Validate the serialized negative-evidence record without host evidence."""
    if not isinstance(record, dict):
        return ["record must be a JSON object"]
    errors = validate_structured_terminal_state(record)
    errors.extend(exact_equal(record, EXPECTED))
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


def _evidence_item(record: dict[str, Any], location: tuple[str, ...]) -> dict[str, Any]:
    item: dict[str, Any] = record
    for key in location:
        item = item[key]
    return item


def validate_content_evidence(record: dict[str, Any], evidence_root: Path) -> list[str]:
    """Read-only byte/hash/mtime comparison that is not host-object certification."""
    errors = validate_repository_pins(record)
    if errors:
        return errors
    root = evidence_root.expanduser()
    if not root.is_absolute():
        return [f"evidence root must be absolute; inspected root: {root}"]
    if root.is_symlink() or not root.is_dir():
        return [f"evidence root is absent or not a directory; inspected root: {root}"]

    for filename, location, has_mtime in EVIDENCE_SPECS:
        item = _evidence_item(record, location)
        path = root / filename
        if path.is_symlink() or not path.is_file():
            errors.append(f"preserved evidence file is absent or not a regular file: {filename}")
            continue
        try:
            stat = os.stat(path, follow_symlinks=False)
        except OSError as exc:
            errors.append(f"preserved evidence metadata is unreadable for {filename}: {exc}")
            continue
        if stat.st_size != item["bytes"]:
            errors.append(f"live byte count mismatch for {filename}")
        try:
            live_hash = sha256_file(path)
        except OSError as exc:
            errors.append(f"preserved evidence bytes are unreadable for {filename}: {exc}")
        else:
            if live_hash != item["sha256"]:
                errors.append(f"live sha256 mismatch for {filename}")
        if stat.st_mtime_ns != item["host_identity"]["mtime_ns"]:
            errors.append(f"live mtime mismatch for {filename}")
        elif has_mtime and iso_utc_from_ns(stat.st_mtime_ns) != item["mtime_utc"]:
            errors.append(f"live mtime mismatch for {filename}")

    output = root / "output"
    if output.is_symlink() or not output.is_dir():
        errors.append("preserved output path is absent or not a directory")
    else:
        try:
            entries = sorted(child.name for child in output.iterdir())
        except OSError as exc:
            errors.append(f"preserved output directory is unreadable: {exc}")
            entries = []
        if entries != []:
            errors.append(f"preserved output directory is not empty: {entries!r}")
        try:
            raw_output_exists = (output / "raw-output.json").exists()
        except OSError as exc:
            errors.append(f"raw-output.json existence cannot be inspected: {exc}")
            raw_output_exists = False
        if raw_output_exists:
            errors.append("raw-output.json exists in preserved output")
    return errors


def _object_identity_errors(path: Path, expected: dict[str, int], label: str) -> list[str]:
    """Compare current object identity metadata without writing or mutating it."""
    try:
        stat = os.stat(path, follow_symlinks=False)
    except OSError as exc:
        return [f"original-host metadata unavailable for {label}: {exc}"]
    actual = {
        "device": stat.st_dev,
        "inode": stat.st_ino,
        "nlink": stat.st_nlink,
        "ctime_ns": stat.st_ctime_ns,
        "mtime_ns": stat.st_mtime_ns,
    }
    errors = []
    for key, actual_value in actual.items():
        expected_value = expected[key]
        if type(actual_value) is not int or type(expected_value) is not int:
            errors.append(f"original-host {label} {key} is not an exact integer")
        elif actual_value != expected_value:
            errors.append(f"original-host {label} {key} mismatch")
    return errors


def validate_original_host_evidence(record: dict[str, Any], evidence_root: Path) -> list[str]:
    """Certify current continuity of the exact original host objects, read-only.

    This is not evidence about unrecorded historical actions. It binds the exact
    canonical root plus current device/inode/link/change-time/modification-time
    metadata, so copies and hardlink/symlink substitutions fail closed.
    """
    root = evidence_root.expanduser()
    errors = validate_content_evidence(record, root)
    canonical = Path(MEASUREMENT_ROOT)
    try:
        resolved = root.resolve()
    except OSError:
        resolved = Path("<unresolvable>")
    if str(root) != MEASUREMENT_ROOT or resolved != canonical:
        errors.append(
            "original-host certification requires exact canonical root "
            f"{MEASUREMENT_ROOT}; inspected root: {root}"
        )
        return errors
    if errors:
        return errors

    errors.extend(
        _object_identity_errors(root, record["invocation"]["evidence_root_identity"], "root")
    )
    for filename, location, _has_mtime in EVIDENCE_SPECS:
        item = _evidence_item(record, location)
        errors.extend(_object_identity_errors(root / filename, item["host_identity"], filename))
    output = root / "output"
    if not output.is_symlink() and output.is_dir():
        errors.extend(
            _object_identity_errors(
                output, record["output_directory"]["host_identity"], "output directory"
            )
        )
    return errors


TEMPLATE_REGISTRY = ROOT / "scripts" / "prior_tools_invalid_invocation_templates.json"
TEMPLATE_SCHEMA = "lacuna-prior-tools-controlled-prose-templates/v1"
TEMPLATE_KINDS = ("exact-control", "exact-negative-prohibition")
TEMPLATE_PLACEHOLDER_VALUES = {
    "MEASUREMENT_ROOT": MEASUREMENT_ROOT,
    "PRE_FREEZE_VERIFICATION": "/"
    + "home/ubuntu/research-measurements/round86-implementation/"
    + "lacuna-prior-tools-prefreeze-verification.md",
    "PRE_FREEZE_WORKTREE": "/" + "home/ubuntu/round86-worktrees/lacuna-prior-tools-prefreeze",
    "PRIOR_TOOLS_LOCK": "/" + "home/ubuntu/research-measurements/locks/lacuna-prior-tools.lock",
}
TEMPLATE_PLACEHOLDER = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
SAME_MEASUREMENT_RETRY_ENUM = ("never",)

# This expression delimits the controlled governance surface; it does not infer
# permission, prohibition, intent, negation or contradiction. Every logical unit
# naming the spent invocation, D166, prior-tools or the same measurement is
# governed, whether or not action or authorization vocabulary is recognized.
CONTROLLED_TARGET = re.compile(
    r"\b(?:spent(?:[\s-]+d166)?[\s-]+(?:invocation|measurement)|d166|"
    r"prior[\s-]*tools|same[\s-]+measurement)\b",
    re.I,
)
CORE_PROSE_SURFACES = ("AGENTS.md", "README.md", "llms.txt")


def controlled_prose_surface_names(root: Path = ROOT) -> tuple[str, ...]:
    """Every top-level reader surface and every top-level docs markdown surface."""
    docs = tuple(
        f"docs/{path.name}" for path in sorted((root / "docs").glob("*.md")) if path.is_file()
    )
    return CORE_PROSE_SURFACES + docs


def normalize_controlled_unit(text: str) -> str:
    """The registry's only normalization: Unicode whitespace collapse."""
    return " ".join(text.split())


def _is_structured_line(line: str) -> bool:
    return bool(
        line.startswith("|") or line.startswith("#") or re.match(r"^(?:[-*+]|\d+[.)])\s+", line)
    )


def controlled_prose_units(text: str) -> list[str]:
    """Split markdown into deterministic logical units without semantic interpretation.

    Table rows, headings and list items are independent units. List continuation
    lines and ordinary hard-wrapped paragraphs are joined before whitespace
    normalization. Joining across physical newlines prevents line-wrap evasion;
    requiring the complete unit to be registered prevents punctuation or clause
    splitting from laundering an unreviewed suffix.
    """
    units: list[str] = []
    paragraph: list[str] = []
    lines = text.splitlines()
    index = 0

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            units.append(normalize_controlled_unit(" ".join(paragraph)))
            paragraph = []

    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped:
            flush_paragraph()
            index += 1
            continue
        if _is_structured_line(stripped):
            flush_paragraph()
            parts = [stripped]
            index += 1
            while (
                index < len(lines)
                and lines[index].startswith(("  ", "\t"))
                and lines[index].strip()
            ):
                parts.append(lines[index].strip())
                index += 1
            units.append(normalize_controlled_unit(" ".join(parts)))
            continue
        paragraph.append(stripped)
        index += 1
    flush_paragraph()
    return units


def validate_template_registry(registry: Any) -> list[str]:
    """Validate the controlled-template registry as explicit data, not inference."""
    if not isinstance(registry, dict):
        return ["controlled-template registry must be a JSON object"]
    errors = []
    expected_keys = {"schema", "governance_record", "normalization", "placeholders", "templates"}
    if set(registry) != expected_keys:
        errors.append(
            "controlled-template registry keys differ; "
            f"missing={sorted(expected_keys - set(registry))}; "
            f"extra={sorted(set(registry) - expected_keys)}"
        )
        return errors
    if registry["schema"] != TEMPLATE_SCHEMA:
        errors.append("controlled-template registry schema differs")
    if registry["governance_record"] != "artifacts/robustness/prior-tools-invalid-invocation.json":
        errors.append("controlled-template registry is not bound to the negative record")
    if registry["normalization"] != "unicode-whitespace-collapse":
        errors.append("controlled-template registry normalization differs")
    if registry["placeholders"] != sorted(TEMPLATE_PLACEHOLDER_VALUES):
        errors.append("controlled-template registry placeholder enumeration differs")
    templates = registry["templates"]
    if type(templates) is not list:
        return errors + ["controlled-template registry templates must be a list"]
    seen_ids: set[str] = set()
    seen_texts: set[str] = set()
    seen_expanded_texts: set[str] = set()
    for index, template in enumerate(templates):
        if not isinstance(template, dict) or set(template) != {"id", "kind", "text"}:
            errors.append(f"controlled template {index} is not exactly id/kind/text")
            continue
        if type(template["id"]) is not str or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*", template["id"]
        ):
            errors.append(f"controlled template {index} has an invalid id")
        elif template["id"] in seen_ids:
            errors.append(f"controlled template id is duplicated: {template['id']}")
        else:
            seen_ids.add(template["id"])
        if template["kind"] not in TEMPLATE_KINDS:
            errors.append(f"controlled template {index} has an unregistered kind")
        if type(template["text"]) is not str or not template["text"]:
            errors.append(f"controlled template {index} has no exact text")
        elif template["text"] != normalize_controlled_unit(template["text"]):
            errors.append(f"controlled template {index} is not whitespace-normalized")
        elif template["text"] in seen_texts:
            errors.append(f"controlled template {index} duplicates exact text")
        else:
            seen_texts.add(template["text"])
        if type(template["text"]) is str:
            unknown_placeholders = sorted(
                set(TEMPLATE_PLACEHOLDER.findall(template["text"]))
                - set(TEMPLATE_PLACEHOLDER_VALUES)
            )
            if unknown_placeholders:
                errors.append(
                    f"controlled template {index} uses unregistered placeholders: "
                    f"{unknown_placeholders}"
                )
            else:
                expanded = expand_controlled_template(template["text"])
                if expanded in seen_expanded_texts:
                    errors.append(f"controlled template {index} duplicates expanded exact text")
                else:
                    seen_expanded_texts.add(expanded)
    return errors


def expand_controlled_template(text: str) -> str:
    """Expand only the registry's exact compile-time placeholders."""

    def replacement(match: re.Match[str]) -> str:
        return TEMPLATE_PLACEHOLDER_VALUES[match.group(1)]

    return TEMPLATE_PLACEHOLDER.sub(replacement, text)


def load_template_registry(path: Path = TEMPLATE_REGISTRY) -> tuple[Any, list[str]]:
    try:
        registry = load_json_strict(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return None, [f"controlled-template registry is unreadable or invalid JSON: {exc}"]
    return registry, validate_template_registry(registry)


def controlled_governance_findings(text: str, where: str, templates: set[str]) -> list[str]:
    """Fail closed on sensitive logical units absent from exact registration.

    This is deliberately not a positive natural-language permission detector and
    not a negation-aware contradiction detector. The target expression only
    decides whether a unit is governed. Unknown wording is unreviewed governance;
    registration never proves owner intent.
    """
    findings = []
    for unit in controlled_prose_units(text):
        if CONTROLLED_TARGET.search(unit) and unit not in templates:
            findings.append(f"{where}: unregistered controlled-governance unit: {unit}")
    return findings


def controlled_prose_findings(root: Path = ROOT) -> list[str]:
    registry, findings = load_template_registry()
    if findings:
        return findings
    templates = {expand_controlled_template(template["text"]) for template in registry["templates"]}
    for relative in controlled_prose_surface_names(root):
        path = root / relative
        if not path.is_file():
            findings.append(f"{relative}: controlled prose surface is missing")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            findings.append(f"{relative}: controlled prose surface is unreadable: {exc}")
            continue
        findings.extend(controlled_governance_findings(text, relative, templates))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validate the committed record")
    parser.add_argument(
        "--mode",
        choices=("clean", "content", "host"),
        default="clean",
        help=(
            "clean: internal/repository exactness; content: non-certifying copied/static "
            "evidence comparison; host: exact original current-object certification"
        ),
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
    elif args.mode == "content":
        errors = validate_content_evidence(record, args.evidence_root)
    else:
        errors = validate_original_host_evidence(record, args.evidence_root)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    prose_errors = controlled_prose_findings()
    if prose_errors:
        for error in prose_errors:
            print(error, file=sys.stderr)
        return 1
    inspected_root = args.evidence_root.expanduser().resolve()
    if args.mode == "content":
        print(
            "invalid prior-tools invocation record content validated "
            "(not original-host certification); "
            f"inspected root: {inspected_root}; no outcome exists"
        )
    elif args.mode == "host":
        print(
            "invalid prior-tools invocation record validated as current original-host objects; "
            f"inspected root: {inspected_root}; current-object continuity only, "
            "not historical-nonexecution proof; no outcome exists"
        )
    else:
        print("invalid prior-tools invocation record validated (clean); no outcome exists")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
