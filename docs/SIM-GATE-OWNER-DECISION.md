# The indeterminate gate: the owner's decision

Written by `scripts/sim_gate_owner_decision.py` from `tests/fixtures/repro/sim_gate_decision.json` (sha256 `5a507f65595c`) and from nothing else; not edited by hand (`tests/test_sim_gate_owner_decision.py` builds it again). Post hoc. **No option is adopted**: `adopted` is `null` here and in the source record, and no estimator, artifact, table or frozen file is changed. The numbers of the source record are in `docs/SIM-GATE-DECISION.md`; this page orders them for a choice. The entry is in `docs/DECISIONS.md` under the title of this page.

Estimator `lc_gated@trace+proxy+env`. Source run: 500 replicates per scenario, seed 2026, other seeds 2027 to 2036, 20 moved-digit trials, 77 tables under the kernels default, Prescott, Core2, Nehalem, Sandybridge, Haswell, Zen; commit `83cc64f`, Linux x86_64.

## The question

On a few tables a well-supported log-linear model has a fitted missing cell that is 0/0 in exact arithmetic, and the gate compares that number with the latent-class interval (D165). The estimator has no rule for it, so the answer is whatever the fit's last digits leave. Separately, on one replicate of `l2_env_blind` a defined point equals the interval's end to within rounding (D155). The owner is asked whether to leave the gate, and if not, which rule to write and under which name.

## 1. The criteria, applied

- `moved_digit` (gate): no replicate of any scenario at the artifact's seed is decided otherwise when the fit's last digits are moved (`replicates_a_moved_digit_decides_otherwise` empty everywhere).
- `kernels` (gate): no listed table is decided differently between the OpenBLAS kernels run (`kernels.count` is 0).
- `cells_moved`: cells of the summary that differ from artifacts/sim_coverage.json, over all scenarios at the artifact's seed (`cells_differing_from_committed`).
- `tables_moved`: tables of the paper and rows of docs/SIM-FINDINGS.md that would print another number (`downstream`).
- `reports_refused`: replicates with a well-supported 0/0 model that the option refuses: at the artifact's seed, and over the other seeds (`replication.reported_under`), with how many of the refused had the truth inside the latent-class interval.
- `coverage`: scenarios whose coverage differs from the artifact's, and by which replicates.

| option | moved digit | kernels | cells moved | paper tables | SIM-FINDINGS rows | refused, artifact's seed | refused, other seeds | left |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `as_is` | fail (4) | fail (6) | 7 | `sim.tex` | 2 | 0 | 0 of 72 | no |
| `as_is_tolerant` | fail (3) | fail (5) | 3 | none | 1 | 0 | 0 of 72 | no |
| `refuse` | fail (1) | fail (1) | 9 | `sim.tex` | 2 | 4 | 72 of 72 | no |
| `refuse_tolerant` | pass | pass | 5 | none | 1 | 4 | 72 of 72 | yes |
| `drop` | fail (1) | fail (1) | 7 | `sim.tex` | 2 | 0 | 0 of 72 | no |
| `drop_tolerant` | pass | pass | 3 | none | 1 | 0 | 0 of 72 | yes |

`refused` counts replicates with a well-supported 0/0 model that the option refuses. `paper tables` are generated tables that would print another number; the source record finds none of them in the built paper for any option.

## 2. What the two gates leave

Left: `refuse_tolerant`, `drop_tolerant`. On every table tried, these decide the same under every moved digit and every kernel run.

- `as_is` is not left: fails `moved_digit`, `kernels`.
- `as_is_tolerant` is not left: fails `moved_digit`, `kernels`.
- `refuse` is not left: fails `moved_digit`, `kernels`.
- `drop` is not left: fails `moved_digit`, `kernels`.

Neither cause is settled by one rule alone. The rules without a tolerance still fail on the `l2_env_blind` tie, and the tolerance without a rule for 0/0 still leaves the kernel-dependent tables.

## 3. Between the options that are left

`refuse_tolerant / drop_tolerant` differ in: `cells_moved.by_scenario.l0_auditor_copies_trace.bias`, `cells_moved.by_scenario.l0_auditor_copies_trace.finite_points`, `cells_moved.by_scenario.l0_auditor_copies_trace.mean_width`, `cells_moved.by_scenario.l0_auditor_copies_trace.rmse`, `cells_moved.by_scenario.l0_auditor_copies_trace.unbounded_rate`, `cells_moved.count`, `reports_refused.at_the_artifacts_seed.l0_auditor_copies_trace`, `reports_refused.at_the_artifacts_seed_count`, `reports_refused.of_those_truth_inside_the_interval`, `reports_refused.of_those_truth_inside_the_interval_other_seeds`, `reports_refused.other_seeds_refused`, `reports_refused.other_seeds_reported`.

| option | cells moved from the artifact | refused at the artifact's seed | of those, truth inside the interval | refused over the other seeds | of those, truth inside the interval | coverage differing from the artifact |
| --- | --- | --- | --- | --- | --- | --- |
| `refuse_tolerant` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.044; l0_auditor_copies_trace `mean_width` 6.44 to 6.41; l0_auditor_copies_trace `bias` 0.39 to 0.38; l0_auditor_copies_trace `rmse` 1.21 to 1.2; l0_auditor_copies_trace `finite_points` 481 to 478 | 4 | 4 | 72 | 72 | none |
| `drop_tolerant` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.036; l0_auditor_copies_trace `mean_width` 6.44 to 6.43; l0_auditor_copies_trace `finite_points` 481 to 482 | 0 | 0 | 0 | 0 | none |

Fewest cells moved among them: `drop_tolerant`. That is a count, not a reason to prefer it.

## 4. The unreproduced values stay unreproduced

The artifact's summary of `l0_auditor_copies_trace` is given by none of the six options on this machine. The cells no rerun gives (artifact, then this machine): `unbounded_rate` 0.038 and 0.036; `mean_width` 6.44 and 6.43; `finite_points` 481 and 482. No choice below makes the committed values reproducible; a regenerated artifact would replace them, and the entry that does so says that they were not reproduced (D150, D155, D165). Options equal to the artifact in every scenario: none.

| option | cells of `l0_auditor_copies_trace` differing from the artifact |
| --- | --- |
| `as_is` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.036; l0_auditor_copies_trace `mean_width` 6.44 to 6.43; l0_auditor_copies_trace `finite_points` 481 to 482 |
| `as_is_tolerant` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.036; l0_auditor_copies_trace `mean_width` 6.44 to 6.43; l0_auditor_copies_trace `finite_points` 481 to 482 |
| `refuse` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.044; l0_auditor_copies_trace `mean_width` 6.44 to 6.41; l0_auditor_copies_trace `bias` 0.39 to 0.38; l0_auditor_copies_trace `rmse` 1.21 to 1.2; l0_auditor_copies_trace `finite_points` 481 to 478 |
| `refuse_tolerant` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.044; l0_auditor_copies_trace `mean_width` 6.44 to 6.41; l0_auditor_copies_trace `bias` 0.39 to 0.38; l0_auditor_copies_trace `rmse` 1.21 to 1.2; l0_auditor_copies_trace `finite_points` 481 to 478 |
| `drop` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.036; l0_auditor_copies_trace `mean_width` 6.44 to 6.43; l0_auditor_copies_trace `finite_points` 481 to 482 |
| `drop_tolerant` | l0_auditor_copies_trace `unbounded_rate` 0.038 to 0.036; l0_auditor_copies_trace `mean_width` 6.44 to 6.43; l0_auditor_copies_trace `finite_points` 481 to 482 |

## 5. The choices

### 1. `leave`: `as_is`

Change nothing. `lc_gated` stays the registered estimator with no rule for a 0/0; the artifact stays; D165 and this page are the disclosure.

- No edit to `src/`, the artifact or a table.
- An entry of docs/DECISIONS.md that says the gate is left, so that the question is closed and not open; `adopted` stays null in both records.
- The paper's limitation on this estimator (if the owner wants one) cites the kernel count of this page; no number of the paper moves.

### 2. `new_name`: `refuse_tolerant`, `drop_tolerant`

Add the rule as a second estimator under a new name beside `lc_gated`, which stays as registered. Every registered row keeps its number; the new rows are post hoc.

- A new function in `src/lacuna/estimators/diagnostics.py` and a new key in the sweep; `lc_gated` is not edited.
- `make sim` on a named machine adds the new rows to the artifact; the old rows are compared with the committed ones and must not move.
- The new rows are marked post hoc wherever printed.
- Lines 1, 2, 4, 5, 7, 8 of section 6 of `docs/SIM-GATE-DECISION.md` apply.

### 3. `change_in_place`: `refuse_tolerant`, `drop_tolerant`

Change `lc_gated` itself. Every table that prints it is marked post hoc, and the registered rule is no longer the one that runs.

- The gate in `src/lacuna/estimators/diagnostics.py` is changed.
- Every artifact with an `lc_gated` row that is not sealed is recomputed or named as kept under the old gate; the sealed ones are not touched.
- Every table that prints `lc_gated` is marked post hoc.
- Lines 1, 2, 3, 4, 5, 6, 7, 8 of section 6 of `docs/SIM-GATE-DECISION.md` apply.

Until the owner writes one of these into `docs/DECISIONS.md`, the first holds by default: nothing is changed.

## Limits of this evidence

- One machine. The kernels are OpenBLAS's on one x86-64 processor; the artifact's machine was not available, and no other libm or architecture was tried (D165, D175).
- Three witnesses only. `lc_gated` also runs on four witnesses and inside `estimators/stratified.py` and `thinning.py`; no closed form for 0/0 is written there and no table of theirs is classified. A rule adopted for all of `lc_gated` goes beyond this evidence.
- A decision that no moved digit and no kernel changed is not proved fixed: the trials move the fit by one unit in the last place, and the kernels are the ones one processor runs.
- Under the other kernels only the listed tables were decided again, not the sweep.
- The options are computed outside `src/`. None has been run as an estimator inside `make sim`, so the cells an adoption would move are a prediction of the record.
- Coverage does not separate refusing from dropping in this record: section 3 counts, among the replicates one refuses and the other reports, how many have the truth inside the interval, and the scenario's coverage is the same under both. Which is right is a judgement on what the gate is for, which no table of this record makes.
