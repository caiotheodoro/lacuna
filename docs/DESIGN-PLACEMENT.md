# Design: a registered test of where the interval sits

Status: **design, not a registration. Nothing has been run and nothing here can run
it.** No session is recorded for it, no paid call has been made, no run of the rig was
made for it, and `scripts/placement_design.py` has no driver. This file is not
`docs/PREREG-PLACEMENT.md`: that file would be the frozen text, it does not exist, and
it is created only by a freeze of the kind `docs/DRAFT-PREREG-STUDY6.md` describes.

It was drafted by an AI assistant (D147). The owner has not read it. Every choice marked
**PD** is the owner's and is open; the predictions are blank. AGENTS.md rule 1 applies
from a freeze and not before.

A sentence in this half that has a figure in it defines something (a level, a share, a
count that follows from arithmetic) or points to the generated half below, where each
figure names the artifact it is read from. The figures that read study 5 are post hoc
planning values and no claim about study 5.

## Why

Study 5's criterion counts runs whose interval holds the true count. D129 showed what
that leaves open: an interval of the same width that starts at the union count, with no
estimate in it, held the true count nearly as often, and the registered coverage clause
read on it would also pass. D132 put that beside every quotation of the pass and ended
the paper by naming what a later registration needs: a criterion on where the interval
sits. `docs/DRAFT-PREREG-STUDY6.md` has no such criterion; its P1 is study 5's, word for
word. This design supplies one, as clauses a registration can adopt.

## What "placed" is taken to mean

Everything is measured from a run's union count `u`, the floor every log already gives.
For run `i` write `h` for the true count above the union (the hidden count), and `a`,
`b` for the interval's lower and upper end above the union. A placebo is an interval
that could be written down without the estimate; an interval is placed to the extent it
beats placebos that are given what it is not entitled to credit for. Three placebos,
each taking away one thing:

| | placebo | what it is given | what a win over it shows |
|---|---|---|---|
| PL-A | `[u + c_lo, u + c_hi]`, two constants | the distribution of the hidden count over runs, from calibration runs' true counts, which no auditor has | the interval says something about *this* run |
| PL-B | `[u, u + (b - a)]` | the interval's own width, run by run | where the interval starts adds to how long it is |
| PL-C | the intervals themselves, each moved to another run of its pool | everything but which run an interval belongs to | the same as PL-A, with no constant fitted and no fold |

The comparison is by the interval score of Gneiting and Raftery (2007) at the
interval's nominal level: the width, plus forty times the distance by which the true
count lies outside. It is a proper score for a central interval, it charges for width,
and it is the score D129 reported.

## Estimands

Over the population a run is drawn from (these sessions, this rig, this condition, the
registered doses):

- **PL-A.** The expected difference, per test run, between the constant placebo's score
  and the interval's. The constants are the split-conformal ranks of the calibration
  runs' hidden counts; the lower one is never below zero.
- **PL-B.** The expected difference, per run, between the zero-offset placebo's score
  and the interval's. The two widths are equal, so the difference is zero wherever both
  hold the true count: this estimand lives entirely in the runs where one of them
  misses. That is arithmetic, not a finding, and it is why PL-B is the expensive clause.
- **PL-C.** The expected score of an interval on its own run, minus its expected score
  on another run of the same pool.

Each is a difference in a mean score, in actions, positive when the interval is better.

Reported beside them with no criterion, and named now so that none is invented later:
misses on each side; how many lower ends are above the union count and not above the
true count; the share of the hidden count the lower end certifies; the rank correlation
of the point, the lower end and the width with the hidden count, and of the hidden
count with the dose; PL-A against a constant placebo that knows the dose; every one of
these for `chapman_te`; the floors of AGENTS.md rule 5; and study 5's coverage clause,
which stays what it was.

## Tests and readings (candidates until a freeze)

- PL-A and PL-B: sign flips of the paired differences, one-sided at 0.025. The null is
  that a difference is as likely to have either sign.
- PL-C: permutations of the intervals among the runs of a pool, one-sided at 0.025.
- A clause reads **pass** if its test favours the interval at that level, **missed** if
  it favours the placebo at that level, and **not shown** otherwise: the three readings
  of the earlier studies.
- **Placed** if every clause that carries a verdict passes; **not placed** if any is
  missed; otherwise **not shown**. Requiring all of them needs no correction for
  several tests. Which clauses carry a verdict is PD2.
- Placement and coverage are read separately and neither gates the other. An interval
  can cover and not be placed, which is what D129 describes, and can be placed and not
  cover.
- The draws and their seed are registered. The analysis is one script, hashed at the
  freeze, run once after the seal. `scripts/placement_design.py` holds the candidate
  functions and their tests; it is not that script.

## Randomization

Three things are dealt before any run, by `assign`, from the plan and a registered seed
and from nothing a run produces; the registration holds the hash of the result.

1. **Fold.** Inside each pool, a registered share of runs is calibration and the rest
   test. Calibration runs give the constant placebo its constants and are not in PL-A's
   test. A constant placebo set on the runs it is scored on would be fitted to them.
2. **Dose.** The outage length is dealt, in registered levels, in blocks that hold every
   level once in each slot. The estimator never reads the schedule. The dose is what
   makes the hidden count differ between runs for a reason the experimenter controls,
   so that "the interval follows the hidden count" is a statement about an assignment
   and not only about which sessions a run happened to replay. Whether the levels are
   dealt, or drawn as study 5's `s1` draws them, is PD4.
3. **Order.** Runs are made in the plan's order, which interleaves pools; fold and dose
   are independent of it by construction.

Sessions are disjoint between runs, as study 6's tooling already enforces
(`scripts/study6_runs.py`). Without that a run is not the unit and neither sign flips
nor permutations of runs mean what they say.

Nobody is blind in the usual sense, since there is one operator. What stands in for it:
the estimator has no access to the ledger, the dose or the fold; the scorer writes the
true count into a row only after the folders are sealed; and a stop rule voids the
verdicts if a ledger is read before that.

## Power

The generated half gives, for each clause and number of runs, the share of simulated
studies in which the clause would pass, drawing runs with replacement from study 5's
analysed `s1` runs, and the same when a share of the intervals is made to carry nothing
about its run. Read it with three things in mind. It assumes a later study's runs look
like study 5's. Its effect sizes come from the runs that raised the question, which
flatters them. And study 5's runs share sessions, so they are worth fewer than their
number. PL-C's row with every interval moved is the size of its test, there to show the
test holds its level; `tests/test_placement_design.py` holds the sign flips to theirs.

The constant placebo has no upper end with fewer than 39 calibration runs (the rank
`ceil(40 m / 41)` must exist), so the number of runs times the calibration share must
reach 39, and a placebo that knows the dose needs 39 in every level.

## How this can fail, and what is done about each

1. **The placebo is fitted to the runs it is scored on.** Folds, dealt before the runs.
2. **Width alone follows the hidden count.** A wider interval where more is lost beats a
   constant placebo and a moved interval without its location being worth anything.
   PL-A and PL-C cannot tell; PL-B is the clause that can, and it is the one with the
   least power. A registration that drops PL-B for cost claims "says something about
   this run" and not "is placed".
3. **PL-B is decided by a handful of runs.** Its differences are zero except where an
   interval misses. The number of runs that differ is reported with the reading, and a
   pass on few such runs is to be worded as that.
4. **The dose explains everything.** If the hidden count is fixed by the outage length,
   an auditor who knew the outage would not need the estimator. The dose-aware constant
   placebo is reported for this, with no criterion unless PD5 gives it one. On study
   5's runs, split in two by outage length, that placebo is beaten by less than the one
   that does not know the dose (generated half).
5. **Shared sessions, or drift in time.** Disjoint sessions remove the first. The second
   is not removed: the differences by tenth of the sequence are reported, no claim is
   made about a tenth.
6. **Runs set aside are not a random subset.** They were bunched in time in study 5.
   Beside each clause, with no criterion: the same statistic with every set-aside run
   that left a full record put back.
7. **An interval with no upper end** has an infinite score. PD10 fixes what it scores
   before the runs; the candidate is that it loses to the placebo by the largest
   difference seen among the condition's bounded runs, and that a clause is not read if
   the share of such intervals reaches study 5's cap.
8. **Little is hidden.** Where runs hide almost nothing, every interval that starts at
   the union is near perfect and the estimate has nothing to add; study 5's second
   stressed condition is the example. Study 5's "not exercised" gate applies to the
   placement clauses as it does to coverage.
9. **The union count is itself wrong.** A row whose true count is below its union count
   is refused (`row_problems`): the linkage or the ledger is at fault and nothing is
   scored from it.
10. **The criteria were chosen knowing study 5.** They were. That is why they are for new
    runs, why the planning values are labelled post hoc, and why study 5's verdict is
    not reread under them.
11. **Flexibility after the fact.** Alpha, level, draws, seeds, clauses, placebos and the
    verdict rule are in the registration file and the analysis script is hashed in it.
12. **One rig, one task mix, one provider.** A pass is about these sessions. Nothing
    here widens that.
13. **The dose alone earns "placed".** On made-up runs, an interval that reads the
    outage length a run was dealt and nothing the run produced passes PL-A, PL-B and
    PL-C as worded above (`docs/PLACEMENT-REFUTATION.md`, D157). The outage is in the
    logs, so an estimator can read it. Moving intervals only between runs dealt the
    same level is a permutation test that such an interval cannot pass; it needs the
    levels dealt (PD4) and is PD12. Setting the constant placebo inside a level (PD5)
    does not do the same: a constant that is better tuned than the placebo's passes it.
14. **A pass of PL-A or PL-B is not a statement about the mean.** The estimands are
    expected differences; the sign flips test symmetry. Differences that are small and
    for the interval often and large and against it rarely pass far above the level
    with an expected difference of zero or below. PL-B's differences have that shape
    by construction. What a pass is worded as is PD11; the largest single difference
    against the interval is reported beside every reading.
15. **PL-B has a floor before it has power.** It cannot read "pass" or "missed" with
    fewer than a fixed number of runs in which the two intervals differ, whatever the
    intervals are. A good interval that seldom misses makes few such runs. The count
    and the runs it takes are in the refutation's generated half; the gate is PD13.
16. **A constant passes PL-B.** Where most runs hide a good deal, one pair of ends for
    every run beats the same width hung on the union count. PL-B says where an
    interval starts is worth something, not that it follows the run; that is PL-C's
    part, and it is why "placed" needs more than one clause (PD2).

## Stop rules

The number of runs is fixed in advance. There is no look at an interval, a true count
or a score before the seal, so there is no rule that stops for success or for futility
and no spending of alpha across looks. The sequence ends, pauses or is voided on
counts and clocks alone; the rules, their order and worked cases are in the generated
half and in `stop_reading`. A run set aside is not replaced and no run is added, as in
study 5.

## What a registration still needs

- The owner's answers to PD1 to PD13, each with a decision entry, and the predictions.
- If PD4 deals dose levels: a schedule in the driver that takes the outage length from
  the assignment. `rig/` is not edited for it; the schedules are in `src/lacuna/rig/`.
- The analysis script and the scorer that writes the rows, with tests, reviewed and
  refuted as study 5's were.
- A pilot on scripted sessions, which costs nothing, to see that rows validate.
- The freeze: `docs/PREREG-PLACEMENT.md`, `artifacts/placement/registered.json`, a
  signed tag pushed before the first paid call, and a deposit outside GitHub (D74, D90).

`registration_problems` lists what a file at that path lacks; the generated half prints
it for the tree as it is.

## The refutation

`docs/PLACEMENT-REFUTATION.md` (D157) attacks these clauses on made-up runs: no study
is read and nothing is run. What it found is failure modes 13 to 16 above and the
decisions PD11 to PD13. It changes no clause; the clauses are candidates and the
choices are the owner's.

## Not here

No run. No verdict. No change to an estimator, to study 5's reading or to
`docs/DRAFT-PREREG-STUDY6.md`. The placebos are not estimators and are not proposed as
ones: two of them use true counts.

<!-- generated by scripts/placement_design.py: begin -->

Everything from here to the end marker is written by `scripts/placement_design.py`
from `artifacts/placement/design.json`. Do not edit it by hand: the test fails.

## Planning values from study 5 (post hoc, no criterion)

The candidate statistics on the analysed runs of study 5. Post hoc; no criterion; the runs share sessions, so a p-value here is a description and its reading is what the clause would say, not a verdict. Study 5 dealt no folds: PL-A is read over random splits.

| condition | interval | runs | mean score | ends below | starts above | lower end above union | share certified (median) |
|---|---|---|---|---|---|---|---|
| s1 | `ll_sa_hom` | 277 | 36.09 | 7 | 1 | 232 | 0.322 |
| s1 | `chapman_te` | 277 | 39.49 | 26 | 1 | 232 | 0.36 |
| s2 | `ll_sa_hom` | 51 | 18.745 | 1 | 1 | 23 | 0.163 |
| s2 | `chapman_te` | 51 | 19.386 | 2 | 1 | 26 | 0.167 |

PL-B, against the zero-offset placebo of the run's own width. A positive mean favours
the interval; the two differ only in runs where one of them misses.

| condition | interval | runs | mean difference | sd | runs that differ | interval better | placebo better | p | would read |
|---|---|---|---|---|---|---|---|---|---|
| s1 | `ll_sa_hom` | 277 | 5.776 | 47.562 | 13 | 12 | 1 | 0.0218 | pass |
| s1 | `chapman_te` | 277 | 55.616 | 118.962 | 84 | 83 | 1 | 0.0001 | pass |
| s2 | `ll_sa_hom` | 51 | -2.353 | 16.803 | 1 | 0 | 1 | 1.0 | not shown |
| s2 | `chapman_te` | 51 | -1.053 | 32.26 | 4 | 3 | 1 | 0.5649 | not shown |

PL-A, against the constant placebo, over random splits (study 5 dealt no folds). A
condition with too few runs for a bounded placebo has no row.

| condition | interval | calibration runs | test runs | mean difference | least to most | mean sd | placebo width | splits reading pass | mean difference, placebo knows which half of the outage lengths |
|---|---|---|---|---|---|---|---|---|---|
| s1 | `ll_sa_hom` | 92 | 185 | 18.203 | 14.0 to 26.216 | 43.833 | 49.865 | 200 of 200 | 6.771 |
| s1 | `chapman_te` | 92 | 185 | 14.999 | 7.523 to 26.069 | 62.633 | 49.575 | 193 of 200 | 3.508 |

PL-C, the intervals moved between runs of a pool.

| condition | interval | runs | score as made | score moved | p | would read |
|---|---|---|---|---|---|---|
| s1 | `ll_sa_hom` | 277 | 36.09 | 239.865 | 0.0001 | pass |
| s1 | `chapman_te` | 277 | 39.49 | 291.107 | 0.0001 | pass |
| s2 | `ll_sa_hom` | 51 | 18.745 | 128.215 | 0.0001 | pass |
| s2 | `chapman_te` | 51 | 19.386 | 153.698 | 0.0001 | pass |

What tracks the hidden count (rank correlation), and what the dose does.

| condition | interval | point | lower end | width | outage length (no interval) |
|---|---|---|---|---|---|
| s1 | `ll_sa_hom` | 0.883 | 0.874 | 0.888 | 0.831 |
| s1 | `chapman_te` | 0.883 | 0.884 | 0.879 | 0.831 |
| s2 | `ll_sa_hom` | 0.875 | 0.759 | 0.855 | 0.129 |
| s2 | `chapman_te` | 0.876 | 0.819 | 0.874 | 0.129 |

## The chance a clause passes, by number of runs

The share of simulated studies in which a clause reads 'pass'. A simulated study draws its runs with replacement from the analysed `s1` runs of study 5 and tests `ll_sa_hom` at one-sided 0.025. It assumes a later study's runs look like study 5's, which is the thing not known, and the values that set the effect come from the runs that raised the question, which flatters them. A share of the intervals is made to add nothing: replaced by the placebo itself for PL-A and PL-B, by another run's interval for PL-C. At a share of 1 PL-C's row is the size of its test and is to be at or below the level; for PL-A and PL-B every difference is then zero and the clause cannot pass.

300 simulated studies a cell, 199 draws inside each; a cell's Monte Carlo standard error is at most 0.029.

| clause | share of intervals adding nothing | 100 | 150 | 200 | 300 | 400 | 600 |
|---|---|---|---|---|---|---|---|
| PL-A | 0.0 |  | 0.94 | 0.98 | 0.993 | 1.0 | 1.0 |
| PL-A | 0.5 |  | 0.83 | 0.897 | 0.953 | 0.943 | 0.997 |
| PL-B | 0.0 | 0.2 | 0.397 | 0.563 | 0.55 | 0.693 | 0.81 |
| PL-B | 0.5 | 0.013 | 0.12 | 0.2 | 0.447 | 0.453 | 0.597 |
| PL-C | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| PL-C | 0.5 | 0.947 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| PL-C | 1.0 | 0.023 | 0.017 | 0.013 | 0.013 | 0.033 | 0.033 |

Fewest runs on the grid at which the chance is at or above 0.8:

| clause and share adding nothing | runs |
|---|---|
| PL-A at 0.0 | 150 |
| PL-A at 0.5 | 150 |
| PL-B at 0.0 | 600 |
| PL-B at 0.5 | none on the grid |
| PL-C at 0.0 | 100 |
| PL-C at 0.5 | 100 |

## Randomization of a placeholder plan

The fold and dose level of each run of a placeholder plan (study 6's `r1` alone, at its placeholder count), dealt by `assign` from the plan and a seed. The count, the levels and the share are candidates (PD3, PD4).

- runs: 300; seed 7; calibration 1 in 3; levels 15, 25, 35, 45 s
- by fold: 102 calibration, 198 test
- runs in a cell of pool, fold and level: 8 to 18
- assignment sha256: `4b39d4879b9643613b5ab50aef7348219070ef64d306d6345a02c15838fa651e`

## Schema

A run's row:

| field | type | what |
|---|---|---|
| `run` | str | the run's name in the plan |
| `condition` | str | the condition it was made under |
| `pool` | str | the pool its sessions came from |
| `fold` | str | 'calibration' or 'test', as the registered assignment has it |
| `dose_s` | float | the outage length the registered assignment dealt it |
| `outage_s` | float | the outage length the driver recorded |
| `set_aside` | list | reasons the run is out of every test; empty if it is in |
| `union_count` | int | actions in at least one log |
| `truth` | int | actions in the kernel's ledger, written by the scorer after the seal |
| `intervals` | dict | estimator -> {point, lo, hi, bounded}, made without the ledger |
| `sessions_sha256` | str | the hash of the run's sessions file |

`artifacts/placement/registered.json`:

| key | what |
|---|---|
| `prereg_sha256` | the hash of the frozen docs/PREREG-PLACEMENT.md |
| `analysis_sha256` | the hash of the analysis script, written before the freeze |
| `assignment_sha256` | the hash of the fold and dose assignment of every planned run |
| `assign_seed` | the seed of that assignment |
| `plan_runs` | how many runs are planned |
| `clauses` | which of PL-A, PL-B, PL-C carry a verdict |
| `alpha_interval` | the score's alpha |
| `alpha_test` | the one-sided level of each clause |
| `draws` | sign flips and permutations |
| `test_seed` | the seed of those draws |
| `stop` | the stop rules' thresholds |
| `decisions` | PD1 to PD13, each with the owner's answer and its decision entry |
| `predictions` | the owner's prediction for each clause that carries a verdict |
| `tag` | the signed tag on the registered commit |

`artifacts/placement/confirm.json`:

| key | what |
|---|---|
| `registered_sha256` | the hash of artifacts/placement/registered.json |
| `rows_sha256` | the hash of the sealed rows |
| `stopped` | the stop rule that ended the sequence |
| `gates` | runs made, set aside by reason, test and calibration runs left, underpowered |
| `coverage` | P1's two clauses, as study 5 reads them, beside the placement clauses |
| `clauses` | per clause: runs, mean difference or made and moved scores, both p-values, reading |
| `beside` | with no criterion: misses by side, lower ends above the union count, the share of the hidden count the lower end certifies, rank correlations with dose and hidden count, the floors |
| `placed` | 'placed', 'not shown' or 'not placed', by the registered rule over the clauses |

## Stop rules, in the order they are read

| reads | when |
|---|---|
| `halt: truth read` | the ledger of any run was read before the seal: no verdict; whatever is computed is exploratory |
| `halt: hashes` | the registered text, analysis, assignment, driver or lock file is not what was registered: no run is made until it is |
| `seal: complete` | every planned run is made or set aside |
| `seal: budget` | the registered spend cap is reached |
| `seal: deadline` | the registered last day is reached |
| `seal: cannot be powered` | even if every run still to make is kept, fewer test runs are left than a verdict needs: the sequence ends and the clauses read 'underpowered' |
| `pause: set aside` | past the first runs, the share set aside is above the registered share: the machine is looked at, nothing under src, rig, scripts or uv.lock is touched, the same command resumes, and no run is replaced |
| `continue` | none of the above |

Candidate thresholds (PD9): the sequence may pause once 20 runs are made and more than 0.15 of them are set aside; a verdict needs 100 test runs left.

| case | reads |
|---|---|
| as planned, part way | `continue` |
| a ledger was opened | `halt: truth read` |
| the driver changed | `halt: hashes` |
| every run made | `seal: complete` |
| the cap is reached | `seal: budget` |
| the last day | `seal: deadline` |
| too many test runs set aside for a verdict | `seal: cannot be powered` |
| a bad stretch | `pause: set aside` |
| a bad stretch, looked at and cleared | `continue` |

## Owner decisions, all open

| decision | question | answer |
|---|---|---|
| PD1 | Where the criteria live: clauses added to study 6's `r1`, or a study of their own with its own runs. |  |
| PD2 | Which of PL-A, PL-B and PL-C carry a verdict, and whether 'placed' needs all of them. |  |
| PD3 | The number of runs, and the share dealt to calibration. |  |
| PD4 | The dose: the outage length drawn as study 5's `s1` draws it, or dealt in fixed levels (which needs a schedule the driver does not have). |  |
| PD5 | Whether the constant placebo may know a run's dose level. |  |
| PD6 | The score's alpha, the level of each clause, the number of draws and the seeds. |  |
| PD7 | The intervals under test: `ll_sa_hom` alone, or `chapman_te` beside it with a criterion of its own. |  |
| PD8 | The owner's predictions, one for each clause that carries a verdict. |  |
| PD9 | The stop rules' thresholds: the spend cap, the deadline, the share of runs set aside at which the sequence pauses, the fewest test runs a verdict needs. |  |
| PD10 | What an interval with no upper end scores. |  |
| PD11 | What a pass of PL-A or PL-B is worded as: the sign flips test that a difference is as likely to have either sign, not that its expected value is zero, and the two come apart where losses are rare and large (`docs/PLACEMENT-REFUTATION.md`). |  |
| PD12 | Whether PL-C moves intervals only between runs dealt the same dose level, which needs the levels of PD4; moved across levels, an interval that reads the dose and nothing else passes. |  |
| PD13 | The fewest runs in which the interval and the zero-offset placebo must differ for PL-B to be read at all, below which it reads 'not exercised'. |  |

## What blocks a registration

- no registration: artifacts/placement/registered.json does not exist

<!-- generated by scripts/placement_design.py: end -->
