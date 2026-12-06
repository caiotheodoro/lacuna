"""The small public API, its numerical gate, fixture and cluster bootstrap (D154)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

import lacuna
from lacuna.estimators import Estimate
from lacuna.public import count_table, estimate_table, load_fixture
from lacuna.uncertainty import cluster_bootstrap

BOUNDARY = [0, 0, 0, 130, 279, 0, 0, 289]
INTERIOR = [0, 40, 35, 60, 50, 22, 31, 90]
CLUSTERS = [
    [0, 15, 12, 20, 18, 8, 10, 30],
    [0, 13, 11, 20, 16, 7, 11, 30],
    [0, 12, 12, 20, 16, 7, 10, 30],
]


def test_count_table_validation_is_strict():
    assert count_table(INTERIOR).dtype == np.int64
    with pytest.raises(ValueError, match="never-observed"):
        count_table([1, 0, 0, 4])
    with pytest.raises(ValueError, match="whole"):
        count_table([0, 1.5, 0, 4])
    with pytest.raises(ValueError, match="power of two"):
        count_table([0, 1, 2])
    with pytest.raises(ValueError, match="outside the public API"):
        count_table(np.zeros(2**6, dtype=int))


def test_count_table_rejects_int64_overflow_without_rounding_the_input():
    """Adversarial regression: float(2**63) must not cast around to a negative count."""
    for value in (float(2**63), 2**63, np.float64(2**63)):
        with pytest.raises(ValueError, match="fit in int64"):
            count_table([0, value, 0, 0])
    exact_max = count_table([0, np.iinfo(np.int64).max, 0, 0])
    assert exact_max[1] == np.iinfo(np.int64).max
    with pytest.raises(ValueError, match="fit in int64"):
        count_table([0, np.iinfo(np.int64).max + 1, 0, 0])
    with pytest.raises(ValueError, match="totals must fit in int64"):
        count_table([0, np.iinfo(np.int64).max, 1, 0])


def test_cluster_bootstrap_count_validation_has_the_same_int64_boundary():
    tables = [[0, float(2**63), 0, 0], [0, 1, 0, 0]]
    with pytest.raises(ValueError, match="fit in int64"):
        cluster_bootstrap(tables, lambda counts: 1.0, reps=20)
    overflowing_resample = [[0, np.iinfo(np.int64).max, 0, 0], [0, 0, 0, 0]]
    with pytest.raises(ValueError, match="resampled count totals"):
        cluster_bootstrap(overflowing_resample, lambda counts: 1.0, reps=20)


def test_default_estimate_uses_the_boundary_aware_path():
    est = estimate_table(BOUNDARY)
    assert est.name == "ll_bic_extended"
    assert est.detail["pairs"] == [[0, 1]]
    assert est.point == pytest.approx(823.5017, abs=1e-3)
    assert (est.lo, est.hi) == (789.0, 862.0)
    assert est.detail["public_api"] == {
        "version": 1,
        "estimator": "ll_bic_extended",
        "post_hoc_to_registrations": True,
    }
    assert est.detail["numeric_gate"]["ok"] is True
    assert "not bitwise-portable" in est.detail["numerics_scope"]


def test_legacy_path_is_explicit_and_carries_the_warning():
    est = estimate_table(INTERIOR, "ll_bic")
    assert est.name == "ll_bic"
    assert "floating-point convergence" in est.detail["numerical_warning"]
    extended = estimate_table(INTERIOR)
    assert est.point == pytest.approx(extended.point, abs=1e-8)


def test_a_failed_numeric_gate_refuses_instead_of_printing_a_plausible_number(monkeypatch):
    import lacuna.public as public

    monkeypatch.setattr(
        public,
        "validate_numerics",
        lambda: {"ok": False, "checks": {"planted": False}, "toolchain": {}},
    )
    est = estimate_table(BOUNDARY)
    assert est.name == "numeric_gate_refusal"
    assert math.isinf(est.point) and math.isinf(est.hi)
    assert est.detail["numeric_gate"] == {"ok": False, "checks": {"planted": False}}


def test_an_estimator_extension_is_a_callable_with_a_checked_contract():
    def union_only(counts):
        n = int(counts[1:].sum())
        return Estimate("union_extension", n, float(n), float(n), float(n))

    est = estimate_table(BOUNDARY, union_only)
    assert est.name == "union_extension"
    assert est.point == est.lo == est.hi == 698.0
    assert est.detail["public_api"]["estimator"] == "callable"

    def wrong_n(counts):
        return Estimate("wrong", 1, 1.0, 1.0, 1.0)

    with pytest.raises(ValueError, match="wrong observed count"):
        estimate_table(BOUNDARY, wrong_n)

    def below_floor(counts):
        n = int(counts[1:].sum())
        return Estimate("below_floor", n, float(n - 1), float(n - 1), float(n))

    with pytest.raises(ValueError, match="fewer actions than were observed"):
        estimate_table(BOUNDARY, below_floor)
    with pytest.raises(ValueError, match="must return"):
        estimate_table(BOUNDARY, lambda counts: 3)


def test_extension_pseudo_numeric_strings_and_float_objects_are_rejected():
    """Adversarial regression: temporary float convertibility is not a valid contract."""
    n = sum(BOUNDARY)

    def stringy(counts):
        return Estimate("stringy", n, str(n), str(n), str(n))

    with pytest.raises(ValueError, match="non-numeric"):
        estimate_table(BOUNDARY, stringy)

    class PseudoFloat:
        def __float__(self):
            return float(n)

    def pseudo(counts):
        value = PseudoFloat()
        return Estimate("pseudo", n, value, value, value)

    with pytest.raises(ValueError, match="non-numeric"):
        estimate_table(BOUNDARY, pseudo)


def test_extension_numpy_scalars_are_normalised_so_result_arithmetic_works():
    def numpy_scalar(counts):
        n = int(counts[1:].sum())
        return Estimate(
            "numpy_scalar",
            np.int64(n),
            np.float64(n),
            np.float64(n),
            np.float64(n),
        )

    est = estimate_table(BOUNDARY, numpy_scalar)
    assert type(est.n_observed) is int
    assert type(est.point) is float and type(est.lo) is float and type(est.hi) is float
    assert est.width == 0.0 and est.covers(698)


def test_numeric_gate_checks_embedded_in_estimates_do_not_share_cached_state():
    """Adversarial regression: mutating one Estimate must not rewrite later results."""
    first = estimate_table(BOUNDARY)
    first.detail["numeric_gate"]["checks"]["reference_estimate_within_tolerance"] = False
    second = estimate_table(INTERIOR)
    report = lacuna.numerical_report()
    assert second.detail["numeric_gate"]["checks"]["reference_estimate_within_tolerance"] is True
    assert report["checks"]["reference_estimate_within_tolerance"] is True


def test_packaged_fixture_is_versioned_synthetic_and_internally_consistent():
    doc = load_fixture()
    assert doc["schema"] == "lacuna.public-fixture/v1" and doc["fixture_version"] == 1
    assert doc["synthetic"] is True
    interior = np.array(doc["tables"]["interior"]["counts"])
    clusters = np.array(doc["clusters"]["three_sessions"]["tables"])
    assert np.array_equal(clusters.sum(axis=0), interior)
    assert np.array_equal(doc["tables"]["boundary"]["counts"], BOUNDARY)
    with pytest.raises(ValueError, match="only public fixture"):
        load_fixture("other")


def test_fixture_loader_refuses_a_cluster_that_does_not_sum_to_its_target(tmp_path, monkeypatch):
    import json

    import lacuna.public as public

    doc = load_fixture()
    doc["clusters"]["three_sessions"]["tables"][0][1] += 1
    fixture_dir = tmp_path / "fixtures" / "v1"
    fixture_dir.mkdir(parents=True)
    (fixture_dir / "three-witness-tables.json").write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(public.resources, "files", lambda package: tmp_path)
    with pytest.raises(ValueError, match="does not sum to interior"):
        load_fixture()


def test_cluster_bootstrap_is_reproducible_and_reports_its_scope():
    def total(counts):
        return float(counts[1:].sum())

    a = cluster_bootstrap(CLUSTERS, total, reps=100, seed=7)
    b = cluster_bootstrap(CLUSTERS, total, reps=100, seed=7)
    assert a == b
    assert a.point == 328.0
    assert a.clusters == 3 and a.finite_draws == 100 and a.nonfinite_draws == 0
    assert a.lo <= a.point <= a.hi
    assert "point statistic only" in a.scope


def test_cluster_bootstrap_uses_whole_clusters_and_counts_nonfinite_draws():
    tables = [
        [0, 10, 0, 0],
        [0, 0, 0, 0],
        [0, 0, 20, 0],
    ]
    seen = []

    def statistic(counts):
        seen.append(tuple(int(x) for x in counts))
        return math.inf if counts[1] == 0 else float(counts.sum())

    out = cluster_bootstrap(tables, statistic, reps=30, seed=2)
    assert out.finite_draws + out.nonfinite_draws == 30
    assert out.lo is None and out.hi is None
    assert out.interval_status == "refused-nonfinite-statistic"
    assert out.nonfinite_mass == pytest.approx(out.nonfinite_draws / 30)
    # A pooled bootstrap table is the sum of three rows with replacement. No row is split:
    # each nonzero cell total is a sum of multiples of 10 or 20 from the original rows.
    for table in seen[1:]:
        assert table[1] % 10 == 0 and table[2] % 20 == 0


def test_cluster_bootstrap_fails_closed_when_nonfinite_mass_is_the_tail_case():
    """Adversarial regression: no finite nominal interval conditional on finite draws."""
    tables = [
        [0, 10, 0, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ]

    def unbounded_when_present(counts):
        return math.inf if counts[1] else 1.0

    out = cluster_bootstrap(tables, unbounded_when_present, reps=100, seed=4)
    assert out.point is None
    assert out.lo is None and out.hi is None
    assert out.nonfinite_draws > 0
    assert out.nonfinite_mass == pytest.approx(out.nonfinite_draws / 100)
    assert out.interval_status == "refused-nonfinite-statistic"
    assert "finite remainder" in out.scope


def test_cluster_bootstrap_rejects_a_pseudo_numeric_statistic_string():
    with pytest.raises(ValueError, match="real number"):
        cluster_bootstrap(CLUSTERS[:2], lambda counts: "328", reps=20)


def test_cluster_bootstrap_refuses_one_cluster_and_a_nonzero_never_seen_cell():
    with pytest.raises(ValueError, match="at least two"):
        cluster_bootstrap([CLUSTERS[0]], lambda t: 1.0, reps=20)
    bad = [[1, 1, 0, 0], [0, 1, 0, 0]]
    with pytest.raises(ValueError, match="never-observed"):
        cluster_bootstrap(bad, lambda t: 1.0, reps=20)


def test_the_top_level_cluster_bootstrap_default_uses_the_gated_stable_point():
    out = lacuna.cluster_bootstrap_point(CLUSTERS, reps=20, seed=0)
    assert out.statistic_name == "stable_point"
    assert out.finite_draws == 20 and out.nonfinite_draws == 0
    assert out.point is not None and out.lo <= out.point <= out.hi
    assert "estimator/profile uncertainty is not included" in out.scope


def test_estimate_is_a_stable_top_level_extension_type_and_the_recipe_uses_it():
    assert lacuna.Estimate is Estimate
    assert "Estimate" in lacuna.__all__
    text = Path("docs/EXTENSIONS.md").read_text(encoding="utf-8")
    assert "from lacuna.estimators import Estimate" not in text
    assert "lacuna.Estimate" in text


def test_public_names_are_exported_at_the_top_level():
    assert lacuna.API_VERSION == 1
    assert lacuna.estimate_table is estimate_table
    report = lacuna.numerical_report()
    assert report["ok"] is True and "toolchain" in report
    report["ok"] = False
    assert lacuna.numerical_report()["ok"] is True  # a copy, not the cached mutable report
    assert {
        "API_VERSION",
        "estimate_table",
        "cluster_bootstrap_point",
        "load_fixture",
        "numerical_report",
    } <= set(lacuna.__all__)
