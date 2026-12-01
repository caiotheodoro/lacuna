# Reproducing from a clone

What a clone of this repository can regenerate, what it needs, and what a run of it on
record gave. The decision trail on reproduction is D60 and D119 to D121 in
`docs/DECISIONS.md`; this file adds no claim about a result.

## What is needed

| For | Tool | Notes |
|---|---|---|
| everything | `git`, `make`, [`uv`](https://docs.astral.sh/uv/) | `uv` downloads the interpreter and the packages `uv.lock` names. |
| `make paper` | [`tectonic`](https://tectonic-typesetting.github.io/) | Downloads its TeX bundle on the first build. |
| `make paper-check` | `pdftotext` (poppler-utils) | It reads the built PDF; without it the target fails, it does not skip. |
| `make rig-smoke` | `docker` | Not part of any target below. |

No key and no GPU. `make validate` needs no network after `make install`.

The repository does not pin an interpreter: `uv` takes the newest one it finds or can
download that satisfies `requires-python`. CI runs 3.11. To choose, set `UV_PYTHON`
before `make install` (`UV_PYTHON=3.11 make install`). The versions each recorded run
got are in its report, below.

## One command

```bash
make repro-fresh
```

`scripts/fresh_clone_repro.py` clones `HEAD` into an empty temporary directory, so it
starts with the committed tree and nothing else (no `.venv`, no PDF, no ignored file),
and runs there, in order:

| Step | Command | Passes when |
|---|---|---|
| `install` | `make install` | exit 0 and `uv.lock` unchanged |
| `lint`, `test`, `privacy-gate` | the three parts of `make validate` | exit 0 |
| `card` | `make card` | `MEASUREMENT_CARD.json` comes out as committed |
| `tables` | `scripts/paper_tables.py` | every file under `paper/tables` comes out as committed |
| `figures` | `scripts/paper_figures.py` | every file under `paper/figures` comes out as committed |
| `paper` | `make paper` | `paper/lacuna-v1.build.json` comes out as committed: the PDF built here has the SHA-256 recorded there |
| `paper-check` | `make paper-check` | exit 0 |
| `dist-check` | `make dist-check` | exit 0 |
| `repro-headline` | `scripts/repro_headline.py` | exit 0; its own report is embedded |

"Comes out as committed" is `git status --porcelain` printing nothing in the clone after
the step. A step that exits 0 and leaves a difference fails.

A step whose tool is missing is recorded as `unavailable` and the run ends `incomplete`
with exit status 2; it is not counted as passed. `make dataset` is left out by default:
its publish dry-run runs `tests/test_dataset.py` and `tests/test_dataset_mutations.py`
against the built `dataset/` under a time limit of its own
(`scripts/publish_dataset.py`), which is the longest step here. Ask for it with
`make repro-fresh REPRO_FRESH_ARGS="--steps install,dataset"`. Other arguments:
`--python 3.11`, `--ref <commit>`, `--skip <steps>`, `--keep <dir>`, `--report <file>`,
`--lanes`.

`--lanes` runs the same steps in up to four clones of the commit at once instead of
one after another in one (D169). The steps that regenerate and build (`install`, `lint`,
`privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`) stay
together in one clone, in that order; `test`, `repro-headline` and `dataset` get a clone
each, and each of those clones is given its own `make install`, held to the rule of the
`install` step and recorded in the report under `lane_installs`. No step is left out or
given another command, and a lane whose install fails has its steps recorded as failed.
Two things differ from the run in one clone, and the report says `"lanes": true` so that
a reader knows which was made: a step in a lane of its own starts from the committed
tree and an install, not from the files the steps before it left behind; and the
wall-clock is the longest lane's, not the sum. The lanes compete for the same
processors, so each step's seconds are longer than they would be alone.

With `--report FILE`, the state is written to `FILE.partial` after every step and removed
when the run ends. Its verdict is `unfinished` and its exit status 3, and it lists the
steps still pending: a run that is stopped leaves what it had established, and that is
never a pass and not a report (`tests/test_fresh_clone_repro.py` fails on one committed
as a report).

`LACUNA_DATASET_TESTS_TIMEOUT`, `LACUNA_DATASET_TESTS_SHARDS`, `OPENBLAS_CORETYPE`,
`OPENBLAS_NUM_THREADS` and `OMP_NUM_THREADS`, when set where the run is started, reach
the clone and are recorded in the report under `declared_environment`. The first can
only lengthen the wait for the dataset tests and the second sets how many processes run
them (`scripts/publish_dataset.py`); neither changes which tests run or what passes.

`repro-headline` passing is not an exact reproduction on every machine. The four
estimators that fit a W1:W2 term at `fin_mid_rho100` are held to a declared envelope
(D121), and the embedded report says `envelope` and lists each cell that differs when
they are not identical to the artifact.

## Runs on record

`tests/fixtures/repro/fresh_clone*.json` are reports this script wrote, one per
interpreter. Each names the commit it cloned, the machine, the interpreter and numpy the
clone got, the versions of `uv`, `tectonic` and `pdftotext`, and each step's command,
exit status and wall-clock seconds (how long the command ran there, not effort). They
are fixtures under `tests/`, not artifacts: no number in the paper or the README is
sourced from them. `tests/test_fresh_clone_repro.py` holds each report to its own
steps: a verdict of `reproduced` with a failed or unavailable step in it fails the test.

The table below is written from those reports by `scripts/repro_runs.py`
(`make repro-runs`), and `tests/test_repro_runs.py` fails when it is not what they
give. A step is listed under the status its report gives it, and a step that was not
asked for is listed as not requested, not as passed.

<!-- generated by scripts/repro_runs.py: begin -->
| Report | Commit | Python, numpy | Clones | Verdict | Passed | Failed | Unavailable | Not requested | `test` counted | `repro-headline` |
|---|---|---|---|---|---|---|---|---|---|---|
| `fresh_clone_paper_9c64428.json` | `9c6442803347` | CPython 3.15.2, numpy 2.5.4 | one | `reproduced` | `install`, `lint`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check` | none | none | `test`, `dist-check`, `repro-headline`, `dataset` | not run | not run |
| `fresh_clone_py311.json` | `bc8a1a6c973c` | CPython 3.11.18, numpy 2.4.6 | one | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline`, `dataset` | none | none | none | 1537 passed, 22 skipped | `envelope`, 28 cell(s) differ inside the envelope |
<!-- generated by scripts/repro_runs.py: end -->

The `test` column is the count pytest printed at the end of the clone's `make test`,
read from the report. It is there because a passed step does not say how much ran.
Until D163 `make install` gave a clone a `dev` group with no `yaml`, and
`tests/test_dataset_mutations.py` skipped itself whole in the `test` step, there and in
CI; until D154 `tests/test_dataset_shards.py` did the same. Since D163 the `dev` group
has `yaml`, the mutation file is an error without it, and the `test` step runs every test
of it: `tests/test_mutations_in_validate.py` starts them in pytest processes side by
side, by the publisher's split, and fails unless each was collected, run once and passed,
none skipped. They are counted as that one test in pytest's last line, and the line
above it, `dataset mutation tests, run in shares: ...`, carries their own count; a
report's `output_tail` keeps both. The `dataset` step still runs them in the `dataset`
group, inside the publish dry-run with `tests/test_dataset.py`, and
`tests/test_dataset_shards.py` by name, first (D156). Where the transfer study's files are
placed, which only the mutation file held until D166, is also in `tests/test_dataset.py`,
so the `test` step checks it there too. `fresh_clone_py311.json` was made before
D154, D156 and D163: its `test` step skipped `tests/test_dataset_shards.py` and
`tests/test_dataset_mutations.py`, and its `dataset` step ran the second.

`fresh_clone_py311.json` is the report of a run at `bc8a1a6`, the integrated wave-3
tip, with `--python 3.11` and all twelve steps (D156). The run was made by the
integration of that wave on a machine shared with many other jobs and ended after the
integration's last commit, so its report was left outside the repository; the branch
that committed it did not make the run and changed no byte of the file. It replaces
the report of `21dc1ae`, which is in the history (`git log -- tests/fixtures/repro/`).
The wave-2 tip `37b6168` never had a report (D143) and has none now.

`fresh_clone_paper_9c64428.json` is not a whole run. It is the steps that build and
check the paper, asked for by name at the commit that holds D162, on a machine shared
with many other jobs: `paper` passed there, which it did not at the wave-4 tip `ef56b0e`
two commits before it, where the build record named an epoch `make paper` no longer
took. `test`, `dist-check`, `repro-headline` and `dataset` were not requested, as the
table says, so the report says nothing of them and is not a reproduction of the commit.

A report is about the commit it names. Commits after it that change what a step reads
are not covered until the script is run again; a commit that records a report is
itself after the commit the report names. `uv run python scripts/repro_runs.py --since`
lists, for each report, the files that differ between its commit and `HEAD`.

## Reruns outside `make repro-fresh`, and what stopped (D137)

One Linux x86-64 machine, 2026-11-30 UTC, on the branch `hillclimb/w2/lacuna-repro-completion`.
What passed, what was fixed and what did not finish:

| Target | Outcome | Record |
|---|---|---|
| `make rig-smoke` | passed, integrity ok, at commit `b9da59d` | `tests/fixtures/repro/rig_smoke.json` (`scripts/repro_record.py rig-smoke`) |
| `make rig-smoke`, at the wave-4 tip (D164) | passed, integrity ok, exit 0, at commit `ef56b0e`, from a clean clone, on 2026-12-01 UTC. The files of `rig/`, the driver and the lock file are the ones the first record ran; the source the image is built from differs from that record's, and the counts printed are the same in both records. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_ef56b0e.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make repro-headline` | passed as `envelope`, not exact: H1-H4, `fin_mid` and the estimators with no W1:W2 term match; cells at `fin_mid_rho100` differ inside D121's envelope | none committed: the run's report was not kept |
| `make repro-fresh` at `265db20` | `paper` failed: the committed `paper/lacuna-v1.build.json` named an epoch earlier than the merge `b9da59d`, the last commit touching the paper's sources. Fixed in `d2bf463` by recording the build | none committed |
| `make repro-fresh` at `d2bf463` | install, lint, test, privacy-gate, card, tables, figures, paper, paper-check and dist-check passed; `repro-headline` and `dataset` had not finished when the work was stopped | none committed: no report is written until the run ends |
| `make dataset` | the build stopped at three unplaced wave-1 artifacts; fixed in `265db20`. After the fix the build and the release check pass; the publish dry-run's own run of the dataset tests hit its 1800 s limit (`scripts/publish_dataset.py`) with three other jobs on the machine. Not passed | none |
| `make sim` | a rerun at 500 reps, seed 2026 had not finished after about an hour on one core and was not compared with `artifacts/sim_coverage.json`. Not reproduced, not refuted | none |
| `make sim`, again (D142) | not finished a second time, on a machine shared with many other jobs: the plain run was stopped after about an hour, and a resumable run (`make sim-resume`, new in D142) was stopped by a limit on the work with its checkpoint partly filled. No whole sweep was compared with `artifacts/sim_coverage.json`. Not reproduced, not refuted | `tests/fixtures/repro/sim_profile.json` (where the time goes, CPU seconds; a profile, not a rerun) |
| `make sim-resume`, whole (D150) | finished: 3500 replicates at 500 reps, seed 2026, three processes, no resume, at commit `852a918`. Not byte-identical to `artifacts/sim_coverage.json`: of the 668 values 661 are the same and 7 differ, all of `lc_gated@trace+proxy+env`, in `l0_auditor_copies_trace` and `l2_env_blind`, where one replicate in 500 has a bounded interval on one machine and not on the other (`finite_points` moves by one, and `unbounded_rate`, `mean_width` and one `coverage` with it). Every other estimator and scenario is reproduced to the printed digit. The artifact is not replaced. Whether the plain `make sim` gives this machine's values or the committed ones was not run | `tests/fixtures/repro/sim_rerun_checkpointed.json` (`scripts/repro_record.py sim`; the 7 paths, the machine, the time) |
| `make sim-knife-edge` (D155) | the seven values traced, not reproduced whole. On `l2_env_blind` one replicate (346) explains the difference: a log-linear point that in exact arithmetic equals the latent-class lower end, left one rounding short by this machine's default kernel; with `OPENBLAS_CORETYPE=Nehalem` the same machine gives the committed summary in every field. On `l0_auditor_copies_trace` the same comparison sits at rounding distance on about a third of the replicates, the replicate is not identified, and neither kernel gives the committed summary. The plain `make sim` was started again and stopped unfinished on a loaded machine. The artifact is not replaced | `tests/fixtures/repro/sim_knife_edge.json`, `tests/fixtures/repro/sim_knife_edge_nehalem.json` (`tests/test_sim_knife_edge.py`) |
| `make sim-gate-indeterminate` (D165) | the three values of `l0_auditor_copies_trace` narrowed, not reproduced. The record lists the replicates on which a well-supported log-linear model has a fitted missing cell that is 0/0 in exact arithmetic (two cells of the table are zero), so the number the gate compares with the latent-class interval is whatever the fit's last digits leave. Moving those digits by one unit in the last place changes the decision on those replicates and on no other of the scenario; two of them, each alone, give the committed summary. One BLAS kernel of this machine (`OPENBLAS_CORETYPE=Sandybridge`) refuses both at once, which is one refusal more than the artifact, so no kernel tried gives the committed summary and the replicate is not identified. The artifact's machine was not run. The artifact and the estimator are not changed | `tests/fixtures/repro/sim_gate_indeterminate.json`, `tests/fixtures/repro/sim_gate_indeterminate_kernels.json` (`tests/test_sim_gate_indeterminate.py`) |

Friction that is the machine's, not the repository's:

- Docker Hub answered 429 to the machine's address. `rig/` pins its images by digest and
  is not edited; the two Docker Hub images were pulled by those digests through the
  `mirror.gcr.io` registry mirror (`registry-mirrors` in the daemon's configuration, then
  `docker pull <image>@sha256:...` before the build). A pull by digest is
  content-addressed, so the images are the pinned ones; the record's image ids are
  checked against `rig/compose.yaml` by `tests/test_repro_record.py`.
- A rig-smoke record is about the tree it ran. `uv run python scripts/repro_record.py
  rig-status` says, for each record, whether the source the image is built from, the
  driver, the lock file and the files of `rig/` are still the ones this tree holds, and
  exits 1 if no record ran this tree's rig. It reads files and needs no docker. No test
  demands a current record: `make validate` has no docker to make one with.
- Until D162, after a merge that touched `paper/lacuna-v1.tex`, `refs.bib`, `tables` or
  `figures`, `make paper` took `SOURCE_DATE_EPOCH` from the merge commit, which does not
  exist while the merge is being made, and the build had to be recorded in a commit after
  the merge. It was recorded again after the merges of three integrations (`d2bf463`,
  `41c02e7`, `ffc1eb2`) and not after the fourth (D161), at whose tip `make paper` built
  another PDF than the one recorded (the `full` copy of the record below). The epoch is
  no longer read from the history: see the next section.

## Which `SOURCE_DATE_EPOCH` `make paper` takes (D162)

The PDF's bytes depend on `SOURCE_DATE_EPOCH`, and `paper/lacuna-v1.build.json` records
the one its PDF was built with. `make paper` asks `paper/build_manifest.py --epoch`:

- while every file the paper reads has the hash the manifest records, the epoch is the
  manifest's. The PDF is then a function of the committed files: a merge that leaves
  the sources alone, a clone of one commit and an unpacked archive with no git all build
  the PDF the manifest names;
- when a source has changed, it is the time of the last commit that touched a file the
  paper reads (a table under `paper/tables` that the paper does not read is not one), or
  0 where there is no git. The build writes the manifest, and from then on that epoch is
  the recorded one;
- a `SOURCE_DATE_EPOCH` in the environment wins over both.

The tool prints which of the three it used. `tests/fixtures/repro/paper_epoch.json`
(`uv run python scripts/paper_epoch_record.py`; needs `tectonic`) is the record of both
rules in three copies of one commit, named in the file: a clone with the whole history,
a clone of one commit, and `git archive` unpacked. Under the rule before D162 the three
copies gave three epochs and none built the recorded PDF; under this one each gave the
manifest's epoch and built it. `tests/test_paper_epoch_record.py` holds the file to
those sentences, and `tests/test_paper.py` holds the rule on made-up directories.

What the rule does not cover: the PDF is also a function of `tectonic` and the TeX
bundle it downloads, and the manifest records neither. The record names the one
`tectonic` it was made with. A source changed and the paper not rebuilt is still caught
where it was, by the hash of each source (`make validate`); a rebuilt PDF that differs
is caught by `make repro-fresh`, which is not part of `make validate`.

## Study 5's sealed analysis, made again from the deposit (D140, post hoc)

`artifacts/study5/confirm.json` was written once, on the machine that made the runs.
`scripts/study5_recompute.py` downloads nothing itself: given the release's raw-run
archive it hashes it, checks each run folder against `artifacts/study5/runs-sha256.json`,
runs the registered analysis and verdict code unedited, and compares what comes out with
the sealed files, run by run. Its output is `artifacts/robustness/study5-recompute.json`;
every figure below is read from it or from the second run named under the table.

```bash
curl -LO https://github.com/caiotheodoro/lacuna/releases/download/v1.0.0rc1/lacuna-study5-raw-runs.tar.gz
PYTHONPATH=src uv run python scripts/study5_recompute.py \
    --archive lacuna-study5-raw-runs.tar.gz --work /tmp/s5-recompute --jobs 4
```

One run on record: Linux x86_64, Python 3.15.2, numpy 2.5.4, OpenBLAS
kernel Haswell, at commit `2ae62b0` (made again in the wave-5 integration, D168; the first was at `35fe936`).

- **The deposit.** The archive's SHA-256 is the one D100 gives. 0 of the 420 sealed
  folders match the seal as extracted and 420 match once the 840 AppleDouble
  sidecars in them are left out (`._*` files the archiving machine added; `scripts/clean_sidecars.py`
  tells them from any other file by their header). The registered `--verify` on the
  archive as extracted therefore fails on every folder; the runs themselves are the
  sealed ones. The archive also holds one folder the seal does not name, `reg-sample`.
- **The verdicts.** P1, P2 and both Q3 readings are the sealed ones, and so are P1's
  counts (269 of 277). The verdict file differs from the sealed one in its `control` block
  only: the sealed analysis has 1 control run with no upper end (`s5-s0-021`), this one
  has 0. The registered `ll_sa_hom` did not converge on that run on the first machine and
  did here, giving a finite interval that covers.
- **The analysis.** The same 386 runs are scored and the same 34 set aside, with
  every field outside the estimates identical. 8 estimators' records are identical on every
  run (`chapman_sa`, `chapman_te`, `seq_gap`, `seq_gap_tail`, `strat_bic`, `trust_trace`, `union_bound`, `union_count`). The others:

| Estimator | records identical | same point, ends and flags | covers changed | bounded changed |
|---|---|---|---|---|
| `ll_average` | 351 | 384 | 0 | 1 |
| `ll_bic` | 4 | 385 | 0 | 0 |
| `ll_bic_boot` | 102 | 350 | 2 | 0 |
| `ll_bic_hom` | 4 | 385 | 0 | 0 |
| `ll_sa_hom` | 385 | 385 | 0 | 1 |
| `ll_sa_hom_sig` | 385 | 385 | 0 | 1 |

  A record counts as identical when its `detail` is too; the middle column is what a
  table in the paper reads. `ll_bic_boot`, the bootstrap comparator, is the one that
  moves: its largest change of an interval end is 6.7 actions below and 6.8 above.
  Its sealed figures are one machine's.
- **The library's estimator** (`lacuna.estimators.sa_hom`, D94) gives the sealed
  `ll_sa_hom` point, ends and flags on 385 of 386 runs; the other is `s5-s0-021`. D94
  said so with no artifact; this is the artifact.

The same folders under another OpenBLAS kernel (`OPENBLAS_CORETYPE=Nehalem`, same
machine and commit; `tests/fixtures/repro/study5_recompute_nehalem.json`, a fixture, not
an artifact): the verdicts and `ll_sa_hom` come out as in the run above, and the fits
that choose a model move again:

| Estimator | records identical | same point, ends and flags | covers changed | bounded changed |
|---|---|---|---|---|
| `ll_average` | 344 | 385 | 0 | 0 |
| `ll_bic` | 2 | 386 | 0 | 0 |
| `ll_bic_boot` | 105 | 349 | 1 | 0 |
| `ll_bic_hom` | 2 | 386 | 0 | 0 |
| `ll_sa_hom` | 385 | 385 | 0 | 1 |
| `ll_sa_hom_sig` | 385 | 385 | 0 | 1 |

So the model-selecting fits of study 5 depend on the BLAS kernel, as D121 found for the
earlier studies; the registered primary did not, except on the one control run.
Not checked: a macOS or arm64 machine other than the first, another numpy, and the
unedited `scripts/study5_analysis.py` run end to end in one process (the script calls its
`collect` and `by_condition` in several processes, one run scored at a time).
`tests/test_study5_recompute.py` holds these rows to the two files.

## Study 5's registered intervals against the exact profile (D153, post hoc)

The section above compares two machines' runs of an iterated fit. That does not say
which of them, if either, returned the model's interval, and it says nothing of a third
machine. The registered model needs no iteration: its fitted table at a count is the
product of two margins. `scripts/study5_exact_profile.py` evaluates that likelihood at
every whole count from the count seen to the cap, takes the interval as the counts
within the cutoff, and sets it beside the sealed `ll_sa_hom` interval of each scored
run. It reads `artifacts/study5/confirm.json` (the tables, the dispersion and the true
counts are the sealed record's and are not checked) and writes
`artifacts/robustness/study5-exact-profile.json`. A clone reruns it with no archive:

```bash
PYTHONPATH=src uv run python scripts/study5_exact_profile.py --check
```

What the artifact holds (`tests/test_study5_exact_profile.py` holds it to the script and
holds the finding):

- `sealed_interval_is_the_exact_one` of `runs`: the sealed point, ends and flags are the
  exact ones on all but the runs listed in `differing_runs`. That list is one run,
  `s5-s0-021`, the control run the registered code gave no point on the first machine.
  Its exact interval is the one the registered code gave on the second machine
  (`against_the_second_machine`).
- `by_condition`: coverage, intervals with no upper end and runs with a point, as sealed
  and as exact. In `s1` and `s2` the two are the same; in `s0` the exact intervals are
  all bounded.
- `s0_runs_by_empty_cells`: every unstressed table has the five empty cells D94 put the
  failure down to, and the registered fit gave a point on all but one of them.
- `smallest_margin`: how near any end of any interval is to its cutoff, in
  log-likelihood, and that distance over the spacing of floating-point numbers at the
  size of the likelihood. An end can move on another machine only if rounding in
  `lgamma` and `log` is that large.
- `search_same_as_scan`: the library's closed form through the registered search gives
  the scan's interval on every run.

Not checked by it: `ll_sa_hom_sig` (the record does not hold its tables), the
dispersion, and the estimators that choose a model, which have no closed form here and
which the section above found to move.

## What a clone cannot regenerate

- The live episodes (`artifacts/episodes/`) and the study-5 rig runs came from models
  and containers; they are recorded, and the replays and analyses read the records.
- The raw rig runs (`artifacts/rig/runs/`) are not in the repository; their summaries
  are.
- The simulator sweep (`make sim`) and the analysis scripts other than the ones above
  are not rerun by `make repro-fresh`. Each writes the artifact its docstring names.
