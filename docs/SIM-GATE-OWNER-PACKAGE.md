# The indeterminate gate: the sweep read exactly, and the owner's choice as commands

Written by `scripts/sim_gate_owner_package.py` from `tests/fixtures/repro/sim_gate_owner_package.json`; not edited by hand (`tests/test_sim_gate_owner_package.py` builds it again). Post hoc. **No option is adopted**: `adopted` is `null` here and in the records this one follows, and no estimator, artifact, table or frozen file is changed. It follows `docs/SIM-GATE-OWNER-CHOICE.md`, which left two options and nothing on four witnesses. The entry is D206 of `docs/DECISIONS.md`.

500 replicates per scenario, seed 2026; commit `1b417f8`, Linux x86_64, Python 3.15.2, numpy 2.5.4, one kernel.

## 1. A test for a 0/0 that needs no closed form and no fit

`scripts/sim_gate_exact_cell.py` decides in fractions whether a model's fitted missing cell is defined, from which observed cells are zero and nothing else: `defined`, `zero` (it goes to zero), `inf` (it grows without limit) or `0/0` (the data do not say). It is written for any number of witnesses. On three, the closed form of `scripts/sim_gate_indeterminate.py` gives the same four cases, and the two were compared on every pattern of zeros: 127 patterns, 7 models with a closed form, 889 of 889 the same.

Independence has no closed form, so the earlier records could not ask it. The exact test can: over the same patterns its missing cell is `defined` on 86, `zero` on 34, `inf` on 4, `0/0` on 3. In the sweep, tables where independence is well supported and 0/0: 0.

## 2. Three witnesses: the whole sweep

| scenario | tables | a well-supported 0/0 model (exact) | the closed form's list | the moving-point test's list | tables with a well-supported model that is `zero` / `inf` |
| --- | --- | --- | --- | --- | --- |
| l0_independent | 500 | none | the same | none | 3 / 0 |
| l0_heterogeneous | 500 | none | the same | none | 3 / 1 |
| l0_auditor_copies_trace | 500 | [30, 71, 241, 269] | the same | [30, 71, 241, 269, 471] | 229 / 18 |
| l0_siloed | 500 | none | the same | none | 0 / 170 |
| l1_hides_from_trace | 500 | none | the same | none | 0 / 0 |
| l2_bypasses_proxy | 500 | none | the same | none | 0 / 0 |
| l2_env_blind | 500 | none | the same | none | 0 / 0 |

Over 3500 tables the exact test names the closed form's replicates in every scenario: yes.

**Replicate 471 of `l0_auditor_copies_trace`**, which the moving-point test named and the closed form did not (D196 did not look into why). Table [0, 33, 0, 44, 0, 32, 6, 84]. Its well-supported models, each with the largest relative move of its point over 6 fits with the last digits moved (the line is 1e-09; drawn again here, so the figures are not D196's):

| model | BIC above the best | point here | missing cell | move |
| --- | --- | --- | --- | --- |
| independence | 1.15 | 199.884 | `defined` | 1.42e-16 |
| (0,1) | 3.24 | 199 | `zero` | 6.14e-15 |
| (0,2) | 2.09 | 199 | `zero` | 2.29e-15 |
| (1,2) | 0 | 200.238 | `defined` | 5.68e-16 |
| (0,1) (0,2) | 2.55 | 199 | `zero` | 0 |
| (0,1) (1,2) | 2.67 | 199 | `zero` | 1.19e-14 |
| (0,2) (1,2) | 1.52 | 199 | `zero` | 8.57e-15 |
| (0,1) (0,2) (1,2) | 3.05 | 199 | `zero` | inf |

No well-supported model there is `0/0`. Models over the line: 1, with missing cell `zero`.

So a moving point is not a 0/0, and the moving-point test should not be read as one. It is not needed any more: the exact test asks the question itself.

## 3. Four witnesses

`l0_auditor_copies_trace`, 500 tables of `lc_gated@trace+proxy+env+auditor`. A well-supported 0/0 model, by the exact test: replicates [30, 71, 241]. The moving-point test of the choice record: [30, 71, 241]; the same list: yes (a well-supported 0/0 model and not moving: none; moving and no well-supported 0/0 model: none). Tables with a well-supported model that is `zero`: 212; `inf`: 6.

The registered gate and the two options, each handed to `coverage.run_once`'s four-witness tables and summarised by `coverage.summarise`:

| gate | coverage | unbounded | mean width | finite points | differs from the artifact | differs from the registered gate here | replicates decided otherwise than the registered gate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `registered` | 0.99 | 0.014 | 4.49 | 493 | none | - | - |
| `refuse_tolerant` | 0.99 | 0.02 | 4.49 | 490 | `finite_points` 493 to 490; `unbounded_rate` 0.014 to 0.02 | `finite_points` 493 to 490; `unbounded_rate` 0.014 to 0.02 | [30, 71, 241] |
| `drop_tolerant` | 0.99 | 0.014 | 4.49 | 493 | none | none | none |
| `tolerance_alone` | 0.99 | 0.014 | 4.49 | 493 | none | none | none |

`tolerance_alone` is the registered gate with the tolerance at the ends of the interval and no rule for a 0/0. The tables with a well-supported 0/0 model:

| replicate | truth | well-supported models | of them 0/0 | registered | `refuse_tolerant` | `drop_tolerant` | truth inside `drop_tolerant`'s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 30 | 200 | 9 | 1 | 200 to 203 | refuses | 200 to 203 | yes |
| 71 | 200 | 10 | 2 | 200 to 204 | refuses | 200 to 204 | yes |
| 241 | 200 | 12 | 1 | 199 to 205 | refuses | 199 to 205 | yes |

## 4. Refusing against dropping

**What can be said without a table.** If no well-supported model is 0/0, the two rules read the same models and decide the same. If one is, `refuse_tolerant` refuses. So every table `refuse_tolerant` reports, `drop_tolerant` reports, with the same latent-class interval; `refuse_tolerant` can never report where the other refuses, and can never miss the truth where the other covers it. Counted: on the 77 listed three-witness tables this holds on 77; on the four-witness tables: yes. The functions of this page decide as the choice record's on 77 (`refuse_tolerant`) and 77 (`drop_tolerant`) of them.

**What refusing gives up.** The tables `refuse_tolerant` refuses for a 0/0, and what `drop_tolerant` does with them. The last column is the exact one-sided 95% upper limit for the rate at which a report on such a table would have the truth outside, given the count before it.

| tables | refused by `refuse_tolerant` for a 0/0 | `drop_tolerant` reports | truth inside | truth outside | width min / median / max | upper limit of the rate outside |
| --- | --- | --- | --- | --- | --- | --- |
| three witnesses, eleven seeds | 76 | 76 | 76 | 0 | 3 / 7.0125 / 32 | 3.87% |
| four witnesses, the artifact's seed | 3 | 3 | 3 | 0 | 3 / 4 / 6 | 63.16% |

A refusal reports the floor, `union_bound`: at least the observed count and nothing more. So on these tables `refuse_tolerant` gives the floor where `drop_tolerant` gives an interval, and on the tables on record no interval given up was wrong. That is a count over tables chosen for having such a model, in one scenario. It does not show that dropping is safe elsewhere, and the scenario's coverage is the same under both (`docs/SIM-GATE-OWNER-DECISION.md`, section 3).

## 5. The conservative option, and what it is not

In one exact sense `refuse_tolerant` is the conservative rule: every table `refuse_tolerant` reports, `drop_tolerant` reports with the same interval; so it never reports where the other refuses, and no table can be missed by it and covered by the other. Under `new_name` no registered row moves. So if the owner's criterion is that the gate never reports a count while a well-supported model says nothing about the missing cell, the choice is `new_name:refuse_tolerant`, and it now runs on four witnesses as on three. If the criterion is that no report be given up without evidence it would have been wrong, the table of section 4 is the evidence and the choice is `new_name:drop_tolerant`. Which criterion a gate is for is not a number, and this page does not choose: `conservative.is_a_choice` is `false` in the record.

The table of section 4 is one scenario's. `docs/SIM-GATE-OWNER-ATTACK.md` (D221), written after this record, runs both options on worlds built against each: on one of them most of the reports `drop_tolerant` gives where `refuse_tolerant` refuses have the truth outside, on another most have it inside, and the two worlds hand the gate tables of the same law. So the count of section 4 is evidence about `l0_auditor_copies_trace` and not about the rule, and neither criterion is settled by a count. `--apply CHOICE --criterion NAME` writes the criterion into the draft entry with what that record holds for it and against it, and refuses a criterion that leads to another choice.

`docs/SIM-GATE-OWNER-CONSEQUENCES.md` (D232), written after both, adds worlds with other counts of actions and with a fourth witness, reads every gate against `union_bound`, and states the choice as a trade: `refuse_tolerant` gives up the reports of `drop_tolerant` that would have been right and is spared the ones that would have been wrong. It gives the prior on a world with an unseen share at which the two cost the same for a stated weight of a wrong report, and proposes neither a weight nor a prior. `--apply CHOICE --cost C --prior P` writes the owner's two values into the draft entry with what each option costs at them, and says on how many of the pairs on record the choice is the cheaper; it refuses nothing on that count, since the values and the choice are both the owner's.

## 6. The choices, as commands

Until the owner signs one, `leave` holds: nothing is changed.

### `leave`

1. Edit nothing under `src/`, `artifacts/` or `paper/`.
2. `uv run python scripts/sim_gate_owner_package.py --apply leave --owner NAME --dest DIR` writes `DIR/SIM-GATE-OWNER-ENTRY.md`: an entry that closes the question with the gate left as registered. Read it, change what is wrong, and put it in `docs/DECISIONS.md` under the next number.
3. `adopted` stays `null` in every record; `make sim-gate-owner-package-check` still passes.

`uv run python scripts/sim_gate_owner_package.py --plan leave` prints these.

### `new_name:refuse_tolerant`

1. `uv run python scripts/sim_gate_owner_package.py --apply new_name:refuse_tolerant --owner NAME --dest .` writes `src/lacuna/estimators/exact_cell.py`, `src/lacuna/estimators/gate_exact.py` (the two modules of `scripts/`, one import line changed) and `SIM-GATE-OWNER-ENTRY.md`. It refuses if either file is there, and it edits no file that exists.
2. Both are new files under `src/lacuna/estimators/`, so `coverage.source_fingerprint()` changes: a checkpoint of `make sim` written before is not resumed after.
3. Add one line to `coverage.PER_SET`: `"lc_gated_refuse_exact": gate_exact.lc_gated_refuse_exact,` with the import beside the others. `src/lacuna/coverage.py` is pinned by 1 record(s) (`tests/fixtures/repro/sim_gate_owner_choice.json`); each is a record of the tree before the edit and its `--check` says so after. `lc_gated` and `diagnostics.py` are not edited.
4. `make sim` on a named machine adds the rows `lc_gated_refuse_exact@...` to `artifacts/sim_coverage.json`. Every other row is compared with the committed one. The three cells of `l0_auditor_copies_trace` under `lc_gated@trace+proxy+env` no rerun gives (D150, D155, D165) are expected to differ and the entry says so; nothing else may.
5. The new rows are marked post hoc wherever printed; no registered row, table or sentence of the paper changes.
6. Put `SIM-GATE-OWNER-ENTRY.md` in `docs/DECISIONS.md` under the next number, with the machine and the commit of the run.

`uv run python scripts/sim_gate_owner_package.py --plan new_name:refuse_tolerant` prints these.

### `new_name:drop_tolerant`

1. `uv run python scripts/sim_gate_owner_package.py --apply new_name:drop_tolerant --owner NAME --dest .` writes `src/lacuna/estimators/exact_cell.py`, `src/lacuna/estimators/gate_exact.py` (the two modules of `scripts/`, one import line changed) and `SIM-GATE-OWNER-ENTRY.md`. It refuses if either file is there, and it edits no file that exists.
2. Both are new files under `src/lacuna/estimators/`, so `coverage.source_fingerprint()` changes: a checkpoint of `make sim` written before is not resumed after.
3. Add one line to `coverage.PER_SET`: `"lc_gated_drop_exact": gate_exact.lc_gated_drop_exact,` with the import beside the others. `src/lacuna/coverage.py` is pinned by 1 record(s) (`tests/fixtures/repro/sim_gate_owner_choice.json`); each is a record of the tree before the edit and its `--check` says so after. `lc_gated` and `diagnostics.py` are not edited.
4. `make sim` on a named machine adds the rows `lc_gated_drop_exact@...` to `artifacts/sim_coverage.json`. Every other row is compared with the committed one. The three cells of `l0_auditor_copies_trace` under `lc_gated@trace+proxy+env` no rerun gives (D150, D155, D165) are expected to differ and the entry says so; nothing else may.
5. The new rows are marked post hoc wherever printed; no registered row, table or sentence of the paper changes.
6. Put `SIM-GATE-OWNER-ENTRY.md` in `docs/DECISIONS.md` under the next number, with the machine and the commit of the run.

`uv run python scripts/sim_gate_owner_package.py --plan new_name:drop_tolerant` prints these.

### `change_in_place:refuse_tolerant`

1. Not written by this script: it does not edit a registered function. The owner replaces the body of `diagnostics.lc_gated` with the rule of `lc_gated_refuse_exact` (`scripts/sim_gate_exact_gate.py`), keeping the name `lc_gated` in the estimate.
2. `src/lacuna/estimators/diagnostics.py` is pinned by 2 record(s); each is made again or kept as a record of the registered gate. `tests/fixtures/repro/sim_gate_owner_attack.json` (D221), written after this record, pins it too and is not in that count. `tests/fixtures/repro/sim_gate_owner_consequences.json` (D232), written after this record, pins it too and is not in that count.
3. 48 tracked artifacts hold an `lc_gated` row (0 of them under a frozen or sealed path). Each is made again or named as kept under the registered gate; the sealed ones are not touched.
4. Every table that prints `lc_gated` is marked post hoc, and the paper says the registered rule is not the one that ran.
5. An entry of `docs/DECISIONS.md` with the reversal; `--apply` does not draft it.

`uv run python scripts/sim_gate_owner_package.py --plan change_in_place:refuse_tolerant` prints these.

### `change_in_place:drop_tolerant`

1. Not written by this script: it does not edit a registered function. The owner replaces the body of `diagnostics.lc_gated` with the rule of `lc_gated_drop_exact` (`scripts/sim_gate_exact_gate.py`), keeping the name `lc_gated` in the estimate.
2. `src/lacuna/estimators/diagnostics.py` is pinned by 2 record(s); each is made again or kept as a record of the registered gate. `tests/fixtures/repro/sim_gate_owner_attack.json` (D221), written after this record, pins it too and is not in that count. `tests/fixtures/repro/sim_gate_owner_consequences.json` (D232), written after this record, pins it too and is not in that count.
3. 48 tracked artifacts hold an `lc_gated` row (0 of them under a frozen or sealed path). Each is made again or named as kept under the registered gate; the sealed ones are not touched.
4. Every table that prints `lc_gated` is marked post hoc, and the paper says the registered rule is not the one that ran.
5. An entry of `docs/DECISIONS.md` with the reversal; `--apply` does not draft it.

`uv run python scripts/sim_gate_owner_package.py --plan change_in_place:drop_tolerant` prints these.

## 7. The unreproduced values stay unreproduced

Nothing here explains the three cells of `l0_auditor_copies_trace` under `lc_gated@trace+proxy+env` that no rerun gives (D150, D155, D165), and adopting either rule would replace them, not explain them. On four witnesses the registered gate, run here, differs from the artifact's row by: `l0_auditor_copies_trace`: none.

## Limits of this evidence

- One machine, one kernel, one run. The fits that say which models are well supported are this machine's; the exact test itself fits nothing and is the same everywhere.
- The exact test is compared with the closed form on three witnesses, on every pattern of zeros. On four there is no closed form to compare it with; that it is the same notion there rests on the argument in `scripts/sim_gate_exact_cell.py`, which nobody but its author has read.
- The four-witness tables are those of the one scenario of the sweep that has a fourth witness, at the artifact's seed. No other seed and no kernel was run on four, and the moved digits on four are the choice record's, on its own three tables.
- `estimators/stratified.py` and `thinning.py` call the gate on tables made from episodes; none of those tables is classified here.
- The count of what refusing gives up is over tables selected for having a well-supported 0/0 model, in one scenario; the limit on the rate outside is for tables like those and is not a statement about any other.
- The functions are in `scripts/`, not in `src/`, not in `coverage.PER_SET`; `make sim` was not run with them and no artifact holds a row of theirs. `--apply` was run into a temporary directory by the tests and nowhere else.
- Which of the two rules a gate should follow is not decided by any number here. The page says which is the conservative one and in what sense, and what it costs.
