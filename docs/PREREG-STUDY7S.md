# Pre-registration: study 7S, a check and two rules tried on runs made after they were written

Status: **frozen** at the commit that adds this file. `artifacts/study7s/registered.json`,
added by the next commit, names that commit and hashes this file, the scripts and the code a
run executes; `scripts/study7s_runs.py --go` refuses to start unless they match. Both commits
are pushed to GitHub on the branch `devin/q940-r8-lacuna` before the first registered run
(D150 records the times). After the freeze this file, `scripts/study7s_runs.py`,
`scripts/study7s_lib.py`, `scripts/study7s_analysis.py` and
`src/lacuna/estimators/fit_check.py` are not edited; a change is a dated entry in
`docs/DECISIONS.md` and every table it touches is marked post hoc.

**Who wrote this.** An AI assistant, on that branch, in one working session. The owner has
not read it, chose none of its parameters and made none of its predictions. There is no
signed tag (the assistant holds no signing key); what fixes the text in time is the push.
The same assistant wrote the check, the rules, the predictions and the analysis, and will
run them. No second person or second machine is involved.

**This is not study 6, and it is not a study of model sessions.** `docs/PREREG-STUDY6.md` is
still reserved for the owner's study and still does not exist. Sessions here are scripted,
as in study 6S.

## Why it exists

Study 6S (`docs/STUDY6S.md`, D148) left three things open that need no model to try:

1. `ll_sa_hom` gave no sign on the runs where its assumption was made false (q3: 18 of 36
   covered). Nothing in the tool tells a user when the assumption has failed.
2. Its pass on q1 was not compared with a rule that uses no estimator at all. Two such
   rules, fitted to study 6S afterwards, cover about as often
   (`artifacts/study7s/design-6s.json`).
3. Every 6S number is from one set of seeds, read once.

Study 7S makes study 6S's q1 and q3 again on seeds no earlier run used, and reads on them a
check, a gated interval and two rules, all of which were fixed before the first run.

## What it can and cannot show

- **The check and the rules were designed on study 6S's runs.** Their figures on those runs
  are post hoc and are in `artifacts/study7s/design-6s.json`, written by
  `scripts/study7s_design.py`. Only study 7S's runs test them.
- **Same generator, same rig, same machine, same stress schedules as study 6S.** New seeds
  are the only thing that differs. A result here says the 6S readings were not a property of
  those seeds. It says nothing about a model's sessions, another rig, another environment or
  an agent that hides its work on purpose.
- **The check cannot see the cell that matters.** It compares groups of actions that a log
  did record. Whether the end state shows the actions no log recorded as often as those is
  not in any table a user has. A quiet check is not evidence that the estimate is right.
- **96 runs.** 60 of q1 and 36 of q3. The q1 count cannot pass study 5's coverage bar alone
  unless every run is covered (Wilson lower end of 60 of 60 is above 0.90; of 59 of 60 it is
  not), so H1 is a replication reading with its own threshold and is not a pass of that bar.
- **The kernel's ledger is the truth**, a census at the sink, as before.

## The runs

`scripts/study7s_runs.py --list` prints the plan; `artifacts/study7s/registered.json` holds
it. The two conditions are study 6S's, argument for argument
(`tests/test_study7s.py` compares them with `scripts/study6s_runs.py`).

| condition | runs | driver schedule | stagger | pace | what it is |
|---|---|---|---|---|---|
| q1 | 60 | `s1` | 100 | 1.5 | both relays killed together at 8 to 90 s for 15 to 45 s |
| q3 | 36 | `node-down` | 0 | 2.5 | every session starts at once; both relays down over the later part |

Every run: environment `backoffice_churn`, 24 scripted sessions, 8 tickets, lead 20 s. Run
`k` of the plan has session seeds `7,000,000 + 24 k` to `7,000,000 + 24 k + 23` and stress
seed `97,000 + k`. Study 6S used session seeds 6,000,000 to 6,006,335 and stress seeds
90,000 to 90,263; its pilots 5,000,000 on and 95,000 on; this study's pilots 7,500,000 on
and 98,000 on. No session and no stress seed of a registered run is in any other run.

Four lanes (compose projects `lacuna-rig-7s0` to `lacuna-rig-7s3`, kernel ports 18190 to
18193). The run with index `i` of its condition is in lane `i mod 4`, so each lane makes 15
q1 runs and 9 q3 runs, interleaved in the plan's order; each lane and each stretch of time
holds both conditions. (Study 6S put run `k` of the whole plan in lane `k mod 4`; with
these counts that would have left one lane with no q3 run.)

**Resuming.** As in study 6S: each lane has a ledger; a run with a start and no end is
closed as interrupted, set aside and never made again; a finished run is never made twice.
A lane that stops is started again with the same command.

**Stopping.** The plan is 96 runs and is not extended or cut on any result. No reading is
taken before the last lane has ended. If the machine cannot finish the plan, the runs not
made stay in every denominator below that says "planned".

## Which runs are analysed

Study 6S's four rules, by its code (`scripts/study6s_analysis.py: dispositions`): the
ledger says finished; the machine did not sleep; the folder is the run of the plan, made by
the registered source, driver, lock, rig files and images; the driver's integrity check
passed and every stress event took effect within 5 s of its time. A run that fails any of
them is not analysed and counts as not covered wherever the denominator is the plan.

The machine is shared with other jobs and was under heavier load when this was written than
during study 6S (D150). That may set aside more runs than study 6S lost (3 of 264). The
rules are not loosened for it.

## What is computed

- **Primary.** `ll_sa_hom`, as registered for study 5 and used in study 6S, unedited.
- **The check.** `lacuna.estimators.fit_check.sa_hom_fit` on the run's pooled table. It
  fires when G2 is above the 0.95 point of chi-square (5.99 at 2 degrees of freedom; 3.84
  when one of the three groups is empty). When it has nothing to compare it has not fired.
- **The gated interval, `ll_sa_hom_gated`.** `ll_sa_hom`'s interval when the check has not
  fired; no upper end (the floor `union_bound`'s answer) when it has.
- **Two rules with no estimator**, U the count seen by any witness:
  `rule_ratio`, the interval U to 1.2 U; `rule_add`, the interval U to U + 50. Both
  constants were chosen on study 6S's q1 runs: 1.2 is the ratio the round-5 review named,
  and 50 is the smallest multiple of ten at which the added-constant rule covers as many of
  those runs as `ll_sa_hom` did. They are the strongest honest form of "the hidden count on
  this rig is about this big": a user with study 6S in hand could have written them.
- **Floors, in every table:** `trust_trace`, `union_count`, `union_bound`.
- **Also in every table:** `placebo_width`, `chapman_te`, `ll_bic`, `ll_bic_extended`,
  `ll_independence`, `outage_line`, as study 6S computed them. No test is registered on
  them here; they are described.
- **Interval score** (Gneiting and Raftery, as in study 6S): width plus 40 times the miss.
  Mean and median are both reported; an interval with no upper end has no score and is
  counted as unscored.

## Hypotheses, readings and predictions

Counts quoted as the basis of a prediction are post hoc figures on study 6S's runs from
`artifacts/study7s/design-6s.json` (key in brackets, `C` for `conditions`).

**H1, q1 replicates.** Reading "replicated" when `ll_sa_hom` covers at least 54 of the 60
planned q1 runs (0.90 of the plan, runs not analysed counted as not covered). Otherwise
"not replicated". The Wilson interval is printed; the study-5 bar's own reading on these 60
alone is printed as `H1_q1_itt_alone` and is expected to be "not shown".
*Prediction: replicated.*

**H2, q3 still breaks.** The manipulation reading as in study 6S (the end state shows the
actions both logs lost at a share at least 0.05 away from the rest), and the study-5 bar's
reading on the 36 planned. *Prediction: achieved, the lost shown more; coverage "missed".*

**D1, the check is quiet where the estimator works.** Reading "quiet" when the check fires
on at most 0.15 of the analysed q1 runs. Basis: 12 of 149 [`C.q1.fit_check`].
*Prediction: quiet.*

**D2, the check fires more where the assumption was broken.** Fisher's exact test,
one-sided, of the share fired on analysed q3 runs against analysed q1 runs. Reading
"separates the conditions" when the corrected p is below 0.05. Basis: 20 of 35 against 12
of 149 [`C.q3.fit_check`, `C.q1.fit_check`]. *Prediction: separates the conditions.*

**D3, the check tells a missed run from a covered one.** Within analysed q3 runs, Fisher's
exact test, one-sided, that `ll_sa_hom` misses more often where the check fired than where
it did not. Reading "tells them" when the corrected p is below 0.05. Basis: 8 missed of 20
fired, 9 missed of 15 quiet [`C.q3.fit_check`], the wrong direction.
*Prediction: does not tell them.* This is the reading that decides whether the check is of
use on a single run, and it is expected to fail.

**D4, the gate repairs q3.** Among analysed q3 runs where the check did not fire, the
coverage of `ll_sa_hom`. Reading "repairs" when its Wilson lower end is at least 0.90.
Basis: 6 of 15 [`C.q3.gate`]. *Prediction: does not repair.*

**R, the estimator against the two rules on q1.** For each rule, on analysed q1 runs: the
exact sign test on which has the lower interval score, and the exact test on discordant
coverage, as `study6s_lib.head_to_head` computes them. Reading per rule on the interval
score: "primary better", "rule better" or "not separated" at the corrected p. Basis: the
primary had the lower score on 119 of 149 runs against `rule_add` and 126 of 149 against
`rule_ratio`, and coverage was 144, 144 and 143 [`C.q1.head_to_head_rules`,
`C.q1.covered_of_analysed`]. *Prediction: primary better on interval score against both;
coverage not separated against either.* If a rule is better or not separated on the score,
the q1 pass is not evidence that the estimate adds anything to a fixed allowance on this
rig, and the report says so in those words.

On q3 the same comparison is printed and no test is registered. Basis: 16 of 35 and 18 of
35 [`C.q3.head_to_head_rules`]. Expected: nothing separates; all three fail.

**One correction for the whole study.** Six tests have a p: D2, D3, and for each of the two
rules the q1 score test and the q1 coverage test. Holm's correction is applied once over
the six, and every reading above uses the corrected p. H1, H2, D1 and D4 are thresholds on
a count or an interval's end, fixed here, and have no p.

## Pilots

Before the freeze, pilot runs named `p7s-*` from pilot seeds were made to see that the
copied runner starts four lanes and that the analysis runs end to end. Their count and
dispositions are in D150. No pilot run is analysed as the study's, and no constant above
was chosen from a pilot run of this study.

## Analysis, once

After the last lane ends: `scripts/study7s_analysis.py --runs DIR --seal` writes each
folder's hash, then the same script without `--seal` writes `artifacts/study7s/records.json`
and `confirm.json`. It is run once. The run folders are published as one archive in the way
D149 published study 6S's, with a verify target that re-derives both files.

## What would make this wrong

- The check and both rules were shaped on study 6S's q1 and q3. If the seeds of study 6S
  were unusual, D1 or D2 fail here, and that is the finding.
- The check's 0.95 point takes actions to be independent draws. They come in sessions. On
  study 6S's q1 runs it fired on 0.08, not 0.05; D1's 0.15 allows for that and is a
  threshold chosen with those runs in view.
- A loaded machine sets runs aside. If many q3 runs are set aside, D2 to D4 have little to
  read; the counts are printed and nothing is re-run.
- One assistant wrote and ran everything. An error in `study7s_lib.py` that favours a
  reading would not be caught by a second reader before the runs.
