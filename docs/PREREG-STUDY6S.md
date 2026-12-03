# Pre-registration: study 6S, scripted sessions no two runs share

Status: **frozen** at the commit that adds this file. `artifacts/study6s/registered.json`,
added by the next commit, names that commit and hashes this file, the scripts and the code a
run executes; `scripts/study6s_runs.py --go` refuses to start unless they match. Both commits
are pushed to GitHub on the branch `devin/q940-r5-lacuna` before the first registered run
(D146 records the times). After the freeze this file, `scripts/study6s_runs.py`,
`scripts/study6s_lib.py` and `scripts/study6s_analysis.py` are not edited; a change is a
dated entry in `docs/DECISIONS.md` and every table it touches is marked post hoc.

**Who wrote this.** An AI assistant, on that branch, in one working session. The owner has
not read it, chose none of its parameters and made none of its predictions. There is no
signed tag (the assistant holds no signing key), which D74 asks of the owner's studies; what
fixes the text in time is the push.

**This is not study 6.** `docs/DESIGN-STUDY6.md` and `docs/DRAFT-PREREG-STUDY6.md` describe
the owner's study 6: about 7,200 recorded model sessions, fourteen owner decisions, the
owner's predictions. None of that exists and none of it is claimed here.
`docs/PREREG-STUDY6.md` is still reserved for it and still does not exist. Study 6S takes
from that design what needs no model and no owner decision, and runs it.

## What it can and cannot show

Study 5's primary reading has two weaknesses its own post hoc work named (D127 to D131): its
300 runs drew on three pools of 72 sessions, so runs share sessions and the interval treats
them as independent; and 23 runs were set aside for the laptop's sleeps, so the reading with
every planned run in the denominator, 269 of 300, straddles the bar
(`artifacts/study5/posthoc.json`). Study 6S asks the same coverage question with neither.

- **Sessions are scripted, not a model's.** `lacuna.rig.sessions.scripted_sessions`: a seeded
  generator of ticket work on the `backoffice_churn` task mix. One generator wrote all of
  them. Whatever a model's sessions do that this generator does not is outside the study. A
  pass here is evidence about the estimator under real telemetry loss with independent
  traffic; it is **not** a replication of study 5 on model sessions and must not be quoted
  as one.
- **One rig, one machine.** The rig is study 5's, unedited (`rig/`, `scripts/rig_run.py`).
  The machine is a different one: a Linux cloud VM with 8 virtual CPUs, shared with other
  jobs, where study 5 ran on a laptop. That is a second host and not a second rig.
- **The kernel's ledger is the truth**, as in study 5: a census at the sink, stipulated.
- **Outages are drawn by a schedule**, not met in the wild.

## The runs

264 runs in four conditions, in the order `scripts/study6s_runs.py --list` prints
(conditions interleaved in proportion). Every run replays 24 scripted sessions (each has a
part on plane A and a part on plane B), 8 tickets a session, on `backoffice_churn`, with the
driver's timeline on. Run number `k` of the plan uses session seeds `6000000 + 24k` to
`6000000 + 24k + 23` and stress seed `90000 + k`: no session is in two runs.

| condition | runs | schedule (`lacuna.rig.stress`) | stagger | pace | what it is |
|---|---|---|---|---|---|
| q1 | 150 | `s1`: both relays killed together at 8 to 90 s, back after 15 to 45 s | 100 s | 1.5 s | **primary**; study 5's primary schedule |
| q2 | 60 | `relays`: each relay its own outage | 100 s | 1.5 s | the relays do not fail together |
| q3 | 36 | `node-down`: both relays killed at 8 to 30 s for 28 to 45 s | 0 s | 2.5 s | the assumption made false on purpose |
| q0 | 18 | `s0`: nothing killed | 100 s | 1.5 s | control |

q3: with no stagger every session starts at once and lasts about 55 s, so the outage takes
the later part of every session and often runs past the last call. In this task mix the end
state shows late actions more often than early ones (`artifacts/study6s/pilots.json`,
`shown_by_position`), so what both telemetry logs lose is shown by the end state more often
than the rest. `ll_sa_hom` takes the two shares to be equal.

**Lanes.** Four runs are made at a time, as four compose projects on four kernel ports; run
`k` is made in lane `k mod 4`. The driver's `--lead` is 20 s where study 5 used 6 s (pilot 3:
with 6 s the driver refused four of eight runs because the originators were not up in time).
No file of the rig or the driver is changed for either.

**Resuming.** Each lane has a ledger (`scripts/study6_runs.py`'s `go`). A run whose start is
in the ledger without an end is closed as interrupted and is never made again. A stopped
lane is restarted with the same command.

## Which runs are analysed

A planned run is analysed when all of these hold; otherwise it is **not analysed and counts
as not covered** in every intention-to-treat reading, with its reason listed in
`confirm.json`:

1. its lane's ledger has it finished, and the machine check (`host_problems`) set nothing aside;
2. its manifest has the registered parameters, source, driver, lock file, rig files and
   images, and a clean tree;
3. the driver's integrity check passed;
4. every stress event took effect within 5 s of its time (`late_events`). The driver's
   integrity check does not look at this. Pilots 3 and 4 found kills that took 30 to 45 s to
   take effect when four lanes killed their relays in the same seconds (7 pilot runs); in the
   31 pilot runs with a schedule and no such stall the largest delay was 3.3 s
   (`artifacts/study6s/pilots.json`, `events_late_s`).

No run is replaced. The power source of a cloud VM cannot be read and the runs start anyway
(`unknown_power_ok`); a sleep would still be seen in the clocks.

## The estimators

- **Primary: `ll_sa_hom`**, as study 5 registered it (`scripts/study5_lib.py`, unedited).
- **Floors, in every table:** `trust_trace`, `union_count`, `union_bound`. There is no
  fourth witness, so no `auditor_count`.
- **Comparators with a registered reading (H5):** `chapman_te`, `ll_bic` (both as in study
  5); `ll_independence` and `ll_bic_extended` on the run's table pooled over the planes;
  `placebo_width`, the interval `[union_count, union_count + w]` with `w` the width of the
  run's own `ll_sa_hom` interval (D129); `outage_line`, a least-squares line of the hidden
  count on the span relay's outage length, fitted on every other analysed run of the
  condition, with the 0.95 quantile of its absolute training residuals as half-width. The
  outage line reads the stress schedule and other runs' true counts, which no auditor has.
- **Described only:** `seq_gap_tail`, `chapman_sa`, `ll_bic_hom`, `ll_average`, `strat_bic`.

## Hypotheses, criteria and predictions

The criteria are study 5's (coverage: the Wilson 95% lower end at or above 0.90; unbounded
intervals under 5% of planned runs). Each reading is `pass`, `missed` (the Wilson upper end
is below 0.90, or the exact lower bound on the unbounded share is at or above 5%) or
`not shown`. The predictions are the assistant's, made after the pilots below and before
any registered run.

- **H1 (primary). q1, intention to treat: `ll_sa_hom` passes.** All 150 planned runs are the
  denominator, so a pass needs at least 143 covered. If coverage is truly 0.97 and runs are
  independent the chance of 143 or more is 0.917
  (`artifacts/study6/registration-draft.json`, `readings`). Prediction: pass, held at about
  three chances in four, since any run lost to the machine is a miss.
  - **H1b, sensitivity.** A bootstrap that resamples blocks of 10 consecutive q1 runs (10,000
    draws, seed 20261203): its 2.5% point at or above 0.90. Reported with the design effect
    of the blocks. Prediction: the same reading as H1.
- **H2. q2, intention to treat.** 60 runs: a pass needs 59. Prediction: not shown.
- **H3. q3.** First the manipulation check: over the analysed q3 runs, the share of
  actions lost by both telemetry logs that the end state shows differs from the share of the
  other actions it shows by at least 0.05, either way. The pilots' q3 runs at these
  parameters gave differences of 0.17, 0.10 and 0.01 (pilots 3, 4 and 5), with `ll_sa_hom`
  covering 1 of 4, 5 of 8 and 2 of 2. Prediction: achieved, the lost being shown more, held
  weakly. Then the reading: `ll_sa_hom` intention to treat. Prediction: **missed**, with
  intervals above the true count. If the check is not achieved, q3 says nothing about the
  assumption and is reported as a failed manipulation.
- **H4. q0.** All 18 runs analysed and in none of them is the `ll_sa_hom` interval wholly
  above the true count. Prediction: held. Eighteen runs cannot pass the coverage criterion,
  so none is applied.
- **H5. q1, the comparators.** For each of the six, on the analysed q1 runs: (a) interval
  score at 95% (width plus 40 times the miss; an unbounded interval scores infinity), exact
  two-sided sign test on which of the two scores lower, Holm over the six at 0.05; (b)
  coverage, exact test on the discordant runs, Holm over the six. Each reading is `primary
  better`, `comparator better` or `not separated`. Predictions: better than
  `ll_independence` and `placebo_width` on both; not separated from `chapman_te`, `ll_bic`
  and `ll_bic_extended` on coverage; `outage_line` unknown. **A comparator that is better
  is reported as better, in the same sentence as the primary's result.**

Not registered and not to be read as tests: the split by lane and by block, every figure for
the estimators described only, and anything about q2 against q1.

## The pilots

Forty-six scripted runs (42 of them complete enough to score) on this machine before the freeze, from session seeds 5000000
upward and stress seeds 95000 upward, which no registered run uses
(`artifacts/study6s/pilots.json`, one row per run, written by `scripts/study6s_pilots.py`;
their folders are not kept in the tree). They chose the q3 parameters, the lead and the
number of lanes, and they are why rule 4 exists. What they changed, in order: pilot 1 (two
lanes) showed q3 with pace 6 moved the two shares apart by under 0.10; pilot 2 (four lanes,
pace 10) the same; pilot 3 (pace 2.5) lost four of eight runs to the 6 s lead; pilot 4
(lead 20 s) made eight runs, four with stalled kills; pilot 5 made a mix like the plan's.
The q3 design and the 0.05 threshold were chosen after seeing that `ll_sa_hom` missed in
pilots 3 and 4. H3's prediction is
therefore informed by the pilot and a miss there confirms the pilot rather than surprising
anyone.

## Analysis, once

After the last lane ends: `scripts/study6s_analysis.py --runs DIR --seal` hashes every run
folder and both ledgers into `artifacts/study6s/runs-sha256.json`; the same script without
`--seal` refuses folders that do not match, checks from each run's own `sessions.json` that
no session is in two runs, and writes `artifacts/study6s/records.json` (one record a run)
and `artifacts/study6s/confirm.json` (every reading above). The run folders are not
committed (about 300 kB each); their hashes are.

`tests/test_study6s.py` runs every function of the analysis on synthetic records with known
answers. It was written and passed before the freeze.

## What would make this wrong

- The generator makes sessions more alike than a model's, or less: coverage here says nothing
  about either direction.
- Four lanes share one docker daemon and one loaded machine, so runs made at the same time
  are not independent in their failures. The block bootstrap sees clustering in time; it
  does not see clustering across lanes within a moment.
- Rule 4 removes runs for a property of the machine. It can only lower an
  intention-to-treat reading, never raise it.
- The pooled-table comparators see one table where `ll_sa_hom` sees sessions; that is the
  comparison intended, and it is not a like-for-like one.
