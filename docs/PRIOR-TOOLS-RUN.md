# Prior-tools head-to-head — runtime and asset-freeze protocol

This file is the implementation-lane protocol for the future post hoc external
R comparison. It is not itself a decision entry, it authorizes no execution, and
no Docker image, R package, or prior-tool measurement output has been produced by
writing it. The measurement is **post hoc, nonconfirmatory, truth-limited and
descriptive** because the committed study tables and `ll_sa_hom` outcomes were
already visible.

The implementation files covered by this protocol are:

| file | SHA-256 at implementation commit | bytes |
|---|---:|---:|
| `containers/prior-tools/Dockerfile` | `606811a5db3a0529b135e66f7be39a94147104d694fd8eae06f5304044901655` | 11,800 |
| `containers/prior-tools/runner.R` | `4806b0220dd11a288b03e2fcd5cbc166154ea0956c3c7f0bc2b25eb19c91cba0` | 24,914 |

If either file changes before the asset freeze, these values are stale and the
governance lane must replace them in the freeze record with the new frozen file
hash. No measurement may use an unrecorded mutation.

## 1. Narrow question and non-claims

The only empirical question the future run can answer is:

> On the exact 480 committed pooled three-witness tables, what total-population
> intervals did the pinned MultipleSystemsEstimation, LCMCR, Rcapture and dga
> pipelines produce, and how did those intervals descriptively score against the
> already committed `ll_sa_hom` intervals?

It cannot support a broad confirmatory claim of estimator superiority. The
external tools receive only pooled three-witness count tables, while the
registered `ll_sa_hom` pipeline used additional session-level information. The
four external intervals are not the same inferential object: bootstrap/profile
frequentist intervals and posterior credible intervals are being placed beside
one another only descriptively. The tables are not independent identically
distributed replicate units. Nominal sign/bootstrap surfaces, if retained by the
harness lane, are dependence-ignoring sensitivity summaries and never decision
criteria. Existence agreement is descriptive pending the explicit semantic
mapping fixed below.

No tool row may be omitted, no failed tool may be replaced by another package or
by a lacuna implementation, and no output may be repaired after inspection.

## 2. Frozen input

The input is the deterministic LF-terminated ASCII CSV written by the already
committed offline writer:

- SHA-256: `d492061c0cb1c83092317713fc847cf2e632a65d124d170ed09914b33ba8ce79`
- rows: 480 data rows plus one header line
- bytes: 20,901
- header: `study,run,table_index,c0,c1,c2,c3,c4,c5,c6,c7`

Source artifact SHA-256 values:

| artifact | SHA-256 |
|---|---|
| `artifacts/study5/confirm.json` | `5c0b19b85143a4979556d062a8219c903cd248cec2113d4498ef5b7c67a7fdb5` |
| `artifacts/study6s/records.json` | `1d939f8b1de87edf1d9c3a8ae2d015c446916b738e2dfef3c03f032a0ffbe75b` |
| `artifacts/study7s/records.json` | `f43f363ec6a26f4f97b6c63e3518080050e629981ae777937e475d0c88db8c66` |

The CSV is truth-limited rather than cryptographically blind. It omits truth,
union counts, estimator rows, intervals, scores, coverage, seeds and targets.
Cell `c0` is the structural zero. Runner input validation requires the exact
hash, byte count, row count, monotone `table_index` sequence `0..479`, `c0 == 0`
and a positive total count. Any failure is structural and invalidates the run
before study rows.

### Bit order and capture-matrix conversion

Lacuna count index `i` encodes witness 1 in bit 0, witness 2 in bit 1 and
witness 3 in bit 2. The runner preserves that order in columns `w1,w2,w3`.
Only positive-count observable cells `1..7` are written to the standard R
capture matrix; zero-frequency nonzero histories contribute no expanded row
and, like unseen history `000`, are reconstructed as zero by the packages'
ingestion logic. This is the concrete reason the frequency-matrix contract is
positive-count rather than a fixed seven explicit rows. The conversion control
uses fixed counts `c1=7`, `c2=5`, `c4=3`, requires rows `(1,0,0,7)`,
`(0,1,0,5)`, `(0,0,1,3)`, and requires inversion back to cell indices
`(1,2,4)`.

The R array passed to dga is `array(as.numeric(c0:c7), dim=c(2,2,2))`, so the
first array dimension is witness 1 and moves fastest, matching the bit order.
Point estimation is permutation invariant, but this exact mapping is still part
of the environment record.

### Existence semantics

The eight identifiable pairwise three-witness hierarchical model labels, in the
offline harness order, are exactly:

`[1,2,3]`, `[12,3]`, `[13,2]`, `[23,1]`, `[12,13]`, `[12,23]`, `[13,23]`,
`[12,13,23]`.

The numeric labels in MultipleSystemsEstimation refer to the same witness
columns `w1,w2,w3`. `check_extended_MLE` status bit 1 is failure of the
Fienberg–Rinaldo existence condition and status bit 2 is the separate
rank/identifiability failure. Therefore statuses 0 and 2 are existence-positive
in the offline comparison; statuses 1 and 3 are existence-negative. The unseen
`000` row is omitted from the input matrix but is reconstructed as zero inside
`ingest_data`; this is the semantic mapping under which the comparison is made.
A disagreement is descriptive evidence about implementations/semantics, not
automatic proof of a bug.

## 3. Frozen public assets and package lock

The only base image is linux/amd64:

`rocker/r-ver:4.4.2@sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c`

The existing local `lacuna-rcheck:r4.4.2` image is evidence for the earlier
cross-check only. It is not used, mutated, retagged or treated as provenance for
this measurement.

### Posit Package Manager snapshot

Snapshot root:

`https://packagemanager.posit.co/cran/__linux__/noble/2026-10-23`

Frozen index values:

| index | bytes | SHA-256 |
|---|---:|---|
| `src/contrib/PACKAGES` | 5,412,307 | `71a9c8ad2c82a57db6fe04aa37557e2fe2dbce99a78f050c2c01c0581236f86e` |
| `bin/linux/4.4-noble/contrib/4.4/PACKAGES` | 6,075,011 | `02e61e3626ec33521b98b22280e4b5494cac0a7dd692fa5e7f33bf8c3903c696` |

The build uses the noble/R-4.4 binary content negotiation user agent

`R/4.4.2 R (4.4.2 x86_64-pc-linux-gnu x86_64 linux-gnu)`

and requires Posit binary installed-package tarballs. It does not silently fall
back to source compilation. For an upstream artifact marked as needing
compilation, the tarball must contain a `libs/` tree. Every artifact is verified
against the binary-index `Hash` field before unpacking. The complete closure,
including output serializer and base-adjacent dependency versions, is:

| package | upstream archive version | runtime `packageVersion` string | binary-index Hash (MD5) |
|---|---:|---:|---|
| MultipleSystemsEstimation | 1.3.2 | 1.3.2 | `55fabd10686975d6e02440655ae2f71f` |
| lpSolve | 5.6.23 | 5.6.23 | `e2195950b48b886518474e5fd8e6e3e6` |
| MCMCpack | 1.7-1 | 1.7.1 | `726ef096ea5ed39492801b5e585fccc9` |
| coda | 0.19-4.1 | 0.19.4.1 | `20101b12373def6216d2f179962a1711` |
| mcmc | 0.9-8 | 0.9.8 | `000d46d464223acc221f9570c6f9d65a` |
| quantreg | 6.1 | 6.1 | `1228a7bd1e8a52043998735562c2f420` |
| SparseM | 1.84-2 | 1.84.2 | `c224a4608becb5f19ecb92990957c303` |
| MatrixModels | 0.5-4 | 0.5.4 | `63e5061d26f128e599f940eb3df27044` |
| LCMCR | 0.4.14 | 0.4.14 | `791c4f19a101e278f1f6088d1bdda479` |
| Rcapture | 1.4-4 | 1.4.4 | `80bcbacdbfe9123599f562eaa7862751` |
| dga | 2.0.2 | 2.0.2 | `a0d6dd4ebfca469b7166137b097a0dc2` |
| chron | 2.3-63 | 2.3.63 | `28f876ce3e388e7dff69ad61badfbc5d` |
| Rcpp | 1.1.2 | 1.1.2 | `9dd48d3196bb0778b55a5dd31f5a39b8` |
| RcppArmadillo | 15.6.2-1 | 15.6.2.1 | `33e6d7b3e366eb6af3ea4b2f3503e3ed` |
| jsonlite | 2.0.0 | 2.0.0 | `39dc363107c0db00147a00375ab0b99e` |
| Matrix | 1.7-6 | 1.7.6 | `38441ab3923417e0b8da82e877ce3afc` |
| MASS | 7.3-66 | 7.3.66 | `bc56bd06259a06f77aaa8793e9a492e4` |
| lattice | 0.23-1 | 0.23.1 | `b12b30588a0f572addee24e46faddb2a` |
| survival | 3.8-12 | 3.8.12 | `a8ea45ba3607413da8a97c11229ab462` |

The Rcapture spelling distinction is deliberate: the archive filename and
upstream version are `Rcapture_1.4-4`; the runtime string is `1.4.4`. The same
hyphen-to-dot runtime spelling rule applies to the other hyphenated upstream
versions. Both spellings are carried in `/opt/prior-tools/package-lock.json` in
the image.

The MD5 values are provider-index artifact hashes, not independent security
proof. Their authority chain is the frozen SHA-256 of the exact binary package
index plus the immutable dated snapshot. A mismatch is a kill criterion, never a
reason to float or substitute an artifact.

### Ubuntu noble GSL

The exact Ubuntu snapshot ID is `20261023T000000Z`. The Dockerfile does not use
floating apt archive state or an unverified snapshot interface. It downloads
exactly these immutable noble deb URLs and requires exact SHA-256 digests before
installation:

| package | deb SHA-256 |
|---|---|
| `libgslcblas0` | `34ba0c31dd59224734a8cfba704ac381a11bcdb2ba91ff09888e8eda173617d4` |
| `libgsl27` | `a633774cf0eb1e5cd9fa7671da18ce503ef4d31585d52e27c56de7effcdb321e` |
| `libgsl-dev` | `a93350a23826d58dff49bcd6fdcbcd669c9571ff5d9b3f10ac0bdb337503d581` |

The URL base is
`https://snapshot.ubuntu.com/ubuntu/20261023T000000Z/pool/universe/g/gsl/` and
the filenames are the package/version/architecture names
`libgslcblas0_2.7.1+dfsg-6ubuntu2_amd64.deb`,
`libgsl27_2.7.1+dfsg-6ubuntu2_amd64.deb`, and
`libgsl-dev_2.7.1+dfsg-6ubuntu2_amd64.deb`. Installation is `dpkg -i` over
exactly those local verified files; there is no `apt-get update` and no fallback
archive. The build then verifies all three `dpkg-query` versions exactly as
`2.7.1+dfsg-6ubuntu2`. At measurement startup the runner repeats the dpkg query
and requires the LCMCR shared object to link `libgsl.so.27` and
`libgslcblas.so.0` in `ldd` output.

### Image redistribution

Public package use is lawful ordinary open-source use, but the derived combined
Docker image is not to be redistributed. Publish the Dockerfile, lock,
manifests, image digest and JSON evidence. License/notice review would be
required before any derived-image redistribution.

## 3A. Pre-outcome input-correction surface

Independent pre-outcome verification found that the first written CSV reset
`table_index` at study boundaries while this protocol and the runner require the
physical pooled sequence `0..479`. No measurement invocation had happened. The
voided input was SHA-256
`8b1f083ef0cc29e0518361d43380980b5e58348f75a624320cfcc30f20d7c096`, 20,727
bytes and 480 data rows. The corrected input is the SHA-256, byte count and row
count in section 2. It preserves every `study`, `run` and `c0..c7` source field
in committed-study order and changes only the pooled physical `table_index`.

Because the runner correctly refuses unknown input bytes, correcting the input
required a matching runner constant correction. The authorized measurement image
is not the voided first image. It is the local image/config id

`sha256:eadf81ce3858b80e94d93d615bdd102215cc8ff812fa4ec05fb7f58fe832de16`

whose twelve lower layers are exactly the first image's layers and whose correction
layer is the offline copy transaction replacing the visible
`/opt/prior-tools/runner.R` file with the byte-pinned runner above. Docker records
the parent directory metadata entries `/opt` and `/opt/prior-tools` as changed by
that copy; the only changed file payload is `runner.R`. The correction was performed offline with no study input mounted
and without executing `runner.R`; content verification copied files out of a
never-started container and matched the package lock and runner byte-for-byte.
This derivation is a pre-outcome input correction, not a measurement and not a
provenance refresh. Any timeout, nonzero exit, missing or partial output,
structural-control failure or infrastructure failure after the future invocation
starts is a failed measurement and is never repaired or retried.

## 4. Dockerfile semantics

`containers/prior-tools/Dockerfile` is the only build recipe for the base,
package and original runner image. The single authorized pre-outcome exception is
the offline correction derivative in section 3A, whose lower layers are byte-for-byte
the image produced from this recipe and whose correction layer is the audited
offline copy transaction described there. The recipe's required semantics are:

1. use the exact linux/amd64 base digest above;
2. use the exact Ubuntu deb URLs and SHA-256 digests above;
3. verify both Posit index byte counts and SHA-256 hashes before package
   retrieval;
4. download only exact `package_upstream-version.tar.gz` names from the frozen
   Posit snapshot using the frozen binary user agent;
5. verify each binary artifact MD5 against the frozen lock;
6. require an installed-package tarball tree containing exactly the package
   name, `DESCRIPTION` and `Meta/package.rds`; require `libs/` when the index
   marks the package as needing compilation;
7. unpack binaries without source compilation and never call a dependency
   resolver that can float versions;
8. verify every runtime `packageVersion` string exactly;
9. write `/opt/prior-tools/package-lock.json` containing upstream/runtime
   spellings, binary URLs and hashes, Posit index hashes, exact apt deb
   URLs/digests, the captured sha256sum version, R/libcurl download evidence
   and base digest;
10. copy `runner.R` read-only and run as numeric uid/gid `1000:1000`;
11. freeze the numerical thread environment at one thread for OMP, OpenBLAS,
    MKL, BLIS, VECLIB, NumExpr and RcppParallel.

R 4.4.2 does not provide `tools::sha256sum`. All SHA-256 validation therefore
uses the pinned-base executable `/usr/bin/sha256sum`, never an R 4.5 API. For
in-memory input bytes the runner writes a byte-exact temporary file, invokes
that absolute executable, requires exit status zero, exactly one well-formed
stdout line, empty stderr and a lowercase 64-hex digest, and captures the first
`sha256sum --version` line in the environment evidence before study rows.

The build may use the network because package installation is infrastructure.
The study input is not present in the build context and must not be mounted or
inspected during the build. A package installation failure before input mount is
an infrastructure failure and may be corrected before freeze; after the
measurement invocation starts there is no repair.

## 5. Exact command-manifest shape

The execution lane owns a measurement root and serialization-lock root outside the
tracked tree. Before using the command manifest, set them without embedding any
machine-specific home path in this repository, for example:

```sh
export REPO_ROOT=/path/to/lacuna
export MEASUREMENT_ROOT=/path/to/research-measurements/lacuna-prior-tools-run
export LOCK_ROOT=/path/to/research-measurements/locks
```

The execution lane owns `$MEASUREMENT_ROOT/`
and the serialization lock `$LOCK_ROOT/lacuna-prior-tools.lock`.
No other lane may write there during execution.

### Infrastructure preflight

Immediately before build, record and require:

- at least 3.5 GiB free on `/`;
- one serialized build lane under the lock;
- no pruning or deletion of Docker images/build cache;
- the build context contains only `Dockerfile` and `runner.R`;
- the study input has not been copied into the build context.

Stop before build if layer reuse cannot be established and the remaining margin
would fall below these gates. At least 2.0 GiB must remain after build before
measurement.

### Input and output preparation

```sh
mkdir -p \
  $MEASUREMENT_ROOT/output \
  $LOCK_ROOT
test ! -e $MEASUREMENT_ROOT/stdout.txt
test ! -e $MEASUREMENT_ROOT/stderr.txt
test ! -e $MEASUREMENT_ROOT/exit-status.txt
# The writer itself refuses overwrite:
PYTHONPATH=$REPO_ROOT/src \
  python3 $REPO_ROOT/scripts/prior_tools_h2h.py \
  --write-estimation-input \
  $MEASUREMENT_ROOT/estimation.csv
test ! -e $MEASUREMENT_ROOT/output/raw-output.json
test -z "$(find $MEASUREMENT_ROOT/output -mindepth 1 -print -quit)"
```

### Build, before measurement freeze

```sh
flock $LOCK_ROOT/lacuna-prior-tools.lock \
  docker build --platform=linux/amd64 \
    --iidfile=$MEASUREMENT_ROOT/image.id \
    -t lacuna-prior-tools:preoutcome \
    $REPO_ROOT/containers/prior-tools
```

The image build occurs before measurement freeze. The image id/config digest in
`image.id` and the exact measurement command are then recorded in the
measurement-freeze entry. The placeholder below must be expanded to that exact
image id in the frozen command manifest. If this daemon does not accept a local
image id as the image reference, the manifest may use the unique tag but must
record and immediately verify the image id/config digest; any mismatch kills
execution.

### Exactly one measurement invocation

```sh
set +e
flock $LOCK_ROOT/lacuna-prior-tools.lock \
  docker run --rm --network=none --read-only \
    --cap-drop=ALL --security-opt=no-new-privileges \
    --cpus=2 --memory=4g \
    --env BLIS_NUM_THREADS=1 \
    --env MKL_NUM_THREADS=1 \
    --env NUMEXPR_NUM_THREADS=1 \
    --env OMP_NUM_THREADS=1 \
    --env OPENBLAS_NUM_THREADS=1 \
    --env RCPP_PARALLEL_NUM_THREADS=1 \
    --env VECLIB_MAXIMUM_THREADS=1 \
    --tmpfs /tmp:rw,noexec,nosuid,size=128m \
    --mount type=bind,src=$MEASUREMENT_ROOT/estimation.csv,dst=/input/estimation.csv,readonly \
    --mount type=bind,src=$MEASUREMENT_ROOT/output,dst=/output \
    <expanded-local-image-id> \
    /usr/bin/timeout --kill-after=30s 86400 \
    Rscript /opt/prior-tools/runner.R /input/estimation.csv /output \
  > $MEASUREMENT_ROOT/stdout.txt \
  2> $MEASUREMENT_ROOT/stderr.txt
status=$?
printf '%s\n' "$status" > $MEASUREMENT_ROOT/exit-status.txt
exit "$status"
```

The 86,400-second in-container `/usr/bin/timeout` bound (with a 30-second kill grace), two CPUs, 4 GiB memory ceiling, tmpfs size and progress cadence
are operational controls, not scientific parameters, but once frozen they are
part of the environment record. A timeout, nonzero exit status, missing output,
partial output write or structural-control failure invalidates the measurement;
it is reported as failed and is not repaired or retried as a measurement.

No repository, home directory, Docker socket, secret environment variable,
truth file, estimator artifact or score input is mounted. The only input mount
is the frozen CSV at `/input/estimation.csv`, read-only. The only writable
persistent mount is the initially empty `/output` directory.

## 6. Runner invocation semantics

The runner is called exactly once as:

`Rscript /opt/prior-tools/runner.R /input/estimation.csv /output`

It contains no network access, repository path, truth/score join or retry loop.
It prints structural-control progress and row-completion progress every 25 rows
plus the final row. It writes one machine-readable file,
`/output/raw-output.json`, through `raw-output.json.tmp` followed by one rename.

### Structural controls inside the invocation

Before any study row is processed, the runner verifies:

1. input byte length, SHA-256, LF termination, exact header, 480 rows,
   `table_index` sequence, nonnegative integer fields, structural zero and
   positive total;
2. the fixed bit-order inversion control in section 2;
3. every runtime package-version string in the package lock;
4. exact dpkg GSL versions and LCMCR's dynamic GSL linkage;
5. exact one-thread numerical environment variables and successful capture of the
   pinned-base `sha256sum (GNU coreutils)` version line;
6. availability of `dga`'s `graphs3` object;
7. frozen API-shape smoke calls on fixed toy data. These calls are structural
   controls only. They use small non-measurement settings, assert type/shape
   and finite structure, and are never used to tune a value.

Failure of any control stops before study rows and makes the execution invalid
under the single-attempt rule.

### MultipleSystemsEstimation

For each row:

```r
estimate_population_bic(
  zdat,
  nboot = 1000L,
  iseed = 1234L,
  alpha = c(0.025, 0.975),
  maxorder = 2L,
  ntopmodels = NULL,
  return_details = TRUE,
  maxmodel = 100000L
)
```

The point is `estimate["total"]`; the endpoints are the total-row BCa columns
`0.025` and `0.975`. `maxorder=2` is explicit because the three-way interaction
is unidentified for three witnesses. `ntopmodels=NULL` retains all available
three-list models under the package's rule. Missing or nonfinite endpoints are
malformed output and become an unbounded final row; they are not imputed.

For existence, `check_extended_MLE(zdat, model)` is called independently for
the eight labels in the fixed order above. Raw integer statuses are preserved;
malformed or erroring checks are recorded as missing raw statuses plus captured
detail, never invented.

### LCMCR

The input is not the tabular frequency matrix. It is a data frame of expanded
individual rows in lacuna table-index order `1..7`: every positive-count history
contributes exactly its frequency repetitions, columns `w1,w2,w3` are two-level
factors labelled `0`/`1`, and bit 0 remains witness 1. This representation and
constructor thinning 10 are part of the frozen scientific contract.

For each row, the seed is the nonnegative signed-R-integer-compatible 31-bit
value formed from the low little-endian 31 bits of the first four bytes of
`sha256("lcmcr|" + study + "|" + run + "|" + table_index)` with no trailing
newline. Constructor:

```r
lcmCR(
  captures,
  tabular = FALSE,
  in_list_label = "1",
  not_in_list_label = "0",
  K = 5L,
  a_alpha = 0.25,
  b_alpha = 0.25,
  buffer_size = 10000L,
  thinning = 10L,
  seed = seed,
  verbose = FALSE
)
```

Posterior sampling:

```r
lcmCR_PostSampl(
  object,
  burnin = 10000L,
  samples = 1000L,
  thinning = 100L,
  clear_buffer = TRUE,
  output = FALSE
)
```

The draw vector must have exactly 1,000 finite numeric values. The point is the
posterior median. The interval is the equal-tailed 95% posterior interval using
R `quantile(..., type=7)`. No stationarity/convergence validation is performed
by the package call; that limitation must be printed beside every descriptive
surface. One frozen sha256-derived seed instantiation is reproducible but does
not erase Monte Carlo error.

### Rcapture

First pass:

```r
closedpMS.t(
  zdat,
  dfreq = TRUE,
  h = NULL,
  h.control = list(),
  maxorder = 2L,
  forced = 1:3,
  stopiflong = TRUE
)
```

The selected model is the first minimum finite BIC among rows with finite
abundance, finite BIC, finite `infoFit`, and nonnegative `infoFit` (thus rows
with fit errors are excluded, while warnings remain recorded). Then:

```r
closedpCI.t(
  zdat,
  dfreq = TRUE,
  mX = selected_model,
  h = NULL,
  h.control = list(),
  mname = selected_model,
  alpha = 0.05,
  fmaxSupCL = 3
)
```

The point and endpoints are the `abundance`, `infCL` and `supCL` columns of the
returned `CI` table. If an upper endpoint is returned as text such as `>cap`,
or any endpoint is missing/nonnumeric/nonfinite, the row is malformed/unbounded
rather than clamped to the cap. `infoCI`, fit warnings, CI warnings and CI
errors are carried in detail.

### dga

The graph object is exactly `data(graphs3, package="dga")`. For observed count
`n`, the missing grid is exactly `Nmissing <- 1:(20*n)` and the prior is exactly
`logprior <- rep(0, length(Nmissing))`; there is no zero-missing grid point.
The call is:

```r
bma.cr(
  Y = array(as.numeric(counts), dim = c(2, 2, 2)),
  Nmissing = Nmissing,
  delta = 0.125,
  graphs = graphs3,
  logprior = logprior,
  log.prior.model.weights = NULL
)
```

Model-averaged missing-count masses are column sums normalized over the
truncated grid. The point is the posterior median of total `N = n + Nmissing`:
the first grid total whose normalized cumulative mass is at least 0.5.
Endpoints are the same discrete inverse-CDF rule at 0.025 and 0.975. The exact
diagnostics are `cap_posterior_mass` (normalized mass at the upper grid
endpoint) and boolean `cap_quantile` (true when any point/interval quantile
selects that endpoint). A finite endpoint at the cap is not clamped silently or
treated as proof about mass beyond the grid; it is a truncated-grid posterior
summary with the cap diagnostic carried.

## 7. Error and warning semantics

Every one of the 480 input rows appears exactly once in raw output. Within every
row all four tool entries exist. Categories are:

1. tool exception/error: status `error`, null numeric fields, full captured
   condition message in `detail.tool_error`; the assembler must represent the
   final interval row as unbounded;
2. missing, malformed or nonfinite numeric output: the same unbounded-error
   treatment, with no clamping;
3. finite ordered numeric output: retained exactly as produced;
4. warnings: retained as text in detail and never silently converted to either
   success or failure;
5. infrastructure crash after invocation start: invalid run, not a table-level
   tool outcome;
6. truncation diagnostics, including dga grid-cap mass and Rcapture cap text:
   explicit detail, never a hidden finite substitution.

No row is dropped because every tool fails. No successful numeric value is
capped to make it finite.

## 8. Raw output contract

`raw-output.json` has schema `lacuna-prior-tools-raw-v1` and contains:

- `input`: fixed path, SHA-256, byte count and row count;
- `environment`: R version/platform, upstream/runtime/actual package-version
  maps, GSL dpkg/linkage output, exact numerical-thread variables, and pinned-base `/usr/bin/sha256sum` path/version/mechanism evidence;
- `controls`: the structural-control booleans;
- `rows`: one object per input row with `study`, `run`, `table_index`,
  `observed_count`, `tools.{mse,lcmcr,rcapture,dga}`, and `existence.mse` raw
  statuses plus existence detail/semantics.

Each tool object has `status`, `point`, `lo`, `hi` and `detail`. Error numeric
fields serialize as null. The assembler lane, outside the isolated container,
is responsible for joining these raw intervals to the committed outcomes,
constructing unbounded rows, scores, coverage and nominal comparison summaries,
and validating the result. That join is forbidden inside this runner.

After output, raw output bytes, stdout bytes, stderr bytes, exit status and the
command manifest are hashed/sealed before assembly. A deterministic reexecution
after sealing can be a reproduction check only; numerical differences are
reported as reproduction discrepancies and never silently replace the primary
sealed artifact.

## 9. Governance text prepared for the decision lane

This section is text for the governance lane only. It is not appended here to
`docs/DECISIONS.md`, and no freeze is claimed by this file.

### Asset-freeze entry

```text
**DMMM. Prior-tools asset freeze before infrastructure execution (YYYY-MM-DD
UTC).** Post hoc and nonconfirmatory: the committed study tables and
`ll_sa_hom` outcomes were already visible; no head-to-head output from
MultipleSystemsEstimation, LCMCR, Rcapture or dga on those tables has been
produced or inspected. This entry freezes commit <40-hex>,
docs/PRIOR-TOOLS-RUN.md <hash>, containers/prior-tools/Dockerfile <hash>,
containers/prior-tools/runner.R <hash>, linux/amd64 base image
rocker/r-ver:4.4.2@sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c,
Posit noble snapshot 2026-10-23 with source-index SHA-256
71a9c8ad2c82a57db6fe04aa37557e2fe2dbce99a78f050c2c01c0581236f86e and
binary-index SHA-256
02e61e3626ec33521b98b22280e4b5494cac0a7dd692fa5e7f33bf8c3903c696,
the complete package lock in the protocol, exact immutable Ubuntu noble GSL deb
URLs and SHA-256 digests at snapshot 20261023T000000Z. Package installation and
image construction are infrastructure, not measurement. The study input is not
mounted or inspected during build. A hash/platform/package/GSL mismatch kills
the lane; no snapshot, package, base image or argument may float. Reversal:
remove this entry and all derived artifacts before any measurement input is
mounted.
```

### Measurement-freeze entry

```text
**DNNN. Post hoc truth-limited prior-tools head-to-head frozen before outcome
(YYYY-MM-DD UTC).** Post hoc and nonconfirmatory: the committed study tables
and `ll_sa_hom` outcomes were already visible; no head-to-head output from
MultipleSystemsEstimation, LCMCR, Rcapture or dga on those tables has been
produced or inspected. Under asset-freeze entry DMMM, the measurement image was
built without the study input. This entry freezes commit <40-hex>, protocol
<path/hash>, runner <path/hash>, Dockerfile <path/hash>, input CSV SHA-256
d492061c0cb1c83092317713fc847cf2e632a65d124d170ed09914b33ba8ce79 (480 rows,
20,901 bytes), source artifact hashes
5c0b19b85143a4979556d062a8219c903cd248cec2113d4498ef5b7c67a7fdb5,
1d939f8b1de87edf1d9c3a8ae2d015c446916b738e2dfef3c03f032a0ffbe75b and
f43f363ec6a26f4f97b6c63e3518080050e629981ae777937e475d0c88db8c66,
linux/amd64 base image
rocker/r-ver:4.4.2@sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c,
Posit noble snapshot 2026-10-23 and index hashes
71a9c8ad2c82a57db6fe04aa37557e2fe2dbce99a78f050c2c01c0581236f86e and
02e61e3626ec33521b98b22280e4b5494cac0a7dd692fa5e7f33bf8c3903c696,
complete package/apt lock <hash>, final measurement image digest <sha256:...>,
and command manifest <hash>. Exactly one measurement container invocation is
authorized. It runs with network disabled and no repository, truth, seed,
estimator-row or score input; only the frozen CSV is mounted read-only and an
empty output directory is mounted for raw output. Every tool error or
nonfinite tool result becomes an unbounded row with its detail; no row is
omitted, no package or argument is substituted, and no method edit or retry
occurs after this invocation starts. Structural-control failure makes the run
invalid and reportable as failed rather than repairable. Score, coverage, sign
and bootstrap surfaces are descriptive only for the 480 committed tables;
sign/bootstrap inference is nominal and dependence-ignoring. Existence
agreement is descriptive pending the frozen semantic mapping. Reversal: remove
this entry and every artifact derived from the run; do not edit the already
committed source studies or their registered verdicts.
```

## 10. Kill criteria

Before input mount, stop with no measurement result if any of these occurs:

- base image digest/platform, Posit snapshot URL or either package-index hash
  mismatches;
- a required package/version/artifact hash is absent or incompatible,
  including any Rcapture upstream/runtime spelling mismatch;
- exact noble GSL versions or dynamic linkage cannot be pinned and verified;
- disk margins are unmet, or layer reuse/preflight creates inadequate margin;
- a package artifact is not established as the required Posit binary artifact;
- final image id/config digest or command manifest cannot be digest-identified;
- ownership of the output directory or lock is contested.

After the single invocation starts, the run is invalid if any of these occurs:

- input hash, byte count, row count, structural-zero or bit-order validation
  fails;
- network availability, a repository mount, secret mount or truth/estimator
  input is discovered inside the container;
- package-version, GSL, thread-environment or API-shape smoke control fails;
- runner crash, timeout, output-write error, partial output or nonzero exit;
- CPU/memory/tmpfs/serialization boundaries are exceeded;
- anyone inspects partial output and uses it to choose a repair, package,
  argument, seed, cap or retry.

The correct response to a kill criterion is a reported invalid/killed run or a
pre-outcome governance change. It is never silent substitution.

## 11. Post hoc terminal invalid invocation evidence (D169)

Sections 1-10 remain the frozen pre-invocation protocol history. This section is
post hoc negative-evidence governance, not a repair, continuation, measurement
result or second protocol.

The single invocation spent under D166 failed before input validation because
the frozen runner text did not parse. Its preserved process evidence is exact:
exit status bytes `1\n`, zero stdout bytes, stderr exactly
`Error: '\(' is an unrecognized escape in character string (<input>:12:27)`
followed by `Execution halted`, and an empty output directory. The machine-readable
negative-evidence record is `artifacts/robustness/prior-tools-invalid-invocation.json`
(schema `lacuna-prior-tools-invalid-invocation/v4`). It is infrastructure evidence
only: no raw output, completed row, tool outcome, estimator reading or scientific
comparison exists from that invocation, and issue #12 is not closed as a successful
comparison. The spent invocation is terminal and is never repaired, retried,
reinterpreted or completed as that measurement. Any future second attempt would
require separately registered owner-authorized pre-outcome governance and would be
a different measurement.

Offline validation of the record uses:

```sh
uv run python scripts/prior_tools_invalid_invocation.py --check --mode clean
```

A copied or otherwise unauthenticated evidence root may be content-checked with:

```sh
uv run python scripts/prior_tools_invalid_invocation.py --check --mode content \
  --evidence-root "$EVIDENCE_COPY_ROOT"
```

Content mode compares bytes, hashes and nanosecond mtimes and prints the inspected
root, but its success is explicitly **not original-host certification**. On the
host preserving the static evidence, exact current-object validation uses the
canonical root named in the artifact:

```sh
uv run python scripts/prior_tools_invalid_invocation.py --check --mode host \
  --evidence-root "$MEASUREMENT_ROOT"
```

Original-host mode prints the inspected root and additionally binds current
device, inode, link-count, change-time and modification-time metadata for the
root, output directory and serialized evidence files. It fails closed for copied
roots, hardlink or symlink substitution, nonregular objects and ambiguous roots.
That certification concerns current-object continuity at validation time only;
it does not prove the negative of unrecorded historical host actions. All modes
are read-only. None invokes Docker, R, a measurement runner or a repair path.

The machine-readable terminal state includes the exact enumeration
`same_measurement_retry: never`. The field has no default: absence never means
permission, a wrong enumerant fails validation, and any exception would require a
new explicitly structured owner-authorized object rather than prose.

Governance prose is deny-by-default. The validator treats every logical unit
naming the spent invocation, D166, prior-tools or the same measurement as
governed, whether or not repair, retry, retrial, rerun, permission,
authorization or execution vocabulary is recognized. It accepts a governed unit
only when its complete whitespace-normalized text is explicitly registered in
`scripts/prior_tools_invalid_invocation_templates.json`. Unknown wording is
unreviewed governance and fails closed; it is not interpreted as permission or
prohibition. This is controlled-template matching, not general NLP contradiction
detection, and registration does not prove owner intent. Bare `measurement` or
`run` wording that does not name those explicit targets is outside the target
boundary. Adding controlled governance prose requires explicit registration in
the template file. Registry entries are typed only as `exact-control` or
`exact-negative-prohibition`; the symbolic placeholders are limited to
`MEASUREMENT_ROOT`, `PRE_FREEZE_VERIFICATION`, `PRE_FREEZE_WORKTREE` and
`PRIOR_TOOLS_LOCK`, whose values are fixed by the validator rather than supplied
by prose.
