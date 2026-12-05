# Study 7S: results

Written by `scripts/study7s_report.py` from `artifacts/study7s/confirm.json`; do not
edit by hand. The registration is `docs/PREREG-STUDY7S.md`, written by an AI
assistant and not read by the owner. Sessions are scripted: no model was called.
The check and the two rules were designed on study 6S's runs; these runs were made
after they were fixed, on seeds no earlier run used, and were read once.

## Runs

| condition | what | planned | analysed |
|---|---|---|---|
| q1 | both relays killed together (where study 6S passed) | 60 | 54 |
| q3 | every session at once, outage late (the assumption made false) | 36 | 33 |

Runs not analysed: 9.
- `s7s-q1-008`: schedule: kill of otelcol-gw took effect 41.9 s late; schedule: kill of otelcol-node took effect 42.6 s late; schedule: start of otelcol-gw took effect 27.7 s late; schedule: start of otelcol-node took effect 28.3 s late; integrity: agent-a made a call 0.919 s late (limit 0.25 s)
- `s7s-q1-009`: schedule: kill of otelcol-gw took effect 11.6 s late; schedule: kill of otelcol-node took effect 12.1 s late
- `s7s-q1-014`: schedule: start of otelcol-gw took effect 6.4 s late; schedule: start of otelcol-node took effect 6.9 s late
- `s7s-q1-015`: schedule: kill of otelcol-gw took effect 16.9 s late; schedule: kill of otelcol-node took effect 17.6 s late
- `s7s-q1-028`: schedule: kill of otelcol-gw took effect 5.6 s late; schedule: kill of otelcol-node took effect 5.9 s late
- `s7s-q1-031`: schedule: kill of otelcol-gw took effect 8.1 s late; schedule: kill of otelcol-node took effect 8.5 s late
- `s7s-q3-004`: schedule: kill of otelcol-gw took effect 8.8 s late; schedule: kill of otelcol-node took effect 9.1 s late
- `s7s-q3-005`: schedule: kill of otelcol-gw took effect 6.5 s late; schedule: kill of otelcol-node took effect 6.8 s late
- `s7s-q3-012`: schedule: kill of otelcol-gw took effect 5.1 s late; schedule: kill of otelcol-node took effect 5.6 s late

## Readings against the predictions

| reading | predicted | found | prediction |
|---|---|---|---|
| H1_q1_replication | replicated | **not replicated** | wrong |
| H1_q1_itt_alone | not shown | **not shown** | held |
| H2_q3_manipulation | achieved | **achieved** | held |
| H2_q3_itt | missed | **missed** | held |
| D1_check_quiet_on_q1 | quiet | **quiet** | held |
| D2_check_fires_more_on_q3 | separates the conditions | **separates the conditions** | held |
| D3_check_tells_missed_runs_within_q3 | does not tell them | **does not tell them** | held |
| D4_gate_on_q3 | does not repair | **does not repair** | held |
| R, q1 interval score against `rule_ratio` | primary better | **primary better** | held |
| R, q1 interval score against `rule_add` | primary better | **primary better** | held |

## Tests with a p, one Holm correction over all of them

| test | p | corrected p | below 0.05 |
|---|---|---|---|
| D2_check_fires_more_on_q3_than_q1 | 2.71e-08 | 1.63e-07 | yes |
| D3_within_q3_fired_runs_miss_more | 1 | 1 | no |
| R_q1_coverage_rule_add | 1 | 1 | no |
| R_q1_coverage_rule_ratio | 1 | 1 | no |
| R_q1_interval_score_rule_add | 3.39e-06 | 1.35e-05 | yes |
| R_q1_interval_score_rule_ratio | 7.29e-07 | 3.64e-06 | yes |

## The replication did not hold, and why the count fell short

`ll_sa_hom` covered 51 of the 60 planned q1 runs; the
registered reading needed 54. Runs not analysed count as not covered:
6 q1 runs were set aside by the registered rules (a
kill or a start more than 5 s late, or the driver's own integrity check), all of
them events of a shared machine and none decided after seeing an estimate. Among
the 54 analysed, `ll_sa_hom` covered 51 (Wilson
0.8489 to 0.9809). That figure is description. It is
not the registered reading, it does not rescue it, and its lower end is below 0.90.
The registered reading stands: not replicated.

## q1: both relays killed together (where study 6S passed)

Hidden actions per analysed run: median 21, most 61. The end state showed 0.5407 of the actions both logs lost and 0.5625 of the rest (manipulation: not achieved). `ll_sa_hom`'s interval was wholly above the truth in 2 of 54 analysed runs.

Coverage is over the planned runs; a run not analysed is not covered. Scores are
over analysed runs with a bounded interval (width plus 40 times the miss; lower
is better).

| name | role | covered | Wilson 95% | no upper end | median width | mean score | median score | unscored |
|---|---|---|---|---|---|---|---|---|
| `chapman_te` | described | 46 of 60 | 0.6456 to 0.8556 | 0 | 25.917 | 53.283 | 26.858 | 0 |
| `ll_bic` | described | 47 of 60 | 0.6638 to 0.8688 | 0 | 25.5 | 65.667 | 26 | 0 |
| `ll_bic_extended` | described | 47 of 60 | 0.6638 to 0.8688 | 0 | 25.5 | 65.667 | 26 | 0 |
| `ll_independence` | described | 5 of 60 | 0.0361 to 0.1807 | 0 | 7 | 576.185 | 549.5 | 0 |
| `ll_sa_hom` | primary | 51 of 60 | 0.7389 to 0.9190 | 0 | 33 | 43.611 | 33 | 0 |
| `ll_sa_hom_gated` | primary behind the check | 51 of 60 | 0.7389 to 0.9190 | 4 | 33.5 | 44.56 | 33.5 | 4 |
| `outage_line` | described | 51 of 60 | 0.7389 to 0.9190 | 0 | 30.967 | 54.707 | 31.005 | 0 |
| `placebo_width` | described | 51 of 60 | 0.7389 to 0.9190 | 0 | 33 | 51.019 | 33 | 0 |
| `rule_add` | rule, no estimator | 50 of 60 | 0.7197 to 0.9069 | 0 | 50 | 70 | 50 | 0 |
| `rule_ratio` | rule, no estimator | 50 of 60 | 0.7197 to 0.9069 | 0 | 56 | 78.607 | 57.1 | 0 |
| `trust_trace` | floor | 0 of 60 | 0.0000 to 0.0602 | 0 | 0 | 2267.41 | 2260 | 0 |
| `union_bound` | floor | 54 of 60 | 0.7985 to 0.9534 | 54 | none | none | none | 54 |
| `union_count` | floor | 0 of 60 | 0.0000 to 0.0602 | 0 | 0 | 907.407 | 840 | 0 |

**The check.** Fired on 4 of 54 analysed runs (0.0741; Wilson 0.0292 to 0.1755); had nothing to compare on 0. `ll_sa_hom` missed 0 of the 4 runs where it fired and 3 of the 50 where it did not. On study 6S's q1, post hoc, it fired on 12 of 149.

**The gate.** Refused 4 of 54; of the 50 it answered, 47 covered (Wilson 0.8378 to 0.9794): does not repair.

**The primary against the rules, run by run.**

| rule | primary scores lower | rule scores lower | ties | only primary covers | only rule covers |
|---|---|---|---|---|---|
| `rule_add` | 44 | 10 | 0 | 3 | 2 |
| `rule_ratio` | 45 | 9 | 0 | 3 | 2 |

## q3: every session at once, outage late (the assumption made false)

Hidden actions per analysed run: median 50, most 85. The end state showed 0.6278 of the actions both logs lost and 0.5112 of the rest (manipulation: achieved). `ll_sa_hom`'s interval was wholly above the truth in 18 of 33 analysed runs.

Coverage is over the planned runs; a run not analysed is not covered. Scores are
over analysed runs with a bounded interval (width plus 40 times the miss; lower
is better).

| name | role | covered | Wilson 95% | no upper end | median width | mean score | median score | unscored |
|---|---|---|---|---|---|---|---|---|
| `chapman_te` | described | 17 of 36 | 0.3199 to 0.6299 | 0 | 75.959 | 396.829 | 105.064 | 0 |
| `ll_bic` | described | 7 of 36 | 0.0975 to 0.3503 | 0 | 61 | 770.242 | 663 | 0 |
| `ll_bic_extended` | described | 7 of 36 | 0.0975 to 0.3503 | 0 | 61 | 770.242 | 663 | 0 |
| `ll_independence` | described | 9 of 36 | 0.1375 to 0.4107 | 0 | 26 | 419.121 | 342 | 0 |
| `ll_sa_hom` | primary | 15 of 36 | 0.2714 to 0.5780 | 0 | 78 | 530.788 | 209 | 0 |
| `ll_sa_hom_gated` | primary behind the check | 22 of 36 | 0.4486 to 0.7522 | 21 | 87 | 881.417 | 817 | 21 |
| `outage_line` | described | 31 of 36 | 0.7134 to 0.9392 | 0 | 51.147 | 78.287 | 51.177 | 0 |
| `placebo_width` | described | 25 of 36 | 0.5314 to 0.8200 | 0 | 78 | 133.212 | 89 | 0 |
| `rule_add` | rule, no estimator | 17 of 36 | 0.3199 to 0.6299 | 0 | 50 | 363.939 | 50 | 0 |
| `rule_ratio` | rule, no estimator | 17 of 36 | 0.3199 to 0.6299 | 0 | 50.8 | 425.661 | 55 | 0 |
| `trust_trace` | floor | 0 of 36 | 0.0000 to 0.0964 | 0 | 0 | 6353.94 | 6480 | 0 |
| `union_bound` | floor | 33 of 36 | 0.7817 to 0.9713 | 33 | none | none | none | 33 |
| `union_count` | floor | 0 of 36 | 0.0000 to 0.0964 | 0 | 0 | 2078.79 | 2000 | 0 |

**The check.** Fired on 21 of 33 analysed runs (0.6364; Wilson 0.4662 to 0.7781); had nothing to compare on 0. `ll_sa_hom` missed 7 of the 21 runs where it fired and 11 of the 12 where it did not. On study 6S's q3, post hoc, it fired on 20 of 35.

**The gate.** Refused 21 of 33; of the 12 it answered, 1 covered (Wilson 0.0149 to 0.3539): does not repair.

**The primary against the rules, run by run.**

| rule | primary scores lower | rule scores lower | ties | only primary covers | only rule covers |
|---|---|---|---|---|---|
| `rule_add` | 16 | 17 | 0 | 9 | 11 |
| `rule_ratio` | 16 | 17 | 0 | 9 | 11 |

## What this does and does not show

- Scripted sessions, one generator, one rig, one machine, the stress schedules of
  study 6S. Nothing here is about a model's sessions or an agent that hides work.
- The check compares actions a log recorded. It cannot see whether the end state
  shows the actions no log recorded as often. Read D3 and D4 before relying on it.
- **A quiet check is not reassurance.** On q3 `ll_sa_hom` missed 11 of the 12 runs where the check was quiet
  and 7 of the 21 where it fired. The check tells
  the two conditions apart; within the broken condition it does not find the misses.
- **The rules that use no estimator cover as often on q1** (50 and 50 against 51 of 60). What
  the estimator adds there is a narrower interval, not coverage.
- **On q3 the outage line, which uses knowledge of the rig, covered 31 of 36** against the primary's 15. It is
  described here, not tested.
- One assistant wrote the check, the rules, the predictions and the analysis and
  made the runs. The owner has not read any of it.
- The by-lane and by-block splits in the artifact are description, not tests.
