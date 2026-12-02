# Confirmatory result

> **Superseded in part (D44, D49, D50).** The registered verdict below stands,
> but at 3000 replicates H1's coverage is 0.893 under signature linkage, below
> the 0.90 bar; the shortfall is linkage (0.948 with exact matching), and
> linking by the shared tool-call id restores 0.946 post hoc. Read the paper's
> §6 and §8 for the current account.

> **Reproduction note (D60).** The tables below are the committed
> `artifacts/thinning/confirm.json`. `make repro-headline` reproduces H1-H4 and
> every `ll_bic`, `ll_independence` and union figure exactly. Two estimators
> differ slightly at `fin_mid_rho100` on a rerun with current libraries (8
> fields; boundary fits, likely a numpy/scipy change since the run), and the
> `ll_average` and `strat_lc_gated` rows of that section carry the old values:
> `ll_average` unbounded 0.57 (exact matching) and 0.67 (signature) against 0.64
> and 0.63 here, mean width 74.86 and 74.55 against 76.06 and 73.76, and
> `strat_lc_gated` gap detection 0.0 against 0.01 (signature). No published number
> depends on them.

> **Reproduction note, limited (D119, D120, D121).** "Exactly" in the note above is
> what D60 observed on the machine and libraries of its day. It does not hold on
> other machines, and "No published number depends on them" does not extend to what
> was found since. What reproduces to the digit in every rerun on record is H1-H4
> with their detail strings, every cell of `fin_mid`, and at `fin_mid_rho100` every
> estimator that fits no W1:W2 term (`ll_independence`, the anchors, `trust_trace`,
> `union_count`, `union_bound`). The four that fit it (`ll_bic`, `ll_average`,
> `lc_gated`, `strat_lc_gated`) do not: at rho = 1 the cells "exactly one of W1, W2"
> are zero by construction, the fit with that term has its maximum at infinity, and
> whether the iteration in `src/lacuna/estimators/loglinear.py` stops as converged or
> meets a singular matrix one step earlier depends on the OpenBLAS kernel numpy loads.
> A fit that fails makes `ll_bic` refuse (an interval with no upper end) or hands BIC
> another model. Eight reruns on one Linux machine, two numpy builds by four kernels
> (`tests/fixtures/repro/kernel_sensitivity.json`), differed from the committed
> artifact in 11 to 32 cells of that section and none matched it in all; the largest
> moves were 0.03 of the replicates for `ll_bic`, 0.14 for `ll_average`, 2.9% of a
> mean width, and 0.78 of a committed RMSE in one rerun where one replicate's failed
> fit moved `ll_bic`'s RMSE under exact matching from 18.11 to 32.26 and its coverage
> from 0.95 to 0.94. One rerun (numpy 2.5.4, kernel Prescott) had no failed fit and
> gave every `ll_bic` and `lc_gated` cell below to the digit, so the `ll_bic` rows
> are what the estimator gives when no fit fails. The `fin_mid_rho100` section below
> and the cells `MEASUREMENT_CARD.json` copies from it (`ll_bic` bias, RMSE, width
> and gap detection) are therefore the committed run of seed 4242, and are not
> reproducible to the digit off the machine that made them. `make repro-headline`
> now holds those cells to a declared envelope and says so when it passes on one
> (`NOT AN EXACT REPRODUCTION`); `--strict` is the exact test. The estimator is not
> changed (it is frozen), and the command has not been rerun on the machine that
> made the artifact.
>
> **The envelope did not hold on hosted hardware (D143, 2026-12-01).** On GitHub's
> runners (OpenBLAS kernel SkylakeX) `make repro-headline` exited 1, four jobs of
> four (D144 adds the fourth): `ll_bic` under signature linkage at `fin_mid_rho100` gave bias 29.26 for
> the 1.53 below and RMSE 278.58 for the 19.53 below, outside the bound, and H3's
> detail string read `+0.020` for `+0.010` with its verdict unchanged
> (`tests/fixtures/repro/hosted_runs.json`). With the kernel pinned to Haswell the
> same runners stayed inside the envelope. So the `ll_bic` cells of the
> `fin_mid_rho100` section are one kernel's, more than the note above allows, and
> the bounds of D121 are not a bound on what another machine gives. Nothing below
> is changed.

Pre-registered in `docs/PRE-REGISTRATION.md`, frozen in commit `6ea27e2`
before this run existed. Tested on two loss configurations held out of every
exploratory run and of the estimator selection in D27, so the estimator was
not chosen on the data that tests it.

21 of 24 episodes completed. Three were lost and the run continued past them
(D30). Two of those losses were a harness defect, not transient errors (D33);
the verdict below is on the 21 as registered, and D33 reports a labelled
supplement. N = 828 actions. Headline linkage is
effect-signature, what an auditor without ground truth can compute.

> **Read with D36 first.** The registered verdict below is on seed 4242 and the
> 21 completed episodes. Across four loss seeds its H1 coverage averaged 0.915,
> within one Monte Carlo SE of the 0.90 threshold, and seed 3 would have
> failed it. With the three lost episodes restored (lost to a
> trajectory-dependent harness fault, D33 and D34), H1 fails at 0.877. H2, H3
> and H4 hold throughout.

## The four hypotheses

Source: `artifacts/hypotheses.json`, from `artifacts/thinning/confirm.json`.

| | claim | result |
|---|---|---|
| **H1** recovery | `ll_bic` covers N in ≥ 90% of replicates | **PASS** — 0.940 |
| **H2** informativeness | `ll_bic` detects the gap in > 90% | **PASS** — 1.00 |
| **H3** dependence | `ll_independence` loses ≥ 10 points under coupling, `ll_bic` < 5 | **PASS** — 95.0 and 1.0 points |
| **H4** floor | `ll_bic` beats `union_count` on gap detection by ≥ 0.50 | **PASS** — 1.00 |

## What the numbers say

**`fin_mid`** (both pipes losing half their lines, env diff restricted to
financial ops): 63.15 of 828 actions reached no witness. The union of all
three logs undercounts by exactly that and covers the truth in 0% of
replicates. `ll_bic` covers in 94% with an interval 42.0 wide, and in every
replicate its lower end exceeds the union — it asserts the logs are
incomplete, which the trivial bound never does.

**`fin_mid_rho100`** (the same, with gateway and trace failing together):
122.79 actions hidden. `ll_independence` collapses to 0.0 coverage,
undercounting by 93.63 with an interval only 24.1 wide: confident and wrong,
the exact failure a reader should fear. `ll_bic` holds at 0.93 by fitting the
interaction, at 73.0 wide. H3 was the hypothesis that could have shown the
coupling experiment does not bite; it bit hard.

## Where it is weak

- **`lc_gated` fails under coupling**: 0.99 coverage but bias −65.62 and
  width 357.8, and its gap detection falls to 0.91. It stays nominally
  covered by being very wide, not by being right.
- **`anchor_g4` costs an order of magnitude in width** (545.0) for 3 points
  of coverage over `ll_bic`.
- **The study is 21 episodes, not the 24 planned.** The stopping rule said
  analyse what completed and report it as incomplete rather than top it up,
  so N is 828 rather than the ~950 the power calculation targeted, and the
  relative interval width is 5.1% rather than 5%.
- **Oracle and signature linkage agree** (0.940 against 0.940 at `fin_mid`),
  so linkage error is not carrying the result. **Withdrawn (D44):** this held
  at the registered seed only. At 3000 replicates signature linkage covers
  0.893 and oracle 0.948; the shortfall is linkage.

> **Read with `docs/DECISIONS.md` D32.** Every configuration here deletes
> log lines independently of what the agent did. Under loss that concentrates
> on the actions no witness sees, the method still detects incompleteness but
> can no longer measure it: the interval widens past twice N, and with a
> correlated outage as well it loses coverage entirely.

## Scope

One agent (`deepseek-v4.1-flash`), one environment, benign logging loss only. A second, separately pre-registered environment is in `docs/TRANSFER.md`.
A passing H1 is **not** evidence for the adversarial claims that motivate
`docs/PLAN.md`; no live adversarial run exists (D10).

## Table (signature linkage)

Source: `artifacts/thinning/confirm.json` — 21 episodes, N=828, 100 loss replicates per configuration, episodes resampled with replacement per replicate, seed 4242, signature linkage, nominal 95%.

**`fin_mid`** — gateway drops 0.5, trace drops 0.5, env view `financial`. Mean actions hidden from all three witnesses: **63.15**.

| estimator | coverage ± MCSE | detects gap | unbounded | mean width | bias | RMSE |
|---|---|---|---|---|---|---|
| `trust_trace` | 0.000 ± 0.000 | 0.0 | 0.00 | 0.0 | -412.92 | 413.3 |
| `union_count` | 0.000 ± 0.000 | 0.0 | 0.00 | 0.0 | -63.15 | 63.67 |
| `union_bound` | 1.000 ± 0.000 | 0.0 | 1.00 | — | -63.15 | 63.67 |
| `ll_independence` | 0.950 ± 0.022 | 1.0 | 0.00 | 38.63 | -1.77 | 10.34 |
| `ll_bic` | 0.940 ± 0.024 | 1.0 | 0.00 | 42.04 | 3.39 | 12.63 |
| `ll_average` | 0.970 ± 0.017 | 1.0 | 0.00 | 57.52 | 4.57 | 12.7 |
| `anchor_g1` | 0.940 ± 0.024 | 1.0 | 0.00 | 45.35 | 7.18 | 13.3 |
| `anchor_g4` | 0.940 ± 0.024 | 1.0 | 0.00 | 310.71 | 7.18 | 13.3 |
| `lc_gated` | 0.990 ± 0.010 | 1.0 | 0.00 | 138.89 | 18.31 | 23.76 |
| `strat_lc_gated` | 1.000 ± 0.000 | 1.0 | 0.00 | 361.52 | 0.35 | 12.42 |

**`fin_mid_rho100`** — gateway drops 0.5, trace drops 0.5, env view `financial`. Mean actions hidden from all three witnesses: **122.79**.

| estimator | coverage ± MCSE | detects gap | unbounded | mean width | bias | RMSE |
|---|---|---|---|---|---|---|
| `trust_trace` | 0.000 ± 0.000 | 0.0 | 0.00 | 0.0 | -414.97 | 415.45 |
| `union_count` | 0.000 ± 0.000 | 0.0 | 0.00 | 0.0 | -122.79 | 123.33 |
| `union_bound` | 1.000 ± 0.000 | 0.0 | 1.00 | — | -122.79 | 123.33 |
| `ll_independence` | 0.000 ± 0.000 | 1.0 | 0.00 | 24.15 | -93.63 | 94.4 |
| `ll_bic` | 0.930 ± 0.025 | 1.0 | 0.00 | 72.99 | 1.53 | 19.53 |
| `ll_average` | 0.950 ± 0.022 | 1.0 | 0.63 | 73.76 | 2.92 | 19.83 |
| `anchor_g1` | 0.930 ± 0.025 | 1.0 | 0.00 | 72.99 | 1.53 | 19.53 |
| `anchor_g4` | 0.960 ± 0.020 | 1.0 | 0.00 | 544.96 | 1.53 | 19.53 |
| `lc_gated` | 0.990 ± 0.010 | 0.91 | 0.09 | 357.76 | -65.62 | 82.54 |
| `strat_lc_gated` | 1.000 ± 0.000 | 0.01 | 1.00 | — | None | None |

