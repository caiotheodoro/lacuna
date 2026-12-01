# The placement design, attacked on made-up runs

Status: **design tooling, not a result, and not a registration. Nothing has been run
and no study is read.** Every "run" on this page is a row of whole numbers drawn from a
seed by `scripts/placement_refutation.py`. No run of the rig, no session, no paid call,
and no interval, count or log of study 5 or of any other study enters it. The figures
are properties of the candidate tests of `docs/DESIGN-PLACEMENT.md` on such rows. They
say nothing about `ll_sa_hom`, about any other estimator or about any verdict.

It was written by an AI assistant (D157). The owner has not read it. D147 listed "no
refutation of the design" under what was not done; this is one, by the design's own
author's successor and not by a second reader, which is a weaker thing.

The half above the marker is written by hand and states no measured number: a figure
in it is a level the design defines. The half below is generated, and each statement
here that leans on it is held to the artifact by `tests/test_placement_refutation.py`.

## What was attacked

The design calls an interval placed if it beats three placebos by interval score:
PL-A, a constant interval set on calibration runs; PL-B, the run's own width hung on
the union count; PL-C, the intervals moved between runs of a pool. PL-A and PL-B are
read by sign flips of paired differences and PL-C by permutation, each one-sided at
0.025, and "placed" needs every clause that carries a verdict.

Four questions were put to that wording.

1. The estimands of PL-A and PL-B are expected differences. Do sign flips test them?
2. PL-B's differences are zero wherever both intervals hold the count. How many runs
   must differ before it can be read, and how many runs does that take?
3. What does an interval pass that knows the outage length a run was dealt and nothing
   else about the run?
4. What do the sign flips do if runs are not the unit?

## What came out

**1. A pass of PL-A or PL-B is not a statement about the expected difference.** Sign
flips test that a difference is as likely to have either sign. Where the interval wins
a little in most runs and loses a great deal in a few, the expected difference can be
zero, or below zero, and the clause still reads "pass" in a large share of studies: in
any study that happens to hold none of the rare runs, every difference is for the
interval. The share is far above the level in the generated table wherever such a
study is likely. Sign flips are a test of the mean only in the limit of many runs, and
the table shows how far the design's numbers of runs are from that limit when losses
are rare. On the symmetric
control the test holds its level, as the design's own test already showed with heavy
tails. PL-B's differences have the bad shape by construction: zero where both hold the
count, and forty times a distance where one misses.

This is a property of the wording, not a flaw in the arithmetic. What follows for a
registration: the null of PL-A and PL-B is stated as symmetry, a pass is worded as "the
differences lean to the interval" and not as "the interval scores better on average",
and the largest single difference against the interval is printed beside the reading.
No test is offered here that does hold its level for the mean of differences this
skewed at these numbers of runs; one that claims to would need its own attack.

**2. PL-B has a floor that no interval can get under.** With every differing run for
the interval, the exact p-value is one in two to the number of such runs, whatever
their sizes. So below a fixed number of differing runs the clause cannot read "pass",
and by the same count cannot read "missed". Each differing run that goes the other way
raises the number. The generated half gives the count, and the fewest runs at which
that many differ with the design's target chance, by how often a run differs. An
interval that misses seldom, and whose placebo misses seldom, differs seldom: the
better the interval covers, the less PL-B can say about it. The design's failure mode
3 said PL-B is decided by a handful of runs; this is how small the handful can be and
what it costs. A registration fixes the fewest differing runs at which PL-B is read
and calls it "not exercised" below that.

**3. The dose alone earns "placed" as the design words it.** In a made-up study where
the hidden count grows with a dealt outage length, an interval with one pair of ends
for each level, which reads the level and nothing the run produced, passes PL-A, PL-B
and PL-C together in most simulated studies. The design saw the danger (its failure
mode 4) and reports a placebo that knows the dose with no criterion. Two candidate
clauses that condition on the level were tried:

- PL-C with intervals moved only between runs dealt the same level. An interval that
  is the same for every run of a level is unchanged by such a move, so it cannot pass,
  exactly and not on average. An interval that follows the run still passes.
- PL-A with the constant placebo set inside each level. This one does **not** close
  the gap: the dose-only interval passes it well above the level. Its ends were set
  on many draws of the made-up world and are better tuned than a placebo set on a few
  dozen calibration runs, and a small steady gain with rare large losses is the shape
  of point 1.

The same table shows two things the design said in words. An interval whose width
follows the run and which starts at the union count passes everything except PL-B,
within level or not: PL-B is the only clause that sees it, as failure mode 2 says. And
one pair of ends for every run, knowing nothing, passes PL-B in most studies: where
most runs hide a good deal, any interval that starts above the union beats its width
hung on the union. PL-B does not show that an interval follows its run.

What follows: if the dose is dealt in levels, PL-C is permuted inside pool and level.
If it is drawn and not dealt, there are no levels to permute inside, and a pass of
PL-C says "follows the run or its outage length". Either wording is honest; the
unqualified one is not.

**4. Runs must be the unit.** With no direction in the differences, flipping runs that
share a part passes above the level, more so the larger the cluster and the shared
part; flipping clusters holds the level. The design requires disjoint sessions between
runs for this reason, and the table is what the requirement buys. It does not cover
what runs made close together in time may share, which the design reports and does
not test.

## What this does not show

- Nothing about a real interval. The made-up intervals are built to carry exactly what
  their names say. Whether `ll_sa_hom` leans on the outage length is not known and is
  not asked here.
- Nothing about power on real runs. The made-up world's rates, factors and noise are
  typed in the script and are definitions. They were not fitted to anything.
- The attacks are the ones their author thought of. A design that survives them has
  survived four attacks.
- The within-level PL-C was tried on one made-up world with four levels and a large
  number of runs. With few runs a level in a pool, a permutation inside the cell has
  few arrangements and little power; that is not sized here.

## What changed in the design

`docs/DESIGN-PLACEMENT.md` gains failure modes 13 to 16 and a pointer here, and
`scripts/placement_design.py` gains three open owner decisions: PD11 (what a pass of
PL-A or PL-B is worded as), PD12 (whether PL-C is permuted inside a dose level) and
PD13 (the fewest differing runs at which PL-B is read). No clause, level, statistic or
figure of the design is changed, and none is chosen: the answers are the owner's.

<!-- generated by scripts/placement_refutation.py: begin -->

Everything from here to the end marker is written by `scripts/placement_refutation.py`
from `artifacts/placement/refutation.json`. Do not edit it by hand: the test fails.
Every row is made up from a seed; no study is read.

## 1. Sign flips on differences that are not symmetric

A difference is +1 with chance 1 - q and -loss with chance q, run by run, independently. With loss = (1 - q) / q the expected difference is zero; with twice that it is below zero: the placebo is the better interval on average. The share of simulated studies in which the sign-flip test at one-sided 0.025 reads 'pass', that is, for the interval. A study with no loss in it has every difference at +1 and passes, so the share is at least the chance of no loss, which is arithmetic. The control row has +1 and -1 equally likely: the null the test is built for.

1000 simulated studies a cell, 199 draws inside each; the level is 0.025 and a cell's Monte Carlo standard error there is 0.0049.

| a loss in | loss | expected difference | reads pass at 100 runs (chance of no loss) | reads pass at 200 runs (chance of no loss) | reads pass at 400 runs (chance of no loss) | reads missed at 100 | reads missed at 200 | reads missed at 400 |
|---|---|---|---|---|---|---|---|---|
| 1 in 200 | 199 | zero | 0.591 (0.6058) | 0.361 (0.367) | 0.137 (0.1347) | 0 | 0.001 | 0 |
| 1 in 200 | 398 | below zero | 0.64 (0.6058) | 0.372 (0.367) | 0.138 (0.1347) | 0 | 0.001 | 0.02 |
| 1 in 100 | 99 | zero | 0.402 (0.366) | 0.147 (0.134) | 0.087 (0.018) | 0.001 | 0.001 | 0.005 |
| 1 in 100 | 198 | below zero | 0.381 (0.366) | 0.128 (0.134) | 0.021 (0.018) | 0 | 0.022 | 0.055 |
| 1 in 50 | 49 | zero | 0.133 (0.1326) | 0.096 (0.0176) | 0.068 (0.0003) | 0.002 | 0.006 | 0.005 |
| 1 in 50 | 98 | below zero | 0.152 (0.1326) | 0.015 (0.0176) | 0.005 (0.0003) | 0.024 | 0.054 | 0.184 |
| 1 in 20 | 19 | zero | 0.128 (0.0059) | 0.066 (0) | 0.058 (0) | 0.004 | 0.01 | 0.014 |
| 1 in 20 | 38 | below zero | 0.048 (0.0059) | 0.003 (0) | 0 (0) | 0.075 | 0.278 | 0.565 |

The control, +1 and -1 equally likely:

| runs | reads pass |
|---|---|
| 100 | 0.024 |
| 200 | 0.025 |
| 400 | 0.026 |

## 2. The runs PL-B needs before it can pass

PL-B's difference is zero in every run where the interval and the placebo of its width both hold the count, and a zero does not move a sign-flip test. With k runs that differ, all for the interval, the exact one-sided p-value is 1 in 2^k whatever their sizes. Fewer than the first row's k and the clause cannot read 'pass' (nor 'missed', by the same count the other way), whatever the intervals are. The other rows take the differences to be of one size.

| runs that differ for the placebo | fewest runs that differ | exact p there | exact p with one fewer |
|---|---|---|---|
| 0 | 6 | 0.01562 | 0.03125 |
| 1 | 9 | 0.01953 | 0.03516 |
| 2 | 12 | 0.01929 | 0.03271 |
| 3 | 15 | 0.01758 | 0.02869 |

The fewest runs at which the chance is at least 0.8 that 6 or more differ, if each run differs with the given chance independently and every one that differs is for the interval. A floor on the runs PL-B needs, not its power: a run that differs for the placebo raises it.

| chance a run differs | fewest runs | chance at 100 runs | chance at 150 runs | chance at 200 runs | chance at 300 runs | chance at 400 runs | chance at 600 runs |
|---|---|---|---|---|---|---|---|
| 0.01 | 790 | 0.001 | 0.004 | 0.016 | 0.083 | 0.214 | 0.555 |
| 0.02 | 394 | 0.015 | 0.082 | 0.213 | 0.556 | 0.812 | 0.981 |
| 0.05 | 157 | 0.384 | 0.766 | 0.938 | 0.998 | 1.0 | 1.0 |
| 0.1 | 78 | 0.942 | 0.998 | 1.0 | 1.0 | 1.0 | 1.0 |
| 0.2 | 39 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 0.3 | 25 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

## 3. Intervals that know the dose and nothing else

A made-up study: runs in three pools, each dealt a fold and one of four outage lengths by the design's `assign`; a run's hidden count is the outage length times a rate times the run's own factor, plus noise. Four made-up intervals. 'knows nothing' is one pair of ends for every run. 'knows the dose level' is one pair for each outage length: it reads the level the run was dealt and nothing the run produced. 'width follows the run, starts at the union' is D129's case. 'follows the run' knows the run's own factor. The first two take their ends from draws of the made-up world that no simulated study holds. The share of simulated studies in which each clause reads 'pass', and in which all three do.

200 simulated studies of 600 runs, 199 draws inside each; a cell's Monte Carlo standard error is at most 0.035, and 0.011 at the level of 0.025. The fewest calibration runs a dose level had in any simulated study: 48.

- `PL-A`: as designed: the constant placebo, sign flips over the test runs
- `PL-B`: as designed: the zero-offset placebo of the run's width, sign flips
- `PL-C`: as designed: intervals moved between runs of a pool
- `PL-A within level`: candidate: the constant placebo set inside each dose level (the design reports it with no criterion; PD5)
- `PL-C within level`: candidate: intervals moved between runs of a pool that were dealt the same dose level (PD12)

| interval | runs covered | PL-A | PL-B | PL-C | PL-A within level | PL-C within level | all three as designed | PL-B and the two within level |
|---|---|---|---|---|---|---|---|---|
| knows nothing | 0.9494 | 0.125 | 0.98 | 0 | 0 | 0 | 0 | 0 |
| knows the dose level | 0.9571 | 1 | 1 | 1 | 0.385 | 0 | 1 | 0 |
| width follows the run, starts at the union | 0.9596 | 1 | 0 | 1 | 1 | 1 | 0 | 0 |
| follows the run | 0.9191 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |

## 4. Sign flips when runs share something

Differences with no direction: a part every run of a cluster shares and a part of the run's own, each a whole number uniform about zero. The share of simulated studies in which the sign-flip test reads 'pass' when it flips runs, as the design does, and when it flips clusters. At one run a cluster the two are the same test on different draws.

1000 simulated studies of 200 runs a cell, 199 draws inside each; the level is 0.025 and a cell's Monte Carlo standard error there is 0.0049.

| runs in a cluster | share of the variance shared | reads pass, flipping runs | reads pass, flipping clusters |
|---|---|---|---|
| 1 | 0.0 | 0.028 | 0.027 |
| 1 | 0.214 | 0.024 | 0.018 |
| 1 | 0.5 | 0.028 | 0.032 |
| 1 | 0.792 | 0.023 | 0.024 |
| 2 | 0.0 | 0.035 | 0.026 |
| 2 | 0.214 | 0.033 | 0.023 |
| 2 | 0.5 | 0.05 | 0.024 |
| 2 | 0.792 | 0.055 | 0.018 |
| 5 | 0.0 | 0.032 | 0.031 |
| 5 | 0.214 | 0.067 | 0.024 |
| 5 | 0.5 | 0.163 | 0.024 |
| 5 | 0.792 | 0.162 | 0.022 |

## What broke, as the artifact reads it

| statement | holds |
|---|---|
| sign flips pass above the level with expected difference zero | yes |
| sign flips pass above the level with expected difference below zero | yes |
| sign flips hold the level on the symmetric control | yes |
| an interval that knows only the dose level is placed as designed in most studies | yes |
| the same interval passes PL-C within level above the level | no |
| the same interval passes PL-A within level above the level | yes |
| an interval that knows nothing passes PL-B in most studies | yes |
| an interval that follows the run is placed with the clauses within level in most | yes |
| the width only interval never passes PL-B | yes |
| flipping runs passes above the level when runs share a part | yes |
| flipping clusters holds the level everywhere | yes |
| flipping runs holds the level when runs share nothing | yes |

<!-- generated by scripts/placement_refutation.py: end -->
