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
count, returns NaN, puts the point or interval below the observed count, or returns an
interval whose lower end is above its upper end. The observed-count floor and interval
ordering are checked in exact numerator/denominator arithmetic before normalization, so an
exact integer above 2**53 is not rejected merely because its nearest float64 is smaller,
and an inverted rational interval cannot be hidden by float rounding. `point`, `lo` and
`hi` must be real numbers in the returned object, not strings or objects that merely
implement `__float__`; accepted numpy/Python integer, rational and floating values are
normalised to float64 so the returned `Estimate`'s own arithmetic methods work. That
normalization is an approximation when the exact input is not representable in float64;
in particular, the nearest float64 to an exact value above 2**53 can be below the observed
count even though the exact input passed the floor check. The floor and ordering proofs
are about the exact input, not the rounded representation. A finite input outside
float64's finite range is rejected: positive infinity is reserved for a deliberately
unbounded estimate and must never arise accidentally from conversion.
The two frozen named estimator modules are registration-hashed and encode an exact
observed-count floor as `float(n)`; at the public boundary a finite numeric field exactly
equal to that encoding is therefore interpreted as exact `n` before validation. This does
not change their float64 output. Callable extensions receive no such translation because
they can return exact integers themselves. This is a calling convention, not proof that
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
non-finite statistic can be exactly the important unbounded upper-tail case. When all
statistics are finite, `interval_status` is `finite-draw-sensitivity`; that label is
literal. The endpoints quantify sensitivity of the point statistic under whole-row
resampling and are not a validated coverage interval.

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
