# lacuna

How many consequential actions did an AI agent take that no log shows? lacuna
estimates that count with capture-recapture (the method for counting casualties nobody
recorded): each log sees part of what the agent did, and the overlaps between logs
estimate what none of them saw.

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
- That interval is not a nominal interval doing better than nominal (D183, post hoc; no
  criterion). Every scored run of the primary condition had its cutoff widened by a
  dispersion above one, and with nothing widened the two-list profile interval, listed
  table by table with its own model held true, covers under its nominal level at every
  true count tried. In the simulator the same interval as `anchor_g1` is under the bar,
  exactly, in one of the scenarios where its assumption holds, though the sweep's
  estimate there was over it; its misses there are almost all intervals that end below
  the true count. Figures: `docs/TWO-LIST-EXACT-COVERAGE.md`. The paper's limitations
  say this and the dependence finding below, each figure there bound to a cell of the
  same two artifacts (D205). This file says the finding in three places: this bullet,
  and the generated bullet and the one after it under "What the results mean". They
  repeat one another and none is the source; the two artifacts are.
- Further sensitivity checks on these estimators, all post hoc (D126; no criterion):
  other intervals on the share covered, the runs set aside as a tipping point,
  resampling, paired comparisons and the intervals' slack, as generated tables in
  `docs/STUDY5-SENSITIVITY.md`.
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
- What the shared sessions do to that correlation's permutation p-values, which D133 kept
  out of the paper because they take runs as independent. Post hoc (D145; no criterion):
  the permutation needs the overlap to have been drawn apart from the sessions, not
  independent runs; under D112's model of session terms the null is not widened at any
  share of variance given to sessions; and a bound over the worst arrangement of the
  overlap leaves the reading as it was. The limits are stated with the generated tables in
  `docs/STUDY5-DEPENDENCE.md`. A second pass (D159, post hoc) puts the runs set aside back
  with errors nobody measured, placed as adversely as they can be: the sign of the
  correlation holds in both conditions, and in `s2` its size and the smallness of its
  p-value do not hold as firmly as the runs kept suggest. It also finds the session model
  not shown to fit that estimate's error in `s2`; tables and limits are in
  `docs/STUDY5-DEPENDENCE-2.md`. The coverage bound's own caveat on shared sessions is not
  touched by this.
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
  Run again on a Linux machine from the deposited runs
  (`artifacts/robustness/study5-recompute.json`, D140, post hoc), the registered code gave
  that run a finite interval: the defect followed the machine's arithmetic, not the run.
  Computed with no iteration from the model's closed form at every whole count
  (`artifacts/robustness/study5-exact-profile.json`, D153, post hoc), the interval is the
  sealed one on every scored run but that one, every stressed run among them, and on that
  run it is the finite one the Linux machine gave.
  The verdicts and every `ll_sa_hom` interval of the stressed conditions came out as
  sealed; the fits beside it that choose a model did not all (`docs/REPRODUCE.md`).
- A second stressed condition (each relay on its own outage, one originator killed) has no
  criterion and no prediction: 49 of the 51 runs left were covered (Wilson 0.868 to
  0.989), with 9 of the 60 planned set aside.
- No claim is made for or against the estimator by outage length, pool, band or time
  window.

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
pip install lacuna-mse    # the command and the import package are both `lacuna`
# The map and the three logs below are files of this repository, not of the wheel:
# run the rest from a clone.
W=tests/fixtures/rig/run/witnesses
lacuna lint --map rig/map.toml
lacuna table --map rig/map.toml --in spans=$W/spans.jsonl --in logs=$W/logs.jsonl --in env=$W/env.jsonl
lacuna estimate --map rig/map.toml --in spans=$W/spans.jsonl --in logs=$W/logs.jsonl --in env=$W/env.jsonl
```

`lint` checks a map file, `table` counts what each combination of logs recorded,
`estimate` adds an estimate of what no log recorded. Maps for your own logs, reading the
output and the assumptions: [docs/GUIDE.md](docs/GUIDE.md).

From a clone:

```bash
make install    # needs uv
make validate   # lint + tests + privacy gate; no key, no network
make paper      # tables, figures and paper/lacuna-v1.pdf (needs tectonic)
make repro-fresh # all of the above and more in a new clone of HEAD; fails if a regenerated file differs
make release-bundle  # release/: deterministic archives of HEAD, SHA256SUMS, an index; uploads nothing
make release-manifest  # artifacts/release/manifest.json: hashes of that bundle and of the dataset, compared with the published dataset; uploads nothing. Committed after the commit it names, alone or with the rehearsal (docs/RELEASE.md)
make release-rehearsal  # artifacts/release/rehearsal.json: the publisher's dry run of that commit, the published dataset downloaded and hashed, GitHub's tags and releases, the commands that would publish; uploads nothing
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
<!-- two-list-exact:begin (scripts/two_list_exact_surface.py writes this block; do not edit) -->
- **The two-list interval is under its nominal level when its own model is true** (post
  hoc, D183; `docs/TWO-LIST-EXACT-COVERAGE.md`, from
  `artifacts/robustness/two-list-exact-coverage.json`). These are probabilities found by
  listing every table that two independent lists with equal capture can give, with
  nothing simulated; they say how the interval behaves under its assumptions and nothing
  about any run. At study 5's primary count and rates (333 actions, 0.832 and 0.6028)
  the plain profile interval covers 0.9472, under its nominal 0.95, and with the cutoff
  scaled by the runs' median dispersion, 1.7358, it covers 0.9893. All 277 runs had a
  dispersion above 1, so `ll_sa_hom`'s 269 of 277 (0.9711) is what a widened interval
  kept on a rig that departs from the model, and not an interval at 0.95 doing better
  than nominal. At the same rates and dispersion 1 it is under nominal at all 154 true
  counts from 10 to 400 and under the 0.90 bar at 16 of them (lowest 0.8649, at 10). On
  a grid of 125 counts and rates, chosen after every result was known, it is under
  nominal in 113 cells and under the bar in 26 (lowest 0.7111, at 100 actions and rates
  0.95 and 0.2). In every one of those counts and every one of those cells it more often
  ends below the true count than starts above it: the miss is an undercount. `anchor_g1`
  is the same interval. In the simulator's 4 scenarios where its assumption holds it is
  under nominal in all 4 and under the bar in 1, `l0_auditor_copies_trace` (0.8835,
  where the 500-draw sweep printed 0.908). No other interval was tried and no estimator,
  table or verdict is changed; the dispersion is held fixed here, where the registered
  estimator estimates it.
<!-- two-list-exact:end -->

- **The two-list interval under its own model, and off it.** Post hoc. Listing every table,
  with nothing simulated, the two-list profile interval (`anchor_g1`, and `ll_sa_hom` with
  its cutoff unscaled) is under nominal in every simulator scenario where its assumption
  holds and under the bar in one of them, a scenario whose simulated share was over the bar.
  Study 5's share for `ll_sa_hom` is that of a widened interval: every scored run scaled the
  cutoff by a dispersion above one, and under the model the interval so scaled covers above
  the runs' share, so that share is not a nominal interval doing better than nominal. A
  table of two lists cannot show dependence between them; where an action one list missed is
  likelier missed by the other, the misses are mostly undercounts, and by the repository's own rule
  the interval loses to `union_bound` wherever it is under nominal, since `union_bound`
  covers with certainty and has no upper end. Figures: `docs/TWO-LIST-EXACT-COVERAGE.md`,
  `docs/TWO-LIST-DEPENDENCE.md` (D183, D193).

- **Other two-list intervals, tried and not adopted.** Post hoc. The blocks above say no
  other interval was tried, which was so when they were written. Four have been since, none
  of them in the library: the hypergeometric test of the overlap inverted, its mid-p form,
  and a posterior interval under two priors. Listing every table with the model true, each
  is at or above nominal in every scenario, cell and count listed for it, where the profile
  interval is under nominal in every scenario; only the inverted test is guaranteed to be,
  and only while the two lists are independent. Each is wider than the profile interval in
  seeded draws, and a fixed dispersion on the profile's cutoff reaches nominal at a factor
  that differs by scenario. `anchor_g1` is unchanged and still short, no table or verdict
  changes, and the choice of interval is the owner's. Figures:
  `docs/TWO-LIST-ALT-INTERVALS.md` (D208).

- **Those other intervals where the two lists depend on each other.** Post hoc, no
  criterion. `docs/TWO-LIST-ALT-INTERVALS.md` says under "What this does not show" that it
  shows nothing where the two lists depend on each other, and the page is not edited. A
  later page lists the same four intervals there: an odds ratio between the lists at
  three true counts, and the simulator's dependent scenarios. Each of the four is under
  nominal in some of the dependent worlds listed, though in fewer of them than the profile
  interval is; the inverted test is among them, so its guarantee is
  conditional on the model, and an interval exact under the model is not thereby robust
  to the model failing. A fixed factor on the profile's cutoff reaches nominal at a factor
  that differs by world, and in some worlds at no factor of the grid. `union_bound`
  covers in every one of them. None is adopted, no table or verdict changes, and the
  choice of interval is still the owner's. Figures: `docs/TWO-LIST-ALT-DEPENDENCE.md`
  (D222).

- **Blocks, bursts and a class both lists lose; and one sentence of the dependence page,
  read again.** Post hoc, no criterion. `docs/TWO-LIST-DEPENDENCE.md` says under "Not
  shown" that blocks and bursts are not listed, and ends its second part by saying that
  dependence of the size study 5's record shows does not by itself put the model's
  figures where the runs' shares are. Both were so when that page was written, and the
  page is not edited. A later page lists them: a burst or blocks in the first list alone
  move the intervals little while the lists are independent; blocks in both lists, or a
  small class of action both lists miss, put every interval listed under the bar as
  undercounts, and `union_bound` covers in every world listed. It also takes the scored
  runs one by one, each with its own margins, where the earlier sentence is of one world
  at the average rates: so taken, the plain Chapman interval's count of covered runs is
  below its range at independence, and the counts are inside their ranges at a small
  odds ratio above one that the record's own interval holds, as it holds one. A count
  inside a range is not evidence for the model that gave the range, and why the recorded
  dispersion is above one in every scored run is stated there as not explained; a page
  later than that one gives part of a reason (the next item). No
  estimator, table or verdict changes. Figures: `docs/TWO-LIST-BLOCKS-MNAR.md` (D209).

- **Why the dispersion is above one in every scored run: part of a reason, for this rig.**
  Post hoc, no criterion. The page named in the item above leaves this as not explained,
  and that page is not edited. A later page gives a reason. The telemetry loses a burst,
  the actions due while the collectors were down; a burst falls on some session-and-plane
  rows and not on others, and that unevenness is what the dispersion measures. Replayed on
  each run's plan, a burst puts the dispersion above one at nearly every place it could
  start, and the same counts lost one action at a time leave it where the queue alone has
  it. The statistic between the two lists conditions that unevenness away; under a burst
  its mean square is set by how alike in the end state actions due close together are,
  which in these plans is little. So the two figures do not contradict each other. Each
  run's plan is rebuilt from the pool and the seed and held to the sealed record in the
  control and primary conditions; the third condition's runs are not reproduced and
  nothing is said of them. This is an account and not an identification. A burst and a
  small dependence between the lists are not told apart, and the earlier reading stands
  beside this one; the mean of the recorded statistic is not explained; when each log
  alone lost its actions is not in the record, and the placing used was chosen on the
  fit; an audit holds neither the true count nor when the lost actions were due, so it
  can compute none of this. The dispersion is not an estimate of the variance of the
  two-list count, and that the interval scaled by it covered as it did is not shown to
  be more than a widening that happened to be enough. Which scale the cutoff should have
  is not answered: no interval is built or scored, and no estimator, table or verdict
  changes. Figures, and the whole list of what stays unidentified:
  `docs/STUDY5-DISPERSION-LAW.md` (D223).

- **The figures of the generated block above are a listing's.** Post hoc, no criterion;
  no estimator, table or verdict changes, and the earlier pages and blocks are not edited.
  The listing takes the top of the profile from the five whole counts around the estimate,
  where the library finds the top. Held to the library table by table, no figure of that
  block is too low, none of its counts of worlds under nominal or under the bar changes,
  study 5's own figures do not move at the places printed, and the lowest figure of its
  grid is lower in the last place printed; the listing and the records that use it are
  left as they are, for the owner (`docs/TWO-LIST-EXACT-PEAK-AUDIT.md`, D233).
  A second reading of the same cause builds the records that use the listing again in
  memory with the top found, compares them leaf by leaf and lays out what each of the
  owner's choices would touch; none is taken (`docs/TWO-LIST-PROFILE-PEAK-AUDIT.md`, D234).

<!-- statistical-claim-audit:begin (scripts/statistical_claim_audit.py writes this block; do not edit) -->
- **The printed statistical claims, read against the later records and the floor
  ledgers** (post hoc, D243; `docs/STATISTICAL-CLAIM-AUDIT.md`, from
  `tests/fixtures/repro/statistical_claim_audit.json`). No estimator, table or verdict
  changes. Of the coverages printed from the listing above, the library's own figure
  prints otherwise in 1 of the 5 in that block, 1 of the 8 in `MEASUREMENT_CARD.json`
  and 0 of the 3 in the paper's limitations; each that does is lower, and the page sets
  the library's figure and the three floor rows beside each. The card is not written
  again: D234's record pins it whole, and its `two_list_exact` still carries the
  listing's figures and no floor row. The paper's item says no other interval was tried
  in its listings; four have been since (the items above), and the paper is not built
  again here. The Status section above prints 39 simulated coverages; for 29 of them a
  floor ledger (`docs/FLOOR-REPORT.md`, `docs/FLOOR-LINKAGE.md`) reads the cell quoted,
  and by its rule 21 lose to `union_bound`, which covers with no upper end, and 8 beat
  it; 3 of those figures quote a cell a second time, so 26 cells are read, of which 19
  lose and 7 beat (D257); the other 10 are listed on the page with the reason. A zero
  that `docs/TWO-LIST-ALT-DEPENDENCE.md` prints for a gap is a gap between figures
  already rounded to 6 places; taken before rounding the gap is not zero, and is under
  the last of them.
<!-- statistical-claim-audit:end -->

- **What the dataset ships of the later pages on the two-list interval.** Post hoc, no
  criterion. None of the records behind the items above on that interval ships in the
  dataset. `docs/DATASET-CAVEATS.md` is generated from six of them, ships in the
  dataset's `docs/`, and is what the card's sentence on study 5's interval names (D236;
  `make dataset-card-caveats-check`).

## Layout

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

## Run

Needs `uv` and `Python >= 3.11`. `make sim` is a 500-rep coverage sweep. The one whole run on record took about an hour of processor time (`replicate_cpu_seconds_total` in `tests/fixtures/repro/sim_rerun_checkpointed.json`); `make sim-resume` is the same sweep on several processes and can be stopped and restarted.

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
| `uv run python scripts/study5_exact_profile.py --check` | the registered estimator's interval on every scored run of study 5, from the sealed tables and the model's closed form, compared with the sealed one (D153) | `uv`; no key, no network, no archive |
| `make two-list-exact-check` | what the two-list interval covers when its own model is true, every table listed and nothing simulated, beside study 5's runs and the simulator's scenarios (D183, post hoc; `docs/TWO-LIST-EXACT-COVERAGE.md`) | `uv`; no key, no network, no archive |
| `make two-list-exact-surface-check` | that the README's limitation on the two-list interval and point 5 of `docs/SIM-FINDINGS.md` are what that record gives, figure for figure (D192, post hoc) | `uv`; no key, no network, no archive |
| `make two-list-dependence-check` | what those intervals and the floor cover when the two lists are not independent: an odds ratio between them, loss that depends on the action, the simulator's dependent scenarios; every table listed and nothing simulated (D193, post hoc; `docs/TWO-LIST-DEPENDENCE.md`) | `uv`; no key, no network, no archive |
| `make two-list-alt-intervals-check` | whether other two-list intervals (the hypergeometric test inverted, its mid-p form, two Bayesian ones) or a wider cutoff reach nominal where `anchor_g1` does not, with the model true: every table listed, then seeded draws for the widths; none is in the library and none is adopted (D208, post hoc; `docs/TWO-LIST-ALT-INTERVALS.md`) | `uv`; no key, no network, no archive |
| `make two-list-alt-dependence-check` | what those other intervals and a wider cutoff cover when the two lists depend on each other (an odds ratio between them at three true counts, the simulator's dependent scenarios), beside the floor: every table listed, exact widths at one small count, then seeded draws; none is adopted (D222, post hoc; `docs/TWO-LIST-ALT-DEPENDENCE.md`) | `uv`; no key, no network, no archive |
| `make two-list-profile-peak-audit-check` | what D183's listing loses by taking the top of the profile from five whole counts, which D222 found: the cause, a corrected listing held to the library, the five records built again in memory with it and compared leaf by leaf, and what each choice would touch; no record edited, nothing adopted (D234, post hoc; `docs/TWO-LIST-PROFILE-PEAK-AUDIT.md`) | `uv`; no key, no network, no archive |
| `make two-list-blocks-mnar-check` | what blocks, one burst and a class of action both lists lose do to those intervals and the floor, and what a dependence between the lists can and cannot explain of study 5's scored runs, each given its own margins; every table listed and nothing simulated (D209, post hoc; `docs/TWO-LIST-BLOCKS-MNAR.md`) | `uv`; no key, no network, no archive |
| `make study5-dispersion-law-check` | why the dispersion is above 1 in every scored run of study 5 while the statistic between its two lists is near 1: each run's plan rebuilt from the pool and the seed and held to the sealed record, a burst replayed and slid over every start; what stays unidentified is listed (D223, post hoc; `docs/STUDY5-DISPERSION-LAW.md`) | `uv`; no key, no network, no archive |
| `make two-list-exact-peak-audit-check` | how far the coverage D183 lists for the two-list profile interval sits from the library's, which finds the top of the profile where the listing takes it from five whole counts: every table that moves given to the library, beside the floor (D233, post hoc; `docs/TWO-LIST-EXACT-PEAK-AUDIT.md`) | `uv`; no key, no network, no archive |
| `make statistical-claim-audit-check` | that the audit of the printed statistical claims is what the committed records give: the coverages the paper, this file and the card print from D183's listing beside the library's figures and the floors, and the Status section's coverages beside the floor ledgers' readings (D243, post hoc; `docs/STATISTICAL-CLAIM-AUDIT.md`) | `uv`; no key, no network, no archive |
| `make two-list-peak-audits-held-check` | the two audits of that listing (D233, D234) held to each other, and both to every whole count of every table up to the true count the page names (below the audits' largest), counted with neither audit's code and no walk; where the two corrected figures differ in the last place it says which and why; no record edited, nothing adopted (D245, post hoc; `docs/TWO-LIST-PEAK-AUDITS-HELD.md`) | `uv`; no key, no network, no archive |
| `make two-list-profile-peak-full-check` | the record of one run of `make two-list-profile-peak-audit-check` as one command in one process, held: how the run ended, the hash of each record it rebuilt (made again from the file on record and the leaves on file), D233's figures against the rebuilt D183, and D234's consequences and options as its record has them; runs nothing of the audit again; no record edited, nothing adopted (D252, post hoc; `docs/TWO-LIST-PROFILE-PEAK-FULL-CHECK.md`) | `uv`; no key, no network, no archive |
| `uv run python scripts/study5_lock_envelope.py --check` | what separates this tree's `uv.lock` from the one study 5 registered, and that it is inside the declared envelope (D171) | `uv`; no key, no network, no tag |
| `scripts/study5_recompute.py --archive ...` | study 5's registered analysis and verdicts from the deposited raw runs, compared with the sealed ones (D140) | the release's raw-run archive, not in a clone; no key |

Not rerunnable from a clone: the live agent episodes (a paid model API) and the 420 rig
runs of study 5 as they were made (one laptop; their records are sealed in
`artifacts/study5/`). The analysis of the episodes reruns from the committed records.
Study 5's reads the raw runs, which are a release asset and not in a clone; what came out
the same on a second machine and what did not is in `docs/REPRODUCE.md` (D140). The PDF is
not committed; `paper/lacuna-v1.build.json` holds the SHA-256 of the last build and of
each source it read, and the `SOURCE_DATE_EPOCH` a rebuild of those sources takes (D162).
It also names the `tectonic` and the TeX bundle that built it, as a record and not a
condition of the check (D172).

## Data and license

- The capture histories, ledgers and results are also a Hugging Face dataset,
  [`caiotheodoro/lacuna-capture-histories`](https://huggingface.co/datasets/caiotheodoro/lacuna-capture-histories),
  built by `scripts/build_dataset.py`. It withholds the episode transcripts.
- The paper is deposited on Zenodo under `CC BY 4.0`. The latest deposited version is
  `paper-v2.2`, [10.5281/zenodo.24693360](https://doi.org/10.5281/zenodo.24693360):
  DataCite registered it on 30 November 2026, after the lookup D124 records, and D118 to
  D134 and this section went on saying it was not deposited until D194 read the
  registry again. The label is DataCite's for the record; the file the record holds was
  not read. `paper-v2.1`,
  [10.5281/zenodo.24484013](https://doi.org/10.5281/zenodo.24484013) (D110, D116, D117),
  and the versions before it are separate records under the all-versions DOI
  [10.5281/zenodo.24453637](https://doi.org/10.5281/zenodo.24453637). The text in this
  tree is `paper-v2.3-draft` (D118 to D134). It is not deposited and no DOI names it:
  `CITATION.cff` and `.zenodo.json` describe it as prepared for a deposit and give the
  all-versions DOI, which resolves to `paper-v2.2` until that deposit is made. The tag
  `paper-v2.2` is on the public repository (D124 corrects D121, which says it was not
  pushed). It marks an earlier text than this tree's and it is not
  moved: the paper's source changed after it (D128, D129, D181), so this tree carries a
  draft label and no tag (D134). `scripts/paper_versions.py` writes the sources each
  paper tag names into `artifacts/paper_versions.json`, and
  `tests/test_paper_versions.py` fails when a tree is labelled with the name of a tag
  whose sources it does not have.
- Code and data are `Apache-2.0` (`LICENSE`, `NOTICE`). The `transcript` fields in
  `artifacts/episodes/*/episodes.jsonl` hold the reasoning text of the DeepSeek and qwen
  models the live runs used (served through OpenCode Go), which that license does not cover;
  the provider's terms apply.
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
`llms.txt` to it. A lookup is of its moment: `make availability-drift` asks the
registries again, writes nothing, and fails on any answer that has moved since the file
was written (D194). A registry that refused at the last lookup keeps its earlier answer
in the file, marked `carried` with the time it was read. Such an answer is the last one
read and not the state at the lookup: until D210 this table said that a search of arXiv
found no record, an answer read on 30 November 2026 and carried since, while DataCite
had registered the record below. arXiv is now asked by three roads, the file says which
answered, and a carried answer more than seven days old fails the test.
At the lookup the file now holds, all three roads answered (D218).

| What | Where | State at the lookup |
|---|---|---|
| Paper, `paper-v2.1` | Zenodo, [10.5281/zenodo.24484013](https://doi.org/10.5281/zenodo.24484013) | deposited; superseded by `paper-v2.2` |
| Paper, `paper-v2.2` | Zenodo, [10.5281/zenodo.24693360](https://doi.org/10.5281/zenodo.24693360); tag `paper-v2.2` | deposited; the latest version under the all-versions DOI; the tag is on the public repository; an earlier text than this tree's |
| Paper, `paper-v2.3-draft` (this tree) | `paper/lacuna-v1.tex`; no tag | not deposited; no DOI; the PDF is built by `make paper` and is not committed |
| Paper on arXiv | arXiv, [`arXiv:2611.41784`](https://arxiv.org/abs/2611.41784) | one record under the paper's title, with one version, `v1`; its comment names `paper-v2.2`, an earlier text than this tree's; arXiv's own title search answered this lookup and gave this record and no other, as did DataCite's index of the DOIs arXiv registers, and arXiv's OAI-PMH endpoint confirmed it (the search had refused this machine with HTTP 403 at the lookup D210 records); a search by title does not find a record under another title, and none was looked for; no file of the record was read, and nothing was sent to arXiv (D210, D218); what the citation files should say of this record is the owner's and is laid out in `docs/AVAILABILITY-OWNER-DECISION.md`, and as patches that can be run and taken back in `docs/AVAILABILITY-OWNER-EXECUTION.md`; none is applied |
| Package `lacuna-mse` | [PyPI](https://pypi.org/project/lacuna-mse/) | the release is the version in `pyproject.toml` |
| Dataset | [Hugging Face](https://huggingface.co/datasets/caiotheodoro/lacuna-capture-histories) | public, not gated, tagged `v1.0.0`; last changed before D118, so what D118 to D124 added is in this repository only |
| Registrations | tags `prereg-bypass`, `prereg-study4`, `prereg-study5` | on the public repository |
| Peer review | | none |
