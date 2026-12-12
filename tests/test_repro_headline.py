"""The diff behind `make repro-headline`, on small inputs (the make target itself replays
the pool and takes minutes), and its envelope against the recorded reruns."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("repro_headline", ROOT / "scripts/repro_headline.py")
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)

OLD = {"configs": {"c/signature": {"estimators": {"ll_bic": {"coverage": 0.94, "bias": None}}}}}

COMMITTED = json.loads((ROOT / "artifacts/thinning/confirm.json").read_text())
RECORD = json.loads((ROOT / "tests/fixtures/repro/kernel_sensitivity.json").read_text())
COUPLED = ("fin_mid_rho100/oracle", "fin_mid_rho100/signature")


def test_equal_artifacts_match():
    assert rh.diff_numbers(OLD, OLD) == []


def test_a_changed_coverage_is_reported_with_its_path():
    new = {"configs": {"c/signature": {"estimators": {"ll_bic": {"coverage": 0.93, "bias": None}}}}}
    (bad,) = rh.diff_numbers(new, OLD)
    assert "ll_bic/coverage" in bad and rh.estimator_of(bad) == "ll_bic"


def test_a_missing_field_is_a_mismatch_and_a_new_one_is_not():
    est = {"coverage": 0.94, "bias": None, "extra": 1}
    new = {"configs": {"c/signature": {"estimators": {"ll_bic": est}}}}
    assert rh.diff_numbers(new, OLD) == []
    del est["coverage"]
    assert any("coverage" in m for m in rh.diff_numbers(new, OLD))


def _set(art: dict, cfg: str, linkage: str, est: str, field: str, value) -> dict:
    out = copy.deepcopy(art)
    out["configs"][f"{cfg}/{linkage}"]["estimators"][est][field] = value
    return out


def _cell(cfg: str, linkage: str, est: str, field: str):
    return COMMITTED["configs"][f"{cfg}/{linkage}"]["estimators"][est][field]


def test_the_committed_artifact_against_itself_is_exact():
    assert rh.classify(COMMITTED, COMMITTED) == ([], [])
    assert rh.verdict([], [], [], strict=True) == (0, "exact")


def test_the_sensitive_set_is_one_config_and_four_estimators():
    assert rh.CFG == "fin_mid_rho100"
    assert {"ll_bic", "ll_average", "lc_gated", "strat_lc_gated"} == rh.SENSITIVE_ESTIMATORS
    assert set(rh.MAX_MOVED_SHARE) == rh.SENSITIVE_ESTIMATORS
    assert rh.is_sensitive(("fin_mid_rho100", "oracle", "ll_bic", "bias"))
    assert not rh.is_sensitive(("fin_mid", "oracle", "ll_bic", "bias"))
    assert not rh.is_sensitive(("fin_mid_rho100", "oracle", "ll_independence", "bias"))
    assert not rh.is_sensitive(None)


@pytest.mark.parametrize(
    ("cfg", "linkage", "est", "field"),
    [
        ("fin_mid", "signature", "ll_bic", "coverage"),  # the headline cell
        ("fin_mid", "oracle", "ll_average", "bias"),  # a sensitive estimator, other config
        ("fin_mid", "signature", "lc_gated", "unbounded_rate"),
        ("fin_mid_rho100", "signature", "ll_independence", "coverage"),  # feeds H3
        ("fin_mid_rho100", "oracle", "anchor_g1", "mean_width"),
        ("fin_mid_rho100", "oracle", "union_count", "bias"),
    ],
)
def test_the_smallest_move_outside_the_sensitive_set_fails(cfg, linkage, est, field):
    new = _set(COMMITTED, cfg, linkage, est, field, _cell(cfg, linkage, est, field) + 0.01)
    failures, drift = rh.classify(new, COMMITTED)
    assert len(failures) == 1 and drift == []
    assert rh.verdict(failures, drift, [], strict=False) == (1, "failed")


def test_what_is_not_an_estimator_cell_fails_even_at_the_coupled_config():
    new = copy.deepcopy(COMMITTED)
    new["configs"]["fin_mid_rho100/signature"]["mean_unseen_by_w1w2w3"] += 0.01
    del new["configs"]["fin_mid_rho100/oracle"]["estimators"]["ll_average"]
    failures, drift = rh.classify(new, COMMITTED)
    assert len(failures) == 2 and drift == []


def test_a_sensitive_cell_inside_its_bound_is_drift_and_strict_fails_on_it():
    new = _set(COMMITTED, "fin_mid_rho100", "oracle", "ll_bic", "unbounded_rate", 0.03)
    failures, drift = rh.classify(new, COMMITTED)
    assert failures == [] and len(drift) == 1 and "ll_bic/unbounded_rate" in drift[0]
    assert rh.verdict(failures, drift, [], strict=False) == (0, "envelope")
    assert rh.verdict(failures, drift, [], strict=True) == (1, "failed")


@pytest.mark.parametrize(
    ("est", "field", "delta"),
    [
        ("ll_bic", "unbounded_rate", 0.06),  # more than 5 replicates of 100
        ("ll_bic", "coverage", -0.06),
        ("ll_average", "unbounded_rate", 0.26),
        ("lc_gated", "detects_gap", -0.06),
        ("ll_bic", "mean_width", 0.06 * 73.24),  # more than 5% of the committed width
        ("ll_bic", "bias", -19.0),  # more than one committed RMSE (18.11)
        ("ll_bic", "rmse", 19.0),
    ],
)
def test_a_sensitive_cell_outside_its_bound_fails(est, field, delta):
    old = _cell("fin_mid_rho100", "oracle", est, field)
    new = _set(COMMITTED, "fin_mid_rho100", "oracle", est, field, round(old + delta, 4))
    failures, drift = rh.classify(new, COMMITTED)
    assert drift == [] and len(failures) == 1 and "outside its envelope" in failures[0]


def test_ll_bic_degraded_to_the_independence_fit_fails():
    """The envelope is loose, not empty: the failure H3 is about is far outside it."""
    new = copy.deepcopy(COMMITTED)
    for linkage in ("oracle", "signature"):
        ests = new["configs"][f"fin_mid_rho100/{linkage}"]["estimators"]
        ests["ll_bic"] = dict(ests["ll_independence"])
    failures, _ = rh.classify(new, COMMITTED)
    fields = {rh.cell_of(m.split("  ")[0])[3] for m in failures}
    assert {"coverage", "mean_width", "bias", "rmse"} <= fields


def test_a_number_where_the_artifact_has_null_has_no_bound():
    assert _cell("fin_mid_rho100", "oracle", "strat_lc_gated", "mean_width") is None
    new = _set(COMMITTED, "fin_mid_rho100", "oracle", "strat_lc_gated", "mean_width", 12.0)
    failures, drift = rh.classify(new, COMMITTED)
    assert drift == [] and len(failures) == 1


def test_the_coverage_error_must_follow_the_reruns_coverage():
    cov = _cell("fin_mid_rho100", "oracle", "ll_average", "coverage") - 0.02
    new = _set(COMMITTED, "fin_mid_rho100", "oracle", "ll_average", "coverage", cov)
    ok = _set(new, "fin_mid_rho100", "oracle", "ll_average", "coverage_mcse", rh.mcse_of(cov, 100))
    assert rh.classify(ok, COMMITTED)[0] == [] and len(rh.classify(ok, COMMITTED)[1]) == 2
    wrong = _set(new, "fin_mid_rho100", "oracle", "ll_average", "coverage_mcse", 0.05)
    (failure,) = rh.classify(wrong, COMMITTED)[0]
    assert "coverage_mcse" in failure


def test_a_hypothesis_difference_fails_whatever_the_cells_do():
    assert rh.verdict([], [], ["hypotheses/all_passed: False != True"], strict=False)[0] == 1
    assert rh.verdict([], ["x"], ["hypotheses/all_passed: False != True"], strict=False)[0] == 1


# --- the recorded reruns: tests/fixtures/repro/kernel_sensitivity.json ----------------


def _coupled_only(configs: dict) -> dict:
    return {"reps": COMMITTED["reps"], "configs": {k: configs[k] for k in COUPLED}}


def _old_coupled() -> dict:
    return _coupled_only(
        {k: {"estimators": COMMITTED["configs"][k]["estimators"]} for k in COUPLED}
    )


def test_the_record_is_of_the_committed_run():
    assert RECORD["committed"] == {"reps": COMMITTED["reps"], "seed": COMMITTED["seed"]}
    assert len(RECORD["reruns"]) == 8
    assert {r["numpy"] for r in RECORD["reruns"]} == {"2.4.6", "2.5.4"}
    assert len({r["blas_kernel"] for r in RECORD["reruns"]}) == 4


def test_every_recorded_rerun_is_inside_the_envelope_and_none_is_exact():
    old = _old_coupled()
    for r in RECORD["reruns"]:
        failures, drift = rh.classify(_coupled_only(r["configs"]), old)
        assert failures == [], (r["numpy"], r["blas_kernel"], failures)
        assert drift, "a recorded rerun reproduced the artifact exactly; say so in the docs"
        assert all(rh.is_sensitive(rh.cell_of(m.split("  ")[0])) for m in drift)


def test_the_full_recorded_reruns_match_the_verdicts_and_fin_mid_exactly():
    full = [r for r in RECORD["reruns"] if r["scope"] == "full replay"]
    assert len(full) == 4
    assert all(r["fin_mid_cells_identical"] and r["hypotheses_identical"] for r in full)


def test_ll_bic_matches_to_the_digit_on_one_kernel_and_not_on_its_neighbour():
    """Same interpreter, numpy and machine; only the kernel differs."""
    by_kernel = {r["blas_kernel"]: r for r in RECORD["reruns"] if r["numpy"] == "2.5.4"}
    old = _old_coupled()

    def ll_bic_cells(r):
        _, drift = rh.classify(_coupled_only(r["configs"]), old)
        return [m for m in drift if rh.estimator_of(m) == "ll_bic"]

    assert ll_bic_cells(by_kernel["Katmai"]) == []
    assert len(ll_bic_cells(by_kernel["Haswell"])) == 10


def _largest_moves() -> dict[tuple[str, str], float]:
    out: dict[tuple[str, str], float] = {}
    for r in RECORD["reruns"]:
        for key in COUPLED:
            for est in rh.SENSITIVE_ESTIMATORS:
                new = r["configs"][key]["estimators"][est]
                old = COMMITTED["configs"][key]["estimators"][est]
                for field, o in old.items():
                    if o is None or field == "coverage_mcse":
                        continue
                    d = abs(new[field] - o)
                    if field in rh.RATE_FIELDS:
                        kind = "share"
                    elif field == "mean_width":
                        kind, d = "width", d / old["mean_width"]
                    else:
                        kind, d = "error", d / old["rmse"]
                    out[est, kind] = max(out.get((est, kind), 0.0), d)
    return out


def test_the_bounds_sit_above_the_record_and_the_docstring_numbers_are_the_records():
    moves = _largest_moves()
    share = {est: round(moves[est, "share"], 4) for est in rh.SENSITIVE_ESTIMATORS}
    # The figures the script's comments quote.
    assert share == {"ll_bic": 0.03, "lc_gated": 0.01, "strat_lc_gated": 0.01, "ll_average": 0.14}
    assert round(max(v for (_, k), v in moves.items() if k == "width"), 3) == 0.029
    assert round(max(v for (_, k), v in moves.items() if k == "error"), 2) == 0.78
    for est, cap in rh.MAX_MOVED_SHARE.items():
        assert share[est] < cap <= 2 * max(share[est], 0.025) or est == "ll_average"
    assert share["ll_average"] < rh.MAX_MOVED_SHARE["ll_average"] <= 2 * share["ll_average"]
    assert 0.029 < rh.WIDTH_REL <= 0.06
    assert 0.78 < rh.ERROR_RMSE <= 1.0


def test_the_estimators_without_a_w1w2_term_never_moved_in_the_record():
    for r in RECORD["reruns"]:
        for key in COUPLED:
            old = COMMITTED["configs"][key]["estimators"]
            for est in set(old) - rh.SENSITIVE_ESTIMATORS:
                assert r["configs"][key]["estimators"][est] == old[est], (r["blas_kernel"], est)


# --- The hosted runs of the workflow (D143) --------------------------------------------

HOSTED = json.loads((ROOT / "tests" / "fixtures" / "repro" / "hosted_runs.json").read_text())
WORKFLOW = (ROOT / ".github" / "workflows" / "repro-headline.yml").read_text()


def _legs(leg: str) -> list[dict]:
    return [r["report"] for r in HOSTED["runs"] if r["leg"] == leg]


def test_on_the_runners_own_kernel_the_hosted_runs_left_the_envelope_the_same_way_each_time():
    """What D143 records and the README no longer leaves out: four of four, SkylakeX."""
    runs = _legs("runner")
    assert len(runs) == 4
    for r in runs:
        assert r["numerics"]["blas_kernel"] == "SkylakeX"
        assert (r["outcome"], r["exit_status"]) == ("failed", 1)
        assert r["failures"] == runs[0]["failures"]
        assert r["hypotheses_mismatches"] == runs[0]["hypotheses_mismatches"]
        assert r["drift_within_envelope"] == runs[0]["drift_within_envelope"]
    # Both failing cells are ll_bic, the registered primary, under signature linkage.
    assert len(runs[0]["failures"]) == 2
    assert all("/fin_mid_rho100/signature/estimators/ll_bic/" in f for f in runs[0]["failures"])
    assert all("outside its envelope" in f for f in runs[0]["failures"])
    # H3's verdict held; its detail string is what differed.
    (h3,) = runs[0]["hypotheses_mismatches"]
    assert h3.startswith("hypotheses/hypotheses/H3 dependence/detail:")


def test_a_pinned_kernel_stays_inside_the_envelope_but_is_not_one_fixed_stack():
    """Why no leg of the workflow is a gate (D144).

    D143 gated on the pinned leg after two jobs agreed cell for cell. The third did not:
    the same kernel name, interpreter and numpy, 18 differing cells for 28, no failed fit
    for one, and every `ll_bic` cell equal to the artifact.
    """
    runs = _legs("Haswell")
    assert len(runs) == 3
    for r in runs:
        assert r["numerics"] == runs[0]["numerics"]
        assert r["numerics"]["blas_kernel"] == "Haswell"
        assert (r["outcome"], r["exit_status"]) == ("envelope", 0)
        assert r["failures"] == [] and r["hypotheses_mismatches"] == []
    assert [len(r["drift_within_envelope"]) for r in runs] == [28, 28, 18]
    assert runs[0]["drift_within_envelope"] == runs[1]["drift_within_envelope"]
    assert runs[0]["nonconverged_replicates"] and not runs[2]["nonconverged_replicates"]
    assert not any("/ll_bic/" in c for c in runs[2]["drift_within_envelope"])
    # Pinned or not, no run was the artifact to the digit.
    assert not any(r["report"]["outcome"] == "exact" for r in HOSTED["runs"])


def test_no_active_leg_of_the_workflow_is_a_gate_and_each_says_so():
    assert "pull_request" in WORKFLOW and "workflow_dispatch" in WORKFLOW
    legs = re.findall(r"- kernel: (\S+)\n\s+os: [^\n]+\n\s+name: (.+)", WORKFLOW)
    assert [k for k, _ in legs] == ["Haswell", "runner", "macos"]
    assert all("informational, not a gate" in n for _, n in legs)
    assert "enforce:" not in WORKFLOW and "ENFORCE" not in WORKFLOW
    assert "NO JOB IN THIS WORKFLOW IS A GATE" in WORKFLOW
    assert "not scientific reproduction" in WORKFLOW
    assert "no counted" in WORKFLOW and "no privileged first run" in WORKFLOW
    # The pin reaches the script only on the pinned Linux leg; a defined mismatch
    # (status 1) is downgraded to a warning because the workflow is informational.
    export_line = (
        'if [ "$KERNEL" != "runner" ] && [ "$KERNEL" != "macos" ]; '
        'then export OPENBLAS_CORETYPE="$KERNEL"; fi'
    )
    assert export_line in WORKFLOW
    assert 'if [ "$status" -eq 1 ]; then' in WORKFLOW


def test_the_reference_surface_is_deleted_and_the_parser_rejects_it(capsys):
    source = (ROOT / "scripts" / "repro_headline.py").read_text()
    assert "--reference" not in source
    assert "against_reference" not in source
    assert "REFERENCE_KEYS" not in source
    with pytest.raises(SystemExit) as exc:
        rh.main(["--reference", "anywhere.json"])
    assert exc.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err


def test_container_reference_is_not_fabricated_and_dockerfile_digests_are_unresolved():
    assert not (ROOT / "tests" / "fixtures" / "repro" / "container_reference.json").exists()
    dockerfile = (ROOT / "repro" / "Dockerfile").read_text()
    assert "UNRESOLVED_UNTIL_GATE_RULE_ENTRY" in dockerfile
    assert "OPENBLAS_CORETYPE=Haswell" in dockerfile
    assert "NPY_DISABLE_CPU_FEATURES" in dockerfile


def test_repro_workflow_probe_upload_and_blocked_container_scaffold():
    assert "uv run python scripts/runner_probe.py > probe.json" in WORKFLOW
    assert "actions/upload-artifact@v4" in WORKFLOW
    assert "probe.json" in WORKFLOW and "repro-report.json" in WORKFLOW
    assert "CONTAINER SCAFFOLD BLOCKED" in WORKFLOW
    assert 'if [ "$KERNEL" != "runner" ] && [ "$KERNEL" != "macos" ]' in WORKFLOW
    assert "enforce: true" not in WORKFLOW


def test_validate_workflow_is_linux_and_macos_with_full_history():
    validate = (ROOT / ".github" / "workflows" / "validate.yml").read_text()
    assert "os: [ubuntu-latest, macos-latest]" in validate
    assert "runs-on: ${{ matrix.os }}" in validate
    assert "fetch-depth: 0" in validate


def test_verify_workflow_is_scheduled_not_a_pr_gate_and_full_history():
    verify = (ROOT / ".github" / "workflows" / "verify.yml").read_text()
    assert "schedule:" in verify and "workflow_dispatch:" in verify
    assert "pull_request" not in verify
    assert "fetch-depth: 0" in verify
    for target in ("make study5-verify", "make study6s-verify", "make study7s-verify"):
        assert target in verify


def test_repro_headline_missing_or_malformed_committed_input_exits_2_without_traceback(
    tmp_path, monkeypatch, capsys
):
    missing = tmp_path / "missing.json"
    monkeypatch.setattr(rh, "THIN", missing)
    assert rh.main([]) == 2
    err = capsys.readouterr().err
    assert "invalid or incomplete invocation" in err and "Traceback" not in err

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{")
    monkeypatch.setattr(rh, "THIN", malformed)
    assert rh.main([]) == 2
    err = capsys.readouterr().err
    assert "invalid or incomplete invocation" in err and "Traceback" not in err


def test_countability_machinery_and_container_surfaces_are_absent_from_the_lane():
    assert not (ROOT / "repro" / "countability.py").exists()
    assert not (ROOT / "repro" / "blockers.json").exists()
    assert not (ROOT / "repro" / "verify-interface.json").exists()
    assert not (ROOT / "tests" / "fixtures" / "repro" / "container_reference.json").exists()
    assert "--reference" not in WORKFLOW
    assert "container_reference" not in WORKFLOW
    assert "enforce" not in WORKFLOW


def test_study8_is_not_activated_or_implied_by_the_reproduction_lane():
    verify = (ROOT / ".github" / "workflows" / "verify.yml").read_text()
    assert "study8" not in WORKFLOW.lower()
    assert "study8" not in verify.lower()
    draft = (ROOT / "docs" / "REPRO-GATE-DRAFT.md").read_text()
    assert "Study 8 remains an inactive interface shape" in draft
    assert "no raw artifact is fabricated" in draft
