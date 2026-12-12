"""The informational regression projection of already written repro-headline reports.

These tests use synthetic reports and the recorded hosted rows. They do not rerun the
multi-minute replay, activate the workflow, or create a container reference.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import repro_gate as rg  # noqa: E402
import repro_headline as rh  # noqa: E402

HOSTED = json.loads((ROOT / "tests" / "fixtures" / "repro" / "hosted_runs.json").read_text())


def report(**changes) -> dict:
    """A structurally possible synthetic report unless a test explicitly breaks it."""
    out = {
        "outcome": "exact",
        "exit_status": 0,
        "failures": [],
        "hypotheses_mismatches": [],
        "drift_within_envelope": [],
        "nonconverged_replicates": {},
    }
    out.update(changes)
    if not {"outcome", "exit_status", "strict"} & set(changes):
        failures = out.get("failures")
        hypotheses = out.get("hypotheses_mismatches")
        drift = out.get("drift_within_envelope")
        if all(isinstance(x, list) for x in (failures, hypotheses, drift)):
            if failures or hypotheses:
                out |= {"outcome": "failed", "exit_status": 1}
            elif drift:
                out |= {"outcome": "envelope", "exit_status": 0}
    return out


def thinning(config: str, linkage: str, estimator: str, field: str) -> str:
    return f"/configs/{config}/{linkage}/estimators/{estimator}/{field}: 1 != 2"


def hypothesis(name: str, field: str) -> str:
    return f"hypotheses/hypotheses/{name}/{field}: 'new' != 'old'"


def test_the_projection_uses_repro_headlines_sensitive_surface_constants():
    assert rg.CFG == rh.CFG
    assert rg.SENSITIVE_ESTIMATORS == rh.SENSITIVE_ESTIMATORS
    assert rg.cell_of is rh.cell_of
    assert rg.is_sensitive is rh.is_sensitive


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {},
        report(outcome="unknown"),
        report(exit_status=True),
        report(failures={}),
        report(failures=["ok", 1]),
        report(hypotheses_mismatches="not a list"),
        report(drift_within_envelope=None),
        report(nonconverged_replicates=[]),
        report(nonconverged_replicates={"badkey": {"ll_bic": 1}}),
        report(nonconverged_replicates={"fin_mid_rho100/oracle": []}),
        report(nonconverged_replicates={"fin_mid_rho100/oracle": {"ll_bic": 0}}),
        report(nonconverged_replicates={"fin_mid_rho100/oracle": {"ll_bic": 1.5}}),
    ],
)
def test_malformed_or_missing_report_structure_fails_closed(bad):
    out = rg.project_report(bad)
    assert out["status"] == "invalid_report"
    assert out["structure_problems"]
    assert out["kind"] == "regression projection"


@pytest.mark.parametrize(
    "bad",
    [
        report(
            outcome="exact",
            exit_status=0,
            failures=["/configs/fin_mid/oracle/estimators/ll_bic/coverage: 1 != 2"],
        ),
        report(outcome="exact", exit_status=1),
        report(outcome="envelope", exit_status=0),
        report(
            outcome="envelope",
            exit_status=0,
            drift_within_envelope=[
                "/configs/fin_mid_rho100/oracle/estimators/ll_bic/coverage: 1 != 2"
            ],
            hypotheses_mismatches=["hypotheses/all_passed: False != True"],
        ),
        report(outcome="failed", exit_status=0),
        report(outcome="failed", exit_status=1),
        report(
            outcome="failed",
            exit_status=1,
            strict=False,
            drift_within_envelope=[
                "/configs/fin_mid_rho100/oracle/estimators/ll_bic/coverage: 1 != 2"
            ],
        ),
    ],
)
def test_impossible_verdict_combinations_are_malformed_not_variants(bad):
    out = rg.project_report(bad)
    assert out["status"] == "invalid_report"
    assert any("impossible" in problem for problem in out["structure_problems"])


@pytest.mark.parametrize(
    ("strict", "want"),
    [(False, (0, "envelope")), (True, (1, "failed"))],
)
def test_drift_under_strict_is_the_only_strict_dependent_comparator_case(strict, want):
    assert rh.verdict([], ["drift"], [], strict=strict) == want


@pytest.mark.parametrize(
    ("surface", "item"),
    [
        ("failures", "this is not a diff"),
        ("failures", "/configs/fin_mid/signature/mean_unseen_by_w1w2w3: 1 != 2"),
        ("hypotheses_mismatches", "hypotheses/episodes: 20 != 21"),
        ("hypotheses_mismatches", hypothesis("H9 unknown", "passed")),
        ("drift_within_envelope", thinning("fin_mid", "signature", "ll_bic", "coverage")),
    ],
)
def test_unclassifiable_mismatch_strings_fail_closed_and_are_not_deleted(surface, item):
    out = rg.project_report(report(**{surface: [item]}))
    assert out["status"] == "invalid_report"
    assert out["projection_failure_count"] == 0
    assert out["unclassifiable_count"] == 1
    assert out["unclassifiable_items"][0]["item"] == item
    assert "fails closed" in out["unclassifiable_items"][0]["reason"]


@pytest.mark.parametrize(
    "item",
    [
        thinning("fin_mid", "signature", "ll_bic", "coverage"),
        thinning("fin_mid", "oracle", "ll_average", "bias"),
        thinning("fin_mid", "signature", "lc_gated", "unbounded_rate"),
        thinning("fin_mid_rho100", "signature", "ll_independence", "coverage"),
        thinning("fin_mid_rho100", "oracle", "union_count", "bias"),
    ],
)
def test_non_sensitive_thinning_cells_are_projection_failures(item):
    out = rg.project_report(report(failures=[item]))
    assert out["status"] == "projection_failures"
    assert out["projection_failure_count"] == 1
    assert out["projection_failures"][0]["class"] == "non_sensitive_thinning_cell"
    assert out["informational_count"] == 0


@pytest.mark.parametrize("estimator", sorted(rh.SENSITIVE_ESTIMATORS))
def test_coupled_sensitive_failures_are_informational_not_deleted(estimator):
    item = thinning("fin_mid_rho100", "signature", estimator, "bias")
    out = rg.project_report(report(failures=[item]))
    assert out["status"] == "no_projection_failures"
    assert out["projection_failure_count"] == 0
    assert out["informational_count"] == 1
    kept = out["informational_inventory"][0]
    assert kept["item"] == item
    assert kept["class"] == "coupled_sensitive_thinning_cell"
    assert "not deleted" in kept["reason"]


def test_coupled_sensitive_drift_is_informational_not_deleted():
    item = thinning("fin_mid_rho100", "oracle", "ll_bic", "coverage")
    out = rg.project_report(report(drift_within_envelope=[item]))
    assert out["status"] == "no_projection_failures"
    assert out["informational_count"] == 1
    assert out["informational_inventory"][0]["item"] == item
    assert "within the envelope" in out["informational_inventory"][0]["reason"]


@pytest.mark.parametrize("name", ["H1 recovery", "H2 informativeness", "H4 floor"])
@pytest.mark.parametrize("field", ["passed", "detail"])
def test_h1_h2_and_h4_passed_and_detail_mismatches_are_projection_failures(name, field):
    item = hypothesis(name, field)
    out = rg.project_report(report(hypotheses_mismatches=[item]))
    assert out["status"] == "projection_failures"
    assert out["projection_failure_count"] == 1
    assert out["projection_failures"][0]["class"] == "counted_hypothesis"
    assert name in out["projection_failures"][0]["reason"]


@pytest.mark.parametrize("field", ["passed", "detail"])
def test_h3_only_mismatch_is_informational(field):
    item = hypothesis("H3 dependence", field)
    out = rg.project_report(report(hypotheses_mismatches=[item]))
    assert out["status"] == "no_projection_failures"
    assert out["projection_failure_count"] == 0
    assert out["informational_count"] == 1
    assert "H3 dependence" in out["informational_inventory"][0]["reason"]


def test_all_passed_is_informational_and_the_ambiguity_is_explicit():
    item = "hypotheses/all_passed: False != True"
    out = rg.project_report(report(hypotheses_mismatches=[item]))
    assert out["status"] == "no_projection_failures"
    assert out["informational_count"] == 1
    reason = out["informational_inventory"][0]["reason"]
    assert "ambiguous" in reason and "H3" in reason and "not deleted" in reason


def test_sensitive_estimator_nonconvergence_is_informational_not_deleted():
    refused = {"fin_mid_rho100/oracle": {"ll_bic": 2}}
    out = rg.project_report(report(nonconverged_replicates=refused))
    assert out["status"] == "no_projection_failures"
    assert out["informational_count"] == 1
    kept = out["informational_inventory"][0]
    assert kept["item"] == {
        "config": "fin_mid_rho100/oracle",
        "estimator": "ll_bic",
        "replicates": 2,
    }
    assert kept["class"] == "sensitive_estimator_nonconvergence"


def test_non_sensitive_nonconvergence_is_unclassifiable_and_fails_closed():
    refused = {"fin_mid_rho100/oracle": {"ll_independence": 1}}
    out = rg.project_report(report(nonconverged_replicates=refused))
    assert out["status"] == "invalid_report"
    assert out["unclassifiable_count"] == 1
    assert out["unclassifiable_items"][0]["item"]["estimator"] == "ll_independence"


def test_every_excluded_kind_remains_with_an_explicit_reason():
    out = rg.project_report(
        report(
            failures=[thinning("fin_mid_rho100", "signature", "ll_bic", "rmse")],
            drift_within_envelope=[thinning("fin_mid_rho100", "oracle", "lc_gated", "coverage")],
            hypotheses_mismatches=[
                hypothesis("H3 dependence", "detail"),
                "hypotheses/all_passed: False != True",
            ],
            nonconverged_replicates={"fin_mid_rho100/oracle": {"ll_bic": 1}},
        )
    )
    assert out["status"] == "no_projection_failures"
    assert out["informational_count"] == 5
    assert all(entry["reason"] for entry in out["informational_inventory"])


def _refused_entries(refused: dict) -> int:
    return sum(len(counts) for counts in refused.values())


def test_all_seven_recorded_hosted_rows_project_to_informational_only_output():
    assert len(HOSTED["runs"]) == 7
    for run in HOSTED["runs"]:
        rep = run["report"]
        out = rg.project_report(rep)
        assert out["status"] == "no_projection_failures", run["leg"]
        assert out["projection_failure_count"] == 0
        assert out["unclassifiable_count"] == 0
        expected = (
            len(rep["failures"])
            + len(rep["hypotheses_mismatches"])
            + len(rep["drift_within_envelope"])
            + _refused_entries(rep["nonconverged_replicates"])
        )
        assert out["informational_count"] == expected
        assert expected > 0
        text = json.dumps(out, sort_keys=True)
        assert "regression projection" in text
        assert "exact reproduction" not in text
        assert "portability" not in text


def test_projection_is_deterministic_for_the_same_report():
    rep = HOSTED["runs"][0]["report"]
    first = rg.project_report(rep)
    second = rg.project_report(json.loads(json.dumps(rep)))
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_cli_writes_machine_readable_projection_and_returns_zero(tmp_path):
    source = tmp_path / "repro-report.json"
    target = tmp_path / "projection.json"
    source.write_text(
        json.dumps(report(failures=[thinning("fin_mid_rho100", "oracle", "ll_bic", "bias")]))
    )
    assert rg.main([str(source), "--out", str(target)]) == 0
    text = target.read_text()
    out = json.loads(text)
    assert out["status"] == "no_projection_failures"
    assert "regression projection" in text
    assert "exact reproduction" not in text
    assert "portability" not in text


def test_cli_fails_closed_on_a_missing_or_malformed_report(tmp_path):
    missing = tmp_path / "missing.json"
    assert rg.main([str(missing)]) == 2
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{")
    assert rg.main([str(malformed)]) == 2


def test_cli_returns_one_when_a_counted_regression_exists(tmp_path, capsys):
    source = tmp_path / "repro-report.json"
    source.write_text(
        json.dumps(report(failures=[thinning("fin_mid", "oracle", "ll_bic", "coverage")]))
    )
    assert rg.main([str(source)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "projection_failures"
    assert out["projection_failure_count"] == 1


def test_cli_unknown_shape_and_unwritable_output_exit_2_without_traceback(tmp_path, capsys):
    unknown = tmp_path / "unknown.json"
    unknown.write_text(json.dumps(report(outcome="drifted")))
    assert rg.main([str(unknown)]) == 2
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "invalid_report"

    source = tmp_path / "valid.json"
    source.write_text(json.dumps(report()))
    assert rg.main([str(source), "--out", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "invalid or incomplete invocation" in err and "Traceback" not in err


def test_every_verdict_list_strict_and_exit_combination_matches_the_registered_state_machine():
    good_failure = thinning("fin_mid", "oracle", "ll_bic", "coverage")
    good_drift = thinning("fin_mid_rho100", "oracle", "ll_bic", "coverage")
    good_hypothesis = hypothesis("H1 recovery", "passed")
    checked = 0
    for outcome in ("exact", "envelope", "failed"):
        for exit_status in (0, 1):
            for strict in (False, True):
                for has_failures in (False, True):
                    for has_hypotheses in (False, True):
                        for has_drift in (False, True):
                            rep = report(
                                outcome=outcome,
                                exit_status=exit_status,
                                strict=strict,
                                failures=[good_failure] if has_failures else [],
                                hypotheses_mismatches=[good_hypothesis] if has_hypotheses else [],
                                drift_within_envelope=[good_drift] if has_drift else [],
                            )
                            possible = (
                                (
                                    outcome == "exact"
                                    and exit_status == 0
                                    and not (has_failures or has_hypotheses or has_drift)
                                )
                                or (
                                    outcome == "envelope"
                                    and exit_status == 0
                                    and not strict
                                    and not (has_failures or has_hypotheses)
                                    and has_drift
                                )
                                or (
                                    outcome == "failed"
                                    and exit_status == 1
                                    and (has_failures or has_hypotheses or (strict and has_drift))
                                )
                            )
                            out = rg.project_report(rep)
                            impossible = any(
                                "impossible" in problem for problem in out["structure_problems"]
                            )
                            assert impossible is not possible, (
                                outcome,
                                exit_status,
                                strict,
                                has_failures,
                                has_hypotheses,
                                has_drift,
                            )
                            checked += 1
    assert checked == 96
