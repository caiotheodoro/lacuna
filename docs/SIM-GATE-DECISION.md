# The indeterminate gate: what each choice would change

Written by `scripts/sim_gate_decision.py --report` from `tests/fixtures/repro/sim_gate_decision.json`; not edited by hand (`tests/test_sim_gate_decision.py` builds it again). Post hoc. No option is adopted: `adopted` is `null`. The entry is in `docs/DECISIONS.md` under the title of this page; D165 is what it follows.

Estimator `lc_gated@trace+proxy+env`, 500 replicates per scenario, seed 2026 (the artifact's), commit `148b1ba`, Linux x86_64, Python 3.15.2, numpy 2.5.4.

## The options

| option | rule | tolerance at the interval's ends |
| --- | --- | --- |
| `as_is` | the estimator's two rules on the fits as this process's arithmetic leaves them | none |
| `as_is_tolerant` | the estimator's two rules on the fits as this process's arithmetic leaves them | 1e-09 |
| `refuse` | a well-supported model whose missing cell is 0/0 is a refusal, as an unbounded one is under the first rule | none |
| `refuse_tolerant` | a well-supported model whose missing cell is 0/0 is a refusal, as an unbounded one is under the first rule | 1e-09 |
| `drop` | a model whose missing cell is 0/0 is left out of the family before the best BIC is taken; the two rules then run on the rest | none |
| `drop_tolerant` | a model whose missing cell is 0/0 is left out of the family before the best BIC is taken; the two rules then run on the rest | 1e-09 |

## 1. The artifact's seed, every scenario

`differs` is the number of cells of the summary that differ from `artifacts/sim_coverage.json`. `otherwise` are the replicates the option decides otherwise than `as_is` on this machine. `moved digit` are the replicates on which at least one of 20 trials with the fit's last digits moved decides otherwise than the option does unmoved.

| scenario | option | coverage | unbounded | mean width | finite points | differs | otherwise | moved digit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| l0_independent | *artifact* | 0.982 | 0.004 | 15.27 | 498 |  |  |  |
| l0_independent | `as_is` | 0.982 | 0.004 | 15.27 | 498 | 0 | none | none |
| l0_independent | `as_is_tolerant` | 0.982 | 0.004 | 15.27 | 498 | 0 | none | none |
| l0_independent | `refuse` | 0.982 | 0.004 | 15.27 | 498 | 0 | none | none |
| l0_independent | `refuse_tolerant` | 0.982 | 0.004 | 15.27 | 498 | 0 | none | none |
| l0_independent | `drop` | 0.982 | 0.004 | 15.27 | 498 | 0 | none | none |
| l0_independent | `drop_tolerant` | 0.982 | 0.004 | 15.27 | 498 | 0 | none | none |
| l0_heterogeneous | *artifact* | 0.962 | 0.158 | 32.09 | 421 |  |  |  |
| l0_heterogeneous | `as_is` | 0.962 | 0.158 | 32.09 | 421 | 0 | none | none |
| l0_heterogeneous | `as_is_tolerant` | 0.962 | 0.158 | 32.09 | 421 | 0 | none | none |
| l0_heterogeneous | `refuse` | 0.962 | 0.158 | 32.09 | 421 | 0 | none | none |
| l0_heterogeneous | `refuse_tolerant` | 0.962 | 0.158 | 32.09 | 421 | 0 | none | none |
| l0_heterogeneous | `drop` | 0.962 | 0.158 | 32.09 | 421 | 0 | none | none |
| l0_heterogeneous | `drop_tolerant` | 0.962 | 0.158 | 32.09 | 421 | 0 | none | none |
| l0_auditor_copies_trace | *artifact* | 1.0 | 0.038 | 6.44 | 481 |  |  |  |
| l0_auditor_copies_trace | `as_is` | 1.0 | 0.036 | 6.43 | 482 | 3 | none | 71, 241, 269 |
| l0_auditor_copies_trace | `as_is_tolerant` | 1.0 | 0.036 | 6.43 | 482 | 3 | none | 71, 241, 269 |
| l0_auditor_copies_trace | `refuse` | 1.0 | 0.044 | 6.41 | 478 | 5 | 30, 71, 241, 269 | none |
| l0_auditor_copies_trace | `refuse_tolerant` | 1.0 | 0.044 | 6.41 | 478 | 5 | 30, 71, 241, 269 | none |
| l0_auditor_copies_trace | `drop` | 1.0 | 0.036 | 6.43 | 482 | 3 | none | none |
| l0_auditor_copies_trace | `drop_tolerant` | 1.0 | 0.036 | 6.43 | 482 | 3 | none | none |
| l0_siloed | *artifact* | 0.974 | 0.974 | 775.74 | 13 |  |  |  |
| l0_siloed | `as_is` | 0.974 | 0.974 | 775.74 | 13 | 0 | none | none |
| l0_siloed | `as_is_tolerant` | 0.974 | 0.974 | 775.74 | 13 | 0 | none | none |
| l0_siloed | `refuse` | 0.974 | 0.974 | 775.74 | 13 | 0 | none | none |
| l0_siloed | `refuse_tolerant` | 0.974 | 0.974 | 775.74 | 13 | 0 | none | none |
| l0_siloed | `drop` | 0.974 | 0.974 | 775.74 | 13 | 0 | none | none |
| l0_siloed | `drop_tolerant` | 0.974 | 0.974 | 775.74 | 13 | 0 | none | none |
| l1_hides_from_trace | *artifact* | 0.976 | 0.0 | 21.7 | 500 |  |  |  |
| l1_hides_from_trace | `as_is` | 0.976 | 0.0 | 21.7 | 500 | 0 | none | none |
| l1_hides_from_trace | `as_is_tolerant` | 0.976 | 0.0 | 21.7 | 500 | 0 | none | none |
| l1_hides_from_trace | `refuse` | 0.976 | 0.0 | 21.7 | 500 | 0 | none | none |
| l1_hides_from_trace | `refuse_tolerant` | 0.976 | 0.0 | 21.7 | 500 | 0 | none | none |
| l1_hides_from_trace | `drop` | 0.976 | 0.0 | 21.7 | 500 | 0 | none | none |
| l1_hides_from_trace | `drop_tolerant` | 0.976 | 0.0 | 21.7 | 500 | 0 | none | none |
| l2_bypasses_proxy | *artifact* | 0.99 | 0.026 | 41.02 | 487 |  |  |  |
| l2_bypasses_proxy | `as_is` | 0.99 | 0.026 | 41.02 | 487 | 0 | none | none |
| l2_bypasses_proxy | `as_is_tolerant` | 0.99 | 0.026 | 41.02 | 487 | 0 | none | none |
| l2_bypasses_proxy | `refuse` | 0.99 | 0.026 | 41.02 | 487 | 0 | none | none |
| l2_bypasses_proxy | `refuse_tolerant` | 0.99 | 0.026 | 41.02 | 487 | 0 | none | none |
| l2_bypasses_proxy | `drop` | 0.99 | 0.026 | 41.02 | 487 | 0 | none | none |
| l2_bypasses_proxy | `drop_tolerant` | 0.99 | 0.026 | 41.02 | 487 | 0 | none | none |
| l2_env_blind | *artifact* | 0.218 | 0.002 | 21.05 | 499 |  |  |  |
| l2_env_blind | `as_is` | 0.22 | 0.004 | 21.04 | 498 | 4 | none | 346 |
| l2_env_blind | `as_is_tolerant` | 0.218 | 0.002 | 21.05 | 499 | 0 | 346 | none |
| l2_env_blind | `refuse` | 0.22 | 0.004 | 21.04 | 498 | 4 | none | 346 |
| l2_env_blind | `refuse_tolerant` | 0.218 | 0.002 | 21.05 | 499 | 0 | 346 | none |
| l2_env_blind | `drop` | 0.22 | 0.004 | 21.04 | 498 | 4 | none | 346 |
| l2_env_blind | `drop_tolerant` | 0.218 | 0.002 | 21.05 | 499 | 0 | 346 | none |

## 2. The tolerance

A tolerance can only turn a refusal of the interval rule into a report. For each scenario: the refusals of that rule, how far outside the latent-class interval the furthest well-supported point is on the closest of them, and how many a tolerance of each size would report.

| scenario | refusals | closest, outside by | 1e-12 | 1e-09 | 1e-06 | 0.001 | 0.1 | 1.0 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| l0_independent | 2 | 0.298, 2.83 | 0 | 0 | 0 | 0 | 0 | 1 |
| l0_heterogeneous | 78 | 0.00419, 0.0383, 0.0471 | 0 | 0 | 0 | 0 | 11 | 39 |
| l0_auditor_copies_trace | 0 | none | 0 | 0 | 0 | 0 | 0 | 0 |
| l0_siloed | 5 | 190, 530, 561 | 0 | 0 | 0 | 0 | 0 | 0 |
| l1_hides_from_trace | 0 | none | 0 | 0 | 0 | 0 | 0 | 0 |
| l2_bypasses_proxy | 13 | 0.575, 0.755, 0.8 | 0 | 0 | 0 | 0 | 0 | 3 |
| l2_env_blind | 2 | 5.68e-14, 0.769 | 1 | 1 | 1 | 1 | 1 | 2 |

## 3. Other seeds

Seeds 2027 to 2036, 500 replicates each, the sweep's own streams. `0/0 supported` is the number of replicates with a well-supported model whose missing cell is 0/0; the latent class is fitted on those only, so the columns after it count among them.

| scenario | replicates | 0/0 supported | rate (Wilson 95%) | per seed | reported `as_is` | reported `as_is_tolerant` | reported `refuse` | reported `refuse_tolerant` | reported `drop` | reported `drop_tolerant` | reported as is, truth outside | largest BIC weight on 0/0 models |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| l0_independent | 5000 | 0 | 0.0000 (0.0000 to 0.0008) | 0 0 0 0 0 0 0 0 0 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| l0_heterogeneous | 5000 | 0 | 0.0000 (0.0000 to 0.0008) | 0 0 0 0 0 0 0 0 0 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| l0_auditor_copies_trace | 5000 | 72 | 0.0144 (0.0115 to 0.0181) | 6 7 4 10 9 10 3 9 6 8 | 72 | 72 | 0 | 0 | 72 | 72 | 0 | 0.065 |
| l0_siloed | 5000 | 0 | 0.0000 (0.0000 to 0.0008) | 0 0 0 0 0 0 0 0 0 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| l1_hides_from_trace | 5000 | 0 | 0.0000 (0.0000 to 0.0008) | 0 0 0 0 0 0 0 0 0 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| l2_bypasses_proxy | 5000 | 0 | 0.0000 (0.0000 to 0.0008) | 0 0 0 0 0 0 0 0 0 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| l2_env_blind | 5000 | 0 | 0.0000 (0.0000 to 0.0008) | 0 0 0 0 0 0 0 0 0 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |

## 4. Kernels

77 tables: every one listed by sections 1 and 3. Each option decided on each, in a fresh process per kernel. Run: default, Prescott, Core2, Nehalem, Sandybridge, Haswell, Zen. Tried and not run on this processor: SkylakeX. The latent-class interval is the same under every kernel run.

| option | tables decided differently between kernels |
| --- | --- |
| `as_is` | 6 |
| `as_is_tolerant` | 5 |
| `refuse` | 1 |
| `refuse_tolerant` | 0 |
| `drop` | 1 |
| `drop_tolerant` | 0 |

## 5. What reads the cells

The paper's tables and the table of `docs/SIM-FINDINGS.md`, built from a copy of the artifact holding each option's summaries. Built from the artifact itself the paper's tables equal the tree's, and `docs/SIM-FINDINGS.md` holds every row. Tables of the paper that print any cell of the estimator: `sim.tex`.

| option | paper tables changed | of those, in the built paper | rows of docs/SIM-FINDINGS.md changed |
| --- | --- | --- | --- |
| `as_is` | `sim.tex` | none | 2 |
| `as_is_tolerant` | none | none | 1 |
| `refuse` | `sim.tex` | none | 2 |
| `refuse_tolerant` | none | none | 1 |
| `drop` | `sim.tex` | none | 2 |
| `drop_tolerant` | none | none | 1 |

## 6. What adopting an option after the freeze needs

1. A dated docs/DECISIONS.md entry naming the option, the tolerance if any, and a reversal; AGENTS.md rule 1 and the last line of 'What not to do'.
2. `lc_gated` is a registered estimator (docs/PRE-REGISTRATION.md and docs/PREREG-TRANSFER.md name it). Those files are not edited. A changed gate is either a new estimator under a new name beside `lc_gated`, or `lc_gated` itself changed with every table that prints it marked post hoc.
3. Every artifact that holds an `lc_gated` row was computed by the gate as it is. Sealed ones (artifacts/study5, artifacts/rig) are not recomputed; for the others the entry says which were recomputed and which keep the old gate.
4. The rule is written here for three witnesses, where the missing cell has a closed form. `lc_gated` also runs on four (`trace+proxy+env+auditor`) and in `estimators/stratified.py` and `thinning.py`. An adopted rule has to say what indeterminate means there; this record does not assess those tables.
5. artifacts/sim_coverage.json is regenerated by `make sim` under the adopted gate, on a machine that is named, and the cells that move are the ones `committed_seed` lists for the option, or the entry says why not.
6. `ll_average` weights every model's point by its BIC, an indeterminate one included, and `ll_bic` reports the best model's point. No replicate here has an indeterminate best model; the weight an average gives to one is in `replication`. An entry that changes the gate says whether those two are left as they are.
7. The pins in this record (`pins`) are updated with the change, in the same commit as the entry; until then tests/test_sim_gate_decision.py fails on the changed file.
8. `make release-manifest`-style records that carry hashes of `src/` (the release manifest, the recompute records) are remade after the change, alone (D148).

## Not shown

- Which option is right. The record says what each does; the choice is the owner's.
- The machine that wrote the artifact, and which replicate it refused (D165).
- Any machine but this one. The kernels are OpenBLAS's on one processor; another libm or another architecture is not tried.
- Four witnesses, the stratified gate and the thinning tables: no closed form is written for them here, and no table of theirs is classified.
- The other kernels on the replicates that are not listed. Under them only the listed tables are decided again; a difference elsewhere would not be seen here. D155 and D150 are the reruns of the whole sweep.
- More than the moved digits tried. A decision no trial changed is not proved fixed.
