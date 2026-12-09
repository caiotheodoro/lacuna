from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import study6s_lib as s6  # noqa: E402
import study8_lib as s8  # noqa: E402
import study8_power  # noqa: E402


def test_power_matches_committed_inputs_and_registered_n_logic():
    inputs = {
        "study5": study8_power.study5_deltas(),
        "study6s": study8_power.record_deltas(ROOT, "study6s"),
        "study7s": study8_power.record_deltas(ROOT, "study7s"),
    }
    assert {k: len(v) for k, v in inputs.items()} == {"study5": 277, "study6s": 149, "study7s": 54}
    assert round(float(np.mean(inputs["study5"])), 3) == 5.776
    assert round(float(np.std(inputs["study5"], ddof=1)), 3) == 47.562
    needs = {k: study8_power.n_itt(v, study8_power.SET_ASIDE) for k, v in inputs.items()}
    assert {k: v["n"] for k, v in needs.items()} == {"study5": 593, "study6s": 202, "study7s": 300}


def test_generated_power_artifact_is_current_and_documents_inputs():
    proc = subprocess.run(
        [sys.executable, "scripts/study8_power.py", "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    artifact = json.loads((ROOT / "artifacts" / "study8" / "power.json").read_text())
    assert artifact["n_r1"] == 600
    assert "n_r1_wave1" not in artifact
    assert artifact["n_r0"] == 60
    assert artifact["coverage_clause"]["wilson_lower_threshold_covered"] == 555
    assert set(artifact["input_sha256"]) == {"study5", "study6s", "study7s", "study7s_confirm"}
    simulation = artifact["simulation"]
    assert simulation["status"] == "required_precision_preoutcome_sensitivity_check"
    assert simulation["reps"] == 2000
    assert simulation["bootstrap_draws"] == 10000
    assert simulation["n_80"] == 600
    assert simulation["power"] >= simulation["target_power"]
    assert simulation["rose_above_formula_n"] is False
    assert "reduced_precision" not in json.dumps(simulation)


def test_floor_constants_are_the_registered_draft_constants():
    assert s8.FLOORS == ("union_count", "seq_gap_tail", "rule_add", "rule_ratio", "placebo_width")
    assert s8.FLOORS_ONLY == ("union_count", "seq_gap_tail", "rule_add", "rule_ratio")
    assert s8.BOOT_SEED == 20261209
    assert study8_power.SET_ASIDE == 0.1
    assert study8_power.LANES_MULTIPLE == 24


def toy_record(i: int, truth: int = 20, unbounded: bool = False) -> dict:
    union = 10
    estimates = {
        "ll_sa_hom": s6.interval_row(
            math.inf if unbounded else truth, union, math.inf if unbounded else truth + 2, truth
        ),
        "union_count": s6.interval_row(union, union, union, truth),
        "seq_gap_tail": s6.interval_row(union + 5, union, union + 10, truth),
        "rule_add": s6.interval_row(union + 25, union, union + 50, truth),
        "rule_ratio": s6.interval_row(union * 1.1, union, union * 1.2, truth),
        "placebo_width": s6.interval_row(
            math.inf if unbounded else union + 1,
            union,
            math.inf if unbounded else union + 2,
            truth,
        ),
    }
    return {"actions": truth, "union_count": union, "estimates": estimates}


def test_deltas_imputes_zero_for_planned_not_analysed_runs():
    d = s8.deltas({2: toy_record(2)}, planned=5, floor="rule_add")
    assert len(d) == 5
    assert d[0] == d[1] == d[3] == d[4] == 0
    assert d[2] != 0


def test_unbounded_primary_gives_negative_infinite_delta():
    d = s8.deltas({0: toy_record(0, unbounded=True)}, planned=1, floor="rule_add")
    assert d[0] == -math.inf


def test_unbounded_primary_still_loses_when_the_floor_is_also_unbounded():
    record = toy_record(0, unbounded=True)
    record["estimates"]["placebo_width"] = s6.interval_row(math.inf, 10, math.inf, 20)
    assert s8.paired_delta(math.inf, math.inf) == -math.inf
    d = s8.deltas({0: record}, planned=1, floor="placebo_width")
    assert d[0] == -math.inf


def test_negative_infinity_is_not_masked_by_positive_infinity():
    result = s8.paired(np.array([-math.inf, math.inf]), draws=100)
    assert result["mean"] == -math.inf
    assert result["lo"] == -math.inf
    assert result["negative_infinite"] == 1
    assert result["positive_infinite"] == 1


def test_one_unbounded_primary_blocks_a_pass_across_every_floor():
    records = {i: toy_record(i) for i in range(20)}
    records[0] = toy_record(0, unbounded=True)
    result = s8.primary(records, planned=20)
    assert all(value["lo"] == -math.inf for value in result["floors"].values())
    assert result["reading"] != "pass"


def test_power_floor_delta_matrix_is_aligned_across_all_five_floors():
    rows = study8_power.floor_delta_matrix()
    assert rows.shape == (480, 5)
    assert np.all(np.isfinite(rows))
    assert list(s8.FLOORS) == [
        "union_count",
        "seq_gap_tail",
        "rule_add",
        "rule_ratio",
        "placebo_width",
    ]


def test_bootstrap_counts_reproduce_the_registered_selection_matrix():
    rng = np.random.default_rng(17)
    sample = rng.normal(size=600)
    blocks = sample.reshape(60, 10)
    sums = blocks.sum(axis=1)
    sizes = np.full(60, 10.0)
    counts, pick = study8_power._bootstrap_counts(60, 1_000, s8.BOOT_SEED)
    direct = sums[pick].sum(axis=1) / sizes[pick].sum(axis=1)
    counted = (counts @ sums) / (counts @ sizes)
    assert np.allclose(counted, direct, rtol=1e-12, atol=1e-12)
    assert np.isclose(
        np.quantile(counted, 0.025),
        study8_power.paired_block_lower(sample, 1_000, s8.BOOT_SEED),
        rtol=1e-12,
        atol=1e-12,
    )


def test_n_rising_rule_scans_upward_by_the_lane_multiple(monkeypatch):
    calls = []

    def fake_evaluate(delta_rows, n, set_aside, reps, boot_draws, seed):
        calls.append((n, reps, boot_draws, seed))
        power = 0.5 if n == 24 else 0.81
        floor_rows = {floor: {"power": power, "mean_lower": 1.0} for floor in s8.FLOORS}
        return {
            "n": n,
            "power_all_floors": power,
            "power_by_floor": floor_rows,
            "power_placebo_only": power,
            "zero_share_mean": set_aside,
            "outer_replicates": reps,
            "bootstrap_draws": boot_draws,
            "bootstrap_seed": seed,
        }

    monkeypatch.setattr(study8_power, "evaluate_power_at_n", fake_evaluate)
    result = study8_power.simulate_power(
        np.ones((3, len(s8.FLOORS))), 24, 0.1, reps=7, boot_draws=11, seed=99
    )
    assert calls == [(24, 7, 11, 99), (48, 7, 11, 99)]
    assert result["n_80"] == 48
    assert result["power"] == 0.5
    assert result["power_at_n_80"] == 0.81
    assert result["rose_above_formula_n"] is True


def test_paired_is_deterministic_on_toy_rows():
    d = np.array([1.0, 2.0, 0.0, 4.0, 3.0, 2.0])
    one = s8.paired(d, draws=100)
    two = s8.paired(d, draws=100)
    assert one == two
    assert one["mean"] == 2.0
    assert one["wins"] == 5
    assert one["zeroes"] == 1


def test_primary_denominator_uses_every_planned_run_for_itt():
    result = s8.primary({0: toy_record(0)}, planned=10)
    assert result["itt"]["planned"] == 10
    assert result["itt"]["analysed"] == 1
    assert result["reading"] in {"pass", "missed", "not shown"}


def test_runner_and_analysis_scaffolds_refuse_before_registration():
    for script in ("study8_runs.py", "study8_analysis.py"):
        proc = subprocess.run(
            [sys.executable, f"scripts/{script}"], cwd=ROOT, text=True, capture_output=True
        )
        assert proc.returncode == 2
        assert "registered.json" in proc.stderr or "PREREG-STUDY8" in proc.stderr
