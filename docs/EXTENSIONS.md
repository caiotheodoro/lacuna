# Public API and extension recipe

This is the downstream-facing API added in D154. It is small on purpose. It is post hoc
to every scientific registration and changes none of them.

## Stable surface

```python
import lacuna

fixture = lacuna.load_fixture()
estimate = lacuna.estimate_table(fixture["tables"]["boundary"]["counts"])
```

API version 1 exports these names at the top level:

| name | contract |
|---|---|
| `API_VERSION` | integer; a breaking change to this surface raises it |
| `Estimate` | the frozen dataclass type an estimator extension returns: `name`, `n_observed`, `point`, `lo`, `hi` and metadata `detail`; `covers` and `width` are part of the type contract |
| `ClusterBootstrap` | the frozen dataclass returned by `cluster_bootstrap_point`, including the finite/non-finite draw counts and interval status |
| `count_table(counts)` | validates a capture-history count table and returns an independent `numpy.int64` copy |
| `estimate_table(counts, estimator="ll_bic_extended")` | validates the table, runs the numerical-behaviour gate, and returns an `Estimate` |
| `load_fixture()` | loads the versioned synthetic fixture packaged in the wheel |
| `numerical_report()` | a copy of the behavioural numerical gate and toolchain report |
| `cluster_bootstrap_point(episode_tables, statistic, reps=1000, seed=0)` | whole-cluster percentile bootstrap of a point statistic, with its scope in the result |
| `stable_point(counts)` | the default public estimator's point after the same validation and numerical gate; useful as the bootstrap statistic |

The fixture schema is `lacuna.public-fixture/v1`. It is synthetic and contains no customer,
tenant or transcript data. Cell order is binary history index: bit 0 is the first witness,
bit 1 the second, bit 2 the third. Cell 0 is the never-observed cell and must be zero.
Count cells must be finite whole non-negative values fitting int64, and their exact total
must also fit in int64.

## Which estimator is the default

`estimate_table` defaults to `ll_bic_extended`, the boundary-aware extended-MLE path. The
frozen legacy `ll_bic` is available only by naming it:

```python
legacy = lacuna.estimate_table(counts, "ll_bic")
```

That is for comparison with the registered analyses. On a table with empty cells its model
choice can depend on floating-point convergence; `docs/DECISIONS.md` D121 and D145 are the
record. The API marks the result with `detail["numerical_warning"]`. Before either fit, a
small gate checks exact boundary facts, one finite interior fit, one finite stratified density, and the stable path's
answer on a pinned synthetic boundary table inside a stated tolerance. If that gate fails
the API returns an explicit unbounded refusal instead of a plausible-looking number. The
`lacuna estimate` command runs the same gate and prints no estimate when it fails; `lacuna table`
is not gated because counting needs no numerical fit. The gate does **not** claim bitwise
portability across Python, numpy, BLAS or CPU; the floating interval endpoints still are not
bitwise-portable. It is also not input-specific validation: it is a smoke gate over pinned
toolchain behaviour before the fit, not proof that the user's own table was fitted correctly.
`require_numeric_gate=False` is an explicit diagnostic escape hatch in the
library API, not a silent one: the result still carries the gate's checks in
`detail["numeric_gate"]`.

## Estimator extension recipe

An estimator extension is a callable. It receives a validated count table and returns the
stable top-level `lacuna.Estimate` type:

```python
import lacuna


def union_only(counts):
    n = int(counts[1:].sum())
    return lacuna.Estimate("union_only", n, float(n), float(n), float(n))


estimate = lacuna.estimate_table(counts, union_only)
```

The API refuses an extension that does not return `Estimate`, reports the wrong observed
count, returns NaN, puts the point or interval below the observed count, returns an
interval whose lower end is above its upper end, returns an infinite lower endpoint, or
returns a point outside its own interval. `detail` must be a mapping; `None`, a list or
another non-mapping is malformed and raises the documented `ValueError` rather than a raw
`TypeError`. Mapping metadata must also be deep-copyable, because the API does not share
mutable extension state; copy failure is a documented `ValueError` too. Valid metadata is
deep-copied into a mutable plain dict before the API adds its own keys. The observed-count
floor, interval ordering and
point containment are checked in exact numerator/denominator arithmetic before
normalization, so an exact integer above 2**53 is not rejected merely because its nearest
float64 is smaller, and an inverted rational interval cannot be hidden by float rounding.
These are structural type constraints, not statistical validation: positive infinity is
coherent only as a deliberately unbounded point or upper endpoint (the representation the
frozen modules already use), never as a lower endpoint, where it is empty over finite
counts and would make `width` NaN. `point`, `lo` and
`hi` must be real numbers in the returned object, not strings or objects that merely
implement `__float__`; accepted numpy/Python integer and floating values and
`fractions.Fraction` values are normalised to float64 so the returned `Estimate`'s own
arithmetic methods work. The exact rational contract is intentionally concrete rather
than ABC-shaped: other rational-looking or integer-looking objects are refused because
their numeric methods are user-controlled and cannot be a validation boundary.

**Exactness limit, fail-closed.** Float64 normalization is the nearest representable
approximation, and round-to-nearest rounds some non-representable exact values downward
and others upward: near 2**53 the float64 spacing is 2, so 2**53 + 1 and 2**53 + 5 round
down while 2**53 + 3 and 2**53 + 7 round up, and every integer within 512 of 2**63 rounds
upward to 2**63. The exactness postcondition is therefore symmetric and conversion-aware:
when an exact input is exactly the observed count, its float64 normalization must be
exactly that same mathematical value, in either direction. The API never returns an object
whose normalized point or either endpoint is a different float64 than the exact
floor-hugging value the extension returned — upward-rounding would make `covers(n)` false
just as downward-rounding would break the floor — and no normalized field may fall below
the observed count in any case. Violations are refused with an `exactness domain` error.
Nothing is silently truncated, rounded back or otherwise approximated. The practical
boundary: at an observed count above 2**53 that is not itself representable in float64
(such as 2**53 + 1, 2**53 + 3 or int64 maximum), no float64 value is exactly the observed
count, so a floor-hugging return — the exact union bound, or the frozen modules' unbounded
`[n, inf)` — cannot be represented and is refused. Exact inputs above 2**53 that *are*
representable in float64 (such as 2**53 itself, 2**53 + 2 or 2**63 - 1024) are still
served exactly, and an extension can return any representable values at or above the
floor. The same refusal applies to the numerical-gate refusal object itself, which is
validated like any other return. A finite input outside
float64's finite range is rejected: positive infinity is reserved for a deliberately
unbounded estimate and must never arise accidentally from conversion.

**Scalar conversion and final-object revalidation.** For a Python or numpy floating or
integral subclass, the numeric input is the scalar's stored base representation, not
whatever an overridden `as_integer_ratio`, `__float__`, `__int__`, comparison,
arithmetic or indexing method chooses to report. Python integers are read through the
base `int` slot, numpy integers through the base numpy-integer slot, Python floats
through the base `float` slot, numpy floats through the base numpy-floating copy slot,
and `Fraction` numerator/denominator values through `Fraction`'s own member slots. The
canonical result is a plain Python integer or base floating scalar before any
validation, comparison or arithmetic uses it. Exact ratios are read through that stored
base representation, finite normalization is computed directly from the exact
numerator/denominator ratio rather than through overridden scalar coercion, and infinite
endpoints are read through the canonical base scalar. Those overrides are therefore
bypassed and are not invoked by validation; the regression tests require their call
counts to remain zero. Ordering, point containment, NaN and lower-endpoint finiteness
are nevertheless re-validated as final postconditions on the normalized plain floats
actually returned, as defense in depth. Plain float comparisons are exact IEEE
comparisons, so the emitted object itself — not merely the pre-normalization input —
cannot be inverted, cannot have its point outside its interval, and cannot have an
infinite lower endpoint.
The two frozen named estimator modules are registration-hashed and encode an exact
observed-count floor as `float(n)`; at the public boundary a finite numeric field exactly
equal to that encoding is therefore interpreted as exact `n` before validation. This does
not change their float64 output. Callable extensions receive no such translation because
they can return exact integers themselves.
One further frozen-module consequence: the named estimators' point is a real-valued MLE
while their interval is an integer profile-likelihood interval, so on rare tables the
point can land marginally outside a degenerate integer interval (for example the point
29.013 with the interval [29, 29]). Because rewriting either field would alter a frozen
estimator's output, the public API refuses such a return rather than repairing it; this is
a structural refusal on a small minority of tables, not a statistical judgement, and the
frozen modules remain directly importable for reproduction.
This is a calling convention, not proof that
the extension is statistically valid. A new estimator used in a scientific claim still
needs its own protocol, measurement and floor comparison; adding it to this recipe is not
registration.

## Cluster uncertainty recipe

```python
result = lacuna.cluster_bootstrap_point(
    episode_tables,
    statistic=lambda pooled: lacuna.estimate_table(pooled).point,
    reps=1000,
    seed=0,
)
print(result.as_dict())
```

Each element of `episode_tables` must be one independent whole cluster: a session,
episode, machine or other unit whose records belong together. The function resamples whole
tables with replacement, sums each resample, and bootstraps only the statistic's point.
It does not include the estimator's own profile-likelihood uncertainty, does not repair
shared sessions, shared relays or machine-correlated exclusions, and must not be read as
the multi-machine uncertainty analysis those studies still lack. With few clusters it is a
sensitivity diagnostic, not validated uncertainty; a three-cluster problem has only ten
distinct summed compositions, and each all-one-cluster extreme carries 1/27 of the exact
resampling mass, so a high nominal level can collapse onto support endpoints rather than
measure a meaningful tail.

The non-finite rule is fail-closed. If the observed statistic or any bootstrap draw is
non-finite, `lo` and `hi` are `None` and `interval_status` is
`refused-nonfinite-statistic`. The result still reports `nonfinite_draws` and
`nonfinite_mass`; despite the field's historical name, the latter is the empirical
frequency among the Monte Carlo draws, not the exact resampling mass. Endpoints are never
computed by silently conditioning on the finite remainder, because in this project a
non-finite statistic can be exactly the important unbounded upper-tail case. Percentile
interpolation over finite draws uses exact rational arithmetic for the virtual index,
weight and endpoint combination rather than floating-point subtraction, so finite
opposite-signed draws near `sys.float_info.max` cannot overflow the interpolation or emit
a numpy `RuntimeWarning`. The computed endpoints are postvalidated for finiteness and
ordering before use. If that defensive postvalidation ever fails, the interval is closed
and `interval_status` is `refused-invalid-interpolated-endpoints`; it is never labelled
`finite-draw-sensitivity`. When all statistics are finite and the endpoints pass that
postvalidation, `interval_status` is `finite-draw-sensitivity`; that label is literal.
The endpoints quantify sensitivity of the point statistic under whole-row resampling and
are not a validated coverage interval.

Bootstrap scalar parameters use the same stored-base boundary model. `reps` must be a
Python or numpy integer scalar and is canonicalized to a plain `int` before its minimum
is checked, before `range` or count arithmetic uses it, and before it is emitted. `level`
must be a Python or numpy floating scalar; the stored base scalar is validated as finite
and strictly between 0.5 and 1, then converted to a canonical finite plain float. Alpha
is computed only from that plain float, and the emitted level is that normalized plain
float. If float64 conversion of an in-domain extended-precision value lands exactly on a
boundary, the input is refused rather than giving alpha a different meaning. `seed` is
likewise canonicalized as a concrete Python or numpy integer before numpy consumes it.
Subclass comparison, coercion, arithmetic and indexing overrides are therefore not
invoked; permanent regressions cover stored `reps` values 1, negative and zero, stored
`level=0.1`, and a valid stored level whose arithmetic methods lie.

The bootstrap statistic is user-supplied trusted code, but its scalar returns still
follow the same conversion decision as extension numeric fields: Python/numpy integer
and floating subclasses and `Fraction` values are read as their stored base values, never
through overridden coercion or ratio methods. The statistical semantics are deliberately
different from extension-field validation: there is no observed-count floor or interval
containment contract for one bootstrap statistic, and a finite extended-precision,
integer or Fraction value whose conversion overflows float64 is the already-documented
non-finite-statistic refusal rather than a structural extension error. No such value is
clipped to a finite endpoint. `statistic_name` is strict metadata: a string
`__name__` is normalized to a plain `str`; absent or non-string names fall back to the
callable's class name, so the dataclass's `str` contract is true of the emitted object.

`cluster_bootstrap_point` accepts a generic power-of-two table width of at least two cells
because the statistic is user-supplied. That is deliberately wider than `count_table`'s
public capture-history contract, which requires at least four cells and at most five
witnesses. Cell 0 must be zero in both. The bootstrap validates exact row totals and the
observed cross-cell pooled total before accumulation, then refuses an input when the exact
worst possible resampled total — every draw choosing the largest-total row — or any
resampled cell-total bound can exceed int64. That proof happens before any statistic sees a
pooled table, so count addition cannot overflow silently into a negative finite interval.

## Not in the stable surface

The CLI remains the audited way to read logs through a map file. The environment classes,
witness normalisers, study scripts and internal estimator modules are not a plugin
interface. Importing them is possible, but their names and call signatures may change with
the research code. The version promise covers only the names in the table, all of which are
exported at the package top level; internal estimator and uncertainty modules are not part
of that promise even though the stable `Estimate` and `ClusterBootstrap` dataclasses are
implemented there.
