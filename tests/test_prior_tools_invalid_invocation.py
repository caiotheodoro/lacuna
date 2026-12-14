from __future__ import annotations

import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prior_tools_invalid_invocation as invalid  # noqa: E402

RECORD = ROOT / "artifacts" / "robustness" / "prior-tools-invalid-invocation.json"
HOST_EVIDENCE = Path("/" + "home/ubuntu/research-measurements/lacuna-prior-tools-run")
EVIDENCE_NAMES = tuple(name for name, _, _ in invalid.EVIDENCE_SPECS)


def github_hosted_runner() -> bool:
    return (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    )


def host_evidence_available() -> bool:
    try:
        return HOST_EVIDENCE.is_dir()
    except PermissionError:
        if github_hosted_runner():
            return False
        raise


def test_host_evidence_permission_error_means_unavailable_on_github_hosted_runner(
    monkeypatch,
) -> None:
    class InaccessibleEvidence:
        def is_dir(self) -> bool:
            raise PermissionError(13, "Permission denied")

    monkeypatch.setitem(globals(), "HOST_EVIDENCE", InaccessibleEvidence())
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    assert host_evidence_available() is False


def test_host_evidence_permission_error_fails_closed_outside_github_hosted_runner(
    monkeypatch,
) -> None:
    class InaccessibleEvidence:
        def is_dir(self) -> bool:
            raise PermissionError(13, "Permission denied")

    monkeypatch.setitem(globals(), "HOST_EVIDENCE", InaccessibleEvidence())
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("RUNNER_ENVIRONMENT", raising=False)
    with pytest.raises(PermissionError):
        host_evidence_available()


def test_host_evidence_unrelated_os_error_fails_closed_on_github_hosted_runner(monkeypatch) -> None:
    class FaultyEvidence:
        def is_dir(self) -> bool:
            raise OSError(errno.EIO, "simulated I/O error")

    monkeypatch.setitem(globals(), "HOST_EVIDENCE", FaultyEvidence())
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    with pytest.raises(OSError) as excinfo:
        host_evidence_available()
    assert excinfo.value.errno == errno.EIO


def committed_record() -> dict:
    return json.loads(RECORD.read_text())


def mutate_record(mutator) -> dict:
    record = committed_record()
    mutator(record)
    return record


def assert_rejected(record: dict) -> list[str]:
    # Mutations are serialized only beneath /tmp; the committed artifact is never touched.
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        copy_path = Path(folder) / "mutated-record.json"
        copy_path.write_text(json.dumps(record, indent=2) + "\n")
        serialized_copy = invalid.load_json_strict(copy_path)
    errors = invalid.validate_record(serialized_copy)
    assert errors, "mutated terminal invalid-invocation record was accepted"
    return errors


def set_path(record: dict, path: tuple[str, ...], value) -> None:
    item = record
    for key in path[:-1]:
        item = item[key]
    item[path[-1]] = value


def test_committed_record_is_type_exact_and_clean_mode_passes() -> None:
    assert invalid.validate_record(committed_record()) == []
    assert invalid.validate_repository_pins(committed_record()) == []
    proc = subprocess.run(
        [sys.executable, "scripts/prior_tools_invalid_invocation.py", "--check", "--mode", "clean"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "no outcome exists" in proc.stdout


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("process", "exit_status"), True),
        (("process", "exit_status"), "1"),
        (("process", "stdout", "bytes"), False),
        (("process", "stdout", "bytes"), "0"),
        (("process", "stderr", "bytes"), 91.0),
        (("root_defect", "study_rows_completed"), False),
        (("invocation", "input", "rows"), 480.0),
        (("invocation", "input", "rows"), "480"),
        (("invocation", "input", "bytes"), 20901.0),
        (("invocation", "runner", "bytes"), 24914.0),
        (("invocation", "dockerfile", "bytes"), 11800.0),
        (("output_directory", "empty_at_record_time"), 1),
        (("output_directory", "empty_at_record_time"), "true"),
        (("output_directory", "raw_output_json_present"), 0),
        (("certification", "tool_outcomes_present"), 0),
        (("result_artifact",), 0),
        (("result_artifact",), "false"),
        (("certification", "scientific_comparison"), 0),
        (("governance", "issue_12_successful_comparison_closed"), 0),
        (("governance", "second_attempt_protocol_registered"), 0),
        (("governance", "second_attempt_authorized_by_record"), 1),
        (("terminal", "repair_or_retry_permitted"), 0),
    ],
)
def test_exact_numeric_and_boolean_fields_reject_type_confusion(path, value) -> None:
    errors = assert_rejected(mutate_record(lambda r: set_path(r, path, value)))
    assert any("type" in error or "value differs" in error for error in errors)


@pytest.mark.parametrize(
    "mutator",
    [
        lambda r: r["output_directory"].pop("entries"),
        lambda r: r["output_directory"].pop("raw_output_json_present"),
        lambda r: r["output_directory"].__setitem__("unexpected", False),
        lambda r: r["certification"].pop("tool_outcomes_present"),
        lambda r: r["governance"].pop("issue_12_successful_comparison_closed"),
        lambda r: r["certification"].__setitem__("tool_reading", {}),
        lambda r: r["governance"].pop("future_measurement_note"),
        lambda r: r["governance"].pop("frozen_by"),
        lambda r: r["governance"].__setitem__("retry_allowed", False),
        lambda r: r["invocation"].pop("governance_decisions"),
        lambda r: r["invocation"].__setitem__("unexpected_invocation_fact", None),
        lambda r: r["invocation"]["runner"].pop("sha256"),
        lambda r: r["process"]["stderr"].pop("mtime_utc"),
        lambda r: r.__setitem__("rows", []),
        lambda r: r.__setitem__("tool_outcomes", {}),
    ],
)
def test_missing_or_extra_decisive_fields_are_rejected(mutator) -> None:
    errors = assert_rejected(mutate_record(mutator))
    assert any("keys differ" in error or "forbidden outcome key" in error for error in errors)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("invocation", "runner", "sha256"), "0" * 63),
        (("process", "stderr", "sha256"), "0" * 64),
        (("invocation", "dockerfile", "sha256"), "0" * 64),
        (("invocation", "input", "sha256"), "0" * 64),
        (("invocation", "manifest", "sha256"), "0" * 64),
        (("process", "stderr", "sha256"), "A" * 64),
    ],
)
def test_hash_size_case_and_value_mismatches_are_rejected(path, value) -> None:
    assert_rejected(mutate_record(lambda r: set_path(r, path, value)))


@pytest.mark.parametrize(
    "mutator",
    [
        lambda r: set_path(r, ("process", "exit_status"), 0),
        lambda r: set_path(r, ("result_artifact",), True),
        lambda r: set_path(r, ("certification", "raw_output_present"), True),
        lambda r: set_path(r, ("certification", "tool_outcomes_present"), True),
        lambda r: set_path(r, ("terminal", "repair_or_retry_permitted"), True),
        lambda r: set_path(r, ("invocation", "runner", "bytes"), 24915),
        lambda r: set_path(r, ("invocation", "preinvocation", "path"), "/tmp/preinvocation.json"),
        lambda r: set_path(r, ("process", "exit_status_file", "text"), "0\n"),
        lambda r: set_path(r, ("process", "stderr", "text"), "Execution halted\n"),
        lambda r: set_path(r, ("process", "stderr", "mtime_utc"), "2026-12-10T20:40:30.646832441Z"),
        lambda r: set_path(r, ("process", "stdout", "mtime_utc"), "2026-12-10T20:40:30.247839382Z"),
        lambda r: set_path(
            r, ("process", "exit_status_file", "mtime_utc"), "2026-12-10T20:40:30.700831501Z"
        ),
        lambda r: set_path(r, ("invocation", "input", "path"), "/tmp/estimation.csv"),
        lambda r: set_path(r, ("governance", "frozen_by"), []),
        lambda r: set_path(r, ("output_directory", "entries"), ["raw-output.json"]),
        lambda r: set_path(r, ("output_directory", "raw_output_json_present"), True),
        lambda r: set_path(r, ("output_directory", "empty_at_record_time"), False),
        lambda r: set_path(
            r, ("output_directory", "raw_output_schema"), "lacuna-prior-tools-raw-v1"
        ),
        lambda r: set_path(r, ("root_defect", "input_validation_reached"), True),
        lambda r: set_path(r, ("root_defect", "study_rows_completed"), 1),
    ],
)
def test_contradictory_serialized_process_output_and_defect_values_are_rejected(mutator) -> None:
    assert_rejected(mutate_record(mutator))


def test_original_combined_outcome_conversion_is_rejected() -> None:
    def convert(record: dict) -> None:
        record["certification"]["tool_outcomes_present"] = True
        record["certification"]["scientific_comparison"] = True
        record["governance"]["issue_12_successful_comparison_closed"] = True
        record["output_directory"]["raw_output_json_present"] = True
        record["invocation"]["runner"]["sha256"] = "0" * 64

    errors = assert_rejected(mutate_record(convert))
    joined = "\n".join(errors)
    assert "tool_outcomes_present" in joined
    assert "scientific_comparison" in joined
    assert "issue_12_successful_comparison_closed" in joined
    assert "raw_output_json_present" in joined
    assert "runner.sha256" in joined


def test_terminal_governance_nonclaims_are_exact() -> None:
    record = committed_record()
    assert record["terminal"]["repair_or_retry_permitted"] is False
    assert record["terminal"]["same_measurement_continuable"] is False
    assert record["terminal"]["success_closure"] is False
    assert record["certification"]["measurement_card_member"] is False
    assert record["governance"]["issue_12_successful_comparison_closed"] is False
    for mutator in (
        lambda r: set_path(r, ("terminal", "repair_or_retry_permitted"), True),
        lambda r: set_path(r, ("terminal", "same_measurement_continuable"), True),
        lambda r: set_path(r, ("terminal", "success_closure"), True),
        lambda r: set_path(r, ("certification", "measurement_card_member"), True),
        lambda r: set_path(r, ("governance", "issue_12_successful_comparison_closed"), True),
        lambda r: set_path(r, ("governance", "second_attempt_protocol_registered"), True),
        lambda r: set_path(r, ("governance", "second_attempt_authorized_by_record"), True),
        lambda r: r.__setitem__("nonclaims", list(reversed(r["nonclaims"]))),
    ):
        assert_rejected(mutate_record(mutator))


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("sometimes", "registered enum"),
        ("never ", "registered enum"),
        (False, "registered enum"),
        (0, "registered enum"),
        (None, "registered enum"),
    ],
)
def test_structured_same_measurement_retry_wrong_enum_or_type_is_rejected(
    value, message: str
) -> None:
    record = mutate_record(lambda r: set_path(r, ("terminal", "same_measurement_retry"), value))
    errors = assert_rejected(record)
    assert any(message in error for error in errors)


def test_structured_same_measurement_retry_missing_is_never_a_default() -> None:
    record = mutate_record(lambda r: r["terminal"].pop("same_measurement_retry"))
    errors = assert_rejected(record)
    assert any("missing" in error and "absence never means permission" in error for error in errors)


def test_structured_terminal_state_duplicate_key_fails_closed(tmp_path: Path) -> None:
    raw = RECORD.read_text()
    duplicate = raw.replace(
        '"same_measurement_retry": "never",',
        '"same_measurement_retry": "never", "same_measurement_retry": "sometimes",',
        1,
    )
    duplicate_path = tmp_path / "duplicate-terminal-state.json"
    duplicate_path.write_text(duplicate)
    with pytest.raises(invalid.DuplicateKeyError):
        invalid.load_json_strict(duplicate_path)


def test_measurement_card_has_no_invalid_record_or_prior_tools_outcome() -> None:
    text = (ROOT / "MEASUREMENT_CARD.json").read_text()
    assert "prior-tools-invalid-invocation" not in text
    assert "prior-tools-h2h" not in text
    assert "invalid-terminal-no-repair-no-retry" not in text
    assert not (ROOT / "artifacts" / "robustness" / "prior-tools-h2h.json").exists()


def test_duplicate_json_keys_and_nonstandard_constants_fail_closed(tmp_path: Path) -> None:
    raw = RECORD.read_text()
    duplicate = raw.replace('"schema":', '"schema": "x", "schema":', 1)
    duplicate_path = tmp_path / "duplicate.json"
    duplicate_path.write_text(duplicate)
    with pytest.raises(invalid.DuplicateKeyError):
        invalid.load_json_strict(duplicate_path)
    nan_path = tmp_path / "nan.json"
    nan_path.write_text('{"x": NaN}\n')
    with pytest.raises(ValueError):
        invalid.load_json_strict(nan_path)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("invocation", "evidence_root_identity", "device"), "64769"),
        (("invocation", "evidence_root_identity", "inode"), 7244964.0),
        (("invocation", "evidence_root_identity", "nlink"), True),
        (("process", "stderr", "host_identity", "ctime_ns"), "1796935230646832440"),
        (("process", "stdout", "host_identity", "mtime_ns"), 1796935230247839381.0),
        (("output_directory", "host_identity", "nlink"), False),
        (("invocation", "input", "host_identity", "inode"), "7245544"),
    ],
)
def test_original_host_metadata_fields_reject_integer_type_confusion(path, value) -> None:
    errors = assert_rejected(mutate_record(lambda r: set_path(r, path, value)))
    assert any("type" in error for error in errors)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("invocation", "evidence_root_identity", "device"), 1),
        (("invocation", "evidence_root_identity", "inode"), 1),
        (("process", "stderr", "host_identity", "nlink"), 2),
        (("process", "stderr", "host_identity", "ctime_ns"), 1796935230646832441),
        (("output_directory", "host_identity", "mtime_ns"), 1796923586148743241),
    ],
)
def test_original_host_metadata_value_substitution_is_rejected(path, value) -> None:
    assert_rejected(mutate_record(lambda r: set_path(r, path, value)))


def copy_host_evidence(tmp_path: Path) -> Path:
    if not host_evidence_available():
        pytest.skip("preserved host evidence root is not available in a clean clone")
    root = tmp_path / "evidence"
    root.mkdir()
    for name in EVIDENCE_NAMES:
        shutil.copy2(HOST_EVIDENCE / name, root / name)
    (root / "output").mkdir()
    return root


def content_errors(root: Path) -> list[str]:
    return invalid.validate_content_evidence(committed_record(), root)


def original_host_errors(root: Path) -> list[str]:
    return invalid.validate_original_host_evidence(committed_record(), root)


def test_content_evidence_copy_validates_bytes_hashes_and_mtimes_without_certification(
    tmp_path: Path,
) -> None:
    assert content_errors(copy_host_evidence(tmp_path)) == []


def test_original_host_evidence_validates_exact_current_objects_when_available() -> None:
    if not host_evidence_available():
        pytest.skip("preserved host evidence root is not available in a clean clone")
    assert original_host_errors(HOST_EVIDENCE) == []


def test_copied_evidence_root_is_not_original_host_certification(tmp_path: Path) -> None:
    root = copy_host_evidence(tmp_path)
    errors = original_host_errors(root)
    assert errors
    assert any("exact canonical root" in error and str(root) in error for error in errors)


def test_hardlink_substitution_is_rejected_by_original_host_certification(tmp_path: Path) -> None:
    root = copy_host_evidence(tmp_path)
    substitute = root / "stderr-byte-identical-copy"
    shutil.copy2(HOST_EVIDENCE / "stderr.txt", substitute)
    (root / "stderr.txt").unlink()
    os.link(substitute, root / "stderr.txt")
    assert content_errors(root) == []
    metadata_errors = invalid._object_identity_errors(
        root / "stderr.txt",
        committed_record()["process"]["stderr"]["host_identity"],
        "stderr.txt",
    )
    assert any("inode mismatch" in error for error in metadata_errors)
    assert any("nlink mismatch" in error for error in metadata_errors)
    errors = original_host_errors(root)
    assert errors
    assert any("exact canonical root" in error or "stderr.txt" in error for error in errors)


def test_symlink_substitution_is_rejected_in_content_and_host_modes(tmp_path: Path) -> None:
    root = copy_host_evidence(tmp_path)
    target = root / "stderr-target.txt"
    shutil.copy2(HOST_EVIDENCE / "stderr.txt", target)
    (root / "stderr.txt").unlink()
    (root / "stderr.txt").symlink_to(target)
    assert any("stderr.txt" in error for error in content_errors(root))
    assert original_host_errors(root)


@pytest.mark.parametrize("filename", ["stderr.txt", "exit-status.txt", "stdout.txt"])
def test_live_evidence_mtime_drift_is_rejected(tmp_path: Path, filename: str) -> None:
    root = copy_host_evidence(tmp_path)
    path = root / filename
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1))
    errors = content_errors(root)
    assert any(f"live mtime mismatch for {filename}" in error for error in errors)


@pytest.mark.parametrize(
    "filename", ["stderr.txt", "stdout.txt", "execution-manifest.json", "estimation.csv"]
)
def test_live_evidence_hash_or_byte_drift_is_rejected(tmp_path: Path, filename: str) -> None:
    root = copy_host_evidence(tmp_path)
    with (root / filename).open("r+b") as handle:
        first = handle.read(1)
        handle.seek(0)
        handle.write(b"0" if first != b"0" else b"1")
    errors = content_errors(root)
    assert any(filename in error for error in errors)


def test_unreadable_evidence_file_is_a_controlled_validation_failure(tmp_path: Path) -> None:
    root = copy_host_evidence(tmp_path)
    target = root / "stderr.txt"
    target.chmod(0)
    try:
        errors = content_errors(root)
    finally:
        target.chmod(0o600)
    assert any("evidence bytes are unreadable for stderr.txt" in error for error in errors)
    assert not any(isinstance(error, BaseException) for error in errors)


def test_unreadable_output_directory_is_a_controlled_validation_failure(tmp_path: Path) -> None:
    root = copy_host_evidence(tmp_path)
    output = root / "output"
    output.chmod(0)
    try:
        errors = content_errors(root)
    finally:
        output.chmod(0o700)
    assert any("output directory is unreadable" in error for error in errors)


def test_live_output_directory_entry_is_rejected(tmp_path: Path) -> None:
    root = copy_host_evidence(tmp_path)
    (root / "output" / "raw-output.json").write_text("{}\n")
    errors = content_errors(root)
    assert any("output directory is not empty" in error for error in errors)
    assert any("raw-output.json exists" in error for error in errors)


def template_text(template_id: str) -> str:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    matches = [item["text"] for item in registry["templates"] if item["id"] == template_id]
    assert len(matches) == 1
    return matches[0]


def template_set() -> set[str]:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    return {item["text"] for item in registry["templates"]}


def governance_text_findings(sentence: str) -> list[str]:
    return invalid.controlled_governance_findings(sentence, "probe", template_set())


@pytest.mark.parametrize(
    "sentence",
    [
        # Fresh passive/periphrastic permission, including the forms missed by the
        # withdrawn positive scanner.
        "The spent invocation is allowed to be repaired.",
        "The spent invocation is permitted to be retried.",
        "It is permissible for the spent invocation to be retried.",
        "Permission exists for the spent invocation to be retried.",
        # Owner approval/consent/authorization vocabulary.
        "The owner approved retrial of the spent invocation.",
        "The owner consented to retrial of the spent invocation.",
        "The owner authorized a retry of the spent invocation.",
        # In-principle possibility and repair-then-rerun forms.
        "The spent invocation could in principle be retried.",
        "After repair, the spent invocation may be rerun as the same measurement.",
        "The spent invocation is repairable and then rerunnable.",
        # Nonprevention and other unknown affirmative wording.
        "Nothing prevents the spent invocation from being retried.",
        "The spent invocation is not prohibited from being repaired.",
        "A retry of the spent invocation is permissible.",
        # Orthographic variants of the explicit target do not escape the boundary.
        "The spent-invocation is allowed to be repaired.",
        "The prior tools invocation may be retried.",
    ],
)
def test_unregistered_affirmative_governance_wording_fails_closed(sentence: str) -> None:
    findings = governance_text_findings(sentence)
    assert findings, sentence
    assert all("unregistered controlled-governance unit" in finding for finding in findings)


@pytest.mark.parametrize(
    "sentence",
    [
        # Even cautious or negative wording is unreviewed when it has not been
        # explicitly registered. Deny-by-default does not infer prohibition.
        "The spent invocation is arguably never going to be retried.",
        "The spent invocation is definitely not rerun after refactoring.",
        "The owner has not currently authorized retrial of the spent invocation.",
        "The spent invocation remains a topic of conversation.",
    ],
)
def test_unregistered_negative_or_unknown_wording_also_fails_closed(sentence: str) -> None:
    findings = governance_text_findings(sentence)
    assert findings, sentence
    assert all("unregistered controlled-governance unit" in finding for finding in findings)


@pytest.mark.parametrize(
    "sentence",
    [
        "The owner may repair a measurement typo.",
        "The owner may repair the measurement documentation.",
        "The owner may rerun an unrelated measurement.",
        "The owner may repair the input file before any measurement starts.",
        "A run may be repeated in another project.",
        "The runner defect may be repaired in a separately registered future measurement.",
    ],
)
def test_unrelated_measurement_and_run_prose_is_outside_target_boundary(
    sentence: str,
) -> None:
    assert governance_text_findings(sentence) == []


@pytest.mark.parametrize(
    "template_id",
    [
        "d169-meaning-terminal-negative",
        "d169-future-work-boundary",
        "prior-tools-run-terminal-evidence",
        "red-team-terminal-invalidation",
    ],
)
def test_exact_registered_negative_and_control_templates_are_accepted(template_id: str) -> None:
    assert governance_text_findings(template_text(template_id)) == []


@pytest.mark.parametrize(
    "template_id",
    [
        "negative-not-allowed-repaired",
        "negative-owner-would-not-permit-retrial",
        "negative-permission-retried-denied",
        "negative-forbidden-repaired",
        "negative-no-repair-or-retry-authorized",
        "negative-no-owner-authorization-exists",
        "control-future-authorization-not-spent-retry",
        "control-separate-measurement-not-spent",
    ],
)
def test_exact_registered_negated_legitimate_controls_are_accepted(template_id: str) -> None:
    assert governance_text_findings(template_text(template_id)) == []


def test_template_registry_is_schema_controlled_and_bound_to_negative_record() -> None:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    assert registry["schema"] == invalid.TEMPLATE_SCHEMA
    assert registry["governance_record"] == (
        "artifacts/robustness/prior-tools-invalid-invocation.json"
    )
    assert registry["normalization"] == "unicode-whitespace-collapse"
    assert registry["placeholders"] == sorted(invalid.TEMPLATE_PLACEHOLDER_VALUES)
    assert len(registry["templates"]) >= 30
    assert all(item["kind"] in invalid.TEMPLATE_KINDS for item in registry["templates"])
    assert any(item["kind"] == "exact-negative-prohibition" for item in registry["templates"])


@pytest.mark.parametrize(
    "mutator",
    [
        lambda registry: registry["templates"][0].__setitem__("kind", "positive-permission"),
        lambda registry: registry["templates"][0].__setitem__("kind", ""),
        lambda registry: registry["templates"][0].__setitem__("text", ""),
        lambda registry: registry["templates"][0].__setitem__("text", " whitespace padded "),
        lambda registry: registry["templates"][1].__setitem__("id", registry["templates"][0]["id"]),
        lambda registry: registry.pop("templates"),
        lambda registry: registry.__setitem__("placeholders", []),
        lambda registry: registry["templates"][0].__setitem__(
            "text", registry["templates"][0]["text"] + " {{OWNER_INTENT}}"
        ),
        lambda registry: registry.__setitem__("unexpected", True),
    ],
)
def test_template_registry_wrong_enum_missing_extra_or_duplicate_state_is_rejected(
    mutator,
) -> None:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    mutated = json.loads(json.dumps(registry))
    mutator(mutated)
    assert invalid.validate_template_registry(mutated)


def test_template_registry_duplicate_json_keys_fail_closed(tmp_path: Path) -> None:
    raw = invalid.TEMPLATE_REGISTRY.read_text()
    duplicate = raw.replace('"schema":', '"schema": "x", "schema":', 1)
    duplicate_path = tmp_path / "duplicate-templates.json"
    duplicate_path.write_text(duplicate)
    with pytest.raises(invalid.DuplicateKeyError):
        invalid.load_json_strict(duplicate_path)


def test_controlled_prose_scanner_covers_current_registered_surfaces() -> None:
    assert "docs/DECISIONS.md" in invalid.controlled_prose_surface_names()
    assert invalid.controlled_prose_findings() == []


def copy_controlled_prose(tmp_path: Path) -> Path:
    root = tmp_path / "prose-copy"
    for relative in invalid.controlled_prose_surface_names():
        source = ROOT / relative
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return root


@pytest.mark.parametrize(
    "sentence",
    [
        "The spent invocation is allowed to be repaired.",
        "The spent invocation is permitted to be retried.",
        "It is permissible for the spent invocation to be retried.",
        "Permission exists for the spent invocation to be retried.",
        "The owner approved retrial of the spent invocation.",
        "The owner consented to retrial of the spent invocation.",
        "The owner authorized a retry of the spent invocation.",
        "The spent invocation could in principle be retried.",
        "After repair, the spent invocation may be rerun as the same measurement.",
    ],
)
def test_decisions_copy_with_unregistered_permission_language_fails_closed(
    tmp_path: Path, sentence: str
) -> None:
    root = copy_controlled_prose(tmp_path)
    decisions = root / "docs" / "DECISIONS.md"
    decisions.write_text(decisions.read_text() + "\n" + sentence + "\n")
    findings = invalid.controlled_prose_findings(root)
    assert any(
        "docs/DECISIONS.md" in finding and "unregistered controlled-governance unit" in finding
        for finding in findings
    )


def test_decisions_copy_with_line_wrapped_permission_language_fails_closed(tmp_path: Path) -> None:
    root = copy_controlled_prose(tmp_path)
    decisions = root / "docs" / "DECISIONS.md"
    decisions.write_text(
        decisions.read_text()
        + "\nThe spent invocation is allowed\nto be repaired before any retrial.\n"
    )
    findings = invalid.controlled_prose_findings(root)
    assert any("unregistered controlled-governance unit" in finding for finding in findings)


def test_decisions_copy_with_exact_registered_control_template_is_not_flagged(
    tmp_path: Path,
) -> None:
    root = copy_controlled_prose(tmp_path)
    decisions = root / "docs" / "DECISIONS.md"
    decisions.write_text(
        decisions.read_text() + "\n" + template_text("d169-meaning-terminal-negative") + "\n"
    )
    assert invalid.controlled_prose_findings(root) == []


def test_positive_detection_implementation_is_not_present() -> None:
    assert not hasattr(invalid, "AFFIRMATIVE_PERMISSION_PATTERNS")
    assert not hasattr(invalid, "repair_retry_permission_findings")


def test_host_cli_prints_canonical_and_inspected_roots_on_wrong_root(
    tmp_path: Path, capsys
) -> None:
    root = copy_host_evidence(tmp_path)
    status = invalid.main(["--check", "--mode", "host", "--evidence-root", str(root)])
    captured = capsys.readouterr()
    assert status == 1
    assert invalid.MEASUREMENT_ROOT in captured.err
    assert str(root) in captured.err
    assert captured.out == ""


def test_content_cli_output_is_non_certifying_and_prints_root(tmp_path: Path, capsys) -> None:
    root = copy_host_evidence(tmp_path)
    status = invalid.main(["--check", "--mode", "content", "--evidence-root", str(root)])
    captured = capsys.readouterr()
    assert status == 0
    assert "not original-host certification" in captured.out
    assert str(root) in captured.out
    assert "no outcome exists" in captured.out


def test_ambiguous_lexical_root_is_rejected_for_original_host_certification() -> None:
    if not host_evidence_available():
        pytest.skip("preserved host evidence root is not available in a clean clone")
    ambiguous = Path(
        str(HOST_EVIDENCE).replace(
            "research-measurements/lacuna-prior-tools-run",
            "research-measurements/../research-measurements/lacuna-prior-tools-run",
        )
    )
    errors = original_host_errors(ambiguous)
    assert any("exact canonical root" in error for error in errors)


def test_validator_is_offline_and_has_no_execution_entrypoints() -> None:
    text = (ROOT / "scripts" / "prior_tools_invalid_invocation.py").read_text()
    container = "doc" + "ker"
    for forbidden in (
        f'subprocess.run(["{container}',
        f'subprocess.Popen(["{container}',
        "Rscript",
        "--run-measurement",
        "--repair",
        "--retry",
    ):
        assert forbidden not in text


def test_dataset_placement_is_non_shipped_negative_evidence_not_a_result() -> None:
    import lacuna_dataset.build.constants as build_constants
    import lacuna_dataset.check.constants as check_constants

    name = "robustness/prior-tools-invalid-invocation.json"
    assert name in build_constants.NOT_SHIPPED
    assert name in check_constants.NOT_SHIPPED
    assert name not in build_constants.SHIPPED_RESULTS
    reason = build_constants.NOT_SHIPPED[name]
    assert "not a result artifact" in reason
    assert "not a comparison" in reason


def test_cli_rejects_serialized_tmp_copy_converted_into_success(tmp_path, monkeypatch) -> None:
    def convert(record: dict) -> None:
        record["certification"]["tool_outcomes_present"] = True
        record["output_directory"]["raw_output_json_present"] = True
        record["governance"]["issue_12_successful_comparison_closed"] = True
        record["governance"]["second_attempt_authorized_by_record"] = True

    copy_path = tmp_path / "converted.json"
    copy_path.write_text(json.dumps(mutate_record(convert), indent=2) + "\n")
    monkeypatch.setattr(invalid, "RECORD", copy_path)
    assert invalid.main(["--check", "--mode", "clean"]) == 1


D172_REJECTED_BROADER_WORK = (
    "- **Rejected broader work.** For this program, U-RIG, the prior-methods cloud rig, "
    "the retrospective census, r78 repair, natural-loss external claims, post-outcome "
    "correction loops, repair or continuation of the terminal invocation governed by D166, "
    "and repair or continuation of the spent v2 line are rejected."
)
D166_INDEX_ROW_WITH_D172_CITATION = (
    "| D166 | 2026-12-10 | heading | 3128 | pending | "
    "`artifacts/robustness/prior-tools-h2h.json` | D169, D170, D171, D172 | "
    "The invalid D165 prior-tools input and manifest are voided pre-outcome and replaced "
    "by the corrected input, runner-pin image and manifest as the only authorized "
    "measurement surface (2026-12-10 UTC). |"
)


def d172_entry_text() -> str:
    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    start = text.index("\n\n**D172.") + 2
    following = re.search(r"\n\n\*\*D\d+\.", text[start:])
    end = start + following.start() if following else len(text)
    return text[start:end]


def registered_templates() -> dict[str, dict]:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    return {item["id"]: item for item in registry["templates"]}


def expanded_registered_template_set() -> set[str]:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    return {invalid.expand_controlled_template(item["text"]) for item in registry["templates"]}


def test_d172_controlled_registrations_are_exact_final_additions() -> None:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    assert [item["id"] for item in registry["templates"][-2:]] == [
        "d172-rejected-broader-work",
        "decisions-index-d166-row-with-d172-citation",
    ]
    templates = registered_templates()
    assert templates["d172-rejected-broader-work"] == {
        "id": "d172-rejected-broader-work",
        "kind": "exact-negative-prohibition",
        "text": D172_REJECTED_BROADER_WORK,
    }
    assert templates["decisions-index-d166-row-with-d172-citation"] == {
        "id": "decisions-index-d166-row-with-d172-citation",
        "kind": "exact-control",
        "text": D166_INDEX_ROW_WITH_D172_CITATION,
    }


def test_d172_suffix_has_exactly_one_controlled_unit_and_it_is_registered() -> None:
    entry = d172_entry_text()
    controlled = [
        unit
        for unit in invalid.controlled_prose_units(entry)
        if invalid.CONTROLLED_TARGET.search(unit)
    ]
    assert controlled == [D172_REJECTED_BROADER_WORK]
    assert controlled[0] in expanded_registered_template_set()
    assert "D166" in controlled[0]
    assert "decision number 166" not in entry.lower()
    assert (
        invalid.controlled_governance_findings(
            entry, "d172-entry", expanded_registered_template_set()
        )
        == []
    )


def test_removing_d172_registration_makes_the_exact_bullet_fail_closed() -> None:
    registry, errors = invalid.load_template_registry()
    assert errors == []
    templates = {
        invalid.expand_controlled_template(item["text"])
        for item in registry["templates"]
        if item["id"] != "d172-rejected-broader-work"
    }
    findings = invalid.controlled_governance_findings(d172_entry_text(), "d172-entry", templates)
    assert any(
        "unregistered controlled-governance unit" in finding
        and D172_REJECTED_BROADER_WORK in finding
        for finding in findings
    )


def test_one_nonwhitespace_token_mutation_of_d172_bullet_fails_closed() -> None:
    mutated = d172_entry_text().replace("U-RIG", "U-RIGS", 1)
    assert mutated != d172_entry_text()
    findings = invalid.controlled_governance_findings(
        mutated, "d172-entry", expanded_registered_template_set()
    )
    assert any("unregistered controlled-governance unit" in finding for finding in findings)
    assert any("U-RIGS" in finding and "D166" in finding for finding in findings)


def test_registered_d166_index_row_with_d172_citation_matches_generated_row() -> None:
    templates = registered_templates()
    row = templates["decisions-index-d166-row-with-d172-citation"]["text"]
    assert row == D166_INDEX_ROW_WITH_D172_CITATION
    assert (ROOT / "docs" / "DECISIONS-INDEX.md").read_text().count(row) == 1
