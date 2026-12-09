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
    assert set(hashes) == {"study5", "study6s", "study7s"}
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
    assert one["reading"] == "ll_sa_hom better"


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
    assert boot["reading"] == "ll_sa_hom better"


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
    assert manifest["tool_arguments"]["mse"]["iseed"] == 1234
    assert manifest["paired_bootstrap"] == {
        "seed": 20261209,
        "draws": 10000,
        "resampling_unit": "run",
        "quantile": "exact linear percentile interpolation",
    }
    assert manifest["snapshot_url"] is None


def test_dockerfile_generation_is_text_only_and_pins_versions():
    text = h2h.dockerfile(
        "https://packagemanager.posit.co/cran/__linux__/jammy/2026-10-22",
        "rocker/r-ver:4.4.2@sha256:" + "0" * 64,
    )
    assert "MultipleSystemsEstimation" in text
    assert "libgsl-dev" in text
    assert "2026-10-22" in text
    assert "packageVersion" in text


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
        table_row = dict(row)
        table_row["tools"] = tools
        table_row["existence"] = {
            "mse": {
                model: 0 if exists else 1
                for model, exists in h2h.table_existence(row["table"]).items()
            }
        }
        tables.append(table_row)
    return {
        "post_hoc": True,
        "commit": "1" * 40,
        "image_digest": "sha256:" + "0" * 64,
        "package_versions": dict(h2h.VERSIONS),
        "tool_arguments": copy.deepcopy(h2h.TOOL_ARGUMENTS),
        "input_sha256": h2h.input_hashes(),
        "tables": tables,
        "readings": h2h.expected_readings(tables),
        "existence_agreement": h2h.existence_agreement_rows(tables),
    }


def test_artifact_schema_rejects_placeholder_or_incomplete_data():
    errors = h2h.validate_artifact_schema({"post_hoc": True, "tables": []})
    assert "missing artifact.commit" in errors
    assert "missing artifact.image_digest" in errors
    assert "artifact.tables must be a nonempty list" in errors


def test_schema_rejects_type_and_cross_field_errors(valid_synthetic_artifact):
    bad = copy.deepcopy(valid_synthetic_artifact)
    bad["tables"][0]["table"][0] = 1
    bad["tables"][0]["tools"]["mse"]["covers"] = False
    bad["tables"][0]["existence"]["mse"]["[1,2,3]"] = "yes"
    bad["readings"]["mse"]["sign_summary"]["sign_p"] = 2.0
    errors = h2h.validate_artifact_schema(bad)
    assert any("table[0] must be zero" in e for e in errors)
    assert any("covers contradicts" in e for e in errors)
    assert any("existence.mse.[1,2,3] must be an integer in 0..3" in e for e in errors)
    assert any("sign_p must be in [0, 1]" in e for e in errors)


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
