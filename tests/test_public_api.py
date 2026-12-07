"""The small public API, its numerical gate, fixture and cluster bootstrap (D154)."""

from __future__ import annotations

import math
import warnings
from fractions import Fraction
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


def test_count_table_numpy_float16_object_scalar_validation_is_warning_clean():
    """Adversarial regression: object-array numpy scalars use exact ratios, not mixed casts."""
    counts = np.array([0, np.float16(1), 0, 0], dtype=object)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        arr = count_table(counts)
    assert arr.dtype == np.int64 and arr.tolist() == [0, 1, 0, 0]


def test_cluster_bootstrap_count_validation_has_the_same_int64_boundary():
    tables = [[0, float(2**63), 0, 0], [0, 1, 0, 0]]
    with pytest.raises(ValueError, match="fit in int64"):
        cluster_bootstrap(tables, lambda counts: 1.0, reps=20)
    overflowing_resample = [[0, np.iinfo(np.int64).max, 0, 0], [0, 0, 0, 0]]
    with pytest.raises(ValueError, match="resampled count totals"):
        cluster_bootstrap(overflowing_resample, lambda counts: 1.0, reps=20)


def test_cluster_bootstrap_rejects_cross_cell_total_overflow_before_any_statistic():
    """Adversarial regression: valid rows must not pool through int64 wraparound."""
    a = 2_000_000_000_000_000_000
    tables = [[0, a, a, a], [0, a, a, a]]
    for row in tables:
        count_table(row)  # each row is individually inside the public count contract
    calls = []

    def natural_total(counts):
        calls.append(tuple(int(x) for x in counts))
        return float(counts[1:].sum())

    with pytest.raises(ValueError, match="pooled count totals must fit in int64"):
        cluster_bootstrap(tables, natural_total, reps=20)
    assert calls == []


def test_cluster_bootstrap_accepts_the_exact_worst_case_at_the_int64_boundary():
    """The exact total proof is not a hidden small-count restriction."""
    q = np.iinfo(np.int64).max // 2
    tables = [[0, q, 0, 0], [0, q, 0, 0]]

    def natural_total(counts):
        return float(counts[1:].sum())

    out = cluster_bootstrap(tables, natural_total, reps=20, seed=0)
    assert out.point is not None and out.point > 0
    assert out.lo is not None and out.lo > 0
    assert out.hi is not None and out.hi > 0
    assert out.interval_status == "finite-draw-sensitivity"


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


def test_extension_integer_floor_is_exact_before_float64_normalization():
    """Adversarial regression: an exact count above 2**53 is not falsely below the floor,
    and a normalization that would fall below it is refused rather than approximated."""
    n = 2**53 + 1

    def exact_union(counts):
        return Estimate("exact_union", n, n, n, n)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(ValueError, match="exactness domain"):
            estimate_table([0, n, 0, 0], exact_union)

    # An exact return whose values are representable in float64 is still accepted exactly.
    m = 2**53 + 2  # exactly representable in float64

    def exact_representable(counts):
        return Estimate("exact_representable", m, m, m, m)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        est = estimate_table([0, m, 0, 0], exact_representable)
    assert est.point == est.lo == est.hi == float(m) == m
    assert est.covers(m)

    # Exact inputs at or below 2**53 are representable and pass through unchanged.
    small = 2**53 + 1 - 2  # 2**53 - 1, exactly representable

    def exact_small(counts):
        return Estimate("exact_small", small, small, small, small)

    est = estimate_table([0, small, 0, 0], exact_small)
    assert est.point == small and est.covers(small)


def test_no_returned_estimate_can_have_covers_false_at_the_observed_count():
    """Adversarial regression: every accepted return satisfies the exact postcondition."""
    for counts in (BOUNDARY, INTERIOR, [0, 2**53, 0, 0], [0, 7, 0, 0]):
        n = sum(int(x) for x in counts)
        est = estimate_table(counts)
        assert est.point >= n and est.lo >= n and est.hi >= n
        assert math.isnan(est.width) is False


def test_named_estimators_refuse_past_the_float53_exactness_boundary():
    """Adversarial regression: frozen float(n) encodings must not reject valid tables, but
    at a count with no exact float64 representation the API fails closed instead of
    returning an object whose covers(n) is false."""
    n = 2**53 + 1
    with pytest.raises(ValueError, match="exactness domain"):
        estimate_table([0, n, 0, 0])
    with pytest.raises(ValueError, match="exactness domain"):
        estimate_table([0, n, 0, 0], "ll_bic")
    # Exactly representable counts at the boundary are still served exactly.
    representable = 2**53
    est = estimate_table([0, representable, 0, 0])
    assert est.name == "ll_bic_extended"
    assert est.n_observed == representable
    assert math.isinf(est.point) and math.isinf(est.hi)
    assert est.lo == float(representable) == representable
    legacy = estimate_table([0, representable, 0, 0], "ll_bic")
    assert legacy.n_observed == representable and legacy.lo == float(representable)


def test_extension_structurally_incoherent_intervals_are_rejected():
    """Adversarial regression: infinite lower endpoints, NaN width and points outside
    their interval are structural type defects, not statistical judgements."""
    n = sum(BOUNDARY)

    def mk(point, lo, hi):
        def extension(counts):
            return Estimate("incoherent", n, point, lo, hi)

        return extension

    with pytest.raises(ValueError, match="infinite lower endpoint"):
        estimate_table(BOUNDARY, mk(math.inf, math.inf, math.inf))
    with pytest.raises(ValueError, match="infinite lower endpoint"):
        estimate_table(BOUNDARY, mk(float(n + 2), math.inf, math.inf))
    with pytest.raises(ValueError, match="point outside its interval"):
        estimate_table(BOUNDARY, mk(float(n + 2), float(n), float(n + 1)))
    with pytest.raises(ValueError, match="point outside its interval"):
        estimate_table(BOUNDARY, mk(float(n), float(n + 1), float(n + 2)))
    with pytest.raises(ValueError, match="low above high"):
        estimate_table(BOUNDARY, mk(float(n), float(n + 2), float(n + 1)))

    # Positive infinity is coherent as an unbounded point or upper endpoint: accepted.
    est = estimate_table(BOUNDARY, mk(math.inf, float(n), math.inf))
    assert math.isinf(est.point) and math.isinf(est.hi) and not math.isnan(est.width)
    est = estimate_table(BOUNDARY, mk(float(n + 2), float(n), math.inf))
    assert math.isinf(est.hi) and math.isfinite(est.point)


def test_named_estimator_degenerate_interval_with_point_outside_is_refused():
    """Adversarial regression: a frozen module's real-valued MLE can land outside a
    degenerate integer profile interval; the API refuses rather than repairing it."""
    with pytest.raises(ValueError, match="point outside its interval"):
        estimate_table([0, 1, 4, 11, 1, 4, 7, 1])


def test_numeric_gate_refusal_is_itself_refused_past_the_exactness_boundary(monkeypatch):
    """The fail-closed refusal object is validated like any other return."""
    import lacuna.public as public

    monkeypatch.setattr(
        public,
        "validate_numerics",
        lambda: {"ok": False, "checks": {"planted": False}, "toolchain": {}},
    )
    est = estimate_table(BOUNDARY)
    assert est.name == "numeric_gate_refusal"
    assert math.isinf(est.point) and math.isinf(est.hi)
    assert est.lo == float(sum(BOUNDARY))
    with pytest.raises(ValueError, match="exactness domain"):
        estimate_table([0, 2**53 + 1, 0, 0])


def test_extension_rejects_finite_values_that_overflow_float64_normalization():
    """Infinity is deliberate unboundedness, never an accidental conversion overflow."""

    def huge_int(counts):
        n = int(counts[1:].sum())
        return Estimate("huge_int", n, 10**400, 10**400, 10**400)

    with pytest.raises(ValueError, match="outside float64"):
        estimate_table(BOUNDARY, huge_int)

    with np.errstate(over="ignore"):
        huge_extended = np.longdouble(2) ** 1024
    if not np.isfinite(huge_extended):
        pytest.skip("this platform's longdouble has no range beyond float64")

    def huge_longdouble(counts):
        n = int(counts[1:].sum())
        return Estimate("huge_longdouble", n, huge_extended, huge_extended, huge_extended)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(ValueError, match="outside float64"):
            estimate_table(BOUNDARY, huge_longdouble)

    def deliberately_unbounded(counts):
        n = int(counts[1:].sum())
        return Estimate("deliberately_unbounded", n, math.inf, float(n), math.inf)

    est = estimate_table(BOUNDARY, deliberately_unbounded)
    assert math.isinf(est.point) and math.isinf(est.hi) and not est.bounded


def test_extension_interval_order_is_exact_before_float64_normalization():
    """Rounded float64 equality must not hide an inverted exact rational interval."""
    base = 2**53
    lo = base + Fraction(3, 5)
    hi = base + Fraction(2, 5)
    assert float(lo) == float(hi)

    def inverted_after_rounding(counts):
        n = int(counts[1:].sum())
        return Estimate("inverted_after_rounding", n, lo, lo, hi)

    with pytest.raises(ValueError, match="low above high"):
        estimate_table(BOUNDARY, inverted_after_rounding)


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
    assert lacuna.ClusterBootstrap is type(lacuna.cluster_bootstrap_point(CLUSTERS, reps=20))
    assert callable(lacuna.stable_point)
    report = lacuna.numerical_report()
    assert report["ok"] is True and "toolchain" in report
    report["ok"] = False
    assert lacuna.numerical_report()["ok"] is True  # a copy, not the cached mutable report
    assert {
        "API_VERSION",
        "ClusterBootstrap",
        "estimate_table",
        "cluster_bootstrap_point",
        "load_fixture",
        "numerical_report",
        "stable_point",
    } <= set(lacuna.__all__)
