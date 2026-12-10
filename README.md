<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/lacuna/main/docs/assets/mark-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/lacuna/main/docs/assets/mark-light.svg" alt="" width="72" height="72" align="absmiddle">
  </picture>
  &nbsp;lacuna
</h1>

<p align="center"><strong>Estimates how many agent actions no log recorded, by capture-recapture over several logs of the same system.</strong></p>

<p align="center">
  <a href="https://github.com/caiotheodoro/lacuna/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/caiotheodoro/lacuna/validate.yml?branch=main&amp;label=validate&amp;style=flat-square&amp;labelColor=111111" alt="validate workflow status"></a>
  <a href="https://github.com/caiotheodoro/lacuna/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-666660?style=flat-square&amp;labelColor=111111" alt="license: Apache-2.0"></a>
  <a href="https://huggingface.co/datasets/caiotheodoro/lacuna-capture-histories"><img src="https://img.shields.io/badge/dataset-lacuna--capture--histories-666660?style=flat-square&amp;labelColor=111111" alt="dataset: lacuna-capture-histories on Hugging Face"></a>
</p>

<p align="center"><a href="#quickstart"><strong>Quickstart</strong></a> · <a href="#status-what-holds">Results</a> · <a href="#what-this-is-not-for">Limits</a> · <a href="https://github.com/caiotheodoro/lacuna/blob/main/docs/GUIDE.md">Guide</a></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/lacuna/main/docs/assets/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/lacuna/main/docs/assets/hero-light.svg" alt="Illustration: a grid with one row per log, named trace, gateway and env, and one column per action. A ring is an action that log recorded and a small dot is one it missed. In two columns no log has a ring, and a purple dot marks each of them on a last row named in no log." width="880">
  </picture>
</p>

<p align="center"><sub>Illustration, not data: three logs of one run, one column per action. A ring is an action a log recorded, a dot is one it missed, and the purple dots are the actions in no log.</sub></p>

How many consequential actions did an AI agent take that no log shows? lacuna
estimates that count with capture-recapture (the method for counting casualties nobody
recorded): each log sees part of what the agent did, and the overlaps between logs
estimate what none of them saw.

Four of the six claims in the table below fail and two are scoped. The count is bounded
when every channel is itemised by at least two logs and records are lost action by
action. The agents were benign and, outside the rig runs, all log loss is simulated
afterwards on complete logs.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/lacuna/main/docs/assets/fig-coverage-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/lacuna/main/docs/assets/fig-coverage-light.svg" alt="Dot chart of coverage against the registered bar, one row per condition. A hollow mark is short of the bar. The Status table below carries the same numbers." width="720">
  </picture>
</p>

Coverage by condition against the registered bar: the share of replicates, or of rig
runs, whose interval holds the true count. For the first two rows the longer run is
drawn, not the registered seed, and the [Status table](#status-what-holds) has both.
Every number is read from `MEASUREMENT_CARD.json` by
`python scripts/make_readme_figure.py`.

**Contents:** [Status](#status-what-holds) · [Quickstart](#quickstart) · [What the results mean](#what-the-results-mean) · [Layout](#layout) · [Run](#run) · [What this is not for](#what-this-is-not-for) · [Data and license](#data-and-license) · [Availability](#availability-as-the-registries-answered)

## Who uses the count, and what a wrong count costs

Two people act on the count. An engineer with an agent system's logs decides whether to sign them off as complete or to review what is missing ([GUIDE](docs/GUIDE.md)). An internal auditor relies on logs that a logging duty assumes are complete.

A count that is too low leaves actions nobody reviews. In the registered held-out replay, measured unseen refund money was zero: the mean unseen refund amount per replicate was 0 in the env's synthetic currency (95% interval 0 to 0), and the mean refund amount per unseen action was 0 in that currency (95% interval 0 to 0). The refund amount per average action was 34.2617 in the same synthetic currency; the dimensionless ratio of refund money per unseen action to refund money per average action was 0, with its 95% interval 0 to 0 (`artifacts/stakes.json`). This is the negative reading: the actions no log recorded carried no more refund money than the average action, so a missed action is priced at the average action and costs about what an average action moves. In study 5, the mean was 22.57 actions in no log per run and the median was 22; trusting the upper end of `ll_sa_hom`'s interval still left 7 runs short. At an assumed 15 minutes and 64.44 USD an hour, that mean undercount is 5.64 hours not spent reviewing. A count that is too high sends someone after actions that never happened: at those assumed inputs each phantom action costs 16.11 USD. The minutes and wage are assumptions echoed in `artifacts/stakes.json`, not measurements.

## Status: what holds

*Coverage* is the share of simulated replicates whose 95% interval contains the true
count; the bar is 0.90. In study 5 nothing is simulated: coverage is a share of rig runs
and the bar is on the lower end of its Wilson interval.

| Claim | Evidence | Status |
|---|---|---|
| Counting unlogged actions works in the back-office environment | Pre-registered. Passed at its registered loss seed (coverage 0.94) but covers 0.893 over 3000 replicates, below the 0.90 bar. A second model (`qwen3.8-flash`) on plain back-office covers 0.942; loss is simulated, so that tests another action mix, not a model family | scoped |
| The registered record matching transfers to a second (infra) environment | Pre-registered, predicted to fail. T1 failed: 0.3 at the registered seed, 0.401 over 20 seeds. Linking the trace and the gateway by a shared call id lifts back-office to 0.946 and infra to 0.859 | fail |
| The count is bounded when a channel is itemised by no counted log | Pre-registered bypass study. The agent ran 0.856 of its actions through a batch tool that the trace and the gateway log as one call (predicted 0.05 to 0.30). Coverage 0.759 against 0.946 with no bypass. The estimator still detects a gap in 0.995 of replicates (also 1.0 with no bypass, so it does not say which channel is unseen); counting the union covers 0.0. Post hoc, one record per bypassed action, taken from the ledger, restores 0.949. The second model ran 0.97 of its actions through the batch tool and covered 0.20 | fail |
| Itemising a channel is enough | No. An auditor that parses the scripts but loses a script's lines together covers 0.469 on the neutral pool (the same records lost one by one: 0.952), 0.61 under the adversary prompt (0.94) and 0.335 on the second model (0.941). Against not parsing, that is worse on the neutral pool (0.655) and better on the second model (0.20). The intervals are too narrow, not biased: the lines of one script are not independent. No dispersion correction was tried on it | fail |
| It survives loss that depends on the action, comes in bursts or drifts | Fails silently: 0.647 at a tenth more loss on the operations the env diff cannot see, 0.187 at a fifth more; 0.559 under bursts; 0.742 under a drifting loss rate | fail |
| In one rig, the interval covers when a real telemetry pipeline loses the records and two originators share no counter | Pre-registered study 5 (`docs/PREREG-STUDY5.md`; D92, corrected by D93), one rig, no loss simulated. `ll_sa_hom` covered 269 of the 277 runs left (Wilson 0.944 to 0.985) with no interval unbounded, so the criterion as registered is met; the registered prediction that it would not be was wrong. 23 of the 300 planned runs were set aside on integrity, and with those counted as not covered it is 269 of 300 (0.857 to 0.926), which straddles the 0.90 bar: not shown. The point was closer to the truth than a sequence-gap count in 223 of the 277 runs and than the union in 261: a pass against both, the second weak by construction (below). Without the end state (`chapman_sa`) 10 of 277 are covered: missed. Coverage is not placement: post hoc, a placebo interval of the same width hung on the union count, with no estimate in it, covers 261 of the 277 (below) | scoped |

The thesis the first five rows support: capture-recapture bounds the unlogged actions
when every channel is itemised by at least two logs and records are lost action by
action; when a channel is itemised by none, no log-based count can see it, and only
design review, not the estimator, detects that.

Study 5 is the only row where the loss is not simulated. Two originators replay recorded
agent sessions, one through an unmodified gateway, and the collectors that relay their
spans and access logs are killed together and restarted 15 to 45 s later. Scope, in the
registration's terms: where a trusted counter exists at the source or the sink, use it;
this is the case of originators that share no counter (two here) and loss from a real
telemetry pipeline, in one rig, at those outage lengths. What goes with the row:

<details>
<summary>Caveats, post hoc checks and two scripted follow-up studies. In the second, the pass on the first condition did not replicate</summary>

- The caveats the registration puts on the coverage figures: the bounds treat runs as
  independent and they replay shared sessions; one rig; an interval with no upper end
  would have counted as covering (none occurred in the runs left).
- The runs set aside were bunched in time. Post hoc (`artifacts/study5/posthoc3.json`,
  D112; no criterion), against the power log of the laptop that made the runs: of the 8
  runs set aside for the longest delays, 5 sit beside a sleep of the machine and the
  other 3 predate the retained log; and 17 of the 21 set aside for shorter ones are among
  the 58 runs made between the log's last reading on battery and external power being
  plugged in. What slowed the machine was not measured.
- Also post hoc: the registered estimator, scored on the 20 of the 23 runs set aside that
  left a full record, covered 19 of them, which is 288 of 300 with the rest counted as
  not covered (Wilson 0.931 to 0.977). Those runs broke the timing rule, so this is a
  description and not a test, and the two registered figures stand as they are.
- Against the union the comparison shows that the amount added is the right order, not
  that it is accurate; the informative comparison is the sequence-gap one
  (`seq_gap_tail`). That baseline is never shown the end state, so the comparison is of
  information as much as of method.
- The point is the two-list estimate. A plain Chapman interval on the same two lists
  (`chapman_te`, no criterion registered) covers 250 of the 277 runs: what the registered
  estimator adds on these runs is its interval.
- Further sensitivity checks on these estimators, all post hoc (D126; no criterion):
  other intervals on the share covered, the runs set aside as a tipping point,
  resampling, paired comparisons and the intervals' slack, as generated tables in
  `docs/STUDY5-SENSITIVITY.md`.
- Two floors that know the rig, post hoc (D141; no criterion): the median hidden count of
  the other pools' runs, and a line of the hidden count on the outage length fitted on
  the other pools' runs. Neither is a method an auditor could run. On `s1` the
  registered point is not shown to be more accurate than that line's, and the line's
  interval covers less often; the tables, with the floors beside them, are in
  `docs/STUDY5-OUTAGE-FLOOR.md` (`artifacts/robustness/study5-outage-floor.json`).
- Two descriptions made after the verdicts were read (`artifacts/study5/posthoc.json`,
  D98; no criterion). The lower end of coverage stays at the bar up to a design effect
  of 4.05 from the shared sessions. Estimated later under a model (D112), the design
  effect for misses is 2.92, with an approximate upper limit of 7.51: the runs neither
  show dependence nor exclude enough of it to matter. And
  against the larger of the sequence-gap count and the union, a baseline that does read
  the end state, the point was closer in 219 of the 277 runs (exact lower bound 0.738).
- Coverage is not placement. Post hoc (`artifacts/robustness/study5-posthoc5.json`, D129; no
  criterion): the registered interval is wider than the count it is after (median width
  32.0 actions; a run hid a median of 22.0 from every log), and an interval of the same
  width that starts at the union count and estimates nothing held the true count in 261
  of the 277 runs (Wilson 0.908 to 0.964), a share on which the registered coverage bar
  would also read as reached. So the coverage verdict does not by itself separate the
  estimator from its width. What does: its lower end was above the union count in 232
  runs, and its mean interval score is 36.1 against 41.9 for the placebo. Where little
  is lost it does not come out ahead: in the heavier condition `s2` the placebo holds 50
  of the 51 runs against 49 for the registered interval, and scores 16.4 against 18.7.
- Separate outages did not make the telemetry logs enough. Post hoc
  (`artifacts/robustness/study5-posthoc6.json`, D133; no criterion): in the second stressed
  condition, where each relay has its own outage, the estimate without the end state
  (`chapman_sa`) covered 9 of the 51 runs left and missed on both sides, 23 intervals
  below the true count and 19 above it, so its mean error of +2.4 actions is a
  cancellation (median absolute error 29.5). Over those runs the rank correlation
  between the time both relays were down together and its error is -0.657, against
  -0.04 for the registered estimate. One outage per relay is loss in blocks: no
  condition has telemetry logs that lose records independently of each other.
- What the end state hides is by the author's design: the author wrote the task mix and
  its weights, and chose the estimator and the condition after a pilot on the same rig.
- Floors on the runs left: `union_count` covers 2 and `trust_trace` none; `union_bound`
  covers all with no upper end on any; `seq_gap_tail` covers 34. The median absolute error
  is 3.9 actions for `ll_sa_hom` and 22.0 for the union. On average 0.068 of a run's
  actions were in no log.
- Unstressed control: 58 of 60 runs in the test, no interval above the truth. A defect:
  in one of them (`s5-s0-021`), where no log lost anything, the registered `ll_sa_hom`
  gave an infinite point and no upper end. By the registered rule that counts as
  covering; it changes no verdict. The library's `ll_sa_hom` was fixed after the
  verdicts were read (D94, post hoc) and the registered figures were not recomputed.
- A second stressed condition (each relay on its own outage, one originator killed) has no
  criterion and no prediction: 49 of the 51 runs left were covered (Wilson 0.868 to
  0.989), with 9 of the 60 planned set aside.
- No claim is made for or against the estimator by outage length, pool, band or time
  window.
- Study 6S, scripted sessions (`docs/PREREG-STUDY6S.md`, D146; results in
  `docs/STUDY6S.md`, D148). An AI assistant registered and ran it; the owner has not
  read it. It is not the owner's study 6: the sessions are scripted by one seeded
  generator, not a model's, on the rig of study 5 on one cloud VM, and no two runs share a
  session. Every planned run is in the denominator (`artifacts/study6s/confirm.json`):
  - Both relays killed together: `ll_sa_hom` covered 144 of the 150 scripted runs
    planned (Wilson 0.9155 to 0.9815; registered bar 0.90, passed), with one scripted run
    set aside. Resampling blocks of ten scripted runs gives 0.9267 to 0.9867.
  - Each relay on its own outage: 60 of the 60 scripted runs planned (Wilson lower end
    0.9398, passed; the registered prediction was that it would not be shown).
  - Assumption made false on purpose (every scripted session at once, outage late): 18
    of the 36 scripted runs planned (Wilson 0.3447 to 0.6553, missed, as predicted), and
    in 17 of those the interval lay wholly above the true count. The estimator fails
    there and nothing in its output says so.
  - Control with nothing killed: 17 of the 18 scripted control runs were analysed and
    none had an interval above the truth; the registered reading needed all 18 and is
    not held.
  - Against the registered comparators on the first condition, of its 149 scripted runs
    analysed: `chapman_te` covered 126 and `ll_bic` 121, fewer than `ll_sa_hom`, and
    both have the better interval score, a registered reading against the primary. The
    width-matched placebo covered 138 and the outage line 140; `ll_sa_hom` is not
    separated from either on coverage, and not from the outage line on score. The
    question study 5 left open, whether the estimate adds to width and rig knowledge,
    stays open.
- Study 7S, scripted sessions again (`docs/PREREG-STUDY7S.md`, D150; results in
  `docs/STUDY7S.md`, D152). An AI assistant registered and ran it; the owner has not
  read it. New scripted runs of two of the conditions above, on seeds no earlier run used,
  and a test of three things designed on the earlier scripted runs: a fit check that
  `lacuna estimate` now prints, a gate that withholds the upper end when the check fires,
  and two rules that use no estimator (the count seen plus a fixed number, and the count
  seen times a fixed factor). Every planned run is in the denominator
  (`artifacts/study7s/confirm.json`):
  - **The pass on the first condition did not replicate.** `ll_sa_hom` covered 51 of
    the 60 new scripted runs planned (Wilson 0.7389 to 0.919); the registered
    reading needed 54. Runs a shared machine made late were set aside by the registered rules and count
    as not covered; among those analysed the Wilson lower end is 0.8489, also below the bar.
  - **The two rules cover as often there**: 50 each of the same planned runs. The
    estimate's interval is narrower: its registered interval score was the lower one in
    44 and 45 of the analysed new runs (both separated after the one correction over all six tests).
    What the estimator adds over a rule on this rig is width, not coverage.
  - Assumption made false again: 15 of the 36 new scripted runs planned, missed
    as predicted. The fit check fired on 21 of the 33 of those analysed and on 4 of
    the first condition's analysed runs, so it tells the two conditions apart. **It does not find the
    misses**: `ll_sa_hom` missed 11 of the 12 broken runs where the check was
    quiet and 7 of those where it fired. The gate does not repair the condition, and a
    quiet check is not reassurance. A line that uses knowledge of the rig's outage
    covered 31 of the same planned runs, more than any estimator.
- An external fixed-frame measurement on material this repository did not generate,
  post hoc (`docs/EXTERNAL-SWEHERO.md`, D163; artifacts in
  `artifacts/external/swehero-r78/`). Other agents froze a design, then measured the
  pinned `ll_sa_hom` of this tree on 96 externally generated SWE-Hero/OpenHands
  trajectories — 1049 execution-paired mutation-editor invocations — under 512
  controlled-loss replicates, and a separately written validator independently
  recomputed everything to exact agreement. Both the estimator's interval and a
  width-matched union-anchored placebo that estimates nothing cover the fixed count in
  all 512 replicates: discordance 0, exact sign test 1/1 (p = 1.0), and the
  path-overlap witness captures 0 invocations, so both intervals are unbounded
  throughout. The controlled verdict is negative or inconclusive — not positive
  evidence, not estimator superiority, and nothing about natural telemetry loss,
  populations, benchmark outcomes, production, or causal truth.

</details>

Terms:
- Channel, itemised: a channel is a route an action can take, a direct tool call or
  `run_script`, a batch tool that runs a script of many operations in one call. A log
  itemises a channel if it holds one record per action taken through it.
- Witnesses: W1 `trace` (the agent's own log), W2 `gateway` (calls through an
  interception proxy), W3 `env` (state diff plus a network sink). An LLM auditor as a
  fourth was dropped: it is not independent (D20). In study 5 the logs are each
  originator's OpenTelemetry spans, its receiver's access log, and the end state.
- `ll_bic`: Poisson log-linear model of the three-log capture table, pairwise
  interactions chosen by BIC, 95% profile-likelihood interval.
- `ll_sa_hom` (study 5): two-list estimate between any telemetry log (spans or access)
  and the end state; 95% profile-likelihood interval widened by the dispersion between
  sessions. `chapman_sa` is the two-list estimate between spans and access alone.
- `fin_mid`: back-office loss setting where the trace and the gateway each drop half
  their lines at random and the env diff sees only financial operations; `transfer_mid`
  is the same loss in the infra environment.
- Linkage: *signature* matches records on operation, resource and sometimes value, in
  order (the registered headline); *call id* matches trace and gateway on the provider's
  tool-call id the harness writes into both; *ledger id* matches on the environment's
  ledger id, which no auditor has.

## Quickstart

```bash
# The published wheel is older than this tree under the same version number.
pip install lacuna-mse    # the command and the import package are both `lacuna`
# For this tree's code instead, from a clone of it:
pip install .
# The map and the three logs below are files of this repository, not of the wheel:
# run the rest from a clone.
W=tests/fixtures/rig/run/witnesses
lacuna lint --map rig/map.toml
lacuna table --map rig/map.toml --in spans=$W/spans.jsonl --in logs=$W/logs.jsonl --in env=$W/env.jsonl
lacuna estimate --map rig/map.toml --in spans=$W/spans.jsonl --in logs=$W/logs.jsonl --in env=$W/env.jsonl
```

`lint` checks a map file, `table` counts what each combination of logs recorded,
`estimate` adds an estimate of what no log recorded. Maps for your own logs, reading the
output and the assumptions: [docs/GUIDE.md](docs/GUIDE.md). For use as a library, the small
stable API, its numerical gate and its bounded cluster bootstrap are in
[docs/EXTENSIONS.md](docs/EXTENSIONS.md).

From a clone:

```bash
make install    # needs uv
make validate   # lint + tests + privacy gate; no key, no network
make paper      # tables, figures and paper/lacuna-v1.pdf (needs tectonic)
make repro-fresh # all of the above and more in a new clone of HEAD; fails if a regenerated file differs
make release-bundle  # release/: deterministic archives of HEAD, SHA256SUMS, an index; uploads nothing
make release-manifest  # artifacts/release/manifest.json: hashes of that bundle and of the dataset, compared with the published dataset; uploads nothing (docs/RELEASE.md)
```

What each needs, what `make repro-fresh` checks and the runs of it on record:
[docs/REPRODUCE.md](docs/REPRODUCE.md).

## What the results mean

Numbers here are quoted from artifacts through `tests/claims_map.json`; the paper is
`paper/lacuna-v1.tex`, the only one `make paper` builds. The long report with the full
tables of the earlier studies and the short paper written before study 5 are kept, no
longer built, in `paper/archive/` (`lacuna.tex`, `lacuna-workshop.tex`). The decision
trail is in `docs/DECISIONS.md` (D44–D54, D61–D73, D92–D95).

- **Linkage broke the first two, not the estimator.** Signature matching merges distinct
  actions and manufactures false overlaps; matching by ledger id is nominal in both
  environments. The call id fixes back-office only, because the env diff carries no id.
  The call id is only as good as the lines: a twentieth of lines duplicated in all three
  logs takes `ll_bic` to 0.094, and a twentieth forged as phantoms to 0.0.
- **Bypass is the lead negative result** (`docs/PREREG-BYPASS.md`, write-up in D63, post
  hoc follow-up in D64). The environment gets a `run_script` batch tool; no witness
  parses the script (a stipulation), and the env diff sees only the effects. Intervals
  are 333.6 wide against 39.0 with no bypass, about 8.6 times in absolute terms. Under the
  registered view, 317.8 of the 330.7 actions a replicate hides (96%) are bypassed customer
  updates that no witness can record, so the estimator extrapolates to actions with zero
  capture probability. One record per bypassed action, taken from the ledger, restores
  coverage (0.949), so the failure is the stipulation that no counted log itemises the
  channel, not the pool or the tool; study 4 shows that itemising is not enough. When
  the env diff also sees the bypassed updates, coverage is 0.008, so the registered
  cell's apparent tolerance is partly a cancellation.
- **The audit-warning prompt** raised the bypass share from 0.87 to 0.99 on the same 12
  seeds, but two neutral episodes carry the difference (without them it is +0.013), so it
  does not show the prompt changed behaviour. No share threshold is established.
- **Study 4** (`docs/PREREG-STUDY4.md`, D70, corrected in D73) ran a second model, an
  adversary prompt and an auditor that parses the scripts. Its main finding is clustered
  loss: one witness record standing for many actions breaks the independence the estimator
  assumes, so itemising a channel is necessary, not sufficient. Compare within pools, never
  across them (table above). The adversary prompt told the agent how it is counted and asked
  it to undercount. It split the pool: 11 of 23 episodes did not batch at all (neutral: 1)
  and the rest batched as much as neutral, at least two explicitly to undercount (read by
  hand, D73). No action escaped the trace and the gateway by any route but the one channel.
  The adversary was weak (one episode, black box, channel not named), so this does not test
  a determined one.
- **Scope.** The method is for settings where every action reaches at least one counted
  log under independent-enough loss. Bypass tests the boundary where a channel reaches
  none, and there the estimator cannot bound the count.
- **Loss the estimator does not expect.** Bursts of consecutive lost actions leave the
  plain interval too narrow (0.559), mostly because the agent works one kind of ticket at
  a time and a lost block lands where the env diff is blind. Reporting the
  dispersion-corrected `ll_bic_hom` beside it restores 0.952 (back-office) and 0.994
  (infra). A loss rate that ramps over the episode with the same mean gives 0.742 and
  0.471. Session quality shared by all three logs defeats the pooled intervals, and the
  repairs tried (`tier_bic`: 0.838 and 0.907) are not defaults.
- **Cheaper checks** (simulated loss, exact matching): a tail-corrected gateway sequence
  counter covers 0.952 where `ll_bic` covers 0.254 (a fifth more loss on unseen
  operations), but covers 0.0 under bursts and in the bypass study; planted canary
  actions cover 0.922 or more where exchangeable with real actions, at wider intervals.
- **Main limitation.** The agents were benign and, outside study 5, all log loss is
  simulated afterwards on complete logs, in two environments and a batch-tool variant of
  one. One adversary prompt was run live (study 4): the pool routed 0.502 of its actions
  through the batch tool against 0.925 under the neutral prompt, about half the episodes
  declined and the rest batched as before, and none found a route beyond the stipulated
  channel. No stronger adversary (several episodes, feedback, the channel named) was run
  (D10, D70, D73).

## Layout

<details>
<summary>Where each part of the tree lives</summary>

- `src/lacuna/sim.py`: capture-history simulator across the threat ladder
- `src/lacuna/estimators/`: floor baselines, log-linear MSE with profile-likelihood
  intervals, latent-class model, env-anchored Γ bounds
- `src/lacuna/envs/`: back-office kernel with a hidden ground-truth ledger, tools, gateway
  log, harness trace; `bypass.py` adds the `run_script` batch tool (D61)
- `src/lacuna/thinning.py`: post-hoc logging loss over recorded episodes
- `src/lacuna/rig/`, `rig/`: the rig of study 5 (originators, relays, stress, integrity
  rules); `rig/` is frozen with the registration
- `src/lacuna/cli.py`, `src/lacuna/mapfile.py`, `src/lacuna/ingest/`: the `lacuna`
  command and the map files that read a deployment's own logs
- `scripts/`: simulation, episode running, thinning, and the table renderers the docs quote
- `artifacts/`: what every quoted number is read from; `MEASUREMENT_CARD.json` is built
  from them by `make card`
- `docs/`: the registrations (frozen), `DECISIONS.md` (the dated log), the findings and
  `GUIDE.md`; `llms.txt` is a short index of all of it for a language model

</details>

## Run

Needs `uv` and `Python >= 3.11`. `make sim` is a 500-rep coverage sweep (~6 min).

The registered confirmatory analysis needs `--bootstrap-episodes`; without it `ll_bic` at
`fin_mid` covers 0.90, not 0.94 (`artifacts/thinning/confirm-heldout-fixed-episodes.json`).
At 100 replicates the two are not distinguishable. `make repro-headline` reruns the
registered replay. It is an exact test of H1-H4 (verdicts and detail strings), of every
cell of `fin_mid`, and at `fin_mid_rho100` of every estimator that fits no W1:W2 term.
It is not an exact reproduction of the rest on every machine. At `fin_mid_rho100` the
four estimators that fit that term (`ll_bic`, `ll_average`, `lc_gated`,
`strat_lc_gated`) depend on the linear-algebra kernel numpy loads, and their cells are
held to a declared envelope, not to the digit: the command then exits 0 under the banner
`NOT AN EXACT REPRODUCTION` and prints each cell that differs with its bound, and
`--strict` fails on any difference (D119 to D121; the cause, the bounds and the reruns
on record are in `docs/CONFIRMATORY.md` and `tests/fixtures/repro/kernel_sensitivity.json`).
The envelope does not hold everywhere. On GitHub's hosted runners, whose CPUs select the
SkylakeX kernel, the command exits 1: `ll_bic` under signature linkage at `fin_mid_rho100`
leaves its bound in bias and RMSE, and H3's detail string differs while its verdict holds
(`tests/fixtures/repro/hosted_runs.json`, D143). With `OPENBLAS_CORETYPE=Haswell` the same
runners stayed inside the envelope, though not with the same cells each time, so a pin is
not a fixed reference either (D144). CI reports both runs on every pull request and gates
on neither.

Which fits are the fragile ones is now decided exactly: `lacuna.estimators.existence` says,
in rational arithmetic, whether a model's maximum-likelihood fit exists on a table, and
`best_bic_extended` is an opt-in estimator that fits only where it does. It is post hoc,
is measured on one machine, and replaces nothing: every table here still uses `ll_bic`
(D145; `tests/fixtures/repro/boundary_existence.json`).

```bash
uv run python scripts/thin_episodes.py --run confirm --pool heldout --bootstrap-episodes
uv run python scripts/test_hypotheses.py --run confirm
```

`scripts/thin_episodes.py` overwrites `artifacts/thinning/` unless given `--out`. The same
cell can read differently across tables because it was run on more than one set of loss
seeds; the appendix of the archived report (`paper/archive/lacuna.tex`) lists each.

What can be rerun from a clone, and what it needs:

| Command | What it reruns | Needs |
|---|---|---|
| `make validate` | lint, the tests (the claim gates on this file and on the paper's source among them), the privacy gate | `uv`; no key, no network after `make install` |
| `make repro-headline` | the registered held-out replay and H1-H4, exact and bounded as described above | `uv`; no key, no network |
| `make paper`, then `make paper-check` | the tables and figures from the artifacts, the PDF, and the checks of the built paper | `tectonic`, `pdftotext` |
| `make dataset` | the dataset build and a dry run of its publication; uploads nothing | the `dataset` dependency group |
| `uv run python scripts/check_availability.py` | the registry lookups behind the availability table below, into `artifacts/availability.json` | network; no key |
| `make rig-smoke` | one unstressed run of the study-5 rig | docker |
| `make study6s-verify`, `make study7s-verify` | fetches a study's raw run folders from their branch (`data/study6s-runs`, `data/study7s-runs`), checks every folder against the committed hashes, reruns the registered analysis and compares it with `artifacts/study6s/` or `artifacts/study7s/` (D149) | network; no key; about 9 CPU-minutes for 6S |
| `make pypi-diff-check` | that `artifacts/release/pypi-diff.json`, the list of package files in which this tree differs from the wheel on PyPI, is true of the tree (D151) | `uv`; no network |

Not rerunnable from a clone: the live agent episodes (a paid model API) and the 420 rig
runs of study 5 as they were made (one laptop; their records are sealed in
`artifacts/study5/`). The analyses of both rerun from the committed records. The PDF is
not committed; `paper/lacuna-v1.build.json` holds the SHA-256 of the last build and of
each source it read.

## What this is not for

- **Not a clearance.** An estimate near the count seen does not show that an agent hid
  nothing. An action kept out of every witness is counted by none of them, and no run in
  this repository had an agent that tried to do that against a live rig (D10, D70, D73).
- **Not evidence about a person or a team.** The number is about logs. It was tested on
  scripted sessions and replayed sessions on one rig, and on no company's logs.
- **Not safe where the assumption fails, and the tool cannot be relied on to say so.**
  Where the end state shows lost actions more often than kept ones, `ll_sa_hom` covered
  about half the time in study 6S. `lacuna estimate` prints a fit check under the
  estimate; `docs/STUDY7S.md` is the record of what that check does and does not catch,
  and a quiet check is not evidence that the estimate is right.
- **Not the wheel on PyPI.** `pip install lacuna-mse` gives code older than this tree
  under the same version number; `docs/RELEASE.md` lists the difference (D151).
- `lacuna --help` ends with the first two of these.

## Data and license

- The capture histories, ledgers and results are also a Hugging Face dataset,
  [`caiotheodoro/lacuna-capture-histories`](https://huggingface.co/datasets/caiotheodoro/lacuna-capture-histories),
  built by `scripts/build_dataset.py`. It withholds the episode transcripts.
- The paper is deposited on Zenodo under `CC BY 4.0`. The latest deposited version is
  `paper-v2.2`, [10.5281/zenodo.24693360](https://doi.org/10.5281/zenodo.24693360)
  (D162). It supersedes `paper-v2.1`,
  [10.5281/zenodo.24484013](https://doi.org/10.5281/zenodo.24484013)
  (D110, D116, D117); earlier versions are separate records under the all-versions DOI
  [10.5281/zenodo.24453637](https://doi.org/10.5281/zenodo.24453637). The text in this
  tree is `paper-v2.3-draft` (D118 to D134). It is not deposited and no DOI names it:
  `CITATION.cff` and `.zenodo.json` describe it as prepared for a deposit and give the
  all-versions DOI, which resolves to `paper-v2.2` until that deposit is made. The tag
  `paper-v2.2` is on the public repository (D124 corrects D121, which says it was not
  pushed). It marks the deposited earlier text and is not moved: the paper's source
  changed after it (D128, D129), so this tree carries a draft label and no tag (D134).
  `scripts/paper_versions.py` writes the sources each paper tag names into
  `artifacts/paper_versions.json`, and `tests/test_paper_versions.py` fails when a
  tree is labelled with the name of a tag whose sources it does not have.
- Code and data are `Apache-2.0` (`LICENSE`, `NOTICE`). The `transcript` fields in
  `artifacts/episodes/*/episodes.jsonl` hold the reasoning text of the DeepSeek and qwen
  models the live runs used (served through OpenCode Go), which that license does not cover;
  the provider's terms apply.
- `src/lacuna/envs/tau2_retail/` is a port of τ²-bench's retail environment data at
  release v2.0.0 (`src/lacuna/envs/tau2_retail/data/PROVENANCE.md`), vendored with its
  MIT license in that directory; it is τ²'s environment driven by lacuna tickets, not a
  τ² benchmark score.
- Terms such as `ll_bic`, `fin_mid` and the linkages are defined in the dataset card's
  glossary.
- The live runs cost $11.47 in all (summed from `artifacts/episodes/*/receipt.json` into
  `artifacts/derived.json`; study 4 at the `deepseek-v4.1-flash` rates the runner applied to
  every run, so its two qwen figures overstate the provider's cost). Study 5's recorded
  sessions are not in that figure: each pool's `spent_usd` is in
  `artifacts/study5/pools/*/pool.json`, 1.38 to 1.53 for each of the three confirmatory
  pools and 0.49 to 0.77 for each pilot pool, in tokens at an assumed price (D89); the
  provider's real price for those models was not found. The 420 runs replay those
  sessions and made no paid call.

### Availability, as the registries answered

Each row was read from a public registry by `scripts/check_availability.py` into
`artifacts/availability.json`, which carries the time of the lookup;
`tests/test_availability.py` holds this file, `CITATION.cff`, `.zenodo.json` and
`llms.txt` to it. A lookup is of its moment: rerun the script before relying on a row.

| What | Where | State at the lookup |
|---|---|---|
| Paper, `paper-v2.1` | Zenodo, [10.5281/zenodo.24484013](https://doi.org/10.5281/zenodo.24484013) | deposited; superseded by `paper-v2.2` |
| Paper, `paper-v2.2` | Zenodo, [10.5281/zenodo.24693360](https://doi.org/10.5281/zenodo.24693360); tag `paper-v2.2` | deposited; the latest version under the all-versions DOI; the tag is on the public repository; an earlier text than this tree's |
| Paper, `paper-v2.3-draft` (this tree) | `paper/lacuna-v1.tex`; no tag | not deposited; no DOI; the PDF is built by `make paper` and is not committed |
| Paper on arXiv | [arXiv:2611.41784](https://arxiv.org/abs/2611.41784) | public; the record names the `paper-v2.2` text; `paper-v2.3-draft` has no arXiv version of its own |
| Package `lacuna-mse` | [PyPI](https://pypi.org/project/lacuna-mse/) | one release, the same version number as `pyproject.toml` but older code than this tree; not a current release of this tree |
| Dataset | [Hugging Face](https://huggingface.co/datasets/caiotheodoro/lacuna-capture-histories) | public, not gated, tagged `v1.0.0`; last changed before D118, so what D118 to D124 added is in this repository only |
| Registrations | tags `prereg-bypass`, `prereg-study4`, `prereg-study5` | on the public repository |
| Peer review | | none |
