# Draft pre-registration: study 6 (sessions no two runs share)

Status: **draft. Not a registration, not frozen, and nothing has been run.** No session
of study 6 is recorded, no paid call has been made for it, no run of it exists, and
`scripts/study6_runs.py --go` refuses (D136). This file is not `docs/PREREG-STUDY6.md`
and is named otherwise on purpose: that file is the frozen text, it does not exist, and
it is created only by the freeze described at the end.

It was drafted by an AI assistant from `docs/DESIGN-STUDY6.md` (D115) and the tooling of
D127, on the form of `docs/PREREG-STUDY5.md`. The owner has not read it. Every choice
the design marks **owner** is open here, listed under "Owner decisions" with its options
and with no answer; the predictions are blank. AGENTS.md rule 1 applies from the freeze
and not before: until then this file changes freely, and after it nothing in it does.

A sentence in this half that has a figure in it either defines something (a count of
runs, a bar, a range of seconds) or points to the generated half below, where each
figure names the artifact it is read from.

## Scope

As study 5: no trusted counter at the source or the sink, several originators, logs that
lose records on their own. The rig's single kernel stands for downstream systems whose
logs are not collected; that is a stipulation. Every component is open source and
pinned by digest, all data is synthetic, and nothing from the author's employer is used.

Study 6 asks study 5's first question again with the one dependence study 5 could not
remove taken out by construction, and, if the owner keeps them, asks it under two
conditions study 5 did not have.

## Questions

1. **Q1. Does `ll_sa_hom`'s interval cover the true count under study 5's restart when
   no two runs replay a session in common?** (P1 on `r1`.)
2. **Q2. Is its point closer to the true count than `seq_gap_tail` and than
   `union_count`?** (P2 on `r1`, against each.)
3. **Q3. Does the interval add anything over `chapman_te`'s on the same two lists?**
   (The head-to-head, if OD9 gives it a criterion.)
4. **Q4. Does Q1 need the relays to fail together?** (`r2`, if OD3 and OD4 keep it.)
5. **Q5. Does the interval fail when the end state hides what the telemetry lost more
   than it hides the rest?** (`r3`, if OD3 and OD5 keep it.)

## What stays from study 5

The rig (`rig/compose.yaml`, `scripts/rig_run.py`), the kernel and its ledger, the three
witnesses per plane, the task mix `backoffice_churn`, the linkage, the truth (the run's
own ledger, read to score and by nothing that estimates), the primary estimator
`ll_sa_hom` and everything reported beside it, the two baselines, the floors
(`trust_trace`, `union_count`, `union_bound`, in every table), the bar of 0.90 on the
Wilson lower end, the cap of 0.05 on unbounded intervals, the readings "pass", "not
shown" and "missed", and one analysis run once after the folders are sealed. All as
`docs/PREREG-STUDY5.md` and `scripts/study5_lib.py` have them; neither is edited. The
models and the provider are OD11.

## What changes

- **Sessions (design, A).** Every run replays sessions no other run replays.
  `scripts/study6_runs.py` deals each pool's sessions to that pool's runs in disjoint
  blocks by a fixed seed, checks the result from the allocation alone, and refuses a
  pool too small to give every run its own; it never falls back to sharing. Each run
  has its own sessions file, and the registration holds each file's hash. The size of a
  run is OD1.
- **The machine (design, B).** Before and after each run the sequence reads the power
  source, the load and three clocks, and writes them in a ledger. A run that starts on
  battery or with an unreadable power source is not started. A run that ends on
  battery, or during which the wall clock ran ahead of the awake clock by more than the
  registered slack, is set aside with its reason. A run with a start line and no end
  line is closed as interrupted, set aside, and **not made again**. The machine is OD2;
  the slack is part of OD10.
- **Conditions (design, C).** `r0` (no stress), `r1` (study 5's `s1`: both relays
  killed together at 8 to 90 s for 15 to 45 s, the driver's schedule unchanged), `r2`
  (each relay its own outage; OD4) and `r3` (the outage aimed where the end state hides
  most; OD5). Which are kept, and with how many runs, is OD3. `r2` and `r3` have no
  schedule in the driver today and `--check` lists every such run as not runnable.
- **A criterion for `chapman_te` (design, G).** OD9.
- **Not in this draft unless the owner puts them in:** a second layout (D; OD6), an
  adversary (E; OD7), the earlier studies' episodes under real loss (F; OD8).

## Sessions

Recorded once, paid, by the recorder of study 5 with new pool folders under
`artifacts/study6/pools/{ds,glm,mix}` and seeds clear of study 5's and of its pilot's.
`scripts/study6_runs.py --needs` gives what each pool must hold for a plan. The rules
of study 5 carry over: a session is left out only if its recording raised twice; a
recording stopped by its budget or an interrupt says so and its pool is unfinished; a
pool is recorded at most twice; nothing is read from the pools before the runs but the
six fields of `pool.json` study 5 names and what `--check` prints.

Whether the pools are recorded before or after the text is frozen is OD11. The draft is
written for after: the tag comes before any paid call, as D74 asks and study 5 did not
do, and the hashes follow in `registered.json` before the first run.

## Runs

`scripts/study6_runs.py --list` prints the plan; it is a function of the counts and of
nothing else. Run `i` of a condition uses pool `("ds", "glm", "mix")[i % 3]`, the
conditions are interleaved in proportion over the sequence, and the run's seed seeds
its stress schedule. Runs are made by `--go`, one at a time, in the plan's order.

- A run is made once. A folder that exists is never remade. A run set aside (integrity,
  the machine, an interruption) is not replaced, and no run is added.
- `--go` stops at the first run the driver refuses or whose manifest is not the
  registered one. The cause is removed without touching `src`, `rig`, `scripts` or
  `uv.lock`, and the same command resumes from the ledger.
- The counts in the script are placeholders until OD3.

## Analysis

One script, written and reviewed before the freeze and hashed in it; it does not exist
yet. It applies `scripts/study5_lib.py` unchanged to each condition's runs.

- **What disjoint sessions buy, and what they do not.** No session is in two runs, so
  the Wilson bound's assumption no longer fails by construction of the sample. Runs are
  still made one after another on one machine, from pools recorded in one stretch from
  one provider: dependence in time is not removed. Beside P1 the analysis therefore
  reports, with no criterion, coverage by pool and by tenth of the sequence, and the
  number of set-aside runs by tenth. These are named now so that they are not invented
  later, and no claim is made about a subset they define.
- **A statement is about these sessions.** Three model pairings, one ticket generator,
  one provider. Independent runs do not make the sessions a sample of anything wider.

## Gates applied before any test

Study 5's, per condition, with the thresholds of OD10: integrity as the driver applies
it; "underpowered" when too few of a condition's planned runs are left; "not exercised"
on the share of actions in no log and on what the telemetry witnesses lose. Runs set
aside by the machine's rule or closed as interrupted are set aside as integrity
failures are, and listed by condition and reason. Beside each coverage criterion, and
with no criterion of its own, coverage with every planned run that is not in the test
counted as not covered.

## Tests and verdict rules (candidates until the freeze)

- **P1 on `r1`.** Study 5's, word for word: the Wilson 95% lower end of the share of
  runs whose interval holds the true count is at or above 0.90, and under 0.05 of
  intervals are unbounded.
- **P2 on `r1`.** Study 5's, against each of `seq_gap_tail` and `union_count`.
- **The head-to-head on `r1`.** OD9.
- **`r2`, `r3`.** P1's two clauses on each condition's own runs if OD3 gives it enough
  runs to carry a criterion (`readings`); otherwise the same tables and no criterion.
  `r3` is the condition the design predicts to fail. Whether the owner predicts that is
  OD12.
- **Control.** On `r0`, the number of runs with an interval wholly above the true count.
  Reported; no criterion.
- **How a fail is read,** which part failed, and what is concluded in each case: as
  study 5 fixed them, applied per condition. Wherever a reading is "not shown", no word
  that leans it one way is written.
- **No multiplicity correction.** The tests are fixed in the frozen text and reported
  together. No estimator reported beside the primary one stands in for it.
- **Exploratory, named now:** study 5's four descriptions and its two bands, with the
  same fence. No table by band, pool, outage length or place in the sequence is used to
  say where the estimator works.
- **What `r3` passing would mean** is written before the freeze, with OD5: either the
  condition did not make the assumption false (its own check is the `lost_by_both`
  counts summed over its runs, which is read after the estimates) or the interval is
  robust to it. The two are told apart by that check and not by the verdict.

## Predictions

**Blank.** They are the owner's (OD12) and are written here, in the owner's words,
before the freeze. Whoever writes them has seen study 5's verdict and every post hoc
table since; the frozen text says so beside them.

## What was seen before writing this

- All of study 5: its verdict, its per-run records and five rounds of post hoc
  analysis. `r1` is a replication of a condition whose result is known.
- `artifacts/study6/design.json` (D127) and the generated half of this file, which
  rearrange study 5's committed files.
- Rehearsal runs of `scripts/study6_runs.py --rehearse` on scripted sessions (D127):
  evidence about the sequence and its ledger, with no estimate read from them.
- No session, sample run or run of study 6.

## Not tested, and caveats fixed now

Study 5's list stands except for the sharing of sessions: no adversary; one layout
unless OD6 says otherwise; the planes are summed; the dispersion comes from tables that
share one outage; shares are shares of this run length; a run is not reproducible from
its seeds to the record; call order across planes is the recording's. Added: `r1` on
another machine (OD2) or with another size of run (OD1) is not study 5's condition, and
a difference from `s1` then has more than one explanation.

## Tooling owed before a freeze

1. Schedules for `r2` and `r3` if kept (OD4, OD5), with tests.
2. A `--register` step that writes `artifacts/study6/registered.json` in the form
   `registration_problems` in `scripts/study6_runs.py` reads, from a sample run made at
   the tagged commit. Nothing writes that file now.
3. The analysis and verdict scripts, with tests on synthetic records.
4. A pilot on scripted sessions of every condition kept; it costs nothing and its runs
   are never analysed as study 6's.
5. Two reviews of the code and a refutation of this text, as study 5 had, by a reader
   who did not write it. The pass recorded in D136 was the drafter's own.

## The freeze

In this order, each step recorded with its time in a decision entry:

1. Every decision below answered by the owner, in a dated entry.
2. The tooling owed, reviewed; the text refuted and corrected.
3. This file completed with the answers and the owner's predictions, read by the owner,
   and committed as `docs/PREREG-STUDY6.md`. This draft is then deleted or marked
   superseded.
4. A signed tag on that commit, pushed, with a release; the deposit of OD13.
5. Only then the paid sessions, `--check`, a sample run, the registration's record
   committed, and `--go`.

Until step 5's record exists and passes `registration_problems`, `--go` makes nothing.

## What each option brings

`docs/STUDY6-DECISION-MATRIX.md` (`scripts/study6_decisions.py`, D146) takes the
decisions below as they are worded and works out, for each option, what it leaves `r1`
as against study 5's `s1`, which limits it leaves standing, what it adds to the tooling
owed, and which options of other decisions it cannot stand beside; the order the
decisions rest on each other in; the spend and the power of each plan; the steps above
as a checklist with each step's state read from the tree; and the checks that need no
paid call. It answers nothing, suggests nothing, and is not part of this text: a frozen
`docs/PREREG-STUDY6.md` does not cite it for a figure.

`docs/STUDY6-WHAT-IF.md` (`scripts/study6_whatif.py`, D160) takes the same options
together: which sets of answers can stand, what a set leaves and owes, the chance that
one of several coverage criteria passes at the bar, and what runs set aside in bunches do
to the 'underpowered' gate. `scripts/study6_whatif.py --set OD1=b --set OD3=c@150` prints
what a set of answers made up by the caller would bring and writes nothing. It answers
nothing, ranks nothing, and is not part of this text either.

<!-- generated by scripts/study6_registration.py: begin -->

Everything from here to the end marker is written by
`scripts/study6_registration.py` from `artifacts/study6/registration-draft.json`
and is not edited by hand.

## Owner decisions

Every one is open. An answer is the owner's, recorded in a dated entry of
`docs/DECISIONS.md`; the registration then carries it with that entry's number.
'Suggested' is the drafter's, an AI assistant's, and decides nothing.

### OD1-run-size-and-spend

**How many sessions is a run, and what is the most that may be spent recording them?**

- (a) 24 sessions a run, as in study 5. `r1` is then study 5's `s1` with only the sharing removed.
- (b) 12 sessions a run. Half the sessions; a run holds about half the actions (`run_size`), so `r1` is no longer study 5's condition.
- (c) 8 sessions a run. A third of the sessions; the same caveat, more so.
- Also needed: A cap in dollars, in the owner's hand, and what happens when the provider's real price (not known, D89) puts the plan over it: fewer runs by a rule written now, or no recording and a new decision.
- Figures: `plans`, `run_size` below.
- Suggested: a, with the cap as one number and study 5's rule: the cost of a session is measured on a paid pilot pool that is never replayed, and if the plan at that cost is over the cap nothing is recorded and the owner decides.
- Blocks: the size of every pool; `params.sessions` of the registration.
- **Answer: none.**

### OD2-machine

**Which machine makes the runs?**

- (a) Study 5's laptop, on external power with sleep disabled, doing nothing else. The same hardware as study 5; the rule sets aside a run on battery or across a sleep.
- (b) A rented Linux machine with no battery. No sleep to set a run aside for; another machine than study 5's, so a difference from `s1` has one more explanation. `scripts/study6_runs.py` refuses to start where no mains supply can be read, so this option needs that rule rewritten in the registration.
- Also needed: The seconds of clock drift read as a sleep (`SLEEP_SLACK_S`, a placeholder), and whether a load above some figure at a run's start refuses it (no such rule exists).
- Suggested: a, because `r1` is then a replication on the same hardware and B of the design becomes a control and not a second change.
- Blocks: the machine's rule in the registration.
- **Answer: none.**

### OD3-conditions-and-counts

**Which of `r0`, `r1`, `r2`, `r3` are in the study, with how many runs each?**

- (a) `r1` with 300 runs and `r0` with 60: the replication and its control only.
- (b) a, with `r2` and `r3` at 60 each (the script's placeholders): cheap, and at 60 runs a coverage criterion passes only if at least 59 are covered (`readings`).
- (c) a, with `r2` and `r3` at 150 or 300 each, so that each can carry a criterion of its own.
- Also needed: For each condition kept: a criterion, or the words 'no criterion'.
- Figures: `readings`, `plans` below.
- Suggested: c at 150 if OD4 and OD5 give both a schedule; otherwise a. A condition of 60 runs is reported with no criterion.
- Blocks: the plan; the sessions to record.
- **Answer: none.**

### OD4-r2-schedule

**What is `r2`, the relays failing independently?**

- (a) The driver's `relays` schedule as it is: each relay its own outage, starting 8 to 40 s in. It exists, so no file study 5 registered changes.
- (b) Study 5's `s2` without the originator killed: each relay its own outage, starting 8 to 70 s in. This is a new schedule in `src/lacuna/rig/stress.py`, a change to a file study 5's registration holds, made under a decision entry before the freeze.
- (c) No `r2` in this study.
- Also needed: Its gate: outages that do not overlap leave no action in neither log (`independent_outages` in `artifacts/study6/design.json`), so 'not exercised' needs its own threshold or the runs with no overlap are counted as they are.
- Figures: `readings` below.
- Suggested: a, with study 5's 'not exercised' gate applied to `r2` unchanged and the share of runs with no overlap reported beside it.
- Blocks: `DRIVER['r2']` in `scripts/study6_runs.py`.
- **Answer: none.**

### OD5-r3-definition

**What is `r3`, the condition that makes the estimate's assumption false on purpose?**

- (a) Sessions all start together (no stagger) and both relays are down from the run's first seconds, for less than a session lasts. It changes what a run is and what an outage is: neither is study 5's.
- (b) The stagger of study 5 and an outage from the run's start. Staggered starts spread every part of a session over the run, so only a run's first seconds hold mostly early actions.
- (c) No `r3` in this study. The assumption stays untested within a run, as in study 5, and the limitation stays in the paper.
- (d) A targeted loss per session. This needs the rig changed (`rig/` is study 5's and is not edited), so it is a new rig and a later study.
- Also needed: The prediction for it (OD12), and what is concluded if it passes.
- Figures: `position`, `r3_timing` below.
- Suggested: None before the owner has read `r3_timing`, which gives for a and for b the share of the actions due in an outage that are from the first fifth of their session. If neither aims well enough to call the assumption false on purpose, c.
- Blocks: `DRIVER['r3']` in `scripts/study6_runs.py`; a schedule in the driver.
- **Answer: none.**

### OD6-second-layout

**Is a second layout (design, D) in this study?**

- (a) No: one layout, as study 5, and the limitation stays.
- (b) Yes: a second compose file beside `rig/compose.yaml`, piloted on scripted sessions before the freeze, with its own condition and criterion.
- Suggested: a. A second layout doubles what must be piloted and reviewed before a freeze and is better as its own registration.
- Blocks: scope.
- **Answer: none.**

### OD7-adversary

**Is an adversary told the witnesses (design, E) in this study?**

- (a) No.
- (b) Yes, as a separate arm with live agents and its own sessions, spend and criterion.
- Suggested: a. It needs live agents and not replay, so it shares nothing with this study but the rig.
- Blocks: scope.
- **Answer: none.**

### OD8-earlier-episodes

**Are the back-office episodes of studies 1 to 4 replayed through the rig under `r1` (design, F)?**

- (a) No.
- (b) Yes, reported with no criterion.
- (c) Yes, with a criterion written now.
- Also needed: Whether those episodes can be replayed at all was not checked: they were recorded in another format and against another environment.
- Suggested: a, until a rehearsal shows one episode replays.
- Blocks: scope.
- **Answer: none.**

### OD9-head-to-head

**What is the criterion for `ll_sa_hom` against `chapman_te` on `r1` (design, G)?**

- (a) Coverage, paired: over the runs where exactly one of the two intervals holds the true count, `ll_sa_hom` is the one more often, by an exact one-sided test at 0.025 (`head_to_head`).
- (b) a, and a second clause on width, so that a wider interval is not credited for covering more.
- (c) No criterion; the two are reported side by side as in study 5.
- Also needed: Study 5's own count is post hoc and on runs that share sessions; it is the reason for the test and no evidence for its outcome.
- Figures: `head_to_head` below.
- Suggested: a, with both intervals' widths reported beside it and no claim made from them.
- Blocks: the verdict rules.
- **Answer: none.**

### OD10-gates-and-set-aside-rules

**Which gates and which rules for a run set aside are registered?**

- (a) Study 5's, unchanged: integrity as the driver applies it; 'underpowered' under nine tenths of a condition's planned runs (`set_aside`); 'not exercised' at study 5's two thresholds; and beside P1 its coverage with every planned run not in the test counted as not covered. Added: a run on battery, across a sleep or interrupted is set aside and never made again.
- (b) a with other thresholds, each written by the owner.
- Figures: `set_aside` below.
- Suggested: a.
- Blocks: the gates of the registration.
- **Answer: none.**

### OD11-models-and-provider

**Are the two models and the provider study 5's, and are sessions recorded before or after the text is frozen?**

- (a) Study 5's models and provider. The text is frozen first, at a signed tag pushed before any paid call; the pools are then recorded, and their hashes and the runs' are committed in `registered.json` before the first run. Two steps, the second adding only hashes.
- (b) Study 5's models and provider, the pools recorded before the freeze as in study 5, so one tag holds text and hashes. Paid calls then precede the freeze, against D74.
- (c) Other models or another provider, named by the owner.
- Also needed: A model string names whatever the provider serves under it now; that it is what study 5 replayed cannot be checked.
- Suggested: a.
- Blocks: the recording commands; the order of the freeze.
- **Answer: none.**

### OD12-predictions

**What does the owner predict, in the owner's words, for each condition and criterion kept?**

- (a) Written by the owner into the text before the freeze: the gates, P1 and its unbounded clause on `r1`, P2 against each baseline, the head-to-head, `r2`, `r3`, and the control.
- Also needed: The drafter writes none. Study 5's verdict is known to whoever predicts, and the text says so.
- Figures: `readings`, `head_to_head` below.
- Suggested: None: a prediction suggested by the drafter is not the owner's.
- Blocks: `predictions` of the registration.
- **Answer: none.**

### OD13-deposit

**Where is the frozen text deposited outside GitHub, before the first paid call?**

- (a) OSF.
- (b) Zenodo.
- (c) Nowhere, said in the text as a departure from D74, as study 5 did (D90).
- Also needed: A deposit needs the owner's account. Nothing was deposited or published by the drafter.
- Suggested: a or b; which is the owner's.
- Blocks: the freeze.
- **Answer: none.**

### OD14-freeze

**Who freezes, and has the owner read the final text?**

- (a) The owner reads the final text and makes the signed tag.
- (b) The owner reads the final text and tells the assistant to tag with the owner's key, as for study 5.
- Also needed: Study 5's registration says it does not claim the owner read its final text. This one should not need that sentence.
- Suggested: a.
- Blocks: the tag.
- **Answer: none.**

## What blocks a freeze now

- decision OD1-run-size-and-spend is open
- decision OD2-machine is open
- decision OD3-conditions-and-counts is open
- decision OD4-r2-schedule is open
- decision OD5-r3-definition is open
- decision OD6-second-layout is open
- decision OD7-adversary is open
- decision OD8-earlier-episodes is open
- decision OD9-head-to-head is open
- decision OD10-gates-and-set-aside-rules is open
- decision OD11-models-and-provider is open
- decision OD12-predictions is open
- decision OD13-deposit is open
- decision OD14-freeze is open
- condition r2 has no schedule in the driver
- condition r3 has no schedule in the driver
- docs/PREREG-STUDY6.md does not exist: the text is a draft
- no pool is recorded for: ds, glm, mix
- artifacts/study6/registered.json does not exist: nothing is registered
- no step writes a registration (`--register` is not built)
- no analysis script for study 6 exists

## Figures for the decisions

### `readings`: how a coverage criterion reads

The coverage clause of P1 as study 5 coded it, read three ways, and the exact binomial chance of each reading at a true coverage if runs are independent. The clause on unbounded intervals is not in it. The bar is 0.9.

Chance of "pass" by true coverage:

| runs | pass at or above | missed at or below | 0.70 | 0.80 | 0.85 | 0.90 | 0.93 | 0.95 | 0.97 |
|---|---|---|---|---|---|---|---|---|---|
| 60 | 59 | 49 | 0.0 | 0.0 | 0.0007 | 0.0138 | 0.0709 | 0.1916 | 0.4592 |
| 100 | 96 | 84 | 0.0 | 0.0 | 0.0004 | 0.0237 | 0.1632 | 0.436 | 0.8179 |
| 150 | 143 | 127 | 0.0 | 0.0 | 0.0001 | 0.014 | 0.1688 | 0.5228 | 0.9166 |
| 200 | 189 | 171 | 0.0 | 0.0 | 0.0 | 0.0168 | 0.2508 | 0.6998 | 0.9816 |
| 300 | 281 | 259 | 0.0 | 0.0 | 0.0 | 0.0171 | 0.3782 | 0.881 | 0.9991 |

Chance of "not shown" by true coverage:

| runs | pass at or above | missed at or below | 0.70 | 0.80 | 0.85 | 0.90 | 0.93 | 0.95 | 0.97 |
|---|---|---|---|---|---|---|---|---|---|
| 60 | 59 | 49 | 0.0139 | 0.3234 | 0.7156 | 0.952 | 0.9264 | 0.8083 | 0.5408 |
| 100 | 96 | 84 | 0.0004 | 0.1285 | 0.5679 | 0.9364 | 0.8353 | 0.564 | 0.1821 |
| 150 | 143 | 127 | 0.0 | 0.059 | 0.5107 | 0.9603 | 0.8309 | 0.4772 | 0.0834 |
| 200 | 189 | 171 | 0.0 | 0.0179 | 0.3914 | 0.9561 | 0.749 | 0.3002 | 0.0184 |
| 300 | 281 | 259 | 0.0 | 0.0017 | 0.2362 | 0.9575 | 0.6217 | 0.119 | 0.0009 |

Chance of "missed" by true coverage:

| runs | pass at or above | missed at or below | 0.70 | 0.80 | 0.85 | 0.90 | 0.93 | 0.95 | 0.97 |
|---|---|---|---|---|---|---|---|---|---|
| 60 | 59 | 49 | 0.9861 | 0.6766 | 0.2837 | 0.0342 | 0.0027 | 0.0002 | 0.0 |
| 100 | 96 | 84 | 0.9996 | 0.8715 | 0.4317 | 0.0399 | 0.0016 | 0.0 | 0.0 |
| 150 | 143 | 127 | 1.0 | 0.941 | 0.4893 | 0.0256 | 0.0003 | 0.0 | 0.0 |
| 200 | 189 | 171 | 1.0 | 0.9821 | 0.6086 | 0.0271 | 0.0002 | 0.0 | 0.0 |
| 300 | 281 | 259 | 1.0 | 0.9983 | 0.7638 | 0.0254 | 0.0 | 0.0 | 0.0 |

### `set_aside`: how many runs may be lost

Study 5 called P1 underpowered under 270 of 300 runs left; this is the same share at other sizes. The last column is how many planned runs can be missing from the test, every other run covered, before coverage with the missing ones counted as not covered is under the bar.

| planned | fewest left | may be set aside | pass at or above, fewest left | most missing, counted as not covered |
|---|---|---|---|---|
| 60 | 54 | 6 | 53 | 1 |
| 100 | 90 | 10 | 87 | 4 |
| 150 | 135 | 15 | 129 | 7 |
| 200 | 180 | 20 | 170 | 11 |
| 300 | 270 | 30 | 253 | 19 |

### `head_to_head`: `ll_sa_hom` against `chapman_te`

Candidate: Over the runs where exactly one of the two intervals holds the true count, an exact one-sided binomial test at 0.025 that `ll_sa_hom` is the one more than half the time.

Fewest discordant runs that must fall to `ll_sa_hom`, by how many are discordant (blank: no count passes):

| discordant | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 | 27 | 28 | 29 | 30 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fewest |  |  |  |  |  | 6 | 7 | 8 | 8 | 9 | 10 | 10 | 11 | 12 | 12 | 13 | 13 | 14 | 15 | 15 | 16 | 17 | 17 | 18 | 18 | 19 | 20 | 20 | 21 | 21 |

Chance of a pass if runs are independent, by the share of runs only one covers:

| runs | only `ll_sa_hom` | only `chapman_te` | chance of pass |
|---|---|---|---|
| 150 | 0.02 | 0.0 | 0.0819 |
| 150 | 0.02 | 0.01 | 0.0228 |
| 150 | 0.02 | 0.02 | 0.0063 |
| 150 | 0.04 | 0.0 | 0.5576 |
| 150 | 0.04 | 0.01 | 0.2337 |
| 150 | 0.04 | 0.02 | 0.0909 |
| 150 | 0.07 | 0.0 | 0.9552 |
| 150 | 0.07 | 0.01 | 0.7006 |
| 150 | 0.07 | 0.02 | 0.444 |
| 300 | 0.02 | 0.0 | 0.5559 |
| 300 | 0.02 | 0.01 | 0.0908 |
| 300 | 0.02 | 0.02 | 0.0122 |
| 300 | 0.04 | 0.0 | 0.9814 |
| 300 | 0.04 | 0.01 | 0.577 |
| 300 | 0.04 | 0.02 | 0.2195 |
| 300 | 0.07 | 0.0 | 1.0 |
| 300 | 0.07 | 0.01 | 0.968 |
| 300 | 0.07 | 0.02 | 0.7963 |

Study 5's `s1`, post hoc (`artifacts/robustness/study5-estimator-sensitivity.json, paired.against.chapman_te.coverage`): only `ll_sa_hom` covered in 19 runs, only `chapman_te` in 0, both in 250, neither in 8. Chosen after study 5's results were known, on runs that share sessions. The reason for the test; not evidence about its outcome.

### `plans`: sessions and spend

At 0.0204 dollars a session. The price is the one study 5 assumed, not one the provider charged (D89). A session of a smaller run is the same session; what a smaller run changes is the run.

| plan | runs | sessions a run | sessions | sessions a pool | usd, assumed price |
|---|---|---|---|---|---|
| r1 alone (r1 300) | 300 | 8 | 2400 | 800 | 48.97 |
| r1 alone (r1 300) | 300 | 12 | 3600 | 1200 | 73.45 |
| r1 alone (r1 300) | 300 | 24 | 7200 | 2400 | 146.9 |
| r1 and the control (r0 60, r1 300) | 360 | 8 | 2880 | 960 | 58.76 |
| r1 and the control (r0 60, r1 300) | 360 | 12 | 4320 | 1440 | 88.14 |
| r1 and the control (r0 60, r1 300) | 360 | 24 | 8640 | 2880 | 176.28 |
| the script's placeholders (r0 60, r1 300, r2 60, r3 60) | 480 | 8 | 3840 | 1280 | 78.35 |
| the script's placeholders (r0 60, r1 300, r2 60, r3 60) | 480 | 12 | 5760 | 1920 | 117.52 |
| the script's placeholders (r0 60, r1 300, r2 60, r3 60) | 480 | 24 | 11520 | 3840 | 235.04 |
| 150 in r2 and r3 (r0 60, r1 300, r2 150, r3 150) | 660 | 8 | 5280 | 1760 | 107.73 |
| 150 in r2 and r3 (r0 60, r1 300, r2 150, r3 150) | 660 | 12 | 7920 | 2640 | 161.59 |
| 150 in r2 and r3 (r0 60, r1 300, r2 150, r3 150) | 660 | 24 | 15840 | 5280 | 323.18 |
| 300 in r2 and r3 (r0 60, r1 300, r2 300, r3 300) | 960 | 8 | 7680 | 2560 | 156.69 |
| 300 in r2 and r3 (r0 60, r1 300, r2 300, r3 300) | 960 | 12 | 11520 | 3840 | 235.04 |
| 300 in r2 and r3 (r0 60, r1 300, r2 300, r3 300) | 960 | 24 | 23040 | 7680 | 470.08 |

### `run_size`: what a smaller run would hold

Study 5's `s1` (artifacts/study5/confirm.json: `actions` and `lost_by_both.actions` of the s1 runs analysed): 277 runs of 24 sessions; actions a run, mean 332.5 (least 316, most 353); actions both telemetry logs lost a run, over the 277 runs described, mean 55.9, median 53, none in 1 runs.

| sessions a run | actions a run | both telemetry logs lost |
|---|---|---|
| 8 | 110.8 | 18.6 |
| 12 | 166.2 | 27.9 |
| 24 | 332.5 | 55.9 |

The second table is a proportion, not a measurement: an outage of the same length in a run of fewer sessions need not lose the same share, and what an interval does on a smaller table is not known without runs.

### `position`: what study 5's end state showed

Post hoc and exploratory twice over (docs/PREREG-STUDY5.md, 'Exploratory'): no frozen script sums these, the runs share sessions, and no claim about study 5 is made from them. They are here as what a definition of `r3` would aim at.
Source: artifacts/study5/confirm.json: `shown_by_position` and `lost_by_both` summed over the runs analysed.

`s1`, 277 runs:

| fifth of the session | actions | shown by the end state | share |
|---|---|---|---|
| 1 | 20745 | 9156 | 0.4414 |
| 2 | 18914 | 10257 | 0.5423 |
| 3 | 18064 | 11192 | 0.6196 |
| 4 | 18914 | 12436 | 0.6575 |
| 5 | 15455 | 12476 | 0.8072 |
| lost by both logs | 15475 | 9223 | 0.596 |
| the rest | 76617 | 46294 | 0.6042 |

`s2`, 51 runs:

| fifth of the session | actions | shown by the end state | share |
|---|---|---|---|
| 1 | 2898 | 1699 | 0.5863 |
| 2 | 2257 | 1459 | 0.6464 |
| 3 | 2350 | 1554 | 0.6613 |
| 4 | 2257 | 1588 | 0.7036 |
| 5 | 1803 | 1509 | 0.8369 |
| lost by both logs | 1056 | 719 | 0.6809 |
| the rest | 10509 | 7090 | 0.6747 |

### `r3_timing`: can one outage be aimed at the early part of sessions?

One outage, of 30 s (the middle of s1's range) or of 8 s. 'Actions' are the requests for a state-changing tool in the recorded sessions; a fifth of a session is a fifth of those requests in the order they are due, both planes together. With no aim, a fifth of what is due is from the first fifth.
Over 9 runs of 24 sessions that share none, dealt from study 5's pools. A session's last action is due 27.3 s after its start at the median (19.8 to 37.4).

With a stagger 100 s, outage 30 s; a run's last action is due at 119.8 to 131.9 s:

| outage starts, s | actions due in it | share of all actions | from the first fifth | share from the first fifth |
|---|---|---|---|---|
| 0.0 | 391 | 0.1306 | 160 | 0.4092 |
| 10.0 | 638 | 0.2131 | 193 | 0.3025 |
| 20.0 | 819 | 0.2735 | 215 | 0.2625 |
| 30.0 | 930 | 0.3106 | 218 | 0.2344 |
| 40.0 | 968 | 0.3233 | 211 | 0.218 |
| 50.0 | 941 | 0.3143 | 195 | 0.2072 |
| 60.0 | 889 | 0.2969 | 201 | 0.2261 |
| 70.0 | 880 | 0.2939 | 215 | 0.2443 |
| 80.0 | 861 | 0.2876 | 168 | 0.1951 |
| 90.0 | 734 | 0.2452 | 96 | 0.1308 |
| 100.0 | 473 | 0.158 | 24 | 0.0507 |
| 110.0 | 204 | 0.0681 | 1 | 0.0049 |
| 120.0 | 50 | 0.0167 | 0 | 0.0 |

With a stagger 100 s, outage 8 s; a run's last action is due at 119.8 to 131.9 s:

| outage starts, s | actions due in it | share of all actions | from the first fifth | share from the first fifth |
|---|---|---|---|---|
| 0.0 | 17 | 0.0057 | 17 | 1.0 |
| 10.0 | 104 | 0.0347 | 52 | 0.5 |
| 20.0 | 165 | 0.0551 | 44 | 0.2667 |
| 30.0 | 225 | 0.0752 | 46 | 0.2044 |
| 40.0 | 248 | 0.0828 | 71 | 0.2863 |
| 50.0 | 264 | 0.0882 | 52 | 0.197 |
| 60.0 | 252 | 0.0842 | 48 | 0.1905 |
| 70.0 | 235 | 0.0785 | 55 | 0.234 |
| 80.0 | 218 | 0.0728 | 55 | 0.2523 |
| 90.0 | 246 | 0.0822 | 55 | 0.2236 |
| 100.0 | 227 | 0.0758 | 23 | 0.1013 |
| 110.0 | 134 | 0.0448 | 1 | 0.0075 |
| 120.0 | 44 | 0.0147 | 0 | 0.0 |

With a stagger 0 s, outage 30 s; a run's last action is due at 31.3 to 37.4 s:

| outage starts, s | actions due in it | share of all actions | from the first fifth | share from the first fifth |
|---|---|---|---|---|
| 0.0 | 2884 | 0.9633 | 675 | 0.234 |
| 10.0 | 2101 | 0.7017 | 15 | 0.0071 |
| 20.0 | 1037 | 0.3464 | 0 | 0.0 |
| 30.0 | 110 | 0.0367 | 0 | 0.0 |
| 40.0 | 0 | 0.0 | 0 |  |
| 50.0 | 0 | 0.0 | 0 |  |
| 60.0 | 0 | 0.0 | 0 |  |
| 70.0 | 0 | 0.0 | 0 |  |
| 80.0 | 0 | 0.0 | 0 |  |
| 90.0 | 0 | 0.0 | 0 |  |
| 100.0 | 0 | 0.0 | 0 |  |
| 110.0 | 0 | 0.0 | 0 |  |
| 120.0 | 0 | 0.0 | 0 |  |

With a stagger 0 s, outage 8 s; a run's last action is due at 31.3 to 37.4 s:

| outage starts, s | actions due in it | share of all actions | from the first fifth | share from the first fifth |
|---|---|---|---|---|
| 0.0 | 684 | 0.2285 | 618 | 0.9035 |
| 10.0 | 846 | 0.2826 | 15 | 0.0177 |
| 20.0 | 816 | 0.2725 | 0 | 0.0 |
| 30.0 | 110 | 0.0367 | 0 | 0.0 |
| 40.0 | 0 | 0.0 | 0 |  |
| 50.0 | 0 | 0.0 | 0 |  |
| 60.0 | 0 | 0.0 | 0 |  |
| 70.0 | 0 | 0.0 | 0 |  |
| 80.0 | 0 | 0.0 | 0 |  |
| 90.0 | 0 | 0.0 | 0 |  |
| 100.0 | 0 | 0.0 | 0 |  |
| 110.0 | 0 | 0.0 | 0 |  |
| 120.0 | 0 | 0.0 | 0 |  |

Only the schedule and the recording are read. What both logs lose in an outage is less than what is due in it (study 5's pilot: the early part of an outage), and what the end state shows of it is a measurement no run here made.

<!-- generated by scripts/study6_registration.py: end -->
