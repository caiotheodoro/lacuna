"""`fit_check.sa_hom_fit`: the arithmetic, the edges, and that it never touches the estimate."""

import math

import numpy as np
import pytest

from lacuna.estimators import fit_check
from lacuna.estimators.sa_hom import sa_hom


def _g2_by_iteration(t):
    """Quasi-independence of {no log, first, second, both} by {state no, state yes} with
    the cell (no log, state no) missing, fitted by iterative scaling: the long way round."""
    obs = np.array([[np.nan, t[4]], [t[1], t[5]], [t[2], t[6]], [t[3], t[7]]], float)
    mask = ~np.isnan(obs)
    o = np.where(mask, obs, 0)
    a, b = np.ones(4), np.ones(2)
    for _ in range(500):
        a = o.sum(1) / (b * mask).sum(1)
        b = o.sum(0) / (a[:, None] * mask).sum(0)
    fit = np.outer(a, b) * mask
    with np.errstate(divide="ignore", invalid="ignore"):
        return 2 * np.where((o > 0) & mask, o * np.log(o / fit), 0).sum()


def test_it_is_the_deviance_of_the_estimators_model_on_the_cells_seen():
    rng = np.random.default_rng(7)
    for _ in range(50):
        t = [0, *rng.integers(1, 80, size=7)]
        got = fit_check.sa_hom_fit(t)
        assert got.df == 2
        assert got.g2 == pytest.approx(_g2_by_iteration(t), abs=1e-8)
        assert got.p_value == pytest.approx(math.exp(-got.g2 / 2))
        assert got.fires == (got.g2 > fit_check.THRESHOLD)


def test_the_threshold_is_the_095_point_of_chi_square_at_2_df():
    assert fit_check.THRESHOLD == pytest.approx(5.991464547107979)


def test_equal_shares_are_quiet_and_unequal_ones_fire():
    quiet = fit_check.sa_hom_fit([0, 20, 20, 40, 9, 30, 30, 60])
    assert quiet.g2 == pytest.approx(0.0, abs=1e-9) and quiet.fires is False
    loud = fit_check.sa_hom_fit([0, 40, 40, 20, 9, 10, 10, 80])
    assert loud.fires is True and loud.p_value < 1e-6
    assert loud.shown_share == {"first_log_only": 0.2, "second_log_only": 0.2, "both_logs": 0.8}


def test_the_state_only_cell_and_cell_zero_do_not_move_it():
    a = fit_check.sa_hom_fit([0, 12, 7, 30, 5, 9, 11, 41])
    b = fit_check.sa_hom_fit([999, 12, 7, 30, 500, 9, 11, 41])
    assert a.g2 == b.g2


def test_an_empty_group_costs_a_degree_of_freedom():
    c = fit_check.sa_hom_fit([0, 0, 10, 30, 4, 0, 25, 31])
    assert c.df == 1 and c.threshold == pytest.approx(3.841458820694124)
    assert c.p_value == pytest.approx(math.erfc(math.sqrt(c.g2 / 2)))


@pytest.mark.parametrize(
    "table",
    [
        [0, 0, 0, 124, 0, 0, 0, 176],  # only "both logs": study 6S's unstressed runs
        [0, 0, 0, 0, 5, 0, 0, 0],
        [0, 3, 4, 5, 0, 0, 0, 0],  # the state shows none
        [0, 0, 0, 0, 0, 3, 4, 5],  # the state shows all
        [0] * 8,
    ],
)
def test_with_nothing_to_compare_it_does_not_fire_and_says_why(table):
    c = fit_check.sa_hom_fit(table)
    assert c.fires is None and c.g2 is None and c.reason
    assert c.as_dict()["fires"] is None


def test_it_refuses_a_table_that_is_not_three_witnesses():
    with pytest.raises(ValueError):
        fit_check.sa_hom_fit([0, 1, 2, 3])
    with pytest.raises(ValueError):
        fit_check.sa_hom_fit([0, 1, 2, 3, -1, 5, 6, 7])


def test_the_estimate_is_the_same_whether_or_not_the_check_is_run():
    t = np.array([0, 40, 40, 20, 9, 10, 10, 80])
    before = sa_hom(t, [t])
    fit_check.sa_hom_fit(t)
    after = sa_hom(t, [t])
    assert (before.point, before.lo, before.hi) == (after.point, after.lo, after.hi)
