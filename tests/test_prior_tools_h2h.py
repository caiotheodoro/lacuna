from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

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


def toy_rows():
    rows = []
    tools = {}
    for i, truth in enumerate((10, 20, 30, 40)):
        key = f"toy:r{i}"
        row = {
            "study": "toy",
            "run": f"r{i}",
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


def test_infinite_tool_difference_is_not_capped():
    rows, tools = toy_rows()
    tools["toy:r0"] = h2h.unbounded_row(10, "synthetic tool error")
    diffs = h2h.paired_differences(rows, tools)
    assert diffs[0] == math.inf
    boot = h2h.paired_bootstrap(diffs, draws=20)
    assert boot["infinite_positive"] == 1
    assert boot["mean"] == "inf"


def test_every_tool_row_names_its_version_and_arguments_in_manifest():
    manifest = h2h.argument_manifest()
    assert manifest["versions"]["MultipleSystemsEstimation"] == "1.3.2"
    assert manifest["tool_arguments"]["mse"]["iseed"] == 1234
    assert manifest["paired_bootstrap"] == {
        "seed": 20261209,
        "draws": 10000,
        "resampling_unit": "run",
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
    models = s6.loglinear.model_space(3) if hasattr(s6, "loglinear") else []
    assert models
    for row in rows:
        recomputed.append(
            [existence.mle_exists(np.asarray(row["table"]), model) for model in models]
        )
    assert len(recomputed) == 3
    assert all(len(r) == len(models) for r in recomputed)
    assert all(type(v) is bool for r in recomputed for v in r)


def test_artifact_schema_rejects_placeholder_or_incomplete_data():
    errors = h2h.validate_artifact_schema({"post_hoc": True, "tables": []})
    assert "missing commit" in errors
    assert "missing image_digest" in errors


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
