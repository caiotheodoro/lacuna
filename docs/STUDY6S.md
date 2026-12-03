# Study 6S: what was found

Written by `scripts/study6s_report.py` from `artifacts/study6s/confirm.json`; every
number below is read from that file. The registration is `docs/PREREG-STUDY6S.md`
(D146); the result is recorded in D148.

**Read this first.** Study 6S was registered and run by an AI assistant; the owner has
not read it. Its sessions are **scripted** (one seeded generator), not a model's. It is
**not** the owner's study 6 and it does not replicate study 5 on model sessions. One
rig, one cloud VM. The kernel's ledger is the truth, stipulated.

Planned runs: 264. Sessions found in more than one run: 0. Planned runs not analysed: 3 (each counts as not covered below; reasons at the end).

## The registered readings

| reading | predicted | found | |
|---|---|---|---|
| `H1_q1_itt` | pass | **pass** | as predicted |
| `H1_q1_block_bootstrap` | pass | **pass** | as predicted |
| `H2_q2_itt` | not shown | **pass** | prediction wrong |
| `H3_q3_manipulation` | achieved | **achieved** | as predicted |
| `H3_q3_itt` | missed | **missed** | as predicted |
| `H4_q0_no_interval_above_truth` | held | **not held** | prediction wrong |

## `ll_sa_hom`, every planned run in the denominator

| condition | what | planned | analysed | covered | Wilson 95% | unbounded | reading |
|---|---|---|---|---|---|---|---|
| q1 | both relays killed together (primary) | 150 | 149 | 144 | 0.915 to 0.982 | 0 | pass |
| q2 | each relay its own outage | 60 | 60 | 60 | 0.940 to 1.000 | 0 | pass |
| q3 | every session at once, outage late (the assumption made false) | 36 | 35 | 18 | 0.345 to 0.655 | 0 | missed |
| q0 | nothing killed (control) | 18 | 17 | 17 | 0.742 to 0.990 | 0 | not shown |

A pass needs the lower end at or above 0.90 and unbounded intervals under 5% of the
planned runs. Eighteen control runs cannot pass and no coverage reading is made on q0.

**H1b.** Resampling blocks of 10 consecutive q1 runs (15 blocks, 10000 draws, seed 20261203): coverage 0.9600, 95% interval 0.9267 to 0.9867, design effect of the blocks 1.042; reading **pass**.

## q3: was the assumption broken, and what happened

Of the actions both telemetry logs lost, the end state showed 0.6223 (3143 of 5051); of the rest, 0.5105 (2802 of 5489). Difference -0.1118, threshold 0.05: **achieved** (the lost are shown more). The `ll_sa_hom` interval was wholly above the true count in 17 of 35 analysed q3 runs.

## q0: the control

17 of 18 runs analysed; the interval was wholly above the true count in 0: **not held**.

## q1: the comparators (H5)

Interval score at 95% is width plus 40 times the miss; lower is better. The sign test
counts runs where one scores lower; p values are Holm-adjusted over the six.

| comparator | covered (it / primary only / comparator only) | coverage p | coverage reading | score: primary lower / comparator lower | score p | score reading | predicted (coverage, score) |
|---|---|---|---|---|---|---|---|
| `chapman_te` | 126 of 149 / 18 / 0 | 2.289e-05 | **primary covers more** | 20 / 129 | 5.202e-20 | **comparator better** | not separated, none |
| `ll_bic` | 121 of 149 / 23 / 0 | 1.192e-06 | **primary covers more** | 32 / 117 | 4.185e-12 | **comparator better** | not separated, none |
| `ll_bic_extended` | 121 of 149 / 23 / 0 | 1.192e-06 | **primary covers more** | 30 / 119 | 3.833e-13 | **comparator better** | not separated, none |
| `ll_independence` | 12 of 149 / 132 / 0 | 2.204e-39 | **primary covers more** | 138 / 11 | 2.517e-28 | **primary better** | primary better, primary better |
| `placebo_width` | 138 of 149 / 6 / 0 | 0.0625 | **not separated** | 10 / 0 | 0.003906 | **primary better** | primary better, primary better |
| `outage_line` | 140 of 149 / 9 / 5 | 0.424 | **not separated** | 83 / 66 | 0.1898 | **not separated** | none, none |

`outage_line` reads the stress schedule and the other runs' true counts, which no
auditor has. `placebo_width` has no estimate in it: the union count plus the primary's
own width. A comparator that reads better here is better here.

## Every estimator, q1

both relays killed together (primary). Mean actions a run 301.68; mean share the union missed 0.0773. Only `ll_sa_hom` and, in q1, the six comparators have a registered reading; the rest is description.

| estimator | role | covered of planned | Wilson 95% | covered of analysed | unbounded | median abs. error |
|---|---|---|---|---|---|---|
| `ll_sa_hom` | primary | 144 of 150 | 0.915 to 0.982 | 144 of 149 | 0 | 5.74 |
| `chapman_te` | comparator | 126 of 150 | 0.773 to 0.890 | 126 of 149 | 0 | 5.93 |
| `ll_independence` | comparator | 12 of 150 | 0.046 to 0.135 | 12 of 149 | 0 | 18.71 |
| `ll_bic` | comparator | 121 of 150 | 0.736 to 0.862 | 121 of 149 | 2 | 5.96 |
| `ll_bic_extended` | comparator | 121 of 150 | 0.736 to 0.862 | 121 of 149 | 0 | 5.95 |
| `placebo_width` | comparator | 138 of 150 | 0.865 to 0.954 | 138 of 149 | 0 | 5.50 |
| `outage_line` | comparator | 140 of 150 | 0.882 to 0.963 | 140 of 149 | 0 | 4.73 |
| `trust_trace` | floor | 0 of 150 | 0.000 to 0.025 | 0 of 149 | 0 | 61.00 |
| `union_count` | floor | 1 of 150 | 0.001 to 0.037 | 1 of 149 | 0 | 24.00 |
| `union_bound` | floor | 149 of 150 | 0.963 to 0.999 | 149 of 149 | 149 | 24.00 |
| `seq_gap_tail` | described only | 27 of 150 | 0.127 to 0.249 | 27 of 149 | 0 | 14.43 |
| `chapman_sa` | described only | 6 of 150 | 0.018 to 0.085 | 6 of 149 | 0 | 50.73 |
| `ll_bic_hom` | described only | 138 of 150 | 0.865 to 0.954 | 138 of 149 | 2 | 5.96 |
| `ll_average` | described only | 137 of 150 | 0.857 to 0.949 | 137 of 149 | 22 | 6.00 |
| `strat_bic` | described only | 136 of 150 | 0.849 to 0.944 | 136 of 149 | 6 | 6.00 |

## Every estimator, q2

each relay its own outage. Mean actions a run 301.68; mean share the union missed 0.058. Only `ll_sa_hom` and, in q1, the six comparators have a registered reading; the rest is description.

| estimator | role | covered of planned | Wilson 95% | covered of analysed | unbounded | median abs. error |
|---|---|---|---|---|---|---|
| `ll_sa_hom` | primary | 60 of 60 | 0.940 to 1.000 | 60 of 60 | 0 | 3.03 |
| `chapman_te` | comparator | 54 of 60 | 0.798 to 0.953 | 54 of 60 | 0 | 3.06 |
| `ll_independence` | comparator | 13 of 60 | 0.131 to 0.336 | 13 of 60 | 0 | 10.21 |
| `ll_bic` | comparator | 51 of 60 | 0.739 to 0.919 | 51 of 60 | 0 | 3.57 |
| `ll_bic_extended` | comparator | 51 of 60 | 0.739 to 0.919 | 51 of 60 | 0 | 3.57 |
| `placebo_width` | comparator | 56 of 60 | 0.841 to 0.974 | 56 of 60 | 0 | 3.75 |
| `outage_line` | comparator | 55 of 60 | 0.819 to 0.964 | 55 of 60 | 0 | 8.62 |
| `trust_trace` | floor | 0 of 60 | 0.000 to 0.060 | 0 of 60 | 0 | 77.50 |
| `union_count` | floor | 7 of 60 | 0.058 to 0.222 | 7 of 60 | 0 | 14.50 |
| `union_bound` | floor | 60 of 60 | 0.940 to 1.000 | 60 of 60 | 60 | 14.50 |
| `seq_gap_tail` | described only | 19 of 60 | 0.213 to 0.442 | 19 of 60 | 0 | 4.67 |
| `chapman_sa` | described only | 5 of 60 | 0.036 to 0.181 | 5 of 60 | 0 | 28.88 |
| `ll_bic_hom` | described only | 58 of 60 | 0.886 to 0.991 | 58 of 60 | 0 | 3.57 |
| `ll_average` | described only | 59 of 60 | 0.911 to 0.997 | 59 of 60 | 19 | 4.00 |
| `strat_bic` | described only | 57 of 60 | 0.863 to 0.983 | 57 of 60 | 2 | 4.00 |

## Every estimator, q3

every session at once, outage late (the assumption made false). Mean actions a run 301.14; mean share the union missed 0.181. Only `ll_sa_hom` and, in q1, the six comparators have a registered reading; the rest is description.

| estimator | role | covered of planned | Wilson 95% | covered of analysed | unbounded | median abs. error |
|---|---|---|---|---|---|---|
| `ll_sa_hom` | primary | 18 of 36 | 0.345 to 0.655 | 18 of 35 | 0 | 31.80 |
| `chapman_te` | comparator | 19 of 36 | 0.370 to 0.680 | 19 of 35 | 0 | 30.70 |
| `ll_independence` | comparator | 2 of 36 | 0.015 to 0.181 | 2 of 35 | 0 | 24.21 |
| `ll_bic` | comparator | 15 of 36 | 0.271 to 0.578 | 15 of 35 | 0 | 37.90 |
| `ll_bic_extended` | comparator | 15 of 36 | 0.271 to 0.578 | 15 of 35 | 0 | 37.90 |
| `placebo_width` | comparator | 30 of 36 | 0.681 to 0.921 | 30 of 35 | 0 | 18.00 |
| `outage_line` | comparator | 31 of 36 | 0.713 to 0.939 | 31 of 35 | 0 | 9.18 |
| `trust_trace` | floor | 0 of 36 | 0.000 to 0.096 | 0 of 35 | 0 | 158.00 |
| `union_count` | floor | 0 of 36 | 0.000 to 0.096 | 0 of 35 | 0 | 54.00 |
| `union_bound` | floor | 35 of 36 | 0.858 to 0.995 | 35 of 35 | 35 | 54.00 |
| `seq_gap_tail` | described only | 4 of 36 | 0.044 to 0.253 | 4 of 35 | 0 | 71.90 |
| `chapman_sa` | described only | 0 of 36 | 0.000 to 0.096 | 0 of 35 | 0 | 140.44 |
| `ll_bic_hom` | described only | 15 of 36 | 0.271 to 0.578 | 15 of 35 | 0 | 37.90 |
| `ll_average` | described only | 29 of 36 | 0.650 to 0.902 | 29 of 35 | 6 | 29.00 |
| `strat_bic` | described only | 20 of 36 | 0.396 to 0.705 | 20 of 35 | 1 | 19.00 |

## Every estimator, q0

nothing killed (control). Mean actions a run 301.06; mean share the union missed 0.0. Only `ll_sa_hom` and, in q1, the six comparators have a registered reading; the rest is description.

| estimator | role | covered of planned | Wilson 95% | covered of analysed | unbounded | median abs. error |
|---|---|---|---|---|---|---|
| `ll_sa_hom` | primary | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `chapman_te` | comparator | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `ll_independence` | comparator | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `ll_bic` | comparator | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `ll_bic_extended` | comparator | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `placebo_width` | comparator | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.50 |
| `outage_line` | comparator | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 17 |  |
| `trust_trace` | floor | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `union_count` | floor | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `union_bound` | floor | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 17 | 0.00 |
| `seq_gap_tail` | described only | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `chapman_sa` | described only | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `ll_bic_hom` | described only | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `ll_average` | described only | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |
| `strat_bic` | described only | 17 of 18 | 0.742 to 0.990 | 17 of 17 | 0 | 0.00 |

## Runs not analysed

- `s6s-q0-013`: integrity: agent-b made a call 0.428 s late (limit 0.25 s)
- `s6s-q1-047`: schedule: kill of otelcol-gw took effect 6.5 s late; schedule: kill of otelcol-node took effect 6.8 s late
- `s6s-q3-021`: integrity: agent-a made a call 0.453 s late (limit 0.25 s)

## What this does not show

- Nothing about model sessions: one generator wrote every session.
- One rig and one machine; four lanes shared one docker daemon.
- The split by lane and by block in the artifact is description, not a test.
- The run folders are not in the tree; `artifacts/study6s/runs-sha256.json` has
  their hashes and `artifacts/study6s/records.json` one record a run.
