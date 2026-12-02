"""lacuna.estimators.existence: whether a log-linear MLE exists, in exact arithmetic (D145).

Post hoc. The registered estimators do not call the module; these tests hold it to a
linear program, to what IRLS does, and to the recorded probe.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from lacuna.estimators import existence as ex
from lacuna.estimators import loglinear as ll

BOUNDARY = [0, 0, 0, 130, 279, 0, 0, 289]
FIXTURE = Path(__file__).parent / "fixtures" / "repro" / "boundary_existence.json"


def _lp_boundary_cells(k, pairs, empty):
    """The same question put to scipy's LP solver, in floating point."""
    linprog = pytest.importorskip("scipy.optimize").linprog
    cells = list(range(1, 2**k))
    x = ll.design(k, pairs, cells)
    pos = [i for i, h in enumerate(cells) if h not in empty]
    zero = [cells.index(h) for h in empty]
    out = []
    for i in zero:
        kw = {"A_eq": x[pos], "b_eq": np.zeros(len(pos))} if pos else {}
        r = linprog(
            x[i],
            A_ub=np.vstack([x[zero], -x[[i]]]),
            b_ub=np.r_[np.zeros(len(zero)), 1.0],
            bounds=[(None, None)] * x.shape[1],
            **kw,
        )
        if r.status == 0 and r.fun < -1e-7:
            out.append(cells[i])
    return tuple(out)


def test_a_table_with_no_empty_cell_has_every_mle():
    assert ex.boundary_models([0, 5, 3, 9, 4, 2, 8, 6]) == []


def test_the_boundary_table_of_d121_by_hand():
    # Cells 3, 4, 7 are the only non-empty ones. b1 = -1, b12 = +1 leaves them where
    # they are and lowers cells 1 and 5; so W1:W2 has no MLE. Independence has one.
    assert ex.mle_exists(BOUNDARY, ())
    assert ex.boundary_cells(BOUNDARY, ((0, 1),)) == (1, 2, 5, 6)
    assert len(ex.boundary_models(BOUNDARY)) == 7


def test_every_zero_pattern_of_three_witnesses_agrees_with_a_linear_program():
    cells = range(1, 8)
    checked = 0
    for mask in range(2**7):
        empty = tuple(h for h in cells if (mask >> (h - 1)) & 1)
        for m in ll.model_space(3):
            assert ex._boundary_cells(3, m, empty) == _lp_boundary_cells(3, m, empty), (m, empty)
            checked += 1
    assert checked == 1024


def test_sampled_zero_patterns_of_four_witnesses_agree_with_a_linear_program():
    rng = np.random.default_rng(7)
    space = ll.model_space(4)
    for _ in range(25):
        empty = tuple(h for h in range(1, 16) if rng.random() < rng.uniform(0.1, 0.8))
        for i in (0, 1, 7, 20, 40, 56):
            m = space[i]
            assert ex._boundary_cells(4, m, empty) == _lp_boundary_cells(4, m, empty), (m, empty)


def test_irls_agrees_where_the_mle_exists_its_coefficients_settle_and_elsewhere_they_run():
    """Not a tolerance on a kernel: with the MLE the coefficients stop; without, one grows."""
    rng = np.random.default_rng(11)
    seen = {True: 0, False: 0}
    for _ in range(60):
        cells = np.where(rng.random(7) < 0.35, 0, rng.poisson(40, 7) + 1)
        if (cells > 0).sum() < 2:
            continue
        t = [0, *cells]
        for m in ll.model_space(3):
            x = ll.design(3, m, range(1, 8))
            y = np.asarray(t[1:], dtype=float)
            with np.errstate(all="ignore"):
                short = ll._irls(x, y, np.zeros(7), None, 15)
                long = ll._irls(x, y, np.zeros(7), None, 40)
            if not (np.all(np.isfinite(short.beta)) and np.all(np.isfinite(long.beta))):
                continue
            grew = float(np.max(np.abs(long.beta)) - np.max(np.abs(short.beta)))
            exists = ex.mle_exists(t, m)
            seen[exists] += 1
            if exists:
                assert short.converged and abs(grew) < 1e-6, (t, m, grew)
            else:
                assert abs(grew) > 1.0, (t, m, grew)
    assert seen[True] > 50 and seen[False] > 50


def test_too_many_interactions_are_refused_as_the_estimator_refuses_them():
    with pytest.raises(ValueError, match="not identifiable"):
        ex.boundary_cells([0, 1, 1, 1], ((0, 1),))


def test_interior_estimator_equals_ll_bic_when_nothing_is_on_the_boundary():
    t = np.array([0, 40, 35, 60, 50, 22, 31, 90])
    a, b = ll.best_bic(t), ex.best_bic_interior(t)
    assert (a.point, a.lo, a.hi, a.detail["pairs"]) == (b.point, b.lo, b.hi, b.detail["pairs"])
    assert b.detail["boundary_models"] == [] and b.name == "ll_bic_interior"


@pytest.mark.parametrize("cap", [20, 60, 100, 400])
def test_interior_estimator_on_the_boundary_table_does_not_turn_on_the_step_cap(monkeypatch, cap):
    irls = ll._irls
    monkeypatch.setattr(ll, "_irls", lambda x, y, off, beta, max_iter: irls(x, y, off, beta, cap))
    est = ex.best_bic_interior(np.array(BOUNDARY))
    assert est.detail["pairs"] == [] and len(est.detail["boundary_models"]) == 7
    assert est.point == pytest.approx(726.3536, abs=1e-3) and (est.lo, est.hi) == (715.0, 739.0)


def test_it_does_not_hide_what_it_gives_up_on_the_boundary_table():
    """The model it can fit there fits badly: its BIC is far above the boundary model's."""
    est = ex.best_bic_interior(np.array(BOUNDARY))
    assert est.detail["bic"] > 1000


def test_with_every_model_on_the_boundary_there_is_no_estimate():
    est = ex.best_bic_interior(np.array([0, 0, 0, 12, 0, 0, 0, 30]))
    assert math.isinf(est.point) and est.lo == 42.0 and math.isinf(est.hi)
    assert est.detail["unbounded"] and len(est.detail["boundary_models"]) == 8


def test_extended_estimator_is_ll_bic_when_nothing_is_on_the_boundary():
    t = np.array([0, 40, 35, 60, 50, 22, 31, 90])
    a, b = ll.best_bic(t), ex.best_bic_extended(t)
    assert b.point == pytest.approx(a.point, abs=1e-8)
    assert (a.lo, a.hi, a.detail["pairs"]) == (b.lo, b.hi, b.detail["pairs"])
    assert b.detail["bic"] == pytest.approx(a.detail["bic"], abs=1e-8)
    assert b.detail["boundary_models"] == [] and b.detail["no_hidden_count"] == []
    assert b.detail["hidden_count_status"] == "finite"


@pytest.mark.parametrize("cap", [20, 60, 100, 400])
def test_extended_estimator_on_the_boundary_table_does_not_turn_on_the_step_cap(monkeypatch, cap):
    """`ll_bic` gives 823.50, 698 or nothing here as the cap moves (the test in
    test_loglinear.py). The extended fit of W1:W2 is on three cells and stops early."""
    irls = ll._irls
    steps = []

    def counted(x, y, off, beta, max_iter):
        steps.append(x.shape)
        return irls(x, y, off, beta, cap)

    monkeypatch.setattr(ll, "_irls", counted)
    est = ex.best_bic_extended(np.array(BOUNDARY))
    assert est.detail["pairs"] == [[0, 1]]
    assert est.point == pytest.approx(823.5017, abs=1e-3) and (est.lo, est.hi) == (789.0, 862.0)
    assert len(est.detail["boundary_models"]) == 7
    assert len(est.detail["no_hidden_count"]) == 3
    assert est.detail["nonconverged_models"] == [] and "nonconverged" not in est.detail
    # Independence on seven cells, W1:W2 on its three; no boundary cell was ever fitted.
    assert max(s[0] for s in steps) <= 7 and (3, 3) in steps


def test_extended_bic_is_ll_bic_s_and_the_rank_charge_is_an_option():
    # W1:W2 keeps cells 3, 4, 7 and fits them exactly: deviance 0, five coefficients.
    y = np.array([130.0, 279.0, 289.0])
    loglik = float(np.sum(y * np.log(y) - y) - sum(math.lgamma(v + 1) for v in y))
    est = ex.best_bic_extended(np.array(BOUNDARY))
    assert est.detail["bic"] == pytest.approx(-2 * loglik + 5 * math.log(698), abs=1e-6)
    assert est.detail["bic"] == pytest.approx(
        ll.best_bic(np.array(BOUNDARY)).detail["bic"], abs=1e-6
    )
    rank = ex.best_bic_extended(np.array(BOUNDARY), charge="rank")
    assert rank.detail["bic"] == pytest.approx(-2 * loglik + 3 * math.log(698), abs=1e-6)
    with pytest.raises(ValueError, match="charge"):
        ex.best_bic_extended(np.array(BOUNDARY), charge="aic")


def test_what_each_model_says_of_the_never_seen_cell_on_the_boundary_table():
    status = {m: ex.hidden_count_status(BOUNDARY, m) for m in ll.model_space(3)}
    assert status[()] == "finite" and status[((0, 1),)] == "finite"
    # Log 3 alone saw 279 and logs 1 and 2 never disagree: with W1:W3 or W2:W3 and no
    # W1:W2 the fit runs to where logs 1 and 2 see everything any log saw.
    assert status[((0, 2),)] == "zero" and status[((1, 2),)] == "zero"
    assert status[((0, 1), (0, 2))] == "none"


def test_a_log_that_saw_everything_gives_the_observed_count_and_an_interval():
    # Log 2 saw every action any log saw: no model gives the never-seen cell a finite positive fit.
    t = np.array([0, 0, 0, 51, 0, 0, 72, 68])
    assert {ex.hidden_count_status(t, m) for m in ll.model_space(3)} == {"zero", "none"}
    est = ex.best_bic_extended(t)
    assert est.point == 191.0 and est.lo == 191.0 and math.isfinite(est.hi)
    assert est.detail["hidden_count_status"] == "zero" and est.detail["z0"] == 0.0
    assert est.detail["no_hidden_count"] == [[[0, 1], [1, 2]], [[0, 1], [0, 2], [1, 2]]]


def test_the_profile_at_the_observed_count_is_the_limit_of_the_profile_above_it():
    t = np.array([0, 0, 0, 51, 0, 0, 72, 68])
    prof = ex._FaceProfile(t, (), "zero")
    assert prof(191) == pytest.approx(prof(191.0001), abs=1e-2)
    assert prof(191) > prof(192) > prof(193)


def test_where_the_hidden_count_is_finite_the_face_is_the_same_above_the_observed_count():
    rng = np.random.default_rng(3)
    seen = 0
    for _ in range(80):
        cells = np.where(rng.random(7) < 0.4, 0, rng.poisson(30, 7) + 1)
        t = [0, *(int(v) for v in cells)]
        for m in ll.model_space(3):
            if (cells > 0).sum() >= 2 and ex.hidden_count_status(t, m) == "finite":
                seen += 1
                above = ex._boundary_cells(3, m, ex._empty(t, 3), "positive")
                assert above == ex.boundary_cells(t, m)
    assert seen > 100


def test_with_no_model_that_says_anything_there_is_no_estimate():
    # No action was seen by two logs: nothing ties one log's catch rate to another's.
    est = ex.best_bic_extended(np.array([0, 65, 65, 0, 68, 0, 0, 0]))
    assert math.isinf(est.point) and est.lo == 198.0 and math.isinf(est.hi)
    assert est.detail["unbounded"] and len(est.detail["no_hidden_count"]) == 8


def test_when_every_log_saw_every_action_the_estimate_is_the_observed_count():
    est = ex.best_bic_extended(np.array([0, 0, 0, 0, 0, 0, 0, 30]))
    assert (est.point, est.lo, est.hi) == (30.0, 30.0, 30.0)
    assert est.detail["pairs"] == [] and est.detail["hidden_count_status"] == "zero"


def test_extended_estimator_with_no_action_seen_has_no_estimate():
    est = ex.best_bic_extended(np.zeros(8, dtype=int))
    assert math.isinf(est.point) and est.lo == 0.0


def test_the_face_is_exact_and_its_columns_are_independent():
    keep, cols, estimable = ex._face(3, ((0, 1),), BOUNDARY)
    assert keep == [3, 4, 7] and estimable
    x = ll.design(3, ((0, 1),), keep)[:, cols]
    assert np.linalg.matrix_rank(x) == len(cols) == 3
    assert ex._face(3, ((0, 1), (0, 2)), BOUNDARY)[2] is False


def test_the_registered_estimators_do_not_import_the_module():
    import lacuna.coverage
    import lacuna.thinning

    for mod in (ll, lacuna.coverage, lacuna.thinning):
        assert "existence" not in Path(mod.__file__).read_text()


RECORD = json.loads(FIXTURE.read_text())
SUMMARY = RECORD["summary"]


def _probe():
    import sys

    sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
    import boundary_existence_probe as probe

    return probe


def test_the_record_is_labelled_post_hoc_and_its_tables_are_the_script_s():
    probe = _probe()
    assert RECORD["post_hoc"] is True and "D145" in RECORD["what"]
    assert RECORD["seed"] == probe.SEED
    hard = [probe.BOUNDARY_TABLE, *probe.sparse_tables()]
    assert SUMMARY["hard_tables"]["tables"] == len(hard) == 201
    assert SUMMARY["hard_tables"]["with_a_boundary_model"] == sum(
        bool(ex.boundary_models(t)) for t in hard
    )


def test_the_record_read_the_committed_study5_artifact():
    import hashlib

    probe = _probe()
    assert RECORD["confirm_sha256"] == hashlib.sha256(probe.CONFIRM.read_bytes()).hexdigest()
    tables, truth = probe.study5_tables()
    assert SUMMARY["study5_tables"]["tables"] == len(tables) == len(truth) == 772
    assert SUMMARY["study5_tables"]["with_a_boundary_model"] == sum(
        bool(ex.boundary_models(t)) for t in tables
    )


def test_in_the_record_no_fit_failed_to_converge_where_the_mle_exists():
    assert SUMMARY["nonconverged_ll_bic_fits_recorded"] > 1000
    assert SUMMARY["of_them_where_the_mle_exists"] == 0
    assert SUMMARY["nonconverged_ll_bic_extended_fits_recorded"] == 0


def test_in_the_record_ll_bic_moves_with_the_stack_and_the_exact_rules_do_not():
    assert len(SUMMARY["kernels_run"]) >= 2
    for key in (
        "estimate_differs_across_kernels_or_caps",
        "estimate_differs_across_kernels_at_the_shipped_cap",
    ):
        moved = SUMMARY["hard_tables"][key]
        assert len(moved["ll_bic"]) > 0
        assert moved["ll_bic_interior"] == [] and moved["ll_bic_extended"] == []
    assert 0 in SUMMARY["hard_tables"]["estimate_differs_across_kernels_or_caps"]["ll_bic"]
    s5 = SUMMARY["study5_tables"]["estimate_differs_across_kernels_at_the_shipped_cap"]
    assert s5["ll_bic_extended"] == []


def test_on_study5_s_tables_the_extended_rule_is_ll_bic_except_where_ll_bic_has_no_upper_end():
    s5 = SUMMARY["study5_tables"]
    unbounded = s5["tables"] - s5["interval_bounded_first_interpreter"]["ll_bic"]
    assert s5["interval_bounded_first_interpreter"]["ll_bic_extended"] == s5["tables"]
    assert s5["ll_bic_extended_equals_ll_bic_first_interpreter"] == s5["tables"] - unbounded
    assert s5["where_ll_bic_is_unbounded_ll_bic_extended_holds_the_true_count"][1] == unbounded
    held = s5["interval_holds_the_true_count_first_interpreter"]
    # The rank charge, tried first, holds the true count less often than either.
    assert s5["charge_rank_in_this_process"]["interval_holds_the_true_count"] < min(
        held["ll_bic"], held["ll_bic_extended"]
    )


def test_the_recorded_study5_count_for_the_extended_rule_is_recomputed_here():
    """`ll_bic_extended` on every 8th study-5 table, on this machine, against the rows
    the same rule gives with the rank charge switched: the default is not the rank one,
    and it holds the plane's true count as often as recorded on this sample or the
    record is not this code's."""
    probe = _probe()
    tables, truth = probe.study5_tables()
    idx = range(0, len(tables), 8)
    ests = [ex.best_bic_extended(np.array(tables[i])) for i in idx]
    assert all(e.bounded for e in ests)
    held = sum(e.covers(truth[i]) for e, i in zip(ests, idx, strict=True))
    assert held == RECORD["study5_every_8th_table"]["ll_bic_extended_holds_the_true_count"]
    assert [round(e.lo) for e in ests] == RECORD["study5_every_8th_table"]["lo"]
    assert [round(e.hi) for e in ests] == RECORD["study5_every_8th_table"]["hi"]


def test_the_older_kernel_record_names_only_boundary_models_as_not_converged():
    old = json.loads((FIXTURE.parent / "boundary_kernels.json").read_text())
    boundary = {tuple(map(tuple, m)) for m in ex.boundary_models(old["table"])}
    names = [
        tuple(map(tuple, m))
        for r in old["runs"]
        for c in r["caps"]
        for m in c["nonconverged_models"]
    ]
    assert len(names) == 76 and all(m in boundary for m in names)
