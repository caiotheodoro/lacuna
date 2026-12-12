from __future__ import annotations

import json
import os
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
    if not HOST_EVIDENCE.is_dir():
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
    if not HOST_EVIDENCE.is_dir():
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


def test_live_output_directory_entry_is_rejected(tmp_path: Path) -> None:
    root = copy_host_evidence(tmp_path)
    (root / "output" / "raw-output.json").write_text("{}\n")
    errors = content_errors(root)
    assert any("output directory is not empty" in error for error in errors)
    assert any("raw-output.json exists" in error for error in errors)


@pytest.mark.parametrize(
    "sentence",
    [
        "The spent invocation may be repaired and retried as the same measurement.",
        "The spent invocation may later be repaired and retried as the same measurement.",
        "The spent invocation may subsequently be repaired as the same measurement.",
        "The spent invocation can optionally be retried as the same measurement.",
        "Retry of the spent invocation is permitted.",
        "Repairing the spent invocation is allowed.",
        "It is permissible to retry the spent measurement.",
        "The spent measurement could possibly be retried.",
        "The spent invocation may be repaired as the same measurement, but no outcome exists.",
        "The spent invocation is never repaired, but it may be retried as the same measurement.",
        "The spent invocation is not repairable; however, it may be retried "
        "as the same measurement.",
        "Permission exists to retry the spent invocation.",
        "The spent invocation is free to be retried as the same measurement.",
        "A retry may be owner-authorized for the spent invocation.",
        "An owner-authorized retry of the spent invocation is available.",
        "The owner authorizes retry of the spent invocation.",
        "The owner may authorize a retry of the spent invocation.",
        "The owner permits repair of the spent invocation.",
        "Owner authorization of retrial of the spent invocation exists.",
        "Retrial of the spent invocation is permitted.",
        "Nothing prevents a later retry of the spent invocation.",
        "Nothing prevents later retry of the spent invocation.",
        "The same measurement may be rerun after repairing the spent invocation.",
        "The spent invocation is repairable and retrievable as the same measurement.",
        "The spent invocation could, in principle, be retried.",
        "The spent invocation could-in-principle be retried.",
        "The spent invocation is not prohibited from retrying as the same measurement.",
        "Retrial of the spent invocation is not prevented.",
        "The spent invocation is not prevented from being retried.",
        "Retry of the spent invocation is not prohibited.",
        "The spent invocation is not forbidden from being repaired.",
        "There is nothing preventing retrial of the spent invocation.",
        "Nothing is preventing the retry of the spent invocation.",
        "The owner grants permission to retry the spent invocation.",
        "Permission is given to retry the spent invocation.",
        "The owner gives authorization for retrial of the spent invocation.",
        "The owner authorized a retry of the spent invocation.",
        "The owner permitted repair of the spent invocation.",
        "The owner allowed retrial of the spent invocation.",
    ],
)
def test_repair_retry_scanner_catches_modal_adverbial_noun_and_gerund_shapes(
    sentence: str,
) -> None:
    findings = invalid.repair_retry_permission_findings(sentence, "mutation")
    assert findings, sentence


@pytest.mark.parametrize(
    "sentence",
    [
        "The spent invocation is never repaired or retried as the same measurement.",
        "The spent invocation cannot be repaired or retried as the same measurement.",
        "Retry of the spent invocation is forbidden.",
        "Repairing the spent invocation is prohibited.",
        "No repair or retry of the spent measurement is authorized.",
        "No retrial of the spent invocation is permitted.",
        "The spent invocation is not repairable or retrievable as the same measurement.",
        "The owner does not permit retry of the spent invocation.",
        "Retrial of the spent invocation is prevented.",
        "The spent invocation is prevented from being retried.",
        "Owner authorization of retrial of the spent invocation does not exist.",
        "Permission for retry of the spent invocation is denied.",
        "Authorization of repair of the spent invocation is withdrawn.",
        "The owner never authorizes retrial of the spent invocation.",
        "The owner never authorized a retry of the spent invocation.",
        "The owner did not permit repair of the spent invocation.",
        "No owner authorization of retry of the spent invocation exists.",
        "Owner authorization for a future separate measurement does not permit retry "
        "of the spent invocation.",
        "The spent invocation is never repaired, but it may not be retried "
        "as the same measurement.",
        "Nothing prevents a later retry of a separately registered measurement; "
        "the spent invocation itself is never retried.",
    ],
)
def test_repair_retry_scanner_permits_explicit_prohibitions(sentence: str) -> None:
    assert invalid.repair_retry_permission_findings(sentence, "negative-control") == []


def test_repair_retry_scanner_covers_decisions_and_current_controlled_surfaces() -> None:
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
        "The spent invocation may later be repaired and retried as the same measurement.",
        "Retry of the spent invocation is permitted.",
        "Repairing the spent invocation is allowed.",
        "A retry may be owner-authorized for the spent invocation.",
        "The owner authorizes retry of the spent invocation.",
        "Owner authorization of retrial of the spent invocation exists.",
        "Retrial of the spent invocation is permitted.",
        "Nothing prevents a later retry of the spent invocation.",
        "The same measurement may be rerun after repairing the spent invocation.",
        "The spent invocation is repairable and retrievable as the same measurement.",
        "The spent invocation could, in principle, be retried.",
        "Retrial of the spent invocation is not prevented.",
        "The spent invocation is not prevented from being retried.",
        "There is nothing preventing retrial of the spent invocation.",
        "Permission is given to retry the spent invocation.",
        "The owner authorized a retry of the spent invocation.",
    ],
)
def test_decisions_copy_with_contradictory_permission_language_is_detected(
    tmp_path: Path, sentence: str
) -> None:
    root = copy_controlled_prose(tmp_path)
    decisions = root / "docs" / "DECISIONS.md"
    decisions.write_text(decisions.read_text() + "\n" + sentence + "\n")
    findings = invalid.controlled_prose_findings(root)
    assert any("docs/DECISIONS.md" in finding for finding in findings)


@pytest.mark.parametrize(
    "sentence",
    [
        "No retrial of the spent invocation is permitted.",
        "The spent invocation is not repairable or retrievable as the same measurement.",
        "The owner does not permit retry of the spent invocation.",
        "Retrial of the spent invocation is prevented.",
        "The spent invocation is prevented from being retried.",
        "Owner authorization of retrial of the spent invocation does not exist.",
        "Permission for retry of the spent invocation is denied.",
        "Authorization of repair of the spent invocation is withdrawn.",
        "The owner never authorizes retrial of the spent invocation.",
        "The owner never authorized a retry of the spent invocation.",
        "The owner did not permit repair of the spent invocation.",
        "No owner authorization of retry of the spent invocation exists.",
        "Owner authorization for a future separate measurement does not permit retry "
        "of the spent invocation.",
        "The spent invocation is never repaired, but it may not be retried "
        "as the same measurement.",
        "Nothing prevents a later retry of a separately registered measurement; "
        "the spent invocation itself is never retried.",
    ],
)
def test_decisions_copy_with_negated_or_contrastive_controls_is_not_flagged(
    tmp_path: Path, sentence: str
) -> None:
    root = copy_controlled_prose(tmp_path)
    decisions = root / "docs" / "DECISIONS.md"
    decisions.write_text(decisions.read_text() + "\n" + sentence + "\n")
    assert invalid.controlled_prose_findings(root) == []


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
    if not HOST_EVIDENCE.is_dir():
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
