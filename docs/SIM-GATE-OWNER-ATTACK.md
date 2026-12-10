# The indeterminate gate: the two options attacked on worlds built for it

Written by `scripts/sim_gate_owner_attack.py` from `tests/fixtures/repro/sim_gate_owner_attack.json`; not edited by hand (`tests/test_sim_gate_owner_attack.py` builds it again). Post hoc. **No option is adopted**: `adopted` is `null` here and in the records this one follows, and no estimator, artifact, table or frozen file is changed. It follows `docs/SIM-GATE-OWNER-PACKAGE.md`, whose count of what `refuse_tolerant` gives up (no interval given up was wrong) is over one scenario's tables. The entry is D221 of `docs/DECISIONS.md`.

200 tables per world, seed 2026; commit `e701631`, Linux x86_64, Python 3.15.2, numpy 2.5.4, one kernel. The worlds are written in the script, in fractions; they are not the registered scenarios, they are in no sweep and no artifact, and they were built after the options were known, to attack them.

## 1. The worlds

A world is a mixture of kinds of action; within a kind the three witnesses are independent. In the `reach_*` worlds witness 0 sees everything in its reach, witness 1 sees four in five of that and witness 2 half, and witness 2 sees nothing out of witness 0's reach. So cells 4 and 6 are empty by construction, and the model that conditions on witness 0, `(0,1) (0,2)`, has a 0/0 for its missing cell on every table. The worlds differ in how much of what is out of reach witness 1 sees.

| world | actions | unseen share | built against | what it is |
| --- | --- | --- | --- | --- |
| `reach_unseen` | 200 | 9/20 | `drop_tolerant` | Half the actions are out of witness 0's reach, and witness 1 sees one in ten of those: 9/20 of all actions are seen by nobody. |
| `reach_half_seen` | 120 | 1/12 | neither | A sixth of the actions are out of witness 0's reach, and witness 1 sees half of those: 1/12 of all actions are seen by nobody. |
| `reach_all_seen` | 110 | 0 | `refuse_tolerant` | An eleventh of the actions are out of witness 0's reach, and witness 1 sees every one of those: nothing is unseen and the count seen is the truth. |
| `reach_unseen_leak` | 200 | 891/2000 | neither | `reach_unseen` with witness 2 seeing one in a hundred of what is out of witness 0's reach: cell 4 is no longer empty by construction. |
| `reach_all_seen_leak` | 110 | 0 | neither | `reach_all_seen` with witness 2 seeing one in ten of what is out of witness 0's reach: cell 6 is no longer empty by construction. |
| `near_complete_trace` | 60 | 3/10000 | `refuse_tolerant` | Three independent witnesses, the first near complete, sixty actions: no cell is empty by construction, and zeros come from the draw. |

## 2. Three worlds the table cannot tell apart

`reach_unseen`, `reach_half_seen`, `reach_all_seen` have unseen shares 9/20, 1/12, 0. The law of a seen action over the seven observed cells is 1/11, 1/11, 4/11, 0, 1/11, 0, 4/11 in each: the same in every world, compared in fractions: yes. So given the count seen, a table has the same probability in each world, and the numbers of actions are chosen so that the expected count seen is the same. A rule that reads the table decides the same in all three. What differs is whether the decision is right.

## 3. Seeded draws

Every row is `coverage.summarise` over the world's tables. A refusal reports the floor, `union_bound`: it covers and says nothing, so a gate that refuses on every table has coverage 1 and no bounded interval.

### `reach_unseen`

Half the actions are out of witness 0's reach, and witness 1 sees one in ten of those: 9/20 of all actions are seen by nobody.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.01 | 0.007 | 0 | 19.07 | 200 |
| `lc_gated (registered)` | 0.22 | 0.0293 | 0.21 | 20.6 | 158 |
| `tolerance_alone` | 0.22 | 0.0293 | 0.21 | 20.6 | 158 |
| `refuse_tolerant` | 1 | 0 | 1 | - | 0 |
| `drop_tolerant` | 0.01 | 0.007 | 0 | 19.07 | 200 |

### `reach_half_seen`

A sixth of the actions are out of witness 0's reach, and witness 1 sees half of those: 1/12 of all actions are seen by nobody.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.79 | 0.0288 | 0 | 17.22 | 200 |
| `lc_gated (registered)` | 0.845 | 0.0256 | 0.11 | 17.91 | 178 |
| `tolerance_alone` | 0.845 | 0.0256 | 0.11 | 17.91 | 178 |
| `refuse_tolerant` | 1 | 0 | 1 | - | 0 |
| `drop_tolerant` | 0.79 | 0.0288 | 0 | 17.22 | 200 |

### `reach_all_seen`

An eleventh of the actions are out of witness 0's reach, and witness 1 sees every one of those: nothing is unseen and the count seen is the truth.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 1 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.99 | 0.007 | 0 | 16.96 | 200 |
| `lc_gated (registered)` | 0.99 | 0.007 | 0.105 | 17.79 | 179 |
| `tolerance_alone` | 0.99 | 0.007 | 0.105 | 17.79 | 179 |
| `refuse_tolerant` | 1 | 0 | 0.995 | 3 | 1 |
| `drop_tolerant` | 0.99 | 0.007 | 0 | 16.96 | 200 |

### `reach_unseen_leak`

`reach_unseen` with witness 2 seeing one in a hundred of what is out of witness 0's reach: cell 4 is no longer empty by construction.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0 | 0 | 0 | 18.57 | 200 |
| `lc_gated (registered)` | 0.56 | 0.0351 | 0.56 | 15.73 | 88 |
| `tolerance_alone` | 0.56 | 0.0351 | 0.56 | 15.73 | 88 |
| `refuse_tolerant` | 0.9 | 0.0212 | 0.9 | 14.9 | 20 |
| `drop_tolerant` | 0.5 | 0.0354 | 0.5 | 15.53 | 100 |

### `reach_all_seen_leak`

`reach_all_seen` with witness 2 seeing one in ten of what is out of witness 0's reach: cell 6 is no longer empty by construction.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 1 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.995 | 0.005 | 0 | 12.32 | 200 |
| `lc_gated (registered)` | 1 | 0 | 0.06 | 12.46 | 188 |
| `tolerance_alone` | 1 | 0 | 0.06 | 12.46 | 188 |
| `refuse_tolerant` | 1 | 0 | 0.31 | 11.76 | 138 |
| `drop_tolerant` | 0.995 | 0.005 | 0 | 12.32 | 200 |

### `near_complete_trace`

Three independent witnesses, the first near complete, sixty actions: no cell is empty by construction, and zeros come from the draw.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0.16 | 0.0259 | 0 | 0 | 200 |
| `union_count` | 0.975 | 0.011 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.995 | 0.005 | 0 | 2.12 | 200 |
| `lc_gated (registered)` | 0.995 | 0.005 | 0.01 | 2.08 | 198 |
| `tolerance_alone` | 0.995 | 0.005 | 0.01 | 2.08 | 198 |
| `refuse_tolerant` | 0.995 | 0.005 | 0.07 | 2.02 | 186 |
| `drop_tolerant` | 0.995 | 0.005 | 0 | 2.12 | 200 |

## 4. What separates the two options

The tables `refuse_tolerant` refuses for a 0/0, and what `drop_tolerant` does with them. The limits are the exact one-sided 95% lower and upper limits for the rate at which a report of `drop_tolerant` on such a table of that world has the truth outside. The distance beyond the interval is positive where the truth is above the upper end and negative where it is below the lower end (the latent-class interval can start above the count seen, and then misses a world in which nothing is unseen).

| world | tables | refused by `refuse_tolerant` for a 0/0 | `drop_tolerant` reports | truth inside | truth outside | limits of the rate outside | width min / median / max | outside: above the upper end | outside: below the lower end | truth beyond the interval by min / median / max | the registered gate reports on the refused |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `reach_unseen` | 200 | 200 | 200 | 2 | 198 | 96.89% to 99.82% | 4 / 15.025 / 245.175 | 198 | 0 | 24.975 / 75 / 99 | 158 |
| `reach_half_seen` | 200 | 200 | 200 | 158 | 42 | 16.36% to 26.30% | 4 / 15.5125 / 70 | 42 | 0 | 0.975 / 3.5 / 13 | 178 |
| `reach_all_seen` | 200 | 199 | 199 | 197 | 2 | 0.18% to 3.13% | 5 / 15 / 140.025 | 0 | 2 | -1 / -1 / -1 | 178 |
| `reach_unseen_leak` | 200 | 80 | 80 | 0 | 80 | 96.32% to 100.00% | 3 / 16 / 50 | 80 | 0 | 30 / 74.4875 / 99 | 68 |
| `reach_all_seen_leak` | 200 | 62 | 62 | 61 | 1 | 0.08% to 7.42% | 5 / 12 / 32 | 0 | 1 | -1 / -1 / -1 | 50 |
| `near_complete_trace` | 200 | 14 | 14 | 14 | 0 | 0.00% to 19.26% | 2 / 2.5 / 6.025 | 0 | 0 | - | 12 |

Reports of `refuse_tolerant` that `drop_tolerant` does not give, over every world: 0. What each gate did, by world (`reports`, or the reason it refused):

| world | gate | reports | unbounded model | outside the interval | 0/0 | no model left |
| --- | --- | --- | --- | --- | --- | --- |
| `reach_unseen` | `lc_gated (registered)` | 158 | 0 | 42 | 0 | 0 |
| `reach_unseen` | `tolerance_alone` | 158 | 0 | 42 | 0 | 0 |
| `reach_unseen` | `refuse_tolerant` | 0 | 0 | 0 | 200 | 0 |
| `reach_unseen` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach_half_seen` | `lc_gated (registered)` | 178 | 0 | 22 | 0 | 0 |
| `reach_half_seen` | `tolerance_alone` | 178 | 0 | 22 | 0 | 0 |
| `reach_half_seen` | `refuse_tolerant` | 0 | 0 | 0 | 200 | 0 |
| `reach_half_seen` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach_all_seen` | `lc_gated (registered)` | 179 | 0 | 21 | 0 | 0 |
| `reach_all_seen` | `tolerance_alone` | 179 | 0 | 21 | 0 | 0 |
| `reach_all_seen` | `refuse_tolerant` | 1 | 0 | 0 | 199 | 0 |
| `reach_all_seen` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach_unseen_leak` | `lc_gated (registered)` | 88 | 97 | 15 | 0 | 0 |
| `reach_unseen_leak` | `tolerance_alone` | 88 | 97 | 15 | 0 | 0 |
| `reach_unseen_leak` | `refuse_tolerant` | 20 | 97 | 3 | 80 | 0 |
| `reach_unseen_leak` | `drop_tolerant` | 100 | 97 | 3 | 0 | 0 |
| `reach_all_seen_leak` | `lc_gated (registered)` | 188 | 0 | 12 | 0 | 0 |
| `reach_all_seen_leak` | `tolerance_alone` | 188 | 0 | 12 | 0 | 0 |
| `reach_all_seen_leak` | `refuse_tolerant` | 138 | 0 | 0 | 62 | 0 |
| `reach_all_seen_leak` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `near_complete_trace` | `lc_gated (registered)` | 198 | 1 | 1 | 0 | 0 |
| `near_complete_trace` | `tolerance_alone` | 198 | 1 | 1 | 0 | 0 |
| `near_complete_trace` | `refuse_tolerant` | 186 | 0 | 0 | 14 | 0 |
| `near_complete_trace` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |

## 5. The family, exactly

Every table of the family's cells (1, 2, 3, 5, 7) with at most 8 actions seen: 1287 tables, each decided once and listed in the record. A world's rates are sums of the exact multinomial probabilities of those tables; nothing is drawn. These are very small worlds, and the figures are for them and not for the worlds of section 3.

### `reach_unseen` with 8 actions (unseen share 9/20; 1287 tables have a probability)

| estimator | coverage | unbounded | mean width where bounded |
| --- | --- | --- | --- |
| `trust_trace` | 0.003906 | 0 | 0 |
| `union_count` | 0.008373 | 0 | 0 |
| `union_bound` | 1 | 1 | - |
| `lc` | 0.350125 | 0.001682 | 2.4254 |
| `lc_gated (registered)` | 0.482972 | 0.213992 | 2.3777 |
| `tolerance_alone` | 0.482972 | 0.213736 | 2.3779 |
| `refuse_tolerant` | 1 | 1 | - |
| `drop_tolerant` | 0.366599 | 0.033708 | 2.3826 |

Probability that `refuse_tolerant` refuses for a 0/0: 1. That `drop_tolerant` reports on such a table: 0.966292, of which the truth is inside with probability 0.33289 and outside with probability 0.633401.

### `reach_half_seen` with 8 actions (unseen share 1/12; 1287 tables have a probability)

| estimator | coverage | unbounded | mean width where bounded |
| --- | --- | --- | --- |
| `trust_trace` | 0.232568 | 0 | 0 |
| `union_count` | 0.49853 | 0 | 0 |
| `union_bound` | 1 | 1 | - |
| `lc` | 0.981259 | 0 | 2.8768 |
| `lc_gated (registered)` | 0.984208 | 0.217851 | 2.7071 |
| `tolerance_alone` | 0.984208 | 0.21781 | 2.7073 |
| `refuse_tolerant` | 1 | 1 | - |
| `drop_tolerant` | 0.981313 | 0.01652 | 2.8516 |

Probability that `refuse_tolerant` refuses for a 0/0: 1. That `drop_tolerant` reports on such a table: 0.98348, of which the truth is inside with probability 0.964793 and outside with probability 0.018687.

### `reach_all_seen` with 8 actions (unseen share 0; 495 tables have a probability)

| estimator | coverage | unbounded | mean width where bounded |
| --- | --- | --- | --- |
| `trust_trace` | 0.466507 | 0 | 0 |
| `union_count` | 1 | 0 | 0 |
| `union_bound` | 1 | 1 | - |
| `lc` | 1 | 0 | 2.924 |
| `lc_gated (registered)` | 1 | 0.243009 | 2.7209 |
| `tolerance_alone` | 1 | 0.242967 | 2.7213 |
| `refuse_tolerant` | 1 | 1 | - |
| `drop_tolerant` | 1 | 0.013249 | 2.9023 |

Probability that `refuse_tolerant` refuses for a 0/0: 1. That `drop_tolerant` reports on such a table: 0.986751, of which the truth is inside with probability 0.986751 and outside with probability 0.

## 6. The criterion each option serves

`docs/SIM-GATE-OWNER-PACKAGE.md` section 5 gave two criteria. Each now has a world on record that speaks for it and one that speaks against it (seeded counts, section 4):

| criterion | what it says | the choice it leads to | a world where that choice is right | worlds where it costs |
| --- | --- | --- | --- | --- |
| `never_report_on_a_0/0` | the gate never reports a count while a well-supported model says nothing about the missing cell | `new_name:refuse_tolerant` | `reach_unseen`: 200 refused for a 0/0, `drop_tolerant` reports 200 of them, truth inside 2, outside 198 | `reach_all_seen`: 199 refused for a 0/0, `drop_tolerant` reports 199 of them, truth inside 197, outside 2; `near_complete_trace`: 14 refused for a 0/0, `drop_tolerant` reports 14 of them, truth inside 14, outside 0 |
| `no_report_given_up_unless_shown_wrong` | no report is given up without evidence that it would have been wrong | `new_name:drop_tolerant` | `reach_all_seen`: 199 refused for a 0/0, `drop_tolerant` reports 199 of them, truth inside 197, outside 2 | `reach_unseen`: 200 refused for a 0/0, `drop_tolerant` reports 200 of them, truth inside 2, outside 198 |
| `nothing_changes_without_a_signature` | the registered gate stays as it is until the owner signs a change | `leave` | - | - |

Read with section 2: the world that speaks for one criterion and the world that speaks against it hand the gate tables of the same law. No count on tables can say which of the two the gate will meet. `refuse_tolerant` is the rule for an owner who holds that an empty pair of cells may be a blind spot (what one witness cannot reach, another may not see either), and who accepts the floor on tables where the first witness was in fact complete. `drop_tolerant` is the rule for an owner who holds that the empty cells mean the first witness is complete, and who accepts a bounded interval that is wrong when they do not. The package's count, in which no interval given up was wrong, is over the sweep's `l0_auditor_copies_trace`; this record does not run that scenario and says nothing of why.

The leak worlds say what happens beside the 0/0, on the tables where the cell the leak fills is not empty and the model's missing cell is no longer 0/0. In `reach_unseen_leak` cell 4 is filled on 111 of 200 tables; the four gates decide alike on 111 of them, and the registered gate reports on 11, refuses for an unbounded model on 97 and for a point outside the interval on 3. In `reach_all_seen_leak` cell 6 is filled on 138 of 200 tables; the four gates decide alike on 138 of them, and the registered gate reports on 138, refuses for an unbounded model on 0 and for a point outside the interval on 0. The counts of section 4 for the two leak worlds are what each option does on the tables that stay 0/0.

## 7. For the owner, as commands

Nothing here adopts an option, and until the owner signs one `leave` holds.

- `uv run python scripts/sim_gate_owner_attack.py --table 0,10,10,40,0,10,0,40` prints what the registered gate and each option do with one table of three or four witnesses (cell 0 is not read), with the well-supported models and the exact word for each one's missing cell.
- `uv run python scripts/sim_gate_owner_attack.py --world NAME --reps R --seed S` runs one world of section 1 again with another seed and prints its tables of sections 3 and 4; it writes nothing.
- `uv run python scripts/sim_gate_owner_attack.py --criterion NAME` prints the choice a criterion of section 6 leads to, the counts for and against it, and the command of `scripts/sim_gate_owner_package.py` that plans that choice.
- The choice itself is made with `scripts/sim_gate_owner_package.py --plan CHOICE` and `--apply CHOICE --owner NAME --dest DIR`, as `docs/SIM-GATE-OWNER-PACKAGE.md` section 6 says; this script writes no file of a choice.

## Limits of this evidence

- The worlds were written to attack the two options, after the options and their counts on the sweep were known. They are not the registered scenarios and nothing says an agent run looks like any of them; what they show is what each option does when such a world is the case, not how often it is.
- The family's worlds have two cells empty by construction. A 0/0 that comes from the draw is in `near_complete_trace` and in the sweep's `l0_auditor_copies_trace` only.
- Three witnesses. No world here has a fourth, and `estimators/stratified.py` and `thinning.py`, which call the gate on tables made from episodes, are not run.
- One machine, one kernel, one run. Which models are well supported, and the latent-class interval, are this machine's fits; D165 found the registered gate's decision on a 0/0 to depend on the fit's last digits, so the row `lc_gated (registered)` is this machine's on such tables. The exact test fits nothing.
- The exact part's probabilities are exact for the decisions on record; the decisions themselves come from the fits. Its worlds have eight actions, where the latent-class interval and the BIC line behave as they do on very small tables and not as on the sweep's two hundred.
- The registered function is run with the latent-class answer of the same table handed to it, not with a second run of the fit; `tests/test_sim_gate_owner_attack.py` compares the two on listed tables.
- Which criterion a gate is for is not a number. This page gives each criterion the world that speaks for it and the world that speaks against it, and does not choose.
