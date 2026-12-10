from __future__ import annotations

import copy
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prior_tools_h2h as h2h  # noqa: E402
import study6s_lib as s6  # noqa: E402

from lacuna.estimators import existence  # noqa: E402


def test_the_tables_are_the_committed_ones():
    rows = h2h.extract_committed_tables()
    counts = {}
    for row in rows:
        counts[row["study"]] = counts.get(row["study"], 0) + 1
        assert len(row["table"]) == 8
        assert row["table"][0] == 0
        assert sum(row["table"]) > 0
    assert counts == {"study5": 277, "study6s": 149, "study7s": 54}


def test_table_index_is_the_pooled_physical_sequence_required_by_the_runner():
    rows = h2h.extract_committed_tables()
    assert [row["table_index"] for row in rows] == list(range(480))
    assert [(row["study"], row["table_index"]) for row in rows if row["run"].endswith("-000")] == [
        ("study5", 0),
        ("study6s", 277),
        ("study7s", 426),
    ]


def test_ll_sa_hom_rows_are_copied_not_recomputed():
    rows = h2h.extract_committed_tables()
    study6 = json.loads((ROOT / "artifacts" / "study6s" / "records.json").read_text())
    committed = {r["run"]: r["estimates"]["ll_sa_hom"] for r in study6 if r["condition"] == "s1"}
    for row in rows:
        if row["study"] == "study6s":
            assert json.loads(json.dumps(row["ll_sa_hom"], sort_keys=True)) == json.loads(
                json.dumps(committed[row["run"]], sort_keys=True)
            )


def test_input_hashes_are_recorded():
    hashes = h2h.input_hashes()
    assert hashes == h2h.SOURCE_ARTIFACT_SHA256
    assert all(len(v) == 64 and v == v.lower() for v in hashes.values())


def test_estimation_input_csv_exact_truth_limited_shape_and_order():
    rows = h2h.extract_committed_tables()
    payload = h2h.estimation_input_csv(rows)
    assert payload == h2h.estimation_input_csv(rows)
    assert b"\r" not in payload
    lines = payload.decode("ascii").splitlines()
    assert lines[0] == "study,run,table_index,c0,c1,c2,c3,c4,c5,c6,c7"
    assert len(lines) == 481
    assert lines[1] == ("study5,s5-s1-000,0,0," + ",".join(str(v) for v in rows[0]["table"][1:]))
    for line, row in zip(lines[1:], rows, strict=True):
        fields = line.split(",")
        assert len(fields) == 11
        assert fields[:3] == [row["study"], row["run"], str(row["table_index"])]
        assert [int(v) for v in fields[3:]] == row["table"]
        assert fields[3] == "0"
    forbidden = {
        "truth",
        "union_count",
        "ll_sa_hom",
        "estimate",
        "interval",
        "score",
        "coverage",
        "seed",
        "target",
    }
    assert forbidden.isdisjoint(lines[0].split(","))
    assert all(int(v) >= 0 for line in lines[1:] for v in line.split(",")[3:])
    assert payload.endswith(b"\n") and not payload.endswith(b"\n\n")


def test_write_estimation_input_repeated_bytes_hash_and_stdout(tmp_path):
    rows = h2h.extract_committed_tables()
    first = tmp_path / "one.csv"
    second = tmp_path / "two.csv"
    digest_one, count_one = h2h.write_estimation_input(first, rows)
    digest_two, count_two = h2h.write_estimation_input(second, rows)
    assert count_one == count_two == 480
    assert digest_one == digest_two
    assert first.read_bytes() == second.read_bytes() == h2h.estimation_input_csv(rows)
    assert digest_one == __import__("hashlib").sha256(first.read_bytes()).hexdigest()
    assert len(digest_one) == 64

    cli_output = tmp_path / "cli.csv"
    proc = subprocess.run(
        [sys.executable, "scripts/prior_tools_h2h.py", "--write-estimation-input", str(cli_output)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == {
        "path": str(tmp_path / "cli.csv"),
        "rows": 480,
        "sha256": digest_one,
    }
    assert not (ROOT / "artifacts" / "robustness" / "prior-tools-h2h.json").exists()


def test_write_estimation_input_refuses_conflicts_and_unwritable_targets(tmp_path):
    rows = h2h.extract_committed_tables()
    existing = tmp_path / "existing.csv"
    existing.write_bytes(b"already here")
    with pytest.raises(FileExistsError):
        h2h.write_estimation_input(existing, rows)
    assert existing.read_bytes() == b"already here"
    with pytest.raises(FileNotFoundError):
        h2h.write_estimation_input(tmp_path / "missing-parent" / "input.csv", rows)
    assert not (tmp_path / "missing-parent").exists()

    proc = subprocess.run(
        [sys.executable, "scripts/prior_tools_h2h.py", "--write-estimation-input", str(existing)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 1
    assert "cannot write truth-limited estimation input" in proc.stderr
    assert existing.read_bytes() == b"already here"


def test_estimation_input_writer_rejects_nonphysical_table_index_sequence():
    rows = h2h.extract_committed_tables()
    bad = [rows[0], dict(rows[1], table_index=0)]
    with pytest.raises(ValueError, match="physical zero-based row sequence"):
        h2h.estimation_input_csv(bad)


def test_estimation_input_rejects_fields_requiring_csv_quoting():
    row = {
        "study": "toy,study",
        "run": "r0",
        "table_index": 0,
        "table": [0, 1, 2, 3, 4, 5, 6, 7],
    }
    with pytest.raises(ValueError, match="plain comma-free ASCII"):
        h2h.estimation_input_csv([row])
    row["study"] = "toy"
    row["run"] = "café"
    with pytest.raises(ValueError, match="ASCII"):
        h2h.estimation_input_csv([row])


def toy_rows():
    rows = []
    tools = {}
    for i, truth in enumerate((10, 20, 30, 40)):
        key = f"toy:r{i}"
        row = {
            "study": "toy",
            "run": f"r{i}",
            "planned": 5,
            "truth": truth,
            "ll_sa_hom": s6.interval_row(truth, truth - 1, truth + 1, truth),
        }
        rows.append(row)
        tools[key] = s6.interval_row(truth, truth - 3, truth + 3, truth)
    return rows, tools


def test_paired_differences_and_sign_test_on_toy_rows():
    rows, tools = toy_rows()
    diffs = h2h.paired_differences(rows, tools)
    assert diffs == [4.0, 4.0, 4.0, 4.0]
    sign = h2h.sign_summary(rows, tools)
    assert sign["ll_sa_hom_wins"] == 4
    assert sign["tool_wins"] == 0
    assert sign["ties"] == 0


def test_paired_bootstrap_is_deterministic_and_above_zero_on_toy_rows():
    rows, tools = toy_rows()
    one = h2h.paired_bootstrap(h2h.paired_differences(rows, tools), draws=100)
    two = h2h.paired_bootstrap(h2h.paired_differences(rows, tools), draws=100)
    assert one == two
    assert one["mean"] == 4.0
    assert one["ci95"] == [4.0, 4.0]
    assert one["reading"] == "ll_sa_hom lower interval score"


def test_exact_linear_quantile_is_the_numpy_linear_convention_on_finite_values():
    values = [1.0, 2.0, 4.0, 8.0]
    for q in (0.025, 0.25, 0.5, 0.975):
        assert h2h.extended_linear_quantile(values, q) == float(np.percentile(values, q * 100))
    assert h2h.extended_linear_quantile(values, 0.25) == 1.75
    assert h2h.extended_linear_quantile(values, 0.5) == 3.0
    assert h2h.extended_linear_quantile(values, 0.975) == 7.699999999999999


def test_exact_linear_quantile_pins_extended_real_endpoints():
    assert h2h.extended_linear_quantile([1.0, math.inf], 0.5) == math.inf
    assert h2h.extended_linear_quantile([-math.inf, 1.0], 0.5) == -math.inf
    assert math.isnan(h2h.extended_linear_quantile([-math.inf, math.inf], 0.5))
    assert h2h.extended_linear_quantile([math.inf, math.inf], 0.975) == math.inf


def test_infinite_tool_difference_is_not_capped():
    rows, tools = toy_rows()
    tools["toy:r0"] = h2h.unbounded_row(10, "synthetic tool error")
    diffs = h2h.paired_differences(rows, tools)
    assert diffs[0] == math.inf
    boot = h2h.paired_bootstrap(diffs, draws=20)
    assert boot["infinite_positive"] == 1
    assert boot["mean"] == "inf"


def test_paired_bootstrap_interval_is_pinned_on_a_finite_fixture():
    boot = h2h.paired_bootstrap([1.0, 2.0, 4.0, 8.0], draws=100, seed=3)
    assert boot["mean"] == 3.75
    assert boot["ci95"] == [1.3687500000000001, 6.262499999999999]
    assert boot["reading"] == "ll_sa_hom lower interval score"


def test_mixed_infinite_signs_fail_closed_as_undefined():
    boot = h2h.paired_bootstrap([math.inf, -math.inf], draws=20)
    assert boot["mean"] == "undefined"
    assert boot["ci95"] == ["undefined", "undefined"]
    assert boot["reading"] == "undefined"


def test_coverage_uses_planned_and_analysed_denominators_with_explicit_names():
    rows, tools = toy_rows()
    coverage = h2h.coverage_summary(rows, tools)
    assert coverage["planned"] == 5
    assert coverage["analysed"] == 4
    assert coverage["not_analysed"] == 1
    assert coverage["covered"] == 4
    assert coverage["itt_coverage"] == 0.8
    assert coverage["analysed_coverage"] == 1.0
    assert coverage["unbounded_share_analysed"] == 0.0


def test_every_tool_row_names_its_version_and_arguments_in_manifest():
    manifest = h2h.argument_manifest()
    assert manifest["versions"]["MultipleSystemsEstimation"] == "1.3.2"
    assert manifest["versions"]["Rcapture"] == "1.4-4"
    assert manifest["runtime_package_versions"]["Rcapture"] == "1.4.4"
    assert manifest["versions"]["jsonlite"] == "2.0.0"
    assert manifest["transitive_package_versions"]["RcppArmadillo"] == "15.6.2-1"
    assert manifest["snapshot_url"] == h2h.SNAPSHOT_URL
    assert "__linux__/noble/2026-10-23" in manifest["snapshot_url"]
    assert manifest["snapshot_indexes"]["source"]["sha256"] == (
        "71a9c8ad2c82a57db6fe04aa37557e2fe2dbce99a78f050c2c01c0581236f86e"
    )
    assert manifest["estimation_input"] == {
        "sha256": h2h.ESTIMATION_INPUT_SHA256,
        "bytes": h2h.ESTIMATION_INPUT_BYTES,
        "rows": h2h.ESTIMATION_INPUT_ROWS,
    }
    assert manifest["apt_debs"] == h2h.APT_DEBS
    assert manifest["ubuntu_snapshot"] == "20261023T000000Z"
    assert set(manifest["environment_variables"]) == {
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "BLIS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "RCPP_PARALLEL_NUM_THREADS",
    }
    assert manifest["runtime_isolation"]["timeout"] == {
        "mechanism": "in-container /usr/bin/timeout",
        "kill_after": "30s",
    }
    assert manifest["tool_arguments"]["mse"]["call_arguments"]["iseed"] == 1234
    assert "seed_base" not in manifest["tool_arguments"]["lcmcr"]
    assert manifest["tool_arguments"]["lcmcr"]["constructor_arguments"]["seed"] == "derived per row"
    assert manifest["tool_arguments"]["dga"]["call_arguments"]["Nmissing"].startswith(
        "integers 1 through FMAX"
    )
    assert manifest["tool_arguments"]["rcapture"]["selection_arguments"]["maxorder"] == 2
    assert manifest["input_validation"]["bit_order_controls"][0] == {
        "table_index": 1,
        "history": [1, 0, 0],
        "dga_cell": "x100",
    }
    assert manifest["runner_static_requirements"] == {
        "no_network_access": True,
        "no_repository_paths": True,
        "no_truth_score_or_estimator_join": True,
        "no_retry_loop": True,
        "abort_before_study_rows_on_control_failure": True,
    }
    assert manifest["runtime_isolation"]["network"] == "none"
    assert manifest["runtime_isolation"]["attempts"] == 1
    assert manifest["paired_bootstrap"] == {
        "seed": 20261209,
        "draws": 10000,
        "resampling_unit": "run",
        "quantile": "exact linear percentile interpolation",
        "interpretation": h2h.NOMINAL_INFERENCE_NOTE,
    }


def test_estimation_input_digest_is_frozen_preparation_provenance():
    rows = h2h.extract_committed_tables()
    assert h2h.estimation_input_metadata(rows) == {
        "sha256": "d492061c0cb1c83092317713fc847cf2e632a65d124d170ed09914b33ba8ce79",
        "bytes": 20901,
        "rows": 480,
    }


def test_runner_package_evidence_distinguishes_upstream_and_runtime_spellings():
    evidence = h2h.runner_package_evidence()
    assert len(evidence["upstream_version"]) == 19
    assert evidence["upstream_version"]["Rcapture"] == "1.4-4"
    assert evidence["runtime_version"]["Rcapture"] == "1.4.4"
    assert evidence["upstream_version"]["MCMCpack"] == "1.7-1"
    assert evidence["runtime_version"]["MCMCpack"] == "1.7.1"
    assert evidence["runtime_version"]["RcppArmadillo"] == "15.6.2.1"


def test_derived_seed_is_exact_deterministic_row_local_material():
    rows = h2h.extract_committed_tables()
    row = rows[0]
    assert h2h.derived_seed("lcmcr", row) == h2h.derived_seed("lcmcr", row)
    assert 0 <= h2h.derived_seed("lcmcr", row) < 2**31
    assert h2h.derived_seed("lcmcr", row) != h2h.derived_seed("mse", row)
    changed = dict(row, table_index=row["table_index"] + 1)
    assert h2h.derived_seed("lcmcr", row) != h2h.derived_seed("lcmcr", changed)


def test_command_manifest_is_the_frozen_two_stage_shape_and_never_executes():
    image_id = "sha256:" + "2" * 64
    manifest = h2h.command_manifest(image_id, 21600)
    assert manifest["build"]["input_mounted"] is False
    assert manifest["build"]["argv"][:3] == [
        "flock",
        h2h.EXECUTION_LOCK_PATH,
        h2h.CONTAINER_ENGINE,
    ]
    measurement = manifest["measurement"]
    assert measurement["attempts"] == 1
    assert measurement["timeout_seconds"] == 21600
    assert measurement["stdout_path"].endswith("/stdout.txt")
    argv = measurement["argv"]
    assert argv[:3] == ["flock", h2h.EXECUTION_LOCK_PATH, h2h.CONTAINER_ENGINE]
    assert "--network=none" in argv
    assert "--read-only" in argv
    assert "--cap-drop=ALL" in argv
    assert "--security-opt=no-new-privileges" in argv
    assert argv[-7:] == [
        "/usr/bin/timeout",
        "--kill-after=30s",
        "21600",
        "Rscript",
        "/opt/prior-tools/runner.R",
        "/input/estimation.csv",
        "/output",
    ]
    assert image_id in argv
    with pytest.raises(ValueError, match="image_id"):
        h2h.command_manifest("not-an-image", 1)


def test_dockerfile_access_is_text_only_and_matches_the_committed_runtime_recipe():
    text = h2h.dockerfile()
    committed = (ROOT / "containers" / "prior-tools" / "Dockerfile").read_text()
    assert text == committed
    assert h2h.BASE_IMAGE in text
    assert h2h.BASE_IMAGE_DIGEST in text
    assert "MultipleSystemsEstimation" in text
    assert "jsonlite" in text
    assert "snapshot.ubuntu.com/ubuntu/20261023T000000Z" in text
    for package, evidence in h2h.APT_DEBS.items():
        assert evidence["url"] in text
        assert evidence["sha256"] in text
        assert package in text
    assert "__linux__/noble/2026-10-23" in text
    assert "apt update --snapshot" not in text
    assert "apt-get update" not in text
    assert "tools::sha256sum" not in text
    with pytest.raises(ValueError, match="byte-pinned"):
        h2h.dockerfile(snapshot_url="https://example.invalid")


def test_existence_recomputation_lacuna_side_on_committed_tables():
    rows = h2h.extract_committed_tables()[:3]
    recomputed = []
    models = s6.loglinear.model_space(3)
    assert models
    for row in rows:
        recomputed.append(
            [existence.mle_exists(np.asarray(row["table"]), model) for model in models]
        )
        assert h2h.table_existence(row["table"]) == {
            h2h.model_name(model): existence.mle_exists(np.asarray(row["table"]), model)
            for model in models
        }
    assert len(recomputed) == 3
    assert all(len(r) == len(models) for r in recomputed)
    assert all(type(v) is bool for r in recomputed for v in r)


def synthetic_environment():
    return {
        "platform": h2h.PLATFORM,
        "r_version": "4.4.2",
        "base_image": {
            "reference": h2h.BASE_IMAGE_REFERENCE,
            "digest": h2h.BASE_IMAGE_DIGEST,
        },
        "image_digest": "sha256:" + "2" * 64,
        "snapshot": {
            "url": h2h.SNAPSHOT_URL,
            "indexes": copy.deepcopy(h2h.SNAPSHOT_INDEXES),
        },
        "package_installation_mode": h2h.PACKAGE_INSTALLATION_MODE,
        "package_lock_sha256": "3" * 64,
        "apt_lock_sha256": "4" * 64,
        "apt_package_versions": dict(h2h.APT_PACKAGE_VERSIONS),
        "base_adjacent_package_versions": dict(h2h.BASE_ADJACENT_SNAPSHOT_VERSIONS),
        "gsl": {"version": "2.7.1", "linked": True},
        "environment_variables": dict(h2h.FROZEN_ENVIRONMENT_VARIABLES),
    }


def synthetic_build():
    return {
        "dockerfile_sha256": "5" * 64,
        "runner_sha256": "6" * 64,
        "context_sha256": "7" * 64,
        "command_sha256": "8" * 64,
        "image_id": "sha256:" + "2" * 64,
        "input_mounted": False,
        "argv": h2h.command_manifest("sha256:" + "2" * 64, 1)["build"]["argv"],
        "lock_path": h2h.EXECUTION_LOCK_PATH,
    }


def synthetic_command():
    return {
        "manifest_sha256": "9" * 64,
        "argv": h2h.command_manifest("sha256:" + "2" * 64, 21600)["measurement"]["argv"],
        "input_path": "/input/estimation.csv",
        "output_path": "/output",
        "network": "none",
        "read_only": True,
        "cap_drop_all": True,
        "no_new_privileges": True,
        "cpus": 2,
        "memory": "4g",
        "attempts": 1,
        "exit_status": 0,
        "stdout_path": f"{h2h.MEASUREMENT_RUN_DIR}/stdout.txt",
        "stderr_path": f"{h2h.MEASUREMENT_RUN_DIR}/stderr.txt",
        "exit_status_path": f"{h2h.MEASUREMENT_RUN_DIR}/exit-status.txt",
        "image_id": "sha256:" + "2" * 64,
        "timeout_seconds": 21600,
        "tmpfs": "/tmp:rw,noexec,nosuid,size=128m",
        "input_mount": {
            "src": h2h.EXECUTION_INPUT_HOST_PATH,
            "dst": "/input/estimation.csv",
            "readonly": True,
        },
        "output_mount": {
            "src": h2h.EXECUTION_OUTPUT_HOST_PATH,
            "dst": "/output",
            "readonly": False,
            "empty_before_run": True,
        },
        "lock_path": h2h.EXECUTION_LOCK_PATH,
    }


def digest_object(char, byte_count, path):
    return {"sha256": char * 64, "bytes": byte_count, "path": path}


def synthetic_existence_detail():
    return {model: {"error": [], "warnings": []} for model in h2h.model_labels()}


@pytest.fixture(scope="module")
def valid_synthetic_artifact():
    """An in-memory synthetic fixture; it is never written as the real artifact."""
    tables = []
    for row in h2h.extract_committed_tables():
        tools = {}
        for j, tool in enumerate(h2h.TOOLS):
            truth = int(row["truth"])
            width = 2 + j
            tools[tool] = s6.interval_row(truth, truth - width, truth + width, truth)
            tools[tool]["detail"] = {"raw_status": "ok"}
            if tool == "dga":
                tools[tool]["detail"].update({"cap_posterior_mass": 0.0, "cap_quantile": False})
        table_row = dict(row)
        table_row["tools"] = tools
        table_row["existence"] = {
            "mse": {
                model: 0 if exists else 1
                for model, exists in h2h.table_existence(row["table"]).items()
            },
            "detail": synthetic_existence_detail(),
            "semantics": h2h.EXISTENCE_SEMANTICS,
        }
        tables.append(table_row)
    rows = h2h.extract_committed_tables()
    return {
        "post_hoc": True,
        "inference_status": h2h.INFERENCE_LABEL,
        "commit": "1" * 40,
        "environment": synthetic_environment(),
        "build": synthetic_build(),
        "command": synthetic_command(),
        "package_versions": dict(h2h.VERSIONS),
        "runtime_package_versions": dict(h2h.RUNTIME_PACKAGE_VERSIONS),
        "transitive_package_versions": dict(h2h.TRANSITIVE_PACKAGE_VERSIONS),
        "tool_arguments": copy.deepcopy(h2h.TOOL_ARGUMENTS),
        "input_sha256": h2h.input_hashes(),
        "estimation_input": h2h.estimation_input_metadata(rows),
        "raw_output": digest_object("a", 12345, f"{h2h.EXECUTION_OUTPUT_HOST_PATH}/raw.json"),
        "stdout": digest_object("b", 100, f"{h2h.MEASUREMENT_RUN_DIR}/stdout.txt"),
        "stderr": digest_object("c", 0, f"{h2h.MEASUREMENT_RUN_DIR}/stderr.txt"),
        "tables": tables,
        "readings": h2h.expected_readings(tables),
        "existence_agreement": h2h.existence_agreement_rows(tables),
    }


def test_artifact_schema_rejects_placeholder_or_incomplete_data():
    errors = h2h.validate_artifact_schema({"post_hoc": True, "tables": []})
    assert "missing artifact.commit" in errors
    assert "missing artifact.environment" in errors
    assert "missing artifact.command" in errors
    assert "missing artifact.estimation_input" in errors
    assert "artifact.tables must be a nonempty list" in errors


def test_schema_rejects_type_and_cross_field_errors(valid_synthetic_artifact):
    bad = copy.deepcopy(valid_synthetic_artifact)
    bad["tables"][0]["table"][0] = 1
    bad["tables"][0]["tools"]["mse"]["covers"] = False
    bad["tables"][0]["existence"]["mse"]["[1,2,3]"] = "yes"
    bad["readings"]["mse"]["sign_summary"]["nominal_sign_p_dependence_ignoring"] = 2.0
    errors = h2h.validate_artifact_schema(bad)
    assert any("table[0] must be zero" in e for e in errors)
    assert any("covers contradicts" in e for e in errors)
    assert any("existence.mse.[1,2,3] must be an integer in 0..3" in e for e in errors)
    assert any("nominal_sign_p_dependence_ignoring must be in [0, 1]" in e for e in errors)


def test_mse_status_two_is_existence_positive_and_the_rank_bit_is_retained(
    valid_synthetic_artifact,
):
    row = copy.deepcopy(valid_synthetic_artifact["tables"][0])
    model = h2h.model_labels()[0]
    row["existence"]["mse"][model] = 2
    first = h2h.existence_agreement_rows([row])[0]
    assert first["mse_status"] == 2
    assert first["mse_exists"] is True


def test_verify_accepts_a_completely_recomputable_synthetic_artifact(valid_synthetic_artifact):
    assert h2h.verify_artifact(valid_synthetic_artifact) == []


def test_verify_recomputes_and_rejects_a_changed_summary(valid_synthetic_artifact):
    bad = copy.deepcopy(valid_synthetic_artifact)
    bad["readings"]["mse"]["sign_summary"]["ll_sa_hom_wins"] -= 1
    bad["readings"]["mse"]["sign_summary"]["ties"] += 1
    errors = h2h.verify_artifact(bad)
    assert any("artifact.readings.mse.sign_summary.ll_sa_hom_wins" in e for e in errors)


def test_verify_recomputes_existence_agreement(valid_synthetic_artifact):
    bad = copy.deepcopy(valid_synthetic_artifact)
    first = bad["existence_agreement"][0]
    first["lacuna_exists"] = not first["lacuna_exists"]
    first["agree"] = first["lacuna_exists"] == first["mse_exists"]
    errors = h2h.verify_artifact(bad)
    assert any("artifact.existence_agreement[0].lacuna_exists" in e for e in errors)


def test_check_verifies_a_synthetic_file_without_touching_the_real_artifact(
    tmp_path, monkeypatch, valid_synthetic_artifact
):
    fixture = tmp_path / "synthetic-prior-tools-h2h.json"
    fixture.write_text(json.dumps(valid_synthetic_artifact))
    monkeypatch.setattr(h2h, "ARTIFACT", fixture)
    assert h2h.check_artifact() == 0
    assert not (ROOT / "artifacts" / "robustness" / "prior-tools-h2h.json").exists()


def test_check_refuses_when_real_artifact_is_absent():
    proc = subprocess.run(
        [sys.executable, "scripts/prior_tools_h2h.py", "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "no authorized external R run" in proc.stderr
    assert not (ROOT / "artifacts" / "robustness" / "prior-tools-h2h.json").exists()


def raw_runner_row(committed_row, tool_mutations=None):
    truth = int(committed_row["truth"])
    tools = {}
    for tool in h2h.TOOLS:
        detail = {"warnings": []}
        if tool == "dga":
            detail.update({"cap_posterior_mass": 0.0, "cap_quantile": False})
        tools[tool] = {
            "status": "ok",
            "point": truth,
            "lo": truth - 1,
            "hi": truth + 1,
            "detail": detail,
        }
    for tool, mutation in (tool_mutations or {}).items():
        tools[tool] = mutation
    return {
        "study": committed_row["study"],
        "run": committed_row["run"],
        "table_index": committed_row["table_index"],
        "observed_count": sum(committed_row["table"]),
        "tools": tools,
        "existence": {
            "mse": {
                model: 0 if exists else 1
                for model, exists in h2h.table_existence(committed_row["table"]).items()
            },
            "detail": synthetic_existence_detail(),
            "semantics": h2h.EXISTENCE_SEMANTICS,
        },
    }


def synthetic_runner_environment():
    packages = h2h.runner_package_evidence()
    return {
        "r_version": "R version 4.4.2 (2024-10-31)",
        "platform": "x86_64-pc-linux-gnu",
        "os_type": "unix",
        "packages": {
            "upstream_version": dict(packages["upstream_version"]),
            "runtime_version": dict(packages["runtime_version"]),
            "actual_runtime_version": dict(packages["runtime_version"]),
        },
        "gsl": {
            "dpkg_query": [
                f"libgsl-dev\t{h2h.APT_PACKAGE_VERSIONS['libgsl-dev']}",
                f"libgsl27\t{h2h.APT_PACKAGE_VERSIONS['libgsl27']}",
                f"libgslcblas0\t{h2h.APT_PACKAGE_VERSIONS['libgslcblas0']}",
            ],
            "parsed_versions": dict(h2h.APT_PACKAGE_VERSIONS),
            "lcmcr_shared_object": "/usr/local/lib/R/site-library/LCMCR/libs/LCMCR.so",
            "ldd_lcmcr": [
                "\tlibgsl.so.27 => /lib/x86_64-linux-gnu/libgsl.so.27",
                "\tlibgslcblas.so.0 => /lib/x86_64-linux-gnu/libgslcblas.so.0",
            ],
        },
        "numerical_thread_environment": dict(h2h.FROZEN_ENVIRONMENT_VARIABLES),
        "sha256sum": {
            "path": "/usr/bin/sha256sum",
            "version": "sha256sum (GNU coreutils) 9.4",
            "input_bytes_mechanism": h2h.SHA256_INPUT_MECHANISM,
        },
    }


def raw_runner_payload(raw_rows):
    return {
        "schema": "lacuna-prior-tools-raw-v1",
        "input": {
            "path": "/input/estimation.csv",
            "sha256": h2h.ESTIMATION_INPUT_SHA256,
            "bytes": h2h.ESTIMATION_INPUT_BYTES,
            "rows": h2h.ESTIMATION_INPUT_ROWS,
        },
        "environment": synthetic_runner_environment(),
        "controls": {
            "input_digest": True,
            "pinned_base_sha256sum": True,
            "input_rows": True,
            "structural_zero": True,
            "bit_order": True,
            "package_versions": True,
            "gsl_linkage": True,
            "api_shape_smoke": True,
        },
        "rows": raw_rows,
    }


def test_assembler_converts_finite_rows_and_retains_warnings_without_repair():
    committed = h2h.extract_committed_tables()[:1]
    raw = raw_runner_row(committed[0])
    raw["tools"]["mse"]["detail"]["warnings"] = "not a list warning"
    raw["tools"]["mse"]["lo"] = committed[0]["truth"] - 1.0004
    raw["tools"]["mse"]["hi"] = committed[0]["truth"] + 1.0004
    tables = h2h.assemble_tables([raw], committed)
    assert len(tables) == 1
    assert tables[0]["tools"]["mse"]["bounded"] is True
    assert tables[0]["tools"]["mse"]["detail"]["raw_status"] == "ok"
    assert tables[0]["tools"]["mse"]["detail"]["warnings"] == ["not a list warning"]
    assert tables[0]["tools"]["mse"]["lo"] == committed[0]["truth"] - 1.0004
    assert tables[0]["tools"]["mse"]["hi"] == committed[0]["truth"] + 1.0004
    assert tables[0]["truth"] == committed[0]["truth"]


def test_assembler_turns_tool_error_and_nonfinite_output_into_unbounded_rows():
    committed = h2h.extract_committed_tables()[:1]
    raw = raw_runner_row(
        committed[0],
        {
            "mse": {
                "status": "error",
                "point": None,
                "lo": None,
                "hi": None,
                "detail": {"tool_error": "synthetic optimizer failure", "warnings": []},
            },
            "lcmcr": {
                "status": "ok",
                "point": 10,
                "lo": 1,
                "hi": float("inf"),
                "detail": {"warnings": []},
            },
            "rcapture": {"status": "ok", "point": 10, "lo": 9, "hi": 8, "detail": {"warnings": []}},
        },
    )
    tables = h2h.assemble_tables([raw], committed)
    mse = tables[0]["tools"]["mse"]
    lcmcr = tables[0]["tools"]["lcmcr"]
    rcapture = tables[0]["tools"]["rcapture"]
    assert mse["bounded"] is False and mse["hi"] == "inf"
    assert mse["detail"]["error_category"] == "tool_error"
    assert mse["detail"]["tool_error"] == "synthetic optimizer failure"
    assert mse["detail"]["tool_detail"]["tool_error"] == "synthetic optimizer failure"
    assert lcmcr["bounded"] is False
    assert lcmcr["detail"]["error_category"] == "nonfinite_numeric_output"
    assert rcapture["bounded"] is False
    assert rcapture["detail"]["error_category"] == "malformed_numeric_output"

    malformed_detail = raw_runner_row(committed[0])
    malformed_detail["tools"]["mse"]["detail"] = "not an object"
    malformed_tables = h2h.assemble_tables([malformed_detail], committed)
    malformed_mse = malformed_tables[0]["tools"]["mse"]
    assert malformed_mse["bounded"] is False
    assert malformed_mse["detail"]["error_category"] == "malformed_numeric_output"
    assert malformed_mse["detail"]["raw_detail_type"] == "str"


def test_assembler_missing_tool_is_unbounded_but_substitution_or_omission_fails_closed():
    committed = h2h.extract_committed_tables()[:1]
    raw = raw_runner_row(committed[0])
    del raw["tools"]["lcmcr"]
    tables = h2h.assemble_tables([raw], committed)
    assert tables[0]["tools"]["lcmcr"]["detail"]["error_category"] == "raw_tool_missing"
    assert tables[0]["tools"]["lcmcr"]["bounded"] is False

    substituted = raw_runner_row(committed[0])
    substituted["tools"]["substitute"] = substituted["tools"].pop("dga")
    with pytest.raises(h2h.AssemblyError, match="substitutes or adds tools"):
        h2h.assemble_tables([substituted], committed)
    with pytest.raises(h2h.AssemblyError, match="omitted committed row"):
        h2h.assemble_tables([], committed)
    wrong_index = raw_runner_row(committed[0])
    wrong_index["table_index"] += 1
    with pytest.raises(h2h.AssemblyError, match="missing or wrong table_index"):
        h2h.assemble_tables([wrong_index], committed)
    extra = raw_runner_row(committed[0])
    extra["run"] = "not-a-committed-run"
    with pytest.raises(h2h.AssemblyError, match="adds or substitutes table rows"):
        h2h.assemble_tables([extra], committed)
    duplicate = raw_runner_row(committed[0])
    with pytest.raises(h2h.AssemblyError, match="duplicate raw output row"):
        h2h.assemble_tables([duplicate, duplicate], committed)
    malformed_existence = raw_runner_row(committed[0])
    malformed_existence["existence"]["mse"][h2h.model_labels()[0]] = 9
    with pytest.raises(h2h.AssemblyError, match="malformed existence status"):
        h2h.assemble_tables([malformed_existence], committed)


def test_schema_rejects_wrong_input_environment_and_package_provenance(valid_synthetic_artifact):
    bad = copy.deepcopy(valid_synthetic_artifact)
    bad["estimation_input"]["sha256"] = "0" * 64
    bad["environment"]["base_image"]["digest"] = "sha256:" + "0" * 64
    bad["environment"]["snapshot"]["indexes"]["binary"]["sha256"] = "0" * 64
    bad["environment"]["environment_variables"]["OMP_NUM_THREADS"] = "4"
    bad["runtime_package_versions"]["Rcapture"] = "1.4-4"
    bad["transitive_package_versions"]["Rcpp"] = "0.0.0"
    bad["raw_output"]["sha256"] = "not-a-hash"
    errors = h2h.validate_artifact_schema(bad)
    assert any("estimation_input.sha256" in e for e in errors)
    assert any("base_image.digest" in e for e in errors)
    assert any("indexes.binary.sha256" in e for e in errors)
    assert any("environment_variables" in e for e in errors)
    assert any("runtime_package_versions" in e for e in errors)
    assert any("transitive_package_versions" in e for e in errors)
    assert any("raw_output.sha256" in e for e in errors)


def test_schema_rejects_tool_omission_substitution_and_missing_failure_detail(
    valid_synthetic_artifact,
):
    omitted = copy.deepcopy(valid_synthetic_artifact)
    del omitted["tables"][0]["tools"]["dga"]
    errors = h2h.validate_artifact_schema(omitted)
    assert any("missing artifact.tables[0].tools.dga" in e for e in errors)

    substituted = copy.deepcopy(valid_synthetic_artifact)
    substituted["tables"][0]["tools"]["substitute"] = substituted["tables"][0]["tools"].pop("dga")
    errors = h2h.validate_artifact_schema(substituted)
    assert any("unexpected artifact.tables[0].tools.substitute" in e for e in errors)
    assert any("missing artifact.tables[0].tools.dga" in e for e in errors)

    missing_table = copy.deepcopy(valid_synthetic_artifact)
    missing_table["tables"].pop()
    errors = h2h.validate_artifact_schema(missing_table)
    assert any("omission or extra-table substitution" in e for e in errors)

    finite_bad = copy.deepcopy(valid_synthetic_artifact)
    finite_bad["tables"][0]["tools"]["mse"]["detail"] = {}
    errors = h2h.validate_artifact_schema(finite_bad)
    assert any("detail.raw_status" in e for e in errors)

    unbounded_bad = copy.deepcopy(valid_synthetic_artifact)
    unbounded_bad["tables"][0]["tools"]["mse"] = h2h.unbounded_row(
        int(unbounded_bad["tables"][0]["truth"]), "synthetic"
    )
    del unbounded_bad["tables"][0]["tools"]["mse"]["detail"]["error_category"]
    errors = h2h.validate_artifact_schema(unbounded_bad)
    assert any("detail.error_category" in e for e in errors)


def test_file_digest_object_captures_sha256_bytes_and_recorded_path(tmp_path):
    evidence = tmp_path / "evidence.bin"
    evidence.write_bytes(b"abc")
    assert h2h.file_digest_object(evidence, "/sealed/evidence.bin") == {
        "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "bytes": 3,
        "path": "/sealed/evidence.bin",
    }


def test_assemble_artifact_joins_raw_output_and_metadata_without_writing(monkeypatch, tmp_path):
    committed = {
        "study": "study5",
        "run": "toy-run",
        "table_index": 0,
        "planned": 1,
        "table": [0, 1, 1, 1, 1, 1, 1, 1],
        "truth": 7,
        "ll_sa_hom": s6.interval_row(7, 6, 8, 7),
        "union_count": 7,
    }
    monkeypatch.setattr(h2h, "extract_committed_tables", lambda root=h2h.ROOT: [committed])
    monkeypatch.setattr(
        h2h,
        "input_hashes",
        lambda root=h2h.ROOT: {"study5": "1" * 64, "study6s": "2" * 64, "study7s": "3" * 64},
    )
    raw = raw_runner_payload([raw_runner_row(committed)])
    metadata = {
        "commit": "1" * 40,
        "environment": synthetic_environment(),
        "build": synthetic_build(),
        "command": synthetic_command(),
        "raw_output": digest_object("a", 10, "/sealed/raw.json"),
        "stdout": digest_object("b", 1, "/sealed/stdout.txt"),
        "stderr": digest_object("c", 0, "/sealed/stderr.txt"),
    }
    artifact = h2h.assemble_artifact(raw, metadata)
    assert artifact["post_hoc"] is True
    assert artifact["inference_status"] == h2h.INFERENCE_LABEL
    assert artifact["raw_output"]["sha256"] == "a" * 64
    assert artifact["stdout"]["bytes"] == 1
    assert artifact["stderr"]["bytes"] == 0
    assert artifact["environment"]["base_image"]["digest"] == h2h.BASE_IMAGE_DIGEST
    assert artifact["transitive_package_versions"] == h2h.TRANSITIVE_PACKAGE_VERSIONS
    assert len(artifact["tables"]) == 1
    assert artifact["tables"][0]["tools"]["dga"]["detail"]["cap_posterior_mass"] == 0.0
    assert not (tmp_path / "prior-tools-h2h.json").exists()
    assert not (ROOT / "artifacts" / "robustness" / "prior-tools-h2h.json").exists()


def test_schema_rejects_inconsistent_command_image_and_evidence_paths(valid_synthetic_artifact):
    bad = copy.deepcopy(valid_synthetic_artifact)
    bad["command"]["image_id"] = "sha256:" + "f" * 64
    bad["stdout"]["path"] = "/wrong/stdout.txt"
    bad["raw_output"]["path"] = "/wrong/raw.json"
    bad["command"]["stderr_path"] = "/wrong/stderr.txt"
    bad["command"]["exit_status_path"] = "/wrong/exit-status.txt"
    errors = h2h.validate_artifact_schema(bad)
    assert any("build.image_id must equal artifact.command.image_id" in e for e in errors)
    assert any("stdout.path must equal artifact.command.stdout_path" in e for e in errors)
    assert any("raw_output.path must be inside the frozen output mount" in e for e in errors)
    assert any("command.stderr_path must be the frozen path" in e for e in errors)
    assert any("command.exit_status_path must be the frozen path" in e for e in errors)


def test_cross_contract_exact_runner_shaped_payload_assembles_without_schema_rejection():
    committed = h2h.extract_committed_tables()[:1]
    payload = raw_runner_payload([raw_runner_row(committed[0])])
    rows = h2h.validate_raw_runner_payload(payload)
    tables = h2h.assemble_tables(rows, committed)
    assert len(tables) == 1
    assert set(payload) == {"schema", "input", "environment", "controls", "rows"}
    assert set(payload["environment"]) == {
        "r_version",
        "platform",
        "os_type",
        "packages",
        "gsl",
        "numerical_thread_environment",
        "sha256sum",
    }
    for tool in h2h.TOOLS:
        assert tables[0]["tools"][tool]["bounded"] is True
        assert tables[0]["tools"][tool]["detail"]["raw_status"] == "ok"
    assert tables[0]["existence"]["semantics"] == h2h.EXISTENCE_SEMANTICS
    assert set(tables[0]["existence"]["detail"]) == set(h2h.model_labels())


def test_cross_contract_wrong_input_environment_or_control_evidence_rejects_before_scoring():
    committed = h2h.extract_committed_tables()[:1]
    good = raw_runner_payload([raw_runner_row(committed[0])])

    wrong_input = copy.deepcopy(good)
    wrong_input["input"]["sha256"] = "0" * 64
    with pytest.raises(h2h.AssemblyError, match="input evidence has wrong sha256"):
        h2h.validate_raw_runner_payload(wrong_input)
    wrong_input = copy.deepcopy(good)
    wrong_input["input"]["bytes"] += 1
    with pytest.raises(h2h.AssemblyError, match="input evidence has wrong bytes"):
        h2h.validate_raw_runner_payload(wrong_input)
    wrong_input = copy.deepcopy(good)
    wrong_input["input"]["rows"] += 1
    with pytest.raises(h2h.AssemblyError, match="input evidence has wrong rows"):
        h2h.validate_raw_runner_payload(wrong_input)

    wrong_package = copy.deepcopy(good)
    wrong_package["environment"]["packages"]["actual_runtime_version"]["dga"] = "2.0.1"
    with pytest.raises(h2h.AssemblyError, match="actual package versions contradict"):
        h2h.validate_raw_runner_payload(wrong_package)
    wrong_gsl = copy.deepcopy(good)
    wrong_gsl["environment"]["gsl"]["parsed_versions"]["libgsl27"] = "2.7"
    with pytest.raises(h2h.AssemblyError, match="GSL package versions"):
        h2h.validate_raw_runner_payload(wrong_gsl)
    wrong_threads = copy.deepcopy(good)
    wrong_threads["environment"]["numerical_thread_environment"]["OMP_NUM_THREADS"] = "2"
    with pytest.raises(h2h.AssemblyError, match="numerical-thread environment"):
        h2h.validate_raw_runner_payload(wrong_threads)
    wrong_hash = copy.deepcopy(good)
    wrong_hash["environment"]["sha256sum"]["path"] = "/usr/local/bin/sha256sum"
    with pytest.raises(h2h.AssemblyError, match="wrong executable path"):
        h2h.validate_raw_runner_payload(wrong_hash)

    false_control = copy.deepcopy(good)
    false_control["controls"]["bit_order"] = False
    with pytest.raises(h2h.AssemblyError, match="absent or false"):
        h2h.validate_raw_runner_payload(false_control)
    omitted_control = copy.deepcopy(good)
    del omitted_control["controls"]["api_shape_smoke"]
    with pytest.raises(h2h.AssemblyError, match="wrong object keys"):
        h2h.validate_raw_runner_payload(omitted_control)


def test_cross_contract_metadata_contradicting_runner_environment_rejects():
    committed = h2h.extract_committed_tables()[:1]
    payload = raw_runner_payload([raw_runner_row(committed[0])])
    h2h.validate_raw_runner_payload(payload)
    metadata = {"environment": synthetic_environment()}
    h2h.validate_runner_metadata_agreement(payload, metadata)
    contradictory = copy.deepcopy(metadata)
    contradictory["environment"]["environment_variables"]["OPENBLAS_NUM_THREADS"] = "4"
    with pytest.raises(h2h.AssemblyError, match="thread environment contradicts"):
        h2h.validate_runner_metadata_agreement(payload, contradictory)
    contradictory = copy.deepcopy(metadata)
    contradictory["environment"]["apt_package_versions"]["libgsl-dev"] = "2.7"
    with pytest.raises(h2h.AssemblyError, match="GSL package versions contradict"):
        h2h.validate_runner_metadata_agreement(payload, contradictory)


def test_cross_contract_row_shape_observed_count_existence_and_dga_diagnostics_fail_closed():
    committed = h2h.extract_committed_tables()[:1]
    good = raw_runner_row(committed[0])
    wrong_count = copy.deepcopy(good)
    wrong_count["observed_count"] += 1
    with pytest.raises(h2h.AssemblyError, match="wrong observed_count"):
        h2h.assemble_tables([wrong_count], committed)

    extra_key = copy.deepcopy(good)
    extra_key["runner_note"] = "substitution surface"
    with pytest.raises(h2h.AssemblyError, match="wrong object keys"):
        h2h.assemble_tables([extra_key], committed)

    bad_existence = copy.deepcopy(good)
    bad_existence["existence"]["semantics"] = "an incompatible mapping"
    with pytest.raises(h2h.AssemblyError, match="existence semantics"):
        h2h.assemble_tables([bad_existence], committed)

    cap_detail = {"cap_posterior_mass": 0.25, "cap_quantile": True}
    capped = copy.deepcopy(good)
    capped["tools"]["dga"]["detail"] = cap_detail
    tables = h2h.assemble_tables([capped], committed)
    dga = tables[0]["tools"]["dga"]
    assert dga["bounded"] is True
    assert dga["detail"]["cap_posterior_mass"] == 0.25
    assert dga["detail"]["cap_quantile"] is True

    missing_cap = copy.deepcopy(good)
    missing_cap["tools"]["dga"]["detail"] = {}
    tables = h2h.assemble_tables([missing_cap], committed)
    assert tables[0]["tools"]["dga"]["bounded"] is False
    assert tables[0]["tools"]["dga"]["detail"]["error_category"] == "malformed_numeric_output"

    malformed_tool = copy.deepcopy(good)
    malformed_tool["tools"]["mse"]["unexpected"] = True
    tables = h2h.assemble_tables([malformed_tool], committed)
    assert tables[0]["tools"]["mse"]["bounded"] is False
    assert tables[0]["tools"]["mse"]["detail"]["error_category"] == "malformed_numeric_output"
