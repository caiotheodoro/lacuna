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
| `count_table(counts)` | validates a capture-history count table and returns an independent `numpy.int64` copy |
| `estimate_table(counts, estimator="ll_bic_extended")` | validates the table, runs the numerical-behaviour gate, and returns an `Estimate` |
| `load_fixture()` | loads the versioned synthetic fixture packaged in the wheel |
| `numerical_report()` | a copy of the behavioural numerical gate and toolchain report |
| `cluster_bootstrap_point(episode_tables, statistic, reps=1000, seed=0)` | whole-cluster percentile bootstrap of a point statistic, with its scope in the result |

The fixture schema is `lacuna.public-fixture/v1`. It is synthetic and contains no customer,
tenant or transcript data. Cell order is binary history index: bit 0 is the first witness,
bit 1 the second, bit 2 the third. Cell 0 is the never-observed cell and must be zero.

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
bitwise-portable. `require_numeric_gate=False` is an explicit diagnostic escape hatch in the
library API, not a silent one: the result still carries the gate's checks in
`detail["numeric_gate"]`.

## Estimator extension recipe

An estimator extension is a callable. It receives a validated count table and returns
`lacuna.estimators.Estimate`:

```python
from lacuna.estimators import Estimate
import lacuna


def union_only(counts):
    n = int(counts[1:].sum())
    return Estimate("union_only", n, float(n), float(n), float(n))


estimate = lacuna.estimate_table(counts, union_only)
```

The API refuses an extension that does not return `Estimate`, reports the wrong observed
count, returns NaN, puts the point or interval below the observed count, or returns an
interval whose lower end is above its upper end. This is a calling convention, not proof
that the extension is statistically valid. A new estimator used in a
scientific claim still needs its own protocol, measurement and floor comparison; adding it
to this recipe is not registration.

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
sensitivity diagnostic, not validated uncertainty. Non-finite statistic draws are counted
as `nonfinite_draws`, never silently dropped from the report.

## Not in the stable surface

The CLI remains the audited way to read logs through a map file. The environment classes,
witness normalisers, study scripts and internal estimator modules are not a plugin
interface. Importing them is possible, but their names and call signatures may change with
the research code; the version promise above covers only the names in the table.
