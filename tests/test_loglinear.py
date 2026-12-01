"""The estimator against answers that are known without it.

Rcapture is the reference in tests/test_r_crosscheck.py (committed artifact
artifacts/robustness/r-crosscheck.json, docs/DECISIONS.md D1). These are
stronger where they apply and need no R: closed forms that any correct
log-linear fit must reproduce exactly, and statsmodels for the IRLS itself.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from lacuna.estimators import loglinear as ll


def test_two_witness_independence_is_lincoln_petersen():
    # h=1 seen by W0 only, h=2 by W1 only, h=3 by both.
    counts = np.array([0, 40, 25, 60])
    n1, n2, m = 40 + 60, 25 + 60, 60
    est = ll.independence(counts)
    assert est.point == pytest.approx(n1 * n2 / m, rel=1e-9)


def test_three_witness_all_pairs_matches_closed_form():
    # With all three pairs the model is saturated on the 7 observed cells and
    # the missing cell is z111 z100 z010 z001 / (z110 z101 z011).
    counts = np.array([0, 31, 22, 40, 17, 28, 19, 55])
    z100, z010, z110, z001, z101, z011, z111 = (counts[h] for h in (1, 2, 3, 4, 5, 6, 7))
    want = z111 * z100 * z010 * z001 / (z110 * z101 * z011)
    fit = ll.fit_conditional(counts, ll.all_pairs(3))
    assert fit.z0 == pytest.approx(want, rel=1e-8)


def test_model_space_excludes_unidentifiable_models():
    assert ll.model_space(2) == [()]
    assert len(ll.model_space(3)) == 8
    assert len(ll.model_space(4)) == 64


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_irls_matches_statsmodels(seed):
    sm = pytest.importorskip("statsmodels.api")
    rng = np.random.default_rng(seed)
    counts = np.concatenate([[0], rng.integers(0, 60, size=15)])
    pairs = ((0, 1), (2, 3), (1, 3))
    x = ll.design(4, pairs, range(1, 16))
    y = counts[1:].astype(float)
    ours = ll.fit_poisson(x, y)
    ref = sm.GLM(y, x, family=sm.families.Poisson()).fit()
    assert ours.converged
    assert ours.loglik == pytest.approx(ref.llf, rel=1e-8)
    np.testing.assert_allclose(ours.mu, ref.mu, rtol=1e-6)


@pytest.mark.parametrize("counts", [[0, 40, 25, 60], [0, 13, 7, 5], [0, 100, 80, 30]])
def test_two_witness_profile_is_the_product_binomial_likelihood(counts):
    # Independence with K=2 profiles to a closed form: capture rates n_j / N.
    counts = np.array(counts)
    n1, n2, n = counts[1] + counts[3], counts[2] + counts[3], counts[1:].sum()

    def ref(big_n):
        out = math.lgamma(big_n + 1) - math.lgamma(big_n - n + 1)
        for nj in (n1, n2):
            q = nj / big_n
            out += nj * math.log(q) + (big_n - nj) * math.log(1 - q)
        return out

    prof = ll.Profile(counts, ())
    for big_n in range(n + 1, 3 * n):
        assert prof(big_n) - prof(n + 1) == pytest.approx(ref(big_n) - ref(n + 1), abs=1e-8)


def test_profile_interval_brackets_point_and_unconditional_mle():
    counts = np.array([0, 50, 30, 45, 20, 35, 15, 60])
    for pairs in ll.model_space(3):
        est = ll._single(counts, pairs, "x")
        if not est.bounded:
            continue
        mle, _ = ll.Profile(counts, pairs).maximise(est.point)
        assert est.lo <= min(mle, est.point) <= max(mle, est.point) <= est.hi


def test_no_overlap_is_unbounded_not_a_number():
    # Two witnesses that never saw the same action: Lincoln-Petersen divides by 0.
    counts = np.array([0, 40, 25, 0])
    est = ll.independence(counts)
    assert est.hi == math.inf
    assert est.covers(10_000)


def test_maximise_stops_at_the_cap_when_likelihood_keeps_rising():
    counts = np.array([0, 40, 25, 0])
    prof = ll.Profile(counts, ())
    mle, _ = prof.maximise(70)
    assert mle == ll.CAP_RATIO * 65
    assert len(prof._cache) < 200  # exponential search, not a walk to the cap


def test_average_without_overlap_is_unbounded():
    est = ll.averaged(np.array([0, 40, 25, 0]))
    assert est.hi == math.inf
    assert est.detail["unbounded_weight"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    "obs",
    [
        # From the first sweep (l0_auditor_copies_trace, true N=200). A warm
        # start underflowed mu to 0 and NaN reached the mixture: points 280, 3930.
        [0, 5, 1, 11, 1, 8, 2, 13, 0, 20, 0, 38, 0, 33, 0, 67],
        [0, 6, 1, 11, 1, 4, 1, 13, 0, 16, 0, 56, 0, 36, 0, 54],
    ],
)
def test_average_survives_sparse_k4_tables(obs):
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        est = ll.averaged(np.array(obs))
    assert est.lo <= 200 <= est.hi
    assert est.hi - est.lo < 20


def test_average_weights_sum_to_one_and_interval_is_ordered():
    counts = np.array([0, 50, 30, 45, 20, 35, 15, 60])
    est = ll.averaged(counts)
    assert sum(est.detail["weights"]) == pytest.approx(1.0)
    assert est.n_observed <= est.lo <= est.point <= est.hi


def test_long_tailed_model_keeps_its_shape_in_the_average():
    # Review finding: a model peaking at 38 with a 95% interval (36, 69) was
    # sent wholly to +inf because its 1e-5 interval reached the cap.
    est = ll.averaged(np.array([0, 11, 1, 2, 9, 6, 6, 1]))
    assert est.point < 60
    assert 0 <= est.detail["unbounded_weight"] < 1


def test_profile_refuses_an_unconverged_fit(monkeypatch):
    real = ll._irls

    def stalled(x, y, off, beta, max_iter):
        return real(x, y, off, beta, 1)

    monkeypatch.setattr(ll, "_irls", stalled)
    with pytest.raises(ll.ConvergenceError):
        ll.Profile(np.array([0, 50, 30, 45, 20, 35, 15, 60]), ((0, 1),))(300)
    assert not ll.fit_conditional(np.array([0, 50, 30, 45, 20, 35, 15, 60]), ((0, 1),)).converged


def test_dispersion_is_about_one_for_poisson_cells_and_floored():
    from lacuna.estimators.loglinear import dispersion

    rng = np.random.default_rng(3)
    p = np.array([0.6, 0.5, 0.4])
    phis = []
    for _ in range(200):
        h = rng.random((2000, 3)) < p
        codes = (h * (1 << np.arange(3))).sum(axis=1)
        t = np.bincount(codes, minlength=8)
        t[0] = 0
        phis.append(dispersion(t, ()))
    assert min(phis) >= 1.0
    # Independent capture: X^2/df has mean 1 before flooring, so the floored
    # mean sits a little above 1 and well below any burst-induced value.
    assert 1.0 <= float(np.mean(phis)) < 1.6


def test_quasi_interval_contains_the_plain_interval():
    from lacuna.estimators.loglinear import best_bic, quasi_bic, quasi_independence

    t = np.array([0, 40, 35, 12, 30, 10, 9, 4])  # overdispersed-looking table
    plain, qp = best_bic(t), quasi_bic(t)
    assert qp.point == plain.point
    assert qp.lo <= plain.lo and qp.hi >= plain.hi
    assert qp.detail["phi"] >= 1.0
    qi = quasi_independence(t)
    assert qi.lo <= qi.point <= qi.hi


def _episode_tables(rng, n_eps, size, p, burst=0):
    out = []
    for _ in range(n_eps):
        q = np.array(p, dtype=float)
        if burst:
            # One shared shock per episode: a whole episode's capture shifts.
            q = np.clip(q + rng.normal(0, burst, 3), 0.05, 0.95)
        h = rng.random((size, 3)) < q
        t = np.bincount((h * (1 << np.arange(3))).sum(axis=1), minlength=8)
        t[0] = 0
        out.append(t)
    return out


def test_homogeneity_dispersion_is_near_one_without_clustering_and_rises_with_it():
    from lacuna.estimators.loglinear import homogeneity_dispersion

    rng = np.random.default_rng(5)
    calm = [
        homogeneity_dispersion(_episode_tables(rng, 20, 60, [0.5, 0.5, 0.6])) for _ in range(50)
    ]
    shaken = [
        homogeneity_dispersion(_episode_tables(rng, 20, 60, [0.5, 0.5, 0.6], burst=0.2))
        for _ in range(50)
    ]
    assert 1.0 <= float(np.mean(calm)) < 1.3
    assert float(np.mean(shaken)) > 2 * float(np.mean(calm))


def test_bic_episodes_keeps_bic_model_and_never_narrows():
    from lacuna.estimators.loglinear import best_bic, bic_episodes

    rng = np.random.default_rng(9)
    for burst in (0.0, 0.2):
        ts = _episode_tables(rng, 20, 80, [0.6, 0.5, 0.4], burst=burst)
        a, b = best_bic(np.sum(ts, axis=0)), bic_episodes(ts)
        assert b.point == a.point  # same model, same point
        assert b.lo <= a.lo and b.hi >= a.hi  # phi >= 1 only widens


def test_quasi_bic_is_minus_2loglik_over_phi_plus_p_log_n():
    import math

    from lacuna.estimators.loglinear import (
        fit_conditional,
        homogeneity_dispersion,
        model_space,
        quasi_bic_episodes,
    )

    rng = np.random.default_rng(2)
    ts = _episode_tables(rng, 20, 80, [0.6, 0.5, 0.4], burst=0.25)
    pooled = np.sum(ts, axis=0)
    n = int(pooled[1:].sum())
    phi = homogeneity_dispersion(ts)
    fits = [fit_conditional(pooled, m) for m in model_space(3)]

    def qbic(f):
        p = 1 + 3 + len(f.pairs)
        m2ll = f.bic - p * math.log(n)
        return m2ll / phi + p * math.log(n)

    want = min(fits, key=qbic).pairs
    assert [tuple(x) for x in quasi_bic_episodes(ts).detail["pairs"]] == [tuple(x) for x in want]


# --- a choice that turns on whether a boundary fit converged (D121, D142) -----------

# A replicate of the thinning replay: W1 and W2 never both miss W3's actions, four cells
# are empty, and the fit with the W1:W2 term alone needs 86 IRLS steps of the 100 allowed
# on the stack CI runs. On another numerical stack it needs more than 100 (D121).
BOUNDARY = np.array([0, 0, 0, 130, 279, 0, 0, 289])
W1W2 = ((0, 1),)


_IRLS = ll._irls


def _capped(monkeypatch, cap: int) -> None:
    monkeypatch.setattr(ll, "_irls", lambda x, y, off, beta, max_iter: _IRLS(x, y, off, beta, cap))


def test_best_bic_names_the_models_it_could_not_fit():
    est = ll.best_bic(np.array([0, 50, 30, 45, 20, 35, 15, 60]))
    assert est.detail["nonconverged_models"] == []  # no empty cell, every fit converges
    est = ll.best_bic(BOUNDARY)
    dropped = est.detail["nonconverged_models"]
    fits = {m: ll.fit_conditional(BOUNDARY, m) for m in ll.model_space(3)}
    assert dropped == [[list(p) for p in m] for m, f in fits.items() if not f.converged]
    assert [list(p) for p in est.detail["pairs"]] not in dropped  # the chosen one was fitted
    assert all(math.isinf(fits[tuple(tuple(p) for p in m)].bic) for m in dropped)


def _held(selected, dropped, point, lo, hi) -> None:
    """What holds of `best_bic` on BOUNDARY whichever fits converged.

    Which fits converge there depends on the BLAS kernel the CPU gets (D121, D143), so
    nothing below names a step count or says which models are lost. The model chosen was
    fitted. If W1:W2 was fitted it is the one chosen and the estimate is 823.50. If it
    was not, the detail names it, and the estimate is another model's or none.
    """
    assert selected not in dropped
    if [[0, 1]] in dropped:
        assert selected != [[0, 1]]
        assert point is None or abs(point - 823.50) > 0.01
    else:
        assert selected == [[0, 1]]
        assert point == pytest.approx(823.50, abs=0.01)
        assert hi is not None and lo < point < hi
    if point is None:  # no estimate: the interval has no upper end and starts at the union
        assert hi is None and lo == float(BOUNDARY.sum())


def _finite(v: float) -> float | None:
    return float(v) if math.isfinite(v) else None


@pytest.mark.parametrize("cap", [None, 20, 60, 85, 100, 400])
def test_on_the_boundary_table_the_choice_turns_on_one_fit_converging(monkeypatch, cap):
    """The estimate is W1:W2's when that fit converges and is not when it does not.

    Nothing here repairs that (D121 leaves the repair to the owner). The caps are there
    to move which fits converge; what each cap gives is the kernel's and is not asserted
    (it was, and the test failed on a hosted runner: D143). `None` is the estimator as
    shipped. Whatever is lost is named in the detail, so the flip is never silent.
    """
    if cap is not None:
        _capped(monkeypatch, cap)
    est = ll.best_bic(BOUNDARY)
    dropped = est.detail["nonconverged_models"]
    fits = {m: ll.fit_conditional(BOUNDARY, m) for m in ll.model_space(3)}
    assert dropped == [[list(p) for p in m] for m, f in fits.items() if not f.converged]
    assert all(math.isinf(fits[tuple(tuple(p) for p in m)].bic) for m in dropped)
    fitted = [f for f in fits.values() if f.converged]
    assert fitted, "no model converged: nothing below applies"
    assert tuple(map(tuple, est.detail["pairs"])) == min(fitted, key=lambda f: f.bic).pairs
    _held(
        [list(p) for p in est.detail["pairs"]],
        dropped,
        _finite(est.point),
        est.lo,
        _finite(est.hi),
    )


def test_a_lost_w1w2_fit_is_named_and_moves_the_estimate(monkeypatch):
    """The branch where W1:W2 is lost, made to happen on any kernel.

    The fit of W1:W2 is reported as not converged by the test itself, not by a step
    count, so this runs the same on every machine. The other fits are the machine's.
    """
    real = ll.fit_conditional

    def lose_w1w2(counts, pairs):
        if tuple(pairs) == W1W2:
            return ll.ConditionalFit(pairs, int(counts[1:].sum()), math.nan, math.inf, False)
        return real(counts, pairs)

    monkeypatch.setattr(ll, "fit_conditional", lose_w1w2)
    est = ll.best_bic(BOUNDARY)
    assert [[0, 1]] in est.detail["nonconverged_models"]
    assert [list(p) for p in est.detail["pairs"]] != [[0, 1]]
    assert [list(p) for p in est.detail["pairs"]] not in est.detail["nonconverged_models"]
    assert not (math.isfinite(est.point) and abs(est.point - 823.50) <= 0.01)


KERNELS = json.loads(
    (Path(__file__).parent / "fixtures" / "repro" / "boundary_kernels.json").read_text()
)


def test_the_recorded_kernels_disagree_on_the_boundary_table_and_each_obeys_the_invariants():
    """tests/fixtures/repro/boundary_kernels.json: one machine, each kernel it could run.

    The record is what D143 quotes. Its rows are not compared with this machine's fits.
    They are held to the same invariants as the live test, and to showing what the entry
    says they show: at one step cap, kernels differ in which fits converge and in whether
    there is an estimate; and no step cap fits all eight models on every kernel.
    """
    assert KERNELS["table"] == BOUNDARY.tolist()
    runs = KERNELS["runs"]
    assert len({r["blas_kernel"] for r in runs}) >= 3
    for r in runs:
        for c in r["caps"]:
            _held(c["selected"], c["nonconverged_models"], c["point"], c["lo"], c["hi"])
    by_cap: dict = {}
    for r in runs:
        for c in r["caps"]:
            by_cap.setdefault(c["irls_step_cap"], []).append(c)
    assert len({len(c["nonconverged_models"]) for c in by_cap[85]}) >= 3
    assert {c["point"] for c in by_cap[85]} == {None, 823.5}
    # The estimator as shipped (cap None) gives 823.5 on each recorded kernel, by fitting
    # W1:W2 within its cap on each; the hosted runner's kernel is not among them.
    assert {c["point"] for c in by_cap[None]} == {823.5}
    for cap, rows in by_cap.items():
        assert any(c["nonconverged_models"] for c in rows), cap
