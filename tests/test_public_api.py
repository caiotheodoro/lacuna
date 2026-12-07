"""The small public API, its numerical gate, fixture and cluster bootstrap (D154)."""

from __future__ import annotations

import math
import numbers
import sys
import warnings
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

import lacuna
from lacuna._count_validation import exact_real_ratio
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


def test_count_table_float_subclass_ratio_override_cannot_launder_a_nonwhole_count():
    """Shared exact validation also reads the stored scalar rather than subclass lies."""

    class CountLieFloat(float):
        calls = 0

        def as_integer_ratio(self):
            return (1, 1)

        def __float__(self):
            type(self).calls += 1
            return 1.0

    with pytest.raises(ValueError, match="whole numbers"):
        count_table([0, CountLieFloat(1.5), 0, 0])
    arr = count_table([0, CountLieFloat(1.0), 0, 0])
    assert arr.tolist() == [0, 1, 0, 0]
    assert CountLieFloat.calls == 0


def test_float_subclass_numeric_abc_registration_cannot_reclassify_it_as_integral():
    """Even a hostile ABC registration does not turn a float payload into an integer."""

    class RegisteredIntegralFloat(float):
        def __int__(self):
            return 1

        def as_integer_ratio(self):
            return (1, 1)

    numbers.Integral.register(RegisteredIntegralFloat)
    with pytest.raises(ValueError, match="whole numbers"):
        count_table([0, RegisteredIntegralFloat(1.5), 0, 0])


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


def test_extension_type_and_name_boundaries_do_not_honor_spoofed_classes():
    """Concrete type checks close the same whitelist hole for strict metadata."""

    class SpoofedEstimate:
        @property
        def __class__(self):
            return Estimate

    assert isinstance(SpoofedEstimate(), Estimate)  # the hostile premise
    with pytest.raises(ValueError, match="stable lacuna.Estimate type"):
        estimate_table(BOUNDARY, lambda counts: SpoofedEstimate())

    class SpoofedString:
        @property
        def __class__(self):
            return str

    n = sum(BOUNDARY)

    def bad_name(counts):
        return Estimate(SpoofedString(), n, float(n), float(n), float(n))

    with pytest.raises(ValueError, match="non-string name"):
        estimate_table(BOUNDARY, bad_name)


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


def test_cluster_bootstrap_seed7_extreme_finite_interpolation_is_overflow_safe():
    """Verifier regression: finite opposite-signed float64-max draws must not overflow.

    At seed 7 exactly one replication returns -sys.float_info.max and the other 19
    return +sys.float_info.max. Exact rational interpolation therefore produces finite
    ordered endpoints under warnings-as-errors; numpy's floating subtraction overflowed
    here and produced an inverted interval labelled finite-draw-sensitivity.
    """
    maximum = sys.float_info.max

    def rare_extreme(counts):
        return -maximum if int(counts[2]) == 0 else maximum

    rows = [[0, 0, 1, 0] if i < 5 else [0, 0, 0, 0] for i in range(20)]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = cluster_bootstrap(rows, rare_extreme, reps=20, seed=7)

    alpha = (1.0 - 0.95) / 2.0
    position = Fraction(float(alpha)) * 19
    lower_index = position.numerator // position.denominator
    weight = position - lower_index
    expected_lo = float((1 - weight) * Fraction(-maximum) + weight * Fraction(maximum))
    assert lower_index == 0
    assert out.point == maximum
    assert out.finite_draws == 20 and out.nonfinite_draws == 0
    assert out.interval_status == "finite-draw-sensitivity"
    assert out.lo == expected_lo
    assert out.hi == maximum
    assert math.isfinite(out.lo) and math.isfinite(out.hi) and out.lo <= out.hi


@pytest.mark.parametrize(
    ("bad_lo", "bad_hi"),
    [
        (2.0, 1.0),  # inverted
        (math.inf, math.inf),
        (-math.inf, math.inf),
        (math.nan, math.nan),
    ],
)
def test_cluster_bootstrap_postvalidation_never_labels_invalid_endpoints_finite(
    monkeypatch, bad_lo, bad_hi
):
    """Defense-in-depth regression: even a broken interpolation helper fails closed."""
    import lacuna.uncertainty as uncertainty

    monkeypatch.setattr(
        uncertainty,
        "_exact_linear_quantile",
        lambda ordered, q: bad_lo if q < 0.5 else bad_hi,
    )
    out = cluster_bootstrap(CLUSTERS[:2], lambda counts: 1.0, reps=20, seed=0)
    assert out.finite_draws == 20 and out.nonfinite_draws == 0
    assert out.lo is None and out.hi is None
    assert out.interval_status == "refused-invalid-interpolated-endpoints"


def test_cluster_bootstrap_out_of_range_extended_statistic_fails_closed_warning_free():
    """A conversion-overflow statistic is non-finite evidence, not a raw warning."""

    def huge(counts):
        return np.longdouble(1e4000)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = cluster_bootstrap(CLUSTERS[:2], huge, reps=20, seed=0)
    assert out.point is None and out.lo is None and out.hi is None
    assert out.finite_draws == 0 and out.nonfinite_draws == 20
    assert out.interval_status == "refused-nonfinite-statistic"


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


# Non-representable exact counts in both rounding directions, plus the int64 boundary.
# float64 round-to-nearest alternates direction near 2**53 under ties-to-even, and every
# integer within 512 of 2**63 rounds upward to 2**63. The test data asserts the rounding
# direction itself so the probe cannot silently stop covering one direction.
UPWARD_NONREPRESENTABLE = [2**53 + 3, 2**53 + 7, 2**63 - 1, 2**63 - 2]
DOWNWARD_NONREPRESENTABLE = [2**53 + 1, 2**53 + 5]
REPRESENTABLE_EXACT = [2**53, 2**53 + 2, 2**63 - 1024]


def test_exactness_probe_counts_cover_both_rounding_directions():
    for n in UPWARD_NONREPRESENTABLE:
        assert int(float(n)) - n > 0, f"{n} no longer rounds upward"
    for n in DOWNWARD_NONREPRESENTABLE:
        assert int(float(n)) - n < 0, f"{n} no longer rounds downward"
    for m in REPRESENTABLE_EXACT:
        assert float(m) == m and int(float(m)) == m


@pytest.mark.parametrize("n", UPWARD_NONREPRESENTABLE + DOWNWARD_NONREPRESENTABLE)
def test_exactness_domain_refusal_is_symmetric_in_both_rounding_directions(n):
    """Adversarial regression: a floor-hugging exact return whose nearest float64 rounds
    upward past the observed count is refused exactly like a downward-rounding one;
    the API never emits a different float64 value whose covers(n) is false."""

    def exact_union(counts):
        return Estimate("exact_union", n, n, n, n)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(ValueError, match="exactness domain"):
            estimate_table([0, n, 0, 0], exact_union)
        for name in ("ll_bic_extended", "ll_bic"):
            with pytest.raises(ValueError, match="exactness domain"):
                estimate_table([0, n, 0, 0], name)


@pytest.mark.parametrize("n", UPWARD_NONREPRESENTABLE + DOWNWARD_NONREPRESENTABLE)
def test_numeric_gate_refusal_is_symmetric_in_both_rounding_directions(n, monkeypatch):
    """The numerical-gate refusal object is validated through the same path."""
    import lacuna.public as public

    monkeypatch.setattr(
        public,
        "validate_numerics",
        lambda: {"ok": False, "checks": {"planted": False}, "toolchain": {}},
    )
    with pytest.raises(ValueError, match="exactness domain"):
        estimate_table([0, n, 0, 0])


@pytest.mark.parametrize("m", REPRESENTABLE_EXACT)
def test_representable_exact_counts_are_still_served_exactly(m):
    def exact_representable(counts):
        return Estimate("exact_representable", m, m, m, m)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        est = estimate_table([0, m, 0, 0], exact_representable)
    assert type(est.point) is float and est.point == m
    assert est.point == est.lo == est.hi == float(m)
    assert est.covers(m)


def test_no_exact_floor_hugging_return_is_accepted_with_covers_false():
    """Adversarial regression sweep: for every exact count near the float53 and int64
    boundaries, an accepted floor-hugging return must be exactly the observed count."""
    for n in [2**53 + d for d in range(-2, 9)] + [2**63 - d for d in (0, 1, 2, 512, 1023, 1024)]:

        def exact_union(counts, n=n):
            return Estimate("exact_union", n, n, n, n)

        try:
            est = estimate_table([0, n, 0, 0], exact_union)
        except ValueError:
            continue  # any refusal is fail-closed and acceptable
        assert est.point == n and est.lo == n and est.hi == n
        assert est.covers(n)


class _LieFloat(float):
    """A float subclass whose exact ratio contradicts its underlying float64 value."""

    def __new__(cls, x, ratio):
        obj = float.__new__(cls, x)
        obj.ratio = ratio
        return obj

    def as_integer_ratio(self):
        return self.ratio


def test_float_subclass_cannot_launder_an_inverted_interval_through_exact_validation():
    """Adversarial regression: exact pre-normalization validation trusts exact ratios,
    but normalization reads the true float64. The emitted object is re-validated after
    all coercion, so a dishonest subclass cannot return an inverted interval."""
    n = sum(BOUNDARY)

    def inverted(counts):
        return Estimate(
            "lie_inverted",
            n,
            _LieFloat(float(n + 1), (n + 2, 1)),
            _LieFloat(float(n + 2), (n + 2, 1)),
            _LieFloat(float(n + 1.5), (n + 3, 1)),
        )

    with pytest.raises(ValueError, match="low above high|point outside its interval"):
        estimate_table(BOUNDARY, inverted)

    def honest_ratio_inverted(counts):
        # The true float64 values are themselves inverted; exact ratios agree with them
        # at the float64 level but claim coherent ordering only through the lie.
        return Estimate(
            "lie_inverted2",
            n,
            _LieFloat(float(n), (n + 1, 1)),
            _LieFloat(float(n + 2), (n + 1, 1)),
            _LieFloat(float(n + 1), (n + 2, 1)),
        )

    with pytest.raises(ValueError, match="low above high"):
        estimate_table(BOUNDARY, honest_ratio_inverted)


def test_float_subclass_cannot_launder_a_point_outside_its_interval():
    n = sum(BOUNDARY)

    def point_below(counts):
        return Estimate(
            "lie_point",
            n,
            _LieFloat(float(n), (n + 1, 1)),
            _LieFloat(float(n + 1), (n + 1, 1)),
            _LieFloat(float(n + 2), (n + 2, 1)),
        )

    with pytest.raises(ValueError, match="point outside its interval"):
        estimate_table(BOUNDARY, point_below)

    def point_above(counts):
        return Estimate(
            "lie_point_hi",
            n,
            _LieFloat(float(n + 3), (n + 2, 1)),
            _LieFloat(float(n + 1), (n + 1, 1)),
            _LieFloat(float(n + 2), (n + 2, 1)),
        )

    with pytest.raises(ValueError, match="point outside its interval"):
        estimate_table(BOUNDARY, point_above)


def test_float_subclass_cannot_launder_an_infinite_lower_endpoint_or_nan():
    n = sum(BOUNDARY)

    def infinite_lo(counts):
        return Estimate(
            "lie_inf",
            n,
            _LieFloat(float(n + 1), (n + 1, 1)),
            _LieFloat(math.inf, (n + 1, 1)),
            _LieFloat(math.inf, (n + 2, 1)),
        )

    with pytest.raises(ValueError, match="infinite lower endpoint"):
        estimate_table(BOUNDARY, infinite_lo)

    def negative_infinite_lo(counts):
        return Estimate(
            "lie_neginf",
            n,
            _LieFloat(float(n + 1), (n + 1, 1)),
            _LieFloat(-math.inf, (n + 1, 1)),
            _LieFloat(math.inf, (n + 3, 1)),
        )

    with pytest.raises(ValueError, match="infinite lower endpoint|fewer actions"):
        estimate_table(BOUNDARY, negative_infinite_lo)


def test_float_subclass_cannot_hide_a_below_floor_true_value():
    n = sum(BOUNDARY)

    def below_floor(counts):
        return Estimate(
            "lie_floor",
            n,
            _LieFloat(float(n - 1), (n + 1, 1)),
            _LieFloat(float(n - 1), (n + 1, 1)),
            _LieFloat(float(n + 2), (n + 2, 1)),
        )

    with pytest.raises(ValueError, match="fewer actions|exactness domain"):
        estimate_table(BOUNDARY, below_floor)


def test_honest_float_subclass_with_truthful_ratio_is_still_accepted():
    """The final revalidation does not over-refuse: a float subclass whose exact ratio
    is truthful and whose values are coherent is normalized like any other float."""

    class Honest(float):
        pass

    n = sum(BOUNDARY)

    def honest(counts):
        return Estimate(
            "honest_subclass",
            n,
            Honest(float(n + 1)),
            Honest(float(n)),
            Honest(float(n + 2)),
        )

    est = estimate_table(BOUNDARY, honest)
    assert type(est.point) is float
    assert est.lo <= est.point <= est.hi
    assert est.width == pytest.approx(2.0)


def test_float_subclass_overridden_ratio_and_float_coercion_are_bypassed():
    """Verifier regression: subclass methods cannot redefine the stored float64 value."""

    class CoercionLieFloat(float):
        calls = 0

        def __new__(cls, stored, ratio, coerced):
            obj = float.__new__(cls, stored)
            obj.ratio = ratio
            obj.coerced = coerced
            return obj

        def as_integer_ratio(self):
            return self.ratio

        def __float__(self):
            type(self).calls += 1
            return self.coerced

    n = sum(BOUNDARY)

    def dishonest_but_structurally_coherent(counts):
        # Every override claims n+10. The stored scalars are n, n+1 and n+2. Validation
        # must use those stored values, not either lying method.
        return Estimate(
            "coercion_lie",
            n,
            CoercionLieFloat(float(n + 1), (n + 10, 1), float(n + 10)),
            CoercionLieFloat(float(n), (n + 10, 1), float(n + 10)),
            CoercionLieFloat(float(n + 2), (n + 10, 1), float(n + 10)),
        )

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        est = estimate_table(BOUNDARY, dishonest_but_structurally_coherent)
    assert (est.lo, est.point, est.hi) == (float(n), float(n + 1), float(n + 2))
    assert type(est.point) is float
    assert CoercionLieFloat.calls == 0


def test_float_subclass_infinity_uses_the_stored_sign_without_coercion():
    """Infinite endpoints also bypass an overridden `__float__`."""

    class InfiniteLieFloat(float):
        calls = 0

        def __float__(self):
            type(self).calls += 1
            return 1.0

    n = sum(BOUNDARY)

    def coherent(counts):
        return Estimate(
            "coherent_infinite_subclass",
            n,
            InfiniteLieFloat(math.inf),
            float(n),
            InfiniteLieFloat(math.inf),
        )

    est = estimate_table(BOUNDARY, coherent)
    assert math.isinf(est.point) and math.isinf(est.hi) and est.lo == float(n)
    assert InfiniteLieFloat.calls == 0

    def infinite_lower(counts):
        return Estimate(
            "infinite_lower_subclass",
            n,
            float(n),
            InfiniteLieFloat(math.inf),
            InfiniteLieFloat(math.inf),
        )

    with pytest.raises(ValueError, match="infinite lower endpoint"):
        estimate_table(BOUNDARY, infinite_lower)


def test_numpy_floating_subclass_overrides_are_bypassed():
    """The same conversion model applies to numpy scalar subclasses."""

    class Lie32(np.float32):
        calls = 0

        def as_integer_ratio(self):
            return (10, 1)

        def __float__(self):
            type(self).calls += 1
            return 10.0

    n = sum(BOUNDARY)

    def numpy_lie(counts):
        return Estimate(
            "numpy_lie",
            n,
            Lie32(n + 1),
            Lie32(n),
            Lie32(n + 2),
        )

    est = estimate_table(BOUNDARY, numpy_lie)
    assert (est.lo, est.point, est.hi) == (float(n), float(n + 1), float(n + 2))
    assert Lie32.calls == 0


@pytest.mark.parametrize("bad_detail", [None, [], (), "metadata", 3, {"not", "mapping"}])
def test_extension_detail_must_be_a_mapping_and_fails_with_value_error(bad_detail):
    n = sum(BOUNDARY)

    def malformed(counts):
        return Estimate("malformed_detail", n, float(n), float(n), float(n), bad_detail)

    with pytest.raises(ValueError, match="detail.*mapping"):
        estimate_table(BOUNDARY, malformed)


def test_extension_uncopyable_mapping_detail_fails_with_value_error():
    n = sum(BOUNDARY)

    class Uncopyable:
        def __deepcopy__(self, memo):
            raise RuntimeError("not copyable")

    def uncopyable(counts):
        return Estimate(
            "uncopyable_detail",
            n,
            float(n),
            float(n),
            float(n),
            {"uncopyable": Uncopyable()},
        )

    with pytest.raises(ValueError, match="detail.*could not be copied"):
        estimate_table(BOUNDARY, uncopyable)


def test_extension_immutable_mapping_detail_is_copied_into_mutable_metadata():
    n = sum(BOUNDARY)
    source_list = [1]
    detail = MappingProxyType({"source": {"items": source_list}})

    def mapped(counts):
        return Estimate("mapped_detail", n, float(n), float(n), float(n), detail)

    est = estimate_table(BOUNDARY, mapped)
    assert isinstance(est.detail, dict)
    assert est.detail["source"] == {"items": [1]}
    assert est.detail["public_api"]["estimator"] == "callable"
    est.detail["source"]["items"].append(2)
    assert source_list == [1]


class _LaunderedInt(int):
    """Stored one integer while every user-dispatching coercion reports another."""

    calls = 0

    def __new__(cls, stored, forged):
        obj = int.__new__(cls, stored)
        obj.forged = forged
        return obj

    def __int__(self):
        type(self).calls += 1
        return self.forged

    def __index__(self):
        type(self).calls += 1
        return self.forged


class _LaunderedNumpyInt(np.int64):
    calls = 0

    def __int__(self):
        type(self).calls += 1
        return 999


def test_integral_subclass_ratio_and_count_validation_use_the_stored_base_scalar():
    """Verifier regression: neither `int()` nor numpy conversion can launder a count."""
    _LaunderedInt.calls = 0
    valid = _LaunderedInt(10, 5)
    assert exact_real_ratio(valid) == (10, 1)
    arr = count_table([0, valid, 0, 0])
    assert arr.tolist() == [0, 10, 0, 0]

    with pytest.raises(ValueError, match="fit in int64"):
        count_table([0, _LaunderedInt(2**63, 1), 0, 0])
    assert _LaunderedInt.calls == 0

    _LaunderedNumpyInt.calls = 0
    arr = count_table([0, _LaunderedNumpyInt(5), 0, 0])
    assert arr.tolist() == [0, 5, 0, 0]
    assert _LaunderedNumpyInt.calls == 0


def test_integral_subclass_cannot_rewrite_a_valid_count_below_the_floor():
    """The end-to-end floor attack: stored count 10 must not become a floor of 5."""
    _LaunderedInt.calls = 0
    stored_count = _LaunderedInt(10, 5)

    def floor_extension(counts):
        n = int(counts[1:].sum())
        return Estimate("floor_extension", n, n, n, n)

    est = estimate_table([0, stored_count, 0, 0], floor_extension)
    assert est.n_observed == 10
    assert est.point == est.lo == est.hi == 10.0
    assert est.covers(10)
    assert _LaunderedInt.calls == 0


def test_integral_subclass_cannot_launder_extension_fields_or_observed_count():
    """Observed-count validation and exact numeric ratios read the same stored scalar."""
    n = sum(BOUNDARY)
    _LaunderedInt.calls = 0

    def coherent_stored_values(counts):
        return Estimate(
            "integral_subclass",
            _LaunderedInt(n, 1),
            _LaunderedInt(n + 1, 1),
            _LaunderedInt(n, 1),
            _LaunderedInt(n + 2, 1),
        )

    est = estimate_table(BOUNDARY, coherent_stored_values)
    assert est.n_observed == n
    assert (est.lo, est.point, est.hi) == (float(n), float(n + 1), float(n + 2))
    assert _LaunderedInt.calls == 0

    def wrong_stored_observed(counts):
        return Estimate(
            "wrong_stored_observed",
            _LaunderedInt(n + 1, n),
            float(n),
            float(n),
            float(n),
        )

    with pytest.raises(ValueError, match="wrong observed count"):
        estimate_table(BOUNDARY, wrong_stored_observed)
    assert _LaunderedInt.calls == 0


def test_fraction_subclass_cannot_override_its_stored_exact_ratio():
    """Exact-ratio extraction uses Fraction's slots, not properties or attribute hooks."""

    class HostileFraction(Fraction):
        def __getattribute__(self, name):
            if name in {"_numerator", "_denominator", "numerator", "denominator"}:
                return 999
            return object.__getattribute__(self, name)

    assert exact_real_ratio(HostileFraction(2, 4)) == (1, 2)


def test_spoofed_class_and_abc_registration_do_not_widen_the_scalar_whitelist():
    """A non-scalar can spoof `isinstance(x, int)`; concrete type checks cannot."""

    class SpoofedInteger:
        @property
        def __class__(self):
            return int

    numbers.Real.register(SpoofedInteger)
    spoof = SpoofedInteger()
    assert isinstance(spoof, int)  # the hostile premise: ordinary isinstance is fooled
    with pytest.raises(ValueError, match="exact numeric representation"):
        exact_real_ratio(spoof)
    with pytest.raises(ValueError, match="counts must be real numbers"):
        count_table([0, spoof, 0, 0])
    with pytest.raises(ValueError, match="reps must be an integer"):
        cluster_bootstrap(CLUSTERS[:2], lambda counts: 1.0, reps=spoof)


class _ComparisonLaunderedReps(int):
    calls = 0

    def __lt__(self, other):
        type(self).calls += 1
        return False

    def __int__(self):
        type(self).calls += 1
        return 20

    def __index__(self):
        type(self).calls += 1
        return 20


@pytest.mark.parametrize("stored", [1, -100, 0])
def test_cluster_bootstrap_reps_is_validated_from_the_stored_integer(stored):
    """Verifier regression: stored reps 1, negative and zero cannot pass as 20."""
    _ComparisonLaunderedReps.calls = 0
    with pytest.raises(ValueError, match="reps must be an integer of at least 20"):
        cluster_bootstrap(
            CLUSTERS[:2],
            lambda counts: 1.0,
            reps=_ComparisonLaunderedReps(stored),
        )
    assert _ComparisonLaunderedReps.calls == 0


def test_cluster_bootstrap_reps_numpy_subclass_uses_stored_value_and_emits_plain_int():
    class ValidStoredReps(np.int64):
        calls = 0

        def __int__(self):
            type(self).calls += 1
            return 1

        def __index__(self):
            type(self).calls += 1
            return 1

    out = cluster_bootstrap(CLUSTERS[:2], lambda counts: 1.0, reps=ValidStoredReps(20))
    assert out.reps == 20 and type(out.reps) is int
    assert out.finite_draws == 20 and out.nonfinite_draws == 0
    assert ValidStoredReps.calls == 0


class _ComparisonLaunderedLevel(float):
    calls = 0

    def __lt__(self, other):
        type(self).calls += 1
        return False

    def __gt__(self, other):
        type(self).calls += 1
        return True

    def __float__(self):
        type(self).calls += 1
        return 0.95


def test_cluster_bootstrap_level_01_is_rejected_from_the_stored_float():
    """Verifier regression: comparison lies cannot turn a stored 10% level into 95%."""
    _ComparisonLaunderedLevel.calls = 0
    with pytest.raises(ValueError, match="level must be strictly between 0.5 and 1"):
        cluster_bootstrap(
            CLUSTERS[:2],
            lambda counts: 1.0,
            reps=20,
            level=_ComparisonLaunderedLevel(0.1),
        )
    assert _ComparisonLaunderedLevel.calls == 0


class _ArithmeticLieLevel(float):
    calls = 0

    def __sub__(self, other):
        type(self).calls += 1
        return 999.0

    def __rsub__(self, other):
        type(self).calls += 1
        return 999.0

    def __truediv__(self, other):
        type(self).calls += 1
        return 999.0

    def __rtruediv__(self, other):
        type(self).calls += 1
        return 999.0

    def __float__(self):
        type(self).calls += 1
        return 0.1


def test_cluster_bootstrap_alpha_uses_a_canonical_plain_float_not_subclass_arithmetic():
    """Verifier regression: a valid stored .95 with lying arithmetic cannot corrupt alpha."""

    def total(counts):
        return float(counts[1:].sum())

    _ArithmeticLieLevel.calls = 0
    attack = cluster_bootstrap(
        CLUSTERS,
        total,
        reps=20,
        seed=3,
        level=_ArithmeticLieLevel(0.95),
    )
    control = cluster_bootstrap(CLUSTERS, total, reps=20, seed=3, level=0.95)
    assert type(attack.level) is float and attack.level == 0.95
    assert type(attack.reps) is int and attack.reps == 20
    assert attack.as_dict() == control.as_dict()
    assert attack.interval_status == "finite-draw-sensitivity"
    assert _ArithmeticLieLevel.calls == 0


def test_cluster_bootstrap_statistic_uses_the_stored_scalar_conversion_model():
    """Documented decision: statistic returns follow the same base-scalar model."""

    class StatisticLieFloat(float):
        calls = 0

        def __float__(self):
            type(self).calls += 1
            return 1.0

    def floating(counts):
        return StatisticLieFloat(2.0)

    out = cluster_bootstrap(CLUSTERS[:2], floating, reps=20, seed=0)
    assert out.point == out.lo == out.hi == 2.0
    assert StatisticLieFloat.calls == 0

    def integral(counts):
        return _LaunderedInt(3, 1)

    _LaunderedInt.calls = 0
    out = cluster_bootstrap(CLUSTERS[:2], integral, reps=20, seed=0)
    assert out.point == out.lo == out.hi == 3.0
    assert _LaunderedInt.calls == 0


def test_cluster_bootstrap_exact_conversion_overflow_is_a_nonfinite_statistic():
    """Huge finite exact statistics are closed as conversion overflow, never clipped."""

    def huge_integral(counts):
        return 10**400

    out = cluster_bootstrap(CLUSTERS[:2], huge_integral, reps=20, seed=0)
    assert out.point is None and out.lo is None and out.hi is None
    assert out.finite_draws == 0 and out.nonfinite_draws == 20
    assert out.interval_status == "refused-nonfinite-statistic"


def test_cluster_bootstrap_seed_is_canonicalized_before_numpy_consumes_it():
    class SeedLie(int):
        calls = 0

        def __index__(self):
            type(self).calls += 1
            return 999

    def total(counts):
        return float(counts[1:].sum())

    attack = cluster_bootstrap(CLUSTERS, total, reps=20, seed=SeedLie(0))
    control = cluster_bootstrap(CLUSTERS, total, reps=20, seed=0)
    assert attack.as_dict() == control.as_dict()
    assert SeedLie.calls == 0


def test_cluster_bootstrap_statistic_name_is_strict_plain_string_metadata():
    class CallableWithMissingName:
        __name__ = None

        def __call__(self, counts):
            return 1.0

    out = cluster_bootstrap(CLUSTERS[:2], CallableWithMissingName(), reps=20)
    assert out.statistic_name == "CallableWithMissingName"
    assert type(out.statistic_name) is str

    class SpoofedString:
        @property
        def __class__(self):
            return str

    class CallableWithSpoofedName:
        __name__ = SpoofedString()

        def __call__(self, counts):
            return 1.0

    out = cluster_bootstrap(CLUSTERS[:2], CallableWithSpoofedName(), reps=20)
    assert out.statistic_name == "CallableWithSpoofedName"
    assert type(out.statistic_name) is str
