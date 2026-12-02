# The indeterminate gate: the two options that are left, as functions

Written by `scripts/sim_gate_owner_choice.py` from `tests/fixtures/repro/sim_gate_owner_choice.json`; not edited by hand (`tests/test_sim_gate_owner_choice.py` builds it again). Post hoc. **No option is adopted**: `adopted` is `null` here and in both records this one reads, and no estimator, artifact, table or frozen file is changed. It follows `docs/SIM-GATE-OWNER-DECISION.md`, which left `refuse_tolerant` and `drop_tolerant`. The entry is in `docs/DECISIONS.md` under the title of this page.

Estimator `lc_gated@trace+proxy+env`. Commit `f00de30`, Linux x86_64, Python 3.15.2, numpy 2.5.4, one kernel.

**Not run.** The sweep's part of this script (`make sim-gate-owner-choice`: each candidate handed to `coverage.run_once` on every replicate of every scenario at the artifact's seed, and the test for a moving point on the three- and four-witness tables) was started once and stopped before it finished, because the machine was shared. It wrote nothing, and this record holds no number of it. What is here is computed on the tables the source record lists.

## 1. The two options as functions

- `refuse_tolerant` is `lc_gated_refuse_tol`. Option `refuse_tolerant`: `lc_gated`'s two rules, before them a refusal when a well-supported model's missing cell is 0/0 in exact arithmetic, and a point within `tol` of an end of the latent-class interval counted as inside.
- `drop_tolerant` is `lc_gated_drop_tol`. Option `drop_tolerant`: `lc_gated`'s two rules on the family without the models whose missing cell is 0/0 in exact arithmetic (the best BIC is taken among the rest), and a point within `tol` of an end of the latent-class interval counted as inside.

Each has the signature of `diagnostics.lc_gated`. On the 77 tables the source record lists (the replicates an option decides otherwise at the artifact's seed, and those with a well-supported 0/0 model under the other seeds), `refuse_tolerant` decides as the source record on 77, `drop_tolerant` decides as the source record on 77. Whether each gives, over the whole sweep, the summary the source record predicted for it is the part that was not run.

## 2. What the registered gate says about a 0/0: two readings, computed

Neither is an argument for an option. Each is what a piece of the registered source does when asked.

**(a) The registered lines, given a NaN.** `diagnostics.lc_gated`, its lines unchanged, with the fitted missing cell of a model whose closed form is 0/0 handed to it as a NaN. On the 77 listed tables it decides as option `refuse` on 77. Of the 76 with a well-supported 0/0 model it refuses 76 and decides as `drop_tolerant` on 0. `supported_points` already turns a point that is not finite into an unbounded one, and the first rule refuses on it; the registered fit never returns a NaN there, it returns the last iterate.

**(b) The same model on the full table.** `loglinear.Profile` of each well-supported 0/0 model: the likelihood of N on the full table, from which the registered intervals are cut. Of 77 well-supported 0/0 models on those tables it fitted 77. Its maximum is the observed count (a missing cell of zero) for 77; the interval is bounded for 77, its upper end between 7 and 7 above the maximum; the log-likelihood lost between the observed count and 20 times it is between 3.535 and 3.543. The likelihood the fit maximises (the observed cells alone) is flat in that cell; this one is not. With that maximum standing for the model's point, the gate reports 76 of the 76, decides as `drop_tolerant` on 76 of them and as `refuse_tolerant` on 0, and as `drop_tolerant` on 77 of all 77.

Reading (a) gives option `refuse` on every listed table: yes. Reading (b) gives option `drop_tolerant` on every listed table: yes. The two readings of the registered source give the two options. The choice between them is not made by the source, and it is not made here.

## 3. What holds an `lc_gated` row

Calls of `diagnostics.lc_gated` in `src/`: `src/lacuna/coverage.py:37`, `src/lacuna/thinning.py:340`, `src/lacuna/thinning.py:375`. Tracked artifacts holding a row: 48 (`artifacts/derived.json` 1, `artifacts/episodes` 21, `artifacts/floor` 2, `artifacts/robustness` 1, `artifacts/sim_coverage.json` 1, `artifacts/thinning` 22). Of those under a frozen or sealed path (`docs/PRE-REGISTRATION.md`, `docs/PREREG-*.md`, `rig/*`, `scripts/study5_lib.py`, `scripts/study5_posthoc3.py`, `artifacts/study5/*`, `artifacts/rig/*`): 0. A gate changed in place would leave every one of these files computed by the gate as it is until it is made again; a gate under a new name leaves them as they are.

## 4. The unreproduced values stay unreproduced

The artifact's cells of `l0_auditor_copies_trace` that no rerun gives (artifact, then the source record's machine): `unbounded_rate` 0.038 and 0.036; `mean_width` 6.44 and 6.43; `finite_points` 481 and 482. Options the source record finds giving the artifact's summary: none. Nothing on this page makes the committed values reproducible, and adopting either option would replace them with other numbers, not explain them (D150, D155, D165).

## 5. What is settled and what is not

- Settled by this record: each option that is left is a function that runs, and on the listed tables it decides as the source record said the option would.
- Not settled: which of the two. Section 2 gives each a reading in the registered source, and section 3 of `docs/SIM-GATE-OWNER-DECISION.md` says coverage does not separate them.
- Not settled: the summaries over the whole sweep, and anything on four witnesses.
- The three choices of `docs/SIM-GATE-OWNER-DECISION.md` (leave, a new name, change in place) stand as written there. Until the owner writes one into `docs/DECISIONS.md`, nothing is changed.

## Limits of this evidence

- The sweep's part of this script (`make sim-gate-owner-choice`: each candidate handed to `coverage.run_once` on every replicate of every scenario at the artifact's seed, and the test for a moving point on the three- and four-witness tables) was started once and stopped before it finished, because the machine was shared. It wrote nothing, and this record holds no number of it. What is here is computed on the tables the source record lists.
- One machine, one kernel. The source record's kernels and moved digits were not run again for the candidates; that the two decide the same under each is the source record's finding on the listed tables (D175, D182).
- The candidates are functions of this script, handed to `coverage.run_once` in the place of the sweep's estimators. They are not in `src/`, not in `coverage.PER_SET`, and `make sim` was not run with them; no artifact holds a row of theirs.
- The two readings are computations, not arguments. That the registered lines refuse on a NaN shows what they do with a value they were never handed; that the full-table likelihood puts the model at the observed count shows what another likelihood says. Which of them the gate is for is not decided by either.
- The other seeds enter through the tables the source record lists (those with a well-supported 0/0 model); the candidates were not run on every table of those seeds.
- The candidates are written for three witnesses, where a 0/0 is a closed form. `lc_gated` also runs on four and inside `estimators/stratified.py` and `thinning.py`. The script holds a test that needs no closed form (`spread`: whether a well-supported point moves when the fit's last digits are moved); it was not run over the sweep, so no count for four witnesses is given.
