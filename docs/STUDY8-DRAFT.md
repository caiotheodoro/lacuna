# Study 8 — pre-freeze protocol draft

This file is outside the frozen `docs/PREREG-*.md` glob. It is not a
registration. No τ² session, stressed run, estimate, registered draw, signed
tag, deposit or verdict exists.

## What has been seen before any freeze

- Committed studies 5, 6S and 7S, including their per-run rows and post hoc
  floor comparisons.
- `artifacts/study8/power.json`, generated from those committed rows by
  `scripts/study8_power.py`.
- No τ²-bench upstream data or environment behavior. `artifacts/tau2/design.json`
  does not exist.

## Registered-design arithmetic implemented

- Placebo paired-difference sample-size inputs reproduce the issue's values:
  study 5 requires 593, 6S requires 202, 7S requires 300 before rounding;
  rounding the maximum up to a multiple of 24 gives N(`r1`) = 600.
- The Wilson lower end first reaches 0.90 at 555 covered of 600.
- Other committed-floor sample sizes are far below the placebo requirement.
- The simulation uses the issue's required local precision: 2,000 outer
  replicates and 10,000 bootstrap draws. It resamples aligned per-row
  differences for all five floors, preserves the within-row pairing, zeroes
  every floor difference for a simulated set-aside run, and applies the
  fixed-seed block bootstrap used by the analysis.
- The N-rising rule is implemented: if power at the formula N is below 0.80,
  the candidate increases by the lane multiple of 24 until the first simulated
  power of at least 0.80, which is written as `n_80`. On the committed inputs
  the power at 600 already exceeds 0.80, so `n_80` and N(`r1`) remain 600.

## Dependencies that must land before freezing

1. #10 reproduction/verification preparation in final form.
2. #12 prior-tools external measurement authorized and completed if the
   secondary R arms are registered.
3. #13 source/lock/typecheck changes complete.
4. #14 τ² retail port, equivalence exclusions and `artifacts/tau2/design.json`.
5. #15 L2/release preparation that changes `src/` or lock state.

## Execution guard

`scripts/study8_runs.py` and `scripts/study8_analysis.py` refuse while the
registration, registered draw, seals or τ² design artifact are absent. That
refusal is a guard against accidental pilots, not evidence.

## Blocked actions

Signed tag `prereg-study8`, push, deposit/DOI, paid session recording, actual
rig runs, sealing, archive branch, one-shot analysis, verdict and README result
integration are all blocked on owner/paid/external authorization and the
dependencies above. The outcome cannot be chosen or rescued.
