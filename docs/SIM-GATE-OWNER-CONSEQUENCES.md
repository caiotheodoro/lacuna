# The indeterminate gate: what each option costs, on more worlds and against the floor

Written by `scripts/sim_gate_owner_consequences.py` from `tests/fixtures/repro/sim_gate_owner_consequences.json`; not edited by hand (`tests/test_sim_gate_owner_consequences.py` builds it again). Post hoc. **No option is adopted**: `adopted` is `null` here and in the records this one follows, and no estimator, artifact, table or frozen file is changed. It follows `docs/SIM-GATE-OWNER-ATTACK.md` (D221), whose worlds have three witnesses and one count of actions each, and whose page gives the owner counts for and against each criterion and no way to weigh them. The entry is D232 of `docs/DECISIONS.md`.

200 tables per world, seed 2026; commit `8f963e5`, Linux x86_64, Python 3.15.2, numpy 2.5.4, one kernel. The worlds are written in the script, in fractions; they are not the registered scenarios, they are in no sweep and no artifact, and they were written after D221's counts were known.

## 1. The worlds added

| world | witnesses | actions | unseen share | cells empty by construction | built against | what it is |
| --- | --- | --- | --- | --- | --- | --- |
| `reach_unseen_n40` | 3 | 40 | 9/20 | 4, 6 | `drop_tolerant` | D221's `reach_unseen` with a fifth of its actions. |
| `reach_all_seen_n22` | 3 | 22 | 0 | 4, 6 | `refuse_tolerant` | D221's `reach_all_seen` with a fifth of its actions. |
| `reach_unseen_n800` | 3 | 800 | 9/20 | 4, 6 | `drop_tolerant` | D221's `reach_unseen` with four times its actions. |
| `reach_all_seen_n440` | 3 | 440 | 0 | 4, 6 | `refuse_tolerant` | D221's `reach_all_seen` with four times its actions. |
| `reach4_unseen` | 4 | 200 | 9/20 | 4, 6, 8, 10, 12, 14 | `drop_tolerant` | `reach_unseen` with a fourth witness that sees three in ten of witness 0's reach and nothing out of it: 9/20 of all actions are seen by nobody. |
| `reach4_all_seen` | 4 | 110 | 0 | 4, 6, 8, 10, 12, 14 | `refuse_tolerant` | `reach_all_seen` with the same fourth witness: nothing is unseen. |
| `hidden_class_filled` | 3 | 200 | 3289/8000 | none | `refuse_tolerant` | Two kinds of action, one seen well and one seen by each witness at one in ten or less: no cell is empty by construction and two in five actions are seen by nobody. Written against reading `refuse_tolerant` as a guarantee: where it does not refuse, is its report right? |
| `independent_sparse_third` | 3 | 200 | 147/500 | none | `refuse_tolerant` | Three independent witnesses, the third seeing one action in fifty: the latent-class model is true, three in ten actions are unseen, and the cells that make the 0/0 are empty on some tables by the draw. |

Pairs of worlds whose observed cells have one law and whose expected count seen is the same, compared in fractions: `reach_unseen` and `reach_all_seen`: yes; `reach_unseen_n40` and `reach_all_seen_n22`: yes; `reach_unseen_n800` and `reach_all_seen_n440`: yes; `reach4_unseen` and `reach4_all_seen`: yes. As in D221, a rule that reads the table decides alike in the two worlds of a pair, and what differs is whether the decision is right.

## 2. Seeded draws

Every row is `coverage.summarise` over the world's tables. A refusal reports the floor, `union_bound`: it covers and says nothing.

### `reach_unseen_n40`

D221's `reach_unseen` with a fifth of its actions.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0 | 0 | 0 | 4.23 | 200 |
| `lc_gated (registered)` | 0.23 | 0.0298 | 0.23 | 3.97 | 154 |
| `tolerance_alone` | 0.23 | 0.0298 | 0.23 | 3.97 | 154 |
| `refuse_tolerant` | 0.93 | 0.018 | 0.93 | 2.29 | 14 |
| `drop_tolerant` | 0 | 0 | 0 | 4.23 | 200 |

### `reach_all_seen_n22`

D221's `reach_all_seen` with a fifth of its actions.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0.115 | 0.0226 | 0 | 0 | 200 |
| `union_count` | 1 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 1 | 0 | 0 | 4.09 | 200 |
| `lc_gated (registered)` | 1 | 0 | 0.2 | 3.82 | 160 |
| `tolerance_alone` | 1 | 0 | 0.2 | 3.82 | 160 |
| `refuse_tolerant` | 1 | 0 | 0.885 | 2.13 | 23 |
| `drop_tolerant` | 1 | 0 | 0 | 4.09 | 200 |

### `reach_unseen_n800`

D221's `reach_unseen` with four times its actions.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0 | 0 | 0 | 62.9 | 200 |
| `lc_gated (registered)` | 0.005 | 0.005 | 0.005 | 63.13 | 199 |
| `tolerance_alone` | 0.005 | 0.005 | 0.005 | 63.13 | 199 |
| `refuse_tolerant` | 0.01 | 0.007 | 0.01 | 63.24 | 198 |
| `drop_tolerant` | 0 | 0 | 0 | 62.9 | 200 |

### `reach_all_seen_n440`

D221's `reach_all_seen` with four times its actions.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 1 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.535 | 0.0353 | 0 | 67.06 | 200 |
| `lc_gated (registered)` | 0.535 | 0.0353 | 0 | 67.06 | 200 |
| `tolerance_alone` | 0.535 | 0.0353 | 0 | 67.06 | 200 |
| `refuse_tolerant` | 0.535 | 0.0353 | 0 | 67.06 | 200 |
| `drop_tolerant` | 0.535 | 0.0353 | 0 | 67.06 | 200 |

### `reach4_unseen`

`reach_unseen` with a fourth witness that sees three in ten of witness 0's reach and nothing out of it: 9/20 of all actions are seen by nobody.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0 | 0 | 0 | 12.33 | 200 |
| `lc_gated (registered)` | 0 | 0 | 0 | 12.33 | 200 |
| `tolerance_alone` | 0 | 0 | 0 | 12.33 | 200 |
| `refuse_tolerant` | 0.97 | 0.0121 | 0.97 | 5.5 | 6 |
| `drop_tolerant` | 0 | 0 | 0 | 12.33 | 200 |

### `reach4_all_seen`

`reach_all_seen` with the same fourth witness: nothing is unseen.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 1 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.99 | 0.007 | 0 | 11.87 | 200 |
| `lc_gated (registered)` | 0.99 | 0.007 | 0.01 | 11.93 | 198 |
| `tolerance_alone` | 0.99 | 0.007 | 0.01 | 11.93 | 198 |
| `refuse_tolerant` | 1 | 0 | 0.975 | 3.4 | 5 |
| `drop_tolerant` | 0.99 | 0.007 | 0.005 | 11.9 | 199 |

### `hidden_class_filled`

Two kinds of action, one seen well and one seen by each witness at one in ten or less: no cell is empty by construction and two in five actions are seen by nobody. Written against reading `refuse_tolerant` as a guarantee: where it does not refuse, is its report right?

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.01 | 0.007 | 0 | 29.53 | 200 |
| `lc_gated (registered)` | 0.24 | 0.0302 | 0.235 | 25.96 | 153 |
| `tolerance_alone` | 0.24 | 0.0302 | 0.235 | 25.96 | 153 |
| `refuse_tolerant` | 0.24 | 0.0302 | 0.235 | 25.96 | 153 |
| `drop_tolerant` | 0.24 | 0.0302 | 0.235 | 25.96 | 153 |

### `independent_sparse_third`

Three independent witnesses, the third seeing one action in fifty: the latent-class model is true, three in ten actions are unseen, and the cells that make the 0/0 are empty on some tables by the draw.

| estimator | coverage | its Monte Carlo error | unbounded | mean width where bounded | finite points |
| --- | --- | --- | --- | --- | --- |
| `trust_trace` | 0 | 0 | 0 | 0 | 200 |
| `union_count` | 0 | 0 | 0 | 0 | 200 |
| `union_bound` | 1 | 0 | 1 | - | 200 |
| `lc` | 0.985 | 0.0086 | 0 | 76.29 | 200 |
| `lc_gated (registered)` | 0.995 | 0.005 | 0.61 | 77.63 | 78 |
| `tolerance_alone` | 0.995 | 0.005 | 0.605 | 77.69 | 79 |
| `refuse_tolerant` | 0.995 | 0.005 | 0.63 | 77.98 | 74 |
| `drop_tolerant` | 0.995 | 0.005 | 0.605 | 77.69 | 79 |

## 3. What separates the two options on the worlds added

The columns are those of section 4 of `docs/SIM-GATE-OWNER-ATTACK.md`: the tables `refuse_tolerant` refuses for a 0/0, and what `drop_tolerant` does with them. The limits are exact one-sided 95% limits for the rate at which a report of `drop_tolerant` on such a table of that world has the truth outside.

| world | tables | refused by `refuse_tolerant` for a 0/0 | `drop_tolerant` reports | truth inside | truth outside | limits of the rate outside | width min / median / max | outside: above the upper end | outside: below the lower end | truth beyond the interval by min / median / max | the registered gate reports on the refused |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `reach_unseen_n40` | 200 | 186 | 186 | 0 | 186 | 98.40% to 100.00% | 1 / 4 / 13.025 | 186 | 0 | 0.975 / 14 / 23 | 140 |
| `reach_all_seen_n22` | 200 | 177 | 177 | 177 | 0 | 0.00% to 1.68% | 2 / 4 / 13 | 0 | 0 | - | 137 |
| `reach_unseen_n800` | 200 | 2 | 2 | 0 | 2 | 22.36% to 100.00% | 17 / 29.5 / 42 | 2 | 0 | 365 / 373 / 381 | 1 |
| `reach_all_seen_n440` | 200 | 0 | 0 | 0 | 0 | - | - | 0 | 0 | - | 0 |
| `reach4_unseen` | 200 | 194 | 194 | 0 | 194 | 98.47% to 100.00% | 3 / 11 / 46.025 | 194 | 0 | 32 / 78.4875 / 106.975 | 194 |
| `reach4_all_seen` | 200 | 195 | 194 | 192 | 2 | 0.18% to 3.21% | 3 / 11 / 51 | 0 | 2 | -2 / -1.5 / -1 | 193 |
| `hidden_class_filled` | 200 | 0 | 0 | 0 | 0 | - | - | 0 | 0 | - | 0 |
| `independent_sparse_third` | 200 | 16 | 5 | 5 | 0 | 0.00% to 45.07% | 53 / 70.025 / 104 | 0 | 0 | - | 5 |

What each world was written against, and what the record holds of it. A world that did not do what it was written for is printed as it came out:

- `reach_unseen_n40` (against `drop_tolerant`): `refuse_tolerant` refuses 186 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 0 and outside on 186. Where `refuse_tolerant` itself reports, the truth is inside on 0 and outside on 14.
- `reach_all_seen_n22` (against `refuse_tolerant`): `refuse_tolerant` refuses 177 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 177 and outside on 0. Where `refuse_tolerant` itself reports, the truth is inside on 23 and outside on 0.
- `reach_unseen_n800` (against `drop_tolerant`): `refuse_tolerant` refuses 2 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 0 and outside on 2. Where `refuse_tolerant` itself reports, the truth is inside on 0 and outside on 198.
- `reach_all_seen_n440` (against `refuse_tolerant`): `refuse_tolerant` refuses 0 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 0 and outside on 0. Where `refuse_tolerant` itself reports, the truth is inside on 107 and outside on 93.
- `reach4_unseen` (against `drop_tolerant`): `refuse_tolerant` refuses 194 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 0 and outside on 194. Where `refuse_tolerant` itself reports, the truth is inside on 0 and outside on 6.
- `reach4_all_seen` (against `refuse_tolerant`): `refuse_tolerant` refuses 195 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 192 and outside on 2. Where `refuse_tolerant` itself reports, the truth is inside on 5 and outside on 0.
- `hidden_class_filled` (against `refuse_tolerant`): `refuse_tolerant` refuses 0 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 0 and outside on 0. Where `refuse_tolerant` itself reports, the truth is inside on 1 and outside on 152.
- `independent_sparse_third` (against `refuse_tolerant`): `refuse_tolerant` refuses 16 of 200 tables for a 0/0; on those `drop_tolerant` reports with the truth inside on 5 and outside on 0. Where `refuse_tolerant` itself reports, the truth is inside on 73 and outside on 1.

What each gate did, by world (`reports`, or the reason it refused):

| world | gate | reports | unbounded model | outside the interval | 0/0 | no model left |
| --- | --- | --- | --- | --- | --- | --- |
| `reach_unseen_n40` | `lc_gated (registered)` | 154 | 16 | 30 | 0 | 0 |
| `reach_unseen_n40` | `tolerance_alone` | 154 | 16 | 30 | 0 | 0 |
| `reach_unseen_n40` | `refuse_tolerant` | 14 | 0 | 0 | 186 | 0 |
| `reach_unseen_n40` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach_all_seen_n22` | `lc_gated (registered)` | 160 | 12 | 28 | 0 | 0 |
| `reach_all_seen_n22` | `tolerance_alone` | 160 | 12 | 28 | 0 | 0 |
| `reach_all_seen_n22` | `refuse_tolerant` | 23 | 0 | 0 | 177 | 0 |
| `reach_all_seen_n22` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach_unseen_n800` | `lc_gated (registered)` | 199 | 0 | 1 | 0 | 0 |
| `reach_unseen_n800` | `tolerance_alone` | 199 | 0 | 1 | 0 | 0 |
| `reach_unseen_n800` | `refuse_tolerant` | 198 | 0 | 0 | 2 | 0 |
| `reach_unseen_n800` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach_all_seen_n440` | `lc_gated (registered)` | 200 | 0 | 0 | 0 | 0 |
| `reach_all_seen_n440` | `tolerance_alone` | 200 | 0 | 0 | 0 | 0 |
| `reach_all_seen_n440` | `refuse_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach_all_seen_n440` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach4_unseen` | `lc_gated (registered)` | 200 | 0 | 0 | 0 | 0 |
| `reach4_unseen` | `tolerance_alone` | 200 | 0 | 0 | 0 | 0 |
| `reach4_unseen` | `refuse_tolerant` | 6 | 0 | 0 | 194 | 0 |
| `reach4_unseen` | `drop_tolerant` | 200 | 0 | 0 | 0 | 0 |
| `reach4_all_seen` | `lc_gated (registered)` | 198 | 0 | 2 | 0 | 0 |
| `reach4_all_seen` | `tolerance_alone` | 198 | 0 | 2 | 0 | 0 |
| `reach4_all_seen` | `refuse_tolerant` | 5 | 0 | 0 | 195 | 0 |
| `reach4_all_seen` | `drop_tolerant` | 199 | 0 | 1 | 0 | 0 |
| `hidden_class_filled` | `lc_gated (registered)` | 153 | 2 | 45 | 0 | 0 |
| `hidden_class_filled` | `tolerance_alone` | 153 | 2 | 45 | 0 | 0 |
| `hidden_class_filled` | `refuse_tolerant` | 153 | 2 | 45 | 0 | 0 |
| `hidden_class_filled` | `drop_tolerant` | 153 | 2 | 45 | 0 | 0 |
| `independent_sparse_third` | `lc_gated (registered)` | 78 | 23 | 99 | 0 | 0 |
| `independent_sparse_third` | `tolerance_alone` | 79 | 23 | 98 | 0 | 0 |
| `independent_sparse_third` | `refuse_tolerant` | 74 | 23 | 87 | 16 | 0 |
| `independent_sparse_third` | `drop_tolerant` | 79 | 23 | 98 | 0 | 0 |

## 4. Every gate against the floor

`union_bound` is the count seen and no upper end: it has the truth inside on every table and says nothing more. A row can do three things on a table: give an upper end and have the truth inside (it says more than the floor and is right), give one and have the truth outside (it says more and is wrong), or give none. The last column is `lacuna.floor.against_union_bound`, the reading the repository uses everywhere: a row beats the floor if it gives an upper end at least sometimes and covers at 0.95 within two Monte Carlo errors, says no more if it never gives one, and loses if it is under nominal and covers less than the floor. The first 6 worlds are D221's, counted from its record.

| world | row | upper end, truth inside | upper end, truth outside | no upper end, truth inside | no upper end, truth outside | against `union_bound` |
| --- | --- | --- | --- | --- | --- | --- |
| `reach_unseen` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_unseen` | `lc` | 2 | 198 | 0 | 0 | loses |
| `reach_unseen` | `lc_gated (registered)` | 2 | 156 | 42 | 0 | loses |
| `reach_unseen` | `tolerance_alone` | 2 | 156 | 42 | 0 | loses |
| `reach_unseen` | `refuse_tolerant` | 0 | 0 | 200 | 0 | says no more |
| `reach_unseen` | `drop_tolerant` | 2 | 198 | 0 | 0 | loses |
| `reach_half_seen` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_half_seen` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `reach_half_seen` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_half_seen` | `lc` | 158 | 42 | 0 | 0 | loses |
| `reach_half_seen` | `lc_gated (registered)` | 147 | 31 | 22 | 0 | loses |
| `reach_half_seen` | `tolerance_alone` | 147 | 31 | 22 | 0 | loses |
| `reach_half_seen` | `refuse_tolerant` | 0 | 0 | 200 | 0 | says no more |
| `reach_half_seen` | `drop_tolerant` | 158 | 42 | 0 | 0 | loses |
| `reach_all_seen` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_all_seen` | `union_count` | 200 | 0 | 0 | 0 | beats |
| `reach_all_seen` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_all_seen` | `lc` | 198 | 2 | 0 | 0 | beats |
| `reach_all_seen` | `lc_gated (registered)` | 177 | 2 | 21 | 0 | beats |
| `reach_all_seen` | `tolerance_alone` | 177 | 2 | 21 | 0 | beats |
| `reach_all_seen` | `refuse_tolerant` | 1 | 0 | 199 | 0 | beats |
| `reach_all_seen` | `drop_tolerant` | 198 | 2 | 0 | 0 | beats |
| `reach_unseen_leak` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_leak` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_leak` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_unseen_leak` | `lc` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_leak` | `lc_gated (registered)` | 0 | 88 | 112 | 0 | loses |
| `reach_unseen_leak` | `tolerance_alone` | 0 | 88 | 112 | 0 | loses |
| `reach_unseen_leak` | `refuse_tolerant` | 0 | 20 | 180 | 0 | loses |
| `reach_unseen_leak` | `drop_tolerant` | 0 | 100 | 100 | 0 | loses |
| `reach_all_seen_leak` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_all_seen_leak` | `union_count` | 200 | 0 | 0 | 0 | beats |
| `reach_all_seen_leak` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_all_seen_leak` | `lc` | 199 | 1 | 0 | 0 | beats |
| `reach_all_seen_leak` | `lc_gated (registered)` | 188 | 0 | 12 | 0 | beats |
| `reach_all_seen_leak` | `tolerance_alone` | 188 | 0 | 12 | 0 | beats |
| `reach_all_seen_leak` | `refuse_tolerant` | 138 | 0 | 62 | 0 | beats |
| `reach_all_seen_leak` | `drop_tolerant` | 199 | 1 | 0 | 0 | beats |
| `near_complete_trace` | `trust_trace` | 32 | 168 | 0 | 0 | loses |
| `near_complete_trace` | `union_count` | 195 | 5 | 0 | 0 | beats |
| `near_complete_trace` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `near_complete_trace` | `lc` | 199 | 1 | 0 | 0 | beats |
| `near_complete_trace` | `lc_gated (registered)` | 197 | 1 | 2 | 0 | beats |
| `near_complete_trace` | `tolerance_alone` | 197 | 1 | 2 | 0 | beats |
| `near_complete_trace` | `refuse_tolerant` | 185 | 1 | 14 | 0 | beats |
| `near_complete_trace` | `drop_tolerant` | 199 | 1 | 0 | 0 | beats |
| `reach_unseen_n40` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_n40` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_n40` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_unseen_n40` | `lc` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_n40` | `lc_gated (registered)` | 0 | 154 | 46 | 0 | loses |
| `reach_unseen_n40` | `tolerance_alone` | 0 | 154 | 46 | 0 | loses |
| `reach_unseen_n40` | `refuse_tolerant` | 0 | 14 | 186 | 0 | beats |
| `reach_unseen_n40` | `drop_tolerant` | 0 | 200 | 0 | 0 | loses |
| `reach_all_seen_n22` | `trust_trace` | 23 | 177 | 0 | 0 | loses |
| `reach_all_seen_n22` | `union_count` | 200 | 0 | 0 | 0 | beats |
| `reach_all_seen_n22` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_all_seen_n22` | `lc` | 200 | 0 | 0 | 0 | beats |
| `reach_all_seen_n22` | `lc_gated (registered)` | 160 | 0 | 40 | 0 | beats |
| `reach_all_seen_n22` | `tolerance_alone` | 160 | 0 | 40 | 0 | beats |
| `reach_all_seen_n22` | `refuse_tolerant` | 23 | 0 | 177 | 0 | beats |
| `reach_all_seen_n22` | `drop_tolerant` | 200 | 0 | 0 | 0 | beats |
| `reach_unseen_n800` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_n800` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_n800` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_unseen_n800` | `lc` | 0 | 200 | 0 | 0 | loses |
| `reach_unseen_n800` | `lc_gated (registered)` | 0 | 199 | 1 | 0 | loses |
| `reach_unseen_n800` | `tolerance_alone` | 0 | 199 | 1 | 0 | loses |
| `reach_unseen_n800` | `refuse_tolerant` | 0 | 198 | 2 | 0 | loses |
| `reach_unseen_n800` | `drop_tolerant` | 0 | 200 | 0 | 0 | loses |
| `reach_all_seen_n440` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach_all_seen_n440` | `union_count` | 200 | 0 | 0 | 0 | beats |
| `reach_all_seen_n440` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach_all_seen_n440` | `lc` | 107 | 93 | 0 | 0 | loses |
| `reach_all_seen_n440` | `lc_gated (registered)` | 107 | 93 | 0 | 0 | loses |
| `reach_all_seen_n440` | `tolerance_alone` | 107 | 93 | 0 | 0 | loses |
| `reach_all_seen_n440` | `refuse_tolerant` | 107 | 93 | 0 | 0 | loses |
| `reach_all_seen_n440` | `drop_tolerant` | 107 | 93 | 0 | 0 | loses |
| `reach4_unseen` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach4_unseen` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `reach4_unseen` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach4_unseen` | `lc` | 0 | 200 | 0 | 0 | loses |
| `reach4_unseen` | `lc_gated (registered)` | 0 | 200 | 0 | 0 | loses |
| `reach4_unseen` | `tolerance_alone` | 0 | 200 | 0 | 0 | loses |
| `reach4_unseen` | `refuse_tolerant` | 0 | 6 | 194 | 0 | beats |
| `reach4_unseen` | `drop_tolerant` | 0 | 200 | 0 | 0 | loses |
| `reach4_all_seen` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `reach4_all_seen` | `union_count` | 200 | 0 | 0 | 0 | beats |
| `reach4_all_seen` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `reach4_all_seen` | `lc` | 198 | 2 | 0 | 0 | beats |
| `reach4_all_seen` | `lc_gated (registered)` | 196 | 2 | 2 | 0 | beats |
| `reach4_all_seen` | `tolerance_alone` | 196 | 2 | 2 | 0 | beats |
| `reach4_all_seen` | `refuse_tolerant` | 5 | 0 | 195 | 0 | beats |
| `reach4_all_seen` | `drop_tolerant` | 197 | 2 | 1 | 0 | beats |
| `hidden_class_filled` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `hidden_class_filled` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `hidden_class_filled` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `hidden_class_filled` | `lc` | 2 | 198 | 0 | 0 | loses |
| `hidden_class_filled` | `lc_gated (registered)` | 1 | 152 | 47 | 0 | loses |
| `hidden_class_filled` | `tolerance_alone` | 1 | 152 | 47 | 0 | loses |
| `hidden_class_filled` | `refuse_tolerant` | 1 | 152 | 47 | 0 | loses |
| `hidden_class_filled` | `drop_tolerant` | 1 | 152 | 47 | 0 | loses |
| `independent_sparse_third` | `trust_trace` | 0 | 200 | 0 | 0 | loses |
| `independent_sparse_third` | `union_count` | 0 | 200 | 0 | 0 | loses |
| `independent_sparse_third` | `union_bound` | 0 | 0 | 200 | 0 | the floor |
| `independent_sparse_third` | `lc` | 197 | 3 | 0 | 0 | beats |
| `independent_sparse_third` | `lc_gated (registered)` | 77 | 1 | 122 | 0 | beats |
| `independent_sparse_third` | `tolerance_alone` | 78 | 1 | 121 | 0 | beats |
| `independent_sparse_third` | `refuse_tolerant` | 73 | 1 | 126 | 0 | beats |
| `independent_sparse_third` | `drop_tolerant` | 78 | 1 | 121 | 0 | beats |

Worlds in which each row loses to the floor by that reading: `lc`: `hidden_class_filled`, `reach4_unseen`, `reach_all_seen_n440`, `reach_half_seen`, `reach_unseen`, `reach_unseen_leak`, `reach_unseen_n40`, `reach_unseen_n800`; `lc_gated (registered)`: `hidden_class_filled`, `reach4_unseen`, `reach_all_seen_n440`, `reach_half_seen`, `reach_unseen`, `reach_unseen_leak`, `reach_unseen_n40`, `reach_unseen_n800`; `tolerance_alone`: `hidden_class_filled`, `reach4_unseen`, `reach_all_seen_n440`, `reach_half_seen`, `reach_unseen`, `reach_unseen_leak`, `reach_unseen_n40`, `reach_unseen_n800`; `refuse_tolerant`: `hidden_class_filled`, `reach_all_seen_n440`, `reach_unseen_leak`, `reach_unseen_n800`; `drop_tolerant`: `hidden_class_filled`, `reach4_unseen`, `reach_all_seen_n440`, `reach_half_seen`, `reach_unseen`, `reach_unseen_leak`, `reach_unseen_n40`, `reach_unseen_n800`.

## 5. The trade, in the owner's units

The two options decide alike on every table where `refuse_tolerant` does not refuse for a 0/0 (tables on record where they do not: `reach_n110` 0, `reach_n22` 0, `reach_n440` 0, `reach4_n110` 0, `exact_n8` 0). On the others `refuse_tolerant` reports the floor, and `drop_tolerant` mostly reports an interval. So against `drop_tolerant`, `refuse_tolerant` gives up the reports that would have been right and is spared the ones that would have been wrong, and nothing else separates them. Two numbers the record does not have turn that into a choice: how many right reports the owner would give up to be spared one wrong one (the weight), and how likely the owner holds the world with an unseen share to be against the world with none (the prior). For a pair of worlds with one observed law the table below gives, at four weights, the prior at which the two options cost the same; below it `drop_tolerant` is the cheaper and above it `refuse_tolerant`, unless the cell says otherwise. A weight of 19 is that of a rule content to be right 95 times in 100. No weight and no prior is proposed.

| pair | world with an unseen share | world with none | `drop_tolerant` right / wrong on the 0/0 tables, share of all tables, unseen world | the same, world with none | weight 1 | weight 5 | weight 19 | weight 100 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `reach_n110` (seeded) | reach_unseen | reach_all_seen | 0.01 / 0.99 | 0.985 / 0.01 | 0.4987 | 0.1591 | 0.04057 | refuse_tolerant at every prior |
| `reach_n22` (seeded) | reach_unseen_n40 | reach_all_seen_n22 | 0 / 0.93 | 0.885 / 0 | 0.4876 | 0.1599 | 0.0477 | 0.009426 |
| `reach_n440` (seeded) | reach_unseen_n800 | reach_all_seen_n440 | 0 / 0.01 | 0 / 0 | refuse_tolerant at every prior | refuse_tolerant at every prior | refuse_tolerant at every prior | refuse_tolerant at every prior |
| `reach4_n110` (seeded) | reach4_unseen | reach4_all_seen | 0 / 0.97 | 0.96 / 0.01 | 0.4948 | 0.158 | 0.0401 | refuse_tolerant at every prior |
| `exact_n8` (exact) | the family with 8 actions and D221's `reach_unseen` share | the family with 8 actions and nothing unseen | 0.3329 / 0.6334 | 0.9868 / 0 | 0.7665 | 0.2583 | 0.07777 | 0.01542 |

The same pairs read on coverage alone, with no weight: the largest prior on the world with an unseen share at which a gate's coverage over the two worlds is still 0.95. `refuse_tolerant` reports the floor on the 0/0 tables, so where its figure is 1 it is nominal whatever the prior.

| pair | `drop_tolerant` | `refuse_tolerant` |
| --- | --- | --- |
| `reach_n110` | 0.04082 | 1 |
| `reach_n22` | 0.05 | 0.7143 |
| `reach_n440` | - | - |
| `reach4_n110` | 0.0404 | 1 |
| `exact_n8` | 0.07894 | 1 |

What the trade does not touch: the reports both options give, which are those of `refuse_tolerant`. A pair in which the 0/0 is rare has little to trade and may still have many wrong reports, given by both.

| pair | world | tables refused for a 0/0 | reports of both options, truth inside | reports of both options, truth outside |
| --- | --- | --- | --- | --- |
| `reach_n110` | `reach_unseen` | 200 of 200 | 0 | 0 |
| `reach_n110` | `reach_all_seen` | 199 of 200 | 1 | 0 |
| `reach_n22` | `reach_unseen_n40` | 186 of 200 | 0 | 14 |
| `reach_n22` | `reach_all_seen_n22` | 177 of 200 | 23 | 0 |
| `reach_n440` | `reach_unseen_n800` | 2 of 200 | 0 | 198 |
| `reach_n440` | `reach_all_seen_n440` | 0 of 200 | 107 | 93 |
| `reach4_n110` | `reach4_unseen` | 194 of 200 | 0 | 6 |
| `reach4_n110` | `reach4_all_seen` | 195 of 200 | 5 | 0 |

Read together. In every pair `drop_tolerant` keeps nominal coverage only while the world with an unseen share is held to be rare, or not at all. `refuse_tolerant` is nominal at every prior in `reach_n110`, `reach4_n110`, `exact_n8`, where it says on nearly every table what the floor says; it is not in `reach_n22`, `reach_n440`, where it reports on tables without a well-supported 0/0 model and those reports are wrong as `drop_tolerant`'s are. So refusing on a 0/0 protects where the 0/0 is there to refuse on, and section 3 has two worlds with an unseen share where it is not: one with many actions, one with no empty cell. Neither figure says which prior is the owner's.

## 6. The family at other unseen shares, exactly

D221's record holds a decision for each of the 1287 tables of its family with at most 8 actions seen. The family's world with any unseen share gives each of those tables an exact multinomial probability, so each gate's rates at that share are sums over decisions already on record: no fit is run and nothing is drawn. `refuse_tolerant` refuses every table of the family that has a well-supported 0/0 model, so on these worlds it is close to the floor. The worlds are very small and the figures are theirs.

### 4 actions

| unseen share | `union_count` covers | `union_bound` covers | `lc` covers | `lc_gated (registered)` covers | `refuse_tolerant` covers | `refuse_tolerant` upper end, right / wrong | `drop_tolerant` covers | `drop_tolerant` upper end, right / wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1 | 1 | 1 | 1 | 1 | 0 / 0 | 1 | 0.969264 / 0 |
| 1/100 | 0.960596 | 1 | 0.999918 | 0.999996 | 1 | 0 / 0 | 0.999919 | 0.969082 / 8.1e-05 |
| 1/50 | 0.922368 | 1 | 0.999664 | 0.999969 | 1 | 0 / 0 | 0.99967 | 0.968711 / 0.00033 |
| 1/20 | 0.814506 | 1 | 0.997735 | 0.999525 | 1 | 0 / 0 | 0.997821 | 0.966354 / 0.002179 |
| 1/12 | 0.706067 | 1 | 0.993248 | 0.997878 | 1 | 0 / 0 | 0.993634 | 0.961275 / 0.006366 |
| 1/10 | 0.6561 | 1 | 0.989974 | 0.9964 | 1 | 0 / 0 | 0.990628 | 0.957658 / 0.009372 |
| 1/5 | 0.4096 | 1 | 0.954089 | 0.9744 | 1 | 0 / 0 | 0.958744 | 0.918743 / 0.041256 |
| 3/10 | 0.2401 | 1 | 0.889412 | 0.9244 | 1 | 0 / 0 | 0.903157 | 0.847205 / 0.096843 |
| 9/20 | 0.091506 | 1 | 0.750925 | 0.799525 | 1 | 0 / 0 | 0.787375 | 0.678981 / 0.212625 |

The first share of the grid at which each is under 0.95: `lc` 3/10; `lc_gated (registered)` 3/10; `tolerance_alone` 3/10; `refuse_tolerant` none of the grid; `drop_tolerant` 3/10.

### 6 actions

| unseen share | `union_count` covers | `union_bound` covers | `lc` covers | `lc_gated (registered)` covers | `refuse_tolerant` covers | `refuse_tolerant` upper end, right / wrong | `drop_tolerant` covers | `drop_tolerant` upper end, right / wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1 | 1 | 1 | 1 | 1 | 0 / 0 | 1 | 0.976729 / 0 |
| 1/100 | 0.94148 | 1 | 0.999949 | 0.999977 | 1 | 0 / 0 | 0.999949 | 0.976432 / 5.1e-05 |
| 1/50 | 0.885842 | 1 | 0.999739 | 0.999854 | 1 | 0 / 0 | 0.999739 | 0.975978 / 0.000261 |
| 1/20 | 0.735092 | 1 | 0.997388 | 0.998205 | 1 | 0 / 0 | 0.997391 | 0.972912 / 0.002609 |
| 1/12 | 0.593292 | 1 | 0.990157 | 0.992696 | 1 | 0 / 0 | 0.990181 | 0.964919 / 0.009819 |
| 1/10 | 0.531441 | 1 | 0.984193 | 0.988028 | 1 | 0 / 0 | 0.984243 | 0.958592 / 0.015757 |
| 1/5 | 0.262144 | 1 | 0.908947 | 0.927661 | 1 | 0 / 0 | 0.909734 | 0.881495 / 0.090266 |
| 3/10 | 0.117649 | 1 | 0.768567 | 0.814213 | 1 | 0 / 0 | 0.77239 | 0.739743 / 0.22761 |
| 9/20 | 0.027681 | 1 | 0.495878 | 0.592546 | 1 | 0 / 0 | 0.5131 | 0.461565 / 0.4869 |

The first share of the grid at which each is under 0.95: `lc` 1/5; `lc_gated (registered)` 1/5; `tolerance_alone` 1/5; `refuse_tolerant` none of the grid; `drop_tolerant` 1/5.

### 8 actions

| unseen share | `union_count` covers | `union_bound` covers | `lc` covers | `lc_gated (registered)` covers | `refuse_tolerant` covers | `refuse_tolerant` upper end, right / wrong | `drop_tolerant` covers | `drop_tolerant` upper end, right / wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 1 | 1 | 1 | 1 | 1 | 0 / 0 | 1 | 0.986751 / 0 |
| 1/100 | 0.922745 | 1 | 0.999858 | 0.99987 | 1 | 0 / 0 | 0.999858 | 0.986217 / 0.000142 |
| 1/50 | 0.850763 | 1 | 0.999347 | 0.999413 | 1 | 0 / 0 | 0.999347 | 0.985313 / 0.000653 |
| 1/20 | 0.66342 | 1 | 0.99451 | 0.99526 | 1 | 0 / 0 | 0.994518 | 0.979304 / 0.005482 |
| 1/12 | 0.49853 | 1 | 0.981259 | 0.984208 | 1 | 0 / 0 | 0.981313 | 0.964793 / 0.018687 |
| 1/10 | 0.430467 | 1 | 0.970938 | 0.975718 | 1 | 0 / 0 | 0.971044 | 0.953876 / 0.028956 |
| 1/5 | 0.167772 | 1 | 0.85434 | 0.881769 | 1 | 0 / 0 | 0.855594 | 0.834643 / 0.144406 |
| 3/10 | 0.057648 | 1 | 0.664094 | 0.730872 | 1 | 0 / 0 | 0.668846 | 0.644125 / 0.331154 |
| 9/20 | 0.008373 | 1 | 0.350125 | 0.482972 | 1 | 0 / 0 | 0.366599 | 0.33289 / 0.633401 |

The first share of the grid at which each is under 0.95: `lc` 1/5; `lc_gated (registered)` 1/5; `tolerance_alone` 1/5; `refuse_tolerant` none of the grid; `drop_tolerant` 1/5.

## 7. For the owner, as commands

Nothing here adopts an option, and until the owner signs one `leave` holds.

- `uv run python scripts/sim_gate_owner_consequences.py --tradeoff --cost C --prior P` prints, for every pair of section 5, what each option costs a table at the owner's weight `C` of a wrong bounded report and prior `P` on the world with an unseen share, which is the cheaper there, and the prior at which they cost the same at that weight. `--pair NAME` prints one pair. It writes nothing and chooses nothing; `C` and `P` may be fractions (`19`, `1/20`).
- `uv run python scripts/sim_gate_owner_consequences.py --world NAME --reps R --seed S` runs one world of section 1 again with another seed and prints its summaries; it writes nothing.
- `uv run python scripts/sim_gate_owner_attack.py --table CELLS` and `--criterion NAME` are as in `docs/SIM-GATE-OWNER-ATTACK.md` section 7, and take a table of four witnesses too.
- The choice itself is made with `scripts/sim_gate_owner_package.py --plan CHOICE` and `--apply CHOICE --owner NAME --dest DIR`. With `--cost C --prior P` beside `--criterion`, `--apply` writes the owner's two values and what each option costs at them into the draft entry; without them the draft leaves both blank.

## Limits of this evidence

- The worlds were written after the options, D221's worlds and D221's counts were known, to press on what D221 left out. They are not the registered scenarios and nothing says an agent run looks like any of them. The worlds, their rates and their counts of actions were written down before any was drawn, and every one drawn is printed, whatever it showed.
- A prior on a world and the weight of a wrong report are not on record anywhere in this repository. Section 5 gives the prior at which the options cost the same for four weights chosen by this entry's author; it does not say what the owner's are, and the two worlds of a pair are two of many that hand the gate the same tables.
- The trade counts a table, not a width: a right bounded report of any width weighs 1, and a wrong one weighs the same whether the truth is one action or a hundred beyond the interval. Section 3 gives the widths and how far beyond.
- The seeded shares are of 200 tables at one seed; a break-even prior computed from them carries their sampling error and none is printed for it. The exact pair has eight actions, where the latent-class interval behaves as on very small tables.
- The exact part reads the decisions of D221's record and fits nothing; it is exact for those decisions, which are one machine's fits.
- One machine, one kernel, one run. D165 found the registered gate's decision on a 0/0 to depend on the fit's last digits, so the row `lc_gated (registered)` is this machine's on such tables.
- `estimators/stratified.py` and `thinning.py`, which call the gate on tables made from episodes, are not run. The four-witness worlds are two.
- `refuse_tolerant` refuses for a 0/0 only when the model with the 0/0 is well supported by BIC. With many actions it is not, in the family's worlds as drawn here, and then the two options are one rule; the record has one count of actions above D221's and does not say where between the two the 0/0 stops being well supported.
- Which criterion a gate is for is not a number. This page prices each choice under values the owner would have to supply, and does not choose.
