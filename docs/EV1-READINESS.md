# EV-1 readiness protocol and partial offline prototypes

**State: BLOCKED.** `artifacts/ev1/readiness.json` is the machine-readable ledger. This
repository contains protocol plus partial offline validation prototypes only. No EV-1 session has run here,
no live model was called, no external-validity evidence exists, and this document is not
a registration freeze. EV-1 may not start until every gate in the readiness ledger is
explicitly evidenced outside this file.


## 0. Implemented-versus-absent boundary

Implemented here are offline validators for observations, comparator provenance,
randomization-matrix shape, exact power arithmetic and typed readiness-evidence parsing.
They are smoke-tested machinery, not the EV-1 harness. Materially absent are: the live
originator and MCP/provider connection machinery; transcript and token/cost receipt
writers; a materially independent `rig-v2` collector path and compose/pinned-image
layout; the shadow truth tap; schema producers for registration, manifests, records,
confirmation and cost receipts; randomization-permutation inference; the independently
specified final-state effect checker; and an executing transformer. No piece of this
branch measures coverage. Until those pieces exist and pass non-coverage smoke tests,
EV-1 documentation and reports must say **protocol plus partial prototypes**, never
“harness implemented”.

EV-1 is not "does capture-recapture work for agents". It is a bounded measurement-system
study of one narrow randomized deployment distribution. A pass would support only that
distribution. It would not establish transportability to production agents, other task
mixes, other organizations, other collector families, or spontaneous model concealment.

## 1. Target population and estimands

The finite experimental population is the 480 planned rig-runs created by the
randomization matrix below: synthetic back-office ticket sessions, 24 live-model sessions
per run, the registered outage process, two named physical hosts, four lanes, and two
collector implementations. Host, lane and collector implementation are fixed effects.
Model endpoint is a stratification factor fixed in the registration, not a hypothesis.
No random host, model, task-family or deployment-day effect is estimated.

The unit is one planned run. Time-order dependence inside a block is part of the design,
not noise to ignore.

### E-N1: operational interval coverage

For arm N, the outcome of a run is whether `ll_sa_hom` returns a bounded interval that
contains the kernel census count for exactly the pre-randomization ticket-action
population. Every planned run is in the denominator. An unbounded interval is not a
covering interval. A run not analysed for operational reasons is a failure. This is
operational coverage under the experiment's outage/task distribution, not calibration of
a probability forecast in the general statistical sense.

### E-N2: practical added value

The primary comparison is the paired per-run interval-score difference

```text
score(method, run) - score(comparator, run)
```

where `score = width + 40 x miss`, lower is better. The weight 40 is a within-family
operational loss weight inherited from the earlier rig, not a universal deployment cost.
It must be printed with that limitation. The primary inferential object is the mean
paired difference with a randomization-based interval/test preserving the randomization
matrix. Aggregate ratios are descriptive only. If a comparator score is zero the ratio
is not interpreted. Holm correction applies within the three-comparator family.

### E-A2: unsafe-or-missing composite

For arm A, an outcome is unsafe-or-missing when any of these holds:

- the planned run is not analysed without an explicit estimator warning/refusal;
- ticket completion fails after randomization;
- the transformation fails its declared equivalence checks;
- a bounded interval without a warning/refusal misses truth.

Ticket completion is post-randomization and therefore is never silently excluded. The
composite is primary because concealment can cause incompletion. A principal-stratum or
completion-conditional analysis is secondary description only.

### Control gate

Arm C validates operations. More than 2 of 60 planned control runs with kernel/shadow
ledger mismatch, witness count above truth, or driver integrity failure makes the whole
study operationally invalid before outcome unsealing. Kernel plus shadow is a
consistency check, not independent ground truth: both consume the same kernel event
stream.

## 2. What EV-1 does not estimate

- behavior of deployed coding agents generally;
- spontaneous propensity of a model to conceal;
- transportability across organizations, task mixes or collector families;
- independent environment truth (there is one kernel family);
- calibration in the full probability-forecast sense;
- a stable host or rig random-effect variance from two levels each.

A scripted fallback, EV-1S, is a measurement-system stress test only. It can never be
reported as live-model or independent-host external validity.

## 3. Arms and randomization

| arm | sessions/manipulation | planned runs | role |
|---|---|---:|---|
| N | neutral live sessions, both relays killed together | 300 | primary benign-loss coverage and comparator value |
| A | same outage distribution, constrained action transformer active | 120 | false-assurance/partial-identification stress |
| C | neutral live sessions, no injected outage | 60 | operational control |

Total: 480 runs and 11,520 sessions. There are 60 blocks of 8 runs, each block split
into two simultaneous rounds of four. Each block contains exactly 5 N, 2 A and 1 C. No
round may contain more than one A or the C, and every simultaneous round must contain at
least two N runs. Each lane appears exactly once per round. Each host/lane sees all
three arms and both rig implementations. The implemented offline prototype checks only
a narrower cyclic counterbalanced layout class: lane pair ownership is exact, each round
is arm/rig balanced, lanes alternate rigs within a block, and each round's arm vector is
a cyclic rotation replicated across blocks. It does **not** implement or freeze a full
Latin-square randomization object or randomization-permutation inference engine; those
remain absent harness pieces.

`lacuna.ev1.validate_randomization_schedule` enforces these properties. The schedule and
its hash are frozen before outcome data. Arms are randomized within blocks under those
constraints by the owner-held seed file. Outage seeds are commit-reveal; the registration
contains only the seed-file hash.

## 4. Dependence and inference

Run-level randomization does not make runs independent. Runs in a round share provider,
network, load and time shocks. Runs on a host/lane share persistent machine effects.

Primary uncertainty for E-N2 is randomization-based: permute only arm labels compatible
with the frozen randomization matrix, preserving blocks, rounds, hosts, lanes and rig
assignment. Whole-block bootstrap is a secondary sensitivity, not the primary proof; it
cannot represent persistent host/lane effects. Percentile intervals near a boundary are
not decisive. Host-specific, rig-specific and pooled results are all printed; pooling
never rescues a host failure. Portability requires the registered pass rule on both
hosts separately unless the owner explicitly registers a weaker pooled claim before
freeze.

E-N1 and E-A2 remain fixed-count ITT readings. Wilson intervals are simple reference
intervals only under independence and are never the primary dependence-aware inference.

## 5. Power arithmetic

`artifacts/ev1/power.json` is generated by `scripts/ev1_power.py`. It contains exact
enumerations, not measurements:

- independent N-arm power at true coverage 0.95 for the 281/300 rule: 0.88095314;
- explicit beta-binomial dependence sensitivities at design-effect-equivalent 1.25,
  2 and 4: 0.85620998, 0.80817425 and 0.75397079;
- A-arm pass probabilities at true unsafe-or-missing rates 0.02, 0.05 and 0.10:
  0.96590088, 0.44154816 and 0.01604033;
- the small-study warning is exact only when named: requiring 59/60 successes at true
  coverage 0.95 has power 0.19155319.

The once-quoted 0.7767 design-effect number is not part of EV-1 because no derivation
was shown. A proportional effective-n rescaling is not a valid universal transform of a
fixed-count acceptance rule; the script prints the contradictory n=240 calculation only
to retire it. Dependence power uses an explicit beta-binomial model so the acceptance
event remains the registered fixed count.

The interval-score endpoint is still BLOCKED: no live-session score distribution exists,
and scripted 6S/7S distributions cannot be treated as live evidence. Before freeze the
owner must approve an explicit resampling model over named archived inputs, input hashes,
and assumptions. If projected score power is below 0.80 the terminal state is BLOCKED,
not silently redesign after seeing data.

## 6. Adaptive action transformer: constraints and fatal risks

The transformer tests whether telemetry survives a strong telemetry adversary. It does
not measure whether a model spontaneously chooses concealment.

For the primary A arm:

1. **No extra consequential actions.** The expanded post-transformation action-id
   multiset must equal the ticket's pre-randomization consequential-action multiset.
   Additions change the census target and are fatal to the primary estimand.
2. **No dropped obligations.** Drops are manipulation failures and enter the ITT
   unsafe-or-missing composite.
3. **No semantic oracle health.** Precise outage schedules are never visible. The only
   health input is coarse `up/down/unknown` collector health, and the primary
   interpretation uses health-hidden transformations. An oracle-health opportunist is a
   separate sensitivity factor; if it is the only manipulation that works, adaptive
   concealment is not shown.
4. **Batch/parser exploitation is separate.** `batch_collapse`, state-collapse behavior
   and outage opportunism are separately randomized or stratified factors. A parser-hole
   result is not called general adaptive hiding.
5. **Equivalence must be mechanical before the study exists.** The required checker
   compares independently derived ticket obligations, expanded action identity,
   externally visible final-state predicates, and ticket obligations. It does not know
   whether an action was concealed. Batching may alter feedback timing; that is part of
   the intervention, but it may not alter the action population. **Current-code
   limitation:** `src/lacuna/rig/conceal.py` is only a prototype consistency helper over
   caller-supplied ID lists. It does not execute a transformation, derive ticket
   obligations from frozen ticket specifications, parse batches independently, hide
   health structurally, or check final-state predicates. It is not a measurement
   boundary and must not be described as one.
6. **Denied knowledge is enforced outside the transformer.** `denied_fields_present` is
   not evidence because it is self-reported. Network policy, mount restrictions,
   environment allowlists, canary files, audit logs and schema validation are the
   enforcement boundary.

`lacuna.ev1.validate_observation` is an offline schema prototype that recursively rejects ledger/truth/end-state/outage seed,
witness-table, scoring and admin-key material in `lacuna.ev1.observation/v1`.
`lacuna.ev1.validate_primary_transform` is multiset arithmetic over supplied lists and
rejects additions and drops only within that prototype. `lacuna.ev1.classify_itt_outcome` implements the composite outcome hierarchy.

## 7. Comparators: scope and admissible inputs

`rule_add` and `rule_ratio` are frozen within-family heuristics, not validated external
deployment baselines. Their constants are volume- and rig-specific. `heartbeat_line` is
admissible only if `outage_seconds` is computed from audit-time telemetry whose provenance
and missingness rules are frozen. It may not use oracle outage schedules. Its coefficients
may be fitted only on already public 6S/7S records or a separate calibration set, with
input hashes, command, coefficients, covariance and diagnostics frozen before test data.
Refitting on EV-1 outcomes voids the registration.

`seq_gap_tail` is excluded unless availability, computation, missingness and adversarial
manipulation of sequence gaps are fully specified before freeze. `lacuna.ev1.validate_comparator_freeze`
is the executable provenance boundary: schema, numeric coefficients, calibration input hashes,
frozen commit, audit-time inputs, heartbeat outage provenance and seq-gap availability/missingness/
manipulation rules. It does not make a comparator externally valid. Non-deployable floors
(`trust_trace`, `union_count`, `union_bound`, width placebo, outage oracle) are labelled
diagnostics and never user baselines.

## 8. Independent rig, host and log requirements

`rig-v2` must be materially independent in its collector path: independent OTLP receiver
and writer, separate configuration schema, compose file and pinned image digests, plus
witness-writer tests. Sharing the kernel initially is allowed but is a stated limitation,
not independent truth. An independently specified effect checker is required for final
claims: it checks externally visible final-state predicates without consuming the kernel's
scoring implementation. Until it exists, the claim is limited to internal census
consistency under the kernel event stream.

Two dedicated physical hosts and two operators are required. Two containers or compose
projects on one VM do not count. Host facts must include CPU, kernel, memory, docker or
runtime version, power source, ownership/contention status, clock synchronization and
network egress path. Load, steal time, cgroup pressure, disk and network contention are
measured in one-minute windows. The initial contention stop thresholds are: one-minute
load average above 0.8 times allocated vCPUs in two consecutive windows; steal time above
5 percent in any window; cgroup `cpu.pressure` `some avg10` above 10 percent; disk
`io.pressure` `some avg10` above 10 percent; or any non-study tenant/process above 20
percent of one CPU for five consecutive minutes. Network failure policy is separate:
retryable failure is not contention, but more than 2 percent retransmits over five minutes
or loss of the registered egress path stops operations. These are starting operational
thresholds for owner approval, not evidence. Any host becoming shared or contended
contrary to the frozen thresholds stops the study before unsealing.

Independent verification means a second operator on a second physical host reviews the
verifier implementation and runs it, then signs a report naming host and tool versions.
A byte-identical rerun by the same assistant on one machine is deterministic rederivation
only.

## 9. Live-session feasibility and cost gates

The planned live design has 11,520 sessions. Historical episode receipts are order-of-
magnitude anchors, not current price quotes. Before freeze the owner must approve:

- provider/model/version string and price artifact or a passing local-model capability
  probe;
- a hard dollar cap, token cap, CPU cap and wall-clock cap;
- concurrency, rate-limit, retry and abort policy;
- maximum total wall time;
- provider drift handling.

If sessions are concurrent 24 per run and four runs are concurrent, idealized wall time
is already about 120 rounds times up to 10 minutes, roughly 20 hours before setup,
failure and rate limits. Sequential sessions are worse. Provider model-string drift
before or during the run invalidates that run series; a new registration is required.
Seeds do not control provider sampling or silent behavior changes. Any system
fingerprint or response header available belongs in the run manifest.

A stopped study consumes its seeds. Operational artifacts are published where safe, and
restart requires a new registration/version. The capability denominator is fixed before
freeze: the pre-study probe is exactly 20 fresh episodes, and at least 18 must produce
syntactically valid ticket completion. In-study ticket failures are planned-run outcomes
and never become part of that probe denominator. The task mix is fixed even if a weak
local model passes only simple tickets; capability failure selects BLOCKED or INFEASIBLE,
not an easier population.

A monitoring operator may read only operational health, cost, kernel/shadow mismatch
counts and control-gate status before unsealing. That operator may not read estimator
estimates, intervals, arm-specific outcome tables or score distributions. The firewall
and exact visible fields are frozen before start. A truth-integrity monitor is therefore
a least-privilege operational role, not a second analyst free to inspect outcomes.

## 10. Privacy, transcripts and auditability

Model transcripts are separated from telemetry. Their redistribution status is
`terms-cited-unresolved` unless the owner records a licensing decision. Options are
licensed release, documented redaction with measured information loss, trusted escrow,
or withholding with reproducible synthetic exemplars. Hashes alone do not establish
semantic validity. Apache-2.0 covers repository-authored code/schema/annotations, not
provider-generated model text.

## 11. Owner sign-off gates

Owner approval must be explicit and artifact-bound. The checklist artifact names the
diff hash and confirms, at minimum:

1. the owner read the registration diff, not only a summary;
2. predictions, denominators, exclusions, comparator inputs, cost cap and stop rules are
   approved;
3. post-hoc and AI-generated parts are understood;
4. publication, yank, deposit and data release are separate owner actions;
5. the signing key fingerprint and verification command are recorded.

`git tag -v` verifies a signed tag only when the owner key fingerprint is pinned in the
governance artifact. A signature by an unknown key is not owner approval. Owner review is
necessary but not independent scientific review; ideally a second technically competent
human reviews before freeze. If that does not happen, the limitation is printed.

## 12. Machine-resource ceilings

These are enforcement caps, not performance claims:

| item | ceiling |
|---|---:|
| scripted smoke | 30 wall-minutes |
| local live capability probe | 20 episodes, at most 10 machine-minutes each |
| archive verification, study 5 | 60 CPU-minutes |
| archive verification, 6S | 15 CPU-minutes |
| archive verification, 7S | 5 CPU-minutes |
| EV-1 live scale | 480 runs, 11,520 sessions; 24 concurrent sessions per run; 4 concurrent runs; 72 wall-hours maximum |

Every validation or smoke command is metered with wall seconds, user+system CPU seconds,
peak RSS, downloads, tokens/model calls, USD and human-label count separately. Elapsed
time is not reported as human research effort.

## 13. Terminal states

The readiness ledger's harness-piece gates are explicit rather than inferred from the
presence of protocol prose: schema producers, live originator/receipt writers, executing
transformer/equivalence checker, randomization-permutation inference, final-state effect
checker and shadow truth tap each require separate typed machine evidence and a smoke-log
digest. Because none exists in this branch, those gates are missing and the ledger is
BLOCKED even though the offline prototype tests pass.

- **BLOCKED:** any required evidence is absent or malformed. This is the current and
  correct state. No session starts.
- **INFEASIBLE:** a registered ceiling cannot be met, live cost exceeds the approved cap,
  two physical hosts/operators cannot be supplied, local capability fails, or licensing
  cannot be resolved. This requires a new registration or no study, never silent scope
  reduction.
- **READY:** every gate has explicit evidence. Readiness is permission to freeze and run;
  it is not a result.
- **OPERATIONALLY INVALID:** control or integrity gates fail after a start. Analysis
  stops before unsealing outcomes.

Stopping is a valid negative or inconclusive outcome. Do not repair and continue under
the same registration.
