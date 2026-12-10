# The indeterminate gate: the two options that are left, run

Written by `scripts/sim_gate_owner_choice.py` from `tests/fixtures/repro/sim_gate_owner_choice.json`; not edited by hand (`tests/test_sim_gate_owner_choice.py` builds it again). Post hoc. **No option is adopted**: `adopted` is `null` here and in both records this one reads, and no estimator, artifact, table or frozen file is changed. It follows `docs/SIM-GATE-OWNER-DECISION.md`, which left `refuse_tolerant` and `drop_tolerant`. The entry is in `docs/DECISIONS.md` under the title of this page.

Estimator `lc_gated@trace+proxy+env`. 500 replicates per scenario, seed 2026; commit `bc4f907`, Linux x86_64, Python 3.15.2, numpy 2.5.4, one kernel.

## 1. The two options as functions

- `refuse_tolerant` is `lc_gated_refuse_tol`. Option `refuse_tolerant`: `lc_gated`'s two rules, before them a refusal when a well-supported model's missing cell is 0/0 in exact arithmetic, and a point within `tol` of an end of the latent-class interval counted as inside.
- `drop_tolerant` is `lc_gated_drop_tol`. Option `drop_tolerant`: `lc_gated`'s two rules on the family without the models whose missing cell is 0/0 in exact arithmetic (the best BIC is taken among the rest), and a point within `tol` of an end of the latent-class interval counted as inside.

Each has the signature of `diagnostics.lc_gated` and was handed to `coverage.run_once` in the place of the sweep's estimators, on 3500 replicates. The summary is `coverage.summarise`'s. `predicted` asks whether it equals, cell for cell, the summary the source record computed for the option without running a function.

| scenario | `refuse_tolerant` as predicted | cells differing from the artifact | `drop_tolerant` as predicted | cells differing from the artifact |
| --- | --- | --- | --- | --- |
| l0_independent | yes | none | yes | none |
| l0_heterogeneous | yes | none | yes | none |
| l0_auditor_copies_trace | yes | `bias` 0.39 to 0.38; `finite_points` 481 to 478; `mean_width` 6.44 to 6.41; `rmse` 1.21 to 1.2; `unbounded_rate` 0.038 to 0.044 | yes | `finite_points` 481 to 482; `mean_width` 6.44 to 6.43; `unbounded_rate` 0.038 to 0.036 |
| l0_siloed | yes | none | yes | none |
| l1_hides_from_trace | yes | none | yes | none |
| l2_bypasses_proxy | yes | none | yes | none |
| l2_env_blind | yes | none | yes | none |

Every summary equals the prediction: yes. The replicates with a well-supported 0/0 model are the source record's: yes. Replicates the two functions decide differently: l0_auditor_copies_trace [30, 71, 241, 269]. On the 77 tables the source record lists (other seeds included), `refuse_tolerant` decides as the source record on 77, `drop_tolerant` decides as the source record on 77.

## 2. What the registered gate says about a 0/0: two readings, computed

Neither is an argument for an option. Each is what a piece of the registered source does when asked.

**(a) The registered lines, given a NaN.** `diagnostics.lc_gated`, its lines unchanged, with the fitted missing cell of a model whose closed form is 0/0 handed to it as a NaN. On the 77 listed tables it decides as option `refuse` on 77. Of the 76 with a well-supported 0/0 model it refuses 76 and decides as `drop_tolerant` on 0. Over the sweep's tables, the NaN changes the list of supported points exactly on the replicates with a well-supported 0/0 model: yes. `supported_points` already turns a point that is not finite into an unbounded one, and the first rule refuses on it; the registered fit never returns a NaN there, it returns the last iterate.

**(b) The same model on the full table.** `loglinear.Profile` of each well-supported 0/0 model: the likelihood of N on the full table, from which the registered intervals are cut. Of 77 well-supported 0/0 models on those tables it fitted 77. Its maximum is the observed count (a missing cell of zero) for 77; the interval is bounded for 77, its upper end between 7 and 7 above the maximum; the log-likelihood lost between the observed count and 20 times it is between 3.535 and 3.543. The likelihood the fit maximises (the observed cells alone) is flat in that cell; this one is not. With that maximum standing for the model's point, the gate reports 76 of the 76, decides as `drop_tolerant` on 76 of them and as `refuse_tolerant` on 0, and as `drop_tolerant` on 77 of all 77.

Reading (a) gives option `refuse` on every listed table: yes. Reading (b) gives option `drop_tolerant` on every listed table: yes. The two readings of the registered source give the two options. The choice between them is not made by the source, and it is not made here.

## 3. Four witnesses

A closed form for the missing cell is written for three witnesses only. The test used here needs none: a table has a moving point if a well-supported point moves by more than 1e-09 of itself in any of 6 fits with the last digits moved by 1 unit. On the 3500 three-witness tables it finds, in every scenario, exactly the replicates with a well-supported 0/0 model: no (5 tables; smallest spread over the line 0.00717, largest under it 1.21e-12).

In `l0_auditor_copies_trace` the test names replicates [30, 71, 241, 269, 471] and the closed form [30, 71, 241, 269]: moving and no well-supported 0/0 model [471], a well-supported 0/0 model and not moving []. Why a point moves on a table whose well-supported models have no 0/0 was not looked into.

| scenario with a fourth witness | tables | with a moving point | also moving on three | reported by `lc_gated` here | a moved digit decides otherwise | reported and not covering | smallest spread over the line | largest under |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| l0_auditor_copies_trace | 500 | 3 | 3 | 3 | 0 | 0 | 0.000862 | 2.52e-13 |

The tables are in the record (`sweep.*.moving_point_4_witnesses.listed`). The fourth column counts decisions of `lc_gated` on four witnesses, as it is, that change in at least one of 20 fits with moved digits.

## 4. What holds an `lc_gated` row

Calls of `diagnostics.lc_gated` in `src/`: `src/lacuna/coverage.py:37`, `src/lacuna/thinning.py:340`, `src/lacuna/thinning.py:375`. Tracked artifacts holding a row: 48 (`artifacts/derived.json` 1, `artifacts/episodes` 21, `artifacts/floor` 2, `artifacts/robustness` 1, `artifacts/sim_coverage.json` 1, `artifacts/thinning` 22). Of those under a frozen or sealed path (`docs/PRE-REGISTRATION.md`, `docs/PREREG-*.md`, `rig/*`, `scripts/study5_lib.py`, `scripts/study5_posthoc3.py`, `artifacts/study5/*`, `artifacts/rig/*`): 0. A gate changed in place would leave every one of these files computed by the gate as it is until it is made again; a gate under a new name leaves them as they are.

## 5. The unreproduced values stay unreproduced

The artifact's cells of `l0_auditor_copies_trace` that no rerun gives (artifact, then this machine): `unbounded_rate` 0.038 and 0.036; `mean_width` 6.44 and 6.43; `finite_points` 481 and 482. Run as functions, the candidates differ from the artifact there by: `refuse_tolerant`: `bias` 0.39 to 0.38; `finite_points` 481 to 478; `mean_width` 6.44 to 6.41; `rmse` 1.21 to 1.2; `unbounded_rate` 0.038 to 0.044; `drop_tolerant`: `finite_points` 481 to 482; `mean_width` 6.44 to 6.43; `unbounded_rate` 0.038 to 0.036. A candidate gives the artifact's summary: no. Nothing on this page makes the committed values reproducible, and adopting either option would replace them with other numbers, not explain them (D150, D155, D165).

## 6. What is settled and what is not

- Settled by this record: each option that is left is a function that runs on the sweep's tables and gives the summary predicted for it; the consequences of each on three witnesses are the measured ones of section 1.
- Not settled: which of the two. Section 2 gives each a reading in the registered source, and section 3 of `docs/SIM-GATE-OWNER-DECISION.md` says coverage does not separate them.
- Not settled: a rule for four witnesses. Section 3 gives a test and a count, not a rule.
- The three choices of `docs/SIM-GATE-OWNER-DECISION.md` (leave, a new name, change in place) stand as written there. Until the owner writes one into `docs/DECISIONS.md`, nothing is changed.

## Limits of this evidence

- One machine, one kernel. The source record's kernels and moved digits were not run again for the candidates; that the two decide the same under each is the source record's finding on the listed tables (D175, D182).
- The candidates are functions of this script, handed to `coverage.run_once` in the place of the sweep's estimators. They are not in `src/`, not in `coverage.PER_SET`, and `make sim` was not run with them; no artifact holds a row of theirs.
- The candidates are written for three witnesses, where a 0/0 is a closed form. The test by a moving point does not find the same tables as the closed form on the three-witness tables tried (section 3 and `sweep.*.moving_point_3_witnesses` give the replicates), so nothing here supports reading it as the same thing on four, and the counts for four witnesses are counts of that test and not of a 0/0. No rule for four witnesses is written or run as an estimator here.
- The four-witness tables are those of the one scenario of the sweep that has a fourth witness, at the artifact's seed. `estimators/stratified.py` and `thinning.py` call the gate on tables made from episodes; none of those tables was classified.
- The two readings are computations, not arguments. That the registered lines refuse on a NaN shows what they do with a value they were never handed; that the full-table likelihood puts the model at the observed count shows what another likelihood says. Which of them the gate is for is not decided by either.
- The other seeds enter through the tables the source record lists (those with a well-supported 0/0 model); the candidates were not run on every table of those seeds.
