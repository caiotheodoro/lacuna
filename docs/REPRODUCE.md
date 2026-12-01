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
`--python 3.11`, `--ref <commit>`, `--skip <steps>`, `--keep <dir>`, `--report <file>`.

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

A report is about the commit it names. Commits after it that change what a step reads
are not covered until the script is run again.

## Reruns outside `make repro-fresh`, and what stopped (D137)

One Linux x86-64 machine, 2026-11-30 UTC, on the branch `hillclimb/w2/lacuna-repro-completion`.
What passed, what was fixed and what did not finish:

| Target | Outcome | Record |
|---|---|---|
| `make rig-smoke` | passed, integrity ok, at commit `b9da59d` | `tests/fixtures/repro/rig_smoke.json` (`scripts/repro_record.py rig-smoke`) |
| `make repro-headline` | passed as `envelope`, not exact: H1-H4, `fin_mid` and the estimators with no W1:W2 term match; cells at `fin_mid_rho100` differ inside D121's envelope | none committed: the run's report was not kept |
| `make repro-fresh` at `265db20` | `paper` failed: the committed `paper/lacuna-v1.build.json` named an epoch earlier than the merge `b9da59d`, the last commit touching the paper's sources. Fixed in `d2bf463` by recording the build | none committed |
| `make repro-fresh` at `d2bf463` | install, lint, test, privacy-gate, card, tables, figures, paper, paper-check and dist-check passed; `repro-headline` and `dataset` had not finished when the work was stopped | none committed: no report is written until the run ends |
| `make dataset` | the build stopped at three unplaced wave-1 artifacts; fixed in `265db20`. After the fix the build and the release check pass; the publish dry-run's own run of the dataset tests hit its 1800 s limit (`scripts/publish_dataset.py`) with three other jobs on the machine. Not passed | none |
| `make sim` | a rerun at 500 reps, seed 2026 had not finished after about an hour on one core and was not compared with `artifacts/sim_coverage.json`. Not reproduced, not refuted | none |
| `make sim`, again (D142) | not finished a second time, on a machine shared with many other jobs: the plain run was stopped after about an hour, and a resumable run (`make sim-resume`, new in D142) was stopped by a limit on the work with its checkpoint partly filled. No whole sweep was compared with `artifacts/sim_coverage.json`. Not reproduced, not refuted | `tests/fixtures/repro/sim_profile.json` (where the time goes, CPU seconds; a profile, not a rerun) |

Friction that is the machine's, not the repository's:

- Docker Hub answered 429 to the machine's address. `rig/` pins its images by digest and
  is not edited; the two Docker Hub images were pulled by those digests through the
  `mirror.gcr.io` registry mirror (`registry-mirrors` in the daemon's configuration, then
  `docker pull <image>@sha256:...` before the build). A pull by digest is
  content-addressed, so the images are the pinned ones; the record's image ids are
  checked against `rig/compose.yaml` by `tests/test_repro_record.py`.
- After a merge that touches `paper/lacuna-v1.tex`, `refs.bib`, `tables` or `figures`,
  `make paper` takes `SOURCE_DATE_EPOCH` from the merge commit, which does not exist
  while the merge is being made. The build is recorded in a commit after the merge.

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
kernel Haswell, at commit `35fe936`.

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

## What a clone cannot regenerate

- The live episodes (`artifacts/episodes/`) and the study-5 rig runs came from models
  and containers; they are recorded, and the replays and analyses read the records.
- The raw rig runs (`artifacts/rig/runs/`) are not in the repository; their summaries
  are.
- The simulator sweep (`make sim`) and the analysis scripts other than the ones above
  are not rerun by `make repro-fresh`. Each writes the artifact its docstring names.
